<template>
  <div class="dashboard-page">
    <header class="page-header">
      <div class="page-header__body">
        <h1>潮汕文化数据大屏</h1>
        <nav class="dashboard-nav" aria-label="跳转到数据分区">
          <a href="#dashboard-map">地区地图 <span aria-hidden="true">↘</span></a>
          <a href="#dashboard-resources">资源分布 <span aria-hidden="true">↘</span></a>
          <a href="#dashboard-rankings">人气榜单 <span aria-hidden="true">↘</span></a>
        </nav>
      </div>
    </header>

    <section aria-label="平台概览" class="dashboard-overview" :aria-busy="loading.overview">
      <div v-if="loading.overview" class="stat-grid" aria-hidden="true">
        <div v-for="n in 5" :key="n" class="stat-card stat-card--skeleton"></div>
      </div>
      <div v-else-if="error.overview" class="dash-error">
        <el-alert type="error" title="概览数据加载失败" :closable="false" show-icon />
        <el-button size="small" @click="loadOverview">重新加载</el-button>
      </div>
      <dl v-else class="stat-grid">
        <div v-for="LYH_item in LYH_metrics" :key="LYH_item.key" :class="['stat-card', LYH_item.style]">
          <dt>{{ LYH_item.label }}</dt>
          <dd>{{ overview[LYH_item.key] ?? '—' }}</dd>
        </div>
      </dl>
    </section>

    <section id="dashboard-map" class="dashboard-section map-section" aria-labelledby="dashboard-map-title">
      <div class="map-heading">
        <h2 id="dashboard-map-title">潮汕文化地图</h2>
        <p>点选地图地区，查看当地的美食、非遗与民俗。</p>
      </div>
      <div class="atlas-grid">
        <LYH_ChaoshanMap v-model="LYH_city" />
        <aside class="atlas-panel" :aria-busy="LYH_regLoading">
          <h3 class="atlas-city" aria-live="polite">{{ LYH_city || '潮汕全域' }}</h3>
          <p v-if="LYH_regLoading" role="status">正在读取地区统计</p>
          <div v-else-if="LYH_regError" class="atlas-error">
            <p role="status">地区统计加载失败</p>
            <button type="button" @click="LYH_loadRegions">重新加载</button>
          </div>
          <template v-else>
            <div :key="LYH_city" class="atlas-resources">
              <article v-for="LYH_card in LYH_regionCards" :key="LYH_card.kind"
                :class="['atlas-card', 'atlas-card--' + LYH_card.kind]">
                <div class="atlas-card-heading">
                  <h4>{{ LYH_card.title }}</h4>
                  <span class="atlas-count">{{ LYH_card.count }} <small>{{ LYH_card.unit }}</small></span>
                </div>
                <p v-if="LYH_card.scope" class="atlas-note">{{ LYH_card.scope }}</p>
                <ul v-if="LYH_card.items.length">
                  <li v-for="(LYH_item, LYH_index) in LYH_card.items" :key="LYH_index">
                    <span>{{ LYH_item.name }}</span><small v-if="LYH_item.label">{{ LYH_item.label }}</small>
                  </li>
                </ul>
                <p v-else class="atlas-note">暂无明确归属本地区的条目</p>
              </article>
            </div>
            <p class="atlas-foot">
              跨市民俗 {{ LYH_regions.sharedFolk?.count ?? 0 }} 项，单独统计。
              未定位的菜品计入上方平台概览。
            </p>
          </template>
        </aside>
      </div>
    </section>

    <section id="dashboard-resources" class="dashboard-section" aria-labelledby="dashboard-resources-title">
      <h2 id="dashboard-resources-title">全域资源分布</h2>
      <div class="chart-grid">
        <article class="chart-card chart-card--food">
          <div class="chart-heading">
            <h3>潮汕美食</h3>
            <div class="chart-switch" role="group" aria-label="美食统计维度">
              <button type="button" :aria-pressed="LYH_foodView === 'type'" @click="LYH_foodView = 'type'">菜品与店铺</button>
              <button type="button" :aria-pressed="LYH_foodView === 'category'" @click="LYH_foodView = 'category'">美食分类</button>
            </div>
          </div>
          <div v-if="loading.overview" class="chart-skeleton"></div>
          <div v-else-if="!foodTypeOption" class="chart-empty">暂无美食统计</div>
          <div v-else class="food-chart">
            <v-chart :option="foodTypeOption" :update-options="{ notMerge: true }" autoresize class="chart-body" />
            <span v-if="LYH_foodView === 'type'" aria-hidden="true" class="food-chart__total">{{ overview.total_foods }}</span>
          </div>
        </article>

        <article class="chart-card">
          <div class="chart-heading">
            <h3>非遗分布</h3>
            <div class="chart-switch" role="group" aria-label="非遗统计维度">
              <button v-for="LYH_view in LYH_heritageViews" :key="LYH_view.value" type="button"
                :aria-pressed="LYH_heritageView === LYH_view.value" @click="LYH_heritageView = LYH_view.value">
                {{ LYH_view.label }}
              </button>
            </div>
          </div>
          <div v-if="loading.overview" class="chart-skeleton"></div>
          <div v-else-if="!LYH_heritageOption" class="chart-empty">暂无非遗统计</div>
          <v-chart v-else :option="LYH_heritageOption" :update-options="{ notMerge: true }" autoresize class="chart-body" />
        </article>
      </div>
    </section>

    <section class="dashboard-section" aria-labelledby="dashboard-trends-title">
      <h2 id="dashboard-trends-title">近期趋势</h2>
      <div class="chart-grid chart-grid--trends">
        <article class="chart-card">
          <div class="chart-heading"><h3>近 7 天平台活跃</h3></div>
          <div v-if="loading.overview" class="chart-skeleton"></div>
          <div v-else-if="!activityOption" class="chart-empty">暂无活跃数据</div>
          <v-chart v-else :option="activityOption" autoresize class="chart-body" />
        </article>
        <article class="chart-card">
          <div class="chart-heading"><h3>各地气温 · 24 小时</h3></div>
          <div v-if="loading.weather" class="chart-skeleton"></div>
          <div v-else-if="error.weather" class="dash-error">
            <el-alert type="warning" title="天气数据加载失败" :closable="false" show-icon />
            <el-button size="small" @click="loadWeather">重试</el-button>
          </div>
          <div v-else-if="!weatherOption" class="chart-empty">暂无天气数据</div>
          <v-chart v-else :option="weatherOption" autoresize class="chart-body" />
        </article>
      </div>
    </section>

    <section id="dashboard-rankings" class="dashboard-section" aria-labelledby="dashboard-rankings-title">
      <h2 id="dashboard-rankings-title">人气榜单</h2>
      <div class="chart-grid">
        <article class="chart-card">
          <div class="chart-heading"><h3>美食浏览量前 8</h3></div>
          <div v-if="loading.overview" class="chart-skeleton"></div>
          <div v-else-if="!topFoodsOption" class="chart-empty">暂无美食榜单</div>
          <v-chart v-else :option="topFoodsOption" autoresize class="chart-body" />
        </article>
        <article class="chart-card">
          <div class="chart-heading"><h3>非遗浏览量前 8</h3></div>
          <div v-if="loading.overview" class="chart-skeleton"></div>
          <div v-else-if="!topHeritagesOption" class="chart-empty">暂无非遗榜单</div>
          <v-chart v-else :option="topHeritagesOption" autoresize class="chart-body" />
        </article>
      </div>
    </section>
  </div>
