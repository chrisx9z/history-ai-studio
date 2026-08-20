from fastapi import APIRouter
from app.services.subtitle import SubtitleCue, cues_to_srt

router = APIRouter(prefix="/subtitle", tags=["subtitle"])


@router.post("/preview-srt")
def preview_srt(cues: list[dict]):
    parsed = [SubtitleCue(**c) for c in cues]
    return {"srt": cues_to_srt(parsed)}
