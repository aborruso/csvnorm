# Change: Check the whole text for mojibake by default

## Why

Issue #21. `--fix-mojibake` looked only at the first 5000 characters: in a real file the first garbled character is at 24,385, so nothing was repaired and nothing was said.

## What Changes

- Without a number, `--fix-mojibake` checks the whole text (already read in memory)
- `N` still limits the check to the first `N` characters, `0` still forces the repair

## Impact

- Affected specs: `mojibake-repair`
- Affected code: `src/csvnorm/mojibake.py`, `src/csvnorm/cli.py` (help), README
- Files with mojibake only after the first 5000 characters are now repaired
