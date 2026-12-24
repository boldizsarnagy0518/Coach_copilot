"""Reads transcripts of coaching videos that the user added as files."""

import re
from pathlib import Path

from langchain_core.documents import Document

_CUE = re.compile(r"^((?:\d{1,2}:)?\d{1,2}:\d{2})(?:[.,]\d+)?\s*-->")
_TIME_LINE = re.compile(r"^(?:\d{1,2}:)?\d{1,2}:\d{2}$")
PASSAGE = 450


def _seconds(text: str) -> int:
    total = 0
    for part in text.split(":"):
        total = total * 60 + int(part)
    return total


def _clock(seconds: int) -> str:
    hours, rest = divmod(seconds, 3600)
    return f"{hours}:{rest // 60:02}:{rest % 60:02}" if hours else f"{rest // 60}:{rest % 60:02}"


def parse_transcript(text: str) -> list[tuple[int | None, str]]:
    """(start in seconds, text) for each line. Works with .srt, .vtt, YouTube copies and plain text."""
    lines, start = [], None
    for raw in text.lstrip("\ufeff").splitlines():
        line = raw.strip()
        if cue := _CUE.match(line):
            start = _seconds(cue.group(1))
        elif _TIME_LINE.match(line):
            start = _seconds(line)
        elif line and not line.isdigit() and not line.startswith(("WEBVTT", "NOTE", "Kind:", "Language:")):
            line = re.sub(r"<[^>]+>", "", line)
            if not lines or lines[-1][1] != line:  # automatic subtitles repeat lines
                lines.append((start, line))
    return lines


def load_transcript(path: Path) -> list[Document]:
    """Passages of a video. Each one knows where it starts and overlaps the next by one line."""
    lines = parse_transcript(path.read_text(encoding="utf-8"))
    docs, current = [], []
    for i, line in enumerate(lines):
        current.append(line)
        last = i == len(lines) - 1
        if last or sum(len(text) for _, text in current) >= PASSAGE:
            start = current[0][0]
            metadata = {"source": path.stem}
            if start is not None:
                metadata["place"] = _clock(start)
            docs.append(Document(" ".join(text for _, text in current), metadata=metadata))
            current = [] if last else current[-1:]
    return docs
