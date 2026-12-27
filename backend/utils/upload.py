"""
文件上传工具 — 扩展名 + 文件魔数双重验证 + 图片压缩 + 安全保存。
"""
import io
import os
import uuid
import hashlib
import logging
from datetime import datetime

import magic
from PIL import Image
from fastapi import HTTPException, UploadFile

from config import get_settings

logger = logging.getLogger(__name__)

settings = get_settings()

# 允许的文件扩展名
ALLOWED_EXTENSIONS = {
    "image": {".jpg", ".jpeg", ".png", ".gif", ".webp", ".bmp"},
    "video": {".mp4", ".mov", ".avi", ".webm"},
    "document": {".pdf", ".txt", ".md"},
}

# 扩展名 → 预期 MIME 类型前缀
EXT_TO_MIME_PREFIX = {
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".gif": "image/gif",
    ".webp": "image/webp",
    ".bmp": "image/bmp",
    ".pdf": "application/pdf",
}

# 最大文件大小（字节）
MAX_SIZE = settings.MAX_UPLOAD_SIZE_MB * 1024 * 1024


def _ext_allowed(filename: str, category: str = "image") -> bool:
    """检查文件扩展名是否在允许范围内。"""
    ext = os.path.splitext(filename)[1].lower()
    return ext in ALLOWED_EXTENSIONS.get(category, set())


def _validate_magic(content: bytes, filename: str) -> None:
    """用 python-magic 验证实际文件内容是否与扩展名匹配。

    Raises:
        HTTPException: 文件内容与扩展名不匹配
    """
    ext = os.path.splitext(filename)[1].lower()
    expected = EXT_TO_MIME_PREFIX.get(ext)
    if not expected:
        return  # 不在严格验证列表中的格式（如 .txt, .md）跳过 MIME 验证

    try:
        detected = magic.from_buffer(content[:2048], mime=True)
    except Exception:
        return  # magic 库失败时放宽处理

    # 验证 MIME 类型匹配
    if not detected.startswith(expected.split("/")[0] + "/"):
        raise HTTPException(
            status_code=400,
            detail=f"文件内容与扩展名不匹配（扩展名: {ext}, 实际类型: {detected}）",
        )


def generate_filename(original: str) -> str:
    """生成唯一文件名：日期/uuidhash.ext"""
    ext = os.path.splitext(original)[1].lower()
    uid = uuid.uuid4().hex[:12]
    today = datetime.now().strftime("%Y%m")
    hash_part = hashlib.md5(f"{uid}{original}".encode()).hexdigest()[:8]
    return f"{today}/{uid}_{hash_part}{ext}"


def compress_image(content: bytes, filename: str) -> bytes:
    """压缩图片：缩放到最大尺寸以内 + 优化编码质量。

    不改变原始格式；仅当图片尺寸超过 IMAGE_MAX_DIMENSION 时才缩放。
    返回压缩后的字节流，失败时返回原始内容（静默降级）。

    Args:
        content: 原始图片字节
        filename: 原始文件名（用于判断格式）

    Returns:
        压缩后的图片字节
    """
    ext = os.path.splitext(filename)[1].lower()
    # 只处理图片格式
    if ext not in (".jpg", ".jpeg", ".png", ".gif", ".webp", ".bmp"):
        return content

    settings = get_settings()
    max_dim = settings.IMAGE_MAX_DIMENSION
    quality = settings.IMAGE_QUALITY

    try:
        img = Image.open(io.BytesIO(content))

        # RGBA → RGB：如果 alpha 通道全不透明，转为 RGB 以减小体积
        if img.mode == "RGBA":
            try:
                alpha = img.getextrema()[-1]  # (min, max)
                if isinstance(alpha, tuple) and alpha[0] == 255:
                    img = img.convert("RGB")
            except Exception:
                pass  # 获取 extrema 失败，保留原模式
        elif img.mode == "P":
            # 调色板模式 → RGBA 或 RGB
            img = img.convert("RGBA" if "transparency" in img.info else "RGB")

        # 缩放到最大尺寸以内（等比例）
        w, h = img.size
        if max(w, h) > max_dim:
            ratio = max_dim / max(w, h)
            new_size = (int(w * ratio), int(h * ratio))
            img = img.resize(new_size, Image.LANCZOS)
            logger.info("图片缩放: %s → %s (原始: %dx%d)", filename, new_size, w, h)

        # 编码输出
        output = io.BytesIO()
        save_format = img.format or "JPEG"

        if save_format in ("JPEG", "JPG"):
            img.save(output, format="JPEG", quality=quality, optimize=True)
        elif save_format == "PNG":
            img.save(output, format="PNG", optimize=True)
        elif save_format == "GIF":
            img.save(output, format="GIF", optimize=True)
        elif save_format == "WEBP":
            img.save(output, format="WEBP", quality=quality)
        else:
            img.save(output, format=save_format)

        compressed = output.getvalue()
        if len(compressed) < len(content):
            pct = (1 - len(compressed) / len(content)) * 100
            logger.info("图片压缩: %s → %.0f%% 原始大小 (%d → %d bytes)", filename, pct, len(content), len(compressed))
        return compressed

    except Exception as e:
        logger.warning("图片压缩失败，使用原始文件: %s — %s", filename, e)
        return content


async def save_upload(file: UploadFile, subdir: str = "images") -> str:
    """保存上传文件并返回相对路径。

    执行 3 层验证：
    1. 扩展名白名单
    2. 文件魔数验证（python-magic）
    3. 文件大小限制

    Args:
        file: FastAPI UploadFile 对象
        subdir: 子目录（images/videos/documents）

    Returns:
        相对路径，如 "images/202601/abc123_ef456789.jpg"

    Raises:
        HTTPException: 文件类型不允许、内容伪造或大小超限
    """
    filename = file.filename or "file"

    # 1. 扩展名白名单
    category = "image" if subdir == "images" else "document"
    if not _ext_allowed(filename, category=category):
        raise HTTPException(400, detail="不支持的文件格式")

    # 2. 读取内容并验证
    content = await file.read()
    if len(content) > MAX_SIZE:
        raise HTTPException(400, detail=f"文件大小不能超过{settings.MAX_UPLOAD_SIZE_MB}MB")

    # 3. 魔数验证 — 防止伪造扩展名
    _validate_magic(content, filename)

    await file.seek(0)

    # 4. 图片压缩（仅对图片格式生效，静默降级）
    if subdir == "images":
        content = compress_image(content, filename)

    # 生成存储路径
    safe_filename = generate_filename(filename)
    rel_path = os.path.join(subdir, safe_filename)
    abs_path = os.path.join(settings.UPLOAD_DIR, rel_path)

    os.makedirs(os.path.dirname(abs_path), exist_ok=True)

    with open(abs_path, "wb") as f:
        f.write(content)

    return rel_path.replace("\\", "/")
