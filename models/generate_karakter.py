#!/usr/bin/env python3
"""Generator karakter karyawan chibi TEMUIN.ID (GLB + glTF tertanam).

Aset orisinal prosedural-terparameter: satu rig/skeleton dipakai varian
pria/wanita, warna kulit/rambut/pakaian, gaya rambut (hair_style) dan aksesoris
diganti lewat config; daftar gaya di HAIR_STYLES_FEMALE/MALE.
Tidak butuh package.json/build tool. Jalankan: python3 generate_karakter.py
Menghasilkan karyawan-gita (wanita) dan karyawan-pria (pria), masing-masing
.glb (biner) dan .gltf (teks, buffer+tekstur tertanam base64) yang setara.
Runtime kantor memakai .gltf karena jalur push repo saat ini teks saja;
geometri, rig, material, dan animasinya identik dengan .glb.
"""
import base64, io, json, math, os, struct
from PIL import Image, ImageDraw

OUT = os.path.dirname(os.path.abspath(__file__))

# ---------------------------------------------------------------- rig
# Posisi dunia saat rest pose (karakter menghadap +Z, satuan sama kantor).
JOINTS = [
    ("Hips",      None,       (0.00, 0.62, 0.00)),
    ("Spine",     "Hips",     (0.00, 0.88, 0.00)),
    ("Chest",     "Spine",    (0.00, 1.10, 0.00)),
    ("Neck",      "Chest",    (0.00, 1.30, 0.00)),
    ("Head",      "Neck",     (0.00, 1.44, 0.00)),
    ("UpperArmL", "Chest",    (-0.40, 1.18, 0.00)),
    ("ForearmL",  "UpperArmL",(-0.48, 0.86, 0.01)),
    ("HandL",     "ForearmL", (-0.50, 0.58, 0.03)),
    ("UpperArmR", "Chest",    (0.40, 1.18, 0.00)),
    ("ForearmR",  "UpperArmR",(0.48, 0.86, 0.01)),
    ("HandR",     "ForearmR", (0.50, 0.58, 0.03)),
    ("ThighL",    "Hips",     (-0.17, 0.58, 0.00)),
    ("ShinL",     "ThighL",   (-0.18, 0.30, 0.00)),
    ("FootL",     "ShinL",    (-0.18, 0.09, 0.02)),
    ("ThighR",    "Hips",     (0.17, 0.58, 0.00)),
    ("ShinR",     "ThighR",   (0.18, 0.30, 0.00)),
    ("FootR",     "ShinR",    (0.18, 0.09, 0.02)),
]
JIDX = {n: i for i, (n, _, _) in enumerate(JOINTS)}
JPOS = {n: p for n, _, p in JOINTS}

def hexrgb(h):
    return tuple(int(h[i:i+2], 16) / 255.0 for i in (1, 3, 5))

def shade(c, f):
    return tuple(max(0.0, min(1.0, x * f)) for x in c)

# Wilayah texture atlas 512x512 (uv): kulit, kain, rambut, aksesoris.
REGIONS = {"skin": (0.0, 0.0, 0.25, 0.5), "fabric": (0.25, 0.0, 0.75, 0.5),
           "hair": (0.75, 0.0, 1.0, 0.5), "acc": (0.0, 0.5, 1.0, 1.0)}

