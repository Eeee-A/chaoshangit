"""行程规划模块 Schema。"""
from datetime import datetime
from typing import Optional, Any

from pydantic import BaseModel, Field


class TripPlanCreate(BaseModel):
    title: str = Field(min_length=1, max_length=100)
    days: int = Field(ge=1, le=30)
    crowd_type: str = Field(default="solo")  # solo/couple/family/friends
    preferences: list[str] = []  # ["美食", "非遗", "自然风光"]
    origin: str = Field(default="广州")  # 出发城市
    budget: str = Field(default="mid")  # low/mid/high


class TripPlanOut(BaseModel):
    id: int
    user_id: int
    title: str
    days: int
    crowd_type: str
    preferences: Any = {}  # list or dict — JSON column stores both
    plan_content: Optional[dict] = None
    status: str = "generated"
    created_at: Optional[datetime] = None

    model_config = {"from_attributes": True}


class TripPlanImport(BaseModel):
    """导入已生成的行程计划（含富化数据），不调用 AI。"""
    title: str = Field(min_length=1, max_length=100)
    days: int = Field(ge=1, le=30)
    crowd_type: str = Field(default="solo")
    preferences: list[str] = []
    plan_content: dict  # 完整 plan JSON（含 enrichment + route_geo）


class TripPlanStreamRequest(BaseModel):
    """SSE 流式行程生成请求 — 无需 title，直接传递参数给 AI。"""
    origin: str = Field(default="广州")
    days: int = Field(ge=1, le=30, default=3)
    crowd_type: str = Field(default="solo")  # solo/couple/family/friends
    preferences: list[str] = []  # ["美食", "非遗", "自然风光"]
    budget: str = Field(default="mid")  # low/mid/high
    user_waypoints: list[dict] = []  # [{name, lng, lat, reason}]


class TripPlanRegenerateRequest(TripPlanStreamRequest):
    """单套方案"换一换"请求 — 保持主题不变，避开上一版地点重新生成。"""
    plan_id: str = Field(pattern="^[ABC]$")
    avoid_items: list[str] = Field(default=[], max_length=40)  # 上一版的景点/餐厅/酒店名


class TripPlanListParams(BaseModel):
    page: int = 1
    page_size: int = 20
    status: Optional[str] = None


class RefineScope(BaseModel):
    """调整范围 — 限定只修改某一天或某个活动。"""
    day: Optional[int] = Field(default=None, ge=1, le=30)
    activity_name: Optional[str] = Field(default=None, max_length=100)


class RefineConstraints(BaseModel):
    """调整参数 — 结构化微调字段（均可选，只传变化项）。"""
    days: Optional[int] = Field(default=None, ge=1, le=14)
    budget: Optional[str] = None  # low/mid/high
    crowd_type: Optional[str] = None
    preferences: Optional[list[str]] = None


class TripPlanRefineRequest(BaseModel):
    """行程方案调整请求 — 用户对已生成方案提出修改意见。"""
    plan: dict  # 原始 plan 对象（含 plan_id/enrichment/route_geo）
    request: str = Field(min_length=1, max_length=500)  # 用户修改要求
    scope: Optional[RefineScope] = None  # 限定调整范围（某天/某活动）
    constraints: Optional[RefineConstraints] = None  # 结构化参数微调


class TripPlanDraftCreate(BaseModel):
    """AI 生成完成时自动保存 — 含完整方案内容。"""
    title: str = Field(min_length=1, max_length=100)
    days: int = Field(ge=1, le=30)
    crowd_type: str = Field(default="solo")
    preferences: list[str] = []
    plan_content: dict  # 完整方案内容（与 importPlan 相同）


class TripPlanUpdate(BaseModel):
    """更新已有行程（草稿升级为正式方案等）。"""
    title: Optional[str] = Field(default=None, min_length=1, max_length=100)
    plan_content: Optional[dict] = None
    status: Optional[str] = None


class TripSendEmailRequest(BaseModel):
    """发送行程到邮箱请求。"""
    plan_content: dict                                    # 行程数据（前端当前展示的方案）
    map_image_base64: Optional[str] = None                # 地图 Canvas base64 截图
