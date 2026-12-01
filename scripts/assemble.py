"""Compile explicit, evidence-linked handwriting choices into drawing guidance.

This does not render glyphs, trace strokes, or choose variants automatically.
"""

import argparse
import json
import math
import os
from pathlib import Path


ARITY = {"LR": 2, "TB": 2, "ENC": 2, "OVERLAY": 2, "WHOLE": 1}
TONES = {"strong": "较浓", "light": "较淡", "unknown": "浓淡待核"}
WIDTHS = {"thick": "相对较宽", "thin": "相对较细", "unknown": "线宽待核"}
RELATIONS = {"cross": "相交", "touch": "相接", "gap": "分离"}


def check_structure(node):
    if isinstance(node, str) and node.strip():
        return
    if not isinstance(node, list) or not node or not isinstance(node[0], str) or node[0] not in ARITY:
        raise ValueError(f"Invalid structure: {node!r}")
    if len(node) != ARITY[node[0]] + 1:
        raise ValueError(f"Wrong number of parts: {node!r}")
    for part in node[1:]:
        check_structure(part)


def check_evidence(evidence, samples):
    if not evidence:
        raise ValueError("Observed symbols require evidence")
    for item in evidence:
        if item["sample"] not in samples or not item["locator"].strip():
            raise ValueError(f"Unresolved evidence: {item!r}")


def valid_point(point):
    return len(point) == 2 and all(type(axis) is int and 0 <= axis <= 100 for axis in point)


def check_segments(glyph):
    segments = glyph.get("segments", [])
    ids = set()
    for segment in segments:
        key, path = segment["id"], segment["path"]
        if (not key.strip() or key in ids or not segment["part"].strip()
                or not segment["shape"].strip() or segment["tone"] not in TONES
                or segment.get("width", "unknown") not in WIDTHS
                or len(path) < 2 or not all(valid_point(point) for point in path)):
            raise ValueError(f"Invalid visible segment: {key!r}")
        ids.add(key)
    for kind, left, right in glyph.get("relations", []):
        if kind not in RELATIONS or left not in ids or right not in ids or left == right:
            raise ValueError(f"Invalid segment relation: {kind} {left} {right}")
    for landmark in glyph.get("landmarks", []):
        key = "@" + landmark["id"]
        if (not landmark["id"].strip() or key in ids or not landmark["part"].strip()
                or not valid_point(landmark["point"]) or not landmark["check"].strip()):
            raise ValueError(f"Invalid glyph landmark: {key!r}")
        ids.add(key)


def describe_segments(glyph):
    segments = glyph.get("segments", [])
    for s in segments:
        points = "→".join(f"({x},{y})" for x, y in s["path"])
        width = f"；{WIDTHS[s['width']]}" if "width" in s else ""
        yield f"  - {s['id']}（{s['part']}）{s['shape']}；{TONES[s['tone']]}{width}；定位 {points}。"
    if glyph.get("relations"):
        yield "  - 可见关系：" + "、".join(
            f"{left}与{right}{RELATIONS[kind]}" for kind, left, right in glyph["relations"]
        ) + "。"
    for landmark in glyph.get("landmarks", []):
        x, y = landmark["point"]
        yield f"  - 核对{landmark['part']} ({x},{y})：{landmark['check']}。"


def select_components(plan, glyphs, selected, inserted):
    components = {}
    for item in plan.get("component_applications", []):
        at, part = item["at"], item["part"]
        if type(at) is not int or not 1 <= at <= len(plan["text"]):
            raise ValueError(f"Component position outside text: {at!r}")
        if at in selected or at in components:
            raise ValueError(f"Conflicting glyph or component at {at}")
        glyph_id = item["glyph"]
        if glyph_id not in glyphs:
            raise ValueError(f"Unknown component source glyph: {glyph_id!r}")
        glyph = glyphs[glyph_id]
        context = item["context"]
        if context not in glyph["contexts"] or (at in inserted) != (context == "interlinear"):
            raise ValueError(f"Component context mismatch at {at}")
        available = {
            mark["id"]: {"id": mark["id"], "part": part, "check": mark["check"]}
            for mark in glyph.get("landmarks", []) if mark["part"] == part
        }
        ids = item["landmarks"]
        if (not isinstance(ids, list) or not ids or len(ids) != len(set(ids))
                or any(key not in available for key in ids)):
            raise ValueError(f"Select distinct landmarks from the named component at {at}")
        components[at] = {
            "part": part, "source_glyph": glyph_id, "context": context,
            "evidence": glyph["evidence"], "landmarks": [available[key] for key in ids],
        }
    return components


