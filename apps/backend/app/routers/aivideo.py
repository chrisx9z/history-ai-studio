"""AI Video Hybrid router - mục 11 (Phase 4). Nối các service đã build+test riêng lẻ
(ai_video_service, budget_control, ai_video_orchestrator) vào 1 luồng API thật, có ghi
DB (AiVideoSpend) để ProjectBudget sống được qua nhiều request, và bọc qua
model_lifecycle.use_model(VIDEO_MODEL) theo mục 17 (không load đồng thời LLM/image/video
model trên máy 36GB).

GIỚI HẠN THẬT: LocalMLXVideoProvider gọi CLI thật của mlx-video (Wan2.2), CloudVideoProvider
vẫn raise NotImplementedError (chưa chọn provider cụ thể) - xem services/ai_video_service.py.
Router này đã nối đủ dây (budget check, retry/fallback, persist spend, model lifecycle) và
ĐÃ TEST được bằng MockVideoProvider (bật qua HISTORY_AI_STUDIO_AI_VIDEO_MODE=mock, hoặc query
param force_mock=true) - phần duy nhất CHƯA test được thật trong sandbox này là chính việc
gọi model AI video (cần macOS + Apple Silicon + model đã tải, xem
docs/OPEN_SOURCE_MODELS_SETUP.md)."""
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlmodel import Session, select

from app.config import settings
from app.db import get_session
from app.models import AiVideoSpend, Chapter, Project, Scene
from app.services.ai_video_orchestrator import generate_with_fallback, is_eligible_for_ai_video
from app.services.ai_video_service import CloudVideoProvider, LocalMLXVideoProvider, MockVideoProvider, VideoProvider
from app.services.budget_control import BudgetStatus, ProjectBudget
from app.services.model_lifecycle import ModelSlot, use_model

router = APIRouter(prefix="/aivideo", tags=["aivideo"])


def _scene_ai_video_dir(scene: Scene) -> Path:
    return settings.projects_dir / f"chapter_{scene.chapter_id}" / "scenes" / "ai_video"


def _load_budget(project: Project, session: Session) -> ProjectBudget:
    """Dựng lại ProjectBudget từ sổ chi tiêu bền vững trong DB (xem lời giải thích trong
    docstring model AiVideoSpend) - budget này CHỈ đúng tại thời điểm gọi hàm, không giữ
    qua request khác (mỗi request 1 instance mới, khớp với pattern Session của cả app)."""
    budget = ProjectBudget(cap_usd=project.ai_video_budget_cap_usd)
    spends = session.exec(select(AiVideoSpend).where(AiVideoSpend.project_id == project.id)).all()
    for s in spends:
        budget.charge(s.provider_name, s.cost_usd)
    return budget


def _providers(force_mock: bool = False) -> list[VideoProvider]:
    if force_mock or settings.ai_video_mode == "mock":
        return [MockVideoProvider()]
    # Thứ tự thật theo mục 11: ưu tiên local (0 USD, dùng RAM/thời gian máy) trước, chỉ
    # rơi xuống cloud (tốn tiền, xem mục 26) nếu local thất bại/chưa sẵn sàng.
    return [LocalMLXVideoProvider(), CloudVideoProvider()]


@router.get("/scene/{scene_id}/eligible")
def check_eligible(scene_id: int, session: Session = Depends(get_session)):
    """Kiểm tra 1 scene có nên dùng AI video hay không, theo heuristic từ khóa/emotion
    (mục 11: chỉ 5-10% tổng thời lượng nên là AI video - hầu hết cảnh nên dùng animation
    2D/ảnh lịch sử/map rẻ hơn và ổn định hơn nhiều)."""
    scene = session.get(Scene, scene_id)
    if scene is None:
        raise HTTPException(404, "Scene không tồn tại")
    eligible = is_eligible_for_ai_video(scene.narration_text or "", scene.emotion)
    return {"scene_id": scene_id, "eligible": eligible}


@router.get("/project/{project_id}/budget", response_model=BudgetStatus)
def get_budget(project_id: int, session: Session = Depends(get_session)):
    project = session.get(Project, project_id)
    if project is None:
        raise HTTPException(404, "Project không tồn tại")
    return _load_budget(project, session).status()


@router.post("/project/{project_id}/budget")
def set_budget(project_id: int, cap_usd: float, session: Session = Depends(get_session)):
    project = session.get(Project, project_id)
    if project is None:
        raise HTTPException(404, "Project không tồn tại")
    if cap_usd < 0:
        raise HTTPException(400, "cap_usd không được âm")
    project.ai_video_budget_cap_usd = cap_usd
    session.add(project)
    session.commit()
    return _load_budget(project, session).status()


@router.post("/scene/{scene_id}/generate")
def generate_scene_ai_video(
    scene_id: int,
    session: Session = Depends(get_session),
    force_mock: bool = Query(
        False,
        description="Chỉ dùng để dev/test router mà không cần model AI video thật - KHÔNG bật trong build thật.",
    ),
):
    scene = session.get(Scene, scene_id)
    if scene is None:
        raise HTTPException(404, "Scene không tồn tại")
    chapter = session.get(Chapter, scene.chapter_id)
    if chapter is None:
        raise HTTPException(404, "Chapter của scene này không tồn tại (dữ liệu hỏng)")
    project = session.get(Project, chapter.project_id)
    if project is None:
        raise HTTPException(404, "Project của scene này không tồn tại (dữ liệu hỏng)")

    budget = _load_budget(project, session)
    work_dir = _scene_ai_video_dir(scene)
    work_dir.mkdir(parents=True, exist_ok=True)
    out_path = work_dir / f"scene_{scene.id:04d}_aivideo.mp4"

    prompt = scene.narration_text or scene.camera or f"scene {scene.id}"
    providers = _providers(force_mock=force_mock)

    # mục 17: video model là loại "nặng" duy nhất còn lại (LLM dùng lúc viết script,
    # image model lúc tạo storyboard) - đảm bảo model khác đã unload trước khi vào đây.
    with use_model(ModelSlot.VIDEO_MODEL):
        result = generate_with_fallback(
            prompt=prompt,
            duration_sec=scene.duration_sec,
            out_path=out_path,
            providers=providers,
            budget=budget,
        )

    if not result.success:
        # Không raise 500 - đây là kết quả nghiệp vụ hợp lệ (hết budget, hoặc chưa cắm
        # model thật), caller (frontend) cần biết để fallback về visual_type khác thay vì
        # coi là lỗi hệ thống. Trả 200 kèm success=false + log chi tiết từng provider.
        return {
            "scene_id": scene_id,
            "success": False,
            "attempts": result.attempts,
            "budget": budget.status(),
        }

    spend = AiVideoSpend(
        project_id=project.id,
        scene_id=scene.id,
        provider_name=result.provider_used,
        cost_usd=result.cost_usd,
    )
    session.add(spend)

    scene.render_path = str(result.out_path)
    scene.visual_type = "ai_video"
    scene.status = "rendered"
    session.add(scene)
    session.commit()

    return {
        "scene_id": scene_id,
        "success": True,
        "provider_used": result.provider_used,
        "render_path": str(result.out_path),
        "attempts": result.attempts,
        "budget": _load_budget(project, session).status(),
    }
