"""Screen capture. Windows libraries are optional imports so the package
imports cleanly on Linux/macOS for tests and CI."""
from __future__ import annotations

import base64
import io
from dataclasses import dataclass


class CaptureUnavailable(RuntimeError):
    pass


@dataclass(frozen=True)
class Screenshot:
    image_bytes: bytes
    width: int
    height: int
    mime_type: str = "image/png"


# 1x1 transparent PNG, used only for the labelled offline demo.
_DEMO_PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8Xw8AAwMCAO+ip1sAAAAASUVORK5CYII="
)


def demo_screenshot() -> Screenshot:
    return Screenshot(image_bytes=_DEMO_PNG, width=1, height=1)


def downscale_png(image_bytes: bytes, max_width: int = 960) -> tuple[bytes, int, int]:
    """Downscale to a small JPEG with Pillow when available; else return as-is.

    A 960px JPEG is a fraction of a full PNG upload, which is the main
    per-step latency cost when sending screenshots to the planner.
    """
    try:
        from PIL import Image
    except ImportError:
        return image_bytes, 0, 0
    image = Image.open(io.BytesIO(image_bytes)).convert("RGB")
    if image.width > max_width:
        ratio = max_width / image.width
        image = image.resize((max_width, max(1, int(image.height * ratio))))
    buffer = io.BytesIO()
    image.save(buffer, format="JPEG", quality=70, optimize=True)
    return buffer.getvalue(), image.width, image.height


def foreground_window_rect():
    try:
        import uiautomation as auto
        rect = auto.GetForegroundControl().BoundingRectangle
        return (rect.left, rect.top, rect.right, rect.bottom)
    except Exception:
        return None

def crop_png(image_bytes: bytes, rect, screen_size) -> bytes:
    try:
        from PIL import Image
    except ImportError:
        return image_bytes
    image = Image.open(io.BytesIO(image_bytes)).convert("RGB")
    sx = image.width / max(1, screen_size[0]); sy = image.height / max(1, screen_size[1])
    box = (max(0,int(rect[0]*sx)), max(0,int(rect[1]*sy)),
           min(image.width,int(rect[2]*sx)), min(image.height,int(rect[3]*sy)))
    if box[2]-box[0] < 50 or box[3]-box[1] < 50:
        return image_bytes
    buffer = io.BytesIO(); image.crop(box).save(buffer, format="PNG")
    return buffer.getvalue()

def capture_screen(max_width: int = 960, private: bool = False) -> Screenshot:
    """Capture the primary monitor with mss. Raises CaptureUnavailable if the
    optional dependency or a display is missing."""
    try:
        import mss
        import mss.tools
    except ImportError as exc:
        raise CaptureUnavailable("mss is not installed; run pip install -r requirements.txt") from exc
    try:
        with mss.mss() as sct:
            monitor = sct.monitors[1] if len(sct.monitors) > 1 else sct.monitors[0]
            shot = sct.grab(monitor)
            png = mss.tools.to_png(shot.rgb, shot.size)
    except Exception as exc:  # display/driver errors differ by platform
        raise CaptureUnavailable(f"Screen capture failed: {exc}") from exc
    if private:
        rect = foreground_window_rect()
        if rect:
            png = crop_png(png, rect, shot.size)
    data, width, height = downscale_png(png, max_width=max_width)
    mime = "image/jpeg" if width else "image/png"
    return Screenshot(image_bytes=data, width=width or shot.width, height=height or shot.height, mime_type=mime)
