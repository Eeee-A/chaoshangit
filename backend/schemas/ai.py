"""统一 AI 聊天接口 Schema。"""
from typing import Optional
from pydantic import BaseModel, Field


class ChatAIRequest(BaseModel):
    message: str = Field(min_length=1, max_length=2000)
    session_id: Optional[str] = None
    LYH_tag_preferences: dict[str, float] = Field(default_factory=dict, max_length=8)
    LYH_signal_count: int = Field(default=0, ge=0, le=200)
