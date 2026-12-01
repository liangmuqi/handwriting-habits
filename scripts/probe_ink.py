"""Measure visible width and local contrast across hand-marked ink strokes."""

import argparse
import json
import math
from pathlib import Path
from statistics import median

from PIL import Image


def luma_at(pixels, size, x, y):
    left, top = math.floor(x), math.floor(y)
    right, bottom = min(left + 1, size[0] - 1), min(top + 1, size[1] - 1)
    dx, dy = x - left, y - top
    upper = pixels[left, top] * (1 - dx) + pixels[right, top] * dx
    lower = pixels[left, bottom] * (1 - dx) + pixels[right, bottom] * dx
    return upper * (1 - dy) + lower * dy


def measure_transect(image, start, end, glyph_height):
    """Cross one marked stroke at its midpoint, using paper at both ends."""
    length = math.dist(start, end)
    if length < 6 or glyph_height <= 0 or not all(
        0 <= x <= image.width - 1 and 0 <= y <= image.height - 1
        for x, y in (start, end)
    ):
        raise ValueError("Use a transect of at least six image pixels and a positive glyph height")

    steps = 2 * math.ceil(length * 2)
    step = length / steps
    pixels = image.load()
    levels = [
        luma_at(pixels, image.size,
                start[0] + (end[0] - start[0]) * n / steps,
                start[1] + (end[1] - start[1]) * n / steps)
        for n in range(steps + 1)
    ]
    empty = {"core_contrast": None, "width_per_glyph": None}
    # One pixel of paper at either end limits the effect of single-pixel noise.
    edge_count = math.floor(1 / step) + 1
    paper_start, paper_end = median(levels[:edge_count]), median(levels[-edge_count:])
    if min(paper_start, paper_end) < 16 or any(
        max(side) - min(side) > 0.08 * paper
        for side, paper in ((levels[:edge_count], paper_start), (levels[-edge_count:], paper_end))
    ):
        return {**empty, "status": "unclear_paper"}

    papers = [paper_start + (paper_end - paper_start) * n / steps for n in range(steps + 1)]
    contrast = [(paper - value) / paper for value, paper in zip(levels, papers)]
    peak = max(contrast)
    if peak < 0.10:
        return {**empty, "status": "no_ink"}

    # Check for a second visible mark at a lower threshold than the width cut.
    visible = [c >= max(0.035, 0.30 * peak) for c in contrast]
    if sum(on and not previous for on, previous in zip(visible, [False] + visible)) > 1:
        return {**empty, "status": "multiple_marks"}
    if not visible[steps // 2]:
        return {**empty, "status": "missed_center"}
    if any(visible[:edge_count]) or any(visible[-edge_count:]):
        return {**empty, "status": "unclear_paper"}

    half = peak / 2
    above_half = [n for n, value in enumerate(contrast) if value >= half]
    left, right = above_half[0], above_half[-1]
    if right - left + 1 != len(above_half):
        return {**empty, "status": "split_core"}
    # Interpolate half-contrast crossings to compare strokes of different darkness.
    before = (half - contrast[left - 1]) / (contrast[left] - contrast[left - 1])
    after = (contrast[right] - half) / (contrast[right] - contrast[right + 1])
    width = (right - left + 1 - before + after) * step
    if width < 2:
        return {**empty, "status": "unresolved_width"}

    core_index = max(range(left, right + 1), key=contrast.__getitem__)
    # Take the central one-pixel band around the strongest part of the stroke.
    core_radius = math.floor(0.5 / step)
    core_start = max(left, core_index - core_radius)
    core_end = min(right, core_index + core_radius)
    clipped = median(levels[core_start:core_end + 1]) <= 1
    return {
        "status": "clipped_core" if clipped else "ok",
        "core_contrast": None if clipped else round(median(contrast[core_start:core_end + 1]), 3),
        "width_per_glyph": round(width / glyph_height, 4),
    }


def measure_samples(config, folder):
    results = {}
    for label, sample in config.items():
        with Image.open(folder / sample["image"]) as source:
            image = source.convert("L")
        rows = [
            measure_transect(image, start, end, sample["glyph_height"])
            for start, end in sample["transects"]
        ]
        summary = {}
        for key in ("core_contrast", "width_per_glyph"):
            values = [row[key] for row in rows if row[key] is not None]
            summary[key] = {
                "median": round(median(values), 4) if len(values) >= 3 else None,
                "valid": len(values),
            }
        results[label] = {"transects": rows, "summary": summary}
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("marks", type=Path, help="JSON of local sample images and marked transects")
    args = parser.parse_args()
    marks = json.loads(args.marks.read_text(encoding="utf-8-sig"))
    print(json.dumps(measure_samples(marks, args.marks.parent), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
