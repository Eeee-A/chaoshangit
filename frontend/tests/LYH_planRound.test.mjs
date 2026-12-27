/**
 * RP-003 G2：三套路线并发渐进渲染的轮次与固定槽位单测（无第三方依赖，node --test 直接运行）。
 *
 * 按 G1 规格 2.2 的 S1–S10 事件序列回放，核对：固定 A/B/C 槽位与顺序、进度计数、
 * 当前 Tab、首卡接管、地图绘制触发、草稿顺序与内容、重复卡去重、整组结束、
 * 取消后重开、整组重做留旧卡、旧轮次与结束后事件丢弃、增量只进 enrichment。
 */
import LYH_test from 'node:test'
import LYH_assert from 'node:assert/strict'
import LYH_fs from 'node:fs'
import LYH_path from 'node:path'

import {
  LYH_SLOT_IDS,
  LYH_createRoundTracker,
  LYH_draftPlans,
  LYH_isCompleteCard,
  LYH_orderedPlans,
  LYH_slotActionsEnabled,
  LYH_slotLabel,
  LYH_slotSelectable,
  LYH_slotStateOf,
} from '../src/utils/LYH_planRound.js'

const LYH_TRIP_CARD_SRC = LYH_fs.readFileSync(
  LYH_path.resolve(import.meta.dirname, '../src/components/business/TripCard.vue'), 'utf8',
)
const LYH_TRIP_CREATE_SRC = LYH_fs.readFileSync(
  LYH_path.resolve(import.meta.dirname, '../src/views/trip/TripCreate.vue'), 'utf8',
)

function LYH_card(LYH_planId, LYH_overrides = {}) {
  return {
    plan_id: LYH_planId,
    theme: `主题${LYH_planId}`,
    title: `标题${LYH_planId}`,
    summary: `概述${LYH_planId}`,
    LYH_complete: true,
    days: [{
      day: 1,
      title: '第1天',
      activities: [{ time: '09:00', name: `${LYH_planId}-景点`, type: 'scenery', lat: 23.6, lng: 116.6 }],
    }],
    hotels: [],
    ...LYH_overrides,
  }
}

function LYH_routeGeo(LYH_seed) {
  return { waypoints: [{ name: `p${LYH_seed}a`, lat: 23.6, lng: 116.6 }, { name: `p${LYH_seed}b`, lat: 23.7, lng: 116.7 }] }
}

/** 页面状态镜像：与 TripCreate.vue 的接线一一对应（begin / apply / finish / cancel）。 */
function LYH_page() {
  const LYH_tracker = LYH_createRoundTracker()
  const LYH_state = {
    plans: [],
    activePlanId: null,
    groupActive: false,
    lock: false,
    announcements: [],
    draws: [],
    completed: 0,
    draft: null,
    offline: false,
  }
  return {
    state: LYH_state,
    tracker: LYH_tracker,
    LYH_begin(LYH_redo = false) {
      const LYH_previous = LYH_redo ? LYH_draftPlans(LYH_state.plans) : []
      const LYH_round = LYH_tracker.begin()
      LYH_state.groupActive = true
      LYH_state.lock = true
      LYH_state.completed = 0
      LYH_state.draft = null
      LYH_state.plans = LYH_previous.map(LYH_plan => {
        const { LYH_error_message: LYH_dropped, ...LYH_rest } = LYH_plan
        return { ...LYH_rest, LYH_previous_version: true }
      })
      if (!LYH_redo) {
        LYH_state.activePlanId = null
        LYH_state.draws = []
        LYH_state.announcements = []
      }
      return LYH_round
    },
    LYH_tripCard(LYH_plan, LYH_round) {
      const LYH_result = LYH_tracker.applyTripCard(LYH_state.plans, LYH_plan, LYH_round, {
        activePlanId: LYH_state.activePlanId,
      })
      if (LYH_result.action === 'drop' || LYH_result.action === 'duplicate') return LYH_result
      LYH_state.plans = LYH_result.plans
      if (LYH_result.announce) LYH_state.announcements.push(LYH_result.announce)
      if (LYH_result.selectPlanId) LYH_state.activePlanId = LYH_result.selectPlanId
      if (LYH_result.drawRoute) LYH_state.draws.push(LYH_result.planId)
      LYH_state.completed = LYH_result.completedCount
      return LYH_result
    },
    LYH_enrichment(LYH_data, LYH_round) {
      const LYH_result = LYH_tracker.applyEnrichment(LYH_state.plans, LYH_data, LYH_round)
      if (LYH_result.action === 'apply') LYH_state.plans = LYH_result.plans
      return LYH_result
    },
    LYH_planFailed(LYH_data, LYH_round) {
      const LYH_result = LYH_tracker.applyPlanFailed(LYH_state.plans, LYH_data, LYH_round)
      if (LYH_result.action === 'drop' || LYH_result.action === 'ignore') return LYH_result
      LYH_state.plans = LYH_result.plans
      if (LYH_result.announce) LYH_state.announcements.push(LYH_result.announce)
      return LYH_result
    },
    LYH_reconnect(LYH_round, LYH_attempt, LYH_max = 2) {
      const LYH_info = LYH_tracker.setReconnect(LYH_round, LYH_attempt, LYH_max)
      if (LYH_info) LYH_state.announcements.push(`连接中断，正在重连（第 ${LYH_attempt} 次，共 ${LYH_max} 次）`)
      return LYH_info
    },
    LYH_finish(LYH_round, LYH_reason) {
      const LYH_result = LYH_tracker.finish(LYH_round, LYH_reason)
      if (!LYH_result) return null
      LYH_state.groupActive = false
      LYH_state.lock = false
      LYH_state.completed = LYH_result.completedCount
      if (LYH_result.completedCount > 0) LYH_state.draft = LYH_draftPlans(LYH_state.plans)
      if (LYH_result.completedCount === 0 && LYH_state.plans.length === 0) LYH_state.offline = true
      return LYH_result
    },
    LYH_cancel() {
      LYH_tracker.cancel()
      LYH_state.groupActive = false
      LYH_state.lock = false
      LYH_state.plans = []
      LYH_state.activePlanId = null
      LYH_state.draws = []
      LYH_state.announcements = []
      LYH_state.draft = null
    },
    LYH_slots() {
      return LYH_SLOT_IDS.map(LYH_id =>
        LYH_slotStateOf(LYH_state.plans.find(LYH_plan => LYH_plan.plan_id === LYH_id) || null, LYH_state.groupActive))
    },
    LYH_operable(LYH_id) {
      const LYH_plan = LYH_state.plans.find(LYH_item => LYH_item.plan_id === LYH_id) || null
      return LYH_slotActionsEnabled(LYH_plan, LYH_state.groupActive)
    },
  }
}

