/**
 * 测试用模块解析钩子：把 `@/` 别名映射到 `src/`，并把 `@/utils/loadAmap` 换成桩，
 * 这样 `node --test` 可以直接加载 `src/composables/useRouteDriving.js`（不引入第三方依赖）。
 *
 * 由 tests/LYH_routeDrivingLayers.test.mjs 通过 `module.register()` 注册。
 */
import path from 'node:path'
import { pathToFileURL } from 'node:url'

const LYH_SRC = pathToFileURL(path.resolve(import.meta.dirname, '../src/')).href
const LYH_LOAD_AMAP_STUB = pathToFileURL(path.resolve(import.meta.dirname, './stubs/LYH_loadAmap.stub.mjs')).href

export async function resolve(LYH_specifier, LYH_context, LYH_nextResolve) {
  if (LYH_specifier === '@/utils/loadAmap') {
    return { url: LYH_LOAD_AMAP_STUB, shortCircuit: true }
  }
  if (LYH_specifier.startsWith('@/')) {
    let LYH_rel = LYH_specifier.slice(2)
    if (!/\.(m?js|json|vue)$/.test(LYH_rel)) LYH_rel += '.js'
    return { url: LYH_SRC + LYH_rel, shortCircuit: true }
  }
  return LYH_nextResolve(LYH_specifier, LYH_context)
}
