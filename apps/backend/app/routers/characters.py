import json
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlmodel import Session, select
from app.db import get_session
from app.models import Character, CharacterAsset
from app.services.character_consistency import build_character_prompt, image_similarity, is_consistent

router = APIRouter(prefix="/characters", tags=["characters"])


class CharacterCreate(BaseModel):
    """LƯU Ý: project_id không nằm trong schema này (xem ghi chú bug tương tự trong
    research.py) - project_id luôn lấy từ URL path, không phải body.

    wardrobe_sets/color_palette nhận dạng list[str] cho tiện dùng ở client - router sẽ
    JSON-encode thành wardrobe_sets_json/color_palette_json khi lưu (Character model)."""

    name: str
    era: Optional[str] = None
    visual_style: str = "flat historical cartoon"
    face_shape: Optional[str] = None
    face_eyes: Optional[str] = None
    face_hair: Optional[str] = None
    wardrobe_sets: list[str] = []
    color_palette: list[str] = []
    approved_seed: Optional[int] = None
    reference_image_path: Optional[str] = None
    notes: Optional[str] = None


class CharacterAssetCreate(BaseModel):
    asset_type: str  # master | expression | pose | wardrobe
    label: str
    image_path: str
    is_master: bool = False


class CompilePromptRequest(BaseModel):
    """LƯU Ý: đã tự bắt lỗi trước khi ship - suýt lặp lại đúng bug query-vs-body đã sửa
    ở scenes.py (tham số str thường sẽ bị FastAPI coi là query param). scene_description
    có thể dài (mô tả cảnh chi tiết), nên bắt buộc qua JSON body."""

    scene_description: str
    camera: str = "medium shot"


@router.post("/{project_id}", response_model=Character)
def add_character(project_id: int, body: CharacterCreate, session: Session = Depends(get_session)):
    data = body.model_dump(exclude={"wardrobe_sets", "color_palette"})
    character = Character(
        project_id=project_id,
        wardrobe_sets_json=json.dumps(body.wardrobe_sets),
        color_palette_json=json.dumps(body.color_palette),
        **data,
    )
    session.add(character)
    session.commit()
    session.refresh(character)
    return character


@router.get("/{project_id}", response_model=list[Character])
def list_characters(project_id: int, session: Session = Depends(get_session)):
    return session.exec(select(Character).where(Character.project_id == project_id)).all()


@router.post("/{project_id}/{character_id}/prompt")
def compile_prompt(
    project_id: int,
    character_id: int,
    body: CompilePromptRequest,
    session: Session = Depends(get_session),
):
    character = session.get(Character, character_id)
    if character is None or character.project_id != project_id:
        raise HTTPException(404, f"Character {character_id} không tồn tại trong project {project_id}")
    return {"prompt": build_character_prompt(character, body.scene_description, camera=body.camera)}


@router.post("/{project_id}/{character_id}/assets", response_model=CharacterAsset)
def add_character_asset(
    project_id: int,
    character_id: int,
    body: CharacterAssetCreate,
    session: Session = Depends(get_session),
):
    character = session.get(Character, character_id)
    if character is None or character.project_id != project_id:
        raise HTTPException(404, f"Character {character_id} không tồn tại trong project {project_id}")

    asset = CharacterAsset(character_id=character_id, **body.model_dump())

    if not asset.is_master:
        master = session.exec(
            select(CharacterAsset).where(
                CharacterAsset.character_id == character_id, CharacterAsset.is_master == True  # noqa: E712
            )
        ).all()
        if master:
            try:
                asset.similarity_score = image_similarity(Path(master[0].image_path), Path(asset.image_path))
            except (FileNotFoundError, OSError):
                # Anh chua ton tai that tren disk (vd moi dang test workflow, chua sinh
                # anh) - khong nen chan viec dang ky asset, chi de score = None va client
                # tu biet la "chua tinh duoc" thay vi 1 con so sai.
                asset.similarity_score = None

    session.add(asset)
    session.commit()
    session.refresh(asset)
    return asset


@router.get("/{project_id}/{character_id}/assets", response_model=list[CharacterAsset])
def list_character_assets(project_id: int, character_id: int, session: Session = Depends(get_session)):
    return session.exec(select(CharacterAsset).where(CharacterAsset.character_id == character_id)).all()


@router.get("/{project_id}/{character_id}/consistency")
def character_consistency(
    project_id: int,
    character_id: int,
    threshold: float = 0.75,
    session: Session = Depends(get_session),
):
    """Tổng hợp similarity score của mọi asset không phải master so với master - mục 8
    bước Similarity Scoring. Xem giới hạn thuật toán trong character_consistency.py."""
    character = session.get(Character, character_id)
    if character is None or character.project_id != project_id:
        raise HTTPException(404, f"Character {character_id} không tồn tại trong project {project_id}")

    assets = session.exec(select(CharacterAsset).where(CharacterAsset.character_id == character_id)).all()
    scored = [a for a in assets if not a.is_master and a.similarity_score is not None]
    needs_review = [a.id for a in scored if not is_consistent(a.similarity_score, threshold)]

    return {
        "character_id": character_id,
        "total_assets": len(assets),
        "scored_assets": len(scored),
        "average_similarity": round(sum(a.similarity_score for a in scored) / len(scored), 4) if scored else None,
        "needs_review_asset_ids": needs_review,
        "threshold": threshold,
    }
