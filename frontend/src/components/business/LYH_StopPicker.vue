<template>
  <div v-if="pending.length" class="folio-confirm">
    <div v-for="LYH_name in pending" :key="LYH_name">
      <button type="button" @click="LYH_search(LYH_name)">
        {{ choices[LYH_name]?.name ? '更换地点' : '确认地点' }} · {{ LYH_name }}
      </button>
      <small v-if="choices[LYH_name]?.name">{{ choices[LYH_name].address || choices[LYH_name].name }}</small>
      <small v-else>未定位，暂未加入指定途经点</small>
      <div v-if="LYH_open === LYH_name" aria-live="polite">
        <nav aria-label="选择地点所在城市">
          <button v-for="LYH_cityName in LYH_cities" type="button" :key="LYH_cityName"
            :aria-pressed="LYH_city === LYH_cityName" @click="LYH_search(LYH_name,LYH_cityName)">{{ LYH_cityName }}</button>
        </nav>
        <small v-if="LYH_note">{{ LYH_note }}</small>
        <button v-for="LYH_p in LYH_results" :key="LYH_p.id" type="button"
          @click="LYH_emit('choose',LYH_name,LYH_p); LYH_open=''">
          {{ LYH_p.name }}<small>{{ LYH_p.address }}</small>
        </button>
        <button type="button" @click="LYH_open=''">收起</button>
      </div>
    </div>
  </div>
</template>
<script setup>
import { ref } from 'vue'
import { loadAMap } from '@/utils/loadAmap'
import { isInChaoshanRegion } from '@/utils/geo'
defineProps({pending:Array, choices:Object})
const LYH_emit = defineEmits(['choose'])
const LYH_open = ref('')
const LYH_results = ref([])
const LYH_note = ref('')
const LYH_cities = ['汕头','潮州','揭阳','汕尾']
const LYH_city = ref('')
let LYH_seq = 0
async function LYH_search(LYH_name, LYH_region = LYH_cities.find(LYH_c => LYH_name.startsWith(LYH_c)) || '汕头') {
  LYH_city.value = LYH_region
  LYH_open.value = LYH_name
  LYH_results.value = []
  LYH_note.value = '正在按城市查询…'
  const LYH_ticket = ++LYH_seq
  const LYH_timer = setTimeout(() => {
    if (LYH_seq === LYH_ticket) { LYH_seq++; LYH_note.value = '查询超时，请重试或在地图上选点。' }
  }, 10000)
  try {
    const LYH_sdk = await loadAMap()
    LYH_sdk.plugin('AMap.PlaceSearch', () => {
      if (LYH_seq !== LYH_ticket) return
      const LYH_lookup = new LYH_sdk.PlaceSearch({city:LYH_region+'市',citylimit:true,pageSize:20})
      LYH_lookup.search(LYH_name,(LYH_status,LYH_data) => {
        clearTimeout(LYH_timer)
        if (LYH_seq !== LYH_ticket) return
        LYH_results.value = (LYH_data?.poiList?.pois || []).map(LYH_p => ({
          id:LYH_p.id, name:LYH_p.name, lng:+LYH_p.location?.lng, lat:+LYH_p.location?.lat,
          address:[LYH_p.cityname || LYH_region,LYH_p.adname || LYH_p.district,LYH_p.address].filter(Boolean).join(' ')
        })).filter(LYH_p => isInChaoshanRegion(LYH_p.lng,LYH_p.lat)).slice(0,5)
        LYH_note.value = LYH_results.value.length ? '请按地址选择' : LYH_status === 'error' ?
          '搜索暂不可用，请稍后重试。' : '未找到匹配地点，请补充城市或街道。'
      })
    })
  } catch {
    clearTimeout(LYH_timer)
    if (LYH_seq === LYH_ticket) LYH_note.value = '搜索暂不可用，请稍后重试。'
  }
}
</script>
