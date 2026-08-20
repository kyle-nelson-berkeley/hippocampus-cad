#!/usr/bin/env python3
"""
step_dims.py - recover design dimensions from a STEP file.

STEP stores exact analytic surfaces (cylinders, planes, cones, tori), so hole
diameters, fillet radii and hole positions come out as exact numbers - not
measured off a mesh. Use this to rebuild a part parametrically in Onshape.

    python3 tools/step_dims.py printing/rear_mount.stp
    python3 tools/step_dims.py printing/rear_mount.stp --holes
"""
import re, sys, math, collections

def load(path):
    src = re.sub(r'\s+', ' ', open(path, errors='ignore').read())
    return dict(re.findall(r'#(\d+) *= *([A-Z_0-9]+ *\([^;]*\))', src))

def ename(v): return v[:v.index('(')].strip()

def eargs(v):
    s = v[v.index('(')+1:v.rindex(')')]
    out, depth, cur = [], 0, ''
    for ch in s:
        if ch == '(': depth += 1
        elif ch == ')': depth -= 1
        if ch == ',' and depth == 0:
            out.append(cur.strip()); cur = ''
        else:
            cur += ch
    out.append(cur.strip())
    return out

class Step:
    def __init__(self, path):
        self.e = load(path); self.path = path
    def ref(self, t): return self.e.get(t.strip().lstrip('#'))
    def triple(self, t):
        v = self.ref(t)
        if not v: return None
        n = re.findall(r'-?\d+\.?\d*(?:E[-+]?\d+)?', eargs(v)[1])
        return tuple(round(float(x), 4) for x in n) if len(n) == 3 else None
    def all(self, kind):
        return [v for v in self.e.values() if ename(v) == kind]

def report(path, show_holes=False):
    s = Step(path)
    print(f"\n{'='*66}\n  {path}\n{'='*66}")

    pts = [s.triple(f'#{k}') for k, v in s.e.items() if ename(v) == 'CARTESIAN_POINT']
    pts = [p for p in pts if p]
    if pts:
        xs, ys, zs = zip(*pts)
        print("\nBOUNDING BOX (mm)")
        for ax, lo, hi in (('X', min(xs), max(xs)), ('Y', min(ys), max(ys)), ('Z', min(zs), max(zs))):
            print(f"  {ax}  {lo:9.3f} -> {hi:9.3f}    span {hi-lo:8.3f}")

    cyl = collections.defaultdict(list)
    for v in s.all('CYLINDRICAL_SURFACE'):
        a = eargs(v)
        d = round(float(a[2]) * 2, 3)
        pa = eargs(s.ref(a[1]))
        cyl[d].append((s.triple(pa[1]), s.triple(pa[2])))
    if cyl:
        print("\nCYLINDER DIAMETERS (mm)   [holes, bosses, round faces]")
        for d in sorted(cyl):
            print(f"  D{d:<9.3f} x{len(cyl[d]):<4d} {_thread_hint(d)}")

    tor = collections.Counter()
    for v in s.all('TOROIDAL_SURFACE'):
        tor[round(float(eargs(v)[3]), 3)] += 1
    if tor:
        print("\nFILLET / ROUND RADII (mm)")
        for r, c in sorted(tor.items()):
            print(f"  R{r:<9.3f} x{c}")

    con = collections.Counter()
    for v in s.all('CONICAL_SURFACE'):
        con[round(math.degrees(float(eargs(v)[3])) * 2, 2)] += 1
    if con:
        print("\nCHAMFER / COUNTERSINK (included angle)")
        for a, c in sorted(con.items()):
            print(f"  {a:7.2f} deg x{c}")

    nb = len(s.all('B_SPLINE_SURFACE_WITH_KNOTS'))
    print(f"\nFACE MIX   planar {len(s.all('PLANE')):4d}   "
          f"cylindrical {len(s.all('CYLINDRICAL_SURFACE')):4d}   "
          f"toroidal {len(s.all('TOROIDAL_SURFACE')):4d}   "
          f"conical {len(s.all('CONICAL_SURFACE')):4d}   freeform {nb:4d}")
    total = len(s.all('ADVANCED_FACE'))
    if total:
        pct = 100.0 * nb / total
        print(f"           {total} faces total, {pct:.0f}% freeform "
              f"({'mostly prismatic - good rebuild candidate' if pct < 15 else 'has sculpted geometry - expect hand modelling'})")

    if show_holes:
        print("\nHOLE AXES (position -> direction), grouped by diameter")
        for d in sorted(cyl):
            print(f"\n  D{d}")
            seen = set()
            for p, dr in cyl[d]:
                if p and dr and (p, dr) not in seen:
                    seen.add((p, dr))
                    print(f"    at ({p[0]:9.3f},{p[1]:9.3f},{p[2]:9.3f})  axis ({dr[0]:6.3f},{dr[1]:6.3f},{dr[2]:6.3f})")

# common metric fastener sizes -> what the diameter probably is
_TAP  = {1.6:'M2', 2.5:'M3', 3.3:'M4', 4.2:'M5', 5.0:'M6'}
_CLR  = {2.2:'M2 close', 2.4:'M2 free', 3.2:'M3 close', 3.4:'M3 free',
         3.3:'M3 close', 4.3:'M4 close', 4.5:'M4 free', 5.3:'M5 close',
         5.4:'M5 close', 5.5:'M5 free', 5.6:'M5 free', 6.4:'M6 close'}
def _thread_hint(d):
    if d in _CLR: return f"<- {_CLR[d]} clearance"
    if d in _TAP: return f"<- {_TAP[d]} tap drill"
    return ""

if __name__ == '__main__':
    a = [x for x in sys.argv[1:] if not x.startswith('-')]
    if not a:
        sys.exit("usage: step_dims.py <file.stp> [--holes]")
    for f in a:
        report(f, '--holes' in sys.argv)
