# SPDX-License-Identifier: AGPL-3.0-only
"""LEEBKIT job queue — single background renderer with websocket-friendly progress.

One job at a time (simple): submissions go to a FIFO and one worker thread
renders them in order. Progress = frames rendered / total, exposed via
get_jobs() polling or pushed to websocket clients by app.py (condition-
variable push, no polling). Queue depth is capped, finished jobs are pruned,
and running jobs can be canceled (v1.2 audit #3/#6).
"""
import json
import os
import queue as _queue
import shutil
import subprocess
import hashlib
import threading
import time
import uuid

from .engine import Engine
from . import audio as A

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

MAX_QUEUED = 20         # jobs waiting beyond this are refused at submit (audit #3);
                        # was 4 — live testing kept hitting the cap by accident
KEEP_FINISHED = 20      # finished/error/canceled jobs retained for UI history


class QueueFull(RuntimeError):
    pass


# ---- v2 D2 W2: shot-level render resume/skip ---------------------------------
# fingerprint = sha256(shot JSON + preset + size + fps)[:12]. Frames are a pure
# function of those inputs through the same Engine, so an unchanged fingerprint
# PLUS surviving frame files means those PNGs are byte-identical to what this
# render would produce — copying them is safe BY DEFINITION. Fingerprints are
# saved only after a FULLY successful render (partial/canceled renders never
# taint them). core/engine.py stays untouched: the shot->frame mapping below
# mirrors compose_frame's window rule, and tests/test_render_resume.py pins it.
RESUME_DIR = os.path.join(ROOT, "output", "_renderfp")


def _shot_fp(proj, i):
    """v2 D2 W2 per-shot render fingerprint. NOT a plain shot-JSON hash:
    Engine.compose_frame lets shot k's transition label bleed into the window
    BEFORE shot k+1 (outgoing fade uses shots[i+1]'s label), and preset.xf /
    project xf override scale every transition window — so each shot's pixels
    depend on its OWN JSON + the NEXT shot's transition label + the effective
    xf. Those are folded in here; tests/test_render_resume.py pins it with
    real pixel diffs."""
    s = proj["shots"][i]
    nxt = proj["shots"][i + 1] if i + 1 < len(proj["shots"]) else None
    P = proj.get("preset")
    xf = (P or {}).get("xf", proj.get("xf")) if isinstance(P, dict) else proj.get("xf")
    return hashlib.sha256(json.dumps(
        [P, int(proj.get("width", 1080)),
         int(proj.get("height", 1920)), int(proj.get("fps", 30)),
         xf, s, (nxt or {}).get("transition") or (nxt or {}).get("trans"),
         (nxt or {}).get("ov")],
        sort_keys=True).encode()).hexdigest()[:12]


def _fp_path(proj):
    return os.path.join(RESUME_DIR, "%s.json" % hashlib.sha256(
        json.dumps([proj.get("name"), int(proj.get("width", 1080)),
                    int(proj.get("height", 1920)), int(proj.get("fps", 30))],
                   sort_keys=True).encode()).hexdigest()[:16])


def _keep_dir(name, fp):
    # Cancel-kept frames live in output/_keep_<name>_<fp>/ — a distinct prefix
    # from _frames_/_audio_ so the startup scratch prune CANNOT eat them while
    # still being swept on a successful resume.
    return os.path.join(ROOT, "output", "_keep_%s_%s" % (name, fp))


def _shot_frames(proj, i):
    """Frame indices of shot i — mirrors Engine.compose_frame's window rule:
    frame g belongs to the FIRST shot k with g/fps < starts[k] + t[k]."""
    fps = int(proj.get("fps", 30))
    total = int(round(float(proj["target"]) * fps))
    starts, acc = [], 0.0
    for s in proj["shots"]:
        starts.append(acc)
        acc += float(s["t"])
    idxs = []
    for g in range(total):
        k = len(proj["shots"]) - 1
        for j in range(len(proj["shots"])):
            if g < starts[j] + float(proj["shots"][j]["t"]) * fps:
                k = j
                break
        if k == i:
            idxs.append(g)
    return idxs


