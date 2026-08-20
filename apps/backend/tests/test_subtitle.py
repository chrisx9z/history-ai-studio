"""Regression test cho bug tìm được lúc dry-run Phase 1: wrap_subtitle() cắt mất chữ
nếu narration dài hơn 2 dòng, và QC cũ không bắt được vì tự kiểm bằng chính hàm đã cắt.
Chạy: pytest tests/test_subtitle.py
"""
from app.services.subtitle import (
    SubtitleCue,
    cues_to_srt,
    split_narration_into_cues,
    srt_covers_all_words,
    would_truncate,
    wrap_subtitle,
)

LONG_TEXT = (
    "Day la mot cau tuong thuat lich su rat dai de kiem tra quy tac xuong dong "
    "cua subtitle co dung khong"
)
SHORT_TEXT = "Cau ngan."


def test_wrap_subtitle_short_text_no_truncation():
    assert wrap_subtitle(SHORT_TEXT) == SHORT_TEXT


def test_wrap_subtitle_max_2_lines():
    wrapped = wrap_subtitle(LONG_TEXT)
    assert len(wrapped.split("\n")) <= 2


def test_would_truncate_detects_long_narration():
    assert would_truncate(LONG_TEXT) is True
    assert would_truncate(SHORT_TEXT) is False


def test_split_narration_into_cues_preserves_all_words():
    """Bug cũ: wrap_subtitle() cắt mất "subtitle co dung khong" ở cuối câu dài.
    split_narration_into_cues() phải giữ đủ 100% số từ gốc."""
    cues = split_narration_into_cues(LONG_TEXT, start=0.0, end=10.0)
    recovered = " ".join(c.text.replace("\n", " ") for c in cues).split()
    assert recovered == LONG_TEXT.split()


def test_split_narration_into_cues_timing_covers_full_range_without_overlap():
    cues = split_narration_into_cues(LONG_TEXT, start=0.0, end=10.0)
    assert cues[0].start == 0.0
    assert cues[-1].end == 10.0
    for a, b in zip(cues, cues[1:]):
        assert a.end <= b.start + 1e-9


def test_split_narration_into_cues_each_chunk_fits_2_lines():
    cues = split_narration_into_cues(LONG_TEXT, start=0.0, end=10.0, max_chars=40)
    for cue in cues:
        assert len(cue.text.split("\n")) <= 2


def test_cues_to_srt_format():
    srt = cues_to_srt([SubtitleCue(start=1.5, end=3.25, text=SHORT_TEXT)])
    assert "00:00:01,500 --> 00:00:03,250" in srt
    assert SHORT_TEXT in srt


def test_empty_narration_does_not_crash():
    cues = split_narration_into_cues("", start=0.0, end=5.0)
    assert len(cues) == 1
    assert cues[0].text == ""


def test_srt_covers_all_words_true_when_properly_split():
    cues = split_narration_into_cues(LONG_TEXT, start=0.0, end=10.0)
    srt = cues_to_srt(cues)
    assert srt_covers_all_words(LONG_TEXT, srt) is True


def test_srt_covers_all_words_false_when_words_missing():
    truncated_srt = "1\n00:00:00,000 --> 00:00:02,000\nDay la mot cau\n"
    assert srt_covers_all_words(LONG_TEXT, truncated_srt) is False


def test_srt_covers_all_words_detects_repeated_word_shortfall():
    """Không chỉ kiểm tra tập từ (set) mà phải đếm đúng số lần - narration có từ lặp lại
    2 lần nhưng SRT chỉ còn 1 lần vẫn phải bị coi là thiếu chữ."""
    narration = "lich su lich su Viet Nam"
    srt_missing_one_repeat = "1\n00:00:00,000 --> 00:00:02,000\nlich su Viet Nam\n"
    assert srt_covers_all_words(narration, srt_missing_one_repeat) is False
