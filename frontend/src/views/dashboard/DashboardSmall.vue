<template>
  <div class="dashboard-page">
    <header class="LYH_mast LYH_chartMast">
      <div><small>潮汕旅行志　·　三城图录</small>
        <h1>潮汕文化图志</h1>
      </div>
        <nav class="LYH_anchors" aria-label="跳转到数据分区">
          <a href="#dashboard-map">地区地图 <span aria-hidden="true">↘</span></a>
          <a href="#dashboard-resources">资源分布 <span aria-hidden="true">↘</span></a>
          <a href="#dashboard-trends">七日趋势 <span aria-hidden="true">↘</span></a>
          <a href="#dashboard-rankings">人气榜单 <span aria-hidden="true">↘</span></a>
        </nav>
    </header>

    <section aria-label="平台概览" class="dashboard-overview" :aria-busy="loading.overview">
      <div v-if="loading.overview" class="LYH_digits" aria-hidden="true">
        <div v-for="n in 6" :key="n" class="LYH_digit LYH_digitLoading"></div>
      </div>
      <div v-else-if="error.overview" class="dash-error">
        <el-alert type="error" title="概览数据加载失败" :closable="false" show-icon />
        <el-button size="small" @click="loadOverview">重新加载</el-button>
      </div>
      <dl v-else class="LYH_digits">
        <div v-for="LYH_item in LYH_metrics" :key="LYH_item.key" class="LYH_digit" @pointermove="LYH_light">
          <dt>{{ LYH_item.label }}</dt>
          <dd><LYH_Count :value="overview[LYH_item.key]" /></dd>
        </div>
      </dl>
    </section>

    <section id="dashboard-map" class="dashboard-section map-section" aria-labelledby="dashboard-map-title">
      <div class="map-heading">
        <h2 id="dashboard-map-title">三城风物</h2>
        <p>点选城市看条目，切换类别比三城</p>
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
            <div class="LYH_kinds">
              <button v-for="(LYH_card, LYH_i) in LYH_regionCards" :key="LYH_card.kind"
                :aria-pressed="LYH_focus === LYH_i" @click="LYH_focus = LYH_i">
                {{ LYH_card.title }} <LYH_Count :value="LYH_card.count" />
              </button>
            </div>
            <div class="LYH_compare">
              <div class="LYH_sealGraph" aria-hidden="true">
                <svg viewBox="0 0 120 120">
                  <circle cx="60" cy="60" r="48" stroke="#e2d7be" stroke-width="13" fill="none"/>
                  <circle v-for="LYH_row in LYH_slices" :key="LYH_row.name" cx="60" cy="60" r="48"
                    pathLength="100" fill="none" :stroke="LYH_row.color"
                    :stroke-width="LYH_city === LYH_row.name ? 17 : 13"
                    :opacity="!LYH_city || LYH_city === LYH_row.name ? 1 : .38"
                    :stroke-dasharray="Math.max(0,LYH_row.share*100-0.8)+' 100'"
                    :stroke-dashoffset="-LYH_row.offset" transform="rotate(-90 60 60)" />
                  <circle cx="60" cy="60" r="58" stroke="#a68248" stroke-dasharray=".5 3.3" fill="none"/>
                </svg>
                <div><small>{{ LYH_city || '三市合计' }}</small><b>{{ LYH_selectedShare }}</b></div>
              </div>
              <div class="LYH_bars" role="group" :aria-label="LYH_subject.title+'三市对比'">
                <button v-for="LYH_row in LYH_rows" :key="LYH_row.name" :aria-pressed="LYH_city === LYH_row.name"
                  @click="LYH_city = LYH_city === LYH_row.name ? '' : LYH_row.name">
                  <span>{{ LYH_row.name }}</span><i><b :style="{transform:'scaleX('+LYH_row.share+')',background:LYH_row.color}"></b></i>
                  <LYH_Count :value="LYH_row.count" /><small>{{ (LYH_row.share*100).toFixed(1) }}%</small>
                </button>
              </div>
            </div>
            <div v-if="LYH_readout" class="LYH_readout" aria-live="polite"><span>三城对读</span><b :key="LYH_focus+'-'+LYH_city">{{ LYH_readout }}</b></div>
            <p class="LYH_scope">{{ LYH_subject.scope || (LYH_focus === 2 ? '按归属地统计，另有跨市民俗 ' + (LYH_regions.sharedFolk?.count ?? 0) + ' 项' : '按归属地统计非遗项目') }}</p>
            <div :key="LYH_city + LYH_focus" class="LYH_samples">
              <div v-for="(LYH_item, LYH_i) in LYH_subject.items" :key="LYH_i">
                <span>{{ LYH_item.name }}</span><small>{{ LYH_item.label }}</small>
              </div>
              <p v-if="!LYH_subject.items.length">暂无明确归属本地区的条目</p>
            </div>
          </template>
        </aside>
      </div>
    </section>

    <section id="dashboard-resources" class="dashboard-section" aria-labelledby="dashboard-resources-title">
      <h2 id="dashboard-resources-title">全域资源分布</h2>
      <div class="chart-grid">
        <article v-lyh-reveal @pointermove="LYH_light" class="chart-card chart-card--food">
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

        <article v-lyh-reveal @pointermove="LYH_light" class="chart-card">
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

    <section id="dashboard-trends" class="dashboard-section" aria-labelledby="dashboard-trends-title">
      <h2 id="dashboard-trends-title">近期趋势</h2>
      <div class="chart-grid chart-grid--trends">
        <article v-lyh-reveal @pointermove="LYH_light" class="chart-card">
          <div class="chart-heading"><h3>七日来信</h3></div>
          <div v-if="loading.overview" class="chart-skeleton"></div>
          <div v-else-if="error.overview || !overview.activity_7d" class="chart-empty">暂无活跃数据</div>
          <LYH_Week v-else :rows="LYH_activityWeek(overview.activity_7d)" />
        </article>
        <article v-lyh-reveal @pointermove="LYH_light" class="chart-card">
          <div class="chart-heading"><h3>各地气温与湿度</h3><small v-if="LYH_weather" class="LYH_period">{{ LYH_weather.times[0] }} 至 {{ LYH_weather.times.at(-1) }}</small></div>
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
        <article v-lyh-reveal v-for="LYH_list in LYH_rankings" :key="LYH_list.label" class="chart-card LYH_rank">
          <div class="chart-heading"><h3>{{ LYH_list.label }}浏览量前 8</h3><small>点击查阅</small></div>
          <div v-if="loading.overview" class="chart-skeleton"></div>
          <p v-else-if="!LYH_list.items?.length" class="chart-empty">暂无榜单</p>
          <ol v-else class="LYH_ranks">
            <li v-for="(LYH_hit, LYH_i) in LYH_list.items" :key="LYH_i">
              <router-link :to="{path:'/search',query:{keyword:LYH_hit.name}}">
                <em>{{ String(LYH_i+1).padStart(2, '0') }}</em>
                <span>{{ LYH_hit.name }}</span>
                <i aria-hidden="true" :style="{ '--fraction': (LYH_hit.view_count ?? 0) / (LYH_list.items[0].view_count || 1) }"></i>
                <b>{{ (LYH_hit.view_count ?? 0).toLocaleString('zh-CN') }}</b>
              </router-link>
            </li>
          </ol>
        </article>
      </div>
    </section>
  </div>
