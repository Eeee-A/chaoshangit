<template>
  <div class="trip-card">
    <div class="trip-card__header">
      <span class="trip-card__icon">🗺️</span>
      <span class="trip-card__title">旅行方案</span>
    </div>

    <!-- 方案 Tab 切换 -->
    <el-tabs v-model="activePlan" class="trip-tabs">
      <el-tab-pane
        v-for="plan in plans"
        :key="plan.plan_id"
        :label="`方案${plan.plan_id}: ${plan.theme || plan.title?.slice(0, 8)}`"
        :name="plan.plan_id"
      />
    </el-tabs>

    <template v-if="currentPlan">
      <div class="trip-card__content">
        <!-- 换一换重新生成遮罩（只罩当前 plan，切 Tab 浏览其他方案不受影响） -->
        <div v-if="isRegenerating" class="trip-card__regen-mask">
          <span class="regen-spinner" />
          <span>AI 正在重新生成方案{{ currentPlan.plan_id }}...</span>
        </div>

        <!-- 概览 -->
        <div class="trip-plan__summary">{{ currentPlan.summary }}</div>
        <p v-if="currentPlan.LYH_previous_version" class="activity-desc">上一版方案 · 本轮新结果尚未完成</p>
        <p v-if="currentPlan.LYH_timing_status" class="activity-desc">{{ currentPlan.LYH_timing_status }}</p>
        <p v-if="currentPlan.LYH_unmet_dishes?.length" class="activity-desc">
          当前餐段未安排{{ currentPlan.LYH_unmet_dishes.join('、') }}，可调整用餐时间或区域。
        </p>

      <!-- 交通 -->
      <div class="trip-plan__section" v-if="currentPlan.transport">
        <h4>🚗 交通方案</h4>
        <div class="trip-transport">
          <div class="transport-item" v-if="currentPlan.transport.to">
            <span class="transport-label">去程</span>
            <span>{{ currentPlan.transport.to.route }} · {{ currentPlan.transport.to.duration }} ·
              {{ currentPlan.LYH_budget_check ? '票价待核' : '¥' + currentPlan.transport.to.cost + '/人' }}</span>
          </div>
          <div class="transport-item" v-if="currentPlan.transport.return">
            <span class="transport-label">返程</span>
            <span>{{ currentPlan.transport.return.route }} · {{ currentPlan.transport.return.duration }} ·
              {{ currentPlan.LYH_budget_check ? '票价待核' : '¥' + currentPlan.transport.return.cost + '/人' }}</span>
          </div>
        </div>
      </div>

      <!-- 酒店 -->
      <div class="trip-plan__section" v-if="currentPlan.hotels?.length">
        <h4>🏨 推荐住宿</h4>
        <div class="trip-hotels">
          <div
            v-for="hotel in currentPlan.hotels"
            :key="hotel.name"
            class="hotel-item"
            :class="`hotel-${hotel.level}`"
          >
            <div class="hotel-info">
              <span class="hotel-name">{{ hotel.name }}</span>
              <span class="hotel-stars">{{ '⭐'.repeat(hotel.stars || 0) }}</span>
              <span class="hotel-price" v-if="hotel.LYH_place_info">
                {{ hotel.price == null ? '房价待核' : (hotel.LYH_place_info.price == null ? '估算' : '参考') + ' ¥' + hotel.price + '/房晚' }}
              </span>
              <span class="hotel-price" v-else>¥{{ hotel.price }}/晚</span>
            </div>
            <div class="hotel-reason">{{ hotel.reason }}</div>
            <div v-if="hotel.LYH_place_info" class="hotel-reason">
              {{ hotel.LYH_stay_after_days?.length ? '住宿安排 · 第 ' + hotel.LYH_stay_after_days.join('、') + ' 天晚' : '备选住宿' }}
              · 入住条件待核
            </div>
          </div>
        </div>
      </div>

      <!-- 每日行程 -->
      <div class="trip-plan__section" v-if="currentPlan.days?.length">
        <h4>📅 每日行程</h4>
        <el-collapse v-model="activeDays" accordion>
          <el-collapse-item
            v-for="day in currentPlan.days"
            :key="day.day"
            :title="`Day ${day.day} · ${day.title}`"
            :name="day.day"
          >
            <div
              v-for="act in sortedActivities(day.activities)"
              :key="act.time + act.name"
              class="activity-item"
            >
              <span class="activity-time">{{ act.time }}</span>
              <span class="activity-icon">{{ typeIcon(act.type) }}</span>
              <div class="activity-detail">
                <strong>{{ act.name }}</strong>
                <span v-if="act.cost" class="activity-cost">{{ act.cost }}</span>
                <p class="activity-desc">{{ act.description }}</p>
                <p v-if="act.LYH_place_info" class="activity-desc">
                  {{ act.LYH_place_info.source }} · {{ act.LYH_place_info.hours || '营业时段待核' }}
                  <span v-if="act.LYH_place_info.reservation"> · {{ act.LYH_place_info.reservation }}</span>
                </p>
                <el-button v-if="act.LYH_place_id" link size="small" @click="LYH_skipPlace(act)">不感兴趣</el-button>
              </div>
              <button
                v-if="act.type !== 'transport' && act.type !== 'rest'"
                class="activity-swap-btn"
                :disabled="operationLocked || isRegenerating"
                :title="operationLocked || isRegenerating ? 'AI 正在处理中，请稍候' : '不喜欢这个地点？换一个'"
                @click="!operationLocked && !isRegenerating && $emit('refineActivity', { plan: currentPlan, day: day.day, activity: act })"
              >
                🔁 换掉
              </button>
              <!-- AI 正在调整此活动的遮罩 -->
              <div
                v-if="act.type !== 'transport' && act.type !== 'rest'
                  && refiningActivity
                  && refiningActivity.day === day.day
                  && refiningActivity.activityName === act.name"
                class="activity-refining-mask"
              >
                <span class="refining-spinner" />
                <span>AI 正在调整中...</span>
              </div>
            </div>
          </el-collapse-item>
        </el-collapse>
      </div>

      <!-- 费用 -->
      <div class="trip-plan__section" v-if="currentPlan.LYH_budget_check">
        <h4>费用核对（{{ currentPlan.LYH_budget_check.unit === 'group' ? '全团' : '每人' }}）</h4>
        <div v-if="currentPlan.LYH_budget_check.limit" class="cost-row">
          <span>预算</span><span>¥{{ currentPlan.LYH_budget_check.limit }}</span>
        </div>
        <div class="cost-row"><span>已有参考费用</span><span>¥{{ currentPlan.LYH_budget_check.reference }}</span></div>
        <div class="cost-row"><span>另有估算费用</span><span>¥{{ currentPlan.LYH_budget_check.estimated }}</span></div>
        <p>{{ currentPlan.LYH_budget_check.status }}</p>
        <p v-if="currentPlan.LYH_budget_check.nights > 0 && currentPlan.LYH_budget_check.room_count" class="activity-desc">
          住宿按 {{ currentPlan.LYH_budget_check.party_size }} 人、{{ currentPlan.LYH_budget_check.room_count }} 间、
          {{ currentPlan.LYH_budget_check.nights }} 晚估算，最终以实际预订为准。
        </p>
        <p v-if="currentPlan.LYH_budget_check.pending.length" class="activity-desc">
          待核费用 · {{ currentPlan.LYH_budget_check.pending.join('、') }}
        </p>
      </div>
      <div class="trip-plan__section" v-if="currentPlan.estimated_cost">
        <h4>💰 预估费用（每人）</h4>
        <div class="trip-cost">
          <div class="cost-row" v-if="currentPlan.estimated_cost.transport">
            <span>交通</span><span>¥{{ currentPlan.estimated_cost.transport }}</span>
          </div>
          <div class="cost-row" v-if="currentPlan.estimated_cost.hotel">
            <span>住宿</span><span>¥{{ currentPlan.estimated_cost.hotel }}</span>
          </div>
          <div class="cost-row" v-if="currentPlan.estimated_cost.food">
            <span>餐饮</span><span>¥{{ currentPlan.estimated_cost.food }}</span>
          </div>
          <div class="cost-row" v-if="currentPlan.estimated_cost.tickets">
            <span>门票</span><span>¥{{ currentPlan.estimated_cost.tickets }}</span>
          </div>
          <div class="cost-row cost-total">
            <span>合计</span><span>¥{{ currentPlan.estimated_cost.total }}</span>
          </div>
        </div>
      </div>

      <!-- 贴士 -->
      <div class="trip-plan__section" v-if="currentPlan.tips?.length">
        <h4>📝 出行贴士</h4>
        <ul class="trip-tips">
          <li v-for="(tip, i) in currentPlan.tips" :key="i">{{ tip }}</li>
        </ul>
      </div>

      <!-- 🆕 Phase 2: Enrichment 富化数据 -->
      <div v-if="currentPlan?.enrichment" class="trip-enrichment">
        <!-- 天气 -->
        <div v-if="currentPlan.enrichment.weather?.length" class="trip-plan__section enrich-section">
          <h4>🌤️ 沿途天气</h4>
          <div class="enrich-chips">
            <span v-for="(w, i) in currentPlan.enrichment.weather" :key="`${w.city}-${i}`" class="enrich-chip weather">
              {{ w.city }} {{ w.temperature }}℃ {{ w.weather_desc }}
            </span>
          </div>
        </div>
        <!-- 周边美食 -->
        <div v-if="currentPlan.enrichment.foods?.length" class="trip-plan__section enrich-section">
          <h4>🍲 周边美食</h4>
          <div class="enrich-chips">
            <span v-for="f in currentPlan.enrichment.foods.slice(0, 6)" :key="f.food_id || f.name" class="enrich-chip food">
              🍲 {{ f.name }}
              <small v-if="f.distance_km">{{ f.distance_km.toFixed(1) }}km</small>
            </span>
          </div>
        </div>
        <!-- 周边非遗 -->
        <div v-if="currentPlan.enrichment.heritages?.length" class="trip-plan__section enrich-section">
          <h4>🏛️ 周边非遗</h4>
          <div class="enrich-chips">
            <span v-for="h in currentPlan.enrichment.heritages.slice(0, 6)" :key="h.id || h.name" class="enrich-chip heritage">
              🏛️ {{ h.name }}
              <small v-if="h.distance_km">{{ h.distance_km.toFixed(1) }}km</small>
            </span>
          </div>
        </div>
        <!-- 附近酒店 -->
        <div v-if="currentPlan.enrichment.hotels?.length" class="trip-plan__section enrich-section">
          <h4>🏨 附近酒店</h4>
          <div class="enrich-chips">
            <span v-for="h in currentPlan.enrichment.hotels.slice(0, 4)" :key="h.id || h.name" class="enrich-chip hotel">
              🏨 {{ h.name }}
              <small>{{ '⭐'.repeat(h.stars || 0) }} ¥{{ h.price_min || '—' }}/晚</small>
            </span>
          </div>
        </div>
      </div>
      </div>
    </template>

    <!-- 操作栏 -->
    <div class="trip-card__actions">
      <el-button
        type="primary"
        size="small"
        @click="handleSave"
        :disabled="!currentPlan || isRegenerating || operationLocked"
      >
        💾 {{ localSaved || saved ? '已保存' : '保存到我的行程' }}
      </el-button>
      <el-button
        v-if="saved"
        type="primary"
        size="small"
        :loading="sendingEmail"
        :disabled="isRegenerating || operationLocked"
        @click="$emit('sendEmail', currentPlan)"
      >
        📧 发送行程到邮箱
      </el-button>
      <el-button size="small" :disabled="isRegenerating || operationLocked" @click="copyPlan">
        📋 复制
      </el-button>
      <el-button size="small" :disabled="isRegenerating || operationLocked" @click="$emit('refine', currentPlan)">
        ✏️ 调整
      </el-button>
      <el-button size="small" :disabled="isRegenerating || operationLocked" @click="$emit('export', currentPlan)">
        🖼️ 导出
      </el-button>
      <el-button
        size="small"
        :loading="isRegenerating"
        :disabled="(!!regeneratingPlanId && !isRegenerating) || operationLocked"
        @click="$emit('refresh', currentPlan)"
      >
        🔄 换一换
      </el-button>
    </div>
  </div>