def expand_applications(plan, habits):
    text = plan["text"]
    applications = []
    for item in plan["applications"]:
        habit = item["habit"]
        if habit not in habits:
            raise ValueError(f"Unknown habit: {habit!r}")
        if "match" not in item:
            start, end = item["span"]
            if type(start) is not int or type(end) is not int or not 1 <= start <= end <= len(text):
                raise ValueError(f"Habit span outside text: {item['span']!r}")
            applications.append(item)
            continue

        phrase = item["match"]
        if ("span" in item or habits[habit]["scope"] != "group" or not isinstance(phrase, str)
                or len(phrase.strip()) < 2 or "\n" in phrase or "\r" in phrase):
            raise ValueError("Group match requires a phrase on one line and no explicit span")
        matches = []
        offset = 0
        for line in plan["lines"] or [text]:
            index = line.find(phrase)
            while index != -1:
                start = offset + index + 1
                matches.append({**item, "span": [start, start + len(phrase) - 1]})
                index = line.find(phrase, index + 1)
            offset += len(line)
        if not matches:
            raise ValueError(f"No within-line match for {phrase!r}")
        applications.extend(matches)
    return applications


def check_placements(applications, habits, text, visual_lines):
    line_ends = set()
    offset = 0
    for line in (visual_lines or [])[:-1]:
        offset += len(line)
        line_ends.add(offset)
    for item in applications:
        habit = habits[item["habit"]]
        if habit.get("role") != "placement":
            continue
        start, end = item["span"]
        if start == end:
            raise ValueError(f"Group placement needs adjacent characters at {start}-{end}")
        if any(start <= cut < end for cut in line_ends) or "\n" in text[start - 1:end] or "\r" in text[start - 1:end]:
            raise ValueError(f"Group placement crosses a hard line break at {start}-{end}")


def describe_application(result, item, blind):
    habit = result["habits"][item["habit"]]
    start, end = item["span"]
    span = f"第 {start}–{end} 字"
    if "match" in item or habit.get("role") == "placement" or habit.get("checks"):
        text = result["text"]
        left = text[start - 2:start - 1] if start > 1 else ""
        span += f"（{left}【{text[start - 1:end]}】{text[end:end + 1]}）"
    instruction = habit["instruction"]
    if not blind:
        span += f" / {habit['scope']} / {item['habit']}"
        evidence = "；".join(f"{entry['sample']} / {entry['locator']}" for entry in habit["evidence"])
        instruction += f" 依据：{evidence}。"
    return "\n".join([
        f"- {span}：{instruction}",
        *(f"  - {check['instruction']}" for check in habit.get("checks", [])),
    ])