LYH_test('S1 乱序：B、C 在 A 完成前渲染，槽位固定 A/B/C，Tab 停在 B', () => {
  const LYH_p = LYH_page()
  const LYH_round = LYH_p.LYH_begin()
  LYH_assert.equal(LYH_p.LYH_tripCard(LYH_card('B', { route_geo: LYH_routeGeo(1) }), LYH_round).action, 'new')
  LYH_assert.equal(LYH_p.state.completed, 1)
  LYH_p.LYH_enrichment({ type: 'route_weather', plan_id: 'B', weather: [{ city: '潮州' }] }, LYH_round)
  LYH_assert.equal(LYH_p.LYH_tripCard(LYH_card('C', { route_geo: LYH_routeGeo(2) }), LYH_round).action, 'new')
  LYH_assert.equal(LYH_p.state.completed, 2)
  LYH_p.LYH_enrichment({ type: 'route_foods', plan_id: 'C', foods: [{ name: '卤鹅' }] }, LYH_round)
  LYH_assert.equal(LYH_p.LYH_tripCard(LYH_card('A', { route_geo: LYH_routeGeo(3) }), LYH_round).action, 'new')
  LYH_assert.equal(LYH_p.state.completed, 3)

  LYH_assert.deepEqual(LYH_orderedPlans(LYH_p.state.plans).map(LYH_foundPlan => LYH_foundPlan.plan_id), ['A', 'B', 'C'])
  LYH_assert.deepEqual(LYH_p.LYH_slots(), ['complete', 'complete', 'complete'])
  LYH_assert.equal(LYH_p.state.activePlanId, 'B')
  LYH_assert.deepEqual(LYH_p.state.draws, ['B', 'C', 'A'])
  LYH_assert.deepEqual(LYH_p.state.announcements, [
    '方案B 已就绪，本轮已就绪 1/3',
    '方案C 已就绪，本轮已就绪 2/3',
    '方案A 已就绪，本轮已就绪 3/3',
  ])
  LYH_assert.equal(LYH_p.state.plans.find(LYH_foundPlan => LYH_foundPlan.plan_id === 'B').enrichment.weather.length, 1)
  LYH_assert.equal(LYH_p.state.plans.find(LYH_foundPlan => LYH_foundPlan.plan_id === 'C').enrichment.foods.length, 1)

  LYH_assert.equal(LYH_p.LYH_finish(LYH_round, 'done').completedCount, 3)
  LYH_assert.equal(LYH_p.state.lock, false)
  LYH_assert.deepEqual(LYH_p.state.draft.map(LYH_foundPlan => LYH_foundPlan.plan_id), ['A', 'B', 'C'])
})

