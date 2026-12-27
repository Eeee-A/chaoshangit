/**
 * RP-003 D-01 回归：地图路线「每套每图只画一次 + 同轮每方案绘制 generation」。
 *
 * 覆盖：
 * - S1 单次绘制 → 每套每图恰 4 条 polyline（2 天 × outline/core）；同方案并发两次绘制也只留一代；
 * - S4 同轮重连替换（首版回调挂起）→ 旧路线 0 条，只剩新版 4 条；
 * - S6 取消（clearAll）→ 该轮全部自建图层（含在途未登记的）立即清零，释放迟到回调后仍为 0；
 * - S8 旧轮次迟到回调 → 不绘制、不清除新轮次图层；
 * - 页面侧不再存在「监听 streamPlans 长度重复 addPlanRoute」的防御性 watch。
 */
import LYH_test from 'node:test'
import LYH_assert from 'node:assert/strict'
import LYH_fs from 'node:fs'
import LYH_path from 'node:path'
import { register as LYH_register } from 'node:module'

LYH_register('./LYH_aliasLoader.mjs', import.meta.url)

const { useRouteDriving: LYH_useRouteDriving, LYH_setRouteRound } = await import('../src/composables/useRouteDriving.js')
const { LYH_setAMap } = await import('./stubs/LYH_loadAmap.stub.mjs')
const { LYH_createFakeAMap } = await import('./stubs/LYH_fakeAMap.stub.mjs')

const LYH_fake = LYH_createFakeAMap()
LYH_setAMap(LYH_fake.AMap)

function LYH_days(LYH_offset = 0) {
  return [
    {
      day: 1,
      title: 'D1',
      activities: [
        { lng: 116.645, lat: 23.664 + LYH_offset, name: 'a', type: 'scenery' },
        { lng: 116.65, lat: 23.668 + LYH_offset, name: 'b', type: 'scenery' },
      ],
    },
    {
      day: 2,
      title: 'D2',
      activities: [
        { lng: 116.655, lat: 23.672 + LYH_offset, name: 'c', type: 'scenery' },
        { lng: 116.66, lat: 23.676 + LYH_offset, name: 'd', type: 'scenery' },
      ],
    },
  ]
}

/** 复位替身并按轮次号创建新的绘制实例（同一张地图）。 */
function LYH_setup(LYH_round = 1) {
  LYH_fake.LYH_reset()
  LYH_setRouteRound(LYH_round)
  const LYH_driving = LYH_useRouteDriving({ value: LYH_fake.map })
  LYH_driving.clearAll()
  return LYH_driving
}

function LYH_draw(LYH_driving, LYH_planId, LYH_daysArg, LYH_round) {
  return LYH_driving.addPlanRoute(LYH_planId, LYH_daysArg.flatMap(LYH_day => LYH_day.activities), '广州', {
    useDriving: true,
    days: LYH_daysArg,
    LYH_round: LYH_round,
  })
}

/** 让在途绘制走到下一个 await 挂起点。 */
function LYH_tick(LYH_times = 8) {
  let LYH_chain = Promise.resolve()
  for (let LYH_index = 0; LYH_index < LYH_times; LYH_index += 1) {
    LYH_chain = LYH_chain.then(() => new Promise(LYH_resolve => setTimeout(LYH_resolve, 0)))
  }
  return LYH_chain
}

const LYH_isNewRoute = LYH_overlay => LYH_overlay.path[0][1] > 23.664 + 0.4

LYH_test('S1 单次绘制：每套每图恰 4 条 polyline，且只登记一代 planRoutes', async () => {
  const LYH_driving = LYH_setup(1)
  await LYH_draw(LYH_driving, 'B', LYH_days(0), 1)
  LYH_assert.equal(LYH_fake.state.LYH_polylines.length, 4)
  LYH_assert.equal(LYH_fake.state.LYH_polylines.filter(LYH_polyline => LYH_polyline.color === '#FF9F43').length, 4)
  LYH_assert.equal(LYH_driving.planRoutes.value.B.polylines.length, 2)
  LYH_assert.equal(LYH_fake.state.drivingCalls, 2)
})

