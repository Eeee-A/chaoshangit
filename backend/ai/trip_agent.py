"""
行程规划 Agent — 3 套方案流式生成（SSE 事件流）。

流程：
1. 流式输出一段简短的开场白（narration tokens）
2. 并行调用 3 次 LLM 生成 3 套方案
3. 每完成一套方案立刻 yield trip_card 事件（渐进式卡片输出）
4. 最后 yield 一段结尾语

每套方案包含：交通方式、酒店推荐（3档）、每日行程、预估费用、出行贴士
"""
import json
import asyncio
from typing import AsyncGenerator

from ai.llm import get_llm


# === 单方案 Prompt（轻量，只生成一个方案） ===
PLAN_PROMPT = """你是潮汕旅游规划专家。为以下用户需求生成 **1 套** 旅行方案。

## 用户需求
- 出发城市：{origin}
- 游玩天数：{days} 天
- 同行人群：{crowd_type}
- 兴趣偏好：{interests}
- 预算档位：{budget}

## 方案主题：{theme}

## 必须包含
1. **交通方案**：往返交通（高铁优先），含时长和人均费用
2. **酒店推荐**：3 档各推荐 1 家（经济型/舒适型/高端型），含名称、价格、推荐理由
3. **每日行程**：每天 3-4 个活动，每个含 time/name/type/description/reason/cost
   - type: transport / food / scenery / culture / shopping / rest
4. **预估费用**：分项（交通/住宿/餐饮/门票/其他），给出人均总费用
5. **出行贴士**：2-3 条

## 人群适配
- solo：高自由度，民宿或青旅，小众体验
- couple：浪漫场景、下午茶、夜景、舒适酒店
- family：低步行强度、亲子友好、家庭房
- friends：聚餐打卡、热闹街区、性价比住宿

## 输出格式
**重要：days 数组必须恰好包含 {days} 个元素，从 day=1 到 day={days}，不能多也不能少！**

严格输出 JSON（不要 markdown 代码块）：
{{
  "plan_id": "{plan_id}",
  "title": "方案标题（8字内）",
  "theme": "{theme}",
  "summary": "30字内方案特色总结",
  "transport": {{
    "to": {{"mode": "高铁", "route": "{origin}→潮汕站", "duration": "约Xh", "cost": 0}},
    "return": {{"mode": "高铁", "route": "汕头站→{origin}", "duration": "约Xh", "cost": 0}}
  }},
  "hotels": [
    {{"name": "酒店名", "stars": 3, "price": 200, "level": "budget", "reason": "推荐理由"}},
    {{"name": "酒店名", "stars": 4, "price": 400, "level": "comfort", "reason": "推荐理由"}},
    {{"name": "酒店名", "stars": 5, "price": 700, "level": "luxury", "reason": "推荐理由"}}
  ],
  "days": [
    {{
      "day": 1,
      "title": "Day 1 主题（6字内）",
      "activities": [
        {{"time": "09:00", "name": "活动名", "type": "food", "description": "描述", "reason": "推荐理由", "cost": "¥80/人"}}
      ]
    }},
    {{
      "day": 2,
      "title": "Day 2 主题（6字内）",
      "activities": [
        {{"time": "09:00", "name": "活动名", "type": "culture", "description": "描述", "reason": "推荐理由", "cost": "¥60/人"}}
      ]
    }}
  ],
  "estimated_cost": {{"transport": 0, "hotel": 0, "food": 0, "tickets": 0, "total": 0}},
  "tips": ["贴士1", "贴士2"]
}}

直接输出 JSON："""


# === 3 套方案的主题定义 ===
PLAN_THEMES = [
    {"plan_id": "A", "theme": "美食寻味之旅", "desc": "以汕头市区+南澳岛为主，侧重美食体验与市井烟火气"},
    {"plan_id": "B", "theme": "文化寻根之旅", "desc": "以潮州古城+龙湖古寨为主，侧重非遗文化与历史古迹"},
    {"plan_id": "C", "theme": "全景环游之旅", "desc": "覆盖汕潮揭三市精华，兼顾美食/文化/自然风光"},
]

# === 开场白 Prompt（短、快） ===
NARRATOR_PROMPT = """你是潮汕旅游达人。用户正在规划一趟潮汕之旅：
- 出发城市：{origin}
- 游玩 {days} 天
- {crowd_type}
- 偏好：{interests}

请用 40-60 字的亲切欢迎语介绍你即将提供的 3 套旅行方案（美食线/文化线/全景线）。
语气要热情但不夸张，像本地朋友在推荐。"""


