# Change: No summary or spinner when the data goes to stdout

## Why

In `csvnorm data.csv | vd -f csv` the data in the pipe is clean, but the summary goes to stderr, that is to the terminal, over the screen VisiData is drawing (reproduced with 1.6.0). On a plain terminal the summary looks like part of the CSV. `-q` avoids both, but the user has to know it.

Checking whether stdout is a terminal does not help: here it is a pipe, and csvnorm cannot know that the program reading it uses the whole screen.

ADR 003 already decided this ("Success table not shown in stdout mode", and no TTY detection): the summary on stderr was added later.

## What Changes

- **BREAKING** (stderr only): when the data goes to stdout (default or `-o -`), no spinner and no summary
- `-V` still shows them with the data on stdout, together with the debug log
- Rejected rows found only during normalization (different fallback dialect) are reported on stderr before the data: today, in stdout mode, only the summary mentions them
- A title row skipped above the header gives one warning instead of three `INFO` log lines, now shown only with `-V`
- Unchanged: data, exit codes, warnings, validation report, errors, `-o FILE`, `-O`, `--check`, `-q`

## Impact

- Affected specs: `processing-summary`
- Affected code: `src/csvnorm/core.py`, `src/csvnorm/cli.py` (help), README, CLAUDE.md
- `csvnorm data.csv > clean.csv` no longer shows encoding, row count or progress: use `-o clean.csv`, or `-V`
- Scripts that read the summary from stderr in stdout mode need `-V` or `-o`
- Release: 1.7.0, with the change stated in the release notes
