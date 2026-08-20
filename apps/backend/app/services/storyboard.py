"""Storyboard Generator - mục 8 (rút gọn cho MVP).
Phase 1 chỉ tạo placeholder ảnh tĩnh (màu nền + text) bằng Pillow để test pipeline
end-to-end trước khi cắm image model thật.
"""
import math
import random
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

# BUG TÌM ĐƯỢC LÚC LÀM DEMO VIDEO THẬT (đã sửa): draw.multiline_text() không chỉ định
# font sẽ dùng font bitmap mặc định của PIL — font này chỉ có glyph ASCII cơ bản, làm
# GARBLE HOÀN TOÀN chữ có dấu tiếng Việt (vd "Công Nguyên" hiện sai thành "Cũng Nguyễn",
# "Hai Bà Trưng" thành "Hai Bờ Trứng", "khởi nghĩa" thành "khỡi nghĩa"). Đây là bug
# NGHIÊM TRỌNG cho app này vì `Project.language` mặc định là "vi" và MỌI narration_text
# hiển thị trên storyboard/scene đều là tiếng Việt có dấu — trước đây không phát hiện ra
# vì mọi test/dry-run trước giờ chỉ dùng text tiếng Anh (vd "Napoleon", "test narration").
# Đã verify bằng cách render thử cả 2 cách và XEM LẠI ẢNH THẬT (không chỉ tin tài liệu
# font) — DejaVu Sans (TrueType, có sẵn trong hệ điều hành) hiển thị đúng dấu tiếng Việt.
_FONT_CANDIDATES = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
]


def _load_font(size: int) -> ImageFont.ImageFont:
    for path in _FONT_CANDIDATES:
        if Path(path).exists():
            return ImageFont.truetype(path, size)
    # Fallback cuối cùng nếu máy không có font nào trong danh sách trên (vd Windows) -
    # vẫn sẽ garble dấu tiếng Việt, nhưng ít nhất không crash toàn bộ pipeline.
    return ImageFont.load_default()


def _wrap_text(text: str, font: ImageFont.ImageFont, max_width: int, draw: ImageDraw.ImageDraw) -> list[str]:
    """Word-wrap theo độ rộng pixel THẬT (đo bằng draw.textlength), không phải đếm ký tự -
    chính xác hơn vì tiếng Việt có ký tự rộng/hẹp khác nhau (vd "ư" hẹp hơn "ộ")."""
    words = text.split()
    if not words:
        return []
    lines: list[str] = []
    cur = ""
    for w in words:
        trial = f"{cur} {w}".strip()
        if draw.textlength(trial, font=font) <= max_width:
            cur = trial
        else:
            if cur:
                lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


def generate_placeholder_image(text: str, out_path: Path, size: tuple[int, int] = (1920, 1080)) -> Path:
    img = Image.new("RGB", size, color=(20, 24, 32))
    draw = ImageDraw.Draw(img)
    font = _load_font(48)
    max_width = size[0] - 160
    lines = _wrap_text(text[:400], font, max_width, draw)

    line_height = 60
    total_height = len(lines) * line_height
    y = size[1] // 2 - total_height // 2
    for line in lines:
        draw.text((80, y), line, fill=(230, 230, 230), font=font)
        y += line_height

    out_path.parent.mkdir(parents=True, exist_ok=True)
    img.save(out_path)
    return out_path


