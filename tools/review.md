# GridSync Schedule — Persistent Gap Tracker

Living file. Read at Step 0.3 of every run, re-checked against primary during Step 1, pruned as
gaps get resolved. An event's absence from this file does not mean it's confirmed — only that no
known gap is currently tracked for it.

---

## wrc — WRC Rally Italia Sardegna (round 13), Alghero, Italy, 2026-10-01 to 2026-10-04
- **Unconfirmed:** Entire session timetable — not yet published (event 37 days out). Date/venue
  confirmed via Wikipedia only (wrc.com 403'd).
- **Secondary standing in:** Wikipedia (2026 WRC season list).
- **IANA zone / offset:** n/a — no times to convert yet.
- **Date first flagged:** 2026-08-25

## wec — 6 Hours of Barcelona (round 8) — REPLACES cancelled 8 Hours of Bahrain
- **Unconfirmed:** Full timetable is brand new (only one run of scrutiny). Practice1/2/3 are TBC
  on primary and were omitted entirely (not stubbed). Qualifying end is the same
  Q1/Hyperpole-complex estimate as the other two rounds.
- **Context:** Bahrain and the Qatar 1812km reschedule were both cancelled outright
  (FIA/FIAWEC announcement, 2026-07-28, regional security concerns). fiawec.com's Qatar page is
  still live (stale, not evidence Qatar survived) — corroborated cancelled via Motorsport.com and
  Yahoo Sports, both dated 2026-07-28.
- **Secondary standing in:** None yet — primary is the only source with Barcelona-specific coverage.
- **IANA zone / offset:** Europe/Madrid, +02:00 (CEST, in effect through 2026-10-25).
- **Worked example:** Hyperpole Hypercar start 12:50 CEST → 10:50 UTC; +15min estimate → 11:05 UTC
  end. Race start 12:00 CEST Oct 18 → 10:00 UTC; +6h named duration → 16:00 UTC end.
- **Date first flagged:** 2026-08-25

## wec — 6 Hours of Monza (round 9), Autodromo Nazionale Monza, 2026-11-06 to 2026-11-08 — season finale
- **Unconfirmed:** Entire session timetable — not yet published (37 days out). Date/venue from
  Wikipedia + 24h-lemans.com/FIA announcement of 2026-07-28. Emitted with `sessions: {}`.
- **Secondary standing in:** Wikipedia (2026 FIA WEC), FIA news release.
- **IANA zone / offset:** Europe/Rome, +01:00 from 2026-10-25 (CET, EU clocks change before this event).
- **Worked example:** N/A yet — once published, local − 1h.
- **Date first flagged:** 2026-09-30

## f2 — Lusail F2 (round 13), 2026-11-27 to 2026-11-29 / Yas Marina F2 (round 14), 2026-12-04 to 2026-12-06
- **Unconfirmed:** All session times — FIA's round pages list every session as TBC. Dates/venues
  are primary-confirmed (fiaformula2.com) and match F1's Qatar/Abu Dhabi weekends. Emitted with
  `sessions: {}`. F2 season ends at Abu Dhabi (14 rounds).
- **Secondary standing in:** None.
- **IANA zone / offset:** Asia/Qatar +03:00 (Lusail); Asia/Dubai +04:00 (Yas Marina).
- **Worked example:** N/A yet — once published, e.g. 14:00 Lusail local → 11:00Z.
- **Date first flagged:** 2026-09-30

## nascar — South Point 400 (R31, Las Vegas), Bank of America 400 (R32, Charlotte oval), Freeway Insurance 500 (R33, Phoenix)
- **Unconfirmed:** Everything is secondary-sourced (nascar.com 403). Race starts only —
  qualifying omitted: sources give a combined practice/qualifying block (Vegas Sat 4:30–6:30 PM ET,
  Charlotte Sat 1:00–3:00 PM ET) without the qualifying start, so no `qualifying` key was written.
  Phoenix race time: ESPN says 3:00 PM ET, Wikipedia says TBA — ESPN used. `start_date` is the
  Saturday (practice/qualifying day), matching earlier NASCAR entries.
- **Secondary standing in:** ESPN schedule, Jayski via search aggregation, Wikipedia (2026 NASCAR Cup Series).
- **IANA zone / offset:** America/New_York, −04:00 (EDT through 2026-11-01); sources quote ET.
- **Worked example:** Las Vegas race 5:30 PM EDT Oct 4 → 21:30Z. Charlotte 3:00 PM EDT → 19:00Z.
- **Date first flagged:** 2026-09-30

## imsa — Motul Petit Le Mans (round 11), Michelin Raceway Road Atlanta
- **Unconfirmed:** Full timetable, and sources still conflict. imsa.com 403s. Stored: qualifying
  14:15–15:35 EDT, race 12:05 EDT. Seen 2026-09-30: qualifying 14:20–15:35 ET and race 12:00 PM ET
  (search aggregation), race 12:10 PM (Porsche page, garbled date). Left unchanged — no source
  strong enough to override. Weekend may start Wed Sep 30 (per imsa.com listing); stored 10-01.
- **Secondary standing in:** Search aggregation, Porsche Motorsport.
- **IANA zone / offset:** America/New_York, −04:00 (EDT).
- **Worked example:** Race start 12:05 PM EDT Oct 3 → 16:05Z; 10h end rolls to 2026-10-04T02:10:00Z.
- **Date first flagged:** 2026-08-25 (conflict noted 2026-09-30)

## supercars — Bathurst 1000 (round 12), Mount Panorama Circuit
- **Unconfirmed:** Only the race start is stored (11:30 AEDT Sun Oct 11, per supercars.com and
  V8 Sleuth). The full track schedule (six practices, qualifying, Top Ten Shootout, 20-min warm-up)
  is published but could not be extracted this run — fill in next run.
- **Secondary standing in:** V8 Sleuth, supercars.com news.
- **IANA zone / offset:** Australia/Sydney, +11:00 (AEDT from 2026-10-04).
- **Worked example:** Race 11:30 AEDT Oct 11 − 11h → 2026-10-11T00:30:00Z.
- **Date first flagged:** 2026-08-25

## supercars — Gold Coast 500 (round 13), Surfers Paradise Street Circuit
- **Unconfirmed:** Full session timetable — not yet extracted/published.
- **Secondary standing in:** None.
- **IANA zone / offset:** Australia/Brisbane, +10:00 (no DST).
- **Worked example:** N/A yet — local − 10h.
- **Date first flagged:** 2026-08-25

## supercars — Penrite Oil Sandown 500 (round 14), 2026-11-06 to 2026-11-08
- **Unconfirmed:** Session timetable — not published. Date confirmed via supercars.com (moved a
  week earlier due to Caulfield clash). Emitted with `sessions: {}`. Adelaide Grand Final
  (Nov 26–29) is round 15 and not yet in the file (only 3 events kept).
- **Secondary standing in:** supercars.com news, Wikipedia.
- **IANA zone / offset:** Australia/Melbourne, +11:00 (AEDT).
- **Worked example:** N/A yet — local − 11h.
- **Date first flagged:** 2026-09-30

## btcc — Brands Hatch GP (round 11), season finale, 2026-10-10 to 2026-10-11
- **Unconfirmed:** Only Saturday practice (10:10–10:50) and qualifying (13:45–14:20) stored, from
  a search snippet of the Brands Hatch/BTCC round page (page itself 429/not extractable). Sunday
  qualifying race/races unknown, omitted. Note Wikipedia numbers rounds one lower (Brands = R10);
  file numbering left as is.
- **Secondary standing in:** Brands Hatch / btcc.net via search snippet.
- **IANA zone / offset:** Europe/London, +01:00 (BST through 2026-10-25).
- **Worked example:** Qualifying 13:45 BST → 12:45Z.
- **Date first flagged:** 2026-08-25

## gtwce — GTWCE Barcelona (round 9), Circuit de Barcelona-Catalunya
- **Unconfirmed:** Qualifying1/qualifying2 exact sub-group timings and practice1/practice2
  durations — primary's Barcelona page only shows ambiguous "Qualifying-type session"/"Pre-race
  session" labels; durations were inferred from the Zandvoort round's confirmed same-format
  pattern. Race1 (14:00 local) and Race2 (16:00 local) starts and their 1h duration are confirmed
  directly from primary plus GTWCE's own season regulation.
- **Secondary standing in:** None working — lightsouts.com/gtwce returned 404.
- **IANA zone / offset:** Europe/Madrid, +02:00 (CEST, in effect through 2026-10-25).
- **Worked example:** Qualifying1 group A 09:45 CEST − 2:00 = 07:45 UTC, 2026-10-03.
- **Date first flagged:** 2026-08-25

## gtwce — GTWCE Portimão (round 10), season finale, 2026-10-16 to 2026-10-18
- **Unconfirmed:** Only qualifying start (Fri 17:55) and race (Sat Oct 17, 17:00, moved from Sunday
  to avoid the WEC Barcelona clash) known; qualifying end and both practices unpublished — qualifying
  `end` is null, practices omitted. Race 3h duration per Endurance Cup format.
- **Secondary standing in:** GTWCE news release (api.gt-world-challenge-europe.com/news/3284), PitDebrief.
- **IANA zone / offset:** Europe/Lisbon, +01:00 (WEST through 2026-10-25).
- **Worked example:** Race 17:00 WEST Oct 17 − 1h → 2026-10-17T16:00:00Z, +3h → 19:00Z.
- **Date first flagged:** 2026-09-30

## elms — 4 Hours of Portimão (round 6) — season finale
- **Unconfirmed:** Full session timetable — official page lists all times as TBC. Stored
  qualifying/race times are provisional carryover from the previous run, not sourced from a
  published timetable this run.
- **Secondary standing in:** Prior file's provisional values (no primary/secondary timetable
  currently published).