</template>

<script setup>
import { ref, computed, watch } from 'vue'
import { ElMessage } from 'element-plus'
import { LYH_recordSignal } from '@/utils/LYH_routePreferences'

function LYH_skipPlace(LYH_activity) {
  const LYH_info = LYH_activity.LYH_place_info || {}
  LYH_recordSignal(LYH_activity.LYH_place_id, [LYH_activity.name, LYH_info.category, ...(LYH_info.tags || [])], 'skip')
  ElMessage.info('将用于后续路线偏好')
}

const props = defineProps({
  plans: { type: Array, default: () => [] },
  savingEnabled: { type: Boolean, default: true },
  /** 外部控制选中的方案 ID（地图图例 ↔ Tab 双向联动） */
  activePlanId: { type: String, default: null },
  /** 是否已保存（控制保存/发送按钮切换） */
  saved: { type: Boolean, default: false },
  /** 邮件发送中 loading 状态 */
  sendingEmail: { type: Boolean, default: false },
  /** 正在"换一换"重新生成的方案 ID（null=无） */
  regeneratingPlanId: { type: String, default: null },
  /** 正在调整中的活动 { day: number, activityName: string } | null */
  refiningActivity: { type: Object, default: null },
  /** 全局操作锁：任意SSE操作进行中时为true，禁用所有操作按钮 */
  operationLocked: { type: Boolean, default: false },
})

