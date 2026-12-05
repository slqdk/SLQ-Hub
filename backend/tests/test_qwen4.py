"""Qwen4 (architecture qwen4exp, 0.113.0 - Søren, with unsloth/Qwen4-35B-A3B-GGUF in the Add from Hugging Face dialog:
"Kan jeg køre den her?"). 20.5B of its 56B parameters are an n-gram table that llama.cpp reads from the file as each
token needs its rows: the GGUFs put it in a part of its own, which the dialog leaves out of the size on the card, and
llama-server is told to keep it off the card. Qwen4 needs llama.cpp from 3 December 2026 (b12973)."""
from __future__ import annotations

import shutil
import struct
from pathlib import Path

from app import gguf, hf
from app.catalog import QWEN3_SAMPLING, QWEN4_SAMPLING, family_sampling
from app.gpu.runner import RunnerError

from .test_loras import ORIGIN
from .test_models_hf import TEMPLATE, _f

ROOT = Path(__file__).resolve().parents[2]

TABLE = "per_layer_token_embd.weight"
FLAGS = ["--load-mode", "mmap", "--lazy-mode", "on", "-ot", "per_layer_token_embd=CPU"]


def _s(text: str) -> bytes:
    raw = text.encode()
    return struct.pack("<Q", len(raw)) + raw


def _u32(key: str, n: int) -> tuple:
    return (key, 4, struct.pack("<I", n))


def _u32s(key: str, values: list[int]) -> tuple:
    return (key, 9, struct.pack("<IQ", 4, len(values)) + struct.pack(f"<{len(values)}I", *values))


# Qwen4-35B-A3B's numbers as its model card gives them: 40 layers (and the MTP head as a 41st), 10 x (3 x Gated
# DeltaNet, 1 x QSA), QSA with 2 KV heads of 256, its indexer keys pooled; 256 experts of 512 on 2048
QWEN4_KV = [_u32("qwen4exp.block_count", 41), _u32("qwen4exp.nextn_predict_layers", 1),
            _u32("qwen4exp.embedding_length", 2048), _u32("qwen4exp.attention.head_count", 16),
            _u32("qwen4exp.attention.head_count_kv", 2), _u32("qwen4exp.attention.key_length", 256),
            _u32("qwen4exp.attention.value_length", 256), _u32("qwen4exp.full_attention_interval", 4),
            _u32("qwen4exp.attention.indexer.key_length", 128),
            _u32s("qwen4exp.attention.compress_ratios", [4 if (i + 1) % 4 == 0 else 0 for i in range(41)]),
            _u32("qwen4exp.expert_count", 256), _u32("qwen4exp.expert_feed_forward_length", 512)]
EXPERT = 256 * 512 * 2048
QWEN4_TENSORS = [("token_embd.weight", 248_320 * 2048), ("output.weight", 248_320 * 2048)] + [
    (f"blk.{i}.{name}", n) for i in range(41) for name, n in (
        ("attn_qkv.weight", 2048 * 8192), ("ffn_gate_exps.weight", EXPERT), ("ffn_up_exps.weight", EXPERT),
        ("ffn_down_exps.weight", EXPERT), ("ffn_up_shexp.weight", 2048 * 512))]


