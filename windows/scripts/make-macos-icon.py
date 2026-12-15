#!/usr/bin/env python3
"""Regenerate assets/icon/app.icns (macOS app icon) from assets/icon/logo.png.

The icon is a white rounded square on a transparent 1024x1024 canvas that
follows Apple's macOS icon grid (824x824 shape, corner radius ~185, soft drop
shadow), with the transparent blue folder logo centred inside it. macOS 26+
wraps icons that are not a rounded square in a grey frame, hence the shape.

Usage: python3 scripts/make-macos-icon.py   (needs Pillow and macOS iconutil)
Pass --preview PATH to also write the 1024 px master PNG.
"""
from __future__ import annotations

import argparse
import shutil
import subprocess
import tempfile
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFilter

ROOT = Path(__file__).resolve().parents[1]
LOGO = ROOT / "assets" / "icon" / "logo.png"
ICNS = ROOT / "assets" / "icon" / "app.icns"

CANVAS = 1024
SHAPE = 824  # Apple macOS icon grid: shape inset 100 px on each side
RADIUS = 185
LOGO_FRACTION = 0.62  # logo image width relative to the shape width
SHADOW_OFFSET = 10
SHADOW_BLUR = 12
SHADOW_ALPHA = 0.28
SS = 4  # supersampling for the rounded-square edge


def render_master() -> Image.Image:
    inset = (CANVAS - SHAPE) // 2
    big = Image.new("L", (SHAPE * SS, SHAPE * SS), 0)
    ImageDraw.Draw(big).rounded_rectangle(
        (0, 0, SHAPE * SS - 1, SHAPE * SS - 1), radius=RADIUS * SS, fill=255
    )
    mask_shape = big.resize((SHAPE, SHAPE), Image.LANCZOS)
    mask = Image.new("L", (CANVAS, CANVAS), 0)
    mask.paste(mask_shape, (inset, inset))

    shadow_mask = ImageChops.offset(mask, 0, SHADOW_OFFSET).filter(
        ImageFilter.GaussianBlur(SHADOW_BLUR)
    )
    shadow_mask = shadow_mask.point(lambda v: int(v * SHADOW_ALPHA))
    canvas = Image.new("RGBA", (CANVAS, CANVAS), (0, 0, 0, 0))
    canvas.paste(Image.new("RGBA", (CANVAS, CANVAS), (0, 0, 0, 255)), (0, 0), shadow_mask)
    canvas.paste(Image.new("RGBA", (CANVAS, CANVAS), (255, 255, 255, 255)), (0, 0), mask)

    logo = Image.open(LOGO).convert("RGBA")
    side = round(SHAPE * LOGO_FRACTION)
    logo = logo.resize((side, side), Image.LANCZOS)
    offset = (CANVAS - side) // 2
    canvas.alpha_composite(logo, (offset, offset))
    return canvas


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--preview", type=Path, help="also write the 1024 px master PNG here")
    args = parser.parse_args()

    master = render_master()
    if args.preview:
        master.save(args.preview)

    with tempfile.TemporaryDirectory() as tmp:
        iconset = Path(tmp) / "app.iconset"
        iconset.mkdir()
        for size in (16, 32, 128, 256, 512):
            master.resize((size, size), Image.LANCZOS).save(iconset / f"icon_{size}x{size}.png")
            master.resize((size * 2, size * 2), Image.LANCZOS).save(
                iconset / f"icon_{size}x{size}@2x.png"
            )
        out = Path(tmp) / "app.icns"
        subprocess.run(["iconutil", "-c", "icns", str(iconset), "-o", str(out)], check=True)
        shutil.copyfile(out, ICNS)
    print(f"Wrote {ICNS}")


if __name__ == "__main__":
    main()
