"""Generate original articulated expedition suits and a landing shuttle with Blender 4.3 / Cycles."""

import math
import sys
from math import cos, pi, sin, sqrt, tau
from pathlib import Path

import bpy
from mathutils import Matrix, Vector

# These files are distributed with the game. Regeneration is optional.
out = Path(__file__).resolve().parents[1] / "assets" / "ground"
out.mkdir(exist_ok=True, parents=True)
kind = sys.argv[sys.argv.index("--") + 1]
if kind not in ("scout", "heavy", "orb", "swarm", "lander"):
    raise ValueError("Choose scout, heavy, orb, swarm or lander.")
bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
sc.render.engine = "CYCLES"
sc.cycles.samples = 6 if kind != "lander" else 12
sc.cycles.use_denoising = False
sc.cycles.use_adaptive_sampling = True
sc.cycles.max_bounces = 3
sc.cycles.diffuse_bounces = 1
sc.cycles.glossy_bounces = 1
sc.cycles.transparent_max_bounces = 1
sc.render.film_transparent = True
sc.render.image_settings.file_format = "PNG"
sc.render.image_settings.color_mode = "RGBA"
sc.render.resolution_percentage = 100
sc.render.resolution_x = sc.render.resolution_y = 896 if kind != "lander" else 1024
sc.world = bpy.data.worlds.new("Studio")
sc.world.use_nodes = True
sc.world.node_tree.nodes.get("Background").inputs[0].default_value = (0.42, 0.5, 0.61, 1)
sc.view_settings.view_transform = "AgX"
sc.view_settings.look = "AgX - Medium High Contrast"
sc.view_settings.exposure = -0.25


def light(pos, color, strength, angle):
    data = bpy.data.lights.new("Sun", "SUN")
    data.energy = strength
    data.color = color
    data.angle = angle
    obj = bpy.data.objects.new("Sun", data)
    sc.collection.objects.link(obj)
    obj.rotation_euler = (-Vector(pos)).to_track_quat("-Z", "Y").to_euler()


light((-4, -5, 9), (0.87, 0.94, 1), 3.7, 0.3)
light((1, 5, 4), (1, 0.73, 0.44), 6, 0.27)
light((7, -3, 2), (0.74, 0.87, 1), 1.85, 0.35)
materials = []


def material(tint, metal=0.38, rough=0.38, glow=0):
    mat = bpy.data.materials.new(str(tint))
    mat.use_nodes = True
    p = mat.node_tree.nodes.get("Principled BSDF")
    p.inputs["Base Color"].default_value = (*tint, 1)
    p.inputs["Roughness"].default_value = rough
    p.inputs["Metallic"].default_value = metal
    if glow:
        p.inputs["Emission Color"].default_value = (*tint, 1)
        p.inputs["Emission Strength"].default_value = glow
    materials.append(mat)
    return len(materials) - 1


C = material((0.006, 0.17, 0.63), 0.21)
B = material((0.005, 0.046, 0.16))
W = material((0.65, 0.71, 0.74), 0.3)
S = material((0.24, 0.27, 0.31), 0.65, 0.27)
D = material((0.047, 0.063, 0.078), 0.68)
K = material((0.009, 0.013, 0.018), 0.4)
A = material((0.97, 0.41, 0.062), 0.38)
G = material((0.008, 0.55, 1), 0.05, 0.17, 3.8)
E = material((0.23, 0.85, 1), 0.08, 0.23, 5.6)
O = material((1, 0.16, 0.01), 0.2, 0.3, 2.4)


def rot(rx=0, ry=0, rz=0):
    return Matrix.Rotation(rz, 3, "Z") @ Matrix.Rotation(ry, 3, "Y") @ Matrix.Rotation(rx, 3, "X")


def poly(points, sides, c, center, orient):
    offset = len(verts)
    for p in points:
        verts.append(origin + turn @ (Vector(center) + orient @ Vector(p)))
    for side in sides:
        faces.append(tuple(offset + i for i in side))
        ids.append(c)


def box(loc, size, c, ry=0, rx=0, rz=0, taper=1):
    x, y, z = [i * 0.5 for i in size]
    v = [
        (a * x * f, b * y * f, h * z)
        for h, f in ((-1, 1), (1, taper))
        for a, b in ((-1, -1), (1, -1), (1, 1), (-1, 1))
    ]
    poly(
        v,
        [(3, 2, 1, 0), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)],
        c,
        loc,
        rot(rx, ry, rz),
    )


