"""
Route Enricher — AI 路线富化模块。

在 trip_agent 生成方案后，通过 DB 查询为每个行程地点补充：
- 周边美食 (foods)
- 周边非遗 (heritages)
- 周边酒店 (hotels)
- 天气数据 (weather)

同时构建 route_geo 结构（waypoints + route_line），供前端地图渲染。

设计原则：
- 使用 Pattern B (async_session_factory)，因为 enricher 在 trip_agent 的
  async generator 内部被调用，不在 FastAPI DI 上下文中
- asyncio.gather 并行查询 5 个数据源
- 8 秒超时保护，超时返回空 enrichment（不阻塞主流程）
- Haversine 距离过滤 + 500m 内同名去重
"""
import asyncio
import logging
from typing import Optional

from sqlalchemy import select, func, desc

from database import async_session_factory
from models.food import Food
from models.heritage import Heritage
from models.hotel import Hotel
from models.dashboard import WeatherRecord
from utils.geo import haversine, find_nearest_city, CITY_COORDS

logger = logging.getLogger(__name__)

# ── 地理编码：地点名 → 坐标 ──

# 常用地点的手动映射（避免每次全表扫）
HARDCODED_GEO = {
    # 交通枢纽
    "潮汕站": (23.5440, 116.5830),
    "汕头站": (23.3730, 116.7200),
    "潮州站": (23.6550, 116.6300),
    "揭阳站": (23.5480, 116.3700),
    "揭阳潮汕机场": (23.5450, 116.5000),
    # 汕头景点
    "南澳岛": (23.4300, 117.0200),
    "青澳湾": (23.4500, 117.0800),
    "小公园": (23.3570, 116.6720),
    "汕头老城": (23.3570, 116.6720),
    "人民广场": (23.3580, 116.6780),
    "海滨长廊": (23.3520, 116.6850),
    "礐石风景区": (23.3400, 116.6600),
    "陈慈黉故居": (23.4200, 116.7450),
    "澄海": (23.4700, 116.7600),
    # 潮州景点
    "广济桥": (23.6647, 116.6484),
    "牌坊街": (23.6650, 116.6430),
    "潮州古城": (23.6650, 116.6430),
    "开元寺": (23.6655, 116.6440),
    "韩文公祠": (23.6670, 116.6560),
    "己略黄公祠": (23.6640, 116.6420),
    "龙湖古寨": (23.6100, 116.6900),
    "凤凰山": (23.9100, 116.6300),
    # 揭阳景点
    "揭阳学宫": (23.5480, 116.3700),
    "揭阳城隍庙": (23.5470, 116.3720),
    # 汕尾景点
    "红海湾": (22.7200, 115.5500),
    "汕尾红海湾": (22.7200, 115.5500),
    # 通用坐标
    "汕头": (23.3541, 116.6822),
    "汕头市区": (23.3541, 116.6822),
    "潮州": (23.6640, 116.6390),
    "潮州市区": (23.6640, 116.6390),
    "揭阳": (23.5480, 116.3700),
    "汕尾": (22.7860, 115.3750),
}


# ── Activity 坐标提取（L0：最高优先级）──

def _extract_activity_coords(plan: dict) -> dict:
    """从 plan.days[].activities[] 建立 activity.name → (lat, lng) 映射。

    AI route_agent 已经从 DB candidates 获取了真实坐标，
    这些坐标是最高优先级的来源，不应被后续 geocode 覆盖。
    """
    coords = {}
    for day in (plan.get("days") or []):
        for act in (day.get("activities") or []):
            lat = act.get("lat") or act.get("latitude")
            lng = act.get("lng") or act.get("longitude")
            name = (act.get("name") or "").strip()
            if name and lat is not None and lng is not None:
                try:
                    coords[name] = (float(lat), float(lng))
                except (ValueError, TypeError):
                    pass
    return coords


