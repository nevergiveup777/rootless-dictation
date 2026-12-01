#!/usr/bin/env python3
"""Package Rootless Dictation as a ZIP for Decky's "Install Plugin from ZIP" (the GitHub release).

    python3 -I tools/build_zip.py              test build: "Detailed log" switch shown, on by default
    python3 -I tools/build_zip.py --release    release build: switch hidden, only errors logged
    (after: corepack pnpm@9.15.9 run build, and bash stt/build_whisper.sh)

The ZIP has the same layout as the one the Decky store builds from this repository (Decky CLI):
the top-level files, dist/, the contents of defaults/ at the top, and bin/. The difference: the
store builds bin/whisper-cli itself (backend/) and Decky's installer downloads the speech model
(package.json "remote_binary"), while this ZIP already contains both. So the package.json in this
ZIP has no "remote_binary", and Decky downloads nothing when it is installed. Both ZIPs have
bin/whisper-cli.sha256 (here: the pinned value), because Decky unpacks an update over the old
plugin folder and keeps files the new ZIP doesn't replace.

Standard library only. Refuses to run as root. Before packaging it checks that:
- plugin.json does not ask for root;
- package.json's "remote_binary" is only the pinned speech model, at a fixed Hugging Face
  revision with the same SHA-256 as below (Decky checks it after downloading; the plugin folder
  is writable by everyone only while Decky installs, then Decky sets it back to 755);
- the pinned SHA-256 values in main.py and the engine match the ones here;
- the only top-level Python file is main.py (the store's build ships every top-level *.py);
- the built panel is newer than its source and avoids Decky's installer, tab-scripting, network
  and eval APIs;
- the Python code does not call sudo, pkexec, polkit, systemctl, chmod/chown, setuid, udev or
  Decky's local server;
- whisper-cli matches its pinned SHA-256 and is not setuid/setgid;
- the voice detection and speech models match their pinned SHA-256.
(A custom speech model the user chooses on the Deck is never in the ZIP: the plugin only reads it
from the user's own folders, engine/model_check.py.)
Writes out/RootlessDictation-<version>.zip (release) or -<version>-test.zip, and its .sha256. The
build channel goes into the ZIP as build.json; it is not a file in the repo.
"""
import glob
import hashlib
import json
import os
import re
import stat
import sys
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FOLDER = "RootlessDictation"
WHISPER_SRC = os.path.join(ROOT, "stt", "out", "whisper-cli")  # built by stt/build_whisper.sh
WHISPER_SHA256 = "6c103454282e88030f1dea81a071d5813fd7479790b9eaefce554f8db92d2f40"
# Silero VAD v6.2.0 in ggml format: the copy in the pinned whisper.cpp source tree
# (models/for-tests-silero-v6.2.0-ggml.bin, copied by stt/build_whisper.sh), identical to
# ggml-org/whisper-vad on Hugging Face.
VAD_SRC = os.path.join(ROOT, "stt", "out", "ggml-silero-v6.2.0.bin")
VAD_SHA256 = "2aa269b785eeb53a82983a20501ddf7c1d9c48e33ab63a41391ac6c9f7fb6987"
# OpenAI Whisper "base" in ggml format, as downloaded by whisper.cpp's models/download-ggml-model.sh.
MODEL_SRC = os.path.join(ROOT, "stt", "models", "ggml-base.bin")
MODEL_SHA256 = "60ed5bc3dd14eea856493d334349b405782ddcaf0028d4b5df4088345fba2efe"
MODEL_URL = re.compile(r"https://huggingface\.co/ggerganov/whisper\.cpp/resolve/[0-9a-f]{40}/ggml-base\.bin")
PINS = {"whisper-cli": WHISPER_SHA256, "ggml-base.bin": MODEL_SHA256, "ggml-silero-v6.2.0.bin": VAD_SHA256}

TOP_FILES = ["plugin.json", "main.py", "dist/index.js", "LICENSE", "README.md"]  # package.json: see main()
FORBIDDEN_PY = re.compile(r"\b(sudo|pkexec|polkit|systemctl|chmod|chown|setuid|setgid|seteuid|udevadm|"
                          r"install_plugin|1337)\b|/etc/udev|os\.chmod|os\.chown")
