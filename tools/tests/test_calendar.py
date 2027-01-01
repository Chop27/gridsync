"""Tests for the calendar updater. No network: pages are small excerpts."""
from __future__ import annotations

import copy
import json
import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "custom_components" / "gridsync")]

import update_calendar as uc  # noqa: E402
from calendar_sync import engine, lengths, others, sources  # noqa: E402
from calendar_sync.common import NotPublished, SourceError  # noqa: E402

NOW = datetime(2027, 4, 1, 6, tzinfo=timezone.utc)


def event(start="2027-04-09", end="2027-04-11", race="2027-04-11T11:00:00Z", name="Imola", rnd=None, **sessions):
    found = {k: {"start": v, "end": None} for k, v in sessions.items()}
    if race:
        found["race"] = {"start": race, "end": None}
    return {
        "round": rnd, "name": name, "track": "T", "location": "L", "flag": "F",
        "start_date": start, "end_date": end, "sessions": found, "tz": "Europe/Rome",
    }


def merge(state, official, now=NOW, second=None, key="wec"):
    log = []
    engine.merge_series(key, state, copy.deepcopy(official), second, now, log)
    return log


def formula_page(start="2027-03-14T18:00:00", offset="+03:00", public="2027-03-14T15:00", desc="Race", end="2027-03-14T20:00:00"):
    return (
        '{"startDate":"' + public + ':00.000Z"} "race":{"meetingSessions":[{"description":"' + desc
        + '","startTime":"' + start + '","endTime":"' + end + '","gmtOffset":"' + offset
        + '","sessionType":"Race","timezone":"Asia/Bahrain"}]} "meetingNumber":"1" "meetingName":"Bahrain Grand Prix"'
    )


def aco_page(day="26", local="11:00 AM", stamp=1821924000):
    return (
        f'<div class="ff-normal fw-extrabold fs-5 mb-6">September {day}<sup>th</sup></div>'
        '<div class="fw-bold lh-sm ">Free Practice 1</div> <div class="x"> <em>TBC</em></div>'
        '<div class="fw-bold lh-sm ">Race</div> <div class="x"> '
        f'<span data-local="{local}" data-timestamp="{stamp}">x</span></div>'
        '"name": "WEC 6 Hours of Fuji 2027", "startDate": "2027-09-26T11:00:00+02:00"'
    )


