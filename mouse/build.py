"""
Skeletal mouse shell — parametric generator.

Parts produced (STL, millimetres, Z up, front of mouse = +Y):
  top_shell.stl      skin with flexure L/R buttons, middle-click tongue, 2 side buttons
  base.stl           floor plate: switch cradles, sensor rails, encoder bracket, XIAO pocket, cage
  sensor_bridge.stl  clamps sensor PCB, carries the middle-click switch
  scroll_wheel.stl   24 mm wheel, D-bore for a 6 mm flatted encoder shaft
  assembly_preview.stl  everything in place (+ simplified electronics), for viewing only

Run:  python3 build.py      (needs numpy scipy scikit-image manifold3d trimesh matplotlib)
"""
import json, sys
import numpy as np
import manifold3d as m3
import trimesh
from scipy import ndimage, interpolate
from skimage import measure
from matplotlib.path import Path

OUT = sys.argv[1] if len(sys.argv) > 1 else "stl"
V = 0.3                    # voxel size for the organic skin (mm)

# --------------------------------------------------------------------------- parameters
T = 2.0          # shell wall
CLR = 0.3        # base-to-wall clearance
BASE_T = 2.5     # floor thickness (z 0 .. 2.5)
Z_CUT = 13.0     # height of the slit that frees the main buttons from the side walls
Y_HINGE = 12.0   # main-button hinge band: y 12..16
SPINE = 8.5      # half width of centre spine
GAP = 1.0        # flexure gaps

# Omron D2FC-F-7N (12.8 x 5.8 x 6.5 body, plunger free height ~7.3)
SW_L, SW_W, SW_FREE = 12.8, 5.8, 7.3
NUB_GAP = 0.35   # air gap nub->plunger at rest
# 6x6x5 THT tact switch (side buttons)
TACT, TACT_BODY, TACT_TOT = 6.0, 3.5, 5.0
# Bourns PEC11R-4215F-S0024: 6 mm flatted shaft, 15 mm from mounting face, M7x0.75 bushing
ENC_SHAFT_L = 15.0
WHEEL_R, WHEEL_W = 12.5, 7.0
WHEEL_Y = 28.0
WHEEL_PROTRUDE = 3.2
# Seeed XIAO RP2040: 21 x 17.5, ~1.0 PCB, USB-C ~3.3 tall
XIAO_L, XIAO_W, XIAO_PCB, XIAO_USB_H = 21.0, 17.5, 1.0, 3.3
# PMW3360 breakout + LM19-LSI lens
SENSOR_Y = 2.0
PCB_BOTTOM_TO_SURFACE = 7.4   # PMW3360 datasheet assembly stack (lens ref plane 2.4 mm above surface)
SKATE = 0.7
SENS_PCB_T = 1.6
LENS_APERTURE = 22.6

L_SW = (19.0, 43.5)       # L/R switch centres (x mirrored)
MID_SW_Y = 6.0
SIDE_SW = [-10.0, -17.5]  # forward / back side-switch y

def pchip(pts):
    p = np.array(pts, float); o = np.argsort(p[:, 0])
    return interpolate.PchipInterpolator(p[o, 0], p[o, 1], extrapolate=True)

H_of_y = pchip([(68, 10), (62, 16), (55, 22), (45, 27), (30, 31.5), (15, 34.5), (0, 37),
                (-15, 38.5), (-30, 37), (-42, 33), (-52, 27), (-60, 20), (-68, 12)])

# top-view outline (CCW), thumb flare on the left
OUTLINE_PTS = [(0, 62.5), (-10, 61), (-20, 56), (-27, 46), (-30, 32), (-31, 21), (-34.5, 8),
               (-37.5, -6), (-37.5, -20), (-34.5, -31), (-30.5, -40), (-29, -48), (-26, -55),
               (-18, -61), (0, -62.5), (18, -61), (26, -55), (28.5, -44), (29, -28), (30, -8),
               (31, 12), (30, 32), (27, 46), (20, 56), (10, 61)]

def outline_poly(n=600):
    p = np.array(OUTLINE_PTS + [OUTLINE_PTS[0]], float)
    tck, _ = interpolate.splprep([p[:, 0], p[:, 1]], s=2.0, per=True)
    x, y = interpolate.splev(np.linspace(0, 1, n, endpoint=False), tck)
    poly = np.c_[x, y]
    a = 0.5 * np.sum(poly[:, 0] * np.roll(poly[:, 1], -1) - np.roll(poly[:, 0], -1) * poly[:, 1])
    return poly if a > 0 else poly[::-1]

