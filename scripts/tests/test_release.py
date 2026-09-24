import importlib.util
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

SCRIPT = Path(__file__).parents[1] / "release.py"


class ReleaseTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not SCRIPT.exists():
            return
        spec = importlib.util.spec_from_file_location("release", SCRIPT)
        cls.release = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.release)

    def setUp(self):
        self.assertTrue(SCRIPT.exists(), "release implementation is missing")

    def test_normalizes_stable_and_prerelease_versions(self):
        for tag, want in [("v1.0.0", "1.0.0"), ("v2.1.3-rc.1", "2.1.3-rc.1")]:
            self.assertEqual(self.release.version(tag), want)

    def test_rejects_unsafe_or_ambiguous_versions(self):
        for tag in ["", "1.0.0", "v01.0.0", "v1.0.0+build", "v1.0.0;pwd", "v1.0.0\n", "v1.0.0-01", "master"]:
            with self.subTest(tag=tag), self.assertRaises(ValueError):
                self.release.version(tag)

    def test_existing_same_digest_is_recoverable(self):
        with patch.object(self.release, "manifest_digest", return_value="sha256:abc"):
            self.assertFalse(self.release.needs_publish("registry/image:1.0.0", "sha256:abc"))

    def test_existing_different_digest_cannot_be_overwritten(self):
        with patch.object(self.release, "manifest_digest", return_value="sha256:other"):
            with self.assertRaisesRegex(RuntimeError, "refusing to overwrite"):
                self.release.needs_publish("registry/image:1.0.0", "sha256:abc")

    def test_missing_manifest_can_be_published(self):
        with patch.object(self.release, "manifest_digest", return_value=None):
            self.assertTrue(self.release.needs_publish("registry/image:1.0.0", "sha256:abc"))

    def test_registry_auth_and_network_errors_are_not_absence(self):
        for error in ["unauthorized", "connection timed out", "connection refused", "unknown error"]:
            result = subprocess.CompletedProcess([], 1, "", error)
            with self.subTest(error=error), patch.object(self.release.subprocess, "run", return_value=result):
                with self.assertRaises(RuntimeError):
                    self.release.manifest_digest("registry/image:1.0.0")

    def test_only_explicit_registry_not_found_is_absence(self):
        for error in ["failed: manifest unknown", "failed to request manifest head: request failed: not found [http 404]:"]:
            result = subprocess.CompletedProcess([], 1, "", error)
            with self.subTest(error=error), patch.object(self.release.subprocess, "run", return_value=result):
                self.assertIsNone(self.release.manifest_digest("registry/image:1.0.0"))

    def test_release_tag_must_match_source_revision(self):
        with patch.object(self.release, "run", return_value="other\n"):
            with self.assertRaisesRegex(RuntimeError, "different commit"):
                self.release.check_git_tag("v1.0.0", "abc")

    def test_wrong_checkout_stops_before_publication(self):
        with patch.object(self.release, "run", return_value="b" * 40) as run:
            with self.assertRaisesRegex(RuntimeError, "checked-out source"):
                self.release.publish("v1.0.0", "a" * 40, Path("unused"))
            self.assertEqual(run.call_count, 1)

    def test_bad_checksums_stop_before_registry_access(self):
        with patch.object(self.release, "run", return_value="a" * 40), \
             patch.object(self.release, "check_git_tag", return_value=False), \
             patch.object(self.release.subprocess, "run", side_effect=subprocess.CalledProcessError(1, "sha256sum")), \
             patch.object(self.release, "manifest_digest") as registry:
            with self.assertRaises(subprocess.CalledProcessError):
                self.release.publish("v1.0.0", "a" * 40, Path("unused"))
            registry.assert_not_called()

    def test_artifact_revision_mismatch_stops_before_registry_access(self):
        with tempfile.TemporaryDirectory() as directory:
            artifacts = Path(directory)
            (artifacts / "release.json").write_text('{"version":"1.0.0","revision":"wrong"}')
            with patch.object(self.release, "run", return_value="a" * 40), \
                 patch.object(self.release, "check_git_tag", return_value=False), \
                 patch.object(self.release.subprocess, "run"), \
                 patch.object(self.release, "manifest_digest") as registry:
                with self.assertRaisesRegex(RuntimeError, "artifact metadata"):
                    self.release.publish("v1.0.0", "a" * 40, artifacts)
                registry.assert_not_called()

    def test_partial_draft_upload_is_retried_before_publication(self):
        self.assertTrue(hasattr(self.release, "finish_release"), "recoverable GitHub release finalization is missing")
        with patch.object(self.release, "release_state", return_value={"isDraft": True, "databaseId": 123}), \
             patch.object(self.release, "run") as run:
            self.release.finish_release("v1.0.0", "a" * 40, [Path("image.oci")], Path("notes.md"))
            commands = [call.args for call in run.call_args_list]
            self.assertEqual(commands[0][:3], ("gh", "release", "upload"))
            self.assertIn("--clobber", commands[0])
            self.assertEqual(commands[-1][:3], ("gh", "release", "edit"))
            self.assertIn("--draft=false", commands[-1])

    def test_failed_asset_upload_keeps_release_draft(self):
        self.assertTrue(hasattr(self.release, "finish_release"), "recoverable GitHub release finalization is missing")
        with patch.object(self.release, "release_state", return_value={"isDraft": True, "databaseId": 123}), \
             patch.object(self.release, "run", side_effect=subprocess.CalledProcessError(1, "upload")) as run:
            with self.assertRaises(subprocess.CalledProcessError):
                self.release.finish_release("v1.0.0", "a" * 40, [Path("image.oci")], Path("notes.md"))
            self.assertEqual(run.call_count, 1)

    def test_completed_release_retry_verifies_assets_without_reupload(self):
        with tempfile.TemporaryDirectory() as directory:
            asset = Path(directory) / "image.oci"
            asset.write_bytes(b"tested image")
            digest = "sha256:" + hashlib.sha256(asset.read_bytes()).hexdigest()
            with patch.object(self.release, "release_state", return_value={"isDraft": False, "databaseId": 123}), \
                 patch.object(self.release, "run", return_value=json.dumps([{"name": asset.name, "digest": digest}])) as run:
                self.release.finish_release("v1.0.0", "a" * 40, [asset], Path("notes.md"))
                self.assertEqual(run.call_count, 1)
                self.assertEqual(run.call_args.args[:2], ("gh", "api"))

    def test_completed_release_with_conflicting_asset_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            asset = Path(directory) / "image.oci"
            asset.write_bytes(b"tested image")
            with patch.object(self.release, "release_state", return_value={"isDraft": False, "databaseId": 123}), \
                 patch.object(self.release, "run", return_value='[{"name":"image.oci","digest":"sha256:other"}]'):
                with self.assertRaisesRegex(RuntimeError, "published release asset differs"):
                    self.release.finish_release("v1.0.0", "a" * 40, [asset], Path("notes.md"))


if __name__ == "__main__":
    unittest.main()