LYH_test('S2 重复：相同卡丢弃；日程相同只合并周边；route_geo 变化才重绘', () => {
  const LYH_p = LYH_page()
  const LYH_round = LYH_p.LYH_begin()
  const LYH_first = LYH_card('B', { route_geo: LYH_routeGeo(1) })
  LYH_p.LYH_tripCard(LYH_first, LYH_round)
  LYH_assert.equal(LYH_p.LYH_tripCard(structuredClone(LYH_first), LYH_round).action, 'duplicate')
  LYH_assert.equal(LYH_p.state.completed, 1)

  const LYH_enriched = LYH_p.LYH_tripCard({ ...structuredClone(LYH_first), enrichment: { weather: [{ city: '潮州' }] } }, LYH_round)
  LYH_assert.equal(LYH_enriched.action, 'enrich')
  LYH_assert.equal(LYH_enriched.drawRoute, false)

  const LYH_rerouted = LYH_p.LYH_tripCard({
    ...structuredClone(LYH_first),
    enrichment: { weather: [{ city: '潮州' }] },
    route_geo: LYH_routeGeo(9),
  }, LYH_round)
  LYH_assert.equal(LYH_rerouted.action, 'enrich')
  LYH_assert.equal(LYH_rerouted.drawRoute, true)

  LYH_p.LYH_tripCard(LYH_card('C'), LYH_round)
  LYH_p.LYH_tripCard(LYH_card('A'), LYH_round)
  LYH_assert.equal(LYH_p.state.completed, 3)
  LYH_assert.deepEqual(LYH_p.state.draws, ['B', 'B', 'C', 'A'])
  LYH_assert.deepEqual(
    LYH_p.state.plans.find(LYH_foundPlan => LYH_foundPlan.plan_id === 'B').days,
    LYH_first.days,
    '主行程不得被周边增量覆盖',
  )
  LYH_p.LYH_finish(LYH_round, 'done')
  LYH_assert.equal(new Set(LYH_p.state.draft.map(LYH_foundPlan => LYH_foundPlan.plan_id)).size, 3)
})

LYH_test('S3 有失败：失败槽位记录原因，不计入成功数，不进入草稿', () => {
  const LYH_p = LYH_page()
  const LYH_round = LYH_p.LYH_begin()
  LYH_p.LYH_tripCard(LYH_card('B'), LYH_round)
  const LYH_failed = LYH_p.LYH_planFailed({ type: 'plan_failed', theme_id: 'A', theme: '美食寻味', error: '模型超时' }, LYH_round)
  LYH_assert.equal(LYH_failed.action, 'failed')
  LYH_assert.deepEqual(LYH_p.LYH_slots(), ['failed', 'complete', 'pending'])
  LYH_assert.equal(LYH_p.state.plans.find(LYH_foundPlan => LYH_foundPlan.plan_id === 'A').LYH_error_message, '模型超时')
  LYH_p.LYH_tripCard(LYH_card('C'), LYH_round)
  LYH_assert.equal(LYH_p.state.completed, 2)
  LYH_assert.deepEqual(LYH_p.state.draws, ['B', 'C'])
  LYH_assert.ok(LYH_p.state.announcements.includes('方案A 生成失败，可在“方案A”标签查看原因'))
  LYH_p.LYH_finish(LYH_round, 'done')
  LYH_assert.equal(LYH_p.state.draft.length, 2)
  LYH_assert.ok(LYH_p.state.draft.every(LYH_foundPlan => !LYH_foundPlan.error))
})

LYH_test('S4 中断后重连成功：重连期间保留卡片与锁；重连后原位替换', () => {
  const LYH_p = LYH_page()
  const LYH_round = LYH_p.LYH_begin()
  LYH_p.LYH_tripCard(LYH_card('B'), LYH_round)
  LYH_assert.ok(LYH_p.LYH_reconnect(LYH_round, 1, 2))
  LYH_assert.equal(LYH_p.state.groupActive, true)
  LYH_assert.equal(LYH_p.state.lock, true)
  LYH_assert.equal(LYH_p.state.completed, 1)
  LYH_assert.ok(LYH_p.state.announcements.includes('连接中断，正在重连（第 1 次，共 2 次）'))

  const LYH_replaced = LYH_p.LYH_tripCard(LYH_card('B', {
    days: [{ day: 1, title: '第1天', activities: [{ time: '10:00', name: 'B-新景点', type: 'scenery', lat: 23.65, lng: 116.65 }] }],
  }), LYH_round)
  LYH_assert.equal(LYH_replaced.action, 'replace')
  LYH_assert.equal(LYH_p.state.completed, 1)
  LYH_assert.ok(LYH_p.state.announcements.includes('方案B 已更新'))
  LYH_assert.equal(LYH_p.state.draws.filter(LYH_drawId => LYH_drawId === 'B').length, 2)

  LYH_p.LYH_tripCard(LYH_card('C'), LYH_round)
  LYH_p.LYH_tripCard(LYH_card('A'), LYH_round)
  LYH_p.LYH_finish(LYH_round, 'done')
  LYH_assert.equal(LYH_p.state.completed, 3)
  LYH_assert.equal(LYH_p.state.activePlanId, 'B')
})