def model_head(kv: list, tensors: list, arch: str = "qwen4exp") -> bytes:
    """A first part's header: the architecture, the model's numbers, a tokenizer list long enough to put the tensor
    list past the first 256 KB, then the tensors (name, two dimensions, type, offset)."""
    kv = [("general.architecture", 8, _s(arch)), *kv,
          ("tokenizer.ggml.tokens", 9, struct.pack("<IQ", 8, 40_000) + b"".join(_s(f"tok{i}") for i in range(40_000)))]
    out = b"GGUF" + struct.pack("<IQQ", 3, len(tensors), len(kv))
    for key, vtype, value in kv:
        out += _s(key) + struct.pack("<I", vtype) + value
    for name, n in tensors:
        out += _s(name) + struct.pack("<I", 2) + struct.pack("<QQ", n // 2048 or 1, 2048 if n >= 2048 else n)
        out += struct.pack("<IQ", 20, 0)
    return out + b"\0" * 64


def gguf_start(tensors: list[str], first: bool = False) -> bytes:
    """The start of a GGUF part as gguf-split writes it: the split's keys (the first part: the model's too, and a
    long tokenizer list), then each tensor's name, dimensions, type and offset."""
    kv = [("split.no", 2, struct.pack("<H", 0 if first else 1)), ("split.count", 2, struct.pack("<H", 2)),
          ("split.tensors.count", 5, struct.pack("<i", 1200))]
    if first:
        kv = [("general.architecture", 8, _s("qwen4exp")),
              ("tokenizer.ggml.tokens", 9, struct.pack("<IQ", 8, 3000) + b"".join(_s(f"t{i}") for i in range(3000))),
              *kv]
    out = b"GGUF" + struct.pack("<IQQ", 3, len(tensors), len(kv))
    for key, vtype, value in kv:
        out += _s(key) + struct.pack("<I", vtype) + value
    for name in tensors:
        out += _s(name) + struct.pack("<I", 2) + struct.pack("<QQ", 2048, 10_000_000) + struct.pack("<IQ", 20, 0)
    return out + b"\0" * 64


def test_the_tensors_a_part_holds():
    data = gguf_start([TABLE])
    assert gguf.tensor_names(data) == [TABLE]
    assert gguf.tensor_names(data[:60]) is None                       # its header goes on past what was read
    assert gguf.tensor_names(b"PK\3\4" + data[4:]) is None
    first = gguf_start(["token_embd.weight", "blk.0.ffn_up_exps.weight", TABLE], first=True)
    assert gguf.tensor_names(first) == ["token_embd.weight", "blk.0.ffn_up_exps.weight", TABLE]
    assert hf.llama_build("ghcr.io/ggml-org/llama.cpp:server-rocm-b11783") == 11783
    assert hf.llama_build("ghcr.io/ggml-org/llama.cpp:server-rocm") is None and hf.llama_build("") is None


FIRST = model_head(QWEN4_KV, QWEN4_TENSORS)


def qwen4_repo(fakes, name: str = "unsloth/Qwen4-35B-A3B-GGUF") -> None:
    """unsloth/Qwen4-35B-A3B-GGUF's shape (2026-12-04): each quant in two parts, the second the n-gram table alone
    (11.5 GB, 21.8 in Q8_K_XL); BF16 in three, the table in the third."""
    tree, files = [], {}
    for q, main, table in (("UD-IQ1_M", 10_800_000_000, 11_500_000_000), ("UD-IQ4_XS", 20_500_000_000, 11_500_000_000),
                           ("UD-Q4_K_XL", 24_700_000_000, 11_500_000_000),
                           ("UD-Q8_K_XL", 40_500_000_000, 21_800_000_000)):
        one, two = (f"{q}/Qwen4-35B-A3B-{q}-0000{n}-of-00002.gguf" for n in (1, 2))
        tree += [_f(one, main), _f(two, table)]
        files[one] = FIRST
        files[two] = gguf_start([TABLE])
    bf = [f"BF16/Qwen4-35B-A3B-BF16-0000{n}-of-00003.gguf" for n in (1, 2, 3)]
    tree += [_f(bf[0], 49_000_000_000), _f(bf[1], 23_000_000_000), _f(bf[2], 41_000_000_000)]
    files[bf[1]] = gguf_start([f"blk.{i}.ffn_up_exps.weight" for i in range(20, 40)])
    files[bf[2]] = gguf_start([TABLE])
    tree += [_f("mmproj-F16.gguf", 900_000_000), _f("MTP/mtp-Qwen4-35B-A3B-Q8_0.gguf", 2_010_000_000)]
    fakes.hf.setdefault("repos", {})[name] = {
        "tree": tree, "files": files,
        "gguf": {"architecture": "qwen4exp", "context_length": 1_048_576, "total": 56_400_000_000,
                 "chat_template": TEMPLATE}}


async def test_the_dialog_leaves_the_table_out_of_the_size_on_the_card(signed_in, fakes, monkeypatch):
    monkeypatch.setenv("LLAMA_IMAGE", "ghcr.io/ggml-org/llama.cpp:server-rocm-b11783")
    qwen4_repo(fakes)
    r = await signed_in.get("/hub/api/models/hf", params={"repo": "unsloth/Qwen4-35B-A3B-GGUF"})
    assert r.status_code == 200, r.text
    res = r.json()
    disk = {c["label"]: c.get("disk") for c in res["choices"]}
    assert disk == {"UD-IQ1_M": 11_500_000_000, "UD-IQ4_XS": 11_500_000_000, "UD-Q4_K_XL": 11_500_000_000,
                    "UD-Q8_K_XL": 21_800_000_000, "BF16": 41_000_000_000}     # BF16's middle part is layers
    sizes = {c["label"]: c["size"] for c in res["choices"]}
    assert sizes["UD-IQ4_XS"] - disk["UD-IQ4_XS"] == 20_500_000_000     # on the card: the first part
    # the later parts' first 256 KB, and the smallest quant's first part for the model's numbers - never a whole file
    later = [p for p in fakes.hf["repos"]["unsloth/Qwen4-35B-A3B-GGUF"]["files"] if "-00001-" not in p]
    assert sorted(path for path, rng in fakes.hf["ranges"] if rng == "bytes=0-262143") == sorted(
        f"unsloth/Qwen4-35B-A3B-GGUF/{p}" for p in later)
    assert [path for path, rng in fakes.hf["ranges"] if rng != "bytes=0-262143"] == [
        "unsloth/Qwen4-35B-A3B-GGUF/UD-IQ1_M/Qwen4-35B-A3B-UD-IQ1_M-00001-of-00002.gguf"]
    assert not fakes.hf.get("downloaded")
    meta = res["meta"]
    assert (meta["architecture"], meta["llama_needs"], meta["llama_build"]) == ("qwen4exp", 12973, 11783)
    assert meta["llama_from"] == "env"           # the fake supervisor, like one before 0.115.2, names no image
    # what a token adds to the cache, and how the experts split (from the tensor list past the tokenizer)
    assert (meta["kv_per_token"], meta["kv_layers"], meta["layers"]) == (12_800, 10, 40)
    assert meta["moe"]["layers"] == 40 and meta["moe"]["first"] == 0 and 0.85 < meta["moe"]["share"] < 0.95
    assert res["ram"] > 0
    # another architecture: nothing is read, nothing is needed
    fakes.hf["ranges"] = []
    fakes.hf["repos"]["acme/Split-GGUF"] = {
        "tree": [_f("Split-Q8_0-00001-of-00002.gguf", 30_000), _f("Split-Q8_0-00002-of-00002.gguf", 20_000)],
        "files": {"Split-Q8_0-00002-of-00002.gguf": gguf_start([TABLE])},
        "gguf": {"architecture": "qwen35", "context_length": 262144, "total": 27_000_000_000}}
    res = (await signed_in.get("/hub/api/models/hf", params={"repo": "acme/Split-GGUF"})).json()
    assert "disk" not in res["choices"][0] and "llama_needs" not in res["meta"] and not fakes.hf["ranges"]


def test_the_llm_image_says_which_llama_cpp_it_is_built_from(monkeypatch):
    from .test_usage import supervisor
    monkeypatch.setenv("HUB_LLAMA_IMAGE", "ghcr.io/ggml-org/llama.cpp:server-rocm-b12973")   # the Dockerfile's ENV
    assert supervisor().status()["image"] == "ghcr.io/ggml-org/llama.cpp:server-rocm-b12973"
    monkeypatch.delenv("HUB_LLAMA_IMAGE")
    assert supervisor().status()["image"] is None
    # the Dockerfile hands the build argument on to the stage, where the supervisor reads it
    lines = (ROOT / "services" / "llm" / "Dockerfile").read_text().splitlines()
    stage = lines[next(i for i, s in enumerate(lines) if s.startswith("FROM ")):]
    assert "ARG LLAMA_IMAGE" in stage and "ENV HUB_LLAMA_IMAGE=${LLAMA_IMAGE}" in stage


async def test_the_dialog_asks_the_llm_container_which_build_it_runs(signed_in, app, fakes, monkeypatch):
    # Søren, 2026-12-04: LLAMA_IMAGE changed in .env and llm rebuilt with b12973 - the Hub, started with the old
    # .env, still said b11783 and kept the red warning up
    monkeypatch.setenv("LLAMA_IMAGE", "ghcr.io/ggml-org/llama.cpp:server-rocm-b11783")
    qwen4_repo(fakes)
    fakes.sup["image"] = "ghcr.io/ggml-org/llama.cpp:server-rocm-b12973"
    look = {"repo": "unsloth/Qwen4-35B-A3B-GGUF"}
    meta = (await signed_in.get("/hub/api/models/hf", params=look)).json()["meta"]
    assert (meta["llama_needs"], meta["llama_build"], meta["llama_from"]) == (12973, 12973, "llm")
    # an image without a build tag tells nothing: the Hub's own .env, as before
    fakes.sup["image"] = "ghcr.io/ggml-org/llama.cpp:server-rocm"
    meta = (await signed_in.get("/hub/api/models/hf", params=look)).json()["meta"]
    assert (meta["llama_build"], meta["llama_from"]) == (11783, "env")
    # the llm container away (being rebuilt): the dialog still opens, on the Hub's own .env
    async def away(timeout=30):
        raise RunnerError("the model supervisor at http://supervisor is not answering (ConnectError)")
    monkeypatch.setattr(app.state.hub.runner, "status", away)
    r = await signed_in.get("/hub/api/models/hf", params=look)
    assert r.status_code == 200 and (r.json()["meta"]["llama_build"], r.json()["meta"]["llama_from"]) == (11783, "env")


async def test_llama_server_keeps_the_table_off_the_card(signed_in, app, fakes):
    hub = app.state.hub
    qwen4_repo(fakes)
    body = {"repo": "unsloth/Qwen4-35B-A3B-GGUF", "file": "UD-IQ4_XS/Qwen4-35B-A3B-UD-IQ4_XS-00001-of-00002.gguf",
            "mmproj": "mmproj-F16.gguf", "id": "qwen4-35b-a3b", "name": "Qwen4 35B A3B", "ctx": 32768, "tools": True,
            "thinking": True}
    r = await signed_in.post("/hub/api/models/hf", json=body)
    assert r.status_code == 200, r.text
    m = r.json()["model"]
    assert m["architecture"] == "qwen4exp" and m["sampling"] == QWEN4_SAMPLING     # the card's: no presence penalty
    assert QWEN4_SAMPLING["thinking"]["presence_penalty"] == 0.0 and family_sampling("qwen35") == QWEN3_SAMPLING
    assert [f.get("role") for f in m["files"]] == [None, "part", "mmproj"]
    args = hub.catalog.server_args("qwen4-35b-a3b")
    assert args[1].endswith("UD-IQ4_XS/Qwen4-35B-A3B-UD-IQ4_XS-00001-of-00002.gguf")
    at = args.index("--load-mode")
    assert args[at:at + 6] == FLAGS and "-ngl" in args and "--no-cache-idle-slots" in args
    # the owner's own flags for the table (Server settings) are theirs: the Hub's are left out
    r = await signed_in.put("/hub/api/models/qwen4-35b-a3b", json={"server": {"extra": ["--lazy-mode", "auto"]}},
                            headers=ORIGIN)
    assert r.status_code == 200, r.text
    args = hub.catalog.server_args("qwen4-35b-a3b")
    assert "--load-mode" not in args and "-ot" not in args and args[-2:] == ["--lazy-mode", "auto"]
    # other models get none of it
    assert "--lazy-mode" not in hub.catalog.server_args("qwen3.8-27b")


def test_what_a_token_adds_to_the_cache_and_how_the_experts_split():
    head = gguf.header(model_head(QWEN4_KV, QWEN4_TENSORS))
    shape = gguf.kv_shape(head["kv"])
    assert shape == {"elements": 12_800, "layers": 40, "attention": 10}     # 10 x 2 x (256 + 256) + 10 x 128 x 2
    # in q8_0 (34 bytes a block of 32) 32K tokens are the 340 + 85 MiB the 3-tier post measured on b12973
    assert shape["elements"] * 34 / 32 * 32_768 / 2**20 == 425
    moe = gguf.moe_shape(head)
    experts = 40 * 3 * EXPERT
    rest = sum(n for _, n in QWEN4_TENSORS) - experts                  # the MTP head's experts stay on the card
    assert moe == {"layers": 40, "first": 0, "share": round(experts / (experts + rest), 4)}
    # Qwen3.5/3.8's hybrid: full attention every 4th of 64 layers, 4 KV heads of 256
    qwen35 = [_u32("qwen35.block_count", 64), _u32("qwen35.attention.head_count", 24),
              _u32("qwen35.attention.head_count_kv", 4), _u32("qwen35.attention.key_length", 256),
              _u32("qwen35.attention.value_length", 256), _u32("qwen35.full_attention_interval", 4)]
    assert gguf.kv_shape(gguf.header(model_head(qwen35, [], "qwen35"))["kv"])["elements"] == 16 * 4 * 512
    assert gguf.kv_shape(gguf.header(model_head(qwen35[:-1], [], "qwen35"))["kv"]) is None     # no layout: no guess
    # a plain llama: every layer, 8 KV heads of 4096 / 32
    llama = [_u32("llama.block_count", 32), _u32("llama.embedding_length", 4096), _u32("llama.attention.head_count", 32),
             _u32("llama.attention.head_count_kv", 8)]
    assert gguf.kv_shape(gguf.header(model_head(llama, [], "llama"))["kv"]) == {
        "elements": 32 * 8 * 256, "layers": 32, "attention": 32}
    # sliding windows (gemma) and models without experts are not counted
    gemma = [_u32("gemma3.block_count", 62), _u32("gemma3.attention.head_count_kv", 16)]
    assert gguf.kv_shape(gguf.header(model_head(gemma, [], "gemma3"))["kv"]) is None
    assert gguf.moe_shape(gguf.header(model_head(llama, [("blk.0.ffn_up.weight", 100)], "llama"))) is None
    # read short: the numbers, no tensor list
    part = gguf.header(model_head(QWEN4_KV, QWEN4_TENSORS)[:4096])
    assert part["tensors"] is None and part["kv"]["qwen4exp.block_count"] == 41 and gguf.moe_shape(part) is None


async def test_a_long_context_with_experts_in_ram_and_a_smaller_cache(signed_in, app, fakes, monkeypatch):
    hub = app.state.hub
    qwen4_repo(fakes)
    real = shutil.disk_usage                 # 37 GB to fetch: not this machine's free disk deciding the test (0.120.1)
    monkeypatch.setattr(shutil, "disk_usage", lambda p: real(p)._replace(free=500 * 1024**3))
    body = {"repo": "unsloth/Qwen4-35B-A3B-GGUF", "file": "UD-Q4_K_XL/Qwen4-35B-A3B-UD-Q4_K_XL-00001-of-00002.gguf",
            "mmproj": "mmproj-F16.gguf", "id": "qwen4-1m", "name": "Qwen4 1M", "ctx": 1_048_576, "tools": True,
            "thinking": True, "cache_type": "q4_0", "cpu_moe": 12}
    r = await signed_in.post("/hub/api/models/hf", json=body)
    assert r.status_code == 200, r.text
    m = r.json()["model"]
    assert (m["server"]["ctx"], m["server"]["cache_type"], m["server"]["cpu_moe"]) == (1_048_576, "q4_0", 12)
    args = hub.catalog.server_args("qwen4-1m")
    assert args[args.index("-c") + 1] == "1048576" and args[args.index("-ctk") + 1] == "q4_0"
    assert args[args.index("--n-cpu-moe") + 1] == "12" and args[args.index("-ot") + 1] == "per_layer_token_embd=CPU"
    # Server settings: fewer layers in RAM; none; the owner's own flag wins
    for server, want in (({"cpu_moe": 4}, "4"), ({"cpu_moe": 0}, None)):
        assert (await signed_in.put("/hub/api/models/qwen4-1m", json={"server": server}, headers=ORIGIN)).status_code == 200
        args = hub.catalog.server_args("qwen4-1m")
        assert (args[args.index("--n-cpu-moe") + 1] if "--n-cpu-moe" in args else None) == want
    await signed_in.put("/hub/api/models/qwen4-1m", json={"server": {"cpu_moe": 9, "extra": ["--cpu-moe"]}},
                        headers=ORIGIN)
    assert "--n-cpu-moe" not in hub.catalog.server_args("qwen4-1m")
    r = await signed_in.put("/hub/api/models/qwen4-1m", json={"server": {"cpu_moe": -1}}, headers=ORIGIN)
    assert r.status_code == 400
    # what the dialog would not send
    for bad, word in (({"cache_type": "q2_k"}, "KV cache"), ({"cpu_moe": 41}, "from 0 to 40")):
        r = await signed_in.post("/hub/api/models/hf", json={**body, "id": "qwen4-bad", **bad})
        assert r.status_code == 400 and word in r.json()["detail"], r.text
