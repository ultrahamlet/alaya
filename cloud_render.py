"""Render an Alaya graph with a CPU volume specified in a companion JSON file."""
import argparse
import json
import math
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

from accelerator import check_cuda, device_code
from dr_core import resolve_core
from grade import develop
from graph import Curves, Graph, Spheres, compile_graph, has
from run import png
from scene_ir import read_scene
from sdf_render import generate, num, vec


def triplet(value):
    if not isinstance(value, list) or len(value) != 3:
        raise ValueError("expected a three-number vector")
    if any(type(x) not in (float, int) or not -10000 <= x <= 10000 for x in value):
        raise ValueError("vector entries must be finite and within ±10000")
    return value


def volume_bounds(bounds):
    lower, upper = (triplet(bounds[key]) for key in ("min", "max"))
    if any(a >= b for a, b in zip(lower, upper)):
        raise ValueError("volume bounds must have positive extent")
    return lower, upper


def lobe_entries(lobes, lower, upper):
    if not isinstance(lobes, list) or not 1 <= len(lobes) <= 96:
        raise ValueError("expected 1–96 cloud lobes")
    entries = []
    for lobe in lobes:
        center, radius = (triplet(lobe[key]) for key in ("center", "radius"))
        if min(radius) <= 0:
            raise ValueError("cloud radii must be positive")
        if any(c-r < a or c+r > b for c,r,a,b in zip(center,radius,lower,upper)):
            raise ValueError("cloud lobes must fit inside the volume bounds")
        entries.append(f"  {{{vec(center)}, {vec(radius)}}}")
    return entries


def sun_direction(settings):
    sun = triplet(settings["sun"])
    if not any(sun):
        raise ValueError("sun direction cannot be zero")
    return sun


def volume_source(settings):
    lower, upper = volume_bounds(settings["bounds"])
    seed = settings["seed"]
    if type(seed) is not int or not 0 <= seed < 2**32:
        raise ValueError("seed must be an unsigned 32-bit integer")
    sun = sun_direction(settings)
    entries = lobe_entries(settings["lobes"], lower, upper)
    return (
        f"constexpr F cloudMin={vec(lower)}, cloudMax={vec(upper)}, cloudSun={vec(sun)};\n"
        f"constexpr unsigned cloudSeed={seed}u;\n"
        "constexpr CloudLobe cloudLobes[]={\n" + ",\n".join(entries) + "\n};\n"
    )


def god_rays_source(config, bounds):
    lower, upper = volume_bounds(bounds)
    if not isinstance(config, dict) or set(config) - {
        "density", "bottom", "top", "intensity", "anisotropy", "cloud_shadows"
    }:
        raise ValueError("god_rays requires an object with supported settings")

    def number(key, default, low, high):
        value = config.get(key, default)
        if type(value) not in (float, int) or not low <= value <= high:
            raise ValueError(f"god_rays.{key} must be in [{low}, {high}]")
        return float(value)

    bottom = number("bottom", bounds["min"][2], bounds["min"][2], bounds["max"][2])
    top = number("top", bounds["max"][2], bottom, bounds["max"][2])
    if top <= bottom:
        raise ValueError("god_rays.top must be above god_rays.bottom")
    density = number("density", .012, 0, 1)
    intensity = number("intensity", .65, 0, 8)
    anisotropy = number("anisotropy", .72, 0, .95)
    shadow = config.get("cloud_shadows", True)
    if type(shadow) is not bool:
        raise ValueError("god_rays.cloud_shadows must be true or false")
    if density == 0:
        return ""
    return (
        "#define ALAYA_GOD_RAYS\n"
        f"constexpr F hazeMin={vec(lower)}, hazeMax={vec(upper)};\n"
        f"constexpr float hazeDensity={num(density)}, hazeBottom={num(bottom)}, "
        f"hazeTop={num(top)}, hazeIntensity={num(intensity)}, "
        f"hazeAnisotropy={num(anisotropy)};\n"
        f"constexpr bool hazeCloudShadows={str(shadow).lower()};\n"
    )


