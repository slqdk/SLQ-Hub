#!/bin/bash
# Does Haru-4B keep up with a live conversation on this machine's graphics card? A measurement before anything is
# built into the Hub. Søren, 2026-12-06: "Vi skal måske se om vi kan få den lille 4B model til at virke? På amd".
#
# Haru-4B (higurashi-ai, Apache 2.0) listens and speaks at once: every 133 ms it hears a frame and gives a frame of its
# own, so a step must take less than 133 ms. Its own PyTorch code is for NVIDIA (CUDA, ~12 GB); speech.cpp
# (github.com/nyosegawa/speech.cpp, MIT) runs the whole model - language model, audio head and codec - from one GGUF
# through Vulkan, Mesa's RADV on this card, and measured 34 ms a step for Q8_0 on an RTX 2080. This runs speech.cpp's
# Linux Vulkan build in a throwaway container for one 20-second conversation in which Haru speaks first, and says how
# fast it was. The reply is added to Settings -> Assistant -> Sound, beside the speech samples, to listen to.
#
# The Hub owns the card, so for the minutes this takes its model server and ComfyUI are stopped (and the trainer, if
# it runs) and started again at the end: a chat or a picture asked for meanwhile waits or fails.
#
#   sudo bash /opt/slq-hub/tools/haru-test.sh                 Q8_0 (6.6 GB), Haru speaking first to silence
#   sudo bash /opt/slq-hub/tools/haru-test.sh f16             F16 (10.6 GB), the closest to the official model
#   sudo bash /opt/slq-hub/tools/haru-test.sh q8_0 me.wav     Haru listening to a recording of yours (English)
#   ... --yes                                                 without asking first
#
# Kept between runs: speech.cpp's model files in $HUB_ROOT/models/speechcpp. Nothing else is installed on the VM.
set -euo pipefail

SPEECH_CPP=0.12.0                          # pinned: its install.sh checks the release's SHA-256
IMAGE=ubuntu:24.04
HUB_ROOT=${HUB_ROOT:-/srv/slq-hub}
MODELS=$HUB_ROOT/models/speechcpp
SAMPLES=$HUB_ROOT/data/selftest
GPU_CONTAINERS=(slq-hub-llm slq-hub-comfyui slq-hub-trainer slq-hub-dialogue)

say() { printf '%s\n' "$*"; }
fail() { printf 'haru-test: %s\n' "$*" >&2; exit 1; }

type=q8_0
user_wav=
ask=yes
for arg in "$@"; do
    case "$arg" in
        --yes) ask=no ;;
        f16 | q8_0 | q6_k | q5_k | q4_k) type=$arg ;;
        *.wav) user_wav=$arg ;;
        -h | --help) sed -n '2,21p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
        *) fail "there is no option $arg: give f16, q8_0, q6_k, q5_k or q4_k, a .wav file, or --yes" ;;
    esac
done
case "$type" in
    f16) size_gb=11 ;;
    q8_0) size_gb=7 ;;
    *) size_gb=6 ;;
esac
file="Haru-4B-$(printf '%s' "$type" | tr '[:lower:]' '[:upper:]').gguf"

[ "$(id -u)" -eq 0 ] || fail "run it as root: sudo bash $0"
command -v docker >/dev/null || fail "docker is not installed"
command -v python3 >/dev/null || fail "python3 is not installed"
[ -e /dev/dri ] || fail "there is no /dev/dri: no graphics card for Vulkan"
[ -z "$user_wav" ] || [ -f "$user_wav" ] || fail "there is no file $user_wav"

render_gid=$(sed -n 's/^RENDER_GID=//p' "$HUB_ROOT/.env" 2>/dev/null | tail -n 1)
[ -n "$render_gid" ] || render_gid=$(getent group render | cut -d: -f3)
[ -n "$render_gid" ] || fail "no render group: neither RENDER_GID in $HUB_ROOT/.env nor a group called render"

