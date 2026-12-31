# Change: Warn when the text looks garbled

## Why

Issue #40. A garbled file is valid UTF-8, so csvnorm said `Success` with 16,895 garbled sequences in the Messina file of issue #21.

## What Changes

- Without `--fix-mojibake`, a warning on stderr with up to 3 examples, also with `-q` and `--check`. Data and exit code do not change
- Only the first 50 million characters are checked, in chunks (about 6 s on 60 MB of clean accented text)
- `--fix-mojibake` now works on `.gz` input, where it was ignored without a message

## Impact

- Affected specs: `mojibake-repair`. Archive after `update-mojibake-detection-scope`: both modify the same requirement
- Affected code: `src/csvnorm/mojibake.py`, `src/csvnorm/core.py`, README
