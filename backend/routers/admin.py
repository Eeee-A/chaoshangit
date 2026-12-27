"""
管理后台路由 — 基于 AdminResource 工厂 + 独立端点。
"""
import os
from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select, func, text, or_
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db
from utils.dependencies import require_admin
from utils.response import success, paginated, error
from utils.security import mask_phone, mask_email

from models.user import User
from models.food import Food, FoodCategory
from models.heritage import Heritage
from models.community import CommunityPost, PostComment
from models.dashboard import WeatherRecord
from models.chat import ChatMessage
from models.favorite import UserFavorite
from models.trip import TripPlan
from models.heritage import FolkEvent

from schemas.admin import (
    FoodAdminCreate, FoodAdminUpdate, FoodAdminOut, FoodAdminListItem,
    HeritageAdminCreate, HeritageAdminUpdate, HeritageAdminOut, HeritageAdminListItem,
    EventAdminCreate, EventAdminUpdate, EventAdminOut, EventAdminListItem,
    UserAdminUpdate, SettingsAdminUpdate,
)

from utils.admin_resource import AdminResource

router = APIRouter(prefix="/admin", tags=["管理后台"])

# ─────────────────────────────────────────────────────────
# AdminResource 工厂 — 自动生成标准 CRUD
# ─────────────────────────────────────────────────────────

food_admin = AdminResource(
    model=Food,
    schemas={
        "create": FoodAdminCreate,
        "update": FoodAdminUpdate,
        "out": FoodAdminOut,
        "list_item": FoodAdminListItem,
    },
    config={
        "prefix": "/foods",
        "search_fields": ["name", "description"],
        "filter_fields": ["category_id", "type", "is_recommended"],
    },
)

heritage_admin = AdminResource(
    model=Heritage,
    schemas={
        "create": HeritageAdminCreate,
        "update": HeritageAdminUpdate,
        "out": HeritageAdminOut,
        "list_item": HeritageAdminListItem,
    },
    config={
        "prefix": "/heritages",
        "search_fields": ["name", "description"],
        "filter_fields": ["category", "type", "region"],
    },
)

event_admin = AdminResource(
    model=FolkEvent,
    schemas={
        "create": EventAdminCreate,
        "update": EventAdminUpdate,
        "out": EventAdminOut,
        "list_item": EventAdminListItem,
    },
    config={
        "prefix": "/events",
        "search_fields": ["name", "description"],
        "filter_fields": ["event_type", "region"],
    },
)

# 注册工厂生成的 router
router.include_router(food_admin.get_router())
router.include_router(heritage_admin.get_router())
router.include_router(event_admin.get_router())


# ─────────────────────────────────────────────────────────
# 仪表盘
# ─────────────────────────────────────────────────────────

@router.get("/stats")
async def get_stats(
    db: AsyncSession = Depends(get_db),
    current_user=Depends(require_admin),
):
    """仪表盘统计数据。"""
    total_users = (await db.execute(select(func.count(User.id)))).scalar()
    total_foods = (await db.execute(select(func.count(Food.id)))).scalar()
    total_heritages = (await db.execute(select(func.count(Heritage.id)))).scalar()
    total_posts = (await db.execute(select(func.count(CommunityPost.id)))).scalar()
    total_events = (await db.execute(select(func.count(FolkEvent.id)))).scalar()

    # ai_calls_today — 从 chat_messages 按当天统计
    from datetime import datetime
    today = datetime.now().strftime("%Y-%m-%d")
    ai_calls_today = (await db.execute(
        select(func.count(ChatMessage.id)).where(
            func.date(ChatMessage.created_at) == today
        )
    )).scalar()

    # 近7天新增用户趋势
    new_users_7d = (await db.execute(
        text("SELECT DATE(created_at) as d, COUNT(*) as c FROM users WHERE created_at >= DATE_SUB(CURDATE(), INTERVAL 7 DAY) GROUP BY d ORDER BY d")
    )).fetchall()
    active_posts_7d = (await db.execute(
        text("SELECT DATE(created_at) as d, COUNT(*) as c FROM community_posts WHERE created_at >= DATE_SUB(CURDATE(), INTERVAL 7 DAY) GROUP BY d ORDER BY d")
    )).fetchall()

    return success(data={
        "total_users": total_users,
        "total_foods": total_foods,
        "total_heritages": total_heritages,
        "total_posts": total_posts,
        "total_events": total_events,
        "ai_calls_today": ai_calls_today or 0,
        "new_users_7d": [{"date": str(r[0]), "count": r[1]} for r in new_users_7d],
        "active_posts_7d": [{"date": str(r[0]), "count": r[1]} for r in active_posts_7d],
    })


