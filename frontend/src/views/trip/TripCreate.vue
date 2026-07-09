<template>
  <div class="trip-full-page">
    <!-- ===== 悬浮侧边栏 ===== -->
    <aside
      class="map-sidebar"
      :class="{
        'sidebar--locked': sidebarLocked,
        'sidebar--expanded': sidebarHovered || sidebarLocked || hasResult,
        'sidebar--wide': hasResult,
        'sidebar--mobile-open': mobilePanelOpen,
      }"
      @mouseenter="onSidebarEnter"
      @mouseleave="onSidebarLeave"
      @focusin="onSidebarFocusIn"
      @focusout="onSidebarFocusOut"
    >
      <!-- 收起态：图标列 -->
      <div class="sidebar-collapsed">
        <button class="pin-btn" :title="sidebarLocked ? '解锁侧边栏' : '锁定侧边栏'" @click="sidebarLocked = !sidebarLocked">
          {{ sidebarLocked ? '📌' : '📍' }}
        </button>
        <div class="collapsed-icons">
          <span class="ci-icon" title="出发地">🚗</span>
          <span class="ci-icon" title="人群">👥</span>
          <span class="ci-icon" title="偏好">🍲</span>
          <span class="ci-icon" title="生成">✨</span>
        </div>
      </div>

      <!-- 展开态：表单 + 结果 -->
      <div class="sidebar-expanded">
        <template v-if="!hasResult">
          <div class="sidebar-header">
            <button class="pin-btn" :title="sidebarLocked ? '解锁' : '锁定'" @click="sidebarLocked = !sidebarLocked">
              {{ sidebarLocked ? '📌' : '📍' }}
            </button>
            <h2>AI 智能行程规划</h2>
            <p>探索潮汕，定制你的专属旅程</p>
          </div>

          <!-- 单页滚动表单 -->
          <div class="sidebar-form">
            <div class="form-group">
              <label>📍 出发城市</label>
              <el-input v-model="form.origin" placeholder="如：深圳、广州" maxlength="20" size="large" />
            </div>

            <div class="form-group">
              <label>📅 行程天数</label>
              <el-input-number v-model="form.days" :min="1" :max="14" size="large" controls-position="right" />
              <span class="field-hint">建议 3-5 天可覆盖核心景点</span>
            </div>

            <div class="form-group">
              <label>💰 预算档位</label>
              <el-radio-group v-model="form.budget" size="large">
                <el-radio-button value="low">💰 经济型</el-radio-button>
                <el-radio-button value="mid">💰💰 舒适型</el-radio-button>
                <el-radio-button value="high">💰💰💰 豪华型</el-radio-button>
              </el-radio-group>
            </div>

            <div class="form-group">
              <label>👥 出行人群</label>
              <div class="crowd-cards">
                <div
                  v-for="c in crowdOptions" :key="c.value"
                  :class="['crowd-card', { selected: form.crowd_type === c.value }]"
                  @click="form.crowd_type = c.value"
                >
                  <span class="crowd-icon">{{ c.icon }}</span>
                  <strong>{{ c.label }}</strong>
                  <p>{{ c.desc }}</p>
                </div>
              </div>
            </div>

            <div class="form-group">
              <label>🏷️ 兴趣偏好（多选）</label>
              <div class="pref-grid">
                <div
                  v-for="p in prefOptions" :key="p.value"
                  :class="['pref-card', { on: form.preferences.includes(p.value) }]"
                  @click="togglePref(p.value)"
                >
                  <span class="pref-icon">{{ p.icon }}</span>
                  <span class="pref-label">{{ p.label }}</span>
                </div>
              </div>
              <div v-if="form.preferences.length === 0" class="pref-warning">
                ⚠️ 请至少选择一项偏好
              </div>
            </div>

            <div class="form-group">
              <label>📝 行程名称</label>
              <el-input v-model="form.title" placeholder="如：潮汕三日美食之旅" maxlength="100" size="large" />
            </div>

            <button
              class="generate-btn"
              :disabled="!canGenerate || generating"
              @click="generatePlan"
            >
              <el-icon v-if="generating" class="is-loading"><Loading /></el-icon>
              <span v-if="generating">AI 正在规划中...</span>
              <span v-else>✨ AI 智能规划</span>
            </button>
          </div>
        </template>

        <!-- AI 结果区 (600px 时显示) -->
        <div v-else class="sidebar-result">
          <div class="result-header">
            <button class="back-btn" @click="resetForm">
              ← 返回编辑
            </button>
          </div>

          <div class="result-map">
            <MapContainer
              ref="resultMapRef"
              height="280px"
              :center="mapResultData.center"
              :markers="mapResultData.markers"
              :routeLine="mapResultData.routeLine"
              :heatmapData="mapResultData.heatmapData"
              :enableZoomFilter="true"
              :enableHoverInfo="true"
              :heatmapMinZoom="15"
              :interactive="true"
              :showRouteLegend="false"
              :showCongestionLegend="false"
              @plan-legend-click="onLegendClick"
            />
          </div>

          <!-- 流式叙述文本 -->
          <div v-if="generating && streamNarration" class="stream-narration">
            <p>{{ streamNarration }}</p>
          </div>

          <!-- 离线方案警告 -->
          <div v-if="planResult?._offline" class="offline-banner">
            ⚠️ AI 暂不可用，当前为离线演示方案，部分信息可能不准确
          </div>

          <template v-if="planResult?.plans?.length">
            <TripCard
              :plans="planResult.plans"
              :savingEnabled="savingEnabled"
              :activePlanId="activeResultPlanId"
              @save="savePlan"
              @refresh="regeneratePlan"
              @refine="openRefinePanel"
              @export="exportPlanImage"
              @plan-change="onPlanTabChange"
            />

            <!-- Refinement 调整面板（内嵌于结果区，避免破坏 v-if 链） -->
            <div v-if="showRefinePanel" class="refine-panel">
              <div class="refine-panel__header">
                <span>✏️ 调整方案</span>
                <button class="refine-close-btn" @click="closeRefinePanel">✕</button>
              </div>

              <!-- 快捷操作按钮 -->
              <div class="refine-quick-actions">
                <button
                  v-for="q in quickRefineOptions"
                  :key="q.label"
                  class="refine-quick-btn"
                  @click="fillRefineInput(q.text)"
                >{{ q.icon }} {{ q.label }}</button>
              </div>

              <!-- 自由文本输入 -->
              <div class="refine-input-row">
                <el-input
                  v-model="refineInput"
                  placeholder="试试：把第二天的酒店换成300以内的"
                  maxlength="500"
                  @keyup.enter="sendRefine"
                />
                <el-button
                  type="primary"
                  size="small"
                  :disabled="!refineInput.trim() || refining"
                  :loading="refining"
                  @click="sendRefine"
                >发送→</el-button>
              </div>

              <!-- 调整结果预览 -->
              <div v-if="refineStreamPlan" class="refine-result">
                <div class="refine-result__summary">{{ refineStreamPlan.summary || '调整完成' }}</div>
                <div class="refine-result__actions">
                  <el-button size="small" @click="undoRefine">↩ 撤销</el-button>
                  <el-button size="small" type="primary" @click="confirmRefine">✅ 确认替换</el-button>
                </div>
              </div>
            </div>
          </template>

          <div v-else-if="planResult?.days?.length" class="plan-fallback">
            <div class="plan-days-compact">
              <div v-for="day in planResult.days" :key="day.day" class="plan-day-compact">
                <div class="plan-day-head">
                  <span class="day-badge">Day {{ day.day }}</span>
                  <strong>{{ day.title }}</strong>
                </div>
                <div class="plan-day-spots">
                  <div v-for="spot in day.spots" :key="spot.name" class="plan-spot">
                    <span class="spot-dur">{{ spot.duration }}</span>
                    <span class="spot-name">{{ spot.name }}</span>
                    <el-tag size="small">{{ spot.type }}</el-tag>
                  </div>
                </div>
              </div>
            </div>
            <div class="result-actions">
              <el-button type="primary" @click="savePlan()">💾 保存行程</el-button>
              <el-button @click="regeneratePlan">🔄 重新生成</el-button>
            </div>
          </div>

          <div v-else class="plan-empty">
            <p>😕 AI 未能成功生成方案，请重试</p>
            <el-button type="primary" @click="regeneratePlan">重新生成</el-button>
          </div>
        </div>
      </div>
    </aside>

    <!-- ===== 全屏地图 ===== -->
    <div class="map-main">
      <div v-if="discoveryLoading" class="map-loading-overlay">
        <el-icon class="is-loading" :size="40"><Loading /></el-icon>
        <p>正在加载探索地图...</p>
      </div>
      <MapContainer
        v-else
        ref="discoveryMapRef"
        height="100%"
        :center="discoveryMapData.center"
        :zoom="11"
        :markers="discoveryMapData.markers"
        :heatmapData="discoveryMapData.heatmapData"
        :enableZoomFilter="true"
        :enableHoverInfo="true"
        :heatmapMinZoom="15"
        :interactive="true"
        :showRouteLegend="hasResult"
        :planRouteLegend="routeLegend"
        :highlightedPlanId="activeResultPlanId"
        :showCongestionLegend="discoveryDriving.hasCongestion"
        @plan-legend-click="onLegendClick"
      />

      <!-- 底部统计栏 -->
      <div class="map-stats-bar">
        <span>🍲 {{ discoveryStats.foodCount }}家美食</span>
        <span class="stat-sep">·</span>
        <span>🏛️ {{ discoveryStats.heritageCount }}项非遗</span>
        <span class="stat-sep">·</span>
        <span>🎭 {{ discoveryStats.eventCount }}场民俗</span>
        <span class="stat-sep">·</span>
        <span>🏨 {{ discoveryStats.hotelCount }}家酒店</span>
        <span class="stat-sep">·</span>
        <span>👥 {{ discoveryStats.crowdCount }}个热门点</span>
      </div>
    </div>

    <!-- ===== 移动端底部标签栏 ===== -->
    <div class="mobile-tab-bar" @click="mobilePanelOpen = !mobilePanelOpen">
      <span>🚗 出发</span>
      <span>👥 人群</span>
      <span>🍲 偏好</span>
      <span :class="{ 'tab-generate': canGenerate }">✨ {{ generating ? '规划中' : '生成' }}</span>
    </div>
  </div>