</template>

<script setup>
import { ref, computed, onMounted, onBeforeUnmount } from 'vue'
import { dashboardApi } from '@/api/dashboard'
import LYH_ChaoshanMap from './LYH_ChaoshanMap.vue'

// ── 品牌色板 ──
const C = {
  red: '#a64b38',
  orange: '#b26b44',
  gold: '#b98a44',
  teal: '#2b7161',
  navy: '#29453b',
  blue: '#426f87',
  green: '#4d7951',
  purple: '#825578',
}

const LYH_metrics = [
  { key: 'total_foods', label: '美食条目', style: 'stat-card--food' },
  { key: 'total_heritages', label: '非遗项目', style: 'stat-card--heritage' },
  { key: 'total_events', label: '民俗活动', style: 'stat-card--event' },
  { key: 'total_posts', label: '社区动态', style: 'stat-card--post' },
  { key: 'today_chats', label: '今日 AI 咨询', style: 'stat-card--chat' },
]
const LYH_heritageViews = [
  { value: 'region', label: '地域' },
  { value: 'level', label: '等级' },
  { value: 'type', label: '类型' },
]
const LYH_foodView = ref('type')
const LYH_heritageView = ref('region')

// ── 状态 ──
const overview = ref({
  total_foods: 0, total_heritages: 0, total_posts: 0,
  today_chats: 0, total_events: 0,
  foods_by_type: [], foods_by_category: [],
  heritages_by_region: [], heritages_by_level: [], heritages_by_type: [],
  activity_7d: [], top_foods: [], top_heritages: [],
})
const weatherData = ref([])
const loading = ref({ overview: true, weather: true })
const error = ref({ overview: false, weather: false })
const LYH_city = ref('')
const LYH_regions = ref({ cities: {}, sharedFolk: null, catalogueVersion: null })
const LYH_regLoading = ref(true)
const LYH_regError = ref(false)
let LYH_regionRequest