@router.get("/recent-activity")
async def get_recent_activity(
    db: AsyncSession = Depends(get_db),
    current_user=Depends(require_admin),
):
    """最近动态。"""
    posts = (await db.execute(
        select(CommunityPost).order_by(CommunityPost.created_at.desc()).limit(10)
    )).scalars().all()
    msgs = (await db.execute(
        select(ChatMessage).order_by(ChatMessage.created_at.desc()).limit(10)
    )).scalars().all()

    return success(data={
        "posts": [{"id": p.id, "title": p.title, "post_type": p.post_type, "created_at": str(p.created_at)} for p in posts],
        "chat_messages": [{"id": m.id, "content": m.content[:50] if m.content else "", "role": m.role, "created_at": str(m.created_at)} for m in msgs],
    })


# ─────────────────────────────────────────────────────────
# 用户管理
# ─────────────────────────────────────────────────────────

@router.get("/users")
async def list_users(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    keyword: str = Query(""),
    role: str = Query(""),
    persona_type: str = Query(""),
    is_disabled: bool | None = Query(None),
    db: AsyncSession = Depends(get_db),
    current_user=Depends(require_admin),
):
    q = select(User)
    if keyword:
        q = q.where(User.email.contains(keyword) | User.nickname.contains(keyword))
    if role:
        q = q.where(User.role == role)
    if persona_type:
        q = q.where(User.persona_type == persona_type)
    if is_disabled is not None:
        q = q.where(User.is_disabled == is_disabled)

    total_q = select(func.count()).select_from(q.subquery())
    total = (await db.execute(total_q)).scalar()

    rows = (await db.execute(
        q.order_by(User.created_at.desc()).offset((page - 1) * page_size).limit(page_size)
    )).scalars().all()

    return paginated(
        items=[
            {
                "id": u.id, "email": mask_email(u.email), "phone": u.phone,
                "nickname": u.nickname,
                "persona_type": u.persona_type, "role": u.role,
                "is_disabled": u.is_disabled, "created_at": str(u.created_at),
            }
            for u in rows
        ],
        total=total, page=page, page_size=page_size,
    )


@router.get("/users/{user_id}")
async def get_user_detail(
    user_id: int,
    db: AsyncSession = Depends(get_db),
    current_user=Depends(require_admin),
):
    """用户详情（含收藏数+行程数+动态数）。"""
    user = await db.get(User, user_id)
    if not user:
        raise HTTPException(404, detail="用户不存在")

    fav_count = (await db.execute(
        select(func.count()).select_from(UserFavorite).where(UserFavorite.user_id == user_id)
    )).scalar()
    trip_count = (await db.execute(
        select(func.count()).select_from(TripPlan).where(TripPlan.user_id == user_id)
    )).scalar()
    post_count = (await db.execute(
        select(func.count()).select_from(CommunityPost).where(CommunityPost.user_id == user_id)
    )).scalar()

    return success(data={
        "id": user.id, "email": mask_email(user.email), "phone": user.phone,
        "nickname": user.nickname,
        "avatar_url": user.avatar_url, "persona_type": user.persona_type,
        "interests": user.interests, "role": user.role,
        "is_disabled": user.is_disabled, "created_at": str(user.created_at),
        "favorites_count": fav_count, "trips_count": trip_count, "posts_count": post_count,
    })


@router.put("/users/{user_id}")
async def update_user(
    user_id: int,
    body: UserAdminUpdate,
    db: AsyncSession = Depends(get_db),
    current_user=Depends(require_admin),
):
    """编辑用户（管理员可修改角色/禁用状态/用户类型）。"""
    user = await db.get(User, user_id)
    if not user:
        raise HTTPException(404, detail="用户不存在")

    update_data = body.model_dump(exclude_unset=True)

    # 禁止禁用管理员账号
    if update_data.get("is_disabled") and user.role == "admin":
        raise HTTPException(403, detail="不能禁用管理员账号")

    # Admin 唯一性检查
    if update_data.get("role") == "admin":
        existing_admin = (await db.execute(
            select(User).where(User.role == "admin", User.id != user_id)
        )).scalars().first()
        if existing_admin:
            raise HTTPException(409, detail="已存在管理员账号，系统仅允许一个管理员")

    for key, value in update_data.items():
        setattr(user, key, value)

    await db.flush()
    await db.refresh(user)
    return success(data={"id": user.id, "is_disabled": user.is_disabled, "role": user.role}, message="已更新")