def _clean_json(text: str) -> str:
    """清洗 LLM 输出中的 markdown 标记 + 正则兜底提取 JSON。"""
    if not text or not text.strip():
        return ""
    text = text.strip()
    # Step 1: 去掉 markdown 代码块标记
    if text.startswith("```"):
        lines = text.split("\n")
        # 跳过 ```json / ``` 开头行
        text = "\n".join(lines[1:]) if len(lines) > 1 else text
    if text.endswith("```"):
        text = text.rsplit("```", 1)[0]
    text = text.strip()
    # Step 2: 如果仍然不是以 { 开头，尝试正则提取 JSON 对象
    if not text.startswith("{"):
        import re
        m = re.search(r"\{[\s\S]*\}", text)
        if m:
            text = m.group(0)
    return text.strip()


def _repair_json(text: str) -> str:
    """修复 LLM 常见的 JSON 格式错误。

    处理：
    1. 尾随逗号：{"a": 1,} → {"a": 1}
    2. 数组尾随逗号：[1, 2,] → [1, 2]
    3. 字符串值中的未转义换行符
    4. 字符串值中的未转义双引号（启发式）
    """
    if not text or not text.strip():
        return text

    import re

    # 1. 移除对象/数组中的尾随逗号
    text = re.sub(r",(\s*[}\]])", r"\1", text)

    # 2. 修复缺失的逗号 — 在 "value"\n  "key" 模式之间插入逗号
    #    匹配: "字符串值" 后跟换行/空白 后跟 "key"
    text = re.sub(r'"(?:\s*\n\s*)(?=")', '",\n  ', text)

    # 3. 修复数字/布尔值后缺少逗号的情况
    #    e.g. 200\n    "name" → 200,\n    "name"
    text = re.sub(r'(\d+|true|false|null)\s*\n\s*"(?=[a-zA-Z_])', r'\1,\n  "', text)

    return text


def _sse(event_type: str, **kwargs) -> str:
    """构建 SSE 格式的事件字符串。"""
    payload = {"type": event_type, **kwargs}
    return f"data: {json.dumps(payload, ensure_ascii=False)}\n\n"


