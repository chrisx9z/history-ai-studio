"""Map Animation Engine - mục 10 (Phase 3).

LƯU Ý QUAN TRỌNG VỀ THAY THẾ CÔNG NGHỆ: bản kế hoạch gốc đề xuất MapLibre GL + Chromium
frame rendering (render map HTML/JS bằng trình duyệt headless, chụp từng frame). Sandbox
này KHÔNG có Chromium, KHÔNG có mạng để cài maplibre-gl qua npm, nên module này dùng
Pillow (đã có sẵn, không cần mạng) để vẽ trực tiếp territory/route lên canvas bằng phép
chiếu equirectangular đơn giản - không đẹp bằng MapLibre GL thật (không có basemap, không
bo góc/antialiasing cao cấp), nhưng là chức năng THẬT chạy được và test được ngay, thay vì
một stub rỗng. Khi có Node + Chromium trên máy Mac, có thể nâng cấp lên MapLibre GL thật
mà không đổi schema MapScene (chỉ đổi renderer).
"""
import json
import math
import subprocess
from pathlib import Path
from typing import Any


def project_lonlat(
    lon: float, lat: float, center: tuple[float, float], zoom: float, width: int, height: int, base_scale: float = 8.0
) -> tuple[float, float]:
    """Chiếu equirectangular đơn giản (KHÔNG phải Web Mercator như MapLibre thật) - đủ
    dùng cho các cảnh zoom vào 1 khu vực nhỏ/vừa (mục 10: army path, territory 1 đế chế),
    sẽ méo rõ rệt nếu zoom ra toàn cầu hoặc dùng gần cực - ghi rõ giới hạn này."""
    scale = base_scale * (2 ** zoom)
    x = width / 2 + (lon - center[0]) * scale
    y = height / 2 - (lat - center[1]) * scale
    return x, y


def _project_ring(ring: list[list[float]], center, zoom, width, height) -> list[tuple[float, float]]:
    return [project_lonlat(pt[0], pt[1], center, zoom, width, height) for pt in ring]


def _iter_polygons(geometry: dict) -> list[list[list[float]]]:
    """Trả về list các polygon, mỗi polygon là list ring (ring đầu = exterior, ring sau =
    hole). LỊCH SỬ: Phase 3 MVP cố tình bỏ qua hole (chỉ ghi giới hạn, không xử lý) -
    render_map_frame() giờ đã vẽ hole thật (xem _draw_polygon_with_holes) nên hàm này vẫn
    trả nguyên cấu trúc đầy đủ ring, không lọc bớt gì cả - giữ đúng dữ liệu GeoJSON gốc."""
    gtype = geometry.get("type")
    if gtype == "Polygon":
        return [geometry["coordinates"]]
    if gtype == "MultiPolygon":
        return geometry["coordinates"]
    raise ValueError(f"Không hỗ trợ geometry type '{gtype}' cho territory (chỉ Polygon/MultiPolygon)")


def path_total_length(points: list[tuple[float, float]]) -> float:
    return sum(
        math.hypot(points[i + 1][0] - points[i][0], points[i + 1][1] - points[i][1])
        for i in range(len(points) - 1)
    )


def partial_path(points: list[tuple[float, float]], fraction: float) -> list[tuple[float, float]]:
    """Trả về danh sách điểm của `points` tính tới `fraction` (0..1) độ dài quãng đường -
    dùng để vẽ route animation kiểu 'army advance' tiến dần theo thời gian (mục 9:
    Army movement / Arrow path)."""
    if fraction <= 0 or len(points) < 2:
        return points[:1]
    total = path_total_length(points)
    if total == 0:
        return points
    target = total * min(fraction, 1.0)
    acc = 0.0
    result = [points[0]]
    for i in range(len(points) - 1):
        seg_len = math.hypot(points[i + 1][0] - points[i][0], points[i + 1][1] - points[i][1])
        if acc + seg_len >= target:
            remain = target - acc
            t = remain / seg_len if seg_len > 0 else 0
            x = points[i][0] + (points[i + 1][0] - points[i][0]) * t
            y = points[i][1] + (points[i + 1][1] - points[i][1]) * t
            result.append((x, y))
            return result
        acc += seg_len
        result.append(points[i + 1])
    return result


from PIL import Image, ImageDraw  # noqa: E402


def load_geojson(path: Path) -> dict:
    return json.loads(Path(path).read_text())


