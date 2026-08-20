"""Chạy: pytest tests/test_scene_graph.py (thuần, dùng dict giả thay vì ORM thật)"""
from app.services.scene_graph import build_scene_graph


def test_build_scene_graph_full_tree():
    project = {"id": 1, "title": "T", "topic": "x", "target_duration_sec": 600, "status": "draft", "ai_video_budget_cap_usd": 5.0}
    chapters = [{"id": 10, "project_id": 1, "order": 0, "title": "Ch1", "duration_sec": 0, "render_path": None}]
    scenes = [{"id": 100, "chapter_id": 10, "order": 0, "duration_sec": 3.0, "narration_text": "x",
               "visual_type": "historical_image", "status": "pending", "image_path": None,
               "render_path": None, "subtitle_path": None}]
    tracks = [{"id": 20, "chapter_id": 10, "track_type": "audio", "name": "A1", "order": 0,
               "muted": False, "solo": False, "volume_db": 0.0}]
    clips = [{"id": 30, "track_id": 20, "scene_id": 100, "source_path": "/x.wav", "start_sec": 0.0,
              "duration_sec": 3.0, "trim_in": 0.0, "trim_out": None, "order": 0}]
    keyframes = [{"id": 40, "clip_id": 30, "property": "volume", "time_sec": 1.0, "value": 0.5, "easing": "linear"}]

    graph = build_scene_graph(project, chapters, scenes, tracks, clips, keyframes)
    assert graph["project"]["id"] == 1
    assert len(graph["chapters"]) == 1
    ch = graph["chapters"][0]
    assert ch["id"] == 10
    assert len(ch["scenes"]) == 1 and ch["scenes"][0]["id"] == 100
    assert len(ch["tracks"]) == 1
    tr = ch["tracks"][0]
    assert len(tr["clips"]) == 1
    cl = tr["clips"][0]
    assert len(cl["keyframes"]) == 1
    assert cl["keyframes"][0]["id"] == 40


def test_build_scene_graph_no_chapters_returns_empty_list():
    project = {"id": 2, "title": "Empty", "topic": "y", "target_duration_sec": 600, "status": "draft", "ai_video_budget_cap_usd": 5.0}
    graph = build_scene_graph(project, [], [], [], [], [])
    assert graph["chapters"] == []


def test_build_scene_graph_sorts_by_order_and_time():
    project = {"id": 1, "title": "T", "topic": "x", "target_duration_sec": 600, "status": "draft", "ai_video_budget_cap_usd": 5.0}
    chapters = [
        {"id": 2, "project_id": 1, "order": 1, "title": "Ch2", "duration_sec": 0, "render_path": None},
        {"id": 1, "project_id": 1, "order": 0, "title": "Ch1", "duration_sec": 0, "render_path": None},
    ]
    graph = build_scene_graph(project, chapters, [], [], [], [])
    assert [c["title"] for c in graph["chapters"]] == ["Ch1", "Ch2"]