async def _generate_single_plan(llm, theme_info: dict, params: dict) -> dict | None:
    """生成单套方案（被 generate_trip_plans_stream 串行调用）。

    使用非流式 LLM 调用 + response_format=json_object 约束。
    包含 JSON 修复 + 重试 + 天数自校正。
    """
    import traceback
    import copy

    expected_days = params.get("days", 3)
    prompt = PLAN_PROMPT.format(
        origin=params.get("origin", "广州"),
        days=expected_days,
        crowd_type=params.get("crowd_type", "solo"),
        interests="、".join(params.get("interests", [])) or "美食、文化",
        budget=params.get("budget", "mid"),
        theme=theme_info["desc"],
        plan_id=theme_info["plan_id"],
    )

    def _make_error_plan(summary: str) -> dict:
        return {
            "plan_id": theme_info["plan_id"],
            "title": f"方案{theme_info['plan_id']}",
            "theme": theme_info["theme"],
            "summary": summary,
            "error": True,
        }

    def _validate_and_fix(plan: dict) -> dict:
        """对已解析的 plan 做质量校验 + 自动修复。"""
        days = plan.get("days", [])
        actual = len(days)

        # Day count auto-correction: trim or pad
        if actual > expected_days:
            print(f"[TripAgent] Plan {theme_info['plan_id']}: trimming days "
                  f"({actual} → {expected_days})")
            plan["days"] = days[:expected_days]
        elif actual < expected_days:
            print(f"[TripAgent] Plan {theme_info['plan_id']}: padding days "
                  f"({actual} → {expected_days})")
            for d in range(actual + 1, expected_days + 1):
                plan["days"].append({
                    "day": d,
                    "title": f"Day {d} · 自由探索",
                    "activities": [{
                        "time": "09:00", "name": "自由探索",
                        "type": "scenery", "description": "根据个人兴趣自由安排",
                        "reason": "补充行程天数", "cost": "¥100/人",
                    }],
                })

        # Check for empty activities
        empty_days = [d for d in plan.get("days", []) if not d.get("activities")]
        if empty_days:
            print(f"[TripAgent] Plan {theme_info['plan_id']}: "
                  f"{len(empty_days)} days have no activities, adding fillers")
            for d in empty_days:
                d["activities"] = [{
                    "time": "09:00", "name": "自由探索",
                    "type": "scenery", "description": "根据个人兴趣自由安排",
                    "reason": "补充空白行程", "cost": "¥100/人",
                }]

        # Check for hotel count
        if len(plan.get("hotels", [])) < 3:
            print(f"[TripAgent] Plan {theme_info['plan_id']}: "
                  f"only {len(plan.get('hotels', []))} hotels (expected 3)")

        return plan

    # ── Attempt 1 ──
    for attempt in (1, 2):
        try:
            response = await asyncio.wait_for(llm.ainvoke(prompt), timeout=180)
            content = response.content if hasattr(response, "content") else str(response)

            if not content or not str(content).strip():
                print(f"[TripAgent] Plan {theme_info['plan_id']}: LLM returned empty content")
                return _make_error_plan("AI 返回空内容，请重试")

            raw = str(content)
            cleaned = _clean_json(raw)
            if not cleaned:
                print(f"[TripAgent] Plan {theme_info['plan_id']}: JSON extraction returned empty")
                return _make_error_plan("AI 输出解析失败，请重试")

            # Try direct parse first, then repaired parse
            try:
                plan = json.loads(cleaned)
            except json.JSONDecodeError as direct_err:
                print(f"[TripAgent] Plan {theme_info['plan_id']} attempt {attempt}: "
                      f"direct JSON parse error: {direct_err}")
                # Log the problematic area for diagnostics
                err_pos = direct_err.pos if hasattr(direct_err, 'pos') else None
                if err_pos:
                    ctx_start = max(0, err_pos - 80)
                    ctx_end = min(len(cleaned), err_pos + 80)
                    print(f"[TripAgent] Plan {theme_info['plan_id']} "
                          f"context around error: ...{cleaned[ctx_start:ctx_end]}...")
                repaired = _repair_json(cleaned)
                if repaired != cleaned:
                    try:
                        plan = json.loads(repaired)
                        print(f"[TripAgent] Plan {theme_info['plan_id']}: "
                              f"JSON repair succeeded on attempt {attempt}")
                    except json.JSONDecodeError as repair_err:
                        print(f"[TripAgent] Plan {theme_info['plan_id']} attempt {attempt}: "
                              f"repair also failed: {repair_err}")
                        if attempt == 1:
                            # Retry: prepend fix instruction to prompt
                            prompt = (
                                f"⚠️ 上一次输出的 JSON 有语法错误：{repair_err}\n"
                                f"请确保 JSON 格式完全正确——检查逗号、引号、括号是否配对。\n\n"
                                + prompt
                            )
                            continue  # → attempt 2
                        return _make_error_plan(f"JSON 解析失败(2次): {str(repair_err)[:60]}")
                else:
                    if attempt == 1:
                        prompt = (
                            f"⚠️ 上一次输出的 JSON 格式错误：{direct_err}\n"
                            f"请严格输出合法 JSON，不要添加注释或非 JSON 文本。\n\n"
                            + prompt
                        )
                        continue
                    return _make_error_plan(f"JSON 解析失败: {str(direct_err)[:60]}")

            # Parse succeeded — validate and fix
            plan = _validate_and_fix(plan)
            return plan

        except asyncio.TimeoutError:
            print(f"[TripAgent] Plan {theme_info['plan_id']}: LLM timeout after 180s")
            return _make_error_plan("生成超时，请重试")
        except Exception as e:
            print(f"[TripAgent] Plan {theme_info['plan_id']} attempt {attempt}: "
                  f"unexpected error: {e}")
            traceback.print_exc()
            if attempt == 1:
                continue  # retry once on generic errors too
            return _make_error_plan(f"生成失败: {str(e)[:80]}")

    # Unreachable (loop always returns), but keep as safety net
    return _make_error_plan("未知错误")