def assemble(profile, plan):
    if profile["format"] != "handwriting-symbols-v1":
        raise ValueError("Unsupported symbols format")
    if profile["profile_id"] != plan["profile_id"]:
        raise ValueError("Profile IDs differ")
    text = plan["text"]
    visual_lines = plan["lines"]
    if not text or (visual_lines is not None and "".join(visual_lines) != text):
        raise ValueError("Visual lines must preserve the exact nonempty text")

    glyphs = profile["glyphs"]
    habits = profile["habits"]
    samples = profile["samples"]
    for glyph in glyphs.values():
        if len(glyph["char"]) != 1:
            raise ValueError("Each glyph must represent one Unicode character")
        check_structure(glyph["structure"])
        if not glyph["features"] or not glyph["contexts"]:
            raise ValueError("Glyph features and contexts must be explicit")
        if "aspect_ratio" in glyph:
            ratio = glyph["aspect_ratio"]
            if type(ratio) not in (int, float) or not math.isfinite(ratio) or ratio <= 0:
                raise ValueError("Glyph aspect_ratio must be a positive finite width-to-height ratio")
        check_evidence(glyph["evidence"], samples)
        check_segments(glyph)
    for habit in habits.values():
        if habit["scope"] not in {"group", "line", "page", "mark"}:
            raise ValueError(f"Unknown habit scope: {habit['scope']!r}")
        if "role" in habit and (habit["role"] != "placement" or habit["scope"] not in {"group", "line"}):
            raise ValueError("Placement role applies to group or line habits")
        if not habit["instruction"].strip():
            raise ValueError("Habit instruction is empty")
        if habit["scope"] == "mark" and habit["action"] not in {"strike", "insert"}:
            raise ValueError("Unknown mark action")
        if "checks" in habit:
            checks = habit["checks"]
            if habit["scope"] != "group" or not isinstance(checks, list) or not checks:
                raise ValueError("Visual checks require a nonempty list on a group habit")
            ids = set()
            for check in checks:
                key, instruction = check["id"], check["instruction"]
                if (not isinstance(key, str) or not key.strip() or key in ids
                        or not isinstance(instruction, str) or not instruction.strip()):
                    raise ValueError("Group checks require unique IDs and nonempty instructions")
                ids.add(key)
        check_evidence(habit["evidence"], samples)

    selected = {}
    for item in plan["selections"]:
        at = item["at"]
        if type(at) is not int or not 1 <= at <= len(text):
            raise ValueError(f"Selection position outside text: {at!r}")
        if at in selected:
            raise ValueError(f"Duplicate selection at {at}")
        if item["glyph"] not in glyphs:
            raise ValueError(f"Unknown glyph: {item['glyph']!r}")
        glyph = glyphs[item["glyph"]]
        if glyph["char"] != text[at - 1]:
            raise ValueError(f"Glyph character mismatch at {at}")
        if item["context"] not in glyph["contexts"]:
            raise ValueError(f"Glyph context mismatch at {at}")
        selected[at] = item

    applications = expand_applications(plan, habits)
    check_placements(applications, habits, text, visual_lines)

    events = []
    inserted = set()
    for event in plan.get("events", []):
        if event["habit"] not in habits or habits[event["habit"]]["scope"] != "mark":
            raise ValueError("Correction events require an observed mark habit")
        if event["kind"] != habits[event["habit"]]["action"]:
            raise ValueError("Correction event and mark action differ")
        if event["kind"] == "strike":
            before = event["before"]
            if type(before) is not int or not 1 <= before <= len(text) + 1:
                raise ValueError("Strike anchor outside text")
            if not event["discarded"].strip():
                raise ValueError("Discarded draft text is empty")
            events.append({"kind": "strike", "habit": event["habit"], "before": before, "discarded": event["discarded"]})
        elif event["kind"] == "insert":
            start, end = event["span"]
            if type(start) is not int or type(end) is not int or not 1 <= start <= end <= len(text):
                raise ValueError("Insertion span outside text")
            positions = set(range(start, end + 1))
            if inserted & positions:
                raise ValueError("Insertion events overlap")
            inserted.update(positions)
            events.append({"kind": "insert", "habit": event["habit"], "span": [start, end], "content": text[start - 1:end]})
        else:
            raise ValueError(f"Unknown correction event: {event['kind']!r}")
    for at, item in selected.items():
        if (at in inserted) != (item["context"] == "interlinear"):
            raise ValueError(f"Insertion context mismatch at {at}")
    components = select_components(plan, glyphs, selected, inserted)

    observed_chars = {glyph["char"] for glyph in glyphs.values()}
    tokens = []
    for at, char in enumerate(text, 1):
        if at in selected:
            item = selected[at]
            tokens.append({"at": at, "char": char, "status": "selected", "glyph": item["glyph"], "context": item["context"]})
        else:
            status = "not_selected" if char in observed_chars else "unobserved"
            token = {"at": at, "char": char, "status": status}
            if at in components:
                token["component"] = components[at]
            tokens.append(token)

    used_glyphs = {item["glyph"] for item in selected.values()}
    used_habits = {item["habit"] for item in plan["applications"]} | {event["habit"] for event in events}
    return {
        "format": "handwriting-assembly-v1",
        "profile_id": profile["profile_id"],
        "source_type": profile["source_type"],
        "text": text,
        "lines": plan["lines"],
        "tokens": tokens,
        "glyphs": {key: glyphs[key] for key in sorted(used_glyphs)},
        "applications": applications,
        "events": events,
        "habits": {key: habits[key] for key in sorted(used_habits)},
        "samples": samples,
    }


