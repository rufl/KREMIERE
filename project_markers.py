"""Add timeline guide / bin-clip markers to a copy of a .kdenlive project.

A .kdenlive file is MLT XML. Kdenlive stores markers as a JSON array in a
``kdenlive:`` property: ``{"pos": <frame>, "comment": <str>, "type": <int>}``.
Timeline guides live on the sequence tractor as
``kdenlive:sequenceproperties.guides`` (gen >= 1.1) or on ``main_bin`` as
``kdenlive:docproperties.guides`` (older). Bin-clip markers live on the bin
producer as ``kdenlive:markers``. Marker type indexes a category defined in
``kdenlive:docproperties.guidesCategories`` on main_bin (colors below are
Kdenlive's built-in defaults, observed in its own test projects).

The source project is never modified: results are written to a new
``*_marked.kdenlive`` file beside it.
"""
from __future__ import annotations

import json
from pathlib import Path
from urllib.parse import unquote
import xml.etree.ElementTree as ET

MARKER_COLORS = ["#9b59b6", "#3daee9", "#1abc9c", "#1cdc9a", "#c9ce3b",
                 "#fdbc4b", "#f39c1f", "#f47750", "#da4453"]
GUIDES_PROP = "kdenlive:sequenceproperties.guides"
GUIDES_LEGACY_PROP = "kdenlive:docproperties.guides"
CATEGORIES_PROP = "kdenlive:docproperties.guidesCategories"
CLIP_MARKERS_PROP = "kdenlive:markers"


def _property(element, name):
    if element is None:
        return None
    found = element.find(f"property[@name='{name}']")
    return found


def _get(element, name, default=None):
    prop = _property(element, name)
    if prop is None or prop.text is None:
        return default
    return prop.text


def _set(element, name, value):
    prop = _property(element, name)
    if prop is None:
        prop = ET.SubElement(element, "property", {"name": name})
    prop.text = value


def parse_markers(text):
    """Parse a kdenlive markers JSON string into normalized dicts."""
    if not text:
        return []
    try:
        data = json.loads(text)
    except (ValueError, TypeError):
        return []
    markers = []
    if isinstance(data, list):
        for item in data:
            if isinstance(item, dict) and "pos" in item:
                try:
                    markers.append({
                        "pos": int(item["pos"]),
                        "comment": str(item.get("comment", "")),
                        "type": int(item.get("type", 0)),
                    })
                except (TypeError, ValueError):
                    continue
    return markers


def dump_markers(markers):
    ordered = sorted(markers, key=lambda m: (m["pos"], m["comment"]))
    return json.dumps(ordered, indent=4, ensure_ascii=False)


def project_fps(root):
    profile = root.find("profile")
    if profile is not None:
        try:
            num = float(profile.get("frame_rate_num", 25))
            den = float(profile.get("frame_rate_den", 1))
            if num > 0 and den > 0:
                return num / den
        except (TypeError, ValueError):
            pass
    return 25.0


def doc_version(root):
    main_bin = root.find("playlist[@id='main_bin']")
    raw = _get(main_bin, "kdenlive:docproperties.version", "")
    try:
        return float(raw)
    except (TypeError, ValueError):
        return 1.1


def sequence_tractor(root):
    """The tractor holding timeline guides for the active sequence, or None."""
    for tractor in root.findall("tractor"):
        if _get(tractor, "kdenlive:projectTractor", "") == "1":
            track = tractor.find("track")
            if track is not None and track.get("producer"):
                wanted = track.get("producer")
                for candidate in root.findall("tractor"):
                    if candidate.get("id") == wanted:
                        return candidate
    return None


def _ensure_categories(main_bin, used_types):
    existing = []
    raw = _get(main_bin, CATEGORIES_PROP, "")
    if raw:
        try:
            parsed = json.loads(raw)
            if isinstance(parsed, list):
                existing = [c for c in parsed
                            if isinstance(c, dict) and "index" in c]
        except ValueError:
            existing = []
    have = {int(c["index"]) for c in existing}
    changed = False
    for marker_type in sorted(set(used_types)):
        if marker_type not in have and 0 <= marker_type < len(MARKER_COLORS):
            existing.append({
                "color": MARKER_COLORS[marker_type],
                "comment": f"Category {marker_type + 1}",
                "index": marker_type,
            })
            changed = True
    if changed:
        existing.sort(key=lambda c: int(c["index"]))
        _set(main_bin, CATEGORIES_PROP,
             json.dumps(existing, indent=4, ensure_ascii=False))


