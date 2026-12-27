/**
 * 前端图片压缩工具
 * 使用 Canvas API 在客户端压缩图片后上传，参数与后端 Pillow 压缩对齐。
 *
 * - 长边超过 MAX_DIMENSION 时等比缩放（LANCZOS 等效）
 * - JPEG/WebP → JPEG 质量压缩
 * - PNG → 保留 PNG（resize 后用 optimize 等效处理）
 * - GIF → 不处理（保留动画）
 * - 逐步降质直到满足大小限制
 */

const MAX_DIMENSION = 1920 // 与后端 IMAGE_MAX_DIMENSION 一致
const DEFAULT_QUALITY = 0.85 // 与后端 IMAGE_QUALITY 一致
const TARGET_MAX_BYTES = 5 * 1024 * 1024 // 5MB

/**
 * @param {File} file - 原始图片文件
 * @param {Object} [options]
 * @param {number} [options.maxDimension=1920] - 长边最大像素
 * @param {number} [options.quality=0.85] - 初始压缩质量 0-1
 * @param {number} [options.maxBytes=5242880] - 压缩后最大字节数
 * @returns {Promise<File>} 压缩后的文件；失败或无需压缩时返回原始文件
 */
export async function compressImage(file, options = {}) {
  const {
    maxDimension = MAX_DIMENSION,
    quality = DEFAULT_QUALITY,
    maxBytes = TARGET_MAX_BYTES,
  } = options

  // 非图片不处理
  if (!file.type || !file.type.startsWith('image/')) return file

  // GIF 不处理（保留动画帧）
  if (file.type === 'image/gif') return file

  // SVG 不处理（矢量图）
  if (file.type === 'image/svg+xml') return file

  // 已经很小的文件无需压缩
  if (file.size <= 200 * 1024) return file

  try {
    // 使用 createImageBitmap 解码图片（比 FileReader + Image 更高效）
    const bitmap = await createImageBitmap(file)
    const { width, height } = bitmap

    // 计算缩放尺寸
    let sw = width
    let sh = height
    if (Math.max(width, height) > maxDimension) {
      const ratio = maxDimension / Math.max(width, height)
      sw = Math.round(width * ratio)
      sh = Math.round(height * ratio)
    }

    // 无需缩放且文件已很小 → 跳过
    if (sw === width && sh === height) {
      bitmap.close()
      return file
    }

    // 绘制到 canvas
    const canvas = document.createElement('canvas')
    canvas.width = sw
    canvas.height = sh
    const ctx = canvas.getContext('2d')

    // PNG → 填充白色背景，防止透明区域转 JPEG 变黑
    if (file.type === 'image/png') {
      ctx.fillStyle = '#fff'
      ctx.fillRect(0, 0, sw, sh)
    }

    ctx.drawImage(bitmap, 0, 0, sw, sh)
    bitmap.close()

    // 输出格式：PNG 保留 PNG，其他转 JPEG（压缩率最高）
    const outputType = file.type === 'image/png' ? 'image/png' : 'image/jpeg'

    // 逐步降质直到满足大小限制（最多 3 轮）
    let q = quality
    let blob = null
    for (let i = 0; i < 3; i++) {
      blob = await new Promise((resolve) => canvas.toBlob(resolve, outputType, q))
      if (blob && blob.size <= maxBytes) break
      q -= 0.15 // 逐步降到 0.70, 0.55, 0.40
    }

    // 压缩效果不如原始文件 → 返回原始
    if (!blob || blob.size >= file.size) return file

    return new File([blob], file.name, {
      type: outputType,
      lastModified: Date.now(),
    })
  } catch {
    // 静默降级：任何异常都返回原始文件
    return file
  }
}
