<template>
  <div class="chaoshan-map">
    <div ref="LYH_surface" class="map-surface" aria-label="潮汕三市行政区地图"></div>
    <nav class="region-controls" aria-label="选择地图地区">
      <button type="button" :aria-pressed="!modelValue" @click="LYH_choose('')">全域</button>
      <button v-for="LYH_city in LYH_cities" :key="LYH_city.name" type="button"
        :aria-pressed="modelValue === LYH_city.name" @click="LYH_choose(LYH_city.name)">
        {{ LYH_city.name }}
      </button>
    </nav>
    <p v-if="LYH_status" class="map-status" role="status">{{ LYH_status }}</p>
  </div>
</template>

<script setup>
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { isAMapConfigured, loadAMap } from '@/utils/loadAmap'

const LYH_props = defineProps({ modelValue: { type: String, default: '' } })
const LYH_emit = defineEmits(['update:modelValue'])
const LYH_surface = ref(null)
const LYH_status = ref('正在加载潮汕地图')
const LYH_cities = [
  { name: '汕头', code: '440500', center: [116.708, 23.365], color: '#c28757' },
  { name: '潮州', code: '445100', center: [116.664, 23.706], color: '#64a3a0' },
  { name: '揭阳', code: '445200', center: [116.302, 23.548], color: '#91a76f' },
]
const LYH_regions = new Map()
let LYH_map = null
let LYH_disposed = false

function LYH_choose(LYH_city) {
  LYH_emit('update:modelValue', LYH_city)
}

function LYH_syncSelection() {
  for (const [LYH_city, LYH_region] of LYH_regions) {
    const LYH_active = LYH_props.modelValue === LYH_city
    const LYH_dimmed = LYH_props.modelValue && !LYH_active
    LYH_region.button.setAttribute('aria-pressed', String(LYH_active))
    for (const LYH_polygon of LYH_region.polygons) {
      LYH_polygon.setOptions({
        fillOpacity: LYH_active ? 0.63 : LYH_dimmed ? 0.16 : 0.36,
        strokeOpacity: LYH_dimmed ? 0.55 : 0.94,
        strokeWeight: LYH_active ? 3 : 1.5,
      })
    }
  }
}

function LYH_boundaries(LYH_AMap, LYH_city) {
  return new Promise(LYH_resolve => {
    const LYH_timeout = window.setTimeout(() => LYH_resolve([]), 9000)
    const LYH_search = new LYH_AMap.DistrictSearch({ subdistrict: 0, level: 'city', extensions: 'all' })
    LYH_search.search(LYH_city.code, (LYH_state, LYH_result) => {
      window.clearTimeout(LYH_timeout)
      const LYH_area = LYH_result?.districtList?.[0]
      LYH_resolve(LYH_state === 'complete' && String(LYH_area?.adcode) === LYH_city.code
        ? (LYH_area.boundaries || []) : [])
    })
  })
}