class Readers(unittest.TestCase):
    def test_formula_converts_track_time(self):
        got = sources.parse_formula("f1", formula_page(), "bahrain")
        self.assertEqual(got["sessions"]["race"], {"start": "2027-03-14T15:00:00Z", "end": None})
        self.assertEqual((got["start_date"], got["round"]), ("2027-03-14", 1))

    def test_formula_rejects_wrong_offset_and_contradiction(self):
        with self.assertRaises(SourceError):
            sources.parse_formula("f1", formula_page(offset="+01:00"), "bahrain")
        with self.assertRaises(SourceError):
            sources.parse_formula("f1", formula_page(public="2027-03-14T18:00"), "bahrain")

    def test_formula_omits_tbc_and_impossible_end(self):
        page = formula_page(start="2027-03-14T00:00:00", public="2027-03-13T21:00")
        self.assertEqual(sources.parse_formula("f1", page, "x")["sessions"], {})
        page = formula_page(desc="Practice 2", end="2027-03-14T18:00:00")
        self.assertIsNone(sources.parse_formula("f1", page, "x")["sessions"]["practice2"]["end"])

    def test_wec_uses_timestamp_not_the_wrong_hidden_offset(self):
        got = sources.parse_aco("wec", aco_page(), "6-hours-of-fuji-2027", 2027)
        self.assertEqual(got["sessions"], {
            "race": {"start": "2027-09-26T02:00:00Z", "end": "2027-09-26T08:00:00Z"}})
        with self.assertRaises(SourceError):
            sources.parse_aco("wec", aco_page(local="01:00 PM"), "6-hours-of-fuji-2027", 2027)

    def test_indycar_time_windows_and_double_header(self):
        page = "Weekend Schedule Sunday, May 30 10:00AM ET NTT INDYCAR SERIES - Race 12:00PM ET NTT INDYCAR SERIES - Race Highlights Results Find Local Radio"
        got = sources.parse_indycar(page, "Indianapolis-500", 2027)
        self.assertEqual(got["sessions"]["race"]["start"], "2027-05-30T16:00:00Z")
        page = "Weekend Schedule Saturday, Aug 28 3:30PM ET NTT INDYCAR SERIES - Race 1 Results Sunday, Aug 29 1:00PM ET NTT INDYCAR SERIES - Race 2 Results Find Local Radio"
        for heat, start in (("1", "2027-08-28T19:30:00Z"), ("2", "2027-08-29T17:00:00Z")):
            got = sources.parse_indycar(page, f"Milwaukee-Race{heat}", 2027)
            self.assertEqual(got["sessions"]["race"]["start"], start)
            self.assertEqual(got["start_date"], start[:10])
        with self.assertRaises(SourceError):
            sources.parse_indycar(page.replace(" ET ", " CT "), "Milwaukee-Race1", 2027)

    def test_nls_double_header(self):
        got = sources.parse_nls("NLS 4: 7 August 2027 (6-hour race) NLS 5 &amp; 6: 11/12 September 2027 (double-header)", 2027)
        self.assertEqual([e["start_date"] for e in got.values()], ["2027-08-07", "2027-09-11", "2027-09-12"])

    def test_nascar_placeholder_is_not_midnight(self):
        race = {"race_id": 1, "race_type_id": 1, "race_name": "DAYTONA 500", "track_name": "D",
                "date_scheduled": "2027-02-21T00:00:00", "schedule": []}
        self.assertEqual(sources.parse_nascar([race], 2027)["2027-1"]["sessions"], {})

    def test_fia_cancelled(self):
        item = ('<div class="event-item past{}"><div class="day">12</div> <div class="month">Nov</div>'
                '<div class="day">15</div> <div class="month">Nov</div><div class="event-name cell">Rally X</div>')
        got = sources.parse_fia(item.format(" cancelled") + item.format(""), 2027)
        self.assertEqual([e["cancelled"] for e in got], [True, False])


class Wiki(unittest.TestCase):
    F2 = ("{| class=x\n! Round\n! Circuit\n! nowrap| Sprint race\n! nowrap| Feature race\n|-\n! 1\n"
          "| nowrap|{{flagicon|BHR}} [[Bahrain International Circuit]], [[Sakhir]]{{efn|x<ref>y</ref>}}\n"
          "| 13 March\n| 14 March\n|}")
    IMSA = ("{| class=x\n|-\n! {{Tooltip|Rnd.|Round}}\n! Race\n! Length\n! Classes\n! Circuit\n! Location\n! Date\n"
            "|- style=y\n! 1\n| [[A|Rolex 24]]\n|align=center| 24 hours\n|align=center| All\n| [[Daytona]]\n| [[X, Florida]]\n| January %s\n|}")

    def test_f2_dates(self):
        got = sources.parse_wiki("f2", self.F2, 2027)["2027-round1"]
        self.assertEqual((got["start_date"], got["end_date"], got["track"], got["flag"]),
                         ("2027-03-12", "2027-03-14", "Bahrain International Circuit", "🇧🇭"))

    def test_imsa_timetable_only_on_the_right_day(self):
        got = sources.parse_wiki("imsa", self.IMSA % "30/31", 2027)
        self.assertEqual(got["2027-round1"]["sessions"]["race"]["start"], "2027-01-30T18:40:00Z")
        self.assertEqual(engine.check_event(got["2027-round1"]), [])
        self.assertEqual(engine.check_event(got["2027-roar"]), [])
        got = sources.parse_wiki("imsa", self.IMSA % "23/24", 2027)
        self.assertEqual(got["2027-round1"]["sessions"], {})

    def test_switch_to_official_site_and_never_back(self):
        state = {}
        wiki = {"r1": {**event(), "origin": "wikipedia"}}
        merge(state, wiki, key="f2")
        merge(state, {"monza": event()}, key="f2")
        self.assertEqual(list(state["events"]), ["monza"])
        with self.assertRaises(ValueError):
            merge(state, wiki, key="f2")
        self.assertEqual(list(state["events"]), ["monza"])

    def test_f2_and_f3_only_on_f1_weekends(self):
        f1 = {"imola": event(), "monza": event("2027-09-03", "2027-09-05", None)}
        good, bad = event(), event("2027-04-16", "2027-04-18", None)
        today, log = NOW.date(), []
        official = {"a": {**good, "origin": "wikipedia"}, "b": {**bad, "origin": "wikipedia"}, "c": bad}
        engine.hold_off_f1("f2", official, {}, f1, today, log)
        self.assertEqual(list(official), ["a", "c"])  # its own site is believed, and reported
        self.assertEqual(len(log), 2)
        official = {"b": {**bad, "origin": "wikipedia"}}
        engine.hold_off_f1("f2", official, {"b": good}, f1, today, log)
        self.assertEqual(official, {"b": None})  # the stored date stays


