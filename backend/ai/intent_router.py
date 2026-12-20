"""
意图路由器 — LLM 分析用户输入，识别意图、提取参数、判断是否需要多轮追问。

Intent 类型:
    chat     — 文化问答、闲聊 → cs_agent (RAG)
    trip     — 行程规划 → trip_agent (3方案)
    food     — 美食推荐 → food_recommend
    heritage — 非遗/民俗查询 → cs_agent (RAG)
    festival — 民俗节庆查询 → cs_agent (RAG)

多意图支持:
    LLM 返回排序后的意图列表（含置信度），primary 为最高置信度意图。
    前端最多展示 3 个按钮，对话中动态调整主次。
"""
import json
import re
import asyncio
import logging
from datetime import datetime
from dataclasses import dataclass, field
from sqlalchemy import select, update

logger = logging.getLogger(__name__)

from ai.llm import get_llm
from ai.prompts import ROUTER_PROMPT, INTENT_SCHEMA, clean_json
from database import async_session_factory
from models.chat import ChatMessage

# 多轮追问上限
MAX_TURNS = 6

# 有效意图类型
VALID_INTENTS = {"food", "heritage", "festival", "trip", "chat"}


# === DB helpers（替代原 _sessions 内存字典）===

async def _get_session_state(session_id: str) -> dict | None:
    """从 chat_sessions 表中加载会话状态。"""
    from models.session import ChatSession
    async with async_session_factory() as db:
        result = await db.execute(
            select(ChatSession).where(
                ChatSession.session_id == session_id,
                ChatSession.status == 'active',
            )
        )
        session = result.scalar()
        if session and session.intent_state:
            state = dict(session.intent_state)
            state['session_id'] = session_id
            return state
    return None


async def _save_session_state(session_id: str, state: dict, user_id: int | None = None):
    """保存或更新 chat_sessions 行。检测跨用户冲突。"""
    from models.session import ChatSession
    async with async_session_factory() as db:
        result = await db.execute(
            select(ChatSession).where(ChatSession.session_id == session_id)
        )
        row = result.scalar()
        if row:
            # 检测跨用户会话冲突：拒绝覆盖其他用户的会话状态
            if user_id is not None and row.user_id is not None \
                    and row.user_id != user_id:
                logger.warning(
                    "[IntentRouter] 拒绝跨用户会话状态保存 session=%s owner=%d caller=%d",
                    session_id, row.user_id, user_id,
                )
                return
            row.intent_state = state
            # 有新消息即视为活跃：closed 行若不重新激活，后续追问状态
            # 保存后无法被 _get_session_state 加载，导致反复问第一个问题
            row.status = 'active'
            row.updated_at = datetime.now()
            if user_id is not None and row.user_id is None:
                row.user_id = user_id
        else:
            db.add(ChatSession(
                session_id=session_id,
                user_id=user_id,
                title='新对话',
                intent_state=state,
                status='active',
            ))
        await db.commit()


async def _get_chat_history(session_id: str, limit: int = 20, user_id: int | None = None) -> list[dict]:
    """从 chat_messages 表加载最近对话历史。按 user_id 隔离。"""
    async with async_session_factory() as db:
        stmt = (
            select(ChatMessage)
            .where(ChatMessage.session_id == session_id)
        )
        # 登录用户只加载自己的消息，防止跨用户上下文泄露
        if user_id is not None:
            stmt = stmt.where(ChatMessage.user_id == user_id)
        result = await db.execute(
            stmt.order_by(ChatMessage.created_at.desc()).limit(limit)
        )
        rows = result.scalars().all()
        return [
            {"user": r.content[:200] if r.role == 'user' else '',
             "intent": '',
             "ai_summary": r.content[:150] if r.role == 'assistant' else ''}
            for r in reversed(rows)
        ]