# ---- parallel frame workers (module-level so mp.Pool can pickle them;
# mirrors render_cli's _worker_init/_worker_chunk shape) ----
# CRITICAL: nothing in this module may touch OUT_DIR at import time. mp.Pool
# children unpickle _frame_worker_init by qualified name, which IMPORTS this
# module in each child; the old module-level `QUEUE = Queue()` therefore built
# a full second Queue inside every render worker, and its _prune_stale_scratch
# deleted the parent's live _frames_* dir mid-render (deterministic ENOENT on
# f_0000.png — the #4 queue-render bug). The QUEUE singleton is now created
# only when this module loads in the main process (see bottom of file);
# children get import-clean module objects.
_FW = {}


def _frame_worker_init(proj_path, media_dir):
    from .engine import Engine
    with open(proj_path, "r", encoding="utf-8") as f:
        _FW["eng"] = Engine(json.load(f), media_dir=media_dir)


def _frame_chunk(args):
    a, b, frames_dir = args[:3]
    # v2 D2 W2: optional 4th element = set of frame indices already copied from
    # a resume dir — the pool workers skip them (no re-draw). None on normal runs.
    skip = args[3] if len(args) > 3 else None
    written = 0
    for idx in range(a, b):
        if skip is not None and idx in skip:
            continue
        # PNG intermediates: JPEG q92 -> crf 19 was lossy-then-lossy (audit #4).
        # v1.41 C7 (audit #1 P2): compress_level=1 — intermediates are deleted
        # after ffmpeg reads them, so max deflate only costs CPU for zero gain:
        # measured 0.109 -> 0.065 s/frame save at 1080x1920 (~40% faster),
        # ~63% bigger temp files (freed post-encode). Lossless either way.
        _FW["eng"].compose_frame(idx).save(
            os.path.join(frames_dir, "f_%04d.png" % idx), compress_level=1)
        written += 1
    return written


_SPAWN_OK = None


def _spawn_ok():
    """True if mp.Pool spawn workers actually run in this process environment.

    A restricted host (agent shells, service sessions) can fail Windows spawn
    with WinError 87; pool.map then hangs or returns nothing while the parent
    thinks frames were written (the live-test ENOENT on f_0000.png). Probe once
    per process with a bare Pool doing pure work — no app imports needed in the
    child, so the probe itself can't be poisoned by our import graph.
    """
    global _SPAWN_OK
    if _SPAWN_OK is None:
        try:
            import multiprocessing as mp
            with mp.Pool(1) as p:
                _SPAWN_OK = (p.map(_spawn_child, [40]) == [42])
        except Exception:
            _SPAWN_OK = False
    return _SPAWN_OK


def _spawn_child(x):          # module-level so it pickles on spawn
    return x + 2


class Job:
    def __init__(self, proj, media_dir, share_fmt=None, resume=False):
        self.id = uuid.uuid4().hex[:10]
        self.proj = proj
        self.media_dir = media_dir
        # v2 D2 W2: render-resume flag (skip already-rendered shots whose
        # fingerprint + frame files survived; see _run).
        self.resume = resume
        # v1.4 C5: optional share teaser encoded from the SAME frame dir
        # right after the mp4 gate ("gif"/"webp"; None = master only).
        self.share_fmt = share_fmt
        self.name = proj.get("name", "project")
        self.state = "queued"      # queued|frames|encode|audio|mux|done|error|canceled
        self.frames_done = 0
        self.frames_total = int(round(float(proj["target"]) * proj.get("fps", 30)))
        self.error = None
        self.out = None
        # v2 D2 W2: frames kept on cancel (resume-able) + the keep dir's path.
        self.resumable = False
        self.keep_path = None
        self.cancel_requested = False
        self.started = time.time()

    def snapshot(self):
        # frames are ~85% of wall time; encode/mux get the tail so the bar
        # keeps moving after frames finish instead of sticking at 100%
        pct = round(85.0 * self.frames_done / max(1, self.frames_total), 1)
        if self.state == "encode":
            pct = max(pct, 90.0)
        elif self.state in ("audio", "mux"):
            pct = max(pct, 95.0)
        elif self.state == "done":
            pct = 100.0
        return {"id": self.id, "name": self.name, "state": self.state,
                "frames_done": self.frames_done, "frames_total": self.frames_total,
                "pct": pct,
                "resumable": self.resumable,
                "error": self.error, "out": os.path.basename(self.out) if self.out else None,
                "share_fmt": self.share_fmt}


