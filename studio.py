"""Local rolling capture and commissioning for two cameras."""
import argparse
from collections import deque
import csv
from dataclasses import dataclass
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import shutil
from pathlib import Path
from secrets import token_urlsafe
import threading
import time
import webbrowser

import cv2 as cv
import numpy as np

from commission import Calibration
from motion_gate import MotionGate
from session import VIEWS, open_camera


@dataclass(frozen=True)
class Frame:
    t: float
    jpeg: bytes
    motion: float
    size: tuple


class Buffer:
    """Bound compressed storage per view by both age and bytes."""

    def __init__(self, seconds=10, limit=256 * 1024**2):
        self.seconds, self.limit = seconds, limit
        self.frames = deque()
        self.used = 0

    def add(self, frame):
        if self.frames and frame.t <= self.frames[-1].t:
            raise ValueError("Nonmonotone arrival")
        if len(frame.jpeg) > self.limit:
            raise ValueError("Frame exceeds buffer")
        self.frames.append(frame)
        self.used += len(frame.jpeg)
        while self.used > self.limit or frame.t - self.frames[0].t > self.seconds:
            self.used -= len(self.frames.popleft().jpeg)

    def stats(self, now, gap_s=.025):
        if not self.frames:
            return dict(state="Waiting")
        last = self.frames[-1]
        dt = np.diff([f.t for f in self.frames])
        span = last.t - self.frames[0].t
        return dict(state="Stale" if now - last.t > .5 else "Live",
                    size=last.size, frames=len(self.frames), seconds=round(span, 2),
                    fps=round(len(dt)/span, 1) if span else None,
                    p95_ms=round(float(np.percentile(dt, 95))*1000, 1) if span else None,
                    gaps=int((dt > gap_s).sum()), mib=round(self.used/1024**2, 1))


def snapshot(buffers, now):
    if any(not b.frames or now-b.frames[-1].t > .5 for b in buffers.values()):
        raise ValueError("Wait for both live streams")
    lo = max(b.frames[0].t for b in buffers.values())
    hi = min(b.frames[-1].t for b in buffers.values())
    result = {v: [f for f in b.frames if lo <= f.t <= hi] for v,b in buffers.items()}
    if any(len(frames) < 2 for frames in result.values()):
        raise ValueError("Insufficient overlap")
    start = max(frames[0].t for frames in result.values())
    end = min(frames[-1].t for frames in result.values())
    if end-start < 1:
        raise ValueError("Wait for one second of overlap")
    return result


def save_take(folder, take):
    folder.mkdir(mode=0o700, parents=True, exist_ok=False)
    origin = min(frames[0].t for frames in take.values())
    for view, frames in take.items():
        with (folder/f"{view}.mjpg").open("xb") as stream, (
                folder/f"{view}.csv").open("x", newline="") as csv_file:
            writer = csv.writer(csv_file)
            writer.writerow(["arrival_s", "offset", "bytes", "motion"])
            for frame in frames:
                writer.writerow([frame.t-origin, stream.tell(), len(frame.jpeg), frame.motion])
                stream.write(frame.jpeg)