@dataclass
class IntentResult:
    intent: str = "chat"                      # 主意图（向后兼容，= intents[0].intent）
    intents: list[dict] = field(default_factory=list)  # [{intent, confidence, primary}, ...]
    extracted_params: dict = field(default_factory=dict)
    missing_params: list[str] = field(default_factory=list)
    follow_up_question: str | None = None
    quick_options: list[str] | None = None
    interest_hints: list[str] = field(default_factory=list)  # Phase 2: 用户兴趣关键词
    needs_search: bool = False                # 回答是否需要实时/外部信息（联网检索门控）

    def __post_init__(self):
        """确保 intent 与 intents 一致，intents 为权威来源。"""
        if self.intents:
            # 有 intents → intent 从 primary 推导
            primary = next((i for i in self.intents if i.get("primary")), None)
            self.intent = primary["intent"] if primary else self.intents[0]["intent"]
        elif self.intent:
            # 无 intents → 从 intent 构建
            self.intents = [{"intent": self.intent, "confidence": 1.0, "primary": True}]
        else:
            self.intent = "chat"
            self.intents = [{"intent": "chat", "confidence": 1.0, "primary": True}]


async def route_intent(session_id: str, user_message: str, user_id: int | None = None) -> IntentResult:
    """分析用户消息 → 返回 IntentResult。

    如果当前 session 存在多轮状态且参数已部分收集，
    则将新消息合并到 collected_params 中继续收集。
    同时记录对话历史用于上下文感知的意图识别。
    """
    state = await _get_session_state(session_id)

    # 如果已有活跃的多轮追问会话，优先用 LLM 提取新参数
    if state and state.get("intent") and state.get("collected_params"):
        result = await _continue_collecting(state, user_message, user_id=user_id)
        await _store_exchange(session_id, user_message, result, user_id)
        return result

    # 首次分析意图（含历史上下文，按 user_id 隔离）
    result = await _classify_intent(session_id, user_message, user_id=user_id)
    await _store_exchange(session_id, user_message, result, user_id)
    return result


async def _store_exchange(session_id: str, user_message: str, result: IntentResult, user_id: int | None = None):
    """记录一轮对话交换到 chat_sessions 状态中。"""
    state = await _get_session_state(session_id) or {}
    if "recent_exchanges" not in state:
        state["recent_exchanges"] = []
    state["recent_exchanges"].append({
        "user": user_message[:500],
        "intent": result.intent,
        "intents": result.intents,
    })
    if len(state["recent_exchanges"]) > 20:
        state["recent_exchanges"] = state["recent_exchanges"][-20:]
    await _save_session_state(session_id, state, user_id=user_id)


