"""
Agent 调度器 — 接收 IntentRouter 结果 → 调用对应 Agent → 包装为 SSE 事件流。

SSE 事件类型说明：
  - thinking:    AI 正在思考（前端展示加载动画 + label 文本）
  - ask:         多轮追问（前端展示选项按钮）
  - token:       流式文本 token（前端打字机效果逐字追加）
  - trip_card:   单张行程方案卡片（渐进式输出，每完成一套即刻发送）
  - food_card:   美食推荐卡片组
  - done:        本轮对话完成
  - error:       错误信息
"""
import json
import logging
import traceback
from datetime import datetime
from typing import AsyncGenerator

logger = logging.getLogger(__name__)

from ai.intent_router import route_intent, clear_session
from ai.trip_agent import generate_trip_plans_stream
from ai.food_recommend import recommend_foods
from ai.cs_agent import chat_stream as cs_chat_stream
from database import async_session_factory
from models.chat import ChatMessage

from ai.prompts import sse_event


def _safe_json_parse(value) -> list:
    """安全解析 JSON 字段（aiomysql 返回的可能是字符串而非已解析的 list）。"""
    if value is None:
        return []
    if isinstance(value, list):
        return value
    if isinstance(value, str):
        try:
            parsed = json.loads(value)
            return parsed if isinstance(parsed, list) else []
        except (json.JSONDecodeError, TypeError):
            return []
    return []


async def _persist_message(session_id: str, role: str, content: str, user_id: int | None = None):
    """写入一条消息到 chat_messages 并更新 chat_sessions。

    匿名用户（user_id=None）不持久化，聊天记录仅保留在浏览器 localStorage。
    跨用户会话冲突检测：session 已归属其他用户时拒绝写入。
    """
    if not content or not session_id:
        return
    if user_id is None:
        return  # 匿名用户不写数据库
    from models.session import ChatSession
    from sqlalchemy import select
    async with async_session_factory() as db:
        # 先检查会话所有权，防止跨用户写入
        session_row = (await db.execute(
            select(ChatSession).where(ChatSession.session_id == session_id)
        )).scalar()
        if session_row is not None and session_row.user_id is not None \
                and session_row.user_id != user_id:
            logger.warning(
                "[AgentDispatcher] 拒绝跨用户消息持久化 session=%s owner=%d caller=%d",
                session_id, session_row.user_id, user_id,
            )
            return
        db.add(ChatMessage(session_id=session_id, role=role, content=content, user_id=user_id))
        # 确保 chat_sessions 行存在
        if not session_row:
            db.add(ChatSession(
                session_id=session_id,
                user_id=user_id,
                title=content[:30] if role == 'user' else '新对话',
                status='active',
            ))
        else:
            session_row.updated_at = datetime.now()
            if user_id is not None and session_row.user_id is None:
                session_row.user_id = user_id
        await db.commit()


