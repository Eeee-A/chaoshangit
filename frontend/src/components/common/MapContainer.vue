<template>
  <div class="map-wrapper" :style="{ height: height }">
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
  </div>
</template>

<script setup>
import { ref, computed, watch, onMounted, onBeforeUnmount, nextTick } from 'vue'
import { WarningFilled, Loading, MapLocation } from '@element-plus/icons-vue'
import { loadAMap, isAMapConfigured } from '@/utils/loadAmap'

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
  /** 分段路线 { day: number, coords: [[lng, lat], ...] }[] */
  routeSegments: { type: Array, default: () => [] },
  /** 人流热力图数据 [{lng, lat, count}, ...] */
  heatmapData: { type: Array, default: () => [] },
  /** 地图高度 */
  height: { type: String, default: '500px' },
  /** 是否允许交互 */
  interactive: { type: Boolean, default: true },
  /** 缩略模式（隐藏控件 + 小字号） */
  thumbnail: { type: Boolean, default: false },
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

// ── Computed ──
const dayTabs = computed(() => {
  if (props.routeSegments.length > 0) {
    return props.routeSegments.map(s => s.day)
  }
  return []
})

const legendItems = computed(() => {
  const types = new Set(props.markers.map(m => m.type))
  const items = []
  const colorMap = {
    food: { color: '#E6A23C', label: '美食' },
    heritage: { color: '#F56C6C', label: '非遗' },
    hotel: { color: '#409EFF', label: '酒店' },
    weather: { color: '#67C23A', label: '天气' },
    interest: { color: '#909399', label: '兴趣点' },
    transport: { color: '#36CFC9', label: '交通' },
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
      resizeEnable: true,
      dragEnable: props.interactive,
      zoomEnable: props.interactive,
      scrollWheel: props.interactive,
      doubleClickZoom: props.interactive,
      touchZoom: props.interactive,
    })

    if (!props.thumbnail) {
      map.addControl(new AMapInstance.Scale({ position: 'LB' }))
      map.addControl(new AMapInstance.ToolBar({ position: 'RT' }))
    }

    infoWindow = new AMapInstance.InfoWindow({ offset: [0, -30] })

    // 渲染初始数据
    renderMarkers(props.markers)
    renderRouteLine(props.routeLine)
    renderHeatmap(props.heatmapData)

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

  markerLayer = markers.map(m => {
    const content = createMarkerContent(m)
    const marker = new AMapInstance.Marker({
      position: [m.lng, m.lat],
      content,
      anchor: 'bottom-center',
      offset: [0, 0],
      zIndex: 100,
    })
    marker.on('click', () => onMarkerClick(m, marker))
    marker._markerData = m
    marker.setMap(map)
    return marker
  })
}

function createMarkerContent(marker) {
  const colors = {
    food: '#E6A23C', heritage: '#F56C6C', hotel: '#409EFF',
    weather: '#67C23A', interest: '#909399', transport: '#36CFC9',
    default: '#A0A0A0',
  }
  const icons = {
    food: '🍲', heritage: '🏛️', hotel: '🏨',
    weather: '🌤️', interest: '📍', transport: '🚗',
    default: '📌',
  }
  const color = colors[marker.type] || colors.default
  const icon = marker.icon || icons[marker.type] || icons.default

  return `<div style="text-align:center">
    <div style="
      background:${color}; color:#fff; width:32px; height:32px;
      border-radius:50%; display:flex; align-items:center; justify-content:center;
      font-size:16px; box-shadow:0 2px 6px rgba(0,0,0,.3); border:2px solid #fff;
    ">${icon}</div>
    ${marker.temp ? `<div style="font-size:10px;color:#333;white-space:nowrap;margin-top:2px;background:rgba(255,255,255,.85);border-radius:4px;padding:1px 4px;">${marker.temp}</div>` : ''}
  </div>`
}

function clearMarkers() {
  if (markerLayer.length) {
    markerLayer.forEach(m => m.setMap(null))
    markerLayer = []
  }
}

function onMarkerClick(data, markerInstance) {
  if (infoWindow) {
    infoWindow.setContent(`
      <div style="padding:8px 12px;max-width:200px">
        <strong>${data.title || data.name || ''}</strong>
        ${data.subtitle ? `<br/><span style="color:#666;font-size:12px">${data.subtitle}</span>` : ''}
      </div>
    `)
    infoWindow.open(map, markerInstance.getPosition())
  }
  emit('marker-click', data)
}

// ── 路线 Polyline ──
function renderRouteLine(coords) {
  if (routePolyline) {
    routePolyline.setMap(null)
    routePolyline = null
  }
  if (!map || !AMapInstance || !coords.length) return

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
  })
}

// ── Day 切换 ──
function onDayChange(day) {
  if (day === 0) {
    renderMarkers(props.markers)
    renderRouteLine(props.routeLine)
  } else {
    const seg = props.routeSegments.find(s => s.day === day)
    const filteredMarkers = props.markers.filter(m => m.day === day)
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

defineExpose({ map, setCenter, setZoom, fitView, refresh: initMap })

// ── 生命周期 ──
onMounted(() => {
  nextTick(() => initMap())
})

onBeforeUnmount(() => {
  clearMarkers()
  if (routePolyline) routePolyline.setMap(null)
  if (heatmap) heatmap.setMap(null)
  if (infoWindow) infoWindow.close()
  if (map) {
    map.destroy()
    map = null
  }
})

// ── Watchers ──
watch(() => props.markers, (val) => { if (map) { activeDayTab.value = 0; renderMarkers(val) } }, { deep: true })
watch(() => props.routeLine, (val) => { if (map) renderRouteLine(val) }, { deep: true })
watch(() => props.heatmapData, (val) => { if (map) renderHeatmap(val) }, { deep: true })
watch(() => props.center, ([lng, lat]) => { if (map) map.setCenter([lng, lat]) })
watch(() => props.zoom, (z) => { if (map) map.setZoom(z) })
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
</style>
