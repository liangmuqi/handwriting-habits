"""Record a blind handwriting review against the group locations frozen at assembly."""

import argparse
import difflib
import json
from pathlib import Path


def segment_aspects(entry):
    return ["shape"] + [
        key for key in ("tone", "width") if entry.get(f"expected_{key}", "unknown") != "unknown"
    ]


def review_form(assembly):
    groups = {}
    for application in assembly["applications"]:
        habit = assembly["habits"][application["habit"]]
        if habit["scope"] == "group":
            start, end = application["span"]
            key = f"{application['habit']}@{start}-{end}"
            groups[key] = {
                "phrase": assembly["text"][start - 1:end],
                "shape": "unknown", "join": "unknown", "note": "",
            }
            if "checks" in habit:
                groups[key]["checks"] = {
                    check["id"]: {"instruction": check["instruction"], "grade": "unknown", "note": ""}
                    for check in habit["checks"]
                }
    form = {"content": "unknown", "overall": "unknown", "groups": groups}
    segments = {}
    for token in assembly.get("tokens", []):
        glyph = assembly["glyphs"][token["glyph"]] if token["status"] == "selected" else token.get("component", {})
        for segment in glyph.get("segments", []):
            xs, ys = zip(*segment["path"])
            entry = {
                "char": token["char"], "part": segment["part"], "expected_tone": segment["tone"],
                "expected_shape": segment["shape"],
                "expected_bounds": [min(xs), min(ys), max(xs), max(ys)],
                "shape": "unknown", "tone": "unknown", "note": "",
            }
            if "width" in segment:
                entry.update(expected_width=segment["width"], width="unknown")
            segments[f"{token['at']}:{segment['id']}"] = entry
        for landmark in glyph.get("landmarks", []):
            point = landmark.get("point")
            segments[f"{token['at']}:@{landmark['id']}"] = {
                "char": token["char"], "part": landmark["part"], "expected_tone": "unknown",
                "expected_shape": landmark["check"], "expected_bounds": point * 2 if point else None,
                "shape": "unknown", "note": "",
            }
    if segments:
        form["segments"] = segments
    return form


def assess(assembly, observations):
    expected_form = review_form(assembly)
    expected = expected_form["groups"]
    groups = observations["groups"]
    if expected.keys() != groups.keys():
        raise ValueError("Review must cover the frozen group locations")
    content = observations["content"]
    style_checks = [observations["overall"]]
    for key, group in groups.items():
        if group["phrase"] != expected[key]["phrase"]:
            raise ValueError(f"Group text changed at {key}")
        checks = [group["shape"], group["join"]]
        if any(value != "unknown" for value in checks) and not group["note"].strip():
            raise ValueError(f"Record the visible difference or agreement at {key}")
        style_checks.extend(checks)
        frozen_checks = expected[key].get("checks", {})
        observed_checks = group.get("checks", {})
        if observed_checks.keys() != frozen_checks.keys():
            raise ValueError(f"Review must cover the frozen visual checks at {key}")
        for check_id, check in observed_checks.items():
            if check["instruction"] != frozen_checks[check_id]["instruction"]:
                raise ValueError(f"Group check instruction changed at {key}/{check_id}")
            if check["grade"] != "unknown" and not check["note"].strip():
                raise ValueError(f"Record the visible evidence for {key}/{check_id}")
            style_checks.append(check["grade"])
    segments = observations.get("segments", {})
    expected_segments = expected_form.get("segments", {})
    if segments.keys() != expected_segments.keys():
        raise ValueError("Review must cover every selected segment")
    for key, entry in segments.items():
        source = expected_segments[key]
        fixed = ("char", "part", "expected_tone", "expected_shape", "expected_width", "expected_bounds")
        if any(entry.get(field) != source.get(field) for field in fixed):
            raise ValueError(f"Segment identity changed at {key}")
        checks = [entry[aspect] for aspect in segment_aspects(source)]
        if any(value != "unknown" for value in checks) and not entry["note"].strip():
            raise ValueError(f"Record the visible evidence for segment {key}")
        style_checks.extend(checks)
    if any(value not in ("pass", "fail", "unknown") for value in [content, *style_checks]):
        raise ValueError("Use pass, fail, or unknown for each check")

    if "fail" in style_checks:
        style = "fail"
    elif (not groups and not segments) or "unknown" in style_checks:
        style = "unknown"
    else:
        style = "pass"
    return {"content": content, "style": style, "eligible": content == style == "pass"}


