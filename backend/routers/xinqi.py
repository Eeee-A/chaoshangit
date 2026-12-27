"""
新溪街道特色点位路由 — 列表/详情/图片画廊。
"""
import os
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db
from models.xinqi import XinqiSpot
from schemas.xinqi import XinqiSpotOut, XinqiSpotListParams
from utils.response import success, paginated

router = APIRouter(prefix="/xinqi", tags=["新溪街道"])


@router.get("/spots")
async def list_spots(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    category: str | None = None,
    db: AsyncSession = Depends(get_db),
):
    q = select(XinqiSpot)
    count_q = select(func.count(XinqiSpot.id))

    if category:
        q = q.where(XinqiSpot.category == category)
        count_q = count_q.where(XinqiSpot.category == category)

    q = q.order_by(XinqiSpot.sort_order.asc(), XinqiSpot.id.asc())

    offset = (page - 1) * page_size
    q = q.offset(offset).limit(page_size)

    total = (await db.execute(count_q)).scalar()
    rows = (await db.execute(q)).scalars().all()

    items = [XinqiSpotOut.model_validate(r).model_dump() for r in rows]
    return paginated(items, total, page, page_size)


@router.get("/spots/{spot_id}")
async def get_spot(spot_id: int, db: AsyncSession = Depends(get_db)):
    spot = (await db.execute(
        select(XinqiSpot).where(XinqiSpot.id == spot_id)
    )).scalar()
    if not spot:
        raise HTTPException(status_code=404, detail="点位不存在")
    spot.view_count += 1
    await db.flush()
    return success(XinqiSpotOut.model_validate(spot).model_dump())


@router.get("/spots/{spot_id}/images")
async def get_spot_images(spot_id: int, db: AsyncSession = Depends(get_db)):
    """根据点位名称匹配 uploads/images/xinqi/ 下的所有图片"""
    spot = (await db.execute(
        select(XinqiSpot).where(XinqiSpot.id == spot_id)
    )).scalar()
    if not spot:
        raise HTTPException(status_code=404, detail="点位不存在")

    scan_dir = os.path.join(os.path.dirname(__file__), "..", "uploads", "images", "xinqi")

    images = []
    if os.path.isdir(scan_dir):
        for entry in sorted(os.listdir(scan_dir)):
            entry_path = os.path.join(scan_dir, entry)
            if not os.path.isdir(entry_path):
                continue
            if entry == spot.name:
                for fname in sorted(os.listdir(entry_path)):
                    ext = os.path.splitext(fname)[1].lower()
                    if ext in (".jpg", ".jpeg", ".png", ".webp"):
                        images.append(f"/uploads/images/xinqi/{spot.name}/{fname}")

    return success(images)