LYH_test('S5 中断耗尽：整组结束、锁释放、缺失槽位为 missing、草稿为已完成套数', () => {
  const LYH_p = LYH_page()
  const LYH_round = LYH_p.LYH_begin()
  LYH_p.LYH_tripCard(LYH_card('B'), LYH_round)
  LYH_p.LYH_tripCard(LYH_card('C'), LYH_round)
  LYH_p.LYH_reconnect(LYH_round, 1)
  LYH_p.LYH_reconnect(LYH_round, 2)
  const LYH_result = LYH_p.LYH_finish(LYH_round, 'exhausted')
  LYH_assert.equal(LYH_result.reason, 'exhausted')
  LYH_assert.equal(LYH_result.completedCount, 2)
  LYH_assert.equal(LYH_p.state.lock, false)
  LYH_assert.deepEqual(LYH_p.LYH_slots(), ['missing', 'complete', 'complete'])
  LYH_assert.equal(LYH_p.state.draft.length, 2)
  LYH_assert.equal(LYH_p.state.offline, false)
})

LYH_test('S6 取消后重开：清空卡片/图层/草稿；旧轮次事件丢弃；新轮次从 0 开始', () => {
  const LYH_p = LYH_page()
  const LYH_oldRound = LYH_p.LYH_begin()
  LYH_p.LYH_tripCard(LYH_card('B'), LYH_oldRound)
  LYH_p.LYH_cancel()
  LYH_assert.equal(LYH_p.state.plans.length, 0)
  LYH_assert.equal(LYH_p.state.draws.length, 0)
  LYH_assert.equal(LYH_p.state.draft, null)
  LYH_assert.equal(LYH_p.state.groupActive, false)
  LYH_assert.equal(LYH_p.state.lock, false)

  const LYH_stale = LYH_p.LYH_tripCard(LYH_card('A'), LYH_oldRound)
  LYH_assert.equal(LYH_stale.action, 'drop')
  LYH_assert.equal(LYH_stale.reason, 'stale-round')

  const LYH_newRound = LYH_p.LYH_begin()
  LYH_p.LYH_tripCard(LYH_card('C'), LYH_newRound)
  LYH_assert.equal(LYH_p.state.completed, 1)
  LYH_assert.equal(LYH_p.state.activePlanId, 'C')
  LYH_p.LYH_tripCard(LYH_card('B'), LYH_newRound)
  LYH_p.LYH_tripCard(LYH_card('A'), LYH_newRound)
  LYH_p.LYH_finish(LYH_newRound, 'done')
  LYH_assert.equal(LYH_p.state.completed, 3)
  LYH_assert.equal(LYH_p.state.activePlanId, 'C')
})

LYH_test('S7 整组重做留旧卡：旧卡标 previous；失败保留旧卡并记录原因；选中项不变', () => {
  const LYH_p = LYH_page()
  const LYH_firstRound = LYH_p.LYH_begin()
  for (const LYH_id of ['A', 'B', 'C']) LYH_p.LYH_tripCard(LYH_card(LYH_id), LYH_firstRound)
  LYH_p.LYH_finish(LYH_firstRound, 'done')
  LYH_assert.equal(LYH_p.state.activePlanId, 'A')

  const LYH_redoRound = LYH_p.LYH_begin(true)
  LYH_assert.equal(LYH_p.state.plans.length, 3)
  LYH_assert.ok(LYH_p.state.plans.every(LYH_foundPlan => LYH_foundPlan.LYH_previous_version))
  LYH_assert.equal(LYH_p.state.completed, 0)

  const LYH_b = LYH_p.LYH_tripCard(LYH_card('B', { summary: '本轮新结果' }), LYH_redoRound)
  LYH_assert.equal(LYH_b.action, 'replace')
  LYH_assert.equal(LYH_p.state.plans.find(LYH_foundPlan => LYH_foundPlan.plan_id === 'B').LYH_previous_version, undefined)
  LYH_assert.equal(LYH_p.state.completed, 1)

  const LYH_failed = LYH_p.LYH_planFailed({ type: 'plan_failed', theme_id: 'A', error: '预算冲突' }, LYH_redoRound)
  LYH_assert.equal(LYH_failed.action, 'keep-previous')
  const LYH_planA = LYH_p.state.plans.find(LYH_foundPlan => LYH_foundPlan.plan_id === 'A')
  LYH_assert.equal(LYH_planA.LYH_previous_version, true)
  LYH_assert.equal(LYH_planA.LYH_error_message, '预算冲突')

  LYH_p.LYH_tripCard(LYH_card('C'), LYH_redoRound)
  LYH_p.LYH_finish(LYH_redoRound, 'done')
  LYH_assert.equal(LYH_p.state.completed, 2)
  LYH_assert.equal(LYH_p.state.draft.length, 3)
  LYH_assert.equal(LYH_p.state.activePlanId, 'A')
})

