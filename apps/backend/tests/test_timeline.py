"""Chạy: pytest tests/test_timeline.py (cần ffmpeg + DB thật; trong sandbox dev dùng ORM
giả qua manual runner - xem README)."""
import subprocess

import pytest
from fastapi import HTTPException
from sqlmodel import Session

from app.models import Chapter, Project
from app.routers import timeline


def _make_audio(path, duration):
    subprocess.run(
        ["ffmpeg", "-y", "-f", "lavfi", "-i", f"sine=frequency=440:duration={duration}", str(path)],
        check=True, capture_output=True,
    )


def _setup(tmp_path, duration=5):
    session = Session()
    project = Project(title="T", topic="x")
    session.add(project)
    chapter = Chapter(project_id=project.id, order=0, title="Ch1")
    session.add(chapter)
    audio = tmp_path / "narration.wav"
    _make_audio(audio, duration)
    return session, chapter, audio


def test_create_track_invalid_type_raises_400(tmp_path):
    session, chapter, _ = _setup(tmp_path)
    with pytest.raises(HTTPException) as exc_info:
        timeline.create_track(chapter.id, timeline.TrackCreate(track_type="bogus", name="X"), session=session)
    assert exc_info.value.status_code == 400


def test_add_clip_missing_source_raises_400(tmp_path):
    session, chapter, _ = _setup(tmp_path)
    track = timeline.create_track(chapter.id, timeline.TrackCreate(track_type="audio", name="A1"), session=session)
    with pytest.raises(HTTPException) as exc_info:
        timeline.add_clip(track.id, timeline.ClipCreate(source_path="/khong/ton/tai.wav"), session=session)
    assert exc_info.value.status_code == 400


def test_add_clip_computes_correct_duration(tmp_path):
    session, chapter, audio = _setup(tmp_path)
    track = timeline.create_track(chapter.id, timeline.TrackCreate(track_type="audio", name="A1"), session=session)
    clip = timeline.add_clip(
        track.id, timeline.ClipCreate(source_path=str(audio), trim_in=1.0, trim_out=4.0), session=session
    )
    assert abs(clip.duration_sec - 3.0) < 0.2


def test_update_clip_trim_recomputes_duration(tmp_path):
    session, chapter, audio = _setup(tmp_path)
    track = timeline.create_track(chapter.id, timeline.TrackCreate(track_type="audio", name="A1"), session=session)
    clip = timeline.add_clip(track.id, timeline.ClipCreate(source_path=str(audio)), session=session)
    updated = timeline.update_clip_trim(clip.id, timeline.ClipTrimUpdate(trim_in=0.5, trim_out=4.5), session=session)
    assert abs(updated.duration_sec - 4.0) < 0.2


def test_render_trimmed_clip_produces_real_file(tmp_path):
    session, chapter, audio = _setup(tmp_path)
    track = timeline.create_track(chapter.id, timeline.TrackCreate(track_type="audio", name="A1"), session=session)
    clip = timeline.add_clip(
        track.id, timeline.ClipCreate(source_path=str(audio), trim_in=1.0, trim_out=3.0), session=session
    )
    result = timeline.render_trimmed_clip(clip.id, session=session)
    from pathlib import Path
    assert Path(result["trimmed_path"]).exists()


def test_keyframe_time_out_of_range_raises_400(tmp_path):
    session, chapter, audio = _setup(tmp_path)
    track = timeline.create_track(chapter.id, timeline.TrackCreate(track_type="audio", name="A1"), session=session)
    clip = timeline.add_clip(track.id, timeline.ClipCreate(source_path=str(audio)), session=session)
    with pytest.raises(HTTPException) as exc_info:
        timeline.add_keyframe(clip.id, timeline.KeyframeCreate(property="volume", time_sec=999, value=1.0), session=session)
    assert exc_info.value.status_code == 400


def test_keyframe_invalid_property_raises_400(tmp_path):
    session, chapter, audio = _setup(tmp_path)
    track = timeline.create_track(chapter.id, timeline.TrackCreate(track_type="audio", name="A1"), session=session)
    clip = timeline.add_clip(track.id, timeline.ClipCreate(source_path=str(audio)), session=session)
    with pytest.raises(HTTPException) as exc_info:
        timeline.add_keyframe(clip.id, timeline.KeyframeCreate(property="bogus", time_sec=1.0, value=1.0), session=session)
    assert exc_info.value.status_code == 400


