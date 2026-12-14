"""Check each DR shader independently on the same scene and camera."""
import json
from pathlib import Path
import subprocess
import tempfile

root = Path(__file__).resolve().parent
demo = root / "examples/dr-room"
mapping = json.loads((demo / "room.json").read_text())
with tempfile.TemporaryDirectory() as tmp:
    config = Path(tmp) / "mapping.json"
    image = Path(tmp) / "frame.png"

    def render(materials):
        config.write_text(json.dumps(materials))
        subprocess.run([root / "alaya", "dr", demo / "LivingRoom1970s.alaya", config,
                        image, "--height", "240", "--grid", "2"], check=True)
        return image.read_bytes()

    baseline = render({})
    for name in ["wood", "marble", "brick", "ceramic"]:
        selected = {k:v for k,v in mapping.items() if v["shader"] == name}
        assert selected and render(selected) != baseline, name
        print("PASS", name, flush=True)
    assert render(mapping) == render(mapping), "inconsistent output"
    print("PASS deterministic render")
