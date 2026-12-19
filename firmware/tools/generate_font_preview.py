"""Render firmware/docs/font-preview.png from the installed M5GFX fonts.

Run `python firmware/tools/generate_font_preview.py` after PlatformIO has installed
the m5stack-core2 dependencies. Requires Pillow and a working host clang++.
"""

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import os
import re
import subprocess
import tempfile

from PIL import Image, ImageDraw, ImageFont


FIRMWARE = Path(__file__).resolve().parents[1]
LGFX = FIRMWARE / ".pio/libdeps/m5stack-core2/M5GFX/src/lgfx"
OUTPUT = FIRMWARE / "docs/font-preview.png"
RENDERER = Path(__file__).with_name("render_font_preview.cpp").resolve()
MISSING_SAMPLES = ("No digits", "No uppercase", "No lowercase", "No punctuation")
MARGIN = 24
LABEL_WIDTH = 296
SAMPLE_GAP = 24


def main():
    if not (LGFX / "Fonts").is_dir():
        raise SystemExit("Install the M5GFX dependency first with `pio run -d firmware`.")

    with tempfile.TemporaryDirectory(prefix="m5gfx-font-preview-") as directory:
        work = Path(directory)
        renderer = build_renderer(work)
        manifest = subprocess.check_output([renderer], cwd=work, text=True)
        fonts = [line.split("\t") for line in manifest.splitlines()]
        fonts = sorted((int(height), name) for name, height in fonts)
        image = compose_preview(work, fonts)
        image.save(OUTPUT)
        print(f"{OUTPUT} ({image.width} x {image.height}, {len(fonts)} fonts)")


def build_renderer(work):
    compiler = os.environ.get("CXX", "clang++")
    header = (LGFX / "v1/lgfx_fonts.hpp").read_text(encoding="utf-8")
    font_namespace = header.split("namespace fonts\n  {", 1)[1].split("\n  }", 1)[0]
    names = re.findall(r"extern const lgfx::\w+\s+(\w+)\s*;", font_namespace)
    if not names:
        raise ValueError("No built-in fonts found in lgfx_fonts.hpp")
    (work / "font_entries.inc").write_text(
        "".join(f'    {{"{name}", &lgfx::fonts::{name}}},\n' for name in names),
        encoding="ascii",
    )

    # Select the library's host platform for its ordinary heap and file access.
    # Sprites need no SDL window or SDL runtime, so only the header guard matters.
    (work / "SDL.h").write_text("#define SDL_h_\n", encoding="ascii")
    (work / "SDL_main.h").touch()
    base = LGFX / "v1"
    sources = [
        RENDERER,
        base / "LGFXBase.cpp",
        base / "LGFX_Sprite.cpp",
        base / "lgfx_fonts.cpp",
        base / "panel/Panel_Device.cpp",
        *sorted((base / "misc").glob("*.cpp")),
        *sorted((base / "lv_font").glob("*.c")),
        *sorted((LGFX / "Fonts").rglob("*.c")),
        *sorted((LGFX / "utility").glob("*.c")),
    ]
    objects = [work / f"{source.stem}.o" for source in sources]

    def compile_source(pair):
        source, obj = pair
        language = ["-x", "c++", "-std=c++20"] if source.suffix == ".cpp" else ["-x", "c", "-std=gnu11"]
        subprocess.run(
            [compiler, *language, "-O1", "-w", "-I", work, "-I", LGFX.parent,
             "-c", source, "-o", obj],
            cwd=work,
            check=True,
        )

    with ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(compile_source, zip(sources, objects, strict=True)))

    renderer = work / ("render-fonts.exe" if os.name == "nt" else "render-fonts")
    subprocess.run([compiler, *objects, "-o", renderer], cwd=work, check=True)
    return renderer


def compose_preview(work, fonts):
    label = ImageFont.load_default(size=16)
    detail = ImageFont.load_default(size=13)
    heading = ImageFont.load_default(size=27)
    rows = []
    for height, name in fonts:
        masks = []
        for index in range(len(MISSING_SAMPLES)):
            with Image.open(work / f"{name}-{index}.pgm") as sample:
                bounds = sample.getbbox()
                if bounds and (bounds[0] == 0 or bounds[1] == 0
                               or bounds[2] == sample.width or bounds[3] == sample.height):
                    raise ValueError(f"Possible clipping in {name}, sample {index + 1}")
                masks.append((sample.crop(bounds), bounds[1] - height) if bounds else None)

        top = min([0, *(offset for _, offset in filter(None, masks))])
        bottom = max([height, *(offset + mask.height for mask, offset in filter(None, masks))])
        sample_width = sum(
            mask[0].width if mask else round(detail.getlength(missing))
            for mask, missing in zip(masks, MISSING_SAMPLES, strict=True)
        ) + SAMPLE_GAP * (len(masks) - 1)
        rows.append((name, height, masks, top, max(40, bottom - top) + 14, sample_width))

    header_height = 91
    width = MARGIN + LABEL_WIDTH + max(row[-1] for row in rows) + MARGIN
    image = Image.new("RGB", (width, header_height + sum(row[-2] for row in rows)), "#ffffff")
    draw = ImageDraw.Draw(image)
    draw.rectangle((0, 0, width - 1, header_height - 1), fill="#202831")
    draw.text((MARGIN, 13), "M5GFX bundled fonts", fill="#ffffff", font=heading)
    draw.text((MARGIN, 54), f"{len(rows)} fonts at native pixel sizes, smallest line height first. "
              "Each row shows numbers, uppercase, lowercase, and ASCII punctuation.",
              fill="#dbdfe5", font=detail)

    y = header_height
    for index, (name, height, masks, top, row_height, _) in enumerate(rows):
        if index % 2 == 0:
            draw.rectangle((0, y, width - 1, y + row_height - 1), fill="#f2f4f6")
        draw.text((MARGIN, y + 7), name, fill="#202831", font=label)
        size = f"{height} px line height"
        if name == "Font72x53rle":
            size += " (standalone header)"
        draw.text((MARGIN, y + 28), size, fill="#4f5e6d", font=detail)

        x = MARGIN + LABEL_WIDTH
        for sample, missing in zip(masks, MISSING_SAMPLES, strict=True):
            if sample:
                mask, offset = sample
                image.paste("#202831", (x, y + 7 + offset - top), mask)
                x += mask.width
            else:
                draw.text((x, y + 9), missing, fill="#4f5e6d", font=detail)
                x += round(detail.getlength(missing))
            x += SAMPLE_GAP
        y += row_height

    return image


if __name__ == "__main__":
    main()
