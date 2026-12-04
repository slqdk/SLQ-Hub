"""Qwen4 (architecture qwen4exp, 0.113.0 - Søren, with unsloth/Qwen4-35B-A3B-GGUF in the Add from Hugging Face dialog:
"Kan jeg køre den her?"). 20.5B of its 56B parameters are an n-gram table that llama.cpp reads from the file as each
token needs its rows: the GGUFs put it in a part of its own, which the dialog leaves out of the size on the card, and
llama-server is told to keep it off the card. Qwen4 needs llama.cpp from 3 December 2026 (b12973)."""
from __future__ import annotations

import struct

from app import gguf, hf
from app.catalog import QWEN3_SAMPLING, QWEN4_SAMPLING, family_sampling

from .test_loras import ORIGIN
from .test_models_hf import TEMPLATE, _f

TABLE = "per_layer_token_embd.weight"
FLAGS = ["--load-mode", "mmap", "--lazy-mode", "on", "-ot", "per_layer_token_embd=CPU"]


def _s(text: str) -> bytes:
    raw = text.encode()
    return struct.pack("<Q", len(raw)) + raw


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


def qwen4_repo(fakes, name: str = "unsloth/Qwen4-35B-A3B-GGUF") -> None:
    """unsloth/Qwen4-35B-A3B-GGUF's shape (2026-12-04): each quant in two parts, the second the n-gram table alone
    (11.5 GB, 21.8 in Q8_K_XL); BF16 in three, the table in the third."""
    tree, files = [], {}
    for q, main, table in (("UD-IQ1_M", 10_800_000_000, 11_500_000_000), ("UD-IQ4_XS", 20_500_000_000, 11_500_000_000),
                           ("UD-Q4_K_XL", 24_700_000_000, 11_500_000_000),
                           ("UD-Q8_K_XL", 40_500_000_000, 21_800_000_000)):
        one, two = (f"{q}/Qwen4-35B-A3B-{q}-0000{n}-of-00002.gguf" for n in (1, 2))
        tree += [_f(one, main), _f(two, table)]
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
    # the second, third parts' first 256 KB only - never a first part, never a whole file
    assert sorted(path for path, _ in fakes.hf["ranges"]) == sorted(
        f"unsloth/Qwen4-35B-A3B-GGUF/{p}" for p in fakes.hf["repos"]["unsloth/Qwen4-35B-A3B-GGUF"]["files"])
    assert {rng for _, rng in fakes.hf["ranges"]} == {"bytes=0-262143"} and not fakes.hf.get("downloaded")
    meta = res["meta"]
    assert (meta["architecture"], meta["llama_needs"], meta["llama_build"]) == ("qwen4exp", 12973, 11783)
    # another architecture: nothing is read, nothing is needed
    fakes.hf["ranges"] = []
    fakes.hf["repos"]["acme/Split-GGUF"] = {
        "tree": [_f("Split-Q8_0-00001-of-00002.gguf", 30_000), _f("Split-Q8_0-00002-of-00002.gguf", 20_000)],
        "files": {"Split-Q8_0-00002-of-00002.gguf": gguf_start([TABLE])},
        "gguf": {"architecture": "qwen35", "context_length": 262144, "total": 27_000_000_000}}
    res = (await signed_in.get("/hub/api/models/hf", params={"repo": "acme/Split-GGUF"})).json()
    assert "disk" not in res["choices"][0] and "llama_needs" not in res["meta"] and not fakes.hf["ranges"]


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
