"""Plan Figma Design manual tracks and compare a supplied Plugin API snapshot offline.

https://developers.figma.com/docs/plugins/api/Motion/
https://developers.figma.com/docs/plugins/api/properties/nodes-applymanualkeyframetrack/
"""

from copy import deepcopy
import math
import re

from workspace import need


# x/y are local pixel offsets from rest, scale multiplies rest and opacity is absolute.
FIELDS = {
    "opacity": (0, 1, ("OPACITY",)),
    "x": (-4096, 4096, ("TRANSLATION_X",)),
    "y": (-4096, 4096, ("TRANSLATION_Y",)),
    "rotation": (-3600, 3600, ("ROTATION",)),
    "scale": (0.05, 8, ("SCALE_X", "SCALE_Y")),
    "rotateY": (-85, 85, ()),
}
NODE = re.compile(r"(?:0|[1-9][0-9]{0,9}):(?:0|[1-9][0-9]{0,9})")


def _name(value):
    return isinstance(value, str) and re.fullmatch("[a-z][a-z0-9_-]{0,31}", value)


def _scenes(project):
    duration = project.get("duration_ms")
    fps = project.get("fps")
    need(type(fps) is int and 5 <= fps <= 60 and type(duration) is int
         and 1000 <= duration <= 300000 and duration * fps % 1000 == 0,
         "Check the frame rate and total frame count")
    for field, minimum in (("width", 320), ("height", 240)):
        size = project.get(field)
        need(type(size) is int and minimum <= size <= 3840 and size % 2 == 0, "Check Figma frame dimensions")
    scenes = project.get("scenes")
    need(isinstance(scenes, list) and 1 <= len(scenes) <= 64, "Supply the scene boundaries")
    result, seen = [], set()
    previous = None
    for scene in scenes:
        need(isinstance(scene, dict), "Check scene data")
        name, start = scene.get("id"), scene.get("start_ms")
        need(_name(name) and name not in seen, "Check scene IDs")
        need(type(start) is int and (duration - start) * fps >= 1000
             and (start == 0 if previous is None else (start - previous) * fps >= 1000),
             "Start at zero and allow at least one full frame per scene")
        if result:
            result[-1]["end"] = start / 1000
        result.append(dict(id=name, start=start / 1000, end=duration / 1000))
        seen.add(name)
        previous = start
    return result


def _easing(name):
    if name == "linear":
        return dict(type="LINEAR")
    return dict(type="CUSTOM_CUBIC_BEZIER",
                easingFunctionCubicBezier=dict(x1=0.42 if name == "smooth" else 0, y1=0, x2=0.58, y2=1))


def _keyframes(keys, prop, duration):
    need(isinstance(keys, list) and 2 <= len(keys) <= 128, "Check the number of keyframes")
    low, high, _ = FIELDS[prop]
    previous, incoming = -1, "linear"
    frames = []
    for key in keys:
        need(isinstance(key, dict), "Check keyframe data")
        ms, value, ease = key.get("ms"), key.get("value"), key.get("ease")
        need(type(ms) is int and previous < ms <= duration, "Key times must increase within the timeline")
        need(type(value) in (int, float) and low <= value <= high, "Check keyframe value and units")
        need(ease in ("linear", "out", "smooth"), "Unsupported easing")
        # Figma uses counterclockwise degrees and puts easing on the destination key.
        frames.append(dict(timelinePosition=ms / 1000, easing=_easing(incoming),
                           value=dict(type="FLOAT", value=-value if prop == "rotation" else value)))
        previous, incoming = ms, ease
    return frames


def plan(project, file_key, node_id):
    """Produce data for review. The host resolves unique descendants and checks access."""
    need(isinstance(file_key, str) and re.fullmatch("[A-Za-z0-9]{1,128}", file_key), "Supply a Figma file key")
    need(isinstance(node_id, str), "Supply the top-level frame ID")
    node_id = node_id.replace("-", ":")
    need(NODE.fullmatch(node_id) and node_id != "0:0", "Supply the top-level frame ID")
    need(isinstance(project, dict) and type(project.get("schema")) is int and project["schema"] == 1,
         "Check the motion schema")
    scenes = _scenes(project)
    tracks = project.get("tracks")
    need(isinstance(tracks, list) and 1 <= len(tracks) <= 64, "Supply explicit Figma tracks")
    edits, unsupported, seen = [], [], set()
    for track in tracks:
        need(isinstance(track, dict), "Check track data")
        layer, prop = track.get("layer"), track.get("property")
        need(_name(layer) and isinstance(prop, str) and prop in FIELDS, "Check layer and property")
        need((layer, prop) not in seen, "Duplicate layer property")
        seen.add((layer, prop))
        frames = _keyframes(track.get("keys"), prop, project["duration_ms"])
        fields = FIELDS[prop][2]
        if not fields:
            unsupported.append(dict(layer=layer, property=prop,
                                    reason="Map 3D separately after checking access, perspective and pivot."))
        for name in fields:
            keys = deepcopy(frames) if name == "SCALE_Y" else frames
            edits.append(dict(layer=layer, field=dict(type="PROPERTY", name=name), track=dict(keyframes=keys)))
    target = dict(fileKey=file_key, nodeId=node_id)
    export = dict(tool="export_video", format="MP4", args=dict(target, fps=project["fps"]))
    return dict(target, schema=1, width=project["width"], height=project["height"],
                duration=project["duration_ms"] / 1000, scenes=scenes, tracks=edits, unsupported=unsupported,
                export=None if unsupported else export, attention=bool(unsupported), live_verified=False,
                scope="Offline track plan. Scenes mark timing only. Export requires separate approval.",
                steps=[
                    "Stop for unsupported effects, unavailable Motion APIs or ambiguous layer names.",
                    "Inspect the Design frame, descendants, timelines, styles and existing tracks before edits.",
                    "Preserve existing IDs, base values and unrelated work. Resolve conflicts before replacement.",
                    "After approval use applyManualKeyframeTrack(field, track) on each named descendant.",
                    "Use setTimelineDuration(id, seconds) only to extend. Read back all affected IDs.",
                ])


