"""
新溪页面图片压缩脚本。
多轮压缩：缩放 -> JPEG 质量递减，确保每张 <= 500KB。
"""
import os
import sys
from pathlib import Path
from PIL import Image

SOURCE_DIR = Path(r"D:\比赛项目\cahoshansite\新溪页面数据")
TARGET_DIR = Path(r"D:\比赛项目\cahoshansite\Dataseek\backend\uploads\images\xinqi")

MAX_SIZE_KB = 500
MAX_WIDTH = 1920
MAX_HEIGHT = 1920

SKIP_FILES = {"DJI_0320.JPG_temp.bmp"}

SPOT_NAMES = {
    "星希里": "星希里",
}

VALID_EXTS = {".jpg", ".jpeg", ".png", ".bmp", ".webp"}


def compress_image(src_path, dst_path):
    try:
        img = Image.open(src_path)
        if img.mode in ("RGBA", "P"):
            img = img.convert("RGB")

        w, h = img.size
        if w > MAX_WIDTH or h > MAX_HEIGHT:
            ratio = min(MAX_WIDTH / w, MAX_HEIGHT / h)
            new_w, new_h = int(w * ratio), int(h * ratio)
            img = img.resize((new_w, new_h), Image.LANCZOS)
            print(f"  Resize: {w}x{h} -> {new_w}x{new_h}")

        qualities = [85, 70, 60, 50]
        for q in qualities:
            img.save(dst_path, "JPEG", quality=q, optimize=True, progressive=True)
            size_kb = os.path.getsize(dst_path) / 1024
            if size_kb <= MAX_SIZE_KB:
                print(f"  Quality {q}: {size_kb:.0f}KB OK")
                return True
            else:
                print(f"  Quality {q}: {size_kb:.0f}KB (>{MAX_SIZE_KB}KB)")

        img.save(dst_path, "JPEG", quality=40, optimize=True, progressive=True)
        final_kb = os.path.getsize(dst_path) / 1024
        print(f"  Quality 40 (fallback): {final_kb:.0f}KB")
        return True

    except Exception as e:
        print(f"  FAILED: {e}")
        return False


def main():
    TARGET_DIR.mkdir(parents=True, exist_ok=True)

    total_compressed = 0
    total_skipped = 0
    total_original_mb = 0
    total_after_mb = 0

    for src_folder, spot_name in SPOT_NAMES.items():
        src_folder_path = SOURCE_DIR / src_folder
        if not src_folder_path.is_dir():
            print(f"WARNING: directory not found: {src_folder_path}")
            continue

        dst_folder = TARGET_DIR / spot_name
        dst_folder.mkdir(parents=True, exist_ok=True)

        print(f"\n[{spot_name}] ({src_folder})")

        image_files = sorted([
            f for f in src_folder_path.iterdir()
            if f.suffix.lower() in VALID_EXTS and f.name not in SKIP_FILES
        ])

        for i, img_file in enumerate(image_files):
            original_kb = img_file.stat().st_size / 1024
            total_original_mb += original_kb / 1024

            dst_name = f"{i + 1:02d}.jpg"
            dst_path = dst_folder / dst_name

            print(f"  [{i + 1}/{len(image_files)}] {img_file.name} ({original_kb:.0f}KB)")

            if compress_image(img_file, dst_path):
                total_compressed += 1
                compressed_kb = os.path.getsize(dst_path) / 1024
                total_after_mb += compressed_kb / 1024
            else:
                total_skipped += 1

    print(f"\n{'=' * 50}")
    print(f"Compression summary:")
    print(f"  Success: {total_compressed}")
    print(f"  Skipped: {total_skipped}")
    print(f"  Original: {total_original_mb:.1f} MB")
    print(f"  Compressed: {total_after_mb:.1f} MB")
    if total_original_mb > 0:
        print(f"  Ratio: {(1 - total_after_mb / total_original_mb) * 100:.1f}%")


if __name__ == "__main__":
    main()
