# Pixel art to SVG: Bad Apple!! frame-perfect

How the README's Bad Apple!! SVG was made: every one of the 6,573 frames, every pixel exact, in one SVG of 1,941,540 bytes. That number (the README title's 1,942 kb) is the file compressed with brotli -q 11. GitHub serves the file gzip instead: 2,677,055 bytes on the wire. Four optimizer agents worked on it in parallel (Dec 7, 2026), each on one track: compression, time, geometry, and radical SVG features. This page has what they tried, what won, what failed, and why.

File: [../examples/bad-apple/bad-apple-lossless.svg](../examples/bad-apple/bad-apple-lossless.svg).

## The target

- Source: the Bad Apple!! shadow-art PV, 512x384, H.264, 30 fps, 6,573 frames, 219.1 s.
- Reference: each frame decoded to 8-bit luma, then binarized at one threshold: luma >= 128 is white.
- Binarizing changes the picture. 2.6% of the source pixels are mid-gray, mostly anti-aliased edges. PSNR of binarized vs gray: 25.7 dB. 183 frames repeat the previous frame, 113 are all black, 65 all white.
- Frame-perfect means: rendered at 512x384, device scale 1, at time t in [i/30, (i+1)/30) the SVG shows binarized frame i, every pixel, every frame, no drift.
- Strict pixels: every rendered pixel must be exactly #000 or #fff, in Chromium, Firefox and WebKit. A gray edge pixel that lands on the right side of 128 does not count.
- Looping is optional, but a file that loops must be correct in the 2nd and 3rd period too.

## The baseline

A tracer turns each frame into exact pixel-edge contours of the black pixels on a white rect. Each loop is rectilinear: relative `m`, then alternating `h`/`v` numbers with no repeated letters, the last `v` and the `z` dropped (the fill closes the loop), `fill-rule="evenodd"`.

```
pixels           contour                      path text
. # # .          +--+                          m1 0h2v1h1v1h-3
. # # #          |  +--+
# # # #          +-----+   (the closing v is implied)
```

Three ways to switch frames (raw / gzip -9 / brotli -q 11, bytes):

| variant | raw | gzip | brotli | note |
|---|---:|---:|---:|---|
| A: one `<path>`, one discrete `<animate attributeName="d">` with 6,573 values | 17,768,304 | 2,364,754 | 1,968,563 | loops; Firefox plays it at ~10 fps |
| B: A with repeated frames merged via `keyTimes` | 17,801,801 | - | ~1.98 M | larger: brotli already makes repeats cheap |
| C: one path per frame, `<set attributeName="display">` for 1/30 s | 18,474,785 | 2,399,712 | 1,995,694 | smooth in all engines; one-shot |

The raw text is 17-18 MB, but it compresses about 9x. Every number below is brotli -q 11, because brotli is what a modern server sends. GitHub sends gzip (see "On GitHub").

## How much is there to save

Before optimizing, the agents measured the information in the binarized frames (conditional entropy of each pixel given already-coded pixels):

| context | bytes |
|---|---:|
| 10 causal pixels of the same frame | 2,176,726 |
| + 3x3 pixels of the previous frame | 1,756,170 |
| + 13 temporal pixels | 1,663,888 |

So a lossless coder of this kind cannot go far below about 1.66-1.76 MB. The baseline is at 1.97 MB, 1.23 bits per unit of contour. The original goal was 10x smaller. That is impossible lossless, and the reason is the source:

- H.264 makes edges jitter. Shapes move, but their binarized edges are not copies of the previous frame.
- Only 12% of the h/v segments of a frame are unchanged in the next frame.
- On average 808 pixels per frame flicker (previous frame == next frame != this frame).
- For each unit of contour, 2.3 pixels change per frame. A delta between frames has more contour than the frame itself.

## The four tracks

### Compression: text that brotli likes

Same pixels, different text.

- Path syntax: relative `h`/`v` is best. `l` instead of `h`/`v`: 2,089,652. Absolute `H`/`V`: 4,771,719. Absolute `M` at loop starts: 1,991,074. Shorter raw text often costs brotli more.
- Loop order and start points: baseline order is already near the best. Sorting by x/y anchor 1,964,051; by size or segment count up to +2%.
- Polarity: trace black loops or white loops (evenodd over a black rect), chosen per 120 frames by a trial brotli -q 7: 1,959,617. With x/y sorting as a second choice: 1,957,218.
- Frame switching: 313-frame looping chunks of `d` animations cost about 0.1% over one big animation. A self-restarting syncbase clock (`begin="0;a.end"`) saves `keyTimes`, but WebKit breaks it on loops (see Verification). Explicit `repeatCount` chunks: 1,958,187, loop-safe.
- Brotli window 24 instead of the default 22: -0.7%. Not counted: servers use the default.

