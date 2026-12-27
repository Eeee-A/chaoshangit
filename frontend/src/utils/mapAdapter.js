/**
 * mapAdapter.js — plan 数据 → MapContainer props 转换器
 *
 * 坐标约定：AMap 原生 [lng, lat] 顺序
 * enrichment 中的 {lat, lng} 字段直接映射为 marker {lng, lat}
 *
 * 每个 marker 携带 minZoom（缩放阈值）和 detail（悬浮详情字段），
 * 供 MapContainer 实现缩放渐进式展示 + 悬浮 infoWindow。
 */

// ── 缩放阈值常量 ──
export const ZOOM_THRESHOLDS = {
  transport: 0,    // waypoint 始终可见
  weather: 11,
  food: 11,
  heritage: 13,
  hotel: 13,
  interest: 15,    // 兴趣点
}

// ── 内部 helper：key 规范化（兼容 route_ 前缀旧数据） ──
function getEnrichmentArray(enrichment, baseKey) {
  if (!enrichment) return []
  // 1. 短 key（标准化格式）
  if (Array.isArray(enrichment[baseKey])) return enrichment[baseKey]
  // 2. route_ 前缀（旧数据兼容）
  const routeKey = 'route_' + baseKey
  if (Array.isArray(enrichment[routeKey])) return enrichment[routeKey]
  // 3. 单复数 fallback
  const singular = baseKey.replace(/s$/, '')
  if (Array.isArray(enrichment[singular])) return enrichment[singular]
  if (Array.isArray(enrichment['route_' + singular])) return enrichment['route_' + singular]
  return []
}

// ── 坐标安全转换 ──
function toLngLatArray(coords) {
  if (!coords?.length) return []
  // 自动检测：纬度范围 -90~90，经度范围 -180~180
  // 如果 coords[0][0] > 90，说明已经是 [lng, lat]，直接返回
  if (Math.abs(coords[0][0]) > 90) return coords
  // 否则是 [lat, lng]，需要翻转
  return coords.map(([a, b]) => [b, a])
}

// ── 中心计算 ──
function computeCenter(waypoints) {
  if (!waypoints?.length) return [116.68, 23.35]  // 默认：汕头
  const n = waypoints.length
  return [
    waypoints.reduce((s, w) => s + w.lng, 0) / n,
    waypoints.reduce((s, w) => s + w.lat, 0) / n,
  ]
}

// ── Marker 工厂 ──
const T = { WAYPOINT: 'transport', WEATHER: 'weather', FOOD: 'food', HERITAGE: 'heritage', HOTEL: 'hotel' }

function mk(lat, lng, type, opts) {
  if (lat == null || lng == null) return null
  const minZoom = ZOOM_THRESHOLDS[type] ?? 0
  return { lng, lat, type, minZoom, ...opts }
}

// ── 公开 API ──

export function planToMapData(plan, opts = {}) {
  const { maxPerType = 10 } = opts
  const geo = plan?.route_geo
  const enr = plan?.enrichment
  const waypoints = geo?.waypoints || []

  const markers = [
    ...waypointsToMarkers(waypoints),
    ...enrichmentToMarkers(enr, maxPerType),
  ].filter(Boolean)

  return {
    center: computeCenter(waypoints),
    markers,
    routeLine: toLngLatArray(geo?.route_line || []),
    heatmapData: [],
  }
}

export function waypointsToMarkers(waypoints) {
  return waypoints.map((wp, i) => mk(wp.lat, wp.lng, T.WAYPOINT, {
    title: wp.name,
    subtitle: `第${i + 1}站`,
    detail: {
      label: '途经点',
      fields: [
        { key: '名称', val: wp.name },
        { key: '序号', val: `第${i + 1}站` },
      ],
    },
  }))
}