def readback_verdict(text, observed):
    # A visual reader supplies a literal transcription, including any uncertain
    # slots as □. Confirmed visual line breaks are the only formatting removed.
    expected = text.replace("\r", "").replace("\n", "")
    content = "unknown"
    edits = []
    if observed is not None:
        observed = observed.replace("\r", "").replace("\n", "")
        for kind, start, end, left, right in difflib.SequenceMatcher(
            None, expected, observed, autojunk=False
        ).get_opcodes():
            if kind != "equal":
                edits.append({
                    "kind": kind, "at": start + 1, "expected": expected[start:end],
                    "read": observed[left:right],
                })
        if not edits:
            content = "pass"
        else:
            content = "unknown" if any("□" in edit["read"] for edit in edits) else "fail"

    return content, edits


def difference_report(assembly, observations):
    content, edits = readback_verdict(assembly["text"], observations["readback"])
    verdict = assess(assembly, {**observations, "content": content})
    groups = observations["groups"]
    differences = []
    failed = set()
    for key, group in groups.items():
        checks = {name: check for name, check in group.get("checks", {}).items() if check["grade"] != "pass"}
        shape, join = group["shape"], group["join"]
        if checks or (shape, join) != ("pass", "pass"):
            item = {"id": key, "shape": shape, "join": join, "note": group["note"]}
            if checks:
                item["checks"] = checks
            differences.append(item)
        if "fail" in (shape, join) or any(check["grade"] == "fail" for check in checks.values()):
            failed.add(key)
    segments = observations.get("segments", {})
    failed.update(key for key, entry in segments.items()
                  if any(entry[aspect] == "fail" for aspect in segment_aspects(entry)))
    focus = observations.get("focus")
    if focus is not None and focus not in failed:
        raise ValueError("Focus must identify a group or segment with a visible failure")
    next_action = "confirm_text" if content == "unknown" else "fix_text" if content == "fail" else None
    if next_action is None and focus:
        next_action = focus
    report = {
        **verdict, "text_edits": edits, "overall_note": observations.get("overall_note", ""),
        "differences": differences, "next": next_action,
    }
    if "segments" in observations:
        report["segment_differences"] = [
            {"id": key, **entry}
            for key, entry in segments.items()
            if any(entry[aspect] != "pass" for aspect in segment_aspects(entry))
        ]
    adjustment = observations.get("adjustment")
    recheck = observations.get("recheck")
    if adjustment is not None or recheck is not None:
        if (not focus or not isinstance(adjustment, str) or not adjustment.strip()
                or recheck not in groups.keys() | segments.keys()):
            raise ValueError("An adjustment needs a focus, a concrete change and a known recheck location")
        if next_action == focus:
            report["next_step"] = {"focus": focus, "change": adjustment.strip(), "recheck": recheck}
    return report


def comparison_form(assembly):
    groups = review_form(assembly)["groups"]
    return {
        "rhythm": {"change": "unknown", "note": ""},
        "ink": {"change": "unknown", "note": ""},
        "ink_tone": {"change": "unknown", "note": ""},
        "endings": {"change": "unknown", "note": ""},
        "groups": {key: {"shape": "unknown", "join": "unknown", "note": ""} for key in groups},
    }