def pipe(p, q, r, col, end=None, n=12):
    p, q = Vector(p), Vector(q)
    v = q - p
    if v.length < 1e-5:
        return
    h = v.length * 0.5
    pts = [
        (sin(i * tau / n) * rr, -cos(i * tau / n) * rr, z)
        for z, rr in ((-h, r), (h, end if end is not None else r))
        for i in range(n)
    ]
    sides = [list(reversed(range(n))), list(range(n, n * 2))] + [
        (i, (i + 1) % n, n + (i + 1) % n, n + i) for i in range(n)
    ]
    poly(pts, sides, col, (p + q) * 0.5, v.to_track_quat("Z", "Y").to_matrix())


def bar(a, b, width, depth, col):
    a, b = Vector(a), Vector(b)
    x = width * 0.5
    y = depth * 0.5
    z = (b - a).length * 0.5
    poly(
        [(i * x, j * y, k * z) for k in (-1, 1) for i, j in ((-1, -1), (1, -1), (1, 1), (-1, 1))],
        [(3, 2, 1, 0), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)],
        col,
        (a + b) * 0.5,
        (b - a).to_track_quat("Z", "Y").to_matrix(),
    )


def axis(p, r, w, c):
    x, y, z = p
    pipe((x, y - w / 2, z), (x, y + w / 2, z), r, c)


def step(t):
    u = t % 1
    if u < 0.56:
        return 0.39 - 0.78 * u / 0.56, 0
    a = (u - 0.56) / 0.44
    return -0.39 + 0.78 * (a * a * (3 - 2 * a)), 0.175 * sin(a * pi)


def leg(z, i, t, heavy):
    off, h = step(t)
    y = i * (0.305 if not heavy else 0.45)
    ankle = (off, y, 0.23 + h)
    hip = (-0.08, y, z)
    dist = math.hypot(z - ankle[2], hip[0] - off)
    height = sqrt(max(0.002, 0.72**2 - (dist / 2) ** 2))
    direction = -1 if heavy else 1
    knee = (
        (hip[0] + off) / 2 + direction * (z - ankle[2]) * height / dist,
        y,
        (ankle[2] + z) * 0.5 + direction * (off - hip[0]) * height / dist,
    )
    x, _, k = knee
    box((off + 0.033, y, 0.114 + h), (0.67, 0.415, 0.205), K, taper=0.77)
    box((off + 0.115, y, 0.183 + h), (0.55, 0.414, 0.207), S, taper=0.77)
    box((off + 0.282, y, 0.204 + h), (0.264, 0.44, 0.183), W, ry=0.14, taper=0.74)
    axis(ankle, 0.14, 0.475, D)
    bar(hip, knee, 0.38, 0.32, D)
    bar(ankle, knee, 0.225, 0.21, K)
    pipe((off - 0.12, y, 0.28 + h), (x - 0.12, y, k), 0.055, S)
    bar((off + 0.04, y, 0.34 + h), (x + 0.04, y, k), 0.31, 0.353, S if heavy else W)
    axis(knee, 0.201, 0.456, K)
    axis(knee, 0.133, 0.485, S)
    box((x + 0.134, y, k + 0.016), (0.223, 0.45, 0.357), C, ry=-0.14, taper=0.9)
    box((x + 0.254, y, k + 0.03), (0.03, 0.16, 0.055), G)
    axis(hip, 0.23, 0.43, D)