</template>

<script setup>
import { LYH_climate, LYH_activityWeek } from './LYH_series'
import LYH_Week from './LYH_Week.vue'
import LYH_Count from './LYH_Count.vue'
function LYH_light(LYH_event) {
  if (LYH_event.pointerType !== 'mouse' || LYH_quiet) return
  const LYH_node = LYH_event.currentTarget
  const LYH_box = LYH_node.getBoundingClientRect()
  LYH_node.style.setProperty('--lx', LYH_event.clientX - LYH_box.left + 'px')
  LYH_node.style.setProperty('--ly', LYH_event.clientY - LYH_box.top + 'px')
}
import { ref, computed, onMounted, onBeforeUnmount } from 'vue'
import { dashboardApi } from '@/api/dashboard'
import LYH_ChaoshanMap from './LYH_ChaoshanMap.vue'

// ── 品牌色板 ──
const vLyhReveal = {
  mounted(LYH_el) {
    if (LYH_quiet || !window.IntersectionObserver) return
    const LYH_observer = new IntersectionObserver(LYH_entries => {
      if (!LYH_entries[0].isIntersecting) return
      LYH_el.classList.add('LYH_in')
      LYH_observer.disconnect()
    }, { threshold: .12 })
    LYH_el.LYH_observer = LYH_observer
    LYH_observer.observe(LYH_el)
  },
  unmounted(LYH_el) { LYH_el.LYH_observer?.disconnect() }
}
const LYH_quiet = window.matchMedia('(prefers-reduced-motion: reduce)').matches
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
  { key: 'total_foods', label: '平台美食' },
  { key: 'total_heritages', label: '非遗项目' },
  { key: 'total_events', label: '民俗活动' },
  { key: 'total_users', label: '用户档案' },
  { key: 'total_posts', label: '社区手记' },
  { key: 'today_chats', label: '今日消息' },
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
    { kind: 'food', title: LYH_useCatalogue ? '路线餐饮' : '美食', unit: '条', ...LYH_summary(LYH_useCatalogue ? 'catalogueFood' : 'food'),
      scope: LYH_useCatalogue ? '餐饮按路线目录计，平台美食已定位 ' + LYH_platformFood.count + ' 条' : '平台已定位美食' },
    { kind: 'heritage', title: '非遗', unit: '项', ...LYH_summary('heritage') },
    { kind: 'folk', title: '民俗', unit: '项', ...LYH_summary('folk') },
  ]
})

