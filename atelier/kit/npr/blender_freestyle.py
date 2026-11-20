"""Run inside Blender (not imported by atelier): draw Freestyle lines for a grid mesh.

    blender --background --factory-startup --python blender_freestyle.py -- in.npz out.png

in.npz holds `vertices` (N, 3) in pixel units (x right, y down, z toward the viewer), `faces`
(M, 3), `size` (W, H) and `options` (thickness, crease_angle, suggestive, kr_epsilon,
sphere_radius). The output PNG is transparent. Edge types are kept apart by colour: red for
silhouettes and borders, green for creases, blue for suggestive contours.
"""
import sys

import bpy
import numpy as np


def main():
    args = sys.argv[sys.argv.index("--") + 1:]
    src, out = args[0], args[1]
    data = np.load(src)
    verts = np.asarray(data["vertices"], np.float64)
    faces = np.asarray(data["faces"], np.int64)
    W, H = (int(v) for v in data["size"])
    opts = dict(zip(data["option_names"].tolist(), data["option_values"].tolist()))

    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene

    # Blender is y up: flip y, and put vertices on pixel centres.
    co = np.empty_like(verts)
    co[:, 0] = verts[:, 0] + .5
    co[:, 1] = -(verts[:, 1] + .5)
    co[:, 2] = verts[:, 2]
    mesh = bpy.data.meshes.new("depth")
    mesh.vertices.add(len(co))
    mesh.vertices.foreach_set("co", co.ravel())
    mesh.loops.add(3 * len(faces))
    mesh.loops.foreach_set("vertex_index", faces.ravel())
    mesh.polygons.add(len(faces))
    mesh.polygons.foreach_set("loop_start", np.arange(0, 3 * len(faces), 3))
    mesh.polygons.foreach_set("loop_total", np.full(len(faces), 3))
    mesh.update(calc_edges=True)
    mesh.validate()
    mesh.polygons.foreach_set("use_smooth", np.ones(len(faces), bool))
    obj = bpy.data.objects.new("depth", mesh)
    sc.collection.objects.link(obj)
    # Holdout: the surface itself leaves the film transparent; only strokes are drawn.
    mat = bpy.data.materials.new("hold")
    mat.use_nodes = True
    nodes = mat.node_tree.nodes
    nodes.clear()
    hold = nodes.new("ShaderNodeHoldout")
    outn = nodes.new("ShaderNodeOutputMaterial")
    mat.node_tree.links.new(hold.outputs[0], outn.inputs["Surface"])
    obj.data.materials.append(mat)

    cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
    sc.collection.objects.link(cam)
    cam.data.type = "ORTHO"
    cam.data.ortho_scale = float(max(W, H))
    zmax = float(co[:, 2].max()) if len(co) else 0.0
    zmin = float(co[:, 2].min()) if len(co) else 0.0
    cam.location = (W / 2, -H / 2, zmax + 50)
    cam.rotation_euler = (0, 0, 0)
    cam.data.clip_start = 1.0
    cam.data.clip_end = zmax - zmin + 200
    sc.camera = cam

    sc.world = bpy.data.worlds.new("w")
    r = sc.render
    r.resolution_x, r.resolution_y, r.resolution_percentage = W, H, 100
    r.film_transparent = True
    r.image_settings.file_format = "PNG"
    r.image_settings.color_mode = "RGBA"
    r.use_freestyle = True
    r.line_thickness_mode = "ABSOLUTE"
    try:
        sc.view_settings.view_transform = "Standard"
    except TypeError:
        pass

    vl = sc.view_layers[0]
    vl.use_freestyle = True
    fs = vl.freestyle_settings
    fs.crease_angle = np.deg2rad(float(opts.get("crease_angle", 150.0)))
    for name, value in (("use_smoothness", True), ("use_culling", False),
                        ("use_advanced_options", bool(opts.get("suggestive", 1.0)))):
        if hasattr(fs, name):
            setattr(fs, name, value)
    if hasattr(fs, "sphere_radius"):
        fs.sphere_radius = float(opts.get("sphere_radius", 1.0))
    if hasattr(fs, "kr_derivative_epsilon"):
        fs.kr_derivative_epsilon = float(opts.get("kr_epsilon", 0.0))
    for ls in list(fs.linesets):
        fs.linesets.remove(ls)

    thick = float(opts.get("thickness", 1.5))
    kinds = [("outline", (1, 0, 0), thick, ("silhouette", "border")),
             ("crease", (0, 1, 0), .8 * thick, ("crease",))]
    if opts.get("suggestive", 1.0):
        kinds.append(("suggestive", (0, 0, 1), .7 * thick, ("suggestive_contour",)))
    for name, color, width, types in kinds:
        ls = fs.linesets.new(name)
        ls.select_by_visibility = True
        ls.visibility = "VISIBLE"
        ls.select_by_edge_types = True
        for attr in ("silhouette", "border", "crease", "ridge_valley", "suggestive_contour",
                     "material_boundary", "contour", "external_contour", "edge_mark"):
            if hasattr(ls, "select_" + attr):
                setattr(ls, "select_" + attr, attr in types)
        style = bpy.data.linestyles.new(name)      # a new lineset has no line style in 5.x
        ls.linestyle = style
        style.color = color
        style.thickness = width
        style.thickness_position = "CENTER"
        style.caps = "ROUND"
        style.chaining = "PLAIN"
        style.use_same_object = True
        try:
            # The grid's border is a staircase; fit Bezier curves through it.
            geo = style.geometry_modifiers.new(name="smooth", type="BEZIER_CURVE")
            geo.error = float(opts.get("smooth_error", 3.0))
        except Exception as exc:
            print("SMOOTH_SKIPPED", exc)
        try:
            # Taper each stroke: thin at both ends, full in the middle.
            mod = style.thickness_modifiers.new(name="taper", type="ALONG_STROKE")
            mod.mapping = "CURVE"
            mod.blend = "MULTIPLY"
            mod.value_min, mod.value_max = 0.0, 1.0
            curve = mod.curve.curves[0]
            pts = curve.points
            pts[0].location = (0.0, .35)
            pts[-1].location = (1.0, .35)
            pts.new(.5, 1.0)
            mod.curve.update()
        except Exception as exc:  # the taper is a refinement; lines are still useful without it
            print("TAPER_SKIPPED", exc)
        if opts.get("min_length", 0) and hasattr(style, "use_length_min"):
            style.use_length_min = True
            style.length_min = float(opts["min_length"])

    r.filepath = out
    bpy.ops.render.render(write_still=True)
    print("FREESTYLE_OK", len(co), len(faces))


main()
