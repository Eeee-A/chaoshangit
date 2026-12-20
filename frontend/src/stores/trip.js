import { defineStore } from 'pinia'
import { ref, shallowRef, watch } from 'vue'

const STORAGE_KEY = 'trip_plan_state'

function _readStorage() {
  try {
    const raw = localStorage.getItem(STORAGE_KEY)
    return raw ? JSON.parse(raw) : null
  } catch {
    return null
  }
}

function _writeStorage(state) {
  try {
    const toSave = {
      form: { ...state.form },
      streamPlans: state.streamPlans,
      streamNarration: state.streamNarration,
      activeResultPlanId: state.activeResultPlanId,
      draftId: state.draftId,
      leaveWarningShown: state.leaveWarningShown,
      searchedLocations: state.searchedLocations || [],
    }
    localStorage.setItem(STORAGE_KEY, JSON.stringify(toSave))
  } catch {
    // 静默失败（存储满等情况）
  }
}

export const useTripStore = defineStore('trip', () => {
  // ── 从 localStorage 恢复 ──
  const saved = _readStorage()

  // 表单（带默认值）
  const form = ref({
    origin: saved?.form?.origin || '',
    days: saved?.form?.days || 3,
    budgetAmount: saved?.form?.budgetAmount || 2000,
    crowd_type: saved?.form?.crowd_type || '2',
    preferences: saved?.form?.preferences || [],
    title: saved?.form?.title || '',
    LYH_brief: saved?.form?.LYH_brief ?? saved?.streamPlans?.find(
      LYH_plan => LYH_plan.LYH_requirements?.LYH_brief,
    )?.LYH_requirements.LYH_brief ?? '',
  })

  // 生成结果 — 使用 shallowRef 避免 deep-watch 频繁序列化大对象
  const streamPlans = shallowRef(saved?.streamPlans || [])
  const streamNarration = shallowRef(saved?.streamNarration || '')
  const activeResultPlanId = shallowRef(saved?.activeResultPlanId || null)
  const draftId = shallowRef(saved?.draftId || null)

  // 是否有已保存的方案（用于自动恢复）
  const hasSavedPlans = ref(saved?.streamPlans?.length > 0)

  // 用户是否已离开过页面一次（离开警告只提示一次）
  const leaveWarningShown = ref(saved?.leaveWarningShown || false)

  // 用户搜索的地点列表
  const searchedLocations = ref(saved?.searchedLocations || [])

  // ── 持久化 watches ──
  // form 是小型对象，deep watch 开销可忽略
  let saveTimer = null
  const debouncedSave = () => {
    if (saveTimer) clearTimeout(saveTimer)
    saveTimer = setTimeout(saveToStorage, 300)
  }

  // form 深度监听（数据量小，可接受）
  watch(form, () => debouncedSave(), { deep: true })

  // streamPlans 等大数据使用 shallowRef → 仅整体替换时触发，避免遍历大数组
  watch(streamPlans, () => debouncedSave())
  watch(streamNarration, () => debouncedSave())
  watch(activeResultPlanId, () => debouncedSave())
  watch(searchedLocations, () => debouncedSave(), { deep: true })
  watch(draftId, () => debouncedSave())

  function saveToStorage() {
    _writeStorage({
      form: form.value,
      streamPlans: streamPlans.value,
      streamNarration: streamNarration.value,
      activeResultPlanId: activeResultPlanId.value,
      draftId: draftId.value,
      leaveWarningShown: leaveWarningShown.value,
      searchedLocations: searchedLocations.value,
    })
  }

  /** 替换 streamPlans 并触发保存和响应式更新。 */
  function setStreamPlans(plans) {
    streamPlans.value = plans
    hasSavedPlans.value = plans.length > 0
    saveToStorage()
  }

  /** 追加方案并保存。 */
  function appendStreamPlan(plan) {
    streamPlans.value = [...streamPlans.value, plan]
    hasSavedPlans.value = true
    saveToStorage()
  }

  /** 更新单个方案并保存。 */
  function updateStreamPlan(planId, updates) {
    const idx = streamPlans.value.findIndex(p => p.plan_id === planId)
    if (idx !== -1) {
      const updated = [...streamPlans.value]
      updated[idx] = { ...updated[idx], ...updates }
      streamPlans.value = updated
      saveToStorage()
    }
  }

  // ── 搜索地点管理 ──

  /** 添加搜索地点（按 id 去重）。 */
  function addLocation(loc) {
    const exists = searchedLocations.value.find((l) => l.id === loc.id)
    if (exists) return false
    searchedLocations.value = [...searchedLocations.value, { ...loc, activated: false }]
    saveToStorage()
    return true
  }

  /** 切换激活状态（区域内直接切换，跨区域由调用方处理弹窗后调用 activateLocation）。 */
  function toggleLocation(index) {
    const updated = [...searchedLocations.value]
    if (index >= 0 && index < updated.length) {
      updated[index] = { ...updated[index], activated: !updated[index].activated }
      searchedLocations.value = updated
      saveToStorage()
    }
  }

  /** 激活地点并记录原因（跨区域确认后调用）。 */
  function activateLocation(index, reason) {
    const updated = [...searchedLocations.value]
    if (index >= 0 && index < updated.length) {
      updated[index] = { ...updated[index], activated: true, reason: reason || null }
      searchedLocations.value = updated
      saveToStorage()
    }
  }

  /** 删除指定位置的地点。 */
  function removeLocation(index) {
    const updated = [...searchedLocations.value]
    updated.splice(index, 1)
    searchedLocations.value = updated
    saveToStorage()
  }

  /** 清除所有搜索地点。 */
  function clearLocations() {
    searchedLocations.value = []
    saveToStorage()
  }

  // ── 清除 ──
  function clearAll() {
    form.value = { origin: '', days: 3, budgetAmount: 2000, crowd_type: '2', preferences: [], title: '', LYH_brief: '' }
    streamPlans.value = []
    streamNarration.value = ''
    activeResultPlanId.value = null
    draftId.value = null
    hasSavedPlans.value = false
    leaveWarningShown.value = false
    searchedLocations.value = []
    try { localStorage.removeItem(STORAGE_KEY) } catch { /* ignore */ }
  }

  return {
    form,
    streamPlans,
    streamNarration,
    activeResultPlanId,
    draftId,
    hasSavedPlans,
    leaveWarningShown,
    searchedLocations,
    addLocation,
    toggleLocation,
    activateLocation,
    removeLocation,
    clearLocations,
    clearAll,
    saveToStorage,
    setStreamPlans,
    appendStreamPlan,
    updateStreamPlan,
  }
})
