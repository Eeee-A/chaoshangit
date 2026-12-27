/**
 * RP-003 D-03 回归：ElMessage（toast）正文颜色来源与对比度。
 *
 * 覆盖：
 * - 正文颜色来源为 --ink（不再把类型状态色当文字色）；
 * - --ink 在四种 toast 浅底上的对比度 ≥ 4.5；
 * - 原实现（success / warning 状态色作文字色）对比度 < 4.5，证明修复必要；
 * - warning 状态色不再出现在 .el-message__content 的颜色声明里。
 */
import LYH_test from 'node:test'
import LYH_assert from 'node:assert/strict'
import fs from 'node:fs'
import path from 'node:path'

const LYH_STYLES = path.resolve(import.meta.dirname, '../src/assets/styles')
const LYH_override = fs.readFileSync(path.join(LYH_STYLES, 'element-override.css'), 'utf8')
const LYH_global = fs.readFileSync(path.join(LYH_STYLES, 'global.css'), 'utf8')

/** 解析 :root 中的自定义属性声明（支持 var() 链）。 */
function LYH_declarations(LYH_css) {
  const LYH_map = new Map()
  const LYH_re = /(--[a-z0-9-]+)\s*:\s*([^;]+);/gi
  let LYH_match
  while ((LYH_match = LYH_re.exec(LYH_css)) !== null) LYH_map.set(LYH_match[1].trim(), LYH_match[2].trim())
  return LYH_map
}

const LYH_tokens = new Map([...LYH_declarations(LYH_global), ...LYH_declarations(LYH_override)])

function LYH_tokenValue(LYH_name, LYH_depth = 0) {
  LYH_assert.ok(LYH_depth < 8, `token 解析过深：${LYH_name}`)
  const LYH_raw = LYH_tokens.get(LYH_name)
  LYH_assert.ok(LYH_raw, `未找到 token ${LYH_name}`)
  const LYH_varMatch = LYH_raw.match(/^var\(\s*(--[a-z0-9-]+)\s*\)$/i)
  if (LYH_varMatch) return LYH_tokenValue(LYH_varMatch[1], LYH_depth + 1)
  return LYH_raw
}

function LYH_oklch(LYH_name) {
  const LYH_value = LYH_tokenValue(LYH_name)
  const LYH_match = LYH_value.match(/oklch\(\s*([\d.]+)\s+([\d.]+)\s+([\d.]+)\s*\)/i)
  LYH_assert.ok(LYH_match, `${LYH_name} 不是 oklch 颜色：${LYH_value}`)
  return [Number(LYH_match[1]), Number(LYH_match[2]), Number(LYH_match[3])]
}

function LYH_toSrgb([LYH_L, LYH_C, LYH_hDeg]) {
  const LYH_h = (LYH_hDeg * Math.PI) / 180
  const LYH_a = LYH_C * Math.cos(LYH_h)
  const LYH_b = LYH_C * Math.sin(LYH_h)
  const LYH_l = (LYH_L + 0.3963377774 * LYH_a + 0.2158037573 * LYH_b) ** 3
  const LYH_m = (LYH_L - 0.1055613458 * LYH_a - 0.0638541728 * LYH_b) ** 3
  const LYH_s = (LYH_L - 0.0894841775 * LYH_a - 1.2914855480 * LYH_b) ** 3
  const LYH_r = 4.0767416621 * LYH_l - 3.3077115913 * LYH_m + 0.2309699292 * LYH_s
  const LYH_g = -1.2684380046 * LYH_l + 2.6097574011 * LYH_m - 0.3413193965 * LYH_s
  const LYH_bl = -0.0041960863 * LYH_l - 0.7034186147 * LYH_m + 1.7076147010 * LYH_s
  const LYH_encode = LYH_x => {
    const LYH_c = Math.min(1, Math.max(0, LYH_x))
    return LYH_c <= 0.0031308 ? 12.92 * LYH_c : 1.055 * LYH_c ** (1 / 2.4) - 0.055
  }
  return [LYH_encode(LYH_r), LYH_encode(LYH_g), LYH_encode(LYH_bl)]
}

