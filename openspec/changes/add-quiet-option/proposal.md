# Change: Add `-q/--quiet` and accept `-o -` as stdout

## Why

Issue #38. On a terminal the summary (stderr) is mixed with the data (stdout), and `2>/dev/null` hides warnings, rejected rows and errors too. `-o -` creates a file named `-`, while `-` as input already means stdin.

## What Changes

- New option `-q/--quiet`: no spinner, no summary, no `✓ Valid CSV` with `--check`. Warnings, the validation report and errors stay on stderr; exit codes are unchanged. Not allowed with `-V/--verbose`
- `-o -` is the same as no `-o`. `-o ./-` still writes a file named `-`; `-O -o -` is an error like any `-O` with `-o`

ADR 003 rejected `--quiet` as a replacement for the stdout and file modes; here it is an addition to both.

## Impact

- Affected specs: `output-location`, `processing-summary`
- Affected code: `src/csvnorm/cli.py`, `src/csvnorm/core.py`, README
- Default output does not change
