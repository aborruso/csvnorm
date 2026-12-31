# Changelog

## 2026-12-31 (chore/archive-1.7.0-changes)

- chore: archived the OpenSpec change released in 1.7.0

## 2026-12-31 (v1.7.0)

- release 1.7.0: only the data in stdout mode, no summary or spinner unless `-V` (PR #50)

## 2026-12-31 (v1.7.0, feat/stdout-no-summary)

- feat (**breaking**, stderr only): no spinner or summary when the data goes to stdout, so `csvnorm data.csv | vd -f csv` no longer gets the summary over the screen; `-V` still shows them. Data, exit codes, warnings, errors, `-o` and `--check` unchanged
- fix: a title row skipped above the header gives one warning (`First line skipped: ...`) instead of three `INFO` log lines, now only with `-V`
- fix: in stdout mode, rows rejected only during normalization are now reported on stderr before the data (before, only the summary mentioned them, and `-q` nothing)

## 2026-12-31 (v1.7.0, docs/deployment-via-pr)

- docs: `DEPLOYMENT.md` now releases through a PR instead of a direct push to `main`, and no longer suggests publishing the same version again after an error (PyPI refuses it)

## 2026-12-31 (v1.6.0)

- release 1.6.0: `-q/--quiet`, `-o -`, warning on garbled text, valid UTF-8 never guessed (issues #21, #38, #40, #43)
- chore: archived the four OpenSpec changes released in 1.6.0

## 2026-12-31 (v1.6.0, fix/valid-utf8-detection)

- fix: small valid UTF-8 files could be detected as cp949 or big5 and corrupted with exit 0 (20 rows with `sì` gave `s챙`; issue #43, also in 1.5.1). A file that decodes as strict UTF-8 is now UTF-8 at any size, as already done above 50 MiB; UTF-16/32, NUL bytes and ISO-2022/HZ still go through charset_normalizer

## 2026-12-31 (v1.6.0, feat/warn-mojibake)

- feat: without `--fix-mojibake`, a warning on stderr when some text looks garbled, with up to 3 examples and the option to use; also with `-q` and `--check`, data and exit code unchanged (issue #40). First 50 million characters, about 6 s on 60 MB of clean accented text
- fix: `--fix-mojibake` was ignored without a message on `.gz` input; the file is now decompressed to a temporary file first, as with `-e`

## 2026-12-31 (v1.6.0, chore/release-skill)

- chore: `/release` skill for Claude Code (`.claude/skills/release/`): PR, tag, PyPI, GitHub release and archiving, with a confirmation before the merge and before the tag; `check.sh` runs tests, mypy, build and an isolated install in parallel (15 s)

## 2026-12-31 (v1.6.0, fix/mojibake-whole-text)

- fix: `--fix-mojibake` checks the whole text instead of the first 5000 characters, so mojibake further on is no longer missed without a message (issue #21: first bad character at 24,385 in the Regione Siciliana asbestos file); `N` still limits the check, `0` still forces the repair

## 2026-12-31 (v1.6.0, feat/quiet-option)

- feat: `-q/--quiet` drops spinner, summary and `✓ Valid CSV`; warnings, rejected rows and errors stay on stderr, exit codes unchanged; not with `-V` (issue #38)
- fix: `-o -` writes to stdout instead of creating a file named `-`; `-o ./-` still writes that file (issue #38)

## 2026-12-30 (v1.5.1, fix/quoted-header-anomaly)

- release 1.5.1: fix for issue #35 (PR #36) and for `.gz` input
- fix: title row check read `.gz` files as raw compressed bytes, so a valid file could lose its header with exit 0 (171 false alarms on 300 random valid files); it now reads the decompressed text, so title rows are found there too
- fix: title row check no longer counts delimiters inside quoted fields (issue #35): a valid CSV lost its header and first record with exit 0. Same cause fixed for quoted line breaks (in data and header), single quotes and one-column files; a quoted title with commas is now recognized as a title. Golden case `quoted_commas`

## 2026-11-23 (ci/publish-node24)

- ci: `publish-pypi.yml` on Node.js 24 actions (`checkout` v7, `setup-python` v7, `upload-artifact` v7, `download-artifact` v8); its `test` job now calls `tests.yml` (`workflow_call`) instead of repeating the steps; release tests no longer write coverage (the report was not used anywhere)

## 2026-11-23 (ci/test-workflow)

- ci: `.github/workflows/tests.yml` runs pytest and mypy on every PR and push to `main` (Python 3.11-3.13, same steps as the `test` job in `publish-pypi.yml`, with `actions/checkout` and `actions/setup-python` on v7 for Node.js 24); before, tests ran in CI only on release tags

## 2026-11-23 (chore/remove-gemini-workflows)

- ci: removed the 4 Gemini workflows (PR review, `@gemini-cli`, issue triage on event and hourly), all disabled manually since 2026-06-14; no automatic PR reviewer left, to make room for a single one. Secret `GEMINI_API_KEY` and `.gemini/` (local OpenSpec commands) kept

## 2026-11-23 (feat/encoding-option)

- feat: `-e/--encoding NAME` declares the input encoding and skips detection; any Python text codec, unknown or non-text names exit 1 before reading; no fallback: an undecodable byte exits 1 with codec, byte and file offset; `-e utf-8` checks the file without converting it; works with stdin, URLs, zip, gzip (decompressed to temp only with `-e`) and `--check`; summary shows `(declared)`. OpenSpec change `add-input-encoding-option`
- feat: help readable by an agent (what it does and does not do, Start here, Output, Exit codes, Limits, Encoding names); `--version` one line off-terminal; plain `Error:` lines instead of boxes when stderr is not a terminal; remedies in error messages. BREAKING exit codes grep style: 0 clean, 1 rows rejected, 2 could not complete (fatal errors were 1); unexpected exceptions exit 2. OpenSpec change `agent-readable-cli`
- fix: rejected rows counted as CSV records, not physical lines: with CRLF input `csv_line` holds a line break and one rejected row was reported as 2, with a bogus `"` error type (found by the agent test). Error types read with the csv module
- test: fresh agent (`claude -p --bare --strict-mcp-config --disable-slash-commands`, Claude Code 2.1.330, csvnorm 1.5.0 non-editable from the checkout, WSL2) in an empty dir, only `--help`: normalized a 4-row cp1252 file, noticed detection gave cp1257 (`Forlģ`), reran with `-e cp1252`, read exit codes 1 and 2 correctly, reported the `.invalid` URL failure without inventing results; it found the reject count bug above

## 2026-11-22 (v1.4.0, perf/large-files)

- release 1.4.0: 826 MB cp1252 file from 162.8 s to 47.8 s median (3.4x), same output; header fix with any delimiter; CR/CRLF kept in non-UTF-8 files; staged output with atomic rename and disk-full panel; sampled encoding detection above 50 MiB (known limit: non-Western single-byte text there can come out as cp1252); `normalize_csv(crlf=False)`. Release notes in `tmp/release_notes_v1.4.0.md`

- plan: speed up large files, design in `docs/designs/speed-up-large-files.md`, OpenSpec change `speed-up-large-files`; `preserve-crlf-line-endings` archived
- test: golden cases (`tests/test_golden.py`, 19 cases), hand-checked encoding expectations (`tests/test_encoding_equivalence.py`), `make_csv` fixture, `scripts/bench_large.py`; `duckdb>=2.0.0,<3`
- bench baseline (826 MB cp1252 CRLF, WSL2, ext4 temp): CLI median 162.8 s (154.2, 162.8, 169.1); stages detect_encoding 87.7 s, convert_to_utf8 5.5 s, validate_csv 15.8 s, normalize_csv incl. header rewrite 21.2 s, counts 1.0 s; CRLF pass not in the stage list (about 30 s by difference). Release threshold (3x): 54 s
- perf: header keyword fix and CRLF rows written by DuckDB during the COPY (`COLUMNS(...) AS`, `NEW_LINE`); the two full-file Python rewrites are gone; keyword fix now works with any delimiter; `normalize_csv` gains optional `crlf`. Bench: CLI median 131.0 s (128.6, 131.0, 140.4), was 162.8 s; stages detect 91.5 s, convert 7.1 s, validate 17.0 s, normalize 22.0 s, counts 1.6 s; peak RSS 3211 MiB
- perf: chunked UTF-8 conversion (4 MiB) keeping CR/LF/CRLF; file output staged as `.<name>.csvnorm-partial` and made final with `os.replace`; one `No space left on device` panel for conversion, validation/reject export and normalization; low-disk-space warning. Bench: CLI median 140.1 s (141.8, 140.1, 135.1), within the run-to-run spread of phase two (128.6-140.4); convert_to_utf8 3.0 s (was 7.1); detect_encoding 94.6 s; peak RSS still 3204 MiB, most likely from `charset_normalizer.from_path` reading the whole file (phase four)
- perf: encoding detection for files above 50 MiB uses a streaming strict UTF-8 pass and a small sample holding every high byte value (Western codec preferred among the least chaotic); files up to 50 MiB keep full charset_normalizer detection, same results as 1.3.0; `detect_and_convert` retries once with full detection if conversion fails. Bench: CLI median 47.8 s (43.0, 48.7, 47.8), was 162.8 s (3.4x); detect 2.8 s (was 87.7-94.6), detect+convert 3.1 s, validate 17.1 s, normalize 19.8 s, counts 1.3 s. Peak RSS 2841 MiB is DuckDB: per-step processes measure convert 94 MiB, validate 876 MiB, normalize 2894 MiB. Phase five (single COPY) not needed: median below 60 s

## 2026-11-16 (after v1.3.0)

- test: regression test for issue #29 (reject file not valid UTF-8). Cause: DuckDB < 2.0 truncates `csv_line` in the reject table by bytes and can split a multibyte char (`uniformit\xc3`); DuckDB 2.0.0 cuts on character boundaries. Fixed in 1.3.0 by `duckdb>=2.0.0`; the stdout-mode part of the issue (reject file in the working directory) fixed by the temp-dir change
- note: `Cc_Opendata_Pronunce_2026.csv` (Corte costituzionale) has 12 header fields and 13 fields per row (`ECLI` code missing from the header): every row is rejected, `Rows: 0`

## 2026-11-16 (v1.3.0)

- build: requires `duckdb>=2.0.0` and therefore Python >= 3.11 (was `duckdb>=0.9.0`, Python >= 3.9); CI matrix 3.11-3.13
- fix: CSV files with malformed rows keep their columns; before, the accepted rows could come out as a single quoted column or with `column0..N` headers
- fix: Italian/Western latin1 files are no longer decoded as cp1250 (`Città` was becoming `Cittŕ`); on tied scores csvnorm prefers cp1252
- fix: CRLF output only when rows really end with CRLF (a CRLF inside a quoted field no longer turns every row into CRLF); bare CR inside fields preserved
- fix: with `-o` the output is written to a temp file and moved at the end: a failure or a `--strict` stop never leaves a partial or overwritten file
- change: in stdout mode the reject file goes to the system temp dir (`csvnorm_reject_errors_<id>.csv`, path on stderr) instead of `./reject_errors.csv`; `--check` now prints its path too
- fix: stdout output keeps bare CR inside fields
- docs: README explains the limits of automatic encoding detection; OpenSpec proposal `add-input-encoding-option` for a future `--encoding` option
- fix: `--strict` with `-o` no longer writes the output file on validation errors; an existing output is left untouched, even with `--force`
- fix: `python -m csvnorm` now returns the real exit code (was always 0)
- fix: with `-V`, stdout carries only CSV data; verbose banner, debug log, CLI errors and warnings go to stderr
- fix: summary `Rows` counts CSV records (newlines inside quoted fields no longer inflate it)
- fix: a bare CR inside a quoted field of a rejected row no longer inflates the reject count
- docs: README no longer suggests `csvnorm data.csv > data.csv` (the shell empties the input first); `--strict` row explains the no-output behavior
- docs: exit codes clarified: 1 on validation errors in any mode, 2 on invalid CLI usage

## 2026-05-16

- feat: preserve CRLF row terminators in file output (`-o`) when input uses CRLF (RFC 4180 §2)
  - In-cell LF inside quoted fields stays LF; only row terminators become CRLF
  - Stdout mode always outputs LF (Unix pipeline compatibility)
  - Detection is automatic, no CLI flag required
  - Implementation: byte-level state machine in `validation.py` (no quoting side effects)

## 2026-04-26 (v1.2.17)

- docs: clarify `-d`/`--delimiter` help text: "output field delimiter" (not just "field delimiter")

## 2026-04-26 (v1.2.16)

- fix: error/warning panels now go to stderr (were on stdout, breaking pipes)
- fix: `--auto-output` no longer hangs with interactive prompt in non-TTY contexts; fails fast with actionable error + exit 1
- fix: `EOFError` in `--auto-output` prompt now returns exit 1 instead of 0
- feat: examples added to `--help` epilog (visible with `csvnorm <file> --help`)
- chore: switched formatter to `RawDescriptionRichHelpFormatter` to preserve epilog formatting

## 2026-03-12

- feat: add `-O`/`--auto-output` flag to derive output filename in snake_case from input (e.g. `My Data.csv` → `my_data.csv`); asks confirmation if output exists, unless `-f`
- fix: stdout mode summary now shows "⚠ Done with errors" and "Rejected rows: N" when there are rejected rows, instead of the misleading "✓ Success"

## 2026-02-08

### Added stdin support (`csvnorm -`)

- Accept `-` as input to read CSV data from stdin
- Binary read preserves original encoding for detection
- Temp file created, processed as local file, cleaned up after
- Error if stdin is a terminal (no piped data)
- Compatible with all flags: `--check`, `-o`, `--fix-mojibake`, `--strict`
- Added 5 tests for stdin input (valid data, tty error, file output, check mode, non-UTF-8)
- Total tests: 176 -> 181 (+5)

### Evaluation v1.2.13 Fixes

- Fixed ruff target-version: `py38` -> `py39` (aligned with `requires-python = ">=3.9"`)
- Extracted `_create_connection()` helper in validation.py to eliminate duplicated DuckDB connection setup in `validate_csv()` and `normalize_csv()`
- Added 28 new tests in `tests/test_core_helpers.py` covering core.py helper functions
  - `_prepare_working_file`: remote, compressed, encoding errors, mojibake errors, check_only
  - `_handle_post_validation`: permissive mode, check_only, strict, file/stdout modes
  - `_validate_csv_with_http_handling`: zipfs, HTTP 404/401/403/timeout/range/ETag, generic errors
  - `_cleanup_temp_artifacts`: empty reject removal, temp file cleanup
  - `_compute_and_show_output`: file mode with/without errors, input_size fallback
- core.py coverage: 74% -> 89% (+15 points)
- Total tests: 148 -> 176 (+28)
- Overall coverage: 87%

## 2026-02-01

### Added Validation-Only Mode

**New `--check` flag for quick CSV validation**:
- Validates CSV structure without processing or normalizing
- Exit code 0 if valid, 1 if validation errors found
- No output file created (validation only)
- Performs encoding detection/conversion to avoid false positives
- Useful for CI/CD pipelines and quick data quality checks

**Usage**:
```bash
csvnorm data.csv --check && echo "Valid" || echo "Invalid"
csvnorm https://example.com/data.csv --check
```

### Improved Stdout Error Visibility

**BREAKING CHANGE**: Reject file location changed for stdout mode
- Reject file now saved to `./reject_errors.csv` in current working directory (was `/tmp/csvnorm_xxxxx/reject_errors.csv`)
- Validation errors displayed to stderr **before** output data (was after)
- Added `--strict` flag: exits with code 1 if validation errors occur, preventing output

**Benefits**:
- Validation warnings visible even when piping to tools like `head` that close early
- Reject file accessible in current directory instead of temp location
- Fail-fast mode for pipelines requiring data quality guarantees

## 2026-01-21

### Remote URL Handling

**Always download remote inputs before processing**:
- Remote HTTP/HTTPS URLs are saved to a temp file before validation/normalization
- Encoding detection/conversion now runs for remote inputs like local files
- `--download-remote` is deprecated (kept as a compatibility no-op)

## 2026-01-20

### Compressed CSV Inputs

**Added gzip and zip input handling**:
- Supports `.csv.gz` via DuckDB compression autodetect
- Supports `.zip` archives with a single CSV entry using DuckDB zipfs
- Auto-installs/loads zipfs when a zip input is detected
- Falls back to local ZIP extraction when zipfs is unavailable
- Warns when a remote URL points to a compressed file and suggests `--download-remote`

### Remote Download Fallback

**Added SSL/TLS handshake fallback for `--download-remote`**:
- Retries remote downloads with `requests` when urllib hits handshake failures
- Improves compatibility with servers that reject Python's default TLS handshake
- Falls back to `curl` if the handshake still fails with requests

## 2026-01-19

### v1.2.4 - Patch Release

**Version bump only** to republish after PyPI filename reuse error.

### Stdout Summary Enhancement

**Added success summary to stderr when outputting to stdout**:
- Matches the rich success table shown with `-o`
- Keeps CSV data clean in stdout for pipes
- Shows encoding conversion status, counts, and sizes
- Output is labeled as `stdout` in the summary

### Remote Download Option

**Added `--download-remote` flag for remote URLs**:
- Downloads remote CSVs locally before processing when the flag is set
- Avoids ETag mismatch errors from remote reads
- Preserves default behavior when the flag is not used

## 2026-01-18

### Website Enhancement

**Added before/after CSV comparison section** to website/src/pages/index.astro:
- Visual example showing CSV transformation (input → output)
- Side-by-side display with raw CSV text in monospace font
- Demonstrates three key transformations:
  - Encoding: Latin-1 mojibake ("ZÃ¼rich") → UTF-8 ("Zürich")
  - Delimiter: semicolon (`;`) → comma (`,`)
  - Headers: mixed case with spaces → snake_case
- Badge indicators: "Messy" (red) vs "Clean" (green)
- Section placed after "What" section for immediate visual impact

**Added error tracking section** to website/src/pages/index.astro:
- Example table showing DuckDB reject_errors.csv format
- Demonstrates three common error types: MISSING_COLUMNS, UNQUOTED_VALUE, TOO_MANY_COLUMNS
- Shows line number, column name, value, and error type (removed column_idx for mobile space)
- Explains DuckDB's validation engine role
- Badge indicator: "Auto-generated" (amber)

**Complete mobile responsive overhaul**:
- Fixed horizontal overflow issues on mobile devices
- Reduced padding: `px-4` on mobile → `px-6` on desktop for all sections
- Added `overflow-x-hidden` to body to prevent page overflow
- Fixed background decorative elements causing overflow (positioned offscreen on mobile)
- All `<pre>` blocks now have `overflow-x-auto` for horizontal scroll
- Hero section grid: 1 column on mobile → 2 columns (1.2fr:0.8fr) on desktop
- Font sizes responsive: smaller on mobile, normal on desktop
- Buttons, badges, and UI elements sized appropriately for mobile
- Fixed missing closing div tag in hero section grid structure
- Reduced letter-spacing on mobile to prevent text overflow
- Tables with responsive text sizes and padding

**Added custom favicon**:
- Created SVG favicon with ⧉ icon on dark background
- Matches header icon styling (dark ink background, light bone text)
- Added favicon link in BaseLayout.astro

## 2026-01-18

### Architecture Decision Records (ADRs)

**Created comprehensive ADR documentation** (`docs/adr/`):
- ADR 001: Use DuckDB for CSV validation
  - Documents choice over pandas/polars/csvkit
  - Explains auto-detection and error capture benefits
- ADR 002: Fallback delimiter strategy
  - Documents automatic recovery from auto-detect failures
  - Common delimiter/skip combinations (99% success rate)
- ADR 003: Stdout vs file output modes
  - Documents dual-mode design for Unix composability
  - Explains when to use each mode
- ADR 004: Temp file lifecycle
  - Documents cleanup strategy and edge cases
  - Mode-specific rules for reject files

**Updated evaluation file** to reflect ADR completion:
- Moved ADR from "weaknesses" to "strengths"
- Updated recommendations (removed ADR creation, reduced effort estimates)
- Added post-evaluation note documenting ADR addition
- Documentation score would increase from 85 to 90 with ADRs

### Documentation Cleanup

**Removed obsolete pyfiglet references**:
- pyfiglet no longer used in codebase (removed from imports)
- Updated README.md dependencies list (5 runtime deps, not 6)
- Updated CLAUDE.md (removed setuptools/pyfiglet mentions)
- Corrected docs/evaluation-v1.2.0.md (removed false positives about missing dependency)

### v1.1.6 - Patch Release

**Missing changes from issue #21**:
- validation.py: preserve fallback delimiter when `--skip-rows` specified
- Fixes edge case where auto-detected non-comma delimiter was ignored when user provided skip-rows

## 2026-01-18

### Comprehensive Project Evaluation

**Completed systematic evaluation** of csvnorm codebase using hypothesis-driven methodology:
- Evaluated 5 core hypotheses: code quality, architecture, testing, dependencies, documentation
- Overall health score: 82/100
- Key findings:
  - ✓ Zero linting issues, professional code quality
  - ✓ Clean modular architecture with 9 modules
  - ✓ 107 tests with 75% coverage
  - ⚠ Coverage gaps in validation.py (59%) and core.py (73%)
  - ⚠ No mypy type checking configured
  - ⚠ Missing performance benchmarks (PRD defines KPIs)
- 9 prioritized recommendations with effort estimates
- Evaluation saved to `docs/evaluation.md`

## 2026-01-18

### Bug Fixes

**Issue #21: Force mojibake repair and triple-quote bug**:
- Added `--fix-mojibake 0` force mode to skip badness detection
- Fixed triple-quote issue in CSV output after mojibake repair
- ftfy now uses `uncurl_quotes=False` to preserve curly quotes (" "), preventing CSV quote escaping conflicts
- Updated README to document force mode and replacement character limitations

### Documentation Updates

**Updated CLAUDE.md**:
- Added single test command example
- Added coverage command
- Documented stdout vs file mode processing flow
- Added fallback mechanism details (FALLBACK_CONFIGS)
- Added early detection explanation
- Documented mojibake.py module
- Clarified output modes and temp file cleanup
- Added more development examples (skip-rows, mojibake)

**Updated .github/copilot-instructions.md**:
- Replaced obsolete Bash references with Python
- Updated to reflect current architecture (charset_normalizer, ftfy, DuckDB Python lib)
- Added early detection and fallback mechanism documentation
- Documented stdout vs file modes
- Added pytest commands and smoke tests
- Updated dependencies and integration points

### Post-PR #22 Review Fixes

**Applied fixes** from Copilot PR #22 review:
1. ✅ Fixed validation.py:220-232 - Preserve fallback delimiter when user provides skip_rows
   - Added logic to check fallback_config for non-comma delimiter
   - Delimiter now correctly passed to DuckDB even with user-provided skip_rows
   - Prevents potential edge case where delimiter detection fails but skip_rows provided
2. ✅ Fixed test_cli.py:275 - Clarified misleading comment
   - Changed "use semicolon input" → "auto-detected semicolon input, output as comma"
   - Accurately describes that -d specifies output delimiter, not input

**Verified**: All 105 tests passing, no regressions

### Post-PR #22 Verification

**Verified**: --skip-rows feature working correctly
- ✅ All 105 tests pass
- ✅ csvnorm -v smoke test passes
- ✅ Manual testing with metadata_skip_rows.csv and title_row_skip.csv successful

**Review findings** (from Copilot PR reviewer):
1. **Bug identified** (validation.py:220-222): When user provides skip_rows > 0 and fallback_config contains non-comma delimiter, the delimiter is ignored in normalize_csv
   - Impact: Low/theoretical - DuckDB auto-detection usually works
   - Scenario: User runs `--skip-rows N` on file with non-comma delimiter that requires fallback config
   - Current behavior: Works in practice due to DuckDB's robust auto-detection
   - Suggested fix: Preserve fallback delimiter when skip_rows > 0
2. **Misleading comment** (tests/test_cli.py:275): Comment says "use semicolon input" but -d flag specifies output delimiter, not input
   - Impact: Documentation only
   - Suggested fix: Clarify comment to "auto-detected semicolon input, output as comma"

## 2026-01-17

### v1.1.3: Help text for --fix-mojibake

**Fix**: Documented `--fix-mojibake` in CLI help with default sample size.

### Mojibake Repair with ftfy (Issue #21)

**Enhancement**: Optional mojibake repair step using ftfy
- New `--fix-mojibake [N]` flag (optional sample size)
- Repairs mojibake after UTF-8 conversion and before validation
- When enabled for remote URLs, downloads the file to system temp first
- Success summary shows mojibake repair status when applied

### Early Detection for Header Anomalies

**Enhancement**: Pre-validation mechanism to detect title rows before DuckDB sniffing
- Analyzes first 5 lines to detect separator pattern anomalies
- If line 1 has < 50% of data lines' average delimiter count → anomaly
- Automatically suggests delimiter + skip=1 configuration
- Works for local files only (not remote URLs)

**Benefits**:
- Catches files where DuckDB sampling misses problematic rows
- Handles small files with title rows that don't fail standard sniffing
- Provides early feedback on likely configuration

**Documentation**: `docs/early-detection.md` (technical details)
**PRD update**: Added FR-11 (early detection requirement)

**Results**:
- ✅ Detects title rows in small files (< 100 rows)
- ✅ Automatically processes files like `POSAS_2025_it_Comuni.csv`
- ✅ All 93 tests passing
- ✅ No regression on existing files

## 2026-01-17

### Issue #1: Automatic fallback for CSV with non-standard headers

**Problem**: Files with title rows or non-standard structures fail DuckDB dialect sniffing
- Example: `POSAS_2025_it_Comuni.csv` has title row + semicolon delimiter
- DuckDB unable to detect dialect automatically

**Solution**: Automatic fallback with common delimiter/skip combinations
- No new CLI options (fully automatic)
- Tries `;`, `|`, `\t` delimiters with skip 1-2 rows
- Uses `store_rejects=true` + `ignore_errors=true` for malformed rows
- Produces clean output + `*_reject_errors.csv`

**Implementation**:
- `validation.py`: added `FALLBACK_CONFIGS`, `_try_read_csv_with_config()` helper
- `validate_csv()`: tries fallback configs if standard sniffing fails
- `normalize_csv()`: exports reject_errors when using fallback, returns config used
- `core.py`: handles fallback config propagation and reject_count updates

**Results**:
- ✅ 805,392 valid rows extracted from problematic file
- ✅ 5 malformed rows captured in reject_errors
- ✅ All 93 tests passing
- ✅ No regression on existing files

## 2026-01-17 (v1.0.0)

### BREAKING CHANGE: Stdout by Default

**Major behavior change for better Unix composability:**

- **Default output is now stdout** (was: file in current directory)
  - `csvnorm data.csv` → outputs to stdout
  - `csvnorm data.csv -o output.csv` → writes to file
  - `csvnorm data.csv > output.csv` → shell redirect works

- **Input file overwrite protection**
  - Never allows overwriting input file, even with `--force`
  - Shows clear error message if input == output
  - Suggests using `-o` with different path

- **Behavior changes:**
  - Progress/errors go to stderr when using stdout
  - Success table only shown in file mode
  - Reject files in temp dir for stdout mode
  - `-f/--force` only applies when `-o` specified

**Why this change:**
- Follows Unix philosophy and standard CLI tools (`jq`, `xsv`, `csvkit`)
- Enables pipe chains: `csvnorm data.csv | head | other-tool`
- Preview without creating files: `csvnorm data.csv | less`
- Safer: no accidental file overwrites
- More composable with other tools

**Migration:**
```bash
# v0.x
csvnorm data.csv              # Created file

# v1.0
csvnorm data.csv              # Stdout
csvnorm data.csv -o data.csv  # Explicit file
```

**Technical changes:**
- cli.py: `-o` now optional (None = stdout)
- core.py: stdout mode with temp files, stderr console
- Added tests for stdout and input protection
- Updated README with migration guide

**Fixes:**
- #19: Critical bug preventing input file destruction

## 2026-01-17 (v0.3.12)

- Fixed #14: hide encoding and input size info for remote files (not available/meaningful)
- Clarified ASCII encoding message: "ASCII is UTF-8 compatible; no conversion needed"
- README now states encoding conversion happens only when needed

## 2026-01-16

### Breaking Changes
- **Changed `-o/--output-dir` to `-o/--output-file`** - now accepts full file path instead of directory
  - Old: `csvnorm data.csv -o output_folder/` → `output_folder/data.csv`
  - New: `csvnorm data.csv -o output_folder/data.csv` → `output_folder/data.csv`
  - Default behavior: `csvnorm data.csv` → `data.csv` in current directory
  - Supports both absolute and relative paths
  - User can specify any filename/extension (no .csv validation)
- Reject files placed in same directory as output file, always overwritten
- Temp UTF-8 files moved to system temp directory (`/tmp/csvnorm_xxxxx/`) with auto-cleanup

## 2026-01-16 (v0.3.10)

- Enhanced test coverage with edge cases and error paths
- Added 18 new tests (71 → 89 tests, +25%)
- Coverage improved from 80% → 87% (+7%)
- New test file: tests/test_validation.py
- Test fixtures: empty_file.csv, binary_file.bin
- Module coverage: encoding.py 100%, validation.py 93%

## 2026-01-16

- Enhanced test coverage with edge cases and error paths
  - Added 18 new tests (71 → 89 tests, +25%)
  - Coverage improved from 80% → 87% (+7%)
  - Created test fixtures: empty_file.csv, binary_file.bin
  - New test file: tests/test_validation.py (9 tests)
  - Encoding edge cases: empty files, binary files, unsupported encodings
  - Validation error paths: _count_lines, _get_error_types edge cases
  - Remote URL errors: HTTP 401/403/500, timeout, invalid schemes
  - Module coverage: encoding.py 100%, validation.py 93%
  - Used unittest.mock (no new dependencies)

## 2026-01-16

- Refactored core.py for better separation of concerns
  - Created ui.py module with 4 formatting functions
    - show_error_panel() - consolidated 5+ error panels
    - show_warning_panel() - yellow border warnings
    - show_success_table() - processing summary table
    - show_validation_error_panel() - validation error summary
  - Moved helpers from core.py to utils.py
    - get_row_count() (renamed from _get_row_count)
    - get_column_count() (renamed from _get_column_count)
  - core.py reduced from 386 → 276 lines (-110 lines, -28%)
  - process_csv reduced from 336 → 243 lines (-93 lines, -28%)
  - Coverage maintained at 80% (all 71 tests passing)
  - Module breakdown:
    - core.py: 121 statements, 79% coverage
    - ui.py: 45 statements, 71% coverage (new)
    - utils.py: 71 statements, 86% coverage (expanded)

## 2026-01-16 (v0.3.9)

- Released v0.3.9 to PyPI
- Fixed 3 critical issues and 1 high-priority issue from evaluation
- Coverage improved from 66% to 79%
- Added 16 CLI tests (total: 71 tests)

## 2026-01-16

- Added comprehensive CLI tests (tests/test_cli.py) - hybrid approach
  - 13 tests for main() function with argv mocking (fast, isolated)
  - 3 subprocess smoke tests (end-to-end validation)
  - Test coverage: --version, --help, flags (force, delimiter, keep-names, verbose)
  - Fixed test_help_flag to not expect SystemExit
  - cli.py coverage: 0% → 96% (48 statements, only 2 missed)
  - Overall coverage: 66% → 79% (+13 points)
  - Total tests: 55 → 71 (+16 CLI tests)
  - utils.py coverage improved: 80% → 92% (side effect of CLI tests)

## 2026-01-16

- Added coverage reporting to CI/CD (problem 6 from evaluation)
  - Modified .github/workflows/publish-pypi.yml to use pytest --cov
  - Added --cov=csvnorm --cov-report=term --cov-report=xml
  - Added coverage files to .gitignore (.coverage, coverage.xml, htmlcov/)
  - Initial coverage baseline: 66% (379 statements, 130 missed)
  - Breakdown: core.py 74%, encoding.py 88%, utils.py 80%, validation.py 67%
  - Gap identified: cli.py 0% (no direct CLI tests)

## 2026-01-16

- Updated PRD.md to reflect Python implementation (problem 4 from evaluation)
  - Replaced Bash references with Python 3.9+
  - Updated FR-2, FR-3: charset_normalizer + Python codecs (removed iconv)
  - Updated NFR-3: cross-platform Python instead of Bash
  - Updated NFR-4: ruff/pytest instead of shellcheck
  - Added remote URL support to in-scope features
  - Updated constraints: removed iconv, added Python dependencies
  - Updated future work: removed PyPI publishing (already done)

## 2026-01-16

- Fixed delimiter bug in column counting (core.py:379)
  - _get_column_count() now uses DuckDB DESCRIBE instead of hardcoded comma split
  - Correctly counts columns for non-comma delimiters (semicolon, pipe, tab)
  - Tested with semicolon and pipe delimiters
- Fixed Python version mismatch in pyproject.toml
  - Removed Python 3.8 classifier (requires-python is >=3.9)
  - Aligned classifiers with actual requirement

## 2026-01-16

- Fixed version drift: aligned __init__.py to 0.3.8 (was 0.3.7, now matches pyproject.toml)
- Verified csvnorm -v shows correct version 0.3.8

## 2026-01-16

- Created comprehensive project evaluation in docs/evaluation.md
- Overall assessment: 85/100
- Identified 3 critical issues: version drift, missing pyfiglet dependency, delimiter bug
- Identified 3 high-priority items for v0.4.0

## 2026-01-16 (v0.3.6)

- Released v0.3.6
- Pinned pyfiglet to >=0.8.post1,<1.0.0 to avoid missing 1.0.0 release on PyPI
- Registered pytest "network" marker to silence warnings

## 2026-01-16

- Added comprehensive processing summary after CSV completion
- Enhanced success table with statistics: rows, columns, input/output file sizes
- Display encoding conversion status (converted/no conversion/remote)
- Added error summary panel with reject count and sample error types when validation fails
- Both success table and error panel displayed when validation errors exist
- File sizes formatted in human-readable format (KB/MB/GB)
- Utility function `format_file_size()` added to utils.py
- Validation now returns reject count and error types instead of boolean

## 2026-01-16

- Added remote URL support for HTTP/HTTPS CSV files
- csvnorm now accepts URLs as input (e.g., `csvnorm https://example.com/data.csv`)
- DuckDB reads URLs directly via httpfs extension (30s timeout)
- URL encoding (%20, etc.) is decoded for output filenames
- Error handling for HTTP 404, 401/403, timeout
- Only public URLs supported (no authentication)
- Added URL validation utilities: `is_url()`, `validate_url()`, `extract_filename_from_url()`
- Added 20 new tests for URL functionality
- Updated README with remote URL examples

## 2026-01-16

- Released v0.3.3 to PyPI and GitHub
- Restored ASCII banner as core feature by adding pyfiglet to main dependencies
- ASCII banner now always displays with `--version` flag

## 2026-01-16

- Released v0.3.2 to PyPI and GitHub

## 2026-01-16 (v0.3.2)

### Added
- ASCII art banner now displays with `--version` flag (requires `pyfiglet`)

## 2026-01-16

- Released v0.3.1 to PyPI and GitHub
- Created GitHub release v0.3.1
- Updated DEPLOYMENT.md: specify uv usage instead of pip3 --break-system-packages
- Added GitHub release step (step 7) to DEPLOYMENT.md - required for every version
- Added deployment section to CLAUDE.md
- README: explained [dev] and [banner] extras, updated dev setup to use uv
- Feature: ASCII banner now shows with `--version` flag (requires pyfiglet)

## 2026-01-16 (v0.3.1)

### Changed
- CLI flags: `-k` for `--keep-names`, `-V` for `--verbose`, `-v` for `--version`
- Documentation updated to reflect new short flags

### Breaking Changes
- **Project renamed**: `csv-normalize` → `csvnorm`
  - PyPI package name: `csvnorm`
  - CLI command: `csvnorm` (was `csv_normalize`)
  - Python package: `csvnorm` (was `csv_normalizer`)
  - All imports changed from `from csv_normalizer import ...` to `from csvnorm import ...`

### Repository
- Renamed GitHub repo: `csv-normalize` → `csvnorm`
- Added repository description via gh cli
- Added topics: python, csv, cli, data-validation, etl, duckdb, normalization
- Set homepage URL to PyPI package page
- Created GitHub release v0.3.0
- Added badges to README: MIT License, Python 3.8+
- Fixed DeepWiki badge URL

### Migration Guide
For existing users:
```bash
# Uninstall old package
pip uninstall csv-normalize

# Install new package
pip install csvnorm

# Update scripts: replace csv_normalize with csvnorm
# Update imports: from csv_normalizer → from csvnorm
```

## 2026-01-16 (v0.2.3)

### Changed
- Enhanced CLI help formatting with `rich-argparse`
- Show full help when command run without arguments (instead of error)
- Dependencies: added `rich-argparse>=1.0.0`

## 2026-01-16 (v0.2.2)

### Added
- Modern CLI UX with `rich` library
  - Progress spinner for 4-step pipeline (encoding detection, conversion, validation, normalization)
  - Color-coded error panels (red border)
  - Warning panels (yellow border)
  - Success summary table showing input/output paths, encoding, delimiter, header settings
  - Rich logging with RichHandler (color-coded levels, rich tracebacks)
- Optional ASCII art banner in verbose mode
  - Requires `pyfiglet` (install with `pip install csv-normalize[banner]`)
  - Gracefully degrades if not installed

### Changed
- Replaced all `print()` calls with `rich.Console`
- Enhanced logging output with colors and formatting
- Dependencies: added `rich>=13.0.0` as required
- Dependencies: added `pyfiglet>=1.0.0` as optional `[banner]` extra

### Documentation
- Updated README with modern UX features
- Added DEPLOYMENT.md with release checklist (build, test, tag, twine)
- Updated installation examples to show `uv tool install` and `[banner]` extra

## 2026-01-15

### Breaking Changes
- Complete rewrite from Bash to pure Python
- Version bumped to 0.2.0
- Removed Bash script (`script/prepare.sh`)
- Removed wrapper (`csv_normalizer_wrapper.py`)
- Removed Makefile (use pip install instead)

### Added
- Pure Python CLI package structure (`src/csv_normalizer/`)
- Cross-platform support (no longer Linux-only)
- Python package modules:
  - `cli.py` - argparse-based CLI
  - `core.py` - Main processing pipeline
  - `encoding.py` - charset_normalizer integration
  - `validation.py` - DuckDB validation
  - `utils.py` - Helper functions
- Test suite in `tests/` with pytest
- `--version` CLI option

### Changed
- DuckDB now used as Python library instead of CLI
- Encoding conversion now uses Python codecs instead of iconv
- Installation simplified to `pip install csv-normalizer`

## 2026-01-15

### Changed
- Renamed error report files from `reject_errors.csv` to `{base_name}_reject_errors.csv`
  - Each input file now generates its own uniquely named error report
  - Prevents overwriting error reports when processing multiple CSV files
  - Example: `data.csv` errors saved as `data_reject_errors.csv`

### Documentation
- Clarified README to emphasize tool purpose: preparing CSV for basic EDA, not complex transformations
- Added explicit Linux-only requirement in installation section
- Improved installation guide with clearer dependency information
- Added link to DuckDB releases for manual installation

## 2026-01-15

### Added
- Python packaging support via `pyproject.toml`
  - Enables `pip install -e .` for development installations
  - Added `csv_normalizer_wrapper.py` to execute bash script from Python entry point
  - Declared dependencies: charset-normalizer (required), duckdb (optional dev)
  - Package name: `csv-normalizer`, version 0.1.0
- Created `MANIFEST.in` to include script files in distribution

### Changed
- Replaced chardet-based encoding detection with charset_normalizer via `normalizer --minimal`
- Implemented `-v/--verbose` to emit debug logs on demand
- Added basic input validation and dependency checks before processing
- Updated README installation instructions to clarify editable install requirement
- Defaulted DuckDB CSV reads to `all_varchar=true` to avoid type inference failures
- Renamed `--no-normalize` to `--keep-names` for header-only behavior
- Default output directory is now the current working directory; existing outputs stop unless `--force` is used

### Documentation
- Filled out `openspec/project.md` with comprehensive project context
  - Tech stack, architecture patterns, dependencies
  - Code style conventions, testing strategy
  - Domain context for CSV/ETL workflows
  - Constraints and performance targets
- Updated README Option 2 to reflect editable install requirement and uv support

## [1.1.0] - 2025-01-25

### Added
- Improved error handling
  - SIGPIPE (141) handling for chardetect
  - Fallback encoding detection using file command
  - Case-insensitive encoding validation
  - Better error reporting and debugging

## [1.0.0] - 2025-01-24

### Added
- Initial release of CSV Normalizer Utility
- Core features:
  - CSV validation and error reporting
  - Encoding normalization to UTF-8
  - Field delimiter normalization
  - Column name normalization to snake_case
  - Custom output directory support
  - Force overwrite option
  - Verbose output option

### Requirements
- Python 3.8+
- DuckDB
- chardet
- iconv
- file (fallback encoding detection)

### Known Issues
- Large files (>1GB) may require additional memory
- Complex CSV structures may need manual verification
- Temporary files cleanup might fail on Windows systems
