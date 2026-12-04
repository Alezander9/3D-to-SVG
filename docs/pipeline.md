# The pipeline: mesh to animated SVG

An animated 3D SVG is a list of flat polygons whose 2D shape, color and paint order change over time. Every step below turns 3D work into data the browser can replay without scripts.

```
 mesh (OBJ/PLY/procedural)
   |  1. clean + simplify      weld vertices, drop degenerate faces, decimate to a budget
   v
 triangles in model space
   |  2. motion                model matrix M(t): rotation, translation, per-part motion
   |  3. camera                orthographic (affine per face) or perspective (needs per-vertex data)
   v
 projected 2D triangles per sample time
   |  4. visibility            back-face cull, then paint order (painter sort or offline BSP)
   |  5. shading               flat color per face from its normal and a light (baked per sample or live in CSS)
   v
 per-frame data: (face id, 2D points, color, order) at K sample times
   |  6. encode                SMIL <animate>, CSS @keyframes, or live CSS math
   v
 one self-contained .svg     no script, no external file, no font
```

The README hero (`examples/bunny/bunny-hero.svg`) is this pipeline as a picture: pick triangles of the mesh, each one becomes its own keyframed path, and all of them together make the turning model.

## 1. Clean and simplify

- Weld duplicate vertices first (`np.unique(axis=0)`). Shared vertices keep shared edges identical after interpolation, so no cracks open.
- Decimate to a triangle budget with quadric simplification (`fast-simplification`, `open3d`, Blender's Decimate). See [optimization.md](optimization.md) for budgets.
- Hand-built low-poly models beat decimated scans. A box made of 12 triangles reads better than a 12-triangle scan.
- Keep parts as named groups (`o` in OBJ) when they move on their own (propeller, door) or need their own color.

## 2-3. Motion and camera

- Orthographic camera: every planar face maps to the screen by one 2D affine transform. This is the key fact behind every cheap technique here. Under an orthographic camera:
  - a face can be a fixed local path plus an animated `transform` (the Mainplane footer and hero do this);
  - linear interpolation of projected vertices between samples stays a valid triangle.
- Perspective camera: needed for fly-throughs. It is not affine per face, so store projected vertices per sample (the "keyframed vertices" encoding below) and clip faces at the near plane before projecting.
- Rotation sampled at K times and linearly interpolated cuts the corner of each vertex's arc. The error is the sagitta: `r * (1 - cos(step / 2))`, about `r * step^2 / 8`. For a radius of 200 px: 10 degree steps give 0.8 px, 15 degree steps give 1.7 px. 24 to 36 samples per full turn look smooth.

## Animated characters (skinned meshes)

A rigged character (glTF, FBX, Mixamo) moves by its skeleton, not by one model matrix. The SVG pipeline does not care: it needs only the world position of every vertex at each sample time. So bake the pose per sample, then run the usual steps. `examples/robot/build.py` does this for a CC0 robot (RobotExpressive by Quaternius) and its Dance clip.

```
 .glb: bind-pose mesh + skeleton + clips
   |  a. simplify in the bind pose        weld, drop tiny pieces, decimate each piece to a pixel tolerance; carry joints/weights
   |  b. pose at each sample time         adaptive_times(): K even samples, more where the motion is fast. Node TRS from the clip (lerp, quaternion nlerp), world matrices down the tree,
   |                                      rigid parts follow their bone, skinned vertices: v' = sum_k w_k * G[joint_k] @ IBM[joint_k] @ v
   v
 world vertices per sample  ->  render(verts, ...) as for any other motion (steps 3-6)
```

- `mesh2svg.Glb` reads .glb files: `g.prims` (bind-pose vertices, triangles, color, joints, weights per primitive), `g.anims` (clip lengths) and `g.pose(clip, t)`. It ignores morph targets. Convert FBX (Mixamo) to glTF first, for example with Blender or FBX2glTF.
- Topology must stay fixed: decimate once, in the bind pose, never per frame. A decimated vertex takes the joints and weights of the nearest original vertex. Normalize the weights: exporters leave sums up to 1.7 (three.js normalizes them too).
- Weld before you decimate. glTF splits vertices at hard edges, so an unwelded low-poly model is a pile of separate triangles, and decimation collapses them to nothing.
- Decimate each connected piece on its own and drop the tiny ones (rivets, bolts): one budget for the whole mesh lets big pieces eat small ones. Use a decimator that keeps open borders (`pyfqmr`, `preserve_border=True`): `fast-simplification` flattened the robot's open head shell into a plate.
- Decimate to a distance, not to a share of triangles. Keeping 20% of each piece turned the robot's thin rods, knee balls and feet into spikes and tore the top of the torso. `examples/robot/build.py` binary-searches the fewest triangles whose surface stays within 3 px (on screen) of the original, both ways. Convert pixels to the primitive's own units: the rig scales the robot by 100. Use `pyfqmr` with `aggressiveness=2` (and more iterations): at 7 it left 2.7 px errors even when it removed only a few triangles.
- Loop: a cycle clip (walk, run, dance) should end where it starts. If it does not (the robot's Dance ends 2% off), spread the gap over the loop: `pose(t) + (pose(0) - pose(duration)) * t / duration`.
- Samples: straight-line motion between samples cannot follow a turn. With 16 even samples the robot's head, which spins half a turn within 1/16 of the loop, went flat and its arms folded and shortened mid-swing. `adaptive_times(verts, cam, duration, size, base=16, tol=10)` keeps the 16 even samples and halves an interval while straight-line motion misses some vertex's true screen position by more than `tol` px at 1/4, 1/2 or 3/4 of it. The robot gets 34 samples, dense only around the head spin and the arm swings. 32 even samples cost more bytes and still squashed the head. Pass the list as `render(samples=...)`; the slots then carry keyTimes.
- Root motion: a clip that walks away moves the whole character. Subtract the root's horizontal translation for an in-place cycle, or move the camera with it.
- Parts hide each other (arms in front of the body, the head over the neck), so pass `occlude=True` to `render()`: a z-buffer per sample drops faces that win no pixel at that sample and both neighbours. It cut the robot's paint slots by about a fifth. The z-buffer interpolates depth across each face: one depth per face let the big head faces hide the eyes that sit on them.
- Pass `stable=True, prune=(0.5, 3)` to `render()` (every slot example here does): faces keep their slot while they show and keyframes that straight-line motion meets are dropped. The robot went from 178 to 99 KB gzip and from 34 to 68 fps in Firefox with the same frames; the other examples lost 19 to 29% gzip (optimization.md, learning 19).
- Parts that cut into each other (the eyes sunk into the head) defeat the plane tests of `order_faces`. For such a pair it now compares the two faces' depths at points where they overlap on screen (`_depth_vote`). Without that the head's band cut notches out of the eyes.
- Check a character against an independent renderer, not against itself. Render the original .glb with three.js (`GLTFLoader`, `AnimationMixer.setTime(t)`, an `OrthographicCamera` with the same rotation and pixel scale) next to the SVG paused at the same time (`svg.pauseAnimations(); svg.setCurrentTime(t)`), at the sample times and between them. Count the silhouette pixels that differ. This found all of the robot's faults; looking at the SVG alone did not. The undecimated mesh through `Glb.pose` matched three.js, so the skinning math was right and the faults were decimation, sampling and order.

## 4. Visibility

Two problems: which faces show (culling) and which one is in front (order).

- Back-face culling: drop faces whose normal points away from the camera. For a convex solid (cube, pyramid, octahedron) culling alone is exact: visible faces never overlap, so order does not matter.
- Painter's order for anything else: sort visible faces far to near at each sample. Per-face centroid depth is enough for small, well-shaped meshes. It fails for long faces that overlap (wings over fuselage). The Mainplane hero used an offline BSP tree with proved sign-change times to get exact order. Start with the centroid sort and inspect frames.
- Masks or clip paths for exact occlusion work but are very slow (see [optimization.md](optimization.md)). Do not use them per face.

## 5. Shading

- Flat shading per face: `color = base * (ambient + diffuse * max(0, n . L))`, with n the rotated normal and L a light direction in camera space. Add a little specular only if it reads.
- Baked shading: one fill value per sample, interpolated by the browser. Cheap and portable.
- Live shading: the hero computed lighting in CSS from animated custom properties (`@property`, `calc`). It needs no per-frame data but costs style work every frame, and needs modern CSS.

## 6. Encode

| Encoding | Data per face | Order changes | Browser floor | Use for |
| --- | --- | --- | --- | --- |
| Keyframed vertices: `<animate attributeName="d">` (linear) | K paths | paint-order slots: each slot is a `<path>` whose `d`/`color` keyframes jump (two equal keyTimes) where its face changes | all engines with SMIL | most examples here (`mesh2svg.py` mode `slots`) |
| Affine face transform: fixed local path + `animateTransform` (translate, rotate/skewY, scale nested) | K small transforms | same | all engines | orthographic, few faces, signs and boards (the Mainplane footer) |
| Flipbook: one `<g>` per frame, shown one at a time | K paths, no interpolation | free (each frame is pre-sorted) | all | very few faces, or motion that must be exact |
| Live CSS math: fixed local paths, `transform: matrix(calc(...))` from `@property` angles and `sin()`/`cos()` | constant | discrete schedule (SMIL) | Chrome 138+, Firefox 128+, Safari 16.4+ | long, smooth, non-looping motion (the Mainplane hero) |
| 2.5D instancing: one object in `<defs>`, many `<use>`, shared `@keyframes` with per-instance CSS variables | one object | none (layer order fixed) | all | particles, confetti |

Details and pitfalls of each are in [github.md](github.md). The scripts in [../scripts](../scripts) implement the first and third.