OUTLINE = outline_poly()
OUT_CS = m3.CrossSection([OUTLINE])

# --------------------------------------------------------------------------- helpers
def box(x0, x1, y0, y1, z0, z1):
    return m3.Manifold.cube((x1 - x0, y1 - y0, z1 - z0)).translate((x0, y0, z0))

def cbox(cx, cy, z0, sx, sy, sz):
    return box(cx - sx / 2, cx + sx / 2, cy - sy / 2, cy + sy / 2, z0, z0 + sz)

def cyl(cx, cy, z0, h, r, seg=48):
    return m3.Manifold.cylinder(h, r, r, seg).translate((cx, cy, z0))

def prism(poly2d, z0, z1):
    return m3.Manifold.extrude(m3.CrossSection([np.asarray(poly2d, float)]), z1 - z0).translate((0, 0, z0))

def union(items):
    items = [i for i in items if i is not None]
    return m3.Manifold.batch_boolean(items, m3.OpType.Add)

def mirror_x(m):
    return m.mirror((1, 0, 0))

def smooth_blob(pts, n=120):
    p = np.array(list(pts) + [pts[0]], float)
    tck, _ = interpolate.splprep([p[:, 0], p[:, 1]], s=0, per=True)
    x, y = interpolate.splev(np.linspace(0, 1, n, endpoint=False), tck)
    poly = np.c_[x, y]
    a = 0.5 * np.sum(poly[:, 0] * np.roll(poly[:, 1], -1) - np.roll(poly[:, 0], -1) * poly[:, 1])
    return poly if a > 0 else poly[::-1]

def to_manifold(verts, faces):
    tm = trimesh.Trimesh(verts, faces, process=True)
    tm.merge_vertices()
    if tm.volume < 0:
        tm.invert()
    mf = m3.Manifold(m3.Mesh(vert_properties=np.asarray(tm.vertices, np.float32),
                             tri_verts=np.asarray(tm.faces, np.uint32)))
    assert mf.status() == m3.Error.NoError, mf.status()
    return mf

def save(mf, path):
    msh = mf.to_mesh()
    tm = trimesh.Trimesh(np.asarray(msh.vert_properties)[:, :3], np.asarray(msh.tri_verts), process=False)
    tm.export(path)
    return tm

# --------------------------------------------------------------------------- organic skin (voxel SDF)
xs = np.arange(-44, 40 + 1e-9, V); ys = np.arange(-68, 68 + 1e-9, V); zs = np.arange(-6, 47 + 1e-9, V)
X2, Y2 = np.meshgrid(xs, ys, indexing="ij")
ins2 = Path(OUTLINE).contains_points(np.c_[X2.ravel(), Y2.ravel()]).reshape(X2.shape)
# exact 2D distance to the outline (dense KD-tree) -> no staircase on the walls
from scipy.spatial import cKDTree
_seg = np.r_[OUTLINE, OUTLINE[:1]]
_dense = np.concatenate([np.linspace(_seg[i], _seg[i + 1], 8, endpoint=False) for i in range(len(OUTLINE))])
_dist, _ = cKDTree(_dense).query(np.c_[X2.ravel(), Y2.ravel()])
d2 = np.where(ins2, -1, 1) * _dist.reshape(X2.shape)
H = H_of_y(Y2)
S = np.minimum(H - 2.0, 19.0)
u = np.clip(-d2 / 17.0, 0, 1)
ZT = S + (H - S) * np.sqrt(1 - (1 - u) ** 2)
# saddle between the main buttons: the wheel sits in a shallow valley (like most mice)
DIP = 3.2
ZT -= DIP * np.exp(-(X2 / 6.5) ** 2) * np.clip((Y2 + 8) / 14, 0, 1) * np.clip((66 - Y2) / 8, 0, 1)
ZT = ndimage.gaussian_filter(ZT, 1.0)