const emit = defineEmits(['save', 'refresh', 'planChange', 'refine', 'export', 'sendEmail', 'refineActivity'])

// 初始选项与父页面已记录的当前方案保持一致；未记录时回退到第一套方案
const activePlan = ref(
  props.plans.find(LYH_plan => LYH_plan.plan_id === props.activePlanId)?.plan_id
  || props.plans[0]?.plan_id
  || 'A'
)
const activeDays = ref(1)

const currentPlan = computed(() =>
  props.plans.find(p => p.plan_id === activePlan.value)
)

/** 当前 Tab 的方案是否正在重新生成 */
const isRegenerating = computed(() =>
  !!props.regeneratingPlanId && currentPlan.value?.plan_id === props.regeneratingPlanId
)

// Phase 3: 通知父组件方案切换，用于地图联动
watch(activePlan, (newId) => {
  const plan = props.plans.find(p => p.plan_id === newId)
  if (plan) emit('planChange', plan)
})

// 外部控制同步（地图图例点击 → 切换 Tab）
watch(() => props.activePlanId, (newId) => {
  if (newId && newId !== activePlan.value) {
    activePlan.value = newId
  }
})

function typeIcon(type) {
  const map = {
    food: '🍲', scenery: '📸', culture: '🏛️',
    shopping: '🛍️', transport: '🚗', rest: '😴',
  }
  return map[type] || '📍'
}

