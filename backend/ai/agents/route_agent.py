"""
Route Agent — 战术级景点选择 + 时间排布。

职责：基于 orchestrator_plan 的战略框架，选择具体景点、排时间、定交通。

模型：按高推理模型链选择
"""
import json
import asyncio
import logging

from ai.llm import get_llm
from ai.prompts.utils import clean_json

logger = logging.getLogger(__name__)


ROUTE_AGENT_PROMPT = """你是一位深谙潮汕地区的当地向导，负责为行程填充具体的景点和活动。

## 战略框架（来自规划师）
{route_framework}

## 用户信息
- 出发地：{origin}
- 天数：{days} 天
- 出行人群：{crowd_type}

## 你的任务
基于战略框架中的 day_themes 和 area，为每一天选择 3-4 个具体景点/活动，并排好时间。

请输出 JSON 格式（不要加代码块标记）：

{{
  "transport": {{
    "to": {{"type": "高铁", "from": "{origin}", "to": "潮汕站", "duration": "约2h", "cost": "¥150/人"}},
    "return": {{"type": "高铁", "from": "潮汕站", "to": "{origin}", "duration": "约2h", "cost": "¥150/人"}}
  }},
  "days": [
    {{
      "day": 1,
      "title": "每日标题（体现主题，如'老城漫步·舌尖上的汕头'）",
      "activities": [
        {{
          "time": "09:00",
          "name": "景点/活动名称（具体名称，如'小公园骑楼群'而非'老城区'）",
          "type": "scenery/food/culture/transport",
          "lat": 23.357,
          "lng": 116.672,
          "description": "1-2句话描述活动内容和亮点",
          "duration": "预计停留时长，如'2h'",
          "reason": "为什么选这个景点（与主题的关联）"
        }}
      ]
    }}
  ]
}}

{candidates_section}

{user_interests_section}

{user_waypoints_section}

{avoid_section}

## 约束
- 每天 3-4 个活动，类型要多样（scenery/food/culture 交替）
- 动线合理：相邻景点的经纬度不要跨城市
- 每项活动的 lat/lng 必须从上面"景点参考"中选取；找不到匹配坐标的，lat 和 lng 填 null（不要估算或编造，后续会自动补全）
- 上午 9:00-12:00、下午 14:00-18:00 安排主要活动，晚上安排美食
- 家庭出游节奏放慢，每天 3 个活动即可；独自/情侣游可以紧凑些（4 个）"""


async def route_agent_node(state: dict) -> dict:
    """路线详情节点 — 基于战略框架选择具体景点和排时间。

    输入：state["route_framework"], state["origin"], state["days"], state["crowd_type"]
    输出 → state["route_detail"]

    Phase 3: 从 DB 动态查询候选景点，替代硬编码列表。
    """
    llm = get_llm(
        temperature=0.5,
        streaming=False,
        request_timeout=12,
        max_tokens=4096,
        model_kwargs={"response_format": {"type": "json_object"}},
        reasoning_level="high",
        LYH_rejected_models=(state.get("LYH_planning") or {}).get("LYH_rejected_models", set()),
    )

    framework = state.get("route_framework", {})
    if not framework:
        return {"route_detail": _fallback_route(state), "error": "route_framework 为空"}

    # Phase 3: 从 DB 动态查询每个 area 的候选景点
    candidates_section = await _build_candidates_section(framework)

    # 用户兴趣节点（收藏+点击）
    user_id = state.get("user_id")
    user_interests_section = ""
    if user_id:
        user_interests_section = await _build_user_interests_section(user_id)

    # 用户指定必经点
    user_waypoints = state.get("user_waypoints", [])
    user_section = _build_user_waypoints_section(user_waypoints)

    # 换一换：上一版方案的地点避开列表
    avoid_section = _build_avoid_section(state.get("avoid_items"))

    prompt = ROUTE_AGENT_PROMPT.format(
        route_framework=json.dumps(framework, ensure_ascii=False),
        origin=state.get("origin", ""),
        days=state.get("days", 3),
        crowd_type={"solo": "独自旅行", "couple": "情侣出游",
                     "family": "家庭出游", "friends": "朋友结伴"}.get(
                         state.get("crowd_type", "solo"), "自由行"),
        candidates_section=candidates_section,
        user_interests_section=user_interests_section,
        user_waypoints_section=user_section,
        avoid_section=avoid_section,
    )
    from ai.LYH_planning import LYH_candidates_for_prompt, LYH_requirements_for_prompt
    LYH_context = state.get("LYH_planning") or {}
    if LYH_context.get("LYH_places"):
        prompt += LYH_requirements_for_prompt(LYH_context)
        prompt += LYH_candidates_for_prompt(
            LYH_context, state.get("plan_id", "C"),
            [str(LYH_day.get("area") or "") for LYH_day in framework.get("day_themes", [])],
        )

    try:
        response = await asyncio.wait_for(llm.ainvoke(prompt), timeout=120)
        content = response.content if hasattr(response, "content") else str(response)
        raw = str(content)
        cleaned = clean_json(raw)
        if cleaned:
            route_detail = json.loads(cleaned)
        else:
            raise ValueError("JSON extraction returned empty")
    except Exception as e:
        logger.error("[RouteAgent] LLM 调用失败: %s", e)
        route_detail = _fallback_route(state)

    return {"route_detail": route_detail}


