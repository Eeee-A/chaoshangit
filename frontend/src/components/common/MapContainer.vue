<template>
  <div class="map-wrapper" :class="{ 'atlas-overview': LYH_illustratedMap && currentZoom < 14, 'atlas-show-landmarks': LYH_illustratedMap && currentZoom >= 15 }" :style="{ height: height }">
    <!-- Key 未配置占位 -->
    <div v-if="!configured" class="map-placeholder">
      <el-icon :size="48"><MapLocation /></el-icon>
      <p>地图 Key 未配置</p>
      <span>请在 .env 中设置 VITE_AMAP_KEY</span>
    </div>

    <!-- 加载中 -->
    <div v-else-if="loading" class="map-placeholder">
      <el-icon :size="48" class="is-loading"><Loading /></el-icon>
      <p>地图加载中...</p>
    </div>

    <!-- 加载失败 -->
    <div v-else-if="loadError" class="map-placeholder">
      <el-icon :size="48"><WarningFilled /></el-icon>
      <p>地图加载失败</p>
      <span>{{ loadError }}</span>
      <el-button type="primary" size="small" @click="initMap">重试</el-button>
    </div>

    <!-- 地图容器 -->
    <div
      ref="mapContainer"
      class="map-container"
      :style="{ pointerEvents: interactive ? 'auto' : 'none' }"
    />

    <!-- Day 筛选栏（仅在有 routeLine 分段数据时显示） -->
    <div v-if="dayTabs.length > 1" class="map-day-tabs">
      <el-radio-group v-model="activeDayTab" size="small" @change="onDayChange">
        <el-radio-button :value="0">全部</el-radio-button>
        <el-radio-button v-for="d in dayTabs" :key="d" :value="d">
          第{{ d }}天
        </el-radio-button>
      </el-radio-group>
    </div>

    <!-- 图例 -->
    <div v-if="legendItems.length > 0" class="map-legend">
      <div v-for="item in legendItems" :key="item.type" class="legend-item">
        <span class="legend-dot" :style="{ background: item.color }" />
        <span>{{ item.label }}</span>
      </div>
    </div>

    <!-- 拥堵图例（仅在有拥堵段时显示） -->
    <div v-if="showCongestionLegend" class="map-congestion-legend">
      <div class="congestion-item">
        <span class="congestion-swatch" style="background:#FFD700" />
        <span>缓行</span>
      </div>
      <div class="congestion-item">
        <span class="congestion-swatch" style="background:#FF4444" />
        <span>拥堵</span>
      </div>
      <div class="congestion-item">
        <span class="congestion-swatch" style="background:#1A1A1A" />
        <span>严重</span>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, computed, watch, onMounted, onBeforeUnmount, nextTick } from 'vue'
import { WarningFilled, Loading, MapLocation } from '@element-plus/icons-vue'
import { loadAMap, isAMapConfigured } from '@/utils/loadAmap'
import { LYH_journeyMarkHtml } from '@/utils/journeyMarks'
import { ZOOM_THRESHOLDS } from '@/utils/mapAdapter'
import { LYH_layoutAtlas } from '@/utils/LYH_atlasLayout'
import { LYH_CHAOSHAN_LANDMARKS } from '@/utils/chaoshanLandmarks'

// ── Props ──
const props = defineProps({
  /** 地图中心点 [lng, lat] */
  center: { type: Array, default: () => [116.68, 23.35] },
  /** 缩放级别 */
  zoom: { type: Number, default: 11 },
  /** POI 标记点数组 */
  markers: { type: Array, default: () => [] },
  /** 路线坐标数组 [[lng, lat], ...] */
  routeLine: { type: Array, default: () => [] },
  LYH_archiveMap: Boolean,
  LYH_routeParts: { type: Array, default: () => [] },
  /** 分段路线 { day: number, coords: [[lng, lat], ...] }[] */
  routeSegments: { type: Array, default: () => [] },
  /** 热力图数据 [{lng, lat, count}, ...]（人流功能已删除，始终为空） */
  heatmapData: { type: Array, default: () => [] },
  /** 地图高度 */
  height: { type: String, default: '500px' },
  /** 是否允许交互 */
  interactive: { type: Boolean, default: true },
  /** 缩略模式（隐藏控件 + 小字号） */
  thumbnail: { type: Boolean, default: false },
  /** 是否启用缩放级别过滤 markers */
  enableZoomFilter: { type: Boolean, default: false },
  /** 是否启用 hover 弹出 infoWindow（桌面端） */
  enableHoverInfo: { type: Boolean, default: false },
  /** 热力图在缩放到此级别以上时才显示 */
  heatmapMinZoom: { type: Number, default: 14 },
  /** 是否显示实时交通图层 */
  showTraffic: { type: Boolean, default: false },
  /** 是否显示拥堵图例 */
  showCongestionLegend: { type: Boolean, default: false },
  LYH_paperMap: { type: Boolean, default: false },
  LYH_illustratedMap: { type: Boolean, default: false },
})

// ── Emits ──
const emit = defineEmits(['marker-click', 'ready'])

// ── State ──
const configured = isAMapConfigured()
const loading = ref(false)
const loadError = ref('')
const mapContainer = ref(null)
const activeDayTab = ref(0)

let AMapInstance = null
let map = null
let markerLayer = []   // 当前显示的 markers
let routePolyline = null
let heatmap = null
let infoWindow = null
let LYH_surfaceLayers = []
let LYH_surfaceRequest = 0
let LYH_routeAnimation = 0

