"""The image series as an animation (GIF, and MP4 when ffmpeg is on the server), built from the epoch images the player already shows.

Display layer only: it reuses render.epoch_png (the one brightness scale of the player) and burns the frame date (and the flagged label) into each
frame, as the player does. Nothing is measured here and no archive is contacted.
"""
from __future__ import annotations

import io
import shutil
import subprocess
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

FRAME_PX = 320
BASE_DELAY_MS = 700          # one frame at 1x, the same pace as the player (frontend/src/player.ts)
SPEEDS = (0.5, 1, 2, 4)
FLAGGED_LABEL = "flagged: shown as an image, not a measurement"
MAX_FRAMES = 200


# Milliseconds per GIF frame for a playback speed; an unknown speed falls back to normal.
def frame_delay_ms(speed: float) -> int:
    return round(BASE_DELAY_MS / (speed if speed in SPEEDS else 1))


# Tells whether ffmpeg is installed, so the video export can be offered or refused.
def ffmpeg_available() -> bool:
    return shutil.which("ffmpeg") is not None


def sequence(epochs, show_flagged: bool = True):
    """The playback order of the player: chronological, every epoch with an image, or only the usable ones."""
    return sorted((e for e in epochs if show_flagged or e.usable), key=lambda e: e.mjd)[:MAX_FRAMES]


# Default font at a size, with a fallback for old Pillow versions that take no size.
def _font(size: int):
    try:
        return ImageFont.load_default(size=size)
    except TypeError:     # very old Pillow: the fixed default font
        return ImageFont.load_default()


def burn_label(png: bytes, date: str, flagged: bool) -> Image.Image:
    """One RGB frame with the date (UTC) at the top left and, for a flagged epoch, the banner at the bottom."""
    im = Image.open(io.BytesIO(png)).convert("RGB").resize((FRAME_PX, FRAME_PX), Image.NEAREST)
    d = ImageDraw.Draw(im, "RGBA")
    f = _font(15)
    text = f"{date} UTC"
    x0, y0, x1, y1 = d.textbbox((8, 6), text, font=f)
    d.rectangle((x0 - 4, y0 - 3, x1 + 4, y1 + 3), fill=(0, 0, 0, 170))
    d.text((8, 6), text, font=f, fill=(255, 255, 255, 255))
    if flagged:
        g = _font(11)
        bx0, by0, bx1, by1 = d.textbbox((8, FRAME_PX - 24), FLAGGED_LABEL, font=g)
        d.rectangle((bx0 - 4, by0 - 3, bx1 + 4, by1 + 3), fill=(120, 20, 20, 200))
        d.text((8, FRAME_PX - 24), FLAGGED_LABEL, font=g, fill=(255, 255, 255, 255))
    return im


# Encodes the frames as a looping GIF with one adaptive palette per frame.
def build_gif(frames: list[Image.Image], speed: float = 1) -> bytes:
    if len(frames) < 2:
        raise ValueError("An animation needs at least two frames.")
    out = io.BytesIO()
    pal = [f.convert("P", palette=Image.ADAPTIVE, colors=128) for f in frames]
    pal[0].save(out, format="GIF", save_all=True, append_images=pal[1:], duration=frame_delay_ms(speed), loop=0, disposal=1)
    return out.getvalue()


def build_mp4(frames: list[Image.Image], speed: float = 1) -> bytes:
    """H.264 in an MP4 through ffmpeg (a repeat of each frame fills the frame time at 25 frames a second). Raises RuntimeError if ffmpeg fails."""
    if not ffmpeg_available():
        raise RuntimeError("ffmpeg is not installed on this server.")
    if len(frames) < 2:
        raise ValueError("An animation needs at least two frames.")
    fps_in = 1000.0 / frame_delay_ms(speed)
    with tempfile.TemporaryDirectory() as tmp:
        for i, f in enumerate(frames):
            f.save(Path(tmp) / f"f{i:04d}.png")
        dst = Path(tmp) / "out.mp4"
        cmd = ["ffmpeg", "-y", "-loglevel", "error", "-framerate", f"{fps_in:.4f}", "-i", str(Path(tmp) / "f%04d.png"),
               "-vf", "format=yuv420p", "-r", "25", "-c:v", "libx264", "-movflags", "+faststart", str(dst)]
        p = subprocess.run(cmd, capture_output=True, timeout=120)
        if p.returncode != 0 or not dst.exists():
            raise RuntimeError("ffmpeg could not make the video.")
        return dst.read_bytes()
