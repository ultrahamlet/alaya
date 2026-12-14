"""Turn dr_sbcl .lisp surface shaders into a header for the CPU and CUDA renderers."""
import math
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
MAX_ARGS = 32


def dr_home():
    home = Path(os.environ.get("DR_HOME", Path.home()/"Projects/dr_sbcl")).expanduser()
    if not (home/"interface/shader.lisp").is_file():
        raise ValueError(f"dr_sbcl not found at {home}; set DR_HOME")
    return home.resolve()


def sbcl():
    env = dict(os.environ)
    exe = env.get("SBCL") or shutil.which("sbcl")
    local = Path.home()/".local/sbcl/usr"
    if not exe and (local/"bin/sbcl").is_file():
        exe = str(local/"bin/sbcl")
        env["SBCL_HOME"] = str(local/"lib/sbcl")
    if not exe:
        raise ValueError("sbcl not found; set SBCL")
    core = Path(env.get("SBCL_HOME", ""))/"sbcl.core"
    return [exe, *(["--core", str(core)] if core.is_file() else [])], env


def source_file(name, scene_dir):
    """A .lisp path is relative to the scene; a bare name comes from DR_HOME/shader."""
    if name.endswith(".lisp"):
        path = (scene_dir/name).resolve()
    elif re.fullmatch(r"[A-Za-z0-9_-]+", name):
        path = dr_home()/"shader"/(name+".lisp")
    else:
        raise ValueError("invalid shader name "+name)
    if not path.is_file():
        raise ValueError(f"shader source not found: {path}")
    return path


def translate(files):
    """Return {source file: (shader name, C text)}."""
    command, env = sbcl()
    env["DR_HOME"] = str(dr_home())
    result = {}
    for file in files:
        with tempfile.TemporaryDirectory(prefix="drc-") as tmp:
            run = subprocess.run([*command, "--script", str(ROOT/"dr_export.lisp"), tmp+"/", str(file)],
                                 env=env, capture_output=True, text=True, timeout=120)
            names = re.findall(r"^ALAYA-SHADER (\S+)$", run.stdout, re.M)
            if run.returncode or len(names) != 1:
                raise ValueError(f"{file}: translation failed\n{(run.stderr or run.stdout)[-3000:]}")
            result[file] = names[0], (Path(tmp)/(names[0]+".c")).read_text()
    return result


def rewrite(name, code):
    """Keep the shader's functions and point them at Alaya's runtime."""
    if f'char *_key_{name} ()\n{{\nreturn "surface";' not in code:
        raise ValueError(f"{name}: only :surface shaders are supported")
    symbols = re.search(rf'_sym_{name} \(\)\s*{{\s*return "([^"]*)"', code).group(1).split()
    classes = re.search(rf'_cls_{name} \(\)\s*{{\s*return "([^"]*)"', code).group(1).split()
    if len(symbols) > MAX_ARGS or any(c not in ("f", "p", "c") for c in classes):
        raise ValueError(f"{name}: up to {MAX_ARGS} float, point or color parameters are supported")
    body = code[code.index(f"void _init_{name} ()"):]
    body = body.replace(f"void _init_{name} ()", "FN void init(Context *sgv)", 1)
    body = body.replace(f"void _shader_{name} ()", "FN void shade(Context *sgv)", 1)
    body = re.sub(r"\(\*stf\.(\w+)\)\s*\(\s*\)", r"\1_(sgv)", body)
    body = re.sub(r"\(\*stf\.(\w+)\)\s*\(", r"\1_(sgv, ", body)
    return dict(zip((s.lower() for s in symbols), classes)), body


def header(scene):
    """C++ for every shader the scene's materials use."""
    slots = list(scene.materials)
    used = sorted({entry[0] for entry in scene.shaders.values()})
    translated = translate(used)
    ids, args, lines = {}, {}, []
    for index, file in enumerate(used):
        name, code = translated[file]
        ids[file] = index
        args[file], body = rewrite(name, code)
        lines.append(f"namespace shader{index} {{  // {file.name}\n{body}\n}}")
    lines.append("FN int shaderFor(int slot) {\n  switch (slot) {")
    for material, (file, _) in scene.shaders.items():
        lines.append(f"    case {slots.index(material)}: return {ids[file]};")
    lines.append("    default: return -1;\n  }\n}")
    lines.append("FN void run(int slot, Context *sgv) {\n  switch (slot) {")
    for material, (file, params) in scene.shaders.items():
        lines.append(f"    case {slots.index(material)}: {{\n      shader{ids[file]}::init(sgv);")
        order = list(args[file])
        space = {"space-scale": [1.], "space-axes": [0., 1., 2.]}
        for key, values in params:
            key = key.lower()
            if key in space:
                if len(values) != len(space[key]) or not all(map(math.isfinite, values)):
                    raise ValueError(f"{material}: wrong value for {key}")
                if key == "space-axes" and any(v not in (0, 1, 2) for v in values):
                    raise ValueError(f"{material}: space-axes takes 0, 1 or 2")
                space[key] = values
                continue
            if key not in order:
                raise ValueError(f"{material}: {file.name} has no parameter {key}; it has {', '.join(order)}")
            if len(values) != (1 if args[file][key] == "f" else 3) or not all(map(math.isfinite, values)):
                raise ValueError(f"{material}: wrong value for {key}")
            for i, value in enumerate(values):
                lines.append(f"      sgv->surfaceArgs[{order.index(key)}][{i}] = {float(value)!r}f;")
        scale, axes = space["space-scale"][0], [int(v) for v in space["space-axes"]]
        if scale != 1 or axes != [0, 1, 2]:
            # Solid textures read Pg, so this sets their size and grain direction.
            lines.append("      { const float q[3] = {sgv->Pg[0], sgv->Pg[1], sgv->Pg[2]};")
            lines += [f"        sgv->Pg[{i}] = q[{axis}] * {float(scale)!r}f;" for i, axis in enumerate(axes)]
            lines.append("      }")
        lines.append(f"      shader{ids[file]}::shade(sgv);\n      break;\n    }}")
    lines.append("    default: break;\n  }\n}")
    return "\n".join(lines)+"\n"
