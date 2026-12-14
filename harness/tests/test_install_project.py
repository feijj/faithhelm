from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import json
from pathlib import Path
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from install_project import install_project

TOML_PYTHON = sys.executable if sys.version_info >= (3, 11) else next(
    (path for version in ("3.14", "3.13", "3.12", "3.11") if (path := shutil.which(f"python{version}"))), None
)
SKILLS = ("fei-intent-router", "fei-context-recovery", "fei-orchestrate", "fei-verification",
          "fei-reflect-correct", "fei-evals")
ROLES = ("evidence_explorer", "execution_worker", "independent_verifier")
INSTALL_PATHS = (
    Path("AGENTS.md"),
    *(Path(".agents/skills", name, "SKILL.md") for name in SKILLS),
    *(Path(".codex/agents", f"{name}.toml") for name in ROLES),
)


class ProjectInstallTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="fei-project-install-test-")
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.project = self.base / "project"
        self.harness = self.project / "harness"
        for relative in INSTALL_PATHS:
            source = self.harness / "overlay" / relative
            source.parent.mkdir(parents=True, exist_ok=True)
            source.write_text(f"template for {relative}\n", encoding="utf-8")

    def test_project_and_global_routing_policy_agree(self):
        source = Path(__file__).resolve().parents[1]
        project = (source / "overlay/AGENTS.md").read_text(encoding="utf-8")
        user = (source / "GLOBAL_AGENTS.md").read_text(encoding="utf-8")
        self.assertEqual(project.split("## Fei Codex Harness\n\n", 1)[1], user.split("\n\n", 1)[1])

    def install(self, apply=False):
        stdout, stderr = StringIO(), StringIO()
        with redirect_stdout(stdout), redirect_stderr(stderr):
            status = install_project(self.project, self.harness, apply)
        return status, stdout.getvalue(), stderr.getvalue()

    def test_dry_run_lists_only_intended_paths_without_writing(self):
        status, output, _ = self.install()
        self.assertEqual(0, status)
        self.assertEqual({f"ADD {path}" for path in INSTALL_PATHS}, set(output.splitlines()))
        self.assertFalse(any((self.project / path).exists() for path in INSTALL_PATHS))

    def test_preserves_existing_project_guidance_and_config_and_is_idempotent(self):
        guidance = self.project / "AGENTS.md"
        guidance.write_text("Existing project instructions\n", encoding="utf-8")
        config = self.project / ".codex/config.toml"
        config.parent.mkdir()
        config.write_text("# Existing config\n", encoding="utf-8")
        status, output, _ = self.install(apply=True)
        self.assertEqual(0, status)
        self.assertIn("MERGE_AGENTS AGENTS.md", output)
        self.assertEqual("Existing project instructions\n", guidance.read_text(encoding="utf-8"))
        self.assertEqual("# Existing config\n", config.read_text(encoding="utf-8"))
        for path in INSTALL_PATHS[1:]:
            self.assertEqual((self.harness / "overlay" / path).read_bytes(), (self.project / path).read_bytes())
        status, output, _ = self.install(apply=True)
        self.assertEqual(0, status)
        self.assertTrue(all(f"MATCH {path}" in output for path in INSTALL_PATHS[1:]))

    def test_role_conflict_blocks_all_new_writes(self):
        conflicting_role = self.project / ".codex/agents/independent_verifier.toml"
        conflicting_role.parent.mkdir(parents=True)
        conflicting_role.write_text("existing role\n", encoding="utf-8")
        status, output, _ = self.install(apply=True)
        self.assertEqual(2, status)
        self.assertIn("CONFLICT .codex/agents/independent_verifier.toml", output)
        self.assertFalse((self.project / "AGENTS.md").exists())
        self.assertFalse((self.project / ".agents").exists())
        self.assertEqual("existing role\n", conflicting_role.read_text(encoding="utf-8"))

    def test_symlinked_target_parent_is_rejected_before_writes(self):
        outside = self.base / "outside"
        outside.mkdir()
        (self.project / ".agents").symlink_to(outside, target_is_directory=True)
        with self.assertRaisesRegex(ValueError, "symlink"):
            self.install(apply=True)
        self.assertFalse(list(outside.iterdir()))
        self.assertFalse((self.project / "AGENTS.md").exists())

    def sync_cli(self, *args, python=sys.executable):
        return subprocess.run(
            [python, "-B", str(Path(__file__).resolve().parents[1] / "tools/install_project.py"),
             "--project-root", str(self.project), *args], text=True, capture_output=True, check=False,
        )

    def test_source_install_copies_clean_runtime_and_preserves_existing_configuration(self):
        target = self.base / "standalone"
        target.mkdir()
        (target / "AGENTS.md").write_text("# Existing instructions\n")
        (target / ".codex").mkdir()
        (target / ".codex/config.toml").write_text("# Existing settings\n")
        command = [sys.executable, "-B", str(Path(__file__).resolve().parents[1] / "tools/install_project.py"),
                   "--project-root", str(target), "--with-runtime"]
        for flags, expected in (([], "ADD"), (["--apply"], "ADD"), (["--apply"], "MATCH")):
            result = subprocess.run(command + flags, text=True, capture_output=True, check=True)
            self.assertIn(f"{expected} harness/tools/task_ledger.py", result.stdout)
            self.assertIn("MERGE_AGENTS AGENTS.md", result.stdout)
            if not flags:
                self.assertFalse((target / "harness").exists())
        self.assertEqual("# Existing instructions\n", (target / "AGENTS.md").read_text())
        self.assertEqual("# Existing settings\n", (target / ".codex/config.toml").read_text())
        self.assertFalse((target / "harness/.state").exists())
        self.assertFalse((target / "harness/evidence").exists())
        ledger = subprocess.run(
            [sys.executable, "-B", "harness/tools/task_ledger.py", "qualified-profiles"],
            cwd=target, text=True, capture_output=True, check=True,
        )
        self.assertEqual(
            {"release-inventory", "code-sql", "data-reconciliation", "research-claims", "document-pdf"},
            set(json.loads(ledger.stdout)),
        )
        path = target / "harness/tools/task_ledger.py"
        path.write_text("# local changes\n")
        result = subprocess.run(command + ["--apply"], text=True, capture_output=True, check=False)
        self.assertEqual(2, result.returncode, result.stderr)
        self.assertEqual("# local changes\n", path.read_text())

    def test_reviewed_sync_updates_exact_sources_and_received_baseline_with_backups(self):
        guidance = self.project / "AGENTS.md"
        original = b"# Project notes\n\nKeep top.\n\n## Fei Codex Harness\n\nOld protocol.\n\n## Other\n\nKeep bottom.\n"
        guidance.write_bytes(original)
        skill = self.project / ".agents/skills/fei-orchestrate/SKILL.md"
        skill.parent.mkdir(parents=True)
        skill.write_bytes(b"old skill")
        canonical = self.harness / "overlay/AGENTS.md"
        canonical.write_bytes(b"# Template title\n\n## Fei Codex Harness\n\nReviewed protocol.\n")
        proposed = self.sync_cli("--plan-sync")
        self.assertEqual(0, proposed.returncode, proposed.stderr)
        manifest = self.base / "reviewed.json"
        manifest.write_text(proposed.stdout, encoding="utf-8")
        self.assertEqual(original, guidance.read_bytes())
        skill.write_bytes(b"changed after review")
        rejected = self.sync_cli("--sync-manifest", str(manifest), "--apply")
        self.assertEqual(2, rejected.returncode)
        self.assertEqual(original, guidance.read_bytes())
        skill.write_bytes(b"old skill")
        synced = self.sync_cli("--sync-manifest", str(manifest), "--apply")
        self.assertEqual(0, synced.returncode, synced.stderr)
        self.assertEqual(original.replace(b"Old protocol.", b"Reviewed protocol."), guidance.read_bytes())
        self.assertEqual((self.harness / "overlay/.agents/skills/fei-orchestrate/SKILL.md").read_bytes(),
                         skill.read_bytes())
        saved = Path(json.loads(synced.stdout)["backup"])
        self.assertEqual(original, (saved / "AGENTS.md").read_bytes())
        self.assertEqual(b"old skill", (saved / ".agents/skills/fei-orchestrate/SKILL.md").read_bytes())
        repeated = self.sync_cli("--sync-manifest", str(manifest), "--apply")
        self.assertEqual(0, repeated.returncode, repeated.stderr)
        self.assertEqual([], json.loads(repeated.stdout)["updated"])

    def test_reviewed_sync_can_keep_custom_project_instructions_untouched(self):
        guidance = self.project / "AGENTS.md"
        original = b"# Project notes\n\n## Fei Codex Harness\n\nProject-specific constraints.\n"
        guidance.write_bytes(original)
        planned = self.sync_cli("--plan-sync", "--keep-project-instructions")
        self.assertEqual(0, planned.returncode, planned.stderr)
        manifest = self.base / "reviewed-custom.json"
        manifest.write_text(planned.stdout, encoding="utf-8")
        self.assertNotIn("AGENTS.md", json.loads(planned.stdout)["files"])
        synced = self.sync_cli("--sync-manifest", str(manifest), "--apply")
        self.assertEqual(0, synced.returncode, synced.stderr)
        self.assertEqual(original, guidance.read_bytes())
        self.assertEqual(9, len(json.loads(synced.stdout)["updated"]))

    @unittest.skipUnless(TOML_PYTHON, "reviewing a Codex config requires Python 3.11+")
    def test_reviewed_sync_can_remove_only_project_model_override(self):
        config = self.project / ".codex/config.toml"
        config.parent.mkdir()
        original = b'# Local config\r\nmodel = "old-astra" # root default\r\n[profiles.custom]\r\nmodel = "other-model"\r\n'
        config.write_bytes(original)
        config.chmod(0o640)
        planned = self.sync_cli("--plan-sync", "--keep-project-instructions", "--inherit-global-model",
                                python=TOML_PYTHON)
        self.assertEqual(0, planned.returncode, planned.stderr)
        self.assertEqual(original, config.read_bytes())
        manifest = self.base / "reviewed-inherit.json"
        manifest.write_text(planned.stdout, encoding="utf-8")
        self.assertIn(".codex/config.toml", json.loads(planned.stdout)["files"])
        config.write_bytes(original + b"# edit after planning\r\n")
        rejected = self.sync_cli("--sync-manifest", str(manifest), "--apply", python=TOML_PYTHON)
        self.assertEqual(2, rejected.returncode)
        self.assertIn("baseline", rejected.stderr)
        self.assertFalse((self.project / ".codex/agents").exists())
        config.write_bytes(original)
        synced = self.sync_cli("--sync-manifest", str(manifest), "--apply", python=TOML_PYTHON)
        self.assertEqual(0, synced.returncode, synced.stderr)
        self.assertEqual(original.replace(b'model = "old-astra" ', b''), config.read_bytes())
        self.assertEqual(0o640, stat.S_IMODE(config.stat().st_mode))
        backup = Path(json.loads(synced.stdout)["backup"]) / ".codex/config.toml"
        self.assertEqual(original, backup.read_bytes())
        repeated = self.sync_cli("--sync-manifest", str(manifest), "--apply", python=TOML_PYTHON)
        self.assertEqual(0, repeated.returncode, repeated.stderr)
        self.assertEqual([], json.loads(repeated.stdout)["updated"])


if __name__ == "__main__":
    unittest.main()
