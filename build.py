#!/usr/bin/env python3
"""Build the static NHL site into ./site

    python3 build.py                 # live data from the NHL API
    NHL_FIXTURES=fixtures python3 build.py   # offline, from saved JSON
    NHL_TODAY=2026-11-27 ...         # pretend "today" is another date

No third-party packages needed (Python 3.9+).
"""
import hashlib
import os
import shutil
import sys
import urllib.parse
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from nhl import api, render
from nhl import finland_tv
from nhl.sanitize import sanitize_game, set_finns, set_service
import check_spoilers

# ---- settings -------------------------------------------------------------
TIMEZONE = "Europe/Helsinki"
SCHEDULE_PAST_DAYS = 7      # schedule page: how far back
SCHEDULE_FUTURE_DAYS = 14   # schedule page: how far ahead
RESULTS_DAYS = 7            # results page: days of results
FINN_WINDOW_DAYS = 14       # Finnish players: only games in this window...
FINN_MAX_GAMES = 5          # ...and at most this many per player
COUNTRY = "FIN"
OUT = "site"
STATS_API = "https://api.nhle.com/stats/rest/en"  # has players' nationality
VIAPLAY_DAYS_AHEAD = 8      # how far ahead to read Viaplay's schedule (it publishes ~1 week)
USE_TEAM_LOGOS = True       # official team logos (loaded by the browser from the NHL's image server)
USE_PLAYER_PHOTOS = False   # player headshots; False = initials in team colours
# ---------------------------------------------------------------------------

ROOT = os.path.dirname(os.path.abspath(__file__))


def nationality_map(today: date) -> dict:
    """{playerId: nationalityCode} from the NHL stats service, for this season's players who are
    Finnish by nationality OR by birth. Birth country alone misses e.g. Finns born in Sweden.
    Returns {} if the service can't be reached (the roster's birth country is then used)."""
    y = today.year if today.month >= 7 else today.year - 1
    season = f"{y}{y + 1}"
    expr = f'seasonId={season} and gameTypeId=2 and (nationalityCode="{COUNTRY}" or birthCountryCode="{COUNTRY}")'
    out = {}
    for kind in ("skater", "goalie"):
        url = f"{STATS_API}/{kind}/bios?limit=-1&cayenneExp={urllib.parse.quote(expr)}"
        try:
            for p in api.get_url(url).get("data", []):
                out[p["playerId"]] = p.get("nationalityCode") or p.get("birthCountryCode")
        except Exception as ex:  # noqa: BLE001
            print(f"  ! nationality data ({kind}) not available: {ex}")
    return out


def is_finnish(player: dict, nationality: dict) -> bool:
    if player.get("id") in nationality:        # known to the stats service: use nationality
        return nationality[player["id"]] == COUNTRY
    return player.get("birthCountry") == COUNTRY  # e.g. hasn't played yet this season


def game_sheets(games: list) -> dict:
    """Who dressed in each played game, from the official game sheet (boxscore).
    Returns ({gameId: {"away": (skater_ids, starting_goalie_ids), "home": (...)}}, {playerId: "K. Kapanen"}).
    Only player ids leave this function: no stats, minutes, scores or relief appearances —
    a goalie counts only if he STARTED, so a pulled starter can't be inferred."""
    played = [g["id"] for g in games if g["status"] == "played"]
    raw = api.get_many([f"/v1/gamecenter/{i}/boxscore" for i in played])
    out, names = {}, {}
    for i in played:
        pbg = (raw.get(f"/v1/gamecenter/{i}/boxscore") or {}).get("playerByGameStats") or {}
        sides = {}
        for side in ("away", "home"):
            t = pbg.get(f"{side}Team") or {}
            sk = [p for grp in ("forwards", "defense") for p in t.get(grp) or []]
            skaters = {p.get("playerId") for p in sk} - {None}
            names.update({p.get("playerId"): (p.get("name") or {}).get("default", "") for p in sk})
            starters = {p.get("playerId") for p in t.get("goalies") or [] if p.get("starter") is True} - {None}
            sides[side] = (skaters, starters)
        if all(sides[s][0] for s in sides):  # incomplete sheet -> leave the game unmarked
            out[i] = sides
    return out, names