/** 按时间排序 activities，确保显示顺序从早到晚 */
function sortedActivities(activities) {
  if (!activities?.length) return []
  return [...activities].sort((a, b) => {
    const tA = a.time || '00:00'
    const tB = b.time || '00:00'
    return tA.localeCompare(tB)
  })
}

const localSaved = ref(false)

function handleSave() {
  if (localSaved.value || props.saved) {
    ElMessage.info('该行程已经保存成功，可在个人中心查看')
    return
  }
  if (!props.savingEnabled) {
    ElMessage.warning('行程数据加载中，请稍后再试')
    return
  }
  localSaved.value = true
  emit('save', currentPlan.value)
}

function formatPlanAsText(plan) {
  if (!plan) return ''
  const lines = []

  // 标题
  const title = plan.title || plan.theme || 'AI 行程方案'
  lines.push(`🌊 ${title}`)
  lines.push('━━━━━━━━━━━━━━━━━━━━')

  // 概述
  if (plan.summary) {
    lines.push('')
    lines.push('📋 方案概述')
    lines.push(plan.summary)
  }

  // 交通
  if (plan.transport) {
    lines.push('')
    lines.push('🚗 交通方案')
    if (plan.transport.to) {
      const t = plan.transport.to
      lines.push(`  去程：${t.route || ''} · ${t.duration || ''} · ${plan.LYH_budget_check ? '票价待核' : '¥' + (t.cost || 0) + '/人'}`)
    }
    if (plan.transport.return) {
      const t = plan.transport.return
      lines.push(`  返程：${t.route || ''} · ${t.duration || ''} · ${plan.LYH_budget_check ? '票价待核' : '¥' + (t.cost || 0) + '/人'}`)
    }
  }

  // 酒店
  if (plan.hotels?.length) {
    lines.push('')
    lines.push('🏨 推荐住宿')
    plan.hotels.forEach((h, i) => {
      const stars = '⭐'.repeat(h.stars || 0)
      const LYH_hotelPrice = h.LYH_place_info && h.price == null ? '房价待核' : `¥${h.price ?? '—'}/房晚`
      lines.push(`  ${i + 1}. ${h.name} ${stars} ${LYH_hotelPrice}`)
      if (h.reason) lines.push(`     ${h.reason}`)
    })
  }

  // 每日行程
  if (plan.days?.length) {
    lines.push('')
    lines.push('📅 每日行程')
    plan.days.forEach(day => {
      lines.push('')
      lines.push(`Day ${day.day} · ${day.title || ''}`)
      lines.push('─'.repeat(30))
      if (day.activities?.length) {
        sortedActivities(day.activities).forEach(act => {
          const time = act.time || ''
          const icon = typeIcon(act.type)
          const cost = act.cost ? ` ${act.LYH_place_info ? act.cost : '¥' + act.cost}` : ''
          lines.push(`  ${time}  ${icon}  ${act.name}${cost}`)
          if (act.description) lines.push(`       ${act.description}`)
        })
      }
    })
  }

  // 费用
  if (plan.LYH_budget_check) {
    const LYH_check = plan.LYH_budget_check
    const LYH_unit = LYH_check.unit === 'group' ? '全团' : '每人'
    lines.push(`\n费用核对（${LYH_unit}）`)
    if (LYH_check.limit) lines.push(`预算 ¥${LYH_check.limit}`)
    lines.push(`参考费用 ¥${LYH_check.reference} · 另有估算费用 ¥${LYH_check.estimated}`)
    lines.push(`${LYH_check.status} · 待核 ${LYH_check.pending.join('、')}`)
  }
  if (plan.estimated_cost) {
    const c = plan.estimated_cost
    lines.push('')
    lines.push('💰 预估费用（每人）')
    const parts = []
    if (c.transport) parts.push(`交通 ¥${c.transport}`)
    if (c.hotel) parts.push(`住宿 ¥${c.hotel}`)
    if (c.food) parts.push(`餐饮 ¥${c.food}`)
    if (c.tickets) parts.push(`门票 ¥${c.tickets}`)
    if (parts.length) lines.push(`  ${parts.join(' | ')}`)
    if (c.total) lines.push(`  合计：¥${c.total}`)
  }

  // 贴士
  if (plan.tips?.length) {
    lines.push('')
    lines.push('📝 出行贴士')
    plan.tips.forEach(tip => lines.push(`  · ${tip}`))
  }

  lines.push('')
  lines.push('━━━━━━━━━━━━━━━━━━━━')
  lines.push('✨ 由 AI 潮汕旅行助手生成')

  return lines.join('\n')
}