def _identifier(value):
    return isinstance(value, str) and 0 < len(value) <= 256 and value.isprintable() and value.strip()


def _matches(expected, actual):
    """Allow native float rounding while keeping types and Bézier parameters explicit."""
    if isinstance(expected, dict):
        return (isinstance(actual, dict) and expected.keys() == actual.keys()
                and all(_matches(value, actual[key]) for key, value in expected.items()))
    if isinstance(expected, str):
        return actual == expected
    return (type(actual) in (int, float) and -4096 <= actual <= 4096
            and math.isclose(expected, actual, abs_tol=1e-7, rel_tol=1e-7))


def _check_track(requested, binding):
    need(isinstance(binding, dict) and _identifier(binding.get("id")), "Missing manual track ID")
    base = binding.get("baseValue")
    need(isinstance(base, dict) and base.get("type") == "FLOAT" and type(base.get("value")) in (int, float)
         and -1e308 <= base["value"] <= 1e308, "Check the static base value")
    frames = binding.get("keyframes")
    need(isinstance(frames, list) and len(frames) == len(requested), "Keyframe count differs")
    ids = set()
    for key, frame in zip(requested, frames):
        need(isinstance(frame, dict) and _identifier(frame.get("id")) and frame["id"] not in ids,
             "Missing or duplicate keyframe ID")
        ids.add(frame["id"])
        for field, value in key.items():
            need(_matches(value, frame.get(field)), "Figma keyframe differs in " + field)


def compare(expected, observed):
    """Compare a fresh plan with supplied, normalized readback. No live provenance is inferred."""
    need(isinstance(expected, dict) and expected.get("unsupported") == [] and expected.get("tracks"),
         "Resolve all effects before comparing the plan")
    need(isinstance(observed, dict) and observed.get("type") == "FRAME"
         and observed.get("parentType") in ("PAGE", "SECTION"), "Read back the top-level Design frame")
    for field in ("fileKey", "nodeId", "width", "height"):
        need(observed.get(field) == expected[field], "Frame mismatch in " + field)
    requested = {}
    for edit in expected["tracks"]:
        requested.setdefault(edit["layer"], {})[edit["field"]["name"]] = edit["track"]["keyframes"]
    layers = observed.get("layers")
    need(isinstance(layers, list) and len(layers) == len(requested), "Read back exactly the named layers")
    seen = {expected["nodeId"], "0:0"}
    timeline_id = None
    for layer in layers:
        need(isinstance(layer, dict) and _name(layer.get("name")) and layer["name"] in requested,
             "Missing, duplicate or unexpected layer")
        node = layer.get("id")
        need(isinstance(node, str) and NODE.fullmatch(node) and node not in seen
             and layer.get("rootNodeId") == expected["nodeId"], "Check descendant identity and ancestry")
        seen.add(node)
        lines = layer.get("timelines")
        need(isinstance(lines, list) and len(lines) == 1 and isinstance(lines[0], dict),
             "Check for one containing timeline")
        line = lines[0]
        need(_identifier(line.get("id")) and (timeline_id is None or timeline_id == line["id"])
             and _matches(expected["duration"], line.get("duration")), "Timeline or duration differs")
        timeline_id = line["id"]
        tracks = layer.get("manualKeyframeTracks")
        wanted = requested.pop(layer["name"])
        need(layer.get("animationStyles") == [] and isinstance(tracks, dict) and tracks.keys() == wanted.keys(),
             "Resolve applied styles, missing tracks or extra motion on the named layer")
        for field, frames in wanted.items():
            _check_track(frames, tracks[field])
    return dict(matched=True, live_verified=False, layers=len(layers), tracks=len(expected["tracks"]),
                scope="Compared supplied manual tracks only. Check static layout, playback and export separately.")


def transfer(project, file_key, node_id, observed):
    """Replace timing and values only on properties explicitly mapped by the template."""
    template = plan(project, file_key, node_id)
    need(not template["unsupported"] and isinstance(observed, dict)
         and type(observed.get("layers")) is list, "Supply readable 2D tracks")
    by_name = {row["name"]: row["manualKeyframeTracks"] for row in observed["layers"]}
    tracks = []
    for mapping in project["tracks"]:
        prop = mapping["property"]
        frames = by_name[mapping["layer"]][FIELDS[prop][2][0]]["keyframes"]
        need(isinstance(frames, list) and 2 <= len(frames) <= 128, "Check key count")
        keys = []
        for i, frame in enumerate(frames):
            seconds = frame["timelinePosition"]
            need(type(seconds) in (float, int) and 0 <= seconds <= 300, "Check key time")
            easing = frames[i+1]["easing"] if i+1 < len(frames) else _easing("linear")
            curve = next((name for name in ("linear", "smooth", "out") if _matches(_easing(name), easing)), None)
            need(curve, "Unsupported easing")
            value = frame["value"]["value"]
            need(type(value) in (float, int), "Check key value")
            keys.append(dict(ms=round(seconds*1000), value=-value if prop == "rotation" else value, ease=curve))
        tracks.append(dict(mapping, keys=keys))
    updated = dict(project, tracks=tracks)
    # Reject rounding losses, mismatched axes, styles and changes outside the requested scope.
    compare(plan(updated, file_key, node_id), observed)
    return updated
