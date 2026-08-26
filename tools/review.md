# GridSync Schedule — Persistent Gap Tracker

Living file. Read at Step 0.3 of every run, re-checked against primary during Step 1, pruned as
gaps get resolved. An event's absence from this file does not mean it's confirmed — only that no
known gap is currently tracked for it.

---

## f2 — Baku F2 (round 12), Baku City Circuit, Azerbaijan, 2026-09-24 to 2026-09-26
- **Unconfirmed:** All session times (free_practice, qualifying, sprint_race, feature_race) —
  FIA's own round page lists all four as TBC.
- **Secondary standing in:** None usable. lightsouts.com gave one conflicting data point (feature
  race dated Sep 27, one day past primary's own end_date of Sep 26) — discarded, not used.
- **IANA zone / offset:** Asia/Baku, +04:00 (no DST since 2016).
- **Worked example:** Not yet applicable — once published, e.g. 14:00 local → 14:00 − 4:00 = 10:00Z.
- **Date first flagged:** 2026-08-25

## f3 — Monza F3 (round 8), source clock-value ambiguity (zone is cross-confirmed)
- **Unconfirmed:** fiaformula3.com has a "My time"/"Track time" toggle not explicitly labeled in
  the fetched page. The **offset itself is no longer in question** — F1 and F2 both race the same
  Monza weekend (2026-09-04/06) and their session times are independently confirmed at Europe/Rome
  CEST +02:00, so F3 sharing that same venue and weekend must use the same offset; the F3 fork's
  conversion already assumed +02:00, consistent with F1/F2. What remains unconfirmed is only
  whether the *raw local clock values* fiaformula3.com displayed before that +02:00 conversion are
  themselves correct (i.e. genuinely track-local time and not some other rendering) — all 5
  session times changed substantially from the previously-stored values, confirmed independently
  only for the *format* change (split qualifying1/qualifying2), not the exact clock values.
- **Secondary standing in:** None with matching clock times — search only corroborated the
  qualifying-format change.
- **IANA zone / offset:** Europe/Rome, +02:00 (CEST, in effect 2026-09-04/06) — cross-confirmed via
  F1/F2's independently-verified Monza sessions the same weekend.
- **Worked example:** Feature Race local 06:15 CEST − 2:00 = 04:15 UTC (2026-09-06T04:15:00Z).
- **Date first flagged:** 2026-08-25

## f3 — Madrid F3 (round 9), season-finale extended format + schema gap
- **Unconfirmed:** Same source clock-value caveat as Monza — the **offset is cross-confirmed**
  (F1 and F2 both race the same Madrid weekend, 2026-09-11/13, at independently-verified Europe/
  Madrid CEST +02:00, so F3 sharing the same venue/weekend must match), but the raw clock values
  fiaformula3.com displayed before conversion remain unverified against a second source.
  Also: the weekend has a second Sunday feature race (added to compensate for Bahrain's
  cancellation) with no dedicated valid session key. Mapped to `race2` (closest available valid
  key) rather than inventing a new key — **this mapping is a judgment call, re-examine next run**
  if FIA F3 publishes an official session label for it.
- **Secondary standing in:** Crash.net / Wikipedia corroborate the extended-format structure
  (2x qualifying, sprint race, 2x feature race) and confirm F3's 2026 season is 9 rounds, not 10 —
  no round 10 exists (season ended short deliberately, see run summary).
- **IANA zone / offset:** Europe/Madrid, +02:00 (CEST, in effect 2026-09-11/13) — cross-confirmed
  via F1/F2's independently-verified Madrid sessions the same weekend.
- **Worked example:** Qualifying1 local 16:25 CEST − 2:00 = 14:25 UTC (2026-09-11T14:25:00Z).
  Second feature race (mapped to `race2`) local 07:55 CEST Sun Sept 13 − 2:00 = 05:55 UTC.
- **Date first flagged:** 2026-08-25

## wrc — WRC ueno Rally del Paraguay (round 11)
- **Unconfirmed:** All session times — wrc.com returned HTTP 403 on every fetch attempt this run;
  values sourced entirely from Wikipedia. Shakedown end time is an assumed 3-hour window, not
  independently confirmed.
- **Secondary standing in:** Wikipedia (2026 Rally del Paraguay).
- **IANA zone / offset:** America/Asuncion, −03:00 (fixed year-round, Paraguay ended DST Oct 2024).
- **Worked example:** SS1 "after 09:03" local Aug 28 + 3:00 = 12:03 UTC.
- **Date first flagged:** 2026-08-25

## wrc — WRC Rally Chile Bio Bío (round 12)
- **Unconfirmed:** All session times — same wrc.com 403 issue. Shakedown end time is an assumed
  3-hour window.
- **Secondary standing in:** Wikipedia (2026 Rally Chile).
- **IANA zone / offset:** America/Santiago, −03:00 (Chile DST/summer time active from 2026-09-06,
  before this event).
- **Worked example:** SS1 "after 08:53" local Sept 11 + 3:00 = 11:53 UTC.
- **Date first flagged:** 2026-08-25

## wrc — WRC Rally Italia Sardegna (round 13), Alghero, Italy, 2026-10-01 to 2026-10-04
- **Unconfirmed:** Entire session timetable — not yet published (event 37 days out). Date/venue
  confirmed via Wikipedia only (wrc.com 403'd).
- **Secondary standing in:** Wikipedia (2026 WRC season list).
- **IANA zone / offset:** n/a — no times to convert yet.
- **Date first flagged:** 2026-08-25

## wec — Lone Star Le Mans (round 6), qualifying end estimate
- **Unconfirmed:** Exact end of the Q1/Hyperpole complex (4 class-split segments). Primary
  publishes only session start times, never ends. End estimated as last segment start + 10 min.
- **Secondary standing in:** None — estimate derived from primary's own start-time pattern.
- **IANA zone / offset:** America/Chicago, −05:00 (CDT).
- **Worked example:** Hypercar Hyperpole start 16:00 CDT → 21:00 UTC; +10min estimate → 21:10 UTC end.
- **Date first flagged:** 2026-08-25

## wec — 6 Hours of Fuji (round 7), practice durations + qualifying end estimate
- **Unconfirmed:** Practice1/2/3 end times (durations inferred from round 6's regulation pattern,
  not independently published for Fuji). Qualifying end has the same Q1/Hyperpole-complex gap as
  Austin.
- **Secondary standing in:** None — inferred from same-season COTA published durations.
- **IANA zone / offset:** Asia/Tokyo, +09:00 (no DST).
- **Worked example:** FP1 start 10:15 JST → 01:15 UTC; +90min assumed → 02:45 UTC end.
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

## indycar — Snap-on Makers and Fixers 250 (round 16), Milwaukee Mile
- **Unconfirmed:** Practice and qualifying END times (durations) — indycar.com gives only session
  starts; no published block-duration source found anywhere.
- **Secondary standing in:** None found for durations.
- **IANA zone / offset:** America/Chicago, −05:00 (CDT).
- **Worked example:** Qualifying 11:00 AM ET (primary) = 10:00 AM America/Chicago = 15:00 UTC.
- **Date first flagged:** 2026-08-25

## indycar — INDYCAR Grand Prix of Monterey (round 18), Laguna Seca
- **Unconfirmed:** Practice1/practice2/qualifying/practice3 END times (durations) — same
  no-published-duration issue as round 16.
- **Secondary standing in:** None found for durations.
- **IANA zone / offset:** America/Los_Angeles, −07:00 (PDT).
- **Worked example:** Race 2:30 PM ET (primary) = 11:30 AM America/Los_Angeles Sept 6 = 18:30 UTC.
- **Date first flagged:** 2026-08-25

## nascar — Coke Zero Sugar 400 (round 26), Daytona
- **Unconfirmed:** Session times not verified against true primary — nascar.com returned HTTP 403
  on every fetch attempt this run. Two independent secondaries agree with no disagreement.
- **Secondary standing in:** WebSearch aggregation of NASCAR weekend-schedule announcement;
  Wikipedia (2026 Coke Zero Sugar 400).
- **IANA zone / offset:** America/New_York, −04:00 (EDT).
- **Worked example:** Qualifying 16:00 EDT Aug 28 → 20:00 UTC.
- **Date first flagged:** 2026-08-25

## nascar — Cook Out Southern 500 (round 27), Darlington — HIGH CONCERN
- **Unconfirmed:** Sources conflict by a full 4 hours. southern500race.com (official event site)
  says Cup qualifying 5:10 PM ET / race 5:00 PM ET Sunday; two other independent aggregators say
  qualifying ~9:05–9:10 PM ET / race 9:00 PM ET Sunday. The evening (9 PM) timing was used because
  the Southern 500 is traditionally NASCAR's "night race under the lights" and two independent
  sources agree on it — but nascar.com (primary) was inaccessible (403) all attempts, so this is
  **not primary-confirmed**. Qualifying's 40-minute duration is also assumed from this file's
  established NASCAR pattern, not published. **Re-verify with priority next run** — if wrong, the
  event's UTC times are off by 4 hours, not just imprecise.
- **Secondary standing in:** southern500race.com (conflicting), FoxSports racetrax, WebSearch
  aggregation.
- **IANA zone / offset:** America/New_York, −04:00 (EDT).
- **Worked example:** Qualifying 21:10 EDT Sept 5 → 01:10 UTC Sept 6 (date rolls over).
- **Date first flagged:** 2026-08-25

## nascar — Enjoy Illinois 300 (round 28), World Wide Technology Raceway
- **Unconfirmed:** Only the race start (2:00 PM CT) was officially announced. Qualifying time
  (8:40 PM CT Saturday) came from a single unsupported search-summarized source; its 40-min
  duration is assumed from the file's established pattern, not published.
- **Secondary standing in:** wwtraceway.com start-times announcement; WebSearch aggregation for
  qualifying.
- **IANA zone / offset:** America/Chicago, −05:00 (CDT).
- **Worked example:** Qualifying 20:40 CDT Sept 12 → 01:40 UTC Sept 13 (date rolls over).
- **Date first flagged:** 2026-08-25

## imsa — Motul Petit Le Mans (round 11), Michelin Raceway Road Atlanta
- **Unconfirmed:** Exact weekend dates and full session timetable. imsa.com blocks automated
  fetches site-wide (HTTP 403 on every page tried this run — schedule, event, and news pages
  alike). lightsouts.com/imsa is dead (404). Times below come from press-coverage aggregation,
  which had a minor conflict (race start reported as either 12:00 PM or 12:05 PM ET) — the more
  specific 12:05 PM figure was used since it's self-consistent with the reported 10:10 PM finish.
- **Secondary standing in:** WebSearch aggregation of IMSA/press schedule reporting (no stable
  secondary URL).
- **IANA zone / offset:** America/New_York, −04:00 (EDT, in effect through Nov 1 2026).
- **Worked example:** Race start 12:05 PM EDT Oct 3 → 16:05 UTC; finish 10:10 PM EDT same evening
  rolls to next UTC day → 2026-10-04T02:10:00Z.
- **Date first flagged:** 2026-08-25

## supercars — Bathurst 1000 (round 12), Mount Panorama Circuit
- **Unconfirmed:** Full session timetable — event is >30 days out, nothing published anywhere yet.
- **Secondary standing in:** None — not published.
- **IANA zone / offset:** Australia/Sydney, +11 (AEDT will be in effect — NSW DST begins
  2026-10-04, before this Oct 8–11 event).
- **Worked example:** N/A yet — once available, convert as local − 11h, expect date rollover for
  any pre-11:00-local session.
- **Date first flagged:** 2026-08-25

## supercars — Gold Coast 500 (round 13), Surfers Paradise Street Circuit
- **Unconfirmed:** Full session timetable — event is >30 days out, nothing published anywhere yet.
- **Secondary standing in:** None — not published.
- **IANA zone / offset:** Australia/Brisbane, +10 (AEST, Queensland does not observe DST).
- **Worked example:** N/A yet — once available, convert as local − 10h.
- **Date first flagged:** 2026-08-25

## btcc — Croft (round 9), Silverstone (round 10), Brands Hatch GP (round 11)
- **Unconfirmed:** Full session timetables for all three rounds. btcc.net returned HTTP 429
  (rate-limited) on every fetch attempt this run, including an archive.org mirror. Dates/venues are
  high-confidence (corroborated via BARC.net, Silverstone.co.uk, TouringCarTimes, TSL-timing).
  A search hit claiming "Free Practice 1/2" sessions and "Rounds 22–24" was discarded as
  hallucinated — it contradicts BTCC's own 2026 qualifying-race format and reuses NASCAR's round
  numbers.
- **Secondary standing in:** None reliable this run — retry btcc.net directly next time.
- **IANA zone / offset:** Europe/London, +01:00 (BST, in effect through 2026-10-25 for all three
  dates).
- **Worked example:** Not applicable yet — no time confirmed.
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

## elms — 4 Hours of Silverstone (round 5)
- **Unconfirmed:** Exact qualifying-block boundaries — primary shows per-class staggered quali
  starts (LMGT3 14:55, LMP3 15:20, LMP2 Pro/Am 15:45, LMP2 16:10 local, tz unlabeled) that don't
  cleanly reduce to the stored single 1-hour window. Race-time timezone is inferred (CEST default
  vs. a BST toggle on the primary page) rather than explicitly labeled.
- **Secondary standing in:** europeanlemansseries.com event page (ambiguous tz) + web search
  aggregation of per-class quali times.
- **IANA zone / offset:** Europe/London, +01:00 (BST).
- **Worked example:** Displayed 12:00 (assumed CEST) race start → 10:00 UTC; equivalently 11:00
  BST local → 10:00 UTC.
- **Date first flagged:** 2026-08-25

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
- **nascar.com** returned HTTP 403 on every fetch attempt this run. All NASCAR data this run is
  secondary-sourced — retry primary access next run.
- **imsa.com** blocks automated fetches site-wide (403 on schedule/event/news pages). Affected
  round 11 (Petit Le Mans) research this run.
- **btcc.net** returned HTTP 429 (rate-limited) on every fetch attempt this run, including an
  archive.org mirror. Affected all 3 BTCC rounds this run.
- **tools/CLAUDE.md's Official Sources table lists NLS's primary as `https://www.nls.info`, which
  is an unrelated Nordic teachers' organization's domain, not the NLS motorsport series.** The
  correct primary is `https://www.nuerburgring-langstrecken-serie.de` (calendar at
  `/language/en/calendar-nurburgring-langstrecken-serie-2026/`, per-round detail pages at
  `/language/de/2026-<slug>/`). This run's NLS research used the correct site directly; the source
  table itself should be fixed.