</template>

<script setup>
import { ref, reactive, computed, onMounted, onBeforeUnmount } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { Loading } from '@element-plus/icons-vue'
import { foodApi } from '@/api/food'
import { heritageApi } from '@/api/heritage'
import { eventApi } from '@/api/event'
import { hotelApi } from '@/api/hotel'
import { dashboardApi } from '@/api/dashboard'
import { tripApi } from '@/api/trip'
import { useSSE, streamFetch } from '@/composables/useSSE'
import { exportTripWithMap } from '@/composables/useExport'
import TripCard from '@/components/business/TripCard.vue'
import MapContainer from '@/components/common/MapContainer.vue'
import { planToMapData, platformDataToMapData, extractPlanWaypoints } from '@/utils/mapAdapter'
import { useRouteDriving, PLAN_COLORS } from '@/composables/useRouteDriving'

const router = useRouter()

// ── 侧边栏状态 ──
const sidebarHovered = ref(false)
const sidebarLocked = ref(false)
const sidebarFocused = ref(false)
const mobilePanelOpen = ref(false)

let leaveTimer = null
function onSidebarEnter() {
  clearTimeout(leaveTimer)
  sidebarHovered.value = true
}
function onSidebarLeave() {
  if (sidebarLocked.value) return
  if (sidebarFocused.value) return  // typing in sidebar: don't collapse
  leaveTimer = setTimeout(() => { sidebarHovered.value = false }, 300)
}
function onSidebarFocusIn() {
  sidebarFocused.value = true
  sidebarHovered.value = true  // ensure expanded when focusing via keyboard
}
function onSidebarFocusOut(e) {
  // Only clear if focus truly left the sidebar (not moved to another child)
  if (!e.currentTarget.contains(e.relatedTarget)) {
    sidebarFocused.value = false
  }
}

