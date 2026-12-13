"""
智能客服 RAG Agent — LangChain 检索增强生成 + SSE 流式输出。

流程：
1. FAISS 向量检索 Top-3 相关知识（带相关性门控：score <= RAG_SCORE_THRESHOLD 才注入）
2. 命中知识 → RAG prompt；未命中 → 纯聊天 prompt（不硬塞知识库内容）
3. 知识库未命中且意图路由判定需要实时信息 → 启用智谱内置 web_search 联网检索
4. LLM 流式生成 → SSE 逐 token 返回前端
"""
import json
import asyncio
import logging
from typing import AsyncGenerator
from fastapi.responses import StreamingResponse

from langchain_core.prompts import ChatPromptTemplate, MessagesPlaceholder
from langchain_core.runnables.history import RunnableWithMessageHistory
from langchain_core.chat_history import BaseChatMessageHistory
from langchain_core.messages import HumanMessage, AIMessage

from ai.llm import get_llm
from ai.vector_store import load_knowledge_base
from ai.prompts import CHAT_SYSTEM_PROMPT, CHAT_SYSTEM_PROMPT_PLAIN, MarkdownStreamFilter, strip_markdown
from config import get_settings
from database import async_session_factory
from models.chat import ChatMessage

logger = logging.getLogger(__name__)

# === 全局单例 ===
_vector_store = None
_vector_store_failed = False


def _get_vector_store():
    global _vector_store, _vector_store_failed
    if _vector_store is None and not _vector_store_failed:
        try:
            _vector_store = load_knowledge_base()
            if _vector_store is None:
                _vector_store_failed = True
                logger.warning("[AI] 向量知识库不可用，使用纯 LLM 模式（无 RAG）")
            else:
                logger.info("[AI] FAISS 知识库加载完成")
        except Exception as e:
            _vector_store_failed = True
            logger.warning("[AI] 向量知识库加载失败，将使用纯 LLM 模式（无 RAG）: %s", e)
    return _vector_store


# === DBChatMessageHistory — DB 持久化对话历史 ===

class DBChatMessageHistory(BaseChatMessageHistory):
    """数据库持久化的对话历史（兼容 LangChain BaseChatMessageHistory 接口）。

    消息存储在 chat_messages 表中，按 created_at 排序。
    自动 trim 到 40 条（20 轮对话）。
    """

    def __init__(self, session_id: str, user_id: int | None = None):
        self.session_id = session_id
        self.user_id = user_id
        self._cached_messages: list | None = None
        self._dirty = False

    @property
    def messages(self):
        # LangChain 在运行时同步访问，依赖 _load_messages 预先加载
        if self._cached_messages is None:
            # 同步降级：返回空列表（首次调用前应通过 async init 加载）
            return []
        return self._cached_messages

    async def _load_messages(self):
        """异步从 DB 加载消息历史。按 user_id 隔离，防止跨用户上下文泄露。"""
        from sqlalchemy import select
        async with async_session_factory() as db:
            stmt = select(ChatMessage).where(
                ChatMessage.session_id == self.session_id
            )
            # 登录用户只加载自己的消息，防止加载其他用户的对话上下文
            if self.user_id is not None:
                stmt = stmt.where(ChatMessage.user_id == self.user_id)
            result = await db.execute(
                stmt.order_by(ChatMessage.created_at.asc())
            )
            rows = result.scalars().all()
            msgs = []
            for r in rows:
                if r.role == 'user':
                    msgs.append(HumanMessage(content=r.content))
                elif r.role == 'assistant':
                    msgs.append(AIMessage(content=r.content))
            self._cached_messages = msgs[-40:]  # trim 到最近 20 轮

    def add_messages(self, messages):
        """同步写入（LangChain 接口要求）— 异步写入通过 _persist_messages 延迟执行。"""
        if self._cached_messages is None:
            self._cached_messages = []
        self._cached_messages.extend(messages)
        # 只保留最近 40 条
        if len(self._cached_messages) > 40:
            self._cached_messages = self._cached_messages[-40:]
        # 标记需要持久化
        self._dirty = True

    async def _persist_messages(self):
        """将缓存的消息异步持久化到 DB。匿名用户跳过。按 user_id 隔离写入。"""
        if not hasattr(self, '_dirty') or not self._dirty:
            return
        if self.user_id is None:
            self._dirty = False
            return  # 匿名用户不写数据库
        from sqlalchemy import select, delete
        from models.session import ChatSession
        async with async_session_factory() as db:
            # 只删除当前用户的消息（不误删同 session 下其他用户的消息）
            await db.execute(
                delete(ChatMessage).where(
                    ChatMessage.session_id == self.session_id,
                    ChatMessage.user_id == self.user_id,
                )
            )
            for msg in (self._cached_messages or []):
                role = 'user' if isinstance(msg, HumanMessage) else 'assistant'
                # assistant 消息按前端展示口径落库（去 Markdown 符号），user 消息原样保留
                content = msg.content if role == 'user' else strip_markdown(msg.content)
                db.add(ChatMessage(
                    session_id=self.session_id,
                    role=role,
                    content=content,
                    user_id=self.user_id,
                ))
            # 确保 chat_sessions 行存在并关联用户
            session_row = (await db.execute(
                select(ChatSession).where(ChatSession.session_id == self.session_id)
            )).scalar()
            # 检测跨用户会话冲突：session 已归属其他用户 → 拒绝写入
            if session_row is not None and session_row.user_id is not None \
                    and session_row.user_id != self.user_id:
                logger.warning(
                    "[ChatHistory] 拒绝跨用户会话持久化 session=%s owner=%d caller=%d",
                    self.session_id, session_row.user_id, self.user_id,
                )
                await db.rollback()
                self._dirty = False
                return
            if not session_row:
                # 取第一条用户消息作为标题
                first_user = next(
                    (m for m in (self._cached_messages or []) if isinstance(m, HumanMessage)),
                    None,
                )
                title = (first_user.content[:30] if first_user else '新对话')
                db.add(ChatSession(
                    session_id=self.session_id,
                    user_id=self.user_id,
                    title=title,
                    status='active',
                ))
            elif self.user_id is not None and session_row.user_id is None:
                session_row.user_id = self.user_id
            await db.commit()
        self._dirty = False

    def clear(self):
        self._cached_messages = []
        self._dirty = True


