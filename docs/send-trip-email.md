# 发送行程到邮箱 — 功能实现文档

> 实施日期：2026-07-14
> 关联会话：f47f8416-63c2-47c9-a436-d23b162c5c39

---

## 1. 功能概述

用户可将 AI 生成的行程规划（含地图路线截图）一键发送到注册邮箱。交互式地图无法在邮件客户端中渲染，因此前端通过 `MapContainer.getCanvas()` 获取高德地图 WebGL Canvas 并转为 base64 PNG 内嵌图片发送。若截图获取失败，自动降级为纯文字邮件。

### 按钮位置

| 位置 | 页面 | 触发条件 | 说明 |
|------|------|----------|------|
| 位置 1 | `TripCreate.vue` | AI 生成 → 点击"💾 保存到我的行程" → 保存成功后按钮变为"📧 发送行程到邮箱" | 含地图截图 |
| 位置 2 | `TripDetail.vue` | 在地图区块上方，始终可见 | 含地图截图（若地图已渲染） |

---

## 2. 改动文件清单

| # | 文件 | 类型 | 说明 |
|---|------|------|------|
| 1 | `backend/utils/email_sender.py` | 修改 + 新增 | `_send_email()` 增加 `html_body` 参数；新增 `send_trip_email()` 构建 HTML 邮件 |
| 2 | `backend/schemas/trip.py` | 新增 | `TripSendEmailRequest` Schema |
| 3 | `backend/routers/trip.py` | 新增 | `POST /trip/plans/{plan_id}/send-email` 端点 |
| 4 | `frontend/src/api/trip.js` | 新增 | `sendEmail(id, data)` API 方法 |
| 5 | `frontend/src/components/business/TripCard.vue` | 修改 | 新增 `saved`/`sendingEmail` props + `sendEmail` emit + 条件按钮 |
| 6 | `frontend/src/views/trip/TripCreate.vue` | 修改 | 位置 1：追踪保存 ID + `sendTripEmail()` 函数 + 状态清理 |
| 7 | `frontend/src/views/trip/TripDetail.vue` | 修改 | 位置 2：邮件按钮 + `detailMapRef` + `sendTripEmail()` 函数 |

---

## 3. 数据流

```
┌─────────────────────────────────────────────────────────────────┐
│                          前端                                    │
│                                                                  │
│  用户点击 "📧 发送行程到邮箱"                                       │
│    │                                                             │
│    ├─ MapContainer.getMapCanvas()                                │
│    │   └─ map?.getCanvas?.() → HTMLCanvasElement                 │
│    │       └─ canvas.toDataURL('image/png')                      │
│    │           └─ .replace(/^data:image\/png;base64,/, '')       │
│    │               → 纯 base64 字符串                             │
│    │                                                             │
│    └─ tripApi.sendEmail(planId, {                                │
│         plan_content: { plans: [...], origin: "广州" },           │
│         map_image_base64: "iVBORw0KG..."  | null                 │
│       })                                                         │
│         │                                                         │
└─────────┼─────────────────────────────────────────────────────────┘
          │  POST /api/v1/trip/plans/{plan_id}/send-email
          │
┌─────────┼─────────────────────────────────────────────────────────┐
│         │                    后端                                  │
│         ▼                                                        │
│  send_trip_to_email()                                            │
│    ├─ 校验行程归属 (user_id == current_user.id)                    │
│    ├─ 校验用户邮箱 (current_user.email 不为空)                      │
│    └─ send_trip_email(user.email, plan_content, map_image_base64) │
│         │                                                         │
│         ├─ 解析 trip_data → 行程标题/每日活动/费用/贴士             │
│         ├─ 构建 HTML 模板（内联 CSS）                              │
│         │   ├─ 有 base64 → <img src="data:image/png;base64,...">  │
│         │   └─ 无 base64 → "地图信息请在平台内查看" 提示            │
│         └─ _send_email(to, subject, body, html_body=html)         │
│              └─ msg.add_alternative(html, subtype="html")         │
│                   └─ SMTP_SSL → 163 邮箱发送                       │
└──────────────────────────────────────────────────────────────────┘
```

---

## 4. 后端改动详情

### 4.1 `backend/utils/email_sender.py`

#### `_send_email()` 签名变更

```python
# 旧
def _send_email(to_email: str, subject: str, body: str) -> bool:

# 新
def _send_email(to_email: str, subject: str, body: str, html_body: str | None = None) -> bool:
```