def _match_activity_coords(name: str, activity_coords: dict) -> Optional[dict]:
    """在 activity_coords 中查找 name，支持精确匹配 + 包含关系模糊匹配。"""
    if not activity_coords:
        return None

    # 精确匹配
    if name in activity_coords:
        lat, lng = activity_coords[name]
        return {"name": name, "lat": lat, "lng": lng, "source": "activity"}

    # 模糊匹配：名称包含关系
    for act_name, (lat, lng) in activity_coords.items():
        if len(act_name) >= 2 and (act_name in name or name in act_name):
            return {"name": name, "lat": lat, "lng": lng, "source": "activity_fuzzy"}

    return None


# ── 地名提取 ──

def extract_place_names(plan: dict) -> list[str]:
    """从 plan 的 days[].activities 中提取所有地点名称（去重保序）。"""
    seen = set()
    names = []
    for day in (plan.get("days") or []):
        for act in (day.get("activities") or []):
            name = (act.get("name") or "").strip()
            if name and name not in seen:
                seen.add(name)
                names.append(name)
    return names


# ── 地理编码（轻量版：只做硬编码 + 关键词拆分，无 DB 依赖） ──

def _geocode_fast(name: str) -> Optional[dict]:
    """
    轻量地理编码 — 只用硬编码映射 + 关键词拆分，不访问 DB。
    返回 {"name", "lat", "lng", "source"} 或 None。
    """
    import re

    # L1: 精确硬编码
    if name in HARDCODED_GEO:
        lat, lng = HARDCODED_GEO[name]
        return {"name": name, "lat": lat, "lng": lng, "source": "hardcoded"}

    # L2: 子串检查 — name 包含已知地点
    for loc, (clat, clng) in HARDCODED_GEO.items():
        if loc in name or name in loc:
            return {"name": name, "lat": clat, "lng": clng, "source": "hardcoded_substr"}

    # L3: 关键词拆分 — LLM 常生成"潮州古城游览"式描述
    tokens = re.split(r'[，。,\.\s·\-—、：:（）()]+', name)
    tokens = [t.strip() for t in tokens if len(t.strip()) >= 2]
    tokens.sort(key=len, reverse=True)
    for token in tokens[:3]:
        if token in HARDCODED_GEO:
            lat, lng = HARDCODED_GEO[token]
            return {"name": name, "lat": lat, "lng": lng, "source": "hardcoded_token"}
        # 子串匹配
        for loc, (clat, clng) in HARDCODED_GEO.items():
            if len(loc) >= 2 and (loc in token or token in loc):
                return {"name": name, "lat": clat, "lng": clng, "source": "hardcoded_fuzzy"}

    # L4: 城市名回退
    for city in ["汕头", "潮州", "揭阳", "汕尾"]:
        if city in name:
            clat, clng = CITY_COORDS[city]
            return {"name": name, "lat": clat, "lng": clng, "source": "city_fallback"}

    return None


# ── L2: DB 精确查询 ──

async def _geocode_db(name: str, db) -> Optional[dict]:
    """在 heritages → foods → hotels 表中精确查找名称匹配的记录。
    用于轻量 geocode 失败后的补充查询。
    """
    models = [Heritage, Food, Hotel]
    for model in models:
        try:
            result = await db.execute(
                select(model).where(
                    model.name == name,
                    model.latitude.isnot(None),
                    model.longitude.isnot(None),
                ).limit(1)
            )
            row = result.scalars().first()
            if row and row.latitude is not None and row.longitude is not None:
                return {
                    "name": name,
                    "lat": float(row.latitude),
                    "lng": float(row.longitude),
                    "source": model.__tablename__,
                }
        except Exception:
            continue
    return None


# ── 地理编码（4 层降级，含 DB 查询 — 保留供外部使用） ──

