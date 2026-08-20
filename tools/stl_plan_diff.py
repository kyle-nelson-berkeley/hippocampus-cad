#!/usr/bin/env python3
"""
stl_plan_diff.py - what is still missing from a parametric rebuild?

Slices both the reference and the rebuild with the same plane, turns each
section into real 2D polygons, and reports the two set differences:

    REMOVE  material the rebuild has that the reference does not  (over-cut)
    ADD     material the reference has that the rebuild does not  (missing)

Each region is printed with its area, bounding box and a simplified outline,
and the REMOVE outlines are written as an Onshape create_sketch `entities`
list, so a cut can be fed straight back into the model.

    python3 tools/stl_plan_diff.py printing/rear_mount.stl rebuild.stl z=19 cut.json
    python3 tools/stl_plan_diff.py printing/rear_mount.stl rebuild.stl x=1.5

Needs shapely, which Homebrew python refuses to install into system site-packages:

    python3 -m venv .venv && .venv/bin/pip install shapely numpy
    .venv/bin/python tools/stl_plan_diff.py ...

Watch out for degenerate spikes: a polygon that doubles back on itself within
~0.05 mm makes Onshape reject the extrude ("does not match its feature spec").
Round the points and drop near-duplicates before sketching them.
"""
import sys, json
from shapely.geometry import LineString, MultiLineString, Polygon
from shapely.ops import unary_union, polygonize

sys.path.insert(0, __file__.rsplit('/', 1)[0])
from stl_section import load, section

SIMPLIFY = 0.12      # mm, outline simplification
MIN_AREA = 0.5       # mm^2, ignore slivers below this


def _faces(tri, ai, val, snap):
    """Section -> minimal closed faces, via planar-graph polygonization."""
    segs = section(tri, ai, val)
    o = [i for i in range(3) if i != ai]
    lines = []
    for a, b in segs:
        p = (round(float(a[o[0]]), snap), round(float(a[o[1]]), snap))
        q = (round(float(b[o[0]]), snap), round(float(b[o[1]]), snap))
        if p != q:
            lines.append(LineString([p, q]))
    if not lines:
        return []
    return list(polygonize(unary_union(MultiLineString(lines))))


def _solid(polys):
    """Even-odd fill. Containment must test EXTERIOR rings, or faces that are
    holes of another face get counted as solid and the holes fill in."""
    keep = []
    for i, g in enumerate(polys):
        rp = g.representative_point()
        depth = sum(1 for j, h in enumerate(polys)
                    if j != i and Polygon(h.exterior).contains(rp))
        if depth % 2 == 0:
            keep.append(g)
    return unary_union(keep) if keep else None


def plan(path, ai, val):
    """Solid region of the section. Snap tolerance decides whether the
    linework closes, and the right value differs between a dense reference
    mesh and a coarse export - so try several and keep the best."""
    tri = load(path)
    best = None
    for snap in (5, 4, 3, 2):
        try:
            g = _solid(_faces(tri, ai, val, snap))
        except Exception:
            continue
        if g is not None and (best is None or g.area > best.area):
            best = g
    return best


def _entities(geom):
    out = []
    parts = list(geom.geoms) if geom.geom_type == 'MultiPolygon' else [geom]
    for p in sorted((p for p in parts if p.area > MIN_AREA), key=lambda q: -q.area):
        s = p.simplify(SIMPLIFY, preserve_topology=True)
        rings = [list(s.exterior.coords)[:-1]] + [list(h.coords)[:-1] for h in s.interiors]
        yield p, [{"type": "polygon",
                   "points": [[round(c[0], 3), round(c[1], 3)] for c in r]}
                  for r in rings]


def diff(ref_path, cand_path, spec, out_json=None):
    an, val = spec.split('=')
    ai = 'xyz'.index(an)
    ref, cnd = plan(ref_path, ai, float(val)), plan(cand_path, ai, float(val))
    if ref is None or cnd is None:
        sys.exit(f"could not build a closed section at {spec}")
    print(f"# {spec}   reference {ref.area:.1f} mm^2   rebuild {cnd.area:.1f} mm^2")
    for label, geom, dump in (("REMOVE (rebuild has it, reference does not)",
                               cnd.difference(ref), out_json),
                              ("ADD    (reference has it, rebuild does not)",
                               ref.difference(cnd), None)):
        geom = geom.buffer(-0.02).buffer(0.02)      # drop hairline slivers
        ents, total = [], 0.0
        rows = list(_entities(geom))
        print(f"\n### {label}: {len(rows)} region(s)")
        for p, e in rows:
            total += p.area
            print(f"  area {p.area:8.2f}  bbox {[round(v, 2) for v in p.bounds]}"
                  f"  rings {len(e)}")
            ents += e
        print(f"  total {total:.1f} mm^2")
        if dump and ents:
            open(dump, 'w').write(json.dumps(ents))
            print(f"  -> {len(ents)} sketch entities written to {dump}")


if __name__ == '__main__':
    if len(sys.argv) < 4:
        sys.exit(__doc__)
    diff(sys.argv[1], sys.argv[2], sys.argv[3],
         sys.argv[4] if len(sys.argv) > 4 else None)
