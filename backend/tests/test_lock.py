"""0.120.1: the Hub image installs every package pinned, and FastAPI's own telemetry is off.

0.120.0 did not start on the VM: the rebuild took opentelemetry-api 1.46.0 (released the afternoon before), whose
get_logger takes no positional arguments, and FastAPI 0.159.1's telemetry calls it with three on every request.
"""
from __future__ import annotations

import re
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]


def pins(path: Path) -> dict[str, str]:
    out = {}
    for line in path.read_text().splitlines():
        m = re.match(r"^([A-Za-z0-9_.\-]+)(?:\[[^\]]*\])?==([^\s;#]+)", line.strip())
        if m:
            out[m.group(1).lower().replace("_", "-")] = m.group(2)
    return out


def test_the_image_installs_the_lock_and_the_lock_holds_every_direct_requirement_as_named():
    docker = (BACKEND / "Dockerfile").read_text()
    assert "pip install -r /app/requirements.lock" in docker and "pip install -r /app/requirements.txt" not in docker
    direct, lock = pins(BACKEND / "requirements.txt"), pins(BACKEND / "requirements.lock")
    assert direct and len(lock) > len(direct)
    for name, version in direct.items():
        assert lock.get(name) == version, f"{name}: requirements.txt says {version}, the lock {lock.get(name)}"
    assert lock["opentelemetry-api"].startswith("1.45.")        # 1.46.0 stopped the Hub (above); 1.45.3 since 0.133.1
    for line in (BACKEND / "requirements.lock").read_text().splitlines():
        line = line.strip()
        assert not line or line.startswith("#") or "==" in line, f"not pinned: {line}"


def test_fastapis_own_telemetry_is_off(app):
    from app.main import TELEMETRY_OFF
    assert all(v is False for v in TELEMETRY_OFF.values())
    assert {k: app._telemetry[k] for k in TELEMETRY_OFF} == TELEMETRY_OFF
