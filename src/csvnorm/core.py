"""Core processing logic for csvnorm."""

import codecs
import errno
import gzip
import logging
import os
import shutil
import sys
import tempfile
import urllib.error
import uuid
import zipfile
from urllib.parse import urlparse
from pathlib import Path
from typing import Any, Optional, Union

import duckdb
from rich.console import Console
from rich.markup import escape
from rich.progress import Progress, SpinnerColumn, TextColumn, TaskID

from csvnorm.encoding import (
    check_decodes,
    convert_to_utf8,
    detect_and_convert,
    needs_conversion,
)
from csvnorm.mojibake import find_mojibake_examples, repair_file
from csvnorm.ui import (
    show_error_panel,
    show_success_table,
    show_validation_error_panel,
    show_warning_panel,
)
from csvnorm.utils import (
    download_url_to_file,
    get_column_count,
    get_row_count,
    has_crlf_line_endings,
    is_gzip_path,
    is_url,
    is_zip_file,
    is_zip_path,
    resolve_zip_csv_entry,
    validate_delimiter,
    validate_url,
)
from csvnorm.validation import normalize_csv, validate_csv

logger = logging.getLogger("csvnorm")
console = Console()

# Exit codes, grep style: 0 clean, 1 rows rejected (output still written
# unless --strict), 2 csvnorm could not complete (usage or fatal error)
EXIT_OK = 0
EXIT_INVALID = 1
EXIT_ERROR = 2

DISK_FULL_MESSAGE = (
    "No space left on device\n\n"
    "Free some space on the output disk or on the temp disk "
    "(or set TMPDIR to another disk), then retry."
)


def _is_disk_full(exc: BaseException) -> bool:
    """True if the error means the disk is full (Python or DuckDB)."""
    if isinstance(exc, OSError):
        return exc.errno == errno.ENOSPC
    if isinstance(exc, duckdb.Error):
        message = str(exc)
        return '"errno":"28"' in message or "No space left" in message
    return False


def _warn_if_low_disk_space(
    input_path: Path, temp_dir: Path, output_dir: Optional[Path], may_convert: bool
) -> None:
    """Warn, without stopping, when free space looks too small for this run.

    Estimates: twice the input for the UTF-8 copy in the temp dir (when a
    conversion may be needed) and twice the input for the output. In stdout
    mode the caller passes the temp dir as ``output_dir``; with ``--check``
    nothing is written and ``output_dir`` is None.
    Needs on the same filesystem are added up. Any error while checking is
    ignored: the real run reports it.
    """
    try:
        _check_disk_space(input_path, temp_dir, output_dir, may_convert)
    except OSError as e:
        logger.debug(f"Disk space check skipped: {e}")


def _check_disk_space(
    input_path: Path, temp_dir: Path, output_dir: Optional[Path], may_convert: bool
) -> None:
    size = input_path.stat().st_size
    needs: dict[int, tuple[Path, int]] = {}

    def add(directory: Path, amount: int) -> None:
        dev = os.stat(directory).st_dev
        path, total = needs.get(dev, (directory, 0))
        needs[dev] = (path, total + amount)

    if may_convert:
        add(temp_dir, 2 * size)
    if output_dir is not None:
        add(output_dir, 2 * size)

    for directory, need in needs.values():
        free = shutil.disk_usage(directory).free
        if free < need:
            show_warning_panel(
                f"Low disk space: about {need >> 20} MiB needed, "
                f"{free >> 20} MiB free in {directory}"
            )


def _may_need_conversion(input_path: Path) -> bool:
    """True if the first 64 KiB contain a non-ASCII byte (or cannot be read)."""
    try:
        with open(input_path, "rb") as f:
            return not f.read(64 * 2**10).isascii()
    except OSError:
        return True


def _resolve_input_path(
    input_file: str, output_file: Optional[Path]
) -> tuple[Union[str, Path], bool]:
    """Validate input and return input path plus remote flag."""
    is_remote = is_url(input_file)

    if is_remote:
        try:
            validate_url(input_file)
        except ValueError as e:
            show_error_panel(str(e))
            raise
        return input_file, True

    file_path = Path(input_file)
    if not file_path.exists():
        show_error_panel(
            f"Input file not found\n{file_path}\n\n"
            f"Check the path (relative paths start from {Path.cwd()}); "
            "use - to read from stdin."
        )
        raise FileNotFoundError(str(file_path))

    if not file_path.is_file():
        show_error_panel(f"Not a file\n{file_path}\n\nPass the path of a CSV file, not a directory.")
        raise IsADirectoryError(str(file_path))

    if output_file is not None:
        input_absolute = file_path.resolve()
        output_absolute = output_file.resolve()
        if input_absolute == output_absolute:
            show_error_panel(
                "Cannot overwrite input file\n\n"
                f"Input:  {input_file}\n"
                f"Output: {output_file}\n\n"
                "Use -o to specify a different output path."
            )
            raise ValueError("Output path matches input path")

    return file_path, False