def _points_to_markers(points, fps, default_comment):
    markers = []
    for point in points:
        if isinstance(point, (tuple, list)):
            seconds = float(point[0])
            comment = str(point[1]) if len(point) > 1 else default_comment
        else:
            seconds = float(point)
            comment = default_comment
        if seconds < 0:
            continue
        markers.append({
            "pos": int(seconds * fps + 0.5),
            "comment": comment,
            "type": 0,  # caller overwrites
        })
    return markers


def _merge(existing, new):
    by_key = {}
    for marker in existing + new:
        by_key.setdefault((marker["pos"], marker["comment"]), marker)
    return [by_key[k] for k in sorted(by_key)]


def _unique_output(path):
    path = Path(path)
    if not path.exists():
        return path
    for number in range(1, 1000):
        candidate = path.with_name(f"{path.stem}_{number}{path.suffix}")
        if not candidate.exists():
            return candidate
    raise ValueError(f"Too many existing files like {path.name}.")


def _load(project_path):
    project_path = Path(project_path).expanduser().resolve()
    if not project_path.is_file():
        raise ValueError(f"Project file not found: {project_path}")
    tree = ET.parse(project_path)
    return tree, tree.getroot(), project_path


def _save(tree, source, output, suffix="_marked"):
    if output is None:
        output = _unique_output(source.with_name(source.stem + suffix + source.suffix))
    else:
        output = Path(output).expanduser().resolve()
        if output == source:
            raise ValueError("Refusing to overwrite the source project; choose a different output name.")
    tree.write(output, encoding="utf-8", xml_declaration=True)
    return output


def read_timeline_markers(project_path):
    """Return the timeline guide markers of a project (pos/comment/type)."""
    _, root, _ = _load(project_path)
    holder, prop = _guides_holder(root)
    if holder is None:
        return []
    return parse_markers(_get(holder, prop, ""))


def _guides_holder(root):
    main_bin = root.find("playlist[@id='main_bin']")
    if doc_version(root) >= 1.1:
        tractor = sequence_tractor(root)
        if tractor is not None:
            return tractor, GUIDES_PROP
    return main_bin, GUIDES_LEGACY_PROP


def add_timeline_markers(project_path, points, default_comment="Marker",
                         marker_type=5, output=None):
    """Write a project copy with timeline guides at the given seconds.

    ``points`` items are seconds (float) or (seconds, comment) pairs.
    Returns the path of the new project copy.
    """
    tree, root, source = _load(project_path)
    holder, prop = _guides_holder(root)
    if holder is None:
        raise ValueError("No sequence tractor or main_bin found in project.")
    fps = project_fps(root)
    new = _points_to_markers(points, fps, default_comment)
    for marker in new:
        marker["type"] = int(marker_type)
    merged = _merge(parse_markers(_get(holder, prop, "")), new)
    _set(holder, prop, dump_markers(merged))
    main_bin = root.find("playlist[@id='main_bin']")
    if main_bin is not None:
        _ensure_categories(main_bin, [m["type"] for m in merged])
    return _save(tree, source, output)


def _producer_url(producer):
    for name in ("kdenlive:originalurl", "resource"):
        value = _get(producer, name, "")
        if value:
            value = unquote(value)
            if value.startswith("file://"):
                value = value[7:]
            return value
    return ""


def find_bin_producer(root, media_path):
    """Find the main_bin producer for a media file (exact path, else name)."""
    by_id = {element.get("id"): element for element in root.iter() if element.get("id")}
    main_bin = root.find("playlist[@id='main_bin']")
    if main_bin is None:
        raise ValueError("No main_bin playlist found in project.")
    producers = []
    for entry in main_bin.findall("entry"):
        producer = by_id.get(entry.get("producer"))
        if producer is not None:
            producers.append(producer)
    if not producers:
        # Fallback: any producer carrying a clip in the bin.
        producers = [p for p in root.findall("producer")
                     if _get(p, "kdenlive:id") is not None]

    target = Path(media_path).expanduser()
    try:
        target_resolved = str(target.resolve()).lower()
    except OSError:
        target_resolved = str(target).lower()
    target_name = target.name.lower()

    exact = []
    by_name = []
    for producer in producers:
        url = _producer_url(producer)
        if not url:
            continue
        try:
            resolved = str(Path(url).resolve()).lower()
        except OSError:
            resolved = url.lower()
        if resolved == target_resolved:
            exact.append(producer)
        elif Path(url).name.lower() == target_name:
            by_name.append(producer)
    if len(exact) == 1:
        return exact[0]
    if len(by_name) == 1:
        return by_name[0]
    if exact:
        raise ValueError(f"{len(exact)} bin clips match {media_path}; cannot choose safely.")
    if by_name:
        raise ValueError(f"{len(by_name)} bin clips are named {target.name}; cannot choose safely.")
    raise ValueError(
        f"Clip {target.name} is not in this project's bin "
        "(add it to the project first, then retry).")


