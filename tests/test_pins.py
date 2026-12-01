"""whisper-cli's expected SHA-256 (pinned, or recorded by the build that made it, as in the Decky
store ZIP), and the pinned values that must agree: main.py, the engine, tools/build_zip.py and
package.json's remote_binary (the speech model Decky downloads for the store version)."""
import json
import os
import unittest
from unittest import mock

import support

GOOD = "ab" * 32


class WhisperHashTest(unittest.TestCase):
    def setUp(self):
        self.dirs = support.TempDirs()
        self.addCleanup(self.dirs.cleanup)
        self.m = support.load_main(self.dirs)
        self.e = support.load_engine()
        self.whisper = os.path.join(self.dirs.root, "whisper-cli")

    def write(self, text):
        with open(self.whisper + ".sha256", "w", encoding="utf-8") as f:
            f.write(text)

    def expected(self):
        """What main.py and the engine each expect."""
        with mock.patch.object(self.m, "WHISPER_SHA256_FILE", self.whisper + ".sha256"):
            backend = self.m.whisper_sha256()[0]
        return backend, self.e.expected_sha256(self.whisper, "whisper-cli")

    def test_without_the_file_the_pin_is_used(self):
        pin = self.m.PINNED_SHA256["whisper-cli"]
        self.assertEqual(self.expected(), (pin, pin))

    def test_the_hash_recorded_by_the_build_is_used(self):
        self.write(f"{GOOD}  whisper-cli\n")  # as sha256sum writes it
        self.assertEqual(self.expected(), (GOOD, GOOD))

    def test_a_bad_file_counts_as_missing(self):
        pin = self.m.PINNED_SHA256["whisper-cli"]
        for text in ("", "\n", "not a hash\n", "AB" * 32, "ab" * 31, "ab" * 33, "\xff"):
            self.write(text)
            self.assertEqual(self.expected(), (pin, pin), repr(text))

    def test_the_models_always_use_their_pins(self):
        model = os.path.join(self.dirs.root, "ggml-base.bin")
        with open(model + ".sha256", "w") as f:
            f.write(GOOD)
        self.assertEqual(self.e.expected_sha256(model, "ggml-base.bin"), self.e.PINNED_SHA256["ggml-base.bin"])


class PinsAgreeTest(unittest.TestCase):
    def test_all_copies_agree(self):
        dirs = support.TempDirs()
        self.addCleanup(dirs.cleanup)
        m = support.load_main(dirs)
        e = support.load_engine()
        build_zip = support.load_module(os.path.join(support.PLUGIN, "tools", "build_zip.py"))
        self.assertEqual(m.PINNED_SHA256, e.PINNED_SHA256)
        self.assertEqual(m.PINNED_SHA256, build_zip.PINS)
        with open(os.path.join(support.PLUGIN, "package.json"), encoding="utf-8") as f:
            pkg = json.load(f)
        (remote,) = pkg["remote_binary"]
        self.assertEqual(remote["name"], "ggml-base.bin")
        self.assertEqual(remote["sha256hash"], m.PINNED_SHA256["ggml-base.bin"])
        self.assertTrue(build_zip.MODEL_URL.fullmatch(remote["url"]), remote["url"])
        self.assertNotIn("remote_binary_bundling", pkg)
        # Decky puts remote binaries in bin/, where the plugin looks for the bundled model.
        self.assertEqual(m.MODEL_CANDIDATES, [os.path.join(m.PLUGIN_DIR, "bin", "ggml-base.bin")])
        self.assertEqual(os.path.dirname(m.VAD_MODEL), os.path.dirname(m.WHISPER))


if __name__ == "__main__":
    unittest.main()