const LYH_atlasStyleId = import.meta.env.VITE_LYH_JOURNEY_AMAP_STYLE_ID?.trim()
const LYH_atlasStyle = /^[a-f0-9]{32}$/i.test(LYH_atlasStyleId || '')
  ? 'amap://styles/' + LYH_atlasStyleId
  : 'amap://styles/whitesmoke'

let LYH_disposeAtlas
function LYH_mountLandmarkArt(LYH_map, LYH_AMap) {
  const LYH_portraits = {
    '广济桥': 'M3 45h114M7 49h34m38 0h34M12 45V30h20v15m56 0V30h20v15M5 28q9 1 17-12 8 13 17 12l-4 3H9zM81 28q9 1 17-12 8 13 17 12l-4 3H85zM19 21h6m70 0h6M17 49v9h10v-9m66 0v9h10v-9M42 48l4 5h5l3-5m0 0 4 5h5l3-5m0 0 4 5h5l3-5M5 61q8-4 16 0t16 0 16 0 16 0 16 0 16 0 14 0',
    '汕头骑楼': 'M4 62h112M9 62V22h34v40m0-40V12q17-12 34 0v50m0-40h34v40M6 39h108M6 19h34m40 0h34M48 18h24M15 62V52a11 11 0 0 1 22 0v10m12 0V52a11 11 0 0 1 22 0v10m12 0V52a11 11 0 0 1 22 0v10M18 27v7m14-7v7m22-11v11m12-11v11m22-7v7m14-7v7',
    '小公园中山纪念亭': 'M60 5v7M33 22q14 0 27-10 13 10 27 10l-6 4H39zM40 26l-19 9 10 4h58l10-4-19-9M34 40v18m11-18v18m30-18v18m11-18v18M27 58h66l5 5H22zM46 35l8-9m20 9-8-9M51 43h18v8H51z',
    '揭阳楼': 'M5 61h110M14 61V46h92v15M50 61v-5a10 10 0 0 1 20 0v5M21 46V35h78v11M11 32q12 4 25-8h48q13 12 25 8l-7 4H18zM38 24v-8h44v8M26 13q12 4 23-7h22q11 11 23 7l-6 4H32zM34 37v9m14-9v9m24-9v9m14-9v9',
    '长山尾灯塔': 'M10 61h100M46 58l6-30h16l6 30zM48 28h24v-5H48zM53 23V13h14v10M49 13l11-8 11 8zM60 5V2M50 39h20M48 47h24M56 58v-6h8v6M14 46q7-5 14 0t14 0m37 0q7-5 14 0t14 0',
  }
  const LYH_landmarkSvg = {
    temple: '<svg viewBox="0 0 120 72" aria-hidden="true"><g fill="none" stroke="currentColor" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round"><path d="M10 61h100M18 61V31l42-20 42 20v30M25 31h70M30 61V39h14v22m16 0V39h20v22m22 0V39h14v22M45 24h30"/><path d="M53 21h14l-3-7h-8z"/></g></svg>',
    bridge: '<svg viewBox="0 0 120 72" aria-hidden="true"><g fill="none" stroke="currentColor" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round"><path d="M8 50c17-22 31-22 52 0 20 20 35 19 52 0M8 55h104M18 55v8m18-8v8m48-8v8m18-8v8"/><path d="M29 35c8-8 17-8 25 0m13 0c8-8 17-8 25 0"/></g></svg>',
    gate: '<svg viewBox="0 0 120 72" aria-hidden="true"><g fill="none" stroke="currentColor" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round"><path d="M15 61V29l12-10h66l12 10v32M15 29h90M27 61V36h18v25m30 0V36h18v25M53 61V39h14v22M25 19h70M48 19v-6h24v6"/><path d="M10 61h100"/></g></svg>',
    mountain: '<svg viewBox="0 0 120 72" aria-hidden="true"><g fill="none" stroke="currentColor" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round"><path d="M8 60 37 25l13 16 13-22 49 41M8 60h104M34 29l6 7m22-13 7 9"/></g></svg>',
    park: '<svg viewBox="0 0 120 72" aria-hidden="true"><g fill="none" stroke="currentColor" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round"><path d="M10 61h100M24 61V39m72 22V39M15 39h90M24 39c0-13 11-22 23-22s23 9 23 22m-46 0c0-8 7-14 15-14s15 6 15 14"/><path d="M57 61V45m-7 0h14"/></g></svg>',
    courtyard: '<svg viewBox="0 0 120 72" aria-hidden="true"><g fill="none" stroke="currentColor" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round"><path d="M14 61V27l46-16 46 16v34M14 27h92M23 61V38h18v23m18 0V38h22v23m18 0V38h18v23M10 61h100"/><path d="M51 27h18M54 22h12"/></g></svg>',
    qilou: '<svg viewBox="0 0 120 72" aria-hidden="true"><g fill="none" stroke="currentColor" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round"><path d="M12 61V26l16-12h64l16 12v35M12 26h96M20 61V35h16v26m12 0V35h24v26m12 0V35h16v26M9 61h102M30 14v12m20-12v12m20-12v12m20-12v12"/><path d="M26 44h5m25 0h5m25 0h5"/></g></svg>',
    academy: '<svg viewBox="0 0 120 72" aria-hidden="true"><g fill="none" stroke="currentColor" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round"><path d="M10 61h100M18 61V30l42-18 42 18v31M24 32h72M29 61V39h12v22m19 0V39h12v22m19 0V39h12v22M44 25h32"/><path d="M49 18h22l-4-7H53z"/></g></svg>',
    seaside: '<svg viewBox="0 0 120 72" aria-hidden="true"><g fill="none" stroke="currentColor" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round"><path d="M8 57c12-9 20-9 32 0s20 9 32 0 20-9 40 0M8 64c12-8 20-8 32 0s20 8 32 0 20-8 40 0"/><path d="M54 49c4-14 7-24 16-34m-7 18 11-5m-15 12 13-4"/><path d="M75 16c8-5 18-4 25 2-8 3-16 3-25-2Z"/></g></svg>',
    courtyard: '<svg viewBox="0 0 120 72" aria-hidden="true"><g fill="none" stroke="currentColor" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round"><path d="M14 61V27l46-16 46 16v34M14 27h92M23 61V38h18v23m18 0V38h22v23m18 0V38h18v23M10 61h100"/><path d="M51 27h18M54 22h12"/></g></svg>',
    island: '<svg viewBox="0 0 120 72" aria-hidden="true"><g fill="none" stroke="currentColor" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round"><path d="M12 54c12-8 27-12 43-8 12 3 25 1 53 8-11 8-28 11-47 8-19-3-35-1-49-8Z"/><path d="M43 45c5-14 13-20 25-21 8 0 14 3 20 9M61 25v-8m-7 9-5-6m13 5 6-6"/></g></svg>',
    tower: '<svg viewBox="0 0 120 72" aria-hidden="true"><g fill="none" stroke="currentColor" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round"><path d="M42 61h36M48 61V25h24v36M44 25h32l-6-7H50zM50 18h20l-5-7H55zM60 11V5m-7 56V43h14v18"/></g></svg>',
    mountain: '<svg viewBox="0 0 120 72" aria-hidden="true"><g fill="none" stroke="currentColor" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round"><path d="M8 61 38 23l16 19 12-15 46 34M8 61h104M38 23l7 9 8-5"/><path d="M25 61c7-7 13-8 19 0m34 0c6-8 13-8 20 0"/></g></svg>',
    park: '<svg viewBox="0 0 120 72" aria-hidden="true"><g fill="none" stroke="currentColor" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round"><path d="M12 61h96M24 61V38m0 0c-9-10 4-20 11-10 1-15 17-15 17-1 9-10 20 2 12 11 10-3 17 10 7 16M43 61V49m16 12V45m15 16V46"/><path d="M17 61c12-5 21-5 33 0s21 5 33 0 16-5 20 0"/></g></svg>',
    museum: '<svg viewBox="0 0 120 72" aria-hidden="true"><g fill="none" stroke="currentColor" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round"><path d="M10 61h100M17 61V31h86v30M12 31h96L60 12 12 31ZM28 61V40m16 21V40m16 21V40m16 21V40m16 21V40"/><path d="M56 20h8"/></g></svg>',
  }
  // 潮汕代表性地标，坐标来自现有目录与页面验收样板。
  const LYH_places = [
    { name: '开元寺', kind: 'temple', position: [116.648963, 23.663056], inkOffset: [-8, -12], minZoom: 15 },
    { name: '广济桥', kind: 'bridge', position: [116.652732, 23.662858], inkOffset: [32, 1], minZoom: 15 },
    { name: '汕头骑楼', kind: 'qilou', position: [116.6822, 23.3541], inkOffset: [0, -4], minZoom: 11.5 },
    { name: '陈慈黉故居', kind: 'courtyard', position: [116.7700, 23.4700], inkOffset: [0, -4], minZoom: 11.5 },
    { name: '揭阳学宫', kind: 'academy', position: [116.3650, 23.5500], inkOffset: [0, -4], minZoom: 11.5 },
    { name: '红海湾', kind: 'seaside', position: [115.5500, 22.8000], inkOffset: [0, -4], minZoom: 10.8 },
    { name: '南澳岛', kind: 'island', position: [117.0300, 23.4400], inkOffset: [0, -4], minZoom: 10.8 },
  ]
  const LYH_catalogNames = new Set(LYH_places.map(LYH_place => LYH_place.name))
  for (const LYH_item of LYH_CHAOSHAN_LANDMARKS) {
    if (LYH_catalogNames.has(LYH_item.name)) continue
    LYH_catalogNames.add(LYH_item.name)
    const LYH_position = LYH_item.position || [LYH_item.lng, LYH_item.lat]
    if (!LYH_position?.[0] || !LYH_position?.[1]) continue
    const LYH_minZoom = ['seaside', 'island', 'mountain'].includes(LYH_item.kind)
      ? 11.5
      : LYH_item.kind === 'park' ? 13.5 : 13
    LYH_places.push({
      name: LYH_item.name,
      kind: LYH_item.kind,
      position: LYH_position,
      inkOffset: [0, -3],
      minZoom: LYH_minZoom,
      catalog: true,
      regional: LYH_item.regional === true,
    })
  }
  if (props.LYH_illustratedMap) {
    LYH_places.push({ name: '广济门城楼', kind: 'gate', position: [116.652241, 23.662959], inkOffset: [-23, -21], minZoom: 15.5 })
  }
  function LYH_create(LYH_place, LYH_rank, LYH_order) {
    const LYH_art = document.createElement('span')
    LYH_art.className = 'journey-landmark journey-landmark--' + LYH_place.kind
    LYH_art.setAttribute('aria-hidden', 'true')
    if (props.LYH_illustratedMap) LYH_art.classList.add('atlas-landmark')
    const LYH_ink = document.createElement('i')
    const LYH_title = document.createElement('span')
    const LYH_portrait = LYH_portraits[LYH_place.name]
    if (LYH_portrait) LYH_art.classList.add('atlas-portrait')
    const LYH_svg = LYH_portrait ? '<svg viewBox="0 0 120 72" aria-hidden="true"><path fill="#fff8e9" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" d="' + LYH_portrait + '"/></svg>' : LYH_landmarkSvg[LYH_place.kind] || LYH_landmarkSvg.courtyard
    if (props.LYH_illustratedMap && LYH_svg) {
      LYH_art.classList.add('atlas-landmark--drawn')
      LYH_ink.innerHTML = LYH_svg
    }
    if (LYH_place.catalog) LYH_art.classList.add('atlas-landmark--catalog')
    if (LYH_place.regional) LYH_art.classList.add('atlas-landmark--regional')
    LYH_title.textContent = LYH_place.name
    LYH_art.append(LYH_ink, LYH_title)
    if (props.LYH_illustratedMap) {
      LYH_art.dataset.rank = LYH_rank
      LYH_art.dataset.order = LYH_order
      LYH_art.classList.add('atlas-crowded')
    }
    return new LYH_AMap.Marker({
      position: LYH_place.position,
      anchor: 'bottom-center',
      offset: new LYH_AMap.Pixel(...(props.LYH_illustratedMap ? LYH_place.inkOffset : [0, -20])),
      content: LYH_art,
      zooms: [props.LYH_illustratedMap ? (LYH_portrait ? 10 : LYH_place.catalog ? Math.max(14, LYH_place.minZoom) : LYH_place.minZoom) : 15, !props.LYH_illustratedMap && LYH_place.regional ? 13.8 : 20],
      clickable: false,
      zIndex: 15,
    })
  }
  LYH_disposeAtlas?.()
  if (props.LYH_illustratedMap) {
    LYH_disposeAtlas = LYH_layoutAtlas(LYH_map, mapContainer.value, LYH_places, LYH_create, LYH_portraits)
  } else if (mapContainer.value.clientHeight > 200) {
    for (const LYH_place of LYH_places) {
      if (!LYH_place.catalog) LYH_map.add(LYH_create(LYH_place))
    }
  }
}