- **IANA zone / offset:** Europe/Lisbon, +01:00 (WEST, in effect through 2026-10-25).
- **Worked example:** Assumed 11:00 local WEST race start → 10:00 UTC.
- **Date first flagged:** 2026-08-25

---

## Known primary-source access issues (not per-event, but affects corroboration quality)
- **wrc.com** returned HTTP 403 on every fetch attempt this run (event index and individual event
  pages). All WRC data this run is secondary-sourced (Wikipedia) — retry primary access next run.
- **nascar.com** returned HTTP 403 on every fetch attempt (again on 2026-09-30). All NASCAR data this run is
  secondary-sourced — retry primary access next run.
- **imsa.com** blocks automated fetches site-wide (403 on schedule/event/news pages). Affected
  round 11 (Petit Le Mans) research this run.
- **btcc.net** returned HTTP 429 (again 2026-09-30 for the Brands Hatch page) (rate-limited) on every fetch attempt this run, including an
  archive.org mirror. Affected all 3 BTCC rounds this run.
- **tools/CLAUDE.md's Official Sources table lists NLS's primary as `https://www.nls.info`, which
  is an unrelated Nordic teachers' organization's domain, not the NLS motorsport series.** The
  correct primary is `https://www.nuerburgring-langstrecken-serie.de` (calendar at
  `/language/en/calendar-nurburgring-langstrecken-serie-2026/`, per-round detail pages at
  `/language/de/2026-<slug>/`). This run's NLS research used the correct site directly; the source
  table itself should be fixed.

- **europeanlemansseries.com/en/calendar** 404 on 2026-09-30; **fiawec.com/en/race/** 404; **wrc.com/en/events/** 404 — official URLs in CLAUDE.md need re-checking.
