# Dataseek `requirements.txt` 依赖完整性审计报告

> **审计日期**: 2026-07-14
> **审计方法**: 逐文件扫描 backend/ 下 85 个 .py 文件的 350+ 条 import 语句 × 与 requirements.txt 18 项逐条对照
> **验证方式**: 对每个可疑发现回溯源码确认（如 EmailStr 使用行、env_file 配置行、StaticFiles mount 行）

---

## 一、当前 requirements.txt 概况 (18 项)

```
 1. fastapi>=0.115.0,<0.116.0      7. python-jose[cryptography]>=3.3.0   13. langchain-openai>=0.3.0
 2. uvicorn[standard]>=0.32.0       8. bcrypt>=5.0.0                      14. langchain-community>=0.3.0
 3. sqlalchemy>=2.0.36              9. python-multipart>=0.0.18            15. langgraph>=0.2.0
 4. aiomysql>=0.2.0                10. apscheduler>=3.10.0                 16. faiss-cpu>=1.9.0
 5. pydantic>=2.10.0               11. httpx>=0.28.0                       17. sentence-transformers>=3.0.0
 6. pydantic-settings>=2.6.0       12. langchain>=0.3.0                    18. python-magic>=0.4.27
```

---

## 二、CRITICAL — 缺失依赖（app 无法启动或核心功能静默故障）

### 🔴 C1. `email-validator` — 未列出，必定触发 ImportError

| 项目 | 详情 |
|------|------|
| **严重级别** | CRITICAL |
| **使用位置** | `schemas/auth.py:1` — `from pydantic import BaseModel, Field, EmailStr, model_validator` |
| **使用场景** | `SendCodeRequest(email: EmailStr)`、`RegisterRequest(email: EmailStr)`、`LoginRequest(email: EmailStr)`、`ResetPasswordRequest(email: EmailStr)` — 认证全部 4 个请求 Schema 都依赖 EmailStr |
| **故障现象** | 一旦任何代码路径触发 `schemas/auth.py` 的导入（即首次访问任何 auth 端点），pydantic v2 抛出：`ImportError: email-validator is not installed, run pip install pydantic[email]` |
| **影响范围** | **整个认证模块不可用** — 注册、登录、发送验证码、重置密码全部报 500 |
| **触发时机** | FastAPI 启动时不会报错（auth router 在 main.py 中被 import），但首次请求时路由函数签名中的 `body: SendCodeRequest` 被解析，pydantic 尝试校验 EmailStr 字段 → ImportError |
| **修复** | `requirements.txt` 添加 `email-validator>=2.1.0` |

**根因分析**:
- pydantic 的 `EmailStr` 类型在 v2 中将 `email-validator` 从必选依赖改为可选依赖
- 安装 pydantic 时不会自动安装 email-validator
- 当前项目在开发环境中可能已全局安装了 email-validator（通过其他项目），所以作者未察觉缺失

---

### 🔴 C2. `python-dotenv` — 未列出，.env 配置文件静默不加载

| 项目 | 详情 |
|------|------|
| **严重级别** | CRITICAL |
| **使用位置** | `config.py:75` — `model_config = {"env_file": ".env", "env_file_encoding": "utf-8", "extra": "ignore"}` |
| **使用场景** | pydantic-settings 的 `BaseSettings` 通过 `env_file` 参数指定从 `.env` 文件加载环境变量 |
| **故障现象** | **取决于 pydantic-settings 版本**：<br>• pydantic-settings < 2.4.0：**静默跳过**，不加载 `.env`，所有配置回退到代码默认值<br>• pydantic-settings >= 2.4.0：抛出 `ImportError: python-dotenv is not installed` |
| **影响范围** | `.env` 中所有配置失效，后果极其严重：<br>• `DB_PASSWORD` → 空字符串 `""`，数据库无法连接<br>• `ZHIPU_API_KEY` → 空字符串 `""`，LLM 调用全部失败<br>• `JWT_SECRET` → `"change-me-in-production-use-a-long-random-string"`（默认值），**所有人可伪造 token**<br>• `SMTP_PASSWORD` → 空字符串，邮件发送失败 |
| **为什么开发环境没发现** | pydantic-settings 的依赖树中 python-dotenv 是 optional，但很多其他包（如 jupyter、IPython）会间接安装它。在作者的开发环境中可能碰巧已安装 |
| **修复** | `requirements.txt` 添加 `python-dotenv>=1.0.0` |

**根因分析**:
- pydantic-settings 从 2.0 起将 python-dotenv 声明为 optional 依赖（`[dotenv]` extra）
- 不 `pip install pydantic-settings[dotenv]` 就不会自动安装
- 当前 requirements.txt 用的是 `pydantic-settings>=2.6.0`，不带 extra

---

## 三、HIGH — 缺失依赖（特定场景性能退化或功能降级）

### 🟠 H1. `aiofiles` — 未列出，文件服务缺少异步 I/O