async function LYH_mountChaoshanSurface(LYH_map, LYH_AMap) {
  if (!props.LYH_illustratedMap || !LYH_AMap?.DistrictSearch) return
  LYH_clearSurface()
  const LYH_request = ++LYH_surfaceRequest
  try {
    await new Promise((LYH_resolve) => LYH_AMap.plugin('AMap.DistrictSearch', LYH_resolve))
    if (LYH_request !== LYH_surfaceRequest || !map) return
    const LYH_search = new LYH_AMap.DistrictSearch({ level: 'city', subdistrict: 0, extensions: 'all' })
    const LYH_regions = [
      { name: '汕头市', fill: '#d7e7df', stroke: '#759b8e' },
      { name: '潮州市', fill: '#eee0c7', stroke: '#b58d61' },
      { name: '揭阳市', fill: '#e3e1ef', stroke: '#8882a9' },
      { name: '汕尾市', fill: '#e5e0d2', stroke: '#9a8b70' },
    ]
    for (const LYH_region of LYH_regions) {
      await new Promise((LYH_done) => {
        LYH_search.search(LYH_region.name, (LYH_status, LYH_result) => {
          if (LYH_request !== LYH_surfaceRequest || LYH_status !== 'complete') return LYH_done()
          const LYH_district = LYH_result?.districtList?.[0]
          for (const LYH_boundary of LYH_district?.boundaries || []) {
            const LYH_polygon = new LYH_AMap.Polygon({
              path: LYH_boundary,
              fillColor: LYH_region.fill,
              fillOpacity: 0.16,
              strokeColor: LYH_region.stroke,
              strokeOpacity: 0.7,
              strokeWeight: 1.2,
              strokeStyle: 'solid',
              zIndex: 6,
            })
            LYH_polygon.setMap(LYH_map)
            LYH_surfaceLayers.push(LYH_polygon)
          }
          LYH_done()
        })
      })
    }
    if (LYH_request !== LYH_surfaceRequest || !map) return
    const LYH_hanjiang = new LYH_AMap.Polyline({
      path: [[116.730, 23.350], [116.710, 23.410], [116.690, 23.520], [116.670, 23.610], [116.653, 23.665], [116.640, 23.720]],
      strokeColor: '#73aebc',
      strokeOpacity: 0.30,
      strokeWeight: 18,
      lineJoin: 'round',
      lineCap: 'round',
      zIndex: 7,
    })
    LYH_hanjiang.setMap(LYH_map)
    LYH_surfaceLayers.push(LYH_hanjiang)
    const LYH_cityLabels = [
      { name: '汕头', position: [116.6822, 23.3541], color: '#145772' },
      { name: '潮州', position: [116.6390, 23.6640], color: '#9a572e' },
      { name: '揭阳', position: [116.3700, 23.5480], color: '#626c94' },
      { name: '汕尾', position: [115.3750, 22.7860], color: '#477b70' },
    ]
    for (const LYH_city of LYH_cityLabels) {
      const LYH_label = new LYH_AMap.Marker({
        position: LYH_city.position,
        anchor: 'center',
        content: `<span class="atlas-surface-label" style="--atlas-label-color:${LYH_city.color}">${LYH_city.name}</span>`,
        clickable: false,
        zIndex: 9,
      })
      LYH_label.setMap(LYH_map)
      LYH_surfaceLayers.push(LYH_label)
    }
  } catch {
    // 行政区服务不可用时保留高德底图和路线层，避免阻塞地图交互。
  }
}

