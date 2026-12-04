#!/usr/bin/env bash
# Starts ComfyUI headless. Extra flags come from COMFY_ARGS in .env, e.g.
#   COMFY_ARGS=--reserve-vram 1.5
set -euo pipefail
cd /opt/ComfyUI
for d in diffusion_models text_encoders vae loras checkpoints upscale_models model_patches audio_encoders; do
    mkdir -p "models/$d"
done
# --disable-metadata: no prompt and workflow inside the pictures and sound files the Hub hands out (in an MP3 the
# whole graph as a tag, which ffmpeg also copies into anything mixed from it).
# 0.77.0: through logpump.py, which passes ComfyUI's output on to docker logs and also to /logs/comfyui.log - the log
# the Hub shows in Settings -> System (on the VM: /srv/slq-hub/data/logs/comfyui).
# 0.115.3: --disable-pinned-memory --disable-async-offload. ComfyUI 0.42.3 turns both on by itself on AMD
# (hipHostRegister on its copies of the weights in RAM - up to 31.8 of the VM's 40 GB - and two side streams that
# move them). Twice (2026-11-07, 2026-12-04) it aborted while weights moved between the card and RAM: "Memory
# access fault by GPU node-1 ... Page not present", and the VM's kernel named the faulting client SDMA0 - the copy
# engine - reading, page after page, memory no longer mapped for the card. Without pinning the card reads only the
# runtime's own staging buffers; without the side streams a copy never runs beside the freeing of what it copies.
# Model swaps take a little longer. Not yet seen on the card: that the fault stays away (about once in 200 jobs).
# shellcheck disable=SC2086  # COMFY_ARGS is a list of flags on purpose
exec python /opt/logpump.py /logs/comfyui.log -- python main.py --listen 0.0.0.0 --port 8188 --log-stdout \
    --disable-partner-nodes --disable-auto-launch --disable-metadata --disable-pinned-memory --disable-async-offload \
    ${COMFY_ARGS:-}
