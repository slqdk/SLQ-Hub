# Talk with Haru (0.131.0): speech.cpp's `speech serve` holds a spoken conversation with Haru-4B - a model that
# listens and speaks at the same time - on the RX 7900 XTX through Vulkan (Mesa's RADV), and a small supervisor
# (dialogued.py) starts and stops it when the Hub's GPU queue gives it the card or takes the card back. Measured on
# the VM with tools/haru-test.sh (2026-12-06, the same base image and packages): RADV NAVI31, F16 31 ms a step of
# 133 ms (RTFx 4.25), Q8_0 47 ms (2.86).
#
# Offline like the other model containers: the Hub downloads the model files into models/speechcpp, in speech.cpp's
# own layout (<repo>/<revision>/<file>), which the haru test filled too. The release is pinned by the SHA-256 its
# SHA256SUMS gives - the one speech.cpp's installer checks.
FROM ubuntu:24.04

ARG SPEECH_CPP=0.12.0
ARG SPEECH_CPP_SHA256=e218b2087448d8e6b85f281ff0ba9dc7ea3c600c35a7ded033139b6ffcb70c71

ENV DEBIAN_FRONTEND=noninteractive \
    PYTHONUNBUFFERED=1 \
    NO_COLOR=1 \
    SPEECH_NO_UPDATE_CHECK=1 \
    SPEECH_MODEL_DIR=/models/speechcpp \
    DIALOGUE_MODELS=/models/speechcpp

# The Vulkan loader and Mesa's drivers (RADV for the card); speech is linked against libvulkan.so.1 and libc alone.
RUN apt-get update && apt-get install -y --no-install-recommends \
        ca-certificates curl unzip python3 libvulkan1 mesa-vulkan-drivers \
    && rm -rf /var/lib/apt/lists/*

RUN curl -fsSL -o /tmp/speech.zip \
        "https://github.com/nyosegawa/speech.cpp/releases/download/v${SPEECH_CPP}/speech-${SPEECH_CPP}-linux-x64-vulkan.zip" \
    && echo "${SPEECH_CPP_SHA256}  /tmp/speech.zip" | sha256sum -c - \
    && mkdir -p /opt/speech && unzip -q /tmp/speech.zip -d /opt/speech && rm /tmp/speech.zip \
    && /opt/speech/speech --version | grep -q "^speech.cpp ${SPEECH_CPP},"

COPY dialogued.py /opt/dialogued/dialogued.py
# As uid 1000 (the image's user "ubuntu"), like the Hub: Mesa keeps its shader cache in its home.
USER 1000:1000
WORKDIR /home/ubuntu
EXPOSE 7400 7401
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s \
    CMD python3 -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:7400/health', timeout=4)" || exit 1
CMD ["python3", "/opt/dialogued/dialogued.py"]
