## ADDED Requirements
### Requirement: Quiet mode

With `-q/--quiet` the system SHALL NOT print the progress spinner, the processing summary or the `--check` success message. Warnings, the validation report and errors SHALL still be printed on stderr, and exit codes SHALL NOT change.

#### Scenario: Clean input in stdout mode

- **WHEN** a user runs `csvnorm data.csv -q` on a valid file
- **THEN** stdout holds only the normalized CSV
- **AND** stderr is empty

#### Scenario: Clean input in file mode or with check

- **WHEN** a user runs `csvnorm data.csv -q -o out.csv` or `csvnorm data.csv -q --check` on a valid file
- **THEN** stdout and stderr are empty
- **AND** the exit code is 0

#### Scenario: Rejected rows

- **WHEN** a user runs csvnorm with `-q` on a file with invalid rows
- **THEN** the validation report is printed on stderr, without the summary
- **AND** the exit code is 1

#### Scenario: Quiet with verbose

- **WHEN** a user passes both `-q` and `-V`
- **THEN** the system prints a usage error and exits with code 2
