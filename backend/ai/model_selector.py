"""
ModelSelector — 按推理等级选择模型，路线请求支持实际调用失败后的切换。

推理等级:
    high — Orchestrator + Route Agent（复杂推理）
    low  — Food Agent + Hotel Agent（简单 tool-calling）

降级逻辑:
    1. 按 MODEL_CHAIN_HIGH / MODEL_CHAIN_LOW 顺序尝试
    2. 成功创建实例 → 返回
    3. 失败 → 记录警告 → 下一个提供商
    4. 全部失败 → 抛出 RuntimeError

支持的提供商:
    deepseek — DeepSeek
    qwen     — 阿里千问 / DashScope
"""
import asyncio
import logging
from types import SimpleNamespace

from openai import OpenAIError
from config import get_settings

logger = logging.getLogger(__name__)

settings = get_settings()

# 提供商 → 创建 LLM 的工厂函数映射（延迟导入，避免循环依赖）
_PROVIDER_FACTORIES: dict[str, callable] = {}


def _ensure_factories():
    """延迟注册工厂函数（避免启动时的循环导入）。"""
    if _PROVIDER_FACTORIES:
        return

    def _make_deepseek(model_name: str, **kwargs):
        from langchain_openai import ChatOpenAI
        return ChatOpenAI(
            model=model_name,
            api_key=settings.DEEPSEEK_API_KEY,
            base_url="https://api.deepseek.com/v1",
            extra_body={"thinking": {"type": "disabled"}},
            **kwargs,
        )

    def _make_qwen(model_name: str, **kwargs):
        from langchain_openai import ChatOpenAI
        return ChatOpenAI(
            model=model_name,
            api_key=settings.QWEN_API_KEY,
            base_url="https://dashscope.aliyuncs.com/compatible-mode/v1",
            extra_body={"enable_thinking": False},
            **kwargs,
        )

    _PROVIDER_FACTORIES["deepseek"] = _make_deepseek
    _PROVIDER_FACTORIES["qwen"] = _make_qwen


def _parse_model_chain(chain_str: str) -> list[tuple[str, str]]:
    """解析模型链字符串 'qwen:qwen-plus,deepseek:deepseek-flash' → [(provider, model), ...]"""
    result = []
    for item in chain_str.split(","):
        item = item.strip()
        if not item:
            continue
        if ":" in item:
            provider, model = item.split(":", 1)
            provider, model = provider.strip(), model.strip()
            if provider == "zhipu":
                continue
            if provider == "deepseek" and model == "deepseek-chat":
                model = "deepseek-flash"
            result.append((provider, model))
        else:
            logger.warning(f"[ModelSelector] Invalid chain entry (missing ':'): {item}")
    return result


def get_llm(
    temperature: float = 0.7,
    streaming: bool = True,
    request_timeout: int = 30,
    max_tokens: int | None = None,
    model_kwargs: dict | None = None,
    reasoning_level: str = "high",
):
    """
    获取 LLM 实例，支持按推理等级自动选择模型 + 三层降级。

    Args:
        temperature: 生成温度（0-1）
        streaming: 是否启用流式输出
        request_timeout: HTTP 请求超时秒数
        max_tokens: 最大输出 token 数
        model_kwargs: 额外传给 ChatOpenAI 的参数
        reasoning_level: "high" 或 "low" — 决定使用哪个模型链

    Returns:
        LLM 实例（兼容 LangChain BaseChatModel 接口）

    Raises:
        RuntimeError: 模型链中所有提供商都不可用
    """
    _ensure_factories()

    chain_str = settings.MODEL_CHAIN_HIGH if reasoning_level == "high" else settings.MODEL_CHAIN_LOW
    chain = _parse_model_chain(chain_str)

    if not chain:
        raise RuntimeError(f"[ModelSelector] 模型链为空 (reasoning_level={reasoning_level})")

    kwargs = dict(
        temperature=temperature,
        streaming=streaming,
        request_timeout=request_timeout,
    )
    if max_tokens is not None:
        kwargs["max_tokens"] = max_tokens
    if model_kwargs is not None:
        kwargs["model_kwargs"] = model_kwargs

    last_error = None
    for provider, model_name in chain:
        factory = _PROVIDER_FACTORIES.get(provider)
        if factory is None:
            logger.warning(f"[ModelSelector] 未知提供商 '{provider}'，跳过")
            continue

        try:
            llm = factory(model_name, **kwargs)
            logger.info(f"[ModelSelector] ✓ 使用 {provider}:{model_name} (reasoning={reasoning_level})")
            return llm
        except Exception as e:
            last_error = e
            logger.warning(
                f"[ModelSelector] ✗ {provider}:{model_name} 不可用: {e}，尝试下一个..."
            )
            continue

    raise RuntimeError(
        f"[ModelSelector] 模型链 ({reasoning_level}) 中所有提供商均不可用。"
        f"最后错误: {last_error}"
    )


