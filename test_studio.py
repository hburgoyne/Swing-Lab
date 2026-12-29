import json
from pathlib import Path
import tempfile
import threading
import time
import unittest
from unittest.mock import patch
from urllib.request import Request, urlopen
from urllib.error import HTTPError

import cv2 as cv
import numpy as np

from session import VIEWS, index
from studio import Buffer, Frame, Rig, ThreadingHTTPServer, handler, save_take, snapshot


def sample(t):
    return Frame(t, b"abc", 0, (2, 2))


class StudioTests(unittest.TestCase):
    def test_bounds_and_diagnostics(self):
        buf = Buffer(1, 6)
        for t in [0, .5, .54]:
            buf.add(sample(t))
        self.assertEqual(buf.used, 6)
        self.assertEqual(buf.stats(.55)["gaps"], 1)
        self.assertAlmostEqual(buf.stats(.55)["fps"], 25)
        self.assertEqual(buf.stats(2)["state"], "Stale")
        buf.add(sample(2))
        self.assertEqual(len(buf.frames), 1)
        with self.assertRaises(ValueError):
            buf.add(sample(2))

    def test_shared_clock_and_no_overwrite(self):
        buffers = {v: Buffer() for v in VIEWS}
        for t in range(20):
            buffers["face"].add(sample(t/10))
            buffers["line"].add(sample(t/10+.02))
        with self.assertRaises(ValueError):
            snapshot(buffers, 4)
        take = snapshot(buffers, 2)
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp)/"take"
            save_take(folder, take)
            self.assertAlmostEqual(index(folder, "face")[0][0], .08)
            self.assertEqual(index(folder, "line")[0][0], 0)
            with self.assertRaises(FileExistsError):
                save_take(folder, take)

    def test_failed_camera(self):
        rig = Rig([0, 1], 3)
        with patch("studio.open_camera", side_effect=RuntimeError("unavailable")):
            rig.worker("line", 1)
        self.assertEqual(rig.status()["views"]["line"]["state"], "Error")
        with self.assertRaises(ValueError):
            rig.save()

    def test_demo_and_replay(self):
        rig = Rig(None, 3)
        rig.start()
        try:
            deadline = time.monotonic()+5
            while time.monotonic() < deadline:
                if all(v.get("seconds", 0) > 1.25 for v in rig.status()["views"].values()):
                    break
                time.sleep(.05)
            with tempfile.TemporaryDirectory() as temp:
                with patch("studio.Path", return_value=Path(temp)):
                    name = rig.save()
                for view in VIEWS:
                    folder = Path(temp)/name
                    rows = index(folder, view)
                    data = (folder/f"{view}.mjpg").read_bytes()
                    for _, start, n in rows:
                        image = cv.imdecode(np.frombuffer(data[start:start+n], np.uint8), 0)
                        self.assertEqual(image.shape, (360, 640))
        finally:
            rig.stop.set()
            for job in rig.jobs:
                job.join(2)
                self.assertFalse(job.is_alive())

    def test_loopback_routes(self):
        rig = Rig(None, 3)
        with ThreadingHTTPServer(("127.0.0.1", 0), handler(rig, "/test/")) as server:
            url = f"http://127.0.0.1:{server.server_port}/test/"
            job = threading.Thread(target=server.serve_forever)
            job.start()
            try:
                with urlopen(url, timeout=2) as reply:
                    self.assertIn(b"Camera check", reply.read())
                with urlopen(url+"status", timeout=2) as reply:
                    self.assertTrue(json.load(reply)["demo"])
                for headers, code in [({}, 403), ({"X-Swing": "save"}, 409)]:
                    with self.assertRaises(HTTPError) as error:
                        urlopen(Request(url+"save", data=b"", headers=headers), timeout=2)
                    self.assertEqual(error.exception.code, code)
            finally:
                server.shutdown()
                job.join()
