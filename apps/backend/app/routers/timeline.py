"""Multitrack Timeline + Manual Trimming + Keyframe CRUD - mục 14, Phase 5. Track gắn ở
cấp Chapter (mỗi chapter render độc lập). Clip tham chiếu file media ĐÃ render sẵn
(scene/AI video/nhạc nền) và định vị nó trên track theo thời gian, có thể cắt (trim).
Keyframe lưu dữ liệu animation cho 1 thuộc tính của Clip - render PREVIEW thật qua
`POST /clip/{id}/render-keyframe-preview`, nhận CẢ ảnh tĩnh lẫn video làm nguồn (xem
`services/keyframe_compositor.py` - vẫn không phải compositor multi-layer đầy đủ như After
Effects, nhưng animation trên 1 video clip giờ composite thật theo từng frame)."""
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlmodel import Session, select

from app.config import settings
from app.db import get_session
from app.models import Chapter, Clip, Keyframe, Track
from app.services.audio_mixer import MixerInput, duck_background_under_narration, mix_audio_tracks
from app.services.keyframe_compositor import (
    KeyframePoint,
    is_video_source,
    mux_audio_from_source,
    render_keyframe_preview_frames,
)
from app.services.map_engine import frames_to_video
from app.services.timeline_editor import effective_clip_duration, trim_media

router = APIRouter(prefix="/timeline", tags=["timeline"])

VALID_TRACK_TYPES = {"video", "audio", "subtitle"}
VALID_KEYFRAME_PROPS = {"opacity", "volume", "scale", "x", "y"}


def _track_work_dir(track: Track) -> Path:
    return settings.projects_dir / f"chapter_{track.chapter_id}" / "timeline" / f"track_{track.id}"


def _chapter_mix_dir(chapter_id: int) -> Path:
    return settings.projects_dir / f"chapter_{chapter_id}" / "timeline" / "mixdown"


class TrackCreate(BaseModel):
    track_type: str
    name: str
    order: int = 0


class TrackUpdate(BaseModel):
    name: str | None = None
    order: int | None = None
    muted: bool | None = None
    solo: bool | None = None
    volume_db: float | None = None


class ClipCreate(BaseModel):
    source_path: str
    scene_id: int | None = None
    start_sec: float = 0.0
    trim_in: float = 0.0
    trim_out: float | None = None
    order: int = 0


class ClipTrimUpdate(BaseModel):
    trim_in: float
    trim_out: float | None = None


class ClipPositionUpdate(BaseModel):
    start_sec: float


class KeyframeCreate(BaseModel):
    property: str
    time_sec: float
    value: float
    easing: str = "linear"


@router.post("/chapter/{chapter_id}/track", response_model=Track)
def create_track(chapter_id: int, body: TrackCreate, session: Session = Depends(get_session)):
    chapter = session.get(Chapter, chapter_id)
    if chapter is None:
        raise HTTPException(404, "Chapter không tồn tại")
    if body.track_type not in VALID_TRACK_TYPES:
        raise HTTPException(400, f"track_type phải là 1 trong {sorted(VALID_TRACK_TYPES)}")
    track = Track(chapter_id=chapter_id, track_type=body.track_type, name=body.name, order=body.order)
    session.add(track)
    session.commit()
    session.refresh(track)
    return track


@router.get("/chapter/{chapter_id}/tracks", response_model=list[Track])
def list_tracks(chapter_id: int, session: Session = Depends(get_session)):
    return session.exec(
        select(Track).where(Track.chapter_id == chapter_id).order_by(Track.order)
    ).all()


@router.patch("/track/{track_id}", response_model=Track)
def update_track(track_id: int, body: TrackUpdate, session: Session = Depends(get_session)):
    track = session.get(Track, track_id)
    if track is None:
        raise HTTPException(404, "Track không tồn tại")
    for field, value in body.model_dump(exclude_none=True).items():
        setattr(track, field, value)
    session.add(track)
    session.commit()
    session.refresh(track)
    return track


@router.delete("/track/{track_id}")
def delete_track(track_id: int, session: Session = Depends(get_session)):
    track = session.get(Track, track_id)
    if track is None:
        raise HTTPException(404, "Track không tồn tại")
    clips = session.exec(select(Clip).where(Clip.track_id == track_id)).all()
    if clips:
        # Khong xoa ngam clip con lai - bat user xoa clip truoc de tranh mat du lieu
        # timeline (vi tri/trim da chinh tay) ma khong co canh bao ro rang.
        raise HTTPException(400, f"Track còn {len(clips)} clip. Xoá clip trước khi xoá track.")
    session.delete(track)
    session.commit()
    return {"track_id": track_id, "deleted": True}


