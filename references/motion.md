# Motion Design & Interactive Media

Choose only the requested output. Use the product's typography, colors, motion tokens and vocabulary. Keep one clock for scenes, captions, sound and export. Separate observed results from proposals. Use approved assets and a local path first. Check licensing, disclosure, data scope and explicit cost approval before any external work. A brief, file, plan or budget flag grants no authority. See the [local toolkit](motion-toolkit.md) for formats, commands and limitations.

## Direct movement

For a reusable look, write a short original style specification with palette roles, type scale, visual motif, composition grid, camera behavior, timing and one movement to avoid. Prototype a representative shot in code with editable content and timing parameters. Compare two short tests with the same content and one changed variable. Keep a still, the replayable source and a reduced-motion state. Verify the choice on a second aspect ratio and the longest label before making a batch.

For gestures, use [ui-stress](ui-stress.md) to test interruption, recapture and keyboard cancellation at several points in normal and reduced motion.

Start with the viewer, setting, decision and evidence the piece must show. Name the delivery surface, aspect ratio, duration, frame rate, language, audio policy and reduced alternative. For a product demo show the result early, demonstrate the gesture, reveal its consequence and leave a readable hold. Derive alternate cuts from this sequence. Hand off a beat sheet with time in/out, focal point, layer, trigger, move, voice, caption and exit state. Use [storyboard](video.md) when the story needs development.

- Give each beat one lead. Stage depth, whitespace, contrast and eye line before animating. Keep the viewer's anchor across match cuts. Cut on action or a meaningful change of thought. Use stillness for comparison and comprehension.
- Choose timing and spacing for the mass and intent. Slow in for a stop, anticipate a change of direction, follow an arc, stagger secondary motion and let it settle. Preserve scale and contact. A spring needs a reason, measured overshoot and an interruptible end. Match velocity when retargeting. Review at real speed, frame by frame and silently.
- Typeset the longest localized phrase first. Animate meaningful groups on a stable baseline, preserve shaping, reading order and contrast, and hold through the last spoken word. Use restrained sound cues for meaningful state changes. Check speech clarity, breaks and headroom with and without effects. Never encode essential information only in motion, hue or audio.
- Approve stills, a short animatic, then the complete sequence. Inspect continuity, clipped content, occlusion, motion comfort, rapid flashes, pacing, legibility on the smallest screen, first and last frames, reduced motion and a silent version. Record the exact render, observations, defects and unresolved checks. Match the product's [design system](design-system.md) and [accessibility requirements](accessibility.md).

## Animate in Figma

Resolve the exact file, page, frame, edit rights, connector capabilities and output. For an interaction read triggers, destinations, component states and overlays with get_interaction_context where available. Preserve matching layer names and hierarchy for Smart Animate. Exercise input, back, interruption, repeat and focus. A clickable flow needs its own interaction check.

For time-based Figma Motion inspect get_motion_context, existing styles, keyframes, active timeline, duration, layer IDs, pivot, static transforms and clipping. Use a selected top-level Design frame. Map named layers with `motion figma`. Resolve collisions and unsupported effects before touching the file. Keep existing authorship, variants and untouched layers. If authorized, work in a reversible copy or scoped selection via the host's Figma editing capability. Create missing artwork and editable layers from approved design sources. Apply only the reviewed tracks with the supported Motion API. Preserve IDs on updates. Avoid flattening the design. Re-read exact affected nodes and run `motion compare` on the normalized snapshot. Inspect the actual start, peak, end and a replay in Figma. Use `motion import` to translate compatible existing tracks into the mapped local scene. Compare representative frames in both environments.

For an authorized native movie check export_video support, target and quota, request MP4 once, observe completion and inspect the returned file. If access or capability is missing, deliver the local mapping and list the unverified steps. A local comparison cannot confirm a live edit or a native export.

## Build an interactive presentation

Use a self-contained HTML file for an offline talk, product walkthrough or portfolio. Keep semantic text and controls in the DOM. Place artwork in SVG or Canvas. Use the [local player](motion-toolkit.md) when its scene types fit. For custom work model idle, playing, paused, seeking, ended, interrupted and media-error states. Support explicit start, pause, restart, manual steps and free exploration. Preserve user choices when the tour resumes. Define whether moving between scenes resumes speech. Let the user disable captions, read a transcript and explore without sound. Never autoplay speech on load.