新增逻辑：
```python
if html_body:
    msg.add_alternative(html_body, subtype="html")
```

向后兼容：`html_body` 有默认值 `None`，原有 `send_verification_code()` 调用不受影响。

#### `send_trip_email()` 新增函数

```python
def send_trip_email(
    to_email: str,
    trip_data: dict,             # { plans: [...], origin: "广州" }
    map_image_base64: str | None = None
) -> bool:
```

从 `trip_data` 中提取的字段：

| trip_data 路径 | 邮件中的展示 |
|---------------|-------------|
| `plans[0].title` / `plans[0].theme` | 邮件标题和正文标题 |
| `plans[0].summary` | 行程摘要 |
| `plans[0].days[].day` / `title` / `activities` | 每日行程表格（时间/名称/描述/费用） |
| `plans[0].estimated_cost` | 费用明细表（交通/住宿/餐饮/门票/合计） |
| `plans[0].transport.to` / `return` | 交通方案（去程/返程） |
| `plans[0].hotels[]` | 推荐住宿（最多 3 家） |
| `plans[0].tips[]` | 出行贴士列表 |
| `origin` | 出发地 |

### 4.2 `backend/schemas/trip.py`

```python
class TripSendEmailRequest(BaseModel):
    """发送行程到邮箱请求。"""
    plan_content: dict                                    # 行程数据（前端当前展示的方案）
    map_image_base64: Optional[str] = None                # 地图 Canvas base64 截图
```

### 4.3 `backend/routers/trip.py`

新增端点（位于 `delete_trip_plan` 之后，`_generate_plan` 之前）：

```
POST /trip/plans/{plan_id}/send-email
```

**校验链**：
1. 行程存在且属于当前用户 → 否则 404
2. 当前用户已绑定邮箱 → 否则 400
3. `send_trip_email()` 返回 True → 否则 500

**Import 新增**：`TripSendEmailRequest` 加入 `schemas.trip` 导入行。

---

## 5. 前端改动详情

### 5.1 `frontend/src/api/trip.js`

```javascript
sendEmail(id, data) { return api.post(`/trip/plans/${id}/send-email`, data) },
```

响应经 `request.js` 拦截器自动解包 `{ code, message, data }` → 直接返回 `data`。

### 5.2 `frontend/src/components/business/TripCard.vue`

**新增 Props**：

| Prop | 类型 | 默认值 | 说明 |
|------|------|--------|------|
| `saved` | Boolean | `false` | 控制按钮切换：true 显示发送邮件，false 显示保存 |
| `sendingEmail` | Boolean | `false` | 发送邮件按钮 loading 状态 |

**新增 Emit**：`sendEmail` — 发射时携带 `currentPlan` 对象。

**模板改动**（action bar 第一个按钮）：

```html
<el-button v-if="saved" type="primary" size="small"
  :loading="sendingEmail"
  @click="$emit('sendEmail', currentPlan)">
  📧 发送行程到邮箱
</el-button>
<el-button v-else type="primary" size="small"
  @click="$emit('save', currentPlan)"
  :disabled="!currentPlan || !savingEnabled">
  💾 保存到我的行程
</el-button>
```

### 5.3 `frontend/src/views/trip/TripCreate.vue` — 位置 1

**新增状态**：
```javascript
const savedTripId = ref(null)     // 保存成功后记录 plan ID
const sendingEmail = ref(false)   // 邮件发送 loading
```

**`savePlan()` 改动** — 捕获返回结果中的 `id`：
```javascript
let result = null
if (draftId.value) {
  result = await tripApi.updatePlan(draftId.value, { ...payload, status: 'generated' })
  draftId.value = null
  tripStore.draftId = null
} else {
  result = await tripApi.importPlan(payload)
}
savedTripId.value = result?.id || draftId.value  // 新增
hasBeenSaved.value = true
```

**新增 `sendTripEmail(plan)` 函数**：
```javascript
async function sendTripEmail(plan) {
  if (!plan) { ElMessage.warning('没有可发送的行程'); return }
  if (!savedTripId.value) { ElMessage.warning('请先保存行程'); return }
  sendingEmail.value = true
  try {
    let mapBase64 = null
    try {
      const mapCanvas = resultMapRef.value?.getMapCanvas?.()   // 侧边栏小地图
      if (mapCanvas) {
        mapBase64 = mapCanvas.toDataURL('image/png').replace(/^data:image\/png;base64,/, '')
      }
    } catch { console.warn('[TripCreate] 地图截图不可用，发送纯文字邮件') }
    await tripApi.sendEmail(savedTripId.value, {
      plan_content: { plans: [plan], origin: form.origin },
      map_image_base64: mapBase64,
    })
    ElMessage.success('行程已发送至您的注册邮箱')
  } catch (e) {
    ElMessage.error(e.message || '发送失败，请重试')
  } finally { sendingEmail.value = false }
}
```

