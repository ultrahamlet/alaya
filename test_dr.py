"""Check each dr_sbcl shader of the room demo independently. Needs SBCL and DR_HOME."""
import os
import re
import subprocess
import tempfile
from pathlib import Path

root = Path(__file__).resolve().parent
demo = root / "examples/dr-room"
text = (demo / "LivingRoom1970s.alaya").read_text()
text = text.replace("(height 750) (spp 128)", "(height 240) (spp 4)")
env = {**os.environ, "BACKEND": os.environ.get("BACKEND", "cpu"), "ALAYA_STRICT_GPU": "1"}
# A shader clause sits between the metallic value and the material's closing parenthesis.
clause = re.compile(r' \(shader "(\w+)".*\)(?=\)$)', re.M)

with tempfile.TemporaryDirectory(dir=demo) as tmp:
    scene, image = Path(tmp) / "Room.alaya", Path(tmp) / "frame.png"

    def render(keep):
        chosen = clause.sub(lambda m: m.group(0) if m.group(1) in keep else "", text)
        scene.write_text(chosen.replace('(mesh "assets/', '(mesh "../assets/'))
        subprocess.run([root / "alaya", scene, image], check=True, env=env)
        return image.read_bytes()

    names = ["wood", "marble", "brick", "ceramic"]
    assert sorted(set(clause.findall(text))) == sorted(names)
    baseline = render([])
    for name in names:
        assert render([name]) != baseline, name
        print("PASS", name, flush=True)
    assert render(names) == render(names), "inconsistent output"
    print("PASS deterministic render")
