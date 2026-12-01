import copy
import importlib.util
import json
import tempfile
import unittest
from pathlib import Path
from xml.etree import ElementTree


ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("assemble", ROOT / "scripts" / "assemble.py")
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)
REVIEW_SPEC = importlib.util.spec_from_file_location("review", ROOT / "scripts" / "review.py")
REVIEW = importlib.util.module_from_spec(REVIEW_SPEC)
REVIEW_SPEC.loader.exec_module(REVIEW)
GUIDE_SPEC = importlib.util.spec_from_file_location("segment_guide", ROOT / "scripts" / "segment_guide.py")
GUIDE = importlib.util.module_from_spec(GUIDE_SPEC)
GUIDE_SPEC.loader.exec_module(GUIDE)


class AssemblyTests(unittest.TestCase):
    def setUp(self):
        example = ROOT / "examples" / "symbolic"
        self.profile = json.loads((example / "symbols.json").read_text(encoding="utf-8"))
        self.plan = json.loads((example / "assembly-plan.json").read_text(encoding="utf-8"))

    def test_blind_prompt_keeps_drawable_features_without_source_references(self):
        result = MODULE.assemble(self.profile, self.plan)
        prompt = MODULE.drawing_prompt(result, blind=True)
        normal = MODULE.drawing_prompt(result)
        for path in result["samples"].values():
            self.assertNotIn(path, prompt)
            self.assertIn(path, normal)
        for glyph in result["glyphs"].values():
            self.assertIn(glyph["features"][0], prompt)
            for item in glyph["evidence"]:
                self.assertNotIn(item["locator"], prompt)
                self.assertIn(item["locator"], normal)
        self.assertIn(result["text"], prompt)
        for index, line in enumerate(result["lines"], 1):
            self.assertIn(f"{index}. {line}", prompt)

    def test_component_guide_preserves_original_glyph_aspect_ratio(self):
        selection = self.plan["selections"][0]
        glyph = self.profile["glyphs"][selection["glyph"]]
        glyph["aspect_ratio"] = 2
        glyph["segments"] = [{
            "id": "edge", "part": "左部", "shape": "低斜边", "path": [[0, 0], [100, 100]],
            "tone": "unknown",
        }]
        assembly = MODULE.assemble(self.profile, self.plan)
        trace, aspect = GUIDE.component_at(assembly, selection["at"], "左部")
        with tempfile.TemporaryDirectory() as directory:
            svg = Path(directory) / "guide.svg"
            GUIDE.write_guide(trace, svg, aspect)
            tree = ElementTree.parse(svg)
        root = tree.getroot()
        self.assertEqual((root.get("width"), root.get("height")), ("416", "216"))
        self.assertEqual(root.find("{http://www.w3.org/2000/svg}polyline").get("points"), "8,8 408,208")

    def test_natural_wrap_preserves_paragraphs_without_prescribing_lines(self):
        self.plan.update(text="记下。\n再记。", lines=None, selections=[], applications=[])
        result = MODULE.assemble(self.profile, self.plan)
        self.assertEqual(self.plan["text"], "".join(t["char"] for t in result["tokens"]))
        for blind in (False, True):
            prompt = MODULE.drawing_prompt(result, blind=blind)
            self.assertIn(self.plan["text"], prompt)
            self.assertNotIn("1. 记下。", prompt)

    def matched_plan(self, lines=None):
        self.plan.update(text="𠮷记下，又记下。", lines=lines, selections=[],
                         applications=[{"habit": "h-local-height", "match": "记下"}])
        return MODULE.assemble(self.profile, self.plan)

    def test_match_follows_text_and_includes_both_neighborhoods(self):
        result = self.matched_plan()
        self.assertEqual([a["span"] for a in result["applications"]], [[2, 3], [6, 7]])
        prompt = MODULE.drawing_prompt(result, blind=True)
        self.assertIn("𠮷【记下】，", prompt)
        self.assertIn("又【记下】。", prompt)
        self.assertNotIn("span", self.plan["applications"][0])

    def test_match_respects_fixed_line_breaks_and_flags_stale_text(self):
        result = self.matched_plan(["𠮷记", "下，又记下。"])
        self.assertEqual([a["span"] for a in result["applications"]], [[6, 7]])
        self.plan["applications"][0]["match"] = "记起"
        with self.assertRaisesRegex(ValueError, "No within-line match"):
            MODULE.assemble(self.profile, self.plan)

    def test_group_placement_precedes_glyphs_and_stays_inside_hard_lines(self):
        self.matched_plan()
        habit = self.profile["habits"]["h-local-height"]
        habit["role"] = "placement"
        result = MODULE.assemble(self.profile, self.plan)
        prompt = MODULE.drawing_prompt(result, blind=True)
        placement, glyphs = prompt.split("## 逐字选定的变体")
        self.assertIn("𠮷【记下】，", placement)
        self.assertIn("又【记下】。", placement)
        self.assertNotIn("【记下】", glyphs)
        evidence = habit["evidence"][0]
        self.assertNotIn(evidence["locator"], prompt)
        normal_placement = MODULE.drawing_prompt(result).split("## 逐字选定的变体")[0]
        self.assertIn(f"{habit['instruction']} 依据：{evidence['sample']} / {evidence['locator']}。", normal_placement)
        self.plan["lines"] = ["𠮷记", "下，又记下。"]
        self.plan["applications"] = [{"habit": "h-local-height", "span": [2, 3]}]
        with self.assertRaisesRegex(ValueError, "crosses a hard line break"):
            MODULE.assemble(self.profile, self.plan)

    def test_width_cannot_promote_a_failed_or_unverified_join(self):
        result = self.matched_plan()
        form = REVIEW.review_form(result)
        form.update(content="pass", overall="pass")
        for group in form["groups"].values():
            group.update(shape="pass", join="pass", note="The short hook fits the following entry.")
        self.assertTrue(REVIEW.assess(result, form)["eligible"])
        group = form["groups"]["h-local-height@6-7"]
        for state in ("fail", "unknown"):
            group["join"] = state
            verdict = REVIEW.assess(result, form)
            self.assertEqual(verdict, {"content": "pass", "style": state, "eligible": False})
        del form["groups"]["h-local-height@6-7"]
        with self.assertRaisesRegex(ValueError, "frozen group locations"):
            REVIEW.assess(result, form)

    def test_literal_square_symbol_is_distinct_from_uncertain_readback(self):
        self.assertEqual(REVIEW.readback_verdict("□+x", "□+x"), ("pass", []))
        self.assertEqual(REVIEW.readback_verdict("□+x", "□+×")[0], "fail")
        self.assertEqual(REVIEW.readback_verdict("x+C", "□+C")[0], "unknown")

    def mixed_expression(self):
        instruction = "指数²缩小并抬高到 x 的右上方。"
        self.plan.update(text="若 f(x)=∫√2×x²−C dx", lines=None, selections=[], applications=[
            {"habit": "exponent", "match": "x²"},
            {"habit": "differential", "match": "dx"},
        ])
        evidence = [{"sample": "S01", "locator": "算式右上指数"}]
        self.profile["habits"]["exponent"] = {
            "scope": "group", "instruction": "保持变量和上标的相对位置。", "evidence": evidence,
            "checks": [{"id": "raised", "instruction": instruction}],
        }
        self.profile["habits"]["differential"] = {
            "scope": "group", "instruction": "保持微分记号。",
            "evidence": [{"sample": "S01", "locator": "积分末端的 dx"}],
            "checks": [{"id": "spacing", "instruction": "让 d 和 x 靠近，作为一个微分单位。"}],
        }
        for at in (1, 3, 5, 8, 9, 10, 11, 13, 14, 15):
            char = self.plan["text"][at - 1]
            context = {"若": "body", "²": "math-superscript"}.get(char, "math")
            glyph_id = f"math-{at}"
            self.profile["glyphs"][glyph_id] = {
                "char": char, "structure": ["WHOLE", char], "features": ["沿用样本所见字形。"],
                "contexts": [context], "evidence": evidence,
            }
            self.plan["selections"].append({"at": at, "glyph": glyph_id, "context": context})
        return MODULE.assemble(self.profile, self.plan)

    def test_mixed_unicode_group_check_can_fail_when_readback_and_join_pass(self):
        result = self.mixed_expression()
        self.assertEqual("".join(t["char"] for t in result["tokens"]), "若 f(x)=∫√2×x²−C dx")
        self.assertEqual([t["char"] for t in result["tokens"] if t["status"] == "selected"],
                         ["若", "f", "x", "∫", "√", "2", "×", "²", "−", "C"])
        prompt = MODULE.drawing_prompt(result, blind=True)
        self.assertIn("×【x²】−", prompt)
        self.assertIn("【dx】", prompt)
        self.assertIn("指数²缩小并抬高到 x 的右上方。", prompt)
        self.assertNotIn("算式右上指数", prompt)
        self.assertIn("算式右上指数", MODULE.drawing_prompt(result))
        for old, new in (("×", "x"), ("C", "c")):
            with self.subTest(old=old, new=new):
                readback = result["text"].replace(old, new)
                self.assertEqual(REVIEW.readback_verdict(result["text"], readback)[0], "fail")
                self.plan["text"] = readback
                with self.assertRaisesRegex(ValueError, "Glyph character mismatch"):
                    MODULE.assemble(self.profile, self.plan)
                self.plan["text"] = result["text"]

        form = REVIEW.review_form(result)
        focus = "exponent@12-13"
        form.update(readback=result["text"], overall="pass", focus=focus)
        for observed in form["groups"].values():
            observed.update(shape="pass", join="pass", note="The group is legible.")
        form["groups"]["differential@17-18"]["checks"]["spacing"].update(
            grade="pass", note="The differential is kept together.")
        group = form["groups"][focus]
        group["checks"]["raised"].update(grade="fail", note="The exponent sits alongside x at baseline height.")
        report = REVIEW.difference_report(result, form)
        self.assertEqual((report["content"], report["style"], report["eligible"]), ("pass", "fail", False))
        self.assertEqual(report["next"], focus)
        self.assertEqual(report["differences"][0]["checks"], group["checks"])

    def test_group_checks_reject_changed_expectations_and_duplicate_ids(self):
        result = self.mixed_expression()
        form = REVIEW.review_form(result)
        checks = form["groups"]["exponent@12-13"]["checks"]
        checks["raised"]["instruction"] = "A different check."
        with self.assertRaisesRegex(ValueError, "Group check instruction changed"):
            REVIEW.assess(result, form)
        checks.clear()
        with self.assertRaisesRegex(ValueError, "frozen visual checks"):
            REVIEW.assess(result, form)

        registered = self.profile["habits"]["exponent"]["checks"]
        registered.append(registered[0].copy())
        with self.assertRaisesRegex(ValueError, "unique IDs"):
            MODULE.assemble(self.profile, self.plan)

    def test_group_check_failure_blocks_promotion_or_counts_as_regression(self):
        self.mixed_expression()
        self.profile["habits"]["function-group"] = self.profile["habits"]["h-local-height"]
        self.plan["applications"].extend([
            {"habit": "function-group", "match": "f(x)"},
            {"habit": "h-local-height", "span": [13, 15]},
        ])
        result = MODULE.assemble(self.profile, self.plan)
        candidate = REVIEW.review_form(result)
        candidate.update(readback=result["text"], overall="pass")
        for group in candidate["groups"].values():
            group.update(shape="pass", join="pass", note="The group is legible.")
        candidate["groups"]["differential@17-18"]["checks"]["spacing"].update(
            grade="pass", note="The differential is kept together.")
        check = candidate["groups"]["exponent@12-13"]["checks"]["raised"]
        check.update(grade="fail", note="No relative rise at the exponent.")
        baseline = copy.deepcopy(candidate)
        paired = REVIEW.comparison_form(result)
        for aspect in ("rhythm", "ink", "ink_tone", "endings"):
            paired[aspect].update(change="same", note="The overall appearance is similar.")
        for key, pair in paired["groups"].items():
            pair.update(shape="same", join="same", note="Group spacing was retained.")
            if key.startswith(("function-group@", "h-local-height@")):
                baseline["groups"][key].update(shape="fail", note="The mark was poorly formed.")
                pair.update(shape="closer", note="The mark is clearer.")
        result_with_failure = REVIEW.compare_reviews(result, baseline, candidate, paired)
        self.assertEqual(len(result_with_failure["improved_habits"]), 2)
        self.assertEqual(result_with_failure["decision"], "keep_local_only")

        baseline["groups"]["exponent@12-13"]["checks"]["raised"].update(
            grade="pass", note="The exponent is above the variable.")
        report = REVIEW.compare_reviews(result, baseline, candidate, paired)
        self.assertEqual(report["decision"], "resolve_regression")
        self.assertEqual(report["regressions"][0]["aspect"], "group_check:raised")

    def test_no_local_evidence_cannot_promote_layout(self):
        self.plan["applications"] = []
        result = MODULE.assemble(self.profile, self.plan)
        form = REVIEW.review_form(result)
        form.update(content="pass", overall="pass")
        self.assertEqual(REVIEW.assess(result, form)["style"], "unknown")

    def test_existing_explicit_group_spans_are_reviewed(self):
        result = MODULE.assemble(self.profile, self.plan)
        groups = REVIEW.review_form(result)["groups"]
        self.assertEqual(groups["h-local-height@1-4"]["phrase"], "记下想法")

    def test_difference_report_prioritizes_text_then_a_failed_group(self):
        result = self.matched_plan()
        form = REVIEW.review_form(result)
        focus = "h-local-height@2-3"
        form["groups"][focus].update(shape="fail", note="Missing the low fold.")
        form.update(readback="𠮷记下\n，又记下！", focus=focus)
        report = REVIEW.difference_report(result, form)
        self.assertEqual(report["next"], "fix_text")
        self.assertEqual(report["text_edits"], [
            {"kind": "replace", "at": 8, "expected": "。", "read": "！"}
        ])
        form["readback"] = "𠮷记下\n，又记下。"
        report = REVIEW.difference_report(result, form)
        self.assertEqual(report["content"], "pass")
        self.assertEqual(report["next"], focus)
        self.assertFalse(report["eligible"])

    def test_difference_report_keeps_unclear_glyph_unresolved(self):
        result = self.matched_plan()
        form = REVIEW.review_form(result)
        form["readback"] = "𠮷□下，又记下。"
        report = REVIEW.difference_report(result, form)
        self.assertEqual(report["content"], "unknown")
        self.assertEqual(report["next"], "confirm_text")
        self.assertEqual(report["text_edits"][0]["at"], 2)

    def test_segment_width_and_tone_are_independent_quality_gates(self):
        item = self.plan["selections"][0]
        glyph = self.profile["glyphs"][item["glyph"]]
        glyph["segments"] = [{
            "id": "base", "part": "底笔", "shape": "短低折",
            "path": [[10, 82], [44, 83]], "tone": "strong", "width": "thick",
        }]
        result = MODULE.assemble(self.profile, self.plan)
        self.assertIn("较浓；相对较宽", MODULE.drawing_prompt(result, blind=True))
        checks = REVIEW.review_form(result)
        checks.update(readback=result["text"], overall="pass")
        for group in checks["groups"].values():
            group.update(shape="pass", join="pass", note="Both relationships match the reference.")
        segment_id = f"{item['at']}:base"
        segment = checks["segments"][segment_id]
        segment.update(shape="pass", tone="pass", width="fail", note="Dark but visibly too thin.")
        report = REVIEW.difference_report(result, checks)
        self.assertFalse(report["eligible"])
        self.assertEqual(report["segment_differences"][0]["width"], "fail")
        segment.update(width="pass", note="Core tone and width both match.")
        self.assertTrue(REVIEW.difference_report(result, checks)["eligible"])
        del checks["segments"][segment_id]
        with self.assertRaisesRegex(ValueError, "every selected segment"):
            REVIEW.difference_report(result, checks)

    def test_misplaced_landmark_fails_even_when_segment_checks_pass(self):
        self.plan.update(text="好", lines=None, applications=[],
                         selections=[{"at": 1, "glyph": "hao-test", "context": "body"}])
        opening = "女旁左下尖角在三角留白下方"
        self.profile["glyphs"]["hao-test"] = {
            "char": "好", "structure": ["LR", "女", "子"],
            "features": ["保留女旁的低部留白。"], "contexts": ["body"],
            "evidence": [{"sample": "S01", "locator": "synthetic landmark fixture"}],
            "segments": [{
                "id": "base", "part": "女", "shape": "短低折",
                "path": [[10, 82], [44, 83]], "tone": "strong", "width": "thick",
            }],
            "landmarks": [{"id": "lower-tip", "part": "女", "point": [10, 82], "check": opening}],
        }
        result = MODULE.assemble(self.profile, self.plan)
        self.assertIn(opening, MODULE.drawing_prompt(result, blind=True))
        checks = REVIEW.review_form(result)
        checks.update(readback=result["text"], overall="pass")
        base = "1:base"
        focus = "1:@lower-tip"
        checks["segments"][base].update(shape="pass", tone="pass", width="pass", note="The base matches.")
        landmark = checks["segments"][focus]
        self.assertEqual(landmark["expected_bounds"], [10, 82, 10, 82])
        self.assertEqual(landmark["expected_shape"], opening)
        landmark.update(shape="pass", note="The tip is below the opening.")
        self.assertTrue(REVIEW.difference_report(result, checks)["eligible"])

        landmark.update(shape="fail", note="The tip rises above the opening.")
        checks.update(focus=focus, adjustment="Place the tip below the opening.", recheck=base)
        report = REVIEW.difference_report(result, checks)
        self.assertEqual(report["content"], "pass")
        self.assertEqual(report["style"], "fail")
        self.assertFalse(report["eligible"])
        self.assertEqual([item["id"] for item in report["segment_differences"]], [focus])
        self.assertEqual(report["next"], focus)
        self.assertEqual(report["next_step"], {
            "focus": focus, "change": "Place the tip below the opening.", "recheck": base,
        })

    def test_unobserved_character_borrows_only_requested_component_checks(self):
        crossing = "同一条短斜先经过长挑"
        continuation = "短斜继续穿过右侧陡边"
        seam = "短斜尾贴住子左下角"
        evidence = [{"sample": "S01", "locator": "source-only locator"}]
        source = "hao-transfer-source"
        self.profile["glyphs"][source] = {
            "char": "好", "structure": ["LR", "女", "子"],
            "features": ["源字外框宽于字高"], "contexts": ["body"], "evidence": evidence,
            "landmarks": [
                {"id": "first", "part": "女", "point": [32, 51], "check": crossing},
                {"id": "second", "part": "女", "point": [40, 71], "check": continuation},
                {"id": "seam", "part": "女", "point": [54, 91], "check": seam},
            ],
        }
        borrowing = {"at": 1, "glyph": source, "part": "女", "context": "body", "landmarks": ["second", "first"]}
        self.plan.update(text="她", lines=None, selections=[], applications=[], component_applications=[borrowing])
        result = MODULE.assemble(self.profile, self.plan)
        token, = result["tokens"]
        self.assertEqual(token["status"], "unobserved")
        self.assertNotIn("glyph", token)
        self.assertEqual(result["glyphs"], {})
        component = token["component"]
        self.assertEqual(component["source_glyph"], source)
        self.assertEqual(component["evidence"], evidence)
        self.assertEqual(component["landmarks"], [
            {"id": "second", "part": "女", "check": continuation},
            {"id": "first", "part": "女", "check": crossing},
        ])

        prompt = MODULE.drawing_prompt(result, blind=True)
        self.assertIn(crossing, prompt)
        self.assertIn(continuation, prompt)
        for detail in (source, evidence[0]["locator"], '["LR", "女", "子"]', "源字外框宽于字高", seam, "(32,51)"):
            self.assertNotIn(detail, prompt)

        form = REVIEW.review_form(result)
        form.update(readback="她", overall="pass")
        focus = "1:@second"
        self.assertEqual(set(form["segments"]), {"1:@first", focus})
        for entry in form["segments"].values():
            self.assertEqual(entry["char"], "她")
            self.assertIsNone(entry["expected_bounds"])
        form["segments"]["1:@first"].update(shape="pass", note="The first intersection is visible.")
        form["segments"][focus].update(shape="fail", note="The slash stops before the second intersection.")
        form["focus"] = focus
        report = REVIEW.difference_report(result, form)
        self.assertFalse(report["eligible"])
        self.assertEqual(report["next"], focus)

        borrowing["part"] = "子"
        with self.assertRaisesRegex(ValueError, "landmarks from the named component"):
            MODULE.assemble(self.profile, self.plan)

    def test_difference_report_suggests_change_only_after_confirmed_readback(self):
        result = self.matched_plan()
        form = REVIEW.review_form(result)
        focus, recheck = form["groups"]
        form["groups"][focus].update(shape="fail", note="Top stroke merged with adjacent stroke.")
        form.update(focus=focus, adjustment="Separate the top strokes.", recheck=recheck, readback=None)
        self.assertNotIn("next_step", REVIEW.difference_report(result, form))
        form["readback"] = result["text"]
        self.assertEqual(REVIEW.difference_report(result, form)["next_step"], {
            "focus": focus, "change": "Separate the top strokes.", "recheck": recheck
        })
        form["recheck"] = "unreviewed"
        with self.assertRaisesRegex(ValueError, "known recheck location"):
            REVIEW.difference_report(result, form)

    def test_comparison_does_not_count_repeats_as_independent_improvements(self):
        result = self.matched_plan()
        form = REVIEW.review_form(result)
        form["readback"] = result["text"]
        paired = REVIEW.comparison_form(result)
        paired["rhythm"].update(change="same", note="Same line spacing and baseline.")
        paired["ink"].update(change="same", note="Same visible ink continuity.")
        paired["ink_tone"].update(change="same", note="Same relative ink density.")
        paired["endings"].update(change="same", note="Same visible pen endings.")
        for group in paired["groups"].values():
            group.update(shape="closer", join="same", note="The same repeated shape improved.")
        report = REVIEW.compare_reviews(result, form, form, paired)
        self.assertEqual(report["decision"], "keep_local_only")
        self.assertEqual(report["improved_habits"], ["h-local-height"])
        self.assertEqual(len(report["improvements"]), 2)

        paired["rhythm"].update(change="farther", note="The line now looks evenly spaced.")
        report = REVIEW.compare_reviews(result, form, form, paired)
        self.assertEqual(report["decision"], "resolve_regression")
        self.assertEqual(report["regressions"][0]["id"], "overall")

        uncertain = {**form, "readback": "𠮷□下，又记下。"}
        report = REVIEW.compare_reviews(result, form, uncertain, paired)
        self.assertEqual(report["decision"], "confirm_text")
        self.assertEqual(report["candidate_text_edits"][0]["at"], 2)
        self.assertEqual(len(report["regressions"]), 1)

    def test_comparison_requires_complete_evidence_before_verifying_new_text(self):
        self.matched_plan()
        self.profile["habits"]["other-group"] = self.profile["habits"]["h-local-height"]
        self.plan["applications"].append({"habit": "other-group", "match": "又记"})
        result = MODULE.assemble(self.profile, self.plan)
        form = REVIEW.review_form(result)
        form["readback"] = result["text"]
        paired = REVIEW.comparison_form(result)
        for group in paired["groups"].values():
            group.update(shape="closer", join="same", note="The target fold is shorter.")
        self.assertEqual(REVIEW.compare_reviews(result, form, form, paired)["decision"], "collect_evidence")
        paired["rhythm"].update(change="same", note="Local differences do not change the line rhythm.")
        paired["ink"].update(change="same", note="Same visible ink continuity.")
        paired["ink_tone"].update(change="same", note="Same relative ink density.")
        paired["endings"].update(change="same", note="Same visible pen endings.")
        self.assertEqual(REVIEW.compare_reviews(result, form, form, paired)["decision"], "verify_new_text")
        paired["endings"].update(change="farther", note="Two short hooks now taper into straight needles.")
        report = REVIEW.compare_reviews(result, form, form, paired)
        self.assertEqual(report["decision"], "resolve_regression")
        self.assertEqual(report["regressions"][0]["aspect"], "endings")
        paired["endings"].update(change="same", note="No change to stroke endings.")
        paired["ink_tone"].update(change="farther", note="The lighter connector now matches the heavy turn.")
        report = REVIEW.compare_reviews(result, form, form, paired)
        self.assertEqual(report["decision"], "resolve_regression")
        self.assertEqual(report["regressions"][0]["aspect"], "ink_tone")
        paired["groups"].pop("other-group@5-6")
        with self.assertRaisesRegex(ValueError, "frozen group locations"):
            REVIEW.compare_reviews(result, form, form, paired)

    def test_distinct_observed_variants_and_unknowns_survive(self):
        result = MODULE.assemble(self.profile, self.plan)
        self.assertEqual("".join(t["char"] for t in result["tokens"]), self.plan["text"])
        self.assertEqual(result["tokens"][0]["glyph"], "ji-body-a")
        self.assertEqual(result["tokens"][5]["glyph"], "ji-body-b")
        self.assertEqual(result["tokens"][1]["status"], "unobserved")
        self.assertNotIn("ji-insert", result["glyphs"])
        self.plan["selections"] = self.plan["selections"][1:]
        self.assertEqual(MODULE.assemble(self.profile, self.plan)["tokens"][0]["status"], "not_selected")

    def test_no_content_change_or_wrong_glyph(self):
        self.plan["lines"][0] = "记下想法！"
        with self.assertRaisesRegex(ValueError, "exact nonempty text"):
            MODULE.assemble(self.profile, self.plan)
        self.plan["lines"][0] = "记下想法。"
        self.plan["selections"][0]["at"] = 2
        with self.assertRaisesRegex(ValueError, "character mismatch"):
            MODULE.assemble(self.profile, self.plan)

    def test_body_cannot_reuse_interlinear_variant(self):
        self.plan["selections"][0]["glyph"] = "ji-insert"
        with self.assertRaisesRegex(ValueError, "context mismatch"):
            MODULE.assemble(self.profile, self.plan)

    def test_wrong_author_or_evidence_rejected(self):
        self.plan["profile_id"] = "other-writer"
        with self.assertRaisesRegex(ValueError, "Profile IDs differ"):
            MODULE.assemble(self.profile, self.plan)
        self.plan["profile_id"] = self.profile["profile_id"]
        self.profile["glyphs"]["ji-body-a"]["evidence"][0]["sample"] = "missing"
        with self.assertRaisesRegex(ValueError, "Unresolved evidence"):
            MODULE.assemble(self.profile, self.plan)

    def test_duplicate_position_and_invalid_scope_rejected(self):
        self.plan["selections"].append(copy.deepcopy(self.plan["selections"][0]))
        with self.assertRaisesRegex(ValueError, "Duplicate selection"):
            MODULE.assemble(self.profile, self.plan)
        self.plan["selections"].pop()
        self.plan["applications"][0]["span"] = [0, 4]
        with self.assertRaisesRegex(ValueError, "span outside text"):
            MODULE.assemble(self.profile, self.plan)

    def test_structure_arity_and_missing_ids_rejected(self):
        self.profile["glyphs"]["ji-body-a"]["structure"] = ["LR", "讠"]
        with self.assertRaisesRegex(ValueError, "number of parts"):
            MODULE.assemble(self.profile, self.plan)
        self.profile["glyphs"]["ji-body-a"]["structure"] = ["LR", "讠", "己"]
        self.plan["selections"][0]["glyph"] = "invented"
        with self.assertRaisesRegex(ValueError, "Unknown glyph"):
            MODULE.assemble(self.profile, self.plan)

    def test_unicode_positions_are_codepoints(self):
        self.plan.update(text="𠮷记。", lines=["𠮷记。"], selections=[{"at": 2, "glyph": "ji-body-a", "context": "body"}], applications=[])
        result = MODULE.assemble(self.profile, self.plan)
        self.assertEqual(len(result["tokens"]), 3)
        self.assertEqual(result["tokens"][1]["char"], "记")

    def test_corrections_preserve_effective_text_and_insert_once(self):
        self.plan["selections"][2] = {"at": 6, "glyph": "ji-insert", "context": "interlinear"}
        self.plan["events"] = [{"kind": "insert", "habit": "h-insert", "span": [6, 6]}]
        result = MODULE.assemble(self.profile, self.plan)
        self.assertEqual(result["text"], self.plan["text"])
        self.assertEqual(len(result["tokens"]), len(self.plan["text"]))
        self.assertEqual(result["events"][0]["content"], "记")
        self.assertIn("h-insert", result["habits"])

    def test_struck_draft_is_not_an_effective_token(self):
        self.plan["events"] = [{"kind": "strike", "habit": "h-strike", "before": 1, "discarded": "记"}]
        result = MODULE.assemble(self.profile, self.plan)
        self.assertEqual("".join(t["char"] for t in result["tokens"]), self.plan["text"])
        self.assertEqual(result["events"][0]["discarded"], "记")

    def test_overlapping_or_body_selected_insertions_rejected(self):
        event = {"kind": "insert", "habit": "h-insert", "span": [6, 6]}
        self.plan["events"] = [event, copy.deepcopy(event)]
        with self.assertRaisesRegex(ValueError, "overlap"):
            MODULE.assemble(self.profile, self.plan)
        self.plan["events"] = [event]
        with self.assertRaisesRegex(ValueError, "Insertion context mismatch"):
            MODULE.assemble(self.profile, self.plan)

    def test_event_anchor_and_habit_scope_rejected(self):
        self.plan["events"] = [{"kind": "strike", "habit": "h-strike", "before": 12, "discarded": "记"}]
        with self.assertRaisesRegex(ValueError, "anchor outside"):
            MODULE.assemble(self.profile, self.plan)
        self.plan["events"][0].update(before=1, habit="h-local-height")
        with self.assertRaisesRegex(ValueError, "mark habit"):
            MODULE.assemble(self.profile, self.plan)

    def test_correction_cannot_use_different_mark_action(self):
        self.plan["events"] = [{"kind": "strike", "habit": "h-insert", "before": 1, "discarded": "记"}]
        with self.assertRaisesRegex(ValueError, "action differ"):
            MODULE.assemble(self.profile, self.plan)


if __name__ == "__main__":
    unittest.main()