print("voxel grid", len(xs), len(ys), len(zs))
gx, gy = np.gradient(ZT, V)
Z3_ = zs[None, None, :].astype(np.float32)
gtop = ((Z3_ - ZT[:, :, None]) / np.sqrt(1 + gx ** 2 + gy ** 2)[:, :, None]).astype(np.float32)
a = np.broadcast_to(d2[:, :, None].astype(np.float32), gtop.shape)
K = 5.0                                    # smooth-max radius: rounds the wall/top edge
h = np.clip(0.5 + 0.5 * (gtop - a) / K, 0, 1)
f = a * (1 - h) + gtop * h + K * h * (1 - h); del h, gtop
f = np.maximum(f, -(Z3_ + 5.0))
gr = np.gradient(f, V)
s = (f / np.maximum(np.sqrt(gr[0] ** 2 + gr[1] ** 2 + gr[2] ** 2), 0.35)).astype(np.float32)
del gr, f, a
s = ndimage.gaussian_filter(s, 0.6).astype(np.float32)
SG = (xs, ys, zs)

def s_at(p):
    p = np.atleast_2d(p)
    idx = [(p[:, i] - SG[i][0]) / V for i in range(3)]
    return ndimage.map_coordinates(s, idx, order=1, mode="nearest")

def z_surface(x, y, offset=0.0):
    """highest z where s <= -offset (offset=0: outer top surface; offset=T: inner surface)"""
    z = np.arange(0, 47, 0.02)
    v = s_at(np.c_[np.full_like(z, x), np.full_like(z, y), z]) + offset
    k = np.where(v <= 0)[0]
    return float(z[k[-1]])

def outline_x(y, side):
    """x of the outer outline at height-independent y (side=+1 right, -1 left)"""
    j = int(round((y - ys[0]) / V))
    row = ins2[:, j]; idx = np.where(row)[0]
    return xs[idx[-1]] if side > 0 else xs[idx[0]]

# variable wall thickness: thinned flexure hinges
X3 = X2[:, :, None]; Y3 = Y2[:, :, None]; Z3 = zs[None, None, :]
Tf = np.full(s.shape, T, np.float32)
Tf[np.broadcast_to((Y3 >= Y_HINGE) & (Y3 <= Y_HINGE + 4) & (np.abs(X3) > SPINE) & (Z3 > Z_CUT), s.shape)] = 1.2
Tf[np.broadcast_to((Y3 >= -6) & (Y3 <= -2) & (np.abs(X3) < 6) & (Z3 > 20), s.shape)] = 1.0
for y0, y1 in [(4.6, 8.0), (-35.4, -32.0)]:
    Tf[np.broadcast_to((X3 < -28) & (Y3 >= y0) & (Y3 <= y1) & (Z3 > 8) & (Z3 < 18), s.shape)] = 1.0

def mc(field):
    f = np.pad(field, 1, constant_values=10.0)
    v, fc, _, _ = measure.marching_cubes(f, 0.0, spacing=(V, V, V))
    v = v + np.array([xs[0] - V, ys[0] - V, zs[0] - V])
    return to_manifold(v, fc)

print("meshing skin ...")
body_solid = mc(s).trim_by_plane((0, 0, 1), 0.0)
skin = mc(np.maximum(s, -s - Tf)).trim_by_plane((0, 0, 1), 0.0)
cavity = body_solid - skin           # interior air (used to clip internal features)

# --------------------------------------------------------------------------- derived geometry
z_top_wheel = z_surface(0, WHEEL_Y)
Z_AXIS = z_top_wheel + WHEEL_PROTRUDE - WHEEL_R
X_FACE = WHEEL_W / 2 - ENC_SHAFT_L            # encoder mounting face (shaft tip flush with wheel side)
SENS_REST_Z = PCB_BOTTOM_TO_SURFACE - SKATE   # top of PCB rails above base underside
SENS_PCB_TOP = SENS_REST_Z + SENS_PCB_T

def sw_bottom_for(x, y, sx, sy, min_nub=2.0):
    # switch top must sit >= 1.2 mm under the LOWEST point of the (sloped) button over its footprint,
    # so the body never touches the button when pressed; nub fills the rest at the centre.
    lo = min(z_surface(x + a, y + b, T) for a in np.linspace(-sx / 2, sx / 2, 5) for b in np.linspace(-sy / 2, sy / 2, 7))
    return min(lo - 1.2, z_surface(x, y, T) - min_nub - NUB_GAP) - SW_FREE

Z_LSW = sw_bottom_for(L_SW[0], L_SW[1], SW_W, SW_L)
Z_MSW = sw_bottom_for(0, MID_SW_Y, SW_L, SW_W)

# XIAO: front edge as far forward as the curved nose allows
_op = Path(OUTLINE)
y_nose = min(max(y for y in np.arange(40, 63, 0.05) if _op.contains_point((x, y)))
             for x in np.linspace(-XIAO_W / 2 - 0.5, XIAO_W / 2 + 0.5, 12))
