"""
统一 AI 路由 — POST /api/v1/ai/chat (SSE 流式)。
支持认证用户和匿名访客，使用速率限制防止滥用。
"""
import uuid

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import StreamingResponse

from schemas.ai import ChatAIRequest
from ai.agent_dispatcher import chat_pipeline, start_new_session
from utils.dependencies import get_optional_user
from utils.rate_limit import ai_limiter, ai_anon_limiter

router = APIRouter(prefix="/ai", tags=["AI助手"])


def _client_key(request: Request, user) -> str:
    """构建速率限制 key：登录用户用 user_id，匿名用 IP。"""
    if user is not None:
        return f"user:{user.id}"
    # 优先取 X-Forwarded-For / X-Real-IP，退而取直连 IP
    return f"ip:{request.headers.get('X-Forwarded-For', request.client.host if request.client else 'unknown')}"


@router.post("/chat")
async def ai_chat(
    req: ChatAIRequest,
    request: Request,
    user=Depends(get_optional_user),
):
    """统一 AI 聊天入口 — SSE 流式返回。

    支持意图：chat（文化问答）/ trip（行程规划）/ food（美食推荐）/ heritage（非遗查询）

    回复通过 SSE 事件流发送：
    - thinking: AI 正在思考
    - ask: 多轮追问
    - token: 流式文本
    - trip_card: 行程方案卡片
    - food_card: 美食推荐卡片
    - heritage_card: 非遗卡片
    - done: 本轮完成
    - error: 错误信息
    """
    key = _client_key(request, user)
    limiter = ai_limiter if user else ai_anon_limiter
    if not await limiter.allow(key):
        raise HTTPException(
            status_code=429,
            detail="请求过于频繁，请稍后再试" if user else "匿名用户请求频率限制（20次/小时），登录后可提升至60次/小时",
        )

    session_id = req.session_id or uuid.uuid4().hex[:16]
    user_id = user.id if user else None

    return StreamingResponse(
        chat_pipeline(session_id, req.message, user_id, LYH_tag_preferences=req.LYH_tag_preferences,
                      LYH_signal_count=req.LYH_signal_count),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.post("/chat/new")
async def new_chat_session(
    session_id: str = None,
    user=Depends(get_optional_user),
):
    """开始新的 AI 对话，清除多轮追问状态。"""
    if session_id:
        await start_new_session(session_id)
    return {"code": 0, "message": "ok"}