// ── 表单 ──
const form = reactive({
  title: '',
  origin: '广州',
  days: 3,
  budget: 'mid',
  crowd_type: 'solo',
  preferences: ['美食', '非遗'],
})

const canGenerate = computed(() =>
  form.days >= 1 && form.days <= 14 &&
  form.crowd_type &&
  form.preferences.length > 0 &&
  form.title.trim()
)

// ── AI 生成（SSE 流式）──
const { streamTripPlan } = useSSE()
const discoveryMapRef = ref(null)
const resultMapRef = ref(null)
const tripCardRef = ref(null)
const generating = ref(false)
const streamPlans = ref([])
const streamNarration = ref('')
const savingEnabled = ref(false)
const offlineFallback = ref(null)
const activeResultPlanId = ref(null)

// 路线驾驶实例（全屏地图 + 侧边栏小地图）
const discoveryDriving = useRouteDriving(discoveryMapRef)
const resultDriving = useRouteDriving(resultMapRef)

const planResult = computed(() => {
  if (offlineFallback.value) return offlineFallback.value
  if (streamPlans.value.length > 0 || generating.value) {
    // Sort by plan_id (A→B→C) so tabs always display in consistent order
    const sorted = [...streamPlans.value].sort((a, b) =>
      (a.plan_id || '').localeCompare(b.plan_id || '')
    )
    return { plans: sorted }
  }
  return null
})

const hasResult = computed(() => planResult.value !== null)

// ── 结果地图 ──
function onPlanTabChange(plan) {
  const planId = plan?.plan_id || null
  activeResultPlanId.value = planId
  // 同步路线高亮到两张地图
  if (planId) {
    discoveryDriving.highlightPlan(planId)
    resultDriving.highlightPlan(planId)
  } else {
    discoveryDriving.resetHighlight()
    resultDriving.resetHighlight()
  }
}

// 地图路线图例点击 → 同步到 TripCard Tab
function onLegendClick(planId) {
  activeResultPlanId.value = planId
  discoveryDriving.highlightPlan(planId)
  resultDriving.highlightPlan(planId)
}

const currentResultPlan = computed(() => {
  const plans = planResult.value?.plans
  if (!plans?.length) return null
  if (activeResultPlanId.value) {
    return plans.find(p => p.plan_id === activeResultPlanId.value) || plans[0]
  }
  return plans[0]
})

const mapResultData = computed(() => {
  if (!currentResultPlan.value) return { center: [116.68, 23.35], markers: [], routeLine: [], heatmapData: [] }
  return planToMapData(currentResultPlan.value)
})

// 路线方案图例数据
const routeLegend = computed(() => {
  return streamPlans.value
    .filter(p => p.plan_id && !p.error)
    .map(p => ({
      planId: p.plan_id,
      color: PLAN_COLORS[p.plan_id] || '#3366FF',
      label: `方案${p.plan_id}` + (p.theme ? ` · ${p.theme}` : ''),
    }))
})

// ── 选项数据 ──
const crowdOptions = [
  { value: 'solo', icon: '🧑', label: '独自旅行', desc: '自由探索，节奏随性' },
  { value: 'couple', icon: '💑', label: '情侣出游', desc: '浪漫景点、美食打卡' },
  { value: 'family', icon: '👨‍👩‍👧', label: '家庭出游', desc: '老少皆宜、轻松舒适' },
  { value: 'friends', icon: '👫', label: '朋友结伴', desc: '热闹体验、深度探索' },
]

const prefOptions = [
  { value: '美食', icon: '🍲', label: '美食探索' },
  { value: '非遗', icon: '🎭', label: '非遗文化' },
  { value: '自然', icon: '🏞️', label: '自然风光' },
  { value: '历史', icon: '🏛️', label: '历史古迹' },
  { value: '民俗', icon: '🎊', label: '民俗体验' },
  { value: '购物', icon: '🛍️', label: '特产购物' },
]

