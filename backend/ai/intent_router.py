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
from dataclasses import dataclass, field
from ai.llm import get_llm

# === 多轮会话状态（内存存储，后续可迁移至 Redis） ===
_sessions: dict[str, dict] = {}

# 多轮追问上限
MAX_TURNS = 6

# 有效意图类型
VALID_INTENTS = {"food", "heritage", "festival", "trip", "chat"}


@dataclass
class IntentResult:
    intent: str = "chat"                      # 主意图（向后兼容，= intents[0].intent）
    intents: list[dict] = field(default_factory=list)  # [{intent, confidence, primary}, ...]
    extracted_params: dict = field(default_factory=dict)
    missing_params: list[str] = field(default_factory=list)
    follow_up_question: str | None = None
    quick_options: list[str] | None = None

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


# === Intent 定义：必要参数 + 追问模板 ===
INTENT_SCHEMA = {
    "trip": {
        "required": ["origin", "days", "crowd_type", "interests"],
        "questions": {
            "origin": {
                "text": "从哪里出发呢？",
                "options": ["深圳", "广州", "厦门", "上海", "北京"],
            },
            "days": {
                "text": "准备玩几天？",
                "options": ["2天", "3天", "4天", "5天", "7天"],
            },
            "crowd_type": {
                "text": "和谁一起去呀？",
                "options": ["自己", "情侣", "家庭", "朋友"],
            },
            "interests": {
                "text": "主要对哪些方面感兴趣？",
                "options": ["美食🍲", "文化🏛️", "自然🌿", "都要"],
            },
        },
    },
    "food": {
        "required": [],
        "questions": {},
    },
    "heritage": {
        "required": [],
        "questions": {},
    },
    "festival": {
        "required": [],
        "questions": {},
    },
    "chat": {
        "required": [],
        "questions": {},
    },
}


# === Intent 路由 Prompt ===
ROUTER_PROMPT = """你是一个意图识别路由器。你需要分析用户消息，结合对话历史上下文，判断用户可能对哪些方向感兴趣，按置信度排序输出多个意图。

## 意图类型

- "food": 用户对潮汕美食感兴趣 — 询问/讨论吃的、喝的、餐厅、小吃、特产、食材、做法、口味、推荐店铺等
  示例：牛肉火锅怎么样 / 哪里有好吃的 / 肠粉怎么做 / 有什么特色菜 / 再推荐几个 / 还有别的吗（上文在聊美食）

- "heritage": 用户对潮汕非物质文化遗产/传统技艺感兴趣 — 英歌舞、潮剧、工夫茶、木雕、潮绣、嵌瓷、剪纸、铁枝木偶等
  示例：英歌舞的历史 / 工夫茶怎么泡 / 潮剧有什么特点 / 这个技艺还有传承人吗

- "festival": 用户对潮汕民俗节日/节庆活动/民间信俗感兴趣 — 营老爷、游神、庙会、时年八节、婚丧习俗、祭祖等
  示例：春节有什么活动 / 营老爷是什么 / 中秋潮汕怎么过 / 元宵有什么习俗

- "trip": 用户想规划/了解潮汕旅行 — 行程安排、交通、住宿、景点路线、几天几夜、预算等
  示例：帮我规划3天行程 / 从广州去潮汕怎么走 / 南澳岛住哪里 / 潮州和汕头先去哪个

- "chat": 不属于以上四类的其他问题或闲聊（问候、天气、无关话题等）

## 多意图输出原则

用户可能同时对多个方向感兴趣，你需要输出 1~3 个意图，按置信度从高到低排序：
- **主要意图 (primary)**：用户最核心的意图，confidence 最高
- **次要意图**：用户顺带提及或可能感兴趣的方向，confidence 低于主要意图
- 只有 confidence > 0.4 的意图才值得输出
- 如果用户意图单一明确，只输出 1 个意图即可
- 如果意图过于模糊，intents 中只保留 "chat" 一项

## 多意图示例

"潮汕有什么好吃的，顺便帮我看看住哪里" → 主要 food + 次要 trip
"英歌舞看完去哪吃牛肉火锅" → 主要 heritage + 次要 food
"春节去潮汕有什么活动，推荐点吃的" → 主要 festival + 次要 food
"帮规划3天美食之旅" → 主要 trip + 次要 food
"潮汕有什么特色" → 可能 food + heritage（没有特别明确的主次）

## 分类原则

1. **上下文优先**：如果对话历史显示用户一直在聊某个话题，即使当前消息表述模糊（如"还有吗""再推荐几个""别的呢"），历史话题仍为 primary，但可降级 confidence
2. **主题切换识别**：当用户明确提出新话题时（如"聊完美食了，说说英歌舞吧"），新话题升为 primary，旧话题降为 secondary 或移除
3. **动态调整主次**：最近一轮对话中提到的新方向应提升权重，长期未提的方向应降低 confidence
4. **综合判断**：一条消息可能涉及多个话题，选择用户最核心的意图作为 primary
5. **置信度**：只有意图明确时 confidence > 0.6，模糊追问 0.4~0.6，不相关的默认 chat
6. **深度兴趣检测**：用户追问细节、问做法、问历史、问推荐 → 说明对该主题有深度兴趣，confidence 更高

## trip 意图需提取的参数
- origin: 出发城市（如"深圳""广州"，未提及则为 null）
- days: 游玩天数（数字，如 3，未提及则为 null）
- crowd_type: 同行人群，single(独自)/couple(情侣)/family(家庭)/friends(朋友)，未提及为 null，根据用户描述推断
- interests: 兴趣偏好列表，如 ["food","culture","nature"]，未提及为 []

## 输出格式
严格输出 JSON（不要 markdown 代码块）：
{{
  "intents": [
    {{"intent": "trip", "confidence": 0.90, "primary": true}},
    {{"intent": "food", "confidence": 0.65, "primary": false}}
  ],
  "extracted_params": {{"origin": "深圳", "days": 3, "crowd_type": "family", "interests": ["food"]}}
}}

注意：intents 数组至少包含 1 项，最多 3 项。每个意图必须有 intent/confidence/primary 三个字段。
如果用户消息与潮汕无关，intents 中只包含 {{"intent": "chat", "confidence": 1.0, "primary": true}}。
{history_section}
用户消息：{message}"""