def add_clip_markers(project_path, media_path, points, default_comment="Marker",
                     marker_type=3, output=None):
    """Write a project copy with markers on the bin clip for ``media_path``.

    ``points`` items are seconds in source-media time or (seconds, comment).
    Returns the path of the new project copy.
    """
    tree, root, source = _load(project_path)
    producer = find_bin_producer(root, media_path)
    fps = project_fps(root)
    new = _points_to_markers(points, fps, default_comment)
    for marker in new:
        marker["type"] = int(marker_type)
    merged = _merge(parse_markers(_get(producer, CLIP_MARKERS_PROP, "")), new)
    _set(producer, CLIP_MARKERS_PROP, dump_markers(merged))
    main_bin = root.find("playlist[@id='main_bin']")
    if main_bin is not None:
        _ensure_categories(main_bin, [m["type"] for m in merged])
    return _save(tree, source, output)

def parse_timecode(value, fps):
    """Entry in/out value -> frame number. Accepts clock or plain frames."""
    text = str(value).strip()
    if ":" not in text:
        return int(float(text))
    parts = text.split(":")
    hours, minutes = int(parts[0]), int(parts[1])
    rest = parts[2]
    if len(parts) > 3:  # HH:MM:SS:FF
        seconds = int(rest) + int(parts[3]) / float(fps)
    else:
        seconds = float(rest)
    return int(round(((hours * 60 + minutes) * 60 + seconds) * float(fps)))


def format_timecode(frames, fps, clock=True):
    if not clock:
        return str(int(frames))
    total_ms = int(round(frames / float(fps) * 1000))
    hours, rem = divmod(total_ms, 3600000)
    minutes, rem = divmod(rem, 60000)
    seconds, millis = divmod(rem, 1000)
    return f"{hours:02d}:{minutes:02d}:{seconds:02d}.{millis:03d}"


def timeline_entries(root, media_path=None):
    """Yield (entry, producer) for timeline entries, optionally one bin clip."""
    by_id = {e.get("id"): e for e in root.iter() if e.get("id")}
    target_id = None
    if media_path is not None:
        target_id = _get(find_bin_producer(root, media_path), "kdenlive:id")
    for playlist in root.findall("playlist"):
        if playlist.get("id") == "main_bin":
            continue
        for entry in playlist.findall("entry"):
            producer = by_id.get(entry.get("producer"))
            if producer is None:
                continue
            if target_id is not None and _get(producer, "kdenlive:id") != target_id:
                continue
            yield entry, producer


def slip_clips(project_path, slips, output=None):
    """Project copy with timeline entries slipped in source time by delay.

    ``slips`` maps media path -> delay seconds (positive = content starts
    later, so entry in/out move later in the source). Timeline positions
    are unchanged; only source in/out shift. Returns (output, counts).
    """
    tree, root, source = _load(project_path)
    fps = project_fps(root)
    pending = []
    counts = {}
    for media, delay in slips.items():
        if not delay:
            continue
        delta = int(round(float(delay) * fps))
        count = 0
        for entry, producer in timeline_entries(root, media):
            start = parse_timecode(entry.get("in"), fps)
            end = parse_timecode(entry.get("out"), fps)
            new_start, new_end = start + delta, end + delta
            if new_start < 0:
                raise ValueError(f"Slip for {Path(media).name} moves a clip before its source start.")
            length = _get(producer, "length")
            if length:
                try:
                    if new_end >= int(float(length)):
                        raise ValueError(f"Slip for {Path(media).name} runs past the end of its source media.")
                except ValueError:
                    raise
                except (TypeError, OverflowError):
                    pass
            pending.append((entry, new_start, new_end))
            count += 1
        if count == 0:
            raise ValueError(f"No timeline entries use {Path(media).name}; cannot slip it.")
        counts[str(media)] = count
    for entry, new_start, new_end in pending:
        clock = ":" in str(entry.get("in"))
        entry.set("in", format_timecode(new_start, fps, clock))
        entry.set("out", format_timecode(new_end, fps, clock))
    return _save(tree, source, output, "_synced"), counts