function togglePref(val) {
  const idx = form.preferences.indexOf(val)
  if (idx > -1) form.preferences.splice(idx, 1)
  else form.preferences.push(val)
}

// ── 平台探索数据 ──
const discoveryLoading = ref(true)
const discoveryData = reactive({
  foods: [],
  heritages: [],
  events: [],
  hotels: [],
  crowd: [],
  weather: [],
})

const discoveryMapData = computed(() => platformDataToMapData(discoveryData))

const discoveryStats = computed(() => ({
  foodCount: discoveryData.foods.length,
  heritageCount: discoveryData.heritages.length + discoveryData.events.length,
  eventCount: discoveryData.events.length,
  hotelCount: discoveryData.hotels.length,
  crowdCount: discoveryData.crowd.length,
}))

// 四个城市的固定坐标（weatherGeo 不返回坐标，需前端补充）
const WEATHER_CITIES = [
  { lat: 23.3541, lng: 116.6822, name: '汕头' },
  { lat: 23.6640, lng: 116.6390, name: '潮州' },
  { lat: 23.5480, lng: 116.3700, name: '揭阳' },
  { lat: 22.7860, lng: 115.3750, name: '汕尾' },
]

onMounted(async () => {
  try {
    const [foodsRes, heritagesRes, eventsRes, hotelsRes, crowdRes,
      swRes, czRes, jyRes, sw2Res] = await Promise.all([
      foodApi.list({ page_size: 100 }),
      heritageApi.list({ page_size: 100 }),
      eventApi.list({ page_size: 100 }),
      hotelApi.list({ page_size: 100 }),
      dashboardApi.crowdGeo(),
      dashboardApi.weatherGeo({ lat: WEATHER_CITIES[0].lat, lng: WEATHER_CITIES[0].lng }),
      dashboardApi.weatherGeo({ lat: WEATHER_CITIES[1].lat, lng: WEATHER_CITIES[1].lng }),
      dashboardApi.weatherGeo({ lat: WEATHER_CITIES[2].lat, lng: WEATHER_CITIES[2].lng }),
      dashboardApi.weatherGeo({ lat: WEATHER_CITIES[3].lat, lng: WEATHER_CITIES[3].lng }),
    ])

    discoveryData.foods = foodsRes?.items || []
    discoveryData.heritages = heritagesRes?.items || []
    discoveryData.events = eventsRes?.items || []
    discoveryData.hotels = hotelsRes?.items || []
    discoveryData.crowd = crowdRes || []

    // 天气数据补充坐标
    const weatherResults = [swRes, czRes, jyRes, sw2Res]
    discoveryData.weather = weatherResults
      .map((res, i) => res ? { ...res, lat: WEATHER_CITIES[i].lat, lng: WEATHER_CITIES[i].lng } : null)
      .filter(Boolean)
  } catch (e) {
    console.warn('探索地图数据加载失败:', e)
  } finally {
    discoveryLoading.value = false
  }
})

// ── 清理 ──
onBeforeUnmount(() => {
  // SSE abort is handled by useSSE
})

// ── 生成逻辑（SSE 流式）──
async function generatePlan() {
  if (!form.title) { ElMessage.warning('请输入行程标题'); return }
  if (!form.preferences.length) { ElMessage.warning('请至少选一项偏好'); return }

  generating.value = true
  savingEnabled.value = false
  sidebarLocked.value = true  // auto-lock sidebar during planning
  streamPlans.value = []
  streamNarration.value = ''
  offlineFallback.value = null
  activeResultPlanId.value = null
  discoveryDriving.clearAll()
  resultDriving.clearAll()

  try {
    await streamTripPlan({
      origin: form.origin,
      days: form.days,
      crowd_type: form.crowd_type,
      interests: form.preferences,
      budget: form.budget,
    }, {
      onThinking(label) {
        streamNarration.value = label
      },
      onToken(content) {
        streamNarration.value += content
      },
      onTripCard(plan) {
        const planId = plan?.plan_id
        // Progressive display: if plan already exists, update with enrichment
        const idx = planId ? streamPlans.value.findIndex(p => p.plan_id === planId) : -1
        if (idx !== -1) {
          streamPlans.value[idx] = { ...streamPlans.value[idx], ...plan }
          streamPlans.value = [...streamPlans.value]  // trigger reactivity
        } else {
          streamPlans.value = [...streamPlans.value, plan]
        }
        // 当计划含 route_geo 时，增量添加路线到两张地图
        const waypoints = extractPlanWaypoints(plan)
        if (waypoints.length >= 2 && planId) {
          discoveryDriving.addPlanRoute(planId, waypoints)
          resultDriving.addPlanRoute(planId, waypoints)
        }
      },
      onPlanFailed(data) {
        console.warn(`[TripCreate] 方案 ${data.theme_id} 生成失败:`, data.error)
        ElMessage.warning(`方案${data.theme_id}生成失败: ${data.error || '未知错误'}`)
      },
      onDone() {
        generating.value = false
        savingEnabled.value = true
        const count = streamPlans.value.length
        const errorCount = streamPlans.value.filter(p => p.error).length
        if (count > 0 && errorCount < count) {
          ElMessage.success(`行程规划完成！共生成 ${count} 套方案`)
        } else if (errorCount === count) {
          ElMessage.warning(`行程生成遇到问题（${errorCount}/${count} 失败），可尝试重新生成`)
        } else {
          ElMessage.warning('未能生成方案，请重试')
          offlineFallback.value = mockPlan()
        }
      },
      onError(msg) {
        console.error('[TripCreate] SSE error:', msg)
        // 如果已有部分方案，不降级
        if (streamPlans.value.length === 0) {
          offlineFallback.value = mockPlan()
          ElMessage.info('已生成演示行程（离线模式）')
        }
        generating.value = false
      },
    })
  } catch (e) {
    console.error('[TripCreate] generatePlan exception:', e)
    if (streamPlans.value.length === 0) {
      offlineFallback.value = mockPlan()
      ElMessage.info('已生成演示行程（离线模式）')
    }
    generating.value = false
  }
}