function copyPlan() {
  if (!currentPlan.value) return
  const text = formatPlanAsText(currentPlan.value)
  navigator.clipboard.writeText(text).then(() => {
    ElMessage.success('行程已复制到剪贴板，可直接粘贴分享')
  }).catch(() => {
    ElMessage.info('复制失败，请手动选择')
  })
}
</script>

<style scoped>
.trip-card {
  background: var(--surface);
  border-radius: var(--radius-lg);
  padding: var(--space-md);
  max-width: 100%;
  min-width: 0;
  width: 100%;
  font-size: var(--fs-sm);
}

.trip-card__header {
  display: flex;
  align-items: center;
  gap: var(--space-xs);
  font-weight: 600;
  margin-bottom: var(--space-sm);
  color: var(--ink);
}

.trip-card__icon { font-size: 18px; }

.trip-tabs { margin-bottom: var(--space-sm); }

/* ── 换一换重新生成遮罩 ── */
.trip-card__content {
  position: relative;
  min-width: 0;
  width: 100%;
}

.trip-card__regen-mask {
  position: absolute;
  inset: 0;
  z-index: 10;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: var(--space-sm);
  background: oklch(1 0 0 / 0.75);
  backdrop-filter: blur(2px);
  border-radius: var(--radius-sm);
  color: var(--ink);
  font-weight: 600;
}

