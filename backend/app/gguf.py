"""A GGUF file's header, read just far enough to learn its architecture
(general.architecture: qwen35, llama, gemma3, ...) and the context it was
trained for ({arch}.context_length). llama.cpp writes the architecture first
and the model's numbers before the tokenizer's long lists; the reader gives up
on anything unexpected."""
from __future__ import annotations

import functools
import re
import struct
from pathlib import Path

_SCALAR = {0: 1, 1: 1, 2: 2, 3: 2, 4: 4, 5: 4, 6: 4, 7: 1, 10: 8, 11: 8, 12: 8}   # value type -> bytes
_STRING, _ARRAY = 8, 9


def architecture(path: Path) -> str | None:
    try:
        with open(path, "rb") as f:
            if f.read(4) != b"GGUF":
                return None
            (version,) = struct.unpack("<I", f.read(4))
            if version < 2:
                return None
            _tensors, kvs = struct.unpack("<QQ", f.read(16))
            for _ in range(min(kvs, 64)):
                key = _string(f)
                (vtype,) = struct.unpack("<I", f.read(4))
                if key == "general.architecture" and vtype == _STRING:
                    return _string(f) or None
                if not _skip(f, vtype):
                    return None
    except (OSError, struct.error, UnicodeDecodeError, ValueError):
        return None
    return None


_INTS = {4: "<I", 5: "<i", 10: "<Q", 11: "<q"}             # uint32, int32, uint64, int64


def context_length(path: Path) -> int | None:
    arch = None
    try:
        with open(path, "rb") as f:
            if f.read(4) != b"GGUF":
                return None
            (version,) = struct.unpack("<I", f.read(4))
            if version < 2:
                return None
            _tensors, kvs = struct.unpack("<QQ", f.read(16))
            for _ in range(min(kvs, 256)):
                key = _string(f)
                (vtype,) = struct.unpack("<I", f.read(4))
                if key == "general.architecture" and vtype == _STRING:
                    arch = _string(f)
                    continue
                if arch and key == f"{arch}.context_length" and vtype in _INTS:
                    (n,) = struct.unpack(_INTS[vtype], f.read(_SCALAR[vtype]))
                    return int(n) if n > 0 else None
                if not _skip(f, vtype):
                    return None
    except (OSError, struct.error, UnicodeDecodeError, ValueError):
        return None
    return None


@functools.lru_cache(maxsize=64)
def context_length_cached(path: str, stamp: int) -> int | None:
    """context_length, read once per version of the file (stamp: its modification time)."""
    return context_length(Path(path))


def _string(f) -> str:
    (n,) = struct.unpack("<Q", f.read(8))
    if n > 1 << 20:
        raise ValueError("not a GGUF string")
    return f.read(n).decode("utf-8")


def _skip(f, vtype: int) -> bool:
    if vtype in _SCALAR:
        f.seek(_SCALAR[vtype], 1)
        return True
    if vtype == _STRING:
        (n,) = struct.unpack("<Q", f.read(8))
        f.seek(n, 1)
        return True
    if vtype == _ARRAY:
        (etype,) = struct.unpack("<I", f.read(4))
        (count,) = struct.unpack("<Q", f.read(8))
        if etype in _SCALAR:
            f.seek(_SCALAR[etype] * count, 1)
            return True
        if etype == _STRING and count <= 4096:
            for _ in range(count):
                (n,) = struct.unpack("<Q", f.read(8))
                f.seek(n, 1)
            return True
    return False


# ---------------------------------------------------------------- the whole header (0.62.0: files uploaded)

_TEXT_MAX = 256 * 1024                    # a chat template is a few KB; nothing longer is kept


class _Short(Exception):
    """The file ends before its header does: an upload that is still arriving."""


def _read(f, n: int) -> bytes:
    b = f.read(n)
    if len(b) < n:
        raise _Short()
    return b


