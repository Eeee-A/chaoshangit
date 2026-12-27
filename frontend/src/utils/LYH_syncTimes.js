import { tripApi } from '@/api/trip'

// 保留服务器上的其它方案、补充说明和扩展字段，只提交已核对版本的时间。
export function LYH_roadKey(LYH_plan) {
  return JSON.stringify([LYH_plan.plan_id, LYH_plan.days, LYH_plan.hotels, LYH_plan.LYH_schedule, LYH_plan.LYH_locked_activities, LYH_plan.LYH_requirements],
    (LYH_k, LYH_v) => LYH_v && typeof LYH_v === 'object' && !Array.isArray(LYH_v)
      ? Object.fromEntries(Object.keys(LYH_v).sort().map(LYH_key=>[LYH_key,LYH_v[LYH_key]])) : LYH_v)
}
export async function LYH_saveTimes(LYH_id, LYH_before, LYH_after, LYH_isCurrent, LYH_store) {
  const LYH_remote = await tripApi.detail(LYH_id)
  const LYH_content = LYH_remote.plan_content
  const LYH_match = LYH_content?.plans?.find(LYH_p => LYH_p.plan_id === LYH_before.plan_id)
  if (!LYH_match || !LYH_isCurrent() || LYH_roadKey(LYH_match) !== LYH_roadKey(LYH_before))
    throw new Error('路书已变化，请重新打开后核对')
  const LYH_fields = {days:LYH_after.days,LYH_schedule:LYH_after.LYH_schedule,LYH_timing_status:LYH_after.LYH_timing_status}
  const LYH_plans = LYH_content.plans.map(LYH_p=>LYH_p===LYH_match ? {...LYH_p,...LYH_fields} : LYH_p)
  await tripApi.updatePlan(LYH_id,{plan_content:{...LYH_content,plans:LYH_plans}})
  if (String(LYH_store.draftId) === String(LYH_id)) {
    LYH_store.streamPlans = LYH_store.streamPlans.map(LYH_p=>LYH_roadKey(LYH_p)===LYH_roadKey(LYH_before) ? {...LYH_p,...LYH_fields} : LYH_p)
    LYH_store.saveToStorage()
  }
  return {...LYH_before,...LYH_fields}
}
