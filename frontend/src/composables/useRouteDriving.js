import { LYH_legView } from '../utils/LYH_overnight.js'
import { LYH_shareRoad, LYH_getSlot, LYH_reliable, LYH_relay, LYH_trace } from '../utils/LYH_roadGate.js'
/**
 * useRouteDriving.js — 高德地图路线绘制 + 起终点标记 + 方案色区分 + 双线系统
 *
 * Phase 5 升级：
 *   - 核心游览线 → 实线（无折返路径）
 *   - 服务附着线 → 虚线（food/hotel/transport 折返路径）
 *   - 微节点 → 小圆点 Marker
 *   - AMap.Driving 真实道路路径（Haversine 降级）
 *
 * 使用方式：
 *   const { addPlanRoute, highlightPlan, resetHighlight, clearAll, planRoutes } = useRouteDriving(mapRef)
 *   await addPlanRoute('A', waypointsA, '深圳', { microStops: [...], serviceLines: [...] })
 */

import { ref, shallowRef, computed } from 'vue'
import { LYH_activityMarks, LYH_journeyMarkHtml } from '../utils/journeyMarks.js'
import { loadAMap } from '@/utils/loadAmap'

// ── 模块级单例（AMap 实例共享）──
let _AMapInstance = null
let _amapPromise = null
// 收集所有创建的 Driving 实例，用于统一清理
let _drivingInstances = []
const LYH_sharedRoads = {batch:null, progress:ref({total:0,done:0,failed:0,retried:0})}

// ── 轮次校验（RP-003）──
// 绘制入口与异步回调都要带轮次号；轮次号不匹配时既不绘制也不清除新图层。
// epoch 在 clearAll / removePlanRoute 时递增，使在途的异步绘制一并失效。
// 每方案 generation（「同轮内每方案绘制序号」）按地图实例维护：同一张地图上同方案的
// 后一次绘制让前一次立即过期；两张地图（发现地图 / 结果小地图）互不影响。
let LYH_currentRound = 0
let LYH_drawEpoch = 0

const LYH_ROAD_CONCURRENCY = 4
// 两张地图、连续两轮共用同一发车间隔。并发上限无法限制快速回调时的每秒请求数。
let LYH_gate = Promise.resolve()
let LYH_lastStart = -Infinity
let LYH_cooldown = 0
let LYH_spacing = 360
function LYH_waitRoadSlot() {
  LYH_gate = LYH_gate.then(async () => {
    // 等候中的请求也必须尊重刚到达的限流响应。
    while (true) {
      const LYH_wait = Math.max(LYH_lastStart + LYH_spacing, LYH_cooldown) - performance.now()
      if (LYH_wait <= 0) break
      await new Promise(LYH_ok => setTimeout(LYH_ok, LYH_wait))
    }
    LYH_lastStart = performance.now()
  })
  return LYH_gate
}

export function LYH_setRouteRound(LYH_seq) {
  LYH_currentRound = LYH_seq
}

function _trackDriving(instance) {
  _drivingInstances.push(instance)
}

function _cleanupAllDriving() {
  for (const d of _drivingInstances) {
    try { d.clear() } catch { /* ignore */ }
  }
  _drivingInstances = []
}

async function _ensureAMap() {
  if (_AMapInstance) return _AMapInstance
  if (!_amapPromise) {
    _amapPromise = loadAMap().then(amap => {
      _AMapInstance = amap
      return amap
    })
  }
  return _amapPromise
}

// ── 方案基线色 ──
export const PLAN_COLORS = {
  A: '#28C76F', // 活力绿 — 美食
  B: '#FF9F43', // 琥珀橙 — 文化
  C: '#0091FF', // 科技蓝 — 综合
}

export const LYH_ATLAS_PLAN_COLORS = { A: '#006975', B: '#ad2845', C: '#5041a1' }

// ── 双层样式预设（高德原生路线风格）──
const DEFAULT_STYLE = {
  outline: { strokeWeight: 8, strokeOpacity: 0.35, lineJoin: 'round', lineCap: 'round' },
  core:   { strokeWeight: 5, strokeOpacity: 0.9,  lineJoin: 'round', lineCap: 'round', showDir: true },
}
const HIGHLIGHTED_STYLE = {
  outline: { strokeWeight: 10, strokeOpacity: 0.45 },
  core:   { strokeWeight: 6,  strokeOpacity: 1.0 },
}
const DIMMED_STYLE = {
  outline: { strokeWeight: 4, strokeOpacity: 0.12 },
  core:   { strokeWeight: 2, strokeOpacity: 0.25 },
}

// ── 出发城市坐标映射表（免地理编码 API 调用）──
const CITY_COORDS = {
  '深圳': [114.0579, 22.5431],
  '广州': [113.2644, 23.1291],
  '厦门': [118.0894, 24.4798],
  '福州': [119.2965, 26.0745],
  '汕头': [116.6822, 23.3541],
  '潮州': [116.6390, 23.6640],
  '揭阳': [116.3700, 23.5480],
  '汕尾': [115.3750, 22.7860],
  '珠海': [113.5767, 22.2707],
  '东莞': [113.7519, 23.0208],
  '惠州': [114.4168, 23.1120],
  '佛山': [113.1219, 23.0219],
  '中山': [113.3926, 22.5160],
  '江门': [113.0816, 22.5791],
  '肇庆': [112.4650, 23.0471],
  '梅州': [116.1223, 24.2886],
  '泉州': [118.6758, 24.8741],
  '漳州': [117.6475, 24.5130],
  '香港': [114.1734, 22.3193],
  '澳门': [113.5491, 22.1987],
}

// ── 获取出发城市的坐标 ──
async function _geocodeCity(cityName) {
  if (!cityName) return null

  // 先查映射表
  const shortName = cityName.replace(/市|省|自治区/g, '').trim()
  for (const [key, coords] of Object.entries(CITY_COORDS)) {
    if (cityName.includes(key) || key.includes(shortName) || shortName.includes(key)) {
      return { lng: coords[0], lat: coords[1], name: key }
    }
  }

  // 映射表未命中 → 尝试 AMap.Geocoder
  const AMap = await _ensureAMap()
  return new Promise((resolve) => {
    try {
      const geocoder = new AMap.Geocoder({ city: '全国' })
      geocoder.getLocation(cityName, (status, result) => {
        if (status === 'complete' && result.info === 'OK') {
          const pos = result.geocodes?.[0]?.location
          if (pos) {
            resolve({ lng: pos.getLng(), lat: pos.getLat(), name: cityName })
            return
          }
        }
        resolve(null)
      })
    } catch {
      resolve(null)
    }
  })
}

// ── AMap.Marker 自定义内容工厂 ──
function _createMarkerContent(label, color) {
  return `<div style="
    display:flex;align-items:center;gap:4px;
    background:rgba(0,0,0,0.72);color:#fff;
    padding:3px 10px 3px 6px;border-radius:16px;
    font-size:12px;font-weight:600;white-space:nowrap;
    box-shadow:0 2px 8px rgba(0,0,0,0.3);
    border-left:3px solid ${color};
  "><span style="
    display:inline-block;width:10px;height:10px;
    border-radius:50%;background:${color};flex-shrink:0;
  "></span>${label}</div>`
}

// 辅助：对一对 {outline, core} Polyline 应用样式
function _applyPairStyle(pair, style) {
  try { pair.outline.setOptions(style.outline) } catch { /* ignore */ }
  try { pair.core.setOptions(style.core) } catch { /* ignore */ }
}

// ── Haversine 距离计算（返回 km）──
function _haversineKm(lng1, lat1, lng2, lat2) {
  const R = 6371
  const dLat = (lat2 - lat1) * Math.PI / 180
  const dLng = (lng2 - lng1) * Math.PI / 180
  const a = Math.sin(dLat / 2) ** 2 +
    Math.cos(lat1 * Math.PI / 180) * Math.cos(lat2 * Math.PI / 180) *
    Math.sin(dLng / 2) ** 2
  return R * 2 * Math.atan2(Math.sqrt(a), Math.sqrt(1 - a))
}

/**
 * 计算点到折线路径的最近距离和最近点。
 * @param {[lng, lat]} point — 查询点
 * @param {Array<[lng, lat]>} path — 折线坐标数组
 * @returns {{ minDist: number, nearestPt: [lng, lat] }}
 */
function findNearestPointOnPath(point, path) {
  if (!path || path.length === 0) return { minDist: Infinity, nearestPt: point }
  if (path.length === 1) return { minDist: _haversineKm(point[0], point[1], path[0][0], path[0][1]), nearestPt: path[0] }

  let minDist = Infinity
  let nearestPt = path[0]

  for (let i = 0; i < path.length - 1; i++) {
    const a = path[i]
    const b = path[i + 1]
    const { dist, pt } = _pointToSegmentKm(point, a, b)
    if (dist < minDist) {
      minDist = dist
      nearestPt = pt
    }
  }

  return { minDist, nearestPt }
}

/**
 * 计算点到线段的最短距离（km）及线段上最近点坐标。
 */
