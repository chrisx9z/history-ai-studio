"""Chạy: pytest tests/test_projects.py
Test DELETE /projects/{id} - trước bản này KHÔNG có cách nào xoá 1 project đã tạo. Verify
cascade xoá THẬT xuống mọi bảng con (Chapter/Scene/Track/Clip/Keyframe/SubtitleCueRow/
MapScene/Character/CharacterAsset/Source/Claim/AiVideoSpend/RenderJob), không chỉ xoá
Project rồi để lại rác."""
from fastapi import HTTPException
from sqlmodel import Session, select

from app.models import (
    AiVideoSpend,
    Chapter,
    Character,
    CharacterAsset,
    Claim,
    Clip,
    Keyframe,
    MapScene,
    Project,
    RenderJob,
    Scene,
    Source,
    SubtitleCueRow,
    Track,
)
from app.routers import projects as projects_router


def _build_full_project(session: Session) -> Project:
    """Dựng 1 project có ĐỦ mọi loại dữ liệu con (không chỉ Chapter) để test cascade thật -
    thiếu 1 bảng nào đó trong lúc dựng sẽ khiến test không phát hiện được nếu quên xoá bảng
    đó trong delete_project()."""
    project = Project(title="Full", topic="x")
    session.add(project)

    chapter = Chapter(project_id=project.id, order=0, title="Ch1")
    session.add(chapter)

    scene = Scene(chapter_id=chapter.id, order=0, narration_text="abc")
    session.add(scene)

    session.add(MapScene(scene_id=scene.id))
    session.add(SubtitleCueRow(scene_id=scene.id, order=0, start_sec=0.0, end_sec=1.0, text="abc"))

    track = Track(chapter_id=chapter.id, track_type="video", name="V1")
    session.add(track)
    clip = Clip(track_id=track.id, source_path="/tmp/x.png")
    session.add(clip)
    session.add(Keyframe(clip_id=clip.id, property="opacity", time_sec=0.0, value=1.0))

    character = Character(project_id=project.id, name="Trưng Trắc")
    session.add(character)
    session.add(CharacterAsset(character_id=character.id, asset_type="master", label="neutral", image_path="/tmp/c.png"))

    session.add(Source(project_id=project.id, title="Nguồn 1"))
    session.add(Claim(project_id=project.id, text="Claim 1"))
    session.add(AiVideoSpend(project_id=project.id, scene_id=scene.id, provider_name="mock", cost_usd=0.1))
    session.add(RenderJob(project_id=project.id, scope="scene", target_id=scene.id))

    return project


def test_delete_project_removes_project_row():
    session = Session()
    project = _build_full_project(session)
    result = projects_router.delete_project(project.id, session=session)
    assert result == {"project_id": project.id, "deleted": True}
    assert session.get(Project, project.id) is None


def test_delete_project_cascades_to_every_child_table():
    session = Session()
    project = _build_full_project(session)
    projects_router.delete_project(project.id, session=session)

    assert session.exec(select(Chapter).where(Chapter.project_id == project.id)).all() == []
    assert session.exec(select(Scene)).all() == [], "Scene phải bị xoá theo Chapter cha"
    assert session.exec(select(MapScene)).all() == [], "MapScene phải bị xoá theo Scene cha"
    assert session.exec(select(SubtitleCueRow)).all() == [], "SubtitleCueRow phải bị xoá theo Scene cha"
    assert session.exec(select(Track)).all() == [], "Track phải bị xoá theo Chapter cha"
    assert session.exec(select(Clip)).all() == [], "Clip phải bị xoá theo Track cha"
    assert session.exec(select(Keyframe)).all() == [], "Keyframe phải bị xoá theo Clip cha"
    assert session.exec(select(Character).where(Character.project_id == project.id)).all() == []
    assert session.exec(select(CharacterAsset)).all() == [], "CharacterAsset phải bị xoá theo Character cha"
    assert session.exec(select(Source).where(Source.project_id == project.id)).all() == []
    assert session.exec(select(Claim).where(Claim.project_id == project.id)).all() == []
    assert session.exec(select(AiVideoSpend).where(AiVideoSpend.project_id == project.id)).all() == []
    assert session.exec(select(RenderJob).where(RenderJob.project_id == project.id)).all() == []


def test_delete_project_does_not_touch_other_projects():
    """Regression quan trọng: cascade phải lọc đúng theo project_id, không xoá nhầm dữ liệu
    của project khác chỉ vì cùng nằm trong DB."""
    session = Session()
    victim = _build_full_project(session)
    survivor = _build_full_project(session)

    projects_router.delete_project(victim.id, session=session)

    assert session.get(Project, survivor.id) is not None
    assert len(session.exec(select(Chapter).where(Chapter.project_id == survivor.id)).all()) == 1
    assert len(session.exec(select(Character).where(Character.project_id == survivor.id)).all()) == 1
    assert len(session.exec(select(Source).where(Source.project_id == survivor.id)).all()) == 1


def test_delete_project_404_for_missing_project():
    session = Session()
    try:
        projects_router.delete_project(999999, session=session)
        assert False, "phải raise HTTPException"
    except HTTPException as e:
        assert e.status_code == 404