**TripCard 绑定新增**：
```html
:saved="hasBeenSaved"
:sendingEmail="sendingEmail"
@send-email="sendTripEmail"
```

**`resetForm()` 清理新增**：
```javascript
sendingEmail.value = false
savedTripId.value = null
```

### 5.4 `frontend/src/views/trip/TripDetail.vue` — 位置 2

**模板新增**（在 `trip-hero` 和 `trip-map-section` 之间）：
```html
<div class="trip-email-action">
  <el-button type="primary" size="large"
    :loading="sendingEmail" :disabled="!currentPlan"
    @click="sendTripEmail">
    📧 发送行程到邮箱
  </el-button>
</div>
```

**MapContainer 新增 ref**：`ref="detailMapRef"`

**新增状态**：
```javascript
const sendingEmail = ref(false)
const detailMapRef = ref(null)
```

**新增 `sendTripEmail()` 函数**：
```javascript
async function sendTripEmail() {
  if (!currentPlan.value) { ElMessage.warning('没有可发送的行程'); return }
  sendingEmail.value = true
  try {
    let mapBase64 = null
    try {
      const mapCanvas = detailMapRef.value?.getMapCanvas?.()
      if (mapCanvas) {
        mapBase64 = mapCanvas.toDataURL('image/png').replace(/^data:image\/png;base64,/, '')
      }
    } catch { console.warn('[TripDetail] 地图截图不可用，发送纯文字邮件') }
    await tripApi.sendEmail(route.params.id, {
      plan_content: { plans: [currentPlan.value], origin: trip.value?.plan_content?.origin || '' },
      map_image_base64: mapBase64,
    })
    ElMessage.success('行程已发送至您的注册邮箱')
  } catch (e) {
    ElMessage.error(e.message || '发送失败，请重试')
  } finally { sendingEmail.value = false }
}
```

**CSS 新增**：
```css
.trip-email-action {
  max-width: var(--content-narrow, 800px);
  margin: 0 auto var(--space-lg);
  text-align: center;
}
```

---

## 6. 邮件 HTML 模板

```
┌────────────────────────────────────────────┐
│          🗺️                                │
│     潮汕文化宣传平台                         │  ← 渐变色头部 (#c4565d → #d4783b)
│     您的专属行程方案                         │
├────────────────────────────────────────────┤
│                                            │
│  ┌──────────────────────────────────┐      │
│  │         地图路线截图               │      │  ← 有 base64 时显示 <img>
│  │    (data:image/png;base64,...)    │      │
│  └──────────────────────────────────┘      │
│         或                                  │
│  ┌──────────────────────────────────┐      │
│  │  🗺️ 地图信息请在平台内查看        │      │  ← 无 base64 时显示提示
│  └──────────────────────────────────┘      │
│                                            │
│  行程标题                                   │
│  出发地：广州 · 3天行程                      │
│                                            │
│  🚗 交通方案（去程/返程）                    │
│  🏨 推荐住宿（最多3家，⭐ + 价格/晚）         │
│                                            │
│  ┌── 📅 Day 1 · 汕头老城 ──────────┐       │
│  │ 时间   名称              时长     │       │
│  │ 09:00  小公园骑楼群      1.5小时  │       │
│  │ 12:00  八合里牛肉火锅    1小时    │       │
│  └────────────────────────────────┘       │
│  ┌── 📅 Day 2 · 潮州古城 ──────────┐       │
│  │ ...                                │       │
│  └────────────────────────────────┘       │
│                                            │
│  💰 预估费用（每人）                        │
│  ┌──────────────────────────────────┐      │
│  │ 交通    ¥200                      │      │
│  │ 住宿    ¥600                      │      │
│  │ 餐饮    ¥400                      │      │
│  │ 门票    ¥150                      │      │
│  │──────────────────────────────────│      │
│  │ 合计    ¥1350                     │      │
│  └──────────────────────────────────┘      │
│                                            │
│  📝 出行贴士                               │
│  · 潮汕秋冬季节是最佳旅游时间               │
│  · 牛肉火锅建议午餐去                       │
│                                            │
├────────────────────────────────────────────┤
│  —— 潮汕文化宣传平台 · AI 智能行程规划 ——    │
└────────────────────────────────────────────┘
```