LYH_test('S8 迟到事件：旧轮次的卡片 / 增量 / 失败事件一律丢弃', () => {
  const LYH_p = LYH_page()
  const LYH_oldRound = LYH_p.LYH_begin()
  LYH_p.LYH_tripCard(LYH_card('A'), LYH_oldRound)
  LYH_p.LYH_cancel()
  const LYH_newRound = LYH_p.LYH_begin()
  LYH_p.LYH_tripCard(LYH_card('B'), LYH_newRound)

  LYH_assert.equal(LYH_p.LYH_tripCard(LYH_card('A'), LYH_oldRound).reason, 'stale-round')
  LYH_assert.equal(LYH_p.LYH_enrichment({ type: 'route_weather', plan_id: 'B', weather: [] }, LYH_oldRound).reason, 'stale-round')
  LYH_assert.equal(LYH_p.LYH_planFailed({ type: 'plan_failed', theme_id: 'C', error: 'x' }, LYH_oldRound).reason, 'stale-round')
  LYH_assert.equal(LYH_p.state.plans.length, 1)
  LYH_assert.equal(LYH_p.state.plans[0].plan_id, 'B')
  LYH_assert.equal(LYH_p.state.completed, 1)
})

LYH_test('S9 增量先于卡片：先缓存不生成卡片，卡片到达后带上周边信息', () => {
  const LYH_p = LYH_page()
  const LYH_round = LYH_p.LYH_begin()
  const LYH_cached = LYH_p.LYH_enrichment({ type: 'route_weather', plan_id: 'B', weather: [{ city: '潮州' }] }, LYH_round)
  LYH_assert.equal(LYH_cached.action, 'cache')
  LYH_assert.equal(LYH_p.state.plans.length, 0)
  LYH_p.LYH_tripCard(LYH_card('B'), LYH_round)
  LYH_assert.equal(LYH_p.state.plans[0].enrichment.weather.length, 1)
  LYH_assert.deepEqual(LYH_p.state.draws, ['B'])
  LYH_p.LYH_finish(LYH_round, 'done')
  LYH_assert.equal(LYH_p.state.completed, 1)
})

LYH_test('S10 结束后迟到：整组结束后到达的卡片被丢弃，界面与草稿不变', () => {
  const LYH_p = LYH_page()
  const LYH_round = LYH_p.LYH_begin()
  LYH_p.LYH_tripCard(LYH_card('B'), LYH_round)
  LYH_p.LYH_finish(LYH_round, 'done')
  const LYH_late = LYH_p.LYH_tripCard(LYH_card('B', { summary: '迟到的新卡' }), LYH_round)
  LYH_assert.equal(LYH_late.action, 'drop')
  LYH_assert.equal(LYH_late.reason, 'after-end')
  LYH_assert.equal(LYH_p.state.completed, 1)
  LYH_assert.equal(LYH_p.state.draws.length, 1)
  LYH_assert.equal(LYH_p.state.draft.length, 1)
})

LYH_test('写入主行程的入口只接受带 LYH_complete 且含 days 的卡片；非法 plan_id 丢弃', () => {
  const LYH_p = LYH_page()
  const LYH_round = LYH_p.LYH_begin()
  LYH_assert.equal(LYH_p.LYH_tripCard(LYH_card('D'), LYH_round).reason, 'invalid-plan-id')
  LYH_assert.equal(LYH_p.LYH_tripCard({ plan_id: 'A', theme: 'x', days: [{ day: 1 }] }, LYH_round).reason, 'incomplete-card')
  LYH_assert.equal(LYH_p.LYH_tripCard({ plan_id: 'A', LYH_complete: true, days: [] }, LYH_round).reason, 'incomplete-card')
  LYH_assert.equal(LYH_p.state.plans.length, 0)
  LYH_assert.equal(LYH_p.state.completed, 0)
  LYH_assert.equal(LYH_isCompleteCard({ LYH_complete: true, days: [{ day: 1 }] }), true)
  LYH_assert.equal(LYH_isCompleteCard({ days: [{ day: 1 }] }), false)
})