Result: -0.5%. Brotli already finds almost all of the text-level redundancy.

### Time: reuse the previous frame

All measured as text + brotli before building SVG.

- Delta patches: write only the segments that changed. As a lower bound (not even a valid path) this is 2,226,656, 13% more than A.
- Persistent loops: 2,541 of 64,900 loops are copies of a loop of the previous frame. Free reuse saves 0.1%.
- Tiles held across frames (64x64): +31%. Cutting contours at tile edges costs more than the held tiles save, and holes remove brotli's own context.
- Block motion compensation: exactly predicted blocks rise only from 85% to 88%.
- Loop tracks (a loop followed across frames, written track by track): -1.3% before the element overhead, about equal to A after it.

Result: about 0%. At the exact-pixel level, brotli on A already takes what is static.

### Geometry: diagonal edges instead of staircases

With `shape-rendering="crispEdges"` a pixel is filled when its centre is inside the shape. So a staircase could become one diagonal line through the gaps between pixel centres.

- Firefox and WebKit sample the pixel centre. Chromium uses 4x MSAA (samples at 1/8-pixel offsets), even with crispEdges, so diagonal edges give gray pixels there. A threshold filter (`feComponentTransfer` with a discrete table) makes all three engines output pure 0/255.
- Vertices on the half-pixel grid make Chromium's MSAA samples land exactly on edges. Its tie rule depends on tessellation, so a fitter must avoid ties, not model them.
- Exact diagonal polygons (frames 1000-1299): raw text up to 2.3x smaller, brotli 7-13% larger. A polygon vertex costs about 9 bits and replaces about 7 contour units at 1.23 bits each. The vertices that remain are real corners and noise.
- Curves (cubic and quadratic Beziers) do not pay either: the outlines are polygons plus noise.

Result: the staircase wins.

### Radical: unusual SVG features

- Raster inside the SVG: bit-packed PNG/WebP frames decoded by filters are about 2x larger than contours. Lossy WebP plus a threshold needs quality 80 for 0 errors: +835%. AVIF: WebKit cannot decode it in an image.
- `stroke-dasharray` as run-length code: +99% (Hilbert order) to +207% (row order).
- Filters plus a correction layer: `feMorphology` opening +14.5%, 3x3 majority by `feConvolveMatrix` +151%.
- Centre-line strokes for thin features: +11.7%. Exact Bezier spans: +2% to +7%. Shifted component reuse and frame symmetries: under 0.2%.
- Exact in all three engines (useful later): `feMorphology`, `feConvolveMatrix` with a discrete transfer, `mix-blend-mode:difference`, integer-placed `<marker>`s, rectilinear strokes. Not exact across engines: `feTurbulence`, diagonal thick strokes, 8-bit transfer tables.

## What won: markers + XOR layer

The record is the baseline contours with two changes. Both keep the big silhouette path as one clean text stream that brotli predicts well.

```
<g style="isolation:isolate">
  white rect
  main path        black, evenodd      big loops        (most of the bytes)
  XOR path         white, difference   small loops (<= 128 corners)
  marker path      white, difference   1x1, 1x2, 2x1, 1x3 specks as markers
</g>
```

1. Small loops move to their own layer. A white fill with `mix-blend-mode:difference` over a black/white picture flips the pixels below it (white on black stays white, white on white turns black). So the layer is an exact XOR, and a small loop can be drawn there no matter if it is a black speck or a white hole. Splitting at 64 corners alone: 1,943,112.
2. The four most common specks (1x1, 1x2, 2x1, 1x3 pixels) become `<marker>`s. A speck costs `M x y h0` (the zero-length `h0` is needed: Chromium and WebKit draw no marker on a bare `M`). Unused chunk slots get `M-99-99`, off screen. A further ~1.6 KB.
3. Frames switch with 313-frame chunks, each an explicit `repeatCount="indefinite"` animation over the full 219.1 s, so the file loops.

Result: 18,176,518 raw / 2,388,124 gzip / 1,941,540 brotli, 1.4% under baseline A. 0 wrong pixels in all 6,573 frames in Chromium and in 204 sampled frames each in Firefox and WebKit, 0 impure pixels, no drift, loop ok. Playback: Chromium 239 fps, Firefox 57, WebKit 42.