**样式特点**：
- 全内联 CSS（兼容邮件客户端）
- 品牌色 `#c4565d`（朱红）贯穿始终
- `max-width: 620px` 适配邮件阅读宽度
- 字体栈：`'PingFang SC', 'Microsoft YaHei', 'Helvetica Neue', sans-serif`
- 圆角卡片布局 + 浅灰背景分层

---

## 7. 错误处理与降级策略

| 场景 | 层级 | 处理 |
|------|------|------|
| 地图 Canvas 未就绪 | 前端 | `try/catch` → `mapBase64 = null` → 发送纯文字版 |
| Canvas `toDataURL` 失败 | 前端 | `try/catch` → 发送纯文字版 |
| 用户未绑定邮箱 | 后端 | `current_user.email` 为空 → 400 "未绑定邮箱" |
| SMTP 配置缺失/错误 | 后端 | `_send_email()` 返回 False → 500 "邮件发送失败，请稍后再试" |
| 行程不属于当前用户 | 后端 | 404 "行程不存在" |
| 未保存即点击发送 | 前端 | `!savedTripId.value` → warning "请先保存行程" |
| 旧格式行程（无 plans 数组）| 前端 | `!currentPlan` → 按钮 disabled |

---

## 8. 依赖关系

```
MapContainer.vue (defineExpose: getMapCanvas)
    │
    ├── TripCreate.vue → resultMapRef.getMapCanvas() → 侧边栏小地图截图
    │
    └── TripDetail.vue → detailMapRef.getMapCanvas() → 内容区大地图截图
            │
            ▼
    tripApi.sendEmail(id, { plan_content, map_image_base64 })
            │
            ▼
    POST /trip/plans/{id}/send-email  (routers/trip.py)
            │
            ├── TripSendEmailRequest  (schemas/trip.py)
            │
            └── send_trip_email()     (utils/email_sender.py)
                    │
                    └── _send_email(..., html_body=...) → SMTP_SSL
```

---

## 9. 测试记录

### 静态验证（2026-07-14）

| 测试项 | 结果 |
|--------|------|
| `email_sender.py` 语法检查 | ✅ PASS |
| `schemas/trip.py` 语法检查 | ✅ PASS |
| `routers/trip.py` 语法检查 | ✅ PASS |
| `TripSendEmailRequest` 实例化验证 | ✅ PASS (字段: plan_content, map_image_base64) |
| `send_trip_to_email` 端点注册 | ✅ PASS |
| 前端 Vite build | ✅ PASS (11.17s, 零错误) |
| TripCard 编译产出 | ✅ `TripCard-DE4wO8aX.js` (8.76 kB) |
| TripDetail 编译产出 | ✅ `TripDetail-CQ0ExCSM.js` (5.64 kB) |
| TripCreate 编译产出 | ✅ `TripCreate-DL6x8mps.js` (31.11 kB) |

### 待端到端验证

以下测试需要完整运行时环境（MySQL + SMTP + API 服务 + 前端 dev server）：

1. 创建行程 → AI 生成 → 保存 → 按钮切换为"发送到邮箱" → 点击 → 邮箱收到含地图截图 HTML 邮件
2. 个人中心 → 我的行程 → 查看 → 地图上方按钮 → 点击 → 邮箱收到 HTML 邮件
3. 无地图时发送 → 邮箱收到纯文字版（含"地图信息请在平台内查看"提示）
4. 未绑定邮箱用户 → 后端返回 400 → 前端提示"未绑定邮箱"

---

## 10. 后续优化建议

1. **Canvas 缩放压缩**：地图 Canvas 原尺寸可能较大（>1MB base64），可在截图前对 Canvas 做 `scale` 缩放或转 JPEG 降低质量，减少邮件体积和 API 传输时间
2. **Profile.vue 辅助按钮**：在个人中心行程列表中每项添加小号"📧"按钮，发送纯文字版行程（无地图截图）
3. **多方案邮件**：当前只发送当前激活的方案。可扩展为在邮件中包含全部方案的对比表格
4. **邮件发送历史**：在数据库中记录发送时间、发送状态，避免用户短时间内重复发送
5. **Canvas 渲染等待**：若地图尚未渲染完成（`getCanvas()` 返回 null），可轮询等待或监听地图 `complete` 事件后再截图
6. **国际化**：当前邮件模板为中文硬编码，可抽取为模板文件支持多语言
