"""Tests for mojibake repair utilities."""

import gzip
from pathlib import Path

import pytest

from csvnorm.cli import main
from csvnorm.mojibake import detect_mojibake, find_mojibake_examples, repair_text, repair_file

FIXTURES_DIR = Path(__file__).parent.parent / "test"


def test_detect_mojibake_positive():
    text = "CittÃ  di prova"
    is_bad, score = detect_mojibake(text, sample_size=100)
    assert is_bad is True
    assert score > 0


def test_detect_mojibake_negative():
    text = "Città di prova"
    is_bad, score = detect_mojibake(text, sample_size=100)
    assert is_bad is False
    assert score >= 0


def test_detect_mojibake_invalid_sample():
    with pytest.raises(ValueError, match="sample_size must be non-negative"):
        detect_mojibake("test", sample_size=-1)


def test_detect_mojibake_force_mode():
    """Test that sample_size=0 forces repair without detection."""
    text = "Clean text with no mojibake"
    is_bad, score = detect_mojibake(text, sample_size=0)
    assert is_bad is True  # Force mode always returns True
    assert score == 0.0


def test_repair_text_changes():
    text = "CittÃ  di prova"
    repaired, fixed = repair_text(text)
    assert repaired is True
    assert fixed != text


def test_repair_file(tmp_path):
    input_path = tmp_path / "input.csv"
    output_path = tmp_path / "output.csv"
    input_path.write_text("Nome,Citta\nGianni,CittÃ \n", encoding="utf-8")

    repaired, path_used = repair_file(input_path, output_path, sample_size=500)

    assert repaired is True
    assert path_used == output_path
    assert output_path.exists()
    assert "Città" in output_path.read_text(encoding="utf-8")


@pytest.mark.skipif(
    not (FIXTURES_DIR / "alberi_messina_mojibake.csv").exists(),
    reason="Mojibake fixture not available",
)
def test_fix_mojibake_fixture(tmp_path):
    input_path = FIXTURES_DIR / "alberi_messina_mojibake.csv"
    output_path = tmp_path / "alberi_messina_fixed.csv"

    text = input_path.read_text(encoding="utf-8", errors="replace")
    patterns = ["Ã¨", "Ã²", "Â°", "Ã©", "Ãì", "Ãù"]
    assert any(pat in text for pat in patterns)

    exit_code = main(
        [str(input_path), "--fix-mojibake", "4000", "-o", str(output_path), "-f"]
    )
    assert exit_code == 0
    fixed_text = output_path.read_text(encoding="utf-8", errors="replace")
    assert not any(pat in fixed_text for pat in patterns)


def test_fix_mojibake_force_mode(tmp_path):
    """Test that --fix-mojibake 0 forces repair even when badness is low."""
    input_path = tmp_path / "input.csv"
    output_path = tmp_path / "output.csv"

    # Create file with subtle mojibake (low badness score)
    input_path.write_text("Nome,Descrizione\nTest,â€œQuotedâ€�\n", encoding="utf-8")

    # Verify it has the mojibake pattern
    text = input_path.read_text(encoding="utf-8")
    assert "â€œ" in text or "â€�" in text

    # Use force mode (sample_size=0)
    exit_code = main(
        [str(input_path), "--fix-mojibake", "0", "-o", str(output_path), "-f"]
    )
    assert exit_code == 0

    # Verify repair happened
    fixed_text = output_path.read_text(encoding="utf-8")
    assert "â€œ" not in fixed_text
    assert "â€�" not in fixed_text


def _late_mojibake(path: Path) -> Path:
    """CSV with mojibake only after the first 20,000 characters."""
    rows = "".join(f"{i},testo pulito\n" for i in range(2000))
    path.write_text(f"id,nome\n{rows}2000,CittÃ\xa0 di Forlì\n2001,perchÃ©\n", encoding="utf-8")
    return path


def test_default_checks_the_whole_text(tmp_path):
    """Mojibake far from the start of the file is found (issue #21)."""
    input_path = _late_mojibake(tmp_path / "input.csv")
    output_path = tmp_path / "output.csv"
    assert main([str(input_path), "--fix-mojibake", "-o", str(output_path)]) == 0
    fixed = output_path.read_text(encoding="utf-8")
    assert "perché" in fixed
    assert "Ã" not in fixed


