<template>
  <div class="trip-card" ref="LYH_rootEl">
    <div class="trip-card__header">
      <JourneyMark class="trip-card__icon" name="route" />
      <span class="trip-card__title">旅行方案</span>
    </div>

    <!-- 方案 Tab 切换：恒渲染 A/B/C 三个槽位，顺序固定 -->
    <el-tabs v-if="!LYH_archive" v-model="activePlan" class="trip-tabs">
      <el-tab-pane
        v-for="LYH_slot in LYH_slots"
        :key="LYH_slot.planId"
        :label="LYH_slot.label"
        :name="LYH_slot.planId"
        :disabled="!LYH_slot.selectable"
      />
    </el-tabs>

    <template v-if="currentPlan && !currentPlan.error">
      <div class="trip-card__content" ref="LYH_contentEl">
        <!-- 换一换重新生成遮罩（只罩当前 plan，切 Tab 浏览其他方案不受影响） -->
        <div v-if="isRegenerating" class="trip-card__regen-mask">
          <span class="regen-spinner" />
          <span>AI 正在重新生成方案{{ currentPlan.plan_id }}...</span>
        </div>

        <!-- 概览 -->
        <div :key="activePlan" class="trip-plan__summary">{{ currentPlan.summary }}</div>
        <p v-if="currentPlan.LYH_previous_version" class="activity-desc">{{ LYH_previousNote }}</p>
        <p v-if="currentPlan.LYH_previous_version && currentPlan.LYH_error_message" class="trip-slot-reason">
          本轮失败原因：{{ currentPlan.LYH_error_message }}
        </p>
        <p v-if="currentPlan.LYH_selection" class="LYH_selectionNote">{{ ({model:'模型选点',timeout:'模型超时 · 已按目录选点',invalid:'候选未通过校验 · 已按目录选点',unavailable:'模型不可用 · 已按目录选点'})[currentPlan.LYH_selection] }} · 按已知营业时间排程</p>
        <LYH_MealBook v-if="LYH_archive" :key="currentPlan.plan_id" :plan="currentPlan" />
        <LYH_RoadReview :LYH_review="LYH_review" :LYH_disabled="LYH_writing || LYH_checking || operationLocked" @apply="emit('applyTimes')" />
        <p v-if="LYH_checking" role="status" class="folio-checking">正在核对住宿转场和各站车程…</p>
        <section v-else-if="currentPlan.LYH_schedule" class="folio-time" aria-label="每日时间核对">
          <header><strong>{{ LYH_review ? '原路书' : '每日路书' }}</strong><span>{{ currentPlan.LYH_schedule.changed }} 处时间调整</span></header>
          <div v-for="LYH_row in currentPlan.LYH_schedule.rows" :key="LYH_row.day" class="folio-time-row">
            <b>第{{ LYH_row.day }}天</b>
            <div>
              <p v-if="LYH_row.issue" class="folio-warn">{{ LYH_row.issue }}，保留原时刻</p>
              <template v-else>
                <p v-if="LYH_row.leave">{{ LYH_row.leave }} 出发 → {{ LYH_row.first }} 首站</p>
                <p v-else>{{ LYH_row.first }} 首站</p>
                <small v-if="LYH_row.leave">车程 {{ LYH_row.ride }} 分钟 · 预留 {{ LYH_row.buffer }} 分钟</small>
                <small v-if="LYH_row.checkin">预计 {{ LYH_row.checkin }} 到店</small>
                <details v-if="LYH_row.changes.length">
                  <summary>查看 {{ LYH_row.changes.length }} 处调整</summary>
                  <p v-for="LYH_change in LYH_row.changes" :key="LYH_change.from">{{ LYH_change.from }} → {{ LYH_change.to }}　{{ LYH_change.name }}</p>
                </details>
              </template>
            </div>
          </div>
        </section>
        <p v-if="!LYH_checking && currentPlan.LYH_timing_status" class="activity-desc">{{ currentPlan.LYH_timing_status }}</p>
        <p v-if="currentPlan.LYH_unmet_dishes?.length" class="activity-desc">
          当前餐段未安排{{ currentPlan.LYH_unmet_dishes.join('、') }}，可调整用餐时间或区域。
        </p>

      <!-- 交通 -->
      <div class="trip-plan__section" v-if="currentPlan.transport?.to || currentPlan.transport?.return">
        <h4>交通方案</h4>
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
        <h4>推荐住宿</h4>
        <div class="trip-hotels">
          <div
            v-for="hotel in currentPlan.hotels"
            :key="hotel.name"
            class="hotel-item"
            :class="`hotel-${hotel.level}`"
          >
            <div class="hotel-info">
              <span class="hotel-name">{{ hotel.name }}</span>
              <span class="hotel-stars">{{ '★'.repeat(hotel.stars || 0) }}</span>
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

      <div v-if="LYH_stays.length" class="folio-handover">
        <h4>住宿与次日出发</h4>
        <div v-for="LYH_stay in LYH_stays" :key="LYH_stay.day">
          <strong>第{{ LYH_stay.day }}晚 · {{ LYH_stay.hotel?.name || LYH_stay.issue }}</strong>
          <p v-if="!LYH_stay.issue">{{ LYH_stay.from?.name || '末站待定' }} → 入住 · 次晨 → {{ LYH_stay.to?.name || '首站待定' }}</p>
          <p v-else-if="LYH_stay.hotel">{{ LYH_stay.issue }}</p>
        </div>
      </div>

      <!-- 每日行程 -->
      <div class="trip-plan__section" :class="{ 'trip-day-section': LYH_dayLayout }" v-if="currentPlan.days?.length">
        <h4>每日行程</h4>
        <nav v-if="LYH_dayLayout" class="trip-day-nav" aria-label="按天查看行程">
          <button v-for="LYH_day in currentPlan.days" :key="LYH_day.day" type="button"
            :aria-pressed="activeDays === LYH_day.day" @click="activeDays = LYH_day.day">
            <span>第 {{ LYH_day.day }} 天</span>
            <small v-if="LYH_atlasLayout && LYH_dayFreePeriods(LYH_day.day).length">有留白</small>
          </button>
        </nav>
        <el-collapse v-model="activeDays" accordion :class="{ 'trip-day-accordion': LYH_dayLayout, 'atlas-day-accordion': LYH_atlasLayout }">
          <el-collapse-item
            v-for="day in currentPlan.days"
            :key="day.day"
            :title="`Day ${day.day} · ${day.title}`"
            :name="day.day"
          >
            <div v-if="LYH_dayLayout" class="trip-day-intro" :key="day.day">
              <strong>{{ day.title || '第 ' + day.day + ' 天' }}</strong>
              <span v-if="LYH_atlasLayout" class="atlas-day-count">{{ day.activities?.length || 0 }} 个安排</span>
              <p v-else-if="LYH_dayFreePeriods(day.day).length" class="trip-day-free">{{ LYH_dayFreePeriods(day.day).join('、') }}留白</p>
            </div>
            <div
              v-for="act in sortedActivities(day.activities)"
              :key="act.time + act.name"
              class="activity-item"
              :style="LYH_atlasLayout ? { order: LYH_activityOrder(act.time) } : undefined"
            >
              <span class="activity-time">{{ act.time }}</span>
              <JourneyMark class="activity-icon" :name="LYH_activityMarks[act.type] || 'pin'" />
              <div class="activity-detail">
                <div class="activity-heading">
                  <strong>{{ act.name }}</strong>
                  <span v-if="act.cost" class="activity-cost">{{ act.cost }}</span>
                </div>
                <p v-if="LYH_atlasLayout && act.description" class="atlas-activity-preview">{{ act.description }}</p>
                <details v-if="LYH_dayLayout && (act.description || act.LYH_place_info)" class="trip-day-notes">
                  <summary>地点说明</summary>
                  <p v-if="act.description" class="activity-desc">{{ act.description }}</p>
                  <p v-if="act.LYH_place_info" class="activity-desc">
                    {{ act.LYH_place_info.source }} · {{ act.LYH_place_info.hours || '营业时段待核' }}
                    <span v-if="act.LYH_place_info.reservation"> · {{ act.LYH_place_info.reservation }}</span>
                  </p>
                </details>
                <template v-else-if="!LYH_dayLayout">
                  <p class="activity-desc">{{ act.description }}</p>
                  <p v-if="act.LYH_place_info" class="activity-desc">
                    {{ act.LYH_place_info.source }} · {{ act.LYH_place_info.hours || '营业时段待核' }}
                    <span v-if="act.LYH_place_info.reservation"> · {{ act.LYH_place_info.reservation }}</span>
                  </p>
                </template>
                <el-button v-if="act.LYH_place_id" link size="small" @click="LYH_skipPlace(act)">不感兴趣</el-button>
              </div>
              <button
                v-if="!LYH_archive && act.type !== 'transport' && act.type !== 'rest'"
                class="activity-swap-btn"
                :disabled="LYH_slotActionsDisabled || operationLocked || isRegenerating"
                :title="LYH_slotActionsDisabled || operationLocked || isRegenerating ? 'AI 正在处理中，请稍候' : '不喜欢这个地点？换一个'"
                @click="!LYH_slotActionsDisabled && !operationLocked && !isRegenerating && $emit('refineActivity', { plan: currentPlan, day: day.day, activity: act })"
              >
                <JourneyMark name="exchange" /> 换掉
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
            <template v-if="LYH_atlasLayout">
              <div v-for="LYH_period in LYH_dayFreePeriods(day.day)" :key="LYH_period"
                class="activity-item atlas-free-slot" :style="{ order: LYH_activityOrder(LYH_period) }">
                <span class="activity-time">{{ LYH_period }}</span>
                <div class="activity-detail">
                  <strong>自由安排</strong>
                  <p class="atlas-activity-preview">这段时间按你的要求留白</p>
                </div>
              </div>
            </template>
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
        <h4>预估费用（每人）</h4>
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
        <h4>出行贴士</h4>
        <ul class="trip-tips">
          <li v-for="(tip, i) in currentPlan.tips" :key="i">{{ tip }}</li>
        </ul>
      </div>

      <!-- 🆕 Phase 2: Enrichment 富化数据 -->
      <div v-if="currentPlan?.enrichment" class="trip-enrichment">
        <!-- 天气 -->
        <div v-if="currentPlan.enrichment.weather?.length" class="trip-plan__section enrich-section">
          <h4>沿途天气</h4>
          <div class="enrich-chips">
            <span v-for="(w, i) in currentPlan.enrichment.weather" :key="`${w.city}-${i}`" class="enrich-chip weather">
              {{ w.city }} {{ w.temperature }}℃ {{ w.weather_desc }}
            </span>
          </div>
        </div>
        <!-- 周边美食 -->
        <div v-if="currentPlan.enrichment.foods?.length" class="trip-plan__section enrich-section">
          <h4>周边美食</h4>
          <div class="enrich-chips">
            <span v-for="f in currentPlan.enrichment.foods.slice(0, 6)" :key="f.food_id || f.name" class="enrich-chip food">
              {{ f.name }}
              <small v-if="f.distance_km">{{ f.distance_km.toFixed(1) }}km</small>
            </span>
          </div>
        </div>
        <!-- 周边非遗 -->
        <div v-if="currentPlan.enrichment.heritages?.length" class="trip-plan__section enrich-section">
          <h4>周边非遗</h4>
          <div class="enrich-chips">
            <span v-for="h in currentPlan.enrichment.heritages.slice(0, 6)" :key="h.id || h.name" class="enrich-chip heritage">
              {{ h.name }}
              <small v-if="h.distance_km">{{ h.distance_km.toFixed(1) }}km</small>
            </span>
          </div>
        </div>
        <!-- 附近酒店 -->
        <div v-if="currentPlan.enrichment.hotels?.length" class="trip-plan__section enrich-section">
          <h4>附近酒店</h4>
          <div class="enrich-chips">
            <span v-for="h in currentPlan.enrichment.hotels.slice(0, 4)" :key="h.id || h.name" class="enrich-chip hotel">
              {{ h.name }}
              <small>{{ '★'.repeat(h.stars || 0) }} ¥{{ h.price_min || '—' }}/晚</small>
            </span>
          </div>
        </div>
      </div>
      </div>
    </template>

    <!-- 失败槽位占位面板 -->
    <div v-else-if="LYH_currentSlot?.state === 'failed'" class="trip-slot-placeholder trip-slot-placeholder--failed">
      <h4 class="trip-slot-placeholder__title">方案{{ LYH_currentSlot.planId }} 未能生成</h4>
      <p class="trip-slot-placeholder__reason">{{ LYH_currentSlot.plan?.LYH_error_message || '未知错误' }}</p>
      <p class="trip-slot-placeholder__hint">可点击上方“整组重做”重新生成。</p>
    </div>
    <!-- 未生成槽位占位面板 -->
    <div v-else-if="LYH_currentSlot?.state === 'missing'" class="trip-slot-placeholder trip-slot-placeholder--missing">
      <h4 class="trip-slot-placeholder__title">方案{{ LYH_currentSlot.planId }} 暂无方案</h4>
      <p class="trip-slot-placeholder__hint">本轮生成已结束，该套路线没有返回结果。可点击上方“整组重做”重新生成。</p>
    </div>

    <!-- 操作栏 -->
    <div v-if="LYH_archive" class="trip-card__actions"><el-button size="small" @click="copyPlan">复制路书</el-button></div>
    <div v-else class="trip-card__actions">
      <el-button
        type="primary"
        size="small"
        @click="handleSave"
        :disabled="LYH_slotActionsDisabled || !currentPlan || isRegenerating || operationLocked"
      >
        {{ localSaved || saved ? '已保存' : '保存到我的行程' }}
      </el-button>
      <el-button
        v-if="saved"
        type="primary"
        size="small"
        :loading="sendingEmail"
        :disabled="LYH_slotActionsDisabled || isRegenerating || operationLocked"
        @click="$emit('sendEmail', currentPlan)"
      >
        发送行程到邮箱
      </el-button>
      <el-button size="small" :disabled="LYH_slotActionsDisabled || isRegenerating || operationLocked" @click="copyPlan">
        复制
      </el-button>
      <el-button size="small" :disabled="LYH_slotActionsDisabled || isRegenerating || operationLocked" @click="$emit('refine', currentPlan)">
        调整
      </el-button>
      <el-button size="small" :disabled="LYH_slotActionsDisabled || isRegenerating || operationLocked" @click="$emit('export', currentPlan)">
        导出
      </el-button>
      <el-button
        size="small"
        :loading="isRegenerating"
        :disabled="LYH_slotActionsDisabled || (!!regeneratingPlanId && !isRegenerating) || operationLocked"
        @click="$emit('refresh', currentPlan)"
      >
        换一换
      </el-button>
    </div>
  </div>