| 项目 | 详情 |
|------|------|
| **严重级别** | HIGH |
| **使用位置** | `main.py:185` — `app.mount("/uploads", StaticFiles(directory=settings.UPLOAD_DIR), name="uploads")` |
| **使用场景** | FastAPI 的 `StaticFiles` 用于挂载上传文件目录，提供图片等静态资源访问 |
| **故障现象** | 无 `aiofiles` 时，`StaticFiles` 回退到同步文件 I/O（`open()` → `read()`），在高并发下会阻塞 event loop |
| **影响范围** | 所有上传图片的加载请求（美食图片、非遗图片、社区帖子图片、用户头像等）在高并发时阻塞其他异步任务 |
| **修复** | `requirements.txt` 添加 `aiofiles>=24.0.0`（FastAPI 官方推荐） |

**补充**: 在 Linux 环境下，无 aiofiles 时 StaticFiles 使用 `os.sendfile()` 零拷贝，性能尚可。但在 Windows 下（当前平台），同步 I/O 会成为明显瓶颈。

---

## 四、MEDIUM — 应显式声明版本范围的直接依赖

这些包在代码中被**直接 import**，但在 requirements.txt 中仅作为其他包的**传递依赖**存在。如果父包升级改变依赖策略，可能导致版本冲突或缺失。

### 🟡 M1. `langchain-core` — 7 个文件直接导入，但未显式声明

```
直接导入文件:                    导入内容:
  ai/cs_agent.py                  ChatPromptTemplate, MessagesPlaceholder, RunnableWithMessageHistory,
                                  BaseChatMessageHistory, HumanMessage, AIMessage
  ai/food_recommend.py            JsonOutputParser
  ai/agent_tools.py               tool
  ai/vector_store.py              Document
  ai/prompts/recommend.py         ChatPromptTemplate
  ai/agents/food_agent.py         (via ai.llm and ai.agent_tools)
  ai/agents/hotel_agent.py        (via ai.llm and ai.agent_tools)
```

| 风险 | 说明 |
|------|------|
| 版本漂移 | `langchain>=0.3.0` 的上界无限制。langchain 0.4.x 可能依赖 `langchain-core>=0.4`，而代码中用到的 API 可能在 0.4 中被废弃 |
| 修复 | 添加 `langchain-core>=0.3.0,<0.4.0` 显式锁定 |

### 🟡 M2. `numpy` — faiss/sentence-transformers 的底层依赖，未锁定

- 虽无代码直接 `import numpy`，但 `faiss-cpu` 和 `sentence-transformers` 依赖特定版本的 numpy
- `sentence-transformers>=3.0.0` 依赖 `torch>=2.0.0` → 进一步依赖数十个 C/CUDA 包
- **建议**: 添加 `numpy>=1.26.0,<2.0.0` 防止 faiss-cpu 与 numpy 2.x 的兼容性问题

---

## 五、UNUSED — 已列出但在代码中无任何使用的依赖

### ⚪ U1. `python-magic` — 已在 requirements.txt 但代码中零使用

| 项目 | 详情 |
|------|------|
| **requirements.txt** | 第 18 行: `python-magic>=0.4.27` |
| **代码扫描** | 搜索 `import magic` / `python-magic` / `python_magic` → **0 结果** |
| **现状** | 上传文件验证（`utils/upload.py:54-61`）仅检查扩展名，未使用 magic bytes 验证文件内容类型 |
| **判断** | 这是一个 **提前添加但尚未使用** 的依赖。前次审计修复计划 P2-20 提到要添加 `python-magic`，说明开发者也意识到了这个需求 |
| **建议** | 保留（后续上传安全加固会用到），或暂移除并注释说明 |

---

## 六、依赖版本策略问题

### 📋 V1. 6 个 AI 核心包无版本上界（重大风险）

以下包的版本约束只有 `>=`，无 `<`：

| 包 | 当前约束 | 风险 |
|----|---------|------|
| `langchain` | `>=0.3.0` | langchain 生态以 API 不稳定著称，0.3 → 0.4 可能大量 breaking changes |
| `langchain-openai` | `>=0.3.0` | ChatOpenAI 接口可能被重构 |
| `langchain-community` | `>=0.3.0` | FAISS/HuggingFaceEmbeddings 包装可能改名或废弃 |
| `langgraph` | `>=0.2.0` | StateGraph API 在 0.2 → 0.3 已有 breaking changes |
| `faiss-cpu` | `>=1.9.0` | 相对稳定，但 2.0 可能改变索引 API |
| `sentence-transformers` | `>=3.0.0` | 预训练模型名称/API 可能改变 |

**推荐**: 全部添加 `<0.4.0` 上界，防止 CI/生产环境自动拉取不兼容的新主版本。

### 📋 V2. `sentence-transformers>=3.0.0` 的依赖爆炸

`sentence-transformers` 的传递依赖链：
```
sentence-transformers
├── torch>=2.0.0          (~2.5 GB)
│   ├── numpy
│   ├── nvidia-cuda-*     (GPU only)
│   └── ...
├── transformers>=4.34.0  (~1 GB)
│   ├── tokenizers
│   ├── huggingface-hub
│   └── safetensors
├── scikit-learn
├── scipy
└── Pillow
```