# ============================================================================
# Minh hoạ silhouette - tầng placeholder TỐT HƠN generate_placeholder_image()
# ============================================================================
# Người dùng phản hồi thật (sau khi xem demo Thành Cát Tư Hãn render bằng
# generate_placeholder_image()): "chỉ có text ko có hình ảnh âm thanh". Đúng - trước giờ
# placeholder CHỈ vẽ chữ trên nền màu phẳng. Ảnh AI thật (mflux/Z-Image Turbo, xem
# image_service.py) cần Apple Silicon + MLX, KHÔNG chạy được trong sandbox Linux này -
# nên không thể tạo ảnh photorealistic ở đây. Thay vào đó, phần dưới đây thêm 1 tầng
# placeholder trung gian: vẽ CẢNH minh hoạ silhouette phẳng thật (bầu trời gradient, núi,
# yurt, kỵ binh, lửa trại, bản đồ có mũi tên chinh phạt...) bằng các hàm PIL cơ bản -
# không phải ảnh AI, nhưng đỡ khô khan hơn nhiều so với chỉ có chữ trên nền phẳng, và
# không cần model/mạng nào cả nên chạy được ở bất kỳ môi trường nào (kể cả sandbox này).
# Vẫn dùng subtitle (mục 13) để hiển thị narration đầy đủ, KHÔNG in narration dài lên ảnh
# nữa (khác generate_placeholder_image) - ảnh giờ chỉ có tiêu đề ngắn + cảnh minh hoạ.

_SILHOUETTE = (18, 16, 22)


def _gradient_vertical(size: tuple[int, int], top_rgb: tuple[int, int, int], bottom_rgb: tuple[int, int, int]) -> Image.Image:
    """Vẽ nền gradient dọc bằng draw.line() theo từng hàng pixel - nhanh hơn nhiều so với
    gán từng pixel một (2M+ lần gán cho khung 1920x1080 sẽ rất chậm)."""
    w, h = size
    img = Image.new("RGB", size, top_rgb)
    draw = ImageDraw.Draw(img)
    for y in range(h):
        t = y / max(h - 1, 1)
        r = int(top_rgb[0] + (bottom_rgb[0] - top_rgb[0]) * t)
        g = int(top_rgb[1] + (bottom_rgb[1] - top_rgb[1]) * t)
        b = int(top_rgb[2] + (bottom_rgb[2] - top_rgb[2]) * t)
        draw.line([(0, y), (w, y)], fill=(r, g, b))
    return img


def _draw_stars(draw: ImageDraw.ImageDraw, size: tuple[int, int], seed: int, count: int = 70, max_y_frac: float = 0.55) -> None:
    rng = random.Random(seed)
    for _ in range(count):
        x = rng.randint(0, size[0])
        y = rng.randint(0, int(size[1] * max_y_frac))
        r = rng.choice([1, 1, 1, 2])
        b = rng.randint(170, 255)
        draw.ellipse([x - r, y - r, x + r, y + r], fill=(b, b, b))


def _draw_mountain_range(draw: ImageDraw.ImageDraw, size: tuple[int, int], baseline_frac: float, color: tuple[int, int, int], seed: int) -> None:
    rng = random.Random(seed)
    w, h = size
    base_y = h * baseline_frac
    points = [(-10, h + 10)]
    x = -50.0
    while x < w + 50:
        peak_h = rng.randint(int(h * 0.05), int(h * 0.17))
        points.append((x, base_y - peak_h))
        x += rng.randint(150, 280)
    points.append((w + 50, base_y))
    points.append((w + 10, h + 10))
    draw.polygon(points, fill=color)


def _draw_ground(draw: ImageDraw.ImageDraw, size: tuple[int, int], top_frac: float, color: tuple[int, int, int]) -> None:
    w, h = size
    draw.rectangle([0, h * top_frac, w, h], fill=color)


def _draw_yurt(draw: ImageDraw.ImageDraw, cx: float, ground_y: float, scale: float, color: tuple[int, int, int]) -> None:
    w = 170 * scale
    wall_h = 55 * scale
    dome_h = 75 * scale
    draw.polygon(
        [
            (cx - w / 2, ground_y),
            (cx - w / 2 * 0.85, ground_y - wall_h),
            (cx + w / 2 * 0.85, ground_y - wall_h),
            (cx + w / 2, ground_y),
        ],
        fill=color,
    )
    dome_bbox = [cx - w / 2 * 0.9, ground_y - wall_h - dome_h, cx + w / 2 * 0.9, ground_y - wall_h + dome_h * 0.15]
    draw.pieslice(dome_bbox, 180, 360, fill=color)
    draw.rectangle([cx - 6 * scale, ground_y - wall_h - dome_h - 10 * scale, cx + 6 * scale, ground_y - wall_h - dome_h + 6 * scale], fill=color)


