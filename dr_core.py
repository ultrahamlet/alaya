"""Resolve the DR shader core shared by Alaya's CPU renderers."""

from pathlib import Path


def resolve_core(override: str | None) -> Path:
    if override:
        return Path(override).resolve(strict=True)
    directory = Path.home() / "Projects/dr_sbcl/lib"
    cloud = directory / "shader-cloud.core"
    if cloud.is_file():
        return cloud.resolve(strict=True)
    return (directory / "shader.core").resolve(strict=True)
