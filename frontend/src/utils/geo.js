/**
 * geo.js — 地理计算工具函数
 *
 * 潮汕区域判定（覆盖：汕头、潮州、揭阳、汕尾全境，含南澳岛）
 */

/** 潮汕区域边界（经纬度矩形） */
export const CHAOSHAN_BOUNDS = {
  minLng: 115.1,
  maxLng: 117.5,
  minLat: 22.4,
  maxLat: 24.2,
}

/**
 * 判断坐标是否在潮汕区域内。
 * @param {number} lng — 经度
 * @param {number} lat — 纬度
 * @returns {boolean}
 */
export function isInChaoshanRegion(lng, lat) {
  return (
    lng >= CHAOSHAN_BOUNDS.minLng &&
    lng <= CHAOSHAN_BOUNDS.maxLng &&
    lat >= CHAOSHAN_BOUNDS.minLat &&
    lat <= CHAOSHAN_BOUNDS.maxLat
  )
}

/**
 * Haversine 距离（公里），用于未来可能的距离排序。
 * @param {number} lng1
 * @param {number} lat1
 * @param {number} lng2
 * @param {number} lat2
 * @returns {number} 距离（km）
 */
export function haversineDistance(lng1, lat1, lng2, lat2) {
  const R = 6371 // 地球半径 (km)
  const dLat = ((lat2 - lat1) * Math.PI) / 180
  const dLng = ((lng2 - lng1) * Math.PI) / 180
  const a =
    Math.sin(dLat / 2) * Math.sin(dLat / 2) +
    Math.cos((lat1 * Math.PI) / 180) *
      Math.cos((lat2 * Math.PI) / 180) *
      Math.sin(dLng / 2) *
      Math.sin(dLng / 2)
  const c = 2 * Math.atan2(Math.sqrt(a), Math.sqrt(1 - a))
  return R * c
}