def _fallback_route(state: dict) -> dict:
    """降级路线（当 LLM 不可用时）。"""
    days = state.get("days", 3)
    origin = state.get("origin", "")
    return {
        "transport": {
            "to": {"type": "高铁", "from": origin, "to": "潮汕站", "duration": "约2h", "cost": "¥150/人"},
            "return": {"type": "高铁", "from": "潮汕站", "to": origin, "duration": "约2h", "cost": "¥150/人"},
        },
        "days": [
            {
                "day": d + 1,
                "title": f"第{d+1}天 · 潮汕文化探索",
                "activities": [
                    {"time": "09:00", "name": "小公园骑楼群", "type": "scenery",
                     "lat": 23.357, "lng": 116.672, "description": "漫步百年商埠",
                     "duration": "2h", "reason": "标志性景点"},
                    {"time": "12:00", "name": "品尝牛肉火锅", "type": "food",
                     "lat": 23.358, "lng": 116.678, "description": "潮汕必吃美食",
                     "duration": "1.5h", "reason": "潮汕美食代表"},
                    {"time": "14:30", "name": "牌坊街", "type": "culture",
                     "lat": 23.665, "lng": 116.643, "description": "古城核心文化街",
                     "duration": "2h", "reason": "非遗文化集中地"},
                ],
            }
            for d in range(days)
        ],
    }


# ── Phase 3: 动态候选景点查询 ─────────────────────

async def _get_candidates_for_area(
    area: str,
    top_n: int = 15,
) -> list[dict]:
    """
    根据 route_framework 中的 area 字段，从数据库联合查询该区域的候选景点。

    匹配策略：
    1. 从 area 中提取城市名（汕头/潮州/揭阳/汕尾）
    2. 查询该城市的 heritages（非遗/景点坐标丰富）
    3. 查询该城市的 foods（含坐标的店铺）
    4. 按评分/浏览量排序，截取 top_n

    Args:
        area: 区域描述，如 "汕头老城区"、"南澳岛"、"潮州古城区"
        top_n: 返回候选数上限

    Returns:
        [{name, lat, lng, type, description, source}]
    """
    from database import async_session_factory
    from models.food import Food
    from models.heritage import Heritage
    from sqlalchemy import select, or_

    # 提取城市名
    city = _extract_city(area)

    candidates: list[dict] = []

    try:
        async with async_session_factory() as db:
            # 1. 查询 heritages（按城市 region 过滤）
            heritage_query = select(Heritage).where(
                Heritage.latitude.isnot(None),
                Heritage.longitude.isnot(None),
            )
            if city:
                heritage_query = heritage_query.where(
                    or_(
                        Heritage.region.contains(city),
                        Heritage.address.contains(city),
                        Heritage.name.contains(city),
                    )
                )
            heritage_rows = (await db.execute(
                heritage_query.order_by(Heritage.view_count.desc()).limit(top_n)
            )).scalars().all()

            for r in heritage_rows:
                candidates.append({
                    "name": r.name,
                    "lat": float(r.latitude),
                    "lng": float(r.longitude),
                    "type": "culture",
                    "description": f"{r.category}·{r.type}" + (f" — {r.description[:60]}" if r.description else ""),
                    "source": "heritages",
                })

            # 2. 查询 foods（只取有坐标的店铺类）
            food_query = select(Food).where(
                Food.latitude.isnot(None),
                Food.longitude.isnot(None),
            )
            if city:
                food_query = food_query.where(
                    or_(
                        Food.address.contains(city),
                        Food.name.contains(city),
                    )
                )
            food_rows = (await db.execute(
                food_query.order_by(Food.rating.desc(), Food.view_count.desc()).limit(
                    max(0, top_n - len(candidates))
                )
            )).scalars().all()

            for r in food_rows:
                candidates.append({
                    "name": r.name,
                    "lat": float(r.latitude),
                    "lng": float(r.longitude),
                    "type": "food",
                    "description": r.description[:80] if r.description else (
                        r.type == "shop" and "美食店铺" or "特色美食"
                    ),
                    "source": "foods",
                })

    except Exception as e:
        logger.warning("[RouteAgent] DB candidate query failed for area '%s': %s", area, e)
        # 返回空列表，LLM 会用自己的知识补充

    return candidates[:top_n]