def biped(t, heavy):
    z = 1.48 - 0.048 * cos(4 * pi * t)
    for i in (-1, 1):
        leg(z, i, t + (i == 1) * 0.5, heavy)
    box((0, 0, z), (0.68, 1.05 if heavy else 0.88, 0.44), D, taper=0.83)
    box((0.31, 0, z), (0.21, 0.56, 0.27), W, ry=-0.12)
    pipe((0, 0, z + 0.18), (0, 0, z + 0.49), 0.275, K)
    for k in range(3):
        pipe((0, 0, z + 0.18 + k * 0.085), (0, 0, z + 0.206 + k * 0.085), 0.296, S)
    z += 0.36
    if heavy:
        box((-0.24, 0, z + 0.34), (1.24, 1.2, 0.84), D, ry=-0.07, taper=0.86)
        box((0.15, 0, z + 0.4), (1.18, 1.24, 0.65), C, ry=0.085, taper=0.85)
        box((0.61, 0, z + 0.365), (0.46, 1.06, 0.48), W, ry=0.17, taper=0.82)
        box((0.84, 0, z + 0.385), (0.14, 0.83, 0.225), K, ry=0.17)
        box((0.916, 0, z + 0.38), (0.03, 0.59, 0.083), O)
        box((0.247, 0, z + 0.804), (0.78, 0.93, 0.185), W, ry=0.07, taper=0.84)
        for i in (-1, 1):
            box((-0.35, i * 0.66, z + 0.48), (0.82, 0.36, 0.95), C, ry=-0.3)
            box((-0.48, i * 0.66, z + 0.97), (0.53, 0.386, 0.12), W, ry=-0.3)
            for n in range(4):
                box((-0.54 + n * 0.121, i * 0.856, z + 0.54), (0.047, 0.027, 0.33), K, ry=0.3)
            pipe((-0.3, i * 0.59, z + 0.85), (-0.39, i * 0.59, z + 1.285), 0.025, S)
            box((0.115, i * 0.79, z + 0.19), (1.18, 0.4, 0.655), K, taper=0.94)
            box((0.21, i * 0.81, z + 0.28), (1.133, 0.425, 0.505), C, ry=0.07, taper=0.78)
            box((0.033, i * 1.014, z + 0.2), (0.17, 0.032, 0.44), W, ry=0.04)
            box((0.584, i * 0.81, z + 0.224), (0.36, 0.45, 0.34), S)
            box((0.762, i * 0.81, z + 0.22), (0.08, 0.27, 0.19), K)
            box((0.809, i * 0.81, z + 0.23), (0.04, 0.185, 0.092), G)
            box((-0.02, i * 0.91, z - 0.195), (0.514, 0.33, 0.213), D, ry=-0.13)
    else:
        box((0.006, 0, z + 0.346), (0.94, 0.99, 0.715), D, ry=-0.08, taper=0.8)
        box((0.196, 0, z + 0.438), (0.824, 1.16, 0.518), C, ry=-0.17, taper=0.84)
        box((0.556, 0, z + 0.428), (0.18, 0.645, 0.362), W, ry=-0.2, taper=0.86)
        box((0.65, 0, z + 0.462), (0.055, 0.302, 0.093), K)
        box((0.691, 0, z + 0.462), (0.031, 0.153, 0.045), G)
        box((-0.52, 0, z + 0.39), (0.41, 0.78, 0.85), D, ry=-0.14)
        for i in (-1, 1):
            box((-0.52, i * 0.38, z + 0.43), (0.36, 0.245, 0.83), S, ry=-0.14)
            box((-0.555, i * 0.38, z + 0.71), (0.40, 0.27, 0.25), C, ry=-0.14)
            box((-0.47, i * 0.38, z + 0.12), (0.39, 0.27, 0.095), G, ry=-0.14)
        pipe((-0.52, 0.4, z + 0.88), (-0.61, 0.4, z + 1.46), 0.021, K)
        box((0.074, 0, z + 0.865), (0.54, 0.51, 0.49), K, ry=-0.09)
        box((0.061, 0, z + 1.05), (0.618, 0.554, 0.298), W, taper=0.85)
        box((0.341, 0, z + 0.956), (0.136, 0.522, 0.154), K, ry=0.03)
        box((0.419, 0, z + 0.957), (0.041, 0.44, 0.073), G)
        box((0.227, 0, z + 0.777), (0.302, 0.484, 0.154), S, taper=0.76)
        for i in (-1, 1):
            axis((0.02, i * 0.277, z + 0.916), 0.181, 0.065, S)
            axis((0.02, i * 0.322, z + 0.916), 0.10, 0.049, C)
            y = i * 0.684
            shift = i * 0.21 * cos(tau * t)
            p = (0.05, y, z + 0.493)
            q = (-0.03 + shift, y, z - 0.087)
            end = (0.512 + shift, y * 0.921, z - 0.156 + shift * 0.36)
            bar(p, q, 0.29, 0.327, D)
            axis(q, 0.191, 0.461, K)
            axis(q, 0.136, 0.488, S)
            box((0.01, y, z + 0.598), (0.742, 0.52, 0.52), C, ry=0.025, taper=0.77)
            box((0.05, y, z + 0.838), (0.62, 0.44, 0.118), W, ry=0.025, taper=0.85)
            box((0.136, i * 0.932, z + 0.539), (0.174, 0.022, 0.322), W, ry=0.18)
            bar(q, end, 0.393, 0.354, C)
            box(end, (0.293, 0.344, 0.319), D, ry=0.07)
            box((end[0] + 0.109, end[1], end[2]), (0.134, 0.285, 0.108), G, ry=0.07)


