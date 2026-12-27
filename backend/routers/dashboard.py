"""数据大屏路由 — 天气/平台概览。"""

from asyncio import to_thread
from datetime import date, datetime, timedelta

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select, func, desc, text
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db
from ai.LYH_planning import LYH_load_batch
from models.dashboard import WeatherRecord
from models.user import User
from models.food import Food, FoodCategory
from models.heritage import Heritage, FolkEvent
from models.community import CommunityPost
from models.chat import ChatMessage
from schemas.dashboard import (
    WeatherOut,
    WeatherGeoOut, WeatherRouteOut, DashboardOverview,
)
from utils.response import success, paginated
from utils.geo import haversine, find_nearest_city, CITY_COORDS

router = APIRouter(prefix="/dashboard", tags=["数据大屏"])

LYH_CHAOSHAN_AREAS = {
    "汕头": ("汕头", "金平", "龙湖", "濠江", "潮阳", "潮南", "澄海", "南澳"),
    "潮州": ("潮州", "湘桥", "潮安", "饶平"),
    "揭阳": ("揭阳", "榕城", "揭东", "揭西", "惠来", "普宁"),
}
LYH_SHARED_FOLK_REGIONS = {"潮汕三市", "潮汕各地", "潮汕地区", "潮汕"}


def LYH_area_from_label(LYH_label):
    """只归并有行政区名称的记录。店名和缺少位置的菜品不参与归属。"""
    LYH_text = (LYH_label or "").strip().removeprefix("广东省")
    if LYH_text.startswith("广东"):
        LYH_text = LYH_text.removeprefix("广东")
    return next(
        (LYH_city for LYH_city, LYH_aliases in LYH_CHAOSHAN_AREAS.items()
         if LYH_text.startswith(LYH_aliases)),
        None,
    )


@router.get("/regions")
async def LYH_dashboard_regions(LYH_db: AsyncSession = Depends(get_db)):
    """潮汕三市的真实资源摘要，统计来源分别列出。"""
    LYH_kinds = ("food", "heritage", "folk", "catalogueFood")
    LYH_cities = {
        LYH_city: {LYH_kind: {"count": 0, "items": []} for LYH_kind in LYH_kinds}
        for LYH_city in LYH_CHAOSHAN_AREAS
    }
    LYH_shared = {"count": 0, "items": []}
    LYH_unknown = {LYH_kind: 0 for LYH_kind in LYH_kinds}
    LYH_sources = (
        ("food", select(Food.name, Food.address, FoodCategory.name.label("label"))
         .join(FoodCategory, Food.category_id == FoodCategory.id, isouter=True)
         .order_by(Food.view_count.desc(), Food.id)),
        ("heritage", select(Heritage.name, Heritage.region, Heritage.category.label("label"))
         .order_by(Heritage.view_count.desc(), Heritage.id)),
        ("folk", select(FolkEvent.name, FolkEvent.region, FolkEvent.lunar_date.label("label"))
         .order_by(FolkEvent.event_date.desc(), FolkEvent.id)),
    )

    def LYH_add(LYH_bucket, LYH_name, LYH_label):
        LYH_bucket["count"] += 1
        if len(LYH_bucket["items"]) < 3:
            LYH_bucket["items"].append({"name": LYH_name, "label": LYH_label or ""})

    for LYH_kind, LYH_query in LYH_sources:
        for LYH_name, LYH_region, LYH_label in (await LYH_db.execute(LYH_query)).all():
            LYH_city = LYH_area_from_label(LYH_region)
            if LYH_city is not None:
                LYH_add(LYH_cities[LYH_city][LYH_kind], LYH_name, LYH_label)
            elif LYH_kind == "folk" and (LYH_region or "").strip() in LYH_SHARED_FOLK_REGIONS:
                LYH_add(LYH_shared, LYH_name, LYH_label)
            else:
                LYH_unknown[LYH_kind] += 1

    LYH_version, LYH_catalogue = await to_thread(LYH_load_batch)
    for LYH_place in LYH_catalogue.values():
        if LYH_place.get("kind") != "food":
            continue
        LYH_city = LYH_area_from_label(LYH_place.get("city") or LYH_place.get("district"))
        if LYH_city is not None:
            LYH_add(LYH_cities[LYH_city]["catalogueFood"], LYH_place["name"], LYH_place.get("district"))
        else:
            LYH_unknown["catalogueFood"] += 1
    return success({
        "cities": LYH_cities,
        "sharedFolk": LYH_shared,
        "unassigned": LYH_unknown,
        "catalogueVersion": LYH_version,
    })


