# Optimization: bytes and render cost

Two budgets matter for a README image. Load time comes from bytes (GitHub serves SVG gzip-compressed, so gzip size is the transfer size). Smoothness comes from render work per frame (elements, animations, style recalculation, raster area). A README with several animations pays for all of them on one page.

## Budgets that worked

| Asset | Faces | Raw | Gzip | Result |
| --- | ---: | ---: | ---: | --- |
| Icosahedron, live CSS math, cull only | 20 | 9 KB | 1.7 KB | 60 fps |
| Teapot, live CSS math, cull only | 128 | 38 KB | 8.7 KB | 60 fps (wrong overlaps: no order) |
| Teapot, live CSS math, masks for exact occlusion | 128 | 232 KB | 37 KB | 8 fps |
| CC0 biplane, masks | 668 | 3.6 MB | - | under 1 fps |
| CC0 biplane, offline BSP + 535 paint slots | 668 | 2.2 MB | 218 KB | smooth in 3 engines |
| Mainplane hero v2 (plane + WebP clouds), desktop | ~500 slots | 5.0 MB | 0.86 MB | ~42 fps, 1.1 s first frame at 10 Mbps |
| Mainplane footer (billboard, SMIL affine slats) | - | 0.82 MB | - | smooth; plane held still to save the page |
| Hand-made CSS instancing (one coin in `<defs>`, 90 `<use>`, CSS variables into shared keyframes) | ~10 shapes x 90 | 27 KB | 3.4 KB | smooth in Chromium and Firefox, WebKit ~33 fps |

This repo's examples (`mesh2svg.py` slots unless noted; Dec 2026). All slot files except plane-triangle and cube-8 use `render(stable=True, prune=(0.5, 3))` (learning 19):

| Example | Triangles | Samples | Raw | Gzip | Slots / animations |
| --- | ---: | ---: | ---: | ---: | ---: |
| shapes (cube, pyramid, octahedron) | 26 | 36 | 26 KB | 3.6 KB | 22 / 42 |
| plane-triangle | 1 | 24 | 1 KB | 0.7 KB | 1 / 2 |
| plane-roll (Mainplane biplane) | 382 | 24 | 412 KB | 67 KB | 454 / 906 |
| bunny (Stanford) | 150 | 32 | 151 KB | 32 KB | 136 / 272 |
| torus | 144 | 30 | 164 KB | 31 KB | 163 / 311 |
| hoover-tower (perspective) | 340 | 32 | 386 KB | 66 KB | 391 / 701 |
| cube-8 flipbook / slots | 12 | 8 | 4 / 6 KB | 0.7 / 0.9 KB | - |
| coin-rain (9 coins, 52 triangles each) | 468 | 24 | 471 KB | 54 KB | 353 / 706 |
| robot-dance (skinned glTF character, Dance clip) | 946 | 34 (adaptive) | 577 KB | 99 KB | 679 / 1,265 |
| bunny-hero (README hero: static mesh + 3 animated rows) | 150 | 32 | 166 KB | 35 KB | - / 276 |

Targets: each example under about 100 KB gzip and under about 1,000 animated elements; the README page under about 400 KB gzip. The README is at about 357 KB: the robot was 79 KB but looked broken (learning 18), 178 KB when fixed, and 99 KB with stable slots and pruned keyframes (learning 19); the page was 442 KB until the other examples took the same two options. Raw size above 500 KB is a sign to cut triangles or samples. Most bytes of a slot file are the jumps where a slot changes face: a solid that turns fully (plane, torus) changes almost every slot at every sample, so its bytes grow with slots x samples x 2.

## Learnings

