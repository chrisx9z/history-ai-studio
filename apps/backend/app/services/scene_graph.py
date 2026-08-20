"""Scene Graph - Phase 5. Lắp ráp toàn bộ cấu trúc phân cấp Project -> Chapter -> Scene +
Chapter -> Track -> Clip -> Keyframe thành 1 cây JSON duy nhất, để frontend Timeline vẽ
toàn bộ editor trong 1 lần gọi API thay vì N+1 request rời rạc (list chapter, rồi list
scene từng chapter, rồi list track từng chapter, rồi list clip từng track...).

Hàm ở đây THUẦN (nhận list đã fetch sẵn từ DB, không tự query) — router
(`routers/scenegraph.py`) chịu trách nhiệm query, module này chỉ nhóm/lồng lại. Giữ pattern
này để test được bằng dữ liệu giả, không cần ORM thật."""
from typing import Any


def _get(obj: Any, field: str) -> Any:
    return obj[field] if isinstance(obj, dict) else getattr(obj, field)


def _row_dict(obj: Any, fields: list[str]) -> dict:
    return {f: _get(obj, f) for f in fields}


SCENE_FIELDS = [
    "id", "chapter_id", "order", "duration_sec", "narration_text", "visual_type",
    "status", "image_path", "render_path", "subtitle_path",
]
TRACK_FIELDS = ["id", "chapter_id", "track_type", "name", "order", "muted", "solo", "volume_db"]
CLIP_FIELDS = ["id", "track_id", "scene_id", "source_path", "start_sec", "duration_sec", "trim_in", "trim_out", "order"]
KEYFRAME_FIELDS = ["id", "clip_id", "property", "time_sec", "value", "easing"]
CHAPTER_FIELDS = ["id", "project_id", "order", "title", "duration_sec", "render_path"]
PROJECT_FIELDS = ["id", "title", "topic", "target_duration_sec", "status", "ai_video_budget_cap_usd"]


def build_scene_graph(
    project: Any,
    chapters: list[Any],
    scenes: list[Any],
    tracks: list[Any],
    clips: list[Any],
    keyframes: list[Any],
) -> dict:
    """Nhóm scenes theo chapter_id, tracks theo chapter_id, clips theo track_id, keyframes
    theo clip_id — rồi lồng vào nhau theo đúng cây phân cấp. Độ phức tạp O(n) (1 lần
    duyệt mỗi list để nhóm bằng dict, không phải O(n^2) lồng vòng lặp tìm kiếm)."""
    scenes_by_chapter: dict[int, list] = {}
    for s in scenes:
        scenes_by_chapter.setdefault(_get(s, "chapter_id"), []).append(s)

    tracks_by_chapter: dict[int, list] = {}
    for t in tracks:
        tracks_by_chapter.setdefault(_get(t, "chapter_id"), []).append(t)

    clips_by_track: dict[int, list] = {}
    for c in clips:
        clips_by_track.setdefault(_get(c, "track_id"), []).append(c)

    keyframes_by_clip: dict[int, list] = {}
    for k in keyframes:
        keyframes_by_clip.setdefault(_get(k, "clip_id"), []).append(k)

    chapter_nodes = []
    for ch in sorted(chapters, key=lambda c: _get(c, "order")):
        chapter_id = _get(ch, "id")
        chapter_scenes = sorted(scenes_by_chapter.get(chapter_id, []), key=lambda s: _get(s, "order"))
        chapter_tracks = sorted(tracks_by_chapter.get(chapter_id, []), key=lambda t: _get(t, "order"))

        track_nodes = []
        for tr in chapter_tracks:
            track_id = _get(tr, "id")
            track_clips = sorted(clips_by_track.get(track_id, []), key=lambda c: _get(c, "start_sec"))
            clip_nodes = []
            for cl in track_clips:
                clip_id = _get(cl, "id")
                clip_keyframes = sorted(keyframes_by_clip.get(clip_id, []), key=lambda k: _get(k, "time_sec"))
                clip_nodes.append({
                    **_row_dict(cl, CLIP_FIELDS),
                    "keyframes": [_row_dict(k, KEYFRAME_FIELDS) for k in clip_keyframes],
                })
            track_nodes.append({**_row_dict(tr, TRACK_FIELDS), "clips": clip_nodes})

        chapter_nodes.append({
            **_row_dict(ch, CHAPTER_FIELDS),
            "scenes": [_row_dict(s, SCENE_FIELDS) for s in chapter_scenes],
            "tracks": track_nodes,
        })

    return {"project": _row_dict(project, PROJECT_FIELDS), "chapters": chapter_nodes}
