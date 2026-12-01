"""Helpers for the tests: fake whisper.cpp models, fake programs, and loading main.py or the
engine with their folders pointed at a temporary directory (whose names contain spaces).
Standard library only. Run all tests with:  python3 -I -m unittest discover -s tests -v"""
import array
import importlib.util
import math
import os
import struct
import sys
import tempfile
import wave

PLUGIN = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ENGINE_DIR = os.path.join(PLUGIN, "defaults", "engine")


def write_fake_model(path, n_vocab=51865, layers=6, state=512, ftype=1, cut=0, extra=b""):
    """A small file in whisper.cpp's model format (header, mel filters, vocabulary, tensors).
    `cut` drops that many bytes from the end, like an unfinished download."""
    n_mels = 80
    hp = [n_vocab, 1500, state, 8, layers, 448, state, 8, layers, n_mels, ftype]
    out = bytearray(struct.pack("<I11i", 0x67676D6C, *hp))
    out += struct.pack("<ii", n_mels, 201) + bytes(n_mels * 201 * 4)
    tokens = [b"a", b"bc", b""]
    out += struct.pack("<i", len(tokens))
    for t in tokens:
        out += struct.pack("<I", len(t)) + t
    tensors = [("encoder.conv1.weight", 1, (3, 80, state)),
               ("decoder.token_embedding.weight", 0, (state, 600)),
               ("decoder.ln.weight", 8, (state,))]
    for name, ttype, dims in tensors:
        nb = name.encode()
        count = 1
        for d in dims:
            count *= d
        nbytes = {0: count * 4, 1: count * 2, 8: count // 32 * 34}[ttype]
        out += struct.pack("<iii", len(dims), len(nb), ttype) + struct.pack(f"<{len(dims)}i", *dims) + nb
        out += bytes(nbytes)
    out += extra
    if cut:
        del out[-cut:]
    with open(path, "wb") as f:
        f.write(out)
    return path


def write_program(path, body):
    """An executable Python script (used as a fake whisper-cli or xtest_type.py)."""
    with open(path, "w", encoding="utf-8") as f:
        f.write(f"#!{sys.executable}\n{body}")
    os.chmod(path, 0o755)
    return path


def write_loud_wav(path, seconds=1.0):
    rate = 16000
    samples = array.array("h", (int(16000 * math.sin(2 * math.pi * 440 * i / rate)) for i in range(int(rate * seconds))))
    with wave.open(path, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(samples.tobytes())
    return path


class TempDirs:
    """A temporary home, settings, data and plugin folder, all with spaces in their names."""

    def __init__(self):
        self._tmp = tempfile.TemporaryDirectory(prefix="rootless dictation test ")
        root = self._tmp.name
        self.root = root
        self.home = os.path.join(root, "home dir")
        self.settings = os.path.join(root, "settings dir")
        self.data = os.path.join(root, "data dir")
        self.downloads = os.path.join(self.home, "Downloads")
        # The plugin folder as installed on the Deck: defaults/engine is at the top there.
        self.plugin = os.path.join(root, "plugin dir")
        for d in (self.home, self.settings, self.data, self.downloads, self.plugin):
            os.makedirs(d)
        os.symlink(ENGINE_DIR, os.path.join(self.plugin, "engine"))

    def cleanup(self):
        for dirpath, dirnames, filenames in os.walk(self.root):
            for name in dirnames + filenames:  # undo chmod 000 from tests so cleanup works
                try:
                    os.chmod(os.path.join(dirpath, name), 0o700, follow_symlinks=False)
                except (OSError, NotImplementedError):
                    pass
        self._tmp.cleanup()


_count = 0


def load_module(path, env=None):
    """Import a file as a fresh module, with `env` set in os.environ while it loads."""
    global _count
    _count += 1
    saved = {k: os.environ.get(k) for k in (env or {})}
    os.environ.update(env or {})
    try:
        spec = importlib.util.spec_from_file_location(f"rd_test_{_count}", path)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
    finally:
        for k, v in saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
    return mod


def load_main(dirs):
    for k in ("DECKY_PLUGIN_DIR", "DECKY_PLUGIN_LOG_DIR", "DECKY_HOME"):
        os.environ.pop(k, None)
    return load_module(os.path.join(PLUGIN, "main.py"), {
        "DECKY_PLUGIN_DIR": dirs.plugin,
        "DECKY_USER_HOME": dirs.home,
        "DECKY_PLUGIN_SETTINGS_DIR": dirs.settings,
        "DECKY_PLUGIN_RUNTIME_DIR": dirs.data,
    })


def load_engine():
    return load_module(os.path.join(ENGINE_DIR, "ptt_pipeline.py"))


def load_model_check():
    return load_module(os.path.join(ENGINE_DIR, "model_check.py"))