def _simple_extract(missing: list[str], user_message: str) -> dict:
    """本地模式匹配提取参数 — 快速、可靠、零 API 调用。

    处理绝大多数常见回答（"3天""家人""美食文化"…），
    仅匹配失败时才回退到 LLM 提取。
    """
    if not missing:
        return {}
    result = {}
    msg = user_message.strip()

    for param in missing:
        if param == "days":
            m = re.search(r"(\d+)\s*天", msg)
            if m:
                result["days"] = int(m.group(1))

        elif param == "crowd_type":
            family_words = ["家人", "家庭", "爸妈", "父母", "孩子", "小孩", "一家", "亲子",
                            "爸爸", "妈妈", "亲戚", "长辈", "和家", "全家"]
            couple_words = ["情侣", "对象", "女朋友", "男朋友", "老公", "老婆", "恋人", "二人世界"]
            friends_words = ["朋友", "同学", "同事", "闺蜜", "兄弟", "哥们", "好友", "伙伴"]
            single_words = ["自己", "一个人", "独自", "单人", "独行", "solo"]

            if any(w in msg for w in family_words):
                result["crowd_type"] = "family"
            elif any(w in msg for w in couple_words):
                result["crowd_type"] = "couple"
            elif any(w in msg for w in friends_words):
                result["crowd_type"] = "friends"
            elif any(w in msg for w in single_words):
                result["crowd_type"] = "single"

        elif param == "interests":
            interests = []
            food_kw = ["美食", "吃", "小吃", "牛肉", "火锅", "肠粉", "粿", "蚝烙", "卤鹅", "好食"]
            culture_kw = ["文化", "历史", "古迹", "非遗", "民俗", "传统", "古城", "牌坊", "英歌",
                          "工夫茶", "潮剧", "祠堂", "寺庙", "骑楼", "老建筑"]
            nature_kw = ["自然", "风景", "山水", "海", "山", "公园", "海滩", "南澳", "生态", "徒步"]

            if any(w in msg for w in food_kw):
                interests.append("food")
            if any(w in msg for w in culture_kw):
                interests.append("culture")
            if any(w in msg for w in nature_kw):
                interests.append("nature")
            if any(w in msg for w in ["都要", "都行", "随便", "全都要", "都感兴趣", "都看看", "综合"]):
                interests = ["food", "culture", "nature"]
            if interests:
                result["interests"] = interests

        elif param == "origin":
            cities = [
                "北京", "上海", "广州", "深圳", "杭州", "成都", "武汉", "南京",
                "厦门", "重庆", "长沙", "西安", "天津", "苏州", "郑州", "东莞",
                "佛山", "珠海", "惠州", "中山", "福州", "泉州", "漳州", "南昌",
            ]
            for city in cities:
                if city in msg:
                    result["origin"] = city
                    break
            # 也匹配 "从XX来" 模式
            m = re.search(r"从(.{2,4})(?:来|出发|过来)", msg)
            if m and "origin" not in result:
                result["origin"] = m.group(1)

    return result


async def _llm_extract(missing: list[str], collected: dict, user_message: str) -> dict:
    """LLM 兜底提取 — 仅当本地模式匹配失败时调用。

    除参数提取外还顺带判断话题切换：用户没有回答追问、而是提出了
    新问题/新话题时，返回 {"topic_change": true}（由调用方决定是否放弃追问流程）。
    """
    llm = get_llm(temperature=0.1, streaming=False)
    prompt = f"""用户正处于一个多轮信息收集对话中（AI 正在追问以下缺失参数）。
从用户消息中提取以下参数的值。只提取当前消息中明确提到的参数。

缺失参数：{json.dumps(missing, ensure_ascii=False)}
当前已收集：{json.dumps(collected, ensure_ascii=False)}
用户消息：{user_message}

严格输出 JSON（不要 markdown 代码块，不要注释）：
{{"参数名": "值"}}

规则：
- days 必须是整数
- crowd_type 只能是 single/couple/family/friends 之一
- interests 是字符串数组，如 ["food","culture"]
- 如果消息中未提到某个参数，不要输出它
- 如果用户消息完全不是在回答参数，而是提出了新问题/新话题（如"介绍一下潮汕的美食""英歌舞是什么"）
  或明确表示拒绝/放弃（"算了""不想规划了"），只输出 {{"topic_change": true}}，不要输出任何参数
- 不要从新问题中强行提取参数（如从"介绍一下潮汕的美食"提取 origin="潮汕" 是错误的）
- "随便""都行""都可以"这类模糊回答不算切换话题，不要输出 topic_change"""

    try:
        response = await asyncio.wait_for(llm.ainvoke(prompt), timeout=25)
        content = response.content if hasattr(response, "content") else str(response)
        content = clean_json(content)
        data = json.loads(content)
        return data if isinstance(data, dict) else {}
    except (asyncio.TimeoutError, Exception):
        return {}


async def _format_history(session_id: str, user_id: int | None = None) -> str:
    """从 chat_messages 表加载最近对话历史，格式化为 prompt 片段。按 user_id 隔离。"""
    msgs = await _get_chat_history(session_id, 12, user_id=user_id)  # 最近 12 条消息（6 轮）
    if not msgs:
        return ""

    lines = ["## 对话历史（最近几轮）"]
    for i, m in enumerate(msgs, 1):
        if m['user']:
            lines.append(f"{i}. 用户：{m['user'][:200]}")
        if m.get('ai_summary'):
            lines.append(f"   AI：{m['ai_summary'][:150]}")
    return "\n".join(lines) + "\n"