async def _geocode_location(
    name: str,
    db,
) -> Optional[dict]:
    """
    四层降级策略查找地点坐标：
    1. 硬编码映射（最快）
    2. 精确匹配 — foods / heritages / hotels 中的 name 或 address
    3. 子串匹配 — like %name%
    4. 城市回退 — 如果地名包含城市名，用城市中心坐标
    5. 跳过 — 返回 None
    """
    # L1: 硬编码
    if name in HARDCODED_GEO:
        lat, lng = HARDCODED_GEO[name]
        return {"name": name, "lat": lat, "lng": lng, "source": "hardcoded"}

    # L2: 精确匹配（foods / heritages / hotels）
    for model, id_field in [(Food, "id"), (Heritage, "id"), (Hotel, "id")]:
        result = (await db.execute(
            select(model).where(model.name == name)
        )).scalars().first()
        if result and getattr(result, "latitude", None) and getattr(result, "longitude", None):
            return {
                "name": name,
                "lat": float(result.latitude),
                "lng": float(result.longitude),
                "source": model.__tablename__,
            }

    # L3: 子串匹配
    for model, id_field in [(Food, "id"), (Heritage, "id"), (Hotel, "id")]:
        result = (await db.execute(
            select(model).where(
                model.name.contains(name),
                model.latitude.isnot(None),
                model.longitude.isnot(None),
            ).limit(1)
        )).scalars().first()
        if result:
            return {
                "name": name,
                "lat": float(result.latitude),
                "lng": float(result.longitude),
                "source": f"{model.__tablename__}_fuzzy",
            }

    # L3.5: 关键词拆分匹配 — LLM 常生成描述性名称（如"潮州古城游览"），拆分后逐词匹配
    import re
    tokens = re.split(r'[，。,\.\s·\-—、：:（）()]+', name)
    tokens = [t.strip() for t in tokens if len(t.strip()) >= 2]
    # 按长度降序，优先匹配长词
    tokens.sort(key=len, reverse=True)
    for token in tokens[:5]:  # 最多试 5 个 token
        # 先试硬编码
        if token in HARDCODED_GEO:
            lat, lng = HARDCODED_GEO[token]
            return {"name": name, "lat": lat, "lng": lng, "source": "hardcoded_token"}
        # 再试 DB 精确匹配
        for model, id_field in [(Food, "id"), (Heritage, "id"), (Hotel, "id")]:
            result = (await db.execute(
                select(model).where(model.name == token)
            )).scalars().first()
            if result and getattr(result, "latitude", None) and getattr(result, "longitude", None):
                return {
                    "name": name,
                    "lat": float(result.latitude),
                    "lng": float(result.longitude),
                    "source": f"{model.__tablename__}_token",
                }

    # L4: 城市回退
    for city, (clat, clng) in CITY_COORDS.items():
        if city in name:
            return {"name": name, "lat": clat, "lng": clng, "source": "city_fallback"}

    return None


# ── 周边查询（各数据源） ──

DEFAULT_RADIUS_KM = 3.0  # 默认搜索半径


async def _query_nearby_foods(
    lat: float, lng: float, radius_km: float, db
) -> list[dict]:
    """查询周边美食。"""
    rows = (await db.execute(
        select(Food).where(
            Food.latitude.isnot(None),
            Food.longitude.isnot(None),
        )
    )).scalars().all()

    results = []
    for r in rows:
        dist = haversine(lat, lng, float(r.latitude), float(r.longitude))
        if dist <= radius_km:
            results.append({
                "food_id": r.id,
                "name": r.name,
                "type": r.type,
                "lat": float(r.latitude),
                "lng": float(r.longitude),
                "distance_km": round(dist, 2),
                "price_range": r.price_range or "",
                "image_url": r.image_url or "",
            })

    results.sort(key=lambda x: x["distance_km"])
    return _deduplicate_by_proximity(results, "food_id")


async def _query_nearby_heritages(
    lat: float, lng: float, radius_km: float, db
) -> list[dict]:
    """查询周边非遗/民俗。"""
    rows = (await db.execute(
        select(Heritage).where(
            Heritage.latitude.isnot(None),
            Heritage.longitude.isnot(None),
        )
    )).scalars().all()

    results = []
    for r in rows:
        dist = haversine(lat, lng, float(r.latitude), float(r.longitude))
        if dist <= radius_km:
            results.append({
                "id": r.id,
                "name": r.name,
                "category": r.category,
                "type": r.type,
                "lat": float(r.latitude),
                "lng": float(r.longitude),
                "distance_km": round(dist, 2),
            })

    results.sort(key=lambda x: x["distance_km"])
    return _deduplicate_by_proximity(results, "id")