function regeneratePlan() {
  streamPlans.value = []
  streamNarration.value = ''
  offlineFallback.value = null
  discoveryDriving.clearAll()
  resultDriving.clearAll()
  generatePlan()
}

function resetForm() {
  streamPlans.value = []
  streamNarration.value = ''
  offlineFallback.value = null
  savingEnabled.value = false
  sidebarLocked.value = false  // unlock sidebar when returning to form
  activeResultPlanId.value = null
  showRefinePanel.value = false
  discoveryDriving.clearAll()
  resultDriving.clearAll()
}

// ── Refinement 调整 ──
const showRefinePanel = ref(false)
const refining = ref(false)
const refineInput = ref('')
const refineStreamPlan = ref(null)
const previousPlan = ref(null)

const quickRefineOptions = [
  { icon: '🏨', label: '换酒店', text: '把酒店换成更便宜的' },
  { icon: '📍', label: '加景点', text: '在第二天多加一个景点' },
  { icon: '💰', label: '调预算', text: '把预算降低一些' },
  { icon: '⚡', label: '更轻松', text: '行程节奏太紧了，每天减少一些活动，安排得更轻松悠闲' },
  { icon: '🏃', label: '更紧凑', text: '行程太松了，每天多安排1-2个景点' },
  { icon: '🔄', label: '调顺序', text: '重新安排每天的游览顺序，让路线更合理' },
]

function openRefinePanel(plan) {
  showRefinePanel.value = true
  refineInput.value = ''
  refineStreamPlan.value = null
  previousPlan.value = JSON.parse(JSON.stringify(plan)) // 深拷贝
}

function closeRefinePanel() {
  showRefinePanel.value = false
  refineInput.value = ''
  refineStreamPlan.value = null
  previousPlan.value = null
}

function fillRefineInput(text) {
  refineInput.value = text
}

async function sendRefine() {
  const request = refineInput.value.trim()
  if (!request) return

  const currentPlan = planResult.value?.plans?.find(
    p => p.plan_id === (previousPlan.value?.plan_id || 'A')
  )
  if (!currentPlan) { ElMessage.warning('没有可调整的方案'); return }

  refining.value = true
  refineStreamPlan.value = null

  const base = import.meta.env.VITE_API_BASE || '/api/v1'

  try {
    await streamFetch(`${base}/trip/plan/refine`, {
      plan: currentPlan,
      request,
    }, {
      onThinking(label) {
        // refinement narration
      },
      onToken(content) {
        // could show streaming thoughts
      },
      onTripCard(plan) {
        refineStreamPlan.value = plan
      },
      onDone() {
        refining.value = false
      },
      onError(msg) {
        ElMessage.error(`调整失败: ${msg}`)
        refining.value = false
      },
    })
  } catch (e) {
    ElMessage.error('调整请求失败，请重试')
    refining.value = false
  }
}

function confirmRefine() {
  if (!refineStreamPlan.value || !previousPlan.value) return
  const idx = streamPlans.value.findIndex(
    p => p.plan_id === refineStreamPlan.value.plan_id
  )
  if (idx !== -1) {
    // 浅拷贝触发 computed 重算
    const updated = [...streamPlans.value]
    updated[idx] = { ...refineStreamPlan.value }
    streamPlans.value = updated
  } else {
    // 新 plan_id → 追加
    streamPlans.value = [...streamPlans.value, refineStreamPlan.value]
  }
  previousPlan.value = null
  refineStreamPlan.value = null
  refineInput.value = ''
  ElMessage.success('方案已更新')
}

function undoRefine() {
  refineStreamPlan.value = null
  // previousPlan 保留在 streamPlans 中，未被替换
  ElMessage.info('已撤销调整')
}

async function savePlan(selectedPlan) {
  const plan = selectedPlan || (planResult.value?.plans?.[0])
  if (!plan && !planResult.value?.days) {
    ElMessage.warning('没有可保存的行程')
    return
  }
  try {
    await tripApi.importPlan({
      title: form.title || plan?.title || plan?.theme || 'AI 行程方案',
      days: form.days,
      crowd_type: form.crowd_type,
      preferences: form.preferences,
      plan_content: plan
        ? { plans: [plan], enrichment: plan.enrichment || null, route_geo: plan.route_geo || null }
        : { plans: [], ...planResult.value },
    })
    ElMessage.success('行程已保存！可在个人中心查看')
    setTimeout(() => router.push('/profile'), 800)
  } catch {
    ElMessage.error('保存失败，请重试')
  }
}

