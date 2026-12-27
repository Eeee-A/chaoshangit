/**
 * 微调确认准入闸门（纯逻辑，无框架依赖）。
 *
 * 只有「属于当前请求的合格预览」与「成功结束信号（done）」都到达后才允许确认替换；
 * 失败、超时、取消、断流或重试都会作废本次待确认结果，原方案保持不变。
 */

/** 判定 SSE trip_card 事件里的方案是否为属于本次请求的合格预览。 */
export function LYH_isQualifiedRefinePreview(LYH_plan, LYH_planId) {
  if (!LYH_plan || typeof LYH_plan !== 'object') return false
  if (LYH_plan.error) return false
  if (LYH_plan.LYH_complete !== true) return false
  if (LYH_plan.plan_id && LYH_plan.plan_id !== LYH_planId) return false
  return Array.isArray(LYH_plan.days) && LYH_plan.days.length > 0
}

/** 创建微调请求的确认闸门。 */
export function LYH_createRefineGate() {
  let LYH_currentSeq = -1
  let LYH_previewSeq = -1
  let LYH_failed = false

  return {
    /** 开始一次新请求：作废此前所有待确认结果。 */
    LYH_begin(LYH_seq) {
      LYH_currentSeq = LYH_seq
      LYH_previewSeq = -1
      LYH_failed = false
    },
    /** 登记预览；只接受当前请求、未失败且合格的预览。 */
    LYH_registerPreview(LYH_seq, LYH_plan, LYH_planId) {
      if (LYH_seq !== LYH_currentSeq || LYH_failed) return false
      if (!LYH_isQualifiedRefinePreview(LYH_plan, LYH_planId)) return false
      LYH_previewSeq = LYH_seq
      return true
    },
    /** 成功结束信号：仅当本次请求已有合格预览且未失败时才允许确认。 */
    LYH_markDone(LYH_seq) {
      if (LYH_seq !== LYH_currentSeq || LYH_failed) return false
      return LYH_previewSeq === LYH_seq
    },
    /** 失败 / 超时 / 取消 / 断流：本次请求不再可能解锁确认。 */
    LYH_markFailed() {
      LYH_failed = true
      LYH_previewSeq = -1
    },
    /** 清理待确认结果（关闭 / 撤销 / 重试 / 确认完成后）。 */
    LYH_reset() {
      LYH_currentSeq = -1
      LYH_previewSeq = -1
      LYH_failed = false
    },
  }
}
