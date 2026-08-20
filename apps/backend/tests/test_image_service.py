"""Chạy: pytest tests/test_image_service.py

Trong sandbox dev (Linux, không cài mflux) MLXImageProvider LUÔN raise RuntimeError - đây
là hành vi ĐÚNG cần test (không phải giả lập/mock), để đảm bảo generate_image_with_fallback()
thật sự rơi xuống PlaceholderImageProvider và pipeline không bao giờ vỡ vì thiếu model.
"""
import pytest

from app.services.image_service import (
    MLXImageProvider,
    PlaceholderImageProvider,
    build_scene_image_prompt,
    generate_image_with_fallback,
)


def test_placeholder_provider_always_generates_real_file(tmp_path):
    provider = PlaceholderImageProvider()
    out = tmp_path / "scene.png"
    provider.generate("test narration", out, size=(320, 180))
    assert out.exists()


def test_mlx_provider_raises_clear_error_when_not_installed(tmp_path):
    """Regression: đảm bảo lỗi thiếu mflux là RuntimeError có thông báo cài đặt rõ ràng,
    không phải FileNotFoundError/subprocess lỗi mập mờ khó debug cho người dùng cuối."""
    provider = MLXImageProvider()
    with pytest.raises(RuntimeError, match="mflux"):
        provider.generate("test", tmp_path / "x.png", size=(320, 180))


def test_generate_image_with_fallback_falls_back_to_placeholder(tmp_path):
    out = tmp_path / "scene.png"
    result = generate_image_with_fallback(
        "test prompt", out, providers=[MLXImageProvider(), PlaceholderImageProvider()]
    )
    assert result.success is True
    assert result.provider_used == "placeholder"
    assert out.exists()
    assert any("mlx_image" in a and "lỗi" in a for a in result.attempts)
    assert any("placeholder: OK" in a for a in result.attempts)


def test_generate_image_with_fallback_all_providers_fail(tmp_path):
    class AlwaysFails:
        name = "always_fails"

        def generate(self, prompt, out_path, size=(1920, 1080)):
            raise RuntimeError("giả lập lỗi provider")

    out = tmp_path / "scene.png"
    result = generate_image_with_fallback("test", out, providers=[AlwaysFails()])
    assert result.success is False
    assert result.provider_used is None
    assert not out.exists()


def test_build_scene_image_prompt_includes_narration_and_style():
    prompt = build_scene_image_prompt(
        "Trưng Trắc phất cờ khởi nghĩa", style="flat historical cartoon", location="Mê Linh", camera="wide shot"
    )
    assert "Trưng Trắc" in prompt
    assert "flat historical cartoon" in prompt
    assert "Mê Linh" in prompt
    assert "wide shot" in prompt


def test_build_scene_image_prompt_prefers_character_prompt_when_given():
    character_prompt = "Character: Trung Trac | Era: 40 AD"
    prompt = build_scene_image_prompt("narration", character_prompt=character_prompt)
    assert character_prompt in prompt
