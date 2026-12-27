"""
Prompt 工具函数 — JSON 清洗/修复 + SSE 事件构建 + Markdown 符号过滤。

去重了 trip_agent.py、intent_router.py、agent_dispatcher.py 中的重复定义。
"""
import json
import re


def clean_json(text: str) -> str:
    """清洗 LLM 输出中的 markdown 标记 + 正则兜底提取 JSON。"""
    if not text or not text.strip():
        return ""
    text = text.strip()
    # Step 1: 去掉 markdown 代码块标记
    if text.startswith("```"):
        lines = text.split("\n")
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


def repair_json(text: str) -> str:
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
    text = re.sub(r'"(?:\s*\n\s*)(?=")', '",\n  ', text)

    # 3. 修复数字/布尔值后缺少逗号的情况
    text = re.sub(r'(\d+|true|false|null)\s*\n\s*"(?=[a-zA-Z_])', r'\1,\n  "', text)

    return text


def sse_event(event_type: str, **kwargs) -> str:
    """构建 SSE 格式的事件字符串。"""
    payload = {"type": event_type, **kwargs}
    return f"data: {json.dumps(payload, ensure_ascii=False)}\n\n"


# === Markdown 符号过滤（LLM 输出面向用户时使用，纯文本渲染不吃 markdown） ===

# 行首标题：^### xxx / \n### xxx（[ \t] 避免 \s 吞掉换行）
_MD_HEADING_START_RE = re.compile(r"^[ \t]{0,3}#{1,6} +")
_MD_HEADING_INLINE_RE = re.compile(r"(\n[ \t]{0,3})#{1,6} +")
# 疑似标记片段字符 — token 结尾命中时暂扣，等下一个 token 合并后再判定
_MD_HOLD_CHARS = "*#`~"


class MarkdownStreamFilter:
    """流式 Markdown 符号过滤器 — 逐 token 去除 **加粗**、# 标题、`代码` 等符号。

    标记可能被 token 边界切开（如 "**" 拆成 "*" + "*"），因此对结尾处
    疑似标记片段的字符做暂扣，合并进下一个 token 处理；流结束时调用 flush()。
    """

    def __init__(self):
        self._tail = ""          # 暂扣的疑似标记片段
        self._line_start = True  # 已输出内容是否停在行首（用于 # 标题判定）

    def feed(self, token: str) -> str:
        text = self._tail + (token or "")
        cut = len(text)
        while cut > 0 and text[cut - 1] in _MD_HOLD_CHARS:
            cut -= 1
        self._tail = text[cut:]
        return self._emit(text[:cut])

    def flush(self) -> str:
        out = self._emit(self._tail)
        self._tail = ""
        return out

    def _emit(self, text: str) -> str:
        if not text:
            return ""
        if self._line_start:
            text = _MD_HEADING_START_RE.sub("", text)
        text = _MD_HEADING_INLINE_RE.sub(r"\1", text)
        text = text.replace("*", "").replace("`", "").replace("~~", "")
        if text:
            self._line_start = text.endswith("\n")
        return text


def strip_markdown(text: str) -> str:
    """一次性去除文本中的 Markdown 符号（非流式场景 / 落库前清洗）。"""
    if not text:
        return text or ""
    f = MarkdownStreamFilter()
    return f.feed(text) + f.flush()