def _extract_city(area: str) -> str:
    """从 area 描述中提取城市名。"""
    for city in ["汕头", "潮州", "揭阳", "汕尾", "南澳"]:
        if city in area:
            return city
    return "汕头"  # 默认


async def _build_candidates_section(framework: dict) -> str:
    """
    构建 prompt 中的"景点参考"动态部分。

    从 framework.day_themes 提取所有 area，去重后并行查询 DB，
    生成按区域分组的候选景点参考列表，最后追加全局 HARDCODED_GEO 坐标参考。
    """
    # 引入 HARDCODED_GEO 作为全局坐标参考（追加到候选列表末尾）
    from ai.route_enricher import HARDCODED_GEO

    day_themes = framework.get("day_themes", [])
    if not day_themes:
        return _fallback_candidates_section()

    # 提取所有 area 并去重
    areas = list(dict.fromkeys(
        dt.get("area", "") for dt in day_themes if dt.get("area")
    ))

    if not areas:
        return _fallback_candidates_section()

    # 并行查询所有 area
    results = await asyncio.gather(
        *[_get_candidates_for_area(area, top_n=10) for area in areas],
        return_exceptions=True,
    )

    # 构建 prompt 文本
    sections = ["## 景点参考（以下坐标来自数据库，必须使用这些坐标，不要估算或编造）"]
    seen_names = set()

    for area, result in zip(areas, results):
        if isinstance(result, Exception):
            logger.warning("[RouteAgent] Candidate query failed for %s: %s", area, result)
            continue
        if not result:
            continue

        sections.append(f"\n### {area}")
        for c in result:
            name = c["name"]
            if name in seen_names:
                continue
            seen_names.add(name)
            lat = c.get("lat", 0)
            lng = c.get("lng", 0)
            desc = c.get("description", "")[:60]
            sections.append(
                f"- {name} ({lat:.3f}, {lng:.3f}) — {desc}"
            )

    # 追加全局 HARDCODED_GEO 参考（去重）
    if HARDCODED_GEO:
        sections.append("\n### 全局坐标参考（潮汕知名地标，优先使用）")
        for name, (lat, lng) in HARDCODED_GEO.items():
            if name in seen_names:
                continue
            seen_names.add(name)
            sections.append(f"- {name} ({lat:.3f}, {lng:.3f})")

    if len(sections) == 1:
        return _fallback_candidates_section()

    return "\n".join(sections)


def _fallback_candidates_section() -> str:
    """回退的硬编码候选景点（当 DB 不可用时）。"""
    return """## 景点参考（必须使用以下坐标，不要估算或编造）
### 汕头
- 小公园骑楼群 (23.357, 116.672) — 百年商埠，南洋风情
- 南澳岛青澳湾 (23.450, 117.080) — 广东最美的海滩之一
- 礐石风景区 (23.340, 116.660) — 山海奇观，登高望远
- 陈慈黉故居 (23.420, 116.745) — 岭南第一侨宅
- 海滨长廊 (23.352, 116.685) — 汕头内海湾景观带
- 汕头老城 (23.357, 116.672)
- 人民广场 (23.358, 116.678)

### 潮州
- 广济桥 (23.665, 116.648) — 中国四大古桥之一
- 牌坊街 (23.665, 116.643) — 潮州古城核心，美食+非遗一条街
- 开元寺 (23.666, 116.644) — 唐代古刹，粤东第一丛林
- 韩文公祠 (23.667, 116.656) — 纪念韩愈，俯瞰韩江
- 龙湖古寨 (23.610, 116.690) — 千年古村落
- 潮州古城 (23.665, 116.643)

### 揭阳
- 揭阳学宫 (23.548, 116.370) — 岭南三大学宫之一
- 揭阳城隍庙 (23.547, 116.372) — 潮汕最大城隍庙

### 交通枢纽
- 潮汕站 (23.544, 116.583)
- 汕头站 (23.373, 116.720)
- 潮州站 (23.655, 116.630)
- 揭阳站 (23.548, 116.370)"""


