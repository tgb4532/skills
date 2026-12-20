"""Bake a trusted worldkit recipe into a new, isolated Godot project."""

import argparse
import os
import runpy
import struct
import subprocess
import sys
from pathlib import Path

from worldkit import Scene


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("recipe", type=Path)
    parser.add_argument("out", type=Path, help="new directory outside the game")
    parser.add_argument("--godot", default=os.getenv("GODOT_BIN") or "godot")
    args = parser.parse_args()
    out = args.out.resolve()
    if out.exists() or any((p / "project.godot").is_file() for p in out.parents):
        parser.error("choose a new directory outside existing Godot projects")
    if sys.byteorder != "little":
        parser.error("the binary mesh format requires a little-endian host")

    scene = runpy.run_path(str(args.recipe))["build"]()
    if not isinstance(scene, Scene) or not scene.models:
        parser.error("build() must return a worldkit.Scene with at least one mesh")
    out.mkdir(parents=True)
    (out / "project.godot").write_text("config_version=5\n", encoding="utf-8")
    folder = out / scene.directory
    (folder / scene.key).mkdir(parents=True)
    with (out / "meshes.bin").open("xb") as stream:
        stream.write(struct.pack("<I", len(scene.models)))
        for mesh, path in scene.models.items():
            mesh.dump(stream, path)
    script = Path(__file__).resolve().with_suffix(".gd")
    subprocess.run(
        [args.godot, "--headless", "--path", str(out), "--script", str(script)],
        check=True,
        timeout=180,
    )
    for path in scene.models.values():
        if not (out / path.removeprefix("res://")).is_file():
            raise FileNotFoundError(path)
    target = folder / (scene.sid + ".tscn")
    target.write_text(scene.scene_text(), encoding="utf-8", newline="\n")
    print(target)


if __name__ == "__main__":
    main()
