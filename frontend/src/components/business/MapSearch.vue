<template>
  <div class="map-search" ref="rootEl">
    <div class="map-search-input-wrapper">
      <el-icon class="map-search-icon" :size="18"><Search /></el-icon>
      <input
        ref="inputEl"
        v-model="keyword"
        type="text"
        class="map-search-native-input"
        placeholder="搜索地点..."
        :disabled="!amapReady"
        autocomplete="off"
        @input="onInput"
        @keydown.enter.prevent="onEnter"
        @keydown.arrow-down.prevent="onArrowDown"
        @keydown.arrow-up.prevent="onArrowUp"
        @keydown.escape="onEscape"
        @focus="onFocus"
        @blur="onBlur"
      />
      <button v-if="keyword" class="map-search-clear" @click="onClear">
        <el-icon :size="14"><CircleClose /></el-icon>
      </button>
    </div>

    <!-- 自定义下拉建议列表 -->
    <ul v-if="suggestions.length > 0 && showSuggestions" class="suggestions-list" @mousedown.prevent>
      <li
        v-for="(item, idx) in suggestions"
        :key="item.id || idx"
        :class="['suggestions-item', { active: idx === activeIdx }]"
        @click="selectSuggestion(item)"
        @mouseenter="activeIdx = idx"
      >
        <div class="suggestions-item-main">
          <span class="suggestions-item-name">{{ item.name }}</span>
          <span v-if="item.district" class="suggestions-item-district">{{ item.district }}</span>
        </div>
        <span class="suggestions-item-address">{{ item.address || '' }}</span>
      </li>
    </ul>
  </div>
</template>

<script setup>
import { ref, nextTick, onMounted, onBeforeUnmount, watch } from 'vue'
import { Search, CircleClose } from '@element-plus/icons-vue'
import { loadAMap } from '@/utils/loadAmap'

const TAG = '[MapSearch]'

const props = defineProps({
  mapInstance: { type: Object, default: null },
})

const emit = defineEmits(['select'])

const keyword = ref('')
const inputEl = ref(null)
const rootEl = ref(null)
const amapReady = ref(false)
const suggestions = ref([])
const activeIdx = ref(-1)
const showSuggestions = ref(false)

let AMapInstance = null
let placeSearch = null
let searchTimer = null
let blurTimer = null

// ── 初始化 ──
async function init() {
  console.log(TAG, '开始初始化...')
  try {
    // ① 加载 AMap SDK
    console.log(TAG, '① 加载 AMap SDK...')
    AMapInstance = await loadAMap()
    console.log(TAG, '① AMap SDK 加载成功:', !!AMapInstance)

    // ② 加载 PlaceSearch 插件
    console.log(TAG, '② 加载 PlaceSearch 插件...')
    await new Promise((resolve, reject) => {
      AMapInstance.plugin(['AMap.PlaceSearch'], () => {
        console.log(TAG, '② PlaceSearch 插件加载成功')
        resolve()
      })
      // 加超时兜底
      setTimeout(() => reject(new Error('PlaceSearch 插件加载超时')), 10000)
    })

    // ③ 确认 DOM 就绪
    await nextTick()
    console.log(TAG, '③ DOM 就绪, inputEl:', !!inputEl.value)

    // ④ 创建 PlaceSearch 实例
    placeSearch = new AMapInstance.PlaceSearch({
      city: '潮州',
      citylimit: false,
      pageSize: 10,
      pageIndex: 1,
      extensions: 'all',
    })
    console.log(TAG, '④ PlaceSearch 实例创建成功')

    amapReady.value = true
    console.log(TAG, '✅ 全部就绪，搜索框已启用')
  } catch (err) {
    console.error(TAG, '❌ 初始化失败:', err.message || err)
  }
}

// ── 搜索 ──
function onInput() {
  activeIdx.value = -1
  clearTimeout(searchTimer)
  const kw = keyword.value.trim()
  if (!kw) {
    suggestions.value = []
    showSuggestions.value = false
    return
  }
  searchTimer = setTimeout(() => doSearch(kw), 250)
}

function doSearch(kw) {
  if (!placeSearch) {
    console.warn(TAG, 'doSearch: placeSearch 尚未就绪')
    return
  }
  console.log(TAG, '🔍 搜索:', kw)

  placeSearch.search(kw, (status, result) => {
    console.log(TAG, '📡 搜索结果 status:', status, 'result:', result)

    if (status === 'complete' && result?.poiList?.count > 0) {
      const pois = result.poiList.pois.map(p => ({
        id: p.id,
        name: p.name,
        address: p.address || '',
        district: p.district || '',
        lng: Number(p.location?.lng),
        lat: Number(p.location?.lat),
      }))
      console.log(TAG, `✅ 搜到 ${pois.length} 条 POI:`, pois.map(p => p.name))
      suggestions.value = pois
      showSuggestions.value = true
      activeIdx.value = -1
    } else if (status === 'no_data') {
      console.log(TAG, '⚠️ 无搜索结果')
      suggestions.value = []
      showSuggestions.value = false
    } else {
      console.warn(TAG, '⚠️ 搜索失败:', status, result?.info)
      suggestions.value = []
      showSuggestions.value = false
    }
  })
}

