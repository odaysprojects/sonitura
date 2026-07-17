"""Screen capture via the built-in macOS `screencapture` tool (main display only)."""
import os
import subprocess

import config


def logical_size():
    """Main display size in points (the space window coordinates live in), or None."""
    try:
        from Quartz import CGDisplayBounds, CGMainDisplayID
        b = CGDisplayBounds(CGMainDisplayID())
        return int(b.size.width), int(b.size.height)
    except Exception:
        return None


def to_screen(x, y, image_size):
    """Map image-pixel coordinates onto screen points (1:1 after capture())."""
    target = logical_size()
    if target and image_size and image_size[0]:
        s = target[0] / image_size[0]
        return int(x * s), int(y * s)
    return int(x), int(y)


def png_size(path):
    with open(path, "rb") as f:
        head = f.read(24)
    if head[:8] != b"\x89PNG\r\n\x1a\n" or head[12:16] != b"IHDR":
        return None
    return int.from_bytes(head[16:20], "big"), int.from_bytes(head[20:24], "big")


def capture():
    """Screenshot the main display, downscaled from Retina to logical resolution.

    At logical resolution text stays readable, the upload shrinks ~4x, and image
    pixel coordinates equal screen point coordinates — so a [POINT:x,y] from the
    model maps straight onto the screen.

    Returns (path, (width, height)) or None. Requires the terminal to have the
    Screen Recording permission; without it macOS silently captures wallpaper only.
    """
    os.makedirs(config.STATE_DIR, exist_ok=True)
    path = os.path.join(config.STATE_DIR, "screen.png")
    r = subprocess.run(["screencapture", "-x", "-m", path], capture_output=True)
    if r.returncode != 0 or not os.path.exists(path):
        return None
    size = png_size(path)
    if size is None:
        return None
    target = logical_size()
    if target and size[0] > target[0]:
        subprocess.run(["sips", "--resampleWidth", str(target[0]), path],
                       capture_output=True)
        size = png_size(path) or size
    return path, size