mkdir -p "$MODELS"
if [ -z "$(find "$MODELS" -name "$file" -size +1G 2>/dev/null | head -n 1)" ]; then
    free_gb=$(( $(df -Pk "$MODELS" | awk 'NR == 2 {print $4}') / 1024 / 1024 ))
    need_gb=$(( size_gb + 3 ))
    [ "$free_gb" -ge "$need_gb" ] || fail "$file needs about ${size_gb} GB and the disk has ${free_gb} GB free (need $need_gb)"
    say "Haru-4B ($type) is fetched first: about ${size_gb} GB into $MODELS (${free_gb} GB free)."
fi

running=()
for c in "${GPU_CONTAINERS[@]}"; do
    if [ "$(docker inspect -f '{{.State.Running}}' "$c" 2>/dev/null || true)" = true ]; then running+=("$c"); fi
done
if [ "$ask" = yes ]; then
    say "This stops ${running[*]:-nothing} for a few minutes - chats and pictures wait meanwhile - and starts it again."
    read -r -p "Go on? [y/N] " answer
    case "$answer" in y | Y | j | J | yes | ja) ;; *) say "Nothing done."; exit 0 ;; esac
fi

work=$(mktemp -d /tmp/haru-test.XXXXXX)
restore() {
    status=$?
    docker rm -f slq-hub-haru-test >/dev/null 2>&1 || true
    if [ "${#running[@]}" -gt 0 ]; then
        say "Starting ${running[*]} again."
        docker start "${running[@]}" >/dev/null || say "haru-test: could not start ${running[*]} - run: docker start ${running[*]}"
    fi
    rm -rf "$work"
    exit "$status"
}
trap restore EXIT
trap 'exit 130' INT TERM

if [ "${#running[@]}" -gt 0 ]; then
    say "Stopping ${running[*]} to free the card."
    docker stop -t 30 "${running[@]}" >/dev/null
fi

# The user's side: a recording of theirs at 24 kHz, or 20 s of silence that Haru opens the conversation into.
if [ -n "$user_wav" ]; then
    cp "$user_wav" "$work/user.wav"
    first=()
else
    python3 - "$work/user.wav" <<'EOF'
import sys, wave
with wave.open(sys.argv[1], "wb") as w:
    w.setnchannels(1)
    w.setsampwidth(2)
    w.setframerate(24000)
    w.writeframes(b"\0\0" * 24000 * 20)
EOF
    first=(--speak-first)
fi

cat > "$work/inner.sh" <<EOF
set -euo pipefail
export DEBIAN_FRONTEND=noninteractive
echo "Installing Vulkan (Mesa RADV) and speech.cpp $SPEECH_CPP in the container ..."
apt-get update -qq
apt-get install -y -qq --no-install-recommends curl ca-certificates unzip libvulkan1 mesa-vulkan-drivers vulkan-tools \
    lame >/dev/null
echo "== Vulkan"
vulkaninfo --summary 2>/dev/null | grep -E 'deviceName|driverName|driverInfo' || echo "vulkaninfo saw no device"
curl -fsSL "https://raw.githubusercontent.com/nyosegawa/speech.cpp/v$SPEECH_CPP/install.sh" \
    | bash -s -- --version "$SPEECH_CPP" --no-modify-path >/dev/null
speech=/root/.local/bin/speech
echo "== speech.cpp's devices"
"\$speech" devices
echo "== Haru-4B ($type)"
"\$speech" pull "haru-4b:$type" >/dev/null
set +e
"\$speech" talk "haru-4b:$type" --device gpu --seed 7 --max-seconds 120 --language en --name Haru --gender female \\
    --persona "Haru is a friendly, curious woman who likes to chat about everyday things." \\
    --other-name Søren --relationship "Old friends." --situation "A relaxed phone call on a Sunday." \\
    ${first[*]:-} -o /work/reply.wav /work/user.wav > /work/text.txt 2> /work/stderr.txt