function LYH_clearSurface() {
  LYH_surfaceRequest += 1
  for (const LYH_layer of LYH_surfaceLayers) {
    try { LYH_layer.setMap(null) } catch { /* ignore */ }
  }
  LYH_surfaceLayers = []
}

function LYH_animateStaticRoute(LYH_coords) {
  if (!routePolyline || !LYH_coords?.length || typeof routePolyline.setPath !== 'function') return
  const LYH_animation = ++LYH_routeAnimation
  if (typeof requestAnimationFrame !== 'function' || matchMedia('(prefers-reduced-motion: reduce)').matches) {
    routePolyline.setPath(LYH_coords)
    return
  }
  routePolyline.setPath([LYH_coords[0], LYH_coords[0]])
  const LYH_start = performance.now()
  const LYH_duration = Math.min(1250, Math.max(460, LYH_coords.length * 8))
  const LYH_step = (LYH_now) => {
    if (LYH_animation !== LYH_routeAnimation || !routePolyline) return
    const LYH_progress = Math.min(1, (LYH_now - LYH_start) / LYH_duration)
    const LYH_count = Math.max(2, Math.ceil(LYH_progress * LYH_coords.length))
    routePolyline.setPath(LYH_coords.slice(0, LYH_count))
    if (LYH_progress < 1) requestAnimationFrame(LYH_step)
  }
  requestAnimationFrame(LYH_step)
}
let trafficLayer = null

