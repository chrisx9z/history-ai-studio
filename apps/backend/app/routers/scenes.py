from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlmodel import Session, select
from app.db import get_session
from app.models import Chapter, Scene
from app.services.scene_splitter import split_into_scenes

router = APIRouter(prefix="/scenes", tags=["scenes"])


class SplitChapterRequest(BaseModel):
    narration: str


@router.post("/chapter/{chapter_id}/split")
def split_chapter(chapter_id: int, body: SplitChapterRequest, session: Session = Depends(get_session)):
    """LƯU Ý (bug tìm được lúc code review, không cần chạy mới thấy): trước đây nhận
    `narration` qua query string (`narration: str` không phải Pydantic model -> FastAPI
    coi là query param mặc định). Với chapter dài ~400+ từ (mục 6: video 20 phút có thể
    có vài trăm từ/chapter), URL có thể vượt giới hạn độ dài của server/browser - đặc biệt
    tiếng Việt có dấu bị encodeURIComponent phồng to nhiều lần. Đổi sang nhận qua JSON body.
    Cũng thêm check chapter tồn tại - trước đây tạo Scene mồ côi (orphan) một cách âm thầm
    nếu chapter_id sai, vì SQLite mặc định không bắt buộc foreign key constraint."""
    if session.get(Chapter, chapter_id) is None:
        raise HTTPException(404, f"Chapter {chapter_id} không tồn tại")
    texts = split_into_scenes(body.narration)
    scenes = []
    for i, t in enumerate(texts):
        s = Scene(chapter_id=chapter_id, order=i, narration_text=t)
        session.add(s)
        scenes.append(s)
    session.commit()
    for s in scenes:
        session.refresh(s)
    return scenes


@router.get("/chapter/{chapter_id}")
def list_scenes(chapter_id: int, session: Session = Depends(get_session)):
    return session.exec(select(Scene).where(Scene.chapter_id == chapter_id).order_by(Scene.order)).all()
