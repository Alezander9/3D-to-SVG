<p align="center">Bad apple in 1,942 kb</p>

<p align="center"><img src="examples/bad-apple/bad-apple-lossless.svg" width="512" alt="Bad Apple!! shadow-art PV, all 6,573 frames, pixel-exact, as one SVG"></p>

Animated 3D models in SVG format. Infinite resolution, seamless looping, smaller file size.

<p align="center"><img src="examples/bunny/bunny-hero.svg" width="640" alt="How it works: pick triangles of the Stanford bunny; each one is animated on its own; all 150 of them make the turning bunny"></p>

<div align="center">
<table>
<tr>
<td align="center"><img src="examples/hoover-tower/hoover-tower.svg" width="300" alt="Hoover Tower fly-around"></td>
<td align="center"><img src="examples/plane/plane-roll.svg" width="300" alt="The Mainplane biplane doing a barrel roll"></td>
</tr>
<tr>
<td align="center"><img src="examples/torus/torus.svg" width="240" alt="Tumbling torus"></td>
<td align="center"><img src="examples/coin-rain/coin-rain.svg" width="300" alt="Coin rain"></td>
</tr>
<tr>
<td align="center"><img src="examples/robot/robot-dance.svg" width="300" alt="A low-poly robot dancing"></td>
<td align="center"><img src="examples/sampling/cube-8-flipbook.svg" width="140" alt="Cube, flipbook"> <img src="examples/sampling/cube-8-slots.svg" width="140" alt="Cube, keyframed"></td>
</tr>
</table>
</div>

<p align="center"><img src="examples/shapes/shapes.svg" width="480" alt="Cube, pyramid and octahedron"></p>

## How

A script samples the motion, culls back faces, sorts the rest in paint order, and writes each face as keyframed SVG paths (SMIL). The browser interpolates between samples. Details for coding agents start at [docs/README.md](docs/README.md). How the Bad Apple!! SVG above was made: [docs/pixel-art-to-svg.md](docs/pixel-art-to-svg.md).

Stanford bunny: Stanford 3D Scanning Repository, Stanford University Computer Graphics Laboratory. Robot: RobotExpressive by Tomás Laulhé (Quaternius), modified by Don McCurdy, CC0 1.0. Hoover Tower (a box model) and the Mainplane biplane are original models of this repo.

Code: MIT, see [LICENSE](LICENSE). The bunny and robot models keep their own terms above.
