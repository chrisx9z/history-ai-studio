"""Chạy: pytest tests/test_timeline_editor.py (cần ffmpeg)"""
import subprocess

import pytest

from app.services.timeline_editor import effective_clip_duration, get_media_duration_sec, trim_media


def _make_audio(path, duration):
    subprocess.run(
        ["ffmpeg", "-y", "-f", "lavfi", "-i", f"sine=frequency=440:duration={duration}", str(path)],
        check=True, capture_output=True,
    )


def _make_video(path, duration):
    subprocess.run(
        ["ffmpeg", "-y", "-f", "lavfi", "-i", f"testsrc=duration={duration}:size=320x240:rate=25",
         "-c:v", "libx264", "-pix_fmt", "yuv420p", str(path)],
        check=True, capture_output=True,
    )


def test_trim_media_middle_segment(tmp_path):
    src = tmp_path / "src.wav"
    _make_audio(src, 6)
    out = tmp_path / "out.wav"
    trim_media(src, 1.0, 4.0, out)
    assert abs(get_media_duration_sec(out) - 3.0) < 0.3


def test_trim_media_open_ended(tmp_path):
    src = tmp_path / "src.wav"
    _make_audio(src, 6)
    out = tmp_path / "out.wav"
    trim_media(src, 2.0, None, out)
    assert abs(get_media_duration_sec(out) - 4.0) < 0.3


def test_trim_media_video_fallback_reencode(tmp_path):
    src = tmp_path / "src.mp4"
    _make_video(src, 5)
    out = tmp_path / "out.mp4"
    trim_media(src, 1.5, 3.5, out)
    assert abs(get_media_duration_sec(out) - 2.0) < 0.3


def test_trim_media_invalid_range_raises(tmp_path):
    src = tmp_path / "src.wav"
    _make_audio(src, 6)
    with pytest.raises(ValueError):
        trim_media(src, 3.0, 2.0, tmp_path / "bad.wav")


def test_effective_clip_duration_with_trim_out():
    assert effective_clip_duration(__file__, 1.0, 4.0) == 3.0


def test_effective_clip_duration_invalid_raises():
    with pytest.raises(ValueError):
        effective_clip_duration(__file__, 5.0, 2.0)


def test_effective_clip_duration_static_image_without_trim_out_raises_clear_error(tmp_path):
    """Regression cho bug tìm được lúc dry-run Phase 5: ảnh tĩnh (dùng cho Keyframe
    preview) không có "duration" trong ffprobe -> trước đây rò ra KeyError thô, giờ phải
    là ValueError rõ ràng hướng dẫn truyền trim_out."""
    from PIL import Image

    img_path = tmp_path / "static.png"
    Image.new("RGB", (100, 100), (255, 0, 0)).save(img_path)
    with pytest.raises(ValueError):
        effective_clip_duration(img_path, 0.0, None)


def test_effective_clip_duration_static_image_with_trim_out_works(tmp_path):
    from PIL import Image

    img_path = tmp_path / "static2.png"
    Image.new("RGB", (100, 100), (255, 0, 0)).save(img_path)
    assert effective_clip_duration(img_path, 0.0, 3.0) == 3.0