def render_map_frame(
    map_scene: dict[str, Any],
    out_path: Path,
    geojson_cache: dict[str, dict],
    route_fraction: float = 1.0,
    size: tuple[int, int] = (1920, 1080),
    background_color: tuple[int, int, int] = (198, 220, 234),
) -> Path:
    """Vẽ 1 frame map: territory tô màu + route (tiến `route_fraction` quãng đường).

    map_scene: dict theo schema mục 10, vd:
      {"year": 1812, "camera": {"center": [31.0, 52.0], "zoom": 4.2},
       "territories": [{"entity": "French Empire", "geojson_path": "france_1812.geojson",
                         "color": "#1A2A44"}],
       "routes": [{"coordinates": [[2.35, 48.85], [37.6, 55.75]],
                    "color": "#B5292A", "width": 4}]}

    geojson_cache: dict {geojson_path: geojson_dict_da_parse} - key PHẢI khớp với
    territory["geojson_path"] (đã có bug thật lúc integration test: map_engine.py dùng
    key "geojson" trong khi router (TerritoryIn) dùng "geojson_path" - 2 module viết
    riêng, chỉ lộ ra khi nối lại chạy thật. Đã thống nhất dùng "geojson_path" ở mọi nơi).
    Caller tự load file trước (không đọc file trong hàm này để dễ test bằng dữ liệu
    inline, không cần file thật trên đĩa).
    """
    width, height = size
    center = tuple(map_scene["camera"]["center"])
    zoom = map_scene["camera"]["zoom"]

    img = Image.new("RGB", size, color=background_color)
    draw = ImageDraw.Draw(img)

    for territory in map_scene.get("territories", []):
        geo = geojson_cache.get(territory["geojson_path"])
        if geo is None:
            continue
        color = _hex_to_rgb(territory.get("color", "#8899AA"))
        for feature_geom in _feature_geometries(geo):
            for polygon in _iter_polygons(feature_geom):
                exterior = _project_ring(polygon[0], center, zoom, width, height)
                holes = [_project_ring(ring, center, zoom, width, height) for ring in polygon[1:]]
                if len(exterior) >= 3:
                    _draw_polygon_with_holes(img, exterior, holes, color)

    for route in map_scene.get("routes", []):
        coords = route.get("coordinates")
        if not coords:
            continue
        projected = [project_lonlat(pt[0], pt[1], center, zoom, width, height) for pt in coords]
        partial = partial_path(projected, route_fraction)
        if len(partial) >= 2:
            color = _hex_to_rgb(route.get("color", "#B5292A"))
            draw.line(partial, fill=color, width=route.get("width", 4))

    year = map_scene.get("year")
    if year:
        draw.text((30, height - 60), str(year), fill=(30, 30, 30))

    out_path.parent.mkdir(parents=True, exist_ok=True)
    img.save(out_path)
    return out_path


def _draw_polygon_with_holes(
    img: Image.Image, exterior: list[tuple[float, float]], holes: list[list[tuple[float, float]]], color: tuple[int, int, int]
) -> None:
    """Vẽ polygon có thể có hole (ring trong - vd biên giới 1 đế chế bao quanh 1 vùng đất
    thuộc chủ quyền khác, không nên bị tô nhầm màu đế chế đó). `ImageDraw.polygon()` của
    Pillow không hỗ trợ polygon-with-holes trực tiếp, nên vẽ lên 1 layer RGBA riêng: tô đầy
    exterior (alpha=255), rồi "khoét" từng hole bằng cách set alpha vùng đó về 0 (KHÔNG vẽ
    đè màu nền - giữ nguyên bất cứ gì đã có sẵn trên canvas chính bên dưới hole, đúng ngữ
    nghĩa GeoJSON: hole nghĩa là "đây không thuộc polygon này", không phải "tô màu nền tại
    đây"). Composite layer đó lên canvas chính bằng `paste(..., mask=overlay)` - Pillow tự
    dùng kênh alpha của overlay làm mask, vùng alpha=0 giữ nguyên pixel gốc của canvas."""
    overlay = Image.new("RGBA", img.size, (0, 0, 0, 0))
    overlay_draw = ImageDraw.Draw(overlay)
    overlay_draw.polygon(exterior, fill=(*color, 255))
    for hole in holes:
        if len(hole) >= 3:
            overlay_draw.polygon(hole, fill=(0, 0, 0, 0))
    img.paste(overlay, (0, 0), overlay)


def _feature_geometries(geojson: dict) -> list[dict]:
    if geojson.get("type") == "FeatureCollection":
        return [f["geometry"] for f in geojson["features"]]
    if geojson.get("type") == "Feature":
        return [geojson["geometry"]]
    return [geojson]  # da la geometry object thuan


def _hex_to_rgb(hex_color: str) -> tuple[int, int, int]:
    h = hex_color.lstrip("#")
    return tuple(int(h[i : i + 2], 16) for i in (0, 2, 4))


def render_map_route_animation(
    map_scene: dict[str, Any],
    geojson_cache: dict[str, dict],
    work_dir: Path,
    n_frames: int = 30,
    size: tuple[int, int] = (1920, 1080),
) -> list[Path]:
    """Sinh n_frames ảnh, route tiến dần từ 0% -> 100% quãng đường (mục 9: Army movement
    preset). Territory luôn vẽ đủ (không animate màu ở Phase 3 MVP - fade-in territory
    để dành cho bản nâng cấp sau)."""
    work_dir.mkdir(parents=True, exist_ok=True)
    frame_paths = []
    for i in range(1, n_frames + 1):
        fraction = i / n_frames
        frame_path = work_dir / f"frame_{i:04d}.png"
        render_map_frame(map_scene, frame_path, geojson_cache, route_fraction=fraction, size=size)
        frame_paths.append(frame_path)
    return frame_paths


def frames_to_video(frame_paths: list[Path], out_path: Path, fps: int = 30) -> Path:
    """Ghép dãy frame PNG thành video bằng ffmpeg. Yêu cầu frame_paths đặt tên tuần tự
    dạng frame_%04d.png trong cùng 1 thư mục (đúng như render_map_route_animation sinh
    ra) - dùng ffmpeg -framerate thay vì concat demuxer vì nhanh hơn nhiều cho ảnh liên
    tục cùng kích thước."""
    if not frame_paths:
        raise ValueError("frame_paths rỗng - không có gì để ghép video")
    pattern = frame_paths[0].parent / "frame_%04d.png"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        "ffmpeg", "-y", "-framerate", str(fps), "-i", str(pattern),
        "-c:v", "libx264", "-pix_fmt", "yuv420p", str(out_path),
    ]
    subprocess.run(cmd, check=True, capture_output=True)
    return out_path
