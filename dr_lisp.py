"""dr_sbcl surface and volume shaders for Alaya.

CPU: shader cores are loaded at run time (core_table, core_paths, build_core).
CUDA and Metal: .lisp sources are translated to C and compiled in (header).
"""
import json
import math
import os
import re
import shutil
import subprocess
import sys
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


def source_file(spec):
    """The .lisp source: a Path as given by the scene, or a bare name in DR_HOME/shader."""
    if isinstance(spec, Path):
        path = spec
    elif re.fullmatch(r"[A-Za-z0-9_-]+", spec):
        path = dr_home()/"shader"/(spec+".lisp")
    else:
        raise ValueError("invalid shader name "+spec)
    if not path.is_file():
        raise ValueError(f"shader source not found: {path}")
    return path


def shader_name(spec):
    """The name a shader has inside a core."""
    if isinstance(spec, Path):
        found = re.search(r"\(make-shader\s+([A-Za-z0-9_-]+)", spec.read_text()) if spec.is_file() else None
        spec = found.group(1) if found else spec.stem
    if not re.fullmatch(r"[A-Za-z0-9_-]+", spec):
        raise ValueError("invalid shader name "+spec)
    return spec.lower().replace("-", "_")


def split_params(material, params):
    """Separate the Pg placement options from the shader's own parameters."""
    space = {"space-scale": [1.], "space-axes": [0., 1., 2.]}
    own = []
    for key, values in params:
        key = key.lower()
        if not all(map(math.isfinite, values)):
            raise ValueError(f"{material}: wrong value for {key}")
        if key in space:
            if len(values) != len(space[key]):
                raise ValueError(f"{material}: wrong value for {key}")
            if key == "space-axes" and any(v not in (0, 1, 2) for v in values):
                raise ValueError(f"{material}: space-axes takes 0, 1 or 2")
            space[key] = values
        else:
            own.append((key, values))
    return own, space["space-scale"][0], [int(v) for v in space["space-axes"]]


def sqm_dist():
    """Folder with the shader ABI files: Alaya's own copy, or SQM_DIST to use another."""
    dist = Path(os.environ.get("SQM_DIST") or ROOT/"dr_abi").expanduser()
    if not all((dist/name).is_file() for name in ("dr_shader.h", "dr_shader_abi.h", "dr_shader_tls.c",
                                                   "noise.h", "noise.cpp")):
        raise ValueError(f"shader ABI files not found at {dist}")
    return dist.resolve()


def default_cores():
    """Cores for bare shader names: DR_CORE, or the one built in dr_sbcl."""
    listed = os.environ.get("DR_CORE")
    if listed:
        return [Path(p).expanduser() for p in listed.split(":") if p]
    home = Path(os.environ.get("DR_HOME", Path.home()/"Projects/dr_sbcl")).expanduser()
    return [home/"lib/shader.core"]


# Runs in its own process, so a core rebuilt later is never read from a stale mapping.
CATALOG = """
import ctypes, json, re, subprocess, sys
found = {}
# A core links against its host's two globals. Only its metadata is read here.
ctypes.CDLL(sys.argv[1], ctypes.RTLD_GLOBAL)
for path in sys.argv[2:]:
    flag = '-gU' if sys.platform == 'darwin' else '-D'
    listing = subprocess.run(['nm', flag, path], capture_output=True, text=True, check=True).stdout
    lib = ctypes.CDLL(path)
    def text(symbol):
        f = getattr(lib, symbol)
        f.restype = ctypes.c_char_p
        return f().decode()
    for name in re.findall(r' T _?_key_(\\w+)$', listing, re.M):
        if name not in found:
            names, kinds = text('_sym_'+name).lower().split(), text('_cls_'+name).split()
            found[name] = dict(kind=text('_key_'+name), params=dict(zip(names, kinds)),
                               loads=len(names) == len(kinds))
print(json.dumps(found))
"""
_catalog = {}