class Moto(unittest.TestCase):
    @staticmethod
    def feed(offset="+0700", name="FP1"):
        def row(short, start, end, cls="MGP", kind="SESSION"):
            return {"type": kind, "shortname": short, "category": {"acronym": cls}, "status": "NOT-STARTED",
                    "date_start": f"2027-03-{start}:00{offset}", "date_end": f"2027-03-{end}:00{offset}"}
        return json.dumps([{"kind": "TEST"}, {
            "kind": "GP", "id": "x", "name": "PT GRAND PRIX OF THAILAND ", "sequence": 1, "country": "TH",
            "time_zone": "ASIA/BANGKOK", "status": "NOT-STARTED",
            "date_start": "2027-03-05T08:00:00+07:00", "date_end": "2027-03-07T18:00:00+07:00",
            "circuit": {"name": "Chang International Circuit", "city": "Tambon Isan", "country": "Thailand"},
            "broadcasts": [row(name, "05T12:00", "05T12:45"), row("RAC", "07T15:00", "07T15:00"),
                           row("RAC", "07T12:00", "07T12:00", "MT3"), row("SHOW", "07T16:00", "07T16:10", kind="MEDIA"),
                           row("RAC1", "06T17:00", "06T17:00", "BWC")]}])

    def test_each_class_gets_its_own_sessions(self):
        got = sources.parse_moto("motogp", self.feed(), 2027)["x"]
        self.assertEqual(got["sessions"], {
            "practice1": {"start": "2027-03-05T05:00:00Z", "end": "2027-03-05T05:45:00Z"},
            "race": {"start": "2027-03-07T08:00:00Z", "end": None}})
        self.assertEqual((got["name"], got["location"], got["flag"]),
                         ("Grand Prix of Thailand", "Buriram, Thailand", "🇹🇭"))
        self.assertEqual(engine.check_event(got), [])
        self.assertEqual(list(sources.parse_moto("moto3", self.feed(), 2027)["x"]["sessions"]), ["race"])

    def test_refuses_what_it_does_not_understand(self):
        for bad in (self.feed(offset="+0100"), self.feed(name="XYZ")):
            with self.assertRaises(sources.SourceError):
                sources.parse_moto("motogp", bad, 2027)


