from fastapi import APIRouter, Depends, HTTPException
from sqlmodel import Session, select
from app.db import get_session
from app.models import Project, Claim, Chapter
from app.services.model_lifecycle import ModelSlot, use_model
from app.services.script_generator import (
    LocalMLXLMWriter,
    StubScriptWriter,
    generate_chapter_narration_with_fallback,
    generate_outline_with_fallback,
)

router = APIRouter(prefix="/script", tags=["script"])

# 1 instance dùng chung cho cả module (không tạo mới mỗi request) - LocalMLXLMWriter cache
# model/tokenizer sau lần load đầu tiên (xem docstring _ensure_loaded trong script_generator.py),
# tạo instance mới mỗi request sẽ load lại model vài GB từ đĩa mỗi lần, rất chậm.
_mlxlm = LocalMLXLMWriter()
_stub = StubScriptWriter()


def _script_llm_lifecycle():
    """Bọc mọi lần gọi tới _mlxlm qua model_lifecycle.use_model(SCRIPT_LLM) - mục 17: nếu
    router khác (aivideo.py dùng VIDEO_MODEL, hoặc sau này image router dùng IMAGE_MODEL)
    được gọi sau đó, use_model() của họ sẽ tự động gọi unloader=_mlxlm.unload() đăng ký ở
    đây để giải phóng RAM thật trước khi load model khác - quan trọng hơn bình thường vì
    default hiện tại (Qwen3-32B-4bit, ~18.4GB) là lựa chọn người dùng tự chọn dù đã được
    cảnh báo chiếm hơn nửa RAM 32GB (xem docs/OPEN_SOURCE_MODELS_SETUP.md mục 3c)."""
    return use_model(ModelSlot.SCRIPT_LLM, loader=lambda: _mlxlm, unloader=lambda handle: handle.unload())


@router.post("/{project_id}/generate-outline")
def generate_outline(project_id: int, session: Session = Depends(get_session)):
    project = session.get(Project, project_id)
    if project is None:
        raise HTTPException(404, f"Project {project_id} không tồn tại")
    claims = session.exec(select(Claim).where(Claim.project_id == project_id)).all()
    with _script_llm_lifecycle():
        result = generate_outline_with_fallback(
            project.topic, claims, project.target_duration_sec, providers=[_mlxlm, _stub]
        )
    if not result.success:
        raise HTTPException(500, f"Không sinh được outline: {result.attempts}")
    chapters = []
    for item in result.outline:
        ch = Chapter(project_id=project_id, order=item["order"], title=item["title"], duration_sec=item["duration_sec"])
        session.add(ch)
        chapters.append(ch)
    session.commit()
    for ch in chapters:
        session.refresh(ch)
    return {"chapters": chapters, "provider_used": result.provider_used, "attempts": result.attempts}


@router.post("/chapter/{chapter_id}/draft-narration")
def draft_narration(chapter_id: int, session: Session = Depends(get_session)):
    chapter = session.get(Chapter, chapter_id)
    if chapter is None:
        raise HTTPException(404, f"Chapter {chapter_id} không tồn tại")
    project = session.get(Project, chapter.project_id)
    claims = session.exec(select(Claim).where(Claim.project_id == chapter.project_id)).all()
    with _script_llm_lifecycle():
        result = generate_chapter_narration_with_fallback(
            project.topic if project else "", chapter.title, claims, providers=[_mlxlm, _stub]
        )
    if not result.success:
        raise HTTPException(500, f"Không sinh được lời dẫn: {result.attempts}")
    return {
        "chapter_id": chapter_id,
        "narration": result.narration,
        "provider_used": result.provider_used,
        "attempts": result.attempts,
    }


@router.get("/{project_id}/chapters", response_model=list[Chapter])
def list_chapters(project_id: int, session: Session = Depends(get_session)):
    return session.exec(select(Chapter).where(Chapter.project_id == project_id).order_by(Chapter.order)).all()