@router.get("/weather")
async def get_weather(
    region: str | None = None,
    limit: int = Query(24, ge=1, le=168),
    db: AsyncSession = Depends(get_db),
):
    """获取天气数据（最近 N 条）。"""
    q = select(WeatherRecord).order_by(desc(WeatherRecord.record_time))
    if region:
        q = q.where(WeatherRecord.region == region)
    q = q.limit(limit)
    rows = (await db.execute(q)).scalars().all()
    items = [WeatherOut.model_validate(r).model_dump() for r in rows]
    return success(items)


@router.get("/overview")
async def get_overview(db: AsyncSession = Depends(get_db)):
    """获取数据大屏概览数据（含图表聚合数据）。"""
    # ── 基础计数 ──
    total_users = (await db.execute(select(func.count(User.id)))).scalar() or 0
    total_foods = (await db.execute(select(func.count(Food.id)))).scalar() or 0
    total_heritages = (await db.execute(select(func.count(Heritage.id)))).scalar() or 0
    total_posts = (await db.execute(select(func.count(CommunityPost.id)))).scalar() or 0
    total_events = (await db.execute(select(func.count(FolkEvent.id)))).scalar() or 0
    today_chats = (await db.execute(
        select(func.count(ChatMessage.id)).where(
            func.date(ChatMessage.created_at) == func.current_date()
        )
    )).scalar() or 0

    # ── 聚合查询（顺序执行，避免 AsyncSession 竞态） ──

    # 1) 美食类型 dish/shop
    rows = (await db.execute(
        select(Food.type, func.count(Food.id)).group_by(Food.type)
    )).all()
    foods_by_type = [{"type": r[0], "count": r[1]} for r in rows]

    # 2) 美食分类
    rows = (await db.execute(
        select(FoodCategory.name, func.count(Food.id))
        .join(Food, Food.category_id == FoodCategory.id, isouter=True)
        .group_by(FoodCategory.name)
    )).all()
    foods_by_category = [{"name": r[0] or "未分类", "count": r[1]} for r in rows]

    # 3) 非遗地域
    rows = (await db.execute(
        select(Heritage.region, func.count(Heritage.id)).group_by(Heritage.region)
    )).all()
    heritages_by_region = [{"name": r[0], "count": r[1]} for r in rows]

    # 4) 非遗等级（国家级/省级/市级）
    rows = (await db.execute(
        select(Heritage.category, func.count(Heritage.id)).group_by(Heritage.category)
    )).all()
    heritages_by_level = [{"name": r[0], "count": r[1]} for r in rows]

    # 5) 非遗类型
    rows = (await db.execute(
        select(Heritage.type, func.count(Heritage.id)).group_by(Heritage.type)
    )).all()
    heritages_by_type = [{"name": r[0], "count": r[1]} for r in rows]

    # 6) 近 7 天每日帖子 + AI 咨询
    rows_posts = (await db.execute(
        text("SELECT DATE(created_at) as d, COUNT(*) as c FROM community_posts "
             "WHERE created_at >= DATE_SUB(CURDATE(), INTERVAL 7 DAY) GROUP BY d ORDER BY d")
    )).fetchall()
    rows_chats = (await db.execute(
        text("SELECT DATE(created_at) as d, COUNT(*) as c FROM chat_messages "
             "WHERE created_at >= DATE_SUB(CURDATE(), INTERVAL 7 DAY) GROUP BY d ORDER BY d")
    )).fetchall()
    date_map: dict[str, dict] = {}
    for r in rows_posts:
        d = str(r[0])
        date_map.setdefault(d, {"posts": 0, "chats": 0})["posts"] = r[1]
    for r in rows_chats:
        d = str(r[0])
        date_map.setdefault(d, {"posts": 0, "chats": 0})["chats"] = r[1]
    activity_7d = [{"date": d, "posts": v["posts"], "chats": v["chats"]}
                   for d, v in sorted(date_map.items())]

    # 7) 热门美食 Top 8（去掉 view_count>0 限制，排序后截断）
    rows = (await db.execute(
        select(Food.name, Food.view_count)
        .order_by(desc(Food.view_count))
        .limit(8)
    )).all()
    top_foods = [{"name": r[0], "view_count": r[1] or 0} for r in rows]

    # 8) 热门非遗 Top 8
    rows = (await db.execute(
        select(Heritage.name, Heritage.view_count)
        .order_by(desc(Heritage.view_count))
        .limit(8)
    )).all()
    top_heritages = [{"name": r[0], "view_count": r[1] or 0} for r in rows]

    return success(DashboardOverview(
        total_users=total_users,
        total_foods=total_foods,
        total_heritages=total_heritages,
        total_posts=total_posts,
        today_chats=today_chats,
        total_events=total_events,
        active_users_today=0,
        hot_regions=[],
        foods_by_type=foods_by_type,
        foods_by_category=foods_by_category,
        heritages_by_region=heritages_by_region,
        heritages_by_level=heritages_by_level,
        heritages_by_type=heritages_by_type,
        activity_7d=activity_7d,
        top_foods=top_foods,
        top_heritages=top_heritages,
    ).model_dump())