# ── 用户兴趣节点 Prompt 构建 ─────────────────────

async def _build_user_interests_section(user_id: int) -> str:
    """构建用户兴趣节点 prompt 段。

    查询用户的收藏（美食/非遗）+ Top 2 点击（社区/民俗），
    注入 LLM prompt 以影响路线规划。
    """
    interests = await _query_user_interests(user_id)

    if not any([
        interests["favorited_foods"],
        interests["favorited_heritages"],
        interests["top_communities"],
        interests["top_folk_events"],
    ]):
        return ""

    lines = ["## ⭐ 用户兴趣节点（优先考虑纳入路线）"]
    lines.append("以下是根据用户收藏和浏览记录分析出的兴趣点，请在路线中优先安排这些内容：")

    # 收藏的美食
    if interests["favorited_foods"]:
        lines.append("\n### 🍜 收藏的美食（用户希望品尝）")
        for f in interests["favorited_foods"]:
            coord = ""
            if f.get("lat") and f.get("lng"):
                coord = f"（经度: {f['lng']:.6f}, 纬度: {f['lat']:.6f}）"
            lines.append(f"- ⭐ {f['name']}{coord}")
        lines.append("请尽量在每天的用餐推荐中包含这些美食店铺/菜品。")

    # 收藏的非遗
    if interests["favorited_heritages"]:
        lines.append("\n### 🎭 收藏的非遗（用户感兴趣的文化体验）")
        for h in interests["favorited_heritages"]:
            coord = ""
            if h.get("lat") and h.get("lng"):
                coord = f"（经度: {h['lng']:.6f}, 纬度: {h['lat']:.6f}）"
            lines.append(f"- ⭐ {h['name']}（{h.get('category', '')}·{h.get('type', '')}）{coord}")
        lines.append("请在行程安排中纳入这些非遗项目的体验或参观。")

    # Top 2 民俗活动
    if interests["top_folk_events"]:
        lines.append("\n### 🏮 感兴趣的民俗活动（按浏览次数排序）")
        for ev in interests["top_folk_events"]:
            coord = ""
            if ev.get("lat") and ev.get("lng"):
                coord = f"（经度: {ev['lng']:.6f}, 纬度: {ev['lat']:.6f}）"
            click_info = f"— 用户浏览 {ev.get('click_count', 1)} 次"
            lines.append(f"- {ev['name']}（{ev.get('event_type', '')}）{coord} {click_info}")
        lines.append("如行程时间匹配，请优先纳入这些民俗活动。")

    # Top 2 社区话题
    if interests["top_communities"]:
        lines.append("\n### 💬 感兴趣的社区话题（主题偏好参考）")
        for c in interests["top_communities"]:
            tags = "、".join(c.get("tags", [])) if c.get("tags") else ""
            tag_str = f" [标签: {tags}]" if tags else ""
            click_info = f"— 用户浏览 {c.get('click_count', 1)} 次"
            lines.append(f"- {c['title']}{tag_str} {click_info}")
        lines.append("这些话题反映了用户的兴趣方向，请在规划时融入相关主题元素（非具体地点）。")

    return "\n".join(lines)