const LYH_regionCards = computed(() => {
  const LYH_selected = LYH_city.value
    ? [LYH_regions.value.cities[LYH_city.value]].filter(Boolean)
    : Object.values(LYH_regions.value.cities)
  const LYH_summary = (LYH_type) => ({
    count: LYH_selected.reduce((LYH_total, LYH_stats) => LYH_total + (LYH_stats[LYH_type]?.count || 0), 0),
    items: LYH_city.value
      ? LYH_selected[0]?.[LYH_type]?.items || []
      : LYH_selected.flatMap(LYH_stats => LYH_stats[LYH_type]?.items.slice(0, 1) || []),
  })
  const LYH_platformFood = LYH_summary('food')
  const LYH_useCatalogue = Boolean(LYH_regions.value.catalogueVersion)
  return [
    { kind: 'food', title: '美食', unit: '条', ...LYH_summary(LYH_useCatalogue ? 'catalogueFood' : 'food'),
      scope: LYH_useCatalogue ? '路线目录餐饮 · 平台已定位 ' + LYH_platformFood.count + ' 条' : '平台已定位美食' },
    { kind: 'heritage', title: '非遗', unit: '项', ...LYH_summary('heritage') },
    { kind: 'folk', title: '民俗', unit: '项', ...LYH_summary('folk') },
  ]
})

async function LYH_loadRegions() {
  LYH_regionRequest?.abort()
  const LYH_request = new AbortController()
  LYH_regionRequest = LYH_request
  LYH_regLoading.value = true
  LYH_regError.value = false
  try {
    const LYH_data = await dashboardApi.regions(LYH_request.signal)
    if (!LYH_request.signal.aborted) LYH_regions.value = LYH_data
  } catch {
    if (!LYH_request.signal.aborted) LYH_regError.value = true
  } finally {
    if (!LYH_request.signal.aborted) LYH_regLoading.value = false
  }
}

// ── 数据加载 ──
async function loadOverview() {
  loading.value.overview = true
  error.value.overview = false
  try {
    const data = await dashboardApi.overview()
    // axios 拦截器已解包 { code:0, data:{...} } → 直接拿到 data 对象
    if (data && typeof data === 'object' && data.total_foods !== undefined) {
      overview.value = data
    } else {
      console.error('[Dashboard] 响应格式异常:', data)
      error.value.overview = true
    }
  } catch (e) {
    console.error('[Dashboard] 概览加载失败:', e)
    error.value.overview = true
  } finally {
    loading.value.overview = false
  }
}

async function loadWeather() {
  loading.value.weather = true
  error.value.weather = false
  try {
    const data = await dashboardApi.weather({ limit: 24 })
    // axios 拦截器已解包，data 应为数组
    weatherData.value = Array.isArray(data) ? data : (data?.items || [])
  } catch (e) {
    console.error('[Dashboard] 天气加载失败:', e)
    error.value.weather = true
  } finally {
    loading.value.weather = false
  }
}

onMounted(() => {
  loadOverview()
  loadWeather()
  LYH_loadRegions()
})
onBeforeUnmount(() => LYH_regionRequest?.abort())

// ── 图表 Options ──

