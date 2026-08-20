"""Chạy: pytest tests/test_keyframe_compositor.py (cần Pillow + ffmpeg cho phần video)."""
import subprocess

import pytest
from PIL import Image

from app.services.keyframe_compositor import (
    KeyframePoint,
    apply_frame_properties,
    extract_video_frames,
    interpolate_value,
    is_video_source,
    mux_audio_from_source,
    render_keyframe_preview_frames,
)


def _make_solid_red(tmp_path):
    path = tmp_path / "src.png"
    Image.new("RGBA", (200, 200), (255, 0, 0, 255)).save(path)
    return path


def _make_test_video(tmp_path, name, duration=2.0, size="320x240", rate=10, with_audio=False):
    """Video tổng hợp thật bằng ffmpeg lavfi (testsrc = hoạ tiết chuyển động + timer đọc
    được, sine = tông thuần) - dùng để test extract_video_frames/mux_audio_from_source bằng
    ffmpeg THẬT thay vì mock, khớp phong cách test đã dùng cho render_service/audio_mixer."""
    path = tmp_path / name
    cmd = ["ffmpeg", "-y", "-f", "lavfi", "-i", f"testsrc=size={size}:rate={rate}:duration={duration}"]
    if with_audio:
        cmd += ["-f", "lavfi", "-i", f"sine=frequency=440:duration={duration}"]
    cmd += ["-c:v", "libx264", "-pix_fmt", "yuv420p"]
    if with_audio:
        cmd += ["-c:a", "aac", "-shortest"]
    cmd += [str(path)]
    result = subprocess.run(cmd, capture_output=True, text=True)
    assert result.returncode == 0, f"ffmpeg tạo video test thất bại: {result.stderr[-500:]}"
    return path


def _has_audio_stream(path) -> bool:
    result = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "a", "-show_entries", "stream=index",
         "-of", "csv=p=0", str(path)],
        capture_output=True, text=True,
    )
    return bool(result.stdout.strip())


def test_interpolate_value_linear_midpoint():
    kfs = [KeyframePoint(0.0, 0.0), KeyframePoint(2.0, 1.0)]
    assert abs(interpolate_value(kfs, 1.0) - 0.5) < 1e-9


def test_interpolate_value_clamps_before_and_after():
    kfs = [KeyframePoint(0.0, 0.0), KeyframePoint(2.0, 1.0)]
    assert interpolate_value(kfs, -1.0) == 0.0
    assert interpolate_value(kfs, 5.0) == 1.0


def test_interpolate_value_ease_in_is_nonlinear():
    kfs = [KeyframePoint(0.0, 0.0), KeyframePoint(2.0, 1.0, easing="ease_in")]
    # ease_in(t)=t^2, tai midpoint t=0.5 -> gia tri 0.25, khong phai 0.5 (linear)
    assert abs(interpolate_value(kfs, 1.0) - 0.25) < 1e-9


def test_interpolate_value_empty_raises():
    with pytest.raises(ValueError):
        interpolate_value([], 1.0)


def test_apply_frame_properties_opacity_actually_blends_pixels(tmp_path):
    src = _make_solid_red(tmp_path)
    out_full = tmp_path / "full.png"
    apply_frame_properties(src, out_full, opacity=1.0, canvas_size=(400, 400))
    out_half = tmp_path / "half.png"
    apply_frame_properties(src, out_half, opacity=0.5, canvas_size=(400, 400))

    center_full = Image.open(out_full).convert("RGB").getpixel((200, 200))
    center_half = Image.open(out_half).convert("RGB").getpixel((200, 200))
    assert center_half[0] < center_full[0]
    assert 100 < center_half[0] < 160


def test_apply_frame_properties_scale_shrinks_drawn_region(tmp_path):
    src = _make_solid_red(tmp_path)
    out = tmp_path / "small.png"
    apply_frame_properties(src, out, scale=0.5, canvas_size=(400, 400))
    img = Image.open(out).convert("RGB")
    assert img.getpixel((100, 200))[0] < 50  # ngoai vung anh sau khi scale nho lai
    assert img.getpixel((200, 200))[0] > 200  # trong vung anh


def test_apply_frame_properties_invalid_source_raises_valueerror(tmp_path):
    bad_file = tmp_path / "not_an_image.txt"
    bad_file.write_text("khong phai anh")
    with pytest.raises(ValueError):
        apply_frame_properties(bad_file, tmp_path / "out.png")


def test_render_keyframe_preview_frames_count_and_fade(tmp_path):
    src = _make_solid_red(tmp_path)
    frames = render_keyframe_preview_frames(
        src,
        {"opacity": [KeyframePoint(0.0, 0.0), KeyframePoint(1.0, 1.0)]},
        clip_duration_sec=1.0,
        work_dir=tmp_path / "preview",
        fps=5,
    )
    assert len(frames) == 5
    first = Image.open(frames[0]).convert("RGB").getpixel((960, 540))
    last = Image.open(frames[-1]).convert("RGB").getpixel((960, 540))
    assert first[0] < last[0]


def test_render_keyframe_preview_frames_zero_duration_raises(tmp_path):
    src = _make_solid_red(tmp_path)
    with pytest.raises(ValueError):
        render_keyframe_preview_frames(src, {}, 0.0, tmp_path / "bad")


def test_is_video_source_detects_by_extension(tmp_path):
    assert is_video_source(tmp_path / "clip.mp4") is True
    assert is_video_source(tmp_path / "clip.mov") is True
    assert is_video_source(tmp_path / "clip.png") is False
    assert is_video_source(tmp_path / "clip.wav") is False


