# Tasks: update-stdout-summary

## 1. Tests first

- [x] 1.1 `data.csv` and `data.csv -o -`: stdout holds the CSV, stderr is empty; on a pseudo-terminal only the CSV is printed, with no escape codes → verify: they fail on the current code
- [x] 1.2 `data.csv -V`: summary on stderr, stdout identical to the run without `-V`
- [x] 1.3 `bad.csv`: validation report on stderr, no summary, exit code 1
- [x] 1.4 Rejected rows found only during normalization: report on stderr, exit code 1, also with `-q`
- [x] 1.5 `-o FILE` and `--check`: output as before

## 2. Implementation

- [x] 2.1 `core.py`: in stdout mode without `-V` and without `--check`, behave as with `quiet` → verify: 1.1, 1.2, 1.3, 1.5 pass
- [x] 2.2 `core.py`: show the validation report before the data when rejects appear only during normalization, once only → verify: 1.4 passes
- [x] 2.4 One warning for skipped title rows; detection details at debug level (added on request)
- [x] 2.3 Update existing tests that expect the summary in stdout mode (such as `tests/test_encoding_option.py`)

## 3. Documentation

- [x] 3.1 `--help` (`Output`, `-q`, `-V`), README, CLAUDE.md → verify: `tests/test_agent_help.py` passes
- [x] 3.2 `LOG.md`

## 4. Final checks

- [x] 4.1 Full test suite (447 passed, 1 xfailed, 1 xpassed), mypy clean, ruff same findings as before the change, `openspec validate --strict`
- [x] 4.2 `csvnorm data.csv | vd -f csv` in tmux: clean screen without `-q`