async def chat_pipeline(session_id: str, user_message: str, user_id: int | None = None,
                        LYH_tag_preferences: dict | None = None, LYH_signal_count: int = 0) -> AsyncGenerator[str, None]:
    """统一 AI 聊天管线 — SSE 事件流生成器。

    Usage in FastAPI router:
        return StreamingResponse(
            chat_pipeline(session_id, message),
            media_type="text/event-stream",
        )
    """
    # Step 1: 意图识别
    intent_result = await route_intent(session_id, user_message, user_id)

    # Step 2: 如果参数不全 → 追问
    if intent_result.missing_params:
        follow_up = intent_result.follow_up_question or ''
        yield sse_event(
            "ask",
            question=follow_up,
            options=intent_result.quick_options,
            intent=intent_result.intent,
            intents=intent_result.intents,
        )
        # Persist ask exchange
        await _persist_message(session_id, 'user', user_message, user_id)
        await _persist_message(session_id, 'assistant', follow_up, user_id)
        yield sse_event(
            "done",
            session_id=session_id,
            intent=intent_result.intent,
            intents=intent_result.intents,
        )
        return

    # Step 3: 参数齐全 → 分发到对应 Agent
    intent = intent_result.intent
    params = intent_result.extracted_params
    # 防御：确保 params 始终为 dict
    if not isinstance(params, dict):
        params = {}

    if intent == "trip":
        # === 行程规划：流式开场白 + 渐进式卡片输出 ===
        try:
            async for event_str in generate_trip_plans_stream(
                {**params, "user_id": user_id, "LYH_brief": params.get("LYH_brief") or user_message[:1200],
                 "LYH_tag_preferences": LYH_tag_preferences, "LYH_signal_count": LYH_signal_count},
                interest_hints=intent_result.interest_hints,
            ):
                yield event_str
        except Exception as e:
            yield sse_event("error", message=f"行程规划失败: {str(e)}")

    elif intent == "food":
        yield sse_event("thinking", label="正在为您寻找最合适的美食...")
        result = None
        try:
            from database import engine
            from sqlalchemy import text

            # 使用 engine.connect() 绕过 Session，直接获取底层连接，彻底避免 aiomysql 游标问题
            async with engine.connect() as conn:
                raw = await conn.execute(
                    text("SELECT id, name, type, price_range, tags, image_url "
                         "FROM foods WHERE is_recommended = 1 LIMIT 50")
                )
                rows_raw = raw.fetchall()
                foods_list = [
                    {
                        "food_id": int(r[0]),
                        "name": str(r[1] or ""),
                        "type": str(r[2] or ""),
                        "category_name": "",
                        "price_range": str(r[3] or ""),
                        "tags": _safe_json_parse(r[4]),
                        "image_url": str(r[5] or ""),
                    }
                    for r in rows_raw
                ]

            result = await recommend_foods(
                params.get("preference", user_message),
                foods_list,
            )
            # 属性映射：food_id → id, 加上 image_url
            enriched = []
            for r in result.get("recommendations", []):
                fid = r.get("food_id")
                match = next((f for f in foods_list if f["food_id"] == fid), None)
                enriched.append({
                    **r,
                    "id": fid,
                    "image_url": match.get("image_url", "") if match else "",
                })
            yield sse_event("food_card", items=enriched, summary=result.get("summary", ""))
        except Exception as e:
            logger.error("美食推荐失败: %s\n%s", e, traceback.format_exc())
            # 推荐链失败（典型场景："介绍型"美食问题 LLM 不按 JSON 输出）
            # → 降级为 RAG 文字介绍，不把解析错误暴露给用户
            async for event_str in cs_chat_stream(session_id, user_message,
                                                  needs_search=intent_result.needs_search,
                                                  user_id=user_id):
                yield event_str

        # 持久化消息（独立 try，不影响主流程）
        if result is not None:
            try:
                await _persist_message(session_id, 'user', user_message, user_id)
                # 格式化为人类可读文本落库（非 JSON），否则历史消息会显示原始 JSON
                lines = [result.get("summary", "")]
                for i, r in enumerate(result.get("recommendations", []), 1):
                    stars = "★" * max(1, min(5, int(round(r.get("score", 0.7) * 5))))
                    lines.append(f"{i}. {r.get('name', '')} — {r.get('reason', '')}（{stars}）")
                text_content = "\n".join(lines)
                await _persist_message(session_id, 'assistant', text_content, user_id)
            except Exception as e:
                logger.warning("美食推荐消息持久化失败: %s", e)

    elif intent == "heritage":
        yield sse_event("thinking", label="正在查阅非遗资料...")
        # heritage 复用 cs_agent 的 RAG 流式
        async for event_str in cs_chat_stream(session_id, user_message,
                                              needs_search=intent_result.needs_search,
                                              user_id=user_id):
            yield event_str

    elif intent == "festival":
        yield sse_event("thinking", label="正在查阅民俗节庆资料...")
        # festival 复用 cs_agent 的 RAG 流式
        async for event_str in cs_chat_stream(session_id, user_message,
                                              needs_search=intent_result.needs_search,
                                              user_id=user_id):
            yield event_str

    else:  # chat
        yield sse_event("thinking", label="冲泡中...")
        async for event_str in cs_chat_stream(session_id, user_message,
                                              needs_search=intent_result.needs_search,
                                              user_id=user_id):
            yield event_str

    # Step 4: 完成信号（含多意图列表）
    yield sse_event(
        "done",
        session_id=session_id,
        intent=intent,
        intents=intent_result.intents,
    )


async def start_new_session(session_id: str):
    """开始新会话，清除多轮状态。"""
    await clear_session(session_id)
