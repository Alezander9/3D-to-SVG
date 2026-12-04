# What GitHub lets an SVG do

A README image is an `<img>`. GitHub's Markdown sanitizer removes inline `<svg>`, `<script>`, `<style>` and event attributes from the README itself, so the animation must live inside an SVG file that the README points to.

```
README.md  -->  <img src="examples/x.svg">  or  <picture><source media=...><img ...></picture>
                     |
     relative path in the repo: served from raw.githubusercontent.com (private repos: a short-lived token URL)
     absolute external URL:     proxied through camo.githubusercontent.com
                     |
browser renders the SVG in "secure animated image" mode
```

## Works in an `<img>` SVG

- SMIL: `<animate>`, `<animateTransform>`, `<set>`, `calcMode="discrete|linear|spline"`, `keyTimes`, `repeatCount="indefinite"`, `begin` offsets (negative `begin` starts an animation mid-cycle).
- Animating `d` on a path when every value has the same command structure (same commands, same number of points). The browser interpolates each number.
- Animating `href` of a `<use>` with `calcMode="discrete"` (the Mainplane hero orders faces this way), as long as the referenced elements are not themselves SMIL-animated (see below).
- Jumps inside a linear animation: two equal consecutive `keyTimes` with different values (allowed by SMIL; clean in Chromium, Firefox and WebKit). A small gap instead (say 0.0003) morphs between the two values for a few ms, and a frame that lands there shows torn geometry. Used for paint-order slots here.
- CSS `@keyframes` and `animation` inside the SVG's own `<style>`, including per-element CSS variables in `style="--d:3s"` that feed `animation-duration` or `transform`.
- Registered custom properties (`@property`) and CSS trigonometry (`sin`, `cos`, `atan2`, `pow`, `sign`) in recent engines. Verified in a private README in Chrome 152, Firefox 155 and WebKit 26 (Sept 2026).
- `@media (prefers-reduced-motion: reduce)` inside the SVG: show a still pose there.
- `@media (prefers-color-scheme: dark)` inside the SVG follows the OS or browser, not the GitHub theme. For the GitHub theme use `<picture><source media="(prefers-color-scheme: dark)" srcset=...>` in the README, which GitHub honors.
- `<picture>` with `media="(max-width: 700px), (hover: none) and (pointer: coarse)"` to send phones a lighter file (the Mainplane README does this).
- Embedded raster as `data:image/webp;base64,...` (the hero's clouds).

## Fails or is unsafe

- Any script: `<script>`, `onload`, `javascript:` links. They do not run in `<img>`.
- Any external resource: web fonts, `<image href="https://...">`, `<use href="other.svg#id">`, CSS `@import`. An `<img>` SVG loads nothing. Convert text to paths (the footer uses HarfBuzz + fontTools outlines) or use system fonts only if the look may vary.
- Interaction: `:hover`, `:active`, clicks and links inside the SVG. The image is not interactive.
- `foreignObject` with HTML: unreliable in `<img>` across engines, and it can taint. Avoid.
- CSS `d: path(...)` as an animated property: WebKit did not render it (empty paths). Use SMIL `<animate attributeName="d">` instead.
- A `<use>` whose `href` switches (discrete animation) to a `<path>` whose `d` is SMIL-animated: WebKit draws the new target with its base `d`, not its animated value, so faces show at the wrong pose (seen in WebKit 26 via Playwright, Dec 2026; a static `href` was fine). Animate `d` on the slot paths themselves instead.
- Length / length division in `calc()` to turn a length clock into a number: Firefox rejected it, so geometry froze while other parts moved.
- `display:none` on an element that holds SMIL: Firefox stopped some of those animations, and hidden parts never came back. Hide with `visibility:hidden` or an empty path.
- Many inherited custom properties in WebKit: memory grew without bound (WebKit bug 312236). The hero's workaround: `direction:rtl` on the animated subtree.
- Expecting a background tab to animate: browsers pause image animations in hidden tabs. A screenshot from an automated background tab can show a frozen frame. Activate the tab or enable focus emulation before judging.
- Very large files: a 12 MB SVG loaded and played, but took about 3.5 s to first frame at 10 Mbps. There is no hard limit we hit, but every MB costs load time and every element costs frames.

## Engines differ

| Engine | Where | Notes from our tests |
| --- | --- | --- |
| Chromium (Chrome, Edge, Brave desktop) | most desktop readers | Schedules the next SVG image tick about 16.7 ms after the last finished, so fps is about `1000 / (16.7 + work ms)`. Draws thin seams between abutting antialiased faces. |
| Gecko (Firefox) | some desktop readers | Strictest about CSS math types. Check every CSS-math file here. |
| WebKit (Safari, every iOS browser) | phones | Re-applies every `href` animation every frame, even when unchanged. Group slots into chunks that switch together (hero: 495 slot animations to 64). Most sensitive to element count. |

## How to verify (required before you call an example done)

1. Open the SVG itself in headless Chrome. For SMIL, `document.documentElement.pauseAnimations(); setCurrentTime(t)` gives exact frames. For CSS animations, `document.getAnimations().forEach(a => { a.pause(); a.currentTime = t * 1000 })`.
2. Open an HTML page that shows it as `<img>` (not inline). Take two screenshots a second apart: they must differ, with no broken-image icon.
3. Repeat in Firefox and WebKit (Playwright ships both).
4. Push and open the README on github.com, logged in (the repo is private). Scroll the image into view, keep the tab active, take two screenshots a few seconds apart.

Script: [../scripts/check_img.mjs](../scripts/check_img.mjs).
