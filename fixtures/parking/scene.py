"""Generate AutoEye's original staged parking scene. Optional offline build dependency: bpy 4.5."""

import math
import sys
from pathlib import Path

import bpy
from mathutils import Vector

out = Path(sys.argv[1]).resolve()
out.mkdir(exist_ok=True, parents=True)
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.render.engine = "CYCLES"
scene.cycles.samples = 5
scene.cycles.use_denoising = True
scene.cycles.max_bounces = 3
scene.render.resolution_x, scene.render.resolution_y = 960, 540
scene.render.resolution_percentage = 100
scene.render.threads_mode = "FIXED"
scene.render.threads = 7
scene.render.use_persistent_data = True
scene.render.image_settings.file_format = "PNG"
scene.world = bpy.data.worlds.new("Late afternoon")
scene.world.color = (0.47, 0.56, 0.72)
scene.view_settings.view_transform = "AgX"
scene.view_settings.look = "AgX - Medium High Contrast"
bpy.ops.object.light_add(type="SUN", location=(-6, 6, 12))
sun = bpy.context.object
sun.rotation_euler = (0.52, -0.45, -0.3)
sun.data.energy = 3.8
sun.data.angle = 0.135
bpy.ops.object.light_add(type="AREA", location=(3, -5, 8))
bpy.context.object.data.energy = 380
bpy.context.object.data.size = 6
bpy.ops.object.camera_add()
cam = scene.camera = bpy.context.object
cam.data.type = "ORTHO"
cam.data.ortho_scale = 14.5
cam.rotation_euler = (math.radians(38), 0, 0)
cam.location = (
    0,
    -20 * math.sin(cam.rotation_euler.x),
    20 * math.cos(cam.rotation_euler.x),
)


def paint(name, color, metal=0, roughness=0.55):
    material = bpy.data.materials.new(name)
    material.diffuse_color = (*color, 1)
    material.use_nodes = True
    shader = material.node_tree.nodes["Principled BSDF"]
    shader.inputs["Base Color"].default_value = (*color, 1)
    shader.inputs["Metallic"].default_value = metal
    shader.inputs["Roughness"].default_value = roughness
    return material


asphalt = paint("asphalt", (0.08, 0.09, 0.1))
nodes = asphalt.node_tree.nodes
grain = nodes.new("ShaderNodeTexNoise")
grain.inputs["Scale"].default_value = 440
ramp = nodes.new("ShaderNodeValToRGB")
ramp.color_ramp.elements[0].color = (0.024, 0.034, 0.043, 1)
ramp.color_ramp.elements[-1].color = (0.16, 0.165, 0.18, 1)
asphalt.node_tree.links.new(grain.outputs[0], ramp.inputs[0])
asphalt.node_tree.links.new(ramp.outputs[0], nodes["Principled BSDF"].inputs[0])
ink = paint("black trim", (0.013, 0.016, 0.022))
tires = paint("rubber", (0.019, 0.02, 0.022), roughness=0.86)
glass = paint("smoked glass", (0.018, 0.06, 0.09), 0.68, 0.11)
steel = paint("chrome", (0.56, 0.61, 0.67), 0.82, 0.18)
silver = paint("silver", (0.66, 0.72, 0.76), 0.55, 0.27)
white = paint("paint", (0.83, 0.82, 0.73))
gold = paint("safety gold", (1, 0.55, 0.04))
red = paint("red lens", (0.82, 0.013, 0.012), 0.18, 0.2)
blue = paint("blue sticker", (0.008, 0.18, 1))
stone = paint("concrete", (0.41, 0.4, 0.38))
hedge = paint("leaves", (0.062, 0.175, 0.068))
skin = paint("skin", (0.44, 0.19, 0.09))
navy = paint("denim", (0.025, 0.046, 0.084))
coat = paint("parka", (0.95, 0.21, 0.014))
teal = paint("teal", (0.01, 0.44, 0.43))