XIAO_Y1 = y_nose - T - 0.6
XIAO_Y0 = XIAO_Y1 - XIAO_L
USB_Z = BASE_T + XIAO_PCB + XIAO_USB_H / 2

# side buttons: inner wall x at the switch y
def wall_inner_x(y, z, side=-1):
    xx = np.arange(-44, -20, 0.02) if side < 0 else np.arange(20, 40, 0.02)[::-1]
    v = s_at(np.c_[xx, np.full_like(xx, y), np.full_like(xx, z)]) + T
    k = np.where(v <= 0)[0]
    return float(xx[k[0]])
SIDE_Z = 12.9
SIDE_WALL_X = [wall_inner_x(y, SIDE_Z) for y in SIDE_SW]

# screw bosses (shell -> base), placed ~5.5 mm in from the outline
def inward_point(y, side, inset=5.5):
    return outline_x(y, side) - side * inset
BOSSES = [(inward_point(55.5, -1), 55.5, "front"), (inward_point(55.5, 1), 55.5, "front"),
          (inward_point(-46, -1), -46, "rear"), (inward_point(-46, 1), -46, "rear"),
          (0.0, -62.5 + 6.0, "rear")]
Z_BOSS = BASE_T + 1.5   # base pads raise screw seat

print(f"wheel top surface z={z_top_wheel:.2f}, encoder axis z={Z_AXIS:.2f}, X_FACE={X_FACE:.2f}")
print(f"L/R switch bottom z={Z_LSW:.2f}, mid switch bottom z={Z_MSW:.2f}, XIAO y {XIAO_Y0:.2f}..{XIAO_Y1:.2f}")
print("side wall x", SIDE_WALL_X, "bosses", BOSSES)

# --------------------------------------------------------------------------- TOP SHELL
cut = []
# main buttons: spine gaps, side slit, hinge slot (leaving 2 flexure strips per side)
for sg in (1, -1):
    cut.append(box(*sorted([sg * SPINE, sg * (SPINE + GAP)]), Y_HINGE, 70, Z_CUT, 60))
    ring = OUT_CS - OUT_CS.offset(-7.0, m3.JoinType.Round)
    half = m3.CrossSection.square((40, 60)).translate((SPINE if sg > 0 else -SPINE - 40, Y_HINGE))
    cut.append(m3.Manifold.extrude(ring ^ half, GAP).translate((0, 0, Z_CUT)))
    slot = box(*sorted([sg * SPINE, sg * 45]), Y_HINGE, Y_HINGE + 4, Z_CUT, 60)
    for a, b in [(12, 16), (22, 26)]:
        slot = slot - box(*sorted([sg * a, sg * b]), Y_HINGE - 1, Y_HINGE + 5, Z_CUT, 60)
    cut.append(slot)
# wheel slot + middle-click tongue (hinged at rear, y=-6..-2 band with two strips)
cut.append(box(-5.8, 5.8, 14, 42, 18, 60))
cut += [box(5.0, 5.8, -6, 14.5, 22, 60), box(-5.8, -5.0, -6, 14.5, 22, 60), box(-2.5, 2.5, -6, -2, 22, 60)]
# side buttons (left thumb wall): forward hinged at front, back hinged at rear
zb0, zb1 = 8.0, 17.8
side_cuts = [box(-46, -28, -32, 8, zb0, zb0 + 0.8), box(-46, -28, -32, 8, zb1 - 0.8, zb1),
             box(-46, -28, -14.6, -13.0, zb0, zb1)]
for y0, y1 in [(4.6, 8.0), (-35.4, -32.0)]:
    side_cuts += [box(-46, -28, y0, y1, zb0, 11.0), box(-46, -28, y0, y1, 15.0, zb1)]
cut += side_cuts
# decorative windows: rear "eyes" through the roof, side slots
eye = smooth_blob([(-7.5, -23), (-15, -25), (-21.5, -31), (-22.5, -39), (-18.5, -45), (-12, -46),
                   (-8.5, -41), (-7, -32)])
cut += [prism(eye, 20, 60), prism(np.c_[-eye[::-1, 0], eye[::-1, 1]], 20, 60)]
def side_slot(y0, y1, zc, h, x0, x1):
    r = h / 2
    c = m3.Manifold.cylinder(x1 - x0, r, r, 32).rotate((0, 90, 0))
    return m3.Manifold.batch_hull([c.translate((x0, y0 + r, zc)), c.translate((x0, y1 - r, zc))])
