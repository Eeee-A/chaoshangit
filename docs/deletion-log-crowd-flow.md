# 人流功能删除日志 (Crowd Flow Deletion Log)

> **删除日期**: 2026-07-16  
> **删除原因**: 无法实时获取人流数据（百度地图 POI API 权限问题），且百度 API `status=240` 表示需要开通"地点检索"服务  
> **决定**: 完全删除所有人群密度/人流监控功能，未来如需恢复可参考本文档重新实现

---

## 一、删除概览

| 类别 | 删除/修改文件数 | 说明 |
|------|----------------|------|
| 整个文件删除 | 4 | Python模块 + Vue组件 + 2个种子SQL |
| 后端Python修改 | 14 | 模型/路由/AI/scheduler/配置 |
| 前端JS/Vue修改 | 16 | API层/Store/Adapter/组件/视图 |
| 数据库脚本 | 4 | DDL + 种子数据（含前端副本） |
| 配置文件 | 2 | .env + .env.example |
| **合计** | **40** | |

---

## 二、整个文件删除（4 个文件）

| 文件 | 行数 | 说明 |
|------|------|------|
| `backend/utils/crowd_fetcher.py` | ~330 | 百度POI热度获取 + 模拟数据生成 |
| `frontend/src/components/business/CrowdChart.vue` | ~120 | ECharts 人流柱状图组件 |
| `data/seed_crowd_locations.sql` | 33 | 人流监测点种子数据 |
| `frontend/data/seed_crowd_locations.sql` | 33 | 重复副本 |

---

## 三、后端代码修改（14 个文件）

### 3.1 数据模型层

| 文件 | 改动内容 |
|------|---------|
| `backend/models/dashboard.py` | 删除 `CrowdRecord` 和 `CrowdLocation` ORM 类；仅保留 `WeatherRecord` |
| `backend/models/__init__.py` | 移除 `CrowdRecord`, `CrowdLocation` 导入和 `__all__` 导出 |

### 3.2 Schema 层

| 文件 | 改动内容 |
|------|---------|
| `backend/schemas/dashboard.py` | 删除 `CrowdOut`、`CrowdGeoOut`、`CrowdQuery` Pydantic 类；更新模块文档字符串 |
| `backend/schemas/__init__.py` | 移除 `CrowdOut`、`CrowdQuery` 导入和导出 |

### 3.3 路由层

| 文件 | 删除的端点 |
|------|-----------|
| `backend/routers/dashboard.py` | `GET /dashboard/crowd`、`GET /dashboard/crowd/history`、`GET /dashboard/crowd/geo` |
| `backend/routers/admin.py` | `GET /admin/crowd-logs`、`POST /admin/generate-crowd`、`POST /admin/refresh-poi-popularity` |

**dashboard.py 额外修改**:
- `get_overview()` 简化：移除 `CrowdRecord` 查询，`hot_regions` 固定返回空数组 `[]`
- 移除 `CrowdRecord`, `CrowdLocation` 导入

**admin.py 额外修改**:
- settings 响应中移除 `baidu_configured` 字段
- `sensitive_fields` 中移除 `baidu_map_ak`

### 3.4 AI 流水线

| 文件 | 改动内容 |
|------|---------|
| `backend/ai/route_enricher.py` | 删除 `_query_nearby_crowd()` 函数（~35行）；移除 enrichment dict 中的 `crowd` 字段；`_empty_result()` 中移除 `"crowd": []`；清理注释中的"人流" |
| `backend/ai/trip_agent.py` | 删除 `route_crowd` SSE 事件 yield（2行）；清理注释 |
| `backend/ai/refine_agent.py` | 删除 `route_crowd` SSE 事件 yield（2行） |

### 3.5 工具与配置

| 文件 | 改动内容 |
|------|---------|
| `backend/utils/weather_fetcher.py` | 删除 `generate_crowd` 和 `refresh_poi_popularity` scheduler jobs；更新文档字符串；保留 `random` 导入（`_insert_mock_weather_row` 仍需 `random.uniform()`） |
| `backend/main.py` | 删除 startup 中的 `refresh_poi_popularity` 预热调用 |
| `backend/config.py` | 删除 `BAIDU_MAP_AK` 字段及其注释；更新 `ENABLE_ROUTE_ENRICHER` 注释 |
| `backend/seed.py` | 删除 `CROWD_RECORDS` 列表（18条）；删除插入 `crowd_records` 的事务块；删除打印行 |
| `backend/run_seed.py` | 删除 `crowd_locations` 种子插入块（18条+验证）；删除验证 SELECT 和 print |

---

## 四、前端代码修改（16 个文件）

### 4.1 API 层

| 文件 | 删除的方法 |
|------|-----------|
| `frontend/src/api/dashboard.js` | `crowd()`、`crowdGeo()` |
| `frontend/src/api/admin.js` | `crowdLogs()`、`generateCrowd()` |
| `frontend/src/api/index.js` | 注释中移除 `crowd` 引用 |