def _value(f, vtype: int):
    """One value; arrays are skipped (the tokenizer's lists are long) - None for them."""
    if vtype in _SCALAR:
        raw = _read(f, _SCALAR[vtype])
        fmt = {0: "<B", 1: "<b", 2: "<H", 3: "<h", 4: "<I", 5: "<i", 6: "<f", 7: "<?", 10: "<Q", 11: "<q",
               12: "<d"}[vtype]
        return struct.unpack(fmt, raw)[0]
    if vtype == _STRING:
        (n,) = struct.unpack("<Q", _read(f, 8))
        if n > _TEXT_MAX:
            f.seek(n, 1)
            return None
        return _read(f, n).decode("utf-8", "replace")
    if vtype == _ARRAY:
        (etype,) = struct.unpack("<I", _read(f, 4))
        (count,) = struct.unpack("<Q", _read(f, 8))
        if etype in _SCALAR:
            f.seek(_SCALAR[etype] * count, 1)
        elif etype == _STRING:
            for _ in range(count):
                (n,) = struct.unpack("<Q", _read(f, 8))
                f.seek(n, 1)
        else:
            raise ValueError("nested arrays")
        return None
    raise ValueError(f"unknown value type {vtype}")


def describe(path: Path) -> dict | None:
    """What a GGUF file is - for a model uploaded from the owner's computer, where no Hugging Face page says it:
    its architecture ("clip" for a vision projector), general.name, general.type, the context it was trained for,
    its chat template, and its parameters, summed from its tensors. None when it is not a GGUF the Hub can read;
    {"partial": True} when the file stops before its metadata does (an upload still arriving). `parameters` is
    missing when only the tensor list is cut off."""
    out: dict = {}
    try:
        size = path.stat().st_size
        with open(path, "rb") as f:
            if _read(f, 4) != b"GGUF":
                return None
            (version,) = struct.unpack("<I", _read(f, 4))
            if version < 2:
                return None
            tensors, kvs = struct.unpack("<QQ", _read(f, 16))
            if tensors > 1_000_000 or kvs > 100_000:
                return None
            meta: dict = {}
            for _ in range(kvs):
                (n,) = struct.unpack("<Q", _read(f, 8))
                if n > 4096:
                    return None
                key = _read(f, n).decode("utf-8", "replace")
                (vtype,) = struct.unpack("<I", _read(f, 4))
                v = _value(f, vtype)
                if v is not None:
                    meta[key] = v
                if f.tell() > size:
                    raise _Short()
            arch = str(meta.get("general.architecture") or "")
            ctx = meta.get(f"{arch}.context_length")
            out = {"architecture": arch or None, "name": meta.get("general.name"), "type": meta.get("general.type"),
                   "size_label": meta.get("general.size_label"),
                   "context_length": int(ctx) if isinstance(ctx, int) and ctx > 0 else None,
                   "chat_template": meta.get("tokenizer.chat_template")}
            total = 0
            for _ in range(tensors):                     # name, dimensions, type, offset
                (n,) = struct.unpack("<Q", _read(f, 8))
                f.seek(n, 1)
                (dims,) = struct.unpack("<I", _read(f, 4))
                if dims > 8:
                    raise ValueError("not a tensor")
                count = 1
                for d in struct.unpack(f"<{dims}Q", _read(f, 8 * dims)):
                    count *= d
                total += count
                _read(f, 12)
            out["parameters"] = total
            return out
    except _Short:
        return out or {"partial": True}
    except (OSError, struct.error, ValueError, UnicodeDecodeError):
        return out or None


def tensor_names(data: bytes) -> list[str] | None:
    """The tensor names in a GGUF header held in `data`, the start of a file (0.113.0: which part of a split model
    holds only Qwen4's n-gram table). None when it is not a GGUF, or its header goes on past the data."""
    import io
    f = io.BytesIO(data)
    try:
        if _read(f, 4) != b"GGUF":
            return None
        (version,) = struct.unpack("<I", _read(f, 4))
        if version < 2:
            return None
        tensors, kvs = struct.unpack("<QQ", _read(f, 16))
        if tensors > 1_000_000 or kvs > 100_000:
            return None
        for _ in range(kvs):
            (n,) = struct.unpack("<Q", _read(f, 8))
            if n > 4096:
                return None
            _read(f, n)
            (vtype,) = struct.unpack("<I", _read(f, 4))
            _value(f, vtype)
            if f.tell() > len(data):
                return None
        names = []
        for _ in range(tensors):                         # name, dimensions, type, offset
            (n,) = struct.unpack("<Q", _read(f, 8))
            if n > 4096:
                return None
            names.append(_read(f, n).decode("utf-8", "replace"))
            (dims,) = struct.unpack("<I", _read(f, 4))
            if dims > 8:
                return None
            _read(f, 8 * dims + 12)
        return names
    except (_Short, struct.error, ValueError, UnicodeDecodeError):
        return None