def test_delete_track_with_clips_raises_400(tmp_path):
    session, chapter, audio = _setup(tmp_path)
    track = timeline.create_track(chapter.id, timeline.TrackCreate(track_type="audio", name="A1"), session=session)
    timeline.add_clip(track.id, timeline.ClipCreate(source_path=str(audio)), session=session)
    with pytest.raises(HTTPException) as exc_info:
        timeline.delete_track(track.id, session=session)
    assert exc_info.value.status_code == 400


def test_mix_chapter_audio_no_tracks_raises_400(tmp_path):
    session, chapter, _ = _setup(tmp_path)
    with pytest.raises(HTTPException) as exc_info:
        timeline.mix_chapter_audio(chapter.id, session=session)
    assert exc_info.value.status_code == 400


def test_mix_chapter_audio_success_skips_muted(tmp_path):
    session, chapter, audio = _setup(tmp_path)
    t1 = timeline.create_track(chapter.id, timeline.TrackCreate(track_type="audio", name="A1"), session=session)
    t2 = timeline.create_track(chapter.id, timeline.TrackCreate(track_type="audio", name="A2"), session=session)
    timeline.add_clip(t1.id, timeline.ClipCreate(source_path=str(audio)), session=session)
    timeline.add_clip(t2.id, timeline.ClipCreate(source_path=str(audio)), session=session)
    timeline.update_track(t2.id, timeline.TrackUpdate(muted=True), session=session)

    result = timeline.mix_chapter_audio(chapter.id, session=session)
    assert result["tracks_mixed"] == 1
    from pathlib import Path
    assert Path(result["mixdown_path"]).exists()


def test_duck_music_under_narration_track(tmp_path):
    session, chapter, audio = _setup(tmp_path)
    t_narr = timeline.create_track(chapter.id, timeline.TrackCreate(track_type="audio", name="A1"), session=session)
    t_music = timeline.create_track(chapter.id, timeline.TrackCreate(track_type="audio", name="A2"), session=session)
    timeline.add_clip(t_narr.id, timeline.ClipCreate(source_path=str(audio)), session=session)
    timeline.add_clip(t_music.id, timeline.ClipCreate(source_path=str(audio)), session=session)

    result = timeline.duck_music_under_narration_track(t_narr.id, t_music.id, session=session)
    from pathlib import Path
    assert Path(result["ducked_path"]).exists()


def test_duck_missing_track_raises_404(tmp_path):
    session, chapter, audio = _setup(tmp_path)
    t_music = timeline.create_track(chapter.id, timeline.TrackCreate(track_type="audio", name="A2"), session=session)
    with pytest.raises(HTTPException) as exc_info:
        timeline.duck_music_under_narration_track(999999, t_music.id, session=session)
    assert exc_info.value.status_code == 404


def _setup_image_clip(tmp_path):
    from app.services.storyboard import generate_placeholder_image

    session = Session()
    project = Project(title="T", topic="x")
    session.add(project)
    chapter = Chapter(project_id=project.id, order=0, title="Ch1")
    session.add(chapter)
    img_path = tmp_path / "scene.png"
    generate_placeholder_image("test", img_path)
    track = timeline.create_track(chapter.id, timeline.TrackCreate(track_type="video", name="V1"), session=session)
    clip = timeline.add_clip(track.id, timeline.ClipCreate(source_path=str(img_path), trim_out=2.0), session=session)
    return session, clip


def test_render_keyframe_preview_without_keyframes_raises_400(tmp_path):
    session, clip = _setup_image_clip(tmp_path)
    with pytest.raises(HTTPException) as exc_info:
        timeline.render_keyframe_preview(clip.id, session=session)
    assert exc_info.value.status_code == 400


def test_render_keyframe_preview_produces_real_video(tmp_path):
    session, clip = _setup_image_clip(tmp_path)
    timeline.add_keyframe(clip.id, timeline.KeyframeCreate(property="opacity", time_sec=0.0, value=0.0), session=session)
    timeline.add_keyframe(clip.id, timeline.KeyframeCreate(property="opacity", time_sec=clip.duration_sec, value=1.0), session=session)
    result = timeline.render_keyframe_preview(clip.id, fps=5, session=session)
    from pathlib import Path
    assert Path(result["preview_path"]).exists()
    assert result["properties_animated"] == ["opacity"]