1. Triangle count is the first lever. Size and render cost grow with faces times samples. Low-poly by design reads better than a dense mesh at README size: at 480 px wide a face under about 4 px is invisible.
2. Never use masks or clip paths per face for occlusion. Per-face masks made the 128-triangle teapot 7x slower than culling alone. Exact order belongs in offline data.
3. Cull before you encode. A face that is back-facing for a whole sample interval needs no data for that interval. Convex objects need no order at all.
4. Precision: write integer coordinates. Scale the viewBox so one unit is about half a pixel (for example `viewBox="0 0 960 640"` displayed at 480 px), then round. Never write 6 decimals. Shortest path form: drop the space before a minus, use relative or H/V commands when shorter (hero_opt.py `shortest_polygon`).
5. Repetition gzips well. Same command structure, same attribute order, same class names on every face: gzip finds the repeats. Measure gzip, not only raw.
6. Fewer, longer animations beat many short ones. Each SMIL or CSS animation costs per-frame work even when its value does not change (WebKit `href` animations especially). Merge runs of slots that switch together (hero chunking: 495 animations to 64).
7. Sample count: 24 to 36 samples per full turn with linear interpolation. More samples cost bytes linearly and buy little. Discrete flipbooks need 12 to 24 fps of samples to read as motion and look steppy anyway.
8. Seams: two antialiased faces that share an edge let the background show through as a hairline. Fix with a stroke of the same color, width about 0.5 px, `stroke-linejoin:round`. The hero used a tiny overlap stroke (0.34 px maximum outline growth).
9. Live CSS math shifts cost from bytes to style work. The hero's per-face `transform: matrix(calc(...))` saved megabytes but each face recalculates every frame. Fold shared math into one place: compute light and rotation once on the root, so each face needs one dot product (hero "folded lighting"). Drop terms that never matter (specular that never reaches half a color level).
10. Raster layers: crop rows that motion never shows, re-encode WebP with lossy alpha. This took the hero from 3.71 MB to 0.86 MB gzip with the same frames.
11. Measure, do not guess. Chrome rAF gaps on a page with only the `<img>` give a rough fps. A frame diff at many times (hero audit: 458 times, every 0.1 s through the roll) catches artifacts that a few spot checks miss. Every optimization of the hero that failed did so at times the spot checks did not sample.
12. Faces that turn toward or away from the camera within one sample interval: draw them, under everything else, for the whole interval. Otherwise they are missing until the next sample and low sample counts show holes (`mesh2svg.py` does this; it cost about 7% bytes on the plane and 40% on the torus).
13. Order arriving faces where they face the camera (at the next sample), leaving faces at the current one. At the current sample an arriving wall and the window strip on it are both back-facing, so the window sorted under its wall and popped in one sample late (Hoover Tower).
14. Many small objects (coin rain): put them all in one `render()` with one `verts(t)`, so they share slots and paint order. To wrap a falling object to the top, give it zero size for two samples off screen: a zero-area face is culled, so nothing is drawn while it jumps. Without that, the interpolation draws it streaking across the frame.
15. Fixed-order 2.5D instancing (one object in `<defs>`, many `<use>` with CSS variables into shared `@keyframes`) is the cheapest in bytes (27 KB for 90 coins) but its cost is animated elements: WebKit ran about 33 fps with 90 instances x 10 animated parts. It fits symmetric objects that never need sorting; a mesh render handles real overlap and lighting.
16. Characters: most of the triangles of a game model are small parts (the robot: 550 of 3,385 were rivets). Drop pieces below a size share before decimating; then decimate each piece to a screen-space distance (3 px here), not to a share of its triangles. Hidden faces are the next cut: `occlude=True` dropped about a fifth of the robot's slots. Details in [pipeline.md](pipeline.md#animated-characters-skinned-meshes).
17. Static poster: `prefers-reduced-motion` and unsupported browsers should get a complete still frame, never half a mesh.
18. Fast turns need samples where they happen, not everywhere. The robot at 16 even samples looked broken between samples: its head spins half a turn in 1/16 of the loop and went flat, its arms folded. `adaptive_times` adds samples only where straight-line motion misses by more than a tolerance (34 samples at 10 px). Cost: 79 KB to 178 KB gzip, together with the better decimation (760 to 946 triangles). Measured against a three.js render of the original model, the differing silhouette pixels between samples fell from 3,763 to 1,478 on average and from 8,081 to 2,361 at worst. Tolerances: 6 px cost 203 KB for little gain, 4 px decimation saved 30 KB but made the joints pointy. Frame cost: headless Firefox drew the robot at about 35 fps, down from 121 (Chrome 233, WebKit 111; the other examples 119-157 in Firefox). Firefox's cost follows the count of animated values, and most of the robot's were the doubled keyframes where a slot changes face. Learning 19 fixes that.
19. Keep a face in one slot while it shows (`render(stable=True)`), then prune keyframes (`prune=(px, levels)`). With one slot per paint rank, a face moves to another slot whenever a face below it appears or leaves, so the robot's slots changed face at almost every sample: 63 values per slot, nearly all of them jumps. `stable` gives the faces one far-to-near rank for the whole loop (their mean place in the depth orders) and lets every sample's order break its free ties by it, so neighbouring orders agree. It merges the orders along their longest common subsequence and packs each face's run of samples into the lowest free slot above every face painted before it whose screen box over the interval touches its own. Faces that cannot meet need no order. Then most slots hold one face, and `_keep` drops each keyframe that straight-line interpolation between its kept neighbours meets within 0.5 px and 3 color levels (an empty slot keeps its color, so hiding a face needs no color keyframes). Cycles in the overlap graph must still be broken by depth, not by the rank: breaking them by rank drew the head's band under a shoulder.

    | Robot, Dance (946 triangles, 34 samples) | Gzip | Firefox fps | Silhouette XOR vs three.js, mean / worst (64 times between samples) |
    | --- | ---: | ---: | ---: |
    | cb2e144: one slot per paint rank | 178 KB | 34 | 1,479 / 2,361 |
    | stable slots | 109 KB | 35 | 1,479 / 2,361 |
    | stable slots, prune 0.5 px, 3 levels (kept) | 99 KB | 68 | 1,478 / 2,361 |
    | stable slots, prune 0.75 px, 4 levels | 98 KB | 68 | 1,478 / 2,363 |
    | stable slots, pairs ordered also by their overlap at the next sample | 113 KB | - | 1,478 / 2,361 |

    The geometry and samples are those of cb2e144, so the look is the same; frames differ from it only at edges (pruning) and where two faces need no order. Stable slots alone cost Firefox as much as before: 679 slots instead of 475, with fewer values each. Pruning halves the values, and Firefox's frame rate doubles. Chrome 236 fps, WebKit 107.

    The other slot examples took the same two options after a frame-by-frame check: their previous build and a z-buffer render of the same geometry, 5 times per sample interval, in Chromium, Firefox and WebKit. No new pops, holes, paint-order errors or loop seams; frames differ from the previous build only at edges. Firefox fps: headless, `<img>` only, two runs; 240 is its frame cap.

    | Example | Gzip before | Gzip after | Firefox fps before | Firefox fps after |
    | --- | ---: | ---: | ---: | ---: |
    | shapes | 4.9 KB | 3.6 KB | 240 | 240 |
    | plane-roll | 82.4 KB | 66.9 KB | 160 | 157-160 |
    | bunny | 44.1 KB | 32.5 KB | 240 | 240 |
    | bunny-hero | 46.7 KB | 35.2 KB | 240 | 240 |
    | torus | 41.2 KB | 30.7 KB | 240 | 240 |
    | hoover-tower | 89.7 KB | 66.0 KB | 153-160 | 156-184 |
    | coin-rain | 76.2 KB | 53.8 KB | 112-137 | 149-159 |

    Two fixes came out of these checks. (a) Pruning can leave a slot with exactly samples + 1 keyframes that include a jump; the writer took that count to mean even times and left out keyTimes, so the 8-sample cube drew faces in the wrong places. keyTimes are now left out only when the kept times are the even ones. (b) With `stable`, a pair that does not overlap at a sample keeps its rank order. A perspective camera that swoops close brings such pairs into overlap within one interval: the Hoover Tower wing's far roof edge drew over its near roof. For a perspective camera, `render()` now also plane-tests pairs that overlap at the next sample, and adds those orders only where they make no cycle (adding them all drew wall faces over window strips). Arriving window strips under their wall: 0. For the orthographic examples it fixed nothing and cost 2 to 14% bytes, so it is off for them. Not switched: plane-triangle (one face; 0.65 to 0.70 KB) and cube-8-slots (0.93 KB either way; it stays the plain counterpart of the flipbook).