class Rig:
    def __init__(self, cameras, seconds):
        self.demo = cameras is None
        self.cameras = cameras or [None, None]
        self.buffers = {v: Buffer(seconds) for v in VIEWS}
        self.lock = threading.Lock()
        self.saving = threading.Lock()
        self.stop = threading.Event()
        self.errors = {}
        self.jobs = []
        self.auto = False
        self.note = ""
        self.gate = MotionGate()
        self.board_lock = threading.Lock()
        self.calibration = Calibration(Path("sessions")/datetime.now().strftime("rig-%Y%m%d-%H%M%S-%f"))

    def start(self):
        for view, camera in zip(VIEWS, self.cameras):
            job = threading.Thread(target=self.worker, args=(view, camera), daemon=True)
            self.jobs.append(job)
            job.start()

        monitor = threading.Thread(target=self.monitor, daemon=True)
        self.jobs.append(monitor)
        monitor.start()

    def monitor(self):
        while not self.stop.wait(.05):
            with self.lock:
                if not self.auto:
                    continue
                now = time.monotonic()
                buffers = list(self.buffers.values())
                if self.errors or any(not b.frames or now-b.frames[-1].t > .15
                                      or b.frames[-1].t-b.frames[0].t < 1.8 for b in buffers):
                    self.gate.reset()
                    continue
                motion = [max((f.motion for f in list(b.frames)[-24:] if now-f.t < .10),
                              default=0) for b in buffers]
                onset = self.gate.start
                triggered = self.gate.step(now, *motion)
            if triggered:
                try:
                    name = self.save(onset=onset)
                    note = "Motion candidate saved. Replay with python session.py review "+name
                except (OSError, ValueError) as exc:
                    note = "Candidate skipped. "+str(exc)
                with self.lock:
                    self.note = note

    def command(self, action):
        if action in ("enable", "disable"):
            with self.lock:
                if action == "enable" and self.board_lock.locked():
                    raise ValueError("Wait for calibration to finish.")
                if action == "enable" and self.buffers["face"].seconds < 4:
                    raise ValueError("Restart with at least four seconds of buffer.")
                self.auto = action == "enable"
                self.gate.reset()
                if self.auto:
                    self.note = ""
            return "Motion capture enabled." if self.auto else "Motion capture off."
        if self.demo:
            raise ValueError("Board calibration requires physical cameras.")
        if not self.board_lock.acquire(blocking=False):
            raise ValueError("Calibration already busy.")
        try:
            with self.lock:
                if self.auto:
                    raise ValueError("Turn off motion capture before calibration.")
                if self.errors:
                    raise ValueError("Check camera errors.")
                now = time.monotonic()
                pairs = []
                for view in VIEWS:
                    frames = self.buffers[view].frames
                    if not frames or now-frames[-1].t > .15:
                        raise ValueError("Wait for both cameras.")
                    old = next((f for f in reversed(frames) if frames[-1].t-f.t >= .3), None)
                    if old is None or frames[-1].t-old.t > .5:
                        raise ValueError("Wait for stable streams.")
                    pairs.append((old, frames[-1]))
            if action == "pair":
                return self.calibration.add(pairs)
            return self.calibration.fit()
        finally:
            self.board_lock.release()

    def worker(self, view, camera):
        cap = prev = None
        try:
            if not self.demo:
                cap = open_camera(camera)
            while not self.stop.is_set():
                if self.demo:
                    if self.stop.wait(1/30):
                        break
                    t = time.monotonic()
                    gray = demo_frame(t, view)
                else:
                    ok, image = cap.read()
                    t = time.monotonic()
                    if not ok:
                        raise RuntimeError("Camera read failed")
                    gray = cv.cvtColor(image, cv.COLOR_BGR2GRAY) if image.ndim == 3 else image
                thumb = cv.resize(gray, (80, 45), interpolation=cv.INTER_AREA)
                motion = 0 if prev is None else cv.mean(cv.absdiff(prev, thumb))[0]
                prev = thumb
                ok, jpeg = cv.imencode(".jpg", gray, [cv.IMWRITE_JPEG_QUALITY, 90])
                if not ok:
                    raise RuntimeError("JPEG encoding failed")
                frame = Frame(t, jpeg.tobytes(), round(motion, 5), gray.shape[::-1])
                with self.lock:
                    self.buffers[view].add(frame)
        except Exception as exc:
            with self.lock:
                self.errors[view] = str(exc)
        finally:
            if cap is not None:
                cap.release()

    def status(self):
        with self.lock:
            now = time.monotonic()
            views = {v: b.stats(now, .075 if self.demo else .025) for v,b in self.buffers.items()}
            for v, error in self.errors.items():
                views[v] = dict(state="Error", error=error)
            return dict(views=views, demo=self.demo, cameras=self.cameras,
                        auto=self.auto, note=self.note, armed=self.gate.armed,
                        calibration=self.calibration.status())

    def save(self, onset=None):
        if not self.saving.acquire(blocking=False):
            raise ValueError("Already saving")
        try:
            with self.lock:
                if self.errors:
                    raise ValueError("Check camera errors")
                if onset is not None and not self.auto:
                    raise ValueError("Motion capture disabled.")
                take = snapshot(self.buffers, time.monotonic())
            name = ("demo-" if self.demo else "take-") + datetime.now().strftime("%Y%m%d-%H%M%S-%f")
            if onset is not None:
                if any(frames[0].t > onset-.5 for frames in take.values()):
                    raise ValueError("Insufficient lead-in. Increase the rolling buffer.")
                name = "candidate-"+name
                required = sum(len(f.jpeg) for frames in take.values() for f in frames)
                if shutil.disk_usage(Path.cwd()).free < required + 2*1024**3:
                    self.command("disable")
                    raise ValueError("Low disk space. Automatic capture turned off.")
            save_take(Path("sessions")/name, take)
            return name
        finally:
            self.saving.release()