async def _query_nearby_hotels(
    lat: float, lng: float, radius_km: float, db
) -> list[dict]:
    """查询周边酒店。"""
    rows = (await db.execute(select(Hotel))).scalars().all()

    results = []
    for r in rows:
        if r.latitude and r.longitude:
            dist = haversine(lat, lng, float(r.latitude), float(r.longitude))
            if dist <= radius_km:
                results.append({
                    "id": r.id,
                    "name": r.name,
                    "region": r.region,
                    "stars": r.stars,
                    "price_min": r.price_min,
                    "price_max": r.price_max,
                    "lat": float(r.latitude),
                    "lng": float(r.longitude),
                    "distance_km": round(dist, 2),
                })

    results.sort(key=lambda x: x["distance_km"])
    return _deduplicate_by_proximity(results, "id")


async def _query_weather_for_point(
    lat: float, lng: float, db
) -> Optional[dict]:
    """查询离坐标最近城市的天气。"""
    city, dist = find_nearest_city(lat, lng)
    weather = (await db.execute(
        select(WeatherRecord)
        .where(WeatherRecord.region == city)
        .order_by(desc(WeatherRecord.record_time))
        .limit(1)
    )).scalars().first()

    if weather:
        return {
            "city": city,
            "temperature": float(weather.temperature),
            "weather_desc": weather.weather_desc,
            "humidity": weather.humidity,
            "wind_level": weather.wind_level,
            "distance_to_city_km": dist,
        }
    return {
        "city": city,
        "temperature": 28.0,
        "weather_desc": "多云",
        "humidity": 70,
        "wind_level": 2,
        "distance_to_city_km": dist,
    }


# ── 去重工具 ──

def _deduplicate_by_proximity(
    items: list[dict], id_key: str, proximity_m: float = 500
) -> list[dict]:
    """
    按距离排序后，过滤掉与已保留项 500m 内且名称相似的重复项。
    保留距离更近的那个（因为已排序）。
    """
    if len(items) <= 1:
        return items

    kept = [items[0]]
    for item in items[1:]:
        is_dup = False
        for k in kept:
            if item.get("name") == k.get("name"):
                is_dup = True
                break
            # 如果 ID 相同，跳过
            if item.get(id_key) == k.get(id_key):
                is_dup = True
                break
        if not is_dup:
            kept.append(item)
    return kept


# ── 兴趣匹配 ──

def _match_interest_hints(
    enrichment: dict, interest_hints: list[str]
) -> list[dict]:
    """从 enrichment 数据中匹配用户兴趣关键词。"""
    if not interest_hints:
        return []

    matches = []
    all_foods = enrichment.get("foods", [])
    all_heritages = enrichment.get("heritages", [])

    for hint in interest_hints:
        hint_lower = hint.lower()
        for food in all_foods:
            if hint_lower in food["name"].lower() or any(
                hint_lower in (t or "").lower() for t in (food.get("tags") or [])
            ):
                matches.append({"type": "food", "hint": hint, "item": food})
        for heritage in all_heritages:
            if (hint_lower in heritage["name"].lower()
                or hint_lower in (heritage.get("type") or "").lower()
                or hint_lower in (heritage.get("category") or "").lower()):
                matches.append({"type": "heritage", "hint": hint, "item": heritage})

    # 去重
    seen_keys = set()
    unique = []
    for m in matches:
        key = (m["type"], m["item"].get("name") or m["item"].get("id"))
        if key not in seen_keys:
            seen_keys.add(key)
            unique.append(m)

    return unique


# ── 坐标合理性校验 ──

# 潮汕四市合理坐标范围（超出此范围视为异常，丢弃）
CHAOSHAN_LAT_MIN, CHAOSHAN_LAT_MAX = 22.4, 24.2
CHAOSHAN_LNG_MIN, CHAOSHAN_LNG_MAX = 115.1, 117.5
# 距离最近城市中心的最大允许距离 (km)
MAX_CITY_DISTANCE_KM = 80.0

# DB 坐标索引缓存（在 enrich_plan 首次调用时构建）
_db_geo_cache: dict[str, tuple[float, float]] | None = None


