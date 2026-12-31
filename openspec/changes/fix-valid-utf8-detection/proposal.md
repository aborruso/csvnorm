# Change: Never guess the encoding of valid UTF-8

## Why

Issue #43. `charset_normalizer` can take a small valid UTF-8 file for Korean or Chinese: 20 rows with `sì` came out as `s챙`, with `Success` and exit code 0.

## What Changes

- A file that decodes as strict UTF-8 is `utf-8` (or `ascii`) at any size. Until now this check was used only above 50 MiB
- UTF-16/32 BOM, NUL bytes, ISO-2022 and HZ still use `charset_normalizer`

A file in another encoding whose bytes happen to be valid UTF-8 is read as UTF-8: rare, limited to very short texts; `-e` covers it.

## Impact

- Affected specs: `encoding-detection`
- Affected code: `src/csvnorm/encoding.py` (`detect_encoding`)
