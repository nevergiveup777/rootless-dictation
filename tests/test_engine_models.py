"""engine/ptt_pipeline.py: checksum pins for the bundled files, custom models, and failed
speech-to-text. whisper-cli and the typing helper are replaced by small fake programs."""
import argparse
import contextlib
import hashlib
import io
import json
import os
import unittest
from unittest import mock

import support

FAKE_WHISPER = """import json, os, sys
argv = sys.argv[1:]
with open(os.environ.get("ARGV_LOG", os.path.join(os.path.dirname(sys.argv[0]), "argv.json")), "w") as f:
    json.dump(argv, f)
mode = open(os.path.join(os.path.dirname(sys.argv[0]), "mode")).read().strip()
if mode == "load-fails":
    sys.stderr.write("whisper_model_load: ERROR not all tensors loaded\\nerror: failed to initialize whisper context\\n")
    sys.exit(3)
if mode == "other-error":
    sys.stderr.write("error: failed to read audio file\\n")
    sys.exit(2)
print("Hello there.")
"""
FAKE_TYPER = """print("DRY RUN: would paste")\n"""


def sha(path):
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


class EngineTest(unittest.TestCase):
    def setUp(self):
        self.dirs = support.TempDirs()
        self.addCleanup(self.dirs.cleanup)
        self.e = support.load_engine()
        self.bin = os.path.join(self.dirs.root, "fake bin")
        os.makedirs(self.bin)
        self.whisper = support.write_program(os.path.join(self.bin, "whisper-cli"), FAKE_WHISPER)
        support.write_program(os.path.join(self.bin, "xtest_type.py"), FAKE_TYPER)
        self.set_mode("ok")
        self.runtime = os.path.join(self.dirs.root, "run user")
        os.makedirs(self.runtime, mode=0o700)
        # Pin the fake whisper-cli the way the real one is pinned.
        self.pins = dict(self.e.PINNED_SHA256, **{"whisper-cli": sha(self.whisper)})

    def set_mode(self, mode):
        with open(os.path.join(self.bin, "mode"), "w") as f:
            f.write(mode)

    def pipeline(self, model=None, custom=None, lang="en"):
        args = argparse.Namespace(whisper=self.whisper, model=model, custom_model=custom, vad_model=None, lang=lang,
                                  threads=1, send=False, close_chat=False, dry_run=True, expect_app="game",
                                  state_dir=self.runtime, indicator=False, mute=False, seconds=0,
                                  combo_list=["R1", "R2"])
        p = self.e.Pipeline(args)
        p.runtime = self.runtime
        p.wav = os.path.join(self.runtime, "rootless-dictation", "ptt-last.wav")
        return p

    def run_quiet(self, fn, *a):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), mock.patch.dict(self.e.PINNED_SHA256, self.pins), \
                mock.patch.object(self.e, "HERE", self.bin):
            result = fn(*a)
        lines = out.getvalue().splitlines()
        events = [json.loads(l[3:]) for l in lines if l.startswith("@@ ")]
        return result, lines, events

    def model(self, name, **kw):
        return support.write_fake_model(os.path.join(self.dirs.downloads, name), **kw)

    # --- checksums -------------------------------------------------------------
    def test_bundled_model_must_match_its_pin(self):
        p = self.pipeline(model=self.model("ggml-base.bin"))
        ok, lines, events = self.run_quiet(p.preflight)
        self.assertFalse(ok)
        self.assertIn("ggml-base.bin does not match its expected SHA-256", events[-1]["message"])

    def test_bundled_model_with_the_right_checksum_passes(self):
        path = self.model("ggml-base.bin")
        self.pins["ggml-base.bin"] = sha(path)
        ok, lines, _ = self.run_quiet(self.pipeline(model=path).preflight)
        self.assertTrue(ok)
        self.assertTrue(any("ggml-base.bin sha256 matches" in l for l in lines))

    def test_whisper_cli_is_still_pinned_with_a_custom_model(self):
        self.pins["whisper-cli"] = "0" * 64
        ok, _, events = self.run_quiet(self.pipeline(custom=self.model("my model.bin")).preflight)
        self.assertFalse(ok)
        self.assertIn("whisper-cli does not match", events[-1]["message"])

    def test_whisper_cli_hash_recorded_by_its_build(self):
        # The Decky store builds whisper-cli itself and writes whisper-cli.sha256 next to it.
        self.pins["whisper-cli"] = "0" * 64
        with open(self.whisper + ".sha256", "w") as f:
            f.write(f"{sha(self.whisper)}  whisper-cli\n")
        ok, _, _ = self.run_quiet(self.pipeline(custom=self.model("my model.bin")).preflight)
        self.assertTrue(ok)
        with open(self.whisper + ".sha256", "w") as f:
            f.write("1" * 64 + "  whisper-cli\n")
        ok, _, events = self.run_quiet(self.pipeline(custom=self.model("my model.bin")).preflight)
        self.assertFalse(ok)
        self.assertIn("whisper-cli does not match", events[-1]["message"])

    def test_custom_model_needs_no_checksum(self):
        path = self.model("ggml small model.bin")
        ok, lines, _ = self.run_quiet(self.pipeline(custom=path).preflight)
        self.assertTrue(ok)
        self.assertFalse(any("ggml-base.bin" in l for l in lines))
        self.assertTrue(any("structure checked, not pinned" in l for l in lines))

    def test_custom_model_that_is_not_a_model(self):
        bad = os.path.join(self.dirs.downloads, "ggml-base.bin")
        with open(bad, "wb") as f:
            f.write(os.urandom(2 << 20))
        ok, _, events = self.run_quiet(self.pipeline(custom=bad).preflight)
        self.assertFalse(ok)
        self.assertIn("not a whisper.cpp speech model", events[-1]["message"])
        self.assertIn("bundled model", events[-1]["message"])

    def test_english_only_model_refuses_spanish(self):
        en = self.model("ggml-base.en.bin", n_vocab=51864)
        ok, _, events = self.run_quiet(self.pipeline(custom=en, lang="es").preflight)
        self.assertFalse(ok)
        self.assertIn("only English", events[-1]["message"])
        ok, _, _ = self.run_quiet(self.pipeline(custom=en, lang="en").preflight)
        self.assertTrue(ok)

    # --- transcribing ------------------------------------------------------------
    def transcribe(self, p):
        wav = support.write_loud_wav(os.path.join(self.dirs.root, "spoken words.wav"))
        return self.run_quiet(p.process, wav)

    def test_path_with_spaces_reaches_whisper_as_one_argument(self):
        path = self.model("my model (small) q5.bin")
        p = self.pipeline(custom=path)
        self.run_quiet(p.preflight)
        _, _, events = self.transcribe(p)
        with open(os.path.join(self.bin, "argv.json")) as f:
            argv = json.load(f)
        self.assertEqual(argv[argv.index("-m") + 1], path)
        self.assertEqual(events[-1]["event"], "result")
        self.assertEqual(events[-1]["text"], "Hello there.")

    def test_custom_model_that_whisper_cannot_load_stops_the_engine(self):
        p = self.pipeline(custom=self.model("broken weights.bin"))
        self.run_quiet(p.preflight)
        self.set_mode("load-fails")
        _, _, events = self.transcribe(p)
        self.assertEqual(events[-1]["event"], "error")
        self.assertIn("could not load the custom speech model broken weights.bin", events[-1]["message"])
        self.assertIn("bundled model", events[-1]["message"])
        self.assertTrue(p.fatal)

    def test_other_failure_skips_only_this_dictation(self):
        p = self.pipeline(custom=self.model("ggml-small.bin"))
        self.run_quiet(p.preflight)
        self.set_mode("other-error")
        _, _, events = self.transcribe(p)
        self.assertEqual(events[-1], {"event": "skipped", "reason": "Speech-to-text failed (exit 2)", "quiet": False})
        self.assertFalse(p.fatal)

    def test_model_removed_after_start(self):
        path = self.model("ggml-small.bin")
        p = self.pipeline(custom=path)
        self.run_quiet(p.preflight)
        os.unlink(path)
        _, _, events = self.transcribe(p)
        self.assertEqual(events[-1]["event"], "error")
        self.assertIn("gone", events[-1]["message"])
        self.assertTrue(p.fatal)

    def test_command_line_needs_exactly_one_model(self):
        for argv in (["--whisper", "w"], ["--whisper", "w", "--model", "a", "--custom-model", "b"]):
            with mock.patch("sys.argv", ["ptt_pipeline.py", *argv]), \
                    contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as cm:
                self.e.main()
            self.assertIn("one of --model or --custom-model", str(cm.exception))


if __name__ == "__main__":
    unittest.main()
