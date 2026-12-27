"""
用户模块路由 — 个人中心/收藏/偏好。
"""
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select, func, and_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db
from models.user import User
from models.favorite import UserFavorite
from models.click_log import UserClickLog
from models.food import Food
from models.heritage import Heritage, FolkEvent
from schemas.user import (
    UserOut, UserProfileUpdate, ChangePasswordRequest,
    FavoriteOut, FavoriteCreate, ClickCreate,
)
from utils.security import hash_password, verify_password
from utils.response import success, paginated
from utils.dependencies import get_current_user

router = APIRouter(prefix="/user", tags=["用户"])


# ===== 个人资料 =====
@router.get("/profile")
async def get_profile(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """获取当前登录用户的个人信息。"""
    return success(UserOut.model_validate(current_user).model_dump())


@router.put("/profile")
async def update_profile(
    req: UserProfileUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """更新个人信息。"""
    update_data = req.model_dump(exclude_unset=True)
    for key, val in update_data.items():
        setattr(current_user, key, val)
    await db.flush()
    return success(UserOut.model_validate(current_user).model_dump(), "更新成功")


@router.put("/password")
async def change_password(
    req: ChangePasswordRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """修改密码。"""
    if not verify_password(req.old_password, current_user.password_hash):
        raise HTTPException(status_code=400, detail="原密码错误")
    current_user.password_hash = hash_password(req.new_password)
    await db.flush()
    return success(message="密码修改成功")


# ===== 收藏 =====
@router.get("/favorites")
async def list_favorites(
    current_user: User = Depends(get_current_user),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    item_type: str | None = None,
    db: AsyncSession = Depends(get_db),
):
    """获取当前用户的收藏列表。"""
    user_id = current_user.id
    q = select(UserFavorite).where(UserFavorite.user_id == user_id)
    count_q = select(func.count(UserFavorite.id)).where(UserFavorite.user_id == user_id)

    if item_type:
        q = q.where(UserFavorite.item_type == item_type)
        count_q = count_q.where(UserFavorite.item_type == item_type)

    q = q.order_by(UserFavorite.created_at.desc())
    offset = (page - 1) * page_size
    q = q.offset(offset).limit(page_size)

    total = (await db.execute(count_q)).scalar()
    rows = (await db.execute(q)).scalars().all()

    # 批量查询关联数据
    items = []
    food_ids = [r.item_id for r in rows if r.item_type == "food"]
    heritage_ids = [r.item_id for r in rows if r.item_type == "heritage"]
    event_ids = [r.item_id for r in rows if r.item_type == "event"]

    food_map = {}
    if food_ids:
        foods = (await db.execute(select(Food).where(Food.id.in_(food_ids)))).scalars().all()
        food_map = {f.id: {"name": f.name, "image_url": f.image_url, "type": f.type} for f in foods}

    heritage_map = {}
    if heritage_ids:
        heritages = (await db.execute(select(Heritage).where(Heritage.id.in_(heritage_ids)))).scalars().all()
        heritage_map = {h.id: {"name": h.name, "image_url": h.image_url, "type": h.type} for h in heritages}

    event_map = {}
    if event_ids:
        events = (await db.execute(select(FolkEvent).where(FolkEvent.id.in_(event_ids)))).scalars().all()
        event_map = {e.id: {"name": e.name, "image_url": e.image_url, "event_date": str(e.event_date)} for e in events}

    for r in rows:
        fav = FavoriteOut.model_validate(r).model_dump()
        if r.item_type == "food":
            fav["detail"] = food_map.get(r.item_id)
        elif r.item_type == "heritage":
            fav["detail"] = heritage_map.get(r.item_id)
        elif r.item_type == "event":
            fav["detail"] = event_map.get(r.item_id)
        items.append(fav)

    return paginated(items, total, page, page_size)


@router.post("/favorites")
async def add_favorite(
    req: FavoriteCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """添加收藏。"""
    user_id = current_user.id
    existing = (await db.execute(
        select(UserFavorite).where(
            and_(
                UserFavorite.user_id == user_id,
                UserFavorite.item_type == req.item_type,
                UserFavorite.item_id == req.item_id,
            )
        )
    )).scalar()
    if existing:
        raise HTTPException(status_code=400, detail="已收藏")

    fav = UserFavorite(user_id=user_id, item_type=req.item_type, item_id=req.item_id)
    db.add(fav)
    await db.flush()
    await db.refresh(fav)  # 加载 server_default 生成的 created_at，避免 MissingGreenlet
    return success(FavoriteOut.model_validate(fav).model_dump(), "收藏成功")


@router.get("/favorites/check")
async def check_favorite(
    item_type: str = Query(..., description="类型: food/heritage/event"),
    item_id: int = Query(..., description="项目ID"),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """检查当前用户是否已收藏某个项目，返回收藏状态和收藏记录ID。"""
    fav = (await db.execute(
        select(UserFavorite).where(
            and_(
                UserFavorite.user_id == current_user.id,
                UserFavorite.item_type == item_type,
                UserFavorite.item_id == item_id,
            )
        )
    )).scalar()
    return success({
        "is_favorited": fav is not None,
        "favorite_id": fav.id if fav else None,
    })


@router.delete("/favorites/{favorite_id}")
async def remove_favorite(
    favorite_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """取消收藏。"""
    fav = (await db.execute(
        select(UserFavorite).where(
            and_(UserFavorite.id == favorite_id, UserFavorite.user_id == current_user.id)
        )
    )).scalar()
    if not fav:
        raise HTTPException(status_code=404, detail="收藏不存在")
    await db.delete(fav)
    await db.flush()
    return success(message="已取消收藏")


# ===== 点击追踪 =====
@router.post("/clicks")
async def record_click(
    req: ClickCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """记录用户对社区帖子/民俗活动的点击（upsert）。"""
    from sqlalchemy import update as sql_update

    user_id = current_user.id

    # 使用原子 UPDATE 避免竞态条件：先尝试更新已存在的记录
    result = await db.execute(
        sql_update(UserClickLog)
        .where(
            and_(
                UserClickLog.user_id == user_id,
                UserClickLog.item_type == req.item_type,
                UserClickLog.item_id == req.item_id,
            )
        )
        .values(click_count=UserClickLog.click_count + 1)
    )

    if result.rowcount > 0:
        # 更新成功，查询最新值返回
        updated = (await db.execute(
            select(UserClickLog.click_count).where(
                and_(
                    UserClickLog.user_id == user_id,
                    UserClickLog.item_type == req.item_type,
                    UserClickLog.item_id == req.item_id,
                )
            )
        )).scalar()
        await db.flush()
        return success({"click_count": updated or 1})

    # 不存在则插入新记录（处理并发：如果唯一键冲突则重试 UPDATE）
    try:
        log = UserClickLog(
            user_id=user_id,
            item_type=req.item_type,
            item_id=req.item_id,
            click_count=1,
        )
        db.add(log)
        await db.flush()
        return success({"click_count": 1})
    except IntegrityError:
        await db.rollback()
        # 并发下另一请求已插入，重试原子 UPDATE
        await db.execute(
            sql_update(UserClickLog)
            .where(
                and_(
                    UserClickLog.user_id == user_id,
                    UserClickLog.item_type == req.item_type,
                    UserClickLog.item_id == req.item_id,
                )
            )
            .values(click_count=UserClickLog.click_count + 1)
        )
        updated = (await db.execute(
            select(UserClickLog.click_count).where(
                and_(
                    UserClickLog.user_id == user_id,
                    UserClickLog.item_type == req.item_type,
                    UserClickLog.item_id == req.item_id,
                )
            )
        )).scalar()
        await db.flush()
        return success({"click_count": updated or 1})


# ===== 行程兴趣聚合 =====
import logging
_logger = logging.getLogger(__name__)

@router.get("/interests/for-trip")
async def get_trip_interests(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """获取当前用户的兴趣数据（收藏+点击Top），供行程规划使用。"""
    from models.community import CommunityPost

    user_id = current_user.id

    # 1. 收藏的美食（带坐标）
    fav_foods: list[dict] = []
    try:
        food_rows = (await db.execute(
            select(UserFavorite, Food).join(Food, UserFavorite.item_id == Food.id).where(
                UserFavorite.user_id == user_id,
                UserFavorite.item_type == "food",
                Food.latitude.isnot(None),
                Food.longitude.isnot(None),
            )
        )).all()
        for fav, food in food_rows:
            fav_foods.append({
                "id": food.id,
                "name": food.name,
                "lat": float(food.latitude) if food.latitude else None,
                "lng": float(food.longitude) if food.longitude else None,
                "address": food.address or "",
                "image_url": food.image_url or "",
                "type": food.type,
            })
    except Exception as e:
        _logger.warning("获取收藏美食失败: %s", e)

    # 2. 收藏的非遗（带坐标）
    fav_heritages: list[dict] = []
    try:
        heritage_rows = (await db.execute(
            select(UserFavorite, Heritage).join(Heritage, UserFavorite.item_id == Heritage.id).where(
                UserFavorite.user_id == user_id,
                UserFavorite.item_type == "heritage",
                Heritage.latitude.isnot(None),
                Heritage.longitude.isnot(None),
            )
        )).all()
        for fav, h in heritage_rows:
            fav_heritages.append({
                "id": h.id,
                "name": h.name,
                "lat": float(h.latitude) if h.latitude else None,
                "lng": float(h.longitude) if h.longitude else None,
                "address": h.address or "",
                "image_url": h.image_url or "",
                "type": h.type,
                "category": h.category,
            })
    except Exception as e:
        _logger.warning("获取收藏非遗失败: %s", e)

    # 3. 社区帖子 Top 2（按点击次数）
    top_communities: list[dict] = []
    try:
        comm_rows = (await db.execute(
            select(UserClickLog, CommunityPost)
            .join(CommunityPost, UserClickLog.item_id == CommunityPost.id)
            .where(
                UserClickLog.user_id == user_id,
                UserClickLog.item_type == "community",
            )
            .order_by(UserClickLog.click_count.desc())
            .limit(2)
        )).all()
        for click, post in comm_rows:
            top_communities.append({
                "id": post.id,
                "title": post.title,
                "tags": post.tags,
                "post_type": post.post_type,
                "click_count": click.click_count,
            })
    except Exception as e:
        _logger.warning("获取社区点击Top失败: %s", e)

    # 4. 民俗活动 Top 2（按点击次数，带坐标）
    top_events: list[dict] = []
    try:
        event_rows = (await db.execute(
            select(UserClickLog, FolkEvent)
            .join(FolkEvent, UserClickLog.item_id == FolkEvent.id)
            .where(
                UserClickLog.user_id == user_id,
                UserClickLog.item_type == "folk_event",
            )
            .order_by(UserClickLog.click_count.desc())
            .limit(2)
        )).all()
        for click, event in event_rows:
            top_events.append({
                "id": event.id,
                "name": event.name,
                "lat": float(event.latitude) if event.latitude else None,
                "lng": float(event.longitude) if event.longitude else None,
                "address": event.address or "",
                "event_type": event.event_type,
                "click_count": click.click_count,
            })
    except Exception as e:
        _logger.warning("获取民俗点击Top失败: %s", e)

    return success({
        "favorited_foods": fav_foods,
        "favorited_heritages": fav_heritages,
        "top_communities": top_communities,
        "top_folk_events": top_events,
    })