def spider(t):
    z = 1.04 + sin(t * 4 * pi) * 0.046
    for i in (-1, 1):
        for j in (-1, 0, 1):
            a = t + ((i + j) % 2) * 0.5 + (i == 1) * 0.5
            step_x, h = step(a)
            hip = (j * 0.58, i * 0.32, z + 0.02)
            joint = (j * 1.08 + step_x * 0.28, i * 0.82, z + 0.36 + h * 0.72)
            toe = (j * 1.235 + step_x, i * 1.2, 0.045 + h)
            pipe(hip, joint, 0.17, D, 0.192)
            pipe(joint, toe, 0.143, S, 0.048)
            pipe(joint, Vector(joint).lerp(Vector(toe), 0.42), 0.202, C, 0.126)
            pipe(joint, Vector(joint).lerp(Vector(hip), 0.59), 0.221, W, 0.097)
            box(toe, (0.225, 0.17, 0.135), K)
            axis(joint, 0.134, 0.276, D)
    box((0, 0, z + 0.08), (1.77, 0.8, 0.538), K, taper=0.745)
    for n in range(4):
        x = -0.848 + 0.432 * n
        box((x, 0, z + 0.403), (0.58, 0.988, 0.53), C, ry=-0.12 + n * 0.082, taper=0.64)
        box((x, 0, z + 0.647), (0.356, 0.431, 0.155), W, ry=0.043, taper=0.72)
        for i in (-1, 1):
            box((x, i * 0.446, z + 0.345), (0.278, 0.238, 0.137), S, ry=0.03, taper=0.72)
            box((x, i * 0.531, z + 0.32), (0.161, 0.098, 0.061), G)
    box((0.926, 0, z + 0.278), (0.503, 0.8, 0.466), W, ry=0.207, taper=0.76)
    box((1.13, 0, z + 0.294), (0.148, 0.748, 0.25), K, ry=0.207)
    for i in (-1, 0, 1):
        box((1.216, i * 0.204, z + 0.3), (0.06, 0.099, 0.085), O, ry=0.207)
    for i in (-1, 1):
        pipe((0.692, i * 0.343, z + 0.236), (1.34, i * 0.329, z - 0.24), 0.108, D, 0.048)


def drone(t):
    z = 1.36 + 0.14 * sin(t * tau)
    pipe((0, 0, z - 0.58), (0, 0, z + 0.14), 0.44, S, 0.833)
    pipe((0, 0, z - 0.664), (0, 0, z - 0.538), 0.361, G, 0.465)
    pipe((0, 0, z + 0.14), (0, 0, z + 0.56), 0.82, C, 0.37)
    pipe((0, 0, z + 0.54), (0, 0, z + 0.68), 0.414, W, 0.23)
    pipe((0, 0, z + 0.015), (0, 0, z + 0.178), 0.815, K, 0.835)
    pipe((0, 0, z + 0.065), (0, 0, z + 0.14), 0.84, G)
    for i in (-1, 1):
        for j in (-1, 1):
            a = (j * 0.71, i * 0.603, z + 0.36)
            b = (j * 1.25, i * 0.87, z - 0.547 + 0.13 * cos(t * tau))
            pipe((0, 0, z), a, 0.116, D)
            pipe(a, b, 0.28, C, 0.06, 6)
            pipe(a, (j * 0.85, i * 0.78, z + 1.126 + 0.23 * cos(t * tau)), 0.255, W, 0.026, 6)
            axis(a, 0.188, 0.51, S)
    box((0.82, 0, z + 0.114), (0.246, 0.415, 0.396), K, taper=0.66)
    box((0.94, 0, z + 0.117), (0.052, 0.227, 0.259), O, taper=0.68)