async def _query_user_interests(user_id: int) -> dict:
    """从数据库查询用户的兴趣数据。

    返回: {favorited_foods, favorited_heritages, top_communities, top_folk_events}
    """
    from database import async_session_factory
    from models.favorite import UserFavorite
    from models.click_log import UserClickLog
    from models.food import Food
    from models.heritage import Heritage, FolkEvent
    from models.community import CommunityPost
    from sqlalchemy import select, and_

    result = {
        "favorited_foods": [],
        "favorited_heritages": [],
        "top_communities": [],
        "top_folk_events": [],
    }

    try:
        async with async_session_factory() as db:
            # 1. 收藏的美食（有坐标）
            food_rows = (await db.execute(
                select(UserFavorite, Food)
                .join(Food, UserFavorite.item_id == Food.id)
                .where(
                    UserFavorite.user_id == user_id,
                    UserFavorite.item_type == "food",
                    Food.latitude.isnot(None),
                    Food.longitude.isnot(None),
                )
            )).all()
            for fav, food in food_rows:
                result["favorited_foods"].append({
                    "id": food.id,
                    "name": food.name,
                    "lat": float(food.latitude),
                    "lng": float(food.longitude),
                })

            # 2. 收藏的非遗（有坐标）
            heritage_rows = (await db.execute(
                select(UserFavorite, Heritage)
                .join(Heritage, UserFavorite.item_id == Heritage.id)
                .where(
                    UserFavorite.user_id == user_id,
                    UserFavorite.item_type == "heritage",
                    Heritage.latitude.isnot(None),
                    Heritage.longitude.isnot(None),
                )
            )).all()
            for fav, h in heritage_rows:
                result["favorited_heritages"].append({
                    "id": h.id,
                    "name": h.name,
                    "lat": float(h.latitude),
                    "lng": float(h.longitude),
                    "category": h.category or "",
                    "type": h.type or "",
                })

            # 3. 社区帖子 Top 2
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
                result["top_communities"].append({
                    "id": post.id,
                    "title": post.title,
                    "tags": post.tags or [],
                    "click_count": click.click_count,
                })

            # 4. 民俗活动 Top 2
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
            for click, ev in event_rows:
                result["top_folk_events"].append({
                    "id": ev.id,
                    "name": ev.name,
                    "lat": float(ev.latitude) if ev.latitude else None,
                    "lng": float(ev.longitude) if ev.longitude else None,
                    "event_type": ev.event_type or "",
                    "click_count": click.click_count,
                })

    except Exception as e:
        logger.warning("[RouteAgent] User interests query failed for user %s: %s", user_id, e)
        # 返回空结果，不影响正常生成

    return result


# ── 换一换避开列表 Prompt 构建 ─────────────────────

def _build_avoid_section(avoid_items: list | None) -> str:
    """构建"换一换"避开列表的 prompt 段。

    avoid_items 为空时返回空字符串（不注入任何内容）。
    每项经 sanitize_user_input 清洗并截断至 50 字符。
    """
    if not avoid_items:
        return ""

    from utils.prompt_guard import sanitize_user_input
    from ai.prompts.trip import AVOID_SECTION_TMPL

    names = []
    for item in avoid_items[:40]:
        if not isinstance(item, str):
            continue
        name = sanitize_user_input(item, max_length=50).strip()
        if name:
            names.append(f"- {name}")

    if not names:
        return ""

    return AVOID_SECTION_TMPL.format(avoid_list="\n".join(names))


# ── 用户指定必经点 Prompt 构建 ─────────────────────

def _build_user_waypoints_section(waypoints: list[dict]) -> str:
    """构建用户指定必经点的 prompt 段。

    如果 waypoints 为空，返回空字符串（不注入任何内容）。
    每个 waypoint 格式：{name, lng, lat, reason?}

    强约束版本：要求 AI 将必经节点分配到具体日期，并在 route_geo 中包含它们。
    """
    if not waypoints:
        return ""

    lines = []
    for wp in waypoints:
        if not isinstance(wp, dict):
            continue
        line = f"- **{wp['name']}**（经度: {wp['lng']:.6f}, 纬度: {wp['lat']:.6f}）"
        reason = wp.get("reason") if isinstance(wp, dict) else None
        if reason:
            line += f" — 用户说明：{reason}"
        lines.append(line)

    return f"""
## 🚨 用户指定必经点（不可跳过，每条路线必须覆盖）

以下地点是用户在地图上手动搜索并激活的"一定要去"的地点。
这些不是建议，而是**强制要求**——每一条路线方案都必须经过这些节点。

{chr(10).join(lines)}

### 硬性要求
1. **每条路线（方案A/B/C）都必须包含所有必经点**，不能因为主题不同而跳过
2. **将必经点合理分配到每天的行程中**，每天至少覆盖一个必经点
3. **在 activities 中使用上述精确坐标**（不要估算或替换为其他地点）
4. **如果必经点与当天主题不匹配**（如美食主题日出现非遗点），可以作为顺路参观安排
5. **路线顺序必须合理**：按地理位置就近排列，避免来回折返
"""

