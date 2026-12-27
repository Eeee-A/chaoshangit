"""
应用配置 — 全部配置项通过环境变量注入，提供合理默认值用于开发环境。
"""
from pydantic import field_validator
from pydantic_settings import BaseSettings
from functools import lru_cache


class Settings(BaseSettings):
    # --- 应用 ---
    APP_NAME: str = "潮汕文化宣传平台"
    APP_VERSION: str = "0.1.0"
    DEBUG: bool = True
    SEED_DEMO_DATA: bool = True

    # --- 数据库 ---
    DB_HOST: str = "localhost"
    DB_PORT: int = 3306
    DB_USER: str = "root"
    DB_PASSWORD: str = ""
    DB_NAME: str = "chaoshan_platform"
    DB_POOL_SIZE: int = 10
    DB_ECHO: bool = False

    @property
    def database_url(self) -> str:
        return (
            f"mysql+aiomysql://{self.DB_USER}:{self.DB_PASSWORD}"
            f"@{self.DB_HOST}:{self.DB_PORT}/{self.DB_NAME}"
            f"?charset=utf8mb4"
        )

    # --- JWT ---
    # ⚠️ 生产环境务必通过环境变量 JWT_SECRET 注入强密钥，不要使用默认值
    # 生成方式: python -c "import secrets; print(secrets.token_hex(32))"
    JWT_SECRET: str
    JWT_ALGORITHM: str = "HS256"
    JWT_EXPIRE_MINUTES: int = 60 * 24 * 7  # 7 天

    # --- LLM ---
    LLM_PROVIDER: str = "qwen"
    DEEPSEEK_MODEL: str = "deepseek-flash"
    LYH_QWEN_MODEL: str = "qwen-plus"
    DEEPSEEK_API_KEY: str = ""
    QWEN_API_KEY: str = ""
    # 模型后备链 — 格式: "provider:model,provider:model,..."
    MODEL_CHAIN_HIGH: str = "qwen:qwen-plus,deepseek:deepseek-flash,qwen:qwen-flash"
    MODEL_CHAIN_LOW: str = "qwen:qwen-flash,deepseek:deepseek-flash"

    @field_validator("LLM_PROVIDER", mode="before")
    @classmethod
    def LYH_migrate_retired_provider(LYH_cls, LYH_value):
        return "qwen" if LYH_value == "zhipu" else LYH_value

    @field_validator("DEEPSEEK_MODEL", mode="before")
    @classmethod
    def LYH_migrate_retired_deepseek_model(LYH_cls, LYH_value):
        return "deepseek-flash" if LYH_value == "deepseek-chat" else LYH_value

    # --- RAG / Web Search ---
    # FAISS 平方 L2 距离阈值（bge 归一化向量: score = 2(1-cos)，0.9 ≈ cos 0.55）
    # 只有 score <= 阈值的知识条目才注入 prompt；调大更宽松、调小更严格
    RAG_SCORE_THRESHOLD: float = 0.9
    WEB_SEARCH_ENABLE: bool = True       # 知识库未命中且意图判定需要时，启用千问联网搜索

    # --- 163 SMTP 邮件 ---
    SMTP_SERVER: str = "smtp.163.com"
    SMTP_PORT: int = 465
    SMTP_USERNAME: str = ""       # 163 邮箱地址
    SMTP_PASSWORD: str = ""       # 163 SMTP 授权码（非登录密码）
    SMTP_FROM: str = ""           # 发件人（同 SMTP_USERNAME）

    # --- 天气 API（和风天气）---
    # 免费 50,000 次/月，注册: https://console.qweather.com
    QWEATHER_API_KEY: str = ""

    # --- AI Feature Flags ---
    ENABLE_ROUTE_OPTIMIZER: bool = True  # Phase 1: 空间聚类+就近排序+折返校验
    ENABLE_ROUTE_ENRICHER: bool = True   # Phase 2: 路线富化（天气/美食/非遗/酒店+微节点补全）
    PARALLEL_PLAN_GENERATION: bool = True  # Phase 5.2: 并行生成方案
    MAX_CONCURRENT_PLANS: int = 3          # Phase 5.2: 最大并行方案数
    PLAN_MAX_RETRIES: int = 1              # Phase 5.2: 单方案失败最大重试次数

    # --- RP-003 并发行程生成 ---
    LYH_PLAN_MODEL_CONCURRENCY: int = 3              # 三套主题可同时启动，仍受进程内配额限制
    LYH_GLOBAL_MODEL_CONCURRENCY: int = 4            # 进程内普通请求共享的模型调用上限
    LYH_PLAN_MODEL_BUDGET_SECONDS: float = 15.0      # 整组模型预算（从请求开始计时）
    LYH_PLAN_MODEL_ATTEMPT_TIMEOUT_SECONDS: float = 12.0  # 单次模型调用上限，亦受整组截止时间约束
    LYH_PLAN_MODEL_MAX_TOKENS: int = 1200            # 结构化候选输出的短 token 上限
    LYH_ENRICHMENT_TIMEOUT_SECONDS: float = 8.0      # 目录方案周边增量超时

    # --- Cookie ---
    COOKIE_SECURE: bool = False    # 生产环境必须设为 True (HTTPS only)
    COOKIE_SAMESITE: str = "lax"   # lax | strict | none

    # --- CORS ---
    CORS_ORIGINS: str = "http://localhost:5173,http://localhost:3000"

    # --- 上传 ---
    UPLOAD_DIR: str = "uploads"
    MAX_UPLOAD_SIZE_MB: int = 5
    IMAGE_MAX_DIMENSION: int = 1920   # 图片长边最大像素，超过则等比缩放
    IMAGE_QUALITY: int = 85           # JPEG/WebP 压缩质量 (1-100)

    # HuggingFace 镜像
    HF_ENDPOINT: str = ""

    model_config = {"env_file": ".env", "env_file_encoding": "utf-8", "extra": "ignore"}


@lru_cache()
def get_settings() -> Settings:
    return Settings()