async def _build_db_geo_index() -> dict[str, tuple[float, float]]:
    """从 DB (foods + heritages) 查询所有有坐标的条目，构建名称→坐标索引。

    优先返回 heritages 的坐标（非遗/景点坐标更精确），
    同名冲突时保留先出现的。
    使用模块级缓存，避免每次 enrich 都查 DB。
    """
    global _db_geo_cache
    if _db_geo_cache is not None:
        return _db_geo_cache

    geo_index: dict[str, tuple[float, float]] = {}
    try:
        async with async_session_factory() as db:
            # 1. heritages（非遗/景点，坐标更可靠）
            h_rows = (await db.execute(
                select(Heritage).where(
                    Heritage.latitude.isnot(None),
                    Heritage.longitude.isnot(None),
                )
            )).scalars().all()
            for r in h_rows:
                name = (r.name or "").strip()
                if name and name not in geo_index:
                    geo_index[name] = (float(r.latitude), float(r.longitude))

            # 2. foods（店铺类，有坐标）
            f_rows = (await db.execute(
                select(Food).where(
                    Food.latitude.isnot(None),
                    Food.longitude.isnot(None),
                )
            )).scalars().all()
            for r in f_rows:
                name = (r.name or "").strip()
                if name and name not in geo_index:
                    geo_index[name] = (float(r.latitude), float(r.longitude))

    except Exception as e:
        logger.warning("[RouteEnricher] Failed to build DB geo index: %s", e)

    _db_geo_cache = geo_index
    logger.info("[RouteEnricher] DB geo index built: %d entries", len(geo_index))
    return geo_index


def _validate_waypoint_coords(lat: float, lng: float, name: str = "") -> tuple[bool, str]:
    """校验坐标是否在潮汕合理范围内。

    Returns:
        (is_valid, reason) — is_valid=True 表示坐标合理可用；
        is_valid=False 表示坐标异常，应丢弃，reason 说明原因。
    """
    # 检查1：潮汕区域范围
    if not (CHAOSHAN_LAT_MIN <= lat <= CHAOSHAN_LAT_MAX):
        return False, f"纬度 {lat} 超出潮汕范围 [{CHAOSHAN_LAT_MIN}, {CHAOSHAN_LAT_MAX}]"
    if not (CHAOSHAN_LNG_MIN <= lng <= CHAOSHAN_LNG_MAX):
        return False, f"经度 {lng} 超出潮汕范围 [{CHAOSHAN_LNG_MIN}, {CHAOSHAN_LNG_MAX}]"

    # 检查2：距最近城市中心距离
    nearest_city, dist = find_nearest_city(lat, lng)
    if dist > MAX_CITY_DISTANCE_KM:
        return False, f"距最近城市 {nearest_city} {dist:.0f}km > {MAX_CITY_DISTANCE_KM}km"

    return True, "ok"


# ── 主入口 ──