LYH_test('流内 error 不结束整组；增量只进 enrichment 且不触发绘制；已完整槽位的失败被忽略', () => {
  const LYH_p = LYH_page()
  const LYH_round = LYH_p.LYH_begin()
  LYH_assert.equal(LYH_p.tracker.setStreamError(LYH_round, '模型不可用'), '模型不可用')
  LYH_assert.equal(LYH_p.state.groupActive, true)
  LYH_assert.equal(LYH_p.state.lock, true)

  LYH_p.LYH_tripCard(LYH_card('A'), LYH_round)
  const LYH_applied = LYH_p.LYH_enrichment({ type: 'route_hotels', plan_id: 'A', hotels: [{ name: '酒店' }] }, LYH_round)
  LYH_assert.equal(LYH_applied.action, 'apply')
  const LYH_planA = LYH_p.state.plans.find(LYH_foundPlan => LYH_foundPlan.plan_id === 'A')
  LYH_assert.equal(LYH_planA.enrichment.hotels.length, 1)
  LYH_assert.equal(LYH_planA.hotels.length, 0)
  LYH_assert.equal(LYH_planA.days.length, 1)
  LYH_assert.deepEqual(LYH_p.state.draws, ['A'])

  LYH_assert.equal(LYH_p.LYH_planFailed({ type: 'plan_failed', theme_id: 'A', error: 'x' }, LYH_round).action, 'ignore')
  LYH_assert.equal(LYH_p.state.plans.length, 1)
  LYH_assert.equal(LYH_p.state.completed, 1)
  LYH_assert.deepEqual(LYH_p.LYH_slots(), ['complete', 'pending', 'pending'])
  LYH_p.LYH_finish(LYH_round, 'done')
  LYH_assert.deepEqual(LYH_p.LYH_slots(), ['complete', 'missing', 'missing'])
})

LYH_test('槽位标签与可选中规则（G1 1.2 表）', () => {
  LYH_assert.equal(LYH_slotLabel('A', LYH_card('A'), 'complete'), '方案A: 主题A')
  LYH_assert.equal(LYH_slotLabel('B', { ...LYH_card('B'), LYH_previous_version: true }, 'previous'), '方案B: 主题B')
  LYH_assert.equal(LYH_slotLabel('A', null, 'pending'), '方案A: 生成中…')
  LYH_assert.equal(LYH_slotLabel('C', { plan_id: 'C', error: true }, 'failed'), '方案C: 生成失败')
  LYH_assert.equal(LYH_slotLabel('B', null, 'missing'), '方案B: 未生成')
  LYH_assert.equal(LYH_slotSelectable('pending'), false)
  LYH_assert.equal(LYH_slotSelectable('failed'), true)
  LYH_assert.equal(LYH_slotSelectable('missing'), true)
  LYH_assert.deepEqual(LYH_SLOT_IDS, ['A', 'B', 'C'])
})

LYH_test('独立解锁：每套定稿后即可操作，整组未结束也不受其余槽位拖累；失败/未生成/上一版进行中禁用', () => {
  const LYH_p = LYH_page()
  const LYH_round = LYH_p.LYH_begin()
  LYH_assert.equal(LYH_p.LYH_operable('A'), false, '本轮尚未生成')
  LYH_assert.equal(LYH_p.LYH_operable('B'), false)
  LYH_assert.equal(LYH_p.LYH_operable('C'), false)

  LYH_p.LYH_tripCard(LYH_card('B'), LYH_round)
  LYH_assert.equal(LYH_p.state.groupActive, true)
  LYH_assert.equal(LYH_p.LYH_operable('B'), true, 'B 定稿后立即独立可用，不等待整组 done')
  LYH_assert.equal(LYH_p.LYH_operable('A'), false, 'pending 槽位禁用')
  LYH_assert.equal(LYH_p.LYH_operable('C'), false, 'pending 槽位禁用')

  LYH_p.LYH_planFailed({ type: 'plan_failed', theme_id: 'A', error: '模型超时' }, LYH_round)
  LYH_assert.equal(LYH_p.LYH_operable('A'), false, 'failed 槽位禁用')
  LYH_assert.equal(LYH_p.LYH_operable('B'), true, 'B 仍可操作')

  LYH_p.LYH_tripCard(LYH_card('C'), LYH_round)
  LYH_assert.equal(LYH_p.LYH_operable('C'), true)
  LYH_assert.equal(LYH_p.state.completed, 2)
  LYH_p.LYH_finish(LYH_round, 'done')
  LYH_assert.equal(LYH_p.LYH_operable('A'), false, 'failed 槽位整组结束后仍禁用')
  LYH_assert.equal(LYH_p.LYH_operable('B'), true)
  LYH_assert.equal(LYH_p.LYH_operable('C'), true)

  // 整组重做：旧卡标 previous，整组进行中禁用；整组结束后按既有规则可用
  const LYH_redo = LYH_p.LYH_begin(true)
  LYH_assert.equal(LYH_p.LYH_operable('B'), false, '整组进行中的上一版卡禁用，避免与新结果并发冲突')
  LYH_assert.equal(LYH_p.LYH_operable('C'), false)
  LYH_p.LYH_tripCard(LYH_card('B', { summary: 'B 新结果' }), LYH_redo)
  LYH_assert.equal(LYH_p.LYH_operable('B'), true, '本文案定稿的新卡可用')
  LYH_assert.equal(LYH_p.LYH_operable('C'), false, 'C 仍是上一版，继续禁用')
  LYH_p.LYH_finish(LYH_redo, 'done')
  LYH_assert.equal(LYH_p.LYH_operable('C'), true, '整组结束后未更新的上一版卡按现有规则可用')
})