function _pointToSegmentKm(p, a, b) {
  const [px, py] = p
  const [ax, ay] = a
  const [bx, by] = b

  const dx = bx - ax
  const dy = by - ay
  const lenSq = dx * dx + dy * dy

  if (lenSq === 0) {
    return { dist: _haversineKm(px, py, ax, ay), pt: a }
  }

  let t = ((px - ax) * dx + (py - ay) * dy) / lenSq
  t = Math.max(0, Math.min(1, t))

  // 投影点（在经纬度坐标系中近似为线性插值）
  const projLng = ax + t * dx
  const projLat = ay + t * dy

  return {
    dist: _haversineKm(px, py, projLng, projLat),
    pt: [projLng, projLat],
  }
}

export function useRouteDriving(mapRef, { LYH_atlas = false, LYH_mini = false, LYH_draft = null } = {}) {
  const LYH_cache = mapRef ? LYH_sharedRoads : {batch:null}
  const LYH_routeColors = LYH_atlas || LYH_mini ? LYH_ATLAS_PLAN_COLORS : PLAN_COLORS
  const LYH_defaultStyle = LYH_atlas ? {
    outline: { ...DEFAULT_STYLE.outline, strokeColor: '#fff9e9', strokeOpacity: .94 },
    core: { ...DEFAULT_STYLE.core, showDir: false },
  } : DEFAULT_STYLE
  const LYH_highlightStyle = LYH_atlas ? {
    outline: { ...HIGHLIGHTED_STYLE.outline, strokeColor: '#fffcdf', strokeOpacity: 1, strokeWeight: 11 },
    core: { ...HIGHLIGHTED_STYLE.core, showDir: false },
  } : HIGHLIGHTED_STYLE
  // ── 响应式状态 ──
  // 仅追踪方案集合的替换，地图 SDK 内部路径不可进入 Vue 深层代理。
  const planRoutes = LYH_atlas || LYH_mini ? shallowRef({}) : ref({})
  const highlightedPlanId = ref(null)
  const loading = ref(false)

  const hasCongestion = computed(() => false)

  // ── 每方案绘制 generation（本地图实例内）──
  const LYH_planGeneration = new Map()

  function LYH_nextGeneration(LYH_planId) {
    const LYH_next = (LYH_planGeneration.get(LYH_planId) || 0) + 1
    LYH_planGeneration.set(LYH_planId, LYH_next)
    return LYH_next
  }

  /** 取消 / 清空：本地图所有方案的 generation 前进，在途绘制一律过期。 */
  function LYH_invalidateGenerations() {
    for (const LYH_planId of [...LYH_planGeneration.keys()]) LYH_nextGeneration(LYH_planId)
  }

  function LYH_drawToken(LYH_round, LYH_planId) {
    return {
      round: LYH_round ?? LYH_currentRound,
      epoch: LYH_drawEpoch,
      planId: LYH_planId || null,
      generation: LYH_planId ? LYH_nextGeneration(LYH_planId) : 0,
    }
  }

  /** 轮次号 / epoch / 每方案 generation 三者都匹配才算有效。 */
  const LYH_flows = new Map()
  function LYH_stopFlow(LYH_id) {
    for (const LYH_flow of LYH_flows.get(LYH_id) || []) LYH_flow()
  }
  // 距离插值，按天接续。完整的外沿始终用于取景。
  // 一次投影，逐帧只修改描边长度和光点位置。视角改变时重新投影。
  function LYH_traceLayer(LYH_points, LYH_color) {
    const LYH_map = getMap()
    const LYH_root = LYH_map?.getContainer?.()
    if (!LYH_root || !LYH_map.lngLatToContainer || typeof document === 'undefined') return null
    const LYH_svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg')
    LYH_svg.setAttribute('class', 'folio-flow-line')
    LYH_svg.setAttribute('aria-hidden', 'true')
    const LYH_line = document.createElementNS(LYH_svg.namespaceURI, 'path')
    LYH_line.setAttribute('stroke', LYH_color)
    LYH_line.setAttribute('stroke-linecap', 'round')
    LYH_line.setAttribute('stroke-linejoin', 'round')
    LYH_line.setAttribute('stroke-width', '6')
    LYH_line.setAttribute('fill', 'none')
    LYH_svg.append(LYH_line)
    const LYH_light = document.createElement('i')
    LYH_light.className = 'folio-beacon folio-flow-tip'
    LYH_light.style.setProperty('--ink', LYH_color)
    // 手势接管时立即交回高德图层，避免拖动中逐帧投影整条路线。
    const LYH_events = ['movestart','zoomstart','resize','rotatechange']
    let LYH_stop
    return {
      play(LYH_duration, LYH_done) {
        const LYH_pixels = LYH_points.map(LYH_pos => LYH_map.lngLatToContainer(LYH_pos))
        const LYH_lengths = [0]
        const LYH_path = []
        let LYH_left = Infinity, LYH_top = Infinity, LYH_right = -Infinity, LYH_bottom = -Infinity
        LYH_pixels.forEach((LYH_p, LYH_i) => {
          const LYH_prev = LYH_pixels[LYH_i-1]
          if (LYH_i) LYH_lengths.push(LYH_lengths[LYH_i-1] + Math.hypot(LYH_p.x-LYH_prev.x, LYH_p.y-LYH_prev.y))
          LYH_path.push((LYH_i ? 'L' : 'M') + LYH_p.x + ' ' + LYH_p.y)
          LYH_left = Math.min(LYH_left, LYH_p.x - 6)
          LYH_top = Math.min(LYH_top, LYH_p.y - 6)
          LYH_right = Math.max(LYH_right, LYH_p.x + 6)
          LYH_bottom = Math.max(LYH_bottom, LYH_p.y + 6)
        })
        const LYH_size = LYH_map.getSize()
        LYH_left = Math.max(0, Math.floor(LYH_left))
        LYH_top = Math.max(0, Math.floor(LYH_top))
        const LYH_w = Math.ceil(Math.min(LYH_right, LYH_size.width) - LYH_left)
        const LYH_h = Math.ceil(Math.min(LYH_bottom, LYH_size.height) - LYH_top)
        const LYH_len = LYH_lengths.at(-1)
        if (!LYH_len || LYH_w <= 0 || LYH_h <= 0) return LYH_done()
        Object.assign(LYH_svg.style, {left:LYH_left+'px', top:LYH_top+'px', width:LYH_w+'px', height:LYH_h+'px'})
        LYH_svg.setAttribute('viewBox', [LYH_left,LYH_top,LYH_w,LYH_h].join(' '))
        LYH_line.setAttribute('d', LYH_path.join(''))
        LYH_line.setAttribute('stroke-dasharray', String(LYH_len + 1))
        LYH_root.append(LYH_svg, LYH_light)
        LYH_stop = LYH_done
        LYH_events.forEach(LYH_event => LYH_map.on(LYH_event, LYH_stop))
        const LYH_options = {duration:LYH_duration, easing:'cubic-bezier(.33,.19,.67,.81)', fill:'both'}
        LYH_light.animate(LYH_pixels.map((LYH_p, LYH_i) => ({
          offset:LYH_lengths[LYH_i] / LYH_len,
          transform:'translate3d('+(LYH_p.x-7.5)+'px,'+(LYH_p.y-7.5)+'px,0)'
        })), LYH_options)
        LYH_line.animate([{strokeDashoffset:(LYH_len+1)+'px'},{strokeDashoffset:'0px'}], LYH_options).onfinish = LYH_done
      },
      remove() {
        if (LYH_stop) LYH_events.forEach(LYH_event => LYH_map.off(LYH_event, LYH_stop))
        for (const LYH_el of [LYH_light, LYH_line]) LYH_el.getAnimations?.().forEach(LYH_a => LYH_a.cancel())
        LYH_svg.remove()
        LYH_light.remove()
      },
    }
  }

  function LYH_animateRoutePair(LYH_pair, LYH_path, LYH_token) {
    if ((LYH_atlas && highlightedPlanId.value !== LYH_token.planId) || LYH_mini || LYH_path.length < 2 || !LYH_pair.core.setPath || typeof requestAnimationFrame !== 'function' ||
        globalThis.matchMedia?.('(prefers-reduced-motion: reduce)').matches) return
    const LYH_id = LYH_token.planId
    const LYH_points = LYH_path.map(LYH_p => Array.isArray(LYH_p) ? [+LYH_p[0], +LYH_p[1]] : [LYH_p.getLng(), LYH_p.getLat()])
    const LYH_lengths = [0]
    for (let LYH_i = 1; LYH_i < LYH_points.length; LYH_i++) {
      LYH_lengths.push(LYH_lengths[LYH_i-1] + _haversineKm(...LYH_points[LYH_i-1], ...LYH_points[LYH_i]))
    }
    const LYH_total = LYH_lengths.at(-1)
    if (!LYH_total || !Number.isFinite(LYH_total)) return
    const LYH_start = Math.max(performance.now(), LYH_token.nextStart || 0)
    const LYH_duration = Math.min(2350, 880 + Math.sqrt(LYH_total) * 190) / Math.sqrt(LYH_token.dayCount || 1)
    LYH_token.nextStart = LYH_start + LYH_duration
    let LYH_idx = 1
    const LYH_trace = LYH_atlas && highlightedPlanId.value === LYH_id ? LYH_traceLayer(LYH_points, LYH_pair.LYH_leg ? '#803453' : LYH_routeColors[LYH_id]) : null
    const LYH_pending = LYH_flows.get(LYH_id) || new Set()
    LYH_flows.set(LYH_id, LYH_pending)
    let LYH_delay
    function LYH_finish() {
      if (!LYH_pending.delete(LYH_finish)) return
      clearTimeout(LYH_delay)
      LYH_trace?.remove()
      LYH_pair.core.setPath(LYH_points)
      if (!LYH_pending.size) LYH_flows.delete(LYH_id)
    }
    LYH_pending.add(LYH_finish)
    LYH_pair.core.setPath([LYH_points[0], LYH_points[0]])
    if (LYH_trace) {
      LYH_delay = setTimeout(() => {
        if (!LYH_drawAlive(LYH_token)) return LYH_finish()
        try { LYH_trace.play(LYH_duration, LYH_finish) }
        catch { LYH_finish() }
      }, Math.max(0, LYH_start - performance.now()))
      return
    }
    function LYH_step(LYH_time) {
      if (!LYH_pending.has(LYH_finish)) return
      if (!LYH_drawAlive(LYH_token) || LYH_time >= LYH_start + LYH_duration) return LYH_finish()
      if (LYH_time < LYH_start) return requestAnimationFrame(LYH_step)
      const LYH_t = (LYH_time - LYH_start) / LYH_duration
      const LYH_target = LYH_total * (.65 * LYH_t + .35 * LYH_t * LYH_t * (3 - 2 * LYH_t))
      while (LYH_idx < LYH_points.length - 1 && LYH_lengths[LYH_idx] <= LYH_target) LYH_idx++
      const LYH_ratio = (LYH_target - LYH_lengths[LYH_idx-1]) / (LYH_lengths[LYH_idx] - LYH_lengths[LYH_idx-1] || 1)
      {
        const LYH_head = LYH_points[LYH_idx-1].map((LYH_x, LYH_axis) => LYH_x + (LYH_points[LYH_idx][LYH_axis] - LYH_x) * LYH_ratio)
        const LYH_visible = LYH_points.slice(0, LYH_idx)
        LYH_visible.push(LYH_head)
        LYH_pair.core.setPath(LYH_visible)
      }
      requestAnimationFrame(LYH_step)
    }
    requestAnimationFrame(LYH_step)
  }

  function LYH_drawAlive(LYH_token) {
    if (!LYH_token) return true
    if (LYH_token.round !== LYH_currentRound || LYH_token.epoch !== LYH_drawEpoch) return false
    if (LYH_token.planId && LYH_planGeneration.get(LYH_token.planId) !== LYH_token.generation) return false
    return true
  }

  // ── 获取地图实例 ──
  function getMap() {
    if (!mapRef) return null
    const v = mapRef.value
    if (v && typeof v.add === 'function') return v
    if (v?.map && typeof v.map.add === 'function') return v.map
    console.log(`[useRouteDriving] getMap: no valid AMap instance (ref has value=${!!v})`)
    return null
  }

  // ── 在途绘制图层归属（RP-003 D-01）──
  // 每次绘制创建自己的 context，并把自己创建的图层登记进去：
  // - 同方案新一代绘制开始 / clearAll / removePlanRoute 时，立即回收在途自建图层；
  // - 异步回调发现过期时，只回收自己 context 的图层，不触碰新图层。
  const LYH_inflight = new Set()

  function LYH_beginDraw(LYH_planId) {
    LYH_dropInflightLayers(LYH_planId)
    const LYH_ctx = { planId: LYH_planId, layers: new Set() }
    LYH_inflight.add(LYH_ctx)
    return LYH_ctx
  }

  function LYH_own(LYH_ctx, ...LYH_overlays) {
    if (!LYH_ctx) return
    for (const LYH_overlay of LYH_overlays) if (LYH_overlay) LYH_ctx.layers.add(LYH_overlay)
  }

  function LYH_ownAll(LYH_ctx, LYH_overlays) {
    if (!LYH_ctx || !LYH_overlays) return
    for (const LYH_overlay of LYH_overlays) if (LYH_overlay) LYH_ctx.layers.add(LYH_overlay)
  }

  function LYH_endDraw(LYH_ctx) {
    if (LYH_ctx) LYH_inflight.delete(LYH_ctx)
  }

  /** 回收在途自建图层：planId 为空时清理全部方案（取消 / clearAll 场景）。 */
  function LYH_dropInflightLayers(LYH_planId) {
    for (const LYH_ctx of [...LYH_inflight]) {
      if (LYH_planId && LYH_ctx.planId !== LYH_planId) continue
      for (const LYH_overlay of LYH_ctx.layers) {
        try { LYH_overlay.setMap(null) } catch { /* ignore */ }
      }
      LYH_ctx.layers.clear()
      LYH_inflight.delete(LYH_ctx)
    }
  }

  // ── 添加单个方案的路线（增量调用）──
  /**
   * @param {string} planId       'A' | 'B' | 'C'
   * @param {Array}  waypoints     [{lng, lat, name?}, ...]  所有途经点（含首尾）
   * @param {string} originCity    出发城市名称（用于起点标记）
   * @param {object} opts          { ..., LYH_round }  LYH_round 为发起绘制时的轮次号
   */
  async function addPlanRoute(planId, waypoints, originCity, opts = {}) {
    if (!waypoints || waypoints.length < 2) {
      console.log(`[useRouteDriving] addPlanRoute plan=${planId} SKIP: waypoints=${waypoints?.length || 0}`)
      return
    }

    // 入口：轮次号 + 每方案 generation 自增（同方案后一次绘制让前一次立即过期），
    // 并回收该方案上一代在途绘制已创建但未登记的图层
    const LYH_token = LYH_drawToken(opts.LYH_round, planId)
    const LYH_ctx = LYH_beginDraw(planId)
    if (!LYH_drawAlive(LYH_token)) {
      console.log(`[useRouteDriving] addPlanRoute plan=${planId} SKIP: stale round ${LYH_token.round}`)
      LYH_endDraw(LYH_ctx)
      return
    }

    const map = getMap()
    if (!map) {
      console.log(`[useRouteDriving] addPlanRoute plan=${planId} SKIP: map is null`)
      LYH_endDraw(LYH_ctx)
      return
    }

    const color = LYH_routeColors[planId] || '#3366FF'
    loading.value = true

    try {
      await _ensureAMap()
      if (!LYH_drawAlive(LYH_token)) return

      // 地理编码出发城市
      let originCoord = null
      if (originCity) {
        originCoord = await _geocodeCity(originCity)
        if (!LYH_drawAlive(LYH_token)) return
        if (originCoord) {
          console.log(`[useRouteDriving] plan=${planId} origin geocoded: ${originCity} → [${originCoord.lng}, ${originCoord.lat}]`)
        } else {
          console.log(`[useRouteDriving] plan=${planId} origin geocode failed for: ${originCity}`)
        }
      }

      // Phase 10: 按天分段 + Driving 分多段拼接（优先）
      if (opts.useDriving && opts.days?.length) {
        await drawDaySegments(planId, opts.days, color, map, originCoord, LYH_token, LYH_ctx)
      } else if (opts.useDriving) {
        await drawRouteWithDriving(planId, waypoints, color, map, originCoord, opts, LYH_token, LYH_ctx)
      } else {
        drawDirectLine(planId, waypoints, color, map, originCoord, LYH_ctx, LYH_token)
        // 叠加微节点和服务线（在直线基础上）
        const route = planRoutes.value[planId]
        if (route) {
          if (opts.microStops?.length) {
            const microMarkers = drawMicroStopMarkers(opts.microStops, color, map, LYH_ctx)
            route.markers = [...(route.markers || []), ...microMarkers]
          }
          if (opts.servicePoints?.length) {
            const slines = []
            for (const sp of opts.servicePoints) {
              let bestDist = Infinity, bestWp = waypoints[0]
              for (const wp of waypoints) {
                const d = Math.abs(wp.lng - sp.lng) + Math.abs(wp.lat - sp.lat)
                if (d < bestDist) { bestDist = d; bestWp = wp }
              }
              const sl = drawServiceLine(bestWp, sp, map, LYH_ctx)
              if (sl) slines.push(sl)
            }
            route.extraPolylines = [...(route.extraPolylines || []), ...slines]
          }
        }
      }

      // 异步绘制返回后再次校验：过期回调既不叠加图层也不清除新图层
      if (!LYH_drawAlive(LYH_token)) return

      // 🆕 Phase 8: 必经节点连接（绿色虚线回退）
      if (opts.mandatoryNodes?.length) {
        const route = planRoutes.value[planId]
        if (route) {
          const { greenLines, greenMarkers } = drawMandatoryNodeConnections(
            planId, opts.mandatoryNodes, map, color, LYH_ctx
          )
          if (greenLines.length > 0) {
            route.extraPolylines = [...(route.extraPolylines || []), ...greenLines]
          }
          if (greenMarkers.length > 0) {
            route.markers = [...(route.markers || []), ...greenMarkers]
          }
        }
      }

      // 🆕 Phase 9: 推荐住宿标记（🏨 图标 + 名称 + 星级 + 价格）
      if (opts.hotels?.length) {
        const route = planRoutes.value[planId]
        if (route) {
          _clearHotelMarkers(route)
          const hotelMarkers = drawHotelMarkers(opts.hotels, map, LYH_ctx)
          route.hotelMarkers = hotelMarkers
        }
      }

      if (highlightedPlanId.value && LYH_drawAlive(LYH_token)) highlightPlan(highlightedPlanId.value, planId)
      if (LYH_drawAlive(LYH_token)) return planRoutes.value[planId]?.daySegments
      console.log(`[useRouteDriving] plan=${planId} drawn: waypoints=${waypoints.length} markers=${originCoord ? 2 : 1}`)
    } catch (e) {
      console.warn(`[useRouteDriving] Plan ${planId} 绘制失败:`, e.message)
    } finally {
      loading.value = false
      LYH_endDraw(LYH_ctx)
    }
  }

  // ── 主力：双层实线连接 waypoints + 起终点 Marker ──
  function drawDirectLine(planId, waypoints, color, map, originCoord, LYH_ctx, LYH_token) {
    if (!map || !_AMapInstance) return

    // ── 清理旧图层 ──
    _clearPlanLayers(planId)

    const coords = waypoints.map(w => [w.lng, w.lat])

    // ── 1. 创建双层实线 ──
    const outline = new _AMapInstance.Polyline({
      path: coords, strokeColor: color,
      ...LYH_defaultStyle.outline, zIndex: 49,
    })
    const core = new _AMapInstance.Polyline({
      path: coords, strokeColor: color,
      ...LYH_defaultStyle.core, zIndex: 50,
    })
    outline.setMap(map)
    core.setMap(map)
    LYH_own(LYH_ctx, outline, core)
    LYH_animateRoutePair({ outline, core }, coords, LYH_token)

    // ── 2. 创建终点 Marker（最后一个 waypoint）──
    const endPoint = waypoints[waypoints.length - 1]
    const endLabel = endPoint.name || '目的地'
    const endMarker = new _AMapInstance.Marker({
      position: [endPoint.lng, endPoint.lat],
      content: _createMarkerContent(endLabel, '#F56C6C'),
      offset: new _AMapInstance.Pixel(0, -32),
      zIndex: 80,
    })
    endMarker.setMap(map)
    LYH_own(LYH_ctx, endMarker)

    const markers = [endMarker]

    // ── 3. 创建起点 Marker（出发城市）──
    if (originCoord) {
      // 如果有出发城市坐标，放在路线起点的上游方向
      const startLabel = originCoord.name || '出发'
      const startMarker = new _AMapInstance.Marker({
        position: [originCoord.lng, originCoord.lat],
        content: _createMarkerContent(startLabel, LYH_atlas ? color : '#28C76F'),
        offset: new _AMapInstance.Pixel(0, -32),
        zIndex: 80,
      })
      startMarker.setMap(map)
      LYH_own(LYH_ctx, startMarker)
      markers.unshift(startMarker)

      // 如果出发城市坐标与第一个 waypoint 不同，画一条虚线连接
      const firstWp = waypoints[0]
      const dist = Math.abs(originCoord.lng - firstWp.lng) + Math.abs(originCoord.lat - firstWp.lat)
      if (dist > 0.05) {
        const approachLine = new _AMapInstance.Polyline({
          path: [[originCoord.lng, originCoord.lat], [firstWp.lng, firstWp.lat]],
          strokeColor: color,
          strokeWeight: 2, strokeOpacity: 0.35, strokeStyle: 'dashed',
          lineJoin: 'round', lineCap: 'round', zIndex: 45,
        })
        approachLine.setMap(map)
        LYH_own(LYH_ctx, approachLine)
        // 存储额外 polyline 以便清理
        planRoutes.value = {
          ...planRoutes.value,
          [planId]: {
            color,
            polylines: [{ outline, core }],
            extraPolylines: [approachLine],
            markers,
            waypoints,
            _hasCongestion: false,
          }
        }
        // 自适应视野
        _fitAllRoutes(map)
        return
      }
    }

    // 存储
    planRoutes.value = {
      ...planRoutes.value,
      [planId]: { color, polylines: [{ outline, core }], markers, waypoints, _hasCongestion: false }
    }

    _fitAllRoutes(map)
  }

  // ── Phase 5: 核心游览线（实线，用于串联核心景点的无折返路径）──
  function drawCoreLine(planId, waypoints, color, map) {
    if (!map || !_AMapInstance || !waypoints || waypoints.length < 2) return

    const coords = waypoints.map(w => [w.lng, w.lat])

    const outline = new _AMapInstance.Polyline({
      path: coords, strokeColor: color,
      strokeWeight: 9, strokeOpacity: 0.30, lineJoin: 'round', lineCap: 'round',
      zIndex: 49,
    })
    const core = new _AMapInstance.Polyline({
      path: coords, strokeColor: color,
      strokeWeight: 5, strokeOpacity: 0.95, lineJoin: 'round', lineCap: 'round',
      showDir: true, zIndex: 50,
    })
    outline.setMap(map)
    core.setMap(map)

    return { outline, core }
  }

  // ── Phase 5: 服务附着线（虚线，表示生活折返路径）──
  function drawServiceLine(corePoint, servicePoint, map, LYH_ctx) {
    if (!map || !_AMapInstance) return null
    if (!corePoint || !servicePoint) return null

    const line = new _AMapInstance.Polyline({
      path: [[corePoint.lng, corePoint.lat], [servicePoint.lng, servicePoint.lat]],
      strokeColor: '#FF9F43',
      strokeWeight: 2.5, strokeOpacity: 0.55, strokeStyle: 'dashed',
      strokeDasharray: [8, 6],
      lineJoin: 'round', lineCap: 'round', zIndex: 40,
    })
    line.setMap(map)
    LYH_own(LYH_ctx, line)
    return line
  }

  // ── Phase 5: 微节点 Marker（小圆点，悬停显示名称）──
  function drawMicroStopMarkers(microStops, color, map, LYH_ctx) {
    if (!map || !_AMapInstance || !microStops?.length) return []

    return microStops.map(ms => {
      const marker = new _AMapInstance.Marker({
        position: [ms.lng, ms.lat],
        content: `<div style="
          width:8px;height:8px;border-radius:50%;
          background:${color};border:2px solid #fff;
          box-shadow:0 1px 4px rgba(0,0,0,0.25);
        " title="${ms.name || ''}"></div>`,
        offset: new _AMapInstance.Pixel(-4, -4),
        zIndex: 60,
      })
      marker.setMap(map)
      LYH_own(LYH_ctx, marker)

      if (ms.name) {
        marker.on('mouseover', () => {
          try {
            const infoWin = new _AMapInstance.InfoWindow({
              content: `<div style="padding:4px 8px;font-size:11px;white-space:nowrap;">${ms.name}${ms.distance_km ? ' (' + ms.distance_km + 'km)' : ''}</div>`,
              offset: [0, -14],
            })
            infoWin.open(map, [ms.lng, ms.lat])
            marker._infoWin = infoWin
          } catch { /* ignore */ }
        })
        marker.on('mouseout', () => {
          try { marker._infoWin?.close() } catch { /* ignore */ }
        })
      }

      return marker
    })
  }

  // ── Phase 8: 必经节点连接（绿色虚线回退）──
  /**
   * 为每个必经节点检查是否在已绘制路线附近（≤500m）。
   * 不在附近的 → 从路线最近点画绿色虚线 + 绿色小圆点标记。
   *
   * @param {string} planId
   * @param {Array<{lng: number, lat: number, name: string}>} mandatoryNodes
   * @param {AMap.Map} map
   * @param {string} color — 方案颜色（保留，兼容后续扩展）
   * @returns {{ greenLines: Array, greenMarkers: Array }}
   */
  function drawMandatoryNodeConnections(planId, mandatoryNodes, map, _color, LYH_ctx) {
    const route = planRoutes.value[planId]
    if (!route || !mandatoryNodes?.length || !_AMapInstance) return { greenLines: [], greenMarkers: [] }

    // 收集路线上所有坐标点（来自 polylines 的 path）
    const allPathPoints = []
    for (const pair of (route.polylines || [])) {
      try {
        const path = pair.outline?.getPath?.() || pair.core?.getPath?.()
        if (path && path.length >= 2) {
          for (let i = 0; i < path.length; i++) {
            allPathPoints.push([path[i].getLng(), path[i].getLat()])
          }
        }
      } catch { /* ignore */ }
    }

    // Fallback: 如果 polyline 没有 getPath，用 waypoints
    if (allPathPoints.length < 2 && route.waypoints?.length >= 2) {
      for (const wp of route.waypoints) {
        allPathPoints.push([wp.lng, wp.lat])
      }
    }

    if (allPathPoints.length < 2) return { greenLines: [], greenMarkers: [] }

    const greenLines = []
    const greenMarkers = []

    for (const node of mandatoryNodes) {
      if (node.lng == null || node.lat == null) continue

      // 计算节点到路线路径的最近距离
      const { minDist, nearestPt } = findNearestPointOnPath(
        [node.lng, node.lat], allPathPoints
      )

      // 距离 > 500m → 画绿色虚线
      if (minDist > 0.5) {
        const line = new _AMapInstance.Polyline({
          path: [nearestPt, [node.lng, node.lat]],
          strokeColor: '#28C76F',
          strokeWeight: 2.5,
          strokeOpacity: 0.7,
          strokeStyle: 'dashed',
          strokeDasharray: [10, 6],
          zIndex: 55,
        })
        line.setMap(map)
        LYH_own(LYH_ctx, line)
        greenLines.push(line)

        // 绿色小圆点标记（14px 直径）
        const safeName = (node.name || '').replace(/'/g, "\\'").replace(/"/g, '&quot;')
        const marker = new _AMapInstance.Marker({
          position: [node.lng, node.lat],
          content: `<div style="width:14px;height:14px;border-radius:50%;background:#28C76F;border:2px solid #fff;box-shadow:0 1px 4px rgba(0,0,0,0.3);" title="${safeName}"></div>`,
          offset: new _AMapInstance.Pixel(-7, -7),
          zIndex: 65,
        })
        marker.setMap(map)
        LYH_own(LYH_ctx, marker)
        greenMarkers.push(marker)

        // Hover 显示名称和距离
        marker.on('mouseover', () => {
          try {
            const infoWin = new _AMapInstance.InfoWindow({
              content: `<div style="padding:4px 8px;font-size:12px;white-space:nowrap;">必去：${safeName}<br/><span style="color:#999;">需绕行约 ${minDist.toFixed(1)}km</span></div>`,
              offset: [0, -20],
            })
            infoWin.open(map, [node.lng, node.lat])
            marker._infoWin = infoWin
          } catch { /* ignore */ }
        })
        marker.on('mouseout', () => {
          try { marker._infoWin?.close() } catch { /* ignore */ }
        })
      }
    }

    return { greenLines, greenMarkers }
  }

  // ── Phase 9: 清理酒店标记 ──
  function _clearHotelMarkers(route) {
    if (route.hotelMarkers) {
      route.hotelMarkers.forEach(m => {
        try { m.setMap(null) } catch { /* ignore */ }
      })
      route.hotelMarkers = []
    }
  }

  // ── Phase 9: 绘制推荐住宿标记 ──
  /**
   * 在地图上绘制推荐住宿标记（🏨 图标 + 名称 + 星级 + 价格）。
   * 酒店等级用左边框颜色区分：luxury=红, comfort=橙, budget=绿。
   *
   * @param {Array<{name, stars, price, level, lat, lng, reason}>} hotels
   * @param {AMap.Map} map
   * @returns {AMap.Marker[]}
   */
  function drawHotelMarkers(hotels, map, LYH_ctx) {
    if (!hotels?.length || !map) return []

    const levelColors = { luxury: '#FF6B6B', comfort: '#FF9F43', budget: '#28C76F' }
    const levelBg = { luxury: '#FFF5F5', comfort: '#FFF8F0', budget: '#F0FFF4' }

    return hotels.map(hotel => {
      if (hotel.lat == null || hotel.lng == null) return null

      const borderColor = levelColors[hotel.level] || '#999'
      const bgColor = levelBg[hotel.level] || '#FAFAFA'
      const starsStr = '★'.repeat(Math.min(hotel.stars || 0, 5))
      const priceStr = hotel.price != null ? `¥${hotel.price}/晚` : ''
      const nameShort = (hotel.name || '').length > 10
        ? (hotel.name || '').slice(0, 10) + '...'
        : (hotel.name || '')

      const content = LYH_atlas ? '<span class="atlas-hotel-marker" aria-hidden="true"></span>' : `<div style="
        background:${bgColor};padding:4px 10px;border-radius:6px;
        border-left:3px solid ${borderColor};
        box-shadow:0 1px 6px rgba(0,0,0,0.2);font-size:11px;
        white-space:nowrap;line-height:1.5;opacity:1.0;
      ">
        <div><b>${nameShort}</b></div>
        <div style="color:#e67e22;font-size:10px;">${starsStr} ${priceStr}</div>
      </div>`

      const marker = new AMap.Marker({
        position: [hotel.lng, hotel.lat],
        content: content,
        offset: new AMap.Pixel(-10, -10),
        zIndex: 75,
      })
      marker.setMap(map)
      LYH_own(LYH_ctx, marker)

      // hover 显示详情
      marker.on('mouseover', () => {
        try {
          const infoWin = new AMap.InfoWindow({
            content: `<div style="padding:6px 10px;font-size:12px;max-width:200px;">
              <b>${hotel.name || ''}</b><br/>
              <span>${starsStr} · ¥${hotel.price || '—'}/晚 · ${hotel.level || ''}</span><br/>
              <span style="color:#666;font-size:11px;">${hotel.reason || ''}</span>
            </div>`,
            offset: [0, -12],
          })
          infoWin.open(map, [hotel.lng, hotel.lat])
          marker._infoWin = infoWin
        } catch { /* ignore */ }
      })
      marker.on('mouseout', () => {
        try { marker._infoWin?.close() } catch { /* ignore */ }
      })

      return marker
    }).filter(Boolean)
  }

  // ── Phase 10: 按天分段 + Driving 分多段拼接 ──

  /** 单次 AMap.Driving 调用（from→to，无途经点） */
  async function _drivePair(from, to, LYH_batch) {
    const AMap = _AMapInstance
    const LYH_loaded = await new Promise(LYH_ready => {
      const LYH_expire = setTimeout(() => LYH_ready(false), 8000)
      AMap.plugin('AMap.Driving', () => { clearTimeout(LYH_expire); LYH_ready(true) })
    })
    if (!LYH_loaded) return null

    if (typeof window !== 'undefined') await LYH_waitRoadSlot()
    if (!await LYH_getSlot(()=>LYH_batch===LYH_cache.batch && LYH_batch.round===LYH_currentRound && LYH_batch.epoch===LYH_drawEpoch)) return null
    if (LYH_batch !== LYH_cache.batch || LYH_batch.round !== LYH_currentRound || LYH_batch.epoch !== LYH_drawEpoch) return null
    const driving = new AMap.Driving({ policy: AMap.DrivingPolicy.LEAST_TIME, map: null })
    _trackDriving(driving)

    return new Promise((resolve) => {
      let LYH_open = true
      const LYH_timeout = setTimeout(() => { LYH_open = false; LYH_trace('sdk-timeout'); resolve(null) }, 8000)
      LYH_trace('search')
      driving.search(
        new AMap.LngLat(from.lng, from.lat),
        new AMap.LngLat(to.lng, to.lat),
        (status, result) => {
          if (!LYH_open) return
          LYH_trace('sdk-'+status)
          LYH_open = false
          clearTimeout(LYH_timeout)
          if (status !== 'complete' && /10021|QPS|频率/i.test([result?.info,result?.infocode,result].join(' '))) {
            LYH_spacing = Math.min(1100, LYH_spacing * 1.6)
            LYH_cooldown = performance.now() + 1300
          } else if (status === 'complete') LYH_spacing = Math.max(360, LYH_spacing - 18)
          if (status === 'complete' && result.routes?.length > 0) {
            const path = []
            for (const step of (result.routes[0].steps || [])) {
              for (const p of (step.path || [])) {
                path.push([p.getLng(), p.getLat()])
              }
            }
            resolve(path.length >= 2 ? {path, meters:Number(result.routes[0].distance), seconds:Number(result.routes[0].time)} : null)
          } else {
            resolve(null)
          }
        }
      )
    })
  }

  // 两张地图共享同轮同方向的道路查询，图层仍由各自的地图创建。
  function LYH_roadPath(LYH_from, LYH_to) {
    if (LYH_cache.batch?.round !== LYH_currentRound || LYH_cache.batch?.epoch !== LYH_drawEpoch) {
      if (LYH_cache.progress) LYH_cache.progress.value={total:0,done:0,failed:0,retried:0}
      LYH_cache.batch = { round: LYH_currentRound, epoch: LYH_drawEpoch, paths: new Map(), missing: new Set(), queue: [], active: 0 }
    }
    const LYH_batch = LYH_cache.batch
    const LYH_key = JSON.stringify([LYH_from.lng, LYH_from.lat, LYH_to.lng, LYH_to.lat])
    const LYH_existing = LYH_batch.paths.get(LYH_key)
    if (LYH_existing) return LYH_existing

    if (LYH_cache.progress) {
      if (LYH_batch.missing.delete(LYH_key)) LYH_cache.progress.value.failed = LYH_batch.missing.size
      else LYH_cache.progress.value.total++
    }
    const LYH_pending = new Promise(LYH_resolve => {
      const LYH_run = async () => {
        let LYH_path = null
        const LYH_valid = () => LYH_batch === LYH_cache.batch && LYH_batch.round === LYH_currentRound && LYH_batch.epoch === LYH_drawEpoch
        const LYH_draftId = LYH_draft?.value
        const LYH_query = () => _drivePair(LYH_from, LYH_to, LYH_batch)
        const LYH_request = () => LYH_relay(LYH_draftId, LYH_key, LYH_query, LYH_valid)
        try {
          LYH_path = await LYH_reliable(
            () => LYH_shareRoad(LYH_key, LYH_request, LYH_valid),
            LYH_valid, LYH_ms => new Promise(LYH_ok => setTimeout(LYH_ok, LYH_ms)),
            () => { if (LYH_cache.progress) LYH_cache.progress.value.retried++ })
        } finally {
          if (!LYH_path) LYH_batch.paths.delete(LYH_key)
          if (LYH_valid()) {
            LYH_trace(LYH_path ? 'resolved' : 'gap')
            if (LYH_cache.progress) {
              if (LYH_path) LYH_cache.progress.value.done++
              else {
                LYH_batch.missing.add(LYH_key)
                LYH_cache.progress.value.failed = LYH_batch.missing.size
              }
            }
          }
          LYH_resolve(LYH_path)
          const LYH_next = LYH_batch.queue.shift()
          if (LYH_next) LYH_next()
          else LYH_batch.active -= 1
        }
      }
      if (LYH_batch.active < LYH_ROAD_CONCURRENCY) {
        LYH_batch.active += 1
        LYH_run()
      } else {
        LYH_batch.queue.push(LYH_run)
      }
    })
    LYH_batch.paths.set(LYH_key, LYH_pending)
    return LYH_pending
  }

  /** 拼接道路几何，坐标副本由各自图层持有。 */
  function _concatPaths(segments) {
    const result = segments.filter(Boolean).flatMap((LYH_path, LYH_index) =>
      (LYH_index === 0 ? LYH_path : LYH_path.slice(1)).map(LYH_point => [...LYH_point])
    )
    return result.length >= 2 ? result : null
  }

  /** 连续道路合并，缺失段单独画虚线。 */
  async function _driveSegmentPath(waypoints, LYH_minutes) {
    if (waypoints.length < 2) return null
    const segments = await Promise.all(waypoints.slice(1).map(async (LYH_to, LYH_index) => {
      const LYH_from = waypoints[LYH_index]
      const LYH_path = await LYH_roadPath(LYH_from, LYH_to)
      return LYH_path
    }))
    const LYH_parts = []
    let LYH_run = []
    const LYH_flush = () => {
      if (LYH_run.length) LYH_parts.push({fullPath:_concatPaths(LYH_run), LYH_gap:false})
      LYH_run = []
    }
    segments.forEach((LYH_road, LYH_i) => {
      LYH_minutes.push(LYH_road?.seconds > 0 ? Math.ceil(LYH_road.seconds/60) : null)
      const LYH_path = LYH_road?.path
      const LYH_link = waypoints[LYH_i].LYH_leg === 'departure' ? waypoints[LYH_i] :
        waypoints[LYH_i+1].LYH_leg === 'arrival' ? waypoints[LYH_i+1] : null
      if (LYH_link) {
        LYH_flush()
        LYH_parts.push({fullPath:LYH_path || waypoints.slice(LYH_i, LYH_i+2).map(LYH_p => [LYH_p.lng,LYH_p.lat]),
          LYH_meters:LYH_road?.meters, LYH_seconds:LYH_road?.seconds, LYH_gap:!LYH_path, LYH_leg:LYH_link.LYH_leg, LYH_night:LYH_link.LYH_night})
      } else if (LYH_path) LYH_run.push(LYH_path)
      else {
        LYH_flush()
        LYH_parts.push({fullPath:waypoints.slice(LYH_i,LYH_i+2).map(LYH_p => [LYH_p.lng,LYH_p.lat]), LYH_gap:true})
      }
    })
    LYH_flush()
    return LYH_parts
  }

  /** 活动标记（按 type 区分图标：📸景点 🍲美食 🏛️文化 🏨住宿 🚗交通） */
  function _createDayMarkerContent(name, type, LYH_color) {
    if (LYH_atlas || LYH_mini) {
      const LYH_safeName = String(name || '').replaceAll('&', '&amp;').replaceAll('<', '&lt;')
        .replaceAll('>', '&gt;').replaceAll('"', '&quot;')
      if (LYH_mini) return '<i class="folio-mini-dot" title="' + LYH_safeName + '" style="opacity:1.0;background:' + (LYH_color || '#154957') + '"></i>'
      const LYH_landmark = type === 'hotel' ? ' folio-stay' : name === '开元寺' || name === '广济桥' ? ' atlas-route-stop--illustrated' : ''
      return `<div class="atlas-route-stop${LYH_landmark}" title="${LYH_safeName}" style="--atlas-stop-color:${LYH_color};opacity:1.0" data-muted="false"><span>${LYH_safeName}</span></div>`
    }
    const LYH_icon = LYH_journeyMarkHtml(LYH_activityMarks[type] || 'pin')
    const nameShort = (name || '').length > 8 ? (name || '').slice(0, 8) + '...' : (name || '')
    return `<div style="
      display:flex;align-items:center;gap:3px;
      background:rgba(0,0,0,0.72);color:#fff;
      padding:3px 8px;border-radius:14px;
      font-size:11px;font-weight:500;white-space:nowrap;
      box-shadow:0 2px 6px rgba(0,0,0,0.25);
      opacity:1.0;
    ">${LYH_icon} ${nameShort}</div>`
  }

  function _drawDayActivityMarkers(waypoints, map, LYH_ctx, LYH_color) {
    const AMap = _AMapInstance
    return waypoints.map((wp, i) => {
      const isLast = i === waypoints.length - 1
      const marker = new AMap.Marker({
        position: [wp.lng, wp.lat],
        content: _createDayMarkerContent(wp.LYH_night ? '第'+wp.LYH_night+'晚 · '+wp.name : wp.name, wp.type, LYH_color),
        ...(LYH_mini ? { anchor:'center' } : LYH_atlas ? { anchor: 'bottom-center' } : {}),
        offset: new AMap.Pixel(0, LYH_atlas || LYH_mini ? 0 : isLast ? -28 : -24),
        zIndex: isLast ? 80 : 75,
      })
      marker.setMap(map)
      LYH_own(LYH_ctx, marker)
      return marker
    })
  }

  /** 按天分段绘制路线 + 分多段 Driving 拼接 */
  async function drawDaySegments(planId, days, color, map, originCoord, LYH_token, LYH_ctx) {
    if (!map || !_AMapInstance || !days?.length) return
    // 轮次号 / generation 不匹配：既不绘制也不清除
    if (!LYH_drawAlive(LYH_token)) return

    const AMap = _AMapInstance
    _clearPlanLayers(planId)

    const daySegments = []
    const allPolylines = []
    const allMarkers = []

    // 本次调用已创建但尚未登记的图层：过期时只回收自己 context 的图层，不触碰新一代图层
    const LYH_dropOwnLayers = () => {
      if (LYH_ctx) {
        for (const LYH_overlay of LYH_ctx.layers) {
          try { LYH_overlay.setMap(null) } catch { /* ignore */ }
        }
        LYH_ctx.layers.clear()
        return
      }
      for (const LYH_pair of allPolylines) {
        try { LYH_pair.outline?.setMap(null) } catch { /* ignore */ }
        try { LYH_pair.core?.setMap(null) } catch { /* ignore */ }
      }
      for (const LYH_marker of allMarkers) {
        try { LYH_marker.setMap(null) } catch { /* ignore */ }
      }
    }

    // 出发城市标记
    if (originCoord) {
      const startMarker = new AMap.Marker({
        position: [originCoord.lng, originCoord.lat],
        content: LYH_atlas ? '<div class="atlas-route-stop atlas-origin" style="--atlas-stop-color:'+color+';opacity:1.0" data-muted="false"><span>起点</span></div>' : _createMarkerContent(originCoord.name || '出发', '#28C76F'),
        offset: new AMap.Pixel(0, -32),
        zIndex: 80,
      })
      startMarker.setMap(map)
      LYH_own(LYH_ctx, startMarker)
      allMarkers.push(startMarker)
    }

    LYH_token.dayCount = days.length
    // 逐天绘制
    for (const day of days) {
      const waypoints = (day.activities || [])
        .filter(a => a.lat != null && a.lng != null)
        .map(a => ({ lng: a.lng, lat: a.lat, name: a.name, type: a.type || 'scenery', LYH_night:a.LYH_night, LYH_leg:a.LYH_leg }))

      if (waypoints.length < 2) {
        if (waypoints.length === 1) {
          const m = new AMap.Marker({
            position: [waypoints[0].lng, waypoints[0].lat],
            content: _createDayMarkerContent(waypoints[0].name, waypoints[0].type),
            offset: new AMap.Pixel(0, -24),
            zIndex: 75,
          })
          m.setMap(map)
          LYH_own(LYH_ctx, m)
          allMarkers.push(m)
        }
        daySegments.push({
          day: day.day, title: day.title || `Day ${day.day}`,
          polylines: [], markers: [], waypoints,
        })
        continue
      }

      // 分多段 Driving 拼接
      const LYH_minutes = []
      const LYH_sections = await _driveSegmentPath(waypoints, LYH_minutes)
      // 异步返回后校验轮次号与 generation：过期回调不绘制、不清除新图层，只回收本次自建图层
      if (!LYH_drawAlive(LYH_token)) {
        LYH_dropOwnLayers()
        return
      }

      const dayPolylines = []
      for (const {fullPath, LYH_gap, LYH_leg, LYH_night, LYH_meters, LYH_seconds} of LYH_sections) {
        const outline = new AMap.Polyline({
          path: fullPath, strokeColor: color, strokeStyle: LYH_gap ? 'dashed' : 'solid',
          ...LYH_defaultStyle.outline, zIndex: 49,
        })
        const core = new AMap.Polyline({
          path: fullPath, strokeColor: color, strokeStyle: LYH_gap ? 'dashed' : 'solid',
          ...LYH_defaultStyle.core, zIndex: 50,
          ...(LYH_leg ? {strokeColor:'#803453'} : {}),
        })
        outline.setMap(map)
        core.setMap(map)
        LYH_own(LYH_ctx, outline, core)
        const LYH_pair = {outline, core, LYH_gap, LYH_leg, LYH_night, LYH_meters, LYH_seconds}
        dayPolylines.push(LYH_pair)
        allPolylines.push(LYH_pair)
        if (!LYH_gap) LYH_animateRoutePair(LYH_pair, fullPath, LYH_token)
      }

      // 活动标记
      const dayMarkers = _drawDayActivityMarkers(waypoints.filter(LYH_wp => LYH_wp.LYH_leg !== 'departure'), map, LYH_ctx, color)
      allMarkers.push(...dayMarkers)

      daySegments.push({
        day: day.day, title: day.title || `Day ${day.day}`,
        polylines: dayPolylines, markers: dayMarkers, waypoints, LYH_minutes,
      })
    }

    // 存储
    if (!LYH_drawAlive(LYH_token)) {
      LYH_dropOwnLayers()
      return
    }
    planRoutes.value = {
      ...planRoutes.value,
      [planId]: {
        color,
        daySegments,
        polylines: allPolylines,
        markers: allMarkers,
        extraPolylines: [],
        waypoints: days.flatMap(d =>
          (d.activities || []).filter(a => a.lat != null)
            .map(a => ({ lng: a.lng, lat: a.lat, name: a.name }))
        ),
        _hasCongestion: false,
        _driving: true,
      }
    }

    _fitAllRoutes(map)
  }

  // ── Phase 5: AMap.Driving 真实道路路径（Haversine 降级）──
  async function drawRouteWithDriving(planId, waypoints, color, map, originCoord, opts = {}, LYH_token, LYH_ctx) {
    // 轮次号 / generation 不匹配：既不绘制也不清除
    if (!LYH_drawAlive(LYH_token)) return

    if (!map || !_AMapInstance || waypoints.length < 2) {
      drawDirectLine(planId, waypoints, color, map, originCoord, LYH_ctx, LYH_token)
      return
    }

    try {
      const AMap = _AMapInstance
      await new Promise((resolve) => {
        AMap.plugin('AMap.Driving', resolve)
      })
      if (!LYH_drawAlive(LYH_token)) return

      const driving = new AMap.Driving({
        policy: AMap.DrivingPolicy.LEAST_TIME,
        map: null,
      })
      _trackDriving(driving)

      if (!await LYH_getSlot(()=>LYH_drawAlive(LYH_token))) throw new Error('驾车排队取消')
      const origin = new AMap.LngLat(waypoints[0].lng, waypoints[0].lat)
      const destination = new AMap.LngLat(
        waypoints[waypoints.length - 1].lng,
        waypoints[waypoints.length - 1].lat
      )
      const waypts = waypoints.slice(1, -1).map(
        w => new AMap.LngLat(w.lng, w.lat)
      )

      await new Promise((resolve, reject) => {
        driving.search(origin, destination, { waypoints: waypts }, (status, result) => {
          // 异步回调结束校验轮次号与 generation：过期回调不绘制、不清除新图层
          if (!LYH_drawAlive(LYH_token)) {
            resolve()
            return
          }
          if (status === 'complete' && result.routes?.length > 0) {
            const route = result.routes[0]
            const steps = route.steps || []
            const drivingPath = []
            for (const step of steps) {
              const stepPath = step.path || []
              for (const p of stepPath) {
                drivingPath.push([p.getLng(), p.getLat()])
              }
            }

            if (drivingPath.length >= 2) {
              _clearPlanLayers(planId)

              const outline = new AMap.Polyline({
                path: drivingPath, strokeColor: color,
                ...LYH_defaultStyle.outline, zIndex: 49,
              })
              const core = new AMap.Polyline({
                path: drivingPath, strokeColor: color,
                ...LYH_defaultStyle.core, zIndex: 50,
              })
              outline.setMap(map)
              core.setMap(map)
              LYH_own(LYH_ctx, outline, core)
              LYH_animateRoutePair({ outline, core }, drivingPath, LYH_token)

              const markers = waypoints.slice(1).map((wp, i) => {
                const isEnd = i === waypoints.length - 2
                const m = new AMap.Marker({
                  position: [wp.lng, wp.lat],
                  content: _createMarkerContent(
                    wp.name || `${i + 1}`,
                    isEnd ? '#F56C6C' : color
                  ),
                  offset: new AMap.Pixel(0, -24),
                  zIndex: 75,
                })
                m.setMap(map)
                LYH_own(LYH_ctx, m)
                return m
              })

              if (originCoord) {
                const startM = new AMap.Marker({
                  position: [originCoord.lng, originCoord.lat],
                  content: _createMarkerContent(originCoord.name || '出发', '#28C76F'),
                  offset: new AMap.Pixel(0, -32),
                  zIndex: 80,
                })
                startM.setMap(map)
                LYH_own(LYH_ctx, startM)
                markers.unshift(startM)
              }

              const microMarkers = opts.microStops
                ? drawMicroStopMarkers(opts.microStops, color, map, LYH_ctx)
                : []

              const serviceLines = []
              if (opts.servicePoints?.length) {
                for (const sp of opts.servicePoints) {
                  let bestDist = Infinity
                  let bestWp = waypoints[0]
                  for (const wp of waypoints) {
                    const d = Math.abs(wp.lng - sp.lng) + Math.abs(wp.lat - sp.lat)
                    if (d < bestDist) { bestDist = d; bestWp = wp }
                  }
                  const sl = drawServiceLine(bestWp, sp, map, LYH_ctx)
                  if (sl) serviceLines.push(sl)
                }
              }

              planRoutes.value = {
                ...planRoutes.value,
                [planId]: {
                  color,
                  polylines: [{ outline, core }],
                  markers: [...markers, ...microMarkers],
                  extraPolylines: serviceLines,
                  waypoints,
                  _hasCongestion: false,
                  _driving: true,
                }
              }
              _fitAllRoutes(map)
              resolve()
              return
            }
          }
          reject(new Error(status || 'no route'))
        })
      })
    } catch (drivingErr) {
      // 降级绘制同样要校验轮次号与 generation
      if (!LYH_drawAlive(LYH_token)) return
      console.log(`[useRouteDriving] AMap.Driving failed for plan ${planId}, falling back to Haversine:`, drivingErr.message)
      drawDirectLine(planId, waypoints, color, map, originCoord, LYH_ctx, LYH_token)

      if (opts.microStops?.length) {
        const route = planRoutes.value[planId]
        if (route) {
          const microMarkers = drawMicroStopMarkers(opts.microStops, color, map, LYH_ctx)
          route.markers = [...(route.markers || []), ...microMarkers]
        }
      }
    }
  }

  // ── 自适应视野 ──
  function _fitAllRoutes(map) {
    // 移动端只用当前高亮方案的完整路径取景，不让后返回的淡显方案挤小主线。
    const LYH_box = LYH_atlas && map.getContainer?.()?.getBoundingClientRect?.()
    if (LYH_box && LYH_box.width < 769) {
      const LYH_selected = planRoutes.value[highlightedPlanId.value]
      const LYH_routes = LYH_selected ? [LYH_selected] : Object.values(planRoutes.value)
      const LYH_path = LYH_routes.flatMap(LYH_route => LYH_route.polylines.flatMap(LYH_pair => LYH_pair.outline.getPath()))
      const LYH_bottom = map.getContainer().closest('.map-main')?.querySelector('.folio-days')?.getBoundingClientRect().top
      const LYH_view = LYH_legView(LYH_path,LYH_box.width,LYH_box.height,159,
        LYH_bottom ? LYH_bottom - LYH_box.top - 40 : LYH_box.height - 205)
      if (LYH_view) return map.setZoomAndCenter(LYH_view.zoom,LYH_view.center)
    }
    const allOutlines = Object.values(planRoutes.value)
      .flatMap(r => r.polylines.map(p => p.outline))
    if (allOutlines.length > 0) {
      map.setFitView(allOutlines, false, LYH_atlas ? (map.getSize?.().width < 769 ? [138, 48, 220, 48] : [108, 165, 145, 100]) : [26, 26, 26, 26])
    }
  }

  // ── 清理单个方案的图层 ──
  function _clearPlanLayers(planId) {
    LYH_stopFlow(planId)
    const oldRoute = planRoutes.value[planId]
    if (!oldRoute) return

    // 清理 polylines
    if (oldRoute.polylines) {
      oldRoute.polylines.forEach(pair => {
        try { pair.outline?.setMap(null) } catch { /* ignore */ }
        try { pair.core?.setMap(null) } catch { /* ignore */ }
      })
    }
    // 清理额外 polylines（出发城市连线等）
    if (oldRoute.extraPolylines) {
      oldRoute.extraPolylines.forEach(p => {
        try { p.setMap(null) } catch { /* ignore */ }
      })
    }
    // 清理 markers
    if (oldRoute.markers) {
      oldRoute.markers.forEach(m => {
        try { m.setMap(null) } catch { /* ignore */ }
      })
    }
    // 清理酒店标记
    _clearHotelMarkers(oldRoute)
    // 清理 daySegments（虽已通过 polylines/markers 清理，但显式清理确保引用释放）
    if (oldRoute.daySegments) {
      oldRoute.daySegments.forEach(seg => {
        if (seg.polylines) {
          seg.polylines.forEach(pair => {
            try { pair.outline?.setMap(null) } catch { /* ignore */ }
            try { pair.core?.setMap(null) } catch { /* ignore */ }
          })
        }
        if (seg.markers) {
          seg.markers.forEach(m => { try { m.setMap(null) } catch { /* ignore */ } })
        }
      })
      oldRoute.daySegments = []
    }
  }

  // ── 高亮 / 半透明 ──
  function highlightPlan(planId, LYH_added = null) {
    const LYH_changed = highlightedPlanId.value !== planId
    if (LYH_changed && highlightedPlanId.value) LYH_stopFlow(highlightedPlanId.value)
    highlightedPlanId.value = planId
    const LYH_selected = planRoutes.value[planId]?.polylines
    if (LYH_atlas && LYH_changed && LYH_selected?.length) {
      LYH_stopFlow(planId)
      const LYH_token = { round: LYH_currentRound, epoch: LYH_drawEpoch, planId,
        generation: LYH_planGeneration.get(planId), dayCount: LYH_selected.length }
      for (const LYH_pair of LYH_selected) {
        if (!LYH_pair.LYH_gap) LYH_animateRoutePair(LYH_pair, LYH_pair.outline.getPath(), LYH_token)
      }
    }

    for (const [pid, route] of Object.entries(planRoutes.value)) {
      if (LYH_added && pid !== LYH_added) continue
      const style = pid === planId ? LYH_highlightStyle : LYH_atlas ? { outline: DIMMED_STYLE.outline, core: { strokeWeight: 3, strokeOpacity: .42 } } : DIMMED_STYLE
        if (LYH_atlas) {
          const LYH_z = pid === planId ? 60 : 46
          route.polylines.forEach(LYH_pair => {
            LYH_pair.outline.setOptions({ zIndex: LYH_z })
            LYH_pair.core.setOptions({ zIndex: LYH_z + 1 })
          })
        }
      route.polylines.forEach(pair => _applyPairStyle(pair, style))

      // 同步 Marker 透明度
      if (route.markers) {
        const opacity = pid === planId ? 1.0 : 0.35
        route.markers.forEach(m => {
          try {
            const el = m.getContent?.()
            if (typeof el === 'string') {
              const LYH_next = el.replace(/opacity:[0-9.]+/, `opacity:${opacity}`).replace(/data-muted="\w+"/, `data-muted="${pid !== planId}"`)
              if (LYH_next !== el) m.setContent(LYH_next)
            }
          } catch { /* ignore */ }
        })
      }

      // 同步额外 polyline 透明度
      if (route.extraPolylines) {
        route.extraPolylines.forEach(p => {
          try { p.setOptions({ strokeOpacity: pid === planId ? 0.5 : 0.12 }) } catch { /* ignore */ }
        })
      }

      // 🆕 Phase 9: 同步酒店标记透明度
      _applyHotelMarkerOpacity(route, pid === planId ? 1.0 : 0.3)
    }
  }

  function LYH_focusTransfer(LYH_link) {
    const LYH_id = highlightedPlanId.value
    if (!LYH_id) return
    LYH_stopFlow(LYH_id)
    highlightPlan(LYH_id)
    if (!LYH_link) return
    for (const LYH_route of Object.values(planRoutes.value)) {
      for (const LYH_pair of LYH_route.polylines) {
        const LYH_on = LYH_pair === LYH_link
        LYH_pair.outline.setOptions({strokeOpacity:LYH_on ? 1 : .15,zIndex:LYH_on ? 64 : 46})
        LYH_pair.core.setOptions({strokeOpacity:LYH_on ? 1 : .17,zIndex:LYH_on ? 65 : 47})
      }
    }
  }

  function resetHighlight() {
    for (const LYH_id of LYH_flows.keys()) LYH_stopFlow(LYH_id)
    highlightedPlanId.value = null
    for (const route of Object.values(planRoutes.value)) {
      route.polylines.forEach(pair => _applyPairStyle(pair, LYH_defaultStyle))
        if (LYH_atlas) route.polylines.forEach(LYH_pair => {
          LYH_pair.outline.setOptions({ zIndex: 49 })
          LYH_pair.core.setOptions({ zIndex: 50 })
        })

      if (route.markers) {
        route.markers.forEach(m => {
          try {
            const el = m.getContent?.()
            if (typeof el === 'string') {
              const LYH_next = el.replace(/opacity:[0-9.]+/, 'opacity:1.0').replace('data-muted="true"', 'data-muted="false"')
              if (LYH_next !== el) m.setContent(LYH_next)
            }
          } catch { /* ignore */ }
        })
      }

      if (route.extraPolylines) {
        route.extraPolylines.forEach(p => {
          try { p.setOptions({ strokeOpacity: 0.35 }) } catch { /* ignore */ }
        })
      }

      // 🆕 Phase 9: 恢复酒店标记透明度
      _applyHotelMarkerOpacity(route, 1.0)
    }
  }

  // ── Phase 9: 酒店标记透明度 ──
  function _applyHotelMarkerOpacity(route, opacity) {
    if (!route.hotelMarkers?.length) return
    route.hotelMarkers.forEach(m => {
      try {
        const c = m.getContent?.()
        if (typeof c === 'string') {
          m.setContent(c.replace(/opacity:\s*[\d.]+/g, `opacity:${opacity}`))
        }
      } catch { /* ignore */ }
    })
  }

  // ── 清理全部 ──
  function clearAll() {
    for (const LYH_id of LYH_flows.keys()) LYH_stopFlow(LYH_id)
    // 取消 / 清空：generation 前进 + 回收该轮全部自建图层（含在途未登记的）
    LYH_drawEpoch += 1
    LYH_invalidateGenerations()
    LYH_dropInflightLayers(null)
    for (const planId of Object.keys(planRoutes.value)) {
      _clearPlanLayers(planId)
    }
    planRoutes.value = {}
    highlightedPlanId.value = null
    _cleanupAllDriving()
  }

  // ── 清理单个方案的路线（换一换异常清理等场景）──
  function removePlanRoute(planId) {
    // 单套只失效自己的 generation，避免中断其他方案正在等待的转场请求。
    LYH_nextGeneration(planId)
    LYH_dropInflightLayers(planId)
    _clearPlanLayers(planId)
    const { [planId]: _removed, ...rest } = planRoutes.value
    planRoutes.value = rest
    if (highlightedPlanId.value === planId) {
      highlightedPlanId.value = null
    }
    const map = getMap()
    if (map) _fitAllRoutes(map)
  }

  // ── 公开 API ──
  async function LYH_measureDays(LYH_days, LYH_alive) {
    await _ensureAMap()
    const LYH_results = []
    for (const LYH_day of LYH_days) {
      if (!LYH_alive()) break
      const LYH_minutes = []
      const LYH_parts = await _driveSegmentPath(LYH_day.activities,LYH_minutes)
      LYH_results.push({day:LYH_day.day,waypoints:LYH_day.activities,LYH_minutes,LYH_parts})
    }
    return LYH_results
  }
  return {
    LYH_progress:LYH_cache.progress,
    LYH_overview() { const LYH_map = getMap(); if (LYH_map) _fitAllRoutes(LYH_map) },
    LYH_measureDays,
    planRoutes,
    highlightedPlanId,
    loading,
    hasCongestion,
    addPlanRoute,
    highlightPlan,
    resetHighlight,
    LYH_focusTransfer,
    clearAll,
    removePlanRoute,
    PLAN_COLORS,
    // Phase 5: 双线系统 + AMap.Driving
    drawCoreLine,
    drawServiceLine,
    drawMicroStopMarkers,
    drawRouteWithDriving,
    // Phase 8: 必经节点连接
    drawMandatoryNodeConnections,
    findNearestPointOnPath,
  }
}