def _draw_horse_rider(
    draw: ImageDraw.ImageDraw,
    cx: float,
    ground_y: float,
    scale: float,
    color: tuple[int, int, int],
    facing: int = 1,
    weapon: str = "sword",
) -> None:
    """Pictogram silhouette kỵ binh (không phải ảnh thật) - đủ để nhận ra hình dáng
    ngựa + người cưỡi, facing=1 quay phải / -1 quay trái."""
    body_w = 130 * scale
    body_h = 55 * scale
    body_cy = ground_y - 55 * scale

    for i, lx_frac in enumerate([-0.32, -0.08, 0.14, 0.36]):
        lx = cx + body_w * lx_frac * facing
        offset = (10 * scale if i % 2 == 0 else -10 * scale) * facing
        draw.line([(lx, body_cy + body_h * 0.25), (lx + offset, ground_y)], fill=color, width=max(3, int(6 * scale)))

    draw.ellipse([cx - body_w / 2, body_cy - body_h / 2, cx + body_w / 2, body_cy + body_h / 2], fill=color)

    neck_base = (cx + body_w / 2 * facing * 0.7, body_cy - body_h * 0.15)
    mid = (cx + body_w / 2 * facing * 0.95, body_cy - body_h * 0.95)
    head_tip = (cx + body_w / 2 * facing * 1.4, body_cy - body_h * 1.35)
    jaw = (cx + body_w / 2 * facing * 1.15, body_cy - body_h * 0.65)
    draw.polygon([neck_base, mid, head_tip, jaw], fill=color)

    tail_base = (cx - body_w / 2 * facing * 0.9, body_cy - body_h * 0.05)
    draw.line([tail_base, (tail_base[0] - 30 * scale * facing, tail_base[1] + 35 * scale)], fill=color, width=max(3, int(5 * scale)))

    rider_cx = cx + body_w * 0.05 * facing
    torso_cy = body_cy - body_h * 0.95
    draw.ellipse([rider_cx - 18 * scale, torso_cy - 28 * scale, rider_cx + 18 * scale, torso_cy + 16 * scale], fill=color)
    head_cy = torso_cy - 28 * scale - 16 * scale
    draw.ellipse([rider_cx - 13 * scale, head_cy - 13 * scale, rider_cx + 13 * scale, head_cy + 13 * scale], fill=color)

    arm_start = (rider_cx, torso_cy - 8 * scale)
    arm_end = (rider_cx + 42 * scale * facing, torso_cy - 62 * scale)
    draw.line([arm_start, arm_end], fill=color, width=max(3, int(5 * scale)))
    if weapon == "sword":
        draw.line(
            [arm_end, (arm_end[0] + 22 * scale * facing, arm_end[1] - 22 * scale)],
            fill=color,
            width=max(2, int(4 * scale)),
        )
    elif weapon == "bow":
        bow_bbox = [arm_end[0] - 20 * scale, arm_end[1] - 30 * scale, arm_end[0] + 20 * scale, arm_end[1] + 30 * scale]
        start_a, end_a = (250, 110) if facing > 0 else (70, 290)
        draw.arc(bow_bbox, start_a, end_a, fill=color, width=max(2, int(3 * scale)))


def _draw_campfire(draw: ImageDraw.ImageDraw, cx: float, ground_y: float, scale: float) -> None:
    draw.line([(cx - 26 * scale, ground_y), (cx + 16 * scale, ground_y - 9 * scale)], fill=(90, 60, 40), width=int(8 * scale))
    draw.line([(cx - 16 * scale, ground_y - 7 * scale), (cx + 26 * scale, ground_y)], fill=(90, 60, 40), width=int(8 * scale))
    draw.ellipse([cx - 18 * scale, ground_y - 58 * scale, cx + 18 * scale, ground_y - 6 * scale], fill=(224, 104, 28))
    draw.ellipse([cx - 10 * scale, ground_y - 46 * scale, cx + 10 * scale, ground_y - 8 * scale], fill=(250, 190, 60))


