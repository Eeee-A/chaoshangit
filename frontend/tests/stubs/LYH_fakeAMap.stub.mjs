/**
 * 受控 AMap 替身（Node 端）：记录当前挂载到地图上的 polyline / marker，
 * 并支持把 Driving 回调挂起后手动释放，用于复现 RP-003 D-01 的并发与迟到场景。
 */
export function LYH_createFakeAMap() {
  const LYH_active = { polylines: new Map(), markers: new Map() }
  const LYH_state = {
    held: [],
    holdAll: false,
    drivingCalls: 0,
    /** 当前挂载在地图上的 polyline（按 id 登记，兼容 Vue 响应式代理） */
    get LYH_polylines() { return [...LYH_active.polylines.values()] },
    get LYH_markers() { return [...LYH_active.markers.values()] },
  }
  let LYH_seq = 0

  // 注意：图层对象可能被 Vue 响应式代理包裹，因此按 id 登记而不是按引用比较
  const LYH_track = (LYH_bucket, LYH_overlay, LYH_map) => {
    if (LYH_map) {
      if (!LYH_overlay.__onMap) {
        LYH_overlay.__onMap = true
        LYH_bucket.set(LYH_overlay.id, LYH_overlay)
      }
    } else if (LYH_overlay.__onMap) {
      LYH_overlay.__onMap = false
      LYH_bucket.delete(LYH_overlay.id)
    }
  }

  class LYH_LngLat {
    constructor(LYH_lng, LYH_lat) { this.lng = LYH_lng; this.lat = LYH_lat }
    getLng() { return this.lng }
    getLat() { return this.lat }
  }

  class LYH_Pixel {
    constructor(LYH_x, LYH_y) { this.x = LYH_x; this.y = LYH_y }
  }

  class LYH_Polyline {
    constructor(LYH_opts = {}) {
      LYH_seq += 1
      this.id = `p-${LYH_seq}`
      this.path = LYH_opts.path || []
      this.color = LYH_opts.strokeColor
      this.weight = LYH_opts.strokeWeight
      this.__onMap = false
    }
    setMap(LYH_map) { LYH_track(LYH_active.polylines, this, LYH_map) }
    setOptions(LYH_opts) { Object.assign(this, LYH_opts) }
    setPath(LYH_path) { this.path = LYH_path }
    getPath() {
      return this.path.map(LYH_point => (Array.isArray(LYH_point) ? new LYH_LngLat(LYH_point[0], LYH_point[1]) : LYH_point))
    }
  }

  class LYH_Marker {
    constructor(LYH_opts = {}) {
      LYH_seq += 1
      this.id = `m-${LYH_seq}`
      this.position = LYH_opts.position
      this.content = LYH_opts.content
      this.__onMap = false
    }
    setMap(LYH_map) { LYH_track(LYH_active.markers, this, LYH_map) }
    setContent() {}
    setOffset() {}
    getPosition() { return this.position }
    on() {}
    remove() { this.setMap(null) }
  }

  class LYH_InfoWindow {
    open() {}
    close() {}
  }

  class LYH_Geocoder {
    getLocation(LYH_name, LYH_cb) {
      void LYH_name
      LYH_cb('complete', { info: 'OK', geocodes: [{ location: new LYH_LngLat(116.64, 23.66) }] })
    }
  }

  class LYH_Driving {
    constructor() { this.cleared = false }
    clear() { this.cleared = true }
    search(LYH_origin, LYH_destination, LYH_third, LYH_fourth) {
      const LYH_cb = typeof LYH_third === 'function' ? LYH_third : LYH_fourth
      LYH_state.drivingCalls += 1
      const LYH_from = { lng: LYH_origin.getLng(), lat: LYH_origin.getLat() }
      const LYH_to = { lng: LYH_destination.getLng(), lat: LYH_destination.getLat() }
      const LYH_invoke = () => {
        LYH_cb('complete', {
          routes: [{ steps: [{ path: [new LYH_LngLat(LYH_from.lng, LYH_from.lat), new LYH_LngLat(LYH_to.lng, LYH_to.lat)] }] }],
        })
      }
      if (LYH_state.holdAll) LYH_state.held.push(LYH_invoke)
      else setTimeout(LYH_invoke, 0)
    }
  }

  const LYH_AMap = {
    Polyline: LYH_Polyline,
    Marker: LYH_Marker,
    InfoWindow: LYH_InfoWindow,
    Geocoder: LYH_Geocoder,
    Driving: LYH_Driving,
    LngLat: LYH_LngLat,
    Pixel: LYH_Pixel,
    DrivingPolicy: { LEAST_TIME: 0 },
    plugin(LYH_names, LYH_cb) {
      void LYH_names
      setTimeout(() => LYH_cb && LYH_cb(), 0)
    },
  }

  const LYH_map = {
    id: 'map-1',
    add() {},
    remove() {},
    setFitView() {},
    getZoom() { return 11 },
    setZoom() {},
    setCenter() {},
    getCenter() { return [116.64, 23.66] },
  }

  return {
    AMap: LYH_AMap,
    map: LYH_map,
    state: LYH_state,
    /** 释放全部挂起的 Driving 回调，返回释放数量。 */
    LYH_release() {
      const LYH_list = LYH_state.held.splice(0)
      LYH_list.forEach(LYH_fn => LYH_fn())
      return LYH_list.length
    },
    /** 清空地图上所有图层（用例之间复位）。 */
    LYH_reset() {
      for (const LYH_overlay of [...LYH_active.polylines.values()]) LYH_overlay.setMap(null)
      for (const LYH_overlay of [...LYH_active.markers.values()]) LYH_overlay.setMap(null)
      LYH_active.polylines.clear()
      LYH_active.markers.clear()
      LYH_state.held.length = 0
      LYH_state.holdAll = false
      LYH_state.drivingCalls = 0
    },
  }
}
