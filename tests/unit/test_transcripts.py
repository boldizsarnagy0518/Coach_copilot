"""Transcript files in the formats that a user is likely to have."""

from src.transcripts import load_transcript, parse_transcript


def test_srt_vtt_and_youtube_copy_give_the_same_lines():
    srt = "1\n00:00:04,000 --> 00:00:08,000\nBrace first.\n\n2\n01:02:03,500 --> 01:02:05,000\nThen squat.\n"
    vtt = "WEBVTT\nKind: captions\n\n00:04.000 --> 00:08.000 align:start\n<c>Brace</c> first.\n\n01:02:03.500 --> 01:02:05.000\nThen squat.\n"
    copied = "0:04\nBrace first.\n1:02:03\nThen squat.\n"
    expected = [(4, "Brace first."), (3723, "Then squat.")]
    assert parse_transcript(srt) == parse_transcript(vtt) == parse_transcript(copied) == expected


def test_plain_text_has_no_time(tmp_path):
    path = tmp_path / "Talk.txt"
    path.write_text("Just a text.", encoding="utf-8")
    assert [(d.page_content, d.metadata) for d in load_transcript(path)] == [
        ("Just a text.", {"source": "Talk"})
    ]


def test_passages_keep_their_start_and_overlap(tmp_path):
    path = tmp_path / "Long.txt"
    path.write_text("".join(f"0:{i:02}\nLine {i} {'x' * 200}\n" for i in range(6)), encoding="utf-8")
    docs = load_transcript(path)
    assert [d.metadata["place"] for d in docs] == ["0:00", "0:02", "0:04"]
    assert "Line 2 " in docs[0].page_content and "Line 2 " in docs[1].page_content
