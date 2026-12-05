# Spoiler-free hockey

An unofficial, non-commercial fan page (not affiliated with the NHL). A static site with
three pages, rebuilt from publicly available NHL schedule and stats data:

| Page | File | Shows results? |
|---|---|---|
| Schedule (past + upcoming) | `index.html` | **Never** |
| Results + standings | `results.html` | Yes, behind a "Show results" button |
| Finnish players | `finns.html` | Yes, behind a "Show results" button |

## How spoilers are kept out of the schedule

1. **Whitelist** (`nhl/sanitize.py`): every schedule game is copied field by field into a new
   object: teams, logos, start time, venue, Viaplay/Disney+ label, coarse status (upcoming / live / played / postponed).
   Scores, winning scorers, OT/SO, recap links etc. are never copied.
2. **Validation**: the cleaned object is checked for exact keys and formats (e.g. no digits in
   names or venues). Any unexpected field stops the build.
3. **Page scan** (`check_spoilers.py`): the finished `index.html` is scanned for things like
   "final", "OT", "goal", "3–2", "standings". If anything matches, the page is deleted and the
   build fails, so GitHub publishes nothing and the previous version stays online.

The schedule page is static and never calls the API in your browser.

## Using it on a phone

Open the site in the phone's browser, then:
- **iPhone (Safari):** Share → *Add to Home Screen*
- **Android (Chrome):** ⋮ menu → *Add to Home screen* / *Install app*

It then opens full-screen from its own icon, straight to the schedule. On phones the page tabs
are at the bottom; **ⓘ** shows the explanations and **↻** loads the newest version. Your team filter and
"Games with Finns" choice are remembered on that device (they're shared by the Schedule and
Finnish players pages).

## Page features

- **Schedule:** games grouped by game night (a Friday game at 02:00 Finnish time stays under
  Friday night), sticky night headings, multi-team filter, "Games with Finns" filter, Finnish
  players' names on each game, Viaplay/Disney+ labels and a gold left edge for prime-time games
  (17:00–23:00 Finnish time). Team logos (or colour badges, see Notes).
- **Results:** every score is hidden until you tap that game ("Reveal all" for everything).
  Revealed games stay open for the browser session. Standings sit behind their own button, with
  playoff spots and wild cards marked.
- **Finnish players:** behind its own "Show results" gate (revealing Results doesn't open it).
  The latest night's summary is at the top, with skater/goalie and "my teams" filters.

## Where to watch in Finland

Each schedule game can show **Viaplay** or **Disney+** (`nhl/finland_tv.py`). Viaplay and Disney+
(ESPN) share the Finnish rights, so the build reads Viaplay's public sports schedule (the data
behind viaplay.fi/urheilu, about a week ahead):

- on Viaplay's schedule → **Viaplay**
- missing on a night Viaplay has clearly published (Viaplay already lists a later night, and at
  least 60 % of this night's games are on Viaplay) → **Disney+\*** (by elimination: the asterisk
  means "not confirmed by Disney+, almost certainly Disney+")
- anything else (too far ahead, unusual nights, Viaplay unreachable) → no label

Only these two fixed words can reach the schedule page. If Viaplay's data stops working, the labels
simply disappear and the rest of the site is unaffected. Free-channel games (MTV Sub, STAR,
Viaplay TV) are not tracked.

## Run locally (macOS)

Requires Python 3.9+ (`python3 --version`). No packages to install.

```bash
cd nhl-site
python3 serve.py              # builds now, serves http://localhost:8000, rebuilds every 30 min
```
Stop with Ctrl+C. `python3 serve.py --every 15` changes the interval. To build once without a
server, run `python3 build.py` (pages go to `./site`). On GitHub the scheduled workflow does the
rebuilding, so `serve.py` is only for local use.
Open http://localhost:8000. To view it on your phone over home Wi-Fi, use
`http://<your-mac's-IP>:8000`.

Offline test with the bundled sample data (from 27 Nov 2026):
```bash
python3 dev/make_fixtures.py
NHL_FIXTURES=dev/fixtures NHL_TODAY=2026-11-27 python3 build.py
```

Settings (date ranges, timezone) are at the top of `build.py`.

## Publish with GitHub (free for public repos)

1. Create a **public** repo on github.com with a neutral name such as `hockey-schedule`
   (avoid "NHL" or team names in the repo name, since it becomes part of the URL) and push this folder to it (branch `main`).
2. Repo → **Settings → Pages → Build and deployment → Source: GitHub Actions**.
3. Repo → **Actions → Build and publish → Run workflow** (only the first time).
4. The site appears at `https://<username>.github.io/<repo>/`. Bookmark it on your phone.

It then rebuilds every 30 minutes. GitHub pauses scheduled runs in public repos after
60 days without commits (you get an email). Re-enable them with one click, or push any small change.

## Notes

- The data source is unofficial and undocumented. If the NHL changes it, `nhl/api.py` and the
  field names in `build.py` / `render.py` are the places to fix.
- **Images:** team logos are shown (`USE_TEAM_LOGOS = True` in `build.py`). Visitors' browsers load
  them directly from the NHL's image server (`assets.nhle.com`); the files are not stored in this repo.
  Player photos are off (`USE_PLAYER_PHOTOS = False`) and players get initials instead. Setting
  `USE_TEAM_LOGOS = False` switches back to neutral colour badges (away team outlined), which makes
  no requests to NHL servers at all.
- Keep it non-commercial: no ads, no paid access, no NHL branding as the site's own name or icon.
- "Finnish players" means Finnish **nationality**, from the NHL stats service (so e.g. Finns born in
  Sweden count). Players who haven't played yet this season fall back to birth country.
  Game-by-game stats come from each player's game log, and the team W/L comes from the score feed.
- Schedule Finn names: upcoming games use the current roster. Played games use the official game
  sheet: a Finn who didn't dress is struck through, and a goalkeeper counts only if he *started*
  (so a pulled starter can't be read from the page). Only player ids and a yes/no flag pass the
  spoiler whitelist; if a game sheet can't be read, that game simply shows the roster names.