def lander():
    # Pressurized ferry, cargo ramp and four gimballed vertical lift pods.
    box((-0.24, 0, 0.026), (5.13, 1.97, 1.05), D, taper=0.908)
    box((-0.42, 0, 0.474), (4.32, 1.98, 0.881), W, taper=0.87)
    box((-0.399, 0, 0.936), (3.72, 1.345, 0.226), S, taper=0.842)
    box((-0.54, 0, 1.054), (2.866, 0.931, 0.146), W, taper=0.928)
    for i in (-1, 1):
        box((-0.98, i * 0.454, 1.169), (0.793, 0.33, 0.15), D, taper=0.844)
        for n in range(5):
            box((-1.26 + n * 0.133, i * 0.454, 1.25), (0.039, 0.25, 0.04), K)
        box((1.011, i * 0.414, 1.096), (0.542, 0.382, 0.2), C, taper=0.615)
        box((-2.08, 0.81 * i, 1.255), (0.796, 0.113, 1.094), C, ry=-0.408, taper=0.515)
        box((-2.259, 0.81 * i, 1.664), (0.552, 0.135, 0.11), W, ry=-0.408)
        for n in range(5):
            x = -1.569 + n * 0.595
            box((x, i * 0.988, 0.228), (0.559, 0.20, 0.846), S if n % 2 else W, taper=0.952)
            box((x, i * 1.094, 0.347), (0.434, 0.072, 0.227), K)
            box((x, i * 1.132, 0.371), (0.334, 0.034, 0.084), G)
            box((x, i * 1.096, 0.036), (0.552, 0.041, 0.086), C)
        box((-0.466, i * 0.95, -0.298), (3.421, 0.288, 0.243), D)
        box((-0.466, i * 1.108, -0.284), (3.295, 0.113, 0.121), A)
        box((-1.97, i * 1.28, 0.643), (1.872, 1.64, 0.302), W, ry=0.013, rz=0.155 * i, taper=0.813)
        box((1.192, i * 1.38, 0.522), (1.061, 1.443, 0.274), C, taper=0.761)
        for k in (-1, 1):
            x = -2.022 if k < 0 else 1.382
            y = i * (1.858 if k < 0 else 1.69)
            r = 0.591 if k < 0 else 0.525
            pipe((x, y, -0.378), (x, y, 0.786), r, D, r * 0.902, 16)
            pipe((x, y, 0.015), (x, y, 0.715), r * 1.02, C, r * 0.956, 16)
            pipe((x, y, 0.635), (x, y, 0.842), r * 1.017, W, r * 0.862, 16)
            pipe((x, y, 0.843), (x, y, 0.89), r * 0.791, K)
            pipe((x, y, 0.89), (x, y, 0.949), r * 0.527, S, r * 0.376)
            pipe((x, y, 0.95), (x, y, 1.029), r * 0.237, W, r * 0.101)
            for n in range(8):
                angle = n * pi / 4
                box(
                    (x + cos(angle) * r * 0.642, y + sin(angle) * r * 0.642, 0.894),
                    (0.224, 0.083, 0.086),
                    S,
                    rz=angle,
                )
                box(
                    (x + cos(angle) * r * 0.956, y + sin(angle) * r * 0.956, 0.245),
                    (0.133, 0.098, 0.626),
                    W if n % 2 else S,
                    rz=angle,
                )
            for h in [-0.02, -0.195, -0.35]:
                pipe((x, y, h - 0.05), (x, y, h), r * 1.038, S)
            pipe((x, y, -0.649), (x, y, -0.345), r * 0.793, D, r * 0.945)
            pipe((x, y, -0.732), (x, y, -0.601), r * 0.841, G, r * 0.837)
            pipe((x, y, -0.769), (x, y, -0.731), r * 0.77, E)
            box((x + 0.48, y, 0.357), (0.477, 0.476, 0.554), W, ry=0.141, taper=0.881)
            box((x + 0.718, y, 0.37), (0.121, 0.354, 0.112), O)
        pipe((-2.808, i * 0.695, 0.565), (-2.362, i * 0.695, 0.479), 0.433, D, 0.52)
        pipe((-2.94, i * 0.695, 0.578), (-2.816, i * 0.695, 0.565), 0.328, G, 0.37)
    box((2.012, 0, 0.132), (1.839, 1.847, 1.052), W, ry=0.167, taper=0.86)
    box((2.572, 0, 0.474), (1.298, 1.57, 0.832), B, ry=0.396, taper=0.707)
    box((2.853, 0, 0.516), (0.958, 1.602, 0.744), K, ry=0.401, taper=0.65)
    box((2.902, 0, 0.529), (0.897, 1.632, 0.558), G, ry=0.442, taper=0.604)
    box((2.796, 0, 0.771), (1.042, 1.224, 0.208), D, ry=0.461, taper=0.701)
    box((2.637, 0, 0.876), (0.762, 1.176, 0.252), W, ry=0.293, taper=0.643)
    box((3.014, 0, 0.107), (0.879, 1.741, 0.48), C, ry=0.139, taper=0.892)
    box((2.851, 0, -0.157), (0.988, 1.574, 0.285), D, ry=0.081)
    for i in (-1, 1):
        box((2.45, 0.862 * i, 0.145), (1.501, 0.183, 0.388), W, ry=0.167, taper=0.903)
        box((2.53, 0.81 * i, -0.102), (0.69, 0.255, 0.145), D)
        box((3.43, 0.544 * i, 0.087), (0.095, 0.383, 0.162), K)
        box((3.486, 0.544 * i, 0.087), (0.044, 0.27, 0.078), E)
        bar((3.36, 0.51 * i, 0.309), (2.838, 0.434 * i, 0.904), 0.08, 0.08, W)
        box((-1.973, i * 0.791, -0.684), (0.166, 0.175, 0.587), K, ry=-0.113)
        box((1.62, i * 0.741, -0.628), (0.165, 0.173, 0.485), D, ry=0.099)
        box((-0.256, i * 0.812, -0.947), (4.396, 0.212, 0.146), S)
        box((1.986, i * 0.812, -0.859), (0.401, 0.221, 0.136), S, ry=-0.417)
    box((2.3, 0, -0.45), (0.74, 0.97, 0.29), D)
    box((2.57, 0, -0.451), (0.22, 0.852, 0.118), G)
    box((-0.295, 0, -0.563), (3.55, 1.674, 0.334), S, taper=0.942)
    box((-0.451, 0, -0.743), (2.17, 0.648, 0.172), K)


