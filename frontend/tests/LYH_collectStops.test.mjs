import LYH_test from 'node:test'
import LYH_assert from 'node:assert/strict'
import { LYH_collectStops } from '../src/utils/LYH_collectStops.js'
LYH_test('并列的三个地点都附带真实坐标', () => {
  const LYH_points = LYH_collectStops('想去广济桥、开元寺和汕头小公园，按天顺路安排，兼顾地道小吃。').user_waypoints
  LYH_assert.deepEqual(LYH_points.map(LYH_p => LYH_p.name), ['广济桥','开元寺','汕头小公园'])
  LYH_assert.ok(LYH_points.every(LYH_p => LYH_p.lng > 116 && LYH_p.lat > 23))
})
LYH_test('手选坐标优先，否定句和未知地点不自动打点', () => {
  const LYH_point = {name:'小公园',lng:116.67,lat:23.35,activated:true}
  const LYH_result = LYH_collectStops('想去汕头小公园，不想去广济桥，想去开元寺，避开开元寺，想去某某店',[LYH_point])
  LYH_assert.deepEqual(LYH_result.user_waypoints.map(LYH_p => LYH_p.lng),[116.67])
  LYH_assert.equal(LYH_collectStops('必去广济桥和开元寺').LYH_brief,'必去广济桥、开元寺')
})
