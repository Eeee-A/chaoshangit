"""
用户点击追踪 — 记录用户对社区帖子和民俗活动的浏览行为。
用于行程规划时按点击次数排序取 Top N。
"""
from datetime import datetime

from sqlalchemy import String, DateTime, Integer, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from database import Base


class UserClickLog(Base):
    __tablename__ = "user_click_logs"
    __table_args__ = (
        UniqueConstraint("user_id", "item_type", "item_id", name="uq_user_click"),
        {"mysql_engine": "InnoDB", "mysql_charset": "utf8mb4"},
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    item_type: Mapped[str] = mapped_column(String(20), nullable=False)  # "community" | "folk_event"
    item_id: Mapped[int] = mapped_column(Integer, nullable=False)
    click_count: Mapped[int] = mapped_column(Integer, default=1)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), onupdate=func.now()
    )