@router.post("/track/{track_id}/clip", response_model=Clip)
def add_clip(track_id: int, body: ClipCreate, session: Session = Depends(get_session)):
    track = session.get(Track, track_id)
    if track is None:
        raise HTTPException(404, "Track không tồn tại")
    if not Path(body.source_path).exists():
        raise HTTPException(400, f"source_path không tồn tại trên đĩa: {body.source_path}")
    try:
        duration = effective_clip_duration(Path(body.source_path), body.trim_in, body.trim_out)
    except ValueError as e:
        raise HTTPException(400, str(e)) from e
    clip = Clip(
        track_id=track_id,
        scene_id=body.scene_id,
        source_path=body.source_path,
        start_sec=body.start_sec,
        duration_sec=duration,
        trim_in=body.trim_in,
        trim_out=body.trim_out,
        order=body.order,
    )
    session.add(clip)
    session.commit()
    session.refresh(clip)
    return clip


@router.get("/track/{track_id}/clips", response_model=list[Clip])
def list_clips(track_id: int, session: Session = Depends(get_session)):
    return session.exec(select(Clip).where(Clip.track_id == track_id).order_by(Clip.start_sec)).all()


@router.patch("/clip/{clip_id}/trim", response_model=Clip)
def update_clip_trim(clip_id: int, body: ClipTrimUpdate, session: Session = Depends(get_session)):
    """Cập nhật metadata trim (nhanh, KHÔNG re-render file) — dùng khi kéo tay trim handle
    trên UI timeline để xem preview vị trí/độ dài trước, chưa cần xuất file trimmed thật.
    Xem `POST /clip/{clip_id}/render-trimmed` để xuất file thật."""
    clip = session.get(Clip, clip_id)
    if clip is None:
        raise HTTPException(404, "Clip không tồn tại")
    try:
        duration = effective_clip_duration(Path(clip.source_path), body.trim_in, body.trim_out)
    except ValueError as e:
        raise HTTPException(400, str(e)) from e
    clip.trim_in = body.trim_in
    clip.trim_out = body.trim_out
    clip.duration_sec = duration
    session.add(clip)
    session.commit()
    session.refresh(clip)
    return clip


@router.patch("/clip/{clip_id}/position", response_model=Clip)
def update_clip_position(clip_id: int, body: ClipPositionUpdate, session: Session = Depends(get_session)):
    """Cập nhật vị trí clip trên track (kéo-thả bằng chuột ở frontend) - CHỈ đổi
    `start_sec`, không đụng `trim_in`/`trim_out`/`duration_sec`/keyframe. Trước bản này,
    route duy nhất sửa Clip sau khi tạo là `/clip/{id}/trim` (đổi trim, không đổi vị trí) -
    không có cách nào di chuyển 1 clip đã thêm mà không xoá + thêm lại (mất mọi keyframe đã
    gắn, vì `delete_clip` xoá cascade keyframe theo `clip_id`). Không validate chồng lấn với
    clip khác trên cùng track (giống mọi thao tác Clip khác trong router này - `add_clip`
    cũng không chặn overlap) - để user tự quyết định, khớp hành vi NLE thông thường cho phép
    clip chồng nhau có chủ đích trên track video."""
    clip = session.get(Clip, clip_id)
    if clip is None:
        raise HTTPException(404, "Clip không tồn tại")
    if body.start_sec < 0:
        raise HTTPException(400, "start_sec không được âm")
    clip.start_sec = body.start_sec
    session.add(clip)
    session.commit()
    session.refresh(clip)
    return clip


