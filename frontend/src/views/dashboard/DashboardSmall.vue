<template>
  <div class="dashboard-page">
    <!-- 页面标题 -->
    <div class="page-header">
      <h1 class="display-text--section">📊 数据大屏</h1>
      <p>潮汕文化平台实时数据概览</p>
      <div class="section-divider section-divider--left"></div>
    </div>

    <!-- 概览卡片 -->
    <div v-if="loading.overview" class="stat-grid">
      <div v-for="n in 5" :key="n" class="stat-card stat-card--skeleton">
        <span class="skeleton-line skeleton-line--lg"></span>
        <span class="skeleton-line skeleton-line--sm"></span>
      </div>
    </div>
    <div v-else-if="error.overview" class="dash-error">
      <el-alert type="error" title="概览数据加载失败" :closable="false" show-icon />
      <el-button size="small" @click="loadOverview" class="retry-btn">重新加载</el-button>
    </div>
    <div v-else class="stat-grid">
      <div class="stat-card stat-card--food">
        <span class="stat-icon">🍲</span>
        <div class="stat-info">
          <strong>{{ overview.total_foods }}</strong>
          <span>美食条目</span>
        </div>
      </div>
      <div class="stat-card stat-card--heritage">
        <span class="stat-icon">🎭</span>
        <div class="stat-info">
          <strong>{{ overview.total_heritages }}</strong>
          <span>非遗项目</span>
        </div>
      </div>
      <div class="stat-card stat-card--event">
        <span class="stat-icon">🎪</span>
        <div class="stat-info">
          <strong>{{ overview.total_events }}</strong>
          <span>民俗活动</span>
        </div>
      </div>
      <div class="stat-card stat-card--post">
        <span class="stat-icon">💬</span>
        <div class="stat-info">
          <strong>{{ overview.total_posts }}</strong>
          <span>社区动态</span>
        </div>
      </div>
      <div class="stat-card stat-card--chat">
        <span class="stat-icon">🤖</span>
        <div class="stat-info">
          <strong>{{ overview.today_chats }}</strong>
          <span>今日 AI 咨询</span>
        </div>
      </div>
    </div>

    <!-- 图表区域 -->
    <div class="chart-grid">
      <!-- 美食类型分布 → 环形图 -->
      <div class="chart-card">
        <h3>🥧 美食类型分布</h3>
        <div v-if="loading.overview" class="chart-skeleton"></div>
        <div v-else-if="!foodTypeOption" class="chart-empty">暂无数据</div>
        <v-chart v-else :option="foodTypeOption" autoresize class="chart-body" />
      </div>

      <!-- 非遗地域分布 → 横向柱状图 -->
      <div class="chart-card">
        <h3>🏛️ 非遗地域分布</h3>
        <div v-if="loading.overview" class="chart-skeleton"></div>
        <div v-else-if="!heritageRegionOption" class="chart-empty">暂无数据</div>
        <v-chart v-else :option="heritageRegionOption" autoresize class="chart-body" />
      </div>

      <!-- 非遗类型分布 → 饼图 -->
      <div class="chart-card">
        <h3>🎭 非遗类型分布</h3>
        <div v-if="loading.overview" class="chart-skeleton"></div>
        <div v-else-if="!heritageTypeOption" class="chart-empty">暂无数据</div>
        <v-chart v-else :option="heritageTypeOption" autoresize class="chart-body" />
      </div>

      <!-- 近7天活跃趋势 → 折线图 -->
      <div class="chart-card">
        <h3>📈 近 7 天活跃趋势</h3>
        <div v-if="loading.overview" class="chart-skeleton"></div>
        <div v-else-if="!activityOption" class="chart-empty">暂无数据</div>
        <v-chart v-else :option="activityOption" autoresize class="chart-body" />
      </div>

      <!-- 天气趋势 → 全宽双轴折线 -->
      <div class="chart-card chart-card--full">
        <h3>🌤️ 潮汕各地气温趋势（24h）</h3>
        <div v-if="loading.weather" class="chart-skeleton"></div>
        <div v-else-if="error.weather" class="dash-error">
          <el-alert type="warning" title="天气数据加载失败" :closable="false" show-icon />
          <el-button size="small" @click="loadWeather" class="retry-btn">重试</el-button>
        </div>
        <div v-else-if="!weatherOption" class="chart-empty">暂无天气数据</div>
        <v-chart v-else :option="weatherOption" autoresize class="chart-body chart-body--tall" />
      </div>

      <!-- 热门美食 Top 8 → 横向柱状图 -->
      <div class="chart-card">
        <h3>🔥 热门美食 Top 8</h3>
        <div v-if="loading.overview" class="chart-skeleton"></div>
        <div v-else-if="!topFoodsOption" class="chart-empty">暂无数据</div>
        <v-chart v-else :option="topFoodsOption" autoresize class="chart-body" />
      </div>

      <!-- 热门非遗 Top 8 → 横向柱状图 -->
      <div class="chart-card">
        <h3>🏛️ 热门非遗 Top 8</h3>
        <div v-if="loading.overview" class="chart-skeleton"></div>
        <div v-else-if="!topHeritagesOption" class="chart-empty">暂无数据</div>
        <v-chart v-else :option="topHeritagesOption" autoresize class="chart-body" />
      </div>
    </div>

    <!-- 底部说明 -->
    <p class="dash-footer">数据实时更新 · 由潮汕文化平台提供</p>
  </div>