export function enrichmentToMarkers(enrichment, maxPerType = 10) {
  const markers = []

  // ── 天气 ──
  getEnrichmentArray(enrichment, 'weather').slice(0, maxPerType).forEach(w => {
    if (w.lat == null || w.lng == null) return
    markers.push(mk(w.lat, w.lng, T.WEATHER, {
      title: `${w.city || w.name || ''} ${w.temperature ?? ''}℃`,
      subtitle: w.weather_desc || '',
      temp: w.temperature != null ? `${w.temperature}℃` : '',
      detail: {
        label: '天气',
        fields: [
          { key: '城市', val: w.city || w.name || '—' },
          { key: '温度', val: w.temperature != null ? `${w.temperature}℃` : '—' },
          { key: '天气', val: w.weather_desc || '—' },
          { key: '湿度', val: w.humidity != null ? `${w.humidity}%` : '—' },
          { key: '风力', val: w.wind_level != null ? `${w.wind_level}级` : '—' },
        ].filter(f => f.val && f.val !== '—'),
      },
    }))
  })

  // ── 美食 ──
  getEnrichmentArray(enrichment, 'foods').slice(0, maxPerType).forEach(f => {
    markers.push(mk(f.lat, f.lng, T.FOOD, {
      title: f.name,
      subtitle: f.distance_km != null ? `${f.distance_km.toFixed(1)}km · ${f.price_range || ''}` : '',
      detail: {
        label: '美食',
        fields: [
          { key: '名称', val: f.name },
          { key: '类型', val: f.type || '—' },
          { key: '距离', val: f.distance_km != null ? `${f.distance_km.toFixed(1)}km` : '—' },
          { key: '价格', val: f.price_range || '—' },
        ],
      },
    }))
  })

  // ── 非遗 ──
  getEnrichmentArray(enrichment, 'heritages').slice(0, maxPerType).forEach(h => {
    markers.push(mk(h.lat, h.lng, T.HERITAGE, {
      title: h.name,
      subtitle: h.distance_km != null ? `${h.distance_km.toFixed(1)}km · ${h.category || ''}` : '',
      detail: {
        label: '非遗',
        fields: [
          { key: '名称', val: h.name },
          { key: '类别', val: h.category || '—' },
          { key: '类型', val: h.type || '—' },
          { key: '距离', val: h.distance_km != null ? `${h.distance_km.toFixed(1)}km` : '—' },
        ],
      },
    }))
  })

  // ── 酒店 ──
  getEnrichmentArray(enrichment, 'hotels').slice(0, maxPerType).forEach(h => {
    markers.push(mk(h.lat, h.lng, T.HOTEL, {
      title: h.name,
      subtitle: `${'★'.repeat(h.stars || 0)} ¥${h.price_min ?? '—'}/晚`,
      detail: {
        label: '酒店',
        fields: [
          { key: '名称', val: h.name },
          { key: '星级', val: '★'.repeat(h.stars || 0) || '—' },
          { key: '价格', val: h.price_min != null ? `¥${h.price_min}~${h.price_max || '—'}/晚` : '—' },
          { key: '距离', val: h.distance_km != null ? `${h.distance_km.toFixed(1)}km` : '—' },
        ],
      },
    }))
  })

  return markers.filter(Boolean)
}

export function crowdToHeatmap(crowdItems) {
  // DEPRECATED: 人流功能已删除，保留空函数以兼容旧引用
  return []
}

// ─────────────────────────────────────────────
//  路线途经点提取（Phase 7 — 地图路线可视化）
// ─────────────────────────────────────────────

// 潮汕四市合理坐标范围（前端兜底过滤）
const CHAOSHAN_LAT_MIN = 22.4, CHAOSHAN_LAT_MAX = 24.2
const CHAOSHAN_LNG_MIN = 115.1, CHAOSHAN_LNG_MAX = 117.5

/**
 * 校验坐标是否在潮汕合理范围内（前端兜底过滤，异常坐标直接丢弃）。
 * @param {number} lat
 * @param {number} lng
 * @returns {boolean}
 */
function isValidChaoshanCoord(lat, lng) {
  if (lat == null || lng == null) return false
  if (typeof lat !== 'number' || typeof lng !== 'number') return false
  if (isNaN(lat) || isNaN(lng)) return false
  return lat >= CHAOSHAN_LAT_MIN && lat <= CHAOSHAN_LAT_MAX &&
         lng >= CHAOSHAN_LNG_MIN && lng <= CHAOSHAN_LNG_MAX
}

/**
 * 从 plan 中提取 AMap.Driving 所需的途经点坐标。
 * 顺序：从 plan.days[].activities[] 按时间排列提取所有有坐标的 activity，
 *       优先使用 route_geo.waypoints，fallback 到 days 中的 activities。
 * 坐标超出潮汕合理范围的节点会被丢弃。
 *
 * @param {Object} plan — enriched trip plan
 * @returns {Array<{lng: number, lat: number, name: string}>}
 */
