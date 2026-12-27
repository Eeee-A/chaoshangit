from datetime import datetime

from sqlalchemy import String, DateTime, Integer, DECIMAL, Numeric, func
from sqlalchemy.orm import Mapped, mapped_column

from database import Base


class WeatherRecord(Base):
    __tablename__ = "weather_records"
    __table_args__ = {"mysql_engine": "InnoDB", "mysql_charset": "utf8mb4"}

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    region: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    temperature: Mapped[float] = mapped_column(DECIMAL(5, 1), nullable=False)
    humidity: Mapped[int] = mapped_column(Integer, nullable=False)
    weather_desc: Mapped[str] = mapped_column(String(50), nullable=False)
    wind_level: Mapped[int] = mapped_column(Integer, default=0)
    record_time: Mapped[datetime] = mapped_column(DateTime, nullable=False, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