async function exportPlanImage(plan) {
  if (!plan) { ElMessage.warning('没有可导出的方案'); return }
  try {
    await exportTripWithMap(resultMapRef.value, tripCardRef.value?.$el, `潮汕行程_${plan.title || plan.plan_id || '方案'}.png`)
    ElMessage.success('行程图片已导出')
  } catch {
    ElMessage.error('导出失败，请重试')
  }
}

function mockPlan() {
  return {
    _offline: true,
    days: [
      { day: 1, title: '汕头老城 · 美食初探', spots: [
        { name: '小公园骑楼群', type: '景点', duration: '1.5小时', tip: '拍摄骑楼最佳时间在上午' },
        { name: '八合里海记牛肉火锅', type: '美食', duration: '1小时', tip: '吊龙和匙柄是必点' },
        { name: '西堤公园', type: '景点', duration: '1小时', tip: '傍晚看日落位置绝佳' },
      ]},
      { day: 2, title: '潮州古城 · 非遗之旅', spots: [
        { name: '广济桥', type: '景点', duration: '1.5小时', tip: '中国四大古桥之一' },
        { name: '工夫茶体验馆', type: '体验', duration: '1.5小时', tip: '学习二十一式冲泡法' },
        { name: '牌坊街', type: '街区', duration: '2小时', tip: '品尝地道小吃' },
      ]},
      { day: 3, title: '南澳岛 · 海岛风光', spots: [
        { name: '青澳湾', type: '景点', duration: '2小时', tip: '广东最美的海湾之一' },
        { name: '南澳总兵府', type: '历史', duration: '1小时', tip: '明清海防重地' },
        { name: '海鲜大排档', type: '美食', duration: '1.5小时', tip: '现捞现做' },
      ]},
    ],
    tips: ['潮汕秋冬季节（10月-次年4月）是最佳旅游时间', '牛肉火锅建议午餐去，牛肉最新鲜', '部分非遗体验项目需提前预约'],
    crowd_label: crowdOptions.find(c => c.value === form.crowd_type)?.label || '',
    preferences: form.preferences,
  }
}
</script>

<style scoped>
/* ==========================================
   全屏布局
   ========================================== */
.trip-full-page {
  display: flex;
  height: calc(100vh - var(--header-height, 64px));
  position: relative;
  overflow: hidden;
}

/* ==========================================
   侧边栏 — 3 态宽度过渡
   ========================================== */
.map-sidebar {
  position: absolute;
  left: 0;
  top: 0;
  bottom: 0;
  z-index: 1000;
  width: 60px;
  background: rgba(255, 255, 255, 0.94);
  backdrop-filter: blur(20px);
  -webkit-backdrop-filter: blur(20px);
  border-right: 1px solid oklch(0 0 0 / 0.08);
  box-shadow: 4px 0 24px oklch(0.15 0.02 25 / 0.10);
  transition: width 0.3s cubic-bezier(0.25, 0.1, 0.25, 1);
  display: flex;
  overflow: hidden;
}

.map-sidebar.sidebar--expanded {
  width: 420px;
}

.map-sidebar.sidebar--wide {
  width: 600px;
}

/* ── 收起态图标列 ── */
.sidebar-collapsed {
  width: 60px;
  flex-shrink: 0;
  display: flex;
  flex-direction: column;
  align-items: center;
  padding-top: 12px;
  gap: 20px;
}

.sidebar--expanded .sidebar-collapsed {
  display: none;
}

