"""CSV validation and normalization using DuckDB."""

import csv
import gzip
import logging
import re
import zlib
from pathlib import Path
from typing import Optional, Union

import duckdb

logger = logging.getLogger("csvnorm")

ConfigDict = dict[str, Union[str, int]]


def _sql_escape(value: Union[str, Path]) -> str:
    """Escape single quotes in a value for DuckDB SQL strings."""
    return str(value).replace("'", "''")


# Fallback configurations to try when automatic dialect detection fails
FALLBACK_CONFIGS: list[ConfigDict] = [
    {"delim": ";", "skip": 1},
    {"delim": ";", "skip": 2},
    {"delim": "|", "skip": 1},
    {"delim": "|", "skip": 2},
    {"delim": "\t", "skip": 1},
    {"delim": "\t", "skip": 2},
]

# Common delimiters to check
COMMON_DELIMITERS: list[str] = [",", ";", "|", "\t"]

# Quoted fields, starting at a line start or after a delimiter. A double-quoted
# field may span lines, and runs to the end of the text if never closed. A
# single-quoted one must close before a delimiter or line end, so that an
# apostrophe is not taken for a quote.
_QUOTED_FIELD = re.compile(
    r'''(?:^|(?<=[,;|\t]))(?:"(?:[^"]|"")*(?:"|\Z)|'[^'\n]*'(?=[,;|\t]|$))''',
    re.MULTILINE,
)

# Characters read to look for a title row
_ANOMALY_SAMPLE_CHARS = 1024 * 1024

# SQL keywords that DuckDB prefixes with underscore when using normalize_names=true.
# DuckDB keywords whose `_` prefix is removed in the COPY select list; user
# columns like _id are kept.
_DUCKDB_KEYWORD_SET: frozenset[str] = frozenset({
    "absolute", "action", "all", "alter", "and", "any", "as", "asc",
    "cascade", "case", "check", "column", "constraint", "create", "cross",
    "current", "data", "day", "default", "delete", "desc", "distinct",
    "drop", "else", "end", "fetch", "first", "foreign", "from", "full",
    "grant", "group", "having", "hour", "in", "index", "inner", "insert",
    "into", "is", "join", "key", "last", "left", "level", "like", "limit",
    "location", "minute", "month", "name", "natural", "next", "not", "null",
    "offset", "on", "or", "order", "outer", "primary", "prior", "recursive",
    "references", "relative", "restrict", "right", "role", "second",
    "select", "set", "start", "table", "then", "type", "union", "unique",
    "update", "user", "value", "when", "where", "with", "year",
})


def _select_list(normalize_names: bool) -> str:
    """Select list for the normalization COPY.

    With normalized names, a single COLUMNS expression renames the columns that
    DuckDB prefixed with ``_`` because they are SQL keywords (``_select`` ->
    ``select``) and keeps every other column, in file order. It works on column
    names, so the output delimiter does not matter.
    """
    if not normalize_names:
        return "*"
    keywords = "|".join(re.escape(k) for k in sorted(_DUCKDB_KEYWORD_SET))
    return rf"COLUMNS('^(?:_({keywords})|(.*))$') AS '\1\2'"


def _copy_options(delimiter: str, crlf: bool) -> str:
    """COPY ... TO options: CSV with header, output delimiter, row terminator."""
    opts = "header true, format csv"
    if delimiter != ",":
        opts += f", delimiter '{delimiter}'"
    if crlf:
        opts += r", new_line '\r\n'"
    return opts


def _needs_zipfs(file_path: Union[Path, str]) -> bool:
    """Return True if the input uses DuckDB zipfs paths."""
    return isinstance(file_path, str) and file_path.startswith("zip://")


def _compression_option(file_path: Union[Path, str]) -> str:
    """Return DuckDB compression option for gzip inputs."""
    name = file_path.name if isinstance(file_path, Path) else file_path
    if name.lower().endswith(".gz"):
        return "compression='auto'"
    return ""