cut += [side_slot(-42, -18, 9.5, 6, 20, 40), side_slot(-52, -40, 9.5, 5, -40, -20)]
def both(poly, z0=18, z1=60):
    poly = np.asarray(poly, float)
    return [prism(poly, z0, z1), prism(np.c_[-poly[::-1, 0], poly[::-1, 1]], z0, z1)]
# slanted "eye" vents behind the button hinges
cut += both(smooth_blob([(-10.5, 6.5), (-16, 5.5), (-23.5, 1.5), (-24, -0.5), (-17, 1.0), (-11, 2.5)]))
# shoulder windows (both flanks)
cut += both(smooth_blob([(-19.5, -3), (-24.5, -6), (-27.2, -13), (-26.5, -21), (-22, -22), (-19.5, -14)]))
# USB-C: receptacle hole + plug overmold recess
cut += [box(-4.7, 4.7, XIAO_Y1 - 1, 75, USB_Z - 1.8, USB_Z + 1.8),
        box(-6.6, 6.6, XIAO_Y1 + 1.0, 75, USB_Z - 3.9, USB_Z + 3.9)]
cut = union(cut)

add = []
# button nubs
for sg in (1, -1):
    x, y = sg * L_SW[0], L_SW[1]
    zb = Z_LSW + SW_FREE + NUB_GAP
    add.append(cbox(x, y, zb, 4.0, 7.0, z_surface(x, y, T) - zb + 0.8))
zb = Z_MSW + SW_FREE + NUB_GAP
add.append(cbox(0, MID_SW_Y, zb, 6.0, 4.0, z_surface(0, MID_SW_Y, T) - zb + 0.8))
for y, xw in zip(SIDE_SW, SIDE_WALL_X):
    add.append(box(xw - 0.8, xw + 1.5, y - 2, y + 2, SIDE_Z - 2, SIDE_Z + 2))
# screw bosses with web to the wall
for bx, by, kind in BOSSES:
    top = Z_CUT - 1.5 if kind == "front" else 46
    col = cyl(bx, by, Z_BOSS, top - Z_BOSS, 2.6)
    ox = bx + (0 if bx == 0 else np.sign(bx) * 6); oy = by + (-6 if bx == 0 else 0)
    web = m3.Manifold.batch_hull([col, cyl(ox, oy, Z_BOSS, top - Z_BOSS, 1.2)])
    add.append(web ^ body_solid)
shell = (skin + union(add) - cut)
for bx, by, kind in BOSSES:
    shell = shell - cyl(bx, by, Z_BOSS - 1, 9.0, 0.85, 24)   # 1.7 mm pilot for M2 self-tapper
shell = shell.trim_by_plane((0, 0, 1), 0.0)

# --------------------------------------------------------------------------- BASE
base_cs = OUT_CS.offset(-(T + CLR), m3.JoinType.Round)
floor = m3.Manifold.extrude(base_cs, BASE_T)
b_add, b_cut = [], []
# screw pads + holes + counterbores
for bx, by, _ in BOSSES:
    b_add.append(cyl(bx, by, 0, Z_BOSS, 3.4))
    b_cut += [cyl(bx, by, -1, 10, 1.15, 24), cyl(bx, by, -1, 1 + 1.6, 2.05, 32)]
# L/R switch cradles
for sg in (1, -1):
    x, y = sg * L_SW[0], L_SW[1]
    pw, pl = SW_W + 0.2, SW_L + 0.2
    b_add.append(cbox(x, y, 0, pw + 2.4, pl + 2.4, Z_LSW + 4.0))
    b_cut += [cbox(x, y, Z_LSW, pw, pl, 10),                      # pocket
              cbox(x, y, -1, 2.4, SW_L - 1.0, Z_LSW + 2),           # pin slot (through floor)
              cbox(x - sg * 2, y, BASE_T, 4.0, SW_L - 2.0, max(0.1, Z_LSW - BASE_T - 1.2))]  # wire window
# sensor: lens aperture + PCB rails
b_cut.append(cbox(0, SENSOR_Y, -1, LENS_APERTURE, LENS_APERTURE, 5))
for sg in (1, -1):
    b_add.append(box(*sorted([sg * 11.9, sg * 13.6]), SENSOR_Y - 13, SENSOR_Y + 13, 0, SENS_REST_Z))