.pin-btn {
  width: 36px;
  height: 36px;
  border-radius: 8px;
  border: 1px solid oklch(0 0 0 / 0.1);
  background: var(--surface, #fff);
  cursor: pointer;
  font-size: 16px;
  display: flex;
  align-items: center;
  justify-content: center;
  transition: background 0.2s, border-color 0.2s;
  flex-shrink: 0;
}

.sidebar--locked .pin-btn {
  background: oklch(0.53 0.22 25 / 0.1);
  border-color: var(--brand-red, oklch(0.53 0.22 25));
}

.collapsed-icons {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 18px;
  flex: 1;
}

.ci-icon {
  font-size: 20px;
  cursor: default;
  opacity: 0.6;
  transition: opacity 0.2s;
}

.ci-icon:hover {
  opacity: 1;
}

/* ── 展开态内容区 ── */
.sidebar-expanded {
  flex: 1;
  overflow-y: auto;
  overflow-x: hidden;
  display: none;
  padding: 20px;
}

.sidebar--expanded .sidebar-expanded {
  display: flex;
  flex-direction: column;
}

.sidebar-header {
  margin-bottom: 20px;
  padding-bottom: 16px;
  border-bottom: 1px solid oklch(0 0 0 / 0.06);
}

.sidebar-header h2 {
  font-size: 1.25rem;
  font-weight: 700;
  color: var(--ink, #1a1a1a);
  margin: 10px 0 4px;
  font-family: var(--font-display, 'Noto Serif SC', serif);
}

.sidebar-header p {
  font-size: 0.82rem;
  color: var(--muted, #999);
  margin: 0;
}

/* ── 单页表单 ── */
.sidebar-form {
  flex: 1;
  overflow-y: auto;
  padding-right: 4px;
}

.form-group {
  margin-bottom: 18px;
}

.form-group label {
  display: block;
  font-size: 0.88rem;
  font-weight: 600;
  color: var(--ink, #1a1a1a);
  margin-bottom: 6px;
}

.field-hint {
  display: inline-block;
  font-size: 0.75rem;
  color: var(--muted, #999);
  margin-left: 10px;
  vertical-align: middle;
}

/* 人群卡片 */
.crowd-cards {
  display: grid;
  grid-template-columns: repeat(2, 1fr);
  gap: 8px;
}

.crowd-card {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 2px;
  padding: 12px 8px;
  border: 2px solid oklch(0 0 0 / 0.08);
  border-radius: 12px;
  cursor: pointer;
  transition: all 0.2s;
  text-align: center;
}

.crowd-card:hover {
  border-color: oklch(0.55 0.18 28 / 0.3);
  background: oklch(0.55 0.18 28 / 0.03);
}

.crowd-card.selected {
  border-color: var(--brand-red, oklch(0.53 0.22 25));
  background: oklch(0.53 0.22 25 / 0.06);
  box-shadow: 0 0 0 3px oklch(0.53 0.22 25 / 0.08);
}

.crowd-icon { font-size: 28px; }
.crowd-card strong { font-size: 0.82rem; color: var(--ink); }
.crowd-card p { font-size: 0.7rem; color: var(--muted); margin: 0; }

/* 偏好网格 */
.pref-grid {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: 8px;
}

.pref-card {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 4px;
  padding: 12px 6px;
  border: 2px solid oklch(0 0 0 / 0.08);
  border-radius: 12px;
  cursor: pointer;
  transition: all 0.2s;
}

.pref-card:hover {
  border-color: oklch(0.55 0.18 28 / 0.25);
}

.pref-card.on {
  border-color: var(--brand-red, oklch(0.53 0.22 25));
  background: oklch(0.53 0.22 25 / 0.06);
}

.pref-icon { font-size: 22px; }
.pref-label { font-size: 0.72rem; font-weight: 600; color: var(--ink); }

.pref-warning {
  margin-top: 8px;
  font-size: 0.75rem;
  color: var(--accent, #f56c6c);
  text-align: center;
}

/* 生成按钮 */
.generate-btn {
  width: 100%;
  padding: 12px 20px;
  margin-top: 12px;
  border: none;
  border-radius: 12px;
  background: var(--gradient-porcelain, linear-gradient(135deg, oklch(0.53 0.22 25), oklch(0.63 0.18 35)));
  color: #fff;
  font-size: 1rem;
  font-weight: 700;
  cursor: pointer;
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 6px;
  transition: opacity 0.2s, transform 0.2s, box-shadow 0.2s;
  box-shadow: 0 4px 16px oklch(0.53 0.22 25 / 0.3);
}

.generate-btn:hover:not(:disabled) {
  transform: translateY(-1px);
  box-shadow: 0 6px 24px oklch(0.53 0.22 25 / 0.4);
}

.generate-btn:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}

/* ── AI 结果区 ── */
.sidebar-result {
  display: flex;
  flex-direction: column;
  flex: 1;
  overflow-y: auto;
}

.result-header {
  display: flex;
  align-items: center;
  gap: 12px;
  margin-bottom: 12px;
  padding-bottom: 12px;
  border-bottom: 1px solid oklch(0 0 0 / 0.06);
}

.back-btn {
  background: none;
  border: 1px solid oklch(0 0 0 / 0.12);
  border-radius: 8px;
  padding: 6px 14px;
  font-size: 0.85rem;
  color: var(--ink);
  cursor: pointer;
  transition: background 0.2s;
}

.back-btn:hover {
  background: oklch(0 0 0 / 0.04);
}

.result-map {
  border-radius: 10px;
  overflow: hidden;
  margin-bottom: 12px;
  box-shadow: var(--shadow-sm, 0 2px 8px oklch(0 0 0 / 0.06));
}

.plan-fallback {
  flex: 1;
  overflow-y: auto;
}

.plan-days-compact {
  display: flex;
  flex-direction: column;
  gap: 10px;
  margin-bottom: 16px;
}

.plan-day-compact {
  border: 1px solid oklch(0 0 0 / 0.07);
  border-radius: 10px;
  padding: 12px;
}

.plan-day-head {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-bottom: 8px;
}

.day-badge {
  background: var(--brand-red, oklch(0.53 0.22 25));
  color: #fff;
  padding: 2px 10px;
  border-radius: 10px;
  font-size: 0.7rem;
  font-weight: 600;
}

.plan-day-head strong {
  font-size: 0.88rem;
  color: var(--ink);
}

.plan-day-spots {
  display: flex;
  flex-direction: column;
  gap: 4px;
  padding-left: 4px;
}

.plan-spot {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 0.78rem;
}

.spot-dur {
  color: var(--muted);
  min-width: 56px;
  font-size: 0.72rem;
}

.spot-name {
  flex: 1;
  color: var(--ink);
  font-weight: 500;
}

/* ── 离线方案警告 ── */
.offline-banner {
  margin: 0 0 12px;
  padding: 8px 14px;
  background: #FFF3E0;
  border: 1px solid #FFB74D;
  border-radius: 8px;
  font-size: 0.8rem;
  color: #E65100;
  text-align: center;
}

/* ── SSE 流式叙述 ── */
.stream-narration {
  padding: 12px 16px;
  margin-bottom: 12px;
  background: oklch(0.55 0.18 28 / 0.04);
  border-radius: 10px;
  border-left: 3px solid var(--brand-red, oklch(0.53 0.22 25));
  min-height: 40px;
}

.stream-narration p {
  margin: 0;
  font-size: 0.85rem;
  line-height: 1.6;
  color: var(--ink, #1a1a1a);
  white-space: pre-wrap;
}

/* ── Refinement 调整面板 ── */
.refine-panel {
  margin-top: 12px;
  padding: 16px;
  background: var(--surface, #fff);
  border: 1px solid oklch(0.55 0.18 28 / 0.15);
  border-radius: 12px;
}

.refine-panel__header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  font-weight: 600;
  font-size: 0.9rem;
  margin-bottom: 12px;
  color: var(--ink, #1a1a1a);
}

.refine-close-btn {
  background: none;
  border: 1px solid oklch(0 0 0 / 0.1);
  border-radius: 6px;
  width: 28px;
  height: 28px;
  cursor: pointer;
  font-size: 0.8rem;
  color: var(--muted, #999);
  display: flex;
  align-items: center;
  justify-content: center;
}

.refine-close-btn:hover {
  background: oklch(0 0 0 / 0.04);
  color: var(--ink, #1a1a1a);
}

.refine-quick-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  margin-bottom: 12px;
}

.refine-quick-btn {
  padding: 5px 12px;
  border: 1px solid oklch(0 0 0 / 0.1);
  border-radius: 8px;
  background: var(--bg, #fafafa);
  font-size: 0.78rem;
  cursor: pointer;
  color: var(--ink, #333);
  transition: all 0.2s;
  white-space: nowrap;
}

.refine-quick-btn:hover {
  border-color: var(--brand-red, oklch(0.53 0.22 25));
  background: oklch(0.53 0.22 25 / 0.06);
}

.refine-input-row {
  display: flex;
  gap: 8px;
  margin-bottom: 12px;
}

.refine-input-row :deep(.el-input) {
  flex: 1;
}

.refine-result {
  padding: 12px;
  background: oklch(0.53 0.22 25 / 0.04);
  border-radius: 8px;
  border-left: 3px solid var(--brand-red, oklch(0.53 0.22 25));
}

.refine-result__summary {
  font-size: 0.85rem;
  color: var(--ink, #1a1a1a);
  margin-bottom: 10px;
  line-height: 1.5;
}

.refine-result__actions {
  display: flex;
  gap: 8px;
}

.plan-empty {
  text-align: center;
  padding: 24px;
  color: var(--muted);
}

.result-actions {
  display: flex;
  gap: 10px;
  padding-top: 12px;
  border-top: 1px solid oklch(0 0 0 / 0.06);
}

/* ==========================================
   全屏地图
   ========================================== */
.map-main {
  flex: 1;
  position: relative;
}

.map-loading-overlay {
  position: absolute;
  inset: 0;
  z-index: 10;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 12px;
  background: oklch(0.96 0.002 80 / 0.9);
  color: var(--muted, #999);
  font-size: 0.9rem;
}

/* ── 底部统计栏 ── */
.map-stats-bar {
  position: absolute;
  bottom: 0;
  left: 0;
  right: 0;
  z-index: 900;
  display: flex;
  justify-content: center;
  align-items: center;
  gap: 6px;
  padding: 6px 16px;
  background: rgba(255, 255, 255, 0.85);
  backdrop-filter: blur(12px);
  -webkit-backdrop-filter: blur(12px);
  border-top: 1px solid oklch(0 0 0 / 0.06);
  font-size: 0.78rem;
  color: var(--muted, #999);
}

.stat-sep {
  color: oklch(0 0 0 / 0.15);
}

/* ==========================================
   移动端 (≤768px)
   ========================================== */
.mobile-tab-bar {
  display: none;
}

@media (max-width: 768px) {
  .trip-full-page {
    flex-direction: column;
  }

  .map-sidebar {
    position: fixed;
    bottom: 0;
    left: 0;
    right: 0;
    top: auto;
    width: 100% !important;
    height: 60px;
    flex-direction: row;
    border-right: none;
    border-top: 1px solid oklch(0 0 0 / 0.1);
    border-radius: 16px 16px 0 0;
    transition: height 0.3s cubic-bezier(0.25, 0.1, 0.25, 1);
    box-shadow: 0 -4px 20px oklch(0.15 0.02 25 / 0.12);
  }

  .map-sidebar.sidebar--mobile-open {
    height: 55vh;
  }

  .sidebar-collapsed {
    width: 100%;
    flex-direction: row;
    justify-content: space-around;
    align-items: center;
    padding: 0 16px;
    gap: 0;
  }

  .collapsed-icons {
    flex-direction: row;
    gap: 24px;
  }

  .sidebar--expanded .sidebar-collapsed {
    display: flex;
  }

  .sidebar-expanded {
    display: none !important;
  }

  .sidebar--mobile-open .sidebar-expanded {
    display: flex !important;
  }

  .sidebar--mobile-open .sidebar-collapsed {
    display: none;
  }

  .map-main {
    height: 100%;
  }

  .map-stats-bar {
    bottom: 60px;
  }

  .mobile-tab-bar {
    display: none;
  }
}
</style>