def _setup_output_paths(
    output_file: Optional[Path],
    force: bool,
    temp_dir: Path,
) -> tuple[Path, Path, Path, Optional[Path]]:
    """Determine output, reject, temp UTF-8 and staged output paths.

    The staged output (file mode only) sits next to the final output, so the
    final step is an atomic rename on the same filesystem.
    """
    if output_file is None:
        # Stdout mode: reject file in the system temp dir, unique per run, so it
        # does not clutter the working directory; its path is shown on stderr
        actual_output_file = temp_dir / "output.csv"
        reject_file = (
            Path(tempfile.gettempdir())
            / f"csvnorm_reject_errors_{uuid.uuid4().hex[:8]}.csv"
        )
        temp_utf8_file = temp_dir / "utf8.csv"
        return actual_output_file, reject_file, temp_utf8_file, None

    output_dir = output_file.parent
    actual_output_file = output_file
    reject_file = output_dir / f"{output_file.stem}_reject_errors.csv"
    temp_utf8_file = temp_dir / f"{output_file.stem}_utf8.csv"

    if output_file.exists() and not force:
        show_error_panel(
            f"Output file already exists\n{output_file}\n\n"
            "Use --force to overwrite it, or choose another path with -o."
        )
        raise FileExistsError(str(output_file))

    if reject_file.exists():
        reject_file.unlink()

    partial_output = output_dir / f".{output_file.name}.csvnorm-partial"
    return actual_output_file, reject_file, temp_utf8_file, partial_output


def _download_remote_if_needed(
    input_file: str,
    input_path: Union[str, Path],
    is_remote: bool,
    download_remote: bool,
    temp_dir: Path,
    temp_files: list[Path],
) -> tuple[Union[str, Path], bool]:
    """Download remote file to a local temp path for processing."""
    if not is_remote:
        return input_path, is_remote

    if download_remote:
        show_warning_panel(
            "--download-remote is now the default for URLs and can be omitted."
        )

    try:
        parsed_suffix = Path(urlparse(input_file).path).suffix.lower()
        suffix = parsed_suffix if parsed_suffix else ".csv"
        download_path = temp_dir / f"remote_download{suffix}"
        download_url_to_file(input_file, download_path)
    except (OSError, urllib.error.URLError) as e:
        show_error_panel(
            f"Failed to download remote file\n{e}\n\n"
            "Check the URL and the network, or download the file and pass the local path."
        )
        raise

    temp_files.append(download_path)
    return download_path, False


def _extract_single_csv_from_zip(zip_path: Path, temp_dir: Path) -> Path:
    """Extract the single CSV entry from a zip archive into temp_dir."""
    try:
        csv_entry = resolve_zip_csv_entry(zip_path)
    except ValueError as e:
        raise ValueError(
            "The downloaded file is a ZIP archive and does not contain a single CSV.\n\n"
            f"ZIP: {zip_path}\n\n"
            "Please extract the desired CSV file and run csvnorm on that file."
        ) from e
    safe_name = Path(csv_entry).name
    output_path = temp_dir / safe_name
    with zipfile.ZipFile(zip_path) as archive:
        with archive.open(csv_entry) as source, open(output_path, "wb") as target:
            shutil.copyfileobj(source, target)
    return output_path


def _handle_local_encoding(
    file_input_path: Path,
    temp_utf8_file: Path,
    progress: Progress,
    task: TaskID,
    temp_files: list[Path],
    declared: Optional[str] = None,
) -> tuple[Union[str, Path], str]:
    """Detect encoding and convert to UTF-8 if needed.

    With ``declared`` set, detection is skipped: the file is converted from
    that encoding, or only checked when it is UTF-8 or ASCII.
    """
    if declared:
        return _handle_declared_encoding(
            file_input_path, temp_utf8_file, progress, task, temp_files, declared
        )

    progress.update(task, description="[cyan]Detecting encoding...")

    def on_detected(encoding: str) -> None:
        logger.debug(f"Detected encoding: {encoding}")
        progress.update(
            task, description=f"[green]✓[/green] Detected encoding: {encoding}"
        )
        if needs_conversion(encoding):
            progress.update(
                task,
                description=f"[cyan]Converting from {encoding} to UTF-8...",
            )

    encoding = detect_and_convert(file_input_path, temp_utf8_file, on_detected)

    working_file: Union[str, Path] = file_input_path
    if needs_conversion(encoding):
        working_file = temp_utf8_file
        temp_files.append(temp_utf8_file)
        progress.update(task, description="[green]✓[/green] Converted to UTF-8")
    else:
        note = (
            "ASCII is UTF-8 compatible; no conversion needed"
            if encoding == "ascii"
            else "UTF-8; no conversion needed"
        )
        progress.update(
            task,
            description=f"[green]✓[/green] Encoding: {encoding} ({note})",
        )

    return working_file, encoding