</template>

<script setup>
import { LYH_nights } from '@/utils/LYH_overnight.js'
import { ref, computed, watch, nextTick } from 'vue'
import { ElMessage } from 'element-plus'
import { LYH_activityMarks } from '@/utils/journeyMarks'
import { LYH_recordSignal } from '@/utils/LYH_routePreferences'
import {
  LYH_SLOT_IDS,
  LYH_slotStateOf,
  LYH_slotActionsEnabled,
  LYH_slotLabel,
  LYH_slotSelectable,
  LYH_planScheduleKey,
} from '@/utils/LYH_planRound'

function LYH_skipPlace(LYH_activity) {
  const LYH_info = LYH_activity.LYH_place_info || {}
  LYH_recordSignal(LYH_activity.LYH_place_id, [LYH_activity.name, LYH_info.category, ...(LYH_info.tags || [])], 'skip')
  ElMessage.info('将用于后续路线偏好')
}

import LYH_MealBook from './LYH_MealBook.vue'
import LYH_RoadReview from './LYH_RoadReview.vue'
const props = defineProps({
  LYH_archive: Boolean,
  LYH_review: Object,
  LYH_writing: Boolean,
  plans: { type: Array, default: () => [] },
  LYH_dayLayout: { type: Boolean, default: false },
  LYH_atlasLayout: { type: Boolean, default: false },
  LYH_checking: Boolean,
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
  /** 全局操作锁：任意单套/微调 SSE 操作进行中时为 true，禁用会冲突的卡片操作 */
  operationLocked: { type: Boolean, default: false },
  /** 整组进行中（含重连中）：决定空槽位是 pending 还是 missing，并控制上一版卡操作 */
  LYH_groupActive: { type: Boolean, default: false },
})

