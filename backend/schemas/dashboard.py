"""数据大屏模块 Schema — 天气 + 图表聚合数据。"""
from datetime import datetime
from typing import Optional

from pydantic import BaseModel


class WeatherOut(BaseModel):
    id: int
    region: str
    temperature: float
    humidity: int
    weather_desc: str
    wind_level: int = 0
    record_time: datetime
    created_at: Optional[datetime] = None

    model_config = {"from_attributes": True}


class WeatherQuery(BaseModel):
    region: Optional[str] = None
    limit: int = 24  # 最近 N 条记录


class WeatherGeoOut(BaseModel):
    """按坐标查询的天气结果（返回最近城市天气）。"""
    region: str
    city: str
    temperature: float
    humidity: int
    weather_desc: str
    wind_level: int = 0
    distance_km: float = 0.0
    record_time: Optional[datetime] = None


class WeatherRouteOut(BaseModel):
    """路线天气摘要。"""
    waypoints: list[dict] = []  # [{lat, lng, city, weather}]
    summary: str = ""


# ── 图表聚合数据 Schema ──

class CategoryStat(BaseModel):
    """通用分类统计（地域/等级/类型）。"""
    name: str
    count: int


class FoodTypeStat(BaseModel):
    """美食类型统计（dish / shop）。"""
    type: str
    count: int


class DailyTrend(BaseModel):
    """单日活跃趋势。"""
    date: str
    posts: int = 0
    chats: int = 0


class TopItem(BaseModel):
    """热门条目。"""
    name: str
    view_count: int


class DashboardOverview(BaseModel):
    """数据大屏概览"""
    # 原有字段
    total_users: int = 0
    total_foods: int = 0
    total_heritages: int = 0
    total_posts: int = 0
    today_chats: int = 0
    total_events: int = 0
    active_users_today: int = 0
    hot_regions: list[dict] = []

    # 平台资源盘点
    foods_by_type: list[FoodTypeStat] = []
    foods_by_category: list[CategoryStat] = []
    heritages_by_region: list[CategoryStat] = []
    heritages_by_level: list[CategoryStat] = []
    heritages_by_type: list[CategoryStat] = []

    # 实时动态
    activity_7d: list[DailyTrend] = []

    # 热门排行
    top_foods: list[TopItem] = []
    top_heritages: list[TopItem] = []