class LYH_RouteModelsUnavailable(RuntimeError):
    """Every configured route model was unavailable for this request."""


def LYH_route_llm(LYH_rejected, LYH_level, LYH_temperature, LYH_timeout, LYH_max_tokens, LYH_model_kwargs,
                  LYH_deadline=None):
    LYH_configured = settings.MODEL_CHAIN_HIGH if LYH_level == "high" else settings.MODEL_CHAIN_LOW
    LYH_default = "qwen:qwen-plus,deepseek:deepseek-flash" if LYH_level == "high" else "qwen:qwen-flash,deepseek:deepseek-flash"
    LYH_chain = list(dict.fromkeys(_parse_model_chain(LYH_configured) or _parse_model_chain(LYH_default)))
    _ensure_factories()
    LYH_keys = {"qwen": settings.QWEN_API_KEY, "deepseek": settings.DEEPSEEK_API_KEY}
    LYH_options = {
        "temperature": LYH_temperature, "streaming": False, "request_timeout": LYH_timeout, "max_retries": 0,
    }
    if LYH_max_tokens is not None:
        LYH_options["max_tokens"] = LYH_max_tokens
    if LYH_model_kwargs is not None:
        LYH_options["model_kwargs"] = LYH_model_kwargs

    async def LYH_invoke(LYH_prompt):
        LYH_last_error = None
        for LYH_index, (LYH_provider, LYH_model) in enumerate(LYH_chain):
            LYH_candidate = (LYH_provider, LYH_model)
            LYH_factory = _PROVIDER_FACTORIES.get(LYH_provider)
            if not LYH_factory or not LYH_keys.get(LYH_provider) or LYH_candidate in LYH_rejected:
                continue
            LYH_attempt_options = LYH_options
            LYH_attempt_timeout = None
            LYH_attempt_started = asyncio.get_running_loop().time()
            if LYH_deadline is not None:
                LYH_remaining = LYH_deadline - LYH_attempt_started
                if LYH_remaining <= 0:
                    break
                # 只给已配置、可调用的下一家预留时间，共享整组截止时间不变。
                LYH_backup = any(LYH_keys.get(LYH_p) and LYH_p in _PROVIDER_FACTORIES and
                                 (LYH_p, LYH_m) not in LYH_rejected
                                 for LYH_p, LYH_m in LYH_chain[LYH_index+1:])
                LYH_reserve = min(4.5, LYH_remaining * .35) if LYH_backup and LYH_remaining >= 5 else 0
                LYH_attempt_timeout = max(0.01, min(float(LYH_timeout), LYH_remaining - LYH_reserve))
                LYH_attempt_options = {
                    **LYH_options,
                    "request_timeout": LYH_attempt_timeout,
                }
            try:
                LYH_client = LYH_factory(LYH_model, **LYH_attempt_options)
                if LYH_attempt_timeout is not None:
                    LYH_reply = await asyncio.wait_for(LYH_client.ainvoke(LYH_prompt),
                                                       timeout=LYH_attempt_timeout)
                    if (asyncio.get_running_loop().time() - LYH_attempt_started) >= LYH_attempt_timeout:
                        raise TimeoutError("模型调用超时")
                else:
                    LYH_reply = await LYH_client.ainvoke(LYH_prompt)
                if not str(getattr(LYH_reply, "content", "") or "").strip():
                    raise ValueError("模型返回空内容")
            except (OpenAIError, TimeoutError, ValueError, ImportError) as LYH_error:
                LYH_last_error = LYH_error
                LYH_rejected.add(LYH_candidate)
                LYH_body = getattr(LYH_error, "body", None)
                LYH_detail = LYH_body.get("error", LYH_body) if isinstance(LYH_body, dict) else {}
                LYH_code = LYH_detail.get("code") if isinstance(LYH_detail, dict) else None
                logger.warning("路线模型调用失败 %s:%s http=%s code=%s error=%s", LYH_provider, LYH_model,
                               getattr(LYH_error, "status_code", None), LYH_code, type(LYH_error).__name__)
                continue
            logger.info("路线模型返回 %s:%s", LYH_provider, LYH_model)
            return LYH_reply
        raise LYH_RouteModelsUnavailable("当前路线模型均不可用") from LYH_last_error

    return SimpleNamespace(ainvoke=LYH_invoke)
