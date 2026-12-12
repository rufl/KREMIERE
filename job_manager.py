"""Durable job records for long-running Hub work.

One JSON record plus one log file per job in a jobs directory (the Hub
passes its state directory). Records survive a Hub restart; a record left
``queued``/``running`` by a closed Hub is marked ``interrupted`` when the
store is next opened. Cancellation only reaches jobs running in this
process. Opening an output folder never imports anything into Kdenlive -
import results explicitly.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import threading
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

_TIME_RE = re.compile(r"time=(\d+:\d+:\d+(?:\.\d+)?)")


def _now():
    return datetime.now(timezone.utc).isoformat()


def parse_progress_detail(line):
    """Best-effort one-line progress text from tool output (ffmpeg time=)."""
    text = (line or "").strip()
    if not text:
        return ""
    match = _TIME_RE.search(text)
    if match:
        return f"time {match.group(1)}"
    return text[-160:]


class JobStore:
    """Thread-safe JSON record store; one ``<id>.json`` per job."""

    def __init__(self, directory):
        self.directory = Path(directory).expanduser().resolve()
        self.directory.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._live = {}  # job_id -> {"proc": Popen|None, "cancel": Event}
        self._records = {}
        for path in sorted(self.directory.glob("*.json")):
            try:
                record = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue  # corrupt/partial record: skip, never crash the Hub
            if isinstance(record, dict) and record.get("id"):
                self._records[record["id"]] = record
        self._reconcile()

    def _path(self, job_id):
        return self.directory / f"{job_id}.json"

    def _save(self, record):
        from patcher import write_text_atomic
        write_text_atomic(self._path(record["id"]),
                          json.dumps(record, indent=2) + "\n")

    def _reconcile(self):
        for record in self._records.values():
            if record.get("status") in ("queued", "running"):
                record["status"] = "interrupted"
                record["finished_at"] = _now()
                record["detail"] = ""
                record["error"] = ("Hub closed before completion; "
                                   "inspect the log and output, then re-run if needed.")
                with self._lock:
                    self._save(record)

    def create(self, kind, label, command, source=None, output=None, log=None):
        job_id = uuid.uuid4().hex[:12]
        record = {
            "id": job_id,
            "kind": str(kind),
            "label": str(label),
            "status": "queued",
            "command": [str(part) for part in command],
            "source": str(source) if source else None,
            "output": str(output) if output else None,
            "log": str(log) if log else str(self.directory / f"{job_id}.log"),
            "created_at": _now(),
            "started_at": None,
            "finished_at": None,
            "returncode": None,
            "pid": None,
            "detail": "",
            "error": None,
            "cancel_requested": False,
        }
        with self._lock:
            self._records[job_id] = record
            self._save(record)
        return dict(record)

    def get(self, job_id):
        with self._lock:
            record = self._records.get(job_id)
            return dict(record) if record else None

    def list(self):
        with self._lock:
            records = [dict(r) for r in self._records.values()]
        return sorted(records, key=lambda r: r.get("created_at") or "", reverse=True)

    def update(self, job_id, **fields):
        with self._lock:
            record = self._records[job_id]
            record.update(fields)
            self._save(record)
            return dict(record)

    def begin(self, job_id):
        """Mark a manually driven (multi-step) job running."""
        return self.update(job_id, status="running", started_at=_now(),
                           finished_at=None, error=None, detail="")

    def finish(self, job_id, status, error=None, output=None):
        if status not in ("succeeded", "failed", "cancelled"):
            raise ValueError(f"Invalid terminal job status: {status!r}")
        fields = {"status": status, "finished_at": _now(), "detail": "",
                  "error": (str(error)[:500] if error else None)}
        if output is not None:
            fields["output"] = str(output)
        return self.update(job_id, **fields)

    def append_log(self, job_id, text):
        record = self.get(job_id)
        if record is None:
            return
        log_path = Path(record["log"])
        log_path.parent.mkdir(parents=True, exist_ok=True)
        with self._lock, log_path.open("a", encoding="utf-8") as log:
            log.write(f"{text}\n")

    def cancel(self, job_id):
        """Ask a job running in this process to stop. False if not live here."""
        with self._lock:
            live = self._live.get(job_id)
            record = self._records.get(job_id)
            if live is None or record is None:
                return False
            record["cancel_requested"] = True
            self._save(record)
        live["cancel"].set()
        proc = live.get("proc")
        if proc is not None and proc.poll() is None:
            proc.terminate()
        return True

    def _register(self, job_id):
        live = {"proc": None, "cancel": threading.Event()}
        with self._lock:
            self._live[job_id] = live
        return live

    def _unregister(self, job_id):
        with self._lock:
            self._live.pop(job_id, None)


def _result_output(result):
    """Recorded output for a panel result: a Path, or a (Path, ...) tuple."""
    if isinstance(result, Path):
        return str(result)
    if isinstance(result, tuple) and result and isinstance(result[0], Path):
        return str(result[0])
    return None


def output_path_of(record):
    """The record's output file when it exists on disk, else None."""
    raw = record.get("output") if record else None
    if not raw:
        return None
    path = Path(raw)
    return path if path.is_file() else None


