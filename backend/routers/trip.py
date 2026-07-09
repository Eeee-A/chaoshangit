"""
行程规划路由 — 创建/查看/删除行程，AI 生成行程内容。
"""
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select, func, desc
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db
from models.trip import TripPlan
from models.user import User
from schemas.trip import TripPlanCreate, TripPlanOut, TripPlanListParams
from utils.response import success, paginated
from utils.dependencies import get_current_user

router = APIRouter(prefix="/trip", tags=["行程规划"])


@router.post("/plan")
async def create_trip_plan(
    req: TripPlanCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """创建行程计划并调用 AI 生成行程内容。"""
    # 创建行程记录
    plan = TripPlan(
        user_id=current_user.id,
        title=req.title,
        days=req.days,
        crowd_type=req.crowd_type,
        preferences=req.preferences,
        status="generating",
    )
    db.add(plan)
    await db.flush()

    # --- AI 行程生成 ---
    try:
        from ai.trip_agent import generate_three_plans
        print(f"[Trip] Generating plans for: origin={req.origin}, days={req.days}, "
              f"crowd={req.crowd_type}, interests={req.preferences}, budget={req.budget}")
        plans = await generate_three_plans({
            "origin": req.origin,
            "days": req.days,
            "crowd_type": req.crowd_type,
            "interests": req.preferences if req.preferences else [],
            "budget": req.budget,
        })
        print(f"[Trip] Generated {len(plans)} plans")
        plan.plan_content = {"plans": plans, "crowd_type": req.crowd_type, "origin": req.origin}
        plan.status = "generated"
    except Exception as e:
        import traceback
        print(f"[Trip] AI generation failed, falling back to template: {e}")
        traceback.print_exc()
        plan.plan_content = _generate_plan(req.days, req.preferences, req.crowd_type)
        plan.status = "generated"
    await db.flush()

    return success(TripPlanOut.model_validate(plan).model_dump())


@router.get("/plans")
async def list_trip_plans(
    current_user: User = Depends(get_current_user),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    status: str | None = None,
    db: AsyncSession = Depends(get_db),
):
    """获取用户的行程计划列表。"""
    q = select(TripPlan).where(TripPlan.user_id == current_user.id)
    count_q = select(func.count(TripPlan.id)).where(TripPlan.user_id == current_user.id)

    if status:
        q = q.where(TripPlan.status == status)
        count_q = count_q.where(TripPlan.status == status)

    q = q.order_by(desc(TripPlan.created_at))
    offset = (page - 1) * page_size
    q = q.offset(offset).limit(page_size)

    total = (await db.execute(count_q)).scalar()
    rows = (await db.execute(q)).scalars().all()
    items = [TripPlanOut.model_validate(r).model_dump() for r in rows]

    return paginated(items, total, page, page_size)


@router.get("/plans/{plan_id}")
async def get_trip_plan(
    plan_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """获取单个行程详情。"""
    plan = (await db.execute(
        select(TripPlan).where(TripPlan.id == plan_id, TripPlan.user_id == current_user.id)
    )).scalar()
    if not plan:
        raise HTTPException(status_code=404, detail="行程不存在")
    return success(TripPlanOut.model_validate(plan).model_dump())


@router.delete("/plans/{plan_id}")
async def delete_trip_plan(
    plan_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """删除行程计划。"""
    plan = (await db.execute(
        select(TripPlan).where(TripPlan.id == plan_id, TripPlan.user_id == current_user.id)
    )).scalar()
    if not plan:
        raise HTTPException(status_code=404, detail="行程不存在")
    await db.delete(plan)
    await db.flush()
    return success(message="行程已删除")


# --- 占位行程生成 ---
def _generate_plan(days: int, preferences: list[str], crowd_type: str) -> dict:
    """生成模拟行程（后续接入 LangChain Agent）。"""
    prefs = preferences if preferences else ["美食", "非遗"]
    crowd_label = {"solo": "独自旅行", "couple": "情侣出游", "family": "家庭出游", "friends": "朋友结伴"}

    day_plans = []
    template_days = [
        {
            "day": 1,
            "title": "汕头老城 · 美食初探",
            "spots": [
                {"name": "小公园骑楼群", "type": "景点", "duration": "1.5小时", "tip": "拍摄骑楼建筑最佳时间在上午"},
                {"name": "八合里海记牛肉火锅", "type": "美食", "duration": "1小时", "tip": "吊龙和匙柄是必点"},
                {"name": "西堤公园", "type": "景点", "duration": "1小时", "tip": "傍晚看日落位置绝佳"},
            ],
        },
        {
            "day": 2,
            "title": "潮州古城 · 非遗之旅",
            "spots": [
                {"name": "广济桥（湘子桥）", "type": "景点", "duration": "1.5小时", "tip": "中国四大古桥之一"},
                {"name": "潮州工夫茶体验馆", "type": "体验", "duration": "1.5小时", "tip": "学习二十一式冲泡法"},
                {"name": "牌坊街", "type": "街区", "duration": "2小时", "tip": "品尝地道小吃：蚝烙、鸭母捻"},
            ],
        },
        {
            "day": 3,
            "title": "南澳岛 · 海岛风光",
            "spots": [
                {"name": "青澳湾", "type": "景点", "duration": "2小时", "tip": "广东最美的海湾之一"},
                {"name": "南澳总兵府", "type": "历史", "duration": "1小时", "tip": "明清海防重地"},
                {"name": "海鲜大排档", "type": "美食", "duration": "1.5小时", "tip": "现捞现做，推荐海胆炒饭"},
            ],
        },
    ]

    for i in range(min(days, len(template_days))):
        day_plans.append(template_days[i])

    # 如果天数超过模板，补充
    for i in range(len(template_days), days):
        day_plans.append({
            "day": i + 1,
            "title": f"第{i + 1}天 · 自由探索",
            "spots": [
                {"name": "自由安排", "type": "灵活", "duration": "全天", "tip": "根据个人兴趣探索"},
            ],
        })

    return {
        "days": day_plans,
        "crowd_label": crowd_label.get(crowd_type, "自由行"),
        "preferences": prefs,
        "tips": [
            "潮汕地区秋冬季节（10月-次年4月）是最佳旅游时间",
            "牛肉火锅建议午餐去，牛肉最新鲜",
            "部分非遗体验项目需提前预约",
        ],
    }
