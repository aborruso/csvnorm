"""-q/--quiet and "-o -" as seen by a caller (issue #38)."""

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from csvnorm import core

TEST_DIR = Path(__file__).resolve().parents[1] / "test"


@pytest.fixture
def cwd(tmp_path: Path) -> Path:
    shutil.copy(TEST_DIR / "utf8_basic.csv", tmp_path / "data.csv")
    shutil.copy(TEST_DIR / "malformed_rows.csv", tmp_path / "bad.csv")
    return tmp_path


def run(*args: str, cwd: Path, stdin: bytes | None = None) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, "-m", "csvnorm", *args],
        cwd=cwd, input=stdin, capture_output=True, check=False,
    )


def run_in_terminal(*args: str, cwd: Path) -> tuple[int, bytes]:
    """Run on a pseudo-terminal: exit code, and stdout and stderr together."""
    import pty

    master, slave = pty.openpty()
    proc = subprocess.Popen(
        [sys.executable, "-m", "csvnorm", *args],
        cwd=cwd, stdin=slave, stdout=slave, stderr=slave,
    )
    os.close(slave)
    out = b""
    while True:
        try:
            chunk = os.read(master, 4096)
        except OSError:  # Linux raises EIO when the child closes the terminal
            break
        if not chunk:
            break
        out += chunk
    os.close(master)
    return proc.wait(), out.replace(b"\r\n", b"\n")


class TestDashOutput:
    def test_same_as_no_output_option(self, cwd):
        plain = run("data.csv", cwd=cwd)
        dash = run("data.csv", "-o", "-", cwd=cwd)
        assert plain.stdout
        assert (dash.returncode, dash.stdout, dash.stderr) == (0, plain.stdout, plain.stderr)
        assert not (cwd / "-").exists()

    def test_stdin_to_stdout(self, cwd):
        data = (cwd / "data.csv").read_bytes()
        assert run("-", "-o", "-", cwd=cwd, stdin=data).stdout == run("data.csv", cwd=cwd).stdout

    def test_explicit_path_still_writes_a_file(self, cwd):
        r = run("data.csv", "-o", "./-", cwd=cwd)
        assert r.returncode == 0
        assert (cwd / "-").read_bytes() == run("data.csv", cwd=cwd).stdout

    def test_allowed_with_check(self, cwd):
        assert run("data.csv", "--check", "-o", "-", cwd=cwd).returncode == 0

    def test_conflicts_with_auto_output(self, cwd):
        r = run("data.csv", "-O", "-o", "-", cwd=cwd)
        assert r.returncode == 2
        assert b"cannot be used with -o" in r.stderr


class TestQuiet:
    def test_stdout_mode_prints_only_data(self, cwd):
        r = run("data.csv", "-q", cwd=cwd)
        assert (r.returncode, r.stderr) == (0, b"")
        assert r.stdout == run("data.csv", cwd=cwd).stdout

    @pytest.mark.parametrize("args", [["-o", "out.csv"], ["-O", "-f"], ["--check"]])
    def test_no_output_at_all_when_clean(self, cwd, args):
        shutil.copy(cwd / "data.csv", cwd / "My Data.csv")
        r = run("My Data.csv", "--quiet", *args, cwd=cwd)
        assert (r.returncode, r.stdout, r.stderr) == (0, b"", b"")

    @pytest.mark.parametrize("args", [[], ["-o", "out.csv"], ["--strict"]])
    def test_rejected_rows_are_still_reported(self, cwd, args):
        r = run("bad.csv", "-q", *args, cwd=cwd)
        assert r.returncode == 1
        assert b"Rejected rows: 2" in r.stderr
        assert b"Encoding:" not in r.stdout + r.stderr

    def test_check_still_reports_invalid(self, cwd):
        r = run("bad.csv", "-q", "--check", cwd=cwd)
        assert r.returncode == 1
        assert b"Invalid CSV" in r.stderr

    def test_errors_are_still_reported(self, cwd):
        r = run("missing.csv", "-q", cwd=cwd)
        assert r.returncode == 2
        assert b"Error:" in r.stderr

    def test_conflicts_with_verbose(self, cwd):
        r = run("data.csv", "-q", "-V", cwd=cwd)
        assert (r.returncode, r.stdout) == (2, b"")
        assert b"not allowed with" in r.stderr

    @pytest.mark.skipif(sys.platform == "win32", reason="needs a pseudo-terminal")
    def test_terminal_shows_only_data(self, cwd):
        """No spinner, blank lines or escape codes on a real terminal."""
        code, out = run_in_terminal("data.csv", "-q", cwd=cwd)
        assert (code, out) == (0, run("data.csv", cwd=cwd).stdout)

    @pytest.mark.skipif(sys.platform == "win32", reason="needs a pseudo-terminal")
    def test_terminal_still_shows_rejected_rows(self, cwd):
        code, out = run_in_terminal("bad.csv", "-q", cwd=cwd)
        assert code == 1
        assert b"Validation Failed" in out
        assert b"Done with errors" not in out