class Engine(unittest.TestCase):
    def setUp(self):
        self.state = {"events": {}}
        merge(self.state, {"a": event(), "b": event("2027-04-23", "2027-04-25", "2027-04-25T11:30:00Z", "Silverstone")})

    def test_reading_the_same_page_twice_changes_nothing(self):
        before = copy.deepcopy(self.state)
        self.assertEqual(merge(self.state, {"a": event(), "b": None}), [])
        self.assertEqual(self.state, before)

    def test_new_session_is_published_at_once(self):
        merge(self.state, {"a": event(practice1="2027-04-09T09:00:00Z"), "b": None})
        self.assertIn("practice1", self.state["events"]["a"]["sessions"])

    def test_moved_race_needs_two_looks(self):
        moved = {"a": event(race="2027-04-11T13:00:00Z"), "b": None}
        race = lambda: self.state["events"]["a"]["sessions"]["race"]["start"]
        merge(self.state, moved)
        merge(self.state, moved, NOW + timedelta(minutes=10))
        self.assertEqual(race(), "2027-04-11T11:00:00Z")
        merge(self.state, moved, NOW + timedelta(hours=6))
        self.assertEqual(race(), "2027-04-11T13:00:00Z")

    def test_second_source_confirms_at_once_and_never_blocks(self):
        moved = {"a": event(race="2027-04-11T13:00:00Z"), "b": None}
        merge(self.state, moved, second={(4, 11, 13, 0)})
        self.assertEqual(self.state["events"]["a"]["sessions"]["race"]["start"], "2027-04-11T13:00:00Z")
        back = {"a": event(), "b": None}
        for hours in (6, 12):
            merge(self.state, back, NOW + timedelta(hours=hours), {(4, 11, 13, 0)})
        self.assertEqual(self.state["events"]["a"]["sessions"]["race"]["start"], "2027-04-11T11:00:00Z")

    def test_race_missing_for_three_days_is_removed(self):
        for day in range(3):
            self.assertIn("b", self.state["events"])
            merge(self.state, {"a": None}, NOW + timedelta(days=day))
        self.assertNotIn("b", self.state["events"])

    def test_one_day_glitch_is_forgotten(self):
        merge(self.state, {"a": None})
        merge(self.state, {"a": None, "b": None}, NOW + timedelta(days=1))
        self.assertNotIn("missing", self.state["events"]["b"])

    def test_empty_list_is_a_broken_page(self):
        with self.assertRaises(ValueError):
            merge(self.state, {})

    def test_cancelled_race_needs_two_looks(self):
        gone = {"a": {**event(), "cancelled": True}, "b": None}
        merge(self.state, gone)
        self.assertIn("a", self.state["events"])
        merge(self.state, gone, NOW + timedelta(hours=6))
        self.assertNotIn("a", self.state["events"])
        self.assertEqual(self.state["events"]["b"]["round"], 1)

    def test_implausible_times_are_refused(self):
        for bad in (event(race="2027-04-11T01:00:00Z"), event(race="2027-04-13T11:00:00Z"),
                    event(practice1="2027-04-11T12:00:00Z")):
            merge(self.state, {"a": bad, "b": None})
            self.assertEqual(self.state["events"]["a"]["sessions"]["race"]["start"], "2027-04-11T11:00:00Z")


def item(day="2027-04-11", race=None, name="Imola", **extra):
    return {"name": name, "days": [day, day], "race": race, "sessions": {}, "url": "", "read": False, **extra}


