"""Tests for the session states. No network: answers are excerpts of real ones."""
from __future__ import annotations

import asyncio
import importlib.util
import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

try:
    import aiohttp  # noqa: F401
except ImportError:  # GitHub's updater has no need for it
    sys.modules["aiohttp"] = mock.MagicMock(ClientError=OSError)

PATH = Path(__file__).resolve().parents[2] / "custom_components" / "gridsync" / "live.py"
spec = importlib.util.spec_from_file_location("gridsync_live", PATH)
live = importlib.util.module_from_spec(spec)
sys.modules["gridsync_live"] = live
spec.loader.exec_module(live)

START = datetime(2027, 3, 14, 15, tzinfo=timezone.utc)


def at(minutes):
    return START + timedelta(minutes=minutes)


def session(minutes=0, end=None):
    text = lambda m: at(m).strftime("%Y-%m-%dT%H:%M:%SZ")  # noqa: E731
    return {"start": text(minutes), "end": text(end) if end else None}


class States(unittest.TestCase):
    def play(self, series, sessions, key, answers, until=400):
        """Runs the clock minute by minute. Returns when it was asked and when it ended."""
        tracker, asked = live.LiveTracker(None), []

        async def reader(http, *args):
            minute = len(asked) and asked[-1]
            found = [a for m, a in answers if m <= minute]
            if found and isinstance(found[-1], Exception):
                raise found[-1]
            return found[-1] if found else None

        states = {}
        with mock.patch.dict(live.SOURCES, {series: (reader,)}):
            for minute in range(-5, until):
                due = tracker.due(series, sessions, at(minute))
                if due:
                    asked.append(minute)
                    asyncio.run(tracker.ask(series, sessions, due, at(minute)))
                states[minute] = tracker.state(series, sessions, key, at(minute))
        self.assertEqual(states[-1], "upcoming")
        self.assertEqual(states[0], "live")
        last = max(m for m, s in states.items() if s == "live") + 1
        return asked, last

    def test_fixed_sessions_follow_the_clock_and_ask_nobody(self):
        self.assertEqual(self.play("f1", {"practice1": session(0, 60)}, "practice1", []), ([], 60))
        self.assertEqual(self.play("imsa", {"race": session(0, 160)}, "race", []), ([], 160))

    def test_race_ends_when_the_source_says_so(self):
        asked, ended = self.play("f1", {"race": session()}, "race", [(0, "running"), (92, "finished")])
        self.assertEqual((asked, ended), ([85, 95], 95))

    def test_a_long_red_flag_keeps_it_live(self):
        asked, ended = self.play("f1", {"race": session()}, "race", [(0, "running"), (178, "finished")])
        self.assertEqual((len(asked), ended), (11, 185))

    def test_without_an_answer_the_planned_end_counts(self):
        for answer in ([], [(0, ValueError("down"))], [(0, "running"), (90, OSError("down"))]):
            _, ended = self.play("f1", {"race": session()}, "race", answer)
            self.assertEqual(ended, 130)
        _, ended = self.play("f1", {"qualifying": session(0, 60)}, "qualifying", [])
        self.assertEqual(ended, 80)

    def test_a_source_stuck_on_running_does_not_stay_live_forever(self):
        asked, ended = self.play("f1", {"race": session()}, "race", [(0, "running")])
        self.assertEqual(ended, 290)
        self.assertLess(len(asked), 22)

    def test_qualifying_is_looked_at_twice(self):
        asked, ended = self.play("f1", {"qualifying": session(0, 60)}, "qualifying",
                                 [(0, "finished"), (62, "running"), (75, "finished")])
        self.assertEqual((asked, ended), ([57, 67, 77, 87], 77))

    def test_the_next_session_closes_the_one_before(self):
        both = {"qualifying1": session(0, 15), "qualifying2": session(25, 40)}
        self.assertEqual(self.play("motogp", both, "qualifying1", [(0, "running")])[1], 25)

    def test_describe_keeps_the_schedule_and_adds_the_state(self):
        tracker = live.LiveTracker(None)
        got = tracker.describe("f2", {"feature_race": session()}, at(10))
        self.assertEqual(got, {"feature_race": {**session(), "state": "live"}})
        self.assertEqual(tracker.describe("f1", {}, at(0)), {})