The win is small. The first two tracks show why: the bytes are the contour noise of the source, and no SVG trick removes information.

## Verification

A Playwright script (Chromium via real Chrome, Firefox, WebKit) does this for each candidate:

- Seek: pause, `setCurrentTime((i + 0.5) / 30)`, screenshot 512x384 at device scale 1, compare with ref. Chromium all frames (about 35 s for the baseline), Firefox and WebKit 204 sampled frames. CSS animations are seeked too (`getAnimations()`, `currentTime`).
- Strict: count every pixel that is not exactly 0 or 255 as an error.
- Drift: 44 frames that differ from both neighbours, checked 2 ms after their start and 2 ms before their end.
- Loop: 16 frames (frame 0 and the last included), checked again in periods 2 and 3.
- Playback: rAF fps while playing, and live screenshots that must equal a frame near the reported time.

Engine bugs this found:

- WebKit syncbase loop bug: a self-restarting clock (`begin="0;a.end"`) passed the first period but showed a wrong frame 0 in periods 2 and 3 (all 196,608 pixels). It also looked order-dependent: one such file passed, two failed. So the 3-period check is required, and syncbase loops in WebKit count as unsafe.
- Firefox: `<g display="none">` with an animated `display` blanks chunks in periods 2 and 3. Use `visibility`.
- Event-driven timing (`repeatEvent`) does not replay past events on a seek in Firefox and WebKit.
- Chromium MSAA ties on edges, see Geometry.

## Lossless video for comparison

The same binarized frames, encoded lossless, decoded back, and checked: all 0 px wrong.

| format | bytes | x SVG record (brotli) |
|---|---:|---:|
| x264 qp 0, gray | 4,801,595 | 2.5 |
| x265 lossless | 6,040,680 | 3.1 |
| animated WebP lossless | 8,748,866 | 4.5 |
| VP9 lossless | 9,649,965 | 5.0 |
| 1-bit PNG frames in zip | 10,009,504 | 5.2 |
| APNG | 12,501,465 | 6.4 |
| FFV1 | 13,376,264 | 6.9 |
| GIF, 2 colours | 14,682,723 | 7.6 |
| AV1 lossless | 19,141,091 | 9.9 |
| context: raw 1-bit frames, xz -9e | 3,811,924 | 2.0 |

The SVG served with brotli is 2.5x smaller than the best lossless video. As gzip (GitHub) it is still 1.8x smaller. Uncompressed, it is 3.8x larger. Pitfalls: ffmpeg dithers by default when it converts gray to 1-bit or a palette (the first GIF and APNG were not lossless), and animated WebP merges repeated frames into longer ones.

## Side tracks: not lossless

- Band-exact: exact only where the source is clearly black (< 64) or white (>= 192); the gray edge band is free. Diagonal polygons inside that corridor, still pure 0/255: 1,182,066 bytes.
- Near-lossless: anti-aliased polygons of the gray iso-contour, about 1 px tolerance, judged by PSNR against the gray source and by lost features. Least-squares polygons plus morphing and moving shapes: 997,939 bytes at 25.96 dB, above the binarization's own 25.7 dB.
- Neither gets near 10x. Keyframe interpolation failed in both: the boundary moves 1-3 px per frame, not rigidly and not linearly, and its noise is as large as the tolerance.

## On GitHub

- The README `<img>` with a repo path goes to raw.githubusercontent.com (no camo). It sends gzip only (level 6, 2,677,055 bytes for this file), never brotli. No size limit was hit at 18 MB.
- An absolute URL goes through camo, which refuses images over about 5 MB uncompressed ("Content length exceeded") and sends them uncompressed. So an outside host with brotli does not help.
- `.svgz` does not work: raw.githubusercontent sends it without `Content-Encoding`, and no engine renders it.
- Checked on the rendered README (Dec 9, 2026), screenshots of the image compared with the reference frames: Chromium, WebKit and Safari 26.6 pixel-exact in every screenshot; Firefox pixel-exact too, but headless Firefox is slow to screenshot the full README page with all its animations.

## Credit

Bad Apple!! shadow-art PV by Anira (niconico sm8628149, 2009). Song: the Alstroemeria Records arrangement (vocal nomico) of ZUN's "Bad Apple!!" from the Touhou Project. The SVG here is a binarized re-encoding of the video frames, made as a technical demo.