status=\$?
set -e
cat /work/stderr.txt
[ "\$status" -eq 0 ] || exit "\$status"
lame --quiet -b 96 /work/reply.wav /work/reply.mp3
EOF

say "Running Haru-4B ($type) on the card through Vulkan ..."
docker run --rm --name slq-hub-haru-test --device /dev/dri --group-add video --group-add "$render_gid" \
    -e SPEECH_MODEL_DIR=/models -v "$MODELS:/models" -v "$work:/work" "$IMAGE" bash /work/inner.sh
# Fetched as root in the container: the model files are the Hub's, which uses them for Talk with Haru (0.131.0) and
# deletes them from Settings -> Models.
chown -R "$(stat -c %u:%g "$HUB_ROOT/models")" "$MODELS"

say "== What Haru said"
sed 's/^/  /' "$work/text.txt"

# The verdict, and the reply beside the speech samples in Settings -> Assistant -> Sound (selftest --speech replaces
# them all on its next run).
python3 - "$work" "$SAMPLES" "$type" "${first[*]:-}" <<'EOF'
import json, os, re, shutil, sys, time
work, samples, kind, first = sys.argv[1:5]
err = open(os.path.join(work, "stderr.txt"), encoding="utf-8", errors="replace").read()
text = open(os.path.join(work, "text.txt"), encoding="utf-8", errors="replace").read().strip()
m = re.search(r"([0-9.]+) s of audio in ([0-9]+) frames, computed in ([0-9.]+) s, RTFx ([0-9.]+)", err)
seconds = compute = rtfx = None
if m:
    seconds, compute, rtfx = float(m.group(1)), float(m.group(3)), float(m.group(4))
    step = compute / int(m.group(2)) * 1000
    if rtfx >= 1.5:
        verdict = "keeps up with room to spare"
    elif rtfx >= 1.1:
        verdict = "keeps up, but only just - a live conversation may fall behind"
    else:
        verdict = "too slow for a live conversation"
    print(f"== Result: {seconds:.1f} s of audio in {compute:.1f} s - RTFx {rtfx:.2f}, about {step:.0f} ms a step "
          f"(a step must take less than 133 ms): {verdict}.")
else:
    print("== Result: speech.cpp did not say how fast it was - its lines are above.")
if not os.path.isdir(samples):          # made here: the Hub's, as data/ is - it writes its own samples into it
    os.makedirs(samples)
    up = os.stat(os.path.dirname(samples.rstrip("/")))
    os.chown(samples, up.st_uid, up.st_gid)
name = f"speech-haru-4b-{kind}.mp3"
shutil.copyfile(os.path.join(work, "reply.mp3"), os.path.join(samples, name))
path = os.path.join(samples, "speech.json")
try:
    meta = json.load(open(path, encoding="utf-8"))
except (OSError, ValueError):
    meta = {"at": time.strftime("%Y-%m-%dT%H:%M:%S%z")}
# this type's earlier run gives way; another type's stays beside it, to be compared (Søren: "Prøv F16 først")
meta["samples"] = [s for s in meta.get("samples") or [] if s.get("model") != f"haru-4b:{kind}"]
how = "speaking first, to silence" if first else "listening to your recording"
meta["samples"].append({"file": name, "model": f"haru-4b:{kind}", "text": text[:400] or "(said nothing)",
                        "name": f"Haru-4B ({kind.upper()}), speech.cpp on Vulkan - {how}",
                        "seconds": seconds, "compute": compute,
                        "factor": round(compute / seconds, 2) if seconds and compute else None})
json.dump(meta, open(path, "w", encoding="utf-8"), indent=1)
st = os.stat(samples)                    # the Hub (uid 1000) rewrites them on its next selftest --speech
for f in (path, os.path.join(samples, name)):
    os.chown(f, st.st_uid, st.st_gid)
print(f"Listen to it in Settings -> Assistant -> Sound: {name}.")
EOF