def short_last_name(boxscore_name: str) -> str:
    """'K. Kapanen' -> 'Kapanen' (game sheets only have initial + last name)."""
    return boxscore_name.split(".", 1)[-1].strip() if "." in boxscore_name[:4] else boxscore_name.strip()


def collect_schedule(start: date, end: date) -> list:
    """Raw games from the weekly schedule feed, then immediately sanitized."""
    games, cursor, seen = [], start, set()
    while cursor <= end:
        data = api.get(f"/v1/schedule/{cursor.isoformat()}")
        for day in data.get("gameWeek", []):
            d = date.fromisoformat(day["date"])
            if start <= d <= end:
                for g in day.get("games", []):
                    if g["id"] not in seen:
                        seen.add(g["id"])
                        games.append(sanitize_game(g))   # <- the spoiler firewall
        nxt = data.get("nextStartDate")
        if not nxt or date.fromisoformat(nxt) <= cursor:
            break
        cursor = date.fromisoformat(nxt)
    return games


def main() -> int:
    tz = ZoneInfo(TIMEZONE)
    now = datetime.now(tz)
    if os.environ.get("NHL_TODAY"):
        today = tonight = date.fromisoformat(os.environ["NHL_TODAY"])
    else:
        today = now.date()
        tonight = (now - timedelta(hours=6)).date()  # until 06:00 Finnish time, "tonight" is still the previous evening
    updated = now.strftime("%a %d.%m.%y %H:%M")
    render.USE_TEAM_LOGOS = USE_TEAM_LOGOS
    with open(os.path.join(ROOT, "static", "style.css"), "rb") as f:
        render.CSS_VERSION = hashlib.sha1(f.read()).hexdigest()[:10]
    render.USE_PLAYER_PHOTOS = USE_PLAYER_PHOTOS
    out = os.path.join(ROOT, OUT)
    os.makedirs(out, exist_ok=True)

    # 1) Standings + rosters (needed for the schedule's Finnish names and the Finnish page)
    print("Rosters…")
    try:
        standings = api.get("/v1/standings/now").get("standings", [])
    except Exception as ex:  # noqa: BLE001
        print(f"  ! standings failed: {ex}")
        standings = []

    print("Schedule…")
    sched = collect_schedule(today - timedelta(days=SCHEDULE_PAST_DAYS), today + timedelta(days=SCHEDULE_FUTURE_DAYS))

    teams = sorted({(t.get("teamAbbrev") or {}).get("default") for t in standings} - {None})
    if not teams:  # fallback: teams seen in the schedule
        teams = sorted({g[s]["abbrev"] for g in sched for s in ("away", "home")})
    rosters = api.get_many([f"/v1/roster/{t}/current" for t in teams])
    nationality = nationality_map(today)
    finns = []
    for t in teams:
        r = rosters.get(f"/v1/roster/{t}/current") or {}
        for grp in ("forwards", "defensemen", "goalies"):
            for p in r.get(grp, []):
                if is_finnish(p, nationality):
                    finns.append({"info": p, "team": t})
    finn_names = {}
    for p in finns:
        finn_names.setdefault(p["team"], []).append((p["info"]["lastName"]["default"], p["info"].get("positionCode") == "G"))

    # 2) Schedule page — sanitized games + fixed labels + roster names only.
    print("Where to watch (Viaplay)…")
    viaplay = finland_tv.fetch_viaplay_nhl([today + timedelta(days=i) for i in range(-1, VIAPLAY_DAYS_AHEAD + 1)])
    labels = finland_tv.services(sched, viaplay)
    print("Game sheets of played games (who dressed)…")
    sheets, sheet_names = game_sheets(sched)
    print(f"  {len(sheets)} played games with a game sheet")
    finn_by_id = {p["info"]["id"]: (p["info"]["lastName"]["default"], p["info"].get("positionCode") == "G") for p in finns}
    for g in sched:
        set_service(g, labels.get(g["id"], ""))
        sheet = sheets.get(g["id"])
        sides = {}
        for side in ("away", "home"):
            team = g[side]["abbrev"]
            if not sheet:  # upcoming game (or no game sheet): the current roster
                sides[side] = finn_names.get(team, [])
                continue
            skaters, starters = sheet[side]
            ids = [p["info"]["id"] for p in finns if p["team"] == team]
            # + Finns who dressed but are no longer on this roster (traded, sent down)
            ids += [pid for pid in sorted(skaters) if pid not in ids and nationality.get(pid) == COUNTRY]
            row = []
            for pid in ids:
                name, is_g = finn_by_id.get(pid) or (short_last_name(sheet_names.get(pid, "")), False)
                if not name:
                    continue
                out_ = (pid not in starters) if is_g else (pid not in skaters)
                if is_g and not starters:  # no starter flag on the sheet: don't guess
                    out_ = False
                row.append((name, is_g, out_))
            sides[side] = row
        set_finns(g, sides["away"], sides["home"])
    print(f"  Viaplay: {sum(v == 'Viaplay' for v in labels.values())}, Disney+: {sum(v == 'Disney+' for v in labels.values())}, "
          f"unknown: {sum(v == '' for v in labels.values())}")
    with open(os.path.join(out, "index.html"), "w", encoding="utf-8") as f:
        f.write(render.render_schedule(sched, tonight, tz, updated))
    print(f"  {len(sched)} games")

    # 3) Results
    print("Results…")
    # fetch enough days to also label Finnish players' games with W/L; show only RESULTS_DAYS
    days = [today - timedelta(days=i) for i in range(max(RESULTS_DAYS, FINN_WINDOW_DAYS + 1))]
    scores = api.get_many([f"/v1/score/{d.isoformat()}" for d in days])
    all_score_days = [(d, (scores.get(f"/v1/score/{d.isoformat()}") or {}).get("games", [])) for d in days]
    score_days = all_score_days[:RESULTS_DAYS]

    # 4) Finnish players' game logs
    print("Finnish players…")
    logs = api.get_many([f"/v1/player/{p['info']['id']}/game-log/now" for p in finns])

    # team result per game, from the score feed: {gameId: {abbrev: "W 4–2"}}
    results = {}
    for _, games in all_score_days:
        for g in games:
            if g.get("gameState") not in ("FINAL", "OFF"):
                continue
            a, h = g["awayTeam"], g["homeTeam"]
            suffix = {"OT": " OT", "SO": " SO"}.get((g.get("gameOutcome") or {}).get("lastPeriodType"), "")
            for t, o in ((a, h), (h, a)):
                wl = "W" if t["score"] > o["score"] else "L"
                results.setdefault(g["id"], {})[t["abbrev"]] = f'{wl} {t["score"]}–{o["score"]}{suffix}'

    cutoff = today - timedelta(days=FINN_WINDOW_DAYS)
    for p in finns:
        log = (logs.get(f"/v1/player/{p['info']['id']}/game-log/now") or {}).get("gameLog", [])
        recent = [g for g in log if date.fromisoformat(g["gameDate"]) >= cutoff]
        recent.sort(key=lambda g: g["gameDate"], reverse=True)
        p["games"] = recent[:FINN_MAX_GAMES]
        for g in p["games"]:
            g["result"] = results.get(g.get("gameId"), {}).get(g.get("teamAbbrev"))
    print(f"  {len(finns)} Finnish players, {sum(1 for p in finns if p['games'])} with recent games")

    fin_ids = {p["info"]["id"] for p in finns}
    with open(os.path.join(out, "results.html"), "w", encoding="utf-8") as f:
        f.write(render.render_results(score_days, standings, fin_ids, tonight, tz, updated))
    with open(os.path.join(out, "finns.html"), "w", encoding="utf-8") as f:
        team_names = {(t.get("teamAbbrev") or {}).get("default"): (t.get("teamCommonName") or {}).get("default")
                      for t in standings}
        f.write(render.render_finns(finns, tonight, updated, FINN_WINDOW_DAYS, FINN_MAX_GAMES, team_names))
    for name in os.listdir(os.path.join(ROOT, "static")):  # css, app icons, manifest
        shutil.copy(os.path.join(ROOT, "static", name), os.path.join(out, name))

    # 5) Final guard: fail the build if the schedule page looks like it contains results.
    problems = check_spoilers.check(os.path.join(out, "index.html"))
    if problems:
        os.remove(os.path.join(out, "index.html"))  # never leave a leaky page behind
        print("SPOILER CHECK FAILED — schedule page removed:\n  " + "\n  ".join(problems))
        return 1
    print(f"Spoiler check passed. Site written to {out}/")
    return 0


if __name__ == "__main__":
    sys.exit(main())