FORBIDDEN_JS = re.compile(r"install_plugin|executeInTab|execute_in_tab|fetchNoCors|injectCssIntoTab|"
                          r"openFilePicker|\beval\(|new Function|XMLHttpRequest|WebSocket\(|\bfetch\(|1337")


def fail(msg):
    sys.exit(f"BUILD STOPPED: {msg}")


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def defaults_files():
    """(source path, path in the ZIP) for everything in defaults/, which goes to the top of the ZIP."""
    base = os.path.join(ROOT, "defaults")
    out = []
    for dirpath, dirnames, filenames in os.walk(base):
        dirnames[:] = sorted(d for d in dirnames if d != "__pycache__")
        for name in sorted(filenames):
            src = os.path.join(dirpath, name)
            out.append((src, os.path.relpath(src, base)))
    return out


def code_lines(path):
    """Lines of Python code with comments and docstring-only lines removed (rough but conservative)."""
    out, in_doc = [], False
    for n, line in enumerate(open(path, encoding="utf-8"), 1):
        s = line.strip()
        if s.count('"""') == 1:
            in_doc = not in_doc
            continue
        if in_doc or s.startswith("#") or (s.startswith('"""') and s.endswith('"""')):
            continue
        out.append((n, line.split(" #")[0]))
    return out


def pinned_in(path):
    """The PINNED_SHA256 values written in a Python file."""
    text = open(path, encoding="utf-8").read()
    block = re.search(r"PINNED_SHA256 = \{(.*?)\}", text, re.S)
    return dict(re.findall(r'"([^"]+)": "([0-9a-f]{64})"', block.group(1))) if block else {}


def audit():
    pj = json.load(open(os.path.join(ROOT, "plugin.json")))
    if "root" in pj.get("flags", []) or "_root" in pj.get("flags", []):
        fail('plugin.json asks for root ("flags")')
    pkg = json.load(open(os.path.join(ROOT, "package.json")))
    remote = pkg.get("remote_binary")
    if not (isinstance(remote, list) and len(remote) == 1 and remote[0].get("name") == "ggml-base.bin"
            and remote[0].get("sha256hash") == MODEL_SHA256 and MODEL_URL.fullmatch(remote[0].get("url", ""))):
        fail('package.json "remote_binary" must be only ggml-base.bin, at a fixed Hugging Face revision, '
             "with its pinned SHA-256")
    if "remote_binary_bundling" in pkg:
        fail('package.json has "remote_binary_bundling"')
    if pkg.get("version") != pj.get("version", pkg.get("version")):
        fail("plugin.json and package.json versions differ")
    for rel in ("main.py", "defaults/engine/ptt_pipeline.py"):
        if pinned_in(os.path.join(ROOT, rel)) != PINS:
            fail(f"the PINNED_SHA256 values in {rel} differ from the ones in tools/build_zip.py")
    top_py = sorted(os.path.basename(p) for p in glob.glob(os.path.join(ROOT, "*.py")))
    if top_py != ["main.py"]:
        fail(f"top-level Python files other than main.py would be shipped by the store build: {top_py}")
    dist, src = os.path.join(ROOT, "dist", "index.js"), os.path.join(ROOT, "src", "index.tsx")
    if not os.path.isfile(dist) or os.path.getmtime(dist) < os.path.getmtime(src):
        fail("dist/index.js is missing or older than src/index.tsx: run the build first")
    js = open(dist, encoding="utf-8").read()
    if FORBIDDEN_JS.search(js):
        fail(f"dist/index.js uses a forbidden API: {FORBIDDEN_JS.search(js).group(0)}")
    py_files = [os.path.join(ROOT, "main.py")] + [s for s, _ in defaults_files() if s.endswith(".py")]
    for path in py_files:
        for n, line in code_lines(path):
            m = FORBIDDEN_PY.search(line)
            if m:
                fail(f"{os.path.relpath(path, ROOT)}:{n} uses a forbidden call: {m.group(0)}")
    if not os.path.isfile(WHISPER_SRC):
        fail(f"whisper-cli not found at {WHISPER_SRC}")
    if sha256(WHISPER_SRC) != WHISPER_SHA256:
        fail("whisper-cli does not match its pinned SHA-256")
    if os.stat(WHISPER_SRC).st_mode & (stat.S_ISUID | stat.S_ISGID):
        fail("whisper-cli has a setuid/setgid bit")
    if not os.path.isfile(VAD_SRC) or sha256(VAD_SRC) != VAD_SHA256:
        fail(f"voice detection model missing or not matching its pinned SHA-256: {VAD_SRC}")
    if not os.path.isfile(MODEL_SRC) or sha256(MODEL_SRC) != MODEL_SHA256:
        fail(f"speech model missing or not matching its pinned SHA-256: {MODEL_SRC}")
    print(f"audit OK: flags {pj.get('flags')}, remote_binary only the pinned speech model, pins agree, "
          f"panel and {len(py_files)} Python files clean, whisper-cli and both models pinned, "
          "whisper-cli not setuid")
    return pkg