def _ensure_zipfs_extension(
    conn: duckdb.DuckDBPyConnection, file_path: Union[Path, str]
) -> None:
    """Install/load DuckDB zipfs extension when needed."""
    if not _needs_zipfs(file_path):
        return

    try:
        conn.execute("LOAD zipfs")
    except duckdb.Error:
        # Prefer community repo for zipfs if default repo doesn't have it.
        try:
            conn.execute("INSTALL zipfs FROM community")
        except duckdb.Error:
            conn.execute("INSTALL zipfs")
        conn.execute("LOAD zipfs")


def _create_connection(
    file_path: Union[Path, str],
    is_remote: bool = False,
) -> duckdb.DuckDBPyConnection:
    """Create DuckDB connection with zipfs and HTTP timeout setup."""
    conn = duckdb.connect()
    _ensure_zipfs_extension(conn, file_path)
    if is_remote:
        conn.execute("SET http_timeout=30000")
    return conn


def validate_csv(
    file_path: Union[Path, str],
    reject_file: Path,
    is_remote: bool = False,
    skip_rows: int = 0,
) -> tuple[int, list[str], Optional[ConfigDict]]:
    """Validate CSV file using DuckDB and export rejected rows.

    Args:
        file_path: Path to CSV file to validate or URL string.
        reject_file: Path to write rejected rows.
        is_remote: True if file_path is a remote URL.
        skip_rows: Number of rows to skip at the beginning of the file (user-provided).

    Returns:
        Tuple of (reject_count, error_types, fallback_config) where:
        - reject_count: number of lines in reject file
        - error_types: list of up to 3 unique error reasons
        - fallback_config: dict with 'delim' and 'skip' if fallback was used, None otherwise
    """
    logger.debug(f"Validating CSV: {file_path}")

    conn = _create_connection(file_path, is_remote)
    fallback_config: Optional[ConfigDict] = None

    compression_opt = _compression_option(file_path)

    # Pre-check for header anomalies (local files only)
    # Skip early detection if user provided skip_rows
    suggested_config: Optional[ConfigDict] = None
    if skip_rows == 0 and not is_remote and isinstance(file_path, Path):
        suggested_config = _detect_header_anomaly(file_path)
        if suggested_config:
            logger.debug(f"Early detection suggests config: {suggested_config}")

    try:

        # If early detection found anomaly, try that config first
        if suggested_config:
            logger.debug("Trying early-detected config before standard sniffing...")
            try:
                delim = suggested_config["delim"]
                skip = suggested_config["skip"]
                # Use COUNT(*) instead of COPY TO /dev/null to avoid locking issues
                read_opts = (
                    f"delim='{delim}', skip={skip}, store_rejects=true, "
                    "ignore_errors=true, sample_size=-1, all_varchar=true"
                )
                if compression_opt:
                    read_opts += f", {compression_opt}"
                conn.execute(f"""
                    SELECT COUNT(*) FROM read_csv(
                        '{_sql_escape(file_path)}',
                        {read_opts}
                    )
                """).fetchall()
                fallback_config = suggested_config
                logger.debug("Early-detected config succeeded")
            except duckdb.Error as e:
                logger.debug(f"Early-detected config failed: {e}, trying standard sniffing")
                suggested_config = None  # Fall through to standard sniffing

        # Try standard automatic detection if early detection didn't work
        if not suggested_config:
            try:
                # Read CSV with store_rejects to capture malformed rows
                # Use all_varchar=true to avoid type inference failures
                # Add user-provided skip_rows if specified
                read_opts = "store_rejects=true, sample_size=-1, all_varchar=true"
                if compression_opt:
                    read_opts += f", {compression_opt}"
                if skip_rows > 0:
                    read_opts += f", skip={skip_rows}"
                    # Track that we used user-provided skip
                    fallback_config = {"delim": ",", "skip": skip_rows}

                # Use COUNT(*) instead of COPY TO /dev/null to avoid locking issues
                conn.execute(f"""
                    SELECT COUNT(*) FROM read_csv(
                        '{_sql_escape(file_path)}',
                        {read_opts}
                    )
                """).fetchall()
                logger.debug("Standard CSV sniffing succeeded")

            except duckdb.Error as e:
                error_msg = str(e)
                # Check if it's a dialect detection failure
                if "sniffing" in error_msg.lower() or "detect" in error_msg.lower():
                    logger.debug(
                        "Standard sniffing failed, trying fallback configurations and strict_mode=false..."
                    )

                    # Create fallback configs based on user-provided skip_rows
                    # If skip_rows > 0, use it; otherwise use predefined FALLBACK_CONFIGS
                    if skip_rows > 0:
                        # User provided skip_rows, try different delimiters with user's skip
                        fallback_configs: list[ConfigDict] = [
                            {"delim": delim, "skip": skip_rows}
                            for delim in COMMON_DELIMITERS
                        ]
                    else:
                        # Use predefined fallback configs
                        fallback_configs = FALLBACK_CONFIGS

                    # Try each fallback configuration
                    success = False
                    for config in fallback_configs:
                        logger.debug(f"Trying config: {config}")
                        if _try_read_csv_with_config(conn, file_path, config):
                            logger.debug(f"Fallback succeeded with config: {config}")
                            fallback_config = config
                            success = True

                            # Now do the actual validation with this config
                            # Use both store_rejects and ignore_errors to handle malformed rows
                            delim = config["delim"]
                            skip = config["skip"]
                            # Use COUNT(*) instead of COPY TO /dev/null to avoid locking issues
                            read_opts = (
                                f"delim='{delim}', skip={skip}, store_rejects=true, "
                                "ignore_errors=true, sample_size=-1, all_varchar=true"
                            )
                            if compression_opt:
                                read_opts += f", {compression_opt}"
                            conn.execute(f"""
                                SELECT COUNT(*) FROM read_csv(
                                    '{_sql_escape(file_path)}',
                                    {read_opts}
                                )
                            """).fetchall()
                            break

                    if not success:
                        # If delimiter fallbacks fail, try strict_mode=false
                        try:
                            strict_opts = "store_rejects=true, sample_size=-1, all_varchar=true"
                            if compression_opt:
                                strict_opts += f", {compression_opt}"
                            if skip_rows > 0:
                                strict_opts += f", skip={skip_rows}"
                            strict_opts += ", ignore_errors=true, strict_mode=false"

                            conn.execute(f"""
                                SELECT COUNT(*) FROM read_csv(
                                    '{_sql_escape(file_path)}',
                                    {strict_opts}
                                )
                            """).fetchall()
                            logger.debug("Strict mode disabled; sniffing succeeded")
                            if skip_rows > 0:
                                fallback_config = {
                                    "delim": ",",
                                    "skip": skip_rows,
                                    "strict_mode": False,
                                }
                            else:
                                fallback_config = {"strict_mode": False}
                        except duckdb.Error:
                            # No fallback worked, re-raise original error
                            raise
                else:
                    # Not a sniffing error, re-raise
                    raise

        # Export rejected rows to file
        conn.execute(f"COPY (FROM reject_errors) TO '{_sql_escape(reject_file)}'")

    finally:
        conn.close()

    # Check if there are rejected rows (more than just header)
    reject_count = _count_lines(reject_file)
    logger.debug(f"Reject file lines: {reject_count}")

    # Collect sample error types from reject file
    error_types = []
    if reject_count > 1:
        error_types = _get_error_types(reject_file)

    return reject_count, error_types, fallback_config