def catalog(cores=None):
    """{shader name: {kind, params: {name: f, p, c or s}}} read from cores, or the default ones."""
    cores = [p.resolve() for p in (default_cores() if cores is None else cores) if p.is_file()]
    stamp = tuple((str(p), p.stat().st_mtime_ns) for p in cores)
    if stamp not in _catalog:
        found = {}
        if cores:
            with tempfile.TemporaryDirectory(prefix="drcat-") as tmp:
                stub, lib = Path(tmp)/"stub.c", Path(tmp)/"stub.so"
                stub.write_text('#include "dr_shader_tls.c"\nDRSTF stf;\n')
                subprocess.run(["cc", "-std=c11", "-shared", "-fPIC", "-I"+str(sqm_dist()),
                                str(stub), "-o", str(lib)], check=True)
                run = subprocess.run([sys.executable, "-c", CATALOG, str(lib), *map(str, cores)],
                                     capture_output=True, text=True, timeout=60)
            if run.returncode:
                raise ValueError("cannot read shader core: "+run.stderr[-300:])
            # The renderer refuses a shader whose parameter metadata is inconsistent.
            found = {name: entry for name, entry in json.loads(run.stdout).items() if entry.pop("loads")}
        _catalog[stamp] = found
    return _catalog[stamp]


def core_paths(scene):
    """Cores to load, first match wins: next to a scene's .lisp, then DR_CORE or dr_sbcl's."""
    paths = []
    bindings = list(scene.shaders.values()) + list(scene.bumps.values())
    bindings += [(entry[0], entry[1]) for entry in scene.displacements.values()]
    bindings += [(v.source, v.params) for v in scene.volumes.values()]
    for spec in dict.fromkeys(spec for spec, _ in bindings if isinstance(spec, Path)):
        core = spec.with_suffix(".core")
        if not core.is_file():
            # A scene's own shader has no core yet: build it once. An existing core is never replaced.
            build_core(core, [str(source_file(spec))])
            print(f"built {core}", file=sys.stderr)
        elif spec.is_file() and spec.stat().st_mtime > core.stat().st_mtime:
            print(f"warning: {spec.name} is newer than {core.name}; rebuild it with ./alaya core {core} {spec}",
                  file=sys.stderr)
        paths.append(core)
    paths += default_cores()
    found = []
    for path in paths:
        if path.is_file() and path.resolve() not in found:
            found.append(path.resolve())
    if not found:
        raise ValueError("no shader core found (" + ", ".join(map(str, paths))
                         + "); set DR_CORE or build one with ./alaya core")
    if any(":" in str(p) for p in found):
        raise ValueError("core paths cannot contain ':'")
    return found


def core_table(scene):
    """drcore.inc: surface, bump and displacement shader bindings by material slot, then volumes."""
    slots = list(scene.materials)
    lines, rows, bump_rows, displacement_rows = [], [], [], []
    for i, (material, (spec, params)) in enumerate(scene.shaders.items()):
        own, scale, axes = split_params(material, params)
        entries = ", ".join('{"%s", %d, {%s}}' % (key.upper(), len(values), ", ".join(repr(float(v)) for v in values))
                            for key, values in own)
        lines.append(f"static const CoreParam coreParams{i}[] = {{{entries or '{nullptr, 0, {0}}'}}};")
        rows.append(f'  {{{slots.index(material)}, "{shader_name(spec)}", coreParams{i}, {len(own)}, {float(scale)!r}, {{{axes[0]}, {axes[1]}, {axes[2]}}}}}')
    for i, (material, (spec, params)) in enumerate(scene.bumps.items()):
        entries = ", ".join('{"%s", %d, {%s}}' % (key.upper(), len(values), ", ".join(repr(float(v)) for v in values))
                            for key, values in params)
        lines.append(f"static const CoreParam bumpParams{i}[] = {{{entries or '{nullptr, 0, {0}}'}}};")
        bump_rows.append(f'  {{{slots.index(material)}, "{shader_name(spec)}", bumpParams{i}, {len(params)}}}')
    for i, (material, (spec, params, amplitude, lipschitz)) in enumerate(scene.displacements.items()):
        entries = ", ".join('{"%s", %d, {%s}}' % (key.upper(), len(values), ", ".join(repr(float(v)) for v in values))
                            for key, values in params)
        lines.append(f"static const CoreParam displacementParams{i}[] = {{{entries or '{nullptr, 0, {0}}'}}};")
        displacement_rows.append(f'  {{{slots.index(material)}, "{shader_name(spec)}", displacementParams{i}, {len(params)}, {float(amplitude)!r}, {float(lipschitz)!r}}}')
    volume_rows = ["  {-1, nullptr, nullptr, 0}"]
    for i, v in enumerate(scene.volumes.values()):
        entries = ", ".join('{"%s", %d, {%s}}' % (key.upper(), len(values), ", ".join(repr(float(x)) for x in values))
                            for key, values in v.params)
        lines.append(f"static const CoreParam volumeParams{i}[] = {{{entries or '{nullptr, 0, {0}}'}}};")
        volume_rows.append(f'  {{{len(slots)+i}, "{shader_name(v.source)}", volumeParams{i}, {len(v.params)}}}')
    volume_decl = "static const CoreBump coreVolumes[] = {\n" + ",\n".join(volume_rows) + "\n};\n"
    # Keep the table defined even when a scene has no bump shaders; the CPU
    # host includes it unconditionally.
    bump_decl = "static const CoreBump coreBumps[] = {\n" + (",\n".join(bump_rows) if bump_rows else "  {-1, nullptr, nullptr, 0}") + "\n};\n"
    displacement_decl = "static const CoreDisplacement coreDisplacements[] = {\n" + (",\n".join(displacement_rows) if displacement_rows else "  {-1, nullptr, nullptr, 0, 0, 0}") + "\n};\n"
    return "\n".join(lines) + "\nstatic const CoreMaterial coreMaterials[] = {\n" + ",\n".join(rows) + "\n};\n" + bump_decl + displacement_decl + volume_decl


