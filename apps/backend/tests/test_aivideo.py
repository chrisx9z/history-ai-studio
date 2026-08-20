"""Test router AI Video Hybrid (mục 11, Phase 4). Dùng force_mock=True để test toàn bộ
luồng (budget check -> generate -> persist AiVideoSpend -> cập nhật Scene) thật sự chạy
qua ffmpeg thật, không cần GPU/mạng. Riêng test_production_mode_returns_not_implemented
xác nhận hành vi THẬT (chưa cắm model) không làm crash server - trả success=False rõ ràng
thay vì 500.

Chạy: pytest tests/test_aivideo.py (cần ffmpeg trong PATH; cần sqlmodel/fastapi thật hoặc
chạy qua manual runner với fake stub - xem README phần giới hạn sandbox dev).
"""
import os

from fastapi import HTTPException
from sqlmodel import Session, select

from app.config import settings
from app.models import AiVideoSpend, Chapter, Project, Scene
from app.routers import aivideo


def _make_project_chapter_scene(session, cap_usd=1.0, narration="Khói bốc lên từ chiến trường", duration_sec=2.0):
    project = Project(title="Test", topic="x", ai_video_budget_cap_usd=cap_usd)
    session.add(project)
    chapter = Chapter(project_id=project.id, order=0, title="Ch1")
    session.add(chapter)
    scene = Scene(chapter_id=chapter.id, order=0, duration_sec=duration_sec, narration_text=narration, emotion="climax")
    session.add(scene)
    return project, chapter, scene


def test_check_eligible_detects_keyword():
    session = Session()
    _, _, scene = _make_project_chapter_scene(session)
    result = aivideo.check_eligible(scene.id, session=session)
    assert result["eligible"] is True


def test_check_eligible_404_for_missing_scene():
    session = Session()
    try:
        aivideo.check_eligible(999999, session=session)
        assert False, "phải raise HTTPException"
    except HTTPException as e:
        assert e.status_code == 404


def test_generate_with_mock_succeeds_and_produces_real_file():
    session = Session()
    _, _, scene = _make_project_chapter_scene(session)
    result = aivideo.generate_scene_ai_video(scene.id, session=session, force_mock=True)
    assert result["success"] is True
    assert os.path.exists(result["render_path"])


def test_generate_persists_spend_to_db_not_just_ram():
    session = Session()
    project, _, scene = _make_project_chapter_scene(session)
    aivideo.generate_scene_ai_video(scene.id, session=session, force_mock=True)
    rows = session.exec(select(AiVideoSpend).where(AiVideoSpend.project_id == project.id)).all()
    assert len(rows) == 1
    assert rows[0].scene_id == scene.id
    assert rows[0].provider_name == "mock"


def test_generate_updates_scene_render_path_and_visual_type():
    session = Session()
    _, _, scene = _make_project_chapter_scene(session)
    result = aivideo.generate_scene_ai_video(scene.id, session=session, force_mock=True)
    updated = session.get(Scene, scene.id)
    assert updated.visual_type == "ai_video"
    assert updated.render_path == result["render_path"]


def test_budget_reconstructed_from_db_across_calls():
    session = Session()
    project, _, scene = _make_project_chapter_scene(session)
    aivideo.generate_scene_ai_video(scene.id, session=session, force_mock=True)
    status = aivideo.get_budget(project.id, session=session)
    assert status.spent_usd > 0
    # so sanh voi dung sai nho - spent/remaining duoc round() rieng nen phep tru float
    # thuan co the lech ~1e-16 (vd 1.0 - 0.8 = 0.19999999999999996), khong phai bug that.
    assert abs(status.spent_usd - (status.cap_usd - status.remaining_usd)) < 1e-6


def test_over_budget_fails_without_double_charging():
    session = Session()
    project, chapter, _ = _make_project_chapter_scene(session, cap_usd=0.0001)
    scene = Scene(chapter_id=chapter.id, order=1, duration_sec=2.0, narration_text="khói")
    session.add(scene)
    result = aivideo.generate_scene_ai_video(scene.id, session=session, force_mock=True)
    assert result["success"] is False
    rows = session.exec(select(AiVideoSpend).where(AiVideoSpend.project_id == project.id)).all()
    assert len(rows) == 0


def test_set_budget_updates_project_cap():
    session = Session()
    project, _, _ = _make_project_chapter_scene(session, cap_usd=1.0)
    status = aivideo.set_budget(project.id, cap_usd=20.0, session=session)
    assert status.cap_usd == 20.0
    assert session.get(Project, project.id).ai_video_budget_cap_usd == 20.0


def test_production_mode_returns_not_implemented_gracefully():
    """Hành vi THẬT của Phase 4 scaffold: chưa cắm Local MLX/Cloud provider thật -> phải
    trả success=False kèm log rõ ràng, KHÔNG được raise lỗi 500 làm sập request."""
    session = Session()
    _, _, scene = _make_project_chapter_scene(session)
    old_mode = settings.ai_video_mode
    settings.ai_video_mode = "production"
    try:
        result = aivideo.generate_scene_ai_video(scene.id, session=session, force_mock=False)
    finally:
        settings.ai_video_mode = old_mode
    assert result["success"] is False
    assert any("chưa triển khai" in a for a in result["attempts"])