def _handle_declared_encoding(
    file_input_path: Path,
    temp_utf8_file: Path,
    progress: Progress,
    task: TaskID,
    temp_files: list[Path],
    declared: str,
) -> tuple[Union[str, Path], str]:
    """Convert from the declared encoding, with no fallback to detection."""
    if not needs_conversion(codecs.lookup(declared).name):
        progress.update(task, description=f"[cyan]Checking {declared} input...")
        check_decodes(file_input_path, declared)
        progress.update(
            task, description=f"[green]✓[/green] Encoding: {declared} (declared)"
        )
        return file_input_path, declared

    progress.update(
        task, description=f"[cyan]Converting from {declared} to UTF-8 (declared)..."
    )
    convert_to_utf8(file_input_path, temp_utf8_file, declared)
    temp_files.append(temp_utf8_file)
    progress.update(
        task, description=f"[green]✓[/green] Converted from {declared} (declared)"
    )
    return temp_utf8_file, declared


def _gunzip_to_temp(gz_path: Path, temp_dir: Path) -> Path:
    """Decompress a gzip file into ``temp_dir``, in chunks."""
    output_path = temp_dir / (gz_path.stem or "input.csv")
    with gzip.open(gz_path, "rb") as source, open(output_path, "wb") as target:
        shutil.copyfileobj(source, target, 4 * 1024 * 1024)
    return output_path


def _handle_mojibake_if_needed(
    working_file: Union[str, Path],
    temp_dir: Path,
    fix_mojibake_sample: Optional[int],
    progress: Progress,
    task: TaskID,
    temp_files: list[Path],
) -> tuple[bool, Union[str, Path]]:
    """Optionally repair mojibake in local files."""
    if fix_mojibake_sample is None:
        return False, working_file

    if not isinstance(working_file, Path):
        logger.debug("Skipping mojibake check for non-local input.")
        return False, working_file

    progress.update(task, description="[cyan]Checking mojibake...")
    sample_size = fix_mojibake_sample
    repaired_path = temp_dir / "mojibake_fixed.csv"
    mojibake_repaired, working_file = repair_file(
        working_file, repaired_path, sample_size
    )
    if mojibake_repaired:
        temp_files.append(repaired_path)
        progress.update(
            task, description="[green]✓[/green] Mojibake repaired (ftfy)"
        )
    else:
        progress.update(task, description="[green]✓[/green] Mojibake check: clean")

    return mojibake_repaired, working_file


def _warn_if_mojibake(path: Path, converted: bool, progress: Progress) -> None:
    """Warn that the text looks garbled, with a few examples."""
    examples = find_mojibake_examples(path)
    if not examples:
        return
    message = (
        f"Some text looks garbled (mojibake), for example: {escape(', '.join(examples))}\n"
        "Use --fix-mojibake to repair it."
    )
    if converted:
        message += (
            "\nIf the detected encoding is wrong, declare the right one with -e instead."
        )
    progress.stop()
    show_warning_panel(message)
    progress.start()


