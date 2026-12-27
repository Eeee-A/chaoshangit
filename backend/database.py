"""
数据库 — SQLAlchemy async engine + session 依赖注入。
"""
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, async_sessionmaker
from sqlalchemy.orm import DeclarativeBase

from config import get_settings

settings = get_settings()

engine = create_async_engine(
    settings.database_url,
    pool_size=settings.DB_POOL_SIZE,
    pool_recycle=3600,  # 替代 pool_pre_ping, 避免 aiomysql ping(reconnect=True) 兼容性问题
    echo=settings.DB_ECHO,
)

async_session_factory = async_sessionmaker(
    engine,
    class_=AsyncSession,
    expire_on_commit=True,  # commit 后清除 identity map，避免跨请求对象缓存
)


class Base(DeclarativeBase):
    pass


async def get_db():
    """FastAPI 依赖注入 — 为每个请求提供独立会话。"""
    async with async_session_factory() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
        finally:
            await session.close()