def reveal_output(record):
    """Reveal the job output in the OS file manager; return the shown path.

    Selects the file where the platform supports it (Windows Explorer
    ``/select``, macOS ``open -R``); elsewhere, and when the output is
    missing, opens the containing folder (log folder as last fallback).
    Importing into Kdenlive stays an explicit user action.
    """
    target = output_path_of(record)
    if target is None:
        target = Path(record["output"]) if record.get("output") else Path(record["log"])
        folder = target if target.is_dir() else target.parent
        open_with_default(folder)
        return folder
    if sys.platform == "win32":
        from processes import spawn_external
        spawn_external(["explorer", f"/select,{target}"], close_fds=True)
    elif sys.platform == "darwin":
        from processes import spawn_external
        spawn_external(["open", "-R", str(target)], close_fds=True)
    else:
        open_with_default(target.parent)
    return target

def manual_job(store, kind, label, source, work):
    """Run ``work(record_id)`` as a durable manual job; return (result, job_id).

    With no store this is a plain call with a None id. A Path result becomes
    the record output; failures finish the record as failed and re-raise.
    """
    if store is None:
        return work(None), None
    record = store.create(kind, label, [], source=source)
    job_id = record["id"]
    store.begin(job_id)
    try:
        result = work(job_id)
    except Exception as exc:
        store.finish(job_id, "failed", error=exc)
        raise
    store.finish(job_id, "succeeded", output=_result_output(result))
    return result, job_id



class JobHandle:
    def __init__(self, store, job_id, thread):
        self.store = store
        self.job_id = job_id
        self.thread = thread

    def cancel(self):
        return self.store.cancel(self.job_id)

    def join(self, timeout=None):
        self.thread.join(timeout)
        return not self.thread.is_alive()


def run_record(store, record, on_update=None):
    """Run one record's command blocking; stream output to its log file.

    Terminal status: ``succeeded`` (exit 0 and, when an output is declared,
    a non-empty output file), ``failed``, or ``cancelled``.
    """
    job_id = record["id"]

    def notify(rec):
        if on_update:
            on_update(rec)

    def set_status(status, **fields):
        rec = store.update(job_id, status=status, **fields)
        notify(rec)
        return rec

    live = store._register(job_id)
    log_path = Path(record["log"])
    set_status("running", started_at=_now(), finished_at=None, error=None, detail="")
    try:
        from processes import spawn_external
        try:
            proc = spawn_external(record["command"], stdin=subprocess.DEVNULL,
                                  stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                  text=True, errors="replace", close_fds=True)
        except OSError as exc:
            log_path.write_text(f"{exc}\n", encoding="utf-8")
            return set_status("failed", finished_at=_now(), error=str(exc)[:500], detail="")
        live["proc"] = proc
        store.update(job_id, pid=proc.pid)
        detail = ""
        last_save = 0.0
        with log_path.open("w", encoding="utf-8", errors="replace") as log:
            log.write(" ".join(record["command"]) + "\n\n")
            for line in proc.stdout or []:
                log.write(line)
                new_detail = parse_progress_detail(line)
                if new_detail and new_detail != detail:
                    detail = new_detail
                    now = time.monotonic()
                    if now - last_save >= 0.5:
                        last_save = now
                        notify(store.update(job_id, detail=detail))
            if proc.stdout:
                proc.stdout.close()
            returncode = proc.wait()
        if live["cancel"].is_set():
            return set_status("cancelled", finished_at=_now(),
                              returncode=returncode, detail="")
        output_ok = True
        if record.get("output"):
            out = Path(record["output"])
            output_ok = out.is_file() and out.stat().st_size > 0
        status = "succeeded" if returncode == 0 and output_ok else "failed"
        error = None
        if status == "failed" and returncode == 0:
            error = "Command exited 0 but produced no output file."
        return set_status(status, finished_at=_now(), returncode=returncode,
                          error=error, detail="")
    except OSError as exc:
        try:
            log_path.write_text(f"{exc}\n", encoding="utf-8")
        except OSError:
            pass
        return set_status("failed", finished_at=_now(), error=str(exc)[:500], detail="")
    finally:
        store._unregister(job_id)