def demo_frame(t, view):
    image = np.full((360, 640), 29, np.uint8)
    for x in range(0, 640, 40):
        cv.line(image, (x, 0), (x, 359), 43)
    for y in range(0, 360, 40):
        cv.line(image, (0, y), (639, y), 43)
    phase = min(t % 6, 1.5)
    angle = 1.75*np.sin(phase*2*np.pi/1.5)
    width = 139 if view == "face" else 65
    point = (320+int(width*np.sin(angle)), 145+int(139*np.cos(angle)))
    cv.ellipse(image, (320, 145), (width, 139), 0, -10, 190, 89, 1, cv.LINE_AA)
    cv.line(image, (320, 145), point, 190, 3, cv.LINE_AA)
    cv.circle(image, point, 26, 245, -1, cv.LINE_AA)
    cv.putText(image, "SIMULATED", (22, 334), cv.FONT_HERSHEY_SIMPLEX, .5, 160)
    return image


def handler(rig, prefix):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def reply(self, data, mime="application/json", status=200):
            self.send_response(status)
            self.send_header("Content-Type", mime)
            self.send_header("Cache-Control", "no-store")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("X-Frame-Options", "DENY")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            if self.path == prefix:
                return self.reply(Path(__file__).with_name("studio.html").read_bytes(),
                                  "text/html; charset=utf-8")
            if self.path == prefix+"status":
                return self.reply(json.dumps(rig.status()).encode())
            for view in VIEWS:
                if self.path == prefix+view:
                    with rig.lock:
                        frames = rig.buffers[view].frames
                        data = frames[-1].jpeg if frames else None
                    if data:
                        return self.reply(data, "image/jpeg")
                    return self.reply(b"", "image/jpeg", 204)
            self.send_error(404)

        def do_POST(self):
            action = self.path.removeprefix(prefix)
            if (not self.path.startswith(prefix) or action not in
                    {"save", "enable", "disable", "pair", "fit"} or
                    self.headers.get("X-Swing") != action):
                return self.send_error(403)
            try:
                if action != "save":
                    return self.reply(json.dumps(dict(message=rig.command(action))).encode())
                return self.reply(json.dumps(dict(name=rig.save())).encode())
            except (ValueError, OSError, cv.error) as exc:
                return self.reply(json.dumps(dict(error=str(exc))).encode(), status=409)
    return Handler


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--demo", action="store_true")
    source.add_argument("--cameras", nargs=2, type=int, metavar=("FACE", "LINE"))
    parser.add_argument("--seconds", type=int, default=10, choices=range(2, 31))
    args = parser.parse_args()
    if args.cameras and (min(args.cameras) < 0 or len(set(args.cameras)) != 2):
        parser.error("Use two distinct nonnegative camera indices")
    rig = Rig(args.cameras, args.seconds)
    prefix = "/"+token_urlsafe(24)+"/"
    with ThreadingHTTPServer(("127.0.0.1", 0), handler(rig, prefix)) as server:
        server.daemon_threads = False
        url = f"http://127.0.0.1:{server.server_port}{prefix}"
        print(url, flush=True)
        rig.start()
        try:
            webbrowser.open(url)
            server.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            rig.stop.set()
            for job in rig.jobs:
                job.join(timeout=2)


if __name__ == "__main__":
    main()