async def _get_history(session_id: str, user_id: int | None = None) -> DBChatMessageHistory:
    """获取或创建 DBChatMessageHistory 实例（异步加载消息）。"""
    history = DBChatMessageHistory(session_id, user_id=user_id)
    await history._load_messages()
    return history


# === System Prompt（已迁移至 ai.prompts.chat） ===


def _build_chat_llm(use_web_search: bool):
    """构建聊天 LLM 实例。

    use_web_search=True 时直接构建智谱 ChatOpenAI 并通过 extra_body 挂载
    内置 web_search 工具（仅 zhipu provider 支持；调用方需先做 provider 守卫）。
    注意：必须用 extra_body 而非 bind_tools —— bind_tools 按 OpenAI function
    格式校验会破坏智谱的 web_search 工具结构。
    """
    if not use_web_search:
        return get_llm(temperature=0.7, streaming=True)

    settings = get_settings()
    from langchain_openai import ChatOpenAI
    return ChatOpenAI(
        model=settings.ZHIPU_MODEL,
        api_key=settings.ZHIPU_API_KEY,
        base_url="https://open.bigmodel.cn/api/paas/v4/",
        temperature=0.7,
        streaming=True,
        request_timeout=60,
        extra_body={
            "tools": [{
                "type": "web_search",
                "web_search": {
                    "enable": True,
                    "search_engine": settings.WEB_SEARCH_ENGINE,
                    # search_result=True 时智谱会返回来源数组，但 langchain 流式
                    # chunk 转换会丢弃该顶层字段 → 本期只发"联网检索"标记，
                    # 后续如需逐条链接可改用智谱独立 /web_search 端点
                    #（httpx，参考 utils/weather_fetcher.py）拿结构化结果注入 context
                    "search_result": True,
                    "count": settings.WEB_SEARCH_COUNT,
                    "content_size": "medium",
                },
            }],
        },
    )


