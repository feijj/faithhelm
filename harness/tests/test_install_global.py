from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest

HARNESS = Path(__file__).resolve().parents[1]
INSTALLER = HARNESS / "tools/install_global.py"
PYTHON = sys.executable if sys.version_info >= (3, 11) else next(
    (path for version in ("3.14", "3.13", "3.12", "3.11") if (path := shutil.which(f"python{version}"))), None
)
CONFIG = b'# User note\nmodel = "old-model" # keep this\n\n[profiles.custom]\nmodel = "other-model"\n'
CATALOG = (("gpt-6-astra", "list"), ("gpt-6.2-astra", "list"),
           ("gpt-6.1-sol", "list"), ("gpt-6.2-sol", "list"))


@unittest.skipUnless(PYTHON, "installer requires Python 3.11+ with tomllib")
class GlobalInstallTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="fei-global-install-test-")
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.home = self.root / "home"
        self.home.mkdir()
        self.codex = self.root / "alternate-codex"
        self.codex.mkdir()
        self.config = self.codex / "config.toml"
        self.config.write_bytes(CONFIG)
        self.config.chmod(0o640)
        self.agents = self.codex / "AGENTS.md"
        self.agents.write_bytes(b"# Preexisting rules\n\nKeep every existing line.\n")
        self.env = {**os.environ, "HOME": str(self.home), "CODEX_HOME": str(self.codex)}
        self.catalog = self.codex / "models_cache.json"
        self.write_catalog(CATALOG)

    def write_catalog(self, models):
        self.catalog.write_text(json.dumps({"models": [{"slug": slug, "visibility": visibility}
                                                     for slug, visibility in models]}))

    def cli(self, *args):
        return subprocess.run(
            [PYTHON, "-B", str(INSTALLER), *args], env=self.env, capture_output=True, text=True,
        )

    def install(self):
        result = self.cli("--apply")
        self.assertEqual(0, result.returncode, result.stderr)
        return next(line.split()[1] for line in result.stdout.splitlines() if line.startswith("RECEIPT "))

    def test_dry_run_for_alternate_codex_home_is_read_only(self):
        result = self.cli()
        self.assertEqual(0, result.returncode, result.stderr)
        self.assertIn("UPDATE", result.stdout)
        self.assertIn(str(self.codex / "config.toml"), result.stdout)
        self.assertIn(str(self.home / ".agents/skills"), result.stdout)
        self.assertEqual({"config.toml", "AGENTS.md", "models_cache.json"},
                         {path.name for path in self.codex.iterdir()})
        self.assertEqual(CONFIG, self.config.read_bytes())
        self.assertEqual([], list(self.home.iterdir()))

    def test_install_is_repeatable_and_rollback_restores_original_bytes_and_mode(self):
        before_agents = self.agents.read_bytes()
        receipt = self.install()
        self.assertEqual(CONFIG.replace(b'"old-model"', b'"gpt-6.2-astra"'), self.config.read_bytes())
        self.assertEqual(0o640, stat.S_IMODE(self.config.stat().st_mode))
        self.assertTrue(self.agents.read_bytes().startswith(before_agents))
        self.assertIn(b"fei-harness", self.agents.read_bytes())
        for role in ("execution_worker", "evidence_explorer", "independent_verifier"):
            self.assertNotRegex((self.codex / "agents" / f"{role}.toml").read_bytes(), rb"(?m)^model\s*=")
        self.assertTrue((self.home / ".agents/skills/fei-orchestrate/SKILL.md").is_file())
        self.assertTrue((self.codex / "fei-harness/templates/TASK_CONTRACT.json").is_file())
        for path in ("docs/WORK_PACKAGE_BRIEFS.md", "docs/TEAM_ROOM.md", "templates/ROUTING_RECEIPT.json",
                     "tools/team_runtime.py", "tools/model_policy.py", "docs/QUALIFIED_ACCEPTANCE.md",
                     "templates/CODE_SQL_TASK_CONTRACT.json", "templates/DATA_RECONCILIATION_TASK_CONTRACT.json",
                     "templates/RESEARCH_CLAIMS_TASK_CONTRACT.json", "templates/DOCUMENT_PDF_TASK_CONTRACT.json",
                     "tools/qualified_checks.py", "tools/qualified_numeric.py", "tools/qualified_editorial.py", "tools/room_prompt.py",
                     "tools/legacy/v1/task_ledger.py", "tools/legacy/v1/trust_checks.py"):
            self.assertEqual((HARNESS / path).read_bytes(), (self.codex / "fei-harness" / path).read_bytes())
        self.assertIn(b"qualified-profiles", self.agents.read_bytes())
        self.assertIn(b"tools/room_prompt.py", self.agents.read_bytes())
        self.assertFalse((self.codex / "fei-harness/evidence").exists())
        self.assertFalse((self.codex / "fei-harness/docs/ACCEPTANCE.md").exists())
        self.assertFalse((self.codex / "fei-harness/evals/RUN_LOG.md").exists())
        manifest = self.codex / f"fei-harness-installations/{receipt}/manifest.json"
        self.assertEqual(0o600, stat.S_IMODE(manifest.stat().st_mode))
        repeated = self.cli("--apply")
        self.assertEqual(0, repeated.returncode, repeated.stderr)
        self.assertNotIn("RECEIPT ", repeated.stdout)
        restored = self.cli("--rollback", receipt)
        self.assertEqual(0, restored.returncode, restored.stderr)
        self.assertEqual(CONFIG, self.config.read_bytes())
        self.assertEqual(0o640, stat.S_IMODE(self.config.stat().st_mode))
        self.assertEqual(before_agents, self.agents.read_bytes())
        self.assertFalse((self.codex / "agents/execution_worker.toml").exists())
        self.assertFalse((self.home / ".agents/skills/fei-orchestrate/SKILL.md").exists())
        self.assertEqual("ROLLED_BACK", json.loads(manifest.read_text())["state"])

    def test_missing_visible_astra_rejects_install_before_any_writes(self):
        self.write_catalog((("gpt-6.2-astra", "hide"), ("gpt-6.2-sol", "list")))
        result = self.cli("--apply")
        self.assertEqual(2, result.returncode, result.stderr)
        self.assertIn("astra", result.stderr.lower())
        self.assertEqual(CONFIG, self.config.read_bytes())
        self.assertFalse((self.codex / "fei-harness-installations").exists())
        self.assertEqual([], list(self.home.iterdir()))

    def test_instructions_only_scopes_install_without_catalog_or_model_changes(self):
        self.catalog.unlink()
        original_rules = self.agents.read_bytes()
        original_mode = self.config.stat().st_mode
        preview = self.cli("--instructions-only")
        self.assertEqual(0, preview.returncode, preview.stderr)
        self.assertEqual(original_rules, self.agents.read_bytes())
        result = self.cli("--instructions-only", "--apply")
        self.assertEqual(0, result.returncode, result.stderr)
        receipt = next(line.split()[1] for line in result.stdout.splitlines() if line.startswith("RECEIPT "))
        self.assertIn(b"Only the COS", self.agents.read_bytes())
        policy = "docs/SUPERPOWERS_REVIEW.md"
        self.assertEqual((HARNESS / policy).read_bytes(), (self.codex / "fei-harness" / policy).read_bytes())
        self.assertEqual(CONFIG, self.config.read_bytes())
        self.assertEqual(original_mode, self.config.stat().st_mode)
        self.assertEqual([], list(self.home.iterdir()))
        self.assertFalse((self.codex / "agents").exists())
        repeated = self.cli("--instructions-only", "--apply")
        self.assertEqual(0, repeated.returncode, repeated.stderr)
        self.assertNotIn("RECEIPT ", repeated.stdout)
        restored = self.cli("--rollback", receipt)
        self.assertEqual(0, restored.returncode, restored.stderr)
        self.assertEqual(original_rules, self.agents.read_bytes())
        self.assertFalse((self.codex / "fei-harness" / policy).exists())

    def test_reinstall_refreshes_from_destination_catalog_and_protects_receipt_chain(self):
        first = self.install()
        self.write_catalog((*CATALOG, ("gpt-6.12-astra", "list"), ("gpt-7-astra", "hide")))
        self.env["CODEX_HOME"] = str(self.root / "other-codex")
        preview = self.cli("--codex-home", str(self.codex))
        self.assertEqual(0, preview.returncode, preview.stderr)
        self.assertIn(f"UPDATE {self.config}", preview.stdout)
        self.assertIn(b'"gpt-6.2-astra"', self.config.read_bytes())
        result = self.cli("--codex-home", str(self.codex), "--apply")
        self.assertEqual(0, result.returncode, result.stderr)
        second = next(line.split()[1] for line in result.stdout.splitlines() if line.startswith("RECEIPT "))
        manifest = self.codex / f"fei-harness-installations/{second}/manifest.json"
        receipt = json.loads(manifest.read_text())
        self.assertEqual(first, receipt["previous"])
        self.assertEqual(["config.toml"], [entry["path"] for entry in receipt["files"]])
        self.assertEqual(CONFIG.replace(b'"old-model"', b'"gpt-6.12-astra"'), self.config.read_bytes())
        restored = self.cli("--codex-home", str(self.codex), "--rollback", second)
        self.assertEqual(0, restored.returncode, restored.stderr)
        self.assertEqual(CONFIG.replace(b'"old-model"', b'"gpt-6.2-astra"'), self.config.read_bytes())

    def test_conflict_is_reported_before_any_global_changes(self):
        role = self.codex / "agents/execution_worker.toml"
        role.parent.mkdir()
        role.write_text('name = "custom"\n')
        result = self.cli("--apply")
        self.assertEqual(2, result.returncode)
        self.assertIn("CONFLICT", result.stderr)
        self.assertEqual(CONFIG, self.config.read_bytes())
        self.assertEqual('name = "custom"\n', role.read_text())
        self.assertFalse((self.codex / "fei-harness").exists())
        self.assertFalse((self.codex / "fei-harness-installations").exists())

    def test_rollback_preserves_changes_made_after_install(self):
        receipt = self.install()
        installed_agents = self.agents.read_bytes()
        self.config.write_bytes(self.config.read_bytes() + b"\n# post-install edit\n")
        blocked = self.cli("--rollback", receipt)
        self.assertEqual(2, blocked.returncode)
        self.assertIn("changed since", blocked.stderr)
        self.assertIn(b"# post-install edit", self.config.read_bytes())
        self.assertEqual(installed_agents, self.agents.read_bytes())

    def test_incomplete_apply_can_restore_before_starting_another_install(self):
        receipt = self.install()
        manifest = self.codex / f"fei-harness-installations/{receipt}/manifest.json"
        data = json.loads(manifest.read_text())
        (self.codex / "agents/execution_worker.toml").unlink()
        self.config.write_bytes(CONFIG)
        manifest.write_text(json.dumps({**data, "state": "PREPARED"}))
        blocked = self.cli("--apply")
        self.assertEqual(2, blocked.returncode)
        self.assertIn(receipt, blocked.stderr)
        restored = self.cli("--rollback", receipt)
        self.assertEqual(0, restored.returncode, restored.stderr)
        self.assertEqual(CONFIG, self.config.read_bytes())
        self.assertEqual(b"# Preexisting rules\n\nKeep every existing line.\n", self.agents.read_bytes())
        self.assertFalse((self.home / ".agents/skills/fei-orchestrate/SKILL.md").exists())

    def test_upgrade_preserves_original_receipt_and_rolls_back_in_order(self):
        original = self.install()
        source = self.root / "next" / "harness"
        for directory in ("overlay", "docs", "templates", "tools", "vendor"):
            shutil.copytree(HARNESS / directory, source / directory)
        for name in ("GLOBAL_AGENTS.md", "LICENSE", "THIRD_PARTY_NOTICES.md"):
            shutil.copyfile(HARNESS / name, source / name)
        relative = Path("docs/OPERATING_MODEL.md")
        original_bytes = (source / relative).read_bytes()
        upgraded_bytes = original_bytes + b"\n# Verified operational update\n"
        (source / relative).write_bytes(upgraded_bytes)
        upgraded = subprocess.run(
            [PYTHON, "-B", str(source / "tools/install_global.py"), "--apply"],
            env=self.env, capture_output=True, text=True,
        )
        self.assertEqual(0, upgraded.returncode, upgraded.stderr)
        next_receipt = next(line.split()[1] for line in upgraded.stdout.splitlines() if line.startswith("RECEIPT "))
        manifest = self.codex / f"fei-harness-installations/{next_receipt}/manifest.json"
        self.assertEqual(original, json.loads(manifest.read_text())["previous"])
        updated_doc = self.codex / "fei-harness" / relative
        self.assertEqual(upgraded_bytes, updated_doc.read_bytes())
        self.assertEqual(2, self.cli("--rollback", original).returncode)
        self.assertEqual(0, self.cli("--rollback", next_receipt).returncode)
        self.assertEqual(original_bytes, updated_doc.read_bytes())
        self.assertEqual(0, self.cli("--rollback", original).returncode)
        self.assertEqual(CONFIG, self.config.read_bytes())

    def test_existing_override_instructions_are_extended_without_editing_default_file(self):
        override = self.codex / "AGENTS.override.md"
        override.write_bytes(b"# Effective user rules\n")
        default = self.agents.read_bytes()
        receipt = self.install()
        self.assertEqual(default, self.agents.read_bytes())
        self.assertTrue(override.read_bytes().startswith(b"# Effective user rules\n"))
        self.assertIn(b"fei-harness", override.read_bytes())
        result = self.cli("--rollback", receipt)
        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(b"# Effective user rules\n", override.read_bytes())

    def test_symlink_conflict_cannot_write_outside_declared_targets(self):
        outside = self.root / "outside"
        outside.mkdir()
        (self.codex / "agents").symlink_to(outside, target_is_directory=True)
        result = self.cli("--apply")
        self.assertEqual(2, result.returncode)
        self.assertIn("symlink", result.stderr)
        self.assertEqual([], list(outside.iterdir()))
        self.assertEqual(CONFIG, self.config.read_bytes())

    def test_installed_ledger_uses_git_root_and_separates_projects(self):
        self.install()
        ledger = self.codex / "fei-harness/tools/task_ledger.py"
        spec = self.codex / "fei-harness/templates/TASK_CONTRACT.json"
        first, second = self.root / "first", self.root / "second"
        child = first / "inside"
        child.mkdir(parents=True)
        second.mkdir()
        subprocess.run(["git", "init", "-q", str(first)], check=True)

        def invoke(cwd, *args, expected=0):
            result = subprocess.run(
                [sys.executable, "-B", str(ledger), *args], cwd=cwd, env=self.env,
                capture_output=True, text=True,
            )
            self.assertEqual(expected, result.returncode, result.stderr)
            return json.loads(result.stdout) if expected == 0 else result.stderr

        first_id = invoke(child, "create", "--spec", str(spec))["task_id"]
        second_id = invoke(first, "--project-root", str(second), "create", "--spec", str(spec))["task_id"]
        self.assertEqual([first_id], [task["id"] for task in invoke(child, "list")])
        self.assertEqual([second_id], [task["id"] for task in invoke(second, "list")])
        self.assertIn("task not found", invoke(first, "status", second_id, expected=2))
        self.assertIn("--store", invoke(first, "--store", str(second), "list", expected=2))
        invoke(child, "start", first_id)
        plan = invoke(child, "dispatch-plan", first_id, "W1", "--actor", "/root")
        self.assertEqual("gpt-6.2-sol", plan["invocation"]["model"])
        invoke(child, "room-create", first_id, "--actor", "/root")
        started = invoke(child, "room-read", first_id, "--actor", "/root")
        self.assertEqual((0, []), (started["cursor"], started["events"]))
        chat = first.resolve() / f".fei-harness/tasks/{first_id}/TEAM_CHAT.md"
        self.assertEqual(str(chat), started["chat_path"])
        invoke(child, "room-post", first_id, "--actor", "/root", "--kind", "dispatch", "--topic", "fixture",
               "--text", "Start the installed ledger fixture.", "--key", "start-fixture")
        self.assertIn("Start the installed ledger fixture.", chat.read_text(encoding="utf-8"))
        chat.unlink()
        invoke(child, "room-read", first_id, "--actor", "/root", "--after", "1")
        self.assertIn("Start the installed ledger fixture.", chat.read_text(encoding="utf-8"))
        raw = "Installed launcher · 茶灯\r\n\r\nSecond line **literal**  \n".encode("utf-8")
        source = first / "kickoff.txt"
        source.write_bytes(raw)
        recorder = [sys.executable, "-B", str(ledger.with_name("room_prompt.py"))]

        def record(command, *args):
            result = subprocess.run([*recorder, command, first_id, "--actor", "/root", "--key", "native-kickoff", *args],
                                    cwd=child, env=self.env, capture_output=True)
            self.assertEqual(0, result.returncode, result.stderr)
            return result.stdout

        prepared = json.loads(record("prepare", "--tool", "spawn_agent", "--recipient", "/root/new_worker",
                                     "--source", str(source)))
        self.assertEqual(raw, json.loads(record("payload"))["message"].encode("utf-8"))
        record("outcome", "--state", "submitted", "--result", "Native fixture returned /root/new_worker.")
        chat.unlink()
        delta = invoke(child, "room-read", first_id, "--actor", "/root", "--after", "1")
        preparation, outcome = delta["events"]
        self.assertEqual(raw, preparation["text"].encode("utf-8"))
        self.assertEqual([prepared["event_id"]], outcome["refs"])
        self.assertIn("Installed launcher · 茶灯", chat.read_text(encoding="utf-8"))
        self.assertEqual(raw, record("payload", "--raw"))
        self.assertIn("task not found", invoke(second, "room-read", first_id, "--actor", "/root", expected=2))
        self.assertTrue((first / f".fei-harness/tasks/{first_id}.json").is_file())
        self.assertFalse((self.codex / "fei-harness/.state").exists())

    def test_installed_ledger_reuses_existing_local_harness_store(self):
        self.install()
        project = self.root / "local-harness"
        local = project / "harness/tools/task_ledger.py"
        local.parent.mkdir(parents=True)
        for name in ("task_ledger.py", "team_runtime.py", "model_policy.py"):
            shutil.copyfile(HARNESS / "tools/legacy/v1" / name, local.parent / name)
        discovery = subprocess.run([sys.executable, "-B", str(local), "qualified-profiles"],
                                   capture_output=True, text=True, env=self.env)
        self.assertEqual(2, discovery.returncode)
        created = subprocess.check_output([
            sys.executable, "-B", str(local), "create", "--spec", str(HARNESS / "templates/TASK_CONTRACT.json")
        ], text=True, env=self.env)
        ledger = self.codex / "fei-harness/tools/task_ledger.py"
        listed = subprocess.check_output([
            sys.executable, "-B", str(ledger), "--project-root", str(project), "list"
        ], text=True, env=self.env)
        task_id = json.loads(created)["task_id"]
        self.assertEqual(task_id, json.loads(listed)[0]["id"])
        chat = project.resolve() / f"harness/.state/tasks/{task_id}/TEAM_CHAT.md"
        self.assertIn("Room has not opened", chat.read_text(encoding="utf-8"))
        wrapper = [sys.executable, "-B", str(ledger), "--project-root", str(project)]
        subprocess.check_output([*wrapper, "start", task_id], text=True, env=self.env)
        opened = subprocess.check_output([*wrapper, "room-create", task_id, "--actor", "/root"],
                                         text=True, env=self.env)
        self.assertEqual(str(chat), json.loads(opened)["chat_path"])
        self.assertIn("Conversation", chat.read_text(encoding="utf-8"))
        source = project / "kickoff.txt"
        source.write_text("Use the project-local task store.", encoding="utf-8")
        subprocess.check_output([
            sys.executable, "-B", str(ledger.with_name("room_prompt.py")), "--project-root", str(project),
            "prepare", task_id, "--actor", "/root", "--key", "probe", "--tool", "spawn_agent",
            "--recipient", "/root/probe", "--source", str(source),
        ], env=self.env)
        chat.unlink()
        legacy_read = json.loads(subprocess.check_output([
            sys.executable, "-B", str(local), "room-read", task_id, "--actor", "/root",
        ], env=self.env))
        self.assertEqual(source.read_text(encoding="utf-8"), legacy_read["events"][0]["text"])
        self.assertIn("Use the project-local task store.", chat.read_text(encoding="utf-8"))
        profiles = json.loads(subprocess.check_output([*wrapper, "qualified-profiles"], text=True, env=self.env))
        self.assertEqual(2, profiles["data-reconciliation"]["trust_version"])
        contract = json.loads((ledger.parents[1] / "templates/DATA_RECONCILIATION_TASK_CONTRACT.json").read_bytes())
        bundle = project / contract["trust"]["input"]
        bundle.parent.mkdir(parents=True)
        bundle.write_bytes(b"{}\n")
        contract["context"][0].update(observed_at="2026-12-04", sha256=sha256(bundle.read_bytes()).hexdigest())
        spec = project / "qualified-contract.json"
        spec.write_text(json.dumps(contract))
        qualified = json.loads(subprocess.check_output([*wrapper, "create", "--spec", str(spec)],
                                                       text=True, env=self.env))
        self.assertTrue((project / f"harness/.state/tasks/{qualified['task_id']}.json").is_file())
        self.assertFalse((project / ".fei-harness").exists())


if __name__ == "__main__":
    unittest.main()
