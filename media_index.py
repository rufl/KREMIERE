"""Project-wide media search: a JSON index over a folder of sources.

Builds on media_review's per-source QC (black/frozen/silence/loudness) and
transcript ranges, extended across many files. An SRT beside a media file
with the same stem is matched automatically. The index is a snapshot:
rebuild it after media or SRT files change. It never inspects the open
Kdenlive timeline and never modifies media.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from ffmpeg_tools import find_ffmpeg, unique_output
from media_review import inspect_media, review_ranges, search_ranges

MEDIA_EXTENSIONS = {
    ".mp4", ".mov", ".mkv", ".mxf", ".avi", ".webm", ".mts", ".m2ts",
    ".mp3", ".wav", ".flac", ".m4a", ".ogg",
}


def discover_media(folder):
    """Media files directly in folder (non-recursive), sorted by name."""
    folder = Path(folder)
    return sorted(
        (p for p in folder.iterdir()
         if p.is_file() and p.suffix.lower() in MEDIA_EXTENSIONS),
        key=lambda p: p.name.casefold())


def matching_srt(media):
    """Same-stem .srt beside media, or None.

    Stem and suffix match case-insensitively: camera/Windows-share files
    often pair ``clip.MP4`` with ``Clip.SRT``, which a case-sensitive
    filesystem would otherwise miss.
    """
    media = Path(media)
    for suffix in (".srt", ".SRT"):
        candidate = media.with_suffix(suffix)
        if candidate.is_file():
            return candidate
    wanted = (media.stem + ".srt").casefold()
    try:
        matches = sorted(
            (p for p in media.parent.iterdir()
             if p.is_file() and p.name.casefold() == wanted),
            key=lambda p: p.name)
    except OSError:
        return None
    return matches[0] if matches else None


def index_source(ffmpeg, source, srt_text=None):
    """QC + ranges for one source; same-stem SRT is matched automatically."""
    source = Path(source)
    srt_path = matching_srt(source)
    if srt_text is None and srt_path is not None:
        srt_text = srt_path.read_text(encoding="utf-8-sig", errors="replace")
    report = inspect_media(ffmpeg, source)
    return {
        "source": str(source),
        "srt": str(srt_path) if srt_path else None,
        "duration": report["duration"],
        "has_video": report["has_video"],
        "has_audio": report["has_audio"],
        "loudness": report["loudness"],
        "events": report["events"],
        "ranges": review_ranges(report, srt_text or ""),
    }


def build_index(ffmpeg, sources, on_progress=None):
    """Index every source; failures are recorded per-file, never fatal.

    on_progress(source, ok, detail) is called per source when given.
    """
    index = {
        "version": 1,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "sources": [],
        "errors": [],
    }
    for source in sources:
        source = Path(source)
        try:
            index["sources"].append(index_source(ffmpeg, source))
            if on_progress:
                on_progress(str(source), True, "")
        except Exception as exc:  # keep indexing the remaining files
            index["errors"].append({"source": str(source),
                                    "error": str(exc)[:500]})
            if on_progress:
                on_progress(str(source), False, str(exc)[:200])
    return index


def index_folder(ffmpeg, folder, on_progress=None):
    return build_index(ffmpeg, discover_media(folder), on_progress=on_progress)


def search_index(index, query):
    """All matching ranges across sources, tagged with their source file.

    Every whitespace-separated term must match (case-insensitive), as in
    media_review.search_ranges; an empty query returns every range.
    """
    hits = []
    for entry in index.get("sources") or []:
        for hit in search_ranges(entry.get("ranges") or [], query):
            hits.append({**hit, "source": entry.get("source", "")})
    return sorted(hits, key=lambda h: (str(h["source"]).casefold(),
                                       h["start"], h["kind"]))


def save_index(index, path=None, folder=None):
    """Write index JSON; unique ``media_index.json`` in folder by default."""
    if path is None:
        target = unique_output(Path(folder) / "media_index.json")
    else:
        target = Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(index, indent=2, ensure_ascii=False,
                                 allow_nan=False) + "\n", encoding="utf-8")
    return target


def load_index(path):
    data = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    if not isinstance(data, dict) or not isinstance(data.get("sources"), list):
        raise ValueError("Not a media index file (expected a JSON object with sources).")
    data.setdefault("errors", [])
    return data


def _sqlite_connect_ro(path):
    """Open a saved index database read-only; ValueError when it is not one."""
    import sqlite3
    target = Path(path)
    if not target.is_file():
        raise ValueError(f"Media index database not found: {target}")
    conn = sqlite3.connect(f"file:{target.as_posix()}?mode=ro", uri=True)
    try:
        found = conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='sources'"
        ).fetchone()
    except sqlite3.DatabaseError as exc:
        conn.close()
        raise ValueError(f"Not a media index database: {exc}") from exc
    if found is None:
        conn.close()
        raise ValueError("Not a media index database (missing sources table).")
    return conn


def save_index_sqlite(index, path):
    """Write index to a SQLite file (meta/sources/ranges/errors tables).

    An existing file at ``path`` is replaced; callers wanting uniqueness
    pass ``unique_output`` results (the panel does).
    """
    import sqlite3
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists():
        target.unlink()
    conn = sqlite3.connect(target)
    try:
        conn.executescript("""
            CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT);
            CREATE TABLE sources (source TEXT PRIMARY KEY, srt TEXT,
                duration REAL, has_video INTEGER, has_audio INTEGER,
                loudness TEXT);
            CREATE TABLE ranges (source TEXT, start REAL, end REAL,
                kind TEXT, text TEXT);
            CREATE INDEX ranges_source ON ranges (source, start);
            CREATE TABLE errors (source TEXT, error TEXT);
            """)
        conn.executemany("INSERT INTO meta VALUES (?, ?)", [
            ("version", "1"),
            ("created_at", str(index.get("created_at") or "")),
        ])
        for entry in index.get("sources") or []:
            conn.execute(
                "INSERT INTO sources VALUES (?, ?, ?, ?, ?, ?)",
                (entry.get("source", ""), entry.get("srt"), entry.get("duration"),
                 1 if entry.get("has_video") else 0,
                 1 if entry.get("has_audio") else 0,
                 json.dumps(entry.get("loudness"), ensure_ascii=False)))
            conn.executemany(
                "INSERT INTO ranges VALUES (?, ?, ?, ?, ?)",
                [(entry.get("source", ""), r["start"], r["end"], r["kind"],
                  r.get("text", "")) for r in entry.get("ranges") or []])
        conn.executemany(
            "INSERT INTO errors VALUES (?, ?)",
            [(e.get("source", ""), e.get("error", ""))
             for e in index.get("errors") or []])
        conn.commit()
    finally:
        conn.close()
    return target


def load_index_sqlite(path):
    """Load a SQLite index back into the same dict shape as ``load_index``."""
    conn = _sqlite_connect_ro(path)
    try:
        meta = dict(conn.execute("SELECT key, value FROM meta"))
        sources = []
        for source, srt, duration, has_video, has_audio, loudness in conn.execute(
                "SELECT source, srt, duration, has_video, has_audio, loudness "
                "FROM sources ORDER BY source"):
            ranges = [{"start": start, "end": end, "kind": kind, "text": text}
                      for start, end, kind, text in conn.execute(
                          "SELECT start, end, kind, text FROM ranges "
                          "WHERE source = ? ORDER BY start, kind", (source,))]
            sources.append({
                "source": source, "srt": srt, "duration": duration,
                "has_video": bool(has_video), "has_audio": bool(has_audio),
                "loudness": json.loads(loudness) if loudness else None,
                "events": [r for r in ranges if r["kind"] != "transcript"],
                "ranges": ranges})
        errors = [{"source": s, "error": e} for s, e in
                  conn.execute("SELECT source, error FROM errors ORDER BY source")]
    finally:
        conn.close()
    return {"version": 1, "created_at": meta.get("created_at") or None,
            "sources": sources, "errors": errors}


def search_index_sqlite(path, query):
    """Search ranges in a saved SQLite index (all terms, case-insensitive)."""
    conn = _sqlite_connect_ro(path)
    try:
        clauses, params = [], []
        for term in (t.casefold() for t in str(query).split()):
            escaped = term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
            clauses.append("lower(kind || ' ' || text) LIKE ? ESCAPE '\\'")
            params.append(f"%{escaped}%")
        sql = ("SELECT source, start, end, kind, text FROM ranges"
               + (f" WHERE {' AND '.join(clauses)}" if clauses else "")
               + " ORDER BY lower(source), start, kind")
        return [{"source": s, "start": a, "end": b, "kind": k, "text": t}
                for s, a, b, k, t in conn.execute(sql, params)]
    finally:
        conn.close()


def show_media_index(parent, media=None, job_store=None):
    """Open the folder media search panel."""
    import threading
    from queue import Empty, Queue
    import tkinter as tk
    from tkinter import filedialog, messagebox, ttk
    from job_manager import manual_job

    ffmpeg = find_ffmpeg()
    window = tk.Toplevel(parent)
    window.title("Project media search")
    window.geometry("900x580")
    body = ttk.Frame(window, padding=18)
    body.pack(fill="both", expand=True)
    ttk.Label(body, text="Project media search", style="Title.TLabel").pack(anchor="w")
    ttk.Label(body, text=("Index every media file in one folder (non-recursive) with "
                          "media QC, auto-matching same-stem SRT files. Search across "
                          "files; times are source-media times. The saved index is a "
                          "snapshot - rebuild after media changes."),
              wraplength=820).pack(anchor="w", pady=6)
    initial = str(Path(media).resolve().parent) if media else ""
    folder_var = tk.StringVar(value=initial)
    query_var = tk.StringVar()
    status_var = tk.StringVar(value="" if ffmpeg else "FFmpeg not found.")
    state = {"index": None, "shown": []}
    results = Queue()

    row = ttk.Frame(body)
    row.pack(fill="x", pady=3)
    ttk.Label(row, text="Media folder", width=15).pack(side="left")
    ttk.Entry(row, textvariable=folder_var).pack(side="left", fill="x", expand=True)

    def choose_folder():
        value = filedialog.askdirectory(parent=window, initialdir=folder_var.get() or None)
        if value:
            folder_var.set(value)

    ttk.Button(row, text="Choose", command=choose_folder).pack(side="left", padx=5)
    row = ttk.Frame(body)
    row.pack(fill="x", pady=4)
    ttk.Label(row, text="Search", width=15).pack(side="left")
    ttk.Entry(row, textvariable=query_var).pack(side="left", fill="x", expand=True)
    listing = tk.Listbox(body, height=14)
    listing.pack(fill="both", expand=True, pady=5)
    ttk.Label(body, textvariable=status_var, wraplength=820).pack(anchor="w", pady=4)

    def refresh(*_):
        index = state["index"]
        state["shown"] = search_index(index, query_var.get()) if index else []
        listing.delete(0, "end")
        for hit in state["shown"]:
            listing.insert("end", f"{Path(hit['source']).name:24s} "
                                  f"{hit['start']:8.2f}-{hit['end']:8.2f}  "
                                  f"{hit['kind']:11s} {hit['text'][:55]}")

    query_var.trace_add("write", refresh)

    def poll():
        try:
            kind, value = results.get_nowait()
        except Empty:
            try:
                alive = window.winfo_exists()
            except tk.TclError:
                alive = False
            if alive:
                window.after(100, poll)
            return
        try:
            build_button.configure(state="normal")
            if kind == "error":
                status_var.set(str(value))
                return
            state["index"] = value
            refresh()
            ranges = sum(len(s.get("ranges") or []) for s in value["sources"])
            status_var.set(f"{len(value['sources'])} source(s), {len(value['errors'])} "
                           f"failed, {ranges} range(s).")
        except tk.TclError:
            return

    def build():
        if not ffmpeg:
            messagebox.showerror("Media search", "FFmpeg not found.", parent=window)
            return
        folder = Path(folder_var.get())
        if not folder.is_dir():
            messagebox.showerror("Media search", "Choose an existing media folder.", parent=window)
            return
        build_button.configure(state="disabled")
        status_var.set("Indexing media folder...")

        def work():
            def job(record_id):
                if record_id:
                    job_store.append_log(record_id, f"Indexing {folder}")
                def progress(src, ok, detail):
                    if record_id:
                        job_store.append_log(record_id,
                                             f"{'ok' if ok else 'FAIL'} {Path(src).name} {detail}".rstrip())
                return index_folder(ffmpeg, folder,
                                    on_progress=progress if record_id else None)
            try:
                index, _record_id = manual_job(
                    job_store, "media-index", f"Index {folder.name}", str(folder), job)
                results.put(("done", index))
            except Exception as exc:
                results.put(("error", exc))

        threading.Thread(target=work, daemon=True).start()
        window.after(100, poll)

    def preview():
        selection = listing.curselection()
        if not selection:
            return
        from transcribe import find_ffplay, preview_at
        player = find_ffplay(ffmpeg)
        if not player:
            messagebox.showerror("Media search", "ffplay not found.", parent=window)
            return
        hit = state["shown"][selection[0]]
        try:
            preview_at(player, hit["source"], hit["start"])
        except OSError as exc:
            messagebox.showerror("Media search", str(exc), parent=window)

    def export():
        if state["index"] is None:
            return
        try:
            folder = Path(folder_var.get())
            if folder.is_dir():
                target = save_index(state["index"], folder=folder)
            else:
                chosen = filedialog.asksaveasfilename(
                    parent=window, defaultextension=".json",
                    initialfile="media_index.json",
                    filetypes=[("Media index", "*.json")])
                if not chosen:
                    return
                target = save_index(state["index"], path=chosen)
            status_var.set(f"Saved {target.name}.")
        except OSError as exc:
            messagebox.showerror("Media search", str(exc), parent=window)

    def load():
        chosen = filedialog.askopenfilename(parent=window,
                                            filetypes=[("Media index", "*.json")])
        if not chosen:
            return
        try:
            state["index"] = load_index(chosen)
            folder_var.set(str(Path(chosen).resolve().parent))
            refresh()
            status_var.set(f"Loaded {Path(chosen).name}: "
                           f"{len(state['index']['sources'])} source(s).")
        except (OSError, ValueError) as exc:
            messagebox.showerror("Media search", str(exc), parent=window)

    def export_sqlite():
        if state["index"] is None:
            return
        try:
            folder = Path(folder_var.get())
            if folder.is_dir():
                target = save_index_sqlite(state["index"],
                                           unique_output(folder / "media_index.db"))
            else:
                chosen = filedialog.asksaveasfilename(
                    parent=window, defaultextension=".db",
                    initialfile="media_index.db",
                    filetypes=[("Media index database", "*.db *.sqlite *.sqlite3")])
                if not chosen:
                    return
                target = save_index_sqlite(state["index"], chosen)
            status_var.set(f"Saved {target.name}.")
        except (OSError, ValueError) as exc:
            messagebox.showerror("Media search", str(exc), parent=window)

    def load_sqlite():
        chosen = filedialog.askopenfilename(
            parent=window,
            filetypes=[("Media index database", "*.db *.sqlite *.sqlite3")])
        if not chosen:
            return
        try:
            state["index"] = load_index_sqlite(chosen)
            folder_var.set(str(Path(chosen).resolve().parent))
            refresh()
            status_var.set(f"Loaded {Path(chosen).name}: "
                           f"{len(state['index']['sources'])} source(s).")
        except (OSError, ValueError) as exc:
            messagebox.showerror("Media search", str(exc), parent=window)

    row = ttk.Frame(body)
    row.pack(fill="x", pady=6)
    build_button = ttk.Button(row, text="Build index", command=build)
    build_button.pack(side="left")
    ttk.Button(row, text="Preview selected", command=preview).pack(side="left", padx=8)
    ttk.Button(row, text="Save index JSON", command=export).pack(side="left")
    ttk.Button(row, text="Load index JSON", command=load).pack(side="left", padx=8)
    ttk.Button(row, text="Save index SQLite", command=export_sqlite).pack(side="left", padx=8)
    ttk.Button(row, text="Load index SQLite", command=load_sqlite).pack(side="left", padx=8)