class Mesh:
    """Satu mesh, 3 primitive/material: 0 kain+kulit, 1 rambut+mata, 2 aksesoris."""
    def __init__(self):
        self.groups = [dict(pos=[], nor=[], uv=[], col=[], jnt=[], wgt=[], idx=[]) for _ in range(3)]

    def _vert(self, g, p, n, uv, color, weights):
        d = self.groups[g]
        d["pos"].append(p); d["nor"].append(n); d["uv"].append(uv)
        d["col"].append(color)
        js = [0, 0, 0, 0]; ws = [0, 0, 0, 0]
        tot = sum(w for _, w in weights) or 1.0
        acc = 0
        for i, (jn, w) in enumerate(weights[:4]):
            js[i] = JIDX[jn]
            ws[i] = 255 - acc if i == len(weights[:4]) - 1 else round(255 * w / tot)
            acc += ws[i]
        d["jnt"].append(tuple(js)); d["wgt"].append(tuple(ws))
        return len(d["pos"]) - 1

    def _uv(self, region, u, v):
        x0, y0, x1, y1 = REGIONS[region]
        return (x0 + (x1 - x0) * (u % 1.0), y0 + (y1 - y0) * max(0.0, min(1.0, v)))

    def ellipsoid(self, g, center, radii, color, weights, region="fabric",
                  seg_u=15, seg_v=11, ao=1.0, jaw=0.0, rot=(0, 0, 0)):
        cx, cy, cz = center; rx, ry, rz = radii
        ca, sa = math.cos(rot[0]), math.sin(rot[0])
        cb, sb = math.cos(rot[1]), math.sin(rot[1])
        cc, sc = math.cos(rot[2]), math.sin(rot[2])
        def xf(p):
            x, y, z = p
            y, z = y * ca - z * sa, y * sa + z * ca
            x, z = x * cb + z * sb, -x * sb + z * cb
            x, y = x * cc - y * sc, x * sc + y * cc
            return (cx + x, cy + y, cz + z)
        rows = []
        for iv in range(seg_v + 1):
            phi = math.pi * iv / seg_v
            row = []
            for iu in range(seg_u + 1):
                th = 2 * math.pi * iu / seg_u
                lx = rx * math.sin(phi) * math.sin(th)
                ly = ry * math.cos(phi)
                lz = rz * math.sin(phi) * math.cos(th)
                if jaw and ly < 0:  # rahang/dagu menyempit halus
                    f = 1.0 + jaw * (ly / ry)
                    lx *= f; lz = lz * f + (1 - f) * 0.04
                n = (lx / (rx * rx), ly / (ry * ry), lz / (rz * rz))
                nl = math.sqrt(sum(v * v for v in n)) or 1.0
                n = tuple(v / nl for v in n)
                # AO panggang sederhana: bawah dan belakang lebih gelap
                f = ao * (0.86 + 0.14 * (ly / ry * 0.5 + 0.5)) * (0.94 + 0.06 * (lz / rz * 0.5 + 0.5))
                rn = xf(n); rn = tuple(rn[k] - (cx, cy, cz)[k] for k in range(3))
                rl = math.sqrt(sum(v * v for v in rn)) or 1.0
                row.append(self._vert(g, xf((lx, ly, lz)), tuple(v / rl for v in rn),
                                      self._uv(region, iu / seg_u, iv / seg_v),
                                      shade(color, f), weights))
            rows.append(row)
        d = self.groups[g]
        for iv in range(seg_v):
            for iu in range(seg_u):
                a, b, c, e = rows[iv][iu], rows[iv][iu+1], rows[iv+1][iu], rows[iv+1][iu+1]
                if iv > 0: d["idx"] += [a, c, b]
                if iv < seg_v - 1: d["idx"] += [b, c, e]

    def tube(self, g, points, r0, r1, color, weights, region="fabric",
             radial=12, ao=1.0, cap=True):
        """Tabung mengikuti polyline (lengan, kaki, helai rambut, lipatan)."""
        pts = [tuple(p) for p in points]
        rings = []
        for i, p in enumerate(pts):
            t = i / max(1, len(pts) - 1)
            r = r0 + (r1 - r0) * t
            if cap:
                r *= 0.55 + 0.45 * math.sin(math.pi * min(1.0, max(0.0, t * 1.15))) if i == 0 else \
                     0.55 + 0.45 * math.sin(math.pi * min(1.0, max(0.0, (1 - t) * 1.15))) if i == len(pts) - 1 else 1.0
            q = pts[min(i + 1, len(pts) - 1)]; o = pts[max(i - 1, 0)]
            ax = tuple(q[k] - o[k] for k in range(3))
            al = math.sqrt(sum(v * v for v in ax)) or 1.0
            ax = tuple(v / al for v in ax)
            ref = (0, 0, 1) if abs(ax[2]) < 0.9 else (1, 0, 0)
            u = (ax[1] * ref[2] - ax[2] * ref[1], ax[2] * ref[0] - ax[0] * ref[2],
                 ax[0] * ref[1] - ax[1] * ref[0])
            ul = math.sqrt(sum(v * v for v in u)) or 1.0
            u = tuple(v / ul for v in u)
            v = (ax[1] * u[2] - ax[2] * u[1], ax[2] * u[0] - ax[0] * u[2],
                 ax[0] * u[1] - ax[1] * u[0])
            ring = []
            for iu in range(radial + 1):
                th = 2 * math.pi * iu / radial
                n = tuple(u[k] * math.cos(th) + v[k] * math.sin(th) for k in range(3))
                pos = tuple(p[k] + n[k] * r for k in range(3))
                f = ao * (0.88 + 0.12 * (n[2] * 0.5 + 0.5))
                ring.append(self._vert(g, pos, n, self._uv(region, iu / radial, t),
                                       shade(color, f), weights))
            rings.append(ring)
        d = self.groups[g]
        for i in range(len(rings) - 1):
            for iu in range(radial):
                a, b, c, e = rings[i][iu], rings[i][iu+1], rings[i+1][iu], rings[i+1][iu+1]
                d["idx"] += [a, c, b, b, c, e]

    def lathe(self, g, profile, color, weights_fn, region="fabric",
              seg=20, zscale=0.8, ao=1.0):
        """Badan/blazer dari profil (radius, y), elips di sumbu z."""
        rows = []
        for ri, (r, y) in enumerate(profile):
            row = []
            for iu in range(seg + 1):
                th = 2 * math.pi * iu / seg
                x, z = r * math.sin(th), r * zscale * math.cos(th)
                n = (math.sin(th), 0.12, math.cos(th) / max(zscale, 0.01))
                nl = math.sqrt(sum(v * v for v in n)); n = tuple(v / nl for v in n)
                f = ao * (0.84 + 0.16 * (z / (r * zscale) * 0.5 + 0.5)) if r else ao
                row.append(self._vert(g, (x, y, z), n,
                                      self._uv(region, iu / seg, ri / max(1, len(profile) - 1)),
                                      shade(color, f), weights_fn(y)))
            rows.append(row)
        d = self.groups[g]
        for i in range(len(rows) - 1):
            for iu in range(seg):
                a, b, c, e = rows[i][iu], rows[i][iu+1], rows[i+1][iu], rows[i+1][iu+1]
                d["idx"] += [a, c, b, b, c, e]

    def torus(self, g, center, R, r, color, weights, region="acc",
              seg_u=22, seg_v=8, rot=(0, 0, 0), arc=2 * math.pi):
        cx, cy, cz = center
        ca, sa = math.cos(rot[0]), math.sin(rot[0])
        rows = []
        for iu in range(seg_u + 1):
            th = arc * iu / seg_u
            row = []
            for iv in range(seg_v + 1):
                ph = 2 * math.pi * iv / seg_v
                lx = (R + r * math.cos(ph)) * math.cos(th)
                ly = (R + r * math.cos(ph)) * math.sin(th)
                lz = r * math.sin(ph)
                y, z = ly * ca - lz * sa, ly * sa + lz * ca
                n = (math.cos(ph) * math.cos(th), math.cos(ph) * math.sin(th), math.sin(ph))
                row.append(self._vert(g, (cx + lx, cy + y, cz + z), n,
                                      self._uv(region, iu / seg_u, iv / seg_v),
                                      color, weights))
            rows.append(row)
        d = self.groups[g]
        for iu in range(seg_u):
            for iv in range(seg_v):
                a, b, c, e = rows[iu][iv], rows[iu+1][iv], rows[iu][iv+1], rows[iu+1][iv+1]
                d["idx"] += [a, b, c, b, e, c]

    def prism(self, g, poly, z0, z1, color, weights, region="fabric"):
        """Lapel/kerah: poligon XY diekstrusi di z."""
        front, back = [], []
        for (x, y) in poly:
            front.append(self._vert(g, (x, y, z1), (0, 0, 1), self._uv(region, x + .5, y - .6), color, weights))
            back.append(self._vert(g, (x, y, z0), (0, 0, -1), self._uv(region, x + .5, y - .6), shade(color, .8), weights))
        d = self.groups[g]
        for i in range(1, len(poly) - 1):
            d["idx"] += [front[0], front[i], front[i+1], back[0], back[i+1], back[i]]
        for i in range(len(poly)):
            j = (i + 1) % len(poly)
            d["idx"] += [front[i], back[i], front[j], front[j], back[i], back[j]]

    def triangles(self):
        return sum(len(d["idx"]) // 3 for d in self.groups)

# ---------------------------------------------------------------- rambut
# Konsep variasi gaya rambut "Fashionable Modern Digital Creative Team"
# (ACC Datuk 21 Des 2026 23.31 WIB). Fondasi saja: gaya dipilih lewat
# cfg["hair_style"], default mempertahankan tampilan Gita/pria yang live.
# Semua gaya menempel joint Head (ikut gerak kepala), 1 primitive/material
# rambut yang sama, tanpa mesh/material baru. Siluet dibentuk massa utama +
# poni/fringe + helai tube berlayer agar tidak terlihat helm/plastik dan
# tidak menutupi wajah/kacamata.
HAIR_STYLES_FEMALE = ["long_layered", "korean", "bob", "short_bob",
                      "wolf_cut", "butterfly", "wavy_curly", "ponytail",
                      "high_ponytail", "half_up", "shaggy", "straight_bangs",
                      "edgy_short", "sleek_bob"]
HAIR_STYLES_MALE = ["classic", "two_block", "textured_crop", "mullet",
                    "middle_part", "comma", "messy_fringe", "undercut",
                    "low_fade", "taper_fade", "wavy_curly_m",
                    "medium_layered", "short_textured"]

def build_hair(m, cfg, hair):
    """Rambut satu karakter dari cfg['hair_style'] (default per gender)."""
    female = cfg["gender"] == "female"
    style = cfg.get("hair_style") or ("long_layered" if female else "classic")
    W = lambda j: [(j, 1.0)]
    H = W("Head")

    def cap(cy=1.92, cz=-0.13, rx=0.595, ry=0.56, rz=0.55, f=1.0):
        m.ellipsoid(1, (0, cy, cz), (rx, ry, rz), shade(hair, f), H,
                    region="hair", seg_u=20, seg_v=15)

    def fringe(pieces, cy=2.20, cz=0.28, ry=0.18, rz=0.20, tilt=0.35):
        for fx, w in pieces:
            m.ellipsoid(1, (fx, cy - abs(fx) * 0.12, cz), (w, ry, rz),
                        shade(hair, 1.04), H, region="hair",
                        seg_u=13, seg_v=10, rot=(tilt, 0, fx * 0.5))

    def side_strands(length=0.94, n=3, wave=0.0, r0=0.105, x0=0.545):
        for sgn in (-1, 1):
            for k in range(n):
                x = (x0 + k * 0.055) * sgn; z = -0.06 - k * 0.13
                wv = wave * (1 if k % 2 else -1)
                m.tube(1, [(x * 0.92, 2.05, z + 0.10),
                           (x + wv, (2.05 + length) / 2 + 0.12, z),
                           (x * 0.97 - wv, length + 0.26, z - 0.02),
                           (x * 0.90, length, z + 0.03)],
                       r0 - k * 0.018, 0.045, shade(hair, 0.94 + k * 0.05),
                       H, region="hair", radial=8)

    def back_strands(length=0.92, n=4, wave=0.0, r0=0.115):
        for k in range(n):
            x = -0.33 + k * (0.66 / max(1, n - 1))
            wv = wave * (1 if k % 2 else -1)
            m.tube(1, [(x, 2.08, -0.42), (x * 1.08 + wv, (2.08 + length) / 2, -0.52),
                       (x * 1.05 - wv, length + 0.24, -0.48),
                       (x * 0.95, length, -0.40)],
                   r0, 0.05, shade(hair, 0.90 + k * 0.04), H,
                   region="hair", radial=8)

    def tail(top_y=2.05, length=1.05, x=0.0, r0=0.16):
        m.tube(1, [(x, top_y, -0.42), (x * 1.2, top_y - 0.35, -0.58),
                   (x * 1.1, (top_y + length) / 2, -0.55), (x, length, -0.44)],
               r0, 0.055, shade(hair, 0.95), H, region="hair", radial=9)
        m.torus(2, (x, top_y - 0.02, -0.44), 0.13, 0.035,
                hexrgb(cfg.get("hair_tie", "#f2c14e")), H, region="acc",
                rot=(0.5, 0, 0), seg_u=14, seg_v=6)

    def curls(length=1.15, rows=3):
        for sgn in (-1, 1):
            for k in range(rows):
                x = (0.52 + k * 0.07) * sgn
                pts = [(x * 0.9, 2.08, -0.02 - k * 0.14)]
                y = 1.92
                while y > length:
                    pts.append((x + 0.045 * sgn * (1 if len(pts) % 2 else -1),
                                y, -0.04 - k * 0.14))
                    y -= 0.17
                pts.append((x * 0.95, length, -0.06 - k * 0.14))
                m.tube(1, pts, 0.085, 0.05, shade(hair, 0.93 + k * 0.05), H,
                       region="hair", radial=8)

    def spikes(n=7, cy=2.28, spread=0.42, lean=0.30):
        for i in range(n):
            fx = -spread + 2 * spread * i / max(1, n - 1)
            m.ellipsoid(1, (fx, cy - abs(fx) * 0.18, 0.16 - abs(fx) * 0.25),
                        (0.13, 0.20, 0.15), shade(hair, 1.03), H,
                        region="hair", seg_u=10, seg_v=8,
                        rot=(lean, 0, -fx * 0.9))

    # ---- perempuan ----
    if style == "hijab":
        # Identitas wajib Dian (ACC Datuk 21 Des 2026 23.53 WIB): hijab marun
        # menutup seluruh rambut, bingkai wajah, drape bahu/dada/punggung.
        # Kain grup 0 (roughness kain), bukan material rambut. Wajah, mata,
        # kacamata, dan masker (cfg["mask"]) tetap bebas di depan.
        hj = hexrgb(cfg.get("hijab", "#8e1230"))
        HC = [("Head", 0.75), ("Chest", 0.25)]  # drape bawah ikut dada
        # cangkang kepala: lebih besar dari kepala, digeser ke belakang agar
        # permukaan depan tidak menutupi wajah (wajah di z~0.53, cangkang <=0.40)
        m.ellipsoid(0, (0, 1.88, -0.18), (0.64, 0.65, 0.58), hj, H,
                    region="fabric", seg_u=18, seg_v=13)
        # band dahi: tepi hijab di atas alis/kacamata
        m.ellipsoid(0, (0, 2.20, 0.24), (0.51, 0.17, 0.22), shade(hj, 1.05), H,
                    region="fabric", seg_u=15, seg_v=9, rot=(0.38, 0, 0))
        # bingkai bukaan wajah: tabung elips mengelilingi wajah
        ring = []
        for i in range(21):
            a = 2 * math.pi * i / 20
            ring.append((0.485 * math.sin(a), 1.80 + 0.56 * math.cos(a),
                         0.30 + 0.13 * abs(math.cos(a)) - 0.10 * abs(math.sin(a))))
        m.tube(0, ring, 0.075, 0.075, shade(hj, 1.08), H, region="fabric",
               radial=7, cap=False)
        for sgn in (-1, 1):
            # panel sisi menutup telinga/sisi kepala sampai bahu
            m.ellipsoid(0, (0.52 * sgn, 1.60, -0.04), (0.17, 0.50, 0.35),
                        shade(hj, 0.97), HC, region="fabric", seg_u=12, seg_v=10)
            # lipatan kain vertikal panel sisi + drape depan
            m.tube(0, [(0.60 * sgn, 1.92, 0.14), (0.64 * sgn, 1.58, 0.16),
                       (0.62 * sgn, 1.24, 0.20)], 0.035, 0.045,
                   shade(hj, 0.82), HC, region="fabric", radial=7)
            m.tube(0, [(0.34 * sgn, 1.42, 0.42), (0.40 * sgn, 1.22, 0.44),
                       (0.44 * sgn, 1.06, 0.40)], 0.030, 0.040,
                   shade(hj, 0.85), HC, region="fabric", radial=7)
        # drape bahu/dada dan punggung menyatu dengan cangkang
        m.ellipsoid(0, (0, 1.32, -0.05), (0.67, 0.32, 0.53), shade(hj, 0.99), HC,
                    region="fabric", seg_u=16, seg_v=11)
        m.ellipsoid(0, (0, 1.42, -0.40), (0.59, 0.56, 0.29), shade(hj, 0.93), HC,
                    region="fabric", seg_u=15, seg_v=11)
        for k in range(3):  # lipatan drape punggung
            x = -0.30 + k * 0.30
            m.tube(0, [(x, 1.86, -0.62), (x * 1.08, 1.44, -0.68),
                       (x * 1.05, 1.04, -0.60)], 0.032, 0.042,
                   shade(hj, 0.80), HC, region="fabric", radial=7)
        # pin kecil emas di sisi band (aksesoris identitas, grup 2)
        m.ellipsoid(2, (0.42, 2.18, 0.38), (0.045, 0.045, 0.03),
                    hexrgb("#f2c14e"), H, region="acc", seg_u=10, seg_v=8)
    elif style == "long_layered":            # default Gita (live, persis lama)
        m.ellipsoid(1, (0, 1.92, -0.13), (0.595, 0.56, 0.55), hair, H,
                    region="hair", seg_u=20, seg_v=15)
        for fx in (-0.30, 0.0, 0.30):
            m.ellipsoid(1, (fx, 2.20 - abs(fx) * 0.12, 0.28), (0.24, 0.18, 0.20),
                        shade(hair, 1.04), H, region="hair",
                        seg_u=13, seg_v=10, rot=(0.35, 0, fx * 0.5))
        for sgn in (-1, 1):
            for k in range(3):
                x = (0.545 + k * 0.055) * sgn; z = -0.06 - k * 0.13
                m.tube(1, [(x * 0.92, 2.05, z + 0.10), (x, 1.62, z),
                           (x * 0.97, 1.20, z - 0.02), (x * 0.90, 0.94, z + 0.03)],
                       0.105 - k * 0.018, 0.045, shade(hair, 0.94 + k * 0.05),
                       H, region="hair", radial=8)
        for k in range(4):
            x = -0.33 + k * 0.22
            m.tube(1, [(x, 2.08, -0.42), (x * 1.08, 1.60, -0.52),
                       (x * 1.05, 1.16, -0.48), (x * 0.95, 0.92, -0.40)],
                   0.115, 0.05, shade(hair, 0.90 + k * 0.04), H,
                   region="hair", radial=8)
        m.ellipsoid(2, (0.34, 2.16, 0.30), (0.055, 0.055, 0.03),
                    hexrgb("#f2c14e"), H, region="acc", seg_u=10, seg_v=8)
    elif style == "korean":                # curtain bangs, gelombang lembut
        cap(cz=-0.15); fringe([(-0.34, 0.22), (0.34, 0.22)], cy=2.16, cz=0.24)
        side_strands(1.02, wave=0.05); back_strands(1.00, wave=0.05)
    elif style in ("bob", "short_bob"):
        ln = 1.42 if style == "bob" else 1.56
        cap(cy=1.88, rx=0.63, ry=0.60, rz=0.57)
        fringe([(-0.26, 0.23), (0.02, 0.24), (0.28, 0.22)], cy=2.18)
        side_strands(ln, n=2, r0=0.135, x0=0.52); back_strands(ln - 0.04, n=5, r0=0.12)
    elif style == "sleek_bob":             # Sinta: bob sleek layer belah samping
        # Identitas Sinta (ACC Datuk 22 Des 2026 16.01 WIB): sleek bob
        # SOFT LAYERED PREMIUM setara upgrade finalisasi 9 kepala divisi:
        # lapisan organik bertumpuk beda rona/ukuran (bukan cap helm +
        # massa poni tunggal versi awal 8.406 tri, di bawah rentang
        # upgrade 9.254-12.238 tri — ditegur Datuk 22 Des 16.17 WIB).
        cap(cy=1.90, cz=-0.14, rx=0.62, ry=0.58, rz=0.56)
        # lapisan mahkota: lock ellipsoid tumpang tindih mengikuti tengkorak
        for fx, fy, fz, rx, ry, rz, sh, tilt in [
                (-0.34, 2.24, 0.10, 0.26, 0.17, 0.24, 1.06, 0.30),
                (-0.10, 2.30, 0.06, 0.28, 0.18, 0.26, 1.03, 0.22),
                (0.16, 2.29, 0.04, 0.27, 0.18, 0.25, 1.00, 0.16),
                (0.38, 2.22, 0.00, 0.24, 0.17, 0.23, 0.97, 0.10),
                (-0.22, 2.26, -0.22, 0.27, 0.18, 0.24, 0.99, 0.05),
                (0.08, 2.28, -0.24, 0.28, 0.18, 0.25, 0.96, 0.02),
                (0.34, 2.20, -0.24, 0.25, 0.17, 0.23, 0.93, -0.04)]:
            m.ellipsoid(1, (fx, fy - 0.05, fz - 0.03), (rx, ry * 0.78, rz), shade(hair, sh), H,
                        region="hair", seg_u=14, seg_v=11,
                        rot=(0.30, 0, tilt))
        # poni samping menyapu dari belah kiri: 3 lock terpisah, bukan
        # satu massa pipih; wajah tetap bebas
        for fx, fy, w, sh, tilt in [(-0.30, 2.20, 0.20, 1.07, 0.28),
                                    (-0.02, 2.24, 0.24, 1.05, 0.10),
                                    (0.28, 2.20, 0.21, 1.02, -0.12)]:
            m.ellipsoid(1, (fx, fy - 0.03, 0.30), (w, 0.12, 0.18),
                        shade(hair, sh), H, region="hair",
                        seg_u=14, seg_v=11, rot=(0.34, 0, tilt))
        m.ellipsoid(1, (-0.45, 2.08, 0.16), (0.15, 0.22, 0.16),
                    shade(hair, 1.03), H, region="hair", seg_u=13, seg_v=11,
                    rot=(0.25, 0, 0.20))
        for sgn in (-1, 1):
            # layer sisi sleek 4 lapis, kanan sedikit lebih panjang
            ln = 1.32 if sgn > 0 else 1.40
            for k in range(4):
                x = (0.52 + k * 0.042) * sgn; z = 0.04 - k * 0.13
                m.tube(1, [(x * 0.92, 2.06, z + 0.08), (x, 1.76, z),
                           (x * 0.99, ln + 0.18, z - 0.01),
                           (x * 0.93, ln - k * 0.015, z + 0.02)],
                       0.118 - k * 0.015, 0.050, shade(hair, 0.95 + k * 0.04),
                       H, region="hair", radial=10)
            # layer dalam membingkai pipi, lebih terang
            m.tube(1, [(0.44 * sgn, 2.02, 0.20), (0.54 * sgn, 1.74, 0.16),
                       (0.53 * sgn, 1.48, 0.14)],
                   0.085, 0.045, shade(hair, 1.06), H,
                   region="hair", radial=9)
        # belakang 6 lapis ujung rapi setinggi rahang/bahu
        for k in range(6):
            x = -0.40 + k * 0.16
            m.tube(1, [(x, 2.10, -0.40), (x * 1.08, 1.74, -0.52),
                       (x * 1.04, 1.50, -0.48), (x * 0.94, 1.34, -0.40)],
                   0.112, 0.048, shade(hair, 0.90 + k * 0.035), H,
                   region="hair", radial=10)
        # jepit kecil emas di sisi belah (aksesoris identitas)
        m.ellipsoid(2, (-0.40, 2.18, 0.36), (0.075, 0.030, 0.032),
                    hexrgb("#f2c14e"), H, region="acc", seg_u=12, seg_v=9,
                    rot=(0, 0, 0.5))
    elif style == "wolf_cut":              # layer shaggy, ekor tipis
        cap(cy=1.96, ry=0.52)
        fringe([(-0.32, 0.20), (-0.10, 0.21), (0.14, 0.21), (0.34, 0.19)],
               cy=2.14, ry=0.15)
        spikes(n=6, cy=2.30, spread=0.38)
        side_strands(1.10, n=3, wave=0.04, r0=0.09)
        back_strands(1.02, n=5, wave=0.04, r0=0.09)
    elif style == "butterfly":             # layer muka membingkai wajah
        cap(cz=-0.14); fringe([(-0.36, 0.20), (0.36, 0.20)], cy=2.12, cz=0.22)
        for sgn in (-1, 1):                # layer depan pendek membingkai
            m.tube(1, [(0.40 * sgn, 2.10, 0.18), (0.56 * sgn, 1.82, 0.10),
                       (0.55 * sgn, 1.52, 0.02)], 0.10, 0.055,
                   shade(hair, 1.0), H, region="hair", radial=8)
        side_strands(0.98); back_strands(0.96)
    elif style == "wavy_curly":
        cap(cy=1.94, rx=0.62, ry=0.58, rz=0.57)
        fringe([(-0.28, 0.22), (0.0, 0.23), (0.28, 0.22)], cy=2.18)
        curls(1.08); back_strands(1.10, wave=0.07)
    elif style in ("ponytail", "high_ponytail"):
        cap(cy=1.94, cz=-0.10, ry=0.54)
        fringe([(-0.28, 0.22), (0.0, 0.23), (0.28, 0.22)], cy=2.20)
        side_strands(1.66, n=2, r0=0.07)  # anak rambut sisi pendek
        tail(top_y=2.38 if style == "high_ponytail" else 2.08,
             length=1.18 if style == "high_ponytail" else 1.02)
    elif style == "half_up":
        cap(cz=-0.13); fringe([(-0.30, 0.23), (0.30, 0.23)], cy=2.16, cz=0.25)
        side_strands(1.00); back_strands(0.98)
        tail(top_y=2.30, length=1.45, r0=0.11)   # ikatan atas, bawah tergerai
    elif style == "shaggy":
        cap(cy=1.94, ry=0.55)
        fringe([(-0.34, 0.19), (-0.12, 0.20), (0.12, 0.20), (0.34, 0.19)],
               cy=2.12, ry=0.14)
        spikes(n=5, cy=2.26, spread=0.34, lean=0.4)
        side_strands(1.28, wave=0.05, r0=0.10); back_strands(1.24, wave=0.05)
    elif style == "straight_bangs":        # lurus panjang, poni rata
        cap(cz=-0.14)
        m.ellipsoid(1, (0, 2.16, 0.32), (0.44, 0.15, 0.16), shade(hair, 1.04),
                    H, region="hair", seg_u=15, seg_v=9, rot=(0.30, 0, 0))
        side_strands(0.90, r0=0.10); back_strands(0.88, n=5)
    elif style == "edgy_short":
        cap(cy=1.96, rx=0.58, ry=0.52, rz=0.54)
        fringe([(-0.30, 0.20), (-0.05, 0.22), (0.24, 0.20)], cy=2.16, ry=0.15)
        spikes(n=7, cy=2.32, spread=0.40)
        side_strands(1.62, n=2, r0=0.075); back_strands(1.58, n=4, r0=0.085)
    # ---- laki-laki ----
    elif style == "classic":               # default pria (live, persis lama)
        m.ellipsoid(1, (0, 1.97, -0.09), (0.575, 0.50, 0.54), hair, H,
                    region="hair", seg_u=20, seg_v=15)
        for fx in (-0.28, 0.02, 0.30):
            m.ellipsoid(1, (fx, 2.20 - abs(fx) * 0.15, 0.30), (0.23, 0.16, 0.20),
                        shade(hair, 1.05), H, region="hair",
                        seg_u=13, seg_v=10, rot=(0.45, 0, fx * 0.6))
        for sgn in (-1, 1):
            m.tube(1, [(0.52 * sgn, 2.02, -0.05), (0.555 * sgn, 1.78, -0.06),
                       (0.54 * sgn, 1.62, -0.04)], 0.09, 0.06,
                   shade(hair, 0.95), H, region="hair", radial=8)
    elif style == "two_block":             # atas bervolume, sisi tipis
        cap(cy=2.02, cz=-0.08, rx=0.59, ry=0.47, rz=0.55)
        fringe([(-0.26, 0.23), (0.04, 0.24), (0.30, 0.22)], cy=2.18, cz=0.30,
               ry=0.17, tilt=0.5)
        side_strands(1.78, n=1, r0=0.055, x0=0.55)
    elif style == "textured_crop":
        cap(cy=2.00, cz=-0.08, rx=0.575, ry=0.48, rz=0.54)
        fringe([(-0.30, 0.20), (-0.08, 0.21), (0.16, 0.21), (0.34, 0.19)],
               cy=2.14, cz=0.32, ry=0.14, tilt=0.55)
        spikes(n=6, cy=2.28, spread=0.36, lean=0.5)
        side_strands(1.74, n=1, r0=0.06, x0=0.55)
    elif style == "mullet":                # depan pendek, belakang panjang
        cap(cy=1.99, cz=-0.10, rx=0.58, ry=0.50, rz=0.55)
        fringe([(-0.27, 0.22), (0.03, 0.23), (0.29, 0.21)], cy=2.18, cz=0.30,
               ry=0.16, tilt=0.5)
        side_strands(1.70, n=2, r0=0.07)
        back_strands(1.18, n=5, wave=0.03, r0=0.10)
    elif style == "middle_part":           # belah tengah curtain
        cap(cy=1.99, cz=-0.10, rx=0.59, ry=0.51, rz=0.55)
        fringe([(-0.36, 0.21), (0.36, 0.21)], cy=2.14, cz=0.26, ry=0.17)
        side_strands(1.52, n=2, wave=0.03, r0=0.09)
        back_strands(1.46, n=4, r0=0.10)
    elif style == "comma":                 # poni koma melengkung satu sisi
        cap(cy=2.00, cz=-0.08, rx=0.58, ry=0.49, rz=0.55)
        m.tube(1, [(-0.34, 2.24, 0.30), (-0.05, 2.16, 0.42), (0.24, 2.06, 0.44),
                   (0.36, 1.98, 0.40)], 0.13, 0.09, shade(hair, 1.04), H,
               region="hair", radial=9)
        fringe([(0.30, 0.20)], cy=2.18, cz=0.28, ry=0.15, tilt=0.5)
        side_strands(1.72, n=1, r0=0.06, x0=0.55)
    elif style == "messy_fringe":
        cap(cy=1.98, cz=-0.09, rx=0.585, ry=0.51, rz=0.55)
        fringe([(-0.34, 0.19), (-0.12, 0.21), (0.12, 0.20), (0.34, 0.18)],
               cy=2.12, cz=0.33, ry=0.15, tilt=0.6)
        spikes(n=8, cy=2.30, spread=0.42, lean=0.45)
        side_strands(1.68, n=2, r0=0.07)
    elif style in ("undercut", "low_fade", "taper_fade"):
        top = 2.06 if style == "undercut" else 2.02
        cap(cy=top, cz=-0.06, rx=0.56, ry=0.44, rz=0.53)
        fringe([(-0.24, 0.22), (0.06, 0.23), (0.30, 0.21)], cy=2.20, cz=0.28,
               ry=0.16, tilt=0.45)
        if style != "undercut":            # fade: sisi sangat tipis bertahap
            side_strands(1.84, n=1, r0=0.04, x0=0.545)
    elif style == "wavy_curly_m":
        cap(cy=1.99, cz=-0.09, rx=0.61, ry=0.53, rz=0.56)
        fringe([(-0.28, 0.22), (0.02, 0.23), (0.30, 0.21)], cy=2.16, cz=0.30,
               ry=0.16, tilt=0.5)
        curls(1.52, rows=2); back_strands(1.50, wave=0.06, r0=0.10)
    elif style == "medium_layered":
        cap(cy=1.97, cz=-0.11, rx=0.60, ry=0.54, rz=0.56)
        fringe([(-0.34, 0.21), (0.34, 0.21)], cy=2.13, cz=0.25, ry=0.16)
        side_strands(1.34, n=2, wave=0.03, r0=0.125, x0=0.52)
        back_strands(1.30, wave=0.04)
    elif style == "short_textured":
        cap(cy=2.01, cz=-0.07, rx=0.565, ry=0.46, rz=0.53)
        spikes(n=7, cy=2.30, spread=0.38, lean=0.35)
        fringe([(-0.26, 0.21), (0.04, 0.22), (0.28, 0.20)], cy=2.16, cz=0.31,
               ry=0.14, tilt=0.55)
        side_strands(1.76, n=1, r0=0.055, x0=0.55)
    else:
        raise ValueError("hair_style tidak dikenal: " + style)


# ---------------------------------------------------------------- karakter
def torso_weights(y):
    if y < 0.78: return [("Hips", 0.75), ("Spine", 0.25)]
    if y < 0.98: return [("Spine", 0.7), ("Chest", 0.3)]
    return [("Chest", 0.85), ("Spine", 0.15)]

def build_character(cfg):
    m = Mesh()
    skin, hair = hexrgb(cfg["skin"]), hexrgb(cfg["hair"])
    main, dark, inner = hexrgb(cfg["main"]), hexrgb(cfg["dark"]), hexrgb(cfg["inner"])
    pants, shoe = hexrgb(cfg["pants"]), hexrgb(cfg["shoe"])
    female = cfg["gender"] == "female"
    W = lambda j: [(j, 1.0)]

    # --- kaki: celana, sepatu ---
    for s, sgn in (("L", -1), ("R", 1)):
        x = 0.17 * sgn
        m.tube(0, [(x, 0.66, 0), (x * 1.04, 0.48, 0.005), (x * 1.06, 0.32, 0.01)],
               0.155, 0.125, pants, W("Thigh" + s), radial=11)
        m.tube(0, [(x * 1.06, 0.34, 0.01), (x * 1.06, 0.20, 0.015), (x * 1.06, 0.10, 0.02)],
               0.12, 0.095, pants, W("Shin" + s), radial=11)
        # lipatan celana tipis
        m.tube(0, [(x * 1.06, 0.58, 0.145), (x * 1.06, 0.38, 0.125), (x * 1.06, 0.16, 0.105)],
               0.016, 0.013, shade(pants, 0.72), W("Thigh" + s), radial=6)
        m.ellipsoid(2, (x * 1.06, 0.075, 0.10), (0.125, 0.075, 0.24), shoe,
                    W("Foot" + s), region="acc", seg_u=13, seg_v=9)
        m.ellipsoid(2, (x * 1.06, 0.028, 0.10), (0.135, 0.032, 0.255),
                    shade(shoe, 0.55), W("Foot" + s), region="acc", seg_u=13, seg_v=7)

    # --- pelvis + badan (blazer/jas) ---
    m.lathe(0, [(0.30, 0.50), (0.36, 0.60), (0.37, 0.72), (0.34, 0.84)],
            pants if not female else dark, torso_weights, seg=20, zscale=0.8)
    bw = 1.06 if female else 1.14  # bahu pria sedikit lebih lebar
    m.lathe(0, [(0.345, 0.68), (0.375, 0.80), (0.345, 0.94), (0.365 * bw, 1.08),
                (0.385 * bw, 1.20), (0.30 * bw, 1.30), (0.16, 1.36)],
            main, torso_weights, seg=22, zscale=0.78)
    # blazer flare bawah
    m.lathe(0, [(0.40, 0.60), (0.385, 0.70), (0.36, 0.82)], shade(main, 0.92),
            torso_weights, seg=22, zscale=0.8)
    # kemeja/blus dalam + kerah + lapel + kancing
    m.ellipsoid(0, (0, 1.10, 0.21), (0.165, 0.255, 0.11), inner, W("Chest"),
                seg_u=15, seg_v=11)
    for sgn in (-1, 1):
        m.prism(0, [(0.03 * sgn, 1.34), (0.24 * sgn, 1.26), (0.20 * sgn, 1.02),
                    (0.085 * sgn, 0.96)], 0.24, 0.315, shade(main, 0.82), W("Chest"))
        m.tube(0, [(0.30 * sgn, 0.78, 0.24), (0.325 * sgn, 0.98, 0.235),
                   (0.31 * sgn, 1.18, 0.22)], 0.018, 0.015, shade(main, 0.7),
               W("Chest"), radial=6)  # lipatan kain
    m.torus(0, (0, 1.345, 0.01), 0.175, 0.045, shade(main, 0.85), W("Chest"),
            region="fabric", rot=(math.pi / 2 - 0.25, 0, 0))
    for i, y in enumerate((0.86, 0.76)):
        m.ellipsoid(2, (0, y, 0.295), (0.032, 0.032, 0.02), hexrgb("#d9b45b"),
                    W("Spine"), region="acc", seg_u=10, seg_v=8)
    if not female:  # dasi
        m.prism(2, [(-0.045, 1.32), (0.045, 1.32), (0.06, 1.02), (0, 0.92), (-0.06, 1.02)],
                0.30, 0.345, hexrgb(cfg.get("tie", "#b91c1c")), W("Chest"), region="acc")
    else:  # bros kecil
        m.ellipsoid(2, (-0.20, 1.22, 0.29), (0.04, 0.04, 0.025), hexrgb("#f2c14e"),
                    W("Chest"), region="acc", seg_u=10, seg_v=8)

    # --- lengan: lengan baju, manset, tangan + jari ---
    for s, sgn in (("L", -1), ("R", 1)):
        sh, el, wr = JPOS["UpperArm" + s], JPOS["Forearm" + s], JPOS["Hand" + s]
        m.ellipsoid(0, (sh[0] * 0.92, 1.22, 0), (0.17, 0.16, 0.17), main,
                    W("UpperArm" + s), seg_u=13, seg_v=10)  # bahu
        m.tube(0, [sh, ((sh[0] + el[0]) / 2, 1.02, 0.005), el], 0.135, 0.105,
               main, W("UpperArm" + s), radial=11)
        m.tube(0, [el, ((el[0] + wr[0]) / 2, 0.72, 0.02), wr], 0.10, 0.082,
               shade(main, 0.96), W("Forearm" + s), radial=11)
        m.torus(0, (wr[0], wr[1] + 0.045, wr[2]), 0.088, 0.028, inner,
                W("Forearm" + s), region="fabric", rot=(math.pi / 2, 0, 0),
                seg_u=16, seg_v=7)  # manset
        hx, hy, hz = wr[0], wr[1] - 0.10, wr[2] + 0.01
        m.ellipsoid(0, (hx, hy, hz), (0.085, 0.115, 0.05), skin, W("Hand" + s),
                    region="skin", seg_u=11, seg_v=9)
        for fi in range(4):  # jari
            fx = hx + (fi - 1.5) * 0.038
            m.tube(0, [(fx, hy - 0.09, hz + 0.015), (fx, hy - 0.155, hz + 0.045)],
                   0.020, 0.016, skin, W("Hand" + s), region="skin", radial=7)
        m.tube(0, [(hx - 0.07 * sgn, hy - 0.01, hz + 0.03),
                   (hx - 0.105 * sgn, hy - 0.075, hz + 0.06)],
               0.022, 0.018, skin, W("Hand" + s), region="skin", radial=7)  # ibu jari

    # --- leher + kepala ---
    m.tube(0, [(0, 1.24, 0.01), (0, 1.40, 0.02), (0, 1.52, 0.02)], 0.13, 0.12,
           shade(skin, 0.92), [("Neck", 0.6), ("Head", 0.4)], region="skin", radial=11)
    m.ellipsoid(0, (0, 1.76, 0.02), (0.54, 0.57, 0.51), skin, W("Head"),
                region="skin", seg_u=22, seg_v=17, jaw=0.16)
    for sgn in (-1, 1):  # telinga
        m.ellipsoid(0, (0.53 * sgn, 1.74, 0.0), (0.07, 0.11, 0.09), shade(skin, 0.95),
                    W("Head"), region="skin", seg_u=10, seg_v=8)
    # wajah: mata besar + iris + pupil + highlight, alis, hidung, mulut, pipi
    for sgn in (-1, 1):
        ex = 0.205 * sgn
        m.ellipsoid(1, (ex, 1.82, 0.465), (0.122, 0.155, 0.058), hexrgb("#ffffff"),
                    W("Head"), region="acc", seg_u=13, seg_v=10)
        m.ellipsoid(1, (ex, 1.815, 0.508), (0.076, 0.104, 0.038), hexrgb(cfg["iris"]),
                    W("Head"), region="acc", seg_u=11, seg_v=9)
        m.ellipsoid(1, (ex, 1.815, 0.535), (0.039, 0.056, 0.022), hexrgb("#14100e"),
                    W("Head"), region="acc", seg_u=10, seg_v=8)
        m.ellipsoid(1, (ex - 0.032, 1.872, 0.55), (0.026, 0.026, 0.014),
                    hexrgb("#ffffff"), W("Head"), region="acc", seg_u=8, seg_v=6)
        m.tube(1, [(ex - 0.11 * sgn, 2.005, 0.46), (ex, 2.04, 0.485),
                   (ex + 0.11 * sgn, 2.00, 0.455)], 0.030, 0.025, shade(hair, 0.8),
               W("Head"), region="hair", radial=7)  # alis
        if cfg.get("blush", True):  # Sinta tanpa rona pipi (cfg blush=False)
            m.ellipsoid(0, (0.345 * sgn, 1.63, 0.43), (0.13, 0.078, 0.05),
                        hexrgb("#ef8f8f"), W("Head"), region="skin", seg_u=10, seg_v=8, ao=0.96)
    m.ellipsoid(0, (0, 1.695, 0.525), (0.045, 0.065, 0.045), shade(skin, 0.94),
                W("Head"), region="skin", seg_u=10, seg_v=8)  # hidung
    m.tube(0, [(-0.10, 1.59, 0.475), (-0.05, 1.54, 0.505), (0, 1.53, 0.515),
               (0.05, 1.54, 0.505), (0.10, 1.59, 0.475)], 0.026, 0.026,
           hexrgb("#9c4034"), W("Head"), region="skin", radial=7)

    # --- rambut: gaya dari cfg["hair_style"] (lihat build_hair) ---
    build_hair(m, cfg, hair)

    if cfg.get("mask"):
        # Masker pink bordir bunga (identitas wajib Dian): menutup hidung,
        # mulut, dagu; tepi atas di bawah kacamata agar tidak bertabrakan.
        mk = hexrgb(cfg.get("mask_color", "#f7a8c4"))
        m.ellipsoid(0, (0, 1.54, 0.45), (0.345, 0.185, 0.17), mk, W("Head"),
                    region="fabric", seg_u=15, seg_v=10)
        for i, y in enumerate((1.64, 1.55, 1.46)):  # lipatan masker
            m.tube(0, [(-0.30, y, 0.52 - abs(y - 1.55) * 0.35),
                       (0, y - 0.015, 0.615 - abs(y - 1.55) * 0.35),
                       (0.30, y, 0.52 - abs(y - 1.55) * 0.35)],
                   0.016, 0.016, shade(mk, 0.82), W("Head"),
                   region="fabric", radial=6)
        for sgn in (-1, 1):  # tali masker ke sisi hijab/telinga
            m.tube(0, [(0.32 * sgn, 1.62, 0.46), (0.50 * sgn, 1.70, 0.28),
                       (0.58 * sgn, 1.74, 0.02)], 0.018, 0.018,
                   hexrgb("#fff1f2"), W("Head"), region="fabric", radial=6)
        # bordir bunga kecil di pipi masker kanan
        for i in range(5):
            a = 2 * math.pi * i / 5
            m.ellipsoid(2, (0.205 + 0.038 * math.cos(a), 1.50 + 0.038 * math.sin(a),
                            0.585), (0.030, 0.030, 0.016), hexrgb("#e11d63"),
                        W("Head"), region="acc", seg_u=8, seg_v=6)
        m.ellipsoid(2, (0.205, 1.50, 0.60), (0.022, 0.022, 0.016),
                    hexrgb("#f2c14e"), W("Head"), region="acc", seg_u=8, seg_v=6)

    if cfg.get("glasses"):
        # di atas hijab: tangkai kacamata dirutekan di luar panel sisi hijab
        hijab = cfg.get("hair_style") == "hijab"
        tx = 0.645 if hijab else 0.52
        gz = 0.575 if hijab else 0.555
        for sgn in (-1, 1):
            m.torus(2, (0.205 * sgn, 1.82, gz), 0.155, 0.022, hexrgb("#1f2937"),
                    W("Head"), region="acc", seg_u=18, seg_v=6)
            m.tube(2, [(0.35 * sgn, 1.86, 0.54), (tx * sgn, 1.85, 0.22),
                       ((tx + 0.01) * sgn, 1.81, -0.04)], 0.019, 0.019, hexrgb("#1f2937"),
                   W("Head"), region="acc", radial=6)
        m.tube(2, [(-0.055, 1.88, gz + 0.01), (0.055, 1.88, gz + 0.01)], 0.021, 0.021,
               hexrgb("#1f2937"), W("Head"), region="acc", radial=6)
    return m

# ---------------------------------------------------------------- tekstur
def make_atlas():
    """Atlas 512: pola nyaris-putih (warna dari vertex color), detail kain/
    rambut/kulit + gradasi AO lembut. Kecil dan efisien untuk Android."""
    S = 512
    img = Image.new("RGB", (S, S), (248, 248, 248))
    d = ImageDraw.Draw(img)
    # kulit (kiri atas): gradasi halus
    for y in range(256):
        v = 252 - int(14 * y / 256)
        d.line([(0, y), (127, y)], fill=(v, v - 4, v - 10))
    # kain (tengah atas): anyaman + garis lipatan vertikal
    for x in range(128, 384):
        fold = int(16 * (0.5 + 0.5 * math.sin((x - 128) / 256 * math.pi * 10)))
        for y in range(0, 256, 4):
            weave = 6 if ((x // 3) + (y // 3)) % 2 else 0
            v = 250 - fold - weave
            d.line([(x, y), (x, y + 3)], fill=(v, v, v))
    # rambut (kanan atas): helai vertikal bergelombang
    for x in range(384, 512):
        for y in range(256):
            v = 238 + int(17 * (0.5 + 0.5 * math.sin((x + 6 * math.sin(y / 38.0)) * 1.35)))
            img.putpixel((x, y), (v, v, v))
    # aksesoris/kulit sepatu (bawah): noise halus + gradasi
    for y in range(256, 512):
        v = 246 - int(18 * (y - 256) / 256)
        d.line([(0, y), (511, y)], fill=(v, v, v))
    for i in range(2600):
        x = (i * 197) % 512; y = 256 + (i * 89) % 256
        v = 228 + (i * 37) % 24
        img.putpixel((x, y), (v, v, v))
    buf = io.BytesIO(); img.save(buf, "PNG", optimize=True)
    return buf.getvalue(), S

# ---------------------------------------------------------------- animasi
def quat_euler(rx, ry, rz):
    cx, sx = math.cos(rx / 2), math.sin(rx / 2)
    cy, sy = math.cos(ry / 2), math.sin(ry / 2)
    cz, sz = math.cos(rz / 2), math.sin(rz / 2)
    # q = qy * qx * qz
    return (cy * sx * cz + sy * cx * sz,
            sy * cx * cz - cy * sx * sz,
            cy * cx * sz - sy * sx * cz,
            cy * cx * cz + sy * sx * sz)

def pose(**kw):
    p = {n: (0.0, 0.0, 0.0) for n, _, _ in JOINTS}
    p.update(kw); return p

def clip_keys(name):
    """(durasi, [(waktu, pose, hips_y, hips_z), ...]) — semua joint selalu
    dianimasikan agar crossfade tidak menyisakan pose klip sebelumnya."""
    if name == "idle":
        keys = []
        for i in range(5):
            t = i * 0.6; s = math.sin(i / 4 * 2 * math.pi)
            keys.append((t, pose(
                Spine=(0.02 * s, 0, 0), Chest=(0.025 * s, 0.03 * s, 0),
                Head=(0.02 * s, 0.06 * math.sin(i / 4 * 2 * math.pi + 0.7), 0.015 * s),
                UpperArmL=(0.05 * s, 0, 0.04), UpperArmR=(-0.05 * s, 0, -0.04),
                ForearmL=(-0.10 - 0.03 * s, 0, 0), ForearmR=(-0.10 + 0.03 * s, 0, 0)),
                0.62 + 0.012 * s, 0.0))
        return 2.4, keys
    if name == "walking":
        keys = []
        for i in range(9):
            ph = i / 8 * 2 * math.pi; s, c = math.sin(ph), math.cos(ph)
            keys.append((i * 0.1, pose(
                Hips=(0, 0.07 * s, 0.045 * c), Spine=(0.05, -0.05 * s, 0),
                Chest=(0.06, -0.09 * s, 0), Head=(-0.04, 0.05 * s, 0.02 * c),
                UpperArmL=(0.58 * s, 0, 0.05), UpperArmR=(-0.58 * s, 0, -0.05),
                ForearmL=(-0.35 - 0.18 * max(0, -s), 0, 0),
                ForearmR=(-0.35 - 0.18 * max(0, s), 0, 0),
                ThighL=(-0.62 * s, 0, 0), ThighR=(0.62 * s, 0, 0),
                ShinL=(0.22 + 0.55 * max(0, c), 0, 0),
                ShinR=(0.22 + 0.55 * max(0, -c), 0, 0),
                FootL=(0.30 * s - 0.10, 0, 0), FootR=(-0.30 * s - 0.10, 0, 0)),
                0.62 + 0.035 * abs(math.cos(ph)), 0.0))
        return 0.8, keys
    if name in ("sitting", "typing"):
        typing = name == "typing"
        keys = []
        n = 7 if typing else 5
        for i in range(n):
            t = i * (0.2 if typing else 0.5)
            ph = i / (n - 1) * 2 * math.pi; s = math.sin(ph * (3 if typing else 1))
            if typing:
                arm_l, arm_r = -1.28 + 0.04 * s, -1.28 - 0.04 * s
                fore_l, fore_r = 0.18 + 0.08 * math.sin(ph * 3 + 1.2), 0.18 + 0.08 * math.cos(ph * 3)
                hand_l, hand_r = -0.25 + 0.16 * math.sin(ph * 6), -0.25 + 0.16 * math.cos(ph * 6)
                chest, head = (0.08 + 0.01 * s, 0.015 * s, 0), (-0.04, 0.03 * math.sin(ph), 0)
            else:
                arm_l = arm_r = -0.52 + 0.03 * s
                fore_l = fore_r = -0.40
                hand_l = hand_r = -0.10
                chest, head = (0.03 + 0.015 * s, 0.03 * s, 0), (-0.01, 0.06 * math.sin(ph + 0.5), 0)
            keys.append((t, pose(
                Spine=(0.03, 0, 0), Chest=chest, Head=head,
                UpperArmL=(arm_l, 0, 0.10), UpperArmR=(arm_r, 0, -0.10),
                ForearmL=(fore_l, 0, 0.06), ForearmR=(fore_r, 0, -0.06),
                HandL=(hand_l, 0, 0), HandR=(hand_r, 0, 0),
                ThighL=(-1.32, 0, 0.03), ThighR=(-1.32, 0, -0.03),
                ShinL=(1.27, 0, 0), ShinR=(1.27, 0, 0),
                FootL=(0.05, 0, 0), FootR=(0.05, 0, 0)),
                0.60, -0.02))
        return (1.2 if typing else 2.0), keys
    raise ValueError(name)

ANIMS = ["idle", "walking", "sitting", "typing"]

# ---------------------------------------------------------------- penulis glTF
def build_gltf(mesh, cfg, atlas_png, atlas_size, embedded_image_uri=None):
    bin_parts, views, accessors = [], [], []
    offset = [0]
    def add_view(data, target=None):
        pad = (-len(data)) % 4
        bin_parts.append(data + b"\0" * pad)
        views.append({"buffer": 0, "byteOffset": offset[0], "byteLength": len(data),
                      **({"target": target} if target else {})})
        offset[0] += len(data) + pad
        return len(views) - 1
    def add_accessor(view, ctype, count, typ, minmax=None, normalized=False):
        a = {"bufferView": view, "componentType": ctype, "count": count, "type": typ}
        if normalized: a["normalized"] = True
        if minmax: a["min"], a["max"] = minmax
        accessors.append(a); return len(accessors) - 1
    def pack(fmt, rows):
        return b"".join(struct.pack("<" + fmt, *r) for r in rows)

    prims = []
    for gi, d in enumerate(mesh.groups):
        pos = d["pos"]
        mn = [min(p[k] for p in pos) for k in range(3)]
        mx = [max(p[k] for p in pos) for k in range(3)]
        attrs = {
            "POSITION": add_accessor(add_view(pack("3f", pos), 34962), 5126, len(pos), "VEC3", (mn, mx)),
            # normal + uv terkuantisasi ternormalisasi: hemat ~11 byte/vertex di Android
            "NORMAL": add_accessor(add_view(pack("3b", [tuple(round(max(-1, min(1, c)) * 127)
                                             for c in n) for n in d["nor"]]), 34962),
                                   5120, len(pos), "VEC3", normalized=True),
            "TEXCOORD_0": add_accessor(add_view(pack("2B", [tuple(round(max(0, min(1, c)) * 255)
                                                 for c in uv) for uv in d["uv"]]), 34962),
                                       5121, len(pos), "VEC2", normalized=True),
            "COLOR_0": add_accessor(add_view(pack("4B", [tuple(round(c * 255) for c in col) + (255,)
                                             for col in d["col"]]), 34962),
                                    5121, len(pos), "VEC4", normalized=True),
            "JOINTS_0": add_accessor(add_view(pack("4B", d["jnt"]), 34962), 5121, len(pos), "VEC4"),
            "WEIGHTS_0": add_accessor(add_view(pack("4B", d["wgt"]), 34962), 5121, len(pos),
                                      "VEC4", normalized=True),
        }
        idx = add_accessor(add_view(pack("H", [(i,) for i in d["idx"]]), 34963),
                           5123, len(d["idx"]), "SCALAR")
        prims.append({"attributes": attrs, "indices": idx, "material": gi, "mode": 4})

    # inverse bind matrices (rest pose hanya translasi)
    ibm = []
    for _, _, (x, y, z) in JOINTS:
        ibm += [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, -x, -y, -z, 1]
    ibm_acc = add_accessor(add_view(pack("16f", [tuple(ibm[i:i+16]) for i in range(0, len(ibm), 16)])),
                           5126, len(JOINTS), "MAT4")

    # animasi
    animations = []
    for name in ANIMS:
        dur, keys = clip_keys(name)
        times = [k[0] for k in keys]
        t_acc = add_accessor(add_view(pack("f", [(t,) for t in times])), 5126,
                             len(times), "SCALAR", ([min(times)], [max(times)]))
        samplers, channels = [], []
        for jn, _, _ in JOINTS:
            quats = [quat_euler(*k[1][jn]) for k in keys]
            q_acc = add_accessor(add_view(pack("4f", quats)), 5126, len(quats), "VEC4")
            samplers.append({"input": t_acc, "output": q_acc, "interpolation": "LINEAR"})
            channels.append({"sampler": len(samplers) - 1,
                             "target": {"node": JIDX[jn], "path": "rotation"}})
        hips = [(0.0, k[2], k[3]) for k in keys]
        h_acc = add_accessor(add_view(pack("3f", hips)), 5126, len(hips), "VEC3")
        samplers.append({"input": t_acc, "output": h_acc, "interpolation": "LINEAR"})
        channels.append({"sampler": len(samplers) - 1,
                         "target": {"node": JIDX["Hips"], "path": "translation"}})
        animations.append({"name": name, "samplers": samplers, "channels": channels})

    image_view = None
    if embedded_image_uri is None:  # GLB: gambar di buffer biner
        image_view = add_view(atlas_png)

    nodes = []
    for name, parent, p in JOINTS:
        pp = JPOS[parent] if parent else (0, 0, 0)
        node = {"name": name, "translation": [p[k] - pp[k] for k in range(3)]}
        kids = [JIDX[n] for n, par, _ in JOINTS if par == name]
        if kids: node["children"] = kids
        nodes.append(node)
    mesh_node = len(nodes)
    nodes.append({"name": cfg["name"] + "Mesh", "mesh": 0, "skin": 0})
    root_node = len(nodes)
    nodes.append({"name": cfg["name"], "children": [JIDX["Hips"], mesh_node],
                  "extras": {"temuin": {"gender": cfg["gender"], "variant": cfg["id"],
                                        "triangles": mesh.triangles(),
                                        "animations": ANIMS}}})

    mats = [
        {"name": "KainKulit", "pbrMetallicRoughness": {"baseColorTexture": {"index": 0},
         "metallicFactor": 0.0, "roughnessFactor": 0.86}, "doubleSided": True},
        {"name": "RambutMata", "pbrMetallicRoughness": {"baseColorTexture": {"index": 0},
         "metallicFactor": 0.0, "roughnessFactor": 0.62}, "doubleSided": True},
        {"name": "Aksesoris", "pbrMetallicRoughness": {"baseColorTexture": {"index": 0},
         "metallicFactor": 0.05, "roughnessFactor": 0.55}, "doubleSided": True},
    ]
    image = {"mimeType": "image/png", "name": "atlas"}
    if image_view is not None: image["bufferView"] = image_view
    else: image["uri"] = embedded_image_uri
    gltf = {
        "asset": {"version": "2.0", "generator": "TEMUIN.ID generate_karakter.py (aset orisinal)"},
        "scene": 0, "scenes": [{"name": "Karakter", "nodes": [root_node]}],
        "nodes": nodes,
        "meshes": [{"name": cfg["name"], "primitives": prims}],
        "skins": [{"name": "Rig", "joints": list(range(len(JOINTS))),
                   "skeleton": JIDX["Hips"], "inverseBindMatrices": ibm_acc}],
        "materials": mats,
        "textures": [{"source": 0, "sampler": 0}],
        "images": [image],
        "samplers": [{"magFilter": 9729, "minFilter": 9987, "wrapS": 10497, "wrapT": 10497}],
        "animations": animations,
        "accessors": accessors, "bufferViews": views,
        "buffers": [{"byteLength": offset[0]}],
        "extras": {"temuin": {"atlas": atlas_size, "triangles": mesh.triangles(),
                              "materials": 3, "primitives": 3}},
    }
    return gltf, b"".join(bin_parts)

def write_assets(cfg):
    mesh = build_character(cfg)
    atlas_png, atlas_size = make_atlas()
    # .glb biner
    gltf, binary = build_gltf(mesh, cfg, atlas_png, atlas_size)
    js = json.dumps(gltf, separators=(",", ":")).encode()
    js += b" " * ((-len(js)) % 4)
    binary += b"\0" * ((-len(binary)) % 4)
    glb = struct.pack("<III", 0x46546C67, 2, 12 + 8 + len(js) + 8 + len(binary))
    glb += struct.pack("<II", len(js), 0x4E4F534A) + js
    glb += struct.pack("<II", len(binary), 0x004E4942) + binary
    glb_path = os.path.join(OUT, cfg["file"] + ".glb")
    open(glb_path, "wb").write(glb)
    # .gltf teks setara (buffer + gambar tertanam) untuk runtime repo publik
    uri = "data:image/png;base64," + base64.b64encode(atlas_png).decode()
    gltf2, binary2 = build_gltf(mesh, cfg, atlas_png, atlas_size, embedded_image_uri=uri)
    gltf2["buffers"][0]["uri"] = ("data:application/octet-stream;base64," +
                                  base64.b64encode(binary2).decode())
    gltf_path = os.path.join(OUT, cfg["file"] + ".gltf")
    open(gltf_path, "w").write(json.dumps(gltf2, separators=(",", ":")))
    verts = sum(len(d["pos"]) for d in mesh.groups)
    print(f"{cfg['file']}: triangles={mesh.triangles()} vertices={verts} "
          f"primitives=3 materials=3 atlas={atlas_size}x{atlas_size} "
          f"glb={len(glb)}B gltf={os.path.getsize(gltf_path)}B anims={','.join(ANIMS)}")
    return mesh

CONFIGS = [
    {"id": "gita", "file": "karyawan-gita", "name": "Gita", "gender": "female",
     "skin": "#f6cfa8", "hair": "#26303c", "iris": "#4a2c17", "main": "#5b21b6",
     "dark": "#3b1470", "inner": "#ffffff", "pants": "#2f3e55", "shoe": "#26303c",
     "glasses": True},
    {"id": "pria", "file": "karyawan-pria", "name": "KaryawanPria", "gender": "male",
     "skin": "#e8b088", "hair": "#1a1a1a", "iris": "#2b1a12", "main": "#1f3a5f",
     "dark": "#16283f", "inner": "#eef4fb", "pants": "#334155", "shoe": "#3b2a1e",
     "tie": "#c2410c", "glasses": False},
    {"id": "maya", "file": "karyawan-maya", "name": "Maya", "gender": "female", "hair_style": "butterfly",
     "skin": "#f8d7b8", "hair": "#3a2317", "iris": "#4a2c17", "main": "#db2777",
     "dark": "#9d174d", "inner": "#ffffff", "pants": "#3b2f4a", "shoe": "#26303c", "glasses": False},
    {"id": "umar", "file": "karyawan-umar", "name": "Umar", "gender": "male", "hair_style": "comma",
     "skin": "#eec39a", "hair": "#14181f", "iris": "#2b1a12", "main": "#ea580c",
     "dark": "#9a3412", "inner": "#fff7ed", "pants": "#1e3a5f", "shoe": "#26303c",
     "tie": "#10243e", "glasses": True},
    {"id": "dian", "file": "karyawan-dian", "name": "Dian", "gender": "female", "hair_style": "hijab",
     "hijab": "#8e1230", "mask": True, "mask_color": "#f7a8c4",
     "skin": "#f6cfa8", "hair": "#5b1220", "iris": "#3b2314", "main": "#9f1239",
     "dark": "#6d0c27", "inner": "#fff1f2", "pants": "#4a2436", "shoe": "#26303c", "glasses": True},
    {"id": "flip", "file": "karyawan-flip", "name": "Flip", "gender": "male", "hair_style": "messy_fringe",
     "skin": "#e8b088", "hair": "#1f2937", "iris": "#2b1a12", "main": "#0f766e",
     "dark": "#115e59", "inner": "#fef2f2", "pants": "#334155", "shoe": "#b91c1c",
     "tie": "#dc2626", "glasses": False},
    {"id": "ines", "file": "karyawan-ines", "name": "Ines", "gender": "female", "hair_style": "wolf_cut",
     "skin": "#f2c9a4", "hair": "#6d28d9", "iris": "#312e81", "main": "#0891b2",
     "dark": "#155e75", "inner": "#ecfeff", "pants": "#1e293b", "shoe": "#26303c", "glasses": False},
    {"id": "novel", "file": "karyawan-novel", "name": "Novel", "gender": "male", "hair_style": "medium_layered",
     "skin": "#eec39a", "hair": "#2a1e3f", "iris": "#2b1a12", "main": "#7c3aed",
     "dark": "#4c1d95", "inner": "#f5f3ff", "pants": "#2f2a44", "shoe": "#26303c",
     "tie": "#f59e0b", "glasses": True},
    {"id": "pandir", "file": "karyawan-pandir", "name": "Pandir", "gender": "male", "hair_style": "two_block",
     "skin": "#e8b088", "hair": "#111827", "iris": "#2b1a12", "main": "#eab308",
     "dark": "#a16207", "inner": "#0f2a44", "pants": "#164e63", "shoe": "#f8fafc",
     "tie": "#06b6d4", "glasses": False},
    {"id": "rizki", "file": "karyawan-rizki", "name": "Rizki", "gender": "male", "hair_style": "short_textured",
     "skin": "#eec39a", "hair": "#2b2118", "iris": "#2b1a12", "main": "#14532d",
     "dark": "#0b3d20", "inner": "#ecfdf5", "pants": "#1f2937", "shoe": "#26303c",
     "tie": "#f59e0b", "glasses": False},
    {"id": "sinta", "file": "karyawan-sinta", "name": "Sinta", "gender": "female",
     "hair_style": "sleek_bob", "blush": False,
     "skin": "#f0c297", "hair": "#2e1a10", "iris": "#3b2314", "main": "#2563eb",
     "dark": "#1e40af", "inner": "#ffffff", "pants": "#e7ddcb", "shoe": "#26303c",
     "glasses": False},
    {"id": "adis", "file": "karyawan-adis", "name": "Adis", "gender": "female",
     "hair_style": "ponytail", "blush": False,
     "skin": "#f2c49b", "hair": "#1c1410", "iris": "#3b2314", "main": "#c026d3",
     "dark": "#86198f", "inner": "#ffffff", "pants": "#312e4a", "shoe": "#26303c",
     "glasses": False},
]

if __name__ == "__main__":
    import sys
    want = sys.argv[1:]
    for cfg in CONFIGS:
        if not want or cfg["id"] in want:
            write_assets(cfg)
