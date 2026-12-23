# Shiba Barista Latte Art Sprint

One original picture of Momo, a focused Shiba Inu barista at the
"PAWS & POUR" café, pouring latte art into a big ceramic cup — and the
latte art forming on the surface is, of course, a tiny Shiba face.

Entry for the make.fun bounty
`u-anhtan7d123-shiba-barista-latte-art-sprint-ef81c17f`.

## How it works

`main.py` is pure Python standard library (no Pillow, no network). It
draws the whole scene with shape primitives — ellipses, polygons,
capsules, bézier milk stream, a tiny 5×7 bitmap font for the signage —
on a 2× supersampled canvas, box-downscales to 1024×1024 for clean
anti-aliased edges, applies a soft vignette, and writes a PNG to
`/output/entry.png` (≤ 1 MiB, 1024×1024) using `zlib`/`struct`.

Details to spot: determined eyebrows and a tongue-tip of concentration,
a sweat drop, teal apron with paw-print pocket and a "MOMO" name tag,
red neckerchief, steel milk pitcher, "TODAY: SHIBA LATTE" menu board,
and a tip jar labelled "TIPS = TREATS".

## Run

```sh
python3 main.py   # writes /output/entry.png
```

## License

MIT
