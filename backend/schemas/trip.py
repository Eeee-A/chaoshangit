"""行程规划模块 Schema。"""
from datetime import datetime
from typing import Optional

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
    preferences: dict
    plan_content: Optional[dict] = None
    status: str = "generated"
    created_at: Optional[datetime] = None

    model_config = {"from_attributes": True}


class TripPlanListParams(BaseModel):
    page: int = 1
    page_size: int = 20
    status: Optional[str] = None
