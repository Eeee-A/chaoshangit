/**
 * `@/utils/loadAmap` 的测试桩：避免真实高德脚本，由用例注入受控 AMap。
 */
let LYH_amap = null

export function LYH_setAMap(LYH_value) {
  LYH_amap = LYH_value
}

export async function loadAMap() {
  if (!LYH_amap) throw new Error('[LYH stub] AMap 未注入')
  return LYH_amap
}
