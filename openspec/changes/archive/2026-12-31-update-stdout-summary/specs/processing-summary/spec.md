## ADDED Requirements

### Requirement: No summary or progress when the data goes to stdout

When the normalized data goes to stdout (no `-o`, or `-o -`), the system SHALL NOT print the progress spinner or the processing summary, whether or not stdout is a terminal. With `-V/--verbose` it SHALL print them on stderr. Warnings, the validation report and errors SHALL still be printed on stderr, and data and exit codes SHALL NOT change. The other requirements on the content of the summary apply when the summary is printed.

#### Scenario: Clean input to stdout

- **WHEN** a user runs `csvnorm data.csv` or `csvnorm data.csv -o -` on a valid file
- **THEN** stdout holds only the normalized CSV
- **AND** stderr is empty

#### Scenario: Pipe to a full-screen program

- **WHEN** a user runs `csvnorm data.csv | vd -f csv` on a valid file
- **THEN** csvnorm writes nothing on the terminal

#### Scenario: Summary on request

- **WHEN** a user runs `csvnorm data.csv -V`
- **THEN** the summary is printed on stderr
- **AND** stdout is the same as without `-V`

#### Scenario: Output to a file

- **WHEN** a user runs `csvnorm data.csv -o out.csv`
- **THEN** the spinner and the summary are shown as before

#### Scenario: Check only

- **WHEN** a user runs `csvnorm data.csv --check` on a valid file
- **THEN** `✓ Valid CSV` is still printed on stderr

### Requirement: One warning when lines above the header are skipped

When the system skips lines above the header on its own, it SHALL print one warning on stderr with the number of lines, also with `-q` and `--check`. Details on the detection SHALL be printed only with `-V`. With `-s/--skip-rows` there SHALL be no such warning.

#### Scenario: Title row

- **WHEN** a user runs csvnorm on a file with a title row above the header
- **THEN** stderr shows one warning, `First line skipped: it looks like a title, not the header.`
- **AND** no `INFO` line is printed
- **AND** the exit code does not change

## MODIFIED Requirements

### Requirement: Display error summary when validation fails

The system SHALL display a validation error summary to stderr BEFORE writing output data, ensuring visibility even in piped scenarios. On a terminal it is a panel with a yellow border; otherwise it is plain lines.

#### Scenario: Validation errors in file mode

- **WHEN** DuckDB encounters invalid rows in file mode (`-o` specified)
- **THEN** validation completes first
- **AND** error panel is displayed to stderr with:
  - Number of rejected rows
  - Up to 3 sample error types/reasons from reject file
  - Path to reject_errors.csv file
  - Yellow border on a terminal, plain lines otherwise
- **AND** normalization proceeds and writes to output file
- **AND** success summary table is displayed afterward
- **AND** system exits with code 1

#### Scenario: Validation errors in stdout mode

- **WHEN** DuckDB encounters invalid rows in stdout mode (no `-o`)
- **THEN** validation completes first
- **AND** error panel is displayed to stderr BEFORE any output data
- **AND** normalization proceeds and writes to stdout
- **AND** no success summary is shown, unless `-V` is used
- **AND** system exits with code 1 (with `--strict` nothing is written, still exit code 1)

#### Scenario: Validation errors with strict mode

- **WHEN** DuckDB encounters invalid rows
- **AND** `--strict` flag is enabled
- **THEN** error panel is displayed to stderr
- **AND** no normalization occurs
- **AND** no output is written
- **AND** system exits with code 1

#### Scenario: No validation errors

- **WHEN** validation passes with zero rejected rows
- **THEN** no error panel is displayed
- **AND** normalization proceeds immediately
- **AND** success summary is shown in file mode, or with `-V` in stdout mode

#### Scenario: Rejected rows found only during normalization

- **WHEN** validation passes, but normalization uses another dialect and rejects rows
- **AND** the data goes to stdout
- **THEN** the validation report is displayed to stderr before the data
- **AND** system exits with code 1

### Requirement: Show output file location in summary

The system SHALL display the output file path whenever it prints the processing summary, or `stdout` when the data goes there.

#### Scenario: Successful processing

- **WHEN** processing to a file completes successfully
- **THEN** success summary shows "Output: <full_path_to_output_file>"

#### Scenario: Remote URL processing

- **WHEN** processing a remote URL to a file
- **THEN** success summary shows the local output file path (not the URL)
