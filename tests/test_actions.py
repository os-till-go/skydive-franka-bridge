"""Offline action selection, provenance and read-only HTTP queries."""
import os
import unittest

from aiohttp.test_utils import AioHTTPTestCase

from archive import action_ranges, nearest_index, sample_action
from panel import create_app


class ActionSelection(unittest.TestCase):
    def setUp(self):
        self.item = dict(
            id="r03_ep06", side="right", offline_checks="pass", review_reasons=[], open_frame=10,
            rows=dict(landmarks=dict(start=10, pregrasp=11, closed=13, release_start=14, release=15),
                      q=[[i] * 20 for i in range(6)], limit=[False] * 6,
                      close=dict(progress=[0, .25, 1]), release=dict(progress=[0, 1])),
            checks={source: {field: dict(intervals=[]) for field in ("state", "action")}
                    for source in ("device", "library", "retarget")})

    def test_only_reviewed_sources(self):
        item = self.item
        self.assertEqual(set(action_ranges(item)), {"open", "pregrasp", "wrap", "release"})
        item["checks"]["retarget"]["action"]["intervals"] = [[12, 13]]
        self.assertEqual(set(action_ranges(item)), {"open"})
        item["rows"]["limit"][0] = True
        self.assertFalse(action_ranges(item))
        item["rows"]["limit"][0] = False
        item["checks"]["retarget"]["action"]["intervals"] = [[10, 10]]
        self.assertFalse(action_ranges(item))
        item["checks"]["retarget"]["action"]["intervals"] = []
        item["id"] = "right_01"
        self.assertEqual(set(action_ranges(item)), {"open"})
        item["checks"] = None
        self.assertFalse(action_ranges(item))

    def test_nearest_original_frame(self):
        item = self.item
        item["actions"] = action_ranges(item)
        self.assertEqual(sample_action(item, "wrap", .4)["state"], [2] * 20)
        self.assertEqual(sample_action(item, "wrap", .4)["progress"], .25)
        self.assertEqual(sample_action(item, "wrap")["frame"], 13)
        self.assertEqual(sample_action(item, "release")["frame"], 15)
        self.assertEqual(nearest_index([0, .5, .5, 1, 1], .75), 1)
        self.assertEqual(nearest_index([0, .5, .5, 1, 1], 1), 4)
        for progress in (True, -1, 2, "0", float("nan"), float("inf")):
            with self.assertRaises(ValueError):
                sample_action(item, "wrap", progress)
        for name in ("open", "pregrasp"):
            with self.assertRaises(ValueError):
                sample_action(item, name, 0)


class ActionHTTP(AioHTTPTestCase):
    headers = {"Host": "127.0.0.1:28960"}

    async def get_application(self):
        return create_app(templates=os.environ.get("WUJI_TEMPLATES"))

    async def test_unknown_action(self):
        for path in ("both/wrap", "right/close", "left/home"):
            self.assertEqual((await self.client.get("/actions/"+path, headers=self.headers)).status, 404)
        if not os.environ.get("WUJI_TEMPLATES"):
            self.assertEqual((await self.client.get("/actions/right/open", headers=self.headers)).status, 404)

    @unittest.skipUnless(os.environ.get("WUJI_TEMPLATES"), "Requires a reviewed recording export")
    async def test_action_queries(self):
        items = await (await self.client.get("/archive", headers=self.headers)).json()
        if not any(x["checks"] for x in items):
            self.skipTest("No device review")
        clips = {(x["side"], x["id"]): x for x in items}
        for side, opened, template, wrap, release in (
            ("left", ("l05_ep06", 839), "l02_ep22", (1168, 1222), (1437, 1595)),
            ("right", ("r03_ep06", 1970), "r03_ep06", (1991, 2046), (2192, 2227)),
        ):
            base = f"/actions/{side}/"
            for name, (source, frame) in (("open", opened), ("pregrasp", (template, wrap[0]))):
                result = await (await self.client.get(base+name, headers=self.headers)).json()
                rows = clips[side, source]["rows"]
                self.assertEqual((result["template"], result["frame"]), (source, frame))
                self.assertEqual(result["state"], rows["q"][frame-rows["landmarks"]["start"]])
                self.assertIsNone(result["progress"])
                self.assertIsNone(result["requested"])
                self.assertFalse(result["hardware_enabled"])
            item = clips[side, template]
            rows = item["rows"]
            for name, phase, bounds in (("wrap", "close", wrap), ("release", "release", release)):
                result = await (await self.client.get(base+name, headers=self.headers)).json()
                self.assertEqual((result["start"], result["end"]), bounds)
                self.assertEqual(result["frame"], bounds[1])
                for k, index in enumerate(rows[phase]["index"]):
                    sample = sample_action(item, name, k/100)
                    self.assertEqual(sample["frame"], rows["landmarks"]["start"]+index)
                    self.assertEqual(sample["state"], rows["q"][index])
                    self.assertEqual(sample["requested"], k/100)
                    self.assertEqual(sample["progress"], rows[phase]["progress"][index-rows[phase]["offset"]])
                    self.assertFalse(sample["hardware_enabled"])
                    self.assertFalse(sample["preferred"])
                res = await self.client.get(base+name+"?progress=0.375", headers=self.headers)
                self.assertEqual(await res.json(), sample_action(item, name, .375))
            for path in ("open?progress=0", "pregrasp?progress=1", "wrap?progress=nan",
                         "wrap?progress=-1", "release?progress=2", "wrap?progress=",
                         "wrap?progress=0&progress=1", "release?frame=10"):
                res = await self.client.get(base+path, headers=self.headers)
                self.assertEqual(res.status, 400, path)
            self.assertEqual((await self.client.post(base+"wrap", headers=self.headers)).status, 405)


@unittest.skipUnless(os.environ.get("WUJI_TEMPLATES"), "Requires full recordings")
class SourceClocks(unittest.TestCase):
    def setUp(self):
        try:
            import audit_actions
        except ModuleNotFoundError as exc:
            if exc.name not in ("hand_pose_library", "numpy"):
                raise
            self.skipTest("Requires NumPy and the hand library on PYTHONPATH")
        self.audit = audit_actions

    def test_recording_rates(self):
        from pathlib import Path
        root = Path(os.environ["WUJI_TEMPLATES"])
        if not (root/"review.json").is_file():
            self.skipTest("No review")
        report = self.audit.audit(root)
        self.assertFalse(report["hardware_enabled"])
        actions = {(x["side"], x["name"]): x for x in report["actions"]}
        self.assertEqual(len(actions), 8)
        self.assertNotIn("state", actions["left", "open"])
        right = actions["right", "release"]
        self.assertEqual(right["state"]["frames"], [2198, 2199])
        self.assertAlmostEqual(right["state"]["peak_rad_s"], 2.583, places=3)
        self.assertEqual(right["action"]["repeated_frames"], [2200, 2202])
        left = actions["left", "wrap"]
        self.assertAlmostEqual(left["action"]["largest_gap_ms"], 67.413, places=3)
        self.assertEqual(left["action"]["largest_gap_frames"], [1204, 1205])

    def test_invalid_clocks(self):
        import numpy as np
        frames = np.arange(3)
        angles = np.zeros((3, 20))
        for stamps in ([1, 3, 2], [1, 1, 1]):
            with self.assertRaises(ValueError):
                self.audit.timing(angles, np.array(stamps), frames)
        angles[2, 0] = 1
        with self.assertRaises(ValueError):
            self.audit.timing(angles, np.array([1, 2, 2]), frames)