def add_bytes(z, data, arc, mode):
    info = zipfile.ZipInfo(f"{FOLDER}/{arc}", date_time=(2026, 1, 1, 0, 0, 0))
    info.create_system = 3  # Unix, so the mode bits below are kept
    info.external_attr = (stat.S_IFREG | mode) << 16
    info.compress_type = zipfile.ZIP_DEFLATED
    z.writestr(info, data)


def add(z, src, arc, mode):
    with open(src, "rb") as f:
        add_bytes(z, f.read(), arc, mode)


def main():
    if os.geteuid() == 0:
        sys.exit("Refusing to run as root.")
    args = sys.argv[1:]
    if args not in ([], ["--release"]):
        sys.exit("usage: python3 -I tools/build_zip.py [--release]")
    channel = "release" if args else "dev"
    pkg = audit()
    version = pkg["version"]
    # The model is in this ZIP already, so Decky must not download anything for it.
    zip_pkg = {k: v for k, v in pkg.items() if k != "remote_binary"}
    out = os.path.join(ROOT, "out", f"{FOLDER}-{version}{'' if channel == 'release' else '-test'}.zip")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with zipfile.ZipFile(out, "w") as z:
        for rel in TOP_FILES:
            add(z, os.path.join(ROOT, rel), rel, 0o644)
        add_bytes(z, (json.dumps(zip_pkg, indent=2) + "\n").encode(), "package.json", 0o644)
        for src, arc in defaults_files():
            add(z, src, arc, 0o644)
        add(z, WHISPER_SRC, "bin/whisper-cli", 0o755)
        # Like the store ZIP. Decky unpacks a new version over the old folder without deleting it,
        # so a whisper-cli.sha256 left by an earlier store install must be replaced.
        add_bytes(z, f"{WHISPER_SHA256}  whisper-cli\n".encode(), "bin/whisper-cli.sha256", 0o644)
        add(z, VAD_SRC, "bin/ggml-silero-v6.2.0.bin", 0o644)
        add(z, MODEL_SRC, "bin/ggml-base.bin", 0o644)
        add_bytes(z, json.dumps({"channel": channel}).encode() + b"\n", "build.json", 0o644)
    with zipfile.ZipFile(out) as z:
        if "remote_binary" in json.loads(z.read(f"{FOLDER}/package.json")):
            fail("the ZIP's package.json still has remote_binary")
        if z.read(f"{FOLDER}/bin/whisper-cli.sha256").split()[0].decode() != sha256(WHISPER_SRC):
            fail("the ZIP's bin/whisper-cli.sha256 does not match whisper-cli")
        for info in z.infolist():
            print(f"  {info.file_size:9d}  {stat.filemode(info.external_attr >> 16)}  {info.filename}")
    digest = sha256(out)
    with open(out + ".sha256", "w") as f:
        f.write(f"{digest}  {os.path.basename(out)}\n")
    print(f"wrote {out} ({channel} build)\nsha256 {digest}")


if __name__ == "__main__":
    main()