class Rally(unittest.TestCase):
    """Live as a whole: the window is open from minute 0 to 7000."""

    def test_sessions_follow_each_other_until_the_window_closes(self):
        window = session(0, 7000)
        sessions = {"shakedown": session(800), "day1": session(2300), "power_stage": session(6500)}
        tracker = live.LiveTracker(None)
        for minute, expected in (
            (-1, (False, [])), (0, (True, [])), (1500, (True, ["shakedown"])), (2300, (True, ["day1"])),
            (6999, (True, ["power_stage"])), (7000, (False, [])),
        ):
            rows = tracker.describe("wrc", sessions, at(minute), window)
            on = [k for k, row in rows.items() if row["state"] == "live"]
            self.assertEqual((live.in_window(window, at(minute)), on), expected, minute)
        self.assertEqual({row["state"] for row in rows.values()}, {"finished"})
        self.assertFalse(live.in_window(None, START))


class Answers(unittest.TestCase):
    def test_f1(self):
        info = {"SessionStatus": "Finalised", "StartDate": "2027-03-14T18:00:00", "GmtOffset": "03:00:00"}
        self.assertEqual(live.parse_f1(info, START), "finished")
        self.assertEqual(live.parse_f1({**info, "SessionStatus": "Aborted"}, START), "running")
        self.assertEqual(live.parse_f1({**info, "StartDate": "2027-03-14T10:00:00", "GmtOffset": "-05:00:00"}, START), "finished")
        self.assertIsNone(live.parse_f1(info, at(-1440)))

    def test_f2(self):
        def feeds(value, said="2027-03-14T16:02:20.712", name="Feature Race"):
            return {"sessionfeed": [said, {"Value": value}], "racedetailsfeed": [said, {"Session": name}]}
        self.assertEqual(live.parse_f2(feeds("Finalised"), "feature_race", START), "finished")
        self.assertEqual(live.parse_f2(feeds("Aborted", name="Feature Race 2"), "feature_race", START), "running")
        self.assertIsNone(live.parse_f2(feeds("Finalised"), "sprint_race", START))
        self.assertIsNone(live.parse_f2(feeds("Finalised", "2027-03-13T16:02:20.712"), "feature_race", START))

    def test_indycar(self):
        def beat(status, kind="Q", part="Q4.I", series="I"):
            return {"Series": series, "SessionType": kind, "SessionStatus": status, "preamble": part}
        for status, kind, part, key, want in (
            ("COLD", "Q", "Q4.I", "qualifying", "finished"), ("COLD", "Q", "Q2.I", "qualifying", None),
            ("GREEN", "Q", "Q2.I", "qualifying", "running"), ("CHECKERED", "R", "R.I", "race", "finished"),
            ("COLD", "P", "P1A.I", "practice1", None), ("COLD", "P", "P1C.I", "practice1", "finished"),
            ("COLD", "P", "P1.I", "qualifying", None),
        ):
            self.assertEqual(live.parse_indycar(beat(status, kind, part), at(60), key, START), want)
        self.assertIsNone(live.parse_indycar(beat("COLD", series="L"), at(60), "qualifying", START))
        self.assertIsNone(live.parse_indycar(beat("COLD"), at(-60), "qualifying", START))

    def test_nascar(self):
        def feed(flag, kind=3, series=1):
            return {"series_id": series, "run_type": kind, "flag_state": flag}
        self.assertEqual(live.parse_nascar(feed(3), "race", False), "running")
        self.assertEqual(live.parse_nascar(feed(4), "race", False), "finished")
        self.assertIsNone(live.parse_nascar(feed(9), "race", False))
        self.assertEqual(live.parse_nascar(feed(9), "race", True), "finished")
        self.assertIsNone(live.parse_nascar(feed(4, series=2), "race", False))
        self.assertEqual(live.parse_nascar(feed(9, -1, 0), "race", True), "finished")

    def test_moto(self):
        head = {"category": "Moto2", "session_shortname": "RAC", "datet": 20270314, "session_status_id": "F"}
        self.assertEqual(live.parse_moto(head, "moto2", "race", START, False), "finished")
        self.assertEqual(live.parse_moto({**head, "session_status_id": "S"}, "moto2", "race", START, False), "running")
        self.assertIsNone(live.parse_moto(head, "motogp", "race", START, False))
        self.assertEqual(live.parse_moto(head, "moto3", "race", START, True), "finished")
        self.assertIsNone(live.parse_moto({**head, "datet": 20270307}, "moto2", "race", START, False))

    def test_espn(self):
        def body(completed, state):
            return {"events": [{"competitions": [{"date": "2027-03-14T15:00Z", "status": {"type": {"completed": completed, "state": state}}}]}]}
        self.assertEqual(live.parse_espn(body(True, "post"), START), "finished")
        self.assertEqual(live.parse_espn(body(False, "in"), START), "running")
        self.assertIsNone(live.parse_espn(body(False, "pre"), START))
        self.assertIsNone(live.parse_espn(body(True, "post"), at(-600)))


if __name__ == "__main__":
    unittest.main()
