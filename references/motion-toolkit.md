# Local motion toolkit

Use [Motion Design & Interactive Media](motion.md) for creative decisions. The following examples assume a trusted kit, the current directory as root and new output names. `loomix` stands for `python -I -B -X utf8 scripts/loomix.py`. When working elsewhere use the absolute trusted script path with `--root PROJECT` and copy only the requested example into that root. Choose an existing output directory. Keep private scripts, voices, frames and generated deliverables outside version control.

## Choose the deliverable

```
loomix route interactive-presentation narration-sync --read --input
loomix motion plan --input examples/motion.json --target presentation --available browser
loomix motion html --input examples/motion.json --output meridian.html
loomix motion html --input examples/graphics.json --output counterpoint.html
loomix motion html --input examples/spatial.json --output facets.html
```

Open any HTML directly. Meridian illustrates an analog watch face, Counterpoint uses editable vector shapes and Facets draws a rotating octahedron from geometry. They are original, silent examples. Press Play or Space, use Previous and Next, arrow keys, Home, End or the seek bar. Focused controls use normal keyboard behavior. Changing the accent overrides scene defaults for the session. Use CC for captions and the text button for a readable transcript. The tour pauses in the background. The system's reduced-motion preference holds a representative pose in each scene. Choose content whose held poses remain meaningful.

The agent selects relevant intents from the brief. The planner accepts `presentation`, `figma`, `prototype`, `2d`, `3d`, `narration`, `mp4` and `batch`. It detects the current OS or models a target via `--platform`. Repeat `--available` for capabilities verified in this session. Check `requires_confirmation` before acting. Recommendations never install, contact providers or approve spend. Local is the default. `--budget approved-service` allows modeling a separately authorized voice service or Remotion workflow. Before such work verify rights, local vs hosted execution, provider, permitted data, quota, estimated units × current price, retries, cap and stop condition. If any are unknown, continue locally. Browser APIs, GSAP, Three.js, Remotion and host voice generation are options for the agent to implement with available tools. The bundled player has no framework, account or external dependency.

Declare `--available figma-frame` only after inspecting the actual frame and its playback. A native movie fallback requires an approved service, a verified frame, read and export access, transferable manual tracks and no local audio or caption cues. A 3D or missing track needs separate mapping. The offline planner cannot verify connector rights.

## Use a single timeline

Schema 1 uses UTF-8 JSON, up to 1 MiB. No executable expressions, asset paths or markup are evaluated. Input and output paths use ordinary relative names with forward slashes. Avoid hidden folders, links and reserved names. Use a stationary local directory. A successful write creates a new file. The tool refuses to replace an existing one. In a project bound with `init`, choose an output folder that Git ignores, for example `out/`. Otherwise the new HTML counts as a web profile and the next `plan` asks for `adapt`.

| Field | Meaning |
|---|---|
| schema, title, lang | Integer 1, display name up to 48 characters and optional language tag such as en or uk-UA. Player controls are in English. |
| width, height, fps, duration_ms | Even pixels from 320 × 240 through 3840 × 3840, integer 5–60 fps, 1000–300000 ms. The product of seconds and fps must be integral. |
| scenes | 1–64 entries with unique id, increasing start_ms from zero, title up to 64 characters, body up to 160, visual of watch, graphics or solid and optional accent 0–2. The next start or total duration ends the scene. Give each at least one frame. |
| shapes | For graphics supply 1–64 circles (r), rectangles (width and height) or text (text and size). Specify kind, unique layer, center x and y on a 1000-unit square, fill as #RRGGBB or accent. Use integer coordinates 0–1000 and positive dimensions through 1000. Text accepts 40 characters. |
| tracks | Optional, up to 64 unique layer and property pairs. Each has 2–128 keys with increasing integer ms, numeric value and outgoing ease. The first and last values hold. |
| captions | Optional, up to 1500 ordered, nonoverlapping cues with integer start_ms, exclusive end_ms and single-line plain text up to 140 characters. Provide at least one frame per cue. |

IDs and layer names start with a lowercase ASCII letter followed by up to 31 lowercase letters, digits, hyphens or underscores. Use art for the stage, dial and marker for the watch, solid for the mesh and declared layer names for graphics. Track x and y are offsets from rest, positive right and down, up to 4096 units per axis. Stage offsets use logical project pixels scaled to fit. Inner layers use artwork units. Scale multiplies both axes (0.05–8), opacity is absolute (0–1) and rotation adds clockwise degrees (±3600). Use rotateY (±85 degrees) on the stage or solid only. The mesh has real faces, projection and lighting. The stage tilt is a planar transform. Curves are linear, smooth (0.42, 0, 0.58, 1) and out (0, 0, 0.58, 1). Check responsive layouts separately. Bounds validate the format, not visual quality.