def group(name, pos, parent=None):
    obj = bpy.data.objects.new(name, None)
    scene.collection.objects.link(obj)
    obj.parent = parent
    obj.location = pos
    return obj


def shape(pos, size, mat, parent=None, bevel=0.025, primitive="box"):
    if primitive == "wheel":
        bpy.ops.mesh.primitive_cylinder_add(vertices=32, radius=0.5, depth=1)
    elif primitive == "ball":
        bpy.ops.mesh.primitive_uv_sphere_add(segments=18, ring_count=12, radius=0.5)
    else:
        bpy.ops.mesh.primitive_cube_add(size=1)
    obj = bpy.context.object
    obj.name = mat.name
    obj.data.materials.append(mat)
    obj.parent = parent
    obj.location = pos
    for vertex in obj.data.vertices:
        for i in range(3):
            vertex.co[i] *= size[i]
    if bevel and primitive != "ball":
        modifier = obj.modifiers.new("Rounded edges", "BEVEL")
        modifier.width, modifier.segments = bevel, 3
        obj.modifiers.new("Normals", "WEIGHTED_NORMAL")
    return obj


def car(pos, body, rack=False):
    root = group("SUV", pos)

    def box(p, dims, mat, r=0.025):
        return shape(p, dims, mat, root, r)

    box((0, 0, 0.48), (4.65, 1.84, 0.49), ink, 0.155)
    box((0, 0, 0.84), (4.64, 1.88, 0.76), body, 0.20)
    box((1.65, 0, 1.17), (1.22, 1.73, 0.12), body, 0.058)
    box((-0.44, 0, 1.36), (3.42, 1.8, 0.64), glass, 0.23)
    box((-0.50, 0, 1.665), (2.83, 1.7, 0.14), body, 0.06)
    box((-0.52, 0, 1.735), (1.58, 1.04, 0.025), glass)
    box((-1.91, 0, 1.67), (0.30, 1.73, 0.095), body)
    for end in (-1, 1):
        box((end * 2.317, 0, 0.72), (0.035, 1.14, 0.33), ink)
        box((end * 2.34, 0, 0.71), (0.018, 0.44, 0.14), stone)
        box((end * 2.30, 0, 0.4), (0.06, 1.39, 0.082), steel)
        for side in (-1, 1):
            box(
                (end * 2.261, side * 0.664, 0.975),
                (0.132, 0.48, 0.172),
                white if end == 1 else red,
            )
            box((end * 2.29, side * 0.665, 0.954), (0.103, 0.47, 0.023), gold)
    wheels, bars = [], []
    for side in (-1, 1):
        box((-0.04, side * 0.91, 1.17), (3.6, 0.033, 0.048), steel)
        box((-0.08, side * 0.941, 0.541), (2.39, 0.025, 0.054), ink)
        for x in (-1.4, -0.30, 1.20):
            box((x, side * 0.894, 1.39), (0.115, 0.06, 0.44), ink)
        for x in (-1.32, -0.185):
            box((x, side * 0.951, 1.013), (0.192, 0.032, 0.05), steel)
            box((x - 0.106, side * 0.943, 0.806), (0.013, 0.012, 0.504), tires)
        box((1.012, side * 0.988, 1.22), (0.17, 0.20, 0.14), body, 0.048)
        for x in (-1.505, 1.505):
            pivot = group("axle", (x, side * 0.877, 0.4), root)
            wheels.append(pivot)
            for radius, y, depth, material in [
                (0.812, 0, 0.291, tires),
                (0.525, 0.149, 0.036, steel),
                (0.436, 0.17, 0.012, ink),
                (0.16, 0.19, 0.03, steel),
            ]:
                wheel = shape(
                    (0, side * y, 0),
                    (radius, radius, depth),
                    material,
                    pivot,
                    0.036,
                    "wheel",
                )
                wheel.rotation_euler.x = math.pi / 2
            for i in range(5):
                spoke = shape((0, side * 0.18, 0), (0.033, 0.025, 0.46), steel, pivot)
                spoke.rotation_euler.y = i * math.pi / 5
        if rack:
            bars += [
                box((-0.51, side * 0.69, 1.78), (2.63, 0.078, 0.10), ink),
                box((-0.5 + side * 0.86, 0, 1.85), (0.13, 1.72, 0.081), ink),
            ]
    if rack:
        box((-2.148, -0.48, 1.368), (0.026, 0.32, 0.17), blue)
        box((-1.61, -0.907, 1.365), (0.29, 0.018, 0.16), blue)
    return root, wheels, bars


