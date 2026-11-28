import os
import numpy as np
import bpy

# Switcher: convert the two tree models to point clouds
# Run this inside Blender: Scripting tab > Open > Run Script.
# Converts .glb / .gltf models into colored point-cloud .ply files for TouchDesigner.
# =====================  EDIT ONLY THIS SECTION  =====================
PROJECT_DIR = "D:/Creative/TouchDesigner/Projects/Switcher"   # <- your TouchDesigner project folder
MODELS = ["fantasy", "weeping"]   # file or folder names of your two .glb models in the Geo folder
JOBS = [(f"{PROJECT_DIR}/Geo/{m}.glb", f"{PROJECT_DIR}/Geo/{m}.ply") for m in MODELS]
# ====================================================================
NUM_POINTS = 250000
MAX_TEXTURE = 2048   # big textures are shrunk to this size to save memory
# ====================================================================


def srgb_from_linear(c):
    c = np.clip(np.asarray(c, dtype=np.float32), 0.0, 1.0)
    return np.where(c <= 0.0031308, c * 12.92, 1.055 * np.power(c, 1 / 2.4) - 0.055)


def find_image(sock, depth=0):
    """Follow links upstream from a socket until an Image Texture node is found."""
    if depth > 8 or not sock.is_linked:
        return None
    node = sock.links[0].from_node
    if node.type == 'TEX_IMAGE':
        return node.image
    for inp in node.inputs:
        img = find_image(inp, depth + 1)
        if img is not None:
            return img
    return None


def material_info(mat):
    info = {"pix": None, "w": 0, "h": 0,
            "color": np.array([0.8, 0.8, 0.8], dtype=np.float32), "use_alpha": False}
    tree = getattr(mat, "node_tree", None) if mat is not None else None
    if tree is None:
        return info
    bsdf = next((n for n in tree.nodes if n.type == 'BSDF_PRINCIPLED'), None)
    if bsdf is None:
        return info
    bc = bsdf.inputs['Base Color']
    info["color"] = np.array(bc.default_value[:3], dtype=np.float32)
    img = find_image(bc)
    if img is not None and img.size[0] > 0 and img.size[1] > 0:
        w, h = img.size
        biggest = max(w, h)
        if biggest > MAX_TEXTURE:
            f = MAX_TEXTURE / biggest
            img.scale(max(1, int(w * f)), max(1, int(h * f)))
            w, h = img.size
        px = np.empty(w * h * 4, dtype=np.float32)
        img.pixels.foreach_get(px)
        info["pix"] = px.reshape(h, w, 4)
        info["w"], info["h"] = w, h
        info["use_alpha"] = bsdf.inputs['Alpha'].is_linked
    return info


def collect_triangles():
    depsgraph = bpy.context.evaluated_depsgraph_get()
    A, B, C, UV, MID = [], [], [], [], []
    mats, mat_ids = [], {}
    for obj in bpy.context.scene.objects:
        if obj.type != 'MESH':
            continue
        ev = obj.evaluated_get(depsgraph)
        mesh = ev.to_mesh()
        mesh.calc_loop_triangles()
        nt = len(mesh.loop_triangles)
        if nt == 0:
            ev.to_mesh_clear()
            continue
        nv = len(mesh.vertices)
        co = np.empty(nv * 3, dtype=np.float32)
        mesh.vertices.foreach_get("co", co)
        co = co.reshape(nv, 3)
        M = np.array(ev.matrix_world, dtype=np.float32)
        co = co @ M[:3, :3].T + M[:3, 3]

        tv = np.empty(nt * 3, dtype=np.int32)
        mesh.loop_triangles.foreach_get("vertices", tv)
        tv = tv.reshape(nt, 3)
        tl = np.empty(nt * 3, dtype=np.int32)
        mesh.loop_triangles.foreach_get("loops", tl)
        tl = tl.reshape(nt, 3)
        tm = np.empty(nt, dtype=np.int32)
        mesh.loop_triangles.foreach_get("material_index", tm)

        layer = mesh.uv_layers.active
        if layer is not None:
            uvl = np.empty(len(mesh.loops) * 2, dtype=np.float32)
            try:
                # Blender 3.5 and newer (including 5.x): UVs live in the attribute system
                mesh.attributes[layer.name].data.foreach_get("vector", uvl)
            except Exception:
                # older Blender versions
                layer.data.foreach_get("uv", uvl)
            uv = uvl.reshape(-1, 2)[tl]
        else:
            uv = np.zeros((nt, 3, 2), dtype=np.float32)

        slots = [s.material for s in obj.material_slots] or [None]
        local_to_global = []
        for m in slots:
            key = m.name if m is not None else "__none__"
            if key not in mat_ids:
                mat_ids[key] = len(mats)
                mats.append(material_info(m))
            local_to_global.append(mat_ids[key])
        tm = np.clip(tm, 0, len(slots) - 1)
        mid = np.array(local_to_global, dtype=np.int32)[tm]

        A.append(co[tv[:, 0]]); B.append(co[tv[:, 1]]); C.append(co[tv[:, 2]])
        UV.append(uv); MID.append(mid)
        ev.to_mesh_clear()

    if not A:
        raise RuntimeError("No mesh objects found in this .glb")
    return (np.concatenate(A), np.concatenate(B), np.concatenate(C),
            np.concatenate(UV), np.concatenate(MID), mats)