/** 美食类型与已有分类统计。 */
const foodTypeOption = computed(() => {
  if (LYH_foodView.value === 'category') {
    return LYH_countBar(overview.value.foods_by_category, C.orange)
  }
  const items = overview.value.foods_by_type || []
  if (!items.length) return null
  const typeLabels = { dish: '菜品', shop: '店铺' }
  return {
    animationDuration: 320,
    tooltip: { trigger: 'item', formatter: '{b}: {c} ({d}%)' },
    legend: { bottom: 0, textStyle: { fontSize: 12 } },
    series: [{
      type: 'pie',
      radius: ['50%', '72%'],
      center: ['50%', '45%'],
      itemStyle: { borderRadius: 4, borderColor: '#fff', borderWidth: 2 },
      label: { show: false },
      emphasis: { label: { show: true, fontSize: 16, fontWeight: 'bold' } },
      data: items.map((d, i) => ({
        name: typeLabels[d.type] || d.type,
        value: d.count,
        itemStyle: { color: [C.orange, C.gold, C.teal, C.red, C.blue][i % 5] },
      })),
    }],
  }
})

/** 饼图 — 非遗类型分布 */
const heritageTypeOption = computed(() => {
  const items = overview.value.heritages_by_type || []
  if (!items.length) return null
  return {
    tooltip: { trigger: 'item', formatter: '{b}: {c} ({d}%)' },
    legend: {
      orient: 'vertical', right: '5%', top: 'center',
      textStyle: { fontSize: 11 },
    },
    series: [{
      type: 'pie',
      radius: '68%',
      center: ['35%', '50%'],
      itemStyle: { borderRadius: 3, borderColor: '#fff', borderWidth: 1 },
      label: { show: false },
      emphasis: { label: { show: true, fontSize: 14, fontWeight: 'bold' } },
      data: items.map((d, i) => ({
        name: d.name,
        value: d.count,
        itemStyle: { color: [C.red, C.orange, C.gold, C.teal, C.blue, C.purple, C.green][i % 7] },
      })),
    }],
  }
})

const LYH_heritageOption = computed(() => {
  if (LYH_heritageView.value === 'type') return heritageTypeOption.value
  const LYH_rows = LYH_heritageView.value === 'region'
    ? overview.value.heritages_by_region
    : overview.value.heritages_by_level
  return LYH_countBar(LYH_rows, C.teal)
})

function LYH_countBar(LYH_rows, LYH_colour) {
  if (!LYH_rows?.length) return null
  const LYH_order = [...LYH_rows].sort((LYH_left, LYH_right) => LYH_right.count - LYH_left.count)
  return topBarOption(LYH_order.map(LYH_row => ({
    name: LYH_row.name || '未归类',
    view_count: LYH_row.count,
  })), LYH_colour)
}

/** 折线图 — 近 7 天活跃趋势 */
const activityOption = computed(() => {
  const items = overview.value.activity_7d || []
  if (!items.length) return null
  return {
    tooltip: { trigger: 'axis' },
    legend: { bottom: 0, textStyle: { fontSize: 12 } },
    grid: { left: '3%', right: '4%', bottom: '12%', top: '8%', containLabel: true },
    xAxis: {
      type: 'category',
      data: items.map(d => d.date?.slice(5) || d.date),  // MM-DD
      axisLabel: { fontSize: 11 },
    },
    yAxis: { type: 'value', axisLabel: { fontSize: 11 } },
    series: [
      {
        name: '社区帖子',
        type: 'line',
        smooth: true,
        data: items.map(d => d.posts),
        itemStyle: { color: C.red },
        areaStyle: { color: echartsGradient(C.red, 0.25, 0.02) },
      },
      {
        name: 'AI 咨询',
        type: 'line',
        smooth: true,
        data: items.map(d => d.chats),
        itemStyle: { color: C.blue },
        areaStyle: { color: echartsGradient(C.blue, 0.25, 0.02) },
      },
    ],
  }
})