def drawing_prompt(result, *, blind=False):
    lines = ["# 符号组装后的绘制说明", ""]
    if not blind:
        lines.extend([
            "这些选择来自静态样本观察，不是可执行的笔画路径。结合相应原图绘制，保留实例差异。",
            "", "## 参考样本（路径相对本输出目录）", "",
        ])
        lines.extend(f"- {sample}: {path}" for sample, path in result["samples"].items())
    lines.extend(["", "## 有效正文（逐字保持）", "", result["text"]])
    if result["lines"] is None:
        lines.extend(["", "按可写行宽自然续行，保留正文已有的段落。"])
    else:
        lines.extend(["", "## 视觉分行（不是新增正文字符）", ""])
        lines.extend(f"{index}. {line}" for index, line in enumerate(result["lines"], 1))
    placement, other = [], []
    for item in result["applications"]:
        target = placement if result["habits"][item["habit"]].get("role") == "placement" else other
        target.append(item)
    if placement:
        lines.extend(["", "## 先安排连续字群的疏密和起落", "",
                      "下列位置只用于安排间隙和字脚。保留每组内部的紧处及与邻组之间的留白。"
                      "若自然换行将字组拆开，仅用同行的部分。定位符不写在纸上。"])
        lines.extend(describe_application(result, item, blind) for item in placement)
    lines.extend(["", "## 逐字选定的变体", ""])
    if any(glyph.get("segments") or glyph.get("landmarks") for glyph in result["glyphs"].values()):
        lines.append("笔段定位采用各字自己的 0–100 方框，左上为 (0,0)。"
                     "记号与定位只用来读形，顺序不代表笔顺；不写在纸上。")
    for token in result["tokens"]:
        if token["status"] == "selected":
            glyph = result["glyphs"][token["glyph"]]
            structure = json.dumps(glyph["structure"], ensure_ascii=False)
            features = "；".join(glyph["features"])
            if "aspect_ratio" in glyph:
                features += f"；这处整字宽约为高的 {glyph['aspect_ratio']:.2g} 倍"
            if blind:
                detail = f"- 第 {token['at']} 字“{token['char']}”：{structure}。{features.rstrip('。')}。"
            else:
                detail = f"- 第 {token['at']} 字 {token['char']} → {token['glyph']} ({token['context']})：{structure}；{features}。"
                evidence = "；".join(f"{e['sample']} / {e['locator']}" for e in glyph["evidence"])
                detail += f"依据：{evidence}。"
            lines.append(detail)
            lines.extend(describe_segments(glyph))
    components = [token for token in result["tokens"] if "component" in token]
    if components:
        lines.extend(["", "## 借用部件的写法", ""])
        for token in components:
            part = token["component"]
            detail = f"- 第 {token['at']} 字「{token['char']}」内的{part['part']}，只在该字内部画出下列关系。"
            if not blind:
                evidence = "；".join(f"{e['sample']} / {e['locator']}" for e in part["evidence"])
                detail += f" 来源 {part['source_glyph']}，依据 {evidence}。"
            lines.append(detail)
            lines.extend(f"  - {mark['check']}" for mark in part["landmarks"])
    lines.extend(["", "## 习惯的作用范围", ""])
    if any("match" in item for item in other):
        lines.append("【】及左右邻字用于定位。按各处实际空隙收接；若遇换行或划改，断开处各自起收笔。")
    lines.extend(describe_application(result, item, blind) for item in other)
    lines.extend(["", "## 修改事件（最终有效正文不变）", ""])
    if not result["events"]:
        lines.append("无。本次不主动添加修改痕迹。")
    for event in result["events"]:
        habit = result["habits"][event["habit"]]
        if event["kind"] == "strike":
            draft = json.dumps(event["discarded"], ensure_ascii=False)
            lines.append(f"- 在正文位置 {event['before']} 之前写草稿文字 {draft} 并明确划除，再继续有效正文；划除部分不计入正文，不删除或遮掉原正文。")
        else:
            start, end = event["span"]
            lines.append(f"- 第 {start}–{end} 字“{event['content']}”仅写在行间补写位置，基线不再写一份；用插入符明确原位置，最终只读取一次。")
        lines.append(f"  动作依据 {event['habit']}：{habit['instruction']}")
    if blind:
        lines.extend(["", "其他字按上述书写习惯自然写出。"])
        return "\n".join(lines) + "\n"
    for status, label in (("not_selected", "库中有实例但本次未选定"), ("unobserved", "库中未观测，本次只能结合原图外推")):
        items = [f"{t['at']}:{t['char']}" for t in result["tokens"] if t["status"] == status]
        lines.extend(["", f"## {label}", "", "、".join(items) if items else "无。"])
    lines.extend(["", "正文准确与风格分别验收。逐项核对选定的结构、变体和关系是否落实，不把省连全部规范化；未落实项如实记录。", ""])
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", type=Path, required=True)
    parser.add_argument("--plan", type=Path, required=True)
    parser.add_argument("--out-dir", type=Path, required=True)
    parser.add_argument("--blind", action="store_true", help="Omit reference paths and source locators from the drawing prompt")
    args = parser.parse_args()
    profile = json.loads(args.profile.read_text(encoding="utf-8"))
    plan = json.loads(args.plan.read_text(encoding="utf-8"))
    result = assemble(profile, plan)
    result["samples"] = {key: os.path.relpath((args.profile.parent / path).resolve(), args.out_dir.resolve()).replace("\\", "/") for key, path in result["samples"].items()}
    args.out_dir.mkdir(parents=True, exist_ok=False)
    (args.out_dir / "assembly.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (args.out_dir / "assembly-prompt.md").write_text(drawing_prompt(result, blind=args.blind), encoding="utf-8")
    print(f"Assembled {len(result['tokens'])} characters; output: {args.out_dir}")


if __name__ == "__main__":
    main()
