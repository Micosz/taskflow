#!/usr/bin/env python3
"""Shrink the drawings from build_art.mjs and pack them into desktop/release/art. Needs pngquant and Pillow.

Usage: node desktop/art-source/build_art.mjs drawings && python3 desktop/art-source/pack_art.py drawings
"""
import io
from pathlib import Path
import shutil
import subprocess
import sys
import zipfile

from PIL import Image

FRAMES = 38  # GROW + SWAY in build_art.mjs and stage.py
source, target = Path(sys.argv[1]), Path(__file__).resolve().parents[1] / "release/art"
shutil.rmtree(target, ignore_errors=True)
target.mkdir(parents=True)


def quantized(path, colours):
    return subprocess.run(["pngquant", "--nofs", str(colours), "-"], stdin=path.open("rb"), capture_output=True, check=True).stdout


for theme in ("dark", "light"):
    for name, colours in (("sky", 256), ("hills", 128)):
        (target / f"{name}-{theme}.png").write_bytes(quantized(source / f"{name}-{theme}.png", colours))
    for name in ("olive", "grass"):
        # One palette for the whole strip, so colours do not flicker between frames. The frames stay separate files
        # because Tk needs almost a second to read one very tall transparent image.
        strip = Image.open(io.BytesIO(quantized(source / f"{name}-{theme}.png", 128)))
        height = strip.height // FRAMES
        with zipfile.ZipFile(target / f"{name}-{theme}.zip", "w", zipfile.ZIP_STORED) as archive:
            for index in range(FRAMES):
                frame = io.BytesIO()
                strip.crop((0, index * height, strip.width, (index + 1) * height)).save(frame, "PNG", optimize=True)
                archive.writestr(zipfile.ZipInfo(f"{index:02}.png", (2026, 1, 1, 0, 0, 0)), frame.getvalue())