const emit = defineEmits(['applyTimes','save', 'refresh', 'planChange', 'refine', 'export', 'sendEmail', 'refineActivity'])

const LYH_rootEl = ref(null)
const LYH_contentEl = ref(null)

/** 固定 A/B/C 三个槽位：恒渲染、顺序固定，plans 里没有的 plan_id 按槽位状态补齐 */
const LYH_slots = computed(() => LYH_SLOT_IDS.map(LYH_planId => {
  const LYH_plan = props.plans.find(LYH_item => LYH_item?.plan_id === LYH_planId) || null
  const LYH_state = LYH_slotStateOf(LYH_plan, props.LYH_groupActive)
  return {
    planId: LYH_planId,
    plan: LYH_plan,
    state: LYH_state,
    selectable: LYH_slotSelectable(LYH_state),
    label: LYH_slotLabel(LYH_planId, LYH_plan, LYH_state),
  }
}))

/** R4：activePlanId 命中可选中槽位则用它；否则优先 complete，其次 previous，再取第一个可选中槽位 */
function LYH_pickSlot(LYH_list, LYH_preferredId) {
  const LYH_hit = LYH_list.find(LYH_slot => LYH_slot.planId === LYH_preferredId && LYH_slot.selectable)
  if (LYH_hit) return LYH_hit.planId
  const LYH_complete = LYH_list.find(LYH_slot => LYH_slot.state === 'complete')
  if (LYH_complete) return LYH_complete.planId
  const LYH_previous = LYH_list.find(LYH_slot => LYH_slot.state === 'previous')
  if (LYH_previous) return LYH_previous.planId
  const LYH_any = LYH_list.find(LYH_slot => LYH_slot.selectable)
  return LYH_any ? LYH_any.planId : ''
}