def _build_chat_chain(use_rag: bool, use_web_search: bool):
    """按请求构建对话链（prompt 变体 + 是否联网是请求级决策，实例化开销极低）。"""
    tmpl = CHAT_SYSTEM_PROMPT if use_rag else CHAT_SYSTEM_PROMPT_PLAIN
    prompt = ChatPromptTemplate.from_messages([
        ("system", tmpl),
        MessagesPlaceholder(variable_name="history"),
        ("human", "{input}"),
    ])
    chain = prompt | _build_chat_llm(use_web_search)
    return RunnableWithMessageHistory(
        chain,
        _sync_get_history,
        input_messages_key="input",
        history_messages_key="history",
    )


# === 同步 history factory（供 LangChain RunnableWithMessageHistory 使用） ===

# 预加载的消息缓存（在 chat_stream 中异步加载，在 _PreloadedHistory 中同步消费）
# 使用 asyncio.Lock 保护并发写入，避免竞态条件
import asyncio as _asyncio
_preloaded_histories: dict[str, list] = {}
_preloaded_lock = _asyncio.Lock()

class _PreloadedHistory(BaseChatMessageHistory):
    """从预加载缓存读取消息历史（绕过 LangChain 同步限制）。"""

    def __init__(self, session_id: str):
        self.session_id = session_id

    @property
    def messages(self):
        return _preloaded_histories.get(self.session_id, [])

    def add_messages(self, messages):
        msgs = _preloaded_histories.get(self.session_id, [])
        msgs.extend(messages)
        if len(msgs) > 40:
            _preloaded_histories[self.session_id] = msgs[-40:]
        else:
            _preloaded_histories[self.session_id] = msgs

    def clear(self):
        _preloaded_histories[self.session_id] = []


def _sync_get_history(session_id: str) -> BaseChatMessageHistory:
    """同步历史工厂（LangChain 要求）。"""
    return _PreloadedHistory(session_id)


async def init_rag_chain():
    """FastAPI 启动时预热向量知识库（对话链已改为按请求构建，见 _build_chat_chain）。"""
    _get_vector_store()