/** 天气 — 双轴折线（温度各城 + 平均湿度） */
const weatherOption = computed(() => {
  if (!weatherData.value.length) return null
  // 按城市分组
  const byCity = {}
  weatherData.value.forEach(w => {
    const city = w.region || '未知'
    if (!byCity[city]) byCity[city] = []
    byCity[city].push(w)
  })
  const cities = Object.keys(byCity)
  // 取数据最多的城市的时间轴作为 x 轴
  const mainCity = cities.reduce((a, b) => byCity[a].length >= byCity[b].length ? a : b)
  const times = byCity[mainCity].map(w => {
    const t = new Date(w.record_time || w.time)
    return `${String(t.getHours()).padStart(2, '0')}:00`
  })

  const cityColors = [C.orange, C.red, C.teal, C.blue, C.gold]
  const series = cities.map((city, i) => ({
    name: `${city} 温度`,
    type: 'line',
    smooth: true,
    data: byCity[city].map(w => w.temperature ?? w.temp ?? 0),
    itemStyle: { color: cityColors[i % cityColors.length] },
    lineStyle: { width: 2 },
    symbol: 'circle',
    symbolSize: 4,
  }))

  // 平均湿度（所有城市平均）
  const avgHumidity = times.map((_, i) => {
    let sum = 0, count = 0
    cities.forEach(city => {
      const rec = byCity[city][i]
      if (rec) { sum += rec.humidity ?? rec.hum ?? 0; count++ }
    })
    return count > 0 ? Math.round(sum / count) : 0
  })

  series.push({
    name: '平均湿度',
    type: 'line',
    smooth: true,
    yAxisIndex: 1,
    data: avgHumidity,
    itemStyle: { color: C.blue },
    lineStyle: { type: 'dashed', width: 2 },
    symbol: 'diamond',
    symbolSize: 5,
  })

  return {
    tooltip: { trigger: 'axis', axisPointer: { type: 'cross' } },
    legend: { bottom: 0, textStyle: { fontSize: 11 } },
    grid: { left: '3%', right: '4%', bottom: '12%', top: '6%', containLabel: true },
    xAxis: { type: 'category', data: times, axisLabel: { fontSize: 11 } },
    yAxis: [
      { type: 'value', name: '°C', axisLabel: { fontSize: 11, formatter: '{value}°' } },
      { type: 'value', name: '%', axisLabel: { fontSize: 11, formatter: '{value}%' } },
    ],
    dataZoom: [
      { type: 'inside' },
      { type: 'slider', bottom: 26, height: 16, textStyle: { fontSize: 10 } },
    ],
    series,
  }
})

/** 横柱 — 热门美食 */
const topFoodsOption = computed(() => {
  const items = overview.value.top_foods || []
  if (!items.length) return null
  return topBarOption(items, C.orange)
})

/** 横柱 — 热门非遗 */
const topHeritagesOption = computed(() => {
  const items = overview.value.top_heritages || []
  if (!items.length) return null
  return topBarOption(items, C.red)
})

function topBarOption(items, color) {
  return {
    tooltip: { trigger: 'axis', axisPointer: { type: 'shadow' } },
    grid: { left: '3%', right: '6%', bottom: '2%', top: '4%', containLabel: true },
    xAxis: {
      type: 'value',
      axisLabel: {
        fontSize: 11,
        formatter: v => v >= 10000 ? (v / 10000).toFixed(1) + 'w' : v,
      },
    },
    yAxis: {
      type: 'category',
      data: items.map(d => d.name),
      axisLabel: { fontSize: 11, width: 112, overflow: 'truncate' },
      inverse: true,
    },
    series: [{
      type: 'bar',
      data: items.map(d => ({
        value: d.view_count,
        itemStyle: { color, borderRadius: [0, 4, 4, 0] },
      })),
      barMaxWidth: 22,
      label: {
        show: true,
        position: 'right',
        fontSize: 10,
        color: C.navy,
        formatter: p => p.value >= 10000 ? (p.value / 10000).toFixed(1) + 'w' : p.value,
      },
    }],
  }
}

// ── 工具函数 ──
function echartsGradient(hex, topAlpha, bottomAlpha) {
  const rgb = hexToRgb(hex)
  // 注意：不能在 computed 中引用 echarts（延迟到运行时才加载）
  // 返回一个函数式的渐变定义
  return {
    type: 'linear',
    x: 0, y: 0, x2: 0, y2: 1,
    colorStops: [
      { offset: 0, color: `rgba(${rgb.r},${rgb.g},${rgb.b},${topAlpha})` },
      { offset: 1, color: `rgba(${rgb.r},${rgb.g},${rgb.b},${bottomAlpha})` },
    ],
  }
}

