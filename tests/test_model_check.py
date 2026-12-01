"""engine/model_check.py: a file is accepted by its contents, never by its name."""
import os
import unittest

import support

mc = support.load_model_check()
REAL_MODELS = os.path.join(support.PLUGIN, "stt", "models")  # git-ignored; present on the build PC


class ModelCheckTest(unittest.TestCase):
    def setUp(self):
        self.dirs = support.TempDirs()
        self.addCleanup(self.dirs.cleanup)

    def path(self, name):
        return os.path.join(self.dirs.downloads, name)

    def test_multilingual_and_english_only(self):
        multi = mc.inspect(support.write_fake_model(self.path("ggml base copy.bin")))
        self.assertFalse(multi["english_only"])
        self.assertEqual(multi["size"], "base")
        english = mc.inspect(support.write_fake_model(self.path("ggml-small.en.bin"), n_vocab=51864,
                                                      layers=12, state=768))
        self.assertTrue(english["english_only"])
        self.assertIn("small.en", english["label"])

    def test_extension_is_not_proof(self):
        with open(self.path("ggml-medium.bin"), "wb") as f:
            f.write(os.urandom(2 << 20))
        with self.assertRaisesRegex(mc.ModelError, "not a whisper.cpp speech model"):
            mc.inspect(self.path("ggml-medium.bin"))

    def test_gguf_is_named(self):
        with open(self.path("llm.gguf"), "wb") as f:
            f.write(b"GGUF" + bytes(2 << 20))
        with self.assertRaisesRegex(mc.ModelError, "GGUF"):
            mc.inspect(self.path("llm.gguf"))

    def test_incomplete_download(self):
        support.write_fake_model(self.path("ggml-base.bin"), cut=1000)
        with self.assertRaisesRegex(mc.ModelError, "incomplete"):
            mc.inspect(self.path("ggml-base.bin"))

    def test_trailing_garbage(self):
        support.write_fake_model(self.path("ggml-base.bin"), extra=b"\x07" * 64)
        with self.assertRaises(mc.ModelError):
            mc.inspect(self.path("ggml-base.bin"))

    def test_missing_and_folder(self):
        with self.assertRaisesRegex(mc.ModelError, "not found"):
            mc.inspect(self.path("gone model.bin"))
        with self.assertRaisesRegex(mc.ModelError, "not a regular file"):
            mc.inspect(self.dirs.downloads)

    @unittest.skipIf(os.geteuid() == 0, "root can read any file")
    def test_unreadable(self):
        p = support.write_fake_model(self.path("locked model.bin"))
        os.chmod(p, 0)
        with self.assertRaisesRegex(mc.ModelError, "cannot be read"):
            mc.inspect(p)

    def test_unknown_number_format(self):
        support.write_fake_model(self.path("odd.bin"), ftype=4)  # Q4_1_SOME_F16: whisper.cpp refuses it too
        with self.assertRaisesRegex(mc.ModelError, "number format"):
            mc.inspect(self.path("odd.bin"))

    @unittest.skipUnless(os.path.isdir(REAL_MODELS), "real models only on the build PC")
    def test_real_files(self):
        base = os.path.join(REAL_MODELS, "ggml-base.bin")
        if os.path.isfile(base):
            self.assertEqual(mc.inspect(base)["label"], "base, f16, 141 MB, multilingual")
        en = os.path.join(REAL_MODELS, "ggml-base.en.bin")
        if os.path.isfile(en):
            self.assertTrue(mc.inspect(en)["english_only"])
        vad = os.path.join(REAL_MODELS, "ggml-silero-v6.2.0.bin")
        if os.path.isfile(vad):
            with self.assertRaisesRegex(mc.ModelError, "voice detection"):
                mc.inspect(vad)


if __name__ == "__main__":
    unittest.main()