def test_extract_video_frames_returns_exact_count_and_valid_images(tmp_path):
    video = _make_test_video(tmp_path, "src.mp4", duration=2.0)
    frames = extract_video_frames(video, tmp_path / "frames", n_frames=6, fps=3)
    assert len(frames) == 6
    for f in frames:
        img = Image.open(f)
        assert img.size[0] > 0 and img.size[1] > 0


def test_extract_video_frames_content_differs_across_time(tmp_path):
    """testsrc vẽ hoạ tiết chuyển động theo thời gian - frame đầu và frame cuối PHẢI khác
    pixel nhau, đây là bằng chứng trực tiếp rằng đang trích frame THẬT theo thời điểm, không
    phải lặp lại 1 frame tĩnh (đúng giới hạn cũ đã sửa - xem module docstring)."""
    video = _make_test_video(tmp_path, "src.mp4", duration=2.0)
    frames = extract_video_frames(video, tmp_path / "frames", n_frames=6, fps=3)
    first = list(Image.open(frames[0]).convert("RGB").getdata())
    last = list(Image.open(frames[-1]).convert("RGB").getdata())
    assert first != last


def test_extract_video_frames_start_sec_skips_ahead(tmp_path):
    """2 lần trích cùng 1 video nhưng start_sec khác nhau phải cho ra frame đầu KHÁC nhau -
    chứng minh start_sec (khớp Clip.trim_in) thật sự có tác dụng, không bị bỏ qua."""
    video = _make_test_video(tmp_path, "src.mp4", duration=4.0)
    frames_a = extract_video_frames(video, tmp_path / "a", n_frames=3, fps=3, start_sec=0.0)
    frames_b = extract_video_frames(video, tmp_path / "b", n_frames=3, fps=3, start_sec=2.0)
    pixels_a = list(Image.open(frames_a[0]).convert("RGB").getdata())
    pixels_b = list(Image.open(frames_b[0]).convert("RGB").getdata())
    assert pixels_a != pixels_b


def test_extract_video_frames_raises_when_requesting_more_than_video_has(tmp_path):
    video = _make_test_video(tmp_path, "src.mp4", duration=1.0)
    with pytest.raises(RuntimeError, match="chỉ trích được"):
        extract_video_frames(video, tmp_path / "frames", n_frames=100, fps=10)


def test_extract_video_frames_zero_n_frames_raises(tmp_path):
    video = _make_test_video(tmp_path, "src.mp4", duration=1.0)
    with pytest.raises(ValueError):
        extract_video_frames(video, tmp_path / "frames", n_frames=0, fps=5)


def test_render_keyframe_preview_frames_with_video_source_composites_real_frames(tmp_path):
    """Test cốt lõi của tính năng mới: nguồn là VIDEO (không phải ảnh tĩnh) - mỗi frame
    preview phải phản ánh đúng nội dung thật của video nguồn tại thời điểm đó (khác nhau
    theo thời gian), KHÔNG lặp lại 1 khung hình tĩnh như hành vi cũ."""
    video = _make_test_video(tmp_path, "src.mp4", duration=2.0)
    frames = render_keyframe_preview_frames(
        video, {}, clip_duration_sec=2.0, work_dir=tmp_path / "preview", fps=4,
        canvas_size=(320, 240),
    )
    assert len(frames) == 8
    first = list(Image.open(frames[0]).convert("RGB").getdata())
    last = list(Image.open(frames[-1]).convert("RGB").getdata())
    assert first != last, "frame đầu và cuối giống hệt nhau - có vẻ đang lặp lại 1 frame tĩnh"


def test_render_keyframe_preview_frames_with_video_source_respects_start_sec(tmp_path):
    video = _make_test_video(tmp_path, "src.mp4", duration=4.0)
    frames_no_offset = render_keyframe_preview_frames(
        video, {}, clip_duration_sec=1.0, work_dir=tmp_path / "no_offset", fps=4, source_start_sec=0.0,
    )
    frames_offset = render_keyframe_preview_frames(
        video, {}, clip_duration_sec=1.0, work_dir=tmp_path / "offset", fps=4, source_start_sec=2.0,
    )
    a = list(Image.open(frames_no_offset[0]).convert("RGB").getdata())
    b = list(Image.open(frames_offset[0]).convert("RGB").getdata())
    assert a != b


def test_mux_audio_from_source_keeps_audio_when_present(tmp_path):
    composited = _make_test_video(tmp_path, "composited_no_audio.mp4", duration=1.0, with_audio=False)
    source = _make_test_video(tmp_path, "source_with_audio.mp4", duration=1.0, with_audio=True)
    out = tmp_path / "out.mp4"
    result = mux_audio_from_source(composited, source, out)
    assert result == out
    assert out.exists()
    assert _has_audio_stream(out) is True


def test_mux_audio_from_source_falls_back_to_copy_when_source_has_no_audio(tmp_path):
    composited = _make_test_video(tmp_path, "composited_no_audio.mp4", duration=1.0, with_audio=False)
    source = _make_test_video(tmp_path, "source_no_audio.mp4", duration=1.0, with_audio=False)
    out = tmp_path / "out.mp4"
    result = mux_audio_from_source(composited, source, out)
    assert result == out
    assert out.exists()
    assert _has_audio_stream(out) is False
    assert out.read_bytes() == composited.read_bytes(), "khong co audio -> phai copy nguyen composited"