.regen-spinner {
  width: 28px;
  height: 28px;
  border: 3px solid oklch(0 0 0 / 0.1);
  border-top-color: var(--primary);
  border-radius: 50%;
  animation: regen-spin 0.8s linear infinite;
}

@keyframes regen-spin {
  to { transform: rotate(360deg); }
}

.trip-plan__summary {
  color: var(--muted);
  line-height: 1.6;
  margin-bottom: var(--space-md);
  padding: var(--space-sm) var(--space-md);
  background: var(--bg);
  border-radius: var(--radius-sm);
}

.trip-plan__section {
  margin-bottom: var(--space-md);
}

.trip-plan__section h4 {
  font-size: var(--fs-sm);
  color: var(--ink);
  margin: 0 0 var(--space-sm) 0;
}

.trip-transport {
  display: flex;
  flex-direction: column;
  gap: var(--space-xs);
}

.transport-item {
  display: flex;
  gap: var(--space-sm);
  padding: var(--space-xs) var(--space-sm);
  background: var(--bg);
  border-radius: var(--radius-sm);
  font-size: var(--fs-xs);
}

.transport-label {
  color: var(--primary);
  font-weight: 600;
  white-space: nowrap;
}

.trip-hotels { display: flex; flex-direction: column; gap: var(--space-xs); }

.hotel-item {
  padding: var(--space-sm);
  background: var(--bg);
  border-radius: var(--radius-sm);
  border-left: 3px solid var(--accent);
}

.hotel-info {
  display: flex;
  gap: var(--space-sm);
  align-items: center;
  margin-bottom: 2px;
}

.hotel-name { font-weight: 600; }
.hotel-price { color: var(--primary); font-weight: 600; margin-left: auto; }
.hotel-reason { font-size: var(--fs-xs); color: var(--muted); }

.activity-item {
  display: flex;
  gap: var(--space-sm);
  padding: var(--space-sm) 0;
  border-bottom: 1px solid oklch(0 0 0 / 0.05);
}

.activity-item:last-child { border-bottom: none; }

/* 活动行内"换掉"快捷按钮（hover 显示） */
.activity-swap-btn {
  align-self: flex-start;
  flex-shrink: 0;
  padding: 2px 8px;
  border: 1px solid oklch(0 0 0 / 0.12);
  border-radius: var(--radius-sm);
  background: var(--surface);
  color: var(--muted);
  font-size: var(--fs-xs);
  cursor: pointer;
  opacity: 0;
  transition: opacity 0.15s, color 0.15s, border-color 0.15s;
  white-space: nowrap;
}

