"""
系统配置表 — 存储可动态修改的配置项（非敏感设置）。
API 密钥等敏感信息仅通过 .env 环境变量管理，不在此表中暴露。
"""
from sqlalchemy import String, Integer, Text
from sqlalchemy.orm import Mapped, mapped_column

from database import Base


class SystemConfig(Base):
    __tablename__ = "system_configs"
    __table_args__ = {"mysql_engine": "InnoDB", "mysql_charset": "utf8mb4"}

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    key: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    value: Mapped[str] = mapped_column(Text, nullable=False, default="")
