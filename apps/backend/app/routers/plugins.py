"""Plugin System router - Phase 5. List plugin đã discover + trạng thái bật/tắt (persist
qua `PluginState`), và endpoint chạy hook thủ công để test/demo (xem giới hạn trong
services/plugin_system.py — hook CHƯA wire vào pipeline render/export thật)."""
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlmodel import Session, select

from app.db import get_session
from app.models import PluginState
from app.services.plugin_system import discover_plugins, run_hook

router = APIRouter(prefix="/plugins", tags=["plugins"])


class ToggleRequest(BaseModel):
    enabled: bool


class RunHookRequest(BaseModel):
    context: dict[str, Any] = {}


def _sync_plugin_states(session: Session) -> dict[str, PluginState]:
    """Đảm bảo mỗi plugin discover được đều có 1 dòng PluginState (mặc định enabled=True
    khi lần đầu thấy plugin đó) - KHÔNG xoá state của plugin đã từng discover nhưng giờ
    file bị xoá (giữ lịch sử bật/tắt phòng khi file quay lại)."""
    plugins = discover_plugins()
    existing = {s.plugin_name: s for s in session.exec(select(PluginState)).all()}
    for name in plugins:
        if name not in existing:
            state = PluginState(plugin_name=name, enabled=True)
            session.add(state)
            existing[name] = state
    session.commit()
    return existing


@router.get("")
def list_plugins(session: Session = Depends(get_session)):
    plugins = discover_plugins()
    states = _sync_plugin_states(session)
    return [
        {
            "name": name,
            "version": plugin.version,
            "enabled": states[name].enabled if name in states else True,
        }
        for name, plugin in sorted(plugins.items())
    ]


@router.post("/{plugin_name}/toggle")
def toggle_plugin(plugin_name: str, body: ToggleRequest, session: Session = Depends(get_session)):
    plugins = discover_plugins()
    if plugin_name not in plugins:
        raise HTTPException(404, f"Plugin '{plugin_name}' không tìm thấy trong app/plugins/")
    states = _sync_plugin_states(session)
    state = states[plugin_name]
    state.enabled = body.enabled
    session.add(state)
    session.commit()
    return {"name": plugin_name, "enabled": state.enabled}


@router.post("/{plugin_name}/run/{hook_name}")
def run_single_plugin_hook(
    plugin_name: str, hook_name: str, body: RunHookRequest, session: Session = Depends(get_session)
):
    """CHỈ để test/demo — chạy 1 hook cho 1 plugin cụ thể (bất kể enabled hay không, vì
    đây là hành động test thủ công của người dùng, không phải chạy tự động trong
    pipeline). Trả về context sau khi hook xử lý + log."""
    plugins = discover_plugins()
    if plugin_name not in plugins:
        raise HTTPException(404, f"Plugin '{plugin_name}' không tìm thấy")
    try:
        new_context, log = run_hook(hook_name, dict(body.context), plugins, enabled_names={plugin_name})
    except ValueError as e:
        raise HTTPException(400, str(e)) from e
    return {"plugin_name": plugin_name, "hook_name": hook_name, "context": new_context, "log": log}
