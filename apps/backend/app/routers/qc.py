from fastapi import APIRouter, Depends
from sqlmodel import Session, select
from app.db import get_session
from app.models import Chapter, Claim, Scene
from app.services.qc_service import run_qc

router = APIRouter(prefix="/qc", tags=["qc"])


@router.get("/project/{project_id}")
def qc_project(project_id: int, session: Session = Depends(get_session)):
    chapters = session.exec(select(Chapter).where(Chapter.project_id == project_id)).all()
    chapter_ids = [c.id for c in chapters]
    scenes = (
        session.exec(select(Scene).where(Scene.chapter_id.in_(chapter_ids))).all()
        if chapter_ids
        else []
    )
    claims_count = len(session.exec(select(Claim).where(Claim.project_id == project_id)).all())
    return run_qc(scenes, claims_count)