@router.post("/clip/{clip_id}/render-trimmed")
def render_trimmed_clip(clip_id: int, session: Session = Depends(get_session)):
    """Xuất file media THẬT đã cắt theo trim_in/trim_out hiện tại của Clip (dùng ffmpeg
    thật, xem services/timeline_editor.py) — dùng khi cần preview/export, không phải mỗi
    lần kéo trim handle (quá chậm để làm real-time)."""
    clip = session.get(Clip, clip_id)
    if clip is None:
        raise HTTPException(404, "Clip không tồn tại")
    track = session.get(Track, clip.track_id)
    out_dir = _track_work_dir(track)
    out_ext = Path(clip.source_path).suffix or ".mp4"
    out_path = out_dir / f"clip_{clip.id:04d}_trimmed{out_ext}"
    try:
        trim_media(Path(clip.source_path), clip.trim_in, clip.trim_out, out_path)
    except (ValueError, RuntimeError) as e:
        raise HTTPException(400, f"Trim thất bại: {e}") from e
    return {"clip_id": clip_id, "trimmed_path": str(out_path), "duration_sec": clip.duration_sec}


@router.delete("/clip/{clip_id}")
def delete_clip(clip_id: int, session: Session = Depends(get_session)):
    clip = session.get(Clip, clip_id)
    if clip is None:
        raise HTTPException(404, "Clip không tồn tại")
    keyframes = session.exec(select(Keyframe).where(Keyframe.clip_id == clip_id)).all()
    for kf in keyframes:
        session.delete(kf)
    session.delete(clip)
    session.commit()
    return {"clip_id": clip_id, "deleted": True}


@router.post("/clip/{clip_id}/keyframe", response_model=Keyframe)
def add_keyframe(clip_id: int, body: KeyframeCreate, session: Session = Depends(get_session)):
    clip = session.get(Clip, clip_id)
    if clip is None:
        raise HTTPException(404, "Clip không tồn tại")
    if body.property not in VALID_KEYFRAME_PROPS:
        raise HTTPException(400, f"property phải là 1 trong {sorted(VALID_KEYFRAME_PROPS)}")
    if body.time_sec < 0 or body.time_sec > clip.duration_sec:
        raise HTTPException(
            400, f"time_sec ({body.time_sec}) phải trong [0, {clip.duration_sec}] (độ dài clip)"
        )
    kf = Keyframe(clip_id=clip_id, property=body.property, time_sec=body.time_sec, value=body.value, easing=body.easing)
    session.add(kf)
    session.commit()
    session.refresh(kf)
    return kf


@router.get("/clip/{clip_id}/keyframes", response_model=list[Keyframe])
def list_keyframes(clip_id: int, session: Session = Depends(get_session)):
    return session.exec(
        select(Keyframe).where(Keyframe.clip_id == clip_id).order_by(Keyframe.time_sec)
    ).all()


@router.delete("/keyframe/{keyframe_id}")
def delete_keyframe(keyframe_id: int, session: Session = Depends(get_session)):
    kf = session.get(Keyframe, keyframe_id)
    if kf is None:
        raise HTTPException(404, "Keyframe không tồn tại")
    session.delete(kf)
    session.commit()
    return {"keyframe_id": keyframe_id, "deleted": True}


@router.post("/clip/{clip_id}/render-keyframe-preview")
def render_keyframe_preview(clip_id: int, fps: int = 10, session: Session = Depends(get_session)):
    """Render preview THẬT áp dụng Keyframe lên nguồn của Clip (opacity/scale/x/y nội suy
    theo thời gian, xem services/keyframe_compositor.py) rồi ghép thành 1 video preview
    bằng ffmpeg. Nhận CẢ ảnh tĩnh lẫn video làm nguồn - nếu là video, trích frame bắt đầu từ
    `clip.trim_in` (khớp phần đã cắt bỏ đầu clip trên timeline) và gắn lại audio gốc sau khi
    composite (bước trích+ghép frame làm mất audio)."""
    clip = session.get(Clip, clip_id)
    if clip is None:
        raise HTTPException(404, "Clip không tồn tại")
    track = session.get(Track, clip.track_id)

    keyframes = session.exec(
        select(Keyframe).where(Keyframe.clip_id == clip_id).order_by(Keyframe.time_sec)
    ).all()
    if not keyframes:
        raise HTTPException(400, "Clip chưa có keyframe nào - thêm keyframe trước khi render preview")

    keyframes_by_property: dict[str, list[KeyframePoint]] = {}
    for kf in keyframes:
        keyframes_by_property.setdefault(kf.property, []).append(
            KeyframePoint(time_sec=kf.time_sec, value=kf.value, easing=kf.easing)
        )

    source_path = Path(clip.source_path)
    source_is_video = is_video_source(source_path)
    work_dir = _track_work_dir(track) / f"clip_{clip.id}_keyframe_preview"
    try:
        frame_paths = render_keyframe_preview_frames(
            source_path, keyframes_by_property, clip.duration_sec, work_dir, fps=fps,
            source_start_sec=clip.trim_in,
        )
        composited_path = work_dir.parent / f"clip_{clip.id:04d}_keyframe_preview_video.mp4"
        frames_to_video(frame_paths, composited_path, fps=fps)
        if source_is_video:
            out_path = work_dir.parent / f"clip_{clip.id:04d}_keyframe_preview.mp4"
            mux_audio_from_source(composited_path, source_path, out_path)
        else:
            out_path = composited_path
    except (ValueError, RuntimeError) as e:
        raise HTTPException(400, f"Render keyframe preview thất bại: {e}") from e

    return {
        "clip_id": clip_id,
        "preview_path": str(out_path),
        "n_frames": len(frame_paths),
        "properties_animated": sorted(keyframes_by_property.keys()),
        "source_type": "video" if source_is_video else "image",
    }