# bridge screw bosses
BR_X = 18.0
for sg in (1, -1):
    b_add.append(cyl(sg * BR_X, MID_SW_Y, 0, 11.0, 2.6))
    b_cut.append(cyl(sg * BR_X, MID_SW_Y, 4.0, 8, 0.85, 24))
# encoder bracket (panel-mount through 7.2 mm hole), with gussets
plate_x0 = X_FACE; plate_x1 = X_FACE + 2.0
b_add.append(box(plate_x0, plate_x1, WHEEL_Y - 7, WHEEL_Y + 7, 0, Z_AXIS + 6.0))
for gy in (WHEEL_Y - 7, WHEEL_Y + 5.5):
    g = m3.Manifold.batch_hull([box(plate_x1 - 0.1, plate_x1, gy, gy + 1.5, 0, Z_AXIS + 4),
                                box(plate_x1, plate_x1 + 4.5, gy, gy + 1.5, 0, BASE_T + 1)])
    b_add.append(g)
hole = m3.Manifold.cylinder(6, 3.6, 3.6, 48).rotate((0, 90, 0)).translate((plate_x0 - 1, WHEEL_Y, Z_AXIS))
b_cut.append(hole)
# XIAO pocket: side walls with snap lips, rear stop
xw = XIAO_W + 0.3
for sg in (1, -1):
    wx = sg * (xw / 2 + 0.6)
    b_add.append(cbox(wx, (XIAO_Y0 + XIAO_Y1) / 2 + 1, 0, 1.2, XIAO_L - 2, BASE_T + XIAO_PCB + 1.2))
b_add.append(box(-4, 4, XIAO_Y0 - 1.6, XIAO_Y0 - 0.2, 0, BASE_T + XIAO_PCB + 1.4))      # rear stop
b_add.append(box(-4, 4, XIAO_Y0 - 1.6, XIAO_Y0 + 0.7, BASE_T + XIAO_PCB + 0.1, BASE_T + XIAO_PCB + 1.4))  # hold-down lip over rear edge
# side-button tact switch block
blk_x0 = max(SIDE_WALL_X) + 1.5 + NUB_GAP + (TACT_TOT - TACT_BODY)   # face where switch body sits
b_add.append(box(blk_x0, blk_x0 + TACT_BODY + 1.5, min(SIDE_SW) - 5, max(SIDE_SW) + 5, 0, SIDE_Z + TACT / 2 + 1.5))
for y, xw_ in zip(SIDE_SW, SIDE_WALL_X):
    face = xw_ + 1.5 + NUB_GAP + (TACT_TOT - TACT_BODY)
    b_cut.append(box(face, face + TACT_BODY, y - 3.6, y + 3.6, SIDE_Z - 3.1, SIDE_Z + 3.1))   # body + legs
    for sy in (-1, 1):  # leg slots through the back
        b_cut.append(box(face, face + 10, y + sy * 2.7 - 0.6, y + sy * 2.7 + 0.6 + 0.3 * sy, SIDE_Z - 3.1, SIDE_Z + 3.1))
# decorative / stiffening cage under the rear windows
for yy in (-26, -34, -42):
    b_add.append(box(-17, 17, yy - 0.8, yy + 0.8, 0, 9.0))
for xx in (-16, -8, 0, 8, 16):
    b_add.append(box(xx - 0.8, xx + 0.8, -43, -25, 0, 9.0))
base = ((floor + union(b_add)) ^ m3.Manifold.extrude(base_cs, 60)) - union(b_cut)

# --------------------------------------------------------------------------- SENSOR BRIDGE
BEAM_Z0 = max(SENS_PCB_TOP + 4.5, 13.0); BEAM_T = 2.5
leg_z0 = 11.0
br = [box(-BR_X - 2.0, BR_X + 2.0, MID_SW_Y - 6, MID_SW_Y + 6, BEAM_Z0, BEAM_Z0 + BEAM_T)]
for sg in (1, -1):
    br.append(cbox(sg * BR_X, MID_SW_Y, leg_z0, 5.0, 12.0, BEAM_Z0 + BEAM_T - leg_z0))
    br.append(cbox(sg * 12.75, MID_SW_Y, SENS_PCB_TOP - 0.1, 2.5, 6.0, BEAM_Z0 - SENS_PCB_TOP + 0.2))
