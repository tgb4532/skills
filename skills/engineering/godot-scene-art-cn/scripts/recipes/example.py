"""Starter model. Make a copy and change both the key and the design."""

from worldkit import Mesh, Scene


def build() -> Scene:
    scene = Scene("waylamp", directory="art/prefabs", region=False)
    stone, wood, brass = "#cebca2", "#784128", "#d58f37"
    base = Mesh()
    base.box((0, 0.11, 0), (0.56, 0.22, 0.56), stone, bevel=0.039)
    base.cyl((0, 0.29, 0), 0.23, 0.15, brass, n=8, top=0.18)
    base.beam((0, 0.35, 0), (0, 1.62, 0), 0.103, wood, n=8, top=0.081)
    scene.mesh("Post", base)
    scene.solid("PostBody", (0, 0.81, 0), (0.32, 1.62, 0.32))
    lamp = Mesh()
    lamp.cyl((0, 0.02, 0), 0.24, 0.09, brass, n=8)
    lamp.cyl((0, 0.24, 0), 0.185, 0.39, "#ffdf86", n=8, top=0.24)
    lamp.cyl((0, 0.50, 0), 0.34, 0.18, "#28559a", n=8, top=0.075)
    lamp.ball((0, 0.60, 0), 0.081, brass, n=8, rings=4)
    scene.mesh("Lantern", lamp, (0, 1.57, 0))
    return scene
