![Rootless Dictation: speak, release, it's in the chat. No root, offline, Decky plugin.](assets/banner.png)

# Rootless Dictation

Hold a button combo on your Steam Deck, speak, release: your words are typed into the game's chat.

- **No root.** `plugin.json` has `"flags": []`, so Decky runs the plugin as your normal user. It never uses sudo and never changes device permissions.
- **Offline speech recognition** with whisper.cpp. Your voice never leaves the Deck. Each recording is kept only in memory and deleted right after it is turned into text, and the log never contains what you said.
- **No self-updater, no telemetry.** The plugin never uses the internet. The GitHub ZIP contains everything, including the speech models (about 140 MB). Once the plugin is in the Decky store: there, Decky's installer downloads the speech model once during install, from whisper.cpp's Hugging Face page, and checks its SHA-256.
- **Optional: your own speech model.** Bigger or smaller whisper.cpp models work too, if you put the file on your Deck yourself. See [Use your own speech model](#use-your-own-speech-model-optional).
- English and Español. Small and readable on purpose.

Made for World of Warcraft's chat. It is tested with WoW retail and WoW Forever on a Steam Deck OLED.

Independent project, MIT licensed. Not affiliated with or endorsed by Decktation, Valve, Blizzard or the Decky Loader team. See [`THIRD_PARTY_NOTICES.md`](defaults/THIRD_PARTY_NOTICES.md).

## Screenshots

| The panel | Self-test | In the game |
| --- | --- | --- |
| ![The Rootless Dictation panel in the Quick Access Menu, with Listen for R1+R2 switched on](assets/screenshots/panel.jpg) | ![The Self-test: runs without root, speech engine and speech model checks are green](assets/screenshots/self-test.jpg) | ![World of Warcraft: "hello there" was spoken and typed into the chat](assets/screenshots/wow-chat.jpg) |

## Install

You need a Steam Deck with [Decky Loader](https://github.com/SteamDeckHomebrew/decky-loader). Rootless Dictation is not in the Decky store, so you install it yourself:

1. In Gaming Mode, open Decky in the Quick Access Menu, then its settings (the gear). Under **General**, turn on **Developer mode**.
2. Open **Developer**. Under **Third-Party Plugins**, choose **Install Plugin from URL**, type this link and press **Install**:

   ```
   https://github.com/nevergiveup777/rootless-dictation/releases/latest/download/rootlessdictation.zip
   ```

   It always gets the newest version. A typo does no harm: nothing is installed, so check the link and try again.
3. Open **Rootless Dictation** in the Quick Access Menu and run the **Self-test**. Every line should be green.

Or with the ZIP file: in Desktop Mode, download `RootlessDictation-<version>.zip` from the [latest release](https://github.com/nevergiveup777/rootless-dictation/releases/latest). Take that file, not the "Source code" archives: those are not the plugin. Then in Gaming Mode, open Decky's settings, then **Developer**, choose **Install Plugin from ZIP File** and pick the ZIP.

To update, install again the same way. It replaces the old version and keeps your settings. To remove the plugin, uninstall it from Decky's settings, on the **Plugins** page.

## How to use

1. Open the plugin and switch on **Listen for R1+R2**. Close the menu and go back to the game.
2. Hold **R1+R2**. A microphone symbol appears at the top of the screen: **grey** means wait, **red** means talk now. The game sound also goes quiet.
3. After your last word, keep holding for about a second, then release. Moving dots mean it is working; a green check means your text is in the chat.
4. Start with a channel word to choose the chat, for example **"party …"** or **"grupo …"** becomes `/p …`. Without one, the text goes to the chat channel that is open. Each language has its own words:

| Chat | English | Español | Typed |
| --- | --- | --- | --- |
| Party | party | grupo | `/p` |
| Raid | raid | banda | `/raid` |
| Guild | guild | hermandad | `/g` |
| Officers | officer | oficial | `/o` |
| Say (nearby) | say | di, decir | `/s` |
| Yell | yell | grita, gritar | `/y` |
| Instance | instance | instancia | `/i` |
| Reply to the last whisper | reply | responde, responder | `/r` |
| Whisper a player | whisper *Name* … | susurra *Nombre* … | `/w Name …` |

**Whisper** takes the next word as the player's name ("whisper to *Name*" and "susurra a *Nombre*" also work). The speech engine often gets fantasy names wrong; then the game answers that no such player is online. This is a limit of speech recognition. **Reply** needs no name, so it is the reliable way to answer a whisper.

The channel word only counts as the first word, so a normal sentence that starts with one of them goes to that chat: "Say that again" becomes `/s that again`, and "Di el oro…" ("I gave the gold…") becomes `/s el oro…`.

**Choose your language** instead of Auto. In English and Español, the speech engine is told the channel words in advance, so it recognises them more often. Auto can't do this because it doesn't know the language in advance. It is also slower, and it sometimes guesses the wrong language.

**Background noise is ignored.** A small voice detection model (Silero VAD, included) checks for speech first. If you hold the buttons without speaking, nothing is typed.

**Push-to-talk buttons:** choose **Change buttons** and hold the buttons you want. The panel shows the buttons you are holding and tells you when to let go. A back button (L4, R4, L5, R5) works on its own; other buttons need a combination of two or three.

**Send automatically** presses Enter for you after typing. When it is off, check the text and send it yourself. **Close chat after sending** (off by default) then presses Esc. Leave it off for WoW retail, where the chat box closes by itself after sending: there, Esc would open the game menu. Turn it on if your chat box stays open after sending, as in WoW Forever.

**Mute game sound while talking** (on by default) silences the Deck's sound output only while the microphone is listening, because game sound makes speech recognition much worse. The sound comes back about half a second after you release, and also after a crash.

Text is typed only while a game is in front, never into Steam's own menus or the Quick Access Menu.

## Use your own speech model (optional)

The plugin comes with the Whisper **base** model, and that stays the default. If you want, you can choose another **whisper.cpp speech model** instead: for example **small**, which usually recognises more words correctly, or **tiny**, which is faster. The plugin never downloads anything: you put the file on the Deck yourself.

**Supported files:** whisper.cpp model files in its ggml format, named like `ggml-small.bin`, `ggml-small.en.bin` or `ggml-small-q5_1.bin`. You can get them from the whisper.cpp project's model page on Hugging Face (`huggingface.co/ggerganov/whisper.cpp`). Other AI model files (GGUF files, language models, the voice detection model) don't work here. The plugin checks what is inside the file, not its name.

1. In Desktop Mode, download a model file. Leave it in **Downloads**, or move it to `~/homebrew/data/RootlessDictation/models/` (this folder appears after you open the plugin once).
2. In Gaming Mode, open **Rootless Dictation**. Under **Speech model**, choose **Look for model files again**.
3. Open the **Speech model** list and choose your file. The text under the list shows the model in use, for example "small, f16, 465 MB, multilingual".
4. To go back, choose **Use the bundled model** (or "Bundled: Whisper base" in the list).

Good to know:

- **Bigger models need more memory and are slower.** Rough file sizes: tiny 75 MB, base 142 MB, small 466 MB, medium 1.5 GB, large 2.9 GB. Quantized versions (q5_1, q8_0 and so on) are smaller and faster. Medium and large can take much longer to turn speech into text, and they share the Deck's memory with the game.
- **Models with `.en` in the name understand only English.** Set **Language** to English first. The plugin won't use an English-only model with Español or Auto.
- **Your file is only read.** The plugin never copies, changes or deletes it. It can't check your file against a known checksum, as it does for the bundled files, so only use model files from sources you trust.
- A change never interrupts a message: if you change the model while the plugin is recording or working, the new model is used right after that message.
- The voice detection model (Silero VAD) stays the bundled one, whatever speech model you choose.

**If something goes wrong** (the message shows under the Speech model list, in the Status line, or in the Self-test):

| Message | What to do |
| --- | --- |
| not a whisper.cpp speech model | The file is another kind of file (for example a GGUF file or a web page saved as `.bin`). Download a whisper.cpp model. |
| the file is incomplete | The download didn't finish. Download it again. |
| cannot be read by this user | The file belongs to another user. Download it again as yourself in Desktop Mode. |
| file not found | The file was moved or deleted. Choose another model, or **Use the bundled model**. The plugin never switches back by itself. |
| whisper.cpp could not load the custom speech model | The file is damaged or made for a newer whisper.cpp. Try another file. |
| probably for lack of memory, or timed out | The model is too big for the Deck while the game runs. Choose a smaller or quantized model. |

A file doesn't show up in the list? It has to be directly in one of the two folders (not in a subfolder), and its name has to end in `.bin`.

## Status

Version 0.6.1. It is tested only with World of Warcraft (retail and WoW Forever) on one Steam Deck OLED. Other games may work if Enter opens their chat and Ctrl+V pastes into it, but they are untested. Custom speech models (new in 0.5.0) are tested on the same Deck with `ggml-small.bin` (slower than the bundled model, but more accurate) and `ggml-base.en.bin`.

## Building

On Linux (tested on Ubuntu 24.04 under WSL2), as a normal user:

```
# 1. The panel
corepack pnpm@9.15.9 install --frozen-lockfile --ignore-scripts
corepack pnpm@9.15.9 run build

# 2. The speech engine, from whisper.cpp at the pinned commit (needs cmake, a C++ compiler
#    and the static C library: libc6-dev on Ubuntu). It also copies the voice detection model.
git clone https://github.com/ggml-org/whisper.cpp stt/src/whisper.cpp
git -C stt/src/whisper.cpp checkout f24588a272ae8e23280d9c220536437164e6ed28
bash stt/build_whisper.sh

# The speech model (148 MB), the same file whisper.cpp's models/download-ggml-model.sh fetches
mkdir -p stt/models
curl -L -o stt/models/ggml-base.bin https://huggingface.co/ggerganov/whisper.cpp/resolve/5359861c739e955e79d9a303bcbc70fb988958b1/ggml-base.bin
echo "60ed5bc3dd14eea856493d334349b405782ddcaf0028d4b5df4088345fba2efe  stt/models/ggml-base.bin" | sha256sum -c

# 3. Tests (standard library only; real models in stt/models are used if present)
python3 -I -m unittest discover -s tests -v

# 4. The ZIP for Decky's "Install Plugin from ZIP File" (--release: the public build;
#    without it you get a test build with a "Detailed log" switch that logs what you say)
python3 -I tools/build_zip.py --release
```

`tools/build_zip.py` stops if `whisper-cli`, the speech model or the voice detection model doesn't match its pinned SHA-256. The two models always match. Your own `whisper-cli` build will probably not match byte for byte, because compilers differ. If you trust your build, put its SHA-256 in `tools/build_zip.py`, `main.py` and `defaults/engine/ptt_pipeline.py` (all three check it).

**The Decky store build** uses the same repository, packaged by the Decky CLI:

- Everything the plugin needs on the Deck is in `defaults/`, which the build puts at the top of the plugin folder.
- `backend/` builds `whisper-cli` in a container (Ubuntu 24.04), from the same source with `stt/build_whisper.sh`. It writes the program's SHA-256 next to it (`bin/whisper-cli.sha256`), and the plugin checks against that instead of the pinned value. The GitHub ZIP has this file too, with the pinned value: Decky installs an update over the old plugin folder without deleting it, so the file must always be replaced.
- The speech model is too big for a GitHub repository. Decky's installer downloads it instead (`remote_binary` in `package.json`): a fixed revision, checked against the same SHA-256. `tools/build_zip.py` leaves that entry out of the GitHub ZIP, which already contains the model.

Never build as root. The template's `.vscode/` helper scripts use sudo and are not part of this project.
