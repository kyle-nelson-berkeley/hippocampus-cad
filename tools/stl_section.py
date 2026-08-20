#!/usr/bin/env python3
"""
stl_section.py - slice a binary STL and look at it.

Reverse-engineering a part for a parametric rebuild means reading real numbers
off real geometry. This slices an STL with axis-aligned planes and either
plots the outlines on a 1 mm grid, or overlays a rebuild on the reference so
the remaining differences are obvious.

    # exact positions of every axis-aligned flat face (start here)
    python3 tools/stl_section.py faces printing/rear_mount.stl

    # plot sections; optional :xmin,xmax,ymin,ymax window to zoom
    python3 tools/stl_section.py plot printing/rear_mount.stl out.png x=3.5 "z=19:80,140,-35,35"

    # grey = reference, red = rebuild
    python3 tools/stl_section.py overlay printing/rear_mount.stl rebuild.stl out.png x=3.5 y=0 z=19

    # shaded orthographic + isometric views
    python3 tools/stl_section.py views printing/rear_mount.stl out.png

Only numpy + matplotlib. Section outlines are polylines, not fitted curves --
use step_dims.py on the STEP file for exact radii and hole diameters.
"""
import sys, struct
import numpy as np


def _mpl():
    """Imported lazily so stl_plan_diff.py can reuse load()/section() in a
    shapely venv that has no matplotlib."""
    import matplotlib; matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    from matplotlib.collections import LineCollection, PolyCollection
    return plt, LineCollection, PolyCollection


def load(path):
    """Binary STL -> (n,3,3) float64 array of triangle vertices."""
    with open(path, 'rb') as f:
        head = f.read(84)
        n = struct.unpack('<I', head[80:84])[0]
        data = np.frombuffer(f.read(n * 50), dtype=np.uint8).reshape(n, 50)
    return data[:, 12:48].copy().view('<f4').reshape(n, 3, 3).astype(np.float64)


def section(tri, axis, val, tol=1e-9):
    """Intersect with the plane axis=val. Returns a list of (p, q) segments."""
    segs = []
    for t in tri:
        s = t[:, axis] - val
        if (s > tol).all() or (s < -tol).all():
            continue
        pts = []
        for i in range(3):
            p, q = t[i], t[(i + 1) % 3]
            sp, sq = s[i], s[(i + 1) % 3]
            if abs(sp) <= tol:
                pts.append(p)
            if sp * sq < -tol * tol:
                pts.append(p + (q - p) * (sp / (sp - sq)))
        uq = []
        for p in pts:
            if not any(np.allclose(p, u, atol=1e-7) for u in uq):
                uq.append(p)
        if len(uq) == 2:
            segs.append((uq[0], uq[1]))
    return segs


def faces(path, min_area=3.0):
    """Positions of axis-aligned planar faces - the part's real design numbers."""
    tri = load(path)
    nrm = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    ln = np.linalg.norm(nrm, axis=1)
    area = ln / 2
    nn = nrm / np.where(ln[:, None] == 0, 1, ln[:, None])
    V = tri.reshape(-1, 3)
    print(f"\n{path}\nBOUNDING BOX (mm)")
    for i, ax in enumerate('XYZ'):
        lo, hi = V[:, i].min(), V[:, i].max()
        print(f"  {ax}  {lo:9.3f} -> {hi:9.3f}   span {hi - lo:8.3f}")
    for ax, name in enumerate('XYZ'):
        print(f"\nPLANAR FACES PERPENDICULAR TO {name}")
        for sgn in (+1, -1):
            m = nn[:, ax] * sgn > 0.9999
            if not m.any():
                continue
            tot = {}
            for k, v in zip(np.round(tri[m][:, :, ax].mean(axis=1), 2), area[m]):
                tot[k] = tot.get(k, 0) + v
            rows = sorted((k, v) for k, v in tot.items() if v > min_area)
            if not rows:
                continue
            print(f"  facing {'+' if sgn > 0 else '-'}{name}:")
            for k, v in rows:
                print(f"      {name}={k:9.2f}   area {v:9.1f} mm^2")


def _draw(ax, tri, ai, val, colour, lw, label):
    _, LineCollection, _ = _mpl()
    segs = section(tri, ai, val)
    if not segs:
        return None
    o = [i for i in range(3) if i != ai]
    L = np.array([[[s[0][o[0]], s[0][o[1]]], [s[1][o[0]], s[1][o[1]]]] for s in segs])
    ax.add_collection(LineCollection(L, colors=colour, linewidths=lw, label=label))
    return L.reshape(-1, 2)