def start_record(store, record, on_update=None):
    """Run a record on a daemon thread; cancel via the returned handle."""
    thread = threading.Thread(target=run_record, args=(store, record, on_update),
                              daemon=True)
    thread.start()
    return JobHandle(store, record["id"], thread)


def open_with_default(path):
    """Open a file/folder with the OS default application."""
    path = Path(path)
    if sys.platform == "win32":
        os.startfile(str(path))  # noqa: S606 - user-chosen local path
    elif sys.platform == "darwin":
        from processes import spawn_external
        spawn_external(["open", str(path)], close_fds=True)
    else:
        from processes import spawn_external
        spawn_external(["xdg-open", str(path)], close_fds=True)


def show_job_manager(parent, store):
    import tkinter as tk
    from tkinter import ttk, messagebox

    window = tk.Toplevel(parent)
    window.title("Job manager")
    window.geometry("880x470")
    body = ttk.Frame(window, padding=20)
    body.pack(fill="both", expand=True)
    ttk.Label(body, text="Job manager", style="Title.TLabel").pack(anchor="w")
    ttk.Label(body, text=("Durable records for long-running Hub work: status, log and "
                          "output survive a Hub restart; records left running by a "
                          "closed Hub are marked interrupted. Cancel only reaches "
                          "jobs running in this session. Opening a folder does not "
                          "import anything - import outputs into Kdenlive yourself."),
              wraplength=800).pack(anchor="w", pady=8)
    status_var = tk.StringVar(value=f"{len(store.list())} job(s) in {store.directory}")
    ttk.Label(body, textvariable=status_var, wraplength=800).pack(anchor="w")
    listing = tk.Listbox(body, height=12)
    listing.pack(fill="both", expand=True, pady=8)
    ids = []

    def refresh():
        ids.clear()
        listing.delete(0, "end")
        for record in store.list():
            ids.append(record["id"])
            created = (record.get("created_at") or "")[11:19]
            detail = f"  {record['detail']}" if record.get("detail") else ""
            listing.insert("end", f"{record['status']:12s} {record['kind']:14s} "
                                  f"{created}  {record['label']}{detail}")
        status_var.set(f"{len(ids)} job(s) in {store.directory}")

    def selected():
        chosen = listing.curselection()
        return store.get(ids[chosen[0]]) if chosen else None

    def cancel_selected():
        record = selected()
        if not record:
            return
        status_var.set("Cancelled." if store.cancel(record["id"])
                       else "That job is not running in this session.")

    def open_log():
        record = selected()
        if record and record.get("log") and Path(record["log"]).is_file():
            try:
                open_with_default(record["log"])
            except OSError as exc:
                messagebox.showerror("Job manager", str(exc), parent=window)

    def open_output_folder():
        record = selected()
        if not record:
            return
        target = Path(record["output"]) if record.get("output") else Path(record["log"])
        folder = target if target.is_dir() else target.parent
        try:
            open_with_default(folder)
        except OSError as exc:
            messagebox.showerror("Job manager", str(exc), parent=window)

    def reveal_selected():
        record = selected()
        if not record:
            return
        try:
            shown = reveal_output(record)
            status_var.set(f"Revealed {shown}")
        except OSError as exc:
            messagebox.showerror("Job manager", str(exc), parent=window)

    def copy_output_path():
        record = selected()
        target = output_path_of(record)
        if target is None and record and record.get("output"):
            target = Path(record["output"])
        if target is None:
            status_var.set("This job has no recorded output path.")
            return
        window.clipboard_clear()
        window.clipboard_append(str(target))
        window.update_idletasks()
        status_var.set(f"Copied output path: {target}")

    row = ttk.Frame(body)
    row.pack(fill="x")
    ttk.Button(row, text="Refresh", command=refresh).pack(side="left")
    ttk.Button(row, text="Cancel selected", command=cancel_selected).pack(side="left", padx=8)
    ttk.Button(row, text="Open log", command=open_log).pack(side="left")
    ttk.Button(row, text="Open output folder", command=open_output_folder).pack(side="left", padx=8)
    ttk.Button(row, text="Reveal output", command=reveal_selected).pack(side="left")
    ttk.Button(row, text="Copy output path", command=copy_output_path).pack(side="left", padx=8)
    refresh()

    def poll():
        try:
            if not window.winfo_exists():
                return
        except tk.TclError:
            return
        refresh()
        window.after(1000, poll)

    window.after(1000, poll)