export function extractPlanWaypoints(plan) {
  // 优先：route_geo.waypoints（后端已整理好顺序和坐标）
  const geoWaypoints = plan?.route_geo?.waypoints
  if (geoWaypoints && geoWaypoints.length >= 2) {
    const filtered = []
    for (const wp of geoWaypoints) {
      if (isValidChaoshanCoord(wp.lat, wp.lng)) {
        filtered.push({
          lng: wp.lng,
          lat: wp.lat,
          name: wp.name || '',
        })
      } else {
        console.warn(`[mapAdapter] Filtered invalid waypoint: "${wp.name}" (${wp.lat}, ${wp.lng})`)
      }
    }
    return filtered
  }

  // Fallback：从 days[].activities[] 中按时间提取
  const days = plan?.days || []
  const waypoints = []
  for (const day of days) {
    const activities = day.activities || []
    for (const act of activities) {
      if (isValidChaoshanCoord(act.lat, act.lng)) {
        waypoints.push({
          lng: act.lng,
          lat: act.lat,
          name: act.name || '',
        })
      }
    }
  }
  return waypoints
}

// ── Phase 5: 提取微节点（micro_stops）──
export function extractPlanMicroStops(plan) {
  const days = plan?.days || []
  const microStops = []
  for (const day of days) {
    const activities = day.activities || []
    for (const act of activities) {
      const msList = act.micro_stops || []
      for (const ms of msList) {
        if (ms.lat != null && ms.lng != null) {
          microStops.push({
            lng: ms.lng,
            lat: ms.lat,
            name: ms.name || '',
            distance_km: ms.distance_km,
            type: ms.type || 'micro',
          })
        }
      }
    }
  }
  return microStops
}

// ── Phase 5: 提取服务附着点（food/hotel/transport 类型 activity）──
export function extractPlanServicePoints(plan) {
  const days = plan?.days || []
  const servicePoints = []
  for (const day of days) {
    const activities = day.activities || []
    for (const act of activities) {
      const actType = act.type || ''
      if (['food', 'hotel', 'transport'].includes(actType)) {
        if (act.lat != null && act.lng != null) {
          servicePoints.push({
            lng: act.lng,
            lat: act.lat,
            name: act.name || '',
            type: actType,
          })
        }
      }
    }
  }
  return servicePoints
}

// ── Phase 8: 提取每日活动节点（回退路线节点）──

/**
 * 从 AI 每日行程中提取有坐标的活动作为回退路线节点。
 * 当用户没有激活足够多的必经节点（≤1个）时使用。
 * 优先提取景点(scenery)、住宿(hotel)、美食(food)类型。
 *
 * @param {Object} plan — enriched trip plan
 * @returns {Array<{lng: number, lat: number, name: string, type: string, day: number, priority: boolean}>}
 */
export function extractDailyActivityNodes(plan) {
  const days = plan?.days || []
  const nodes = []
  const priorityTypes = ['scenery', 'food', 'hotel']
  for (const day of days) {
    for (const act of (day.activities || [])) {
      if (act.lat != null && act.lng != null) {
        nodes.push({
          lng: act.lng,
          lat: act.lat,
          name: act.name || '',
          type: act.type || '',
          day: day.day,
          priority: priorityTypes.includes(act.type),
        })
      }
    }
  }
  // 排序：优先节点（景点/美食/住宿）在前
  nodes.sort((a, b) => (b.priority ? 1 : 0) - (a.priority ? 1 : 0))
  return nodes
}

// ── Phase 10: 按天提取活动段（用于按天分段路线绘制）──

/**
 * 从 plan.days 中提取按天分组的 activities，每条 activity 必须有 lat/lng。
 * 不再按 type 区分景点/美食/住宿——所有活动都纳入主路线。
 *
 * @param {Object} plan
 * @returns {Array<{day: number, title: string, activities: Array<{lng, lat, name, type}>}>}
 */
export function extractPlanDaySegments(plan) {
  return (plan?.days || []).map(day => ({
    day: day.day,
    title: day.title || `Day ${day.day}`,
    activities: (day.activities || []).filter(a => a.lat != null && a.lng != null),
  })).filter(d => d.activities.length >= 1)
}

// ── Phase 9: 提取推荐住宿用于地图标记 ──

