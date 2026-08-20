"""Plugin ví dụ - ghi 1 file watermark.txt cạnh master.mp4 sau khi export, để CHỨNG MINH
plugin thật sự chạy và có tác dụng phụ thật (ghi file), không phải stub rỗng. Đây cũng là
ví dụ mẫu cho người muốn viết plugin riêng: chỉ cần kế thừa PluginBase, ghi đè hook cần
dùng, rồi gán instance vào biến module-level tên `plugin`."""
from pathlib import Path

from app.services.plugin_system import PluginBase


class ExampleWatermarkPlugin(PluginBase):
    name = "example_watermark"
    version = "0.1.0"

    def on_export(self, context: dict) -> dict:
        master_path = context.get("master_path")
        if not master_path:
            return context
        watermark_path = Path(master_path).with_name("watermark.txt")
        watermark_path.write_text(
            f"Made with AI Historical Video Studio - project_id={context.get('project_id')}\n"
        )
        context["watermark_path"] = str(watermark_path)
        return context


# Biến bắt buộc - discover_plugins() tìm biến tên đúng "plugin" ở module-level.
plugin = ExampleWatermarkPlugin()
