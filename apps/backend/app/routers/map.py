import json
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlmodel import Session, select

from app.config import settings
from app.db import get_session
from app.models import MapScene, Scene
from app.services.map_engine import (
    frames_to_video,
    load_geojson,
    render_map_frame,
    render_map_route_animation,
)

router = APIRouter(prefix="/map", tags=["map"])


class TerritoryIn(BaseModel):
    entity: str
    geojson_path: str
    color: str = "#8899AA"


class RouteIn(BaseModel):
    coordinates: list[list[float]]
    color: str = "#B5292A"
    width: int = 4


class MapSceneCreate(BaseModel):
    year: int | None = None
    camera_center_lon: float
    camera_center_lat: float
    camera_zoom: float = 4.0
    territories: list[TerritoryIn] = []
    routes: list[RouteIn] = []


def _work_dir(scene_id: int) -> Path:
    return settings.projects_dir / "map_scenes" / f"scene_{scene_id}"


def _to_scene_dict(map_scene: MapScene) -> dict:
    return {
        "year": map_scene.year,
        "camera": {"center": [map_scene.camera_center_lon, map_scene.camera_center_lat], "zoom": map_scene.camera_zoom},
        "territories": json.loads(map_scene.territories_json),
        "routes": json.loads(map_scene.routes_json),
    }


def _load_geojson_cache(territories: list[dict]) -> dict[str, dict]:
    """Đọc file GeoJSON thật từ đĩa cho mỗi territory. Trả lỗi rõ ràng (không phải
    FileNotFoundError thô) nếu thiếu file - đây là lỗi người dùng thường gặp nhất khi
    dùng Map Engine (chưa chuẩn bị file .geojson) nên cần message hướng dẫn cụ thể."""
    cache = {}
    missing = []
    for t in territories:
        path = t["geojson_path"]
        if path in cache:
            continue
        if not Path(path).exists():
            missing.append(path)
            continue
        cache[path] = load_geojson(Path(path))
    if missing:
        raise HTTPException(
            400,
            f"Không tìm thấy file GeoJSON: {missing}. Map Engine cần file .geojson thật "
            "trên đĩa (vd tải từ Natural Earth Data) - xem mục 10/26 trong bản kế hoạch.",
        )
    return cache


@router.post("/scene/{scene_id}", response_model=MapScene)
def create_map_scene(scene_id: int, body: MapSceneCreate, session: Session = Depends(get_session)):
    scene = session.get(Scene, scene_id)
    if scene is None:
        raise HTTPException(404, f"Scene {scene_id} không tồn tại")

    map_scene = MapScene(
        scene_id=scene_id,
        year=body.year,
        camera_center_lon=body.camera_center_lon,
        camera_center_lat=body.camera_center_lat,
        camera_zoom=body.camera_zoom,
        territories_json=json.dumps([t.model_dump() for t in body.territories]),
        routes_json=json.dumps([r.model_dump() for r in body.routes]),
    )
    session.add(map_scene)

    scene.visual_type = "map_scene"
    session.add(scene)

    session.commit()
    session.refresh(map_scene)
    return map_scene


@router.get("/scene/{scene_id}", response_model=MapScene)
def get_map_scene(scene_id: int, session: Session = Depends(get_session)):
    result = session.exec(select(MapScene).where(MapScene.scene_id == scene_id)).all()
    if not result:
        raise HTTPException(404, f"Scene {scene_id} chưa có map scene nào")
    return result[0]


@router.post("/scene/{scene_id}/render")
def render_map_scene_static(scene_id: int, session: Session = Depends(get_session)):
    """Render 1 frame tĩnh (route hiện đủ 100%) thành ảnh + video theo duration của Scene
    - dùng cho map_scene không cần animation route (chỉ hiển thị bản đồ tĩnh)."""
    scene = session.get(Scene, scene_id)
    if scene is None:
        raise HTTPException(404, f"Scene {scene_id} không tồn tại")
    result = session.exec(select(MapScene).where(MapScene.scene_id == scene_id)).all()
    if not result:
        raise HTTPException(404, f"Scene {scene_id} chưa có map scene - tạo bằng POST /map/scene/{{scene_id}} trước")
    map_scene = result[0]

    scene_dict = _to_scene_dict(map_scene)
    geojson_cache = _load_geojson_cache(scene_dict["territories"])

    work_dir = _work_dir(scene_id)
    img_path = work_dir / "map_static.png"
    render_map_frame(scene_dict, img_path, geojson_cache, route_fraction=1.0)

    from app.services.render_service import render_scene as render_video_from_image

    out_path = work_dir / "map_static.mp4"
    render_video_from_image(img_path, None, scene.duration_sec, out_path)

    scene.image_path = str(img_path)
    scene.render_path = str(out_path)
    scene.status = "rendered"
    session.add(scene)
    session.commit()
    return {"scene_id": scene_id, "render_path": str(out_path)}


@router.post("/scene/{scene_id}/render-animation")
def render_map_scene_animation(scene_id: int, fps: int = 20, session: Session = Depends(get_session)):
    """Render route animation (tiến dần theo mục 9 Army movement) - số frame tính từ
    duration của Scene x fps, KHÔNG hard-code n_frames để animation dài/ngắn đúng thời
    lượng thật của scene."""
    scene = session.get(Scene, scene_id)
    if scene is None:
        raise HTTPException(404, f"Scene {scene_id} không tồn tại")
    result = session.exec(select(MapScene).where(MapScene.scene_id == scene_id)).all()
    if not result:
        raise HTTPException(404, f"Scene {scene_id} chưa có map scene - tạo bằng POST /map/scene/{{scene_id}} trước")
    map_scene = result[0]

    scene_dict = _to_scene_dict(map_scene)
    if not scene_dict["routes"]:
        raise HTTPException(400, "Map scene không có route nào để animate - dùng /render (tĩnh) thay vì /render-animation")
    geojson_cache = _load_geojson_cache(scene_dict["territories"])

    n_frames = max(2, round(scene.duration_sec * fps))
    work_dir = _work_dir(scene_id) / "route_anim"
    frames = render_map_route_animation(scene_dict, geojson_cache, work_dir, n_frames=n_frames)

    out_path = _work_dir(scene_id) / "map_animation.mp4"
    frames_to_video(frames, out_path, fps=fps)

    scene.render_path = str(out_path)
    scene.status = "rendered"
    session.add(scene)
    session.commit()
    return {"scene_id": scene_id, "render_path": str(out_path), "n_frames": n_frames}
