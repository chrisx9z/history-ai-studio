"""Scene Graph router - Phase 5. 1 endpoint duy nhất trả về toàn bộ cây
Project -> Chapter -> Scene / Track -> Clip -> Keyframe cho frontend Timeline."""
from fastapi import APIRouter, Depends, HTTPException
from sqlmodel import Session, select

from app.db import get_session
from app.models import Chapter, Clip, Keyframe, Project, Scene, Track
from app.services.scene_graph import build_scene_graph

router = APIRouter(prefix="/scenegraph", tags=["scenegraph"])


@router.get("/project/{project_id}")
def get_scene_graph(project_id: int, session: Session = Depends(get_session)):
    project = session.get(Project, project_id)
    if project is None:
        raise HTTPException(404, "Project không tồn tại")

    chapters = session.exec(select(Chapter).where(Chapter.project_id == project_id)).all()
    chapter_ids = [c.id for c in chapters]
    if not chapter_ids:
        return build_scene_graph(project, [], [], [], [], [])

    # Dung .in_() de gop query theo batch (khong N+1 theo tung chapter/track/clip rieng
    # le) - giong pattern da dung o qc.py (Chapter.id.in_(chapter_ids)).
    scenes = session.exec(select(Scene).where(Scene.chapter_id.in_(chapter_ids))).all()
    tracks = session.exec(select(Track).where(Track.chapter_id.in_(chapter_ids))).all()

    track_ids = [t.id for t in tracks]
    clips = session.exec(select(Clip).where(Clip.track_id.in_(track_ids))).all() if track_ids else []

    clip_ids = [c.id for c in clips]
    keyframes = session.exec(select(Keyframe).where(Keyframe.clip_id.in_(clip_ids))).all() if clip_ids else []

    return build_scene_graph(project, chapters, scenes, tracks, clips, keyframes)
