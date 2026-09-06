# HippoCampus CAD

> **The 3D design files here are not mine.** They belong to the TU Hamburg HippoCampus project,
> created by Finn Breuer and colleagues. This repository is a fork, meaning a copy of theirs that
> I can add to, and it is their work unchanged apart from this note.

![The HippoCampus underwater robot. 3D model by the TU Hamburg HippoCampus project.](hippo.png)

## What I did in this copy

I am a visiting researcher at TU Hamburg, building one of these robots. I needed to change a
3D-printed part at the back, the rear mount. Its design file is in Autodesk Inventor, which I do
not have, so I measured the printed part and rebuilt it in Onshape, the program I do use.

- One program slices the printed shape and draws its outlines on a millimetre grid.
- A second reads exact hole and rounded-corner sizes out of a neutral export any program can
  open.
- A third lays my rebuild over the original, so any difference shows up.

## Links

- [my three programs](https://github.com/kyle-nelson-berkeley/hippocampus-cad/tree/rear-mount-parametric-rebuild/tools) — kept on a separate branch (a parallel line of work)
- [FinnBreu/hippocampus-cad](https://github.com/FinnBreu/hippocampus-cad) — the original
- [my portfolio](https://kyle-nelson-berkeley.vercel.app/)

Written in Python. The measuring one needs nothing beyond Python; the slicing one uses `numpy`
and `matplotlib`; the overlay one uses `numpy` and `shapely`.