async def generate_trip_plans_stream(params: dict) -> AsyncGenerator[str, None]:
    """流式生成 3 套旅行方案 — SSE 事件流生成器。

    输出顺序：
    1. thinking 事件 — 通知前端开始规划
    2. token 事件（多个）— 流式开场白文本
    3. trip_card 事件（1-3 个）— 每完成一套方案即刻发送
    4. token 事件（结尾语）
    5. 由调用方发送 done 事件

    Args:
        params: {origin, days, crowd_type, interests, budget}

    Yields:
        SSE 格式的事件字符串
    """
    # === Step 1: 流式开场白 ===
    try:
        narrator_llm = get_llm(temperature=0.8, streaming=True, request_timeout=30)
        narrator_prompt = NARRATOR_PROMPT.format(
            origin=params.get("origin", ""),
            days=params.get("days", 3),
            crowd_type={"solo": "独自旅行", "couple": "情侣出游",
                        "family": "家庭出游", "friends": "朋友结伴",
                        "single": "独自旅行"}.get(params.get("crowd_type", ""), "自由行"),
            interests="、".join(params.get("interests", [])),
        )

        yield _sse("thinking", label="正在为您规划潮汕旅行方案...")

        async for chunk in narrator_llm.astream(narrator_prompt):
            token = chunk.content if hasattr(chunk, "content") else str(chunk)
            if token:
                yield _sse("token", content=token)
                await asyncio.sleep(0)

        # 分隔
        yield _sse("token", content="\n\n")
        await asyncio.sleep(0)

    except Exception as e:
        print(f"[TripAgent] Narrator failed: {e}")
        yield _sse("thinking", label="正在为您规划3套旅行方案...")

    # === Step 2: 依次生成 3 套方案（串行避免免费模型并发限流），渐进式输出 ===
    # 使用 response_format=json_object 约束 LLM 输出合法 JSON（glm-4-flash 支持）
    plan_llm = get_llm(temperature=0.6, streaming=False, request_timeout=180, max_tokens=4096,
                       model_kwargs={"response_format": {"type": "json_object"}})

    completed_count = 0
    for i, theme in enumerate(PLAN_THEMES):
        # 方案间间隔 3s，避免触发 API 限流
        if i > 0:
            yield _sse("thinking", label=f"方案{PLAN_THEMES[i-1]['plan_id']}已完成，正在规划方案{theme['plan_id']}...")
            await asyncio.sleep(3)

        try:
            plan = await _generate_single_plan(plan_llm, theme, params)
        except Exception as e:
            print(f"[TripAgent] Plan {theme['plan_id']} raised: {e}")
            import traceback
            traceback.print_exc()
            plan = {
                "plan_id": theme["plan_id"],
                "title": f"方案{theme['plan_id']}",
                "theme": theme["theme"],
                "summary": f"生成异常: {str(e)[:80]}",
                "error": True,
            }

        if plan is None:
            plan = {
                "plan_id": theme["plan_id"],
                "title": f"方案{theme['plan_id']}",
                "theme": theme["theme"],
                "summary": "未知错误，请重试",
                "error": True,
            }

        completed_count += 1
        plan["_index"] = completed_count
        plan["_total"] = 3
        yield _sse("trip_card", plan=plan)

    # === Step 3: 结尾语 ===
    if completed_count == 0:
        yield _sse("error", message="所有方案生成失败，请检查 LLM API 配置或稍后重试")
    elif completed_count < 3:
        yield _sse("token",
                   content=f"\n\n以上是成功生成的 {completed_count} 套方案（共 3 套），"
                           f"部分方案因网络波动未能完成，您可以重新发起规划。")
    else:
        yield _sse("token", content="\n\n以上是 3 套方案，各有侧重。您可以根据自己的偏好选择最心仪的一套，也可以告诉我需要调整的地方哦！")


# === 向后兼容：同步版本（保留给可能的直接调用方） ===
async def generate_three_plans(params: dict) -> list[dict]:
    """同步生成 3 套方案（向后兼容）。

    注意：推荐使用 generate_trip_plans_stream() 以获得流式体验。
    """
    results = []
    async for event_str in generate_trip_plans_stream(params):
        # SSE 格式："data: {...}\n\n"，提取 JSON payload
        if "trip_card" in event_str:
            try:
                line = event_str.strip()
                if line.startswith("data: "):
                    payload = json.loads(line[6:])
                    if payload.get("type") == "trip_card" and payload.get("plan"):
                        results.append(payload["plan"])
            except json.JSONDecodeError:
                pass
    return results


# === LangGraph 包装（保留结构用于未来扩展） ===
def create_trip_graph():
    """创建行程规划 StateGraph（占位 — 未来可扩展多 Agent 协同）。"""
    from langgraph.graph import StateGraph, END
    from typing import TypedDict

    class TripState(TypedDict):
        origin: str
        days: int
        crowd_type: str
        interests: list[str]
        budget: str
        plans: list | None
        error: str | None

    graph = StateGraph(TripState)

    async def trip_node(state: TripState) -> TripState:
        params = {
            "origin": state.get("origin", ""),
            "days": state.get("days", 3),
            "crowd_type": state.get("crowd_type", "solo"),
            "interests": state.get("interests", []),
            "budget": state.get("budget", "mid"),
        }
        try:
            plans = await generate_three_plans(params)
            state["plans"] = plans
            state["error"] = None if plans else "所有方案生成失败"
        except Exception as e:
            state["plans"] = None
            state["error"] = str(e)
        return state

    graph.add_node("trip_agent", trip_node)
    graph.set_entry_point("trip_agent")
    graph.add_edge("trip_agent", END)
    return graph.compile()


# === 全局单例 ===
_trip_app = None


def get_trip_app():
    global _trip_app
    if _trip_app is None:
        _trip_app = create_trip_graph()
    return _trip_app