async def route_intent(session_id: str, user_message: str) -> IntentResult:
    """分析用户消息 → 返回 IntentResult。

    如果当前 session 存在多轮状态且参数已部分收集，
    则将新消息合并到 collected_params 中继续收集。
    同时记录对话历史用于上下文感知的意图识别。
    """
    state = _sessions.get(session_id)

    # 如果已有活跃的多轮追问会话，优先用 LLM 提取新参数
    if state and state.get("intent") and state.get("collected_params"):
        result = await _continue_collecting(state, user_message)
        _store_exchange(session_id, user_message, result)
        return result

    # 首次分析意图（含历史上下文）
    result = await _classify_intent(session_id, user_message)
    _store_exchange(session_id, user_message, result)
    return result


def _store_exchange(session_id: str, user_message: str, result: IntentResult):
    """记录一轮对话交换到 session 状态中。"""
    if session_id not in _sessions:
        _sessions[session_id] = {}
    state = _sessions[session_id]
    if "recent_exchanges" not in state:
        state["recent_exchanges"] = []
    state["recent_exchanges"].append({
        "user": user_message[:500],
        "intent": result.intent,
        "intents": result.intents,  # 多意图列表
    })
    # 只保留最近 20 轮，防止内存膨胀
    if len(state["recent_exchanges"]) > 20:
        state["recent_exchanges"] = state["recent_exchanges"][-20:]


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
    """LLM 兜底提取 — 仅当本地模式匹配失败时调用。"""
    llm = get_llm(temperature=0.1, streaming=False)
    prompt = f"""从用户消息中提取以下参数的值。只提取当前消息中明确提到的参数。

缺失参数：{json.dumps(missing, ensure_ascii=False)}
当前已收集：{json.dumps(collected, ensure_ascii=False)}
用户消息：{user_message}

严格输出 JSON（不要 markdown 代码块，不要注释）：
{{"参数名": "值"}}

规则：
- days 必须是整数
- crowd_type 只能是 single/couple/family/friends 之一
- interests 是字符串数组，如 ["food","culture"]
- 如果消息中未提到某个参数，不要输出它"""

    try:
        response = await asyncio.wait_for(llm.ainvoke(prompt), timeout=25)
        content = response.content if hasattr(response, "content") else str(response)
        content = _clean_json(content)
        return json.loads(content)
    except (asyncio.TimeoutError, Exception):
        return {}


