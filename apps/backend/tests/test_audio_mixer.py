"""Chạy: pytest tests/test_audio_mixer.py (cần ffmpeg với filter sidechaincompress/adelay/amix)"""
import subprocess

import pytest

from app.services.audio_mixer import MixerInput, duck_background_under_narration, mix_audio_tracks
from app.services.render_service import get_audio_duration_sec


def _make_audio(path, duration, freq=440):
    subprocess.run(
        ["ffmpeg", "-y", "-f", "lavfi", "-i", f"sine=frequency={freq}:duration={duration}", str(path)],
        check=True, capture_output=True,
    )


def test_mix_two_tracks_with_delay(tmp_path):
    narration = tmp_path / "narration.wav"
    music = tmp_path / "music.wav"
    _make_audio(narration, 4)
    _make_audio(music, 8, freq=220)
    out = tmp_path / "mixed.wav"
    mix_audio_tracks(
        [MixerInput(path=narration, start_sec=0.0, volume_db=0.0),
         MixerInput(path=music, start_sec=1.0, volume_db=-10.0)],
        out,
    )
    assert abs(get_audio_duration_sec(out) - 9.0) < 0.3


def test_mix_with_total_duration_cap(tmp_path):
    narration = tmp_path / "narration.wav"
    music = tmp_path / "music.wav"
    _make_audio(narration, 4)
    _make_audio(music, 8, freq=220)
    out = tmp_path / "mixed.wav"
    mix_audio_tracks(
        [MixerInput(path=narration), MixerInput(path=music, volume_db=-6.0)], out, total_duration_sec=3.0
    )
    assert abs(get_audio_duration_sec(out) - 3.0) < 0.2


def test_mix_empty_inputs_raises(tmp_path):
    with pytest.raises(ValueError):
        mix_audio_tracks([], tmp_path / "bad.wav")


def test_mix_negative_start_sec_raises(tmp_path):
    narration = tmp_path / "narration.wav"
    _make_audio(narration, 2)
    with pytest.raises(ValueError):
        mix_audio_tracks([MixerInput(path=narration, start_sec=-1.0)], tmp_path / "bad.wav")


def test_duck_background_under_narration_produces_real_output(tmp_path):
    narration = tmp_path / "narration.wav"
    music = tmp_path / "music.wav"
    _make_audio(narration, 4)
    _make_audio(music, 8, freq=220)
    out = tmp_path / "ducked.wav"
    duck_background_under_narration(narration, music, out)
    assert out.exists() and out.stat().st_size > 1000
    assert abs(get_audio_duration_sec(out) - 4.0) < 0.3
