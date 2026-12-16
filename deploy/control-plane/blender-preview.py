"""Render validated scene data supplied by the local Blender MCP server."""

import json
import sys
from math import radians
from pathlib import Path

import bpy
from mathutils import Vector


def add_primitive(primitive):
    operators = {
        "box": (bpy.ops.mesh.primitive_cube_add, {"size": 1}),
        "sphere": (bpy.ops.mesh.primitive_uv_sphere_add, {"radius": 0.5}),
        "cylinder": (bpy.ops.mesh.primitive_cylinder_add, {"radius": 0.5, "depth": 1}),
        "cone": (bpy.ops.mesh.primitive_cone_add, {"radius1": 0.5, "depth": 1}),
    }
    create, options = operators[primitive["shape"]]
    create(location=primitive["location"], **options)
    obj = bpy.context.object
    obj.scale = primitive["size"]
    obj.rotation_euler = tuple(radians(angle) for angle in primitive["rotation_degrees"])
    material = bpy.data.materials.new(name=primitive["shape"])
    material.use_nodes = True
    material.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (*primitive["color"], 1)
    obj.data.materials.append(material)


def aim(object_, target):
    object_.rotation_euler = (target - object_.location).to_track_quat("-Z", "Y").to_euler()


def main(directory):
    primitives = json.loads((directory / "scene.json").read_text(encoding="utf-8"))
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.object.delete()
    for primitive in primitives:
        add_primitive(primitive)

    points = [Vector(primitive["location"]) for primitive in primitives]
    center = Vector([(min(axis) + max(axis)) / 2 for axis in zip(*points)])
    radius = max((point - center).length + Vector(primitive["size"]).length / 2
                 for point, primitive in zip(points, primitives))

    scene = bpy.context.scene
    bpy.ops.object.camera_add(location=center + Vector((2, -3, 2)) * radius)
    scene.camera = bpy.context.object
    aim(scene.camera, center)
    scene.camera.data.type = "ORTHO"
    scene.camera.data.ortho_scale = 2.25 * radius
    scene.camera.data.clip_start = 0.001

    bpy.ops.object.light_add(type="AREA", location=center + Vector((0, -2, 3)) * radius)
    light = bpy.context.object
    aim(light, center)
    light.data.energy = 340 * radius ** 2
    light.data.shape = "DISK"
    light.data.size = 2 * radius

    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = 4
    scene.cycles.use_denoising = False
    scene.render.resolution_x = scene.render.resolution_y = 256
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.filepath = str(directory / "preview.png")
    bpy.ops.render.render(write_still=True)


if __name__ == "__main__":
    (directory,) = sys.argv[sys.argv.index("--") + 1 :]
    main(Path(directory))
