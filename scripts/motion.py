"""Author a local presentation, time the captions or prepare an editable motion handoff."""

import base64
from io import BytesIO
import html as markup
import os
from pathlib import Path
import platform
import re
import struct
import tempfile
import wave

import workspace as ws
from workspace import need

PROPERTIES = {"opacity": (0, 1), "scale": (.05, 8), "rotation": (-3600, 3600),
              "x": (-4096, 4096), "y": (-4096, 4096), "rotateY": (-85, 85)}
TARGETS = ("presentation", "figma", "prototype", "mp4", "batch", "2d", "3d", "narration")
TOOLS = ("browser", "figma-read", "figma-write", "figma-export", "figma-frame", "playwright",
         "ffmpeg", "remotion", "gsap", "webgl", "three", "local-voice", "host-voice")
LIMIT = 1024 * 1024


def register(sub):
    p = sub.add_parser("motion", allow_abbrev=False, help="Plan, author or render interactive media")
    p.add_argument("operation", choices=("plan", "html", "captions", "figma", "compare", "import", "mix", "render"))
    p.add_argument("--input", required=True, help="Local motion project JSON")
    p.add_argument("--output", help="New relative .html, .srt, .wav, .json or .mp4 path")
    p.add_argument("--clip", action="append", default=[], help="One speech WAV per caption, in order")
    p.add_argument("--audio", help="Reviewed local PCM WAV matching the timeline")
    p.add_argument("--target", choices=TARGETS, help="Plan a deliverable")
    p.add_argument("--available", action="append", default=[], choices=TOOLS,
                   help="Repeat for each confirmed capability")
    p.add_argument("--platform", choices=("Windows", "Darwin", "Linux", "Android", "iOS", "other"))
    p.add_argument("--budget", choices=("local", "approved-service"))
    p.add_argument("--file-key")
    p.add_argument("--node-id")
    p.add_argument("--observed", help="Readback JSON from the selected Figma frame")
    p.add_argument("--browser", help="Trusted absolute Chromium executable")
    p.add_argument("--ffmpeg", help="Trusted absolute FFmpeg executable")


def fields(item, required, extra=""):
    need(type(item) is dict and set(required.split()) <= item.keys() <= set((required+" "+extra).split()),
         "Check required and unknown fields")


def number(value, low, high, integer=True):
    need((type(value) is int or (not integer and type(value) is float)) and low <= value <= high,
         "Invalid number or range")
    return value


def label(text, limit):
    need(type(text) is str and 0 < len(text) <= limit and text.strip() and
         all(ch.isprintable() or ch in "\u200c\u200d" for ch in text), "Check label")
    return text


def series(items, minimum, maximum):
    need(type(items) is list and minimum <= len(items) <= maximum, "Invalid list size")
    return items


def identifier(name):
    need(re.fullmatch("[a-z][a-z0-9_-]{0,31}", name), "Invalid identifier")
    return name