def _validate_csv_with_http_handling(
    working_file: Union[str, Path],
    reject_file: Path,
    is_remote: bool,
    skip_rows: int,
    input_file: str,
    progress: Progress,
    task: TaskID,
) -> tuple[int, list[str], Optional[dict[str, Union[str, int]]]]:
    """Run validation with HTTP error handling."""
    progress.update(task, description="[cyan]Validating CSV...")
    logger.debug("Validating CSV with DuckDB...")

    try:
        return validate_csv(
            working_file, reject_file, is_remote=is_remote, skip_rows=skip_rows
        )
    except duckdb.Error as e:
        progress.stop()
        error_msg = str(e)

        if _is_disk_full(e):
            show_error_panel(DISK_FULL_MESSAGE)
            raise

        if "zipfs" in error_msg.lower():
            show_error_panel(
                "Failed to load DuckDB zipfs extension for zip input\n\n"
                f"{error_msg}\n\n"
                "Install/upgrade DuckDB or extract the zip locally and retry."
            )
            raise

        if "HTTP Error" in error_msg or "HTTPException" in error_msg:
            if "ETag on reading file" in error_msg:
                show_error_panel(
                    "Remote file changed during read (ETag mismatch)\n\n"
                    f"URL: [cyan]{input_file}[/cyan]\n\n"
                    "Try again later or download the file manually."
                )
                raise
            if "404" in error_msg:
                show_error_panel(
                    "Remote CSV file not found (HTTP 404)\n\n"
                    f"URL: [cyan]{input_file}[/cyan]\n\n"
                    "Please check the URL is correct."
                )
            elif "401" in error_msg or "403" in error_msg:
                show_error_panel(
                    "Authentication required (HTTP 401/403)\n\n"
                    f"URL: [cyan]{input_file}[/cyan]\n\n"
                    "This tool only supports public URLs without authentication.\n"
                    "Please download the file manually first."
                )
            elif (
                "timeout" in error_msg.lower() or "timed out" in error_msg.lower()
            ):
                show_error_panel(
                    "HTTP request timeout (30 seconds)\n\n"
                    f"URL: [cyan]{input_file}[/cyan]\n\n"
                    "The remote server took too long to respond.\n"
                    "Try again later or download the file manually."
                )
            elif "range" in error_msg.lower():
                show_error_panel(
                    "Remote server does not support HTTP range requests\n\n"
                    f"URL: [cyan]{input_file}[/cyan]\n\n"
                    "Please download the file locally and run csvnorm on the file."
                )
            else:
                show_error_panel(f"HTTP request failed\n\n{error_msg}")
            raise

        # Non-HTTP DuckDB errors: surface the real error instead of failing silently.
        show_error_panel(f"Validation failed\n\n{error_msg}")
        raise


def _normalize_and_refresh_errors(
    working_file: Union[str, Path],
    actual_output_file: Path,
    delimiter: str,
    keep_names: bool,
    is_remote: bool,
    skip_rows: int,
    fallback_config: Optional[dict[str, Union[str, int]]],
    reject_file: Path,
    reject_count: int,
    error_types: list[str],
    *,
    crlf: bool = False,
) -> tuple[Optional[dict[str, Union[str, int]]], int, list[str], bool]:
    """Normalize CSV and update reject counts if fallback differs."""
    used_fallback = normalize_csv(
        input_path=working_file,
        output_path=actual_output_file,
        delimiter=delimiter,
        normalize_names=not keep_names,
        is_remote=is_remote,
        skip_rows=skip_rows,
        fallback_config=fallback_config,
        reject_file=reject_file,
        crlf=crlf,
    )

    has_validation_errors = reject_count > 1
    if used_fallback and used_fallback != fallback_config:
        from csvnorm.validation import _count_lines, _get_error_types

        reject_count = _count_lines(reject_file)
        has_validation_errors = reject_count > 1
        if has_validation_errors:

            error_types = _get_error_types(reject_file)

    return used_fallback, reject_count, error_types, has_validation_errors


def _emit_stdout_output(
    actual_output_file: Path,
    has_validation_errors: bool,
    reject_count: int,
    reject_file: Path,
    summary: Optional[dict[str, Any]] = None,
) -> int:
    """Write output to stdout and emit validation warnings if needed."""
    try:
        # newline="" keeps bare CRs inside quoted fields
        with open(actual_output_file, "r", encoding="utf-8", newline="") as f:
            sys.stdout.write(f.read())
    except BrokenPipeError:
        return 0

    if summary:
        stderr_console = Console(stderr=True)
        show_success_table(
            input_file=summary["input_file"],
            output_file=summary["output_file"],
            encoding=summary["encoding"],
            is_remote=summary["is_remote"],
            mojibake_repaired=summary["mojibake_repaired"],
            row_count=summary["row_count"],
            column_count=summary["column_count"],
            input_size=summary["input_size"],
            output_size=summary["output_size"],
            delimiter=summary["delimiter"],
            keep_names=summary["keep_names"],
            output_display=summary["output_display"],
            out_console=stderr_console,
            reject_count=summary.get("reject_count", 0),
            declared=summary.get("declared", False),
        )

    # Return exit code 1 if validation errors occurred (warning already shown before output)
    return EXIT_INVALID if has_validation_errors else EXIT_OK


