"""Chạy: pytest tests/test_scenegraph_router.py (cần ffmpeg)"""
import subprocess

import pytest
from fastapi import HTTPException
from sqlmodel import Session

from app.models import Chapter, Project, Scene
from app.routers import scenegraph, timeline


def test_get_scene_graph_full_tree(tmp_path):
    audio = tmp_path / "a.wav"
    subprocess.run(
        ["ffmpeg", "-y", "-f", "lavfi", "-i", "sine=frequency=440:duration=3", str(audio)],
        check=True, capture_output=True,
    )
    session = Session()
    project = Project(title="Napoleon", topic="x")
    session.add(project)
    chapter = Chapter(project_id=project.id, order=0, title="Ch1")
    session.add(chapter)
    scene = Scene(chapter_id=chapter.id, order=0, duration_sec=3.0, narration_text="test")
    session.add(scene)
    track = timeline.create_track(chapter.id, timeline.TrackCreate(track_type="audio", name="A1"), session=session)
    clip = timeline.add_clip(track.id, timeline.ClipCreate(source_path=str(audio)), session=session)
    timeline.add_keyframe(clip.id, timeline.KeyframeCreate(property="volume", time_sec=1.0, value=0.8), session=session)

    graph = scenegraph.get_scene_graph(project.id, session=session)
    assert graph["project"]["id"] == project.id
    assert len(graph["chapters"]) == 1
    ch_node = graph["chapters"][0]
    assert len(ch_node["scenes"]) == 1
    assert len(ch_node["tracks"]) == 1
    assert len(ch_node["tracks"][0]["clips"]) == 1
    assert len(ch_node["tracks"][0]["clips"][0]["keyframes"]) == 1


def test_get_scene_graph_missing_project_raises_404():
    session = Session()
    with pytest.raises(HTTPException) as exc_info:
        scenegraph.get_scene_graph(999999, session=session)
    assert exc_info.value.status_code == 404


def test_get_scene_graph_no_chapters_returns_empty_list():
    session = Session()
    project = Project(title="Empty", topic="y")
    session.add(project)
    graph = scenegraph.get_scene_graph(project.id, session=session)
    assert graph["chapters"] == []