### 4.2 状态管理 & SSE

| 文件 | 改动内容 |
|------|---------|
| `frontend/src/stores/chat.js` | `enrichment` 注释和 JSDoc 中移除 `crowd` |
| `frontend/src/composables/useSSE.js` | 删除 `onRouteCrowd` 回调参数；删除 `route_crowd` case 分支 |

### 4.3 工具函数

| 文件 | 改动内容 |
|------|---------|
| `frontend/src/utils/mapAdapter.js` | 删除 `T.CROWD` 类型常量；删除 `crowdToHeatmap()` 函数（保留空壳兼容）；删除 `crowdLocationsToMarkers()` 函数；`planToMapData()` 中 `heatmapData` 改为空数组；`platformDataToMapData()` 移除 `crowd` 参数；`enrichmentToMarkers()` 移除人流 markers 段；更新 JSDoc 注释 |

### 4.4 业务组件

| 文件 | 改动内容 |
|------|---------|
| `frontend/src/components/business/TripCard.vue` | 删除模板中的人流 enrichment 区块（10行）；删除 `crowdLevelEmoji()` 函数；删除 `.enrich-chip.crowd` CSS |
| `frontend/src/components/business/ChatWidget.vue` | 删除 `onRouteCrowd` SSE 回调；删除人流 HTML 生成段（~10行）；删除 `.enrich-chip.crowd` CSS |

### 4.5 通用组件

| 文件 | 改动内容 |
|------|---------|
| `frontend/src/components/common/MapContainer.vue` | `buildInfoWindowContent()` 中 `colorMap` 删除 `'人流': '#909399'`；保留 heatmap 渲染能力（供未来使用） |

### 4.6 页面视图

| 文件 | 改动内容 |
|------|---------|
| `frontend/src/views/Home.vue` | `discoveryData` 中删除 `crowd: []`；`loadDiscoveryMap()` 移除 `crowdRes`/`dashboardApi.crowdGeo()` 调用；`MapContainer` 移除 `heatmapData` prop；分类描述改为"实时天气 · 热门排行" |
| `frontend/src/views/dashboard/DashboardSmall.vue` | 删除整个人流 section（模板 ~25行）；删除 `crowdData`/`crowdError`/`crowdColor()`/`crowdLabel()`/`loadCrowd()`；`hot_regions` 中移除 `crowd_level` 显示；删除 `.crowd-list`/`.crowd-item`/`.crowd-location`/`.crowd-label` CSS |
| `frontend/src/views/admin/AdminDashboardData.vue` | 删除"生成人流模拟数据"按钮；删除 CrowdChart 图表卡片；删除 `CrowdChart` 导入；删除 `crowdData`/`crowdLoading`/`loadCrowd()`/`generateCrowd()` |
| `frontend/src/views/trip/TripCreate.vue` | 删除发现统计中的"热门点"计数；`discoveryData` 中删除 `crowd: []`；删除 `dashboardApi.crowdGeo()` API 调用；**保留所有 `crowd_type`（出行同伴）相关代码** |
| `frontend/src/views/CustomerService.vue` | 删除 SSE switch 中的 `route_crowd` case；删除行程卡片中的人流 enrichment badge；删除 `.enrich-badge.crowd` CSS |

---

## 五、数据库脚本修改（4 个文件）

| 文件 | 删除的表/数据 |
|------|-------------|
| `data/init_db.sql` | `crowd_records` DDL（12行）、`crowd_locations` DDL（10行） |
| `data/seed_data.sql` | `crowd_records` INSERT（17条记录） |
| `frontend/data/init_db.sql` | 同上（前端副本） |
| `frontend/data/seed_data.sql` | 同上（前端副本） |

---

## 六、配置文件修改（2 个文件）

| 文件 | 删除的内容 |
|------|-----------|
| `backend/.env` | `BAIDU_MAP_AK=OLv01tiU2weDvwEvkDWsQHBnXgTsqokn` |
| `backend/.env.example` | 百度地图开放平台配置段（4行） |

---

## 七、保留与未修改

### 7.1 保留的 `crowd_type` 字段（出行同伴类型）

以下文件中的 `crowd_type` **并非人流数据**，而是出行同伴类型（solo/couple/family/friends），已**全部保留**：

| 文件 | 说明 |
|------|------|
| `backend/models/trip.py` | TripPlan 模型的 crowd_type 字段 |
| `backend/schemas/trip.py` | TripCreate/TripOut 的 crowd_type |
| `backend/routers/trip.py` | trip 路由参数 |
| `backend/services/trip_service.py` | 行程服务 |
| `backend/ai/trip_graph.py` | LangGraph state |
| `backend/ai/agents/orchestrator.py` | orchestrator agent |
| `backend/ai/agents/route_agent.py` | route agent |
| `backend/ai/intent_router.py` | intent router |
| `backend/ai/prompts/trip.py` | trip prompts |
| `backend/ai/prompts/intent.py` | intent prompts |
| `frontend/src/stores/trip.js` | 前端 trip store |
| `frontend/src/views/trip/TripCreate.vue` | `crowd_number_options`、`form.crowd_type` |
| `backend/verify_quality.py` | 质量验证脚本 |
| `backend/alembic/versions/` | 数据库迁移（历史记录，未修改） |