@router.get("/weather/geo")
async def get_weather_geo(
    lat: float = Query(...),
    lng: float = Query(...),
    db: AsyncSession = Depends(get_db),
):
    """
    根据坐标返回最近城市的天气（供地图标记点使用）。
    使用 Haversine 公式找到最近的城市 → 返回该城市最新天气记录。
    """
    city, dist = find_nearest_city(lat, lng)

    latest_weather = (await db.execute(
        select(WeatherRecord)
        .where(WeatherRecord.region == city)
        .order_by(desc(WeatherRecord.record_time))
        .limit(1)
    )).scalars().first()

    if not latest_weather:
        return success({
            "region": city,
            "city": city,
            "temperature": 28.0,
            "humidity": 70,
            "weather_desc": "多云",
            "wind_level": 2,
            "distance_km": dist,
            "record_time": None,
        })

    return success({
        "region": city,
        "city": city,
        "temperature": float(latest_weather.temperature),
        "humidity": latest_weather.humidity,
        "weather_desc": latest_weather.weather_desc,
        "wind_level": latest_weather.wind_level,
        "distance_km": dist,
        "record_time": latest_weather.record_time.isoformat(),
    })


@router.get("/weather/route")
async def get_weather_route(
    waypoints: str = Query(..., description="逗号分隔经纬度: lat1,lng1;lat2,lng2;..."),
    db: AsyncSession = Depends(get_db),
):
    """
    接收一组路线坐标点，返回沿途天气摘要。
    每段取最近城市的最新天气，去重后返回。

    示例: GET /dashboard/weather/route?waypoints=23.35,116.68;23.67,116.65;23.55,116.37
    """
    points = []
    for part in waypoints.split(";"):
        part = part.strip()
        if not part:
            continue
        parts = part.split(",")
        if len(parts) == 2:
            try:
                points.append((float(parts[0]), float(parts[1])))
            except ValueError:
                continue

    if not points:
        return success({"waypoints": [], "summary": "无有效坐标"})

    # 每段找最近城市 → 去重
    city_weather = {}
    waypoint_results = []
    for lat, lng in points:
        city, dist = find_nearest_city(lat, lng)
        if city not in city_weather:
            w = (await db.execute(
                select(WeatherRecord)
                .where(WeatherRecord.region == city)
                .order_by(desc(WeatherRecord.record_time))
                .limit(1)
            )).scalars().first()
            city_weather[city] = w

        w = city_weather[city]
        waypoint_results.append({
            "lat": lat,
            "lng": lng,
            "city": city,
            "distance_to_city_km": dist,
            "temperature": float(w.temperature) if w else 28.0,
            "weather_desc": w.weather_desc if w else "多云",
            "humidity": w.humidity if w else 70,
            "wind_level": w.wind_level if w else 2,
        })

    # 生成摘要
    unique_cities = list(city_weather.keys())
    summary_parts = []
    for city in unique_cities:
        w = city_weather[city]
        if w:
            summary_parts.append(f"{city}: {w.weather_desc} {float(w.temperature):.0f}°C")
        else:
            summary_parts.append(f"{city}: 多云 28°C")
    summary = " | ".join(summary_parts)

    return success({
        "waypoints": waypoint_results,
        "summary": summary,
    })