pw, pl = SW_W + 0.2, SW_L + 0.2
br.append(cbox(0, MID_SW_Y, BEAM_Z0, pl + 2.4, pw + 2.4, Z_MSW + 4.0 - BEAM_Z0))
bridge = union(br)
bridge = bridge - cbox(0, MID_SW_Y, Z_MSW, pl, pw, 10) - cbox(0, MID_SW_Y, BEAM_Z0 - 1, SW_L - 1.0, 2.4, 30)
for sg in (1, -1):
    bridge = bridge - cyl(sg * BR_X, MID_SW_Y, 0, 30, 1.15, 24)

# --------------------------------------------------------------------------- SCROLL WHEEL (modelled in place)
wheel = m3.Manifold.cylinder(WHEEL_W, WHEEL_R, WHEEL_R, 96)
for i in range(30):          # grip grooves
    a = 2 * np.pi * i / 30
    wheel = wheel - cbox(0, 0, -1, 0.9, 0.9, WHEEL_W + 2).rotate((0, 0, 45)).translate((WHEEL_R * np.cos(a), WHEEL_R * np.sin(a), 0))
dbore = m3.Manifold.cylinder(WHEEL_W + 2, 3.08, 3.08, 48).translate((0, 0, -1)) ^ box(-5, 5, -3.2, 4.6 - 3.08 + 0.05, -2, WHEEL_W + 3)
wheel = wheel - dbore
for k in range(6):            # lightening holes
    a = 2 * np.pi * k / 6
    wheel = wheel - cyl(7.2 * np.cos(a), 7.2 * np.sin(a), -1, WHEEL_W + 2, 1.7, 24)
wheel_in_place = wheel.translate((0, 0, -WHEEL_W / 2)).rotate((0, 90, 0)).translate((0, WHEEL_Y, Z_AXIS))

# --------------------------------------------------------------------------- simplified electronics (fit check)
comp = {}
for sg, n in ((1, "R"), (-1, "L")):
    comp[f"switch_{n}"] = cbox(sg * L_SW[0], L_SW[1], Z_LSW, SW_W, SW_L, SW_FREE)
comp["switch_M"] = cbox(0, MID_SW_Y, Z_MSW, SW_L, SW_W, SW_FREE)
comp["xiao"] = union([box(-XIAO_W / 2, XIAO_W / 2, XIAO_Y0, XIAO_Y1, BASE_T, BASE_T + XIAO_PCB),
                      box(-XIAO_W / 2 + 1, XIAO_W / 2 - 1, XIAO_Y0 + 1.2, XIAO_Y1, BASE_T + XIAO_PCB, BASE_T + XIAO_PCB + 1.6),
                      box(-4.5, 4.5, XIAO_Y1 - 7.3, XIAO_Y1 + 0.8, BASE_T + XIAO_PCB, BASE_T + XIAO_PCB + XIAO_USB_H)])
comp["sensor_pcb"] = box(-15, 15, SENSOR_Y - 13, SENSOR_Y + 13, SENS_REST_Z, SENS_PCB_TOP)
comp["sensor_ic"] = box(-8.1, 8.1, SENSOR_Y - 4.6, SENSOR_Y + 4.6, SENS_PCB_TOP, SENS_PCB_TOP + 3.6)
comp["sensor_lens"] = box(-10.6, 10.6, SENSOR_Y - 10.6, SENSOR_Y + 10.6, SKATE * 0 + 1.7, SENS_REST_Z)
enc_body = box(X_FACE - 6.8, X_FACE, WHEEL_Y - 6.6, WHEEL_Y + 6.6, Z_AXIS - 6.6, Z_AXIS + 6.6)
enc_pins = box(X_FACE - 11.0, X_FACE - 6.8, WHEEL_Y - 5.5, WHEEL_Y + 5.5, Z_AXIS - 6.0, Z_AXIS - 2.0)
bush = m3.Manifold.cylinder(7.0, 3.5, 3.5, 32).rotate((0, 90, 0)).translate((X_FACE, WHEEL_Y, Z_AXIS))
nut = m3.Manifold.cylinder(2.0, 5.0, 5.0, 6).rotate((0, 90, 0)).translate((X_FACE + 2.0, WHEEL_Y, Z_AXIS))
shaft = m3.Manifold.cylinder(ENC_SHAFT_L, 3.0, 3.0, 32).rotate((0, 90, 0)).translate((X_FACE, WHEEL_Y, Z_AXIS))
comp["encoder"] = union([enc_body, enc_pins])
comp["encoder_shaft_nut"] = union([bush, nut, shaft])
for y, xw_, n in zip(SIDE_SW, SIDE_WALL_X, ("fwd", "back")):
    tip = xw_ + 1.5 + NUB_GAP
    comp[f"tact_{n}"] = union([box(tip + 1.5, tip + 5.0, y - 3, y + 3, SIDE_Z - 3, SIDE_Z + 3),
                               cyl(0, 0, 0, 1.5, 1.75).rotate((0, 90, 0)).translate((tip, y, SIDE_Z))])