async def enrich_plan(
    plan: dict,
    interest_hints: list[str] | None = None,
    timeout: float = 8.0,
) -> dict:
    """
    为单套行程方案注入富化数据（天气/美食/非遗/酒店）。

    Args:
        plan: trip_agent 生成的 plan dict
        interest_hints: 从用户消息中提取的兴趣关键词
        timeout: 整个富化流程的超时秒数

    Returns:
        {"enrichment": {...}, "route_geo": {...}}
        - enrichment: 各数据源的查询结果
        - route_geo: waypoints + route_line 用于前端地图渲染

    超时或异常时返回空结构，不影响主流程。
    """
    async def _do_enrich():
        import re

        place_names = extract_place_names(plan)
        if not place_names:
            return _empty_result()

        # 0. 提取 AI 生成的 activity 坐标（降级为最低优先级，仅 fallback 使用）
        activity_coords = _extract_activity_coords(plan)

        # 0.5 构建 DB 坐标索引（合并 foods + heritages 表中的真实坐标）
        db_geo_index = await _build_db_geo_index()

        # 1. 地理编码 — 新优先级：HARDCODED_GEO > DB > AI coords
        geocoded = []
        need_db = []
        discarded_count = 0

        for name in place_names:
            geo = None

            # L0: HARDCODED_GEO 精确匹配（最可靠）
            if name in HARDCODED_GEO:
                lat, lng = HARDCODED_GEO[name]
                geo = {"name": name, "lat": lat, "lng": lng, "source": "hardcoded"}

            # L1: DB geo index 精确匹配
            if geo is None and name in db_geo_index:
                lat, lng = db_geo_index[name]
                geo = {"name": name, "lat": lat, "lng": lng, "source": "db_index"}

            # L2: HARDCODED_GEO 子串/分词匹配
            if geo is None:
                geo = _geocode_fast(name)

            # L3: 城市名回落
            if geo is None:
                for city in ["汕头", "潮州", "揭阳", "汕尾"]:
                    if city in name:
                        clat, clng = CITY_COORDS[city]
                        geo = {"name": name, "lat": clat, "lng": clng, "source": "city_fallback"}
                        break

            # L4: AI activity 自带坐标（最低优先级，仅 fallback）
            if geo is None:
                geo = _match_activity_coords(name, activity_coords)
                if geo:
                    geo["source"] = "activity_fallback"  # 标记为不可靠来源

            # 坐标合理性校验 — 异常坐标丢弃
            if geo is not None:
                valid, reason = _validate_waypoint_coords(geo["lat"], geo["lng"], name)
                if not valid:
                    logger.warning(
                        "[RouteEnricher] Discarded waypoint '%s' (%s, %s): %s",
                        name, geo["lat"], geo["lng"], reason
                    )
                    discarded_count += 1
                    geo = None  # 丢弃

            if geo is not None:
                geocoded.append(geo)
            else:
                # 记录到 need_db 做最后一轮 DB 精确查询
                need_db.append(name)

        # 2. DB 精确查询 — 对仍未匹配的名称查 DB
        async with async_session_factory() as db:
            for name in need_db:
                geo = await _geocode_db(name, db)
                if geo is not None:
                    valid, reason = _validate_waypoint_coords(geo["lat"], geo["lng"], name)
                    if not valid:
                        logger.warning(
                            "[RouteEnricher] Discarded waypoint '%s' (%s, %s): %s",
                            name, geo["lat"], geo["lng"], reason
                        )
                        discarded_count += 1
                        continue
                    geocoded.append(geo)
                else:
                    logger.info("[RouteEnricher] No geocode match for '%s', skipped", name)

            if discarded_count > 0:
                logger.warning(
                    "[RouteEnricher] Discarded %d waypoints with invalid coordinates",
                    discarded_count
                )

            # 3. 若全部失败/被丢弃，至少保留一个有效 waypoint（汕头中心）
            if not geocoded:
                shantou_lat, shantou_lng = CITY_COORDS["汕头"]
                geocoded = [{
                    "name": "汕头市区",
                    "lat": shantou_lat,
                    "lng": shantou_lng,
                    "source": "fallback",
                }]

            center = geocoded[0]
            lat, lng = center["lat"], center["lng"]
            radius = DEFAULT_RADIUS_KM

            # route_enricher 只负责：非遗 + 天气 + route_geo 构建
            heritages = await _query_nearby_heritages(lat, lng, radius, db)

            # 3. 对每个 waypoint 也查询天气
            waypoint_weather = []
            for geo in geocoded:
                w = await _query_weather_for_point(geo["lat"], geo["lng"], db)
                if w:
                    waypoint_weather.append({
                        "name": geo["name"],
                        "lat": geo["lat"],
                        "lng": geo["lng"],
                        **w,
                    })

            # 4. 构建 route_geo（waypoints + route_line）— 仅包含通过校验的有效坐标
            waypoints = [
                {
                    "name": g["name"],
                    "lat": g["lat"],
                    "lng": g["lng"],
                    "source": g["source"],
                }
                for g in geocoded
            ]
            route_line = [[g["lng"], g["lat"]] for g in geocoded]

            # Phase 6: foods/hotels 留空 — 由 Agent Tools 直接注入 merged_plan
            enrichment = {
                "weather": waypoint_weather,
                "foods": [],
                "heritages": heritages,
                "hotels": [],
                "interest_matches": [],
            }

            # 5. 兴趣匹配
            if interest_hints:
                enrichment["interest_matches"] = _match_interest_hints(
                    enrichment, interest_hints
                )

            return {
                "enrichment": enrichment,
                "route_geo": {
                    "waypoints": waypoints,
                    "route_line": route_line,
                },
            }

    try:
        return await asyncio.wait_for(_do_enrich(), timeout=timeout)
    except asyncio.TimeoutError:
        logger.warning(f"[RouteEnricher] enrich_plan timed out after {timeout}s")
        return _empty_result()
    except Exception as e:
        logger.warning(f"[RouteEnricher] enrich_plan failed: {e}")
        return _empty_result()


