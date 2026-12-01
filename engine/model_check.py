"""Check that a file is a whisper.cpp speech model, from its contents (not its name).

Used by the backend (main.py) to list and choose custom models, and by the engine
(ptt_pipeline.py) before it uses one. Standard library only. The file is opened
read-only and never changed, copied or deleted.

whisper.cpp's model format (src/whisper.cpp, whisper_model_load, at the pinned
commit f24588a): the magic "ggml", 11 int32 settings, the mel filters, the
vocabulary, then tensors until the end of the file. inspect() reads all the small
headers and seeks over the weights, so even a 3 GB model is checked quickly. It
catches other file types (GGUF, the voice detection model, other AI model files),
formats this check does not know, and incomplete downloads. It cannot prove the
weights themselves are good: whisper-cli reports that when it loads the model.
"""
import os
import struct

MAGIC = 0x67676D6C  # "ggml", GGML_FILE_MAGIC
QNT_VERSION_FACTOR = 1000  # GGML_QNT_VERSION_FACTOR: ftype = type + 1000 * quantization version
MIN_BYTES = 1 << 20
MAX_TENSORS = 20000
# Larger than this: warn that it needs more memory and is slower (the bundled base model is 148 MB).
BIG_BYTES = 400 * 1024 * 1024

# Tensor types (ggml_type) found in whisper.cpp models: id -> (bytes per block, values per block, name).
# Block sizes from ggml/src/ggml-common.h at the pinned commit.
TENSOR_TYPES = {
    0: (4, 1, "f32"), 1: (2, 1, "f16"), 2: (18, 32, "q4_0"), 3: (20, 32, "q4_1"), 6: (22, 32, "q5_0"),
    7: (24, 32, "q5_1"), 8: (34, 32, "q8_0"), 10: (84, 256, "q2_k"), 11: (110, 256, "q3_k"),
    12: (144, 256, "q4_k"), 13: (176, 256, "q5_k"), 14: (210, 256, "q6_k"), 30: (2, 1, "bf16"),
}
# Whole-file types (ggml_ftype, after removing the quantization version) whisper.cpp loads.
FILE_TYPES = {0: "f32", 1: "f16", 2: "q4_0", 3: "q4_1", 7: "q8_0", 8: "q5_0", 9: "q5_1", 10: "q2_k",
              11: "q3_k", 12: "q4_k", 13: "q5_k", 14: "q6_k", 24: "bf16"}
# Encoder layers -> model size, as whisper.cpp names them.
SIZES = {4: "tiny", 6: "base", 12: "small", 24: "medium", 32: "large"}
WIDTHS = (384, 512, 768, 1024, 1280)
VOCABS = (51864, 51865, 51866)  # 51864 = English-only (.en); 51866 = large-v3


class ModelError(Exception):
    """Why a file can't be used as a speech model, in words for the panel."""


def _not_model(why):
    return ModelError(f"not a whisper.cpp speech model ({why})")


def inspect(path):
    """Describe the speech model at `path`, or raise ModelError saying why it can't be used."""
    try:
        st = os.stat(path)
    except FileNotFoundError:
        raise ModelError("file not found") from None
    except OSError as e:
        raise ModelError(f"cannot be opened: {e.strerror or e}") from None
    if not os.path.isfile(path):
        raise ModelError("not a regular file")
    try:
        f = open(path, "rb")
    except PermissionError:
        raise ModelError("cannot be read by this user; check the file's permissions") from None
    except OSError as e:
        raise ModelError(f"cannot be opened: {e.strerror or e}") from None
    with f:
        return _walk(f, st.st_size)