// ── 键盘导航 ──
function onArrowDown() {
  if (!showSuggestions.value || suggestions.value.length === 0) return
  activeIdx.value = Math.min(activeIdx.value + 1, suggestions.value.length - 1)
}
function onArrowUp() {
  if (!showSuggestions.value || suggestions.value.length === 0) return
  activeIdx.value = Math.max(activeIdx.value - 1, 0)
}
function onEnter() {
  if (showSuggestions.value && activeIdx.value >= 0 && suggestions.value[activeIdx.value]) {
    selectSuggestion(suggestions.value[activeIdx.value])
  } else if (keyword.value.trim()) {
    doSearch(keyword.value.trim())
  }
}
function onEscape() {
  showSuggestions.value = false
  activeIdx.value = -1
  inputEl.value?.blur()
}

// ── 选择建议 ──
function selectSuggestion(item) {
  console.log(TAG, '📍 选中 POI:', item.name, `[${item.lng}, ${item.lat}]`)
  showSuggestions.value = false
  activeIdx.value = -1
  keyword.value = item.name

  emit('select', {
    id: item.id || `poi_${Date.now()}`,
    name: item.name,
    address: item.address || '',
    lng: item.lng,
    lat: item.lat,
  })

  // 清空输入
  setTimeout(() => {
    keyword.value = ''
    suggestions.value = []
  }, 300)
}

// ── 焦点 ──
function onFocus() {
  clearTimeout(blurTimer)
  if (keyword.value.trim() && suggestions.value.length > 0) {
    showSuggestions.value = true
  }
}
function onBlur() {
  blurTimer = setTimeout(() => {
    showSuggestions.value = false
  }, 200)
}

// ── 清除 ──
function onClear() {
  keyword.value = ''
  suggestions.value = []
  showSuggestions.value = false
  activeIdx.value = -1
  inputEl.value?.focus()
}

// ── 生命周期 ──
onMounted(() => {
  console.log(TAG, '组件挂载')
  nextTick(() => init())
})

watch(() => props.mapInstance, (map) => {
  console.log(TAG, 'mapInstance 更新:', !!map)
  if (map && placeSearch) {
    // PlaceSearch 可以通过 setCityLimit 等方式使用地图
  }
})

onBeforeUnmount(() => {
  clearTimeout(searchTimer)
  clearTimeout(blurTimer)
  placeSearch = null
})
</script>

<style scoped>
.map-search {
  position: relative;
  width: 320px;
}

.map-search-input-wrapper {
  display: flex;
  align-items: center;
  height: 42px;
  padding: 0 12px;
  border-radius: 12px;
  box-shadow: 0 4px 20px rgba(0, 0, 0, 0.12);
  background: rgba(255, 255, 255, 0.96);
  backdrop-filter: blur(12px);
  -webkit-backdrop-filter: blur(12px);
  transition: box-shadow 0.2s;
}

.map-search-input-wrapper:focus-within {
  box-shadow: 0 4px 24px rgba(0, 0, 0, 0.18);
}
.map-search-input-wrapper:hover {
  box-shadow: 0 4px 24px rgba(0, 0, 0, 0.18);
}

.map-search-icon {
  color: var(--muted, #999);
  flex-shrink: 0;
  margin-right: 8px;
}

.map-search-native-input {
  flex: 1;
  border: none;
  background: none;
  font-size: 14px;
  color: #333;
  outline: none;
  font-family: inherit;
  padding: 0;
  height: 100%;
}
.map-search-native-input::placeholder { color: #aaa; }
.map-search-native-input:disabled { opacity: 0.5; cursor: wait; }

.map-search-clear {
  display: flex;
  align-items: center;
  justify-content: center;
  border: none;
  background: none;
  color: var(--muted, #999);
  cursor: pointer;
  padding: 4px;
  border-radius: 50%;
  flex-shrink: 0;
  transition: color 0.15s, background 0.15s;
}
.map-search-clear:hover { color: #555; background: rgba(0, 0, 0, 0.06); }

/* ── 自定义建议下拉 ── */
.suggestions-list {
  position: absolute;
  top: calc(100% + 6px);
  left: 0;
  right: 0;
  background: #fff;
  border-radius: 12px;
  box-shadow: 0 8px 32px rgba(0, 0, 0, 0.16);
  list-style: none;
  margin: 0;
  padding: 6px 0;
  max-height: 280px;
  overflow-y: auto;
  z-index: 200;
}

.suggestions-item {
  padding: 10px 14px;
  cursor: pointer;
  transition: background 0.1s;
  border-left: 3px solid transparent;
}
.suggestions-item:hover,
.suggestions-item.active {
  background: #f5f7fa;
  border-left-color: var(--primary, #409EFF);
}

.suggestions-item-main {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-bottom: 2px;
}
.suggestions-item-name {
  font-size: 14px;
  font-weight: 500;
  color: #333;
}
.suggestions-item-district {
  font-size: 11px;
  color: #fff;
  background: #a0a0a0;
  padding: 1px 6px;
  border-radius: 3px;
}
.suggestions-item-address {
  font-size: 12px;
  color: #999;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  display: block;
}

@media (max-width: 768px) {
  .map-search {
    width: calc(100vw - 32px);
    max-width: 320px;
  }
}
</style>