def _empty_result() -> dict:
    """返回空的富化结果。"""
    return {
        "enrichment": {
            "weather": [],
            "foods": [],
            "heritages": [],
            "hotels": [],
            "interest_matches": [],
        },
        "route_geo": {
            "waypoints": [],
            "route_line": [],
        },
    }


# ── 微路线密度补全 ────────────────────────────────

MICRO_STOP_RADIUS_KM = 1.5   # 搜索半径（步行可达）
MAX_MICRO_PER_CORE = 2       # 每个核心点最多挂 2 个微节点
MICRO_DEDUP_RADIUS_M = 500   # 相邻核心点的微节点去重间距


async def enrich_micro_stops(
    plan: dict,
    radius_km: float = MICRO_STOP_RADIUS_KM,
    max_per_core: int = MAX_MICRO_PER_CORE,
) -> dict:
    """
    对行程方案的每个核心游览点，搜索周边"小而美"的微节点。

    微节点类型：
    - 沿街小吃摊/糖水铺（foods 表中 type="shop" 或轻量级美食）
    - 非遗展示点/非遗工坊（heritages 表）
    - 不包含正餐大店（由 food_agent 专门推荐）

    微节点作为"途径点"标记在 activity 上，不占用核心游览时间。
    去重：相邻核心点的微节点不重叠（500m 间距）。

    Args:
        plan: merged_plan dict（含 days[].activities[]）
        radius_km: 搜索半径，默认 1.5km
        max_per_core: 每个核心点最多挂载的微节点数

    Returns:
        修改后的 plan dict（原地修改 + 返回引用）
        每个 activity 新增 "micro_stops" 字段：
        [{name, lat, lng, type, distance_km, source}]
    """
    days = plan.get("days") or []
    if not days:
        return plan

    # 收集所有核心游览点（排除 service 类型）
    all_core_points: list[dict] = []
    for day in days:
        for act in (day.get("activities") or []):
            act_type = act.get("type", "")
            if act_type in ("food", "hotel", "transport"):
                continue
            lat = _get_coord(act, "lat")
            lng = _get_coord(act, "lng")
            if lat is not None and lng is not None:
                all_core_points.append({
                    "act": act,
                    "lat": lat,
                    "lng": lng,
                    "day": day.get("day"),
                })

    if not all_core_points:
        return plan

    try:
        async def _query_for_point(cp):
            """每个核心点使用独立会话，避免 asyncio.gather 共享 AsyncSession 竞态。"""
            async with async_session_factory() as db:
                return await _query_micro_stops_for_point(
                    cp["lat"], cp["lng"], radius_km, max_per_core, db
                )

        # 对每个核心点并行查询（每个任务独立 session）
        tasks = [_query_for_point(cp) for cp in all_core_points]
        results = await asyncio.gather(*tasks, return_exceptions=True)

        # 分配到各 activity
        for cp, result in zip(all_core_points, results):
            if isinstance(result, Exception):
                logger.warning(
                    "[RouteEnricher] micro_stops query failed for %s: %s",
                    cp["act"].get("name"), result,
                )
                cp["act"]["micro_stops"] = []
            else:
                cp["act"]["micro_stops"] = result

        # 去重：相邻核心点的微节点不去重（它们在路线上位置不同）
        # 但同名微节点在 500m 内出现多次时，只保留第一次
        _deduplicate_micro_stops_across_plan(all_core_points)

    except Exception as e:
        logger.warning("[RouteEnricher] enrich_micro_stops failed: %s", e)
        # 失败不阻塞：所有 activity 的 micro_stops 保持为空
        for cp in all_core_points:
            if "micro_stops" not in cp["act"]:
                cp["act"]["micro_stops"] = []

    # 统计
    total_micro = sum(
        len(a.get("micro_stops", []))
        for day in days
        for a in (day.get("activities") or [])
    )
    logger.info(
        "[RouteEnricher] enrich_micro_stops: %d core points → %d micro stops",
        len(all_core_points), total_micro,
    )

    return plan


