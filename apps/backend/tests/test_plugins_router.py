"""Chạy: pytest tests/test_plugins_router.py"""
import pytest
from fastapi import HTTPException
from sqlmodel import Session

from app.routers import plugins as plugins_router


def test_list_plugins_creates_default_enabled_state():
    session = Session()
    result = plugins_router.list_plugins(session=session)
    assert any(p["name"] == "example_watermark" and p["enabled"] is True for p in result)


def test_toggle_plugin_persists_disabled_state():
    session = Session()
    plugins_router.list_plugins(session=session)
    toggled = plugins_router.toggle_plugin(
        "example_watermark", plugins_router.ToggleRequest(enabled=False), session=session
    )
    assert toggled["enabled"] is False
    result = plugins_router.list_plugins(session=session)
    ew = next(p for p in result if p["name"] == "example_watermark")
    assert ew["enabled"] is False


def test_toggle_unknown_plugin_raises_404():
    session = Session()
    with pytest.raises(HTTPException) as exc_info:
        plugins_router.toggle_plugin("khong_ton_tai", plugins_router.ToggleRequest(enabled=True), session=session)
    assert exc_info.value.status_code == 404


def test_run_hook_writes_real_file(tmp_path):
    session = Session()
    fake_master = tmp_path / "master.mp4"
    fake_master.write_bytes(b"x")
    result = plugins_router.run_single_plugin_hook(
        "example_watermark", "on_export",
        plugins_router.RunHookRequest(context={"project_id": 7, "master_path": str(fake_master)}),
        session=session,
    )
    from pathlib import Path
    assert Path(result["context"]["watermark_path"]).exists()


def test_run_hook_unknown_plugin_raises_404():
    session = Session()
    with pytest.raises(HTTPException) as exc_info:
        plugins_router.run_single_plugin_hook(
            "khong_ton_tai", "on_export", plugins_router.RunHookRequest(context={}), session=session
        )
    assert exc_info.value.status_code == 404
