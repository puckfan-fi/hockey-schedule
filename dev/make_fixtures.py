"""Expand dev/compact.json (a trimmed real-data snapshot) into API-shaped fixture files.
Only used for offline testing; the real build talks to the API directly."""
import json, os, re, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from nhl.api import fixture_name

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "fixtures")
os.makedirs(OUT, exist_ok=True)
c = json.load(open(os.path.join(HERE, "compact.json"), encoding="utf-8"))
L = lambda a, d=False: f"https://assets.nhle.com/logos/nhl/svg/{a}_{'dark' if d else 'light'}.svg"


def save(path, data):
    json.dump(data, open(os.path.join(OUT, fixture_name(path)), "w", encoding="utf-8"))


def sched_team(ab, place, name, score):
    t = {"id": 1, "abbrev": ab, "placeName": {"default": place}, "commonName": {"default": name},
         "placeNameWithPreposition": {"default": place}, "logo": L(ab), "darkLogo": L(ab, True)}
    if score is not None:
        t["score"] = score
    return t


for start, wk in c["schedule"].items():
    days = []
    for d, games in wk["days"]:
        out = []
        for g in games:
            (gid, gt, venue, utc, st, sst, tv, aa, ap, an, asc, ha, hp, hn, hsc, lpt, wgs) = g
            game = {"id": gid, "season": 20262027, "gameType": gt, "venue": {"default": venue}, "neutralSite": False,
                    "startTimeUTC": utc, "gameState": st, "gameScheduleState": sst,
                    "tvBroadcasts": [{"id": i, "market": "N", "countryCode": cc, "network": n} for i, (n, cc) in enumerate(tv)],
                    "awayTeam": sched_team(aa, ap, an, asc), "homeTeam": sched_team(ha, hp, hn, hsc),
                    "gameCenterLink": f"/gamecenter/{aa.lower()}-vs-{ha.lower()}/{gid}"}
            if lpt:  # finished game: the real feed carries all of these spoilers
                game["periodDescriptor"] = {"number": 3, "periodType": lpt}
                game["gameOutcome"] = {"lastPeriodType": lpt}
                game["threeMinRecap"] = f"/video/{aa.lower()}-at-{ha.lower()}-recap"
                if wgs:
                    game["winningGoalScorer"] = {"playerId": 1, "lastName": {"default": wgs}}
            out.append(game)
        days.append({"date": d, "dayAbbrev": "", "numberOfGames": len(out), "games": out})
    save(f"/v1/schedule/{start}", {"nextStartDate": wk["next"], "previousStartDate": None, "gameWeek": days})

for d, games in c["score"].items():
    out = []
    for gid, st, utc, venue, a, h, lpt, goals in games:
        out.append({"id": gid, "gameState": st, "startTimeUTC": utc, "venue": {"default": venue},
                    "awayTeam": {"abbrev": a[0], "name": {"default": a[1]}, "score": a[2], "sog": a[3], "logo": L(a[0])},
                    "homeTeam": {"abbrev": h[0], "name": {"default": h[1]}, "score": h[2], "sog": h[3], "logo": L(h[0])},
                    "gameOutcome": {"lastPeriodType": lpt},
                    "goals": [{"period": p, "periodDescriptor": {"number": p, "periodType": pt}, "timeInPeriod": t,
                               "playerId": pid, "name": {"default": nm}, "goalsToDate": gtd, "teamAbbrev": ta,
                               "strength": s, "goalModifier": gm,
                               "assists": [{"playerId": i, "name": {"default": n}} for i, n in asts]}
                              for p, pt, t, pid, nm, gtd, ta, s, gm, asts in goals]})
    save(f"/v1/score/{d}", {"games": out})

keys = ["teamAbbrev", "teamCommonName", "conferenceName", "divisionName", "divisionSequence", "gamesPlayed", "wins",
        "losses", "otLosses", "points", "goalDifferential", "l10Wins", "l10Losses", "l10OtLosses", "streakCode", "streakCount"]
st = []
for row in c["standings"]:
    t = dict(zip(keys, row))
    t["teamAbbrev"] = {"default": t["teamAbbrev"]}
    t["teamCommonName"] = {"default": t["teamCommonName"]}
    st.append(t)
save("/v1/standings/now", {"standings": st})

for team in [t["teamAbbrev"]["default"] for t in st]:
    r = {"forwards": [], "defensemen": [], "goalies": []}
    for pid, fn, ln, num, pos, city in c["rosters"].get(team, []):
        p = {"id": pid, "firstName": {"default": fn}, "lastName": {"default": ln}, "sweaterNumber": num,
             "positionCode": pos, "birthCity": {"default": city}, "birthCountry": "FIN",
             "headshot": f"https://assets.nhle.com/mugs/nhl/20262027/{team}/{pid}.png"}
        r["goalies" if pos == "G" else "defensemen" if pos == "D" else "forwards"].append(p)
    # one non-Finn per team so the filter is actually exercised
    r["forwards"].append({"id": 1, "firstName": {"default": "Not"}, "lastName": {"default": "Finnish"},
                          "positionCode": "C", "birthCountry": "CAN"})
    save(f"/v1/roster/{team}/current", r)

lk = ["gameId", "teamAbbrev", "homeRoadFlag", "gameDate", "opponentAbbrev", "goals", "assists", "points", "plusMinus",
      "shots", "toi", "decision", "shotsAgainst", "goalsAgainst", "savePctg", "shutouts"]