async def _classify_intent(session_id: str, user_message: str,
                           suppress_reask_intent: str | None = None,
                           user_id: int | None = None) -> IntentResult:
    """意图分类 + 参数提取（结合对话历史上下文，返回多意图列表）。

    suppress_reask_intent: 刚从该意图的追问流程逃逸而来 —— 即使 LLM 因对话
    历史偏置再次判为同名意图且参数缺失，也不得立刻重开追问（防止逃逸后复发）。
    user_id: 登录用户 ID，用于历史消息隔离。
    """
    llm = get_llm(temperature=0.1, streaming=False)
    # 对用户输入做基本净化，防止 prompt 注入
    from utils.prompt_guard import sanitize_user_input
    sanitized_message = sanitize_user_input(user_message)

    history_text = await _format_history(session_id, user_id=user_id)
    history_section = history_text if history_text else "（无历史对话，仅根据当前消息判断）"

    prompt = ROUTER_PROMPT.format(
        history_section=history_section,
        message=sanitized_message,
    )

    try:
        response = await llm.ainvoke(prompt)
        content = response.content if hasattr(response, "content") else str(response)
        content = clean_json(content)
        data = json.loads(content)
    except Exception:
        # LLM 失败时退化为 chat
        return IntentResult(intent="chat", intents=[{"intent": "chat", "confidence": 1.0, "primary": True}])

    # 解析 intents 数组
    intents = data.get("intents", [])
    if not intents:
        # 兼容旧的单个 intent 格式
        single_intent = data.get("intent", "chat")
        if single_intent not in VALID_INTENTS:
            single_intent = "chat"
        intents = [{"intent": single_intent, "confidence": 1.0, "primary": True}]
    else:
        # 过滤无效意图和低置信度
        intents = [
            i for i in intents
            if i.get("intent") in VALID_INTENTS and i.get("confidence", 0) > 0.35
        ]
        if not intents:
            intents = [{"intent": "chat", "confidence": 1.0, "primary": True}]
        # 确保第一个为 primary
        if not any(i.get("primary") for i in intents):
            intents[0]["primary"] = True
        # 最多保留 3 个
        intents = intents[:3]

    # primary 意图
    primary = next((i for i in intents if i.get("primary")), intents[0])
    primary_intent = primary["intent"]

    extracted = data.get("extracted_params", {})
    if primary_intent == "trip" and isinstance(extracted, dict):
        extracted["LYH_brief"] = user_message[:1200]
    interest_hints = data.get("interest_hints", [])
    if not isinstance(interest_hints, list):
        interest_hints = []

    # 检查缺失参数（仅对 primary 意图）
    schema = INTENT_SCHEMA.get(primary_intent, {})
    missing = [p for p in schema.get("required", []) if p not in extracted or not extracted[p]]

    if missing:
        # 确定性护栏：知识型问题（"介绍一下潮汕的美食"）/ 刚从 trip 追问逃逸的
        # 消息，且不含明确出行信号 → 绝不进入行程参数追问，降级 primary。
        # 不能只靠 ROUTER_PROMPT 祈祷 LLM 判对（GLM-4-Flash 会被对话历史偏置）。
        block_ask = False
        if primary_intent == "trip" and not _has_trip_signal(user_message):
            block_ask = (suppress_reask_intent == "trip"
                         or _looks_like_new_request(user_message))
        if block_ask:
            logger.info("[IntentRouter] 护栏拦截 trip 追问，降级 primary: %r",
                        user_message[:50])
            intents = [i for i in intents if i.get("intent") != "trip"]
            if not intents:
                intents = [{"intent": "chat", "confidence": 0.6, "primary": True}]
            for i in intents:
                i["primary"] = False
            intents[0]["primary"] = True
            primary_intent = intents[0]["intent"]
            # 非 trip 意图 required 均为空 → 直接落到下方"参数齐全"返回
            missing = []
        else:
            # 保存多轮状态到 DB（含 interest_hints 以便后续轮次使用）
            state = {
                "session_id": session_id,
                "intent": primary_intent,
                "intents": intents,
                "collected_params": extracted,
                "interest_hints": interest_hints,
                "turn": 1,
            }
            await _save_session_state(session_id, state, user_id=user_id)
            return _build_ask_result(primary_intent, intents, missing)

    # 提取兴趣关键词（Phase 2）
    interest_hints = data.get("interest_hints", [])
    if not isinstance(interest_hints, list):
        interest_hints = []

    # 参数齐全，直接执行
    return IntentResult(
        intent=primary_intent,
        intents=intents,
        extracted_params=extracted,
        missing_params=[],
        interest_hints=interest_hints,
        needs_search=bool(data.get("needs_search", False)),
    )


