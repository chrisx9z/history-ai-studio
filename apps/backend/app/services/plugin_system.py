"""Plugin System - Phase 5. Cho phép thêm hành vi tuỳ chỉnh (vd: watermark khi export,
custom QC check, custom export format) mà KHÔNG sửa code lõi của app.

Discover plugin THẬT qua `importlib` từ thư mục `app/plugins/` (mỗi file `.py` trong đó
là 1 plugin module, phải có biến module-level `plugin` là 1 instance kế thừa
`PluginBase`). Không cần `pip install` gì thêm — chỉ cần thả file `.py` vào thư mục này.

GIỚI HẠN THẬT (Phase 5 scaffold): registry + discovery + hook execution đã THẬT và test
được (xem test_plugin_system.py), nhưng CHƯA wire hook vào pipeline render/export thật
(`routers/render.py::export_master` chưa gọi `run_hook("on_export", ...)`) — hook hiện chỉ
gọi được thủ công qua `POST /plugins/{name}/run/{hook}` để demo/test. Wire vào pipeline
thật là việc cần làm tiếp, xem README."""
import importlib.util
import logging
from abc import ABC
from pathlib import Path
from typing import Any

logger = logging.getLogger("plugin_system")

PLUGIN_DIR = Path(__file__).resolve().parent.parent / "plugins"

HOOK_NAMES = {"on_export", "on_render_scene"}


class PluginBase(ABC):
    """Lớp cha cho mọi plugin. Ghi đè hook cần dùng, để nguyên hook không cần (mặc định
    trả context không đổi - no-op an toàn)."""

    name: str = "unnamed_plugin"
    version: str = "0.1.0"

    def on_export(self, context: dict[str, Any]) -> dict[str, Any]:
        """Gọi sau khi export master video xong. context chứa ít nhất: project_id,
        master_path, srt_path. Plugin có thể đọc/ghi thêm file, hoặc trả context đã sửa
        (vd thêm field mới) để hook sau đọc được."""
        return context

    def on_render_scene(self, context: dict[str, Any]) -> dict[str, Any]:
        """Gọi sau khi render 1 scene xong. context chứa ít nhất: scene_id, render_path."""
        return context


def discover_plugins(plugin_dir: Path | None = None) -> dict[str, PluginBase]:
    """Quét `plugin_dir`, import từng file `.py`, lấy biến `plugin` (phải là instance
    `PluginBase`). LỖI Ở 1 PLUGIN KHÔNG ĐƯỢC LÀM SẬP CẢ APP — bắt exception riêng từng
    file, log rõ ràng, bỏ qua plugin lỗi thay vì raise lên trên."""
    plugin_dir = plugin_dir or PLUGIN_DIR
    plugins: dict[str, PluginBase] = {}
    if not plugin_dir.exists():
        return plugins
    for py_file in sorted(plugin_dir.glob("*.py")):
        if py_file.name.startswith("_"):
            continue
        try:
            spec = importlib.util.spec_from_file_location(f"app_plugins.{py_file.stem}", py_file)
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            plugin_instance = getattr(module, "plugin", None)
            if not isinstance(plugin_instance, PluginBase):
                logger.warning(f"[plugin_system] {py_file.name}: không có biến 'plugin' hợp lệ, bỏ qua")
                continue
            plugins[plugin_instance.name] = plugin_instance
        except Exception as e:  # noqa: BLE001 - muốn bắt MỌI lỗi để 1 plugin hỏng không sập app
            logger.warning(f"[plugin_system] Lỗi khi load {py_file.name}: {e}")
    return plugins


def run_hook(
    hook_name: str,
    context: dict[str, Any],
    plugins: dict[str, PluginBase],
    enabled_names: set[str],
) -> tuple[dict[str, Any], list[str]]:
    """Chạy `hook_name` trên TẤT CẢ plugin đã bật (`enabled_names`), theo thứ tự tên plugin
    (deterministic, không phụ thuộc thứ tự discover). Lỗi 1 plugin -> log + bỏ qua, KHÔNG
    dừng chain (khác `generate_with_fallback` — đây là side-effect hook, không phải "thử
    provider kế tiếp nếu cái này fail", nên mọi plugin đã bật đều nên được chạy dù 1 plugin
    lỗi)."""
    if hook_name not in HOOK_NAMES:
        raise ValueError(f"hook_name '{hook_name}' không hợp lệ, phải là 1 trong {sorted(HOOK_NAMES)}")
    log: list[str] = []
    for name in sorted(plugins.keys()):
        if name not in enabled_names:
            log.append(f"{name}: bỏ qua (đang tắt)")
            continue
        plugin = plugins[name]
        hook_fn = getattr(plugin, hook_name)
        try:
            context = hook_fn(context)
            log.append(f"{name}: OK")
        except Exception as e:  # noqa: BLE001 - muốn bắt mọi lỗi plugin, không sập request
            log.append(f"{name}: lỗi - {e}")
    return context, log