def test_render_keyframe_preview_missing_clip_raises_404():
    session = Session()
    with pytest.raises(HTTPException) as exc_info:
        timeline.render_keyframe_preview(999999, session=session)
    assert exc_info.value.status_code == 404


def _setup_video_clip(tmp_path, duration=2.0):
    session = Session()
    project = Project(title="T", topic="x")
    session.add(project)
    chapter = Chapter(project_id=project.id, order=0, title="Ch1")
    session.add(chapter)
    video_path = tmp_path / "src.mp4"
    subprocess.run(
        ["ffmpeg", "-y", "-f", "lavfi", "-i", f"testsrc=size=320x240:rate=10:duration={duration}",
         "-c:v", "libx264", "-pix_fmt", "yuv420p", str(video_path)],
        check=True, capture_output=True,
    )
    track = timeline.create_track(chapter.id, timeline.TrackCreate(track_type="video", name="V1"), session=session)
    clip = timeline.add_clip(
        track.id, timeline.ClipCreate(source_path=str(video_path), trim_out=duration), session=session
    )
    return session, clip


def test_render_keyframe_preview_with_video_source_reports_source_type(tmp_path):
    """Test end-to-end qua router (không chỉ service layer đã test riêng ở
    test_keyframe_compositor.py) - xác nhận Clip có source_path là video thật sự đi qua
    nhánh trích frame + mux audio, và response báo đúng source_type."""
    session, clip = _setup_video_clip(tmp_path)
    timeline.add_keyframe(clip.id, timeline.KeyframeCreate(property="opacity", time_sec=0.0, value=0.3), session=session)
    timeline.add_keyframe(
        clip.id, timeline.KeyframeCreate(property="opacity", time_sec=clip.duration_sec, value=1.0), session=session
    )
    result = timeline.render_keyframe_preview(clip.id, fps=5, session=session)
    from pathlib import Path
    assert Path(result["preview_path"]).exists()
    assert result["source_type"] == "video"


def test_update_clip_position_changes_start_sec(tmp_path):
    session, chapter, audio = _setup(tmp_path)
    track = timeline.create_track(chapter.id, timeline.TrackCreate(track_type="audio", name="A1"), session=session)
    clip = timeline.add_clip(track.id, timeline.ClipCreate(source_path=str(audio), start_sec=0.0), session=session)
    updated = timeline.update_clip_position(clip.id, timeline.ClipPositionUpdate(start_sec=12.5), session=session)
    assert updated.start_sec == 12.5


def test_update_clip_position_does_not_touch_trim_or_duration(tmp_path):
    """Regression quan trọng: kéo-thả đổi VỊ TRÍ, không phải TRIM - phải giữ nguyên
    trim_in/trim_out/duration_sec hiện có, chỉ đổi start_sec."""
    session, chapter, audio = _setup(tmp_path)
    track = timeline.create_track(chapter.id, timeline.TrackCreate(track_type="audio", name="A1"), session=session)
    clip = timeline.add_clip(
        track.id, timeline.ClipCreate(source_path=str(audio), trim_in=1.0, trim_out=4.0), session=session
    )
    original_duration = clip.duration_sec
    updated = timeline.update_clip_position(clip.id, timeline.ClipPositionUpdate(start_sec=7.0), session=session)
    assert updated.trim_in == 1.0
    assert updated.trim_out == 4.0
    assert updated.duration_sec == original_duration


def test_update_clip_position_rejects_negative(tmp_path):
    session, chapter, audio = _setup(tmp_path)
    track = timeline.create_track(chapter.id, timeline.TrackCreate(track_type="audio", name="A1"), session=session)
    clip = timeline.add_clip(track.id, timeline.ClipCreate(source_path=str(audio)), session=session)
    with pytest.raises(HTTPException) as exc_info:
        timeline.update_clip_position(clip.id, timeline.ClipPositionUpdate(start_sec=-1.0), session=session)
    assert exc_info.value.status_code == 400


def test_update_clip_position_missing_clip_raises_404():
    session = Session()
    with pytest.raises(HTTPException) as exc_info:
        timeline.update_clip_position(999999, timeline.ClipPositionUpdate(start_sec=1.0), session=session)
    assert exc_info.value.status_code == 404