def _frame(ax, P, an, o, window, title):
    if window:
        x0, x1, y0, y1 = window
    else:
        pad = 3
        x0, x1 = P[:, 0].min() - pad, P[:, 0].max() + pad
        y0, y1 = P[:, 1].min() - pad, P[:, 1].max() + pad
    ax.set_xlim(x0, x1); ax.set_ylim(y0, y1); ax.set_aspect('equal')
    ax.set_xticks(np.arange(np.ceil(x0 / 5) * 5, x1 + .01, 5))
    ax.set_yticks(np.arange(np.ceil(y0 / 5) * 5, y1 + .01, 5))
    ax.set_xticks(np.arange(np.ceil(x0), x1 + .01, 1), minor=True)
    ax.set_yticks(np.arange(np.ceil(y0), y1 + .01, 1), minor=True)
    ax.grid(True, which='major', lw=0.9, alpha=0.7, color='#5a7ea8')
    ax.grid(True, which='minor', lw=0.4, alpha=0.35, color='#aabbcc')
    ax.tick_params(labelsize=8)
    ax.set_title(title, fontsize=11)


def _parse(spec):
    axval, *win = spec.split(':')
    an, val = axval.split('=')
    window = [float(v) for v in win[0].split(',')] if win else None
    return 'xyz'.index(an), float(val), an, window


def plot(paths, out, specs, overlay=False):
    plt, _, _ = _mpl()
    tris = [load(p) for p in paths]
    n = len(specs); cols = min(2, n); rows = (n + cols - 1) // cols
    fig, axes = plt.subplots(rows, cols, figsize=(15 * cols, 9.5 * rows),
                             facecolor='white', squeeze=False)
    styles = [('#9aa4ae', 5.0, 'reference'), ('#d1373b', 1.6, 'rebuild')] if overlay \
        else [('#0d2b52', 1.4, None)]
    for k, spec in enumerate(specs):
        ai, val, an, window = _parse(spec)
        ax = axes[k // cols][k % cols]
        o = [i for i in range(3) if i != ai]
        allP = [P for tri, (c, lw, lab) in zip(tris, styles)
                for P in [_draw(ax, tri, ai, val, c, lw, lab)] if P is not None]
        if not allP:
            continue
        note = "  grey=reference  red=rebuild" if overlay else ""
        _frame(ax, np.vstack(allP), an, o,
               window, f"{an}={val}   ({'xyz'[o[0]]} horiz, {'xyz'[o[1]]} vert) mm"
                       f"   [minor grid 1 mm]{note}")
        if overlay:
            ax.legend(fontsize=9)
    for k in range(n, rows * cols):
        axes[k // cols][k % cols].axis('off')
    plt.tight_layout(); plt.savefig(out, dpi=95)
    print("wrote", out)


def views(path, out):
    """Shaded orthographic + isometric views - a quick 'does it look right?'."""
    plt, _, PolyCollection = _mpl()
    tri = load(path)
    tri = tri - tri.reshape(-1, 3).mean(axis=0)
    X, Y, Z = np.eye(3)
    vs = [("+Z top", X, Y, -Z), ("-Z bottom", X, -Y, Z), ("+Y front", X, Z, Y),
          ("-Y back", -X, Z, -Y), ("+X right end", -Y, Z, X), ("-X left end", Y, Z, -X)]
    for name, d in (("iso", [0.6, 0.55, 0.58]), ("iso rear-under", [-0.6, -0.55, 0.5])):
        d = np.array(d) / np.linalg.norm(d)
        u = np.cross([0, 0, 1.], d); u /= np.linalg.norm(u)
        vs.append((name, u, np.cross(d, u), d))
    fig, axes = plt.subplots(2, 4, figsize=(22, 10), facecolor='white')
    light = np.array([0.4, 0.5, 0.75]); light /= np.linalg.norm(light)
    for ax, (title, u, v, w) in zip(axes.ravel(), vs):
        P = tri @ np.stack([u, v, w]).T
        nrm = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
        ln = np.linalg.norm(nrm, axis=1); ln[ln == 0] = 1; nrm = nrm / ln[:, None]
        keep = (nrm @ -w) > 0
        P, N = P[keep], nrm[keep]
        order = np.argsort(-P[:, :, 2].mean(axis=1))
        P, N = P[order], N[order]
        L = np.clip(N @ light, 0, 1) * 0.72 + 0.28
        cols = np.stack([L * 0.62, L * 0.72, L * 0.85], axis=1)
        ax.add_collection(PolyCollection(P[:, :, :2], facecolors=cols,
                                         edgecolors=cols, linewidths=0.12))
        ax.set_xlim(P[:, :, 0].min() - 3, P[:, :, 0].max() + 3)
        ax.set_ylim(P[:, :, 1].min() - 3, P[:, :, 1].max() + 3)
        ax.set_aspect('equal'); ax.set_title(title, fontsize=9); ax.axis('off')
    plt.tight_layout(); plt.savefig(out, dpi=110)
    print("wrote", out)


if __name__ == '__main__':
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    cmd = sys.argv[1]
    if cmd == 'faces':
        faces(sys.argv[2])
    elif cmd == 'plot':
        plot([sys.argv[2]], sys.argv[3], sys.argv[4:])
    elif cmd == 'overlay':
        plot([sys.argv[2], sys.argv[3]], sys.argv[4], sys.argv[5:], overlay=True)
    elif cmd == 'views':
        views(sys.argv[2], sys.argv[3])
    else:
        sys.exit(__doc__)