def _kept(f, vtype: int, limit: int):
    """One value, arrays of scalars kept up to `limit` entries (a layer list, the experts' sizes); longer arrays and
    arrays of strings (the tokenizer's) are skipped - None for them."""
    if vtype != _ARRAY:
        return _value(f, vtype)
    at = f.tell()
    (etype,) = struct.unpack("<I", _read(f, 4))
    (count,) = struct.unpack("<Q", _read(f, 8))
    if etype in _SCALAR and count <= limit:
        fmt = {0: "B", 1: "b", 2: "H", 3: "h", 4: "I", 5: "i", 6: "f", 7: "?", 10: "Q", 11: "q", 12: "d"}[etype]
        return list(struct.unpack(f"<{count}{fmt}", _read(f, _SCALAR[etype] * count)))
    f.seek(at)
    return _value(f, vtype)


def header(data: bytes, limit: int = 4096) -> dict | None:
    """A GGUF header from the start of a file (0.113.0): {"kv": its keys - scalars, strings, short arrays of
    scalars -, "tensors": [(name, elements), ...] or None when `data` ends before the tensor list does}. The keys read
    before the end are kept: llama.cpp writes the model's numbers before the tokenizer's long lists. None when it is
    not a GGUF."""
    import io
    f = io.BytesIO(data)
    kv: dict = {}
    try:
        if _read(f, 4) != b"GGUF":
            return None
        (version,) = struct.unpack("<I", _read(f, 4))
        if version < 2:
            return None
        tensors, kvs = struct.unpack("<QQ", _read(f, 16))
        if tensors > 1_000_000 or kvs > 100_000:
            return None
        for _ in range(kvs):
            (n,) = struct.unpack("<Q", _read(f, 8))
            if n > 4096:
                return None
            key = _read(f, n).decode("utf-8", "replace")
            (vtype,) = struct.unpack("<I", _read(f, 4))
            v = _kept(f, vtype, limit)
            if f.tell() > len(data):
                raise _Short()
            if v is not None:
                kv[key] = v
        out = []
        for _ in range(tensors):                         # name, dimensions, type, offset
            (n,) = struct.unpack("<Q", _read(f, 8))
            if n > 4096:
                return None
            name = _read(f, n).decode("utf-8", "replace")
            (dims,) = struct.unpack("<I", _read(f, 4))
            if dims > 8:
                return None
            count = 1
            for d in struct.unpack(f"<{dims}Q", _read(f, 8 * dims)):
                count *= d
            _read(f, 12)
            out.append((name, count))
        return {"kv": kv, "tensors": out}
    except _Short:
        return {"kv": kv, "tensors": None}
    except (struct.error, ValueError, UnicodeDecodeError):
        return {"kv": kv, "tensors": None} if kv else None


# How a model's KV cache grows (0.113.0): the families whose cache is one K and one V row of each KV head of each
# attention layer, per token - the hybrids' linear-attention layers (Gated DeltaNet) keep a fixed state instead. Others
# (sliding windows, MLA, state-space models) are not counted: the Hub does not say what it cannot work out.
KV_PLAIN = {"llama", "qwen2", "qwen2moe", "qwen3", "qwen3moe"}
KV_HYBRID = {"qwen3next", "qwen35", "qwen35moe", "qwen4exp"}       # full attention every few layers
HYBRID_INTERVAL = {"qwen4exp": 4}       # llama.cpp's own default where the file names no interval