@router.delete("/users/{user_id}")
async def delete_user(
    user_id: int,
    db: AsyncSession = Depends(get_db),
    current_user=Depends(require_admin),
):
    """删除用户及关联数据。"""
    user = await db.get(User, user_id)
    if not user:
        raise HTTPException(404, detail="用户不存在")

    # 禁止删除唯一 admin
    if user.role == "admin":
        raise HTTPException(403, detail="不能删除唯一的管理员账号")

    # 级联清理：收藏、行程、帖子、评论、点赞、聊天消息
    from models.community import PostLike
    from models.favorite import UserFavorite
    from models.trip import TripPlan

    for rel_model, fk in [
        (UserFavorite, "user_id"),
        (TripPlan, "user_id"),
        (CommunityPost, "user_id"),
        (PostComment, "user_id"),
        (PostLike, "user_id"),
        (ChatMessage, "user_id"),
    ]:
        rels = (await db.execute(
            select(rel_model).where(getattr(rel_model, fk) == user_id)
        )).scalars().all()
        for r in rels:
            await db.delete(r)

    await db.delete(user)
    await db.flush()
    return success(message="用户及关联数据已删除")


# ─────────────────────────────────────────────────────────
# 社区审核（保持不变 — 结构特殊不走工厂）
# ─────────────────────────────────────────────────────────

@router.get("/posts")
async def list_posts_admin(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    post_type: str = Query(""),
    keyword: str = Query(""),
    db: AsyncSession = Depends(get_db),
    current_user=Depends(require_admin),
):
    q = select(CommunityPost)
    if post_type:
        q = q.where(CommunityPost.post_type == post_type)
    if keyword:
        q = q.where(CommunityPost.title.contains(keyword) | CommunityPost.content.contains(keyword))

    total = (await db.execute(select(func.count()).select_from(q.subquery()))).scalar()
    rows = (await db.execute(
        q.order_by(CommunityPost.created_at.desc()).offset((page - 1) * page_size).limit(page_size)
    )).scalars().all()

    return paginated(
        items=[
            {
                "id": p.id, "title": p.title, "content": p.content[:100] if p.content else "",
                "post_type": p.post_type, "like_count": p.like_count,
                "comment_count": p.comment_count, "view_count": p.view_count,
                "tags": p.tags, "created_at": str(p.created_at),
            }
            for p in rows
        ],
        total=total, page=page, page_size=page_size,
    )


@router.get("/posts/{post_id}")
async def get_post_detail_admin(
    post_id: int,
    db: AsyncSession = Depends(get_db),
    current_user=Depends(require_admin),
):
    post = await db.get(CommunityPost, post_id)
    if not post:
        raise HTTPException(404, detail="帖子不存在")
    return success(data={
        "id": post.id, "title": post.title, "content": post.content,
        "images": post.images, "tags": post.tags, "post_type": post.post_type,
        "view_count": post.view_count, "like_count": post.like_count,
        "comment_count": post.comment_count, "created_at": str(post.created_at),
    })


@router.delete("/posts/{post_id}")
async def delete_post_admin(
    post_id: int,
    db: AsyncSession = Depends(get_db),
    current_user=Depends(require_admin),
):
    post = await db.get(CommunityPost, post_id)
    if not post:
        raise HTTPException(404, detail="帖子不存在")

    from models.community import PostLike
    comments = (await db.execute(
        select(PostComment).where(PostComment.post_id == post_id)
    )).scalars().all()
    likes = (await db.execute(
        select(PostLike).where(PostLike.post_id == post_id)
    )).scalars().all()
    for c in comments:
        await db.delete(c)
    for l in likes:
        await db.delete(l)
    await db.delete(post)
    await db.flush()
    return success(message="已删除")


@router.delete("/comments/{comment_id}")
async def delete_comment_admin(
    comment_id: int,
    db: AsyncSession = Depends(get_db),
    current_user=Depends(require_admin),
):
    comment = await db.get(PostComment, comment_id)
    if not comment:
        raise HTTPException(404, detail="评论不存在")
    await db.delete(comment)
    await db.flush()
    return success(message="已删除")


# ─────────────────────────────────────────────────────────
# 数据管理
# ─────────────────────────────────────────────────────────

@router.get("/weather-logs")
async def get_weather_logs(
    page: int = Query(1), page_size: int = Query(20),
    region: str = Query(""),
    db: AsyncSession = Depends(get_db),
    current_user=Depends(require_admin),
):
    q = select(WeatherRecord).order_by(WeatherRecord.record_time.desc())
    if region:
        q = q.where(WeatherRecord.region == region)
    total = (await db.execute(select(func.count()).select_from(q.subquery()))).scalar()
    rows = (await db.execute(q.offset((page - 1) * page_size).limit(page_size))).scalars().all()
    return paginated(
        items=[
            {
                "id": r.id, "region": r.region, "temperature": float(r.temperature),
                "humidity": r.humidity, "weather_desc": r.weather_desc,
                "wind_level": r.wind_level, "record_time": str(r.record_time),
            }
            for r in rows
        ],
        total=total, page=page, page_size=page_size,
    )