def sample_surface(A, B, C, UV, MID, mats, n, seed=1):
    area = 0.5 * np.linalg.norm(np.cross(B - A, C - A), axis=1)
    area = np.nan_to_num(area)
    p = area / area.sum()
    rng = np.random.default_rng(seed)
    pts, cols = [], []
    got = 0
    for _ in range(10):
        if got >= n:
            break
        m = int((n - got) * 1.4) + 1000
        i = rng.choice(len(p), size=m, p=p)
        r1 = np.sqrt(rng.random(m)).astype(np.float32)
        r2 = rng.random(m).astype(np.float32)
        u, v, w = 1 - r1, r1 * (1 - r2), r1 * r2
        P = u[:, None] * A[i] + v[:, None] * B[i] + w[:, None] * C[i]
        uv = u[:, None, None] * UV[i, 0:1] + v[:, None, None] * UV[i, 1:2] + w[:, None, None] * UV[i, 2:3]
        uv = uv[:, 0, :]
        mid = MID[i]
        rgb = np.empty((m, 3), dtype=np.float32)
        alpha = np.ones(m, dtype=np.float32)
        for g in np.unique(mid):
            sel = mid == g
            info = mats[g]
            if info["pix"] is None:
                rgb[sel] = srgb_from_linear(info["color"])
            else:
                h, wd = info["h"], info["w"]
                ix = np.minimum(((uv[sel, 0] % 1.0) * wd).astype(np.int64), wd - 1)
                iy = np.minimum(((uv[sel, 1] % 1.0) * h).astype(np.int64), h - 1)
                t = info["pix"][iy, ix]
                rgb[sel] = t[:, :3]
                if info["use_alpha"]:
                    alpha[sel] = t[:, 3]
        keep = alpha >= 0.5
        pts.append(P[keep]); cols.append(rgb[keep])
        got += int(keep.sum())
    P = np.concatenate(pts)[:n]
    C = np.concatenate(cols)[:n]
    return P, C


def write_ply(path, P, C):
    n = len(P)
    dt = np.dtype([('x', '<f4'), ('y', '<f4'), ('z', '<f4'),
                   ('red', 'u1'), ('green', 'u1'), ('blue', 'u1')])
    arr = np.empty(n, dtype=dt)
    arr['x'], arr['y'], arr['z'] = P[:, 0], P[:, 1], P[:, 2]
    c8 = np.clip(np.round(C * 255.0), 0, 255).astype(np.uint8)
    arr['red'], arr['green'], arr['blue'] = c8[:, 0], c8[:, 1], c8[:, 2]
    header = ("ply\nformat binary_little_endian 1.0\n"
              "element vertex %d\n"
              "property float x\nproperty float y\nproperty float z\n"
              "property uchar red\nproperty uchar green\nproperty uchar blue\n"
              "end_header\n" % n).encode('ascii')
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'wb') as f:
        f.write(header)
        f.write(arr.tobytes())


def to_touchdesigner_space(P):
    # Blender is Z-up, TouchDesigner is Y-up
    P = np.stack([P[:, 0], P[:, 2], -P[:, 1]], axis=1)
    mn, mx = P.min(axis=0), P.max(axis=0)
    centre = (mn + mx) / 2.0
    scale = 2.0 / float((mx - mn).max())
    return ((P - centre) * scale).astype(np.float32)


def resolve_model_path(p):
    """Accept a .glb/.gltf file, or a folder that contains one, and return the real file."""
    p = os.path.normpath(p)
    if os.path.isfile(p):
        return p
    if os.path.isdir(p):
        found = []
        for root, _dirs, files in os.walk(p):
            for f in files:
                if f.lower().endswith((".glb", ".gltf")):
                    found.append(os.path.join(root, f))
        found.sort(key=lambda x: (not x.lower().endswith(".glb"), len(x)))
        if found:
            return found[0]
        raise RuntimeError("That folder has no .glb or .gltf file inside it: " + p)
    raise RuntimeError("Cannot find this path on disk: " + p)


def clear_scene():
    for coll in (bpy.data.objects, bpy.data.meshes, bpy.data.materials, bpy.data.images):
        for item in list(coll):
            try:
                coll.remove(item)
            except Exception:
                pass


def run_job(glb_path, ply_path):
    clear_scene()
    glb_path = resolve_model_path(glb_path)
    print("Using file:", glb_path)
    bpy.ops.import_scene.gltf(filepath=glb_path)
    A, B, C, UV, MID, mats = collect_triangles()
    P, Col = sample_surface(A, B, C, UV, MID, mats, NUM_POINTS)
    P = to_touchdesigner_space(P)
    write_ply(ply_path, P, Col)
    print("DONE:", ply_path, "-", len(P), "points")
    clear_scene()


for glb, ply in JOBS:
    print("Converting", glb)
    run_job(glb, ply)
print("ALL FINISHED")