# 追问中"新话题/新请求"本地检测：命中则直接放弃追问流程重新分类。
# 必须在参数提取【之前】判断 —— "介绍一下潮汕的美食"会被 _simple_extract
# 误提取出 interests=["food"]，先提取再判断永远逃不出去。
_NEW_REQUEST_RE = re.compile(
    r"介绍|什么是|是什么|有哪些|有什么|讲讲|说说|聊聊|历史|由来"
    r"|怎么做|怎么泡|好吃吗|推荐一下|换个话题|算了|不想|别问"
    r"|了解|想知道|科普|为什么|是谁|谁是|发明|起源"
)

# 明确出行/规划信号 —— 命中任意一个才允许 trip 进入参数追问。
# 知识型问题（"介绍一下潮汕的美食"）不含这些词，绝不该被追问"从哪里出发"。
_TRIP_SIGNAL_RE = re.compile(
    r"规划|行程|路线|攻略|安排|出发|怎么去|怎么走|怎么玩|玩什么"
    r"|住哪|住宿|酒店|民宿|交通|高铁|动车|机票|自驾"
    r"|旅游|旅行|游玩|几天|\d+\s*天|之旅|带娃|亲子游|自由行"
    r"|想去|打算去|准备去|去.{0,6}(?:玩|逛|旅)"
)


def _has_trip_signal(msg: str) -> bool:
    """用户消息包含明确的出行/规划诉求（一票放行 trip 追问）。"""
    return bool(_TRIP_SIGNAL_RE.search((msg or "").strip()))


def _looks_like_new_request(msg: str) -> bool:
    """用户消息看起来是新问题/新请求而非追问的回答。短消息不误伤（"算了"除外）。"""
    t = (msg or "").strip()
    if not t:
        return False
    if re.search(r"算了|不想|别问|换个话题", t):
        return True
    if len(t) < 5:
        return False
    return bool(_NEW_REQUEST_RE.search(t)) or t.endswith(("？", "?", "吗"))


async def _abandon_collecting(state: dict, user_message: str, user_id: int | None = None) -> "IntentResult":
    """放弃当前追问流程：清掉待收集状态（保留对话记录）→ 重新分类意图。"""
    sid = state.get("session_id", "")
    logger.info("[IntentRouter] 追问中检测到话题切换，放弃 %s 追问流程: %r",
                state.get("intent"), user_message[:50])
    await _save_session_state(sid, {"recent_exchanges": state.get("recent_exchanges", [])}, user_id=user_id)
    # 传递逃逸来源：重新分类若又判回同名意图且参数缺失，护栏会阻止立刻重开追问
    return await _classify_intent(sid, user_message,
                                  suppress_reask_intent=state.get("intent"),
                                  user_id=user_id)


