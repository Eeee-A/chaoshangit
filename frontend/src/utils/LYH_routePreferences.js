import { useUserStore } from '@/stores/user'

function LYH_preferenceKey() {
  return `LYH_route_signals:${useUserStore().user?.id ?? 'guest'}`
}

function LYH_readSignals(LYH_key) {
  try {
    const LYH_items = JSON.parse(localStorage.getItem(LYH_key) || '[]')
    return Array.isArray(LYH_items) ? LYH_items : []
  } catch {
    return []
  }
}

export function LYH_recordSignal(LYH_point, LYH_tags, LYH_kind, LYH_seconds = 0) {
  const LYH_score = { click: 1, dwell: Math.min(3, Math.floor(LYH_seconds / 10)), skip: -1 }[LYH_kind]
  if (!LYH_score || !LYH_point) return
  const LYH_key = LYH_preferenceKey()
  const LYH_now = Date.now()
  const LYH_previous = LYH_readSignals(LYH_key)
  if (LYH_previous.some(LYH_event => LYH_event.point === LYH_point && LYH_event.kind === LYH_kind
    && LYH_now - LYH_event.time < 60000)) return
  const LYH_validTags = [...new Set(LYH_tags.filter(LYH_tag => typeof LYH_tag === 'string' && LYH_tag.trim())
    .map(LYH_tag => LYH_tag.trim().slice(0, 24)))].slice(0, 8)
  if (!LYH_validTags.length) return
  try {
    localStorage.setItem(LYH_key, JSON.stringify([...LYH_previous.slice(-199),
      { point: LYH_point, tags: LYH_validTags, kind: LYH_kind, score: LYH_score, time: LYH_now }]))
  } catch { /* storage may be unavailable */ }
}

export function LYH_makePreferenceSnapshot() {
  const LYH_now = Date.now()
  const LYH_weights = new Map()
  const LYH_items = LYH_readSignals(LYH_preferenceKey()).filter(
    LYH_event => LYH_event.time <= LYH_now && LYH_now - LYH_event.time < 90 * 86400000,
  )
  for (const LYH_event of LYH_items) {
    const LYH_value = LYH_event.score * 2 ** (-(LYH_now - LYH_event.time) / (14 * 86400000))
    for (const LYH_tag of LYH_event.tags) LYH_weights.set(LYH_tag, (LYH_weights.get(LYH_tag) || 0) + LYH_value)
  }
  const LYH_top = [...LYH_weights].filter(([, LYH_score]) => LYH_score > 0)
    .sort((LYH_a, LYH_b) => LYH_b[1] - LYH_a[1] || LYH_a[0].localeCompare(LYH_b[0])).slice(0, 8)
  const LYH_total = LYH_top.reduce((LYH_sum, [, LYH_score]) => LYH_sum + LYH_score, 0)
  return {
    LYH_tag_preferences: Object.fromEntries(LYH_top.map(([LYH_tag, LYH_score]) => [LYH_tag, LYH_score / LYH_total])),
    LYH_signal_count: LYH_items.length,
  }
}

export function LYH_beginPlaceVisit(LYH_point, LYH_tags) {
  const LYH_account = LYH_preferenceKey()
  let LYH_lastVisible = document.hidden ? null : performance.now()
  let LYH_visibleTime = 0
  function LYH_onVisibility() {
    if (LYH_lastVisible !== null) LYH_visibleTime += performance.now() - LYH_lastVisible
    LYH_lastVisible = document.hidden ? null : performance.now()
  }
  LYH_recordSignal(LYH_point, LYH_tags, 'click')
  document.addEventListener('visibilitychange', LYH_onVisibility)
  return () => {
    LYH_onVisibility()
    document.removeEventListener('visibilitychange', LYH_onVisibility)
    if (LYH_account === LYH_preferenceKey()) LYH_recordSignal(LYH_point, LYH_tags, 'dwell', LYH_visibleTime / 1000)
  }
}
