/**
 * LYH_planRound.js — RP-003 三套路线并发渐进渲染：固定槽位 + 轮次状态机。
 *
 * 纯逻辑模块（不依赖 Vue），供 TripCreate / TripCard 共用，也便于按 SSE 事件序列回放核对。
 *
 * 约定：
 * - 槽位固定为 A、B、C，顺序恒定；卡片按 plan_id 落入对应槽位。
 * - 轮次号是前端本地递增序号（LYH_round_seq）；回调与地图绘制都带轮次号，不匹配一律丢弃。
 * - 只有带 LYH_complete === true 且含 days 的 trip_card 可以写入主行程。
 * - 四个 route_* 事件只写对应 plan_id 的 enrichment，不碰主行程，也不触发地图绘制。
 * - 整组结束只认 done 或重连耗尽；流内 error 不结束整组；整组结束后到达的事件丢弃。
 */

export const LYH_SLOT_IDS = ['A', 'B', 'C']

/** 只有带 LYH_complete 且含 days 的卡片才算完整卡（可写入主行程）。 */
export function LYH_isCompleteCard(LYH_plan) {
  return !!LYH_plan && LYH_plan.LYH_complete === true && Array.isArray(LYH_plan.days) && LYH_plan.days.length > 0
}

/**
 * 槽位状态：只由「当前卡片数据 + 整组是否进行中」推导。
 * complete | previous | failed | pending | missing
 */
export function LYH_slotStateOf(LYH_plan, LYH_groupActive) {
  if (!LYH_plan) return LYH_groupActive ? 'pending' : 'missing'
  if (LYH_plan.error) return 'failed'
  if (LYH_plan.LYH_previous_version) return 'previous'
  if (LYH_isCompleteCard(LYH_plan)) return 'complete'
  return LYH_groupActive ? 'pending' : 'missing'
}

/** Tab 标签文案。空槽位（pending / missing）没有卡片对象，槽位 ID 必须显式传入。 */
export function LYH_slotLabel(LYH_planId, LYH_plan, LYH_state) {
  const LYH_id = LYH_planId || LYH_plan?.plan_id || ''
  if (LYH_state === 'pending') return `方案${LYH_id}: 生成中…`
  if (LYH_state === 'failed') return `方案${LYH_id}: 生成失败`
  if (LYH_state === 'missing') return `方案${LYH_id}: 未生成`
  return `方案${LYH_id}: ${LYH_plan?.theme || LYH_plan?.title?.slice(0, 8) || ''}`
}

/** 槽位是否可选中（pending 的 Tab 禁用）。 */
export function LYH_slotSelectable(LYH_state) {
  return LYH_state !== 'pending'
}

/**
 * 槽位操作栏是否可用：已定稿（complete）的卡片在整组进行中也独立可用；
 * 上一版（previous）仅在整组结束后可用；pending / failed / missing 始终禁用。
 */
export function LYH_slotActionsEnabled(LYH_plan, LYH_groupActive) {
  const LYH_state = LYH_slotStateOf(LYH_plan, LYH_groupActive)
  if (LYH_state === 'complete') return true
  if (LYH_state === 'previous') return !LYH_groupActive
  return false
}

/** 整卡内容键：用于判断「内容完全相同」的重复卡。 */
export function LYH_planContentKey(LYH_plan) {
  return JSON.stringify(LYH_plan ?? null)
}

/**
 * 日程键：days + hotels，忽略 activities[].micro_stops（周边信息，属于增量范畴）。
 * 日程键相同即视为「日程未变」，只合并周边信息与 route_geo。
 */
export function LYH_planScheduleKey(LYH_plan) {
  const LYH_days = (LYH_plan?.days || []).map(LYH_day => ({
    ...LYH_day,
    activities: (LYH_day?.activities || []).map(LYH_act => {
      if (!LYH_act || typeof LYH_act !== 'object' || !('micro_stops' in LYH_act)) return LYH_act
      const { micro_stops: LYH_ignoredMicroStops, ...LYH_rest } = LYH_act
      void LYH_ignoredMicroStops
      return LYH_rest
    }),
  }))
  return JSON.stringify({ days: LYH_days, hotels: LYH_plan?.hotels ?? null })
}

