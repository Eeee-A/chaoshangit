"""
LLM 提供商适配层 — 统一接口，支持智谱 (ChatGLM) 和 DeepSeek。

使用方式:
    from ai.llm import get_llm
    llm = get_llm()
    response = await llm.ainvoke("你好")
"""
from config import get_settings

settings = get_settings()


def get_llm(temperature: float = 0.7, streaming: bool = True, request_timeout: int = 30,
            max_tokens: int | None = None, model_kwargs: dict | None = None):
    """获取 LLM 实例。

    根据配置自动选择提供商（智谱 / DeepSeek）。

    Args:
        temperature: 生成温度（0-1），越低越确定
        streaming: 是否启用流式输出
        request_timeout: HTTP 请求超时秒数（默认 30s；长文本生成建议 120s）
        max_tokens: 最大输出 token 数（None = API 默认值；长 JSON 建议 4096）
        model_kwargs: 额外传给 ChatOpenAI 的参数（如 response_format）

    Returns:
        LLM 实例（兼容 LangChain BaseChatModel 接口）
    """
    provider = settings.LLM_PROVIDER

    if provider == "zhipu":
        return _get_zhipu_llm(temperature, streaming, request_timeout, max_tokens, model_kwargs)
    elif provider == "deepseek":
        return _get_deepseek_llm(temperature, streaming, request_timeout, max_tokens, model_kwargs)
    else:
        raise ValueError(f"不支持的 LLM 提供商: {provider}")


def _get_zhipu_llm(temperature: float, streaming: bool = True, request_timeout: int = 30,
                   max_tokens: int | None = None, model_kwargs: dict | None = None):
    """获取智谱 GLM LLM（兼容 OpenAI API）。

    安装依赖: pip install langchain-openai
    API 文档: https://open.bigmodel.cn/dev/api

    推荐模型:
        - glm-4-flash: 免费/低成本，适合意图路由 + 简单问答
        - glm-4-plus:  高性能，适合复杂行程规划
    """
    try:
        from langchain_openai import ChatOpenAI
        kwargs = dict(
            model=settings.ZHIPU_MODEL,
            api_key=settings.ZHIPU_API_KEY,
            base_url="https://open.bigmodel.cn/api/paas/v4/",
            temperature=temperature,
            streaming=streaming,
            request_timeout=request_timeout,
        )
        if max_tokens is not None:
            kwargs["max_tokens"] = max_tokens
        if model_kwargs is not None:
            kwargs["model_kwargs"] = model_kwargs
        return ChatOpenAI(**kwargs)
    except ImportError:
        return _PlaceholderLLM("智谱", settings.ZHIPU_MODEL)


def _get_deepseek_llm(temperature: float, streaming: bool = True, request_timeout: int = 30,
                      max_tokens: int | None = None, model_kwargs: dict | None = None):
    """获取 DeepSeek LLM（兼容 OpenAI API）。

    安装依赖: pip install langchain-openai
    """
    try:
        from langchain_openai import ChatOpenAI
        kwargs = dict(
            model=settings.DEEPSEEK_MODEL,
            api_key=settings.DEEPSEEK_API_KEY,
            base_url="https://api.deepseek.com/v1",
            temperature=temperature,
            streaming=streaming,
            request_timeout=request_timeout,
        )
        if max_tokens is not None:
            kwargs["max_tokens"] = max_tokens
        if model_kwargs is not None:
            kwargs["model_kwargs"] = model_kwargs
        return ChatOpenAI(**kwargs)
    except ImportError:
        return _PlaceholderLLM("DeepSeek", settings.DEEPSEEK_MODEL)


class _PlaceholderLLM:
    """占位 LLM — 在 langchain 未安装时提供基本模拟，不阻塞开发。"""

    def __init__(self, provider: str, model: str):
        self.provider = provider
        self.model = model

    async def ainvoke(self, prompt: str) -> str:
        return f"[{self.provider}:{self.model}] 占位回复:\n{prompt[:200]}..."

    def invoke(self, prompt: str) -> str:
        return f"[{self.provider}:{self.model}] 占位回复:\n{prompt[:200]}..."