// 初始选项与父页面已记录的当前方案保持一致；未记录时按槽位状态回退
const activePlan = ref(LYH_pickSlot(LYH_slots.value, props.activePlanId))
const activeDays = ref(1)

const LYH_currentSlot = computed(() =>
  LYH_slots.value.find(LYH_slot => LYH_slot.planId === activePlan.value) || null
)

const currentPlan = computed(() => LYH_currentSlot.value?.plan || null)
const LYH_stays = computed(() => LYH_nights(currentPlan.value))

watch(currentPlan, (LYH_plan) => {
  if (props.LYH_dayLayout && LYH_plan?.days?.length
      && !LYH_plan.days.some(LYH_day => LYH_day.day === activeDays.value)) {
    activeDays.value = LYH_plan.days[0].day
  }
})

function LYH_dayFreePeriods(LYH_day) {
  return [...new Set((currentPlan.value?.LYH_requirements?.LYH_free_periods || [])
    .filter(LYH_item => LYH_item.day === LYH_day)
    .map(LYH_item => LYH_item.period).filter(Boolean))]
}

const LYH_periodOrder = { 全天: 0, 早上: 360, 上午: 360, 中午: 660, 下午: 720, 傍晚: 1020, 晚上: 1080 }

function LYH_activityOrder(LYH_time) {
  const LYH_clock = /^(\d{1,2}):(\d{2})/.exec(LYH_time)
  return LYH_clock ? Number(LYH_clock[1]) * 60 + Number(LYH_clock[2]) : (LYH_periodOrder[LYH_time] ?? 1440)
}