## Add speech and captions

```
loomix motion mix --input examples/motion.json --clip first.wav --clip second.wav --clip third.wav --output voice.wav
loomix motion html --input examples/motion.json --audio voice.wav --output spoken.html
loomix motion captions --input examples/motion.json --output spoken.srt
loomix timeline --kind captions --duration 12 --input spoken.srt
```

Supply approved mono or stereo 16-bit PCM WAV at 8–48 kHz, up to 64 MiB each. Record the three caption lines or synthesize them with an authorized voice. Use one take per cue in order, all at identical rate and channel count. Mixing places each at its start, leaves silence in unused space and rejects overruns. A pre-aligned WAV may go directly to `--audio`. Its sample count must match the whole project. Narrated projects require captions. Check speech content, speaker, intelligibility and cue boundaries yourself. The browser follows the audio clock. Silent mode uses elapsed time. Embedded speech is recoverable by anyone with the HTML.

## Exchange editable animation

```
loomix motion figma --input examples/graphics.json --file-key DemoFile1 --node-id 1-2
loomix motion compare --input examples/graphics.json --file-key DemoFile1 --node-id 1-2 --observed readback.json
loomix motion import --input examples/graphics.json --file-key DemoFile1 --node-id 1-2 --observed readback.json --output revised.json
```

Use actual identifiers and a current, normalized snapshot. Only the host's authorized Figma connector can inspect or change the live design. The offline plan returns the [manual track fields](https://developers.figma.com/docs/plugins/api/properties/nodes-applymanualkeyframetrack/) for each named layer, scene ranges and a possible native export request. Apply the [Figma Motion](https://developers.figma.com/docs/plugins/api/Motion/) method in the guide. Match scale, resting position and pivot before applying offsets. Figma translations are in local pixels, rotation changes sign, scale becomes two keys per time and easing moves to the destination key. The plan covers tracks. Build artwork, scene copy, theme changes and sound separately. Prototype interactions require their own mapping.

Read back the selected top-level Design FRAME under PAGE or SECTION. Include fileKey, nodeId, type, parentType, width, height and layers. Collect exactly the requested descendants, validating parentage before assigning rootNodeId. Each layer needs a unique id and name, rootNodeId, one entry in timelines with the shared id and duration in seconds, empty animationStyles and its manualKeyframeTracks keyed by property name. Each track needs id, FLOAT baseValue and keyframes with native id, timelinePosition, typed value and easing. Preserve all relevant fields. Never manufacture readback from the plan. Snapshot limit is 16 MiB.

Compare requires matching tracks. Import takes new values and timings for mapped properties only, keeping the local artwork and story. It checks a round trip before writing. Resolve ambiguous names, other curves, incompatible timing, unequal scale axes, styles and extra tracks explicitly. A 3D rotation returns attention, code 1 and no native export request. Comparison and import fail closed on unsupported input. A match checks the supplied data only. Check static placement, live playback and exported frames separately.

## Render locally

```
loomix motion plan --input examples/motion.json --target mp4 --available browser --available playwright --available ffmpeg --audio voice.wav
loomix motion render --input examples/motion.json --audio voice.wav --ffmpeg /absolute/path/to/ffmpeg --browser /absolute/path/to/chromium --output tour.mp4
```

Use an isolated trusted Python environment with Playwright and a sandbox-capable Chromium. Omit `--browser` to use Playwright's installed Chromium. Select a trusted local FFmpeg with PNG, libx264, AAC, passthrough frame timestamps and framecrc. Use quoted absolute executable paths on Windows. No automatic downloads. Budget the render from frame count, resolution and a short pilot. The reference renderer is for modest local presentations. It draws each frame, including enabled captions, in an isolated browser context with external requests blocked. It captures from zero up to the last frame before the duration, encodes H.264 with optional AAC at 48 kHz, then decodes the movie and checks timestamps, size, streams and sample duration before publishing the new local file. It reports a SHA-256 digest. Pin fonts, browser and encoder for comparisons. A matching duration cannot establish visual fidelity. Review actual frames and audio.

If a command fails, inspect the schema, paths, timing and optional tools. Correct the input or select another output name. Preserve the original. A blocked renderer leaves the HTML, captions and local sources usable. In the source repository, run `python -I -B tests/motion_browser.py /absolute/path/to/chromium` with Playwright for the optional offline interaction checks.
