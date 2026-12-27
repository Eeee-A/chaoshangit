import { test as LYH_test } from 'node:test'
import LYH_assert from 'node:assert/strict'
import { LYH_climate, LYH_activityWeek } from '../src/views/dashboard/LYH_series.js'

LYH_test('LYH_climate 每小时按城市对齐，空缺保留，湿度只统计有效值', () => {
  const LYH_data = LYH_climate([
    { region: '潮州', record_time: '2026-12-26T01:00', temperature: 16, humidity: 70 },
    { region: '汕头', record_time: '2026-12-26T01:00', temperature: 18, humidity: null },
    { region: '潮州', record_time: '2026-12-25T23:00', temperature: 0, humidity: '60' },
    { region: '汕头', record_time: '2026-12-25T23:00', temperature: null, humidity: 80 }
  ])
  LYH_assert.deepEqual(LYH_data.times, ['12-25 23:00','12-26 00:00','12-26 01:00'])
  LYH_assert.deepEqual(LYH_data.series[0].data, [0, null, 16])
  LYH_assert.deepEqual(LYH_data.series[1].data, [null, null, 18])
  LYH_assert.deepEqual(LYH_data.humidity, [70, null, 70])
})

LYH_test('LYH_climate 只显示最后24个小时，空数据不画线', () => {
  LYH_assert.equal(LYH_climate([{ record_time: '错误' }]), null)
  const LYH_data = LYH_climate([{ time:'2026-01-01T09:00', temp:12 }, { time:'2026-01-02T09:00', temp:14 }])
  LYH_assert.equal(LYH_data.times.length, 24)
  LYH_assert.equal(LYH_data.series[0].data[0], null)
  LYH_assert.equal(LYH_data.series[0].data.at(-1), 14)
})

LYH_test('LYH_activityWeek 以北京时间补齐七天并排除第八天', () => {
  const LYH_week = LYH_activityWeek([{ date: '2025-12-25', posts:3 }, { date:'2025-12-31', posts:1 }], Date.parse('2025-12-31T16:01:00Z'))
  LYH_assert.equal(LYH_week.length, 7)
  LYH_assert.equal(LYH_week[0].date, '2025-12-26')
  LYH_assert.equal(LYH_week[5].posts, 1)
  LYH_assert.deepEqual(LYH_week[6], { date:'2026-01-01', posts:0, chats:0 })
})

