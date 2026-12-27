"""
新溪街道特色点位模型。
"""
from sqlalchemy import Column, Integer, String, Text, DateTime, func
from database import Base


class XinqiSpot(Base):
    __tablename__ = "xinqi_spots"

    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String(100), nullable=False, comment="点位名称")
    category = Column(String(50), nullable=False, default="", comment="分类标签")
    description = Column(Text, comment="详细介绍")
    image_url = Column(String(500), default="", comment="封面图")
    address = Column(String(255), default="", comment="地址")
    sort_order = Column(Integer, default=0, comment="排序")
    view_count = Column(Integer, default=0, comment="浏览次数")
    created_at = Column(DateTime, server_default=func.now(), comment="创建时间")
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now(), comment="更新时间")
