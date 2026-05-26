"""商品画像のリサイズ・出品用パス生成。"""
from __future__ import annotations

import os
import shutil
from pathlib import Path

from config.settings import OUTPUT_DIR, ROOT

IMAGES_IN = ROOT / "data" / "resale_images"
IMAGES_OUT = OUTPUT_DIR / "listing_images"
MAX_EDGE = int(os.environ.get("RESALE_IMAGE_MAX_EDGE", "1600"))
JPEG_QUALITY = int(os.environ.get("RESALE_IMAGE_JPEG_QUALITY", "88"))


def prepare_sku_images(sku: str, *, dry_run: bool = False) -> list[str]:
    """
    data/resale_images/{SKU}/*.jpg → output_csv/listing_images/{SKU}/
    Pillow があればリサイズ、なければコピーのみ。
    """
    src_dir = IMAGES_IN / sku
    if not src_dir.is_dir():
        return []

    dst_dir = IMAGES_OUT / sku
    urls: list[str] = []
    base_url = os.environ.get("RESALE_IMAGE_BASE_URL", "").strip().rstrip("/")

    try:
        from PIL import Image
    except ImportError:
        Image = None  # type: ignore[misc, assignment]

    if not dry_run:
        dst_dir.mkdir(parents=True, exist_ok=True)

    for i, src in enumerate(sorted(src_dir.glob("*"))):
        if src.suffix.lower() not in (".jpg", ".jpeg", ".png", ".webp"):
            continue
        dst = dst_dir / f"{i + 1:02d}.jpg"
        if dry_run:
            urls.append(str(dst))
            continue
        if Image is not None:
            with Image.open(src) as im:
                im = im.convert("RGB")
                im.thumbnail((MAX_EDGE, MAX_EDGE))
                im.save(dst, "JPEG", quality=JPEG_QUALITY, optimize=True)
        else:
            shutil.copy2(src, dst)
        if base_url:
            urls.append(f"{base_url}/{sku}/{dst.name}")
        else:
            urls.append(str(dst.resolve()))

    return urls
