"""Chạy: pytest tests/test_storyboard.py (cần Pillow + font DejaVu Sans có sẵn trong hệ
điều hành - có trên hầu hết Linux/macOS, xem README nếu môi trường không có font này)."""
import pytest
from PIL import Image, ImageFont

from app.services.storyboard import (
    _SCENE_BUILDERS,
    _gradient_vertical,
    _load_font,
    _wrap_text,
    generate_illustrated_scene,
    generate_placeholder_image,
)


def test_load_font_returns_real_truetype_font_not_default_bitmap():
    """Regression cho bug tìm được lúc làm demo video: nếu _load_font() rơi về
    ImageFont.load_default() (bitmap, không phải TrueType), chữ có dấu tiếng Việt sẽ bị
    garble. Test này đảm bảo trên môi trường CI/dev có DejaVu Sans, hàm luôn trả về
    FreeTypeFont thật."""
    font = _load_font(48)
    assert isinstance(font, ImageFont.FreeTypeFont)


def test_wrap_text_respects_max_width():
    img = Image.new("RGB", (10, 10))
    from PIL import ImageDraw

    draw = ImageDraw.Draw(img)
    font = _load_font(48)
    text = "Năm 40 sau Công Nguyên, dưới ách đô hộ hà khắc của nhà Hán, nhân dân Giao Chỉ chịu nhiều áp bức nặng nề"
    max_width = 800
    lines = _wrap_text(text, font, max_width, draw)
    assert len(lines) > 1
    for line in lines:
        assert draw.textlength(line, font=font) <= max_width


def test_wrap_text_empty_string_returns_empty_list():
    img = Image.new("RGB", (10, 10))
    from PIL import ImageDraw

    draw = ImageDraw.Draw(img)
    font = _load_font(48)
    assert _wrap_text("", font, 800, draw) == []


def test_generate_placeholder_image_creates_correct_size(tmp_path):
    out = tmp_path / "scene.png"
    generate_placeholder_image("test", out, size=(640, 360))
    img = Image.open(out)
    assert img.size == (640, 360)


def test_generate_placeholder_image_vietnamese_text_actually_draws_pixels(tmp_path):
    """Regression trực tiếp cho bug garble tiếng Việt: verify ảnh output KHÔNG chỉ toàn
    màu nền (chứng tỏ có vẽ chữ lên, không phải crash âm thầm hoặc vẽ chữ ở ngoài khung
    hình do lỗi wrap)."""
    out = tmp_path / "scene_vn.png"
    background = (20, 24, 32)
    generate_placeholder_image(
        "Năm 40 sau Công Nguyên, Hai Bà Trưng phất cờ khởi nghĩa chống quân xâm lược nhà Hán",
        out,
        size=(800, 400),
    )
    img = Image.open(out).convert("RGB")
    pixels = img.getdata()
    non_background = sum(1 for p in pixels if p != background)
    assert non_background > 500  # chu that su duoc ve, khong phai anh trong


def test_generate_placeholder_image_empty_text_does_not_crash(tmp_path):
    out = tmp_path / "empty.png"
    generate_placeholder_image("", out, size=(400, 200))
    assert out.exists()


# ---- generate_illustrated_scene() - thêm sau phản hồi thật của người dùng khi xem demo
# Thành Cát Tư Hãn ("chỉ có text ko có hình ảnh âm thanh") ----


def test_all_registered_scene_keys_render_without_crash(tmp_path):
    """Mọi scene_key đã đăng ký trong _SCENE_BUILDERS phải render được thật - regression
    quan trọng vì mỗi scene có hàm vẽ silhouette riêng, dễ lỗi lẻ tẻ (vd polygon rỗng,
    bbox pieslice ngược thứ tự) chỉ lộ ra khi chạy đúng scene đó."""
    for key in _SCENE_BUILDERS:
        out = tmp_path / f"{key}.png"
        generate_illustrated_scene(key, f"Tiêu đề {key}", out)
        assert out.exists()


def test_generate_illustrated_scene_unknown_key_raises_value_error(tmp_path):
    with pytest.raises(ValueError):
        generate_illustrated_scene("khong_ton_tai", "x", tmp_path / "x.png")


def test_generate_illustrated_scene_correct_size(tmp_path):
    out = tmp_path / "scene.png"
    generate_illustrated_scene("childhood", "Test", out, size=(640, 360))
    img = Image.open(out)
    assert img.size == (640, 360)


def test_generate_illustrated_scene_actually_draws_more_than_flat_background(tmp_path):
    """Regression trực tiếp cho phản hồi 'chỉ có text ko có hình ảnh': verify ảnh KHÔNG
    chỉ là gradient phẳng - phải có silhouette thật được vẽ lên (nhiều màu khác nhau hơn
    hẳn 1 gradient trơn không có gì vẽ thêm). So sánh trực tiếp với gradient nền THUẦN
    (cùng size/màu, không silhouette) thay vì số cố định, vì số màu gradient phụ thuộc
    kích thước ảnh (nhiều hàng pixel hơn -> nhiều bước màu gradient hơn)."""
    size = (960, 540)
    sky_top, sky_bottom = (24, 20, 40), (120, 84, 60)
    baseline = _gradient_vertical(size, sky_top, sky_bottom).convert("RGB")
    baseline_colors = len(baseline.getcolors(maxcolors=1_000_000) or [])

    out = tmp_path / "scene.png"
    generate_illustrated_scene("alliance", "Test", out, size=size, sky_top=sky_top, sky_bottom=sky_bottom)
    img = Image.open(out).convert("RGB")
    distinct_colors = len(img.getcolors(maxcolors=1_000_000) or [])

    assert distinct_colors > baseline_colors * 1.5


def test_generate_illustrated_scene_no_title_skips_caption(tmp_path):
    out = tmp_path / "no_title.png"
    generate_illustrated_scene("legacy", "", out, size=(640, 360))
    assert out.exists()
