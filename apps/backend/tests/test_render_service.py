"""Regression test cho bug thứ 2 tìm được lúc dry-run Phase 1: `-shortest` cho duration
SAI một cách nhất quán khi ghép ảnh loop + 1 track audio trên ffmpeg build trong sandbox
Linux (đo audio 4.7s nhưng clip ra 6.8s, lặp lại y hệt qua nhiều lần chạy). Đã đổi qua
dùng `-t {duration}` rõ ràng - test này giữ hành vi đó không bị regress.

Chạy: pytest tests/test_render_service.py (cần ffmpeg/ffprobe có trong PATH - có sẵn
trên macOS, đã verify chạy được trong sandbox Linux CI cũng có ffmpeg).
"""
import subprocess

import pytest

from app.services.render_service import (
    concat_clips,
    get_audio_duration_sec,
    render_scene,
)
from app.services.storyboard import generate_placeholder_image
from app.services.subtitle import SubtitleCue, cues_to_srt


@pytest.fixture
def sample_audio(tmp_path):
    audio_path = tmp_path / "voice.wav"
    subprocess.run(
        ["ffmpeg", "-y", "-f", "lavfi", "-i", "sine=frequency=440:duration=4.7", str(audio_path)],
        check=True,
        capture_output=True,
    )
    return audio_path


@pytest.fixture
def sample_image(tmp_path):
    img_path = tmp_path / "scene.png"
    generate_placeholder_image("test narration", img_path)
    return img_path


def test_get_audio_duration_sec_matches_generated_audio(sample_audio):
    assert abs(get_audio_duration_sec(sample_audio) - 4.7) < 0.05


def test_render_scene_without_audio_uses_explicit_duration(tmp_path, sample_image):
    out_path = tmp_path / "out.mp4"
    render_scene(sample_image, None, duration_sec=3.0, out_path=out_path)
    assert out_path.exists()
    assert abs(get_audio_duration_sec(out_path) - 3.0) < 0.2


def test_render_scene_with_audio_matches_audio_duration_not_shortest_flag(
    tmp_path, sample_image, sample_audio
):
    """Đây là test bug chính: trước khi sửa, dùng -shortest cho ra 6.8s dù audio chỉ
    4.7s. Sau khi sửa dùng -t explicit, duration clip phải khớp với audio thật (sai
    số cho phép do rounding theo fps, không quá 0.3s)."""
    real_duration = get_audio_duration_sec(sample_audio)
    out_path = tmp_path / "out_with_audio.mp4"
    render_scene(sample_image, sample_audio, duration_sec=real_duration, out_path=out_path)
    probed = get_audio_duration_sec(out_path)
    assert abs(probed - real_duration) < 0.3, (
        f"duration clip ({probed}s) lệch quá nhiều so với audio thật ({real_duration}s) "
        "- có thể bug -shortest đã quay lại"
    )


def test_render_scene_with_subtitle_burn_does_not_change_duration(
    tmp_path, sample_image, sample_audio
):
    real_duration = get_audio_duration_sec(sample_audio)
    srt_path = tmp_path / "scene.srt"
    srt_path.write_text(cues_to_srt([SubtitleCue(start=0, end=real_duration, text="Test subtitle")]))

    out_path = tmp_path / "out_with_srt.mp4"
    render_scene(sample_image, sample_audio, real_duration, out_path, srt_path=srt_path)
    probed = get_audio_duration_sec(out_path)
    assert abs(probed - real_duration) < 0.3


def test_concat_clips_single_clip(tmp_path, sample_image):
    clip = tmp_path / "clip.mp4"
    render_scene(sample_image, None, duration_sec=1.5, out_path=clip)
    out_path = tmp_path / "concat.mp4"
    concat_clips([clip], out_path)
    assert out_path.exists()


def test_concat_clips_multiple_clips_sums_durations(tmp_path, sample_image):
    clip_a = tmp_path / "a.mp4"
    clip_b = tmp_path / "b.mp4"
    render_scene(sample_image, None, duration_sec=2.0, out_path=clip_a)
    render_scene(sample_image, None, duration_sec=3.0, out_path=clip_b)
    out_path = tmp_path / "concat.mp4"
    concat_clips([clip_a, clip_b], out_path)
    assert abs(get_audio_duration_sec(out_path) - 5.0) < 0.3