def build_core(out, items):
    """Build shaders (bare dr_sbcl names or .lisp files) into one core file."""
    files = [source_file(Path(item).resolve() if item.endswith(".lisp") else item) for item in items]
    command, env = sbcl()
    env["DR_HOME"] = str(dr_home())
    with tempfile.TemporaryDirectory(prefix="drcore-") as tmp:
        run = subprocess.run([*command, "--script", str(ROOT/"dr_build.lisp"), tmp+"/", *map(str, files)],
                             env=env, capture_output=True, text=True, timeout=1800)
        names = re.findall(r"^ALAYA-SHADER (\S+)$", run.stdout, re.M)
        built = Path(tmp)/"out.core"
        missing = [n for n in names if not (Path(tmp)/(n+".o")).is_file()]
        if run.returncode or not built.is_file() or missing or len(names) < len(files):
            raise ValueError(f"core build failed {missing}\n{(run.stderr or run.stdout)[-3000:]}")
        out = Path(out)
        out.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(built, out)
        out.chmod(0o755)
    return names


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


def rewrite(name, code, kind="surface"):
    """Keep the shader's functions and point them at Alaya's runtime."""
    if f'char *_key_{name} ()\n{{\nreturn "{kind}";' not in code:
        raise ValueError(f"{name}: expected a :{kind} shader here")
    symbols = re.search(rf'_sym_{name} \(\)\s*{{\s*return "([^"]*)"', code).group(1).split()
    classes = re.search(rf'_cls_{name} \(\)\s*{{\s*return "([^"]*)"', code).group(1).split()
    if len(symbols) > MAX_ARGS or any(c not in ("f", "p", "c") for c in classes):
        raise ValueError(f"{name}: up to {MAX_ARGS} float, point or color parameters are supported")
    body = code[code.index(f"void _init_{name} ()"):]
    if kind == "volume":
        body = body.replace("sgv->volumeArgs", "sgv->surfaceArgs")
        if re.search(r"\b(?:lightsel|diffuse|specular|phong)_\(", body):
            raise ValueError(f"{name}: a volume shader cannot look at lights; the renderer lights the volume")
    body = body.replace(f"void _init_{name} ()", "FN void init(Context *sgv)", 1)
    body = body.replace(f"void _shader_{name} ()", "FN void shade(Context *sgv)", 1)
    body = re.sub(r"\(\*stf\.(\w+)\)\s*\(\s*\)", r"\1_(sgv)", body)
    body = re.sub(r"\(\*stf\.(\w+)\)\s*\(", r"\1_(sgv, ", body)
    return dict(zip((s.lower() for s in symbols), classes)), body


def metal_body(name, body):
    """Adapt the generated C to the thread address space and the MSL runtime."""
    # The shared runtime has no Metal implementation for string arguments.
    if re.search(r'"|\bString\b|\b(?:transform|texture)_\s*\(', body):
        raise ValueError(f"{name}: string arguments and string-based shader hooks are not supported on Metal")
    body = body.replace("sgv->surfaceArgs", "sgv->store")
    return re.sub(r"\bContext \*", "LOCAL Context *", body)


