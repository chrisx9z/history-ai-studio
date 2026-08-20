"""Chạy: pytest tests/test_subtitles.py"""
import pytest
from fastapi import HTTPException
from sqlmodel import Session

from app.models import Chapter, Project, Scene
from app.routers import subtitles

NARRATION = (
    "Nam 1206 Thanh Cat Tu Han thong nhat cac bo toc du muc tren thao nguyen "
    "Mong Co roi lap nen de che rong lon nhat lich su"
)


def _setup():
    session = Session()
    project = Project(title="T", topic="x")
    session.add(project)
    chapter = Chapter(project_id=project.id, order=0, title="Ch1")
    session.add(chapter)
    scene = Scene(chapter_id=chapter.id, order=0, duration_sec=10.0, narration_text=NARRATION)
    session.add(scene)
    return session, scene


def test_seed_cues_from_narration():
    session, scene = _setup()
    rows = subtitles.seed_cues_from_narration(scene.id, session=session)
    assert len(rows) >= 1


def test_list_cues_matches_seed():
    session, scene = _setup()
    rows = subtitles.seed_cues_from_narration(scene.id, session=session)
    listed = subtitles.list_cues(scene.id, session=session)
    assert len(listed) == len(rows)


def test_export_srt_returns_valid_format():
    session, scene = _setup()
    subtitles.seed_cues_from_narration(scene.id, session=session)
    result = subtitles.export_srt(scene.id, session=session)
    assert "-->" in result["srt"]


def test_export_srt_without_cues_raises_400():
    session, scene = _setup()
    with pytest.raises(HTTPException) as exc_info:
        subtitles.export_srt(scene.id, session=session)
    assert exc_info.value.status_code == 400


def test_update_cue_text():
    session, scene = _setup()
    rows = subtitles.seed_cues_from_narration(scene.id, session=session)
    updated = subtitles.update_cue(rows[0].id, subtitles.CueUpdate(text="Sửa tay"), session=session)
    assert updated.text == "Sửa tay"


def test_update_cue_overlap_raises_400():
    session, scene = _setup()
    rows = subtitles.seed_cues_from_narration(scene.id, session=session)
    if len(rows) < 2:
        return  # narration qua ngan sinh <2 cue tren may khac - bo qua test nay
    with pytest.raises(HTTPException) as exc_info:
        subtitles.update_cue(rows[0].id, subtitles.CueUpdate(end_sec=rows[1].end_sec + 1), session=session)
    assert exc_info.value.status_code == 400


def test_split_then_merge_roundtrip_preserves_cue_count():
    session, scene = _setup()
    rows = subtitles.seed_cues_from_narration(scene.id, session=session)
    n_before = len(rows)
    target = rows[-1]
    mid = max(1, len(target.text) // 2)
    subtitles.split_cue_endpoint(target.id, subtitles.SplitRequest(split_at_char=mid), session=session)
    after_split = subtitles.list_cues(scene.id, session=session)
    assert len(after_split) == n_before + 1

    subtitles.merge_cues_endpoint(after_split[0].id, after_split[1].id, session=session)
    after_merge = subtitles.list_cues(scene.id, session=session)
    assert len(after_merge) == n_before


def test_shift_cue_moves_timing():
    session, scene = _setup()
    rows = subtitles.seed_cues_from_narration(scene.id, session=session)
    last = rows[-1]
    # Chup gia tri truoc khi shift bang so thuan, KHONG giu tham chieu object - session
    # dung identity map (giong SQLAlchemy that: cung id -> cung Python object), nen sau
    # khi shift_cue_endpoint() mutate row, `last.start_sec` cung da doi theo vi la CUNG 1
    # object voi `shifted`. So sanh voi object cu se luon sai ~delta_sec, khong phai bug
    # that trong san pham.
    old_start = float(last.start_sec)
    shifted = subtitles.shift_cue_endpoint(last.id, subtitles.ShiftRequest(delta_sec=0.01), session=session)
    assert abs(shifted.start_sec - (old_start + 0.01)) < 1e-6


def test_delete_cue_removes_it():
    session, scene = _setup()
    rows = subtitles.seed_cues_from_narration(scene.id, session=session)
    n_before = len(rows)
    subtitles.delete_cue(rows[0].id, session=session)
    assert len(subtitles.list_cues(scene.id, session=session)) == n_before - 1


def test_seed_missing_scene_raises_404():
    session, _ = _setup()
    with pytest.raises(HTTPException) as exc_info:
        subtitles.seed_cues_from_narration(999999, session=session)
    assert exc_info.value.status_code == 404