function LYH_luminance(LYH_rgb) {
  const LYH_linear = LYH_v => (LYH_v <= 0.04045 ? LYH_v / 12.92 : ((LYH_v + 0.055) / 1.055) ** 2.4)
  return 0.2126 * LYH_linear(LYH_rgb[0]) + 0.7152 * LYH_linear(LYH_rgb[1]) + 0.0722 * LYH_linear(LYH_rgb[2])
}

function LYH_contrast(LYH_fg, LYH_bg) {
  const LYH_l1 = LYH_luminance(LYH_toSrgb(LYH_oklch(LYH_fg)))
  const LYH_l2 = LYH_luminance(LYH_toSrgb(LYH_oklch(LYH_bg)))
  const [LYH_hi, LYH_lo] = LYH_l1 > LYH_l2 ? [LYH_l1, LYH_l2] : [LYH_l2, LYH_l1]
  return (LYH_hi + 0.05) / (LYH_lo + 0.05)
}

const LYH_TOAST_BACKGROUNDS = [
  '--el-color-success-light-9',
  '--el-color-warning-light-9',
  '--el-color-error-light-9',
  '--el-color-info-light-9',
]

LYH_test('ElMessage 正文颜色来源为 --ink，状态色只用于图标', () => {
  const LYH_textColorOverrides = [...LYH_override.matchAll(/--el-message-text-color\s*:\s*([^;]+);/g)]
    .map(LYH_match => LYH_match[1].trim())
  LYH_assert.ok(LYH_textColorOverrides.length > 0, '应覆盖 --el-message-text-color')
  LYH_assert.ok(LYH_textColorOverrides.every(LYH_value => LYH_value === 'var(--ink)'), `正文颜色应为 var(--ink)：${LYH_textColorOverrides}`)

  const LYH_contentBlocks = [...LYH_override.matchAll(/\.el-message__content\s*\{([^}]*)\}/g)]
    .map(LYH_match => LYH_match[1])
  LYH_assert.ok(LYH_contentBlocks.length > 0, '应为 .el-message__content 指定颜色')
  for (const LYH_block of LYH_contentBlocks) {
    LYH_assert.match(LYH_block, /color:\s*var\(--ink\)/, '.el-message__content 必须用 --ink')
    LYH_assert.doesNotMatch(LYH_block, /--status-warning|--el-color-warning|--status-success|--el-color-success/,
      '正文颜色不得使用 warning / success 状态色')
  }

  // 图标仍可用状态色（图形，非文字）
  LYH_assert.match(LYH_override, /\.el-message \.el-message-icon--warning\s*\{\s*color:\s*var\(--status-warning\)/)
})

LYH_test('--ink 在四种 toast 浅底上的对比度 ≥ 4.5', () => {
  for (const LYH_bg of LYH_TOAST_BACKGROUNDS) {
    const LYH_ratio = LYH_contrast('--ink', LYH_bg)
    LYH_assert.ok(LYH_ratio >= 4.5, `--ink on ${LYH_bg} 对比度 ${LYH_ratio.toFixed(2)} 低于 4.5`)
  }
})

LYH_test('原实现（状态色作文字色）对比度 < 4.5，证明修复必要', () => {
  const LYH_success = LYH_contrast('--status-success', '--el-color-success-light-9')
  const LYH_warning = LYH_contrast('--status-warning', '--el-color-warning-light-9')
  LYH_assert.ok(LYH_success < 4.5, `success 文字色对比度 ${LYH_success.toFixed(2)} 应低于 4.5`)
  LYH_assert.ok(LYH_warning < 4.5, `warning 文字色对比度 ${LYH_warning.toFixed(2)} 应低于 4.5`)
  LYH_assert.ok(LYH_contrast('--ink', '--el-color-warning-light-9') > LYH_warning,
    '修复后正文对比度必须高于原 warning 文字色')
})