def _walk(f, size):
    head = f.read(48)
    if head[:4] == b"GGUF":
        raise ModelError("this is a GGUF file, used by other AI programs; choose a whisper.cpp speech "
                         "model (ggml-*.bin)")
    if len(head) < 48:
        raise _not_model("the file is too small")
    magic, *hp = struct.unpack_from("<I11i", head, 0)
    if magic != MAGIC:
        raise _not_model("unknown file format")
    (n_vocab, audio_ctx, audio_state, audio_head, audio_layer, text_ctx, text_state, text_head,
     text_layer, n_mels, ftype) = hp
    if n_vocab not in VOCABS:
        raise _not_model("unexpected vocabulary size; voice detection and other model files are not "
                         "speech models")
    if size < MIN_BYTES:
        raise _not_model("the file is too small")
    if (audio_state not in WIDTHS or text_state != audio_state or not 1 <= audio_head <= 64
            or not 1 <= text_head <= 64 or not 1 <= audio_layer <= 64 or not 1 <= text_layer <= 64
            or not 1 <= audio_ctx <= 1500 or not 1 <= text_ctx <= 448 or n_mels not in (80, 128)):
        raise _not_model("unexpected model settings")
    if ftype < 0 or ftype % QNT_VERSION_FACTOR not in FILE_TYPES:
        raise ModelError(f"uses a number format this check does not know (type {ftype})")
    pos = 48

    def read(n, what):
        nonlocal pos
        data = f.read(n)
        if len(data) != n:
            raise ModelError(f"the file is incomplete (it ends inside the {what}); download it again")
        pos += n
        return data

    def skip(n, what):
        nonlocal pos
        if n < 0 or pos + n > size:
            raise ModelError(f"the file is incomplete (it ends inside the {what}); download it again")
        pos += n
        f.seek(pos)

    mel, fft = struct.unpack("<ii", read(8, "mel filters"))
    if mel != n_mels or not 1 <= fft <= 4096:
        raise _not_model("unexpected mel filters")
    skip(mel * fft * 4, "mel filters")
    (n_tokens,) = struct.unpack("<i", read(4, "vocabulary"))
    if not 0 <= n_tokens <= n_vocab:
        raise _not_model("unexpected vocabulary")
    for _ in range(n_tokens):
        (ln,) = struct.unpack("<I", read(4, "vocabulary"))
        if ln > 1024:
            raise _not_model("damaged vocabulary")
        skip(ln, "vocabulary")

    names = set()
    while pos < size:
        if len(names) >= MAX_TENSORS:
            raise _not_model("too many tensors")
        n_dims, name_len, ttype = struct.unpack("<iii", read(12, "weights"))
        if not 1 <= n_dims <= 4 or not 1 <= name_len <= 256:
            raise _not_model("damaged weights")
        if ttype not in TENSOR_TYPES:
            raise ModelError(f"uses a weight format this check does not know (tensor type {ttype})")
        dims = struct.unpack(f"<{n_dims}i", read(4 * n_dims, "weights"))
        if any(d < 1 for d in dims):
            raise _not_model("damaged weights")
        name = read(name_len, "weights").decode("ascii", "replace")
        if not name.startswith(("encoder.", "decoder.")) or name in names:
            raise _not_model("unexpected weights")
        names.add(name)
        block_bytes, block, _ = TENSOR_TYPES[ttype]
        if dims[0] % block:
            raise _not_model("damaged weights")
        count = 1
        for d in dims:
            count *= d
        skip(count // block * block_bytes, "weights")
    for needed in ("encoder.conv1.weight", "decoder.token_embedding.weight"):
        if needed not in names:
            raise _not_model("weights are missing")

    english_only = n_vocab < 51865
    size_name = SIZES.get(audio_layer, f"{audio_layer}-layer")
    if audio_layer == 32 and n_vocab == 51866:
        size_name = "large-v3"
    if audio_layer == 32 and text_layer < 32:
        size_name += " turbo/distil"
    kind = FILE_TYPES[ftype % QNT_VERSION_FACTOR]
    return {
        "size": size_name,
        "english_only": english_only,
        "kind": kind,
        "bytes": size,
        "big": size > BIG_BYTES,
        "label": f"{size_name}{'.en' if english_only else ''}, {kind}, {mb(size)}, "
                 f"{'English only' if english_only else 'multilingual'}",
    }


def mb(n):
    return f"{n / (1 << 20):.0f} MB" if n < (1 << 30) else f"{n / (1 << 30):.1f} GB"
