"""Chạy: pytest tests/test_character_consistency.py
Regression test cho bug tìm được lúc dry-run: similarity ban đầu dùng histogram
cosine similarity, cho 2 màu GẦN GIỐNG NHAU ra điểm 0.0 (sai). Đã đổi sang mean absolute
pixel difference.
"""
from types import SimpleNamespace

from PIL import Image

from app.services.character_consistency import (
    build_character_prompt,
    image_similarity,
    is_consistent,
)


def test_identical_images_score_near_1(tmp_path):
    img = Image.new("RGB", (100, 100), color=(120, 80, 40))
    p1, p2 = tmp_path / "a.png", tmp_path / "b.png"
    img.save(p1)
    img.save(p2)
    assert image_similarity(p1, p2) > 0.99


def test_very_different_images_score_near_0(tmp_path):
    p1, p2 = tmp_path / "black.png", tmp_path / "white.png"
    Image.new("RGB", (100, 100), color=(0, 0, 0)).save(p1)
    Image.new("RGB", (100, 100), color=(255, 255, 255)).save(p2)
    assert image_similarity(p1, p2) < 0.05


def test_close_colors_score_high_not_zero(tmp_path):
    """Regression chính: bug cũ (histogram cosine) cho case này ra 0.0 dù 2 màu gần
    như giống hệt nhau bằng mắt thường."""
    p1, p2 = tmp_path / "a.png", tmp_path / "b.png"
    Image.new("RGB", (100, 100), color=(120, 80, 40)).save(p1)
    Image.new("RGB", (100, 100), color=(125, 82, 38)).save(p2)
    score = image_similarity(p1, p2)
    assert score > 0.9, f"mau gan giong nhau phai cho score cao, duoc {score}"


def test_is_consistent_threshold():
    assert is_consistent(0.8, threshold=0.75) is True
    assert is_consistent(0.5, threshold=0.75) is False


def test_build_character_prompt_includes_all_key_fields():
    char = SimpleNamespace(
        name="Napoleon Bonaparte",
        era="Napoleonic Wars",
        visual_style="flat historical cartoon",
        face_shape="round",
        face_eyes="small dark eyes",
        face_hair="short dark brown",
        wardrobe_sets_json='["general_uniform_1796"]',
    )
    prompt = build_character_prompt(char, "standing on a hill", camera="slow push in")
    assert "Napoleon Bonaparte" in prompt
    assert "general_uniform_1796" in prompt
    assert "slow push in" in prompt
    assert "standing on a hill" in prompt


def test_build_character_prompt_handles_missing_optional_fields():
    char = SimpleNamespace(
        name="Unnamed Soldier",
        era=None,
        visual_style="flat historical cartoon",
        face_shape=None,
        face_eyes=None,
        face_hair=None,
        wardrobe_sets_json="[]",
    )
    prompt = build_character_prompt(char, "walking")
    assert "Unnamed Soldier" in prompt
