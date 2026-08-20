from typing import Optional

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlmodel import Session, select
from app.db import get_session
from app.models import Source, Claim

router = APIRouter(prefix="/research", tags=["research"])


class SourceCreate(BaseModel):
    """LƯU Ý (bug tìm được lúc code review): trước đây endpoint nhận nguyên `Source`
    (SQLModel table) làm request body. `Source.project_id` không có default, nên FastAPI
    bắt buộc client phải gửi `project_id` trong JSON body - dù router SAU ĐÓ ghi đè nó
    bằng project_id lấy từ URL path. Vì frontend (Research.tsx) không gửi field này, mọi
    request add_source đều bị FastAPI trả lỗi 422 "field required" trước khi vào tới hàm
    xử lý. Sửa bằng cách tách schema input riêng, không có project_id/id."""

    title: str
    url: Optional[str] = None
    reliability_note: Optional[str] = None


class ClaimCreate(BaseModel):
    text: str
    source_ids_csv: str = ""
    confidence: float = 0.8
    controversial: bool = False


@router.post("/{project_id}/sources", response_model=Source)
def add_source(project_id: int, body: SourceCreate, session: Session = Depends(get_session)):
    source = Source(project_id=project_id, **body.model_dump())
    session.add(source)
    session.commit()
    session.refresh(source)
    return source


@router.get("/{project_id}/sources", response_model=list[Source])
def list_sources(project_id: int, session: Session = Depends(get_session)):
    return session.exec(select(Source).where(Source.project_id == project_id)).all()


@router.post("/{project_id}/claims", response_model=Claim)
def add_claim(project_id: int, body: ClaimCreate, session: Session = Depends(get_session)):
    claim = Claim(project_id=project_id, **body.model_dump())
    session.add(claim)
    session.commit()
    session.refresh(claim)
    return claim


@router.get("/{project_id}/claims", response_model=list[Claim])
def list_claims(project_id: int, session: Session = Depends(get_session)):
    return session.exec(select(Claim).where(Claim.project_id == project_id)).all()


@router.get("/{project_id}/coverage")
def claim_coverage(project_id: int, session: Session = Depends(get_session)):
    """Số claim theo mức controversial, dùng để cảnh báo trước khi viết script -
    tương ứng 'citation gate' đề cập ở mục 5 [SỬA] trong bản kế hoạch revised."""
    claims = session.exec(select(Claim).where(Claim.project_id == project_id)).all()
    return {
        "total_claims": len(claims),
        "controversial_claims": sum(1 for c in claims if c.controversial),
        "ready_for_script": len(claims) > 0,
    }