// ── Computed ──
const dayTabs = computed(() => {
  if (props.routeSegments.length > 0) {
    return props.routeSegments.map(s => s.day)
  }
  return []
})

// 当前地图缩放级别（由 zoomend 事件实时更新）
const currentZoom = ref(props.zoom)

// 根据 zoom 过滤 markers — 缩放渐进式展示的核心
const visibleMarkers = computed(() => {
  if (!props.enableZoomFilter) return props.markers
  const zoom = currentZoom.value
  return props.markers.filter(m => {
    const minZ = m.minZoom ?? ZOOM_THRESHOLDS[m.type] ?? 0
    return zoom >= minZ
  })
})

const legendItems = computed(() => {
  const types = new Set(visibleMarkers.value.map(m => m.type))
  const items = []
  const colorMap = {
    food: { color: '#E6A23C', label: '美食' },
    heritage: { color: '#F56C6C', label: '非遗' },
    hotel: { color: '#409EFF', label: '酒店' },
    weather: { color: '#67C23A', label: '天气' },
    interest: { color: '#909399', label: '兴趣点' },
    transport: { color: '#36CFC9', label: props.LYH_archiveMap ? '途经站点' : '交通' },
    default: { color: '#A0A0A0', label: '其他' },
  }
  for (const t of types) {
    items.push(colorMap[t] || { color: colorMap.default.color, label: t })
  }
  return items
})

// ── 初始化地图 ──
async function initMap() {
  if (!configured || !mapContainer.value) return

  loading.value = true
  loadError.value = ''

  try {
    AMapInstance = await loadAMap()
    const [lng, lat] = props.center

    map = new AMapInstance.Map(mapContainer.value, {
      center: [lng, lat],
      zoom: props.zoom,
      ...(props.LYH_paperMap ? { mapStyle: LYH_atlasStyle } : {}),
      ...(props.LYH_illustratedMap ? { mapStyle: 'amap://styles/normal', features: ['bg', 'road', 'building'] } : {}),
      resizeEnable: true,
      dragEnable: props.interactive,
      zoomEnable: props.interactive,
      scrollWheel: props.interactive,
      doubleClickZoom: props.interactive,
      touchZoom: props.interactive,
    })

    // 异步加载 UI 控件 + InfoWindow + HeatMap 插件
    await new Promise((resolve) => {
      AMapInstance.plugin(
        ['AMap.Scale', 'AMap.ToolBar', 'AMap.InfoWindow', 'AMap.HeatMap', 'AMap.TileLayer.Traffic'],
        resolve
      )
    })

    if (!props.thumbnail) {
      map.addControl(new AMapInstance.Scale({ position: 'LB' }))
      map.addControl(new AMapInstance.ToolBar({ position: 'RT' }))
    }

    infoWindow = new AMapInstance.InfoWindow({ offset: [0, -30] })

    // 监听缩放事件 — 更新 visibleMarkers + 热力图显隐
    map.on('zoomend', () => {
      currentZoom.value = map.getZoom()
      if (heatmap) {
        if (currentZoom.value >= props.heatmapMinZoom) {
          heatmap.show()
        } else {
          heatmap.hide()
        }
      }
    })

    // 注入 infoWindow 全局样式（AMap infoWindow 内容渲染在 DOM 中，不受 scoped 限制）
    if (props.enableHoverInfo && !document.getElementById('map-iw-styles')) {
      const style = document.createElement('style')
      style.id = 'map-iw-styles'
      style.textContent = `
        .info-window-card { min-width:180px; max-width:260px; font-size:13px; line-height:1.5; }
        .iw-header { display:flex; align-items:center; gap:8px; padding:8px 12px; background:#fafafa; border-left:3px solid #666; border-radius:4px 4px 0 0; }
        .iw-type-badge { font-size:11px; color:#fff; padding:1px 6px; border-radius:3px; white-space:nowrap; }
        .iw-title { color:#333; font-size:14px; }
        .iw-body { padding:8px 12px; }
        .iw-field { display:flex; justify-content:space-between; align-items:center; padding:3px 0; border-bottom:1px solid #f0f0f0; }
        .iw-field:last-child { border-bottom:none; }
        .iw-key { color:#999; font-size:12px; }
        .iw-val { color:#333; font-weight:500; font-size:12px; }
      `
      document.head.appendChild(style)
    }

    // 渲染初始数据（使用 filtered markers）
    renderMarkers(visibleMarkers.value)
    renderRouteLine(props.routeLine)
    renderHeatmap(props.heatmapData)
    if (props.LYH_paperMap && !props.thumbnail) LYH_mountLandmarkArt(map, AMapInstance)
    if (props.LYH_illustratedMap && !props.thumbnail) LYH_mountChaoshanSurface(map, AMapInstance)

    loading.value = false
    emit('ready', map)
  } catch (e) {
    loading.value = false
    loadError.value = e.message || '未知错误'
  }
}