def normalize_csv(
    input_path: Union[Path, str],
    output_path: Path,
    delimiter: str = ",",
    normalize_names: bool = True,
    is_remote: bool = False,
    skip_rows: int = 0,
    fallback_config: Optional[ConfigDict] = None,
    reject_file: Optional[Path] = None,
    crlf: bool = False,
) -> Optional[ConfigDict]:
    """Normalize CSV file using DuckDB.

    Args:
        input_path: Path to input CSV file or URL string.
        output_path: Path for normalized output file.
        delimiter: Output field delimiter.
        normalize_names: If True, convert column names to snake_case.
        is_remote: True if input_path is a remote URL.
        skip_rows: Number of rows to skip at the beginning of the file (user-provided).
        fallback_config: Optional fallback configuration from validate_csv.
        reject_file: Optional path to write rejected rows (for fallback mode).
        crlf: If True, rows end with CRLF in the output (in-cell newlines kept).

    Returns:
        Fallback config used if different from input, None otherwise.
    """
    logger.debug(f"Normalizing CSV: {input_path} -> {output_path}")

    conn = _create_connection(input_path, is_remote)
    used_fallback_config: Optional[ConfigDict] = None

    compression_opt = _compression_option(input_path)

    try:
        # Build read options. ignore_errors mirrors validation (store_rejects
        # implies it): without it the sniffer sees the malformed rows and picks
        # a different dialect (e.g. a single column), or fails and triggers the
        # delimiter fallbacks on a file that is really comma-separated.
        read_opts = "sample_size=-1, all_varchar=true, ignore_errors=true"
        if compression_opt:
            read_opts += f", {compression_opt}"
        if normalize_names:
            read_opts += ", normalize_names=true"

        # Add user-provided skip_rows if specified (takes precedence over fallback)
        if skip_rows > 0:
            read_opts += f", skip={skip_rows}"
            logger.debug(f"Using user-provided skip_rows: {skip_rows}")
            # If validation discovered a non-comma delimiter via fallback_config,
            # preserve that delimiter while still honoring the user-provided skip_rows.
            if fallback_config:
                delim = fallback_config.get("delim")
                if delim and delim != ",":
                    read_opts += f", delim='{delim}'"
                    logger.debug(
                        "Using fallback delimiter with user-provided skip_rows: %s",
                        delim,
                    )
        # Add fallback config options if available and skip_rows not provided
        elif fallback_config:
            delim = fallback_config.get("delim")
            skip = fallback_config.get("skip")
            if delim is not None and skip is not None:
                read_opts += f", delim='{delim}', skip={skip}"
                logger.debug(f"Using fallback config: {fallback_config}")
            elif skip is not None:
                read_opts += f", skip={skip}"
                logger.debug("Using fallback skip_rows: %s", skip)

        # Apply strict_mode=false if requested by fallback config
        if fallback_config and fallback_config.get("strict_mode") is False:
            read_opts += ", strict_mode=false"

        copy_opts = _copy_options(delimiter, crlf)
        select_list = _select_list(normalize_names)

        # Try to normalize with current config
        try:
            query = f"""
                COPY (
                    SELECT {select_list} FROM read_csv('{_sql_escape(input_path)}', {read_opts})
                ) TO '{_sql_escape(output_path)}' ({copy_opts})
            """

            logger.debug(f"DuckDB query: {query}")
            conn.execute(query)

        except duckdb.Error as e:
            error_msg = str(e)
            # If not already using fallback and it's a sniffing error, try fallback
            if (
                not fallback_config
                and skip_rows == 0
                and (
                    "sniffing" in error_msg.lower()
                    or "detect" in error_msg.lower()
                )
            ):
                logger.debug(
                    "Normalization sniffing failed, trying fallback configurations and strict_mode=false..."
                )

                success = False
                for config in FALLBACK_CONFIGS:
                    logger.debug(f"Trying config: {config}")
                    if _try_read_csv_with_config(conn, input_path, config, all_varchar=True):
                        logger.debug(f"Fallback succeeded with config: {config}")

                        # Rebuild read options with fallback config
                        # Use both store_rejects and ignore_errors for malformed rows
                        delim = config["delim"]
                        skip = config["skip"]
                        read_opts = (
                            "sample_size=-1, all_varchar=true"
                            f"{', ' + compression_opt if compression_opt else ''}, "
                            f"delim='{delim}', skip={skip}"
                        )

                        # Add store_rejects and ignore_errors if reject_file provided
                        if reject_file:
                            read_opts += ", store_rejects=true, ignore_errors=true"
                        else:
                            # Without reject_file, just use ignore_errors
                            read_opts += ", ignore_errors=true"

                        if normalize_names:
                            read_opts += ", normalize_names=true"

                        query = f"""
                            COPY (
                                SELECT {select_list} FROM read_csv('{_sql_escape(input_path)}', {read_opts})
                            ) TO '{_sql_escape(output_path)}' ({copy_opts})
                        """

                        logger.debug(f"DuckDB query with fallback: {query}")
                        conn.execute(query)

                        # Export reject_errors if using store_rejects
                        if reject_file:
                            conn.execute(f"COPY (FROM reject_errors) TO '{_sql_escape(reject_file)}'")
                            logger.debug(f"Reject errors exported to: {reject_file}")

                        used_fallback_config = config
                        success = True
                        break

                if not success:
                    # Try strict_mode=false as last resort
                    try:
                        read_opts_strict = f"{read_opts}, strict_mode=false"
                        query = f"""
                            COPY (
                                SELECT {select_list} FROM read_csv('{_sql_escape(input_path)}', {read_opts_strict})
                            ) TO '{_sql_escape(output_path)}' ({copy_opts})
                        """
                        logger.debug(f"DuckDB query with strict_mode=false: {query}")
                        conn.execute(query)
                        used_fallback_config = {"strict_mode": False}
                    except duckdb.Error:
                        raise
            else:
                raise

    finally:
        conn.close()

    logger.debug(f"Normalized file written to: {output_path}")

    return used_fallback_config