def validate(project):
    fields(project, "schema title width height fps duration_ms scenes", "lang tracks captions shapes")
    number(project["schema"], 1, 1)
    label(project["title"], 48)
    need(re.fullmatch("[a-zA-Z]{2,8}(?:-[a-zA-Z0-9]{1,8})*", project.get("lang", "en")), "Check language")
    width = number(project["width"], 320, 3840)
    height = number(project["height"], 240, 3840)
    fps = number(project["fps"], 5, 60)
    end = number(project["duration_ms"], 1000, 300000)
    need(not (width % 2 or height % 2 or end * fps % 1000), "Use even dimensions and whole frames")
    ids, visuals = set(), set()
    start = -1
    for scene in series(project["scenes"], 1, 64):
        fields(scene, "id start_ms title body visual", "accent")
        number(scene.get("accent", 0), 0, 2)
        name = identifier(scene["id"])
        need(name not in ids and scene["visual"] in ("watch", "graphics", "solid"), "Check scene identity")
        ids.add(name)
        visuals.add(scene["visual"])
        label(scene["title"], 64)
        label(scene["body"], 160)
        start = number(scene["start_ms"], start + 1, end - 1)
        need(len(ids) > 1 or start == 0, "Start at zero")
        need((start * fps + 999) // 1000 < end * fps // 1000, "No display frame")
    times = [s["start_ms"] for s in project["scenes"]] + [end]
    need(all((b-a)*fps >= 1000 for a, b in zip(times, times[1:])), "A scene needs a full frame")
    layers = {"art"}
    if "watch" in visuals:
        layers.update(("dial", "marker"))
    if "solid" in visuals:
        layers.add("solid")
    shapes = series(project.get("shapes", []), 0, 64)
    need(bool(shapes) == ("graphics" in visuals), "Supply shapes for graphics only")
    for shape in shapes:
        dims = {"circle": "r", "rect": "width height", "text": "text size"}.get(shape["kind"])
        need(dims, "Unsupported shape")
        fields(shape, "layer kind x y fill " + dims)
        layer = identifier(shape["layer"])
        need(layer not in layers | {"dial", "marker", "solid"}, "Duplicate or reserved layer")
        layers.add(layer)
        need(re.fullmatch("#[a-fA-F0-9]{6}|accent", shape["fill"]), "Use hex or accent")
        for dim in ("x", "y"):
            number(shape[dim], 0, 1000)
        for dim in dims.split():
            if dim == "text":
                label(shape[dim], 40)
            else:
                number(shape[dim], 1, 1000)
    pairs = set()
    for track in series(project.get("tracks", []), 0, 64):
        fields(track, "layer property keys")
        pair = track["layer"], track["property"]
        need(pair[0] in layers and pair[1] in PROPERTIES and pair not in pairs, "Check track and layer")
        need(pair[1] != "rotateY" or pair[0] in ("solid", "art"), "Use depth on a solid or stage")
        pairs.add(pair)
        prev = -1
        for key in series(track["keys"], 2, 128):
            fields(key, "ms value ease")
            prev = number(key["ms"], prev + 1, end)
            number(key["value"], *PROPERTIES[pair[1]], integer=False)
            need(key["ease"] in ("linear", "smooth", "out"), "Check easing")
    last = 0
    for cue in series(project.get("captions", []), 0, 1500):
        fields(cue, "start_ms end_ms text")
        start = number(cue["start_ms"], last, end - 1)
        last = number(cue["end_ms"], start + 1, end)
        need((last-start)*fps >= 1000, "A caption needs a full frame")
        label(cue["text"], 140)
        need("<" not in cue["text"] and ">" not in cue["text"], "Use plain captions")
    return project


def _path(root, name):
    for part in name.split("/"):
        need(not part.startswith(".") and not part.endswith((" ", ".")) and
             not re.fullmatch(r"(?:con|prn|aux|nul|conin\$|conout\$|(?:com|lpt)[0-9¹²³])",
                              part.split(".")[0].rstrip(), re.I) and
             not re.search(r'[\x00-\x1f~"*?<>|]', part),
             "Use a visible portable path")
    return ws.safe(root, name)


def _load(root, name, size, binary=False):
    with _path(root, name).open("rb") as stream:
        data = stream.read(size + 1)
    need(len(data) <= size, "File too large")
    return data if binary else ws.parse(data.decode("utf-8-sig"))


def _pcm(data, maximum):
    # wave rounds bits to whole bytes and silently discards a partial final frame.
    need(len(data) >= 44 and data[:4] == b"RIFF" and data[8:12] == b"WAVE"
         and int.from_bytes(data[4:8], "little") == len(data)-8, "Check RIFF size")
    offset, rate, pcm = 12, None, None
    for _ in range(1024):
        if offset == len(data):
            break
        need(offset + 8 <= len(data), "Incomplete WAV chunk")
        kind, size = struct.unpack_from("<4sI", data, offset)
        start = offset + 8
        offset = start + size + size % 2
        need(offset <= len(data), "Truncated WAV")
        if kind == b"fmt ":
            need(rate is None and (size == 16 or size == 18 and data[start+16:start+18] == bytes(2)),
                 "Supply one PCM format")
            code, channels, rate, speed, align, bits = struct.unpack_from("<HHIIHH", data, start)
            need(code == 1 and bits == 16 and channels in (1, 2) and 8000 <= rate <= 48000
                 and align == channels*2 and speed == rate*align, "Supply aligned 16-bit PCM")
        elif kind == b"data":
            need(rate and pcm is None and size % align == 0 and 0 < size*1000 <= maximum*speed,
                 "Supply one complete PCM stream")
            pcm = data[start:start+size]
    need(offset == len(data) and pcm is not None, "Check WAV chunks")
    return rate, channels, pcm


def _wav(rate, channels, pcm):
    out = BytesIO()
    with wave.open(out, "wb") as dst:
        dst.setparams((channels, 2, rate, 0, "NONE", "not compressed"))
        dst.writeframes(pcm)
    return out.getvalue()


def narration(data, project):
    """Keep only the measured PCM samples. Strip external metadata and extra chunks."""
    need(project.get("captions"), "Narration needs timed captions")
    rate, channels, pcm = _pcm(data, project["duration_ms"])
    need(len(pcm)*1000 == project["duration_ms"]*rate*channels*2, "Check audio duration")
    return _wav(rate, channels, pcm)


def mix(project, clips):
    cues = project.get("captions", [])
    need(cues, "Supply captions")
    track = None
    for cue in cues:
        data = next(clips, None)
        need(data, "Missing clip")
        hz, ch, samples = _pcm(data, cue["end_ms"] - cue["start_ms"])
        if track is None:
            rate, channels = hz, ch
            count, partial = divmod(rate * project["duration_ms"], 1000)
            need(not partial, "Choose a sample-aligned duration")
            track = bytearray(count * channels * 2)
        need((rate, channels) == (hz, ch), "Match clip formats")
        offset = (cue["start_ms"] * rate // 1000) * channels * 2
        need(offset + len(samples) <= len(track), "Clip outside timeline")
        track[offset:offset + len(samples)] = samples
    need(next(clips, None) is None, "Extra clip")
    return _wav(rate, channels, track)


def srt(project):
    def stamp(ms):
        s, ms = divmod(ms, 1000)
        m, s = divmod(s, 60)
        h, m = divmod(m, 60)
        return f"{h:02}:{m:02}:{s:02},{ms:03}"

    need(project.get("captions"), "No captions")
    return "\n".join(f'{i}\n{stamp(c["start_ms"])} --> {stamp(c["end_ms"])}\n{c["text"]}\n'
                     for i, c in enumerate(project["captions"], 1))


def html(project, audio=None):
    folder = Path(__file__).parent
    css = (folder / "motion_player.css").read_text("utf8")
    js = (folder / "motion_player.js").read_text("utf8")
    data = ws.raw(project).decode("utf8").replace("<", r"\u003c").replace(">", r"\u003e").replace("&", r"\u0026")
    sound = "" if audio is None else '<audio preload="auto" src="data:audio/wav;base64,' + base64.b64encode(audio).decode() + '"></audio>'
    return f"""<!doctype html>
<html lang="{project.get('lang','en')}"><head><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; media-src data:; base-uri 'none'; form-action 'none'">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{markup.escape(project["title"])}</title><style>{css}</style></head>
<body><main>
<header><span id="brand" dir="auto"></span><span id="chapter"></span></header>
<section><article><small></small><h1 dir="auto"></h1><p dir="auto"></p></article>
<div id="stage" aria-hidden="true"><div id="art"><canvas id="watch" width="1200" height="1200"></canvas>
<svg viewBox="0 0 1000 1000" id="graphics"></svg></div></div></section>
<div id="caption" dir="auto"></div>
<nav aria-label="Presentation">
<button id="play" aria-label="Play"></button>
<button id="previous" aria-label="Previous scene"></button>
<button id="next" aria-label="Next scene"></button>
<output id="clock" aria-live="off"></output><input id="seek" type="range" min="0" step="1" value="0" aria-label="Seek">
<button id="cc" aria-label="Captions">CC</button>
<button id="color" aria-label="Change accent color"></button>
<button id="text" aria-label="Transcript"></button>
</nav><div id="notice" role="status"></div>
<dialog aria-label="Transcript"><button id="close">Close</button></dialog>
</main>{sound}<script type="application/json" id="project">{data}</script><script>{js}</script></body></html>"""


def plan(project, args, audio):
    target = args.target or "presentation"
    available = set(args.available)
    host = args.platform or platform.system()
    desktop = host in ("Windows", "Linux", "Darwin")
    approved = args.budget == "approved-service"
    tech, needed = {
        "presentation": ("offline HTML + JS", {"browser"}),
        "prototype": ("Figma interactions / Smart Animate", {"figma-read", "figma-write"}),
        "figma": ("Figma Motion", {"figma-read", "figma-write"}),
        "2d": ("SVG / Canvas + Web Animations", {"browser"}),
        "3d": ("Three.js" if "three" in available else "WebGL", {"browser", "webgl"}),
        "narration": ("local PCM + SRT", set() if audio else {"local-voice"}),
        "mp4": ("offline frame capture", {"playwright", "browser", "ffmpeg"}),
        "batch": ("offline frame capture", {"playwright", "browser", "ffmpeg"}),
    }[target]
    if target == "3d" and any(s["visual"] == "solid" for s in project["scenes"]):
        tech, needed = "projected mesh on Canvas", {"browser"}
    if target == "2d" and "gsap" in available:
        tech = "SVG / Canvas + GSAP"
    if target == "batch" and "remotion" in available and approved:
        tech, needed = "Remotion template", {"remotion", "browser", "ffmpeg"}
    if target == "narration" and not audio and approved and "host-voice" in available and "local-voice" not in available:
        tech, needed = "approved voice service to PCM + SRT", {"host-voice"}
    if target == "narration" and not project.get("captions"):
        needed.add("timed-captions")
    native = {"figma-read", "figma-export", "figma-frame"}
    compatible = project.get("tracks") and all(t["property"] != "rotateY" for t in project["tracks"])
    if target in ("figma", "prototype") and not approved:
        needed.add("host-authorization")
    if target == "figma" and not compatible:
        needed.add("manual-3d-mapping" if project.get("tracks") else "explicit-tracks")
    if (target == "mp4" and approved and compatible and native <= available and
            not audio and not project.get("captions") and (not needed <= available or not desktop)):
        tech, needed = "existing Figma Motion frame to MP4", native
    if target in ("batch", "mp4") and "ffmpeg" in needed and not desktop:
        needed.add("supported-desktop")
    return dict(target=target, platform=host, approach=tech, requires_confirmation=sorted(needed - available),
                routes={"presentation": ["interactive-presentation"], "figma": ["figma-motion"],
                        "prototype": ["figma-motion"], "2d": ["motion-graphics"], "3d": ["motion-graphics"],
                        "mp4": ["figma-motion", "video-render"] if needed == native else ["video-render"],
                        "batch": ["video-render"], "narration": ["narration-sync"]}[target],
                budget=args.budget or "local", launches_services=False, authorizes_spend=False,
                narration=bool(audio), captions=len(project.get("captions", [])),
                frames=project["duration_ms"] * project["fps"] // 1000,
                duration_ms=project["duration_ms"], scenes=len(project["scenes"]),
                checks=["frame boundaries", "legibility", "reduced motion", "offline playback"] +
                       (["speech alignment", "caption fidelity"] if audio else []))


def _write(path, data):
    # Publish only a complete new file. A racing destination must never be replaced.
    parent = path.parent.stat()
    f = tempfile.NamedTemporaryFile(dir=path.parent, delete=False)
    tmp = Path(f.name)
    try:
        with f:
            f.write(data if isinstance(data, bytes) else data.encode("utf8"))
        need(os.path.samestat(parent, path.parent.stat()), "Output directory changed")
        if os.name == "nt":
            os.rename(tmp, path)
        else:
            os.link(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


def command(root, a):
    op = a.operation
    for key, allowed in (("audio", {"plan", "html", "render"}), ("observed", {"compare", "import"}),
                         ("clip", {"mix"}), ("ffmpeg browser", {"render"}),
                         ("file_key node_id", {"figma", "compare", "import"}),
                         ("output", {"html", "captions", "render", "mix", "import"}),
                         ("target available platform budget", {"plan"})):
        need(op in allowed or not any(getattr(a, k) for k in key.split()), "Unexpected option")
    project = validate(_load(root, a.input, LIMIT))
    audio = narration(_load(root, a.audio, 64*LIMIT, True), project) if a.audio else None
    if op == "plan":
        return plan(project, a, audio)
    if op in ("figma", "compare"):
        import motion_figma
        need(a.file_key and a.node_id, "Select frame")
        expected = motion_figma.plan(project, a.file_key, a.node_id)
        if op == "compare":
            need(a.observed, "Supply readback")
            return motion_figma.compare(expected, _load(root, a.observed, 16*LIMIT))
        return expected
    need(a.output and a.output.endswith({"render": ".mp4", "html": ".html", "captions": ".srt",
                                         "mix": ".wav", "import": ".json"}[op]),
         "Select new output")
    path = _path(root, a.output)
    need(path.parent.is_dir() and not path.exists(), "Use a new file in an existing directory")
    if op == "render":
        import motion_render
        need(a.ffmpeg and Path(a.ffmpeg).is_absolute() and (not a.browser or Path(a.browser).is_absolute()),
             "Use trusted absolute paths")
        return motion_render.render_mp4(project, path, ffmpeg=Path(a.ffmpeg),
                                        browser=Path(a.browser) if a.browser else None, audio=audio)
    if op == "mix":
        need(len(a.clip) == len(project.get("captions", [])), "Match clips to captions")
        _write(path, mix(project, (_load(root, name, 64*LIMIT, True) for name in a.clip)))
    elif op == "import":
        import motion_figma
        need(a.observed and a.file_key and a.node_id, "Supply readback and frame")
        observed = _load(root, a.observed, 16*LIMIT)
        updated = validate(motion_figma.transfer(project, a.file_key, a.node_id, observed))
        need(len(ws.raw(updated)) <= LIMIT, "Split this project")
        _write(path, ws.raw(updated))
    else:
        _write(path, html(project, audio) if op == "html" else srt(project))
    return dict(format=op, duration_ms=project["duration_ms"], sha256=ws.checksum(path))