onMounted(async () => {
  if (!isAMapConfigured()) {
    LYH_status.value = '地图服务未配置，可用城市按钮查看数据'
    return
  }
  try {
    const LYH_AMap = await loadAMap()
    if (LYH_disposed) return
    LYH_map = new LYH_AMap.Map(LYH_surface.value, {
      center: [116.53, 23.54], zoom: 9, mapStyle: 'amap://styles/whitesmoke',
      resizeEnable: true, scrollWheel: false, dragEnable: true,
    })
    for (const LYH_city of LYH_cities) {
      const LYH_button = document.createElement('button')
      LYH_button.type = 'button'
      LYH_button.className = 'map-city-label'
      LYH_button.textContent = LYH_city.name
      LYH_button.addEventListener('click', (LYH_event) => {
        LYH_event.stopPropagation()
        LYH_choose(LYH_city.name)
      })
      const LYH_label = new LYH_AMap.Marker({
        content: LYH_button, position: LYH_city.center, anchor: 'center', zIndex: 200, bubble: false,
      })
      LYH_label.setMap(LYH_map)
      LYH_regions.set(LYH_city.name, { button: LYH_button, polygons: [] })
    }
    LYH_syncSelection()
    const LYH_pluginReady = await new Promise(LYH_resolve => {
      const LYH_timeout = window.setTimeout(() => LYH_resolve(false), 9000)
      LYH_AMap.plugin('AMap.DistrictSearch', () => {
        window.clearTimeout(LYH_timeout)
        LYH_resolve(true)
      })
    })
    if (LYH_disposed) return
    const LYH_boundSets = LYH_pluginReady && await Promise.allSettled(
      LYH_cities.map(LYH_city => LYH_boundaries(LYH_AMap, LYH_city))
    )
    if (LYH_disposed) return
    const LYH_overlays = []
    LYH_cities.forEach((LYH_city, LYH_index) => {
      const LYH_paths = LYH_boundSets?.[LYH_index]?.value || []
      const LYH_polygons = LYH_paths.map(LYH_path => {
        const LYH_polygon = new LYH_AMap.Polygon({
          path: LYH_path, strokeColor: LYH_city.color, fillColor: LYH_city.color,
          cursor: 'pointer', bubble: false,
        })
        LYH_polygon.on('click', () => LYH_choose(LYH_city.name))
        LYH_polygon.setMap(LYH_map)
        return LYH_polygon
      })
      LYH_regions.get(LYH_city.name).polygons = LYH_polygons
      LYH_overlays.push(...LYH_polygons)
    })
    LYH_syncSelection()
    if (LYH_overlays.length) LYH_map.setFitView(LYH_overlays, true, [32, 28, 51, 28], 10)
    LYH_status.value = LYH_regions.size && [...LYH_regions.values()].every(LYH_region => LYH_region.polygons.length)
      ? '' : '部分行政区边界暂不可用，可点地图城市名查看数据'
  } catch {
    if (!LYH_disposed) LYH_status.value = '地图加载失败，可用城市按钮查看数据'
  }
})

watch(() => LYH_props.modelValue, LYH_syncSelection)
onBeforeUnmount(() => {
  LYH_disposed = true
  LYH_map?.destroy()
  LYH_map = null
  LYH_regions.clear()
})
</script>

<style scoped>
.chaoshan-map { position: relative; min-height: 430px; isolation: isolate; overflow: hidden; background: #c4d8cf; }
.map-surface { position: absolute; inset: 0; }
.map-surface :deep(.map-city-label) {
  border: 1px solid #a8cdc0; border-radius: 5px; background: #142f2c; color: #fff9e6;
  cursor: pointer; font: 700 13px/1.3 system-ui, sans-serif; white-space: nowrap; padding: 5px 9px;
  box-shadow: 0 2px 6px #142f2c54;
}
.map-surface :deep(.map-city-label[aria-pressed='true']) { background: #f5d39c; border-color: #fff2ca; color: #26332b; }
.map-surface :deep(.map-city-label:focus-visible) { outline: 2px solid #ffe1a3; outline-offset: 2px; }
.region-controls {
  position: absolute; z-index: 10; left: 16px; top: 15px; display: flex; flex-wrap: wrap; gap: 4px;
  padding: 4px; background: #173e36; border-radius: 7px; box-shadow: 0 4px 14px #17382d36;
}
.region-controls button {
  border: 0; border-radius: 4px; background: transparent; color: #f7f5e8;
  cursor: pointer; padding: 6px 10px; font: inherit; font-size: .83rem;
}
.region-controls button:hover { background: #ffffff26; }
.region-controls button[aria-pressed='true'] { color: #243a2d; background: #f6ddaf; font-weight: 700; }
.region-controls button:focus-visible { outline: 2px solid #ffd990; outline-offset: 2px; }
.map-status {
  position: absolute; z-index: 10; left: 16px; bottom: 23px; margin: 0;
  color: #222c24; background: #fff9ed; padding: 5px 9px; border-radius: 4px; font-size: .78rem;
  pointer-events: none;
}
@media (max-width: 740px) {
  .chaoshan-map { min-height: 335px; }
  .region-controls { top: 8px; left: 8px; }
}
</style>
