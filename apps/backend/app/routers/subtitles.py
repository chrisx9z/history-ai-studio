"""Subtitle Editor router - mục 13, Phase 5. CRUD + split/merge/shift trên
`SubtitleCueRow` (bản CÓ THỂ SỬA TAY, khác dataclass tạm trong services/subtitle.py).
Toàn bộ logic tính toán nằm ở `services/subtitle_editor.py` (thuần, đã test riêng) -
router chỉ đọc/ghi DB và validate."""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlmodel import Session, select

from app.db import get_session
from app.models import Scene, SubtitleCueRow
from app.services.subtitle import SubtitleCue as AutoCue
from app.services.subtitle import cues_to_srt, split_narration_into_cues
from app.services.subtitle_editor import (
    EditableCue,
    merge_cues,
    renumber,
    shift_cue_timing,
    split_cue,
    validate_no_overlap,
)

router = APIRouter(prefix="/subtitles", tags=["subtitles"])


def _row_to_editable(row: SubtitleCueRow) -> EditableCue:
    return EditableCue(order=row.order, start_sec=row.start_sec, end_sec=row.end_sec, text=row.text)


def _load_scene_cues(scene_id: int, session: Session) -> list[SubtitleCueRow]:
    return session.exec(
        select(SubtitleCueRow).where(SubtitleCueRow.scene_id == scene_id).order_by(SubtitleCueRow.order)
    ).all()


def _persist_renumbered(scene_id: int, editable_cues: list[EditableCue], session: Session) -> list[SubtitleCueRow]:
    """Xoá toàn bộ cue cũ của scene và ghi lại theo danh sách EditableCue đã renumber -
    đơn giản hơn nhiều so với diff từng row, chấp nhận đổi id (frontend luôn fetch lại
    list sau mỗi thao tác thay vì giữ id cũ qua nhiều request)."""
    old_rows = _load_scene_cues(scene_id, session)
    for row in old_rows:
        session.delete(row)
    new_rows = []
    for c in renumber(editable_cues):
        row = SubtitleCueRow(scene_id=scene_id, order=c.order, start_sec=c.start_sec, end_sec=c.end_sec, text=c.text)
        session.add(row)
        new_rows.append(row)
    session.commit()
    for row in new_rows:
        session.refresh(row)
    return new_rows


class ShiftRequest(BaseModel):
    delta_sec: float


class SplitRequest(BaseModel):
    split_at_char: int


class CueUpdate(BaseModel):
    start_sec: float | None = None
    end_sec: float | None = None
    text: str | None = None


@router.post("/scene/{scene_id}/seed", response_model=list[SubtitleCueRow])
def seed_cues_from_narration(scene_id: int, session: Session = Depends(get_session)):
    """Sinh cue ban đầu từ `scene.narration_text` (dùng lại `split_narration_into_cues`
    đã có + test từ Phase 1) rồi lưu thành `SubtitleCueRow` để user chỉnh tay tiếp. Gọi
    lại hàm này sẽ XOÁ mọi chỉnh sửa tay trước đó của scene — chỉ dùng để khởi tạo/reset,
    không phải để "refresh" giữ chỉnh sửa cũ."""
    scene = session.get(Scene, scene_id)
    if scene is None:
        raise HTTPException(404, "Scene không tồn tại")
    auto_cues: list[AutoCue] = split_narration_into_cues(scene.narration_text or "", 0.0, scene.duration_sec)
    editable = [EditableCue(order=i, start_sec=c.start, end_sec=c.end, text=c.text) for i, c in enumerate(auto_cues)]
    return _persist_renumbered(scene_id, editable, session)


@router.get("/scene/{scene_id}", response_model=list[SubtitleCueRow])
def list_cues(scene_id: int, session: Session = Depends(get_session)):
    return _load_scene_cues(scene_id, session)


@router.get("/scene/{scene_id}/export-srt")
def export_srt(scene_id: int, session: Session = Depends(get_session)):
    rows = _load_scene_cues(scene_id, session)
    if not rows:
        raise HTTPException(400, "Scene chưa có cue nào - gọi /seed trước")
    auto_cues = [AutoCue(start=r.start_sec, end=r.end_sec, text=r.text) for r in rows]
    return {"scene_id": scene_id, "srt": cues_to_srt(auto_cues)}


