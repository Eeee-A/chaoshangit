import LYH_test from 'node:test'
import LYH_assert from 'node:assert/strict'
import { LYH_nights, LYH_withStays } from '../src/utils/LYH_overnight.js'
import { LYH_collectStops } from '../src/utils/LYH_collectStops.js'

const LYH_days = [1,2,3].map(LYH_day => ({day:LYH_day,activities:[{name:'站'+LYH_day,lng:116+LYH_day*.1,lat:23}]}))
const LYH_home = {name:'旅馆',lat:23.3,lng:116.4,LYH_stay_after_days:[1,2]}
LYH_test('连住两晚按夜次衔接，不改写原活动、不补第三晚',()=>{
  const LYH_stays = LYH_nights({days:LYH_days,hotels:[LYH_home,{name:'备选'}]})
  const LYH_output = LYH_withStays(LYH_days,LYH_stays)
  LYH_assert.deepEqual(LYH_output.map(LYH_d=>LYH_d.activities.map(LYH_a=>LYH_a.LYH_leg || LYH_a.name)),
    [['站1','arrival'],['departure','站2','arrival'],['departure','站3']])
  LYH_assert.equal(LYH_days[0].activities.length,1)
})
LYH_test('多候选、无坐标、缺日期、无住宿不生成虚假转场',()=>{
  for (const LYH_hotels of [[LYH_home,LYH_home],[{...LYH_home,lat:null}],[],[{...LYH_home,LYH_stay_after_days:undefined}]]) {
    const LYH_stays = LYH_nights({days:LYH_days,hotels:LYH_hotels})
    LYH_assert.deepEqual(LYH_withStays(LYH_days,LYH_stays),LYH_days)
  }
  LYH_assert.equal(LYH_nights({days:[LYH_days[0],LYH_days[2]],hotels:[LYH_home]})[0].arrival,false)
})
LYH_test('同址不重复查询，缺失一侧仅补其余有效路段',()=>{
  const LYH_stays = LYH_nights({days:LYH_days,hotels:[{...LYH_home,...LYH_days[0].activities[0]}]})
  LYH_assert.equal(LYH_withStays(LYH_days,LYH_stays)[0].activities.length,1)
  const LYH_partial = LYH_nights({days:[{day:1,activities:[]},LYH_days[1]],hotels:[LYH_home]})
  LYH_assert.equal(LYH_partial[0].arrival,false)
  LYH_assert.equal(LYH_partial[0].departure,true)
})
LYH_test('多分句意向、否定和重名点需要确认',()=>{
  const LYH_text='第一天先去广济桥拍照，开元寺，第二天想去汕头小公园和天后宫，不想去广济桥'
  const LYH_r=LYH_collectStops(LYH_text)
  LYH_assert.deepEqual(LYH_r.user_waypoints.map(LYH_p=>LYH_p.name),['开元寺','汕头小公园'])
  LYH_assert.deepEqual(LYH_r.pending,['天后宫'])
  LYH_assert.equal(LYH_collectStops('想去天后宫',[],{天后宫:{name:'天后宫',lng:116.4,lat:23.4}}).user_waypoints[0].lng,116.4)
})

LYH_test('手机转场的两端都留在搜索区与日期按钮之间',async()=>{
  const {LYH_legView} = await import('../src/utils/LYH_overnight.js')
  const LYH_path=[[116.63,23.66],[116.70,23.35]]
  const {center,zoom}=LYH_legView(LYH_path,390,780,174,536)
  const LYH_merc = LYH_lat => Math.asinh(Math.tan(LYH_lat * Math.PI/180))
  for(const LYH_p of LYH_path){
    const LYH_y=390+(LYH_merc(center[1])-LYH_merc(LYH_p[1]))*256*2**zoom/(2*Math.PI)
    LYH_assert.ok(LYH_y>=174 && LYH_y<=536)
  }
})