async def _continue_collecting(state: dict, user_message: str, user_id: int | None = None) -> IntentResult:
    """多轮对话中收集缺失参数。

    策略：本地模式匹配优先（快 + 可靠）→ LLM 兜底（仅当匹配失败时调用）。
    """
    intent = state["intent"]
    intents = state.get("intents", [{"intent": intent, "confidence": 1.0, "primary": True}])
    collected = state["collected_params"]
    schema = INTENT_SCHEMA[intent]
    state["turn"] += 1

    # 超过轮次上限 → 不能带着 null 参数强行生成，放弃追问改走正常分类
    if state["turn"] > MAX_TURNS:
        return await _abandon_collecting(state, user_message, user_id=user_id)

    # Step 0: 新话题/新请求 → 立即逃逸（先于任何参数提取）
    if _looks_like_new_request(user_message):
        return await _abandon_collecting(state, user_message, user_id=user_id)

    missing = [p for p in schema["required"] if p not in collected or not collected[p]]

    # Step 1: 本地模式匹配（覆盖 90%+ 常见回答）
    new_params = _simple_extract(missing, user_message)

    # Step 2: 本地匹配未命中第一个缺失参数 → LLM 兜底（顺带判断是否切换话题）
    first_missing = missing[0]
    if first_missing not in new_params:
        llm_result = await _llm_extract(missing, collected, user_message)
        # topic_change 为权威信号：LLM 判定用户没在回答追问 → 逃逸
        # （不看 new_params 是否为空 —— 关键词误提取不应阻止逃逸）
        if llm_result.pop("topic_change", False):
            return await _abandon_collecting(state, user_message)
        new_params.update(llm_result)

    # 合并参数
    collected.update(new_params)
    if intent == "trip":
        collected["LYH_brief"] = "。".join(filter(None, (collected.get("LYH_brief"), user_message)))[-1200:]

    # 重新计算缺失
    missing = [p for p in schema["required"] if p not in collected or not collected[p]]

    # 持久化更新后的状态到数据库（修复：多轮追问状态丢失导致循环提问同一问题）
    await _save_session_state(state.get("session_id", ""), state, user_id=user_id)

    if missing:
        return _build_ask_result(intent, intents, missing)

    # 参数收集完毕 → 清理状态
    await _close_session(state.get("session_id", ""))
    return IntentResult(
        intent=intent,
        intents=intents,
        extracted_params=collected,
        missing_params=[],
        interest_hints=state.get("interest_hints", []),
    )


def _build_ask_result(intent: str, intents: list[dict] | None = None, missing: list[str] | None = None) -> IntentResult:
    """构建追问结果。"""
    if missing is None:
        missing = []
    if intents is None:
        intents = [{"intent": intent, "confidence": 1.0, "primary": True}]
    schema = INTENT_SCHEMA.get(intent, {})
    first_missing = missing[0] if missing else ""
    q = schema.get("questions", {}).get(first_missing, {})
    return IntentResult(
        intent=intent,
        intents=intents,
        missing_params=missing,
        follow_up_question=q.get("text", f"请提供{first_missing}" if first_missing else None),
        quick_options=q.get("options"),
    )


async def enrich_last_exchange(session_id: str, ai_summary: str):
    """用 AI 回答的摘要补充最近一轮对话记录（在流式响应完成后调用）。"""
    state = await _get_session_state(session_id) or {}
    exchanges = state.get("recent_exchanges", [])
    if exchanges:
        exchanges[-1]["ai_summary"] = ai_summary[:300]
        await _save_session_state(session_id, state)


async def _close_session(session_id: str):
    """标记 session 为已关闭。"""
    if not session_id:
        return
    from models.session import ChatSession
    async with async_session_factory() as db:
        await db.execute(
            update(ChatSession)
            .where(ChatSession.session_id == session_id)
            .values(status='closed', updated_at=datetime.now())
        )
        await db.commit()


async def clear_session(session_id: str):
    """清除多轮对话状态。"""
    await _close_session(session_id)
