"""Build a single offline application. Requires Python, cargo and the wasm32 standard library."""
import base64
import hashlib
import json
import struct
import subprocess
import sys
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def pack(data):
    return base64.b64encode(data).decode("ascii")


def encode(tape):
    # Encode per-feed differences to keep the four-day download small.
    last = (0, 0, 0)
    out = bytearray()
    for row in struct.iter_unpack("<III", tape):
        out.extend(struct.pack("<iii", *(a-b for a,b in zip(row,last))))
        last = row
    return pack(zlib.compress(out, level=7))


def main():
    data = ROOT / "data"
    sources = json.loads((data / "sources.json").read_text())["days"]
    if any(not (data / spec['file']).exists() for spec in sources.values()):
        subprocess.run([sys.executable, "tools/data.py"], cwd=ROOT, check=True)
    subprocess.run(["cargo", "build", "--locked", "--release", "--lib",
                    "--target", "wasm32-unknown-unknown"], cwd=ROOT, check=True)
    wasm = ROOT / "target/wasm32-unknown-unknown/release/offset.wasm"
    payload = {}
    for day, spec in sources.items():
        raw = (data / spec["file"]).read_bytes()
        if hashlib.sha256(raw).hexdigest() != spec["sha256"]:
            raise ValueError(f"Unexpected data for {day}")
        payload[day] = encode(raw)
    web = ROOT / "web"
    html = (web / "index.html").read_text()
    for key, value in {
        "CSS": (web / "style.css").read_text(),
        "APP": (web / "app.js").read_text(),
        "WASM": pack(wasm.read_bytes()),
        "TAPES": json.dumps(payload),
    }.items():
        assert html.count(f"@@{key}@@") == 1
        html = html.replace(f"@@{key}@@", value)
    path = ROOT / "dist/offset.html"
    path.parent.mkdir(exist_ok=True)
    path.write_text(html)
    print(f"{path}  {path.stat().st_size:,} bytes")


if __name__ == "__main__":
    main()