def shader_source(config, args, seed):
    legacy = config is None
    if legacy:
        phase = [
            speed * args.time * args.scale + ((seed >> (8 * i)) & 255) * .371
            for i, speed in enumerate(args.wind)
        ]
        if any(not math.isfinite(x) or abs(x) > 100000 for x in phase):
            raise ValueError("Invalid wind displacement")
        config = {
            "shader": "volumetriccloud",
            "params": {"phase": phase, "scale": args.scale, "coverage": args.coverage,
                       "density-gain": args.gain, "edge-width": args.edge},
        }
    symbol, tint, entries = shader_values(config)
    return (
        f'constexpr char drShaderName[] = "{symbol}";\n'
        f'constexpr bool drLegacyCloud = {str(legacy).lower()};\n'
        f'constexpr F drTint = {vec(tint)};\n'
        f'constexpr std::array<DRVolumeParam, {len(entries)}> drParams = {{{{\n'
        + ",\n".join(entries) + "\n}};\n"
    )


def shader_values(config, motion=None):
    if not isinstance(config, dict) or set(config) - {"shader", "params", "tint"}:
        raise ValueError("dr_volume accepts shader, params and tint")
    name = config.get("shader")
    identifier = r"[a-zA-Z][a-zA-Z0-9_-]{0,62}"
    if not isinstance(name, str) or not re.fullmatch(identifier, name):
        raise ValueError("Invalid DR volume shader name")
    params = config.get("params", {})
    if not isinstance(params, dict) or len(params) > 32:
        raise ValueError("dr_volume.params must be an object with up to 32 entries")
    if motion is None:
        motion = {}
    if not isinstance(motion, dict) or set(motion) - params.keys():
        raise ValueError("motion must map explicitly supplied point parameters to velocities")
    entries = []
    seen = set()
    for param, value in params.items():
        if not re.fullmatch(identifier, param) or param.lower() in seen:
            raise ValueError(f"Invalid or duplicate DR volume parameter {param!r}")
        seen.add(param.lower())
        components = value if isinstance(value, list) else [value]
        size = 3 if isinstance(value, list) else 1
        if len(components) != size or any(
            type(x) not in (float, int) or not -100000 <= x <= 100000
            for x in components
        ):
            raise ValueError(f"{param}: expected a finite number or three components within ±100000")
        values = ", ".join(repr(float(x)) for x in components)
        if param in motion:
            if size != 3:
                raise ValueError(f"{param}: motion requires a point parameter")
            velocity = ", ".join(repr(float(x)) for x in triplet(motion[param]))
            entries.append(f'    {{"{param.upper()}", {size}, {{{values}}}, {{{velocity}}}}}')
        else:
            entries.append(f'    {{"{param.upper()}", {size}, {{{values}}}}}')
    tint = triplet(config.get("tint", [1, 1, 1]))
    if any(not 0 <= x <= 1 for x in tint):
        raise ValueError("dr_volume.tint must be RGB within [0, 1]")
    symbol = name.lower().replace("-", "_")
    return symbol, tint, entries


def direct_light_settings(config):
    if not isinstance(config, dict) or set(config) - {"strength", "radius"}:
        raise ValueError("direct_light accepts strength and radius")
    strength, radius = (config.get(key, default) for key, default in [
        ("strength", 1.0), ("radius", .28)
    ])
    if type(strength) not in (int, float) or not 0 <= strength <= 100:
        raise ValueError("direct_light.strength must be in [0, 100]")
    if type(radius) not in (int, float) or not .01 <= radius <= 100:
        raise ValueError("direct_light.radius must be in [0.01, 100]")
    return strength, radius