LYH_test('已定稿方案的迟到增量隔离：只进 enrichment，不改主行程、不重复计数/解锁/重绘', () => {
  const LYH_p = LYH_page()
  const LYH_round = LYH_p.LYH_begin()
  LYH_p.LYH_tripCard(LYH_card('B', { route_geo: LYH_routeGeo(1) }), LYH_round)
  const LYH_before = LYH_p.state.plans.find(LYH_plan => LYH_plan.plan_id === 'B')
  const LYH_snapshot = {
    days: structuredClone(LYH_before.days),
    hotels: structuredClone(LYH_before.hotels),
    summary: LYH_before.summary,
    title: LYH_before.title,
    completed: LYH_p.state.completed,
    draws: [...LYH_p.state.draws],
    lock: LYH_p.state.lock,
    announcements: [...LYH_p.state.announcements],
  }

  const LYH_result = LYH_p.LYH_enrichment({
    type: 'route_weather',
    plan_id: 'B',
    weather: [{ city: '潮州' }],
    days: [{ day: 1, title: '篡改' }],
    hotels: [{ name: '篡改酒店' }],
    summary: '篡改简介',
  }, LYH_round)
  LYH_assert.equal(LYH_result.action, 'apply')
  const LYH_after = LYH_p.state.plans.find(LYH_plan => LYH_plan.plan_id === 'B')
  LYH_assert.deepEqual(LYH_after.days, LYH_snapshot.days, 'days 不得被迟到增量改写')
  LYH_assert.deepEqual(LYH_after.hotels, LYH_snapshot.hotels, 'hotels 不得被迟到增量改写')
  LYH_assert.equal(LYH_after.summary, LYH_snapshot.summary, 'summary 不得被迟到增量改写')
  LYH_assert.equal(LYH_after.title, LYH_snapshot.title)
  LYH_assert.equal(LYH_after.enrichment.weather.length, 1)
  LYH_assert.equal(LYH_p.state.completed, LYH_snapshot.completed, '不重复计数')
  LYH_assert.deepEqual(LYH_p.state.draws, LYH_snapshot.draws, '不触发重新定稿/重绘')
  LYH_assert.equal(LYH_p.state.lock, LYH_snapshot.lock, '不改变解锁状态')
  LYH_assert.deepEqual(LYH_p.state.announcements, LYH_snapshot.announcements, '不重复播报定稿')
  LYH_assert.equal(LYH_p.LYH_operable('B'), true)

  // 再补一张已定稿卡后结束整组；结束后迟到增量按现有规则丢弃
  LYH_p.LYH_tripCard(LYH_card('C'), LYH_round)
  LYH_p.LYH_tripCard(LYH_card('A'), LYH_round)
  LYH_p.LYH_finish(LYH_round, 'done')
  const LYH_end_plans = structuredClone(LYH_p.state.plans)
  const LYH_late = LYH_p.LYH_enrichment({
    type: 'route_foods',
    plan_id: 'B',
    foods: [{ name: '迟到小吃' }],
  }, LYH_round)
  LYH_assert.equal(LYH_late.action, 'drop')
  LYH_assert.equal(LYH_late.reason, 'after-end')
  LYH_assert.deepEqual(LYH_p.state.plans, LYH_end_plans)
  LYH_assert.equal(LYH_p.state.completed, 3)
  LYH_assert.equal(LYH_p.state.lock, false)
})