class Others(unittest.TestCase):
    """ESPN and motorsportscalendar.com: they check, and fill in only where nothing is official."""

    def judge(self, items, key="wec", today=NOW, **kw):
        return others.judge(key, event(**kw), {"espn": items}, today.date())[0]

    def test_verdicts(self):
        self.assertEqual(self.judge([item(race="2027-04-11T11:05:00Z")]), "confirmed")
        self.assertEqual(self.judge([item(race="2027-04-11T15:00:00Z")]), "to_check")
        self.assertEqual(self.judge([item("2027-05-30")]), "to_check")
        self.assertIsNone(self.judge([item()]))
        self.assertIsNone(self.judge([item(race="2027-04-11T15:00:00Z")], today=NOW - timedelta(days=60)))

    def test_one_backer_outweighs_one_objection(self):
        late, here = [item("2027-04-25")], [item()]
        for backers, expected in ((here, None), ([item(race="2027-04-11T11:00:00Z")], "confirmed")):
            got = others.judge("indycar", event(), {"espn": late, "motorsportscalendar": backers}, NOW.date())
            self.assertEqual(got[0], expected)

    def test_known_paris_clock_mistake_still_counts_as_agreement(self):
        fuji = event("2027-04-09", "2027-04-11", "2027-04-11T02:00:00Z")
        fuji["tz"] = "Asia/Tokyo"
        same_clock = {"motorsportscalendar": [item(race="2027-04-11T09:00:00Z")]}
        self.assertEqual(others.judge("wec", fuji, same_clock, NOW.date())[0], "confirmed")
        self.assertEqual(others.judge("f1", fuji, same_clock, NOW.date())[0], "to_check")

    def test_espn_midnight_is_not_a_time(self):
        def row(when):
            return {"name": "Race", "competitions": [{"date": when}]}
        got = others.parse_espn(json.dumps({"events": [row("2027-07-18T04:00Z"), row("2027-11-21T04:30Z")]}))
        self.assertEqual((got[0]["race"], got[0]["days"]), (None, ["2027-07-18", "2027-07-18"]))
        self.assertEqual((got[1]["race"], got[1]["days"][0]), ("2027-11-21T04:30:00Z", "2027-11-20"))

    def test_fills_only_a_gap_and_official_replaces_it(self):
        sources_ = {"espn": [item(race="2027-04-11T11:00:00Z")]}

        def go(state, race, checks, hours=0):
            log = []
            new = {"a": {**event(race=race), "tz": "America/New_York"}}
            engine.merge_series("nascar", state, new, None, NOW + timedelta(hours=hours), log, checks)
            return state["events"]["a"]
        sources_["espn"][0]["race"] = "2027-04-11T18:00:00Z"
        state = {}
        got = go(state, None, sources_)
        self.assertEqual((got["sessions"]["race"]["start"], got["provisional"]), ("2027-04-11T18:00:00Z", "espn"))
        self.assertEqual(engine.upcoming(state["events"], NOW.date())[0]["status"], "provisional")
        self.assertIn("race", go(state, None, {}, 6)["sessions"])  # the source is down
        got = go(state, "2027-04-11T19:00:00Z", sources_, 7)  # official: used at once
        self.assertEqual((got["sessions"]["race"]["start"], got.get("provisional")), ("2027-04-11T19:00:00Z", None))
        self.assertEqual(got["status"], "to_check")

    def test_order_of_the_stand_ins(self):
        first, second = ([item(race=f"2027-04-11T{h}:00:00Z")] for h in (18, 19))
        old = None
        for checks, source, hour in (
            ({"espn": second}, "espn", 19),
            ({"espn": second, "motorsportscalendar": first}, "motorsportscalendar", 18),
            ({"espn": second}, "motorsportscalendar", 18),  # the first is down: its time stays
        ):
            new = {**event(race=None), "tz": "America/New_York"}
            engine.fill_gap("nascar", new, old, checks, NOW.date())
            self.assertEqual((new["provisional"], new["sessions"]["race"]["start"][11:13]), (source, str(hour)))
            old = new

    def lead(self, events, items, series="wrc"):
        log = []
        others.lead(series, events, items, NOW.date(), log)
        return log

    def test_without_official_source_wikipedia_gives_way(self):
        def rally(start="2027-05-06", end="2027-05-09"):  # Thursday to Sunday
            return {**event(start, end, None, "Rally Islas Canarias"), "origin": "wikipedia"}
        same, moved = {"2027-round5": rally()}, {"2027-round5": rally()}
        self.assertEqual(self.lead(same, [item("2027-05-05", name="WRC Rally Islas Canarias", url="x/1")]), [])
        self.assertEqual(same, {"2027-round5": rally()})
        self.lead(moved, [item("2027-05-19", name="WRC Rally Islas Canarias", url="x/1")])
        self.assertEqual((moved["2027-round5"]["start_date"], moved["2027-round5"]["end_date"]), ("2027-05-20", "2027-05-23"))
        self.assertEqual(len(moved), 1)

    def test_season_or_race_that_wikipedia_does_not_have(self):
        rows = [item("2027-05-05", name="WRC Safari Rally Kenya", url="x/a", circuit="Kenya"),
                item("2027-06-02", name="WRC Rally Japan", url="x/b", circuit="Japan")]
        events = {}
        self.lead(events, rows)
        self.assertEqual([(s, e["round"], e["start_date"], e["flag"]) for s, e in events.items()],
                         [("2027-round1", 1, "2027-05-06", "🇰🇪"), ("2027-round2", 2, "2027-06-03", "🇯🇵")])
        known = {"2027-round1": {**events["2027-round1"], "origin": "wikipedia"}}
        self.lead(known, rows)
        self.assertEqual(set(known), {"2027-round1", "2027-extra-b"})

    def test_two_that_agree_outvote_the_most_trusted(self):
        a, b, c = (event(race=f"2027-04-11T{t}:00Z") for t in ("18:00", "19:00", "19:05"))
        self.assertEqual(others.choose([("first", a), ("second", b), ("third", c)])[0], "second")
        self.assertEqual(others.choose([("first", a), ("second", b)])[0], "first")
        self.assertEqual(others.choose([("first", b), ("second", a), ("third", c)])[0], "first")

    def test_no_stand_in_at_an_unlikely_hour_or_for_wec(self):
        early = [item(race="2027-04-11T11:00:00Z")]
        plain = {**event(race=None), "tz": "America/New_York"}
        self.assertIsNone(others.stand_in("nascar", plain, early, NOW.date()))
        self.assertIsNone(others.stand_in("wec", event(race=None), early, NOW.date()))
        friday = [item("2027-04-09", race="2027-04-09T23:00:00Z")]  # a support race that day
        self.assertIsNone(others.stand_in("nascar", plain, friday, NOW.date()))

    def test_rally_days(self):
        stages = [f"2027-04-{d:02}T{h:02}:00:00Z" for d, h in
                  ((8, 17), (9, 7), (9, 9), (9, 12), (10, 7), (10, 9), (11, 7), (11, 11))]
        rally = {**event("2027-04-08", "2027-04-11", None), "flag": "🇮🇹"}
        got = others.stand_in("wrc", rally, [item("2027-04-08", stages=stages)], NOW.date())["sessions"]
        self.assertEqual(
            {k: v["start"][8:13] for k, v in got.items()},
            {"day1": "08T17", "day2": "09T07", "day3": "10T07", "power_stage": "11T11"})
        self.assertIsNone(others.stand_in("wrc", rally, [item("2027-04-08", stages=stages[:5])], NOW.date()))

    def test_alert_is_sent_once_after_a_second_look(self):
        state, wrong = {}, {"espn": [item(race="2027-04-11T15:00:00Z")]}
        sent = []
        for hours in (0, 1, 6, 12):
            now = NOW + timedelta(hours=hours)
            engine.merge_series("f1", state, {"a": event()}, None, now, [], wrong)
            sent.append(engine.new_alerts("f1", state["events"], now, []))
        self.assertEqual(sent, [False, False, True, False])


