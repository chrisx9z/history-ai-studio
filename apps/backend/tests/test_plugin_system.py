"""Chạy: pytest tests/test_plugin_system.py — dùng discovery THẬT qua importlib
(app/plugins/example_watermark_plugin.py có sẵn trong repo), không mock."""
import pytest

from app.services.plugin_system import PluginBase, discover_plugins, run_hook


def test_discover_plugins_finds_example_watermark():
    plugins = discover_plugins()
    assert "example_watermark" in plugins


def test_on_export_hook_writes_real_watermark_file(tmp_path):
    plugins = discover_plugins()
    fake_master = tmp_path / "master.mp4"
    fake_master.write_bytes(b"fake")
    context = {"project_id": 1, "master_path": str(fake_master)}
    new_ctx, log = run_hook("on_export", context, plugins, enabled_names={"example_watermark"})
    assert "watermark_path" in new_ctx
    wm_path = tmp_path / "watermark.txt"
    assert wm_path.exists()
    assert "project_id=1" in wm_path.read_text()
    assert log == ["example_watermark: OK"]


def test_disabled_plugin_does_not_run(tmp_path):
    plugins = discover_plugins()
    fake_master = tmp_path / "master.mp4"
    fake_master.write_bytes(b"fake")
    context = {"project_id": 2, "master_path": str(fake_master)}
    new_ctx, log = run_hook("on_export", context, plugins, enabled_names=set())
    assert "watermark_path" not in new_ctx
    assert "bỏ qua" in log[0]


def test_invalid_hook_name_raises():
    with pytest.raises(ValueError):
        run_hook("on_bogus", {}, discover_plugins(), enabled_names={"example_watermark"})


def test_one_broken_plugin_does_not_block_others(tmp_path):
    class BrokenPlugin(PluginBase):
        name = "broken"

        def on_export(self, context):
            raise RuntimeError("bug")

    plugins = {**discover_plugins(), "broken": BrokenPlugin()}
    fake_master = tmp_path / "master.mp4"
    fake_master.write_bytes(b"fake")
    context = {"project_id": 3, "master_path": str(fake_master)}
    new_ctx, log = run_hook("on_export", context, plugins, enabled_names={"example_watermark", "broken"})
    assert "watermark_path" in new_ctx
    assert any("lỗi" in line for line in log)


def test_discover_plugins_empty_dir_returns_empty(tmp_path):
    assert discover_plugins(tmp_path) == {}


def test_discover_plugins_skips_invalid_files(tmp_path):
    (tmp_path / "_helper.py").write_text("plugin = 'not a plugin instance'\n")
    (tmp_path / "broken_syntax.py").write_text("this is not valid python !!! @#$\n")
    (tmp_path / "no_plugin_var.py").write_text("x = 1\n")
    assert discover_plugins(tmp_path) == {}