# --------------------------------------------------------------------------- fit checks
report = {"params": dict(Z_AXIS=Z_AXIS, Z_LSW=Z_LSW, Z_MSW=Z_MSW, X_FACE=X_FACE, BEAM_Z0=BEAM_Z0,
                         XIAO_Y=(XIAO_Y0, XIAO_Y1), USB_Z=USB_Z, wheel_top_surface=z_top_wheel)}
def overlap(a, b):
    return (a ^ b).volume()
checks = []
solids = {"top_shell": shell, "base": base, "sensor_bridge": bridge, "wheel": wheel_in_place}
EXPECTED = {("sensor_bridge", "sensor_pcb")}  # 0.1 mm clamp preload on the PCB edges
items = list(solids.items()) + list(comp.items())
for i in range(len(items)):
    for j in range(i + 1, len(items)):
        (na, a), (nb, b) = items[i], items[j]
        if na.startswith("encoder") and nb.startswith("encoder"): continue
        if {na, nb} == {"wheel", "encoder_shaft_nut"}: continue
        if {na, nb} == {"sensor_pcb", "sensor_lens"} or {na, nb} == {"sensor_pcb", "sensor_ic"}: continue
        v = overlap(a, b)
        gap = a.min_gap(b, 3.0) if v < 1e-3 else 0.0
        checks.append((na, nb, round(v, 3), round(gap, 2)))
for c in checks:
    if c[2] > 0.01:
        a = dict(items)[c[0]] ^ dict(items)[c[1]]
        for piece in a.decompose():
            print("  overlap", c[0], c[1], round(piece.volume(), 3), np.round(np.array(piece.bounding_box()), 2))
bad = [c for c in checks if c[2] > 0.01 and (c[0], c[1]) not in EXPECTED]
tight = [c for c in checks if c[2] <= 0.01 and c[3] < 0.3]
report["interferences"] = bad
report["tight_lt_0.3mm"] = tight
print("INTERFERENCES:", bad)
print("TIGHT (<0.3 mm):", tight)

# --------------------------------------------------------------------------- export
shell = shell.simplify(0.01)
save(shell, f"{OUT}/top_shell.stl")
save(base ^ box(-27, 0, 18, 62, 0, 40), f"{OUT}/fit_test_coupon.stl")   # print first: checks switch/encoder/XIAO fits
save(base, f"{OUT}/base.stl")
save(bridge, f"{OUT}/sensor_bridge.stl")
save(wheel, f"{OUT}/scroll_wheel.stl")
save(union([shell, base, bridge, wheel_in_place] + list(comp.values())), f"{OUT}/assembly_preview.stl")
for n, mf in list(solids.items()) + list(comp.items()):
    save(mf, f"{OUT}/.render_{n}.stl")
for n, mf in solids.items():
    tm = trimesh.load(f"{OUT}/.render_{n}.stl")
    report[f"{n}_watertight"] = bool(tm.is_watertight)
    report[f"{n}_bbox"] = np.round(tm.bounds, 2).tolist()
json.dump(report, open(f"{OUT}/fit_report.json", "w"), indent=1, default=float)
print(json.dumps(report, indent=1, default=float))

# --------------------------------------------------------------------------- travel clearances (min gap, mm)
print("CLEARANCES:")
for a, b in [("top_shell", "encoder"), ("top_shell", "encoder_shaft_nut"), ("top_shell", "wheel"),
             ("top_shell", "sensor_bridge"), ("top_shell", "xiao"), ("wheel", "sensor_bridge"),
             ("wheel", "base"), ("top_shell", "switch_L"), ("top_shell", "switch_M"), ("top_shell", "tact_fwd"),
             ("encoder", "switch_L"), ("sensor_bridge", "wheel")]:
    A = dict(items)[a]; B = dict(items)[b]
    g = A.min_gap(B, 5.0)
    report.setdefault("clearances", {})[f"{a}~{b}"] = round(g, 2)
    print(f"  {a:14s} {b:18s} {g:.2f}")
json.dump(report, open(f"{OUT}/fit_report.json", "w"), indent=1, default=float)
