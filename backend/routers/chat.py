"""
对话历史路由 — 会话列表 / 消息记录查询。
实际 AI 聊天由 routers/ai.py (SSE 流式) 处理。
"""
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select, func, desc, and_
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db
from models.chat import ChatMessage
from models.user import User
from schemas.chat import (
    ChatMessageOut, ChatSessionOut, ChatHistoryParams,
)
from utils.dependencies import get_optional_user
from utils.response import success, paginated

router = APIRouter(prefix="/chat", tags=["对话历史"])


@router.get("/history")
async def list_chat_history(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    user: User | None = Depends(get_optional_user),
):
    """获取当前用户的会话列表 — 单次查询获取首尾消息，避免 N+1。"""
    if user is None:
        return paginated([], 0, page, page_size)

    # ── 1. 获取 session 元信息（聚合查询，按 user_id 过滤） ──
    meta_subq = (
        select(
            ChatMessage.session_id,
            func.max(ChatMessage.created_at).label("updated_at"),
            func.count(ChatMessage.id).label("message_count"),
        )
        .where(ChatMessage.user_id == user.id)
        .group_by(ChatMessage.session_id)
        .subquery()
    )

    meta_q = (
        select(
            meta_subq.c.session_id,
            meta_subq.c.updated_at,
            meta_subq.c.message_count,
        )
        .order_by(desc(meta_subq.c.updated_at))
    )

    offset = (page - 1) * page_size
    meta_q = meta_q.offset(offset).limit(page_size)

    meta_rows = (await db.execute(meta_q)).all()
    if not meta_rows:
        return paginated([], 0, page, page_size)

    session_ids = [row.session_id for row in meta_rows]

    # ── 2. 批量获取所有 session 的首条用户消息 ──
    # MySQL 5.7 不支持窗口函数，改用 MIN(id) 两段式（id 自增即插入顺序）
    first_ids = (await db.execute(
        select(func.min(ChatMessage.id))
        .where(
            and_(
                ChatMessage.session_id.in_(session_ids),
                ChatMessage.role == "user",
            )
        )
        .group_by(ChatMessage.session_id)
    )).scalars().all()

    first_map = {}
    if first_ids:
        first_rows = (await db.execute(
            select(ChatMessage.session_id, ChatMessage.content)
            .where(ChatMessage.id.in_(first_ids))
        )).all()
        first_map = {row.session_id: row.content for row in first_rows}

    # ── 3. 批量获取所有 session 的最后一条消息 ──
    last_ids = (await db.execute(
        select(func.max(ChatMessage.id))
        .where(ChatMessage.session_id.in_(session_ids))
        .group_by(ChatMessage.session_id)
    )).scalars().all()

    last_map = {}
    if last_ids:
        last_rows = (await db.execute(
            select(ChatMessage.session_id, ChatMessage.content)
            .where(ChatMessage.id.in_(last_ids))
        )).all()
        last_map = {row.session_id: row.content for row in last_rows}

    # ── 4. 组装结果 ──
    items = []
    for row in meta_rows:
        first_content = first_map.get(row.session_id, "")
        items.append(ChatSessionOut(
            session_id=row.session_id,
            title=first_content[:30] if first_content else "新会话",
            last_message=last_map.get(row.session_id, "")[:50],
            message_count=row.message_count,
            updated_at=row.updated_at,
        ).model_dump())

    return paginated(items, len(items), page, page_size)


@router.get("/history/{session_id}")
async def get_chat_session(
    session_id: str,
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
    user: User | None = Depends(get_optional_user),
):
    """获取某个会话的完整消息记录（分页）。匿名用户返回空。"""
    if user is None:
        return paginated([], 0, page, page_size)

    q = (
        select(ChatMessage)
        .where(
            ChatMessage.session_id == session_id,
            ChatMessage.user_id == user.id,
        )
        .order_by(ChatMessage.created_at.asc())
    )
    offset = (page - 1) * page_size
    q = q.offset(offset).limit(page_size)

    rows = (await db.execute(q)).scalars().all()
    count = len(rows)
    items = [ChatMessageOut.model_validate(r).model_dump() for r in rows]

    return paginated(items, count, page, page_size)
