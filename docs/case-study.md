# Case study: the Mainplane README header and footer

How the animated header (biplane over clouds) and footer (billboard and banner) of the Mainplane README were made, Sept to Nov 2026. Read this for the hard cases. The examples in this repo use simpler methods that are enough for most models.

## Timeline

```
Sept 12   capability tests in a private README: SMIL, CSS keyframes, @property + sin/cos   -> all animate in Chrome
Sept 12   coin experiments: 2.5D coin, then a true recessed solid in CSS math, checked by ray casting
Sept 13   mesh tests: icosahedron, teapot 64/128/256, CC0 biplane 256/668
          masks for occlusion: exact but 8 fps -> replaced by offline BSP order + paint slots
          original P-12 plane: 42 parts, continuous CSS-math motion, BSP order schedule
Sept 14   Firefox, WebKit failures found and fixed (CSS d:path, length division, display:none, WebKit memory)
Sept 16-23 hero tests: atmosphere variants, responsive mobile/desktop, chunked face order, folded lighting
Oct 6     hero (plane + WebP cloud layers, 30 s cycle, 6 s barrel roll) published in the Mainplane README
Oct 8     footer published
          footer-still: plane and banner held still beside the hero, to cut page lag
Oct 31    hero bake-off: 3 models optimize the hero; winner 12.35 MB -> 4.98 MB (3.71 -> 0.86 MB gzip), same frames
```

## Header (hero)

- Model: the original Mainplane biplane (1,528 polygons; a simplified copy is `examples/plane/mainplane-biplane.obj`, +X nose, +Y up).
- Geometry: each face is a fixed path in its own 2D basis. Its screen transform is `transform: matrix(...)` where each entry is a `calc()` of nine registered rotation properties `--m00..--m22`. Those come from `sin()`/`cos()` of the flight angles, computed once on the aircraft group.
- Clock: one SMIL timeline drives a font-size ramp (256 short ramps plus a discrete epoch class), turned into a number with `tan(atan2(...))`. This avoided the engine bugs of simpler clocks.
- Order: an offline BSP gives, for every face pair, the times their order can change. A schedule of paint slots switches which face each slot shows (`<use>` with discrete `href`). Grouping slots into chunks of 6 to 8 cut WebKit work.
- Lighting: fitted function of the rotated normal, folded so each face does one dot product.
- Atmosphere: base64 WebP cloud plates moving on their own SMIL clocks; phones get a lighter `<picture>` source.
- Cost: 12.35 MB before the bake-off. The winner (`hero_opt.py`) kept: integer coordinates in 1/1000 units with the scale folded into the matrix, dropped back-face opacity (the schedule already culls), dropped dead specular terms, short class names, cropped and lossy-alpha WebP. It dropped: `matrix3d` transforms (spikes on edge-on faces in Chrome), pruning short schedule states (missing plane parts), simplified lighting (color shift).

## Footer

- A trivision billboard: rows of triangular slats that turn 120 degrees in a wave, plus the plane towing a hand-lettered banner.
- Orthographic camera, so each slat face is one affine map: nested `animateTransform` of `translate`, `skewY` and `scale`, plus a discrete `visibility` animation when the face turns away. Exact 3D with plain SMIL, no CSS math.
- Text is converted to outlines (HarfBuzz shaping + fontTools), since an `<img>` SVG loads no font.
- Line art: bright silhouettes, dim creases, opaque plates in the background color, 45 degree hatching only for shadow.
- `footer-still` holds the plane, banner and clouds still: the page with the hero was too heavy with both moving.

## 2.5D instancing: a hand-made coin

- An earlier hand-made SVG (27 KB) faked a field of spinning coins without a mesh.
- One coin is built once in `<defs>` from layered circles and gradients. Its flip is faked: each layer has a `scaleY` keyframe track at eight angles (cos 45 degree steps), and the rim band grows as the face thins.
- About 90 `<use>` instances. Each instance sets only CSS variables (fall time, offset, drift, spin time, tilt) that feed shared `@keyframes`, with negative delays so the first frame is already full. Many coins cost almost no bytes.
- Cost is animated elements, not bytes: WebKit drew it at about 33 fps.
- Lesson: when the object is symmetric and never needs sorting, fake 3D with 2D transforms and reuse it. Use a mesh when objects overlap or need real light. `examples/coin-rain` is the mesh version: 9 coins in one `render()`.