/**
 * 从 plan 中提取推荐住宿并补全坐标，返回可用于地图标记的酒店列表。
 *
 * 坐标补全优先级:
 *  1. plan.hotels[] 里直接有 lat/lng → 直接用（后端修复后）
 *  2. 按名称模糊匹配 plan.days[].activities[] 中 type='hotel' 的坐标
 *  3. 都匹配不到 → 跳过该酒店（无法在地图上显示）
 *
 * @param {Object} plan — 完整的行程方案
 * @returns {Array<{name: string, stars: number, price: number, level: string, lat: number, lng: number, reason: string}>}
 */
export function extractHotelsForMap(plan) {
  if (!plan) return []

  // 建立 activity 坐标索引 — 按名称完全匹配 + 酒店名包含关系
  const activityCoords = new Map()
  for (const day of (plan.days || [])) {
    for (const act of (day.activities || [])) {
      if (act.type === 'hotel' && act.lat != null && act.lng != null) {
        activityCoords.set(act.name, { lat: act.lat, lng: act.lng })
      }
    }
  }

  const hotels = plan.hotels || []
  return hotels
    .filter(h => {
      if (h.lat != null && h.lng != null) return true
      // 尝试精确匹配
      if (activityCoords.has(h.name)) return true
      // 尝试包含匹配
      for (const [actName] of activityCoords) {
        if (actName.includes(h.name) || (h.name && h.name.includes(actName))) {
          return true
        }
      }
      return false
    })
    .map(h => {
      if (h.lat != null && h.lng != null) {
        return {
          name: h.name || '',
          stars: h.stars || 0,
          price: h.price || 0,
          level: h.level || 'comfort',
          lat: h.lat,
          lng: h.lng,
          reason: h.reason || '',
        }
      }
      // 查找匹配坐标
      let coords = activityCoords.get(h.name)
      if (!coords) {
        for (const [actName, c] of activityCoords) {
          if (actName.includes(h.name) || (h.name && h.name.includes(actName))) {
            coords = c
            break
          }
        }
      }
      return {
        name: h.name || '',
        stars: h.stars || 0,
        price: h.price || 0,
        level: h.level || 'comfort',
        lat: coords ? coords.lat : null,
        lng: coords ? coords.lng : null,
        reason: h.reason || '',
      }
    })
}

// ─────────────────────────────────────────────
//  平台数据 → Markers 转换器（新增 Phase 3.5）
// ─────────────────────────────────────────────
//  探索地图（首页/行程创建页默认 zoom=11）专用：
//  - 先过滤有坐标条目再截断，避免无坐标的 dish 挤占名额
//  - 显式 minZoom 低于默认 zoom，保证默认视野下全部可见
//    （行程图的渐进式 ZOOM_THRESHOLDS 不受影响）

const DISCOVERY_ZOOM = { food: 10, heritage: 10, hotel: 11 }

/** 过滤出有坐标的条目（latitude/longitude 字段） */
function withCoords(items) {
  return (items || []).filter(x => x.latitude != null && x.longitude != null)
}

/** 美食列表 → food markers */
export function foodsToMarkers(foods, maxCount = 60) {
  return withCoords(foods).slice(0, maxCount).map(f => {
    const lat = Number(f.latitude)
    const lng = Number(f.longitude)
    return mk(lat, lng, T.FOOD, {
      minZoom: DISCOVERY_ZOOM.food,
      title: f.name,
      subtitle: [f.category_name, f.price_range].filter(Boolean).join(' · '),
      detail: {
        label: '美食',
        fields: [
          { key: '名称', val: f.name },
          { key: '分类', val: f.category_name || '—' },
          { key: '价格', val: f.price_range || '—' },
          { key: '地址', val: f.address || '—' },
          { key: '热度', val: f.view_count != null ? `${f.view_count}次浏览` : '—' },
        ],
      },
    })
  })
}

/** 非遗项目列表 → heritage markers */
export function heritagesToMarkers(heritages, maxCount = 60) {
  return withCoords(heritages).slice(0, maxCount).map(h => {
    const lat = Number(h.latitude)
    const lng = Number(h.longitude)
    return mk(lat, lng, T.HERITAGE, {
      minZoom: DISCOVERY_ZOOM.heritage,
      title: h.name,
      subtitle: [h.category, h.type].filter(Boolean).join(' · '),
      detail: {
        label: '非遗',
        fields: [
          { key: '名称', val: h.name },
          { key: '级别', val: h.category || '—' },
          { key: '类型', val: h.type || '—' },
          { key: '传承人', val: h.inheritor || '—' },
          { key: '区域', val: h.region || '—' },
        ],
      },
    })
  })
}

