# 嶺海潮韵——AI驱动的一站式潮汕文化宣传服务平台

本分支提供课程答辩使用的 V7 源码快照。它包含前端、后端、自动化测试、数据库结构及文化知识原文。运行基线为 V7 的 515aa9dc 加第十二轮本机验收时的更改。前端最终构建标记为 folio47。

## 如何对照答辩内容

| 主题 | 实现位置 |
| --- | --- |
| 文化资料与问答 | backend/ai/knowledge、backend/ai/vector_store.py、backend/ai/cs_agent.py |
| 路线生成分支和并发任务 | backend/ai/trip_agent.py、backend/ai/LYH_parallel.py、backend/ai/model_selector.py |
| 候选筛选与每日排程 | backend/ai/LYH_planning.py、backend/ai/LYH_itinerary.py |
| 分段返回与路书保存 | backend/routers/trip.py、frontend/src/views/trip/TripCreate.vue |
| 道路复用及复算 | backend/routers/LYH_roadRelay.py、frontend/src/composables/useRouteDriving.js、frontend/src/utils/LYH_roadGate.js、frontend/src/utils/LYH_schedule.js |
| 测试 | backend/tests、frontend/tests |

124 号路书的 9.1 秒首套、10.2 秒三套和 25.2 秒完成道路核验来自同一次本机观测，均从点击生成起算。地点数据、模型、网络和地图服务会影响结果。

## 本地配置

1. 准备独立的 MySQL 数据库和 Python 3.12 环境。在 backend 下安装 requirements.txt 中的依赖。Linux 上请用系统 libmagic 和对应的 python-magic 包，排除仅适用于 Windows 的 python-magic-bin。
2. 参考 backend/.env.example 在本地配置数据库、独立的 JWT 密钥和需要的模型服务。公开环境在首次启动前务必设置 SEED_DEMO_DATA=false，禁止导入演示用户或沿用示例口令。另按 backend/config.py 配置邮件等服务。
3. 在进程环境中设置 LYH_PLACES_DB，指向获准使用的地点库。导入逻辑见 backend/LYH_import_places.py。按需要另行准备本地向量模型和授权的文化资源。知识索引可从 ai/knowledge 重建。
4. 在 backend 目录执行 `python -m uvicorn main:app --host 127.0.0.1 --port 8000`。请使用单个后端工作进程以保持进程内协调逻辑一致。
5. 在 frontend 目录参考 .env.example 配置 API 和地图服务。执行 `npm ci`、`npm run build`。部署 dist 时应配置 API 反向代理、SSE 流式传输和道路查询限流入口。

## 数据边界

本分支不分发本机配置、用户数据库、原始商家批量数据、用户上传、模型权重和本地构建缓存。空数据库不会还原答辩中的商家、历史路书和用户操作记录。生产环境需要单独配置合法数据源、静态资源和服务凭据。
