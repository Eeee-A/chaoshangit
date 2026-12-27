import LYH_test from 'node:test'
import LYH_assert from 'node:assert/strict'
import { LYH_schedule, LYH_reviewRoads, LYH_dayWindows } from '../src/utils/LYH_schedule.js'
const LYH_stop = (LYH_time,LYH_hours='24小时营业')=>({time:LYH_time,name:LYH_time,lat:23.5,lng:116.7,duration:'约 50 分钟',LYH_place_info:{hours:LYH_hours}})
const LYH_plan = () => ({hotels:[{name:'住宿',lat:23.6,lng:116.8,LYH_stay_after_days:[1]}],
  days:[{day:1,activities:[LYH_stop('18:00')]},{day:2,activities:[LYH_stop('08:45'),LYH_stop('10:00'),LYH_stop('12:00')]}]})
const LYH_routes = (LYH_min=75)=>[{day:1,waypoints:[{},{LYH_leg:'arrival'}],LYH_minutes:[15]},
  {day:2,waypoints:[{LYH_leg:'departure'},{},{},{}],LYH_minutes:[LYH_min,10,10]}]
LYH_test('跨市转场影响前两站，午餐前吸收延迟，不改原对象',()=>{
 const LYH_source=LYH_plan()
 const LYH_out=LYH_schedule(LYH_source,LYH_routes())
 LYH_assert.deepEqual(LYH_out.days[1].activities.map(LYH_a=>LYH_a.time),['09:30','10:30','12:00'])
 LYH_assert.equal(LYH_source.days[1].activities[0].time,'08:45')
 LYH_assert.equal(LYH_out.LYH_schedule.rows[0].checkin,'19:05')
})
LYH_test('保留锁定站和无法满足营业时间的原日程，报告冲突',()=>{
 for(const LYH_case of ['lock','hours','return','road']){
  const LYH_p=LYH_plan()
  if(LYH_case==='lock')LYH_p.LYH_locked_activities=[{LYH_day:2,LYH_time:'10:00'}]
  if(LYH_case==='hours')LYH_p.days[1].activities[0]=LYH_stop('08:45','07:00-10:00')
  if(LYH_case==='return')LYH_p.LYH_requirements={LYH_last_return:'12:30'}
  const LYH_out=LYH_schedule(LYH_p,LYH_routes(LYH_case==='road'?null:75))
  LYH_assert.ok(LYH_out.LYH_schedule.rows[1].issue)
  LYH_assert.deepEqual(LYH_out.days[1],LYH_p.days[1])
 }
})
LYH_test('午休、预留时段与跨午夜营业时间',()=>{
 const LYH_p=LYH_plan()
 LYH_p.LYH_requirements={LYH_free_periods:[{day:2,period:'上午'}]}
 LYH_p.days[1].activities[0]=LYH_stop('08:45','08:00-12:15 14:00-01:00')
 LYH_assert.equal(LYH_schedule(LYH_p,LYH_routes()).days[1].activities[0].time,'14:00')
})

LYH_test('不同出发节奏与深夜入住',()=>{
 const LYH_p = LYH_plan()
 LYH_assert.equal(LYH_schedule(LYH_p,LYH_routes(),'09:00',20,8).LYH_schedule.rows[1].first,'10:35')
 LYH_p.days[0].activities[0].time='22:00'
 LYH_assert.equal(LYH_schedule(LYH_p,LYH_routes(),'07:00',0,10).LYH_schedule.rows[1].first,'10:20')
})

LYH_test('留空时段也不安排酒店转场',()=>{
 const LYH_p = LYH_plan()
 LYH_p.LYH_requirements={LYH_free_periods:[{day:2,period:'上午'}]}
 const LYH_row = LYH_schedule(LYH_p,LYH_routes()).LYH_schedule.rows[1]
 LYH_assert.equal(LYH_row.leave,'12:00')
 LYH_assert.equal(LYH_row.first,'13:30')
})

LYH_test('重开时对比最新车程，保留原路书及个人节奏，采纳后再次核对无漂移',()=>{
 const LYH_old=LYH_schedule(LYH_plan(),LYH_routes(75),'08:00',15,9)
 const LYH_original=JSON.stringify(LYH_old)
 const LYH_new=LYH_reviewRoads(LYH_old,LYH_routes(76))
 LYH_assert.equal(LYH_new.plan.days[1].activities[0].time,'09:31')
 LYH_assert.match(LYH_new.changes[0].summary,/75 → 76/)
 LYH_assert.equal(JSON.stringify(LYH_old),LYH_original)
 LYH_assert.equal(LYH_reviewRoads(LYH_new.plan,LYH_routes(76)),null)
})
LYH_test('重开时车程变短不提前，锁定冲突和断路不允许覆盖',()=>{
 const LYH_old=LYH_schedule(LYH_plan(),LYH_routes())
 const LYH_new=LYH_reviewRoads(LYH_old,LYH_routes(50))
 LYH_assert.equal(LYH_new.plan.days[1].activities[0].time,'09:30')
 LYH_assert.equal(LYH_new.plan.LYH_schedule.rows[1].ride,50)
 LYH_old.LYH_locked_activities=[{LYH_day:2,LYH_time:'09:30'}]
 LYH_assert.ok(LYH_reviewRoads(LYH_old,LYH_routes(90)).issue)
 LYH_assert.ok(LYH_reviewRoads(LYH_old,LYH_routes(null)).issue)
 LYH_assert.ok(LYH_reviewRoads(LYH_old,[]).issue)
})
LYH_test('旧草稿不含分段数组也能识别次晨变化',()=>{
 const LYH_p=LYH_schedule(LYH_plan(),LYH_routes())
 LYH_p.LYH_schedule.rows.forEach(LYH_r=>delete LYH_r.minutes)
 LYH_assert.equal(LYH_reviewRoads(LYH_p,LYH_routes()),null)
 LYH_assert.match(LYH_reviewRoads(LYH_p,LYH_routes(76)).changes[0].summary,/09:31/)
})

LYH_test('LYH_后端常规窗口优先，假期延长不能当作日常营业',()=>{
  const LYH_plan={days:[{day:1,activities:[{...LYH_stop('18:00'),LYH_place_info:{hours:'每天 07:00-13:30 10-01至10-07 07:00-21:00',LYH_windows:[[420,810]]}}]}]}
  const LYH_data=[{day:1,waypoints:[{}],LYH_minutes:[]}]
  LYH_assert.equal(LYH_schedule(LYH_plan,LYH_data).LYH_schedule.conflicts,1)
  LYH_plan.days[0].activities[0].time='12:40'
  LYH_assert.equal(LYH_schedule(LYH_plan,LYH_data).LYH_schedule.conflicts,0)
  LYH_plan.days[0].activities[0].LYH_place_info.LYH_last_entry=740
  LYH_assert.equal(LYH_schedule(LYH_plan,LYH_data).LYH_schedule.conflicts,1)
})

LYH_test('LYH_跨夜窗口在路书与食单上从午夜续画到早市收档',()=>{
  LYH_assert.deepEqual(LYH_dayWindows([[1200,2160]]),[[0,720],[1200,1440]])
  LYH_assert.deepEqual(LYH_dayWindows([[600,810],[1020,1560]]),[[0,120],[600,810],[1020,1440]])
  LYH_assert.deepEqual(LYH_dayWindows([]),[])
})