def _cleanup_temp_artifacts(
    use_stdout: bool, reject_file: Path, temp_files: list[Path]
) -> None:
    """Cleanup temp files and prune empty reject files."""
    if use_stdout and reject_file.exists():
        with open(reject_file, "rb") as f:
            line_count = sum(1 for _ in f)
        if line_count <= 1:
            reject_file.unlink()

    for temp_path in temp_files:
        if temp_path.exists():
            logger.debug(f"Removing temp path: {temp_path}")
            if temp_path.is_dir():
                if use_stdout and reject_file.exists() and reject_file.parent == temp_path:
                    for item in temp_path.iterdir():
                        if item != reject_file:
                            if item.is_dir():
                                shutil.rmtree(item)
                            else:
                                item.unlink()
                else:
                    shutil.rmtree(temp_path)
            else:
                temp_path.unlink()

    if not use_stdout and reject_file.exists():
        with open(reject_file, "rb") as f:
            line_count = sum(1 for _ in f)
        if line_count <= 1:
            logger.debug(f"Removing empty reject file: {reject_file}")
            reject_file.unlink()


def _prepare_working_file(
    input_path: Union[str, Path],
    is_remote: bool,
    compressed_type: Optional[str],
    compressed_input_path: Union[str, Path],
    temp_utf8_file: Path,
    temp_dir: Path,
    fix_mojibake_sample: Optional[int],
    check_only: bool,
    progress: Progress,
    task: TaskID,
    temp_files: list[Path],
    declared: Optional[str] = None,
) -> Optional[tuple[Union[str, Path], str, bool]]:
    """Resolve encoding and apply mojibake repair.

    Returns:
        Tuple of (working_file, encoding, mojibake_repaired) on success,
        None on error (error panel already shown).
    """
    if is_remote:
        progress.update(
            task,
            description="[green]✓[/green] Remote URL (encoding handled by DuckDB)",
        )
        return input_path, "remote", False

    if compressed_type:
        progress.update(
            task,
            description=(
                f"[green]✓[/green] {compressed_type.upper()} input "
                "(encoding handled by DuckDB)"
            ),
        )
        if fix_mojibake_sample is None:
            _warn_if_mojibake(Path(compressed_input_path), False, progress)
        return compressed_input_path, compressed_type, False

    file_input_path = input_path
    assert isinstance(file_input_path, Path)

    try:
        working_file, encoding = _handle_local_encoding(
            file_input_path, temp_utf8_file, progress, task, temp_files,
            declared,
        )
    except (UnicodeDecodeError, LookupError) as e:
        progress.stop()
        detail = str(e)
        offset = getattr(e, "file_offset", None)
        if isinstance(e, UnicodeDecodeError) and offset is not None:
            bad = e.object[e.start:e.start + 1].hex().upper()
            name = getattr(e, "source_encoding", e.encoding)
            detail = f"{name} cannot decode byte 0x{bad} at file offset {offset}"
            if declared:
                detail += (
                    "\nCheck the declared encoding, or run without --encoding "
                    "to detect it automatically."
                )
        show_error_panel(f"Encoding conversion failed\n{detail}")
        return None
    except OSError as e:
        progress.stop()
        if _is_disk_full(e):
            show_error_panel(DISK_FULL_MESSAGE)
        else:
            show_error_panel(f"File error during encoding conversion\n{e}")
        return None
    except ValueError as e:
        progress.stop()
        show_error_panel(str(e))
        return None

    if fix_mojibake_sample is None and encoding != "ascii":
        converted = declared is None and needs_conversion(encoding)
        _warn_if_mojibake(Path(working_file), converted, progress)

    mojibake_repaired = False
    if not check_only:
        try:
            mojibake_repaired, working_file = _handle_mojibake_if_needed(
                working_file, temp_dir, fix_mojibake_sample,
                progress, task, temp_files,
            )
        except (OSError, UnicodeDecodeError, ValueError) as e:
            progress.stop()
            show_error_panel(f"Mojibake repair failed\n{e}")
            return None

    return working_file, encoding, mojibake_repaired