</template>

<script setup>
import { ref, computed, onMounted } from 'vue'
import { dashboardApi } from '@/api/dashboard'

// ── 品牌色板 ──
const C = {
  red: '#C0392B',
  orange: '#E67E22',
  gold: '#D4A017',
  teal: '#16A085',
  navy: '#2C3E50',
  blue: '#3498DB',
  green: '#27AE60',
  purple: '#8E44AD',
}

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
})

// ── 图表 Options ──

/** 环形图 — 美食类型 dish vs shop */
const foodTypeOption = computed(() => {
  const items = overview.value.foods_by_type || []
  if (!items.length) return null
  const typeLabels = { dish: '菜品', shop: '店铺' }
  return {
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

/** 横向柱状图 — 非遗地域分布 */
const heritageRegionOption = computed(() => {
  const items = overview.value.heritages_by_region || []
  if (!items.length) return null
  return {
    tooltip: { trigger: 'axis', axisPointer: { type: 'shadow' } },
    grid: { left: '3%', right: '8%', bottom: '2%', top: '4%', containLabel: true },
    xAxis: { type: 'value', axisLabel: { fontSize: 11 } },
    yAxis: {
      type: 'category',
      data: items.map(d => d.name),
      axisLabel: { fontSize: 12 },
      inverse: true,
    },
    series: [{
      type: 'bar',
      data: items.map((d, i) => ({
        value: d.count,
        itemStyle: {
          color: [C.red, C.orange, C.gold, C.teal][i % 4],
          borderRadius: [0, 4, 4, 0],
        },
      })),
      barMaxWidth: 28,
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
      data: items.map(d => d.name.length > 8 ? d.name.slice(0, 8) + '…' : d.name),
      axisLabel: { fontSize: 11 },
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
        color: '#999',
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
  max-width: 1200px;
  margin: 0 auto;
  padding: var(--space-2xl) var(--space-md);
}

/* ── 页面标题 ── */
.page-header { margin-bottom: var(--space-2xl); }
.page-header h1 { font-size: var(--fs-2xl); color: var(--ink); margin: 0 0 var(--space-xs); }
.page-header p { color: var(--muted); margin: 0 0 var(--space-md); }

/* ── 概览卡片 ── */
.stat-grid {
  display: grid;
  grid-template-columns: repeat(5, 1fr);
  gap: var(--space-lg);
  margin-bottom: var(--space-2xl);
}

.stat-card {
  background: var(--surface);
  border-radius: 16px;
  padding: var(--space-lg) var(--space-xl);
  display: flex;
  align-items: center;
  gap: var(--space-md);
  box-shadow: 0 2px 8px oklch(0 0 0 / 0.03);
  transition: transform 0.2s, box-shadow 0.2s;
  border-left: 4px solid transparent;
}
.stat-card:hover {
  transform: translateY(-2px);
  box-shadow: 0 6px 20px oklch(0 0 0 / 0.08);
}
.stat-card--food { border-left-color: #E67E22; }
.stat-card--heritage { border-left-color: #C0392B; }
.stat-card--event { border-left-color: #D4A017; }
.stat-card--post { border-left-color: #2C3E50; }
.stat-card--chat { border-left-color: #3498DB; }

.stat-icon { font-size: 36px; flex-shrink: 0; }
.stat-info strong {
  display: block;
  font-size: 1.8rem;
  color: var(--ink);
  line-height: 1.2;
}
.stat-info span {
  font-size: var(--fs-sm);
  color: var(--muted);
}

/* 骨架屏卡片 */
.stat-card--skeleton {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: var(--space-sm);
  padding: var(--space-xl);
}
.skeleton-line {
  display: block;
  background: linear-gradient(90deg, oklch(0 0 0 / 0.06), oklch(0 0 0 / 0.1), oklch(0 0 0 / 0.06));
  background-size: 200% 100%;
  animation: shimmer 1.5s ease-in-out infinite;
  border-radius: 8px;
}
.skeleton-line--lg { width: 60px; height: 28px; }
.skeleton-line--sm { width: 80px; height: 14px; }

@keyframes shimmer {
  0% { background-position: 200% 0; }
  100% { background-position: -200% 0; }
}

/* ── 图表网格 ── */
.chart-grid {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: var(--space-xl);
}

.chart-card {
  background: var(--surface);
  border-radius: 16px;
  padding: var(--space-lg) var(--space-xl);
  box-shadow: 0 2px 8px oklch(0 0 0 / 0.03);
  transition: transform 0.2s, box-shadow 0.2s;
}
.chart-card:hover {
  transform: translateY(-2px);
  box-shadow: 0 6px 24px oklch(0 0 0 / 0.08);
}
.chart-card h3 {
  font-size: var(--fs-base);
  color: var(--ink);
  margin: 0 0 var(--space-md);
  font-weight: 600;
}

.chart-card--full {
  grid-column: 1 / -1;
}

.chart-body { height: 300px; width: 100%; }
.chart-body--tall { height: 380px; }

/* 图表骨架屏 */
.chart-skeleton {
  height: 300px;
  background: linear-gradient(90deg, oklch(0 0 0 / 0.03), oklch(0 0 0 / 0.06), oklch(0 0 0 / 0.03));
  background-size: 200% 100%;
  animation: shimmer 1.5s ease-in-out infinite;
  border-radius: 12px;
}

.chart-empty {
  height: 300px;
  display: flex;
  align-items: center;
  justify-content: center;
  color: var(--muted);
  font-size: var(--fs-sm);
}

/* ── 错误 / 重试 ── */
.dash-error {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: var(--space-md);
  padding: var(--space-xl);
}
.retry-btn { margin-top: var(--space-sm); }

/* ── 底部 ── */
.dash-footer {
  text-align: center;
  color: var(--muted);
  font-size: var(--fs-xs);
  margin-top: var(--space-2xl);
  padding-top: var(--space-lg);
  border-top: 1px solid oklch(0 0 0 / 0.06);
}

/* ── 移动端 ── */
@media (max-width: 768px) {
  .dashboard-page { padding: var(--space-lg) var(--space-sm); }

  .stat-grid {
    grid-template-columns: repeat(2, 1fr);
    gap: var(--space-sm);
  }
  .stat-card {
    padding: var(--space-md);
    flex-direction: column;
    text-align: center;
    gap: var(--space-xs);
  }
  .stat-icon { font-size: 28px; }
  .stat-info strong { font-size: 1.4rem; }

  .chart-grid {
    grid-template-columns: 1fr;
    gap: var(--space-md);
  }
  .chart-card--full { grid-column: 1; }

  .chart-body { height: 260px; }
  .chart-body--tall { height: 300px; }
  .chart-skeleton, .chart-empty { height: 260px; }
}

@media (max-width: 480px) {
  .stat-grid { grid-template-columns: repeat(2, 1fr); }
}
</style>