class TestDataOnStdout:
    """No summary or spinner when the data goes to stdout, unless -V."""

    @pytest.mark.parametrize("args", [[], ["-o", "-"]])
    def test_clean_input_prints_only_data(self, cwd, args):
        r = run("data.csv", *args, cwd=cwd)
        assert (r.returncode, r.stderr) == (0, b"")
        run("data.csv", "-o", "out.csv", cwd=cwd)
        assert r.stdout == (cwd / "out.csv").read_bytes()

    @pytest.mark.skipif(sys.platform == "win32", reason="needs a pseudo-terminal")
    def test_terminal_shows_only_data(self, cwd):
        code, out = run_in_terminal("data.csv", cwd=cwd)
        assert (code, out) == (0, run("data.csv", cwd=cwd).stdout)

    def test_verbose_shows_the_summary_on_stderr(self, cwd):
        r = run("data.csv", "-V", cwd=cwd)
        assert r.returncode == 0
        assert b"Encoding:" in r.stderr
        assert r.stdout == run("data.csv", cwd=cwd).stdout

    def test_rejected_rows_without_summary(self, cwd):
        r = run("bad.csv", cwd=cwd)
        assert r.returncode == 1
        assert r.stderr.count(b"Rejected rows:") == 1
        assert b"Encoding:" not in r.stderr

    def test_file_and_check_are_unchanged(self, cwd):
        assert b"Encoding:" in run("data.csv", "-o", "out.csv", cwd=cwd).stdout
        assert "✓ Valid CSV" in run("data.csv", "--check", cwd=cwd).stderr.decode()

    @pytest.mark.parametrize("options", [{}, {"quiet": True}, {"verbose": True}])
    def test_rejects_found_only_during_normalization(self, cwd, monkeypatch, capsys, options):
        """Validation passes, then the normalization fallback rejects a row."""

        def fallback(input_path, output_path, reject_file, **kwargs):
            output_path.write_text("a,b\n1,2\n")
            reject_file.write_text("line,error_message\n3,Too many columns\n")
            return {"delim": ";", "skip": 1}

        monkeypatch.setattr(core, "normalize_csv", fallback)
        assert core.process_csv(str(cwd / "data.csv"), None, **options) == 1
        captured = capsys.readouterr()
        assert captured.out == "a,b\n1,2\n"
        assert captured.err.count("Validation Failed") == 1
        assert "Too many columns" in captured.err


class TestTitleRow:
    """A title above the header is skipped with one warning, and no log lines."""

    @pytest.mark.parametrize("args", [[], ["-q"], ["--check"], ["-o", "out.csv"]])
    def test_one_warning(self, cwd, args):
        shutil.copy(TEST_DIR / "title_row_skip.csv", cwd / "title.csv")
        r = run("title.csv", *args, cwd=cwd)
        assert r.returncode == 0
        assert r.stderr.count(b"First line skipped") == 1
        assert b"INFO" not in r.stderr

    def test_no_warning_when_the_user_skips(self, cwd):
        shutil.copy(TEST_DIR / "title_row_skip.csv", cwd / "title.csv")
        r = run("title.csv", "-s", "1", cwd=cwd)
        assert (r.returncode, r.stderr) == (0, b"")

    def test_verbose_keeps_the_details(self, cwd):
        shutil.copy(TEST_DIR / "title_row_skip.csv", cwd / "title.csv")
        assert b"Header anomaly detected" in run("title.csv", "-V", cwd=cwd).stderr
