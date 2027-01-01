<p align="center">
  <img src="docs/banner.png" width="100%" alt="GridSync: every race weekend, in Home Assistant"/>
</p>

<p align="center">
  <a href="https://github.com/Chop27/gridsync/actions/workflows/update-calendar.yml"><img src="https://github.com/Chop27/gridsync/actions/workflows/update-calendar.yml/badge.svg?branch=main" alt="Calendar update"/></a>
  <a href="https://github.com/Chop27/gridsync/releases"><img src="https://img.shields.io/github/v/release/Chop27/gridsync?color=E10600" alt="Latest release"/></a>
  <a href="https://www.home-assistant.io"><img src="https://img.shields.io/badge/Home%20Assistant-2026.3%2B-18BCF2" alt="Home Assistant 2026.3 or newer"/></a>
  <a href="https://hacs.xyz"><img src="https://img.shields.io/badge/HACS-custom-orange" alt="HACS custom repository"/></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-green" alt="MIT license"/></a>
</p>

GridSync gives Home Assistant one sensor per motorsport series. Each sensor has the next event, the circuit, every published session in UTC, and whether a session is upcoming, live or finished. The calendar updates itself, so there is nothing to maintain.

<p align="center">
  <img src="docs/series.png" width="100%" alt="F1, F2, F3, WEC, ELMS, IndyCar, NASCAR, IMSA, WRC, GT World Challenge Europe, NLS, MotoGP, Moto2 and Moto3"/>
</p>

## What's new in 2.1

- **MotoGP, Moto2 and Moto3** have joined, which makes 14 series.
- **The calendar updates itself.** It is read from the official series sites wherever a script can read them, compared with other calendars, and sent to your Home Assistant.
- **Session status.** Every session is `upcoming`, `live` or `finished`. Where red flags can move the end, GridSync asks the series' own live timing.
- **You can see how sure a date is.** Events are marked `confirmed`, `provisional` or `to_check`.
- **Series logos** are included and served by your own Home Assistant.

Curious where the data comes from, or know a better source? Read **[How the calendar is made](docs/how-the-calendar-is-made.md)**.

## Installation

Home Assistant 2026.3.0 or newer. No extra Python packages.

### With HACS