def stencil(text, x, y, size):
    bpy.ops.object.text_add(location=(x, y, 0.013))
    obj = bpy.context.object
    obj.data.body, obj.data.align_x, obj.data.align_y = text, "CENTER", "CENTER"
    obj.data.size = size
    obj.data.materials.append(white)
    return obj


shape((0, 0, -0.12), (45, 38, 0.24), asphalt)
shape((-6.2, 0, 0.03), (2.35, 26, 0.21), stone)
shape((-5.07, 0, 0.105), (0.22, 26, 0.18), white)
for y in range(-10, 11):
    shape((-6.25, y * 1.72, 0.14), (2.1, 0.018, 0.01), ink)
    shape((-4.78, y * 2, 0.012), (0.125, 2.01, 0.015), gold)
    shape((-7, y * 1.26, 0.45), (1.48, 1.8, 1.25), hedge, None, 0, "ball")
for y in (-5.7, -2.32, 1.06, 4.44):
    shape((-1.38, y, 0.006), (6, 0.093, 0.011), white)
for y in (-4.01, -0.63, 2.75):
    shape((-3.92, y, 0.096), (0.26, 1.61, 0.185), stone, bevel=0.046)
    for edge in (-0.59, 0.59):
        shape((-3.92, y + edge, 0.194), (0.22, 0.19, 0.02), gold)
shape((5.86, 1.06, 0.006), (3.25, 0.092, 0.011), white)
shape((4.26, 2.72, 0.006), (0.092, 3.34, 0.011), white)
for y in (-4.85, 0, 4.85):
    shape((3.1, y, 0.006), (0.12, 1.67, 0.01), white)
    for side in (-1, 1):
        s = shape((3.1 + side * 0.214, y + 0.592, 0.006), (0.12, 0.72, 0.01), white)
        s.rotation_euler.z = side * 0.67
labels = [
    stencil(tag, x, y, 0.42)
    for tag, x, y in [
        ("W1", -4.48, 2.75),
        ("W2", 4.713, 2.75),
        ("W3", -4.48, -0.63),
        ("W4", -4.48, -4.01),
    ]
]
car((-1.4, 2.75, 0.015), paint("berry", (0.46, 0.026, 0.015)))
car((-1.4, -4.01, 0.015), paint("ocean", (0.032, 0.135, 0.27)))
suv, wheels, roof = car((-1.305, -0.63, 0.015), silver, True)
door = group("driver door", (1.084, -0.95, 0.5), suv)
shape((-0.636, 0, 0.35), (1.255, 0.058, 0.656), silver, door)
shape((-0.636, 0, 0.889), (1.255, 0.052, 0.454), ink, door)
shape((-0.636, -0.027, 0.884), (1.12, 0.032, 0.393), glass, door)
shape((-1.104, -0.046, 0.536), (0.187, 0.028, 0.045), steel, door)


def actor(material):
    body = group("actor", (0, 0, -6))
    shape((0, 0, 1.18), (0.50, 0.366, 0.738), material, body, 0, "ball")
    shape((0, 0, 1.618), (0.257, 0.26, 0.312), skin, body, 0, "ball")
    shape((0, -0.02, 1.716), (0.302, 0.28, 0.202), ink, body, 0, "ball")
    joints = []
    for side in (-1, 1):
        leg = group("leg", (side * 0.118, 0, 0.922), body)
        shape((0, 0, -0.401), (0.167, 0.19, 0.81), navy, leg, 0.069)
        shape((0, 0.038, -0.807), (0.171, 0.294, 0.145), white, leg, 0.056)
        arm = group("arm", (side * 0.201, 0, 1.417), body)
        shape((0, 0, -0.285), (0.16, 0.16, 0.608), material, arm, 0.064)
        shape((0, 0.013, -0.617), (0.126, 0.154, 0.164), skin, arm, 0, "ball")
        joints.append((leg, arm))
    return body, joints


