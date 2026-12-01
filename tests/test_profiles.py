import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
from profiles import checkout, list_profiles, open_profile, save_profile


def glyph(feature, context="body", sample="S01"):
    return {
        "char": "记", "structure": ["LR", "讠", "己"], "features": [feature],
        "contexts": [context], "evidence": [{"sample": sample, "locator": "第一行的记"}],
    }


def write_json(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def read_symbols(directory):
    return json.loads((directory / "symbols.json").read_text(encoding="utf-8"))


class ProfileArchiveTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.workspace = Path(temporary.name)
        self.archive = self.workspace / "archive"
        self.archive.mkdir()

    def make_source(self, writer_id, feature):
        directory = self.workspace / writer_id
        (directory / "samples").mkdir(parents=True)
        (directory / "profile.md").write_text(f"# {writer_id}\n\n{feature}\n", encoding="utf-8")
        (directory / "samples" / "page-01.png").write_bytes(writer_id.encode("utf-8"))
        write_json(directory / "symbols.json", {
            "format": "handwriting-symbols-v1", "profile_id": writer_id, "source_type": "synthetic",
            "samples": {"S01": "samples/page-01.png"}, "habits": {},
            "glyphs": {"ji-body": glyph(feature)},
        })
        return directory

    def test_list_and_open_keep_authors_and_samples_isolated(self):
        for writer_id, name, feature in (("writer-a", "甲", "左部收紧"), ("writer-b", "乙", "左部展开")):
            source = self.make_source(writer_id, feature)
            save_profile(source, self.archive, writer_id, name=name)
        self.assertEqual({entry["writer_id"] for entry in list_profiles(self.archive)}, {"writer-a", "writer-b"})

        for writer_id, name, feature in (("writer-a", "甲", "左部收紧"), ("writer-b", "乙", "左部展开")):
            record = open_profile(self.archive, writer_id)
            with self.subTest(writer_id=writer_id):
                self.assertEqual(record["writer_id"], writer_id)
                self.assertEqual(record["name"], name)
                self.assertEqual(record["revision"], "0001")
                directory = Path(record["directory"])
                self.assertTrue(directory.is_absolute())
                self.assertEqual(Path(record["profile"]), directory / "profile.md")
                self.assertEqual(Path(record["symbols"]), directory / "symbols.json")
                profile = read_symbols(directory)
                self.assertEqual(profile["profile_id"], writer_id)
                self.assertEqual(profile["glyphs"]["ji-body"]["features"], [feature])
                self.assertEqual((directory / profile["samples"]["S01"]).read_bytes(), writer_id.encode("utf-8"))

    def test_checkout_update_creates_new_revision_with_old_evidence_preserved(self):
        writer_id = "writer-a"
        source = self.make_source(writer_id, "正文左部收紧")
        comparison = source / "comparisons" / "notes.md"
        comparison.parent.mkdir()
        comparison.write_text("Trial comparison only", encoding="utf-8")
        save_profile(source, self.archive, writer_id, name="甲", note="初始档案")
        old_symbols = Path(open_profile(self.archive, writer_id, "0001")["symbols"])
        old_digest = hashlib.sha256(old_symbols.read_bytes()).hexdigest()

        working = self.workspace / "update"
        checkout(self.archive, writer_id, working, revision="0001")
        self.assertFalse((working / "archive.json").exists())
        self.assertTrue((working / "comparisons" / comparison.name).is_file())
        updated = read_symbols(working)
        updated["samples"]["S02"] = "samples/page-02.png"
        (working / "samples" / "page-02.png").write_bytes(b"page two")
        updated["glyphs"]["ji-title"] = glyph("标题右部展开", context="title", sample="S02")
        write_json(working / "symbols.json", updated)
        save_profile(working, self.archive, writer_id, name="甲", note="补充标题样本")

        latest = open_profile(self.archive, writer_id)
        self.assertEqual(latest["revision"], "0002")
        self.assertEqual(read_symbols(Path(latest["directory"])), updated)
        same_old_symbols = Path(open_profile(self.archive, writer_id, "0001")["symbols"])
        self.assertEqual(hashlib.sha256(same_old_symbols.read_bytes()).hexdigest(), old_digest)
        old_profile = read_symbols(same_old_symbols.parent)
        self.assertEqual(set(old_profile["samples"]), {"S01"})
        self.assertEqual(set(old_profile["glyphs"]), {"ji-body"})
        self.assertEqual(updated["glyphs"]["ji-body"], old_profile["glyphs"]["ji-body"])

    def test_checkout_cannot_write_into_any_saved_revision_tree(self):
        source = self.make_source("writer-a", "正文左部收紧")
        save_profile(source, self.archive, "writer-a")
        destinations = (
            self.archive / "writer-a/revisions/0001/working",
            self.archive / "writer-a/revisions/0002",
            self.archive / "writer-b/revisions/0001",
        )
        for destination in destinations:
            with self.subTest(destination=destination):
                with self.assertRaisesRegex(ValueError, "outside saved revision"):
                    checkout(self.archive, "writer-a", destination)
                self.assertFalse(destination.exists())
        self.assertEqual(open_profile(self.archive, "writer-a")["revision"], "0001")

    def test_invalid_writers_and_sample_paths_leave_no_visible_revision(self):
        writer_id = "writer-a"
        source = self.make_source(writer_id, "左部收紧")
        with self.assertRaises(ValueError):
            save_profile(source, self.archive, "writer-b")
        self.assertEqual(list_profiles(self.archive), [])

        (self.workspace / "outside.png").write_bytes(b"other writer's sample")
        profile = read_symbols(source)
        for path in ("../outside.png", "samples/missing.png"):
            with self.subTest(path=path):
                profile["samples"]["S01"] = path
                write_json(source / "symbols.json", profile)
                with self.assertRaises(ValueError):
                    save_profile(source, self.archive, writer_id)
                self.assertEqual(list_profiles(self.archive), [])

    def test_retrieved_symbols_use_contextual_variants_through_the_assembler(self):
        writer_id = "writer-a"
        source = self.make_source(writer_id, "正文左部收紧")
        profile = read_symbols(source)
        profile["glyphs"]["ji-title"] = glyph("标题右部展开", context="title")
        write_json(source / "symbols.json", profile)
        save_profile(source, self.archive, writer_id)
        record = open_profile(self.archive, writer_id, "0001")

        plan = self.workspace / "plan.json"
        write_json(plan, {
            "profile_id": writer_id, "text": "记记", "lines": None, "applications": [],
            "selections": [
                {"at": 1, "glyph": "ji-title", "context": "title"},
                {"at": 2, "glyph": "ji-body", "context": "body"},
            ],
        })
        output = self.workspace / "assembled"
        run = subprocess.run([
            sys.executable, "-B", str(SCRIPTS / "assemble.py"), "--profile", str(record["symbols"]),
            "--plan", str(plan), "--out-dir", str(output),
        ], capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(run.returncode, 0, run.stderr)

        result = json.loads((output / "assembly.json").read_text(encoding="utf-8"))
        self.assertEqual([(t["glyph"], t["context"]) for t in result["tokens"]], [
            ("ji-title", "title"), ("ji-body", "body"),
        ])
        self.assertEqual(
            (output / result["samples"]["S01"]).resolve(),
            Path(record["directory"]) / "samples" / "page-01.png",
        )
        prompt = (output / "assembly-prompt.md").read_text(encoding="utf-8")
        self.assertIn("正文左部收紧", prompt)
        self.assertIn("标题右部展开", prompt)


if __name__ == "__main__":
    unittest.main()