Test keyboard-only use, focus return from dialogs, range controls, touch, screen rotation, rapid navigation, backgrounding, blocked audio, end and replay. Respect [reduced motion](https://developer.mozilla.org/en-US/docs/Web/CSS/@media/prefers-reduced-motion) with readable still states. Provide text equivalents for meaningful visuals. Reopen the actual file offline without a server. Check external requests, hidden dependencies, missing fonts and clipping on narrow and wide screens. An interactive file and a linear recording have separate acceptance checks.

## Animate graphics in code

Separate style parameters from scene data. For example, show a growing order backlog as numbered tickets entering one lane while a slower service lane removes them. Drive the two counts from the actual series. Keep axis limits and time scale fixed across versions. Try both a sparse and a crowded frame, then replay each from a direct seek. Preserve numeric labels when movement is reduced. Reuse the specification and original code only with the appropriate rights.

Use CSS or the Web Animations API for interruptible UI transitions, SVG for crisp paths and type, Canvas for dense drawing. Select an approved existing GSAP timeline for complex sequencing if it reduces maintenance. Seek by absolute time. Separate layout reads from writes, reuse geometry, bound pixel density and pause offscreen loops. Profile frame times on the slowest supported device and inspect dropped frames.

For spatial work choose projected geometry for a simple solid, WebGL or Three.js for meshes, lighting, camera, occlusion and interaction. Establish units, field of view, camera path, origin, depth order, normals, contact shadows and asset budget. Use real geometry when silhouettes change. Check near/far clipping, back faces, context loss, memory cleanup and a static alternative when accelerated rendering fails. Keep assets local and licensed. Sample the same instant from different seek orders to expose simulation drift. Pin seeds or replay fixed simulation steps. Check both the moving sequence and the rest state.

## Synchronize narration

For multilingual lines or revised takes, use [voice](voice.md) to check localized cues, rights references and measured WAV duration. Listen again at affected cuts.

Prioritize approved recordings. Otherwise choose an authorized local or host speech synthesizer for the requested language, delivery and budget. Confirm pronunciation of product terms, names, numbers and abbreviations with the [glossary](localization.md). Audition a short line before generating all clips. Avoid voice imitation without consent. Do not send scripts, recordings or sample voices to a provider without authority.

Measure each recorded take. Use silence or adjust script and timing to leave breathing room. Preserve meaning when shortening copy. Fit reviewed per-cue PCM takes with `motion mix` or supply a full aligned WAV. Recompute scene boundaries, sound cues and captions after every timing edit. Run `motion captions` and check the SRT via [timeline](audience.md). Mark meaningful non-speech cues and speakers, check line breaks, reading speed and safe areas in the target locale. Duck authorized background sound under speech. Listen on headphones and a phone speaker, including the quietest line. Check lip or gesture alignment at the start, middle, final line, after seeking and after encoding. Duration alone cannot establish synchronization. Deliver a transcript and a silent path.

## Render and inspect delivery

Confirm target dimensions, aspect, color space, codec, fps, audio, captions, duration and whether looping or transparency matters. Estimate frames, storage, tool availability and cost before starting. Render a short sample. Use the [local renderer](motion-toolkit.md) for supported scenes. Capture integer frames in order from time zero, freeze fonts and viewport, hide transport controls, mux approved audio once and decode the actual output. For editable batches consider an already authorized Remotion template with props, validated assets, [frame-derived time](https://www.remotion.dev/docs/use-current-frame), stable seeds and a local renderer. Confirm license and service costs first. A batch needs checks per variant. Use the native Figma exporter for supported Motion frames only.

For target tolerances, byte identity and unknown measurements add [media-check](media-check.md). Check stream count, timestamps, duration, frame count, size, playback, clipping, compression of fine strokes, caption collisions, contrast, sound levels, first and final frames and intended loop seam. Review high-motion segments at full speed and scrub at cuts. Compare the result with the approved stills and speech. Keep sources, caption file, versioned settings, output hash and limitations. Separate local rendering, upload and publication. Never retry a potentially billed operation without reconciling the prior result.