/** 当前 Tab 的方案是否正在重新生成 */
const isRegenerating = computed(() =>
  !!props.regeneratingPlanId && currentPlan.value?.plan_id === props.regeneratingPlanId
)

/**
 * 操作可用性：已定稿（complete）的槽位在整组进行中也可独立操作；
 * 上一版仅整组结束后可用；pending / failed / missing 始终禁用。
 */
const LYH_slotActionsDisabled = computed(() =>
  !LYH_slotActionsEnabled(LYH_currentSlot.value?.plan || null, props.LYH_groupActive)
)

/** 上一版标注文案：进行中 / 本轮失败保留 / 无进行中轮次 */
const LYH_previousNote = computed(() => {
  const LYH_plan = currentPlan.value
  if (!LYH_plan?.LYH_previous_version) return ''
  if (LYH_plan.LYH_error_message) return '上一版方案 · 本轮重新生成未成功，已保留上一版'
  return props.LYH_groupActive ? '上一版方案 · 本轮新结果尚未完成' : '上一版方案'
})

// Phase 3: 通知父组件方案切换，用于地图联动
watch(activePlan, (newId) => {
  const LYH_slot = LYH_slots.value.find(LYH_item => LYH_item.planId === newId)
  if (!LYH_slot) return
  if (LYH_slot.plan && !LYH_slot.plan.error) {
    emit('planChange', LYH_slot.plan)
  } else {
    // 占位槽位（failed / missing）：父组件据此回到「全部」高亮
    emit('planChange', {
      plan_id: LYH_slot.planId,
      error: LYH_slot.state === 'failed',
      LYH_slot_state: LYH_slot.state,
    })
  }
})

