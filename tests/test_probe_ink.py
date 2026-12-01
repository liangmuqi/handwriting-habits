import sys
import unittest
from pathlib import Path

try:
    from PIL import Image
except ModuleNotFoundError as error:
    if error.name != "PIL":
        raise
    raise unittest.SkipTest("Ink transect tests require Pillow") from error

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from probe_ink import measure_transect


def sample(strokes=(), *, gradient=False):
    profile = []
    for x in range(41):
        paper = 176 + 2 * x if gradient else 224
        contrast = next((value for left, right, value in strokes if left <= x <= right), 0)
        profile.append(round(paper * (1 - contrast)))

    image = Image.new("L", (41, 7))
    image.putdata(profile * image.height)
    return image


class InkTransectTests(unittest.TestCase):
    def measure(self, image, *, glyph_height=40):
        return measure_transect(image, (4, 3), (36, 3), glyph_height)

    def test_matching_shade_with_different_widths(self):
        narrow = self.measure(sample([(18, 22, 0.7)]))
        wide = self.measure(sample([(16, 24, 0.7)]))

        self.assertEqual(narrow["status"], "ok")
        self.assertEqual(wide["status"], "ok")
        self.assertAlmostEqual(narrow["core_contrast"], wide["core_contrast"], delta=0.015)
        self.assertGreater(wide["width_per_glyph"] - narrow["width_per_glyph"], 0.06)

    def test_matching_width_with_different_shades(self):
        dark = self.measure(sample([(18, 22, 0.7)]))
        light = self.measure(sample([(18, 22, 0.4)]))

        self.assertEqual(dark["status"], "ok")
        self.assertEqual(light["status"], "ok")
        self.assertGreater(dark["core_contrast"] - light["core_contrast"], 0.2)
        self.assertAlmostEqual(dark["width_per_glyph"], light["width_per_glyph"], delta=0.02)

    def test_width_is_relative_to_glyph_height(self):
        image = sample([(18, 22, 0.7)])
        normal = self.measure(image)
        twice_as_tall = self.measure(image, glyph_height=80)

        self.assertEqual(normal["status"], "ok")
        self.assertEqual(twice_as_tall["status"], "ok")
        self.assertAlmostEqual(normal["width_per_glyph"], 2 * twice_as_tall["width_per_glyph"], delta=0.005)

    def test_smooth_paper_gradient_is_not_a_mark(self):
        result = self.measure(sample(gradient=True))

        self.assertEqual(result["status"], "no_ink")
        self.assertIsNone(result["core_contrast"])
        self.assertIsNone(result["width_per_glyph"])

    def test_local_paper_correction_preserves_stroke_measurements(self):
        strokes = [(18, 22, 0.6)]
        plain = self.measure(sample(strokes))
        shaded = self.measure(sample(strokes, gradient=True))

        self.assertEqual(plain["status"], "ok")
        self.assertEqual(shaded["status"], "ok")
        self.assertAlmostEqual(plain["core_contrast"], shaded["core_contrast"], delta=0.02)
        self.assertAlmostEqual(plain["width_per_glyph"], shaded["width_per_glyph"], delta=0.015)

    def test_neighboring_mark_prevents_a_comparison(self):
        result = self.measure(sample([(18, 22, 0.52), (28, 30, 0.8)]))

        self.assertEqual(result["status"], "multiple_marks")
        self.assertIsNone(result["core_contrast"])
        self.assertIsNone(result["width_per_glyph"])

    def test_one_pixel_mark_has_unresolved_width(self):
        result = self.measure(sample([(20, 20, 0.7)]))

        self.assertEqual(result["status"], "unresolved_width")
        self.assertIsNone(result["core_contrast"])
        self.assertIsNone(result["width_per_glyph"])

    def test_clipped_core_still_has_resolvable_width(self):
        result = self.measure(sample([(18, 22, 1)]))

        self.assertEqual(result["status"], "clipped_core")
        self.assertIsNone(result["core_contrast"])
        self.assertAlmostEqual(result["width_per_glyph"], 5 / 40, delta=0.01)


if __name__ == "__main__":
    unittest.main()