/** 民俗活动列表 → heritage markers（用 🎭 标识区分） */
export function eventsToMarkers(events, maxCount = 60) {
  return withCoords(events).slice(0, maxCount).map(e => {
    const lat = Number(e.latitude)
    const lng = Number(e.longitude)
    const dateStr = e.event_date || ''
    return mk(lat, lng, T.HERITAGE, {
      minZoom: DISCOVERY_ZOOM.heritage,
      title: e.name,
      subtitle: [e.region, dateStr].filter(Boolean).join(' · '),
      icon: 'lantern',
      detail: {
        label: '民俗',
        fields: [
          { key: '名称', val: e.name },
          { key: '类型', val: e.event_type || '—' },
          { key: '区域', val: e.region || '—' },
          { key: '日期', val: dateStr || '—' },
          { key: '地址', val: e.address || '—' },
        ],
      },
    })
  })
}

/** 酒店列表 → hotel markers */
export function hotelsToMarkers(hotels, maxCount = 60) {
  return withCoords(hotels).slice(0, maxCount).map(h => {
    const lat = Number(h.latitude)
    const lng = Number(h.longitude)
    const priceStr = h.price_min != null
      ? `¥${h.price_min}~${h.price_max || '—'}/晚`
      : ''
    return mk(lat, lng, T.HOTEL, {
      minZoom: DISCOVERY_ZOOM.hotel,
      title: h.name,
      subtitle: [`${'★'.repeat(h.stars || 0)}`, priceStr].filter(Boolean).join(' '),
      detail: {
        label: '酒店',
        fields: [
          { key: '名称', val: h.name },
          { key: '星级', val: '★'.repeat(h.stars || 0) || '—' },
          { key: '价格', val: priceStr || '—' },
          { key: '区域', val: h.region || '—' },
          { key: '地址', val: h.address || '—' },
        ],
      },
    })
  })
}

/** 天气数据列表 → weather markers */
export function weatherToMarkers(weatherItems, maxCount = 10) {
  return weatherItems.slice(0, maxCount).map(w => {
    const lat = w.lat != null ? Number(w.lat) : null
    const lng = w.lng != null ? Number(w.lng) : null
    return mk(lat, lng, T.WEATHER, {
      title: `${w.city || w.region || ''} ${w.temperature ?? ''}℃`,
      subtitle: w.weather_desc || '',
      temp: w.temperature != null ? `${w.temperature}℃` : '',
      detail: {
        label: '天气',
        fields: [
          { key: '城市', val: w.city || w.region || '—' },
          { key: '温度', val: w.temperature != null ? `${w.temperature}℃` : '—' },
          { key: '天气', val: w.weather_desc || '—' },
          { key: '湿度', val: w.humidity != null ? `${w.humidity}%` : '—' },
          { key: '风力', val: w.wind_level != null ? `${w.wind_level}级` : '—' },
        ].filter(f => f.val && f.val !== '—'),
      },
    })
  })
}

/**
 * 编排器：将全部平台数据转换为 MapContainer props。
 * @param {Object}  data - { foods, heritages, events, hotels, weather }
 * @returns {{ center: [lng, lat], markers: Array, heatmapData: Array }}
 */
export function platformDataToMapData({ foods = [], heritages = [], events = [], hotels = [], weather = [] } = {}) {
  const markers = [
    ...foodsToMarkers(foods),
    ...heritagesToMarkers(heritages),
    ...eventsToMarkers(events),
    ...hotelsToMarkers(hotels),
    ...weatherToMarkers(weather),
  ].filter(Boolean)

  // 计算所有 marker 的几何中心，fallback 到汕头
  const valid = markers.filter(m => m.lat != null && m.lng != null)
  const center = valid.length > 0
    ? [
        valid.reduce((s, m) => s + m.lng, 0) / valid.length,
        valid.reduce((s, m) => s + m.lat, 0) / valid.length,
      ]
    : [116.68, 23.35]

  return { center, markers, heatmapData: [] }
}