@router.post("/refresh-weather")
async def refresh_weather(current_user=Depends(require_admin)):
    try:
        from utils.weather_fetcher import fetch_weather_data
        await fetch_weather_data()
        return success(message="气象数据刷新成功")
    except Exception as e:
        raise HTTPException(500, detail=f"气象数据拉取失败: {str(e)}")


# ─────────────────────────────────────────────────────────
# 系统设置
#
# 安全原则：
#   - GET 从 config.py Settings 对象读取，API 密钥仅返回 "configured: true/false"
#   - PUT 非敏感设置存入 DB system_configs 表，敏感密钥禁止通过 API 修改（需手动编辑 .env）
# ─────────────────────────────────────────────────────────

def _mask_key(value: str, show_last: int = 4) -> str:
    """脱敏显示密钥：保留后 N 位。"""
    if not value:
        return ""
    if len(value) <= show_last:
        return "****"
    return "****" + value[-show_last:]


@router.get("/settings")
async def get_settings(
    current_user=Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    """读取系统设置 — 从 Settings 对象读取，API 密钥已脱敏。"""
    from config import get_settings
    s = get_settings()

    # 从 DB 读取非敏感覆盖值
    from models.system_config import SystemConfig
    db_configs = (await db.execute(select(SystemConfig))).scalars().all()
    db_overrides = {c.key: c.value for c in db_configs}
    LYH_provider = s.LLM_PROVIDER
    LYH_model = s.DEEPSEEK_MODEL if LYH_provider == "deepseek" else s.LYH_QWEN_MODEL
    LYH_key = s.DEEPSEEK_API_KEY if LYH_provider == "deepseek" else s.QWEN_API_KEY
    if (db_overrides.get("llm_model") or "").startswith(f"{LYH_provider}-") and db_overrides["llm_model"] != "deepseek-chat":
        LYH_model = db_overrides["llm_model"]

    return success(data={
        # LLM — 仅返回 provider 和 model，API key 只显示是否已配置
        "llm_provider": LYH_provider,
        "llm_model": LYH_model,
        "api_key": _mask_key(LYH_key),
        "zhipu_configured": False,
        "deepseek_configured": bool(s.DEEPSEEK_API_KEY),
        "qwen_configured": bool(s.QWEN_API_KEY),

        # SMTP
        "smtp_server": s.SMTP_SERVER,
        "smtp_port": s.SMTP_PORT,
        "smtp_username": s.SMTP_USERNAME,
        "smtp_configured": bool(s.SMTP_PASSWORD),
        "smtp_from": s.SMTP_FROM,

        # 天气
        "weather_configured": bool(s.QWEATHER_API_KEY),

        # 应用
        "app_version": s.APP_VERSION,
        "debug": s.DEBUG,

        # 功能开关
        "enable_route_enricher": s.ENABLE_ROUTE_ENRICHER,
        "parallel_plan_generation": s.PARALLEL_PLAN_GENERATION,
    })


@router.put("/settings")
async def update_settings(
    body: SettingsAdminUpdate,
    current_user=Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    """更新系统设置 — 非敏感设置存入 DB，API 密钥请手动编辑 .env 文件。"""
    from models.system_config import SystemConfig

    update_data = body.model_dump(exclude_unset=True)
    if not update_data:
        raise HTTPException(400, detail="没有需要更新的字段")

    if body.llm_provider not in {None, "qwen", "deepseek"} or (body.llm_model or "").lower().startswith("glm-"):
        raise HTTPException(400, detail="请选择仍可用的模型供应商和型号")

    # 安全防护：禁止通过 API 修改 API 密钥
    sensitive_fields = {"api_key", "smtp_password", "sms_access_key", "sms_access_secret", "weather_api_key", "qweather_api_key"}
    blocked = [k for k in sensitive_fields if k in update_data and update_data[k]]
    if blocked:
        raise HTTPException(
            status_code=400,
            detail=f"出于安全考虑，以下密钥不能通过 API 修改，请直接编辑 .env 文件: {', '.join(blocked)}",
        )

    # 非敏感字段映射到 DB key
    safe_keys = {
        "llm_provider": "llm_provider",
        "llm_model": "llm_model",
        "smtp_server": "smtp_server",
        "smtp_from": "smtp_from",
        "sms_sign_name": "sms_sign_name",
    }

    updated_count = 0
    for field, db_key in safe_keys.items():
        if field in update_data and update_data[field] is not None:
            # upsert
            existing = (await db.execute(
                select(SystemConfig).where(SystemConfig.key == db_key)
            )).scalar()
            if existing:
                existing.value = str(update_data[field])
            else:
                db.add(SystemConfig(key=db_key, value=str(update_data[field])))
            updated_count += 1

    await db.flush()
    return success(message=f"已保存 {updated_count} 项设置，部分配置需重启服务生效")