LYH_test('S1 同方案并发两次绘制（旧 watch 与 nextTick 绘制重叠）→ 只留新一代，不产生 8 条', async () => {
  const LYH_driving = LYH_setup(1)
  // 两次绘制同时在途（复现旧实现：watch 与 nextTick 绘制并发）
  LYH_fake.state.holdAll = true
  const LYH_first = LYH_draw(LYH_driving, 'B', LYH_days(0), 1)
  await LYH_tick()
  const LYH_second = LYH_draw(LYH_driving, 'B', LYH_days(0.5), 1)
  await LYH_tick()
  LYH_fake.state.holdAll = false
  LYH_fake.LYH_release()
  await Promise.all([LYH_first, LYH_second])
  await LYH_tick(2)
  LYH_assert.equal(LYH_fake.state.LYH_polylines.length, 4, '同方案并发绘制只保留一代图层')
  LYH_assert.ok(LYH_fake.state.LYH_polylines.every(LYH_isNewRoute), '只应保留后一次绘制的路线')
})

LYH_test('S4 同轮重连替换：首版回调挂起后释放 → 旧路线 0 条，新版 4 条', async () => {
  const LYH_driving = LYH_setup(1)
  LYH_fake.state.holdAll = true
  const LYH_old = LYH_draw(LYH_driving, 'B', LYH_days(0), 1)
  await LYH_tick()
  LYH_assert.ok(LYH_fake.state.held.length > 0, '首版 Driving 回调应处于挂起状态')

  const LYH_new = LYH_draw(LYH_driving, 'B', LYH_days(1), 1)
  await LYH_tick()
  LYH_fake.state.holdAll = false
  LYH_fake.LYH_release()
  await Promise.all([LYH_old, LYH_new])
  await LYH_tick(2)

  LYH_assert.equal(LYH_fake.state.LYH_polylines.filter(LYH_polyline => !LYH_isNewRoute(LYH_polyline)).length, 0, '旧版路线必须 0 条')
  LYH_assert.equal(LYH_fake.state.LYH_polylines.length, 4, '只剩新版 4 条')
  const LYH_route = LYH_driving.planRoutes.value.B
  LYH_assert.equal(LYH_route.polylines.length, 2)
  const LYH_activeIds = new Set(LYH_fake.state.LYH_polylines.map(LYH_polyline => LYH_polyline.id))
  for (const LYH_pair of LYH_route.polylines) {
    LYH_assert.ok(LYH_activeIds.has(LYH_pair.outline.id), '登记的路线必须是当前在图图层')
    LYH_assert.ok(LYH_activeIds.has(LYH_pair.core.id))
  }
})

LYH_test('S6 取消：clearAll 立即清理该轮全部自建图层，释放迟到回调后仍为 0', async () => {
  const LYH_driving = LYH_setup(1)
  LYH_fake.state.holdAll = true
  const LYH_pending = LYH_draw(LYH_driving, 'B', LYH_days(0), 1)
  await LYH_tick()
  LYH_assert.ok(LYH_fake.state.LYH_markers.length > 0, '在途绘制已创建起点标记')

  LYH_driving.clearAll()
  LYH_assert.equal(LYH_fake.state.LYH_polylines.length, 0)
  LYH_assert.equal(LYH_fake.state.LYH_markers.length, 0, '取消时在途自建图层必须立即清理')

  LYH_fake.state.holdAll = false
  LYH_fake.LYH_release()
  await LYH_pending
  await LYH_tick(2)
  LYH_assert.equal(LYH_fake.state.LYH_polylines.length, 0, '释放迟到回调后不得重新绘制')
  LYH_assert.equal(LYH_fake.state.LYH_markers.length, 0)
  LYH_assert.equal(LYH_driving.planRoutes.value.B, undefined)
})

LYH_test('S8 旧轮次迟到回调：不绘制、不清除新轮次图层', async () => {
  const LYH_driving = LYH_setup(1)
  LYH_fake.state.holdAll = true
  const LYH_old = LYH_draw(LYH_driving, 'B', LYH_days(0), 1)
  await LYH_tick()
  LYH_assert.ok(LYH_fake.state.held.length > 0, '旧轮次回调应处于挂起状态')

  // 新一轮：轮次号加一，新回调不再挂起
  LYH_setRouteRound(2)
  LYH_fake.state.holdAll = false
  const LYH_new = LYH_draw(LYH_driving, 'B', LYH_days(1), 2)
  await LYH_new
  LYH_assert.equal(LYH_fake.state.LYH_polylines.length, 4)

  const LYH_before = LYH_fake.state.LYH_polylines.map(LYH_polyline => LYH_polyline.id)
  LYH_fake.LYH_release()
  await LYH_old
  await LYH_tick(2)

  LYH_assert.equal(LYH_fake.state.LYH_polylines.length, 4, '旧轮次回调不得新增或清除图层')
  LYH_assert.deepEqual(LYH_fake.state.LYH_polylines.map(LYH_polyline => LYH_polyline.id).sort(), LYH_before.sort(), '新轮次图层必须原样保留')
  LYH_assert.ok(LYH_fake.state.LYH_polylines.every(LYH_isNewRoute), '不得出现旧轮次路线')
})

