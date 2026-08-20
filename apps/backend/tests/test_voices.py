"""Test router /voices + PATCH /projects/{id} (chọn giọng người kể chuyện).

Trong sandbox dev (Linux, không cài piper-tts/f5-tts, không có `say`) TẤT CẢ engine đều
available=False - đây là hành vi ĐÚNG cần test: endpoint phải trả 200 kèm `reason` rõ ràng
cho từng engine, KHÔNG raise lỗi, để UI hiển thị hướng dẫn setup thay vì màn hình lỗi đỏ.

Chạy: pytest tests/test_voices.py
"""
from fastapi import HTTPException
from sqlmodel import Session

from app.models import Project
from app.routers import projects as projects_router
from app.routers import voices as voices_router
from app.routers.projects import UpdateProjectRequest


def test_list_voices_never_raises_when_nothing_installed():
    """Regression quan trọng nhất của router này: chưa cài engine nào KHÔNG được làm vỡ
    endpoint - phải trả đủ 3 engine kèm lý do, để UI biết hiện hướng dẫn gì."""
    result = voices_router.list_voices()
    engine_names = {e["engine"] for e in result["engines"]}
    assert engine_names == {"piper_nghitts", "f5_tts_vi", "say_preview"}
    for engine in result["engines"]:
        assert isinstance(engine["voices"], list)
        if not engine["available"]:
            assert engine["reason"], f"engine {engine['engine']} unavailable nhưng không nói lý do"
    assert result["setup_doc"].endswith("OPEN_SOURCE_MODELS_SETUP.md")


def test_recommended_engine_is_none_when_all_unavailable():
    result = voices_router.list_voices()
    available = [e["engine"] for e in result["engines"] if e["available"]]
    if available:
        assert result["recommended_engine"] == available[0]
    else:
        assert result["recommended_engine"] is None


def test_update_project_changes_narrator_voice():
    session = Session()
    project = Project(title="Test", topic="x")
    session.add(project)
    assert project.narrator_voice == "default"

    updated = projects_router.update_project(
        project.id, UpdateProjectRequest(narrator_voice="banmai"), session=session
    )
    assert updated.narrator_voice == "banmai"
    assert session.get(Project, project.id).narrator_voice == "banmai"


def test_update_project_only_touches_sent_fields():
    """Regression: dùng exclude_unset - PATCH chỉ đổi narrator_voice KHÔNG được xoá trắng
    title/topic thành None (bug kinh điển khi dùng nguyên model làm request body)."""
    session = Session()
    project = Project(title="Giữ nguyên", topic="Chủ đề gốc", target_duration_sec=600)
    session.add(project)

    projects_router.update_project(
        project.id, UpdateProjectRequest(narrator_voice="deepman3909"), session=session
    )
    saved = session.get(Project, project.id)
    assert saved.title == "Giữ nguyên"
    assert saved.topic == "Chủ đề gốc"
    assert saved.target_duration_sec == 600


def test_update_project_404_for_missing_project():
    session = Session()
    try:
        projects_router.update_project(
            999999, UpdateProjectRequest(narrator_voice="x"), session=session
        )
        assert False, "phải raise HTTPException"
    except HTTPException as e:
        assert e.status_code == 404


def test_update_project_rejects_invalid_duration():
    session = Session()
    project = Project(title="Test", topic="x")
    session.add(project)
    try:
        projects_router.update_project(
            project.id, UpdateProjectRequest(target_duration_sec=0), session=session
        )
        assert False, "phải raise HTTPException"
    except HTTPException as e:
        assert e.status_code == 400
