"""Chạy: pytest tests/test_scene_splitter.py"""
from app.services.scene_splitter import split_into_scenes


def test_splits_multiple_sentences():
    text = "Cau mot. Cau hai. Cau ba. Cau bon."
    scenes = split_into_scenes(text, max_sentences_per_scene=1)
    assert scenes == ["Cau mot.", "Cau hai.", "Cau ba.", "Cau bon."]


def test_groups_by_max_sentences_per_scene():
    text = "Cau mot. Cau hai. Cau ba. Cau bon."
    scenes = split_into_scenes(text, max_sentences_per_scene=2)
    assert scenes == ["Cau mot. Cau hai.", "Cau ba. Cau bon."]


def test_single_sentence_returns_one_scene():
    assert split_into_scenes("Chi mot cau.") == ["Chi mot cau."]


def test_empty_narration_returns_single_empty_scene():
    """Edge case tìm được lúc dry-run: text rỗng không được crash, phải trả về [""]
    để pipeline phía trên (tạo Scene trong DB) không bị lỗi vì list rỗng."""
    assert split_into_scenes("") == [""]
