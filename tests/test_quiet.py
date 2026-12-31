"""-q/--quiet and "-o -" as seen by a caller (issue #38)."""

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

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