LYH_test('两张地图实例互不影响：发现地图与结果小地图各自绘制同一方案都保留 4 条', async () => {
  LYH_setup(1)
  const LYH_discovery = LYH_useRouteDriving({ value: LYH_fake.map })
  const LYH_result = LYH_useRouteDriving({ value: { ...LYH_fake.map, id: 'map-2' } })
  await Promise.all([
    LYH_draw(LYH_discovery, 'B', LYH_days(0), 1),
    LYH_draw(LYH_result, 'B', LYH_days(0), 1),
  ])
  LYH_assert.equal(LYH_fake.state.LYH_polylines.length, 8, '两张地图各画 4 条，互不覆盖')
  LYH_assert.equal(LYH_fake.state.drivingCalls, 2, '两张地图共享两段道路查询')
  LYH_assert.deepEqual(LYH_discovery.planRoutes.value.B.polylines[0].core.path,
    LYH_result.planRoutes.value.B.polylines[0].core.path, '两张地图保留相同的道路坐标')
  LYH_assert.notEqual(LYH_discovery.planRoutes.value.B.polylines[0].core,
    LYH_result.planRoutes.value.B.polylines[0].core, '两张地图各自持有独立图层')
  LYH_assert.equal(LYH_discovery.planRoutes.value.B.polylines.length, 2)
  LYH_assert.equal(LYH_result.planRoutes.value.B.polylines.length, 2)
})

LYH_test('道路查询并发最多四段，回调乱序仍按活动顺序拼接', async () => {
  const LYH_driving = LYH_setup(1)
  const LYH_activities = Array.from({ length: 7 }, (_, LYH_index) => ({
    lng: 116.64 + LYH_index * 0.002,
    lat: 23.66 + LYH_index * 0.002,
    name: '活动 ' + LYH_index,
    type: 'scenery',
  }))
  LYH_fake.state.holdAll = true
  const LYH_pending = LYH_draw(LYH_driving, 'A', [{ day: 1, activities: LYH_activities }], 1)
  await LYH_tick()
  LYH_assert.equal(LYH_fake.state.held.length, 4)
  LYH_fake.state.held.splice(0).reverse().forEach(LYH_callback => LYH_callback())
  await LYH_tick()
  LYH_assert.equal(LYH_fake.state.held.length, 2)
  LYH_fake.state.holdAll = false
  LYH_fake.LYH_release()
  await LYH_pending
  const LYH_expectedPath = LYH_activities.map(LYH_activity => [LYH_activity.lng, LYH_activity.lat])
  LYH_assert.deepEqual(LYH_driving.planRoutes.value.A.polylines[0].core.path, LYH_expectedPath)
})

