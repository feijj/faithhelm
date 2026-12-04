"""Drive the installed portable commands in disposable projects."""

from hashlib import sha256
import json
from pathlib import Path
from shutil import copy2, copytree
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest


RELEASE = Path(__file__).resolve().parents[1]
INSTALLER = RELEASE / "scripts/install_portable.py"
CLI = Path(".faithhelm/faithhelm.py")
EXAMPLE = Path(".faithhelm/examples/reconciliation")


def digest(data):
    return sha256(data).hexdigest()


def pdf_with_heading(heading):
    stream = b"BT /F1 28 Tf 40 140 Td (" + heading + b") Tj ET\n"
    objects = (
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 360 240] /Contents 4 0 R "
        b"/Resources << /Font << /F1 5 0 R >> >> >>",
        b"<< /Length " + str(len(stream)).encode() + b" >>\nstream\n" + stream + b"endstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    )
    data = bytearray(b"%PDF-1.4\n")
    offsets = []
    for number, content in enumerate(objects, 1):
        offsets.append(len(data))
        data.extend(f"{number} 0 obj\n".encode() + content + b"\nendobj\n")
    start = len(data)
    data.extend(b"xref\n0 6\n0000000000 65535 f \n")
    for offset in offsets:
        data.extend(f"{offset:010d} 00000 n \n".encode())
    data.extend(f"trailer\n<< /Size 6 /Root 1 0 R >>\nstartxref\n{start}\n%%EOF\n".encode())
    return bytes(data)