// ── Markers 渲染 ──
function renderMarkers(markers) {
  clearMarkers()
  if (!map || !AMapInstance || !markers.length) return

  // 只在已存路书中合并屏幕上相邻的站点。放大后按新投影重新分组。
  const LYH_pins = []
  for (const LYH_item of markers) {
    if (!props.LYH_archiveMap) {
      LYH_pins.push(LYH_item)
      continue
    }
    const LYH_pixel = map.lngLatToContainer(new AMapInstance.LngLat(+LYH_item.lng, +LYH_item.lat))
    if (!LYH_pixel) continue
    const LYH_near = LYH_pins.find(LYH_pin =>
      Math.abs(LYH_pin.LYH_pixel.x - LYH_pixel.x) < 40 && Math.abs(LYH_pin.LYH_pixel.y - LYH_pixel.y) < 38)
    if (LYH_near) {
      if (LYH_item.type === 'transport') LYH_near.LYH_size++
      continue
    }
    LYH_pins.push({ ...LYH_item, LYH_pixel, LYH_size: 1 })
  }
  markerLayer = LYH_pins.map(m => {
    const LYH_stop = props.LYH_archiveMap && m.type === 'transport'
    const LYH_label = m.LYH_size > 1 ? m.LYH_size + '站' : String(m.subtitle ?? '').match(/\d+/)?.[0] || '1'
    const content = LYH_stop
      ? '<span style="display:grid;place-items:center;box-sizing:border-box;min-width:28px;height:28px;padding:0 4px;background:#194940;border:2px solid #ffefd1;box-shadow:0 2px 5px #30160044;border-radius:6px;color:#fff4d5;font:bold 13px/1 serif;cursor:pointer;white-space:nowrap">' + LYH_label + '</span>'
      : createMarkerContent(m)
    const marker = new AMapInstance.Marker({
      position: [m.lng, m.lat],
      content,
      anchor: 'bottom-center',
      offset: [0, 0],
      zIndex: 100,
    })

    // 🆕 hover 事件（桌面端主交互）
    if (props.enableHoverInfo && !(LYH_stop && m.LYH_size > 1 && map.getZoom() < 18)) {
      marker.on('mouseover', () => showInfoWindow(m, marker))
      marker.on('mouseout', () => { if (infoWindow) infoWindow.close() })
    }

    // 保留 click 事件（移动端 fallback + 未来扩展如滚动到卡片）
    marker.on('click', () => {
      if (LYH_stop && m.LYH_size > 1 && map.getZoom() < 18) {
        infoWindow?.close()
        map.setZoomAndCenter(Math.min(18, map.getZoom() + 3), marker.getPosition())
        return
      }
      showInfoWindow(m, marker)
      emit('marker-click', m)
    })

    marker._markerData = m
    marker.setMap(map)
    return marker
  })
}

function createMarkerContent(marker) {
  const LYH_poiMarks = {
    food: 'bowl', heritage: 'roof', hotel: 'inn', weather: 'sun', interest: 'pin', transport: 'route',
  }
  const LYH_mark = marker.icon === 'lantern' ? 'lantern' : LYH_poiMarks[marker.type] || 'pin'
  const LYH_place = LYH_mark === 'lantern' ? 'festival' : (Object.hasOwn(LYH_poiMarks, marker.type) ? marker.type : 'interest')
  const LYH_temp = marker.temp && /^[−+–-]?\d+(?:\.\d+)?℃$/.test(marker.temp) ? marker.temp : ''
  return `<span class="journey-poi journey-poi--${LYH_place}">
    ${LYH_journeyMarkHtml(LYH_mark)}
    ${LYH_temp ? '<span class="journey-poi__temp">' + LYH_temp + '</span>' : ''}
  </span>`
}

function clearMarkers() {
  if (markerLayer.length) {
    markerLayer.forEach(m => m.setMap(null))
    markerLayer = []
  }
}