def _format_history(session_id: str) -> str:
    """将最近的对话历史格式化为 prompt 片段（含多意图信息）。"""
    state = _sessions.get(session_id, {})
    exchanges = state.get("recent_exchanges", [])
    if not exchanges:
        return ""

    lines = ["## 对话历史（最近几轮，含历史意图及置信度）"]
    for i, ex in enumerate(exchanges[-6:], 1):  # 最多取最近6轮
        lines.append(f"{i}. 用户：{ex['user'][:200]}")
        intents = ex.get("intents", [])
        if intents:
            intents_str = " | ".join(
                f"{it['intent']}({it.get('confidence', 1):.0%}{'★' if it.get('primary') else ''})"
                for it in intents[:3]
            )
            lines.append(f"   历史意图：[{intents_str}]")
        else:
            lines.append(f"   历史意图：{ex.get('intent', 'chat')}")
        if ex.get("ai_summary"):
            lines.append(f"   AI简要：{ex['ai_summary'][:150]}")
    return "\n".join(lines) + "\n"


async def _classify_intent(session_id: str, user_message: str) -> IntentResult:
    """意图分类 + 参数提取（结合对话历史上下文，返回多意图列表）。"""
    llm = get_llm(temperature=0.1, streaming=False)
    # 对用户输入做基本净化，防止 prompt 注入
    sanitized_message = user_message.replace("{", "&#123;").replace("}", "&#125;")[:2000]

    history_text = _format_history(session_id)
    history_section = history_text if history_text else "（无历史对话，仅根据当前消息判断）"

    prompt = ROUTER_PROMPT.format(
        history_section=history_section,
        message=sanitized_message,
    )

    try:
        response = await llm.ainvoke(prompt)
        content = response.content if hasattr(response, "content") else str(response)
        content = _clean_json(content)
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

    # 检查缺失参数（仅对 primary 意图）
    schema = INTENT_SCHEMA.get(primary_intent, {})
    missing = [p for p in schema.get("required", []) if p not in extracted or not extracted[p]]

    if missing:
        # 保存多轮状态
        _sessions[session_id] = {
            "session_id": session_id,
            "intent": primary_intent,
            "intents": intents,
            "collected_params": extracted,
            "turn": 1,
        }
        return _build_ask_result(primary_intent, intents, missing)

    # 参数齐全，直接执行
    return IntentResult(
        intent=primary_intent,
        intents=intents,
        extracted_params=extracted,
        missing_params=[],
    )


async def _continue_collecting(state: dict, user_message: str) -> IntentResult:
    """多轮对话中收集缺失参数。

    策略：本地模式匹配优先（快 + 可靠）→ LLM 兜底（仅当匹配失败时调用）。
    """
    intent = state["intent"]
    intents = state.get("intents", [{"intent": intent, "confidence": 1.0, "primary": True}])
    collected = state["collected_params"]
    schema = INTENT_SCHEMA[intent]
    state["turn"] += 1

    # 超过轮次上限 → 强制结束，用现有参数继续
    if state["turn"] > MAX_TURNS:
        _sessions.pop(state.get("session_id", ""), None)
        return IntentResult(intent=intent, intents=intents, extracted_params=collected)

    missing = [p for p in schema["required"] if p not in collected or not collected[p]]

    # Step 1: 本地模式匹配（覆盖 90%+ 常见回答）
    new_params = _simple_extract(missing, user_message)

    # Step 2: 本地匹配未命中第一个缺失参数 → LLM 兜底
    first_missing = missing[0]
    if first_missing not in new_params:
        llm_result = await _llm_extract(missing, collected, user_message)
        new_params.update(llm_result)

    # 合并参数
    collected.update(new_params)

    # 重新计算缺失
    missing = [p for p in schema["required"] if p not in collected or not collected[p]]

    if missing:
        return _build_ask_result(intent, intents, missing)

    # 参数收集完毕 → 清理状态
    _sessions.pop(state.get("session_id", ""), None)
    return IntentResult(
        intent=intent,
        intents=intents,
        extracted_params=collected,
        missing_params=[],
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


def _clean_json(text: str) -> str:
    """清洗 LLM 输出的 JSON。"""
    text = text.strip()
    if text.startswith("```"):
        lines = text.split("\n")
        text = "\n".join(lines[1:]) if len(lines) > 1 else text
    if text.endswith("```"):
        text = text.rsplit("```", 1)[0]
    return text.strip()


def enrich_last_exchange(session_id: str, ai_summary: str):
    """用 AI 回答的摘要补充最近一轮对话记录（在流式响应完成后调用）。"""
    state = _sessions.get(session_id, {})
    exchanges = state.get("recent_exchanges", [])
    if exchanges:
        exchanges[-1]["ai_summary"] = ai_summary[:300]


def clear_session(session_id: str):
    """清除多轮对话状态。"""
    _sessions.pop(session_id, None)