@router.patch("/cue/{cue_id}", response_model=SubtitleCueRow)
def update_cue(cue_id: int, body: CueUpdate, session: Session = Depends(get_session)):
    """Sửa trực tiếp text/timing của 1 cue — validate không chồng lấn với cue liền kề
    TRƯỚC khi lưu, không lưu rồi mới báo lỗi (tránh để DB ở trạng thái không hợp lệ)."""
    row = session.get(SubtitleCueRow, cue_id)
    if row is None:
        raise HTTPException(404, "Cue không tồn tại")
    siblings = [r for r in _load_scene_cues(row.scene_id, session) if r.id != cue_id]

    new_start = body.start_sec if body.start_sec is not None else row.start_sec
    new_end = body.end_sec if body.end_sec is not None else row.end_sec
    new_text = body.text if body.text is not None else row.text

    check_set = [_row_to_editable(r) for r in siblings] + [
        EditableCue(order=row.order, start_sec=new_start, end_sec=new_end, text=new_text)
    ]
    errors = validate_no_overlap(check_set)
    if errors:
        raise HTTPException(400, "; ".join(errors))

    row.start_sec = new_start
    row.end_sec = new_end
    row.text = new_text
    session.add(row)
    session.commit()
    session.refresh(row)
    return row


@router.post("/cue/{cue_id}/split", response_model=list[SubtitleCueRow])
def split_cue_endpoint(cue_id: int, body: SplitRequest, session: Session = Depends(get_session)):
    row = session.get(SubtitleCueRow, cue_id)
    if row is None:
        raise HTTPException(404, "Cue không tồn tại")
    try:
        a, b = split_cue(_row_to_editable(row), body.split_at_char)
    except ValueError as e:
        raise HTTPException(400, str(e)) from e

    others = [_row_to_editable(r) for r in _load_scene_cues(row.scene_id, session) if r.id != cue_id]
    return _persist_renumbered(row.scene_id, others + [a, b], session)


@router.post("/cue/{cue_id_a}/merge/{cue_id_b}", response_model=list[SubtitleCueRow])
def merge_cues_endpoint(cue_id_a: int, cue_id_b: int, session: Session = Depends(get_session)):
    row_a = session.get(SubtitleCueRow, cue_id_a)
    row_b = session.get(SubtitleCueRow, cue_id_b)
    if row_a is None or row_b is None:
        raise HTTPException(404, "1 trong 2 cue không tồn tại")
    if row_a.scene_id != row_b.scene_id:
        raise HTTPException(400, "2 cue phải thuộc cùng 1 scene")

    merged = merge_cues(_row_to_editable(row_a), _row_to_editable(row_b))
    others = [
        _row_to_editable(r)
        for r in _load_scene_cues(row_a.scene_id, session)
        if r.id not in (cue_id_a, cue_id_b)
    ]
    return _persist_renumbered(row_a.scene_id, others + [merged], session)


@router.post("/cue/{cue_id}/shift", response_model=SubtitleCueRow)
def shift_cue_endpoint(cue_id: int, body: ShiftRequest, session: Session = Depends(get_session)):
    row = session.get(SubtitleCueRow, cue_id)
    if row is None:
        raise HTTPException(404, "Cue không tồn tại")
    try:
        shifted = shift_cue_timing(_row_to_editable(row), body.delta_sec)
    except ValueError as e:
        raise HTTPException(400, str(e)) from e

    siblings = [_row_to_editable(r) for r in _load_scene_cues(row.scene_id, session) if r.id != cue_id]
    errors = validate_no_overlap(siblings + [shifted])
    if errors:
        raise HTTPException(400, "; ".join(errors))

    row.start_sec = shifted.start_sec
    row.end_sec = shifted.end_sec
    session.add(row)
    session.commit()
    session.refresh(row)
    return row


@router.delete("/cue/{cue_id}")
def delete_cue(cue_id: int, session: Session = Depends(get_session)):
    row = session.get(SubtitleCueRow, cue_id)
    if row is None:
        raise HTTPException(404, "Cue không tồn tại")
    session.delete(row)
    session.commit()
    return {"cue_id": cue_id, "deleted": True}