def _count_lines(file_path: Path) -> int:
    """Count CSV records in a reject file, header included.

    Records, not physical lines: ``csv_line`` can hold a line break
    (CRLF input), and a quoted field spanning two lines is one record.

    Args:
        file_path: Path to file.

    Returns:
        Number of records including the header, or 0 if file doesn't exist.
    """
    if not file_path.exists():
        return 0

    with open(file_path, encoding="utf-8", errors="replace", newline="") as f:
        return sum(1 for _ in csv.reader(f))


def _try_read_csv_with_config(
    conn: duckdb.DuckDBPyConnection,
    file_path: Union[Path, str],
    config: ConfigDict,
    all_varchar: bool = True,
) -> bool:
    """Try to read CSV with specific configuration.

    Args:
        conn: DuckDB connection.
        file_path: Path to CSV file or URL string.
        config: Configuration dict with 'delim' and 'skip' keys.
        all_varchar: If True, read all columns as varchar.

    Returns:
        True if configuration works and has multiple columns, False otherwise.
    """
    try:
        _ensure_zipfs_extension(conn, file_path)
        delim = config["delim"]
        skip = config["skip"]

        read_opts = f"delim='{delim}', skip={skip}, sample_size=-1, ignore_errors=true"
        compression_opt = _compression_option(file_path)
        if compression_opt:
            read_opts += f", {compression_opt}"
        if all_varchar:
            read_opts += ", all_varchar=true"

        # Try to read and verify it has multiple columns
        # Use ignore_errors to handle potential malformed rows during testing
        result = conn.execute(
            f"SELECT * FROM read_csv('{_sql_escape(file_path)}', {read_opts}) LIMIT 1"
        ).fetchall()

        # Check we got at least one row with multiple columns
        if result and len(result) > 0:
            row = result[0]
            # Require at least 2 columns to consider it valid
            if len(row) >= 2:
                return True

        return False
    except (duckdb.Error, OSError):
        return False