.activity-item:hover .activity-swap-btn { opacity: 1; }

.activity-swap-btn:hover:not(:disabled) {
  color: var(--primary);
  border-color: var(--primary);
}

.activity-swap-btn:disabled {
  opacity: 0.35;
  cursor: not-allowed;
}

@media (hover: none) {
  .activity-swap-btn:disabled { opacity: 0.35; }
}

/* 触屏设备无 hover，始终显示 */
@media (hover: none) {
  .activity-swap-btn { opacity: 1; }
}

/* ── 活动行 AI 调整遮罩 ── */
.activity-item {
  position: relative;
}

.activity-refining-mask {
  position: absolute;
  inset: 0;
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 8px;
  background: oklch(1 0 0 / 0.7);
  backdrop-filter: blur(2px);
  border-radius: var(--radius-sm);
  z-index: 5;
  font-weight: 600;
  color: var(--ink);
  font-size: var(--fs-sm);
}

.refining-spinner {
  width: 20px;
  height: 20px;
  border: 2.5px solid oklch(0 0 0 / 0.1);
  border-top-color: var(--primary);
  border-radius: 50%;
  animation: regen-spin 0.8s linear infinite;
}

.activity-time {
  font-size: var(--fs-xs);
  color: var(--muted);
  white-space: nowrap;
  min-width: 44px;
}

.activity-icon { font-size: 16px; }

.activity-detail { flex: 1; min-width: 0; }
.activity-detail strong { display: block; font-size: var(--fs-sm); }
.activity-cost { font-size: var(--fs-xs); color: var(--primary); }
.activity-desc { margin: 2px 0 0; font-size: var(--fs-xs); color: var(--muted); }

.trip-cost { display: flex; flex-direction: column; gap: var(--space-xs); }

.cost-row {
  display: flex;
  justify-content: space-between;
  padding: var(--space-xs) var(--space-sm);
  background: var(--bg);
  border-radius: var(--radius-sm);
  font-size: var(--fs-sm);
}

.cost-total { font-weight: 700; color: var(--primary); }

.trip-tips {
  margin: 0;
  padding-left: var(--space-lg);
  font-size: var(--fs-xs);
  color: var(--muted);
  overflow-wrap: break-word;
  word-break: break-word;
}

.trip-tips li {
  margin-bottom: var(--space-xs);
  overflow-wrap: break-word;
  word-break: break-word;
  white-space: normal;
}

.trip-card__actions {
  display: flex;
  gap: var(--space-sm);
  margin-top: var(--space-md);
  padding-top: var(--space-sm);
  border-top: 1px solid oklch(0 0 0 / 0.06);
  flex-wrap: wrap;
}

/* ── Phase 2: Enrichment 富化数据 ── */
.trip-enrichment {
  border-top: 1px solid oklch(0 0 0 / 0.06);
  padding-top: var(--space-sm);
}

.enrich-section h4 {
  font-size: var(--fs-sm);
  color: var(--ink);
  margin: 0 0 var(--space-xs) 0;
}

.enrich-chips {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}

.enrich-chip {
  display: inline-flex;
  align-items: center;
  gap: 3px;
  padding: 3px 10px;
  border-radius: 10px;
  font-size: 12px;
  line-height: 1.4;
}

.enrich-chip small {
  opacity: 0.7;
  font-size: 10px;
}

.enrich-chip.weather {
  background: oklch(0.55 0.14 160 / 0.1);
  color: #276749;
}

.enrich-chip.food {
  background: #FFF3E0;
  color: #E65100;
}

.enrich-chip.heritage {
  background: #FFEBEE;
  color: #C62828;
}

.enrich-chip.hotel {
  background: #E3F2FD;
  color: #1565C0;
}

</style>