### 7.2 未修改的历史文件

| 文件 | 原因 |
|------|------|
| `backend/alembic/versions/a97e6d03769f_initial.py` | 数据库迁移历史，记录已有变更，不应修改 |
| `docs/superpowers/specs/2026-07-14-comprehensive-audit-remediation.md` | 第三方审计报告，不应修改 |

### 7.3 保留的空壳函数

| 函数 | 位置 | 原因 |
|------|------|------|
| `crowdToHeatmap()` | `frontend/src/utils/mapAdapter.js` | 保留空函数返回 `[]`，避免旧导入报错 |

---

## 八、影响的 API 端点

以下端点已**完全删除**，调用将返回 404：

| 方法 | 路径 | 原用途 |
|------|------|--------|
| GET | `/api/v1/dashboard/crowd` | 人流数据查询 |
| GET | `/api/v1/dashboard/crowd/history` | 人流历史数据 |
| GET | `/api/v1/dashboard/crowd/geo` | 人流监测点坐标 |
| GET | `/api/v1/admin/crowd-logs` | 人流数据日志 |
| POST | `/api/v1/admin/generate-crowd` | 手动生成人流模拟数据 |
| POST | `/api/v1/admin/refresh-poi-popularity` | 刷新POI热度 |

### 受影响的 SSE 事件

以下 SSE 事件类型已**不再发送**：

| 事件类型 | 原用途 |
|----------|--------|
| `route_crowd` | 路线人流量数据推送 |

### 受影响的响应字段

| 端点 | 字段 | 变化 |
|------|------|------|
| `GET /api/v1/dashboard/overview` | `hot_regions` | 固定返回 `[]` |
| `GET /api/v1/admin/settings` | `baidu_configured` | 已移除 |

---

## 九、文档更新

以下文档仍包含历史参考文献中的人流相关内容，已添加 `> ⚠️ **已废弃**: 人流功能已于 2026-07-16 删除` 标记：

| 文档 | 参考行数 |
|------|----------|
| `技术文档/一人开发精简文档.md` | ~33 处 |
| `技术文档/前端组件设计文档.md` | ~20 处 |
| `技术文档/部署文档.md` | ~5 处 |
| `AI流程规划方案.txt` | ~30 处 |
| `frontend/前端组件层级关系.txt` | ~4 处 |
| `frontend/重构计划-进度跟踪.md` | ~1 处 |

---

## 十、恢复指南

如需在未来恢复人流功能，需要：

### 10.1 数据库
```sql
-- 从 git history 恢复 data/init_db.sql 中的 crowd_records 和 crowd_locations DDL
-- 重新运行 alembic 或手动建表
```

### 10.2 后端
1. 恢复 `backend/utils/crowd_fetcher.py`（从 git history）
2. 恢复 `backend/models/dashboard.py` 中的 `CrowdRecord`/`CrowdLocation` 模型
3. 恢复 `backend/schemas/dashboard.py` 中的 `CrowdOut`/`CrowdGeoOut`/`CrowdQuery`
4. 恢复 `backend/routers/dashboard.py` 中的 3 个 crowd 端点
5. 恢复 `backend/routers/admin.py` 中的 3 个 crowd 端点
6. 恢复 `backend/ai/route_enricher.py` 中的 `_query_nearby_crowd()` 函数
7. 恢复 `backend/utils/weather_fetcher.py` 中的 2 个 scheduler jobs
8. 恢复 `backend/config.py` 中的 `BAIDU_MAP_AK` 字段
9. 恢复 `backend/main.py` 中的 startup 预热
10. 配置有效的百度地图 AK（需开通"地点检索"服务）

### 10.3 前端
1. 恢复 `frontend/src/components/business/CrowdChart.vue`（从 git history）
2. 恢复 `frontend/src/api/dashboard.js` 中的 `crowd()`/`crowdGeo()`
3. 恢复 `frontend/src/api/admin.js` 中的 `crowdLogs()`/`generateCrowd()`
4. 恢复各组件/视图中的 crowd 相关 UI 代码
5. 恢复 `frontend/src/utils/mapAdapter.js` 中的完整函数

### 10.4 注意
- `crowd_type`（出行同伴类型）从未被删除，可直接使用
- `MapContainer.vue` 的 heatmap 渲染能力仍然存在，可直接使用
- 数据库 migration 历史保持完整，新建表时注意版本号

---

## 十一、变更记录

| 日期 | 变更 | 执行人 |
|------|------|--------|
| 2026-07-16 | 初始删除 — 完全移除人流功能 | Claude Code |
| 2026-07-16 | 全面验证：后端 import 检查 + 前端 `vite build` 通过；修复 MapContainer.vue heatmapData 注释；确认无遗漏引用 | Claude Code |
