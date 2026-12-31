"""Mojibake detection and repair utilities."""

from __future__ import annotations

import gzip
import re
import sys
import zlib
from pathlib import Path

import ftfy
import ftfy.badness
from ftfy import TextFixerConfig

DEFAULT_MOJIBAKE_SAMPLE = sys.maxsize  # the whole text

# Without --fix-mojibake, garbled text is only looked for up to this point
WARN_MAX_CHARS = 50_000_000
_CHUNK_CHARS = 2**20
_WORD_END = re.compile(r'[^\s,;|"]{0,40}$')
_WORD_START = re.compile(r'[^\s,;|"]{0,40}')


def detect_mojibake(text: str, sample_size: int) -> tuple[bool, float]:
    """Detect mojibake in a text sample using ftfy badness.

    Args:
        text: Full text content.
        sample_size: Number of characters to sample from start of text.
                     Use 0 to force repair without detection (skip badness check).

    Returns:
        Tuple of (is_bad, badness_score).
    """
    if sample_size < 0:
        raise ValueError("sample_size must be non-negative")

    # Force mode: skip detection, always repair
    if sample_size == 0:
        return True, 0.0

    sample = text[:sample_size] if len(text) > sample_size else text
    badness_score = ftfy.badness.badness(sample)
    # Same answer as ftfy.badness.is_bad, without a second pass over the text
    return badness_score > 0, badness_score


def repair_text(text: str) -> tuple[bool, str]:
    """Repair mojibake in text using ftfy.

    Uses uncurl_quotes=False to preserve curly quotes, which prevents
    triple-quote issues when DuckDB normalizes CSV files.

    Returns:
        Tuple of (was_repaired, repaired_text).
    """
    config = TextFixerConfig(uncurl_quotes=False)
    fixed_text = ftfy.fix_text(text, config=config)
    return fixed_text != text, fixed_text


def repair_file(
    input_path: Path, output_path: Path, sample_size: int
) -> tuple[bool, Path]:
    """Repair mojibake in a UTF-8 file.

    Args:
        input_path: Path to UTF-8 text file.
        output_path: Path to write repaired content.
        sample_size: Number of characters to sample for detection.
                     Use 0 to force repair without detection.

    Returns:
        Tuple of (was_repaired, path_to_use).
    """
    text = input_path.read_text(encoding="utf-8")
    is_bad, _ = detect_mojibake(text, sample_size)
    if not is_bad:
        return False, input_path

    repaired, fixed_text = repair_text(text)
    if not repaired:
        return False, input_path

    output_path.write_text(fixed_text, encoding="utf-8")
    return True, output_path


def find_mojibake_examples(
    path: Path, max_examples: int = 3, max_chars: int = WARN_MAX_CHARS
) -> list[str]:
    """Return the first distinct garbled words of a UTF-8 file, plain or gzip.

    Reads in chunks, up to ``max_chars`` characters.
    """
    opener = gzip.open if path.suffix.lower() == ".gz" else open
    examples: list[str] = []
    done = 0
    try:
        with opener(path, "rt", encoding="utf-8", errors="ignore") as f:
            while done < max_chars and (chunk := f.read(_CHUNK_CHARS)):
                chunk += f.readline(1024)  # do not cut a word in two
                done += len(chunk)
                if chunk.isascii():  # every ftfy pattern needs a non-ASCII character
                    continue
                word_end = 0
                for match in ftfy.badness.BADNESS_RE.finditer(chunk):
                    start, end = match.span()
                    if start < word_end:  # same word as the previous match
                        continue
                    before = _WORD_END.search(chunk[max(0, start - 40) : start])
                    after = _WORD_START.match(chunk[end : end + 40])
                    word = "".join(m.group() for m in (before, match, after) if m)
                    word_end = end + (len(after.group()) if after else 0)
                    word = word.strip()
                    if word not in examples:
                        examples.append(word)
                        if len(examples) == max_examples:
                            return examples
    except (OSError, EOFError, zlib.error):
        pass  # only a hint: a real read error or corrupt gzip is reported later
    return examples
