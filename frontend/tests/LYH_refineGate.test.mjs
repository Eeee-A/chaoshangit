/**
 * RP-001 返修第 2 项：微调确认准入闸门单测（无第三方依赖，node --test 直接运行）。
 *
 * 覆盖：完整成功流、先发预览后断开、先发预览再返回错误、超时、取消、重试、
 * 先到的预览、迟到事件、失败后的 done，以及不合格预览。
 */
import LYH_test from 'node:test'
import LYH_assert from 'node:assert/strict'

import { LYH_createRefineGate, LYH_isQualifiedRefinePreview } from '../src/utils/LYH_refineGate.js'

function LYH_preview(LYH_overrides = {}) {
  return {
    plan_id: 'B',
    LYH_complete: true,
    days: [{ day: 1, title: '潮州古城', activities: [{ time: '09:00', name: '牌坊街', type: 'culture' }] }],
    ...LYH_overrides,
  }
}

LYH_test('完整成功流：合格预览 + done 才允许确认', () => {
  const LYH_gate = LYH_createRefineGate()
  LYH_gate.LYH_begin(1)
  LYH_assert.equal(LYH_gate.LYH_registerPreview(1, LYH_preview(), 'B'), true)
  LYH_assert.equal(LYH_gate.LYH_markDone(1), true)
})

LYH_test('先发预览后断开：断流后不得解锁确认', () => {
  const LYH_gate = LYH_createRefineGate()
  LYH_gate.LYH_begin(1)
  LYH_assert.equal(LYH_gate.LYH_registerPreview(1, LYH_preview(), 'B'), true)
  LYH_gate.LYH_markFailed()
  LYH_assert.equal(LYH_gate.LYH_markDone(1), false)
  LYH_assert.equal(LYH_gate.LYH_registerPreview(1, LYH_preview(), 'B'), false)
})

LYH_test('先发预览再返回错误：失败后的 done 不得解锁确认', () => {
  const LYH_gate = LYH_createRefineGate()
  LYH_gate.LYH_begin(1)
  LYH_assert.equal(LYH_gate.LYH_registerPreview(1, LYH_preview(), 'B'), true)
  LYH_gate.LYH_markFailed()
  LYH_assert.equal(LYH_gate.LYH_markDone(1), false)
})

LYH_test('超时与取消：待确认结果作废', () => {
  const LYH_gate = LYH_createRefineGate()
  LYH_gate.LYH_begin(1)
  LYH_gate.LYH_registerPreview(1, LYH_preview(), 'B')
  LYH_gate.LYH_markFailed()
  LYH_assert.equal(LYH_gate.LYH_markDone(1), false)
  LYH_gate.LYH_reset()
  LYH_assert.equal(LYH_gate.LYH_markDone(1), false)
})

LYH_test('没有预览的 done 不得解锁确认', () => {
  const LYH_gate = LYH_createRefineGate()
  LYH_gate.LYH_begin(1)
  LYH_assert.equal(LYH_gate.LYH_markDone(1), false)
})

LYH_test('重试：上一次请求的预览不得解锁新请求的确认', () => {
  const LYH_gate = LYH_createRefineGate()
  LYH_gate.LYH_begin(1)
  LYH_gate.LYH_registerPreview(1, LYH_preview(), 'B')
  LYH_gate.LYH_begin(2)
  LYH_assert.equal(LYH_gate.LYH_markDone(2), false)
  LYH_assert.equal(LYH_gate.LYH_markDone(1), false)
  LYH_assert.equal(LYH_gate.LYH_registerPreview(1, LYH_preview(), 'B'), false)
  LYH_assert.equal(LYH_gate.LYH_registerPreview(2, LYH_preview(), 'B'), true)
  LYH_assert.equal(LYH_gate.LYH_markDone(2), true)
})

LYH_test('先到的预览与迟到事件：非当前请求的序号一律拒绝', () => {
  const LYH_gate = LYH_createRefineGate()
  LYH_gate.LYH_begin(2)
  LYH_assert.equal(LYH_gate.LYH_registerPreview(1, LYH_preview(), 'B'), false)
  LYH_assert.equal(LYH_gate.LYH_markDone(1), false)
  LYH_assert.equal(LYH_gate.LYH_markDone(2), false)
})

LYH_test('清理后（关闭/撤销/确认完成）不再允许确认', () => {
  const LYH_gate = LYH_createRefineGate()
  LYH_gate.LYH_begin(1)
  LYH_gate.LYH_registerPreview(1, LYH_preview(), 'B')
  LYH_assert.equal(LYH_gate.LYH_markDone(1), true)
  LYH_gate.LYH_reset()
  LYH_assert.equal(LYH_gate.LYH_markDone(1), false)
  LYH_assert.equal(LYH_gate.LYH_registerPreview(1, LYH_preview(), 'B'), false)
})

LYH_test('不合格预览不得登记，也不解锁确认', () => {
  const LYH_cases = [
    ['空对象', null],
    ['未完成', LYH_preview({ LYH_complete: false })],
    ['缺完成标记', LYH_preview({ LYH_complete: undefined })],
    ['带错误标记', LYH_preview({ error: true })],
    ['没有天数', LYH_preview({ days: [] })],
    ['天数不是数组', LYH_preview({ days: 'x' })],
    ['属于其他方案', LYH_preview({ plan_id: 'C' })],
  ]
  for (const [LYH_name, LYH_plan] of LYH_cases) {
    LYH_assert.equal(LYH_isQualifiedRefinePreview(LYH_plan, 'B'), false, `${LYH_name} 判定应不合格`)
    const LYH_gate = LYH_createRefineGate()
    LYH_gate.LYH_begin(1)
    LYH_assert.equal(LYH_gate.LYH_registerPreview(1, LYH_plan, 'B'), false, `${LYH_name} 不应登记`)
    LYH_assert.equal(LYH_gate.LYH_markDone(1), false, `${LYH_name} 不应解锁确认`)
  }
})

LYH_test('合格预览判定：完成标记 + 非空天数 + 方案一致', () => {
  LYH_assert.equal(LYH_isQualifiedRefinePreview(LYH_preview(), 'B'), true)
  LYH_assert.equal(LYH_isQualifiedRefinePreview(LYH_preview({ plan_id: undefined }), 'B'), true)
  LYH_assert.equal(LYH_isQualifiedRefinePreview('not-an-object', 'B'), false)
})
