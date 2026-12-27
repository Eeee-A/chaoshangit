import { createApp } from 'vue'
import { createPinia } from 'pinia'
import ECharts from 'vue-echarts'
import { use } from 'echarts/core'
import { CanvasRenderer } from 'echarts/renderers'
import { LineChart, BarChart, PieChart } from 'echarts/charts'
import {
  GridComponent,
  TooltipComponent,
  LegendComponent,
  DataZoomComponent,
} from 'echarts/components'

import App from './App.vue'
import JourneyMark from './components/common/JourneyMark.vue'
import router from './router'
import './assets/styles/global.css'
import './assets/styles/element-override.css'

// ECharts 按需注册
use([CanvasRenderer, LineChart, BarChart, PieChart, GridComponent, TooltipComponent, LegendComponent, DataZoomComponent])

const app = createApp(App)

app.use(createPinia())
app.use(router)

// 全局注册 ECharts 组件
app.component('v-chart', ECharts)
app.component('JourneyMark', JourneyMark)

// Element Plus 图标通过 unplugin-vue-components 按需导入
// 不再全量注册 @element-plus/icons-vue（~300+ 图标 → Tree-shaken）

app.mount('#app')
