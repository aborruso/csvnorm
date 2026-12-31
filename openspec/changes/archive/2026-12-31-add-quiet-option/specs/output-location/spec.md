## MODIFIED Requirements
### Requirement: Output file path specification
The system SHALL write output to the exact path specified by `-o/--output-file`, supporting both absolute and relative paths. When no output path is provided, or the path is exactly `-`, the system SHALL write output to stdout.

#### Scenario: Absolute path output
- **WHEN** a user runs `csvnorm data.csv -o /tmp/output.csv`
- **THEN** the output CSV is created at `/tmp/output.csv`
- **AND THEN** reject/temp files are placed in `/tmp/`

#### Scenario: Relative path output
- **WHEN** a user runs `csvnorm data.csv -o ../processed/data.csv`
- **THEN** the output CSV is created at `../processed/data.csv`
- **AND THEN** reject/temp files are placed in `../processed/`

#### Scenario: Default output location
- **WHEN** a user runs `csvnorm data.csv` without `-o`
- **THEN** the output CSV is written to stdout
- **AND THEN** no output file is created on disk

#### Scenario: Custom output filename and extension
- **WHEN** a user runs `csvnorm data.csv -o processed/output.txt`
- **THEN** the output file is created at `processed/output.txt`
- **AND THEN** no validation is performed on the file extension

#### Scenario: Dash as output
- **WHEN** a user runs `csvnorm data.csv -o -`
- **THEN** the output CSV is written to stdout, as without `-o`
- **AND THEN** no file named `-` is created

#### Scenario: File named dash
- **WHEN** a user runs `csvnorm data.csv -o ./-`
- **THEN** the output CSV is written to a file named `-`

#### Scenario: Dash with auto output
- **WHEN** a user runs `csvnorm data.csv -O -o -`
- **THEN** the system prints an error and exits with code 2