class Lengths(unittest.TestCase):
    def ends(self, series, e):
        return {k: (s["end"], s.get("estimated")) for k, s in lengths.with_ends(series, e).items()}

    def test_practice_gets_the_usual_length_and_the_rest_stays_open(self):
        e = event(practice1="2027-04-09T08:00:00Z", qualifying="2027-04-10T12:00:00Z")
        before = copy.deepcopy(e)
        self.assertEqual(self.ends("f1", e), {
            "practice1": ("2027-04-09T09:00:00Z", True), "qualifying": (None, None), "race": (None, None)})
        self.assertEqual(e, before)

    def test_an_end_from_the_source_wins(self):
        e = event(race=None, practice1="2027-04-09T08:00:00Z")
        e["sessions"]["practice1"]["end"] = "2027-04-09T08:40:00Z"
        self.assertEqual(self.ends("f1", e), {"practice1": ("2027-04-09T08:40:00Z", None)})

    def test_an_estimate_never_runs_into_the_next_session(self):
        e = event(race=None, practice1="2027-04-09T08:00:00Z", qualifying="2027-04-09T08:45:00Z")
        self.assertEqual(self.ends("f1", e)["practice1"][0], "2027-04-09T08:45:00Z")

    def test_timed_races(self):
        for series, name, track, hours in (
            ("wec", "Qatar 1812km", "T", 10), ("imsa", "Mobil 1 Twelve Hours of Sebring", "T", 12),
            ("nls", "NLS 1", "T", 4), ("nls", "NLS 4 (6h)", "T", 6), ("gtwce", "24 Hours of Spa", "T", 24),
            ("gtwce", "GTWCE Circuit Paul Ricard", "Circuit Paul Ricard", 6), ("imsa", "Chevrolet Grand Prix", "T", None),
            ("nascar", "Pennzoil 400", "T", None), ("indycar", "Wurth 250", "T", None),
        ):
            e = {**event(name=name), "track": track}
            end = (datetime(2027, 4, 11, 11) + timedelta(hours=hours)).strftime("%Y-%m-%dT%H:%M:%SZ") if hours else None
            self.assertEqual(self.ends(series, e)["race"][0], end, name)

    def test_imsa_length_comes_with_the_list(self):
        e = {**event(name="Chevrolet Grand Prix"), "race_minutes": 160}
        self.assertEqual(self.ends("imsa", e)["race"], ("2027-04-11T13:40:00Z", True))

    def test_indycar_practice_stays_open(self):
        e = event(race=None, practice1="2027-04-09T08:00:00Z")
        self.assertEqual(self.ends("indycar", e)["practice1"][0], None)

    def test_a_rally_is_live_from_its_first_day_to_its_last(self):
        japan = {**event("2027-06-03", "2027-06-06", None), "flag": "🇯🇵", "tz": None}
        self.assertEqual(lengths.live_window("wrc", japan),
                         {"start": "2027-06-02T15:00:00Z", "end": "2027-06-06T14:59:00Z"})
        self.assertIsNone(lengths.live_window("wrc", {**japan, "flag": "🏁"}))
        self.assertIsNone(lengths.live_window("f1", japan))
        japan["sessions"] = {k: {"start": f"2027-06-0{d}T01:00:00Z", "end": None}
                             for d, k in ((3, "shakedown"), (4, "day1"), (6, "power_stage"))}
        row = engine.upcoming({"x": japan}, NOW.date(), "wrc")[0]
        self.assertEqual(list(row["sessions"]), ["shakedown", "day1", "power_stage"])
        self.assertEqual(row["live_window"]["end"], "2027-06-06T14:59:00Z")