def _handle_post_validation(
    has_validation_errors: bool,
    reject_count: int,
    error_types: list[str],
    fallback_config: Optional[dict[str, Union[str, int]]],
    check_only: bool,
    strict: bool,
    use_stdout: bool,
    reject_file: Path,
    progress: Progress,
    quiet: bool = False,
) -> Optional[int]:
    """Handle post-validation logic: check-only, strict, permissive warnings.

    Returns:
        Exit code if processing should stop, None to continue.
    """
    if fallback_config and fallback_config.get("strict_mode") is False:
        progress.stop()
        show_warning_panel(
            "Parsing in permissive mode (strict_mode=false).\n"
            "Malformed rows may be skipped and recorded in the reject file.",
            title="Permissive Parsing",
        )
        progress.start()

    if check_only:
        progress.stop()
        stderr_console = Console(stderr=True)
        if has_validation_errors:
            stderr_console.print(
                f"[red]✗ Invalid CSV:[/red] {reject_count - 1} rows rejected",
                style="red",
            )
            if error_types:
                stderr_console.print("[yellow]Error types:[/yellow]")
                for error_type in error_types[:3]:
                    stderr_console.print(f"  • {error_type}")
            stderr_console.print(f"Details: {reject_file}", soft_wrap=True)
        elif not quiet:
            stderr_console.print("[green]✓ Valid CSV[/green]")
        return EXIT_INVALID if has_validation_errors else EXIT_OK

    if has_validation_errors and (use_stdout or strict):
        progress.stop()
        stderr_console = Console(stderr=True)
        show_validation_error_panel(reject_count, error_types, reject_file, stderr_console)
        if strict:
            return EXIT_INVALID
        progress.start()
    elif has_validation_errors:
        progress.stop()

    return None


def _warn_if_lines_skipped(
    config: Optional[dict[str, Union[str, int]]], progress: Progress
) -> None:
    """Say that lines above the header were left out, if a fallback did it."""
    skipped = int(config.get("skip", 0)) if config else 0
    if not skipped:
        return
    if skipped == 1:
        message = "First line skipped: it looks like a title, not the header."
    else:
        message = f"First {skipped} lines skipped: they look like a title, not the header."
    progress.stop()
    show_warning_panel(message)
    progress.start()


def _compute_and_show_output(
    input_file: str,
    local_input_path: Optional[Path],
    working_file: Union[str, Path],
    actual_output_file: Path,
    encoding: str,
    is_remote: bool,
    mojibake_repaired: bool,
    delimiter: str,
    keep_names: bool,
    use_stdout: bool,
    has_validation_errors: bool,
    reject_count: int,
    error_types: list[str],
    reject_file: Path,
    declared: bool = False,
    quiet: bool = False,
) -> int:
    """Compute statistics and display output for stdout or file mode.

    Returns:
        Exit code: 0 for success, 1 for validation errors.
    """
    if quiet:
        if use_stdout:
            return _emit_stdout_output(
                actual_output_file, has_validation_errors, reject_count, reject_file
            )
        if has_validation_errors:
            show_validation_error_panel(reject_count, error_types, reject_file)
            return EXIT_INVALID
        return EXIT_OK

    if local_input_path and local_input_path.exists():
        input_size = local_input_path.stat().st_size
    else:
        input_size = (
            working_file.stat().st_size if isinstance(working_file, Path) else 0
        )
    output_size = actual_output_file.stat().st_size
    row_count = get_row_count(actual_output_file, delimiter)
    column_count = get_column_count(actual_output_file, delimiter)

    if use_stdout:
        summary = {
            "input_file": input_file,
            "output_file": actual_output_file,
            "encoding": encoding,
            "is_remote": is_remote,
            "mojibake_repaired": mojibake_repaired,
            "row_count": row_count,
            "column_count": column_count,
            "input_size": input_size,
            "output_size": output_size,
            "delimiter": delimiter,
            "keep_names": keep_names,
            "output_display": "stdout",
            "reject_count": reject_count - 1 if has_validation_errors else 0,
            "declared": declared,
        }
        return _emit_stdout_output(
            actual_output_file,
            has_validation_errors,
            reject_count,
            reject_file,
            summary,
        )

    show_success_table(
        input_file=input_file,
        output_file=actual_output_file,
        encoding=encoding,
        is_remote=is_remote,
        mojibake_repaired=mojibake_repaired,
        row_count=row_count,
        column_count=column_count,
        input_size=input_size,
        output_size=output_size,
        delimiter=delimiter,
        keep_names=keep_names,
        reject_count=reject_count - 1 if has_validation_errors else 0,
        declared=declared,
    )

    if has_validation_errors:
        show_validation_error_panel(reject_count, error_types, reject_file)
        return EXIT_INVALID

    return 0