LYH_test('槽位操作可用性 helper 与定稿状态一致', () => {
  LYH_assert.equal(LYH_slotActionsEnabled(LYH_card('A'), true), true)
  LYH_assert.equal(LYH_slotActionsEnabled(LYH_card('A'), false), true)
  LYH_assert.equal(LYH_slotActionsEnabled(null, true), false)
  LYH_assert.equal(LYH_slotActionsEnabled(null, false), false)
  LYH_assert.equal(LYH_slotActionsEnabled({ plan_id: 'C', error: true }, true), false)
  LYH_assert.equal(LYH_slotActionsEnabled({ ...LYH_card('B'), LYH_previous_version: true }, true), false)
  LYH_assert.equal(LYH_slotActionsEnabled({ ...LYH_card('B'), LYH_previous_version: true }, false), true)
  LYH_assert.equal(LYH_slotActionsEnabled({ ...LYH_card('B'), LYH_complete: true, days: [] }, true), false)
})

LYH_test('页面接线：整组生成不占卡片操作锁，定稿卡独立解锁且不误释放单套/微调锁', () => {
  LYH_assert.match(
    LYH_TRIP_CARD_SRC,
    /LYH_slotActionsDisabled\s*=\s*computed\(\(\)\s*=>\s*!LYH_slotActionsEnabled\(/,
    'TripCard 必须按槽位定稿状态计算操作栏可用性',
  )
  LYH_assert.doesNotMatch(
    LYH_TRIP_CREATE_SRC,
    /acquireLock\('generate'\)/,
    '整组生成不得占用单套操作锁，否则定稿卡无法独立操作',
  )
  const LYH_finishSource = LYH_TRIP_CREATE_SRC.match(/function LYH_finishRound[\s\S]*?\n}/)
  LYH_assert.ok(LYH_finishSource, '应存在 LYH_finishRound')
  LYH_assert.doesNotMatch(
    LYH_finishSource[0],
    /releaseLock\(/,
    '整组结束不得误释放正在进行的换一换/微调锁',
  )
  LYH_assert.match(
    LYH_TRIP_CREATE_SRC,
    /const LYH_groupControlsLocked = computed\(\(\) =>\s*\n?\s*LYH_groupActive\.value \|\| generating\.value \|\| isOperationLocked\.value/,
    '整组级控件锁须覆盖整组生成与单套操作',
  )
  LYH_assert.match(
    LYH_TRIP_CREATE_SRC,
    /if \(LYH_result\.completedCount > 0\) savingEnabled\.value = true/,
    '首套定稿后保存即可用，不等待整组 done',
  )
  LYH_assert.match(
    LYH_TRIP_CREATE_SRC,
    /LYH_planMainKey\(LYH_currentPlan\) !== LYH_planMainKey\(previousPlan\.value\)/,
    '微调确认须忽略迟到 enrichment，但主行程变化仍阻止确认',
  )
})

LYH_test('本轮已确认的单套替换隔离旧卡、旧周边和失败事件，其余槽位仍可完成', () => {
  const LYH_tracker = LYH_createRoundTracker()
  const LYH_round = LYH_tracker.begin()
  const LYH_original = LYH_card('B')
  const LYH_groupResult = LYH_tracker.applyTripCard([], LYH_original, LYH_round)
  LYH_assert.equal(LYH_groupResult.completedCount, 1)

  LYH_tracker.LYH_acceptLocalPlan('B', LYH_round)
  const LYH_new = LYH_card('B', { days: [{ day: 1, activities: [{ name: '新行程' }] }] })
  const LYH_current = [LYH_new]
  const LYH_enrichment = LYH_tracker.applyEnrichment(LYH_current, {
    type: 'route_foods', plan_id: 'B', foods: [{ name: '旧位置周边' }],
  }, LYH_round)
  const LYH_replay = LYH_tracker.applyTripCard(LYH_current, LYH_original, LYH_round)
  const LYH_failure = LYH_tracker.applyPlanFailed(LYH_current, { theme_id: 'B', error: '旧请求失败' }, LYH_round)
  for (const LYH_event of [LYH_enrichment, LYH_replay, LYH_failure]) {
    LYH_assert.equal(LYH_event.reason, 'locally-replaced')
    LYH_assert.equal(LYH_event.plans, LYH_current)
  }

  const LYH_c = LYH_tracker.applyTripCard(LYH_current, LYH_card('C'), LYH_round)
  const LYH_a = LYH_tracker.applyTripCard(LYH_c.plans, LYH_card('A'), LYH_round)
  LYH_assert.equal(LYH_tracker.finish(LYH_round, 'done').completedCount, 3)
  LYH_assert.equal(LYH_draftPlans(LYH_a.plans)[1], LYH_new)

  const LYH_nextRound = LYH_tracker.begin()
  LYH_tracker.LYH_acceptLocalPlan('B', LYH_round)
  const LYH_next = LYH_tracker.applyTripCard([], LYH_original, LYH_nextRound)
  LYH_assert.equal(LYH_next.action, 'new')
  LYH_assert.equal(LYH_next.completedCount, 1)
})