class Run(unittest.TestCase):
    def schedule(self):
        return {"version": "2027.4.1.1", "last_updated": "2027-04-01T00:00:00Z", "series": {
            k: {"name": k, "short_name": k, "logo": "l", "color": "c", "events": []} for k in uc.SERIES}}

    def run_with(self, state, readers, now=NOW, schedule=None):
        def missing(key, year, only=None):
            raise NotPublished("none")
        table = {k: readers.get(k, missing) for k in sources.READERS}
        with mock.patch.object(sources, "READERS", table), \
                mock.patch.object(sources, "read_second", lambda key: None), \
                mock.patch.object(uc, "read_others", lambda *a: {}), \
                mock.patch.object(sources, "read_fia", side_effect=NotPublished("none")):
            return uc.run(schedule or self.schedule(), state, now, True)

    def test_publish_then_outage_keeps_data_and_alarms_after_three_days(self):
        def good(key, year, only=None):
            return {"a": event(end="2027-04-11")}

        def down(key, year, only=None):
            raise SourceError("HTTP 503")
        state = {}
        first, _, alarm = self.run_with(state, {"wec": good})
        self.assertEqual(first["version"], "2027.4.1.2")
        self.assertEqual(len(first["series"]["wec"]["events"]), 1)
        self.assertFalse(alarm)
        for day, expected in ((1, False), (2, False), (4, True)):
            later, _, alarm = self.run_with(state, {"wec": down}, NOW + timedelta(days=day), first)
            self.assertEqual(later, first)
            self.assertEqual(alarm, expected)

    def test_unreadable_next_season_does_not_stop_this_one(self):
        def read(key, year, only=None):
            if year == 2028:
                raise SourceError("HTTP 403")
            return {"a": event("2027-10-09", "2027-10-10", None)}
        new, log, alarm = self.run_with({}, {"wec": read}, datetime(2027, 9, 14, tzinfo=timezone.utc))
        self.assertEqual(len(new["series"]["wec"]["events"]), 1)
        self.assertFalse(alarm or any("could not be read" in line for line in log))

    def test_past_race_rolls_off_and_three_remain(self):
        rows = {str(n): event(f"2027-04-{d:02}", f"2027-04-{d:02}", None, f"R{n}") for n, d in enumerate((2, 9, 16, 23, 30), 1)}
        state = {}
        read = {"wec": lambda key, year, only=None: copy.deepcopy(rows)}
        first, _, _ = self.run_with(state, read)
        later, _, _ = self.run_with(state, read, NOW + timedelta(days=3), first)
        self.assertEqual([e["round"] for e in later["series"]["wec"]["events"]], [2, 3, 4])


if __name__ == "__main__":
    unittest.main()