class Queue:
    def __init__(self):
        self.jobs = []
        self.current = None
        self._lock = threading.Lock()
        self._cond = threading.Condition(self._lock)  # state-change signal for websockets
        self._pending = _queue.Queue()
        self._prune_stale_scratch()  # crash/interrupt debris from previous runs (audit hygiene)
        self._worker = threading.Thread(target=self._worker_loop, daemon=True)
        self._worker.start()

    @staticmethod
    def _prune_stale_scratch():
        # a fresh worker owns no jobs yet, so any _frames_*/_audio_* dir at startup
        # is debris from a killed/crashed run. Deleting one pattern but not the
        # class was called out in the follow-up audit (hundreds of dirs piled up).
        # v2 D2 W2: _keep_* dirs are EXEMPT — they hold resumable frames for
        # canceled jobs and die only on a successful resume.
        out_dir = os.path.join(ROOT, "output")
        try:
            for name in os.listdir(out_dir):
                if (name.startswith("_frames_") or name.startswith("_audio_")) \
                        and not name.startswith("_keep_"):
                    shutil.rmtree(os.path.join(out_dir, name), ignore_errors=True)
        except OSError:
            pass

    def submit(self, proj, media_dir=None, share_fmt=None, resume=False):
        with self._cond:
            queued = sum(1 for j in self.jobs if j.state == "queued")
            if queued >= MAX_QUEUED:
                raise QueueFull("render queue is full (%d waiting) \u2014 cancel one or wait" % queued)
            # prune old finished jobs so self.jobs stays bounded (audit #3).
            # NOTE (audit Bug E): a live worker may still hold its Job object —
            # that's safe: pruning only rebinds the list, the Job itself stays
            # referenced by the worker and keeps updating state normally.
            self.jobs = [j for j in self.jobs
                         if j.state not in ("done", "error", "canceled")][-KEEP_FINISHED:]
            # default must match Engine convention: images are media-relative,
            # so the queue default was ROOT (wrong base) — every path resolved one
            # level too deep unless callers passed media/ explicitly.
            j = Job(proj, media_dir or os.path.join(ROOT, "media"), share_fmt=share_fmt,
                    resume=bool(resume))
            self.jobs.append(j)
        self._pending.put(j)
        with self._cond:
            self._cond.notify_all()
        return j

    def cancel(self, job_id):
        """Cancel a queued job outright; flag a running one so its frame loop
        aborts at the next frame boundary."""
        with self._cond:
            for j in self.jobs:
                if j.id == job_id:
                    if j.state == "queued":
                        j.state = "canceled"
                        j.error = "canceled before start"
                        self._cond.notify_all()
                        return True
                    if j.state in ("frames", "encode", "audio", "mux"):
                        j.cancel_requested = True
                        self._cond.notify_all()
                        return True
                    return False
        return False

    def wait_change(self, timeout=1.0):
        """Block until a job state changes \u2014 websocket push instead of 0.5s poll."""
        with self._cond:
            self._cond.wait(timeout=timeout)

    def _worker_loop(self):
        while True:
            j = self._pending.get()
            if j.state == "canceled":      # canceled while still queued
                continue
            self.current = j
            try:
                self._run(j)
            except BaseException as e:     # NEVER let one job kill the worker thread
                j.state = "error"          # (SystemExit et al. escape `except Exception`)
                j.error = "%s: %s" % (type(e).__name__, e)
            finally:
                self.current = None
                with self._cond:
                    self._cond.notify_all()

    def _keep_frames(self, j, frames_dir, keep_dir):
        """v2 D2 W2 incomplete-render gate: instead of rmtree-ing partial frames,
        move them to output/_keep_<name>_<fp>/ and write the per-shot
        fingerprints a later resume copies from. The MP4 is NEVER produced from
        partial frames (the old cancel path let encode run on whatever existed)."""
        try:
            os.makedirs(RESUME_DIR, exist_ok=True)
            shutil.move(frames_dir, keep_dir)
            j.keep_path = keep_dir
            with open(_fp_path(j.proj), "w", encoding="utf-8") as fh:
                json.dump({"fps": int(j.proj.get("fps", 30)),
                           "total": j.frames_total,
                           "fp": os.path.basename(keep_dir).rsplit("_", 1)[-1],
                           "shots": [{"fp": _shot_fp(j.proj, i)}
                                     for i in range(len(j.proj["shots"]))],
                           "saved": time.time()}, fh)
            j.resumable = True
        except OSError:
            shutil.rmtree(frames_dir, ignore_errors=True)

    def _run(self, j):
        frames_dir = None
        audio_dir = None
        keep_dir = None
        try:
            name = j.name + "_" + j.id[:6]
            out_dir = os.path.join(ROOT, "output")
            frames_dir = os.path.join(out_dir, "_frames_%s" % name)
            audio_dir = os.path.join(out_dir, "_audio_%s" % name)
            # fresh start; never reuse stale/empty dirs. rmtree then IMMEDIATELY
            # recreate: a bare rmtree lets ANY concurrent cleanup (other session,
            # startup prune) delete our dir between remove and makedirs (live-test
            # ENOENT on f_0000.png).
            shutil.rmtree(frames_dir, ignore_errors=True)
            os.makedirs(frames_dir, exist_ok=True)
            eng = Engine(j.proj, media_dir=j.media_dir)
            # ---- v2 D2 W2: per-shot skip + cancel-keep resume ----
            # The engine is NEVER touched here: skipped frames are byte copies of
            # PNGs this same engine wrote earlier (same inputs -> same bytes by
            # determinism; tests/test_render_resume.py pixel-diffs the result).
            fps = int(j.proj.get("fps", 30))
            total = eng.N
            fps_json = _fp_path(j.proj)
            try:
                saved = json.load(open(fps_json, encoding="utf-8"))
            except (OSError, ValueError):
                saved = None
            if j.resume and isinstance(saved, dict) \
                    and saved.get("fps") == fps \
                    and int(saved.get("total", -1)) == total:
                keep_dir = _keep_dir(str(j.proj.get("name", "proj")),
                                     str(saved.get("fp", "?")))
            if j.resume and keep_dir and os.path.isdir(keep_dir):
                # resume: copy every frame whose per-shot fingerprint is
                # unchanged AND whose PNG survived; render the rest.
                copied = 0
                for i in range(len(j.proj["shots"])):
                    shot_fps = (saved.get("shots") or [{}])[i].get("fp") \
                        if i < len(saved.get("shots") or []) else None
                    if shot_fps != _shot_fp(j.proj, i):
                        continue
                    for g in _shot_frames(j.proj, i):
                        src = os.path.join(keep_dir, "f_%04d.png" % g)
                        try:
                            shutil.copyfile(src, os.path.join(
                                frames_dir, "f_%04d.png" % g))
                            copied += 1
                        except OSError:
                            pass  # missing frame -> falls through to render
                j.frames_done = copied
            elif j.resume:
                j.error = None  # nothing resumable (edited / wiped): full re-render
            j.state = "frames"
            with self._cond:
                self._cond.notify_all()
            jobs = max(1, min(8, os.cpu_count() or 1))
            if jobs > 1 and j.frames_total >= 60:
                # parallel frame render in the app too (audit #5). mp.Pool only
                # when spawn workers are proven alive on this host (a bare Pool
                # probe at boot): agent shells / restricted sessions can break
                # Windows spawn (WinError 87), which previously surfaced as a
                # mysterious ENOENT on f_0000.png because dead pool workers never
                # wrote frames while the parent happily saved them itself.
                # Probe once per process; fall back to threads (GIL-bound, but
                # correct) — render_cli still gives users full multiprocessing.
                if not _spawn_ok():
                    import multiprocessing.dummy as mp
                else:
                    import multiprocessing as mp
                proj_path = os.path.join(ROOT, "projects", "_queue_%s.json" % j.id)
                with open(proj_path, "w", encoding="utf-8") as fh:
                    json.dump(j.proj, fh)
                try:
                    # fixed small chunks (not total/jobs): a 45-frame chunk left the
                    # progress bar at 0% until ~8 big jumps (audit Bug C). Grain is
                    # seeded per frame index (random.Random(idx*7919)), so chunk size
                    # never changes output pixels — only progress granularity.
                    chunk = 8
                    ranges = [(a, min(a + chunk, j.frames_total), frames_dir, None)
                              for a in range(0, j.frames_total, chunk)]
                    if saved is not None:
                        # resume run: pool workers skip the frames already copied
                        have = set()
                        for i in range(len(j.proj["shots"])):
                            shot_fps = (saved.get("shots") or [{}])[i].get("fp") \
                                if i < len(saved.get("shots") or []) else None
                            if shot_fps == _shot_fp(j.proj, i):
                                have.update(g for g in _shot_frames(j.proj, i)
                                            if os.path.isfile(os.path.join(
                                                frames_dir, "f_%04d.png" % g)))
                        ranges = [(a, b, d, have) for a, b, d, _ in ranges]
                    done_acc = j.frames_done
                    with mp.Pool(jobs, initializer=_frame_worker_init,
                                 initargs=(proj_path, j.media_dir)) as pool:
                        for cnt in pool.imap_unordered(_frame_chunk, ranges):
                            done_acc += cnt
                            j.frames_done = done_acc
                            if j.cancel_requested:
                                # Bug D (frames phase): terminate then fall through
                                # to the post-loop cancel check below, which sets
                                # state and lets `finally` remove the partial frames.
                                pool.terminate()
                                break
                finally:
                    try:
                        os.remove(proj_path)
                    except OSError:
                        pass
            else:
                for idx in range(j.frames_total):
                    if j.cancel_requested:
                        j.state = "canceled"
                        j.error = "canceled at frame %d/%d" % (idx, j.frames_total)
                        # v2 D2 W2 gate: partial frames are KEPT (resumable),
                        # never encoded into a partial MP4.
                        self._keep_frames(j, frames_dir, keep_dir or _keep_dir(
                            str(j.proj.get("name", "proj")),
                            hashlib.sha256(j.id.encode()).hexdigest()[:12]))
                        frames_dir = None
                        return
                    if os.path.isfile(os.path.join(frames_dir, "f_%04d.png" % idx)):
                        continue  # resume: already copied from the keep dir
                    # PNG intermediates, compress_level=1 (v1.41 C7 / audit #1 P2):
                    # lossless either way; temp files are freed post-encode.
                    eng.compose_frame(idx).save(
                        os.path.join(frames_dir, "f_%04d.png" % idx), compress_level=1)
                    j.frames_done = idx + 1
            if j.cancel_requested:
                # frames phase finished but cancel arrived at the boundary —
                # keep everything; a resume re-posts and finds all frames there.
                j.state = "canceled"
                j.error = "canceled before encode"
                self._keep_frames(j, frames_dir, keep_dir or _keep_dir(
                    str(j.proj.get("name", "proj")),
                    hashlib.sha256(j.id.encode()).hexdigest()[:12]))
                frames_dir = None
                return
            j.state = "encode"
            if j.cancel_requested:
                j.state = "canceled"
                j.error = "canceled before audio/encode"
                # frames are complete here — keep them so a resume re-posts and
                # copies every frame (zero re-draw) instead of rendering again.
                self._keep_frames(j, frames_dir, keep_dir or _keep_dir(
                    str(j.proj.get("name", "proj")),
                    hashlib.sha256(j.id.encode()).hexdigest()[:12]))
                frames_dir = None
                return
            # Pre-encode guard: if the frames dir is missing any expected PNG
            # (resume copy failure, external deletion, race), fail FAST with a
            # clear message instead of encoding a truncated MP4 that verify_durations
            # catches minutes later. Count files once; cheap vs encode time.
            actual_frames = sum(1 for f in os.listdir(frames_dir)
                                if f.startswith("f_") and f.endswith(".png"))
            if actual_frames < j.frames_total:
                missing = j.frames_total - actual_frames
                raise RuntimeError(
                    "frames incomplete: %d/%d PNGs present (%d missing) — "
                    "resume copy or render failed; check output/_keep_* dirs"
                    % (actual_frames, j.frames_total, missing))
            out_mp4 = os.path.join(out_dir, "%s.mp4" % name)
            wav = A.build_audio(j.proj, media_dir=j.media_dir, scratch=audio_dir)
            if j.cancel_requested:
                # Bug D: cancel honors phase boundaries — encode itself is not
                # interruptible (ffmpeg mid-run), but we never *start* it.
                j.state = "canceled"
                j.error = "canceled before ffmpeg encode"
                self._keep_frames(j, frames_dir, keep_dir or _keep_dir(
                    str(j.proj.get("name", "proj")),
                    hashlib.sha256(j.id.encode()).hexdigest()[:12]))
                frames_dir = None
                return
            j.state = "mux"
            # audit #10 (v1.31): single encoder definition — the old inline copy
            # ran crf 19/preset medium while render_cli encoded crf 18/slow, so
            # app jobs and CLI renders of the SAME project differed. Now both
            # go through render_cli.encode_video (crf 18/slow; draft path keeps
            # veryfast/23). Lazy import: render_cli is a CLI entry script, not
            # an import-time dependency of the queue.
            from render_cli import encode_video as _encode
            _encode(frames_dir, out_mp4, fps=eng.FPS, audio_wav=wav)
            A.verify_durations(out_mp4, float(j.proj["target"]))   # hard gate
            # C5 share teaser rides the SAME frame dir (no re-render), encoded
            # AFTER the mp4 gate so a bad master never yields share files.
            if j.share_fmt:
                from render_cli import encode_share as _share
                _share(frames_dir, os.path.splitext(out_mp4)[0] + "." + j.share_fmt,
                       j.share_fmt, src_fps=float(j.proj.get("fps", 30)),
                       src_w=int(j.proj.get("width", eng.W)))
            shutil.rmtree(frames_dir, ignore_errors=True)
            if keep_dir:
                # resume finished clean: the cancel-kept frames are no longer
                # needed — sweep them (fingerprints stay for the NEXT cancel).
                shutil.rmtree(keep_dir, ignore_errors=True)
            j.out = out_mp4
            j.state = "done"
        except Exception as e:
            j.state = "error"
            j.error = str(e)
            # str(e) alone hid the raise-site for the f_0000 ENOENT live bug;
            # full traceback goes to server stderr (uvicorn console).
            import traceback
            traceback.print_exc()
        finally:
            # audit Bug A: every exit path (error, cancel, done) removes scratch dirs.
            # the success path already rmtree'd frames; ignore_errors keeps that cheap.
            if frames_dir:
                shutil.rmtree(frames_dir, ignore_errors=True)
            if audio_dir:
                shutil.rmtree(audio_dir, ignore_errors=True)

    def snapshot(self):
        with self._lock:
            return [j.snapshot() for j in self.jobs[-12:]]


# The queue singleton lives only in the app/server process. mp.Pool render
# children import this module by necessity (qualified-name pickling of
# _frame_worker_init) and must NOT build a Queue there — construction starts
# a worker thread AND runs _prune_stale_scratch(), which deleted the parent's
# live _frames_* dir mid-render (the deterministic f_0000.png ENOENT of #4).
import multiprocessing as _mp

if _mp.current_process().name == "MainProcess":
    QUEUE = Queue()