const LYH_focus = ref(1)
const LYH_subject = computed(() => LYH_regionCards.value[LYH_focus.value])
const LYH_rows = computed(() => {
  const LYH_key = LYH_focus.value === 0 && LYH_regions.value.catalogueVersion ? 'catalogueFood' : LYH_subject.value.kind
  const LYH_items = Object.entries(LYH_regions.value.cities).map(([LYH_name, LYH_cityData]) => ({
    name: LYH_name, count: LYH_cityData[LYH_key]?.count || 0,
    color: ({ 汕头: '#b66a39', 潮州: '#337876', 揭阳: '#819550' })[LYH_name]
  }))
  const LYH_total = LYH_items.reduce((LYH_sum, LYH_item) => LYH_sum + LYH_item.count, 0)
  return LYH_items.map(LYH_item => ({ ...LYH_item, share: LYH_item.count / (LYH_total || 1) }))
})

const LYH_readout = computed(() => {
  const LYH_ranked = [...LYH_rows.value].sort((LYH_a,LYH_b) => LYH_b.count - LYH_a.count)
  const LYH_first = LYH_ranked[0]
  if (!LYH_first?.count || LYH_ranked.length < 2) return ''
  const LYH_at = Math.max(0, LYH_ranked.findIndex(LYH_r => LYH_r.name === LYH_city.value))
  const LYH_row = LYH_ranked[LYH_at]
  const LYH_peer = LYH_at ? LYH_first : LYH_ranked[1]
  const LYH_diff = LYH_row.count - LYH_peer.count
  return LYH_row.name + (LYH_diff ? '比'+LYH_peer.name+(LYH_diff>0?'多':'少')+Math.abs(LYH_diff).toLocaleString('zh-CN')+' 条' : '与'+LYH_peer.name+'收录数相同')
})

const LYH_slices = computed(() => {
  let LYH_offset = 0
  return LYH_rows.value.map(LYH_row => {
    const LYH_slice = { ...LYH_row, offset: LYH_offset }
    LYH_offset += 100 * LYH_row.share
    return LYH_slice
  })
})
const LYH_selectedShare = computed(() => {
  const LYH_selected = LYH_rows.value.find(LYH_item => LYH_item.name === LYH_city.value)
  return LYH_selected ? (100*LYH_selected.share).toFixed(1)+'%' : LYH_subject.value.count.toLocaleString('zh-CN')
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
    const data = await dashboardApi.weather({ limit: 168 })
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
    animationDuration: LYH_quiet ? 0 : 420,
    animation: !LYH_quiet,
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
    animation: !LYH_quiet,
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

/** 天气 — 双轴折线（温度各城 + 平均湿度） */
const LYH_weather = computed(() => LYH_climate(weatherData.value))
const weatherOption = computed(() => {
  if (!LYH_weather.value) return null
  const { times, humidity: avgHumidity } = LYH_weather.value
  const LYH_colors = [C.orange, C.red, C.teal, C.blue, C.gold]
  const series = LYH_weather.value.series.map((LYH_city, LYH_i) => ({
    ...LYH_city, type: 'line', smooth: false,
    itemStyle: { color: LYH_colors[LYH_i % LYH_colors.length] },
    lineStyle: { width: 2 }, symbol: 'circle', symbolSize: 4,
  }))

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
    animation: !LYH_quiet,
    tooltip: { trigger: 'axis', axisPointer: { type: 'cross' } },
    legend: { type: 'scroll', bottom: 0, textStyle: { fontSize: 12 } },
    grid: { left: '3%', right: '4%', bottom: 59, top: 26, containLabel: true },
    xAxis: { type: 'category', data: times, axisLabel: { fontSize: 11, hideOverlap: true, formatter: LYH_t => LYH_t.slice(-5) } },
    yAxis: [
      { type: 'value', name: '°C', axisLabel: { fontSize: 11, formatter: '{value}°' } },
      { type: 'value', name: '%', axisLabel: { fontSize: 11, formatter: '{value}%' } },
    ],
    dataZoom: [
      { type: 'slider', bottom: 26, height: 16, textStyle: { fontSize: 10 } },
    ],
    series,
  }
})

const LYH_rankings = computed(() => [
  { label: '美食', items: overview.value.top_foods },
  { label: '非遗', items: overview.value.top_heritages }
])

function topBarOption(items, color) {
  return {
    animation: !LYH_quiet,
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

.dashboard-overview { margin: 13px 0 24px; }
.LYH_digitLoading { min-height: 46px; background: #ffffff0a; }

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
.atlas-error button { border: 1px solid var(--dash-edge); color: var(--dash-ink); background: #fffefa; cursor: pointer; }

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

  .atlas-grid { grid-template-columns: minmax(0, 1fr); }
  .atlas-panel { padding: 13px 11px; }

  .dashboard-overview { margin-bottom: 25px; }
  .dashboard-section { margin-top: 24px; }
  .chart-grid, .chart-grid--trends { grid-template-columns: minmax(0, 1fr); }
  .chart-body, .chart-skeleton, .chart-empty { height: 260px; }
  .chart-card { padding-inline: 11px; }
}
</style>
