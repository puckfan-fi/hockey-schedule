"""Spoiler firewall for the schedule page.

The NHL schedule feed includes final scores, winning goalie/scorer, recap links, period
info etc. for finished games. The schedule page must never even *receive* that data, so
every game passes through `sanitize_game`, which builds a brand-new dict from an explicit
whitelist. Anything not listed here can never reach the schedule page.

`assert_clean` re-validates the result (exact key sets, value types and formats) so a
future edit that adds a field by mistake fails the build instead of leaking.
"""
import re

# Coarse status only. LIVE and CRIT ("critical" = late/close game) both become "live",
# FINAL/OFF both become "played", so the status never hints at how a game went.
_STATE = {"FUT": "upcoming", "PRE": "upcoming", "LIVE": "live", "CRIT": "live",
          "FINAL": "played", "OFF": "played"}
_SCHEDULE_STATE = {"PPD": "postponed", "CNCL": "cancelled", "SUSP": "suspended"}
_GAME_TYPES = {1: "Preseason", 2: "Regular season", 3: "Playoffs", 4: "All-Star"}

GAME_KEYS = {"id", "start_utc", "venue", "status", "game_type", "away", "home", "service", "finns"}
SERVICES = {"", "Viaplay", "Disney+"}  # where to watch in Finland
TEAM_KEYS = {"abbrev", "place", "name", "logo", "dark_logo"}
STATUSES = set(_STATE.values()) | set(_SCHEDULE_STATE.values())

_LOGO_RE = re.compile(r"^https://assets\.nhle\.com/logos/nhl/svg/[A-Z]{2,4}_(?:[a-z0-9]+_)?(light|dark)\.svg$")  # e.g. WSH_secondary_light.svg
_UTC_RE = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$")
_ABBREV_RE = re.compile(r"^[A-Z]{2,4}$")
_NAME_RE = re.compile(r"^[^\d<>()\[\]{}:;,]{1,40}$")  # a player's last name: no digits or punctuation
_TEXT_RE = re.compile(r"^[^\d<>]{0,80}$")  # names/venues: no digits at all, so no scores


class SpoilerLeak(AssertionError):
    pass


def _logo(url):
    return url if isinstance(url, str) and _LOGO_RE.match(url) else ""


def _team(t: dict) -> dict:
    return {
        "abbrev": t.get("abbrev", ""),
        "place": (t.get("placeName") or {}).get("default", ""),
        "name": (t.get("commonName") or {}).get("default", ""),
        "logo": _logo(t.get("logo")),
        "dark_logo": _logo(t.get("darkLogo")),
    }


def sanitize_game(g: dict) -> dict:
    status = _SCHEDULE_STATE.get(g.get("gameScheduleState")) or _STATE.get(g.get("gameState"), "upcoming")
    clean = {
        "id": int(g["id"]),
        "start_utc": g.get("startTimeUTC", ""),
        "venue": (g.get("venue") or {}).get("default", ""),
        "status": status,
        "game_type": _GAME_TYPES.get(g.get("gameType"), ""),
        "away": _team(g.get("awayTeam") or {}),
        "home": _team(g.get("homeTeam") or {}),
        "service": "",
        "finns": {"away": [], "home": []},
    }
    if not _TEXT_RE.match(clean["venue"]):
        clean["venue"] = ""
    assert_clean(clean)
    return clean


def assert_clean(game: dict) -> None:
    def fail(msg):
        raise SpoilerLeak(f"Schedule game {game.get('id')}: {msg}")

    if set(game) != GAME_KEYS:
        fail(f"unexpected keys {sorted(set(game) ^ GAME_KEYS)}")
    if not isinstance(game["id"], int):
        fail("id is not an int")
    if not _UTC_RE.match(game["start_utc"]):
        fail("bad start time")
    if game["status"] not in STATUSES:
        fail(f"bad status {game['status']!r}")
    if game["game_type"] not in set(_GAME_TYPES.values()) | {""}:
        fail("bad game type")
    if not _TEXT_RE.match(game["venue"]):
        fail("venue text not allowed")
    for side in ("away", "home"):
        t = game[side]
        if set(t) != TEAM_KEYS:
            fail(f"{side} team has unexpected keys {sorted(set(t) ^ TEAM_KEYS)}")
        if not _ABBREV_RE.match(t["abbrev"]):
            fail(f"{side} abbrev not allowed")
        for k in ("place", "name"):
            if not _TEXT_RE.match(t[k]):
                fail(f"{side}.{k} text not allowed")
        for k in ("logo", "dark_logo"):
            if t[k] and not _LOGO_RE.match(t[k]):
                fail(f"{side}.{k} not an NHL logo URL")
    f = game["finns"]
    if not isinstance(f, dict) or set(f) != {"away", "home"}:
        fail("finns must have exactly away/home")
    for side in ("away", "home"):
        if not isinstance(f[side], list) or len(f[side]) > 20 or not all(
                isinstance(n, dict) and set(n) == {"name", "g", "out"} and isinstance(n["name"], str)
                and _NAME_RE.match(n["name"]) and isinstance(n["g"], bool) and isinstance(n["out"], bool)
                for n in f[side]):
            fail(f"finns.{side} must be plain names with yes/no goalie and didn't-dress flags")
        if game["status"] != "played" and any(n["out"] for n in f[side]):
            fail("didn't-dress marks are only allowed on played games")
    if game["service"] not in SERVICES:
        fail(f"service {game['service']!r} not allowed")


def set_finns(game: dict, away: list, home: list) -> dict:
    """Attach Finnish players per team: [(last_name, is_goalie[, didnt_dress]), ...].
    didnt_dress is a plain yes/no: for skaters "not on the game sheet", for goalies "did not start".
    Nothing else about the game (minutes, relief appearances, stats) can pass through here."""
    game["finns"] = {side: [{"name": p[0], "g": bool(p[1]), "out": bool(p[2]) if len(p) > 2 else False}
                            for p in players]
                     for side, players in (("away", away), ("home", home))}
    assert_clean(game)
    return game


def set_service(game: dict, service: str) -> dict:
    """Attach the Finnish streaming service label (a fixed value, never free text)."""
    game["service"] = service
    assert_clean(game)
    return game