def _draw_banner(draw: ImageDraw.ImageDraw, cx: float, ground_y: float, scale: float, color: tuple[int, int, int]) -> None:
    pole_h = 190 * scale
    draw.line([(cx, ground_y), (cx, ground_y - pole_h)], fill=color, width=int(6 * scale))
    draw.polygon(
        [(cx, ground_y - pole_h), (cx + 75 * scale, ground_y - pole_h + 26 * scale), (cx, ground_y - pole_h + 52 * scale)],
        fill=color,
    )


def _draw_person(draw: ImageDraw.ImageDraw, cx: float, ground_y: float, scale: float, color: tuple[int, int, int]) -> None:
    head_r = 11 * scale
    body_h = 72 * scale
    draw.ellipse([cx - head_r, ground_y - body_h - head_r * 2, cx + head_r, ground_y - body_h], fill=color)
    draw.polygon(
        [(cx - 17 * scale, ground_y), (cx - 11 * scale, ground_y - body_h), (cx + 11 * scale, ground_y - body_h), (cx + 17 * scale, ground_y)],
        fill=color,
    )


def _draw_conquest_map(draw: ImageDraw.ImageDraw, size: tuple[int, int], color: tuple[int, int, int]) -> None:
    """Bản đồ cách điệu (không phải bản đồ địa lý thật - xem map_engine.py cho bản đồ
    GeoJSON chính xác) + mũi tên cong biểu trưng hướng chinh phạt Đông sang Tây."""
    w, h = size
    cx, cy = w * 0.64, h * 0.55
    draw.ellipse([cx - 260, cy - 165, cx + 260, cy + 165], outline=color, width=5)

    x0, y0 = w * 0.80, h * 0.56
    x1, y1 = w * 0.28, h * 0.40
    ctrl_x, ctrl_y = w * 0.55, h * 0.16
    pts = []
    for i in range(41):
        t = i / 40
        x = (1 - t) ** 2 * x0 + 2 * (1 - t) * t * ctrl_x + t**2 * x1
        y = (1 - t) ** 2 * y0 + 2 * (1 - t) * t * ctrl_y + t**2 * y1
        pts.append((x, y))
    draw.line(pts, fill=color, width=7)

    ex, ey = pts[-1]
    ex2, ey2 = pts[-4]
    angle = math.atan2(ey - ey2, ex - ex2)
    ah = 26
    p2 = (ex - ah * math.cos(angle - 0.5), ey - ah * math.sin(angle - 0.5))
    p3 = (ex - ah * math.cos(angle + 0.5), ey - ah * math.sin(angle + 0.5))
    draw.polygon([(ex, ey), p2, p3], fill=color)


def _draw_title_caption(img: Image.Image, title: str) -> None:
    draw = ImageDraw.Draw(img)
    font = _load_font(52)
    w, _h = img.size
    tw = draw.textlength(title, font=font)
    x = 80
    y = 60
    # viền tối phía sau chữ để đọc được trên mọi nền gradient (thay vì chỉ đặt màu chữ cố định)
    draw.rectangle([x - 20, y - 14, x + tw + 20, y + 68], fill=(0, 0, 0, 0) if img.mode == "RGBA" else (10, 10, 14))
    draw.text((x, y), title, fill=(240, 235, 225), font=font)


SceneKey = str  # "childhood" | "alliance" | "coronation" | "conquest" | "empire" | "legacy"

_SCENE_BUILDERS: dict[SceneKey, "callable"] = {}


def _register(key: SceneKey):
    def deco(fn):
        _SCENE_BUILDERS[key] = fn
        return fn

    return deco


@_register("childhood")
def _scene_childhood(img: Image.Image, draw: ImageDraw.ImageDraw, size: tuple[int, int]) -> None:
    w, h = size
    _draw_stars(draw, size, seed=1)
    _draw_mountain_range(draw, size, 0.72, (30, 30, 42), seed=1)
    _draw_ground(draw, size, 0.78, (24, 26, 34))
    _draw_yurt(draw, w * 0.22, h * 0.78, 1.1, _SILHOUETTE)
    _draw_campfire(draw, w * 0.5, h * 0.78, 1.0)
    _draw_person(draw, w * 0.62, h * 0.78, 1.2, _SILHOUETTE)