@router.post("/chapter/{chapter_id}/mix-audio")
def mix_chapter_audio(chapter_id: int, session: Session = Depends(get_session)):
    """Trộn TẤT CẢ track audio chưa muted của 1 chapter thành 1 file audio cuối, dùng
    volume_db của từng Track + start_sec của từng Clip trên track đó (mục 14, Phase 5).
    MVP: mỗi track chỉ lấy clip ĐẦU TIÊN (theo start_sec) làm input mix — track có nhiều
    clip nối tiếp nhau cần concat trước (xem render_service.concat_clips), chưa tự động
    hoá ở endpoint này."""
    chapter = session.get(Chapter, chapter_id)
    if chapter is None:
        raise HTTPException(404, "Chapter không tồn tại")
    tracks = session.exec(
        select(Track).where(Track.chapter_id == chapter_id, Track.track_type == "audio")
    ).all()
    audio_tracks = [t for t in tracks if not t.muted]
    if not audio_tracks:
        raise HTTPException(400, "Chapter chưa có track audio nào (hoặc tất cả đang muted)")

    mixer_inputs = []
    for track in audio_tracks:
        clips = session.exec(
            select(Clip).where(Clip.track_id == track.id).order_by(Clip.start_sec)
        ).all()
        if not clips:
            continue
        first_clip = clips[0]
        mixer_inputs.append(
            MixerInput(path=Path(first_clip.source_path), start_sec=first_clip.start_sec, volume_db=track.volume_db)
        )
    if not mixer_inputs:
        raise HTTPException(400, "Các track audio chưa có clip nào để mix")

    out_path = _chapter_mix_dir(chapter_id) / "mixdown.wav"
    try:
        mix_audio_tracks(mixer_inputs, out_path)
    except (ValueError, RuntimeError) as e:
        raise HTTPException(400, f"Mix audio thất bại: {e}") from e
    return {"chapter_id": chapter_id, "mixdown_path": str(out_path), "tracks_mixed": len(mixer_inputs)}


@router.post("/track/{narration_track_id}/duck-under/{music_track_id}")
def duck_music_under_narration_track(
    narration_track_id: int, music_track_id: int, session: Session = Depends(get_session)
):
    """Hạ volume track nhạc nền khi có track narration đè lên (ducking, mục 14). MVP: chỉ
    lấy clip đầu tiên của mỗi track (giống mix-audio ở trên)."""
    narration_track = session.get(Track, narration_track_id)
    music_track = session.get(Track, music_track_id)
    if narration_track is None or music_track is None:
        raise HTTPException(404, "Track narration hoặc music không tồn tại")

    narration_clips = session.exec(select(Clip).where(Clip.track_id == narration_track_id)).all()
    music_clips = session.exec(select(Clip).where(Clip.track_id == music_track_id)).all()
    if not narration_clips or not music_clips:
        raise HTTPException(400, "Cả 2 track đều cần ít nhất 1 clip để duck")

    out_path = _chapter_mix_dir(narration_track.chapter_id) / "ducked.wav"
    try:
        duck_background_under_narration(
            Path(narration_clips[0].source_path), Path(music_clips[0].source_path), out_path
        )
    except RuntimeError as e:
        raise HTTPException(400, f"Duck audio thất bại: {e}") from e
    return {"narration_track_id": narration_track_id, "music_track_id": music_track_id, "ducked_path": str(out_path)}