def _detect_header_anomaly(
    file_path: Path, num_lines: int = 5
) -> Optional[ConfigDict]:
    """Detect if first line has anomalous separator pattern.

    Analyzes the first N lines to detect if line 1 has a significantly
    different separator pattern compared to lines 2-N. This helps catch
    files with title rows that DuckDB's sampling might miss. Quoted fields
    are blanked first: delimiters and line breaks inside them do not count.

    Args:
        file_path: Path to CSV file.
        num_lines: Number of lines to analyze (default: 5).

    Returns:
        Suggested config dict with 'delim' and 'skip' if anomaly detected,
        None otherwise.
    """
    try:
        opener = gzip.open if file_path.suffix.lower() == ".gz" else open
        with opener(file_path, "rt", encoding="utf-8", errors="ignore") as f:
            sample = f.read(_ANOMALY_SAMPLE_CHARS)
        lines = _QUOTED_FIELD.sub('""', sample).split("\n")[:num_lines]

        # Filter out empty lines
        lines = [line for line in lines if line.strip()]
        if len(lines) < 3:
            # Not enough lines to detect pattern
            return None

        # Count each delimiter type per line
        separator_counts = []
        for line in lines:
            counts = {}
            for delim in COMMON_DELIMITERS:
                counts[delim] = line.count(delim)
            separator_counts.append(counts)

        # Analyze lines 2-N to find dominant delimiter pattern
        if len(separator_counts) < 2:
            return None

        data_lines = separator_counts[1:]  # Skip first line for analysis
        header_counts = separator_counts[0]

        # Prefer delimiters that are consistent across data lines.
        # This avoids false positives from decimal commas.
        consistent_candidates = []
        for delim in COMMON_DELIMITERS:
            count_list = [line[delim] for line in data_lines]
            if not count_list:
                continue
            if min(count_list) == max(count_list) and count_list[0] > 0:
                header_match = header_counts.get(delim, 0)
                consistent_candidates.append((header_match, count_list[0], delim))

        if consistent_candidates:
            # Prefer the delimiter that also appears in the header.
            # Tie-break on higher consistent count.
            consistent_candidates.sort(reverse=True)
            dominant_delim = consistent_candidates[0][2]
        else:
            # Fall back to delimiter with most occurrences in data lines
            delimiter_totals = {delim: 0 for delim in COMMON_DELIMITERS}
            for counts in data_lines:
                for delim, count in counts.items():
                    delimiter_totals[delim] += count

            dominant_delim = max(delimiter_totals.items(), key=lambda x: x[1])[0]

            # Skip if no clear delimiter in data lines
            if delimiter_totals[dominant_delim] == 0:
                return None

        data_counts = [counts[dominant_delim] for counts in data_lines]
        if not data_counts:
            return None

        # Average count in data lines
        avg_data_count = sum(data_counts) / len(data_counts)

        # Check first line
        first_line_count = separator_counts[0][dominant_delim]

        # Anomaly if first line has significantly fewer delimiters
        # Threshold: less than 50% of average in data lines
        if avg_data_count > 0 and first_line_count < (avg_data_count * 0.5):
            logger.debug(
                f"Header anomaly detected: line 1 has {first_line_count} '{dominant_delim}', "
                f"data lines average {avg_data_count:.1f}"
            )
            return {"delim": dominant_delim, "skip": 1}

        return None

    except (OSError, EOFError, zlib.error) as e:
        logger.debug(f"Header anomaly detection failed: {e}")
        return None


def _get_error_types(reject_file: Path) -> list[str]:
    """Extract sample error types from reject file.

    Args:
        reject_file: Path to reject_errors.csv file.

    Returns:
        List of up to 3 unique error reasons.
    """
    if not reject_file.exists():
        return []

    error_types: set[str] = set()
    try:
        with open(reject_file, encoding="utf-8", errors="replace", newline="") as f:
            reader = csv.reader(f)
            next(reader, None)  # header
            for parts in reader:
                # Error message is in the last column
                if parts:
                    error_reason = parts[-1].strip()
                    if error_reason and error_reason != "error":
                        error_types.add(error_reason)
                        if len(error_types) >= 3:
                            break
    except (OSError, UnicodeDecodeError) as e:
        logger.warning(f"Failed to extract error types: {e}")
        return []

    return list(error_types)[:3]
