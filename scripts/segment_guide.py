"""Draw only the selected character component from an assembled handwriting plan."""

import argparse
import json
from pathlib import Path

PALETTE = {"strong": "#202020", "light": "#888888", "unknown": "#202020"}
WIDTH = {"thick": 9, "thin": 4, "unknown": 6}


def component_at(assembly, at, part):
    token = next((t for t in assembly["tokens"] if t["at"] == at and t["status"] == "selected"), None)
    if token is None:
        raise ValueError(f"No selected glyph at position {at}")
    glyph = assembly["glyphs"][token["glyph"]]
    segments = [s for s in glyph.get("segments", []) if s["part"] == part]
    if not segments:
        raise ValueError(f"No observed component {part!r} at position {at}")
    return segments, glyph.get("aspect_ratio", 1)


def write_guide(segments, destination, aspect_ratio=1):
    width = round(400 * min(aspect_ratio, 1))
    height = round(400 * min(1 / aspect_ratio, 1))
    size = (width + 16, height + 16)
    paths = [
        (segment, [(round(8 + x * width / 100), round(8 + y * height / 100)) for x, y in segment["path"]])
        for segment in segments
    ]
    if destination.suffix.lower() == ".png":
        from PIL import Image, ImageDraw

        page = Image.new("RGB", size, "#ffffff")
        draw = ImageDraw.Draw(page)
        for segment, path in paths:
            stroke_width = WIDTH[segment.get("width", "unknown")]
            draw.line(path, fill=PALETTE[segment["tone"]], width=stroke_width, joint="curve")
        page.save(destination)
        return

    if destination.suffix.lower() != ".svg":
        raise ValueError("Guide output must be SVG or PNG")
    shapes = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{size[0]}" height="{size[1]}">',
              '<rect width="100%" height="100%" fill="white"/>']
    for segment, path in paths:
        points = " ".join(f"{x},{y}" for x, y in path)
        stroke_width = WIDTH[segment.get("width", "unknown")]
        shapes.append(f'<polyline points="{points}" stroke="{PALETTE[segment["tone"]]}" '
                      f'stroke-width="{stroke_width}" stroke-linejoin="round" fill="none"/>')
    shapes.append("</svg>")
    destination.write_text("\n".join(shapes), encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("assembly", type=Path)
    parser.add_argument("at", type=int)
    parser.add_argument("part")
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    assembly = json.loads(args.assembly.read_text(encoding="utf-8-sig"))
    segments, aspect_ratio = component_at(assembly, args.at, args.part)
    write_guide(segments, args.output, aspect_ratio)


if __name__ == "__main__":
    main()