总计拉入 **~4-6 GB** 的依赖，其中 `torch` 和 `transformers` 是绝对的大头。当前项目只用 `sentence-transformers` 来加载 `BAAI/bge-small-zh-v1.5`（384 维轻量模型），实际上可以不依赖完整的 sentence-transformers 安装。

**建议**:

```diff
- sentence-transformers>=3.0.0
+ # sentence-transformers>=3.0.0  # 注释掉，改用轻量方案
```

如果 `HuggingFaceEmbeddings` 支持直接传模型名（让 langchain 内部加载），可以保持；但应该：
1. 添加 `transformers>=4.34.0,<5.0.0` 和 `torch>=2.0.0` 显式声明
2. 或切换到 `fastembed` 作为更轻量的 embedding 后端

---

## 七、最终统计

```
CRITICAL (app 不工作)    ████████████████  2 项  — email-validator, python-dotenv
HIGH (性能/功能降级)      ██████            1 项  — aiofiles
MEDIUM (应显式声明)       ██████            2 项  — langchain-core, numpy
UNUSED (声明但未用)       ██                1 项  — python-magic
VERSION (策略问题)        ██████            2 项  — 无上界(6包), sentence-transformers过重
```

**修正后的 requirements.txt** 应新增 5 项，从 18 项变为 23 项。

---

## 八、修正后的 requirements.txt（完整版）

```txt
# ── Web 框架 ──
fastapi>=0.115.0,<0.116.0
uvicorn[standard]>=0.32.0

# ── 数据库 ──
sqlalchemy>=2.0.36,<3.0.0
aiomysql>=0.2.0

# ── 数据校验 ──
pydantic>=2.10.0,<3.0.0
pydantic-settings>=2.6.0,<3.0.0
email-validator>=2.1.0              # ← 新增 CRITICAL: pydantic EmailStr 必需

# ── 认证 ──
python-jose[cryptography]>=3.3.0
bcrypt>=5.0.0

# ── 配置 & 文件 ──
python-dotenv>=1.0.0                # ← 新增 CRITICAL: pydantic-settings 加载 .env 必需
python-multipart>=0.0.18
aiofiles>=24.0.0                    # ← 新增 HIGH: StaticFiles 异步文件服务

# ── 任务调度 ──
apscheduler>=3.10.0

# ── HTTP 客户端 ──
httpx>=0.28.0

# ── AI / LLM ──
langchain>=0.3.0,<0.4.0
langchain-core>=0.3.0,<0.4.0       # ← 新增 MEDIUM: 7 个文件直接导入，应显式锁定
langchain-openai>=0.3.0,<0.4.0
langchain-community>=0.3.0,<0.4.0

# ── Agent 框架 ──
langgraph>=0.2.0,<0.4.0

# ── 向量检索 ──
faiss-cpu>=1.9.0
sentence-transformers>=3.0.0

# ── 科学计算（sentence-transformers / faiss 的底层依赖，显式锁定） ──
numpy>=1.26.0,<2.0.0               # ← 新增 MEDIUM: faiss-cpu 兼容性

# ── 文件上传安全（后续加固使用） ──
python-magic>=0.4.27
```

---

## 九、验证方法

```bash
# 1. 创建临时 venv 验证依赖完整性
cd backend
python -m venv /tmp/test_venv
source /tmp/test_venv/bin/activate  # Windows: \tmp\test_venv\Scripts\activate
pip install -r requirements.txt

# 2. 验证 email-validator 可用
python -c "from pydantic import EmailStr; print('OK: EmailStr works')"

# 3. 验证 .env 可加载
python -c "from config import get_settings; s = get_settings(); print(f'DB_HOST={s.DB_HOST}')"
# 应输出 .env 中的实际值，而非空字符串

# 4. 验证所有关键模块可导入
python -c "
from ai.llm import get_llm
from ai.embeddings import get_embedding_model
from ai.vector_store import load_knowledge_base
from ai.trip_graph import get_trip_graph
from utils.email_sender import send_verification_code
from schemas.auth import SendCodeRequest
print('All critical imports OK')
"

# 5. 启动 app 确认无 ImportError
uvicorn main:app --host 0.0.0.0 --port 8000 &
sleep 3
curl http://localhost:8000/api/v1/auth/health  # 或其他健康检查端点
```

---

## 十、与上次审计的关联

| 上次审计发现 | 与本次依赖分析的关联 |
|-------------|-------------------|
| P0-1: `.env` 密钥泄露 | C2 修复后 `.env` 才能被正确加载 |
| P1-6: AI/上传端点无认证 | 依赖 `python-jose` + `bcrypt` — 已正确列出 ✅ |
| P1-9: SMTP 同步阻塞 | 仅用 stdlib `smtplib`，不依赖第三方异步 SMTP 库 ✅ |
| P2-20: 文件内容验证 | U1 `python-magic` 已提前添加但未使用，等 P2-20 修复后启用 |
| P1-12: Element Plus tree-shaking | 前端问题，与后端依赖无关 |