class PortableTest(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.project = Path(temporary.name).resolve() / "project"
        self.project.mkdir()

    def run_python(self, entry, *args, status=0):
        result = subprocess.run([sys.executable, "-B", str(entry), *map(str, args)], cwd=self.project,
                                capture_output=True, timeout=40)
        self.assertEqual(result.returncode, status, (result.stdout + result.stderr).decode())
        return result

    def install(self, client="grok-build", *, apply=True, status=0, installer=INSTALLER):
        options = ["--apply"] if apply else []
        return self.run_python(installer, "--project-root", self.project, "--client", client,
                               *options, status=status)

    def check(self, profile, source, candidate, *pins, status=0):
        checksum = digest((self.project / source).read_bytes())
        result = self.run_python(CLI, "check", profile, "--source", source, "--source-sha256", checksum,
                                 "--candidate", candidate, *pins, status=status)
        return json.loads(result.stdout)

    def write_json(self, name, value):
        (self.project / name).write_text(json.dumps(value), encoding="utf-8")

    def test_all_client_adapters_preview_install_replay_and_relocate(self):
        variants = {
            "grok-build": {".cursor/rules/faithhelm.mdc": b"---\nalwaysApply: true\n---\n",
                           ".grok/rules/faithhelm.md": b"# FaithHelm\n"},
            "antigravity": {".agents/rules/faithhelm.md": b"---\ntrigger: always_on\n---\n"},
            "claude-code": {".claude/rules/faithhelm.md": b"# FaithHelm\n"},
        }
        for client, rules in variants.items():
            with self.subTest(client=client), TemporaryDirectory() as root:
                self.project = Path(root).resolve() / "fresh"
                self.project.mkdir()
                checkout = self.project.with_name("checkout")
                for directory in ("scripts", "examples", "integrations"):
                    copytree(RELEASE / directory, checkout / directory)
                for name in ("LICENSE", "docs/PORTABLE_WORKFLOW.md", "docs/PORTABLE_CHECKS.md",
                             "harness/tools/qualified_numeric.py", "harness/tools/qualified_editorial.py",
                             "harness/tools/qualified_checks.py", "harness/tools/trust_checks.py"):
                    (checkout / name).parent.mkdir(parents=True, exist_ok=True)
                    copy2(RELEASE / name, checkout / name)
                installer = checkout / "scripts/install_portable.py"
                original = self.project / "AGENTS.md"
                original.write_text("User project instructions\n", encoding="utf-8")
                self.assertIn(b"would install", self.install(client, apply=False, installer=installer).stdout)
                self.assertFalse((self.project / ".faithhelm").exists())
                self.install(client, installer=installer)
                self.assertNotIn(b"installed", self.install(client, installer=installer).stdout)
                self.assertEqual(original.read_text(encoding="utf-8"), "User project instructions\n")
                for rule, header in rules.items():
                    self.assertTrue((self.project / rule).read_bytes().startswith(header), rule)
                for name in ("qualified_numeric.py", "qualified_editorial.py", "qualified_checks.py", "trust_checks.py"):
                    self.assertEqual((self.project / ".faithhelm" / name).read_bytes(),
                                     (RELEASE / "harness/tools" / name).read_bytes())
                checkout.rename(checkout.with_name("hidden-checkout"))
                self.project = self.project.rename(self.project.with_name("relocated"))
                good = self.check("data-reconciliation", EXAMPLE / "source.json", EXAMPLE / "correct.json")
                bad = self.check("data-reconciliation", EXAMPLE / "source.json", EXAMPLE / "incorrect.json", status=1)
                self.assertEqual((good["verdict"], good["metrics"]["groups"]), ("PASS", 2))
                self.assertEqual(bad["verdict"], "FAIL")
                self.assertIn("group total differs", bad["reason"])

    def test_existing_rule_conflict_and_symlink_leave_targets_intact(self):
        rule = self.project / ".agents/rules/faithhelm.md"
        rule.parent.mkdir(parents=True)
        rule.write_text("User-owned rule\n", encoding="utf-8")
        self.assertIn(b"installation conflict", self.install("antigravity", status=1).stderr)
        self.assertEqual(rule.read_text(encoding="utf-8"), "User-owned rule\n")
        self.assertFalse((self.project / ".faithhelm").exists())
        with TemporaryDirectory() as outside:
            (self.project / ".grok").symlink_to(outside, target_is_directory=True)
            self.assertIn(b"refusing symlink", self.install(status=1).stderr)
            self.assertEqual(list(Path(outside).iterdir()), [])
        self.assertFalse((self.project / ".cursor").exists())
        self.assertFalse((self.project / ".faithhelm").exists())

    def test_exact_prompt_journal_retries_and_view_recovery(self):
        self.install()
        body = "  Vérifier ☁\r\n```sh\r\ncat receipt\r\n```\r\n\r\n".encode()
        original = self.project / "assign.txt"
        original.write_bytes(body)
        args = ("--task", "task-01", "--id", "assign-w1")
        prepare = (*args, "--to", "worker", "--file", original.name)
        room = self.project / ".faithhelm/tasks/task-01/TEAM_CHAT.md"
        self.run_python(CLI, "prepare-prompt", *prepare)
        self.assertIn(body, room.read_bytes())
        self.assertIn(b"prepared", room.read_bytes())
        record = room.parent / "prompts/assign-w1.prompt.json"
        saved = record.read_bytes()
        self.run_python(CLI, "prepare-prompt", *prepare)
        self.assertEqual(record.read_bytes(), saved)
        original.write_bytes(b"changed")
        self.assertIn(b"conflicting record", self.run_python(CLI, "prepare-prompt", *prepare, status=1).stderr)
        self.assertEqual(self.run_python(CLI, "prompt-payload", *args).stdout, body)
        outcome = (*args, "--state", "unknown", "--observation", "Synthetic CLI test fixture")
        self.run_python(CLI, "record-outcome", *outcome)
        self.run_python(CLI, "record-outcome", *outcome)
        self.assertIn(b"conflicting record", self.run_python(CLI, "record-outcome", *outcome[:-1],
                                                             "Changed observation", status=1).stderr)
        previous = room.read_bytes()
        self.assertIn(b"Synthetic CLI test fixture", previous)
        room.unlink()
        self.assertEqual(self.run_python(CLI, "room", "--task", "task-01").stdout, previous)
        self.assertEqual(room.read_bytes(), previous)

    def test_prompt_room_preserves_an_unrelated_existing_view(self):
        self.install()
        room = self.project / ".faithhelm/tasks/task-01/TEAM_CHAT.md"
        room.parent.mkdir(parents=True)
        room.write_bytes(b"# User file\n")
        failure = self.run_python(CLI, "prepare-prompt", "--task", "task-01", "--id", "assign-w1",
                                  "--to", "worker", "--file", EXAMPLE / "prompt.txt", status=1)
        self.assertIn(b"room view conflicts", failure.stderr)
        self.assertEqual(room.read_bytes(), b"# User file\n")
        self.assertFalse((room.parent / "prompts").exists())

    def test_check_is_bound_to_input_candidate_and_implementation(self):
        self.install("claude-code")
        source = EXAMPLE / "source.json"
        candidate = EXAMPLE / "correct.json"
        first = self.check("data-reconciliation", source, candidate)
        self.check("data-reconciliation", source, candidate, "--candidate-sha256", first["candidate_sha256"],
                   "--checker-sha256", first["checker_sha256"])
        result = self.run_python(CLI, "check", "data-reconciliation", "--source", source,
                                 "--source-sha256", "0" * 64, "--candidate", candidate, status=1)
        self.assertEqual(json.loads(result.stdout)["verdict"], "BLOCKED")
        different = self.check("data-reconciliation", source, EXAMPLE / "incorrect.json", "--candidate-sha256",
                               first["candidate_sha256"], status=1)
        self.assertIn("differs from the frozen candidate", different["reason"])
        altered_checker = self.project / ".faithhelm/qualified_numeric.py"
        altered_checker.write_bytes(altered_checker.read_bytes() + b"\n# changed\n")
        blocked = self.check("data-reconciliation", source, candidate, status=1)
        self.assertIn("differs from the frozen implementation", blocked["reason"])

    def test_sql_checks_correct_and_wrong_query_against_two_scenarios(self):
        self.install("antigravity")
        specs = [([3, 1], [[1], [3]]), ([], [])]
        self.write_json("sql-source.json", {
            "schema_version": 1,
            "provenance": [{"ref": "synthetic", "sha256": digest(b"test"), "selection": "Two simple fixtures"}],
            "tables": {"receipts": [["amount", "integer"]]},
            "result_columns": ["amount"],
            "scenarios": [
                {"name": f"case {number}", "bind": {}, "rows": {"receipts": [[v] for v in values]},
                 "expected": expected} for number, (values, expected) in enumerate(specs)
            ],
        })
        (self.project / "good.sql").write_text("SELECT amount FROM receipts ORDER BY amount;\n", encoding="utf-8")
        (self.project / "bad.sql").write_text("SELECT amount FROM receipts ORDER BY amount DESC;\n", encoding="utf-8")
        self.assertEqual(self.check("code-sql", "sql-source.json", "good.sql")["metrics"]["scenarios"], 2)
        self.assertIn("result rows differ", self.check("code-sql", "sql-source.json", "bad.sql", status=1)["reason"])

    def test_research_checks_the_claim_value_at_its_citation(self):
        self.install("claude-code")
        raw = b'{"paid_orders":3}\n'
        citation = {"source": "orders", "pointer": "/paid_orders"}
        self.write_json("research-source.json", {
            "schema_version": 1,
            "sources": {"orders": {"path": "orders.json", "sha256": digest(raw), "raw_json": raw.decode()}},
            "required": {"paid-orders": citation},
        })
        for name, value in (("research-good.json", 3), ("research-bad.json", 4)):
            self.write_json(name, {"schema_version": 1, "claims": {"paid-orders": {**citation, "value": value}}})
        self.assertEqual(self.check("research-claims", "research-source.json", "research-good.json")["verdict"], "PASS")
        bad = self.check("research-claims", "research-source.json", "research-bad.json", status=1)
        self.assertIn("claimed value differs", bad["reason"])

    def test_pdf_opens_and_renders_with_poppler_and_rejects_wrong_content(self):
        tools = ("pdfinfo", "pdftotext", "pdftoppm")
        directories = ("/opt/homebrew/bin", "/usr/local/bin", "/usr/bin")
        if not any(all((Path(folder) / tool).is_file() for tool in tools) for folder in directories):
            self.skipTest("system Poppler is not installed")
        self.install()
        self.write_json("pdf-source.json", {
            "schema_version": 1,
            "provenance": {"path": "requirements.txt", "sha256": digest(b"Synthetic audit")},
            "pages": [{"required_text": ["Synthetic audit"], "min_dark_pixels": 100}],
        })
        (self.project / "good.pdf").write_bytes(pdf_with_heading(b"Synthetic audit"))
        (self.project / "bad.pdf").write_bytes(pdf_with_heading(b"Unrelated subject"))
        good = self.check("document-pdf", "pdf-source.json", "good.pdf")
        self.assertGreater(good["metrics"]["pages"][0]["dark_pixels"], 100)
        self.assertEqual(set(good["metrics"]["poppler"]), set(tools))
        bad = self.check("document-pdf", "pdf-source.json", "bad.pdf", status=1)
        self.assertIn("missing required text", bad["reason"])


if __name__ == "__main__":
    unittest.main()
