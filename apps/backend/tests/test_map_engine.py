"""Chạy: pytest tests/test_map_engine.py
Regression test cho bug tìm được lúc integration test: render_map_frame dùng key
"geojson" trong khi router dùng "geojson_path" - đã thống nhất "geojson_path".
"""
from PIL import Image

from app.services.map_engine import (
    partial_path,
    path_total_length,
    project_lonlat,
    render_map_frame,
)


def test_project_lonlat_center_maps_to_canvas_center():
    x, y = project_lonlat(2.35, 48.85, center=(2.35, 48.85), zoom=4, width=1920, height=1080)
    assert abs(x - 960) < 0.01
    assert abs(y - 540) < 0.01


def test_project_lonlat_north_is_up():
    center = (2.35, 48.85)
    x_base, y_base = project_lonlat(2.35, 48.85, center=center, zoom=4, width=1920, height=1080)
    x_north, y_north = project_lonlat(2.35, 58.85, center=center, zoom=4, width=1920, height=1080)
    assert y_north < y_base, "vi do lon hon (phia bac) phai co pixel y NHO hon (len tren)"


def test_partial_path_preserves_all_points_at_full_fraction():
    pts = [(0, 0), (10, 0), (10, 10)]
    assert partial_path(pts, 1.0) == pts


def test_partial_path_half_fraction_has_half_length():
    pts = [(0, 0), (10, 0), (10, 10)]
    total = path_total_length(pts)
    half = partial_path(pts, 0.5)
    assert abs(path_total_length(half) - total * 0.5) < 0.01


def test_render_map_frame_uses_geojson_path_key(tmp_path):
    """Regression chính: trước đây render_map_frame tra territory["geojson"] nhưng field
    thật trong schema/router là "geojson_path" -> KeyError khi chạy thật qua router,
    dù test đơn lẻ (dùng key sai nhất quán ở cả 2 chỗ) không phát hiện được."""
    geo = {
        "type": "Feature",
        "geometry": {"type": "Polygon", "coordinates": [[[-1, 43], [8, 43], [8, 50], [-1, 50], [-1, 43]]]},
    }
    map_scene = {
        "year": 1812,
        "camera": {"center": [10.0, 50.0], "zoom": 3.0},
        "territories": [{"entity": "France", "geojson_path": "france.geojson", "color": "#1A2A44"}],
        "routes": [],
    }
    out_path = tmp_path / "frame.png"
    render_map_frame(map_scene, out_path, geojson_cache={"france.geojson": geo})
    assert out_path.exists()
    assert out_path.stat().st_size > 0


def test_render_map_frame_missing_geojson_does_not_crash(tmp_path):
    map_scene = {
        "year": 1812,
        "camera": {"center": [10.0, 50.0], "zoom": 3.0},
        "territories": [{"entity": "X", "geojson_path": "missing.geojson", "color": "#000"}],
        "routes": [],
    }
    out_path = tmp_path / "frame.png"
    render_map_frame(map_scene, out_path, geojson_cache={})
    assert out_path.exists()


def test_render_map_frame_draws_hole_as_background_not_fill_color(tmp_path):
    """Regression cho giới hạn đã sửa: trước đây _iter_polygons trả về hole nhưng
    render_map_frame chỉ vẽ ring[0] (exterior), hoàn toàn bỏ qua hole -> polygon có hole
    (vd biên giới 1 đế chế bao quanh 1 vùng đất chủ quyền khác) sẽ bị tô kín màu sai. Test
    dựng 1 polygon vuông lớn (exterior) với 1 lỗ vuông nhỏ ở giữa (hole), render với
    center=(0,0) zoom=0 (scale=8.0/pixel-per-độ) trên canvas 200x200 rồi kiểm tra pixel
    thật: tâm canvas (nằm trong hole) phải là màu nền, vùng "donut" giữa exterior và hole
    phải là màu territory."""
    background_color = (198, 220, 234)
    territory_color = "#FF0000"
    geo = {
        "type": "Polygon",
        "coordinates": [
            [[-10, -10], [10, -10], [10, 10], [-10, 10], [-10, -10]],  # exterior: to
            [[-2, -2], [2, -2], [2, 2], [-2, 2], [-2, -2]],  # hole: nho o giua
        ],
    }
    map_scene = {
        "camera": {"center": [0.0, 0.0], "zoom": 0.0},
        "territories": [{"entity": "Empire", "geojson_path": "e.geojson", "color": territory_color}],
        "routes": [],
    }
    out_path = tmp_path / "frame.png"
    render_map_frame(
        map_scene, out_path, geojson_cache={"e.geojson": geo},
        size=(200, 200), background_color=background_color,
    )
    img = Image.open(out_path).convert("RGB")

    # Tam canvas (100,100) nam trong hole (-2..2 do -> pixel 84..116) -> phai la mau nen,
    # KHONG phai mau territory (do la bug can sua: truoc day se la mau do vi hole bi bo qua).
    assert img.getpixel((100, 100)) == background_color

    # Vung "donut" giua exterior (-10..10 do -> pixel 20..180) va hole (84..116) -
    # vd pixel (50,100) nam trong exterior nhung ngoai hole -> phai la mau territory (do).
    donut_pixel = img.getpixel((50, 100))
    assert donut_pixel[0] > 200 and donut_pixel[1] < 50, f"pixel donut phai la do, got {donut_pixel}"

    # Ngoai het ca exterior (vd goc tren trai (5,5)) -> van la mau nen.
    assert img.getpixel((5, 5)) == background_color