async def chat_stream(
    session_id: str,
    user_message: str,
    needs_search: bool = False,
    user_id: int | None = None,
) -> AsyncGenerator[str, None]:
    """SSE 流式返回 AI 客服回复。

    Args:
        needs_search: 意图路由判定该问题需要实时/外部信息（天气、新闻、营业时间等）。
            仅当知识库未命中且 provider 为 zhipu 时才真正启用联网搜索。

    Yields:
        SSE 格式的事件字符串：
        - {"type": "sources", "sources": [...]}   仅在实际使用知识库/联网时发送
        - {"type": "token", "content": "..."}
        - {"type": "thinking", "label": "..."}

        注：done 事件由调用方 chat_pipeline 统一发送（含 intents）。
    """
    settings = get_settings()

    # Step 0: 即时反馈 — 通知前端已开始处理
    yield f"data: {json.dumps({'type': 'thinking', 'label': '冲泡中...'}, ensure_ascii=False)}\n\n"
    await asyncio.sleep(0)

    # Step 1: 检索相关知识 — 带相关性门控，闲聊不硬塞知识库内容
    used_docs = []
    vector_store = _get_vector_store()
    if vector_store is not None:
        try:
            yield f"data: {json.dumps({'type': 'thinking', 'label': '正在查阅潮汕文化资料...'}, ensure_ascii=False)}\n\n"
            await asyncio.sleep(0)
            docs_scores = vector_store.similarity_search_with_score(user_message, k=3)
            # FAISS 平方 L2 距离，越小越相关（归一化向量下 score = 2(1-cos)）
            logger.info(
                "[RAG] query=%r scores=%s (threshold=%s)",
                user_message[:30],
                [(d.metadata.get("title") or d.metadata.get("name") or "?", round(s, 3))
                 for d, s in docs_scores],
                settings.RAG_SCORE_THRESHOLD,
            )
            used_docs = [d for d, s in docs_scores if s <= settings.RAG_SCORE_THRESHOLD]
        except Exception as e:
            logger.warning("[RAG] 检索失败，降级为纯聊天: %s", e)

    use_rag = bool(used_docs)
    # 联网门控：知识库未命中 AND 路由判定需要实时信息 AND 配置开启 AND 当前是智谱
    #（deepseek/qwen 或降级链切换时静默不带 tools，不报错）
    use_web = (
        not use_rag
        and needs_search
        and settings.WEB_SEARCH_ENABLE
        and settings.LLM_PROVIDER == "zhipu"
        and bool(settings.ZHIPU_API_KEY)
    )
    if needs_search and not use_web and not use_rag:
        logger.info("[WebSearch] 跳过联网（enable=%s provider=%s）",
                    settings.WEB_SEARCH_ENABLE, settings.LLM_PROVIDER)

    # sources 事件：仅在实际使用了知识库或联网时发送
    if use_rag:
        sources = [
            {"title": d.metadata.get("title") or d.metadata.get("name") or "",
             "source": d.metadata.get("source", "")}
            for d in used_docs
        ]
        yield f"data: {json.dumps({'type': 'sources', 'sources': sources}, ensure_ascii=False)}\n\n"
    elif use_web:
        yield f"data: {json.dumps({'type': 'thinking', 'label': '正在联网搜索最新信息...'}, ensure_ascii=False)}\n\n"
        await asyncio.sleep(0)
        yield f"data: {json.dumps({'type': 'sources', 'sources': [{'title': '联网检索', 'source': 'web'}]}, ensure_ascii=False)}\n\n"

    # Pre-load DB history into cache（在 chain 调用前异步加载）
    history = DBChatMessageHistory(session_id, user_id=user_id)
    await history._load_messages()
    async with _preloaded_lock:
        _preloaded_histories[session_id] = list(history._cached_messages or [])

    # Step 2: 按请求构建对话链并流式生成
    yield f"data: {json.dumps({'type': 'thinking', 'label': '思考中...'}, ensure_ascii=False)}\n\n"
    await asyncio.sleep(0)
    chain = _build_chat_chain(use_rag=use_rag, use_web_search=use_web)

    chain_input = {"input": user_message}
    if use_rag:
        chain_input["context"] = "\n---\n".join(d.page_content[:800] for d in used_docs)

    full_response = ""
    # 前端按纯文本渲染，流式过滤 LLM 输出中的 Markdown 符号（**/#/` 等）
    md_filter = MarkdownStreamFilter()

    try:
        try:
            async for chunk in chain.astream(
                chain_input,
                config={"configurable": {"session_id": session_id}},
            ):
                token = chunk.content if hasattr(chunk, "content") else str(chunk)
                if token:
                    full_response += token
                    cleaned = md_filter.feed(token)
                    if cleaned:
                        yield f"data: {json.dumps({'type': 'token', 'content': cleaned}, ensure_ascii=False)}\n\n"
                        await asyncio.sleep(0)
            tail = md_filter.flush()
            if tail:
                yield f"data: {json.dumps({'type': 'token', 'content': tail}, ensure_ascii=False)}\n\n"
        except Exception as e:
            yield f"data: {json.dumps({'type': 'error', 'message': str(e)}, ensure_ascii=False)}\n\n"
            return

        # Persist messages to DB — sync from _PreloadedHistory cache first
        # 注意：客户端中途 abort（断开 SSE）会取消本生成器，此处不会执行 →
        # 被打断的该轮 user+partial 不落库（前端本地保留 partial，为预期行为）
        msgs = _preloaded_histories.get(session_id, [])
        if msgs:
            history._cached_messages = msgs
            history._dirty = True  # 标记需要持久化（_PreloadedHistory 不设此标记）
            await history._persist_messages()

        # 注：done 事件由 chat_pipeline 统一发送（含 intents），此处不重复发送
    finally:
        # Clean up to prevent unbounded memory growth
        async with _preloaded_lock:
            _preloaded_histories.pop(session_id, None)


def create_sse_response(session_id: str, user_message: str, needs_search: bool = False) -> StreamingResponse:
    """创建 FastAPI StreamingResponse 用于 SSE 端点。"""
    return StreamingResponse(
        chat_stream(session_id, user_message, needs_search=needs_search),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


async def get_session_history(session_id: str) -> list[dict]:
    """获取会话历史消息列表（从 DB）。"""
    from sqlalchemy import select
    async with async_session_factory() as db:
        result = await db.execute(
            select(ChatMessage)
            .where(ChatMessage.session_id == session_id)
            .order_by(ChatMessage.created_at.asc())
        )
        rows = result.scalars().all()
        return [
            {"role": r.role, "content": r.content}
            for r in rows
        ]