// ── InfoWindow ──
function showInfoWindow(data, markerInstance) {
  if (!infoWindow || !map) return
  const html = buildInfoWindowContent(data)
  infoWindow.setContent(html)
  infoWindow.open(map, markerInstance.getPosition())
}

function buildInfoWindowContent(data) {
  const detail = data.detail
  if (!detail?.fields?.length) {
    // fallback: 简单格式（兼容无 detail 字段的旧 marker）
    return `<div style="padding:8px 12px;max-width:200px">
      <strong>${data.title || data.name || ''}</strong>
      ${data.subtitle ? `<br/><span style="color:#666;font-size:12px">${data.subtitle}</span>` : ''}
    </div>`
  }

  const colorMap = {
    '天气': '#67C23A', '美食': '#E6A23C', '非遗': '#F56C6C',
    '酒店': '#409EFF', '途经点': '#36CFC9',
  }
  const color = colorMap[detail.label] || '#666'

  const fieldsHtml = detail.fields
    .filter(f => f.val && f.val !== '—' && f.val !== '')
    .map(f => `<div class="iw-field">
      <span class="iw-key">${f.key}</span>
      <span class="iw-val">${f.val}</span>
    </div>`)
    .join('')

  return `<div class="info-window-card">
    <div class="iw-header" style="border-left-color:${color}">
      <span class="iw-type-badge" style="background:${color}">${detail.label}</span>
      <strong class="iw-title">${data.title || data.name || ''}</strong>
    </div>
    <div class="iw-body">${fieldsHtml}</div>
  </div>`
}

// ── 路线 Polyline ──
// 详情页直接复用车程核对的分段。不同天不拼接，缺少道路的段单独画虚线。
let LYH_lines = []
function LYH_clearLines() {
  LYH_routeAnimation += 1
  for (const LYH_line of LYH_lines) LYH_line.setMap(null)
  LYH_lines = []
}
function LYH_renderMeasured() {
  const LYH_ticket = LYH_routeAnimation
  let LYH_length = 0
  const LYH_runs = []
  for (const LYH_part of props.LYH_routeParts) {
    const LYH_path = LYH_part.fullPath
    if (!LYH_path || LYH_path.length < 2) continue
    const LYH_line = new AMapInstance.Polyline({
      path: LYH_path, strokeColor: LYH_part.LYH_gap ? '#73645a' : LYH_part.LYH_leg ? '#125452' : '#96332e',
      strokeWeight: LYH_part.LYH_gap ? 3 : 6, strokeStyle: LYH_part.LYH_gap ? 'dashed' : 'solid',
      isOutline: true, outlineColor: '#fff4cc', borderWeight: 2, lineJoin: 'round', lineCap: 'round',
      showDir: false, strokeOpacity: 1, zIndex: 64,
    })
    LYH_line.setMap(map)
    LYH_lines.push(LYH_line)
    LYH_runs.push({ line: LYH_line, path: LYH_path, offset: LYH_length, done: false })
    LYH_length += LYH_path.length
  }
  if (!LYH_lines.length) return
  map.setFitView(LYH_lines, true, [42, 44, 42, 44])
  renderMarkers(visibleMarkers.value)
  if (matchMedia('(prefers-reduced-motion: reduce)').matches) return
  for (const LYH_run of LYH_runs) LYH_run.line.hide()
  const LYH_start = performance.now()
  function LYH_tick(LYH_now) {
    if (LYH_ticket !== LYH_routeAnimation || !map) return
    const LYH_t = Math.min(1, (LYH_now - LYH_start) / 1450)
    const LYH_count = Math.ceil(LYH_t * LYH_length)
    for (const LYH_run of LYH_runs) {
      if (LYH_run.done || LYH_run.offset >= LYH_count) continue
      const LYH_end = Math.max(2, LYH_count - LYH_run.offset)
      LYH_run.done = LYH_end >= LYH_run.path.length
      LYH_run.line.setPath(LYH_run.done ? LYH_run.path : LYH_run.path.slice(0, LYH_end))
      LYH_run.line.show()
    }
    if (LYH_t < 1) requestAnimationFrame(LYH_tick)
  }
  requestAnimationFrame(LYH_tick)
}

function renderRouteLine(coords) {
  LYH_clearLines()
  if (routePolyline) {
    routePolyline.setMap(null)
    routePolyline = null
  }
  if (!map || !AMapInstance) return
  if (props.LYH_routeParts.length) return LYH_renderMeasured()
  if (!coords.length) return

  routePolyline = new AMapInstance.Polyline({
    path: coords,
    strokeColor: '#3366FF',
    strokeWeight: 4,
    strokeOpacity: 0.7,
    strokeStyle: 'dashed',
    lineJoin: 'round',
    showDir: true,
  })
  routePolyline.setMap(map)
  map.setFitView([routePolyline])
  LYH_animateStaticRoute(coords)
}

// ── 热力图 ──
function renderHeatmap(data) {
  if (heatmap) {
    heatmap.setMap(null)
    heatmap = null
  }
  if (!map || !AMapInstance || !data.length) return

  // 高德热力图需要加载插件
  AMapInstance.plugin(['AMap.HeatMap'], () => {
    heatmap = new AMapInstance.HeatMap(map, {
      radius: 30,
      opacity: [0, 0.7],
      gradient: {
        0.2: 'blue',
        0.4: 'cyan',
        0.6: 'lime',
        0.8: 'yellow',
        1.0: 'red',
      },
    })
    heatmap.setDataSet({
      data: data.map(d => ({ lng: d.lng, lat: d.lat, count: d.count || 1 })),
      max: 100,
    })
    // 异步加载完成时，检查当前 zoom 是否需要隐藏热力图
    if (currentZoom.value < props.heatmapMinZoom) {
      heatmap.hide()
    }
  })
}

