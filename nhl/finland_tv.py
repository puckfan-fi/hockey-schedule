"""Where to watch in Finland: "Viaplay" or "Disney+".

Viaplay and Disney+ (ESPN) share the Finnish rights (Viaplay 1,150+ games, Disney+ 160).
Viaplay's public sports schedule (the data behind viaplay.fi/urheilu) lists every NHL game
it streams, about a week ahead. So:
  - game found on Viaplay's schedule                       -> "Viaplay"
  - game missing on a night Viaplay has clearly published  -> "Disney+" (by elimination; shown as "Disney+*")
  - otherwise (too far ahead, Viaplay unreachable, ...)    -> "" (no label)

Only these fixed labels ever leave this module; no Viaplay text reaches the pages.
"""
from datetime import date, datetime, timedelta, timezone

from nhl import api

VIAPLAY_ROOT = "https://content.viaplay.fi/pcdash-fi/urheilu"
SCHEDULE_BLOCK_TITLE = "Aikataulu"

# Team names as Viaplay writes them ("Home - Away")
VIAPLAY_TEAMS = {
    "anaheim": "ANA", "boston": "BOS", "buffalo": "BUF", "calgary": "CGY", "carolina": "CAR",
    "chicago": "CHI", "colorado": "COL", "columbus": "CBJ", "dallas": "DAL", "detroit": "DET",
    "edmonton": "EDM", "florida": "FLA", "los angeles": "LAK", "minnesota": "MIN", "montreal": "MTL",
    "montréal": "MTL", "nashville": "NSH", "new jersey": "NJD", "ny islanders": "NYI", "ny rangers": "NYR",
    "ottawa": "OTT", "philadelphia": "PHI", "pittsburgh": "PIT", "san jose": "SJS", "seattle": "SEA",
    "st. louis": "STL", "st louis": "STL", "tampa bay": "TBL", "toronto": "TOR", "utah": "UTA",
    "vancouver": "VAN", "vegas": "VGK", "washington": "WSH", "winnipeg": "WPG",
}

MATCH_WINDOW = timedelta(hours=3)   # Viaplay often starts the stream with a studio before puck drop
# A night counts as "published" when Viaplay already lists a later night too (it publishes night
# by night) and at least this share of the night's games is on Viaplay (guards against half-published nights).
MIN_SHARE_PER_NIGHT = 0.6


def _utc(s: str) -> datetime:
    return datetime.fromisoformat(s.replace("Z", "+00:00")).astimezone(timezone.utc)


def _night(start: datetime) -> date:
    """North American 'game night': 18:00 UTC matinees and 03:00 UTC late games share a night."""
    return (start - timedelta(hours=10)).date()


def fetch_viaplay_nhl(dates) -> list:
    """[(frozenset({'TOR','BOS'}), start_utc), ...] or None if Viaplay can't be read."""
    try:
        root = api.get_url(VIAPLAY_ROOT)
        block = next(b for b in root["_embedded"]["viaplay:blocks"] if b.get("title") == SCHEDULE_BLOCK_TITLE)
        block_url = block["_links"]["self"]["href"]
    except Exception as ex:  # noqa: BLE001
        print(f"  ! Viaplay schedule not available: {ex}")
        return None

    found = []
    for d in dates:
        page, pages = 1, 1
        while page <= pages:
            url = block_url.replace("pageNumber=1", f"pageNumber={page}") + f"&date={d.isoformat()}"
            try:
                data = api.get_url(url)
            except Exception as ex:  # noqa: BLE001
                print(f"  ! Viaplay {d}: {ex}")
                break
            pages = data.get("pageCount") or 1
            for p in (data.get("_embedded") or {}).get("viaplay:products", []):
                content = p.get("content") or {}
                if (content.get("format") or {}).get("title") != "NHL":
                    continue
                parts = [x.strip().lower() for x in (content.get("title") or "").split(" - ")]
                teams = {VIAPLAY_TEAMS.get(x) for x in parts}
                start = (p.get("epg") or {}).get("start")
                if len(parts) == 2 and None not in teams and len(teams) == 2 and start:
                    found.append((frozenset(teams), _utc(start)))
            page += 1
    return found


def services(games: list, viaplay: list) -> dict:
    """games: sanitized schedule games. Returns {game_id: 'Viaplay' | 'Disney+' | ''}."""
    out = {g["id"]: "" for g in games}
    if not viaplay:
        return out

    on_viaplay = set()
    for g in games:
        pair, start = frozenset({g["away"]["abbrev"], g["home"]["abbrev"]}), _utc(g["start_utc"])
        if any(pair == vp and abs(start - vs) <= MATCH_WINDOW for vp, vs in viaplay):
            on_viaplay.add(g["id"])
            out[g["id"]] = "Viaplay"

    nights: dict = {}
    for g in games:
        if g["status"] in ("postponed", "cancelled"):
            continue
        nights.setdefault(_night(_utc(g["start_utc"])), []).append(g)
    viaplay_nights = {_night(start) for _, start in viaplay}
    for night, night_games in nights.items():
        matched = sum(1 for g in night_games if g["id"] in on_viaplay)
        later_published = any(n > night for n in viaplay_nights)
        if matched and later_published and matched >= MIN_SHARE_PER_NIGHT * len(night_games):
            for g in night_games:
                if g["id"] not in on_viaplay:
                    out[g["id"]] = "Disney+"
    return out
