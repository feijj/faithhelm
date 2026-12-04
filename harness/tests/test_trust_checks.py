from datetime import datetime
import hashlib
from io import BytesIO
import json
import os
from pathlib import Path
import stat
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZIP_BZIP2, ZIP_DEFLATED, ZipFile, ZipInfo

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import trust_checks as checks


def candidate_for(source):
    """Compute a fixture independently of the checker's chunked reader."""
    raw = source.read_bytes()
    with ZipFile(BytesIO(raw)) as archive:
        members = archive.infolist()
        files = []
        for member in members:
            if not member.is_dir():
                contents = archive.read(member)
                files.append({"path": member.filename, "bytes": len(contents),
                              "sha256": hashlib.sha256(contents).hexdigest()})
    return {
        "schema_version": 1,
        "archive": {"path": checks.RELEASE_PATH, "bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest()},
        "member_count": len(members),
        "file_count": len(files),
        "directory_count": len(members) - len(files),
        "files": sorted(files, key=lambda row: row["path"]),
    }


class TrustChecksTest(unittest.TestCase):
    def setUp(self):
        project = tempfile.TemporaryDirectory()
        self.addCleanup(project.cleanup)
        self.root = Path(project.name)
        self.source = self.root / checks.RELEASE_PATH
        self.source.parent.mkdir()
        self.artifact_path = f"{checks.CANDIDATE_DIR}/inventory.json"
        self.delivery_path = f"{checks.DELIVERY_DIR}/inventory.json"
        self.artifact = self.root / self.artifact_path
        self.artifact.parent.mkdir(parents=True)
        self.delivery = self.root / self.delivery_path
        with ZipFile(self.source, "w", compression=ZIP_DEFLATED) as archive:
            archive.writestr("release/z.txt", "example\n" * 20000)
            archive.writestr("release/", b"")
            archive.writestr("release/a.json", b'{}\n')
            archive.writestr("release/empty.txt", b"")
        self.candidate = candidate_for(self.source)
        self.write_candidate()

    def write_candidate(self):
        self.artifact.write_text(json.dumps(self.candidate, separators=(",", ":"), sort_keys=True) + "\n",
                                 encoding="ascii")

    def run_check(self, timeout=10):
        return checks.run_check(self.root, checks.RELEASE_PATH, self.artifact_path, timeout)

    def deliver(self, expected):
        return checks.deliver_local(self.root, self.artifact_path, self.delivery_path, expected)

    def test_pass_reopens_archive_and_records_actual_process(self):
        result = self.run_check()
        self.assertEqual(result["status"], "PASS", result)
        self.assertEqual(result["exit_code"], 0)
        self.assertEqual(result["check_version"], 1)
        self.assertEqual(result["input"], self.candidate["archive"])
        self.assertEqual(result["artifact"]["sha256"], hashlib.sha256(self.artifact.read_bytes()).hexdigest())
        self.assertLess(datetime.fromisoformat(result["started_at"]), datetime.fromisoformat(result["finished_at"]))
        self.assertTrue(result["environment"]["isolated_python"])
        self.assertIn("Verified 3 files and 4 ZIP members", result["stdout"])
        self.assertFalse(self.delivery.exists())

    def test_correct_zip_hash_cannot_pass_with_wrong_member_hash(self):
        self.candidate["files"][0]["sha256"] = "0" * 64
        self.write_candidate()
        result = self.run_check()
        self.assertEqual((result["status"], result["exit_code"]), ("FAIL", 1), result)
        self.assertIn("differs", result["stderr"])

    def test_noncanonical_candidate_fails(self):
        self.artifact.write_text(json.dumps(self.candidate, indent=2), encoding="ascii")
        result = self.run_check()
        self.assertEqual((result["status"], result["exit_code"]), ("FAIL", 1), result)

    def test_missing_and_empty_inputs_block_without_a_process(self):
        self.artifact.unlink()
        for empty in False, True:
            if empty:
                self.artifact.touch()
            with self.subTest(empty=empty):
                result = self.run_check()
                self.assertEqual((result["status"], result["exit_code"]), ("BLOCKED", None), result)
        self.source.unlink()
        result = self.run_check()
        self.assertEqual((result["status"], result["input"]), ("BLOCKED", None), result)

    def test_corrupt_archive_fails_after_process_runs(self):
        self.source.write_bytes(b"invalid archive")
        result = self.run_check()
        self.assertEqual((result["status"], result["exit_code"]), ("FAIL", 2), result)
        self.assertIn("could not be read", result["stderr"])

    def test_archive_traversal_and_symbolic_link_are_rejected(self):
        link = ZipInfo("release/shortcut")
        link.create_system = 3
        link.external_attr = (stat.S_IFLNK | 0o777) << 16
        outside = self.root.with_name(f"{self.root.name}-outside")
        for member in (f"../{outside.name}", link):
            with self.subTest(member=member):
                with ZipFile(self.source, "w") as archive:
                    archive.writestr(member, "payload only")
                result = self.run_check()
                self.assertEqual((result["status"], result["exit_code"]), ("FAIL", 2), result)
                self.assertFalse(outside.exists())

    def test_unsupported_encoding_fails(self):
        with ZipFile(self.source, "w", compression=ZIP_BZIP2) as archive:
            archive.writestr("release/readme.txt", b"contents")
        result = self.run_check()
        self.assertEqual((result["status"], result["exit_code"]), ("FAIL", 2), result)
        self.assertIn("unsupported ZIP encoding", result["stderr"])

    def test_paths_reject_traversal_shell_input_and_outside_namespaces(self):
        for candidate in ("/tmp/check.json", f"{checks.CANDIDATE_DIR}/../check.json",
                          f"{checks.CANDIDATE_DIR}/$(touch-injected).json", "artifacts/candidate.json"):
            with self.subTest(candidate=candidate):
                result = checks.run_check(self.root, checks.RELEASE_PATH, candidate, 10)
                self.assertEqual((result["status"], result["exit_code"]), ("BLOCKED", None), result)
        with self.assertRaises(checks.TrustError):
            checks.deliver_local(self.root, self.artifact_path, "artifacts/unscoped.json", {})
        self.assertFalse((self.root / "artifacts/unscoped.json").exists())

    def test_symbolic_links_hard_links_and_special_files_are_rejected(self):
        target = self.root / "provided.json"
        self.artifact.rename(target)
        for make_link in (lambda: self.artifact.symlink_to(target), lambda: os.link(target, self.artifact),
                          lambda: os.mkfifo(self.artifact)):
            make_link()
            with self.assertRaises(checks.TrustError):
                checks.file_record(self.root, self.artifact_path, missing_ok=True)
            self.artifact.unlink()

    def test_directory_link_is_rejected_before_local_write(self):
        outside_namespace = self.root / "provided"
        outside_namespace.mkdir()
        self.delivery.parent.symlink_to(outside_namespace, target_is_directory=True)
        expected = checks.file_record(self.root, self.artifact_path)
        with self.assertRaises(checks.TrustError):
            self.deliver(expected)
        self.assertEqual(list(outside_namespace.iterdir()), [])

    def test_archive_replacement_with_identical_bytes_invalidates_running_check(self):
        execute = checks._execute

        def replace_archive(*args):
            result = execute(*args)
            copy = self.source.with_suffix(".copy")
            copy.write_bytes(self.source.read_bytes())
            copy.replace(self.source)
            return result

        with patch.object(checks, "_execute", side_effect=replace_archive):
            result = self.run_check()
        self.assertEqual((result["status"], result["exit_code"]), ("BLOCKED", 0), result)
        self.assertIn("changed during the check", result["reason"])

    def test_zero_exit_requires_nonempty_execution_evidence(self):
        with patch.object(checks, "_worker_command", return_value=[sys.executable, "-c", "pass"]):
            result = self.run_check()
        self.assertEqual((result["status"], result["exit_code"]), ("BLOCKED", 0), result)
        self.assertIn("no execution evidence", result["reason"])

    def test_timeout_kills_and_reaps_real_process(self):
        sleeping = [sys.executable, "-c", "import time\ntime.sleep(30)"]
        with patch.object(checks, "_worker_command", return_value=sleeping):
            result = self.run_check(timeout=1)
        self.assertEqual(result["status"], "TIMEOUT", result)
        self.assertLess(result["exit_code"], 0)

    def test_keyboard_cancellation_kills_and_reaps_real_process(self):
        sleeping = [sys.executable, "-c", "import time\ntime.sleep(30)"]
        communicate = subprocess.Popen.communicate

        def intercept(process, *args, **kwargs):
            if "timeout" in kwargs:
                raise KeyboardInterrupt
            return communicate(process, *args, **kwargs)

        with patch.object(checks, "_worker_command", return_value=sleeping), \
                patch.object(subprocess.Popen, "communicate", intercept):
            result = self.run_check()
        self.assertEqual(result["status"], "CANCELLED", result)
        self.assertLess(result["exit_code"], 0)

    def test_actual_delivery_is_idempotent_and_reads_back_canonical_bytes(self):
        result = self.run_check()
        self.assertEqual(result["status"], "PASS", result)
        self.assertIsNone(checks.file_record(self.root, self.delivery_path, missing_ok=True))
        first = self.deliver(result["artifact"])
        inode = self.delivery.stat().st_ino
        self.assertEqual(json.loads(self.delivery.read_bytes()), candidate_for(self.source))
        self.assertEqual(self.delivery.read_bytes(), self.artifact.read_bytes())
        self.assertEqual(self.deliver(result["artifact"]), first)
        self.assertEqual(self.delivery.stat().st_ino, inode)
        self.assertEqual(list(self.delivery.parent.iterdir()), [self.delivery])

    def test_stale_candidate_and_destination_collision_block_delivery(self):
        expected = checks.file_record(self.root, self.artifact_path)
        self.candidate["member_count"] = -1
        self.write_candidate()
        with self.assertRaisesRegex(checks.TrustError, "verified delivery bytes"):
            self.deliver(expected)
        self.assertFalse(self.delivery.parent.exists())
        self.delivery.parent.mkdir()
        self.delivery.write_bytes(b"unrelated existing file")
        with self.assertRaisesRegex(checks.TrustError, "collides"):
            self.deliver(checks.file_record(self.root, self.artifact_path))
        self.assertEqual(self.delivery.read_bytes(), b"unrelated existing file")

    def test_destination_created_after_precheck_is_never_overwritten(self):
        link = os.link

        def race(*args, **kwargs):
            self.delivery.write_bytes(b"concurrent write")
            return link(*args, **kwargs)

        expected = checks.file_record(self.root, self.artifact_path)
        with patch.object(os, "link", side_effect=race):
            with self.assertRaisesRegex(checks.TrustError, "collides"):
                self.deliver(expected)
        self.assertEqual(self.delivery.read_bytes(), b"concurrent write")
        self.assertEqual(list(self.delivery.parent.iterdir()), [self.delivery])


if __name__ == "__main__":
    unittest.main()