// ── Day 切换 ──
function onDayChange(day) {
  if (day === 0) {
    renderMarkers(visibleMarkers.value)
    renderRouteLine(props.routeLine)
  } else {
    const seg = props.routeSegments.find(s => s.day === day)
    const filteredMarkers = visibleMarkers.value.filter(m => m.day === day)
    renderMarkers(filteredMarkers)
    if (seg) renderRouteLine(seg.coords)
  }
}

// ── 暴露 API ──
function setCenter(lng, lat) {
  if (map) map.setCenter([lng, lat])
}
function setZoom(level) {
  if (map) map.setZoom(level)
}
function fitView(overlays) {
  if (map) map.setFitView(overlays)
}

defineExpose({ map, setCenter, setZoom, fitView, refresh: initMap, getMapCanvas: () => map?.getCanvas?.() })

// ── 生命周期 ──
onMounted(() => {
  nextTick(() => initMap())
})

// ── Traffic 图层 ──
function renderTraffic(show) {
  if (!map || !AMapInstance) return
  if (show && !trafficLayer) {
    trafficLayer = new AMapInstance.TileLayer.Traffic({
      autoRefresh: false,
      interval: 180,
      zIndex: 10,
    })
    trafficLayer.setMap(map)
  } else if (!show && trafficLayer) {
    trafficLayer.setMap(null)
    trafficLayer = null
  }
}

onBeforeUnmount(() => {
  LYH_disposeAtlas?.()
  LYH_clearSurface()
  LYH_routeAnimation += 1
  clearMarkers()
  LYH_clearLines()
  if (routePolyline) { routePolyline.setMap(null); routePolyline = null }
  if (heatmap) { heatmap.setMap(null); heatmap = null }
  // 停止 Traffic 自动刷新（autoRefresh 会在后台持续请求）
  if (trafficLayer) {
    trafficLayer.setMap(null)
    trafficLayer = null
  }
  if (infoWindow) { infoWindow.close(); infoWindow = null }
  if (map) {
    map.clearMap()
    map.destroy()
    map = null
  }
  AMapInstance = null
})

// ── Watchers ──
watch(visibleMarkers, (val) => { if (map) { activeDayTab.value = 0; renderMarkers(val) } }, { deep: true })
watch([() => props.routeLine, () => props.LYH_routeParts], ([LYH_line]) => { if (map) renderRouteLine(LYH_line) }, { deep: true })
watch(() => props.heatmapData, (val) => { if (map) renderHeatmap(val) }, { deep: true })
watch(() => props.center, ([lng, lat]) => { if (map && (!props.LYH_archiveMap || !props.routeLine.length)) map.setCenter([lng, lat], props.LYH_paperMap && !props.LYH_illustratedMap) })
watch(() => props.zoom, (z) => { if (map) map.setZoom(z) })
watch(() => props.showTraffic, (val) => { renderTraffic(val) })
</script>

<style scoped>
.map-wrapper {
  position: relative;
  width: 100%;
  border-radius: 8px;
  overflow: hidden;
  background: #f5f5f5;
}

.map-container {
  width: 100%;
  height: 100%;
}

.map-placeholder {
  width: 100%;
  height: 100%;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 8px;
  color: #999;
  background: #fafafa;
}
.map-placeholder p {
  margin: 0;
  font-size: 16px;
  font-weight: 500;
  color: #666;
}
.map-placeholder span {
  font-size: 12px;
  color: #bbb;
}

.map-day-tabs {
  position: absolute;
  top: 12px;
  left: 50%;
  transform: translateX(-50%);
  z-index: 100;
  background: rgba(255, 255, 255, 0.95);
  border-radius: 8px;
  padding: 4px;
  box-shadow: 0 2px 8px rgba(0, 0, 0, 0.12);
}

.map-legend {
  position: absolute;
  bottom: 12px;
  left: 12px;
  z-index: 100;
  background: rgba(255, 255, 255, 0.9);
  border-radius: 8px;
  padding: 8px 12px;
  box-shadow: 0 2px 8px rgba(0, 0, 0, 0.1);
  display: flex;
  flex-direction: column;
  gap: 4px;
}
.legend-item {
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: 12px;
  color: #666;
}
.legend-dot {
  width: 10px;
  height: 10px;
  border-radius: 50%;
  flex-shrink: 0;
}

/* ── 拥堵图例 ── */
.map-congestion-legend {
  position: absolute;
  bottom: 12px;
  right: 12px;
  z-index: 100;
  background: rgba(255, 255, 255, 0.9);
  border-radius: 8px;
  padding: 6px 10px;
  box-shadow: 0 2px 8px rgba(0, 0, 0, 0.1);
  display: flex;
  gap: 10px;
}

.congestion-item {
  display: flex;
  align-items: center;
  gap: 4px;
  font-size: 11px;
  color: #666;
}

.congestion-swatch {
  width: 14px;
  height: 4px;
  border-radius: 2px;
  flex-shrink: 0;
}
</style>