face = kind == "lander"
dim = 8.3 if face else 4.5
turn = rot(rz=-0.391 if face else -0.435)
pitch = 0.279 if face else 0.256
camera_data = bpy.data.cameras.new("Atlas camera")
camera_data.type = "ORTHO"
camera_data.ortho_scale = dim * (1 if face else 4)
camera = bpy.data.objects.new("Atlas camera", camera_data)
sc.collection.objects.link(camera)
sc.camera = camera
camera.location = (0, -60 * cos(pitch), 60 * sin(pitch))
camera.rotation_euler = (pi * 0.5 - pitch, 0, 0)
for i in range(1 if face else 16):
    t = i / 16
    verts = []
    faces = []
    ids = []
    origin = (
        Vector((0, 0, -0.198))
        if face
        else Vector(
            (
                (i % 4 - 1.5) * dim,
                0,
                ((1.5 - i // 4) * dim - (1.46 if kind == "swarm" else 1.746)) / cos(pitch),
            )
        )
    )
    if face:
        lander()
    elif kind == "swarm":
        spider(t)
    elif kind == "orb":
        drone(t)
    else:
        biped(t, kind == "heavy")
    mesh = bpy.data.meshes.new("Pose")
    mesh.from_pydata(verts, [], faces)
    for mat in materials:
        mesh.materials.append(mat)
    mesh.polygons.foreach_set("material_index", ids)
    mesh.update()
    ob = bpy.data.objects.new("Model", mesh)
    sc.collection.objects.link(ob)
    bevel = ob.modifiers.new("Edges", "BEVEL")
    bevel.width = 0.038 if face else 0.022
    bevel.segments = 2
    bevel.limit_method = "ANGLE"
    bevel.angle_limit = 0.63
    bevel.use_clamp_overlap = False
    bevel.harden_normals = True
    normals = ob.modifiers.new("Normals", "WEIGHTED_NORMAL")
sc.render.filepath = str(out / (kind + ".png"))
bpy.ops.render.render(write_still=True)
