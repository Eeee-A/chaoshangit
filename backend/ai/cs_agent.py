"""
智能客服 RAG Agent — LangChain 检索增强生成 + SSE 流式输出。

流程：
1. FAISS 向量检索 Top-3 相关知识
2. 拼接 System Prompt + 知识 + 对话历史 + 用户问题
3. LLM 流式生成 → SSE 逐 token 返回前端
"""
import json
import asyncio
from typing import AsyncGenerator
from fastapi.responses import StreamingResponse

from langchain_core.prompts import ChatPromptTemplate, MessagesPlaceholder
from langchain_core.runnables.history import RunnableWithMessageHistory
from langchain_core.chat_history import BaseChatMessageHistory
from langchain_core.messages import HumanMessage, AIMessage

from ai.llm import get_llm
from ai.vector_store import load_knowledge_base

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
                print("[AI] 向量知识库不可用，使用纯 LLM 模式（无 RAG）")
            else:
                print("[AI] FAISS 知识库加载完成")
        except Exception as e:
            _vector_store_failed = True
            print(f"[AI] 向量知识库加载失败，将使用纯 LLM 模式（无 RAG）: {e}")
    return _vector_store


# === 会话历史存储（内存，后续可迁移至 MySQL） ===
_session_histories: dict[str, list] = {}


class _InMemoryHistory(BaseChatMessageHistory):
    """内存中的对话历史（兼容 LangChain MessageHistory 接口）。"""

    def __init__(self, session_id: str):
        self.session_id = session_id
        if session_id not in _session_histories:
            _session_histories[session_id] = []

    @property
    def messages(self):
        return _session_histories[self.session_id]

    def add_messages(self, messages):
        _session_histories[self.session_id].extend(messages)
        # 限制历史长度（最近 20 轮）
        if len(_session_histories[self.session_id]) > 40:
            _session_histories[self.session_id] = _session_histories[self.session_id][-40:]

    def clear(self):
        _session_histories[self.session_id] = []


def _get_history(session_id: str) -> BaseChatMessageHistory:
    return _InMemoryHistory(session_id)


# === System Prompt ===
SYSTEM_PROMPT = """你是一个潮汕文化宣传助手，名叫"潮小文"。你的职责是帮助用户了解潮汕文化、美食、非遗、民俗和旅游。

根据以下检索到的知识库内容回答用户问题：

{context}

要求：
- 如果知识库有相关信息，基于知识库回答，可以适当补充你的常识
- 如果知识库没有相关信息，诚实告知，但可以在你的常识范围内友好回复
- 回答简洁生动，每次控制在 200-400 字
- 语气亲切、有潮汕地方特色，偶尔使用"呐""哩""哇"等语气词
- 推荐美食时，尽量给出具体店名和人均价格
- 介绍非遗时，提及其历史渊源和观赏/体验建议
"""


async def build_rag_chain():
    """构建 RAG Chain（启动时调用）。"""
    llm = get_llm(temperature=0.7, streaming=True)

    prompt = ChatPromptTemplate.from_messages([
        ("system", SYSTEM_PROMPT),
        MessagesPlaceholder(variable_name="history"),
        ("human", "{input}"),
    ])

    # 简单的 Runnable 链：检索 → LLM 生成
    chain = prompt | llm

    # 包装对话历史
    chain_with_history = RunnableWithMessageHistory(
        chain,
        _get_history,
        input_messages_key="input",
        history_messages_key="history",
    )

    return chain_with_history


_rag_chain = None


def _get_rag_chain():
    global _rag_chain
    if _rag_chain is None:
        raise RuntimeError("RAG chain 尚未初始化，请在 FastAPI startup 中调用 build_rag_chain()")
    return _rag_chain


async def init_rag_chain():
    """FastAPI 启动时初始化 RAG Chain。"""
    global _rag_chain
    _rag_chain = await build_rag_chain()


async def chat_stream(
    session_id: str,
    user_message: str,
) -> AsyncGenerator[str, None]:
    """SSE 流式返回 AI 客服回复。

    Yields:
        SSE 格式的事件字符串：
        - {"type": "sources", "sources": [...]}
        - {"type": "token", "content": "..."}
        - {"type": "done", "session_id": "..."}
    """
    # Step 1: 检索相关知识（向量库不可用时跳过）
    vector_store = _get_vector_store()
    if vector_store is not None:
        try:
            docs = vector_store.similarity_search(user_message, k=3)
            knowledge_context = "\n---\n".join([d.page_content[:800] for d in docs])
            sources = [
                {"title": d.metadata.get("title", ""), "source": d.metadata.get("source", "")}
                for d in docs
            ]
        except Exception:
            knowledge_context = "（知识库暂时不可用）"
            sources = []
    else:
        knowledge_context = "（知识库暂时不可用，我将基于自身知识回答）"
        sources = []

    yield f"data: {json.dumps({'type': 'sources', 'sources': sources}, ensure_ascii=False)}\n\n"

    # Step 2: 流式生成
    try:
        chain = _get_rag_chain()
    except RuntimeError:
        # RAG Chain 未初始化 → 纯 LLM 降级
        from ai.llm import get_llm
        llm = get_llm(temperature=0.7, streaming=True)
        prompt = f"""你是一个潮汕文化宣传助手，名叫"潮小文"。
请回答用户问题，语气亲切、简洁生动，控制在 200-400 字。

用户问题：{user_message}"""
        try:
            async for chunk in llm.astream(prompt):
                token = chunk.content if hasattr(chunk, "content") else str(chunk)
                if token:
                    yield f"data: {json.dumps({'type': 'token', 'content': token}, ensure_ascii=False)}\n\n"
                    await asyncio.sleep(0)
        except Exception as e:
            yield f"data: {json.dumps({'type': 'error', 'message': str(e)}, ensure_ascii=False)}\n\n"
        return

    full_response = ""

    try:
        async for chunk in chain.astream(
            {
                "context": knowledge_context,
                "input": user_message,
            },
            config={"configurable": {"session_id": session_id}},
        ):
            token = chunk.content if hasattr(chunk, "content") else str(chunk)
            if token:
                full_response += token
                yield f"data: {json.dumps({'type': 'token', 'content': token}, ensure_ascii=False)}\n\n"
                await asyncio.sleep(0)  # 让出事件循环
    except Exception as e:
        yield f"data: {json.dumps({'type': 'error', 'message': str(e)}, ensure_ascii=False)}\n\n"
        return

    # Step 3: 完成信号
    yield f"data: {json.dumps({'type': 'done', 'session_id': session_id}, ensure_ascii=False)}\n\n"


def create_sse_response(session_id: str, user_message: str) -> StreamingResponse:
    """创建 FastAPI StreamingResponse 用于 SSE 端点。"""
    return StreamingResponse(
        chat_stream(session_id, user_message),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


def get_session_history(session_id: str) -> list[dict]:
    """获取会话历史消息列表。"""
    msgs = _session_histories.get(session_id, [])
    return [
        {"role": "user" if isinstance(m, HumanMessage) else "assistant", "content": m.content}
        for m in msgs
    ]