def compare_reviews(assembly, baseline, candidate, comparison):
    baseline_report = difference_report(assembly, baseline)
    candidate_report = difference_report(assembly, candidate)
    groups = review_form(assembly)["groups"]
    if comparison["groups"].keys() != groups.keys():
        raise ValueError("Comparison must cover the frozen group locations")

    changes = {"closer": [], "same": [], "farther": [], "unknown": []}

    def record(location, aspect, change, note):
        if change not in changes or (change != "unknown" and not note.strip()):
            raise ValueError(f"Record visual evidence and a valid comparison at {location}/{aspect}")
        if change != "same":
            changes[change].append({"id": location, "aspect": aspect, "note": note})

    def record_grade(location, aspect, before, after, note):
        change = ("unknown" if "unknown" in (before, after) else "same" if before == after
                  else "closer" if after == "pass" else "farther")
        record(location, aspect, change, note)

    for aspect in ("rhythm", "ink", "ink_tone", "endings"):
        if aspect != "rhythm" and aspect not in comparison:
            continue  # Older paired records only reviewed rhythm and the groups.
        entry = comparison[aspect]
        record("overall", aspect, entry["change"], entry["note"])
    improved_habits = set()
    for key, pair in comparison["groups"].items():
        for aspect in ("shape", "join"):
            change = pair[aspect]
            old = baseline["groups"][key][aspect]
            new = candidate["groups"][key][aspect]
            if (new == "pass" and old == "fail" and change not in ("closer", "unknown")
                    or new == "fail" and old == "pass" and change not in ("farther", "unknown")):
                raise ValueError(f"Comparison contradicts absolute reviews at {key}/{aspect}")
            record(key, aspect, change, pair["note"])
            if change == "closer":
                improved_habits.add(key.rsplit("@", 1)[0])

        for check_id, check in candidate["groups"][key].get("checks", {}).items():
            before = baseline["groups"][key]["checks"][check_id]["grade"]
            record_grade(key, f"group_check:{check_id}", before, check["grade"], check["note"])

    for key, new in candidate.get("segments", {}).items():
        old = baseline["segments"][key]
        for aspect in segment_aspects(new):
            record_grade(key, f"segment_{aspect}", old[aspect], new[aspect], new["note"])

    content = candidate_report["content"]
    if content != "pass":
        decision = candidate_report["next"]
    elif changes["farther"]:
        decision = "resolve_regression"
    elif changes["unknown"] or baseline_report["content"] != "pass":
        decision = "collect_evidence"
    elif (len(improved_habits) >= 2 and not candidate_report.get("segment_differences")
          and not any("checks" in group for group in candidate_report["differences"])):
        decision = "verify_new_text"
    elif changes["closer"]:
        decision = "keep_local_only"
    else:
        decision = "retain_baseline"

    return {
        "decision": decision,
        "baseline_content": baseline_report["content"],
        "candidate_content": content,
        "candidate_text_edits": candidate_report["text_edits"],
        "candidate_style": candidate_report["style"],
        "improved_habits": sorted(improved_habits),
        "improvements": changes["closer"],
        "regressions": changes["farther"],
        "unverified": changes["unknown"],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("assembly", type=Path)
    parser.add_argument("observations", type=Path, nargs="?")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--report", action="store_true", help="Use visual readback and report concrete differences")
    mode.add_argument("--compare-form", action="store_true", help="List the frozen checkpoints for a paired review")
    mode.add_argument("--compare", nargs=2, metavar=("BASELINE", "PAIRED_REVIEW"),
                      type=Path, help="Compare the candidate observations with a baseline")
    args = parser.parse_args()
    assembly = json.loads(args.assembly.read_text(encoding="utf-8-sig"))
    if args.compare:
        if not args.observations:
            parser.error("--compare requires candidate observations")
        baseline, comparison = (json.loads(path.read_text(encoding="utf-8-sig")) for path in args.compare)
        candidate = json.loads(args.observations.read_text(encoding="utf-8-sig"))
        result = compare_reviews(assembly, baseline, candidate, comparison)
    elif args.compare_form:
        result = comparison_form(assembly)
    elif args.observations:
        observations = json.loads(args.observations.read_text(encoding="utf-8-sig"))
        result = difference_report(assembly, observations) if args.report else assess(assembly, observations)
    else:
        result = review_form(assembly)
        if args.report:
            result.pop("content")
            result.update(readback=None, overall_note="", focus=None, adjustment=None, recheck=None)
    print(json.dumps(result, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
