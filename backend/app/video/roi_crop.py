from __future__ import annotations

import io


def crop_zone_with_margin(
    image_bytes: bytes,
    *,
    x1: float,
    y1: float,
    x2: float,
    y2: float,
    margin_pct: float = 0.20,
    max_width: int = 512,
    jpeg_quality: int = 68,
) -> bytes:
    """Crop an image tightly around the normalized zone + margin to cut VLM image tokens.

    Falls back to original bytes if Pillow cannot decode the input.
    """
    try:
        from PIL import Image
    except ImportError:
        return image_bytes

    try:
        with Image.open(io.BytesIO(image_bytes)) as img:
            w, h = img.size
            if w <= 0 or h <= 0:
                return image_bytes

            zw = max(0.05, min(1.0, x2 - x1))
            zh = max(0.05, min(1.0, y2 - y1))
            pad_x = zw * margin_pct
            pad_y = zh * margin_pct

            left = max(0, int((x1 - pad_x) * w))
            top = max(0, int((y1 - pad_y) * h))
            right = min(w, int((x2 + pad_x) * w))
            bottom = min(h, int((y2 + pad_y) * h))
            if right <= left or bottom <= top:
                return image_bytes

            cropped = img.crop((left, top, right, bottom)).convert("RGB")
            if cropped.width > max_width:
                new_h = max(1, int((max_width / cropped.width) * cropped.height))
                cropped = cropped.resize((max_width, new_h), Image.Resampling.BILINEAR)

            out = io.BytesIO()
            cropped.save(out, format="JPEG", quality=jpeg_quality, optimize=True)
            return out.getvalue()
    except Exception:
        return image_bytes