for pid, rows in c["logs"].items():
    log = [{k: v for k, v in zip(lk, r) if v is not None} for r in rows]
    save(f"/v1/player/{pid}/game-log/now", {"gameLog": log})
print("fixtures written:", len(os.listdir(OUT)))

# ---- Viaplay schedule (shape of content.viaplay.fi/pcdash-fi/urheilu) ----
from datetime import date, timedelta
BLOCK = "https://content.viaplay.fi/pcdash-fi/urheilu?blockId=e19e52eb-07c9-4928-84ef-0ef1e8c5ab43&partial=1&pageNumber=1"
save("content.viaplay.fi/pcdash-fi/urheilu", {"_embedded": {"viaplay:blocks": [
    {"title": "Päälähetykset", "_links": {"self": {"href": BLOCK.replace("e19e52eb", "65c78a14")}}},
    {"title": "Aikataulu", "_links": {"self": {"href": BLOCK}}}]}})
vp = lambda title, start, fmt="NHL": {"content": {"title": title, "format": {"title": fmt}}, "epg": {"start": start}}
VIAPLAY = {  # Finnish convention: home team first
    "2026-11-27": [vp("St. Louis - Dallas", "2026-11-27T18:25:00.000Z"), vp("Tampa Bay - Ottawa", "2026-11-27T19:55:00.000Z"),
                   vp("Chicago - NY Rangers", "2026-11-27T22:30:00.000Z"), vp("Edmonton - Seattle", "2026-11-28T01:00:00.000Z"),
                   vp("NHL On The Fly", "2026-11-27T11:00:00.000Z"), vp("Nottingham Forest - Chelsea", "2026-11-27T19:45:00.000Z", "Valioliiga")],
    # TOR@BOS (27 Nov) is missing -> on a published night -> "Disney+"
    "2026-11-28": [vp("Florida - Tampa Bay", "2026-11-28T23:00:00.000Z"), vp("Carolina - Ottawa", "2026-11-29T00:00:00.000Z"),
                   vp("Dallas - Utah", "2026-11-29T01:00:00.000Z")],
    # 29 Nov: nothing published -> no labels
    "2026-12-01": [vp("New Jersey - San Jose", "2026-12-02T00:35:00.000Z")],  # 1 of 2 -> COL@BOS stays unlabeled
}
d = date(2026, 11, 26)
while d <= date(2026, 12, 5):
    prods = VIAPLAY.get(d.isoformat(), [])
    save(re.sub(r"^https?://", "", BLOCK) + f"&date={d.isoformat()}",
         {"pageCount": 1, "totalProductCount": len(prods), "_embedded": {"viaplay:products": prods}})
    d += timedelta(days=1)
print("viaplay fixtures written")

# ---- nationality (NHL stats service) ----
import urllib.parse
r = json.load(open(os.path.join(OUT, fixture_name("/v1/roster/MTL/current"))))
r["forwards"].append({"id": 8482775, "firstName": {"default": "Oliver"}, "lastName": {"default": "Kapanen"},
                      "sweaterNumber": 91, "positionCode": "C", "birthCity": {"default": "Timra"}, "birthCountry": "SWE",
                      "headshot": ""})
save("/v1/roster/MTL/current", r)
save("/v1/player/8482775/game-log/now", {"gameLog": []})
expr = 'seasonId=20262027 and gameTypeId=2 and (nationalityCode="FIN" or birthCountryCode="FIN")'
for kind, rows in (("skater", [{"playerId": 8482775, "nationalityCode": "FIN", "birthCountryCode": "SWE"},
                              # not on any roster fixture, but dressed CAR@TBL: tests "Finn from the game sheet"
                              {"playerId": 8479976, "nationalityCode": "FIN", "birthCountryCode": "FIN"}]), ("goalie", [])):
    url = f"https://api.nhle.com/stats/rest/en/{kind}/bios?limit=-1&cayenneExp={urllib.parse.quote(expr)}"
    save(re.sub(r"^https?://", "", url), {"data": rows, "total": len(rows)})
print("nationality fixtures written")

# ---- boxscores of played games (who dressed). The real feed also has scores and stats: keep a few
# of those in, so the tests prove they never reach the schedule page.
for gid, b in json.load(open(os.path.join(HERE, "boxscores.json"), encoding="utf-8")).items():
    pbg = {}
    for side in ("awayTeam", "homeTeam"):
        s = b[side]
        sk = [{"playerId": i, "name": {"default": n}, "position": p, "goals": 1, "points": 2, "toi": "15:00"} for i, n, p in s["sk"]]
        pbg[side] = {"forwards": [x for x in sk if x["position"] != "D"], "defense": [x for x in sk if x["position"] == "D"],
                     "goalies": [{"playerId": i, "name": {"default": n}, "starter": st, "toi": toi, "saveShotsAgainst": "30/32"}
                                 for i, n, st, toi in s["g"]]}
    save(f"/v1/gamecenter/{gid}/boxscore", {"id": int(gid), "gameState": b["st"],
         "awayTeam": {"abbrev": b["a"], "score": 3}, "homeTeam": {"abbrev": b["h"], "score": 2},
         "gameOutcome": {"lastPeriodType": "OT"}, "playerByGameStats": pbg})
print("boxscore fixtures written")
