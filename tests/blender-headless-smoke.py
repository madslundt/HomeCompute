"""Check scene saving, GLB export, and CPU rendering through Blender's CLI."""

import sys
from pathlib import Path

import bpy


def main(output_dir):
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = 1
    scene.cycles.use_denoising = False
    scene.render.resolution_x = 64
    scene.render.resolution_y = 64
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"

    blend_path = output_dir / "scene.blend"
    glb_path = output_dir / "scene.glb"
    png_path = output_dir / "preview.png"
    scene.render.filepath = str(png_path)

    bpy.ops.wm.save_as_mainfile(filepath=str(blend_path))
    bpy.ops.export_scene.gltf(filepath=str(glb_path), export_format="GLB")
    bpy.ops.render.render(write_still=True)

    for path in (blend_path, glb_path, png_path):
        if path.stat().st_size == 0:
            raise RuntimeError(f"Blender produced an empty file: {path}")


if __name__ == "__main__":
    (output_dir,) = sys.argv[sys.argv.index("--") + 1 :]
    main(Path(output_dir).resolve(strict=True))