async def _query_micro_stops_for_point(
    lat: float,
    lng: float,
    radius_km: float,
    max_count: int,
    db,
) -> list[dict]:
    """
    查询单点周边的微节点。

    优先级：heritages 优先（非遗工坊体验 > 小吃摊），
    然后 foods 中 type="shop" 的店铺（非正餐）。
    """
    from models.food import Food
    from models.heritage import Heritage
    from sqlalchemy import select

    micro_stops: list[dict] = []

    # 1. 查询周边 heritages（非遗工坊/展示点）
    heritage_rows = (await db.execute(
        select(Heritage).where(
            Heritage.latitude.isnot(None),
            Heritage.longitude.isnot(None),
        )
    )).scalars().all()

    for r in heritage_rows:
        dist = haversine(lat, lng, float(r.latitude), float(r.longitude))
        if dist <= radius_km:
            micro_stops.append({
                "name": r.name,
                "lat": float(r.latitude),
                "lng": float(r.longitude),
                "type": "heritage",
                "category": r.category or "",
                "distance_km": round(dist, 2),
                "source": "heritages",
            })

    # 2. 查询周边 foods（只取有坐标的店铺类，排除纯菜品 dish）
    food_rows = (await db.execute(
        select(Food).where(
            Food.latitude.isnot(None),
            Food.longitude.isnot(None),
        )
    )).scalars().all()

    for r in food_rows:
        dist = haversine(lat, lng, float(r.latitude), float(r.longitude))
        if dist <= radius_km:
            micro_stops.append({
                "name": r.name,
                "lat": float(r.latitude),
                "lng": float(r.longitude),
                "type": "food",
                "food_type": r.type or "dish",  # dish | shop
                "distance_km": round(dist, 2),
                "source": "foods",
            })

    # 排序：先按距离，heritage 优先于 food
    micro_stops.sort(key=lambda x: (
        x["distance_km"],
        0 if x["type"] == "heritage" else 1,
    ))

    # 截断到 max_count
    return micro_stops[:max_count]


def _deduplicate_micro_stops_across_plan(
    core_points: list[dict],
    proximity_m: float = MICRO_DEDUP_RADIUS_M,
) -> None:
    """
    去重：如果同一个微节点名称出现在多个核心点附近（500m内），
    只保留距离最近的那个。

    直接修改 core_points 中每个 act["micro_stops"]。
    """
    # name → (core_idx, micro_idx, distance)
    seen_names: dict[str, tuple[int, int, float]] = {}
    to_remove: list[tuple[int, int]] = []  # (core_idx, micro_idx)

    for ci, cp in enumerate(core_points):
        micros = cp["act"].get("micro_stops", [])
        for mi, ms in enumerate(micros):
            name = ms.get("name", "")
            dist = ms.get("distance_km", 999)
            if name in seen_names:
                prev_ci, prev_mi, prev_dist = seen_names[name]
                if dist < prev_dist:
                    # 当前更近，删之前的
                    to_remove.append((prev_ci, prev_mi))
                    seen_names[name] = (ci, mi, dist)
                else:
                    # 之前的更近，删当前的
                    to_remove.append((ci, mi))
            else:
                seen_names[name] = (ci, mi, dist)

    # 用 set 做 O(1) 查找，过滤掉被标记的微节点
    remove_set = set(to_remove)
    for ci, cp in enumerate(core_points):
        micros = cp["act"].get("micro_stops", [])
        cp["act"]["micro_stops"] = [
            ms for mi, ms in enumerate(micros)
            if (ci, mi) not in remove_set
        ]


def _get_coord(obj: dict, key: str) -> float | None:
    """从 dict 中安全提取坐标，兼容 lat/latitude 两种字段名。"""
    val = obj.get(key) or obj.get({"lat": "latitude", "lng": "longitude"}.get(key, key))
    if val is None:
        return None
    try:
        return float(val)
    except (TypeError, ValueError):
        return None
