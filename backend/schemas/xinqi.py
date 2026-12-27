"""
新溪街道特色点位 Pydantic Schemas。
"""
from datetime import datetime
from pydantic import BaseModel, Field


class XinqiSpotOut(BaseModel):
    id: int
    name: str
    category: str
    description: str | None = ""
    image_url: str | None = ""
    address: str | None = ""
    sort_order: int = 0
    view_count: int = 0
    created_at: datetime | None = None

    model_config = {"from_attributes": True}


class XinqiSpotListParams(BaseModel):
    category: str | None = Field(default=None, description="分类筛选")
