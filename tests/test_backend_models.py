"""main.py: settings migration, choosing and keeping a custom model, how the engine is started,
missing or unreadable models, and that a change waits for a running dictation."""
import asyncio
import json
import os
import unittest
from unittest import mock

import support


class FakeStream:
    async def readline(self):
        return b""


class FakeProc:
    def __init__(self, running=False):
        self.pid = 999999
        self.returncode = None if running else 0
        self.stdout = FakeStream()

    async def wait(self):
        return self.returncode


class BackendTest(unittest.TestCase):
    def setUp(self):
        self.dirs = support.TempDirs()
        self.addCleanup(self.dirs.cleanup)
        self.m = support.load_main(self.dirs)

    def write_settings(self, data):
        with open(os.path.join(self.dirs.settings, "settings.json"), "w", encoding="utf-8") as f:
            json.dump(data, f)

    def saved(self):
        with open(os.path.join(self.dirs.settings, "settings.json"), encoding="utf-8") as f:
            return json.load(f)

    def model(self, name, **kw):
        return support.write_fake_model(os.path.join(self.dirs.downloads, name), **kw)

    # --- settings ------------------------------------------------------------
    def test_settings_from_0_4_4_keep_bundled_model(self):
        self.write_settings({"enabled": True, "lang": "es", "send": True, "close_chat": True, "mute": True,
                             "indicator": True, "combo": ["R1", "R2"], "detailed_log": False})
        s = self.m.load_settings()
        self.assertEqual((s["model"], s["custom_model"]), ("bundled", ""))
        self.assertEqual((s["enabled"], s["lang"], s["send"], s["close_chat"]), (True, "es", True, True))

    def test_no_settings_file_means_bundled(self):
        self.assertEqual(self.m.load_settings()["model"], "bundled")

    def test_bad_model_settings_are_ignored(self):
        for bad in ({"model": "custom", "custom_model": "relative/model.bin"}, {"model": "custom"},
                    {"model": "magic", "custom_model": "/x.bin"}, {"model": "custom", "custom_model": 5}):
            self.write_settings(bad)
            self.assertEqual(self.m.load_settings()["model"], "bundled", bad)

    def test_choice_is_saved_and_survives_a_restart(self):
        path = self.model("ggml small q5 model.bin")
        p = self.m.Plugin()
        self.assertEqual(asyncio.run(p.set_model(path)), "ok")
        self.assertEqual((self.saved()["model"], self.saved()["custom_model"]), ("custom", path))
        p2 = self.m.Plugin()  # as after a Deck restart
        st = asyncio.run(p2.status())["model"]
        self.assertEqual((st["choice"], st["path"], st["error"]), ("custom", path, ""))
        self.assertIn("base", st["label"])
        self.assertEqual(asyncio.run(p2.set_model("bundled")), "ok")
        self.assertEqual((self.saved()["model"], self.saved()["custom_model"]), ("bundled", ""))
        self.assertEqual(asyncio.run(p2.status())["model"]["choice"], "bundled")

    # --- listing and choosing --------------------------------------------------
    def test_list_checks_contents_in_both_folders(self):
        self.model("ggml-base copy.bin")
        with open(os.path.join(self.dirs.downloads, "not a model.bin"), "wb") as f:
            f.write(os.urandom(2 << 20))
        with open(os.path.join(self.dirs.downloads, "llama.gguf"), "wb") as f:
            f.write(b"GGUF" + bytes(2 << 20))
        with open(os.path.join(self.dirs.downloads, "notes.txt"), "w") as f:
            f.write("hello")
        r = asyncio.run(self.m.Plugin().list_models())
        self.assertTrue(os.path.isdir(self.m.MODELS_DIR))  # created so the user can find it
        support.write_fake_model(os.path.join(self.m.MODELS_DIR, "ggml-tiny.en.bin"), n_vocab=51864, layers=4,
                                 state=384)
        r = asyncio.run(self.m.Plugin().list_models())
        self.assertEqual(sorted(x["file"] for x in r["models"]), ["ggml-base copy.bin", "ggml-tiny.en.bin"])
        self.assertEqual(sorted(x["file"] for x in r["other"]), ["llama.gguf", "not a model.bin"])
        self.assertTrue(all(x["error"] for x in r["other"]))
        self.assertEqual(r["folders"], [self.m.MODELS_DIR, self.dirs.downloads])

    def test_only_files_from_the_model_folders(self):
        elsewhere = os.path.join(self.dirs.root, "elsewhere")
        os.makedirs(elsewhere)
        path = support.write_fake_model(os.path.join(elsewhere, "ggml-base.bin"))
        p = self.m.Plugin()
        for bad in (path, "ggml-base.bin", os.path.join(self.dirs.downloads, "..", "elsewhere", "ggml-base.bin"), 7):
            self.assertEqual(asyncio.run(p.set_model(bad)), "Choose a model from the list.", bad)
        self.assertEqual(p.settings["model"], "bundled")

    def test_invalid_file_is_refused(self):
        bad = os.path.join(self.dirs.downloads, "ggml-large.bin")
        with open(bad, "wb") as f:
            f.write(os.urandom(2 << 20))
        r = asyncio.run(self.m.Plugin().set_model(bad))
        self.assertIn("can't be used", r)

    def test_english_only_model_and_language(self):
        en = self.model("ggml-base.en.bin", n_vocab=51864)
        p = self.m.Plugin()
        p.settings["lang"] = "es"
        self.assertIn("only English", asyncio.run(p.set_model(en)))
        self.assertEqual(p.settings["model"], "bundled")
        p.settings["lang"] = "en"
        self.assertEqual(asyncio.run(p.set_model(en)), "ok")
        self.assertIn("only English", asyncio.run(p.set_setting("lang", "auto")))
        self.assertEqual(p.settings["lang"], "en")

    # --- starting the engine ------------------------------------------------------
    def start(self, p):
        calls = []

        async def fake_exec(*args, **kw):
            calls.append((args, kw))
            return FakeProc()

        async def run():
            with mock.patch.object(self.m.asyncio, "create_subprocess_exec", fake_exec):
                await p._start()
                if p.reader is not None:
                    await p.reader
        asyncio.run(run())
        return calls

    def test_engine_gets_path_with_spaces_as_one_argument(self):
        path = self.model("my model (small) q5.bin")
        p = self.m.Plugin()
        asyncio.run(p.set_model(path))
        p.phase = "error"  # left over from an earlier failure: must not block a good start
        calls = self.start(p)
        self.assertEqual(len(calls), 1)
        args, kw = calls[0]
        self.assertEqual(args[args.index("--custom-model") + 1], path)
        self.assertNotIn("--model", args)
        self.assertEqual(args[0], self.m.SYSTEM_PYTHON)
        self.assertNotIn("shell", kw)

    def test_bundled_model_is_the_default_argument(self):
        bundled = os.path.join(self.dirs.data, "ggml-base.bin")
        support.write_fake_model(bundled)
        p = self.m.Plugin()
        with mock.patch.object(self.m, "MODEL_CANDIDATES", [bundled]):
            args = self.start(p)[0][0]
        self.assertEqual(args[args.index("--model") + 1], bundled)
        self.assertNotIn("--custom-model", args)

    def test_missing_model_is_not_replaced(self):
        path = self.model("ggml-small.bin")
        p = self.m.Plugin()
        asyncio.run(p.set_model(path))
        os.unlink(path)
        calls = self.start(p)
        self.assertEqual(calls, [])  # not started, and not with the bundled model either
        self.assertEqual(p.phase, "error")
        self.assertIn("file not found", p.error)
        self.assertIn("bundled", p.error)
        self.assertEqual(p.settings["model"], "custom")
        st = asyncio.run(p.status())["model"]
        self.assertIn("file not found", st["error"])

    @unittest.skipIf(os.geteuid() == 0, "root can read any file")
    def test_unreadable_model(self):
        path = self.model("ggml-small.bin")
        p = self.m.Plugin()
        asyncio.run(p.set_model(path))
        os.chmod(path, 0)
        self.assertEqual(self.start(p), [])
        self.assertIn("cannot be read", p.error)

    # --- never in the middle of a dictation ------------------------------------
    def test_change_waits_for_the_dictation(self):
        path = self.model("ggml-small.bin")
        p = self.m.Plugin()
        p.settings["enabled"] = True
        calls = []

        async def stop():
            calls.append("stop")
            p.restart_pending = False

        async def start():
            calls.append("start")

        async def run():
            p.proc, p.phase = FakeProc(running=True), "transcribing"
            with mock.patch.object(p, "_stop", stop), mock.patch.object(p, "_start", start):
                self.assertEqual(await p.set_model(path), "ok")
                self.assertEqual(calls, [])  # saved, but the engine keeps working on the dictation
                self.assertTrue(p.restart_pending)
                self.assertTrue((await p.status())["pending"])
                p._on_event({"event": "ready"})
                await p.restart_task
        asyncio.run(run())
        self.assertEqual(calls, ["stop", "start"])
        self.assertEqual(self.saved()["custom_model"], path)

    def test_change_while_idle_restarts_at_once(self):
        p = self.m.Plugin()
        p.settings["enabled"] = True
        calls = []

        async def run():
            p.proc, p.phase = FakeProc(running=True), "listening"

            async def stop():
                calls.append("stop")

            async def start():
                calls.append("start")
            with mock.patch.object(p, "_stop", stop), mock.patch.object(p, "_start", start):
                await p.set_setting("mute", False)
        asyncio.run(run())
        self.assertEqual(calls, ["stop", "start"])


if __name__ == "__main__":
    unittest.main()