/** 解析 route_* 事件 → { key, payload }；非 route_* 或未知类型返回 null。 */
export function LYH_enrichmentEntry(LYH_data) {
  const LYH_type = typeof LYH_data?.type === 'string' ? LYH_data.type : ''
  if (!LYH_type.startsWith('route_')) return null
  const LYH_key = LYH_type.slice('route_'.length)
  if (!['weather', 'foods', 'heritages', 'hotels'].includes(LYH_key)) return null
  const LYH_payload = LYH_data[LYH_key] ?? LYH_data[LYH_key + 's'] ?? LYH_data
  return { key: LYH_key, payload: LYH_payload }
}

/** 按 A/B/C 固定顺序整理卡片，同一 plan_id 至多一条（后到覆盖），丢弃非法 plan_id。 */
export function LYH_orderedPlans(LYH_plans) {
  const LYH_byId = new Map()
  for (const LYH_plan of LYH_plans || []) {
    const LYH_id = LYH_plan?.plan_id
    if (!LYH_SLOT_IDS.includes(LYH_id)) continue
    LYH_byId.set(LYH_id, LYH_plan)
  }
  return LYH_SLOT_IDS.map(LYH_id => LYH_byId.get(LYH_id)).filter(Boolean)
}

/** 草稿内容：按 A/B/C 顺序，每个 plan_id 至多一条，不含错误占位。 */
export function LYH_draftPlans(LYH_plans) {
  return LYH_orderedPlans(LYH_plans).filter(LYH_plan => !LYH_plan.error)
}

/**
 * 轮次跟踪器：持有轮次号、整组状态、本轮完成集合与「增量先于卡片」缓存。
 * 所有 apply* 方法都不修改传入数组，返回新的数组与处理结论。
 */