@_register("alliance")
def _scene_alliance(img: Image.Image, draw: ImageDraw.ImageDraw, size: tuple[int, int]) -> None:
    w, h = size
    _draw_stars(draw, size, seed=2, count=30, max_y_frac=0.35)
    _draw_mountain_range(draw, size, 0.7, (34, 30, 34), seed=2)
    _draw_ground(draw, size, 0.78, (26, 24, 30))
    _draw_horse_rider(draw, w * 0.28, h * 0.78, 1.15, _SILHOUETTE, facing=1, weapon="sword")
    _draw_horse_rider(draw, w * 0.62, h * 0.78, 1.15, _SILHOUETTE, facing=-1, weapon="sword")


@_register("coronation")
def _scene_coronation(img: Image.Image, draw: ImageDraw.ImageDraw, size: tuple[int, int]) -> None:
    w, h = size
    _draw_mountain_range(draw, size, 0.68, (36, 30, 26), seed=3)
    _draw_ground(draw, size, 0.78, (28, 24, 24))
    _draw_banner(draw, w * 0.5, h * 0.78, 1.3, _SILHOUETTE)
    for i, fx in enumerate([0.30, 0.38, 0.62, 0.70, 0.78]):
        _draw_person(draw, w * fx, h * 0.78, 0.95 + 0.05 * (i % 2), _SILHOUETTE)


@_register("conquest")
def _scene_conquest(img: Image.Image, draw: ImageDraw.ImageDraw, size: tuple[int, int]) -> None:
    w, h = size
    _draw_ground(draw, size, 0.78, (26, 20, 20))
    _draw_horse_rider(draw, w * 0.20, h * 0.78, 1.0, _SILHOUETTE, facing=1, weapon="bow")
    _draw_horse_rider(draw, w * 0.42, h * 0.80, 0.9, _SILHOUETTE, facing=1, weapon="bow")
    _draw_horse_rider(draw, w * 0.66, h * 0.77, 1.05, _SILHOUETTE, facing=1, weapon="sword")


@_register("empire")
def _scene_empire(img: Image.Image, draw: ImageDraw.ImageDraw, size: tuple[int, int]) -> None:
    _draw_conquest_map(draw, size, (224, 214, 190))


@_register("legacy")
def _scene_legacy(img: Image.Image, draw: ImageDraw.ImageDraw, size: tuple[int, int]) -> None:
    w, h = size
    _draw_mountain_range(draw, size, 0.72, (40, 28, 24), seed=6)
    _draw_ground(draw, size, 0.78, (30, 22, 20))
    _draw_horse_rider(draw, w * 0.6, h * 0.78, 1.1, _SILHOUETTE, facing=-1, weapon="sword")
    _draw_campfire(draw, w * 0.22, h * 0.78, 0.9)


def generate_illustrated_scene(
    scene_key: SceneKey,
    title: str,
    out_path: Path,
    size: tuple[int, int] = (1920, 1080),
    sky_top: tuple[int, int, int] = (24, 20, 40),
    sky_bottom: tuple[int, int, int] = (120, 84, 60),
) -> Path:
    """Sinh 1 ảnh cảnh minh hoạ silhouette (KHÔNG phải ảnh AI thật) cho scene_key đã đăng
    ký ở _SCENE_BUILDERS. Dùng khi chưa cấu hình ImageProvider thật (mflux/Z-Image Turbo -
    xem image_service.py) nhưng vẫn muốn video có gì đó hơn là chữ trên nền phẳng."""
    if scene_key not in _SCENE_BUILDERS:
        raise ValueError(f"Không có scene minh hoạ '{scene_key}'. Có: {sorted(_SCENE_BUILDERS)}")

    img = _gradient_vertical(size, sky_top, sky_bottom)
    draw = ImageDraw.Draw(img)
    _SCENE_BUILDERS[scene_key](img, draw, size)
    if title:
        _draw_title_caption(img, title)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    img.save(out_path)
    return out_path