def test_explicit_sample_size_limits_the_check(tmp_path):
    input_path = _late_mojibake(tmp_path / "input.csv")
    output_path = tmp_path / "output.csv"
    assert main([str(input_path), "--fix-mojibake", "5000", "-o", str(output_path)]) == 0
    assert "perchÃ©" in output_path.read_text(encoding="utf-8")


GARBLED = (
    "id,nome\n1,sÃ¬\n2,perchÃ©\n3,CittÃ\xa0\n4,piÃ¹\n"
    # enough plain text for the encoding detection
    + "".join(f"{i},testo senza accenti numero {i}\n" for i in range(5, 60))
)


class TestWarning:
    """Garbled text is reported when --fix-mojibake is not used (issue #40)."""

    @pytest.mark.parametrize("args", [[], ["-q"], ["--check"], ["-o", "out.csv"]])
    def test_warns_with_examples_and_same_exit_code(
        self, tmp_path, monkeypatch, capsys, args
    ):
        monkeypatch.chdir(tmp_path)
        Path("in.csv").write_text(GARBLED, encoding="utf-8")
        assert main(["in.csv", *args]) == 0
        out, err = capsys.readouterr()
        assert "Warning:" in err and "--fix-mojibake" in err
        assert "sÃ¬, perchÃ©, CittÃ" in err
        assert "piÃ¹" not in err  # three examples at most
        assert "Warning:" not in out

    def test_data_does_not_change(self, tmp_path, capsys):
        path = tmp_path / "in.csv"
        path.write_text(GARBLED, encoding="utf-8")
        main([str(path)])
        assert capsys.readouterr().out == GARBLED

    @pytest.mark.parametrize("args", [["--fix-mojibake"], ["--fix-mojibake", "0"]])
    def test_no_warning_when_repairing(self, tmp_path, capsys, args):
        path = tmp_path / "in.csv"
        path.write_text(GARBLED, encoding="utf-8")
        assert main([str(path), *args]) == 0
        assert "garbled" not in capsys.readouterr().err

    def test_no_warning_on_clean_accented_text(self, tmp_path, capsys):
        path = tmp_path / "in.csv"
        path.write_text(
            "id,nome\n1,è così perché\n2,“Libro” 10€ n° 5\n3,CITTÀ È PIÙ\n4,Łódź İstanbul\n",
            encoding="utf-8",
        )
        assert main([str(path)]) == 0
        assert "garbled" not in capsys.readouterr().err

    def test_gzip_warns_and_can_be_repaired(self, tmp_path, capsys):
        path = tmp_path / "in.csv.gz"
        path.write_bytes(gzip.compress(GARBLED.encode()))
        assert main([str(path)]) == 0
        assert "garbled" in capsys.readouterr().err
        assert main([str(path), "--fix-mojibake"]) == 0
        assert "perché" in capsys.readouterr().out

    def test_brackets_in_examples_are_printed(self, tmp_path, capsys):
        """Rich markup in the data must not be interpreted."""
        path = tmp_path / "in.csv"
        path.write_text("id,nome\n1,[red]sÃ¬[/x]\n", encoding="utf-8")
        assert main([str(path)]) == 0
        assert "[red]sÃ¬[/x]" in capsys.readouterr().err


def test_find_mojibake_examples_across_chunks_and_limit(tmp_path, monkeypatch):
    monkeypatch.setattr("csvnorm.mojibake._CHUNK_CHARS", 7)
    path = tmp_path / "in.csv"
    path.write_text("a,b\n" + "1,testo è\n" * 20 + "2,perchÃ©\n", encoding="utf-8")
    assert find_mojibake_examples(path) == ["perchÃ©"]
    assert find_mojibake_examples(path, max_chars=50) == []


def test_find_mojibake_examples_lists_a_word_once(tmp_path):
    path = tmp_path / "in.csv"
    path.write_text("a\nâ€œGesu-Mariaâ€\n", encoding="utf-8")
    assert len(find_mojibake_examples(path)) == 1


def test_find_mojibake_examples_ignores_a_corrupt_gzip(tmp_path):
    path = tmp_path / "in.csv.gz"
    path.write_bytes(b"\x1f\x8bnot a gzip")
    assert find_mojibake_examples(path) == []