def pose(person, x, y, angle, time, reaching=0):
    body, joints = person
    phase = math.sin(time * 6)
    body.location = x, y, 0.028 + (1 - reaching) * 0.028 * abs(phase)
    body.rotation_euler.z = angle
    for i, (leg, arm) in enumerate(joints):
        leg.rotation_euler.x = (1 - reaching) * 0.448 * phase * (-1) ** i
        arm.rotation_euler.x = -leg.rotation_euler.x * 0.816 + reaching * (
            1.35 if i else 0.28
        )


passer, driver = actor(teal), actor(coat)


def render(stem):
    file = out / f"{stem}.png"
    if not file.exists():
        scene.render.filepath = str(file)
        bpy.ops.render.render(write_still=True)


def smooth(t):
    u = min(1, max(0, t))
    return u * u * (3 - 2 * u)


render("parked")
if "--check" in sys.argv:
    sys.exit(0)
for label, names in [
    ("west-secondary", ["W5", "W6", "W3", "W4"]),
    ("east", ["E1", "E3", "E2", "E4"]),
]:
    for tag, name in zip(labels, names):
        tag.data.body = name
    suv.rotation_euler.z = math.pi if label == "east" else 0
    render(label)
suv.rotation_euler.z = 0
for tag, name in zip(labels, ("W1", "W2", "W3", "W4")):
    tag.data.body = name
for frame in range(175, 251):
    t = frame / 25
    pose(passer, 3.75, (t - 8.5) * 4.34, 0, t)
    render(f"frame-{frame}")
passer[0].location.z = -6
for frame in range(305, 461):
    t = frame / 25
    reach = smooth((t - 13.88) * 3) * smooth((17.05 - t) * 3)
    walk = max(0, 14 - t) - max(0, t - 17)
    pose(
        driver,
        -1.631 + max(0, walk) * 0.16,
        -2.06 - abs(walk) * 2.86,
        -0.35 if t < 17 else math.pi,
        t,
        reach,
    )
    door.rotation_euler.z = 0.74 * smooth((t - 14) * 1.8) * smooth((16.95 - t) * 1.8)
    render(f"frame-{frame}")
driver[0].location.z = -6
for frame in range(625, 726):
    distance = 11.15 * ((frame - 625) / 100) ** 1.5
    suv.location.x = -1.305 + distance
    for wheel in wheels:
        wheel.rotation_euler.y = distance / 0.406
    render(f"frame-{frame}")
render("empty")
suv.location.x = 13
# Independent reference and exit views. The adjacent parked cars are outside the shot.
shape((13, 1.74, 0.03), (18, 0.18, 0.06), gold)
shape((13, 2.56, 0.09), (18, 1.4, 0.18), stone)
shape((13, -3.04, 0.01), (18, 0.14, 0.02), white)
for y in range(-3, 2):
    shape((9.5, y, 0.01), (1.48, 0.43, 0.02), white)
cam.data.ortho_scale = 7.6
for label, xyz in [
    ("front", (8, -6, 4)),
    ("rear", (-8, -6, 4)),
    ("exit-02", (-7, -9, 8)),
    ("exit-01", (-5, -10, 8)),
]:
    if label.startswith("exit-"):
        cam.data.ortho_scale = 9.6
    if label == "exit-01":
        for bar in roof:
            bar.hide_render = True
    cam.location = suv.location + Vector(xyz)
    cam.rotation_euler = (
        (Vector((0, 0, 0.9)) - Vector(xyz)).to_track_quat("-Z", "Y").to_euler()
    )
    render(label)