def kv_shape(kv: dict) -> dict | None:
    """What one token adds to the KV cache, in elements of the cache's type ({"elements", "layers", "attention"}), from
    the model's numbers in its header: each attention layer's KV heads times the K and V lengths, and Qwen4's indexer
    keys (one head; the raw and the pooled key when QSA pools them). None for a family the Hub does not count."""
    arch = str(kv.get("general.architecture") or "")
    if arch not in KV_PLAIN | KV_HYBRID:
        return None

    def num(key: str):
        v = kv.get(f"{arch}.{key}")
        return v if isinstance(v, (int, list)) and not isinstance(v, bool) else None
    blocks, heads = num("block_count"), num("attention.head_count")
    if not isinstance(blocks, int) or blocks <= 0:
        return None
    nextn = num("nextn_predict_layers")
    layers = blocks - (nextn if isinstance(nextn, int) and 0 <= nextn < blocks else 0)    # an MTP head keeps none
    heads_kv = num("attention.head_count_kv")
    heads_kv = heads if heads_kv is None else heads_kv
    head = heads[0] if isinstance(heads, list) and heads else heads
    k_len, v_len, embd = num("attention.key_length"), num("attention.value_length"), num("embedding_length")
    if not isinstance(k_len, int):
        k_len = embd // head if isinstance(embd, int) and isinstance(head, int) and head > 0 else None
    v_len = v_len if isinstance(v_len, int) else k_len
    if not isinstance(k_len, int) or k_len <= 0:
        return None
    recurrent = num("attention.recurrent_layers")
    interval = num("full_attention_interval")
    if isinstance(recurrent, list):
        attn = [i for i in range(layers) if i < len(recurrent) and not recurrent[i]]
    elif arch in KV_HYBRID:
        interval = interval if isinstance(interval, int) else HYBRID_INTERVAL.get(arch)
        if not isinstance(interval, int) or interval <= 0:
            return None                                  # a hybrid without its layout: not guessed
        attn = [i for i in range(layers) if (i + 1) % interval == 0]
    else:
        attn = list(range(layers))

    def kv_heads(i: int) -> int:
        if isinstance(heads_kv, list):
            return int(heads_kv[i]) if i < len(heads_kv) else 0
        return int(heads_kv or 0)
    elements = sum(kv_heads(i) * (k_len + v_len) for i in attn)
    idx = num("attention.indexer.key_length")
    if isinstance(idx, int) and idx > 0:                 # Qwen4's QSA: one indexer key head per attention layer
        ratios = num("attention.compress_ratios")
        pooled = isinstance(ratios, list) and any(r > 1 for r in ratios) or isinstance(ratios, int) and ratios > 1
        elements += len(attn) * idx * (2 if pooled else 1)
    if elements <= 0:
        return None
    return {"elements": elements, "layers": layers, "attention": len(attn)}


EXPERTS_RE = re.compile(r"^blk\.(\d+)\.ffn_(?:gate_up|gate|up|down)_(?:ch)?exps\.weight$")
TABLES = ("per_layer_token_embd",)                       # read from the disk, not put on the card (Qwen4)


def moe_shape(head: dict) -> dict | None:
    """How a mixture of experts' weights split (0.113.0): the layers with routed experts, which llama.cpp can keep in
    RAM (--n-cpu-moe N: the first N layers'), and the experts' share of what goes on the card, by element counts from
    the tensor list - the same for every quant of a model (in bytes a little less: quants keep the rest at more bits).
    None for a model without experts, or a header read short."""
    tensors = head.get("tensors") if head else None
    if not tensors:
        return None
    kv = head.get("kv") or {}
    arch = str(kv.get("general.architecture") or "")
    blocks = kv.get(f"{arch}.block_count")
    nextn = kv.get(f"{arch}.nextn_predict_layers")
    main = blocks - nextn if isinstance(blocks, int) and isinstance(nextn, int) and 0 <= nextn < blocks else blocks
    experts, rest, layers = 0, 0, set()
    for name, count in tensors:
        if name.startswith(TABLES):
            continue
        m = EXPERTS_RE.match(name)
        if m and (not isinstance(main, int) or int(m.group(1)) < main):
            experts += count
            layers.add(int(m.group(1)))
        else:
            rest += count
    if not experts or not layers:
        return None
    # --n-cpu-moe N moves the first N layers' experts: "first" counts the layers before them that have none
    return {"layers": len(layers), "first": min(layers), "share": round(experts / (experts + rest), 4)}


def is_projector(facts: dict | None) -> bool:
    """A vision projector (mmproj) for a language model, not a model itself."""
    return bool(facts) and (facts.get("architecture") == "clip" or str(facts.get("type") or "").lower() == "mmproj")