def heat_haze_source(config):
    if not isinstance(config, dict) or "bounds" not in config or set(config) - {
        "bounds", "strength", "noise_scale", "velocity"
    }:
        raise ValueError("heat_haze requires bounds and accepts strength, noise_scale and velocity")
    lower, upper = volume_bounds(config["bounds"])
    strength = config.get("strength", .035)
    noise_scale = config.get("noise_scale", 2.4)
    velocity = triplet(config.get("velocity", [0, 0, 1.2]))
    if type(strength) not in (float, int) or not 0 <= strength <= .25:
        raise ValueError("heat_haze.strength must be in [0, 0.25]")
    if type(noise_scale) not in (float, int) or not .01 <= noise_scale <= 100:
        raise ValueError("heat_haze.noise_scale must be in [0.01, 100]")
    if strength == 0:
        return ""
    return (
        "#define ALAYA_HEAT_HAZE\n"
        f"constexpr F heatMin={vec(lower)}, heatMax={vec(upper)}, heatVelocity={vec(velocity)};\n"
        f"constexpr float heatStrength={num(strength)}, heatNoiseScale={num(noise_scale)};\n"
    )


def multi_volume_source(settings, grid_scale=1.):
    if set(settings) - {"sun", "volumes", "god_rays", "volume_bounce_samples", "heat_haze"}:
        raise ValueError("a multi-volume scene accepts sun, volumes, god_rays, volume_bounce_samples and heat_haze")
    bounce_samples = settings.get("volume_bounce_samples", 0)
    if type(bounce_samples) is not int or not 0 <= bounce_samples <= 8:
        raise ValueError("volume_bounce_samples must be an integer between 0 and 8")
    descriptors = settings["volumes"]
    if not isinstance(descriptors, list) or not 1 <= len(descriptors) <= 8:
        raise ValueError("volumes must contain 1–8 entries")
    names = set()
    for volume in descriptors:
        required = {"name", "bounds", "lobes", "dr_volume"}
        if (not isinstance(volume, dict) or not required <= volume.keys()
                or set(volume) - required - {"motion", "direct_light", "scatter_emission"}):
            raise ValueError("each volume requires name, bounds, lobes and dr_volume and may specify motion, direct_light and scatter_emission")
        name = volume["name"]
        if not isinstance(name, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", name) or name in names:
            raise ValueError("volume names must be valid and unique")
        if "motion" in volume and not isinstance(volume["motion"], dict):
            raise ValueError("motion must be an object")
        names.add(name)

    # Establish a stable accumulation order independent of the JSON order.
    data = ["#define ALAYA_MULTI_VOLUME",
            f"constexpr float volumeGridScale = {num(grid_scale)};"]
    configs = []
    use_direct_light = False
    use_scatter_emission = False
    for i, volume in enumerate(sorted(descriptors, key=lambda item: item["name"])):
        lower, upper = volume_bounds(volume["bounds"])
        lobes = lobe_entries(volume["lobes"], lower, upper)
        symbol, tint, entries = shader_values(volume["dr_volume"], volume.get("motion", {}))
        strength, radius = direct_light_settings(volume.get("direct_light", {"strength": 0}))
        use_direct_light |= strength > 0
        scatter = volume.get("scatter_emission", False)
        if type(scatter) is not bool:
            raise ValueError("scatter_emission must be true or false")
        use_scatter_emission |= scatter
        data.append(f"constexpr CloudLobe lobes{i}[] = {{\n" + ",\n".join(lobes) + "\n};")
        data.append(f"constexpr std::array<DRVolumeParam, {len(entries)}> params{i} = {{{{\n"
                    + ",\n".join(entries) + "\n}};")
        configs.append(f'    {{"{volume["name"]}", {vec(lower)}, {vec(upper)}, lobes{i}, {len(lobes)}, '
                       f'"{symbol}", params{i}.data(), params{i}.size(), {vec(tint)}, '
                       f'{num(strength)}, {num(radius)}, {str(scatter).lower()}}}')
    if use_direct_light:
        data.append("#define ALAYA_VOLUME_DIRECT_LIGHT")
    if use_scatter_emission:
        if not use_direct_light:
            raise ValueError("scatter_emission requires an emitting volume with direct_light enabled")
        data.append("#define ALAYA_VOLUME_SCATTER_EMISSION")
    if bounce_samples:
        if not use_direct_light:
            raise ValueError("volume_bounce_samples requires a volume with direct_light enabled")
        data.append("#define ALAYA_VOLUME_BOUNCE")
        data.append(f"constexpr int volumeBounceSamples = {bounce_samples};")
    if "god_rays" in settings:
        haze = settings["god_rays"]
        if not isinstance(haze, dict) or "bounds" not in haze:
            raise ValueError("multi-volume god_rays requires its own bounds")
        data.append(god_rays_source({key: value for key, value in haze.items() if key != "bounds"},
                                    haze["bounds"]))
    if "heat_haze" in settings:
        data.append(heat_haze_source(settings["heat_haze"]))
    data.append(f"constexpr F cloudSun = {vec(sun_direction(settings))};")
    data.append("constexpr VolumeConfig volumeConfigs[] = {\n" + ",\n".join(configs) + "\n};")
    return "\n".join(data) + "\n"


def multi_volume_device_source(volume):
    """Subset of the multi-volume scene constants that the GPU kernel needs."""
    lines = ["#ifdef __METAL_VERSION__\n#define CLOUD_CONSTANT constexpr constant\n"
             "#else\n#define CLOUD_CONSTANT constexpr\n#endif"]
    count = 0
    for line in volume.splitlines():
        if line.startswith("#define ALAYA_"):
            lines.append(line)
        elif line.startswith(("constexpr float volumeGridScale", "constexpr int volumeBounceSamples",
                              "constexpr F cloudSun", "constexpr F haze", "constexpr float haze",
                              "constexpr bool haze", "constexpr F heat", "constexpr float heat")):
            lines.append("CLOUD_CONSTANT" + line[len("constexpr"):])
        elif line.startswith("constexpr CloudLobe lobes"):
            count += 1
    lines.append(f"CLOUD_CONSTANT size_t volumeCount = {count};")
    lines.append("#undef CLOUD_CONSTANT")
    return "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scene", type=Path)
    parser.add_argument("volume", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--height", type=int)
    parser.add_argument("--spp", type=int)
    parser.add_argument("--backend", choices=("cpu", "cuda", "metal", "reference"), default="cpu")
    parser.add_argument("--dr-volume", action="store_true")
    parser.add_argument("--time", type=float, default=0.)
    parser.add_argument("--wind", type=float, nargs=3, default=(.85, .1, .03))
    parser.add_argument("--scale", type=float, default=.54)
    parser.add_argument("--coverage", type=float, default=.52)
    parser.add_argument("--gain", type=float, default=1.4)
    parser.add_argument("--edge", type=float, default=.8)
    parser.add_argument("--frames", type=int, default=1)
    parser.add_argument("--fps", type=float, default=24.)
    parser.add_argument("--time-scale", type=float, default=1.)
    parser.add_argument("--volume-grid-scale", type=float, default=1.)
    args = parser.parse_args()
    if args.frames < 1 or not 1 <= args.fps <= 240:
        parser.error("frames must be positive and fps in [1, 240]")
    if (not math.isfinite(args.time) or not 0 <= args.time_scale <= 100
            or not math.isfinite(args.time + (args.frames - 1) * args.time_scale / args.fps)):
        parser.error("time must be finite and time-scale must be in [0, 100]")
    if not .35 <= args.volume_grid_scale <= 1:
        parser.error("volume-grid-scale must be in [0.35, 1]")
    if not (0 < args.scale <= 100 and 0 <= args.coverage <= 1 and
            0 <= args.gain <= 100 and .001 <= args.edge <= 1):
        parser.error("Invalid DR cloud parameters")
    if args.output.suffix.lower() not in (".png", ".ppm"):
        parser.error("output must have a .png or .ppm extension")
    scene = read_scene(args.scene)
    if not isinstance(scene, Graph):
        parser.error("expected an Alaya scene graph")
    if has(scene, Spheres) or scene.areas:
        parser.error("render a scene with (spheres ...) or area lights with ./alaya SCENE OUT, not with clouds")
    if has(scene, Curves):
        parser.error("render a scene with (curves ...) with ./alaya SCENE OUT, not with clouds")
    if scene.volumes:
        parser.error("render a scene with (volume ...) entries with ./alaya SCENE OUT, not with clouds")
    height = scene.render.height if args.height is None else args.height
    spp = scene.render.spp if args.spp is None else args.spp
    if not (32 <= height <= 2160 and 1 <= spp <= 128):
        parser.error("height must be 32–2160 and spp must be 1–128")
    field, assets = compile_graph(scene, generate, vec, num)
    settings = json.loads(args.volume.read_text())
    multiple = "volumes" in settings
    if multiple:
        if args.dr_volume:
            parser.error("multi-volume scenes select DR shaders in JSON")
        try:
            volume = multi_volume_source(settings, args.volume_grid_scale)
        except (ValueError, KeyError, TypeError) as exc:
            parser.error(str(exc))
        custom_shader = use_dr = True
    else:
        if "heat_haze" in settings:
            parser.error("heat_haze requires a multi-volume scene")
        if args.volume_grid_scale != 1:
            parser.error("volume-grid-scale requires a multi-volume scene")
        if args.frames > 1 and not args.dr_volume:
            parser.error("animation requires a multi-volume scene or --dr-volume")
        volume = volume_source(settings)
        if "god_rays" in settings:
            try:
                volume += god_rays_source(settings["god_rays"], settings["bounds"])
            except ValueError as exc:
                parser.error(str(exc))
        custom_shader = "dr_volume" in settings
        if custom_shader:
            if not isinstance(settings["dr_volume"], dict):
                parser.error("dr_volume must be an object")
            if args.frames > 1:
                parser.error("multi-frame rendering currently requires the default cloud shader")
        use_dr = args.dr_volume or custom_shader
        if use_dr:
            try:
                volume += shader_source(settings.get("dr_volume"), args, settings["seed"])
            except ValueError as exc:
                parser.error(str(exc))
    if args.backend == "cuda":
        if multiple or use_dr:
            parser.error("the cuda backend supports only the built-in single cloud (no DR shaders or multi-volume)")
        try:
            check_cuda()
        except (OSError, RuntimeError, subprocess.SubprocessError) as exc:
            parser.error(str(exc))
    metal_cloud = args.backend in ("metal", "reference")
    if args.backend == "metal" and sys.platform != "darwin":
        parser.error("Metal requires macOS")
    with tempfile.TemporaryDirectory(prefix="cloud-", dir=Path("build").resolve()) as tmp:
        folder = Path(tmp)
        extra = []
        env = os.environ.copy()
        if use_dr:
            from dr_lisp import sqm_dist
            try:
                sqm = sqm_dist()
            except ValueError as exc:
                parser.error(str(exc))
            env["DR_CORE"] = str(resolve_core(env.get("DR_CORE")))
            tls = folder / "tls.o"
            subprocess.run(["cc","-std=c11","-O2","-c",sqm/"dr_shader_tls.c","-o",tls],
                           check=True)
            extra = ["-DALAYA_DR_VOLUME", "-Wl,-export_dynamic" if sys.platform == "darwin" else "-rdynamic", "-I"+str(sqm),
                     sqm/"noise.cpp", tls]
        (folder/"field.inc").write_text(field)
        (folder/"cloud_scene.inc").write_text(volume)
        exe, ppm = folder/"cloud-render", folder/"image.ppm"
        host = [os.environ.get("CXX", "c++"), "-std=c++17", "-O3", "-pthread",
                "-DALAYA_SDF", "-DALAYA_CLOUDS", "-I"+str(folder)]
        if args.backend == "cuda":
            (folder/"device.inc").write_text(device_code(scene, generate, vec, num))
            obj = folder/"host.o"
            subprocess.run([*host, "-DGPU", "-c", "render.cpp", "-o", obj], check=True)
            subprocess.run(["nvcc", "-std=c++17", "-O3", "-DALAYA_ACCEL", "-DALAYA_CLOUDS",
                            "-arch=native", "-I"+str(folder), "cuda.cu", obj, "-o", exe], check=True)
        elif metal_cloud:
            (folder/"device.inc").write_text(device_code(scene, generate, vec, num))
            if multiple:
                (folder/"cloud_device.inc").write_text(multi_volume_device_source(volume))
            else:
                lower, upper = volume_bounds(settings["bounds"])
                (folder/"cloud_device.inc").write_text(
                    "#ifdef __METAL_VERSION__\n#define CLOUD_CONSTANT constant\n"
                    "#else\n#define CLOUD_CONSTANT constexpr\n#endif\n" +
                    f"CLOUD_CONSTANT F cloudMin={vec(lower)}, cloudMax={vec(upper)}, "
                    f"cloudSun={vec(sun_direction(settings))};\n#undef CLOUD_CONSTANT\n" +
                    "".join(line + "\n" for line in multi_volume_device_source(volume).splitlines()
                            if "volumeCount" not in line and "volumeGridScale" not in line
                            and "volumeBounceSamples" not in line and "cloudSun" not in line))
            mv = ["-DALAYA_MV_GPU"] if multiple else []
            obj, gpu = folder/"host.o", folder/"gpu.o"
            # Compile the baking host with the vendored ABI, and the renderer
            # with device-visible grid pointers instead of CPU shader state.
            host_compile = [str(arg) for arg in extra if str(arg).startswith(("-D","-I"))]
            subprocess.run([*host, *host_compile, "-DGPU", "-DALAYA_METAL_CLOUD", *mv,
                            "-c", "render.cpp", "-o", obj], check=True)
            if args.backend == "metal":
                subprocess.run([os.environ.get("CXX", "c++"), "-std=c++17", "-O3", "-fobjc-arc",
                                "-DALAYA_ACCEL", "-DALAYA_METAL_CLOUD", *mv, "-c", "metal.mm", "-o", gpu],
                               check=True)
                link = ["-framework", "Metal", "-framework", "Foundation"]
                env["ALAYA_METAL_SCENE"] = str(folder/"device.inc")
                env["ALAYA_METAL_CLOUD_SCENE"] = str(folder/"cloud_device.inc")
                env.pop("ALAYA_METAL_DR", None)
            else:
                subprocess.run([*host, "-DALAYA_CLOUD_GRID_DEVICE", *mv, "-c",
                                "device_reference.cpp", "-o", gpu], check=True)
                link = []
            subprocess.run([os.environ.get("CXX", "c++"), "-std=c++17", "-O3", "-pthread",
                            obj, gpu, *extra, *link, "-o", exe], check=True)
        else:
            subprocess.run([*host, "render.cpp", *extra, "-o", exe], check=True)
        for frame in range(args.frames):
            elapsed = frame * args.time_scale / args.fps
            if multiple:
                env["ALAYA_VOLUME_TIME"] = str(args.time + elapsed)
            elif use_dr and not custom_shader:
                if any(abs(speed * (args.time + elapsed) * args.scale
                           + ((settings["seed"] >> (8 * axis)) & 255) * .371) > 100000
                       for axis, speed in enumerate(args.wind)):
                    parser.error("Invalid wind displacement")
                for axis, speed in enumerate(args.wind):
                    env[f"DR_SHIFT_{axis}"] = str(speed * elapsed * args.scale)
            picture = folder/"image.pfm" if scene.grade else ppm
            subprocess.run([exe, "-", picture, str(height), str(spp), "0", "0", "0",
                            "0", "0", "0", "1", ".86", *assets], check=True, env=env)
            if scene.grade:
                develop(picture, ppm, scene.grade, base=.86, seed=frame)
            target = args.output if args.frames == 1 else args.output.with_name(
                f"{args.output.stem}_{frame:04d}{args.output.suffix}")
            if target.suffix.lower() == ".ppm":
                target.write_bytes(ppm.read_bytes())
            else:
                png(ppm, target)
    print(f"Alaya cloud backend={args.backend}", file=sys.stderr)


if __name__ == "__main__":
    main()