function hexToRgb(hex) {
  const v = parseInt(hex.replace('#', ''), 16)
  return { r: (v >> 16) & 255, g: (v >> 8) & 255, b: v & 255 }
}
</script>

<style scoped>
.dashboard-page {
  --dash-paper: #fbf8ef;
  --dash-ink: #193a33;
  --dash-muted: #52635a;
  --dash-edge: #dedfd1;
  max-width: 1440px;
  margin: 0 auto;
  padding: 30px clamp(15px, 4vw, 60px) 58px;
  color: var(--dash-ink);
}

.page-header {
  background: #173b32;
  color: #fff7e6;
  border-radius: 12px;
  overflow: hidden;
}
.page-header__body {
  padding: clamp(17px, 3.4vw, 34px);
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 13px 22px;
  background: repeating-radial-gradient(ellipse at 119% 135%, transparent 0 13px, #c8d8b52d 14px 15px, transparent 16px 27px);
}
.page-header h1 {
  margin: 0;
  font: 700 clamp(1.68rem, 3.2vw, 2.85rem)/1.14 var(--font-display, 'Noto Serif SC', serif);
  letter-spacing: 0.035em;
  text-wrap: balance;
}
.dashboard-nav, .chart-switch { display: flex; flex-wrap: wrap; gap: 7px; }
.dashboard-nav a {
  padding: 6px 10px;
  border: 1px solid #b6c6a9a0;
  border-radius: 4px;
  color: #fff7e6;
  font-size: 0.82rem;
  text-decoration: none;
}
.dashboard-nav a:hover, .dashboard-nav a:focus-visible { background: #d8ebbd30; }

.dashboard-overview { margin: 13px 0 24px; }
.stat-grid {
  display: grid;
  grid-template-columns: repeat(5, minmax(0, 1fr));
  margin: 0;
  background: var(--dash-paper);
  border: 1px solid var(--dash-edge);
  border-radius: 8px;
  overflow: hidden;
}
.stat-card {
  display: flex;
  flex-direction: column-reverse;
  justify-content: center;
  gap: 5px;
  padding: 16px clamp(12px, 2vw, 24px);
  border-inline-start: 1px solid var(--dash-edge);
}
.stat-card:first-child { border-inline-start: 0; }
.stat-card dt { color: var(--dash-muted); font-size: 0.82rem; }
.stat-card dd { margin: 0; font-size: clamp(1.55rem, 2.4vw, 2.35rem); line-height: 1; font-weight: 750; font-variant-numeric: tabular-nums; }
.stat-card--food dd { color: #9b4c30; }
.stat-card--heritage dd { color: #1d6956; }
.stat-card--skeleton { min-height: 89px; background: #eceee1; }

.dashboard-section { margin-top: 32px; scroll-margin-top: 78px; }
.dashboard-section h2 {
  margin: 0 0 11px;
  padding-left: 12px;
  border-left: 3px solid #a95f3f;
  font: 700 1.38rem/1.2 var(--font-display, 'Noto Serif SC', serif);
}
.map-section { margin-top: 23px; }
.map-heading {
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  justify-content: space-between;
  gap: 4px 12px;
  margin-bottom: 11px;
}
.map-heading h2, .map-heading p { margin: 0; }
.map-heading p { color: var(--dash-muted); font-size: .84rem; }
.atlas-grid {
  display: grid;
  grid-template-columns: minmax(0, 1.75fr) minmax(280px, 1fr);
  background: #fffdf7;
  border: 1px solid var(--dash-edge);
  border-radius: 11px;
  overflow: hidden;
}
.atlas-panel { padding: 15px 17px 13px; min-width: 0; }
.atlas-city {
  margin: 0 0 10px;
  font: 700 1.31rem/1.3 var(--font-display, 'Noto Serif SC', serif);
  color: var(--dash-ink);
}
.atlas-resources { display: grid; gap: 8px; animation: atlas-enter 180ms ease-out both; }
.atlas-card {
  background: #f8f5eb;
  border: 1px solid var(--dash-edge);
  border-left: 3px solid #a46040;
  border-radius: 5px;
  padding: 7px 9px;
}
.atlas-card--heritage { border-left-color: #307963; }
.atlas-card--folk { border-left-color: #88783b; }
.atlas-card-heading { display: flex; justify-content: space-between; align-items: baseline; gap: 8px; }
.atlas-card h4 { margin: 0; font-size: .91rem; }
.atlas-count { font-size: 1.21rem; font-weight: 730; font-variant-numeric: tabular-nums; line-height: 1; }
.atlas-count small { font-size: .67rem; font-weight: 500; }
.atlas-card ul { list-style: none; margin: 4px 0 0; padding: 0; }
.atlas-card li { display: flex; justify-content: space-between; align-items: baseline; gap: 8px; font-size: .78rem; }
.atlas-card li span { min-width: 0; overflow-wrap: anywhere; }
.atlas-card li small { flex: 0 0 auto; max-width: 37%; color: var(--dash-muted); font-size: .69rem; }
.atlas-note, .atlas-foot { margin: 4px 0 0; color: var(--dash-muted); font-size: .73rem; }
.atlas-foot { margin-top: 9px; }
.atlas-error button { border: 1px solid var(--dash-edge); color: var(--dash-ink); background: #fffefa; cursor: pointer; }
@keyframes atlas-enter { from { opacity: .86; transform: translateY(3px); } to { opacity: 1; transform: none; } }
@media (prefers-reduced-motion: reduce) { .atlas-resources { animation: none; } }
.chart-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 13px; }
.chart-grid--trends { grid-template-columns: minmax(0, 0.85fr) minmax(0, 1.15fr); }
.chart-card {
  min-width: 0;
  padding: 13px 16px;
  border: 1px solid var(--dash-edge);
  border-radius: 8px;
  background: #fffdf7;
}
.chart-card--food { border-top: 3px solid #ad6747; }
.chart-heading {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  min-height: 37px;
  margin-bottom: 4px;
}
.chart-heading h3 { margin: 0; font-size: 1rem; }
.chart-switch { padding: 3px; background: #eaede4; border-radius: 5px; gap: 2px; }
.chart-switch button {
  border: 1px solid transparent;
  border-radius: 4px;
  padding: 5px 7px;
  background: transparent;
  color: var(--dash-ink);
  font: inherit;
  font-size: 0.75rem;
  cursor: pointer;
}
.chart-switch button:hover { border-color: #8da296; }
.chart-switch button[aria-pressed='true'] { background: #245d4c; color: #fff; }
.chart-switch button:focus-visible { outline: 2px solid #3a816b; outline-offset: 2px; }
.chart-body, .chart-skeleton, .chart-empty { height: 272px; width: 100%; }
.food-chart { position: relative; }
.food-chart__total {
  position: absolute;
  top: 45%;
  left: 50%;
  transform: translate(-50%, -50%);
  color: var(--dash-ink);
  font-weight: 750;
  font-size: 1.55rem;
  pointer-events: none;
}
.chart-skeleton { background: #edf0e7; border-radius: 4px; }
.chart-empty { display: grid; place-items: center; color: var(--dash-muted); font-size: 0.86rem; }
.dash-error { display: flex; flex-direction: column; align-items: start; gap: 8px; padding: 14px; }

@media (max-width: 740px) {
  .dashboard-page { padding-top: 16px; }
  .page-header__body { gap: 11px; }
  .atlas-grid { grid-template-columns: minmax(0, 1fr); }
  .atlas-panel { padding: 13px 11px; }
  .stat-grid { grid-template-columns: repeat(3, minmax(0, 1fr)); }
  .stat-card { border-block-end: 1px solid var(--dash-edge); }
  .stat-card:nth-child(3n + 1) { border-inline-start: 0; }
  .stat-card:nth-child(n + 4) { border-block-end: 0; }
  .dashboard-overview { margin-bottom: 25px; }
  .dashboard-section { margin-top: 24px; }
  .chart-grid, .chart-grid--trends { grid-template-columns: minmax(0, 1fr); }
  .chart-body, .chart-skeleton, .chart-empty { height: 260px; }
  .chart-card { padding-inline: 11px; }
}
</style>
