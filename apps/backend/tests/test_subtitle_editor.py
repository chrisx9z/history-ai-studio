"""Chạy: pytest tests/test_subtitle_editor.py (thuần, không cần ffmpeg/DB)"""
import pytest

from app.services.subtitle_editor import (
    EditableCue,
    merge_cues,
    renumber,
    shift_cue_timing,
    split_cue,
    validate_no_overlap,
)


def test_validate_no_overlap_valid_cues():
    cues = [EditableCue(0, 0.0, 2.0, "xin chao"), EditableCue(1, 2.0, 4.0, "the gioi")]
    assert validate_no_overlap(cues) == []


def test_validate_no_overlap_detects_overlap():
    cues = [EditableCue(0, 0.0, 3.0, "a"), EditableCue(1, 2.0, 4.0, "b")]
    assert len(validate_no_overlap(cues)) == 1


def test_validate_no_overlap_detects_start_after_end():
    cues = [EditableCue(0, 2.0, 1.0, "a")]
    assert len(validate_no_overlap(cues)) == 1


def test_split_cue_preserves_all_words_and_timing():
    c = EditableCue(0, 0.0, 10.0, "Nam 1206 Thanh Cat Tu Han thong nhat cac bo toc Mong Co")
    a, b = split_cue(c, split_at_char=20)
    assert set((a.text + " " + b.text).split()) == set(c.text.split())
    assert a.start_sec == c.start_sec
    assert b.end_sec == c.end_sec
    assert abs(a.end_sec - b.start_sec) < 1e-9


def test_split_cue_empty_text_raises():
    with pytest.raises(ValueError):
        split_cue(EditableCue(0, 0, 1, ""), 1)


def test_split_cue_single_word_raises():
    with pytest.raises(ValueError):
        split_cue(EditableCue(0, 0, 1, "Mongolia"), 3)


def test_merge_cues_joins_text_and_spans_time():
    m = merge_cues(EditableCue(0, 0.0, 2.0, "xin chao"), EditableCue(1, 2.0, 4.0, "the gioi"))
    assert m.text == "xin chao the gioi"
    assert m.start_sec == 0.0 and m.end_sec == 4.0


def test_shift_cue_timing_moves_both_ends():
    s = shift_cue_timing(EditableCue(0, 2.0, 4.0, "x"), -1.0)
    assert s.start_sec == 1.0 and s.end_sec == 3.0


def test_shift_cue_timing_negative_start_raises():
    with pytest.raises(ValueError):
        shift_cue_timing(EditableCue(0, 0.5, 2.0, "x"), -1.0)


def test_renumber_sorts_by_time_and_reassigns_order():
    unordered = [EditableCue(5, 3.0, 4.0, "b"), EditableCue(2, 0.0, 1.0, "a")]
    r = renumber(unordered)
    assert [c.order for c in r] == [0, 1]
    assert r[0].text == "a" and r[1].text == "b"