[![Open GridSync in HACS](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=Chop27&repository=gridsync&category=integration)

Or by hand: **HACS → ⋮ → Custom repositories**, add `https://github.com/Chop27/gridsync` as an **Integration**, then download GridSync and restart Home Assistant.

### Without HACS

Copy `custom_components/gridsync/` to `/config/custom_components/gridsync/` and restart Home Assistant.

### Set it up

1. Go to **Settings → Devices & services → Add integration** and choose **GridSync Motorsport Tracker**.
2. Select your series.
3. Choose how far ahead to look, from 7 days to all upcoming events.

You can change all of this later under **Configure**.

<details>
<summary>See the setup window</summary>
<br>
<img src="docs/setup-config-flow.png" width="480" alt="Choosing the series during setup"/>
</details>

## Series

| Series | Sensor | Calendar read from |
|---|---|---|
| Formula 1 | `sensor.gridsync_formula_1` | formula1.com |
| FIA Formula 2 | `sensor.gridsync_fia_formula_2` | fiaformula2.com, Wikipedia until the season is there |
| FIA Formula 3 | `sensor.gridsync_fia_formula_3` | fiaformula3.com, Wikipedia until the season is there |
| FIA World Endurance Championship | `sensor.gridsync_fia_world_endurance_championship` | fiawec.com |
| European Le Mans Series | `sensor.gridsync_european_le_mans_series` | europeanlemansseries.com |
| IndyCar | `sensor.gridsync_ntt_indycar_series` | indycar.com |
| NASCAR Cup Series | `sensor.gridsync_nascar_cup_series` | nascar.com schedule feed |
| IMSA SportsCar Championship | `sensor.gridsync_imsa_weathertech_sportscar_championship` | motorsportscalendar.com and Wikipedia |
| World Rally Championship | `sensor.gridsync_world_rally_championship` | motorsportscalendar.com and Wikipedia |
| GT World Challenge Europe | `sensor.gridsync_gt_world_challenge_europe` | gt-world-challenge-europe.com |
| Nürburgring Langstrecken-Serie | `sensor.gridsync_nurburgring_langstrecken_serie` | nuerburgring-langstrecken-serie.de |
| MotoGP | `sensor.gridsync_motogp_world_championship` | motogp.com data |
| Moto2 | `sensor.gridsync_moto2_world_championship` | motogp.com data |
| Moto3 | `sensor.gridsync_moto3_world_championship` | motogp.com data |

Session times appear when a series publishes them. Until then the event has its dates and an empty `sessions`.

## Sensor attributes

The state is a short text such as `Bahrain Grand Prix · 2027-03-12 – 2027-03-14`. The attributes hold the rest.

| Attribute | What it holds |
|---|---|
| `event_name`, `round` | Name and round number of the event |
| `track_name`, `location`, `flag` | Circuit, place and flag emoji |
| `start_date`, `end_date` | First and last day, `YYYY-MM-DD` |
| `days_until` | Days until the event starts, `0` while it is on |
| `sessions` | Every session with its `start`, `end` and `state`, see below |
| `live_session` | The session that is on now, such as `race`, or `null` |
| `next_session`, `next_session_time` | The next session to start, and when |
| `calendar_status` | `confirmed`: a second source agrees. `provisional`: the times come from an unofficial source. `to_check`: the sources disagree. Empty: nothing to compare with yet |
| `series_id`, `series_name`, `series_short` | Key, full name and short label |
| `series_color` | Series colour as a hex code |
| `series_logo_url` | Address of the logo, ready for a card, such as `/gridsync/logos/f1.svg?v=…` |
| `series_logo` | Logo file name, kept for older cards |

### Sessions

```yaml
sessions:
  practice1:
    start: "2027-03-12T11:30:00Z"
    end: "2027-03-12T12:30:00Z"
    state: finished
  sprint_qualifying:
    start: "2027-03-12T15:30:00Z"
    end: "2027-03-12T16:14:00Z"
    state: live
  race:
    start: "2027-03-14T15:00:00Z"
    end: null
    state: upcoming
```

- Times are always **UTC**.
- `end: null` means the end is not fixed. `state` still works.
- `estimated: true` marks an end based on the usual length of the session. It is not an official time.
- `ended` is added when the series' own timing said the session was over.
- A rally lists its shakedown, days and Power Stage, and is live as a whole from 00:00 on its first day to 23:59 on its last, in the rally's own time zone. Before the first listed session, `live_session` is `rally`.

## Automation examples

<details open>
<summary><b>Tell me when the race starts</b></summary>

```yaml
automation:
  - alias: "F1 race is live"
    triggers:
      - trigger: template
        value_template: >
          {{ state_attr('sensor.gridsync_formula_1', 'live_session') == 'race' }}
    actions:
      - action: notify.mobile_app_your_phone
        data:
          title: "🏎️ Lights out!"
          message: "{{ state_attr('sensor.gridsync_formula_1', 'event_name') }} has started."
```

</details>

<details>
<summary><b>Tell me the day before a race weekend</b></summary>

```yaml
automation:
  - alias: "F1 race weekend tomorrow"
    triggers:
      - trigger: template
        value_template: >
          {{ state_attr('sensor.gridsync_formula_1', 'days_until') == 1 }}
    actions:
      - action: notify.mobile_app_your_phone
        data:
          title: "🏎️ F1 starts tomorrow"
          message: >
            {{ state_attr('sensor.gridsync_formula_1', 'event_name') }}
            at {{ state_attr('sensor.gridsync_formula_1', 'track_name') }}
```

</details>

## Keeping the calendar up to date

Your Home Assistant downloads the newest calendar once a day, and every 6 hours while one of your series is racing. If the download fails or the file is not valid, it keeps the calendar it has.

- To check right now, run the action `gridsync.refresh_schedule`.
- To turn automatic updates off, or to use your own copy of the file, open **Configure**.

## Known limits

- **Not every series publishes everything.** IMSA and WRC have no official source a script can read, GT World Challenge Europe and NLS give dates only, and some timetables appear only shortly before the event. See [what each series has and lacks](docs/how-the-calendar-is-made.md#what-each-series-has).
- **The live status is new** and has not been through a full season. WEC and IMSA qualifying use the planned end plus 20 minutes, because there is no timing source for them yet.
- **Wrong time or date?** Please [open an issue](https://github.com/Chop27/gridsync/issues) with a link to the official timetable.

## Cards

Three dashboard cards come with GridSync. They work, but they do not use the new session status and logos yet. An update is planned.

| List | List, details open | Full schedule | iOS glass |
|:---:|:---:|:---:|:---:|
| <img src="docs/card-list-view.png" width="200" alt="List card"/> | <img src="docs/card-detail-view.png" width="200" alt="List card with the details of one event"/> | <img src="docs/card-default-view.png" width="200" alt="Full schedule card"/> | <img src="docs/card-ios-view.png" width="200" alt="iOS glass card"/> |

<details>
<summary><b>Install and use the cards</b></summary>

### Install

Copy the files from `cards/` to `/config/www/gridsync/`. HACS does not do this for you. Then:

Add each card you want to use as a Lovelace resource:

**Settings → Dashboards → ⋮ → Resources → + Add Resource**

| Order | File | URL |
|-------|------|-----|
| 1st — required | `gridsync-data.js` | `/local/gridsync/gridsync-data.js` |
| 2nd | `gridsync-list-card.js` | `/local/gridsync/gridsync-list-card.js` |
| 3rd | `gridsync-ios-card.js` | `/local/gridsync/gridsync-ios-card.js` |
| 4th | `gridsync-card.js` | `/local/gridsync/gridsync-card.js` |

Type: **JavaScript module** for all. `gridsync-data.js` must load first — it provides shared colors and session labels to all cards. Hard refresh your browser after adding (**Ctrl+Shift+R**).

### List Card — `gridsync-list-card`

Compact scrollable list sorted by time to next session. Tap any row to open a slide-in detail panel with the full session schedule.

```yaml
type: custom:gridsync-list-card
```

**Features:**
- Sorted by closest upcoming session
- Live session detection with countdown between sessions
- Slide-in detail panel with complete schedule
- Past sessions marked as Complete, live session with pulsing dot
- Minimum height 380px built-in

### iOS Glass Card — `gridsync-ios-card`

Apple-style liquid glass widget. One series at a time, navigate with arrows or dots.

```yaml
type: custom:gridsync-ios-card
title: Race Calendar
```

**Features:**
- Liquid glass design with blur and shine effects
- All sessions shown, past ones faded
- Navigation arrows and dot indicators
- Fixed height 435px — no layout shifts
- Sorted by closest upcoming session

### Full Schedule Card — `gridsync-card`

Vertical list showing all selected series with complete session schedules expanded.

```yaml
type: custom:gridsync-card
title: Motorsport Schedule
```

**Features:**
- All sessions shown — past faded, future full opacity
- Full session names (Practice 1, Sprint Qualifying, etc.)
- Sorted by closest upcoming session
- Live indicator with pulsing dot

### What the cards show

| State | List card | Detail panel |
|-------|-----------|--------------|
| Upcoming | Days until event | Full session schedule |
| Active weekend | Next session + countdown | Sessions with times |
| Live session | LIVE · Session name (red) | LIVE badge + pulsing dot |
| Between sessions | Countdown to next (e.g. `1h 30m`) | Sessions, past = Complete |
| Weekend complete | Complete | All sessions Complete |
| After midnight | Next event loaded | — |

</details>

## Roadmap

- [x] Calendar that updates itself
- [x] Series logos
- [x] MotoGP, Moto2 and Moto3
- [x] Live and finished status
- [ ] Cards that use the new status and logos
- [ ] WorldSBK
- [ ] HACS default store

## Version history

### 2.1.1

- The shakedown, days and Power Stage of a WRC rally are back. The rally is live as a whole, from 00:00 on its first day to 23:59 on its last

### 2.1.0

- MotoGP, Moto2 and Moto3 added. Supercars and BTCC are no longer offered, because there is no data for them
- Calendar updated automatically and delivered without updating the integration
- Session `state`, `live_session` and `calendar_status`
- Session ends from the usual length where a source gives none, marked `estimated`
- Series logos, in `series_logo_url`
- WRC rallies are now one `race` session instead of separate days
- New action `gridsync.refresh_schedule`

<details>
<summary>Older versions</summary>

### 2.0.0-alpha

- Restructured repository for HACS compatibility — `custom_components/gridsync/` now at repo root
- Sessions now use `{start, end}` object format for accurate live session end time tracking
- Extracted shared series colors and session labels to `gridsync-data.js` — loaded once, used by all cards
- Added 4 new series: Supercars Championship, BTCC, GT World Challenge Europe, ELMS (13 series total)
- Fixed `color-mix()` CSS crash in all cards — not supported in HA webview
- Fixed `const` redeclaration crash when multiple cards are loaded on the same dashboard
- Improved list card live session logic — uses `min(session end, next session start)` for accurate window
- WRC rally days (`day1`, `day2`, `day3`) remain live until midnight local time when `end` is null
- All cards now sort series by time to next upcoming session

### 1.0.0-alpha

- Initial release
- 9 series: F1, F2, F3, WEC, IndyCar, NASCAR, IMSA, WRC, NLS
- 3 Lovelace cards: list card with slide-in detail, iOS glass widget, full schedule card
- Days filter in config flow
- Live session detection with client-side 10-second refresh timer
- Hourly coordinator update, sensors excluded from HA recorder

</details>

## Contributing

Better data sources are the most useful thing you can bring. The [weak spots are listed here](docs/how-the-calendar-is-made.md#help-wanted). Bug reports and pull requests are welcome too.

## License and trademarks

The code is under the [MIT License](LICENSE). Some dates come from Wikipedia, under [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/).

GridSync is an unofficial project and is not affiliated with any series. Names and logos are trademarks of their owners and are used only to identify the series.