def process_csv(
    input_file: str,
    output_file: Optional[Path],
    force: bool = False,
    keep_names: bool = False,
    delimiter: str = ",",
    skip_rows: int = 0,
    verbose: bool = False,
    fix_mojibake_sample: Optional[int] = None,
    download_remote: bool = False,
    strict: bool = False,
    check_only: bool = False,
    encoding: Optional[str] = None,
    quiet: bool = False,
) -> int:
    """Main CSV processing pipeline.

    Args:
        input_file: Path to input CSV file or HTTP/HTTPS URL.
        output_file: Full path for output file, or None for stdout.
        force: If True, overwrite existing output files (only when output_file is specified).
        keep_names: If True, keep original column names.
        delimiter: Output field delimiter.
        skip_rows: Number of rows to skip at the beginning of the file.
        verbose: If True, enable debug logging, and the summary also in stdout mode.
        fix_mojibake_sample: Sample size for mojibake detection, None to disable.
        strict: If True, exit with error code 1 if validation errors occur.
        check_only: If True, only validate CSV without processing or normalizing.
        encoding: Declared input encoding (Python codec name); skips detection.
        quiet: If True, no progress or summary; warnings and errors are still shown.

    Returns:
        Exit code: 0 for success, 1 for error.
    """
    use_stdout = output_file is None
    # On stderr the spinner and the summary would land on the terminal, over the
    # data or over the program that reads the pipe
    if use_stdout and not check_only and not verbose:
        quiet = True
    stdin_temp_file: Optional[Path] = None

    if fix_mojibake_sample is not None and fix_mojibake_sample < 0:
        show_error_panel("--fix-mojibake must be non-negative (use 0 to force repair)")
        return EXIT_ERROR

    # Handle stdin input (csvnorm -)
    if input_file == "-":
        if sys.stdin.isatty():
            show_error_panel("No input data on stdin\n\nUsage: cat data.csv | csvnorm -")
            return EXIT_ERROR
        stdin_data = sys.stdin.buffer.read()
        stdin_temp_dir = Path(tempfile.mkdtemp(prefix="csvnorm_stdin_"))
        stdin_temp_file = stdin_temp_dir / "stdin_input.csv"
        stdin_temp_file.write_bytes(stdin_data)
        input_path: Union[str, Path] = stdin_temp_file
        is_remote = False
    else:
        try:
            input_path, is_remote = _resolve_input_path(input_file, output_file)
        except (ValueError, FileNotFoundError, IsADirectoryError):
            return EXIT_ERROR

    try:
        validate_delimiter(delimiter)
    except ValueError as e:
        show_error_panel(str(e))
        return EXIT_ERROR

    # Setup paths
    temp_dir = Path(tempfile.mkdtemp(prefix="csvnorm_"))

    try:
        actual_output_file, reject_file, temp_utf8_file, partial_output = _setup_output_paths(
            output_file, force, temp_dir
        )
    except FileExistsError:
        return EXIT_ERROR

    temp_files: list[Path] = [temp_dir]
    if stdin_temp_file is not None:
        temp_files.append(stdin_temp_file.parent)

    declared_encoding = encoding is not None
    compressed_type: Optional[str] = None
    compressed_input_path: Union[str, Path] = input_path

    if stdin_temp_file is not None:
        # Stdin input: skip remote download and compressed detection
        local_input_path: Optional[Path] = None
    else:
        try:
            input_path, is_remote = _download_remote_if_needed(
                input_file, input_path, is_remote, download_remote, temp_dir, temp_files,
            )
        except (OSError, urllib.error.URLError):
            return EXIT_ERROR

        # Handle compressed input
        compressed_input_path = input_path
        local_input_path = input_path if isinstance(input_path, Path) else None
        if local_input_path:
            try:
                if is_zip_path(local_input_path) or is_zip_file(local_input_path):
                    extracted_path = _extract_single_csv_from_zip(local_input_path, temp_dir)
                    input_path = extracted_path
                    local_input_path = extracted_path
                    temp_files.append(extracted_path)
                elif is_gzip_path(local_input_path) and (
                    encoding or fix_mojibake_sample is not None
                ):
                    # A declared encoding or a mojibake repair need the text:
                    # DuckDB would read the gzip as it is, as UTF-8
                    gunzipped = _gunzip_to_temp(local_input_path, temp_dir)
                    temp_files.append(gunzipped)
                    input_path = gunzipped
                    local_input_path = gunzipped
                elif is_gzip_path(local_input_path):
                    compressed_type = "gzip"
            except (OSError, EOFError) as e:
                if _is_disk_full(e):
                    show_error_panel(DISK_FULL_MESSAGE)
                else:
                    show_error_panel(f"Cannot read compressed input\n{e}")
                return EXIT_ERROR
            except ValueError as e:
                show_error_panel(str(e))
                return EXIT_ERROR

    # Detect CRLF before any processing so file output can preserve it
    input_has_crlf = (
        isinstance(input_path, Path)
        and compressed_type is None
        and has_crlf_line_endings(input_path)
    )

    if isinstance(input_path, Path) and compressed_type is None:
        if check_only:
            output_dir = None
        elif use_stdout:
            output_dir = temp_dir
        else:
            output_dir = actual_output_file.parent
        _warn_if_low_disk_space(
            input_path, temp_dir, output_dir, _may_need_conversion(input_path)
        )

    progress_console = Console(stderr=True) if use_stdout else console

    try:
        with Progress(
            SpinnerColumn(),
            TextColumn("[progress.description]{task.description}"),
            console=progress_console,
            transient=True,
            disable=quiet,
        ) as progress:
            task = progress.add_task("[cyan]Processing...", total=None)

            # Step 1-2: Encoding detection + mojibake repair
            result = _prepare_working_file(
                input_path, is_remote, compressed_type, compressed_input_path,
                temp_utf8_file, temp_dir, fix_mojibake_sample, check_only,
                progress, task, temp_files, encoding,
            )
            if result is None:
                return EXIT_ERROR
            working_file, encoding, mojibake_repaired = result

            # Step 3: Validate CSV
            try:
                reject_count, error_types, fallback_config = (
                    _validate_csv_with_http_handling(
                        working_file, reject_file, is_remote, skip_rows,
                        input_file, progress, task,
                    )
                )
            except duckdb.Error:
                return EXIT_ERROR

            if skip_rows == 0:
                _warn_if_lines_skipped(fallback_config, progress)

            has_validation_errors = reject_count > 1
            exit_code = _handle_post_validation(
                has_validation_errors, reject_count, error_types, fallback_config,
                check_only, strict, use_stdout, reject_file, progress, quiet,
            )
            if exit_code is not None:
                return exit_code

            progress.update(task, description="[green]✓[/green] CSV validated")

            # Step 4: Normalize and write output. In file mode normalize into a
            # temp file and move it over the output only at the end, so a failure
            # or a --strict stop never leaves a partial or overwritten output.
            progress.update(task, description="[cyan]Normalizing and writing output...")
            logger.debug("Normalizing CSV...")
            if use_stdout or partial_output is None:
                normalized_file = actual_output_file
            else:
                normalized_file = partial_output
                temp_files.append(partial_output)
            errors_reported = has_validation_errors
            try:
                (
                    used_fallback,
                    reject_count,
                    error_types,
                    has_validation_errors,
                ) = _normalize_and_refresh_errors(
                    working_file, normalized_file, delimiter, keep_names,
                    is_remote, skip_rows, fallback_config, reject_file,
                    reject_count, error_types,
                    crlf=input_has_crlf and not use_stdout,
                )
            except duckdb.Error as e:
                progress.stop()
                error_msg = str(e)
                if _is_disk_full(e):
                    show_error_panel(DISK_FULL_MESSAGE)
                elif "zipfs" in error_msg.lower():
                    show_error_panel(
                        "Failed to load DuckDB zipfs extension for zip input\n\n"
                        f"{error_msg}\n\n"
                        "Ensure DuckDB can download extensions or install zipfs manually."
                    )
                else:
                    show_error_panel(f"Normalization failed\n{error_msg}")
                return EXIT_ERROR

            if used_fallback and used_fallback != fallback_config:
                _warn_if_lines_skipped(used_fallback, progress)

            if strict and has_validation_errors:
                progress.stop()
                show_validation_error_panel(
                    reject_count, error_types, reject_file, Console(stderr=True)
                )
                return EXIT_INVALID

            if use_stdout and has_validation_errors and not errors_reported:
                progress.stop()
                show_validation_error_panel(reject_count, error_types, reject_file)

            if normalized_file != actual_output_file:
                # Atomic: same directory, so never a partial or overwritten output
                os.replace(normalized_file, actual_output_file)
                temp_files.remove(normalized_file)

            logger.debug(f"Output written to: {actual_output_file}")
            progress.update(task, description="[green]✓[/green] Complete")

        # Compute statistics and display results
        return _compute_and_show_output(
            input_file, local_input_path, working_file, actual_output_file,
            encoding, is_remote, mojibake_repaired, delimiter, keep_names,
            use_stdout, has_validation_errors, reject_count, error_types, reject_file,
            declared=declared_encoding, quiet=quiet,
        )

    finally:
        _cleanup_temp_artifacts(use_stdout, reject_file, temp_files)
