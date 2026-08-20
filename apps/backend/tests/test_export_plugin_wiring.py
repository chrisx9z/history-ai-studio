"""Chạy: pytest tests/test_export_plugin_wiring.py (cần ffmpeg + ORM). Test việc wire
`run_hook("on_export", ...)` THẬT vào `routers/render.py::export_master` (trước đây Plugin
System chỉ chạy được thủ công qua `/plugins/{name}/run/{hook}` để demo — giờ chạy tự động
mỗi lần export)."""
from pathlib import Path

from sqlmodel import Session

from app.models import Chapter, Project, Scene
from app.routers import render as render_router
from app.routers import plugins as plugins_router
from app.services.render_service import render_scene
from app.services.storyboard import generate_placeholder_image


def _make_exported_project(session: Session, title: str) -> tuple[Project, dict]:
    project = Project(title=title, topic="x")
    session.add(project)
    chapter = Chapter(project_id=project.id, order=0, title="Ch1")
    session.add(chapter)
    scene = Scene(chapter_id=chapter.id, order=0, duration_sec=1.0, narration_text="test")
    session.add(scene)

    work_dir = render_router._scene_work_dir(scene)
    work_dir.mkdir(parents=True, exist_ok=True)
    img_path = work_dir / f"scene_{scene.id:04d}.png"
    generate_placeholder_image("test", img_path)
    out_path = work_dir / f"scene_{scene.id:04d}.mp4"
    render_scene(img_path, None, 1.0, out_path)
    scene.render_path = str(out_path)
    session.add(scene)

    render_router.concat_chapter(chapter.id, session=session)
    export_result = render_router.export_master(project.id, session=session)
    return project, export_result


def test_export_master_runs_enabled_plugin_and_writes_real_file():
    session = Session()
    # Dat lai enabled=True tuong minh (khong dua vao default) - 1 test khac trong cung
    # bo test co the da tat plugin nay truoc do; test nay can trang thai "enabled" ro
    # rang de dung y kiem tra, khong phu thuoc thu tu chay cua cac test khac.
    plugins_router.list_plugins(session=session)
    plugins_router.toggle_plugin("example_watermark", plugins_router.ToggleRequest(enabled=True), session=session)

    project, export_result = _make_exported_project(session, "Plugin Wiring Test")
    assert "plugin_log" in export_result
    assert export_result["plugin_log"] == ["example_watermark: OK"]

    watermark_path = Path(export_result["master_path"]).with_name("watermark.txt")
    assert watermark_path.exists()
    assert f"project_id={project.id}" in watermark_path.read_text()


def test_export_master_skips_disabled_plugin():
    session = Session()
    plugins_router.list_plugins(session=session)  # dam bao PluginState ton tai
    plugins_router.toggle_plugin("example_watermark", plugins_router.ToggleRequest(enabled=False), session=session)

    _, export_result = _make_exported_project(session, "Plugin Disabled Test")
    assert "watermark_path" not in export_result
    assert "bỏ qua" in export_result["plugin_log"][0]
    watermark_path = Path(export_result["master_path"]).with_name("watermark.txt")
    assert not watermark_path.exists()
