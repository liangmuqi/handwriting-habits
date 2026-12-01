"""Freeze a same-text trial, seal first drafts and compare registered visual checks."""

import argparse
import hashlib
import json
from pathlib import Path

from review import readback_verdict

GRADES = {"fail": 0, "partial": 1, "pass": 2}
SLOTS = ("A", "B")


def load(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def fingerprint(paths):
    return {name: digest(path) for name, path in paths.items()}


def save_new(path, value):
    with path.open("x", encoding="utf-8") as out:
        json.dump(value, out, ensure_ascii=False, indent=2)
        out.write("\n")


def evaluate(trial, observations):
    checks = {item["id"]: item for item in trial["criteria"]}
    if observations.keys() != set(SLOTS):
        raise ValueError("Assess both frozen candidates")
    results = {}
    for slot in SLOTS:
        obs = observations[slot]
        if obs["checks"].keys() != checks.keys():
            raise ValueError(f"{slot}: evaluate every registered criterion")
        for key, entry in obs["checks"].items():
            if entry["grade"] not in (*GRADES, "unknown") or not entry["note"].strip():
                raise ValueError(f"{slot}/{key}: record a valid grade and visible evidence or why it is unknown")
        content, edits = readback_verdict(trial["text"], obs["readback"])
        results[slot] = {
            "content": content,
            "text_edits": edits,
            "all_checks_pass": all(entry["grade"] == "pass" for entry in obs["checks"].values()),
        }

    effects = {"improved": [], "regressed": [], "unresolved": []}
    for key, item in checks.items():
        old, new = (observations[slot]["checks"][key] for slot in SLOTS)
        if "unknown" in (old["grade"], new["grade"]):
            kind = "unresolved"
        elif GRADES[new["grade"]] > GRADES[old["grade"]]:
            kind = "improved"
        elif GRADES[new["grade"]] < GRADES[old["grade"]]:
            kind = "regressed"
        else:
            continue
        effects[kind].append({**item, "A": old, "B": new})

    rhythm_blockers = [
        {**item, **observations["B"]["checks"][key]}
        for key, item in checks.items()
        if item["aspect"] == "rhythm" and observations["B"]["checks"][key]["grade"] in ("fail", "partial")
    ]
    if results["B"]["content"] != "pass":
        decision = "fix_or_confirm_text"
    elif rhythm_blockers:
        decision = "fix_rhythm_first"
    elif effects["regressed"]:
        decision = "resolve_regression"
    elif effects["unresolved"] or results["A"]["content"] != "pass":
        decision = "collect_evidence"
    elif results["B"]["all_checks_pass"]:
        decision = "repeat_on_new_text" if trial["sample_status"] == "seen" else "passed_this_unseen_sample"
    elif effects["improved"]:
        decision = "keep_local_and_revise"
    else:
        decision = "retain_baseline"

    # Same grades can conceal different errors; keep every verdict and its evidence.
    remaining = [
        {**item, **observations["B"]["checks"][key]}
        for key, item in checks.items() if observations["B"]["checks"][key]["grade"] != "pass"
    ]
    return {"sample_status": trial["sample_status"], "results": results,
            "decision": decision, "rhythm_blockers": rhythm_blockers,
            **effects, "remaining": remaining}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("freeze", "seal", "review"))
    parser.add_argument("trial", type=Path)
    parser.add_argument("observations", type=Path, nargs="?")
    args = parser.parse_args()
    trial_path = args.trial.resolve()
    folder = trial_path.parent
    trial = load(trial_path)
    record_id = folder / "frozen-trial.json"
    drafts_id = folder / "sealed-drafts.json"
    inputs = {"trial": trial_path, **{slot: folder / f"{slot}.txt" for slot in SLOTS}}

    if args.phase == "freeze":
        ids = [item["id"] for item in trial["criteria"]]
        if (not trial["text"].strip() or trial["sample_status"] not in ("seen", "unseen")
                or not ids or len(ids) != len(set(ids))):
            raise ValueError("Freeze the exact text, sample status and unique criteria")
        save_new(record_id, fingerprint(inputs))
        return

    frozen = load(record_id)
    if frozen != fingerprint(inputs):
        raise ValueError("Trial or prompts changed after freeze")
    drafts = fingerprint({slot: folder / f"{slot}.png" for slot in SLOTS})
    if args.phase == "seal":
        if drafts["A"] == drafts["B"]:
            raise ValueError("A and B must be different first drafts")
        save_new(drafts_id, drafts)
        return

    if args.observations is None:
        parser.error("review requires an observations file")
    if load(drafts_id) != drafts:
        raise ValueError("First drafts changed after seal")
    print(json.dumps(evaluate(trial, load(args.observations)), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