export function LYH_createRoundTracker() {
  let LYH_seq = 0
  let LYH_active = false
  let LYH_ended = true
  let LYH_endReason = ''
  let LYH_completed = new Set()
  const LYH_locallyReplaced = new Set()
  let LYH_enrichmentCache = {}
  let LYH_firstCardTaken = false
  let LYH_reconnect = null
  let LYH_streamError = null

  function LYH_isCurrent(LYH_round) {
    return LYH_round === LYH_seq
  }

  function LYH_drop(LYH_reason, LYH_plans, LYH_extra) {
    return { action: 'drop', reason: LYH_reason, plans: LYH_plans, ...(LYH_extra || {}) }
  }

  return {
    get seq() { return LYH_seq },
    get active() { return LYH_active },
    get ended() { return LYH_ended },
    get endReason() { return LYH_endReason },
    get reconnect() { return LYH_reconnect },
    get streamError() { return LYH_streamError },
    get completedCount() { return LYH_completed.size },
    isCurrent: LYH_isCurrent,
    // 单套换一换或微调确认后，本轮整组响应不再更新对应槽位。
    LYH_acceptLocalPlan(LYH_planId, LYH_round) {
      if (!LYH_isCurrent(LYH_round) || LYH_ended || !LYH_completed.has(LYH_planId)) return
      LYH_locallyReplaced.add(LYH_planId)
      delete LYH_enrichmentCache[LYH_planId]
    },
    pendingEnrichment(LYH_planId) { return LYH_enrichmentCache[LYH_planId] || null },

    /** 开新一轮：轮次号加一，清空本轮计数与增量缓存。 */
    begin() {
      LYH_seq += 1
      LYH_active = true
      LYH_ended = false
      LYH_endReason = ''
      LYH_completed = new Set()
      LYH_locallyReplaced.clear()
      LYH_enrichmentCache = {}
      LYH_firstCardTaken = false
      LYH_reconnect = null
      LYH_streamError = null
      return LYH_seq
    },

    /** 取消：轮次号加一，整组结束且不保留任何本轮状态（不存草稿、不播报）。 */
    cancel() {
      LYH_seq += 1
      LYH_active = false
      LYH_ended = true
      LYH_endReason = 'cancelled'
      LYH_completed = new Set()
      LYH_locallyReplaced.clear()
      LYH_enrichmentCache = {}
      LYH_firstCardTaken = false
      LYH_reconnect = null
      LYH_streamError = null
      return LYH_seq
    },

    /** 整组结束（done 或重连耗尽）。旧轮次或已结束时返回 null。 */
    finish(LYH_round, LYH_reason) {
      if (!LYH_isCurrent(LYH_round) || LYH_ended) return null
      LYH_active = false
      LYH_ended = true
      LYH_endReason = LYH_reason || 'done'
      LYH_reconnect = null
      return { reason: LYH_endReason, completedCount: LYH_completed.size }
    },

    setReconnect(LYH_round, LYH_attempt, LYH_max) {
      if (!LYH_isCurrent(LYH_round) || LYH_ended) return null
      LYH_reconnect = { attempt: LYH_attempt, max: LYH_max }
      return LYH_reconnect
    },

    /** 重连成功后收到新事件：状态行回到正常进度文案。 */
    clearReconnect(LYH_round) {
      if (!LYH_isCurrent(LYH_round) || LYH_ended) return false
      LYH_reconnect = null
      return true
    },

    setStreamError(LYH_round, LYH_message) {
      if (!LYH_isCurrent(LYH_round) || LYH_ended) return null
      LYH_streamError = LYH_message || ''
      return LYH_streamError
    },

    /**
     * 处理完整 trip_card。
     * 返回 { action: new|replace|enrich|duplicate|drop, plans, planId, card,
     *        completedCount, announce, drawRoute, selectPlanId }
     */
    applyTripCard(LYH_currentPlans, LYH_plan, LYH_round, LYH_opts = {}) {
      const LYH_list = Array.isArray(LYH_currentPlans) ? LYH_currentPlans : []
      if (!LYH_isCurrent(LYH_round)) return LYH_drop('stale-round', LYH_currentPlans)
      if (LYH_ended) return LYH_drop('after-end', LYH_currentPlans)
      const LYH_planId = LYH_plan?.plan_id
      if (!LYH_SLOT_IDS.includes(LYH_planId)) {
        console.warn(`[LYH_round] 非法 plan_id 的完整卡已丢弃: ${String(LYH_planId)}`)
        return LYH_drop('invalid-plan-id', LYH_currentPlans, { planId: LYH_planId })
      }
      if (LYH_locallyReplaced.has(LYH_planId)) {
        return LYH_drop('locally-replaced', LYH_currentPlans, { planId: LYH_planId })
      }
      if (!LYH_isCompleteCard(LYH_plan)) return LYH_drop('incomplete-card', LYH_currentPlans, { planId: LYH_planId })

      const LYH_idx = LYH_list.findIndex(LYH_item => LYH_item?.plan_id === LYH_planId)
      const LYH_existing = LYH_idx >= 0 ? LYH_list[LYH_idx] : null
      const LYH_cached = LYH_enrichmentCache[LYH_planId]
      const LYH_incoming = LYH_cached
        ? { ...LYH_plan, enrichment: { ...LYH_cached, ...(LYH_plan.enrichment || {}) } }
        : LYH_plan

      let LYH_action = 'new'
      let LYH_stored = LYH_incoming
      let LYH_drawRoute = false
      let LYH_announce = ''
      let LYH_counted = false

      if (!LYH_existing) {
        LYH_action = 'new'
        LYH_drawRoute = true
        LYH_counted = true
      } else if (LYH_existing.error || LYH_existing.LYH_previous_version) {
        // 失败占位或上一版卡片 → 新卡原位替换
        LYH_action = 'replace'
        LYH_drawRoute = true
        LYH_counted = true
      } else if (LYH_planContentKey(LYH_existing) === LYH_planContentKey(LYH_incoming)) {
        return LYH_drop('same-content', LYH_currentPlans, {
          planId: LYH_planId, completedCount: LYH_completed.size, action: 'duplicate',
        })
      } else if (LYH_planScheduleKey(LYH_existing) === LYH_planScheduleKey(LYH_incoming)) {
        // 日程相同 → 只合并周边信息与 route_geo；仅 route_geo 变化时重绘该套路线
        LYH_action = 'enrich'
        const LYH_routeChanged = JSON.stringify(LYH_existing.route_geo ?? null) !== JSON.stringify(LYH_incoming.route_geo ?? null)
        LYH_stored = {
          ...LYH_existing,
          days: LYH_incoming.days ?? LYH_existing.days,
          hotels: LYH_incoming.hotels ?? LYH_existing.hotels,
          enrichment: LYH_incoming.enrichment ?? LYH_existing.enrichment,
          route_geo: LYH_incoming.route_geo ?? LYH_existing.route_geo,
        }
        LYH_drawRoute = LYH_routeChanged
      } else {
        // 日程不同 → 整卡原位替换，只重绘该套路线，不重新计数
        LYH_action = 'replace'
        LYH_drawRoute = true
        LYH_announce = `方案${LYH_planId} 已更新`
      }

      const LYH_firstTime = !LYH_completed.has(LYH_planId)
      if (LYH_counted && LYH_firstTime) {
        LYH_completed.add(LYH_planId)
        LYH_announce = `方案${LYH_planId} 已就绪，本轮已就绪 ${LYH_completed.size}/3`
      }

      // 首卡接管：本轮第一张 complete 卡到达时，若当前选中为空或指向占位槽位则选中它；此后不再自动改变
      let LYH_selectPlanId = null
      if (LYH_counted && !LYH_firstCardTaken) {
        LYH_firstCardTaken = true
        const LYH_activeId = LYH_opts.activePlanId || null
        const LYH_currentPlan = LYH_activeId
          ? LYH_list.find(LYH_candidate => LYH_candidate?.plan_id === LYH_activeId)
          : null
        const LYH_currentState = LYH_slotStateOf(LYH_currentPlan, true)
        if (!LYH_activeId || LYH_currentState === 'pending' || LYH_currentState === 'failed' || LYH_currentState === 'missing') {
          LYH_selectPlanId = LYH_planId
        }
      }

      const LYH_next = [...LYH_list]
      if (LYH_idx >= 0) LYH_next[LYH_idx] = LYH_stored
      else LYH_next.push(LYH_stored)
      delete LYH_enrichmentCache[LYH_planId]

      return {
        action: LYH_action,
        planId: LYH_planId,
        plans: LYH_next,
        card: LYH_stored,
        completedCount: LYH_completed.size,
        announce: LYH_announce,
        drawRoute: LYH_drawRoute,
        selectPlanId: LYH_selectPlanId,
      }
    },

    /** 处理 route_* 增量：只写对应 plan_id 的 enrichment；卡片未到先缓存。 */
    applyEnrichment(LYH_currentPlans, LYH_data, LYH_round) {
      if (!LYH_isCurrent(LYH_round)) return LYH_drop('stale-round', LYH_currentPlans)
      if (LYH_ended) return LYH_drop('after-end', LYH_currentPlans)
      const LYH_planId = LYH_data?.plan_id
      if (!LYH_SLOT_IDS.includes(LYH_planId)) {
        console.warn(`[LYH_round] 非法 plan_id 的增量事件已丢弃: ${String(LYH_planId)}`)
        return LYH_drop('invalid-plan-id', LYH_currentPlans, { planId: LYH_planId })
      }
      if (LYH_locallyReplaced.has(LYH_planId)) {
        return LYH_drop('locally-replaced', LYH_currentPlans, { planId: LYH_planId })
      }
      const LYH_entry = LYH_enrichmentEntry(LYH_data)
      if (!LYH_entry) return LYH_drop('unknown-enrichment', LYH_currentPlans, { planId: LYH_planId })

      const LYH_list = Array.isArray(LYH_currentPlans) ? LYH_currentPlans : []
      const LYH_idx = LYH_list.findIndex(LYH_item => LYH_item?.plan_id === LYH_planId)
      if (LYH_idx === -1) {
        LYH_enrichmentCache[LYH_planId] = {
          ...(LYH_enrichmentCache[LYH_planId] || {}),
          [LYH_entry.key]: LYH_entry.payload,
        }
        return { action: 'cache', planId: LYH_planId, key: LYH_entry.key, plans: LYH_currentPlans }
      }
      const LYH_next = [...LYH_list]
      const LYH_plan = LYH_next[LYH_idx]
      LYH_next[LYH_idx] = {
        ...LYH_plan,
        enrichment: { ...(LYH_plan.enrichment || {}), [LYH_entry.key]: LYH_entry.payload },
      }
      return { action: 'apply', planId: LYH_planId, key: LYH_entry.key, plans: LYH_next }
    },

    /** 处理 plan_failed：槽位为空记为 failed；旧版本保留旧卡并记录原因；已完整则忽略。 */
    applyPlanFailed(LYH_currentPlans, LYH_data, LYH_round) {
      if (!LYH_isCurrent(LYH_round)) return LYH_drop('stale-round', LYH_currentPlans)
      if (LYH_ended) return LYH_drop('after-end', LYH_currentPlans)
      const LYH_planId = LYH_data?.theme_id
      if (!LYH_SLOT_IDS.includes(LYH_planId)) {
        console.warn(`[LYH_round] 非法 theme_id 的失败事件已丢弃: ${String(LYH_planId)}`)
        return LYH_drop('invalid-plan-id', LYH_currentPlans, { planId: LYH_planId })
      }
      if (LYH_locallyReplaced.has(LYH_planId)) {
        return LYH_drop('locally-replaced', LYH_currentPlans, { planId: LYH_planId })
      }
      const LYH_reason = LYH_data?.error || '未知错误'
      const LYH_list = Array.isArray(LYH_currentPlans) ? LYH_currentPlans : []
      const LYH_idx = LYH_list.findIndex(LYH_item => LYH_item?.plan_id === LYH_planId)
      const LYH_existing = LYH_idx >= 0 ? LYH_list[LYH_idx] : null
      const LYH_announce = `方案${LYH_planId} 生成失败，可在“方案${LYH_planId}”标签查看原因`

      if (!LYH_existing) {
        const LYH_placeholder = {
          plan_id: LYH_planId,
          theme: LYH_data?.theme,
          error: true,
          LYH_error_message: LYH_reason,
        }
        return { action: 'failed', planId: LYH_planId, reason: LYH_reason, announce: LYH_announce, plans: [...LYH_list, LYH_placeholder] }
      }
      const LYH_next = [...LYH_list]
      if (LYH_existing.error) {
        LYH_next[LYH_idx] = { ...LYH_existing, theme: LYH_data?.theme ?? LYH_existing.theme, LYH_error_message: LYH_reason }
        return { action: 'update-reason', planId: LYH_planId, reason: LYH_reason, announce: '', plans: LYH_next }
      }
      if (LYH_existing.LYH_previous_version) {
        LYH_next[LYH_idx] = { ...LYH_existing, LYH_error_message: LYH_reason }
        return { action: 'keep-previous', planId: LYH_planId, reason: LYH_reason, announce: LYH_announce, plans: LYH_next }
      }
      return { action: 'ignore', reason: 'slot-complete', planId: LYH_planId, plans: LYH_currentPlans }
    },
  }
}