def header(scene, *, metal=False):
    """C++ for every shader the scene's materials and volumes use."""
    slots = list(scene.materials)
    resolved = {material: (source_file(spec), params) for material, (spec, params) in scene.shaders.items()}
    volumes = {name: (source_file(v.source), v.params) for name, v in scene.volumes.items()}
    used = sorted({entry[0] for entry in [*resolved.values(), *volumes.values()]})
    clash = {entry[0] for entry in resolved.values()} & {entry[0] for entry in volumes.values()}
    if clash:
        raise ValueError(f"{clash.pop().name} is used as a material and as a volume")
    translated = translate(used)
    ids, args, bodies, lines = {}, {}, {}, []
    for index, file in enumerate(used):
        name, code = translated[file]
        ids[file] = index
        kind = "volume" if any(file == entry[0] for entry in volumes.values()) else "surface"
        args[file], body = rewrite(name, code, kind)
        bodies[file] = body
        if metal:
            body = metal_body(name, body)
        lines.append(f"namespace shader{index} {{  // {file.name}\n{body}\n}}")
    lines.append("FN int shaderFor(int slot) {\n  switch (slot) {")
    for material, (file, _) in resolved.items():
        lines.append(f"    case {slots.index(material)}: return {ids[file]};")
    lines.append("    default: return -1;\n  }\n}")
    lit = [slots.index(m) for m, (file, _) in resolved.items()
           if re.search(r"\b(?:lightsel|diffuse|specular|phong)_\(", bodies[file])]
    lines.append("FN bool usesLights(int slot) { return " + (" || ".join(f"slot == {i}" for i in lit) or "false") + "; }")
    lines.append("FN_ONCE void run(int slot, LOCAL Context *sgv) {\n  switch (slot) {")
    param_store = "store" if metal else "surfaceArgs"
    bound = [(slots.index(material), material, *entry) for material, entry in resolved.items()]
    if volumes:
        # Surface shaders reach volumes through their shadow rays. In one function that would be recursion.
        bound += [None, *((len(slots)+i, name, *entry) for i, (name, entry) in enumerate(volumes.items()))]
    for entry in bound:
        if entry is None:
            lines.append("    default: break;\n  }\n}\nFN void runVolume(int slot, LOCAL Context *sgv) {\n  switch (slot) {")
            continue
        slot, material, file, params = entry
        lines.append(f"    case {slot}: {{\n      shader{ids[file]}::init(sgv);")
        order = list(args[file])
        own, scale, axes = split_params(material, params)
        for key, values in own:
            if key not in order:
                raise ValueError(f"{material}: {file.name} has no parameter {key}; it has {', '.join(order)}")
            if len(values) != (1 if args[file][key] == "f" else 3):
                raise ValueError(f"{material}: wrong value for {key}")
            for i, value in enumerate(values):
                lines.append(f"      sgv->{param_store}[{order.index(key)}][{i}] = {float(value)!r}f;")
        if scale != 1 or axes != [0, 1, 2]:
            # Solid textures read Pg, so this sets their size and grain direction.
            lines.append("      { const float q[3] = {sgv->Pg[0], sgv->Pg[1], sgv->Pg[2]};")
            lines += [f"        sgv->Pg[{i}] = q[{axis}] * {float(scale)!r}f;" for i, axis in enumerate(axes)]
            lines.append("      }")
        lines.append(f"      shader{ids[file]}::shade(sgv);\n      break;\n    }}")
    lines.append("    default: break;\n  }\n}")
    # Device surface runtime calls these unconditionally when ALAYA_LISP is
    # enabled. Displacement-only scenes have no bump bindings, so provide the
    # inert device implementation here (CPU bindings are supplied by dr_host).
    lines += ["FN bool bumpFor(int) { return false; }",
              "FN void bump(int, LOCAL Context *, F, F) {}"]
    return "\n".join(lines)+"\n"


if __name__ == "__main__":
    if len(sys.argv) < 3:
        sys.exit("usage: ./alaya core OUT.core SHADER...   (dr_sbcl shader names or .lisp files)")
    try:
        built = build_core(sys.argv[1], sys.argv[2:])
    except ValueError as exc:
        sys.exit(str(exc))
    print(f"{sys.argv[1]}: {' '.join(built)}")
