from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlmodel import Session, select
from app.db import get_session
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

router = APIRouter(prefix="/projects", tags=["projects"])


class UpdateProjectRequest(BaseModel):
    """Chỉ cho sửa các trường settings người dùng thực sự chỉnh được từ UI - KHÔNG nhận
    nguyên object Project để tránh client vô tình ghi đè `id`/`status` (status do pipeline
    render tự quản lý, không phải người dùng đặt tay)."""

    title: str | None = None
    topic: str | None = None
    target_duration_sec: int | None = None
    narrator_voice: str | None = None
    style: str | None = None


@router.post("", response_model=Project)
def create_project(project: Project, session: Session = Depends(get_session)):
    session.add(project)
    session.commit()
    session.refresh(project)
    return project


@router.get("", response_model=list[Project])
def list_projects(session: Session = Depends(get_session)):
    return session.exec(select(Project)).all()


@router.get("/{project_id}", response_model=Project)
def get_project(project_id: int, session: Session = Depends(get_session)):
    """LƯU Ý (bug tìm được lúc code review): session.get() trả None nếu không tìm thấy.
    Trước đây trả thẳng None với response_model=Project -> FastAPI raise 500
    ResponseValidationError (lỗi khó hiểu) thay vì 404 rõ ràng."""
    project = session.get(Project, project_id)
    if project is None:
        raise HTTPException(404, f"Project {project_id} không tồn tại")
    return project


def _delete_chapter_cascade(chapter: Chapter, session: Session) -> None:
    """Xoá 1 Chapter + toàn bộ dữ liệu con của nó (Scene/Track/Clip/Keyframe/
    SubtitleCueRow/MapScene) - tách riêng hàm này để `delete_project` gọi lại cho từng
    chapter mà không lặp code."""
    scenes = session.exec(select(Scene).where(Scene.chapter_id == chapter.id)).all()
    for scene in scenes:
        for map_scene in session.exec(select(MapScene).where(MapScene.scene_id == scene.id)).all():
            session.delete(map_scene)
        for cue in session.exec(select(SubtitleCueRow).where(SubtitleCueRow.scene_id == scene.id)).all():
            session.delete(cue)
        session.delete(scene)

    tracks = session.exec(select(Track).where(Track.chapter_id == chapter.id)).all()
    for track in tracks:
        clips = session.exec(select(Clip).where(Clip.track_id == track.id)).all()
        for clip in clips:
            for kf in session.exec(select(Keyframe).where(Keyframe.clip_id == clip.id)).all():
                session.delete(kf)
            session.delete(clip)
        session.delete(track)

    session.delete(chapter)


@router.delete("/{project_id}")
def delete_project(project_id: int, session: Session = Depends(get_session)):
    """Xoá Project + TOÀN BỘ dữ liệu con (cascade thật qua DB, không dựa vào ON DELETE
    CASCADE của SQLite vì SQLModel/FastAPI ở đây không bật foreign_keys pragma) - trước bản
    này KHÔNG có cách nào xoá 1 project đã tạo, kể cả project tạo thử/nhập nhầm tên.

    CHỈ xoá dữ liệu trong DB, KHÔNG xoá file trên đĩa (ảnh/audio/video đã render trong
    `projects_dir`) - khớp hành vi mọi endpoint DELETE khác trong codebase này (vd
    `delete_clip`/`delete_track` ở routers/timeline.py cũng chỉ xoá DB row, không đụng
    file), để tránh xoá nhầm dữ liệu người dùng chưa kịp backup nếu logic path có sai sót.
    Thứ tự xoá: Chapter (cascade Scene/Track/Clip/Keyframe/SubtitleCueRow/MapScene qua
    `_delete_chapter_cascade`) -> Character (cascade CharacterAsset) -> Source/Claim/
    AiVideoSpend/RenderJob (bảng phẳng, tham chiếu thẳng project_id) -> Project."""
    project = session.get(Project, project_id)
    if project is None:
        raise HTTPException(404, f"Project {project_id} không tồn tại")

    for chapter in session.exec(select(Chapter).where(Chapter.project_id == project_id)).all():
        _delete_chapter_cascade(chapter, session)

    for character in session.exec(select(Character).where(Character.project_id == project_id)).all():
        for asset in session.exec(select(CharacterAsset).where(CharacterAsset.character_id == character.id)).all():
            session.delete(asset)
        session.delete(character)

    for source in session.exec(select(Source).where(Source.project_id == project_id)).all():
        session.delete(source)
    for claim in session.exec(select(Claim).where(Claim.project_id == project_id)).all():
        session.delete(claim)
    for spend in session.exec(select(AiVideoSpend).where(AiVideoSpend.project_id == project_id)).all():
        session.delete(spend)
    for job in session.exec(select(RenderJob).where(RenderJob.project_id == project_id)).all():
        session.delete(job)

    session.delete(project)
    session.commit()
    return {"project_id": project_id, "deleted": True}


@router.patch("/{project_id}", response_model=Project)
def update_project(
    project_id: int, body: UpdateProjectRequest, session: Session = Depends(get_session)
):
    """Sửa settings project (chủ yếu để UI đổi `narrator_voice` sau khi xem danh sách giọng
    từ GET /voices - trước đây narrator_voice mắc kẹt ở "default" vĩnh viễn vì không có
    endpoint nào sửa được). Dùng PATCH (không phải PUT) + exclude_unset để client chỉ gửi
    đúng field muốn đổi, không vô tình xoá trắng field khác thành None."""
    project = session.get(Project, project_id)
    if project is None:
        raise HTTPException(404, f"Project {project_id} không tồn tại")

    updates = body.model_dump(exclude_unset=True, exclude_none=True)
    if "target_duration_sec" in updates and updates["target_duration_sec"] <= 0:
        raise HTTPException(400, "target_duration_sec phải lớn hơn 0")
    for field, value in updates.items():
        setattr(project, field, value)

    session.add(project)
    session.commit()
    session.refresh(project)
    return project