LYH_test('页面侧不再监听 streamPlans 长度重复绘制路线', () => {
  const LYH_src = LYH_fs.readFileSync(
    LYH_path.resolve(import.meta.dirname, '../src/views/trip/TripCreate.vue'),
    'utf8',
  )
  LYH_assert.ok(
    !/watch\(\s*\(\)\s*=>\s*streamPlans\.value\.length/.test(LYH_src),
    'TripCreate 不应再存在按 streamPlans 长度重复 addPlanRoute 的 watch',
  )
  const LYH_calls = LYH_src.match(/\.addPlanRoute\(/g) || []
  LYH_assert.equal(LYH_calls.length, 3, 'addPlanRoute 只用于两图正常绘制和共用的恢复入口')
  LYH_assert.match(LYH_src, /function onDiscoveryMapReady\([\s\S]*?LYH_restoreMapRoutes\(discoveryDriving\)\s*\}/)
  LYH_assert.match(LYH_src, /function onResultMapReady\([\s\S]*?LYH_restoreMapRoutes\(resultDriving\)\s*\}/)
})

LYH_test('浏览器动画结束后保留全线，迟到的方案不抢走高亮', async () => {
  const LYH_frames = []
  const LYH_original = globalThis.requestAnimationFrame
  globalThis.requestAnimationFrame = LYH_fn => LYH_frames.push(LYH_fn)
  try {
    LYH_setup(101)
    const LYH_driver = LYH_useRouteDriving({ value: LYH_fake.map }, { LYH_atlas: true })
    LYH_driver.highlightPlan('A')
    await LYH_draw(LYH_driver, 'A', LYH_days(), 101)
    await LYH_draw(LYH_driver, 'B', LYH_days(.5), 101)
    LYH_assert.equal(LYH_driver.planRoutes.value.A.polylines[0].core.__v_isReactive, undefined, 'SDK 图层不被深层代理')
    LYH_assert.equal(LYH_frames.length, 2, '仅主方案按天启动动画')
    const LYH_firstFrame = LYH_frames.shift()
    LYH_firstFrame(performance.now() + 180)
    const LYH_mid = LYH_driver.planRoutes.value.A.polylines[0].core.path.at(-1)[0]
    LYH_assert.ok(LYH_mid > 116.645 && LYH_mid < 116.65)
    LYH_assert.equal(LYH_driver.planRoutes.value.A.polylines[1].core.path.at(-1)[0], 116.655)
    for (const LYH_frame of LYH_frames) LYH_frame(performance.now() + 8000)
    const { A: LYH_a, B: LYH_b } = LYH_driver.planRoutes.value
    for (const LYH_pair of [...LYH_a.polylines, ...LYH_b.polylines]) {
      LYH_assert.notDeepEqual(LYH_pair.core.path.at(-1), LYH_pair.core.path[0])
      LYH_assert.deepEqual(LYH_pair.core.path, LYH_pair.outline.path)
    }
    LYH_assert.ok(LYH_a.polylines[0].core.strokeOpacity > LYH_b.polylines[0].core.strokeOpacity)
    LYH_driver.highlightPlan('B')
    LYH_assert.ok(LYH_b.polylines[0].core.strokeOpacity > LYH_a.polylines[0].core.strokeOpacity)
  } finally {
    if (LYH_original) globalThis.requestAnimationFrame = LYH_original
    else delete globalThis.requestAnimationFrame
  }
})

LYH_test('LYH_道路失败最多重试两次，保留相邻成功道路并单独标出缺段', async () => {
  const LYH_driver = LYH_setup(201)
  const LYH_proto = LYH_fake.AMap.Driving.prototype
  const LYH_search = LYH_proto.search
  let LYH_rejections = 0
  try {
    LYH_proto.search = function (LYH_from, LYH_to, LYH_cb) {
      if (LYH_from.getLng() === 116.65) {
        LYH_rejections++
        return LYH_cb('error','CUQPS_HAS_EXCEEDED_THE_LIMIT')
      }
      return LYH_search.call(this, LYH_from, LYH_to, LYH_cb)
    }
    const LYH_activities = [116.64,116.65,116.66,116.67].map(LYH_lng => ({lng:LYH_lng,lat:23.66,name:'站点',type:'scenery'}))
    await LYH_draw(LYH_driver,'A',[{day:1,activities:LYH_activities}],201)
    LYH_assert.equal(LYH_rejections,3)
    LYH_assert.deepEqual(LYH_driver.planRoutes.value.A.polylines.map(LYH_pair => LYH_pair.LYH_gap), [false,true,false])
    LYH_proto.search = LYH_search
    await LYH_draw(LYH_driver,'A',[{day:1,activities:LYH_activities}],201)
    LYH_assert.equal(LYH_driver.planRoutes.value.A.polylines.some(LYH_pair => LYH_pair.LYH_gap),false)
  } finally { LYH_proto.search = LYH_search }
})

LYH_test('酒店两侧分段与日内道路独立，限流重试不丢失次日首站', async () => {
  const LYH_driver = LYH_setup(301)
  const LYH_proto = LYH_fake.AMap.Driving.prototype
  const LYH_search = LYH_proto.search
  let LYH_tries = 0
  try {
    LYH_proto.search = function (LYH_a, LYH_b, LYH_cb) {
      if (LYH_a.getLng() === 116.6 && ++LYH_tries === 1) return LYH_cb('error',{infocode:'10021'})
      return LYH_search.call(this, LYH_a, LYH_b, LYH_cb)
    }
    const LYH_room = {name:'住宿',type:'hotel',lat:23.5,lng:116.6,LYH_night:1}
    const LYH_input = LYH_days()
    LYH_input[0].activities.push({...LYH_room,LYH_leg:'arrival'})
    LYH_input[1].activities.unshift({...LYH_room,LYH_leg:'departure'})
    await LYH_draw(LYH_driver,'A',LYH_input,301)
    const LYH_pairs = LYH_driver.planRoutes.value.A.polylines
    LYH_assert.equal(LYH_tries,2)
    LYH_assert.deepEqual(LYH_pairs.map(LYH_p => LYH_p.LYH_leg),[undefined,'arrival','departure',undefined])
    LYH_assert.deepEqual(LYH_pairs[1].core.path.at(-1),LYH_pairs[2].core.path[0])
    LYH_assert.equal(LYH_pairs[2].LYH_gap,false)
  } finally { LYH_proto.search = LYH_search }
})
