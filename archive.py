"""Read-only browser adapter for a local, prevalidated recording export."""
from datetime import datetime
import hashlib
import json
import math
from pathlib import Path

from aiohttp import web


def review_intervals(report, side, key, preview, rows):
    """Bind the additional checks to the original archive and its frame range."""
    device = report[side]["device"]
    if hashlib.sha256(preview).hexdigest() != device["clips"][key]["preview_sha256"]:
        raise ValueError("Review is for a different recording")
    start, end = (rows["landmarks"][k] for k in ("start", "end"))
    checks = {"date": device["read_at"][:10]}
    for source in ("device", "library", "retarget"):
        checks[source] = {}
        for field in ("state", "action"):
            data = report[side][source]["clips"][key][field]
            last, count = start-1, 0
            for a, b in data["intervals"]:
                if not (type(a) is type(b) is int and last < a <= b <= end):
                    raise ValueError("Invalid review intervals")
                last = b
                count += b-a+1
            if count != data["frames"]:
                raise ValueError("Review count mismatch")
            if source == "library" and field == "state":
                hits = {i for a, b in data["intervals"] for i in range(a, b+1)}
                if hits != {i for i, hit in enumerate(rows["collision"], start) if hit}:
                    raise ValueError("Inconsistent mesh flags")
            checks[source][field] = dict(frames=count, intervals=data["intervals"])
    return checks


def load_transitions(root):
    path = root / "transitions.json"
    if not path.exists():
        return None
    report = json.loads(path.read_bytes())
    raw = (root / "spacing.json").read_bytes()
    if report["hardware_enabled"] is not False or hashlib.sha256(raw).hexdigest() != report["spacing_sha256"]:
        raise ValueError("Unexpected static reference")
    static = json.loads(raw)
    if static["hardware_enabled"] is not False or static["pairs"][1] != "middle_ring":
        raise ValueError("Unexpected spacing reference")
    return report["clips"], static["records"]


def transition_details(reports, side, key, preview, rows, joints):
    records, observations = reports
    data = records[side][key]
    ref, = [r for r in observations if r["side"] == side and r["tag"] == data["snapshot"]]
    start = rows["landmarks"]["start"]
    if (data["preview_sha256"] != hashlib.sha256(preview).hexdigest()
            or data["first_frame"] != start or ref["feedback_ns"] != data["feedback_ns"]):
        raise ValueError("Transition report does not match archive")

    def gap(a, b, record):
        if len(a) != len(joints) or len(b) != len(joints):
            raise ValueError("Unexpected joint order")
        values = [abs(x-y) for x, y in zip(a, b)]
        value = record["rad"]
        # Browser angles are rounded to five decimals, reports use full precision.
        if (not math.isfinite(value) or value < 0 or abs(max(values)-value) > .000011
                or abs(values[joints.index(record["joint"])]-value) > .000011):
            raise ValueError("Joint difference mismatch")
        return dict(joint=record["joint"], rad=value)

    result = dict(snapshot=datetime.strptime(ref["tag"], "%Y%m%d-%H%M%S").strftime("%Y-%m-%d %H:%M"),
                  first=gap(ref["hand_state"], rows["q"][0], data["to_first"]),
                  peak=data["hand"]["peak_rad_s"])
    if not math.isfinite(result["peak"]) or result["peak"] < 0:
        raise ValueError("Invalid recorded rate")
    if ref["status"] == "paired" and min(ref["corners"]) >= 12:
        result["spacing"] = [ref[k][1] for k in ("camera_mm", "library_mm")]
        if not all(math.isfinite(v) and v > 0 for v in result["spacing"]):
            raise ValueError("Invalid fingertip distance")
    for phase in ("close", "release"):
        idx = rows[phase]["index"][::10]
        result[phase] = []
        for a, b, span in zip(idx[:-1], idx[1:], data[phase], strict=True):
            dt = span["elapsed_ms"]
            if span["frames"] != [start+a, start+b] or not math.isfinite(dt) or dt < 0:
                raise ValueError("Incorrect progress interval")
            result[phase].append(dict(elapsed_ms=dt, **gap(rows["q"][a], rows["q"][b], span)))
    return result


def load_archive(root):
    root = Path(root).resolve()
    manifest = json.loads((root / "manifest.json").read_text(encoding="utf-8"))
    names = [f"finger{f}_joint{j}" for f in range(1, 6) for j in range(1, 5)]
    if (manifest["schema"], manifest["fps"], manifest["joints"]) != (1, 30, names):
        raise ValueError("Unsupported pose archive")
    path = root / "review.json"
    report = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else None
    transitions = load_transitions(root)
    items, movies = [], {}
    for entry in manifest["templates"]:
        side, key, n = entry["side"], entry["id"], entry["frames"]
        if side not in ("left", "right") or not key.replace("_", "").isalnum():
            raise ValueError("Invalid recording identifier")
        folder = (root / side / key).resolve()
        movie = (folder / "evidence.mp4").resolve()
        if not movie.is_relative_to(root) or not movie.is_file() or (side, key) in movies:
            raise ValueError("Missing or ambiguous recording")
        preview = (folder / "preview.json").read_bytes()
        rows = json.loads(preview)
        marks = rows["landmarks"]
        stages = ["start", "pregrasp", "closed", "grasp", "release_start", "release", "end"]
        if marks["end"]-marks["start"]+1 != n or any(
                marks[a] >= marks[b] for a, b in zip(stages, stages[1:])):
            raise ValueError("Inconsistent phase markers")
        for field, size in (("q", 20), ("xyz_mm", 3)):
            if len(rows[field]) != n or any(len(q) != size or not all(map(math.isfinite, q))
                                            for q in rows[field]):
                raise ValueError("Invalid frame data")
        if len(rows["limit"]) != n or len(rows["collision"]) != n:
            raise ValueError("Missing frame flags")
        for phase, a, b in (("close", "pregrasp", "closed"), ("release", "release_start", "release")):
            segment = rows[phase]
            idx, p = segment["index"], segment["progress"]
            if (len(idx) != 101 or not all(type(i) is int for i in idx) or idx != sorted(idx)
                    or idx[0] != segment["offset"] or idx[0] != marks[a]-marks["start"]
                    or idx[-1] != marks[b]-marks["start"] or len(p) != idx[-1]-idx[0]+1
                    or p[0] != 0 or p[-1] != 1 or not all(map(math.isfinite, p)) or p != sorted(p)):
                raise ValueError("Inconsistent progress mapping")
        movies[side, key] = movie
        checks = review_intervals(report, side, key, preview, rows) if report is not None else None
        summary = transition_details(transitions, side, key, preview, rows, names) if transitions else None
        items.append(dict(entry, rows=rows, checks=checks, transition=summary, hardware_enabled=False))
    for item in items:
        ref = manifest.get("poses", {}).get(item["side"], {}).get("open")
        if ref and ref["template"] == item["id"]:
            marks = item["rows"]["landmarks"]
            if not marks["start"] <= ref["frame"] <= marks["end"]:
                raise ValueError("Missing open reference frame")
            item["open_frame"] = ref["frame"]
    return items, movies


def attach_archive(app, root):
    items, movies = load_archive(root) if root else ([], {})

    async def catalogue(request):
        return web.json_response(items, headers={"Cache-Control": "no-store"})

    async def movie(request):
        path = movies.get((request.match_info["side"], request.match_info["key"]))
        if path is None:
            raise web.HTTPNotFound()
        return web.FileResponse(path, headers={"Cache-Control": "no-store"})

    app.add_routes([web.get("/archive", catalogue), web.get("/archive/{side}/{key}", movie)])
    return items