// 外部控制同步（地图图例点击 / 首卡接管 → 切换 Tab）
watch(() => props.activePlanId, (newId) => {
  if (newId && newId !== activePlan.value) {
    const LYH_slot = LYH_slots.value.find(LYH_item => LYH_item.planId === newId)
    if (LYH_slot?.selectable) activePlan.value = newId
  }
})

// 选中项失效（如整组重做清掉了失败占位）时按 R4 重新初始化；卡片原位更新不改变选中项
watch(LYH_slots, (LYH_slotList) => {
  const LYH_current = LYH_slotList.find(LYH_slot => LYH_slot.planId === activePlan.value)
  if (LYH_current?.selectable) return
  const LYH_next = LYH_pickSlot(LYH_slotList, props.activePlanId)
  if (LYH_next !== activePlan.value) activePlan.value = LYH_next
})

// 焦点不被抢：仅当焦点原本位于被整卡替换的内容区内时，替换后把焦点移到该方案的 Tab
let LYH_focusPlanId = null
watch(() => props.plans, (LYH_newPlans, LYH_oldPlans) => {
  if (typeof document === 'undefined' || LYH_focusPlanId) return
  const LYH_content = LYH_contentEl.value
  const LYH_activeElement = document.activeElement
  if (!LYH_content || !LYH_activeElement || LYH_activeElement === document.body
    || !LYH_content.contains(LYH_activeElement)) return
  const LYH_planId = activePlan.value
  const LYH_before = LYH_oldPlans?.find(LYH_plan => LYH_plan?.plan_id === LYH_planId)
  const LYH_after = LYH_newPlans?.find(LYH_plan => LYH_plan?.plan_id === LYH_planId)
  if (!LYH_before || !LYH_after || LYH_before === LYH_after) return
  if (LYH_planScheduleKey(LYH_before) === LYH_planScheduleKey(LYH_after)) return
  LYH_focusPlanId = LYH_planId
  nextTick(() => {
    const LYH_target = LYH_focusPlanId
    LYH_focusPlanId = null
    if (!LYH_target) return
    const LYH_tab = LYH_rootEl.value?.querySelector(`[id="tab-${LYH_target}"]`)
    if (LYH_tab && typeof LYH_tab.focus === 'function') LYH_tab.focus()
  })
})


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
  lines.push(`${title}`)
  lines.push('━━━━━━━━━━━━━━━━━━━━')

  // 概述
  if (plan.summary) {
    lines.push('')
    lines.push('方案概述')
    lines.push(plan.summary)
  }

  // 交通
  if (plan.transport) {
    lines.push('')
    lines.push('交通方案')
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
    lines.push('推荐住宿')
    plan.hotels.forEach((h, i) => {
      const stars = '★'.repeat(h.stars || 0)
      const LYH_hotelPrice = h.LYH_place_info && h.price == null ? '房价待核' : `¥${h.price ?? '—'}/房晚`
      lines.push(`  ${i + 1}. ${h.name} ${stars} ${LYH_hotelPrice}`)
      if (h.reason) lines.push(`     ${h.reason}`)
    })
  }

  // 每日行程
  if (plan.days?.length) {
    lines.push('')
    lines.push('每日行程')
    plan.days.forEach(day => {
      lines.push('')
      lines.push(`Day ${day.day} · ${day.title || ''}`)
      lines.push('─'.repeat(30))
      const LYH_row = plan.LYH_schedule?.rows?.find(LYH_r => LYH_r.day === day.day)
      if (LYH_row?.issue) lines.push('待核对 · '+LYH_row.issue)
      else if (LYH_row?.leave) lines.push(LYH_row.leave+' 从住宿出发，车程约 '+LYH_row.ride+' 分钟，预留 '+LYH_row.buffer+' 分钟')
      if (day.activities?.length) {
        sortedActivities(day.activities).forEach(act => {
          const time = act.time || ''
          const cost = act.cost ? ` ${act.LYH_place_info ? act.cost : '¥' + act.cost}` : ''
          lines.push(`  ${time}  ${act.name}${cost}`)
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
    lines.push('预估费用（每人）')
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
    lines.push('出行贴士')
    plan.tips.forEach(tip => lines.push(`  · ${tip}`))
  }

  lines.push('')
  lines.push('━━━━━━━━━━━━━━━━━━━━')
  lines.push('由 AI 潮汕旅行助手生成')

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

.activity-item:hover .activity-swap-btn,
.activity-swap-btn:focus-visible { opacity: 1; }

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

/* ── 槽位占位面板（生成失败 / 未生成） ── */
.trip-slot-placeholder {
  padding: var(--space-md);
  border-radius: var(--radius-sm);
  background: var(--bg);
  color: var(--muted);
  font-size: var(--fs-sm);
  line-height: 1.6;
}

.trip-slot-placeholder--failed {
  background: var(--status-error-bg);
  color: var(--status-error);
}

.trip-slot-placeholder__title {
  margin: 0 0 var(--space-sm);
  font-size: var(--fs-sm);
  font-weight: 600;
  color: var(--ink);
}

.trip-slot-placeholder--failed .trip-slot-placeholder__title {
  color: var(--status-error);
}

.trip-slot-placeholder__reason {
  margin: 0 0 var(--space-sm);
  color: var(--status-error);
  overflow-wrap: break-word;
  word-break: break-word;
}

.trip-slot-placeholder__hint {
  margin: 0;
  font-size: var(--fs-xs);
  color: inherit;
}

.trip-slot-reason {
  margin: 2px 0 0;
  font-size: var(--fs-xs);
  color: var(--status-error);
  overflow-wrap: break-word;
  word-break: break-word;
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
