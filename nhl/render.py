"""HTML rendering. Each page function only receives the data it is allowed to show."""
from datetime import date, datetime, timedelta, timezone
from html import escape
import re
from zoneinfo import ZoneInfo

PAGES = [  # file, label, short label (phone tab bar), icon, is_safe
    ("index.html", "Schedule", "Schedule", "🛡️", True),
    ("results.html", "Results", "Results", "⚠️", False),
    ("finns.html", "Finnish players", "Finns", "⚠️", False),
]


def e(s) -> str:
    return escape(str(s if s is not None else ""), quote=True)


# Images (set from build.py):
#   USE_TEAM_LOGOS     True  = official team logos, loaded by the browser from the NHL's image server
#                      False = neutral colour badges with the team abbreviation (away team outlined)
#   USE_PLAYER_PHOTOS  True  = NHL headshots; False = initials in team colours
USE_TEAM_LOGOS = True
USE_PLAYER_PHOTOS = False
CSS_VERSION = "1"  # set by build.py to a hash of style.css, so browsers never use a stale copy
_ABBREV_OK = re.compile(r"^[A-Z]{2,4}$")

# Team colours (background, text) for the badges.
TEAM_COLORS = {
    "ANA": ("#f47a38", "#fff"), "BOS": ("#ffb81c", "#000"), "BUF": ("#003087", "#fff"), "CAR": ("#c8102e", "#fff"),
    "CBJ": ("#002654", "#fff"), "CGY": ("#d2001c", "#fff"), "CHI": ("#cf0a2c", "#fff"), "COL": ("#6f263d", "#fff"),
    "DAL": ("#006847", "#fff"), "DET": ("#ce1126", "#fff"), "EDM": ("#041e42", "#ff4c00"), "FLA": ("#c8102e", "#fff"),
    "LAK": ("#111111", "#fff"), "MIN": ("#154734", "#fff"), "MTL": ("#af1e2d", "#fff"), "NJD": ("#ce1126", "#fff"),
    "NSH": ("#ffb81c", "#041e42"), "NYI": ("#00539b", "#fff"), "NYR": ("#0038a8", "#fff"), "OTT": ("#c52032", "#fff"),
    "PHI": ("#f74902", "#fff"), "PIT": ("#fcb514", "#000"), "SEA": ("#001628", "#99d9d9"), "SJS": ("#006d75", "#fff"),
    "STL": ("#002f87", "#fcb514"), "TBL": ("#002868", "#fff"), "TOR": ("#00205b", "#fff"), "UTA": ("#71afe5", "#000"),
    "VAN": ("#00205b", "#fff"), "VGK": ("#b4975a", "#000"), "WPG": ("#041e42", "#fff"), "WSH": ("#c8102e", "#fff"),
}

PRIME_TIME_HOURS = range(17, 23)  # Helsinki start 17:00–22:59 = watchable live at a normal hour
UTC = timezone.utc


# --------------------------------------------------------------------------- helpers
# ---- colour maths (WCAG contrast) used to make every badge readable in light and dark mode
CARD_LIGHT, CARD_DARK = "#ffffff", "#161b22"


def _rgb(c):
    c = c.lstrip("#")
    if len(c) == 3:
        c = "".join(x * 2 for x in c)
    return tuple(int(c[i:i + 2], 16) for i in (0, 2, 4))


def _lum(c):
    def ch(v):
        v /= 255
        return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4
    r, g, b = map(ch, _rgb(c))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(a, b):
    la, lb = sorted((_lum(a), _lum(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def _mix(c, toward, t):
    return "#" + "".join(f"{round(x + (y - x) * t):02x}" for x, y in zip(_rgb(c), _rgb(toward)))


def _readable(c, bg, toward, ratio=4.5):
    """Move colour c toward black/white just enough to reach `ratio` against bg."""
    for i in range(21):
        out = _mix(c, toward, i / 20)
        if contrast(out, bg) >= ratio:
            return out
    return toward


def _badge_style(abbrev: str) -> dict:
    bg, fg = TEAM_COLORS.get(abbrev, ("#667085", "#ffffff"))
    if contrast(fg, bg) < 4.5:  # e.g. white on orange -> pick black or white, whichever reads better
        fg = max(("#000000", "#ffffff"), key=lambda x: contrast(x, bg))
    return {"bg": bg, "fg": fg,
            "out": _readable(bg, CARD_LIGHT, "#000000"),   # away badge outline/text, light mode
            "outd": _readable(bg, CARD_DARK, "#ffffff")}   # away badge outline/text, dark mode


BADGE = {a: _badge_style(a) for a in TEAM_COLORS}


def badge(abbrev: str, cls: str = "logo", away: bool = False) -> str:
    st = BADGE.get(abbrev) or _badge_style(abbrev)
    if away:  # "away jersey": outlined in the team colour
        style = f'--c:{st["out"]};--cd:{st["outd"]}'
        return f'<span class="{cls} badge away" style="{style}" title="{e(abbrev)} (away)">{e(abbrev)}</span>'
    return f'<span class="{cls} badge" style="background:{st["bg"]};color:{st["fg"]}" title="{e(abbrev)}">{e(abbrev)}</span>'


def headshot(info: dict, team: str) -> str:
    url = info.get("headshot", "")
    if USE_PLAYER_PHOTOS and url.startswith("https://assets.nhle.com/mugs/"):
        return f'<img class="headshot" src="{e(url)}" alt="" loading="lazy">'
    bg, fg = TEAM_COLORS.get(team, ("#667085", "#fff"))
    initials = (info.get("firstName", {}).get("default", "")[:1] + info.get("lastName", {}).get("default", "")[:1]).upper()
    return f'<span class="headshot initials" style="background:{bg};color:{fg}">{e(initials)}</span>'


LOGO_PX = {"xs": 18, "sm": 26, "md": 32, "lg": 40}  # must match .logo.sm / .logo.md in style.css


def logo(light: str, dark: str, alt: str, cls: str = "logo", away: bool = False) -> str:
    if not USE_TEAM_LOGOS or not light:
        return badge(alt, cls, away)
    # Plain <img> elements with their real display size written into the HTML, so a logo can
    # never render larger than its slot (even with an old/missing stylesheet or in Safari).
    # Two images: the light-background logo, and the NHL's dark-background version for dark mode.
    # Home/away is shown by the order ("away @ home"), so both teams look the same.
    px = next((v for k, v in LOGO_PX.items() if k in cls.split()), 38)
    common = f'width="{px}" height="{px}" loading="lazy" decoding="async"'
    out = f'<img class="{cls} tl lt" src="{e(light)}" alt="{e(alt)}" title="{e(alt)}" {common}>'
    if dark:
        out += f'<img class="{cls} tl dk" src="{e(dark)}" alt="" aria-hidden="true" {common}>'
    return out


def team_logo_url(abbrev: str, dark: bool = False) -> str:
    if not _ABBREV_OK.match(abbrev or ""):
        return ""  # unexpected value -> fall back to a badge
    return f"https://assets.nhle.com/logos/nhl/svg/{abbrev}_{'dark' if dark else 'light'}.svg"


def abbr_logo(abbrev: str, cls: str = "logo sm", away: bool = False) -> str:
    return logo(team_logo_url(abbrev), team_logo_url(abbrev, True), abbrev, cls, away)


def utc(s: str) -> datetime:
    return datetime.fromisoformat(s.replace("Z", "+00:00")).astimezone(UTC)


def night_of(start: datetime) -> date:
    """North American 'game night': an 18:00 UTC matinee and a 03:00 UTC late game share a night."""
    return (start.astimezone(UTC) - timedelta(hours=10)).date()


def dmy(d) -> str:
    return d.strftime("%d.%m.%y")


def night_label(d: date, tonight: date) -> str:
    rel = {0: "Tonight", -1: "Last night", 1: "Tomorrow night"}.get((d - tonight).days)
    pretty = f'{d.strftime("%a")} {dmy(d)}'
    return f"{rel} · {pretty}" if rel else pretty


# --------------------------------------------------------------------------- page shell
def page(active: str, title: str, body: str, updated: str, gate_key: str = "", script: str = "",
         info: bool = False) -> str:
    def links(short: bool) -> str:
        return "".join(
            f'<a href="{f}" class="{"active" if f == active else ""}" title="{"No results on this page" if safe else "Contains results"}">'
            f'<span class="ico" aria-hidden="true">{ico}</span><span class="lbl">{e(sn if short else n)}</span>'
            f'{"" if safe else "<span class=sr> (contains results)</span>"}</a>'
            for f, n, sn, ico, safe in PAGES)
    nav = links(False)
    tabbar = f'<nav class="tabbar" aria-label="Pages">{links(True)}</nav>'
    info_btn = ('<button type="button" class="iconbtn infobtn" aria-label="Show explanations" '
                'onclick="document.body.classList.toggle(\'show-legend\')">ⓘ</button>') if info else ""
    actions = (f'<div class="hacts">{info_btn}<button type="button" class="iconbtn" aria-label="Refresh" '
               f'onclick="refreshPage()">↻</button></div>')
    gate = ""
    body_cls = "" if dict((f, sf) for f, _, _, _, sf in PAGES).get(active, True) else "spoilers"
    if gate_key:
        body_cls += " gated"
        gate = """
<div class="gate">
  <h2>This page shows results</h2>
  <p>Scores and stats are below. Continue only if you want to see them.</p>
  <button class="primary" onclick="reveal()">Show results</button>
</div>
<noscript><style>body.gated .gated-content{display:block}</style></noscript>"""
        script = f"""
const GATE='{gate_key}';
function reveal(){{document.body.classList.remove('gated');try{{sessionStorage.setItem(GATE,'1')}}catch(_){{}}}}
try{{if(sessionStorage.getItem(GATE))document.body.classList.remove('gated')}}catch(_){{}}
""" + script
        body = f'<div class="gated-content">{body}</div>'
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<meta name="robots" content="noindex">
<meta name="theme-color" content="#0b1f3a">
<meta name="apple-mobile-web-app-capable" content="yes">
<meta name="mobile-web-app-capable" content="yes">
<meta name="apple-mobile-web-app-status-bar-style" content="black-translucent">
<meta name="apple-mobile-web-app-title" content="Hockey">
<title>{e(title)} · Spoiler-free hockey</title>
<link rel="manifest" href="manifest.webmanifest">
<link rel="icon" type="image/png" href="icon-192.png">
<link rel="apple-touch-icon" href="icon-180.png">
<link rel="stylesheet" href="style.css?v={CSS_VERSION}">
</head>
<body class="{body_cls}">
<header><div class="bar"><div class="titlebar"><div class="title">🏒 Spoiler-free hockey</div>{actions}</div><nav class="topnav">{nav}</nav></div></header>
<main>{gate}{body}</main>
{tabbar}
<div class="toast" id="toast" role="status" aria-live="polite"></div>
<footer>Updated {e(updated)}<br>
Unofficial, non-commercial fan page for personal use. Not affiliated with, endorsed or sponsored by the
National Hockey League or any of its teams. Team and league names and logos are trademarks of their respective owners.
Schedule and statistics come from publicly available NHL data.</footer>
<script>
(function(){{  // keep sticky night headings exactly below the header, even when iOS reports the notch late
  const hd=document.querySelector('header'), set=()=>document.documentElement.style.setProperty('--hdr', hd.offsetHeight+'px');
  set(); addEventListener('load',set); addEventListener('resize',set); addEventListener('orientationchange',()=>setTimeout(set,300));
  if (window.ResizeObserver) new ResizeObserver(set).observe(hd, {{box: 'border-box'}});
}})();
// ↻: fetch a fresh copy (bypassing the phone's cache), keep the scroll position, confirm with a toast
function refreshPage(){{
  try{{sessionStorage.setItem('keepScroll', String(scrollY));sessionStorage.setItem('refreshed','1')}}catch(_){{}}
  location.replace(location.pathname + '?r=' + Date.now());
}}
if ('scrollRestoration' in history) history.scrollRestoration='manual';
const KEEP_SCROLL = (function(){{try{{const v=sessionStorage.getItem('keepScroll');sessionStorage.removeItem('keepScroll');return v===null?null:+v}}catch(_){{return null}}}})();
addEventListener('load',()=>{{
  if (KEEP_SCROLL!==null) {{ const go=()=>scrollTo(0,KEEP_SCROLL); go(); requestAnimationFrame(go); setTimeout(go,120); }}
  let r=null; try{{r=sessionStorage.getItem('refreshed');sessionStorage.removeItem('refreshed')}}catch(_){{}}
  if (r) {{ const t=document.getElementById('toast'); t.textContent='Refreshed · data updated {e(updated)}'; t.classList.add('on'); setTimeout(()=>t.classList.remove('on'),2600); }}
  if (location.search.indexOf('r=')>-1) history.replaceState(null,'',location.pathname);
}});
function getTeams(){{try{{return JSON.parse(localStorage.getItem('teams')||'[]')}}catch(_){{return []}}}}
function setTeams(t){{try{{localStorage.setItem('teams',JSON.stringify(t))}}catch(_){{}}}}
{script}
</script>
</body>
</html>
"""


# --------------------------------------------------------------------------- schedule
def render_schedule(games: list, tonight: date, tz: ZoneInfo, updated: str) -> str:
    """`games` must be output of sanitize.sanitize_game — nothing else is accepted."""
    by_night: dict = {}
    for g in sorted(games, key=lambda g: g["start_utc"]):
        start = utc(g["start_utc"])
        by_night.setdefault(night_of(start), []).append((start.astimezone(tz), g))

    teams = sorted({(g[s]["abbrev"], f'{g[s]["place"]} {g[s]["name"]}'.strip()) for g in games for s in ("away", "home")},
                   key=lambda t: t[1])
    team_boxes = "".join(
        f'<label class="tbox"><input type="checkbox" value="{e(a)}">{abbr_logo(a)}<span>{e(n)}</span></label>' for a, n in teams)

    out = [
        f'<div class="banner safe">🛡️ <span>Spoiler-free: no game outcomes on this page</span>'
        f'<span class="upd">Updated {e(updated)}</span></div>',
        '<div class="toolbar">'
        f'<details class="teams" id="teams"><summary id="teamsum">All teams</summary><div class="tpanel">'
        f'<div class="tgrid">{team_boxes}</div>'
        '<div class="tactions"><button type="button" onclick="clearTeams()">Clear</button>'
        '<button type="button" class="primary" onclick="document.getElementById(\'teams\').open=false">Done</button></div>'
        '</div></details>'
        '<button type="button" class="toggle" id="finsOnly" aria-pressed="false">🇫🇮 Games with Finns</button>'
        '<button type="button" onclick="goTonight()">Jump to tonight</button>'
        '</div>',
        '<p class="legend sched-legend" onclick="document.body.classList.remove(\'show-legend\')">📺 In Finland: <span class="svc viaplay">Viaplay</span> = on Viaplay\'s schedule · '
        '<span class="svc disney">Disney+*</span> = not on Viaplay\'s schedule, which means almost certainly Disney+ (ESPN). '
        'Shown about a week ahead. <span class="prime-key"></span> Gold edge = prime time (starts between 17:00 and 23:00 Finnish time). '
        + ("" if USE_TEAM_LOGOS else 'Away team = outlined badge. ') + 'Away team is listed first. (G) = goalkeeper.</p>',
    ]
    for night in sorted(by_night):
        cls = "day today" if night == tonight else "day"
        anchor = ' id="tonight"' if night == tonight else ""
        n = len(by_night[night])
        out.append(f'<section class="dayblock{" tonight" if night == tonight else ""}"><h2 class="{cls}"{anchor}>{e(night_label(night, tonight))}'
                   f'<span class="count">{n} game{"s" if n != 1 else ""}</span></h2>')
        for start, g in by_night[night]:
            st = g["status"]
            late = start.date() > night
            wd = f'<span class="wd{" late" if late else ""}">{e(start.strftime("%a"))}</span>'
            if st == "upcoming":
                when = f'<b class="tt">{start:%H:%M}</b>{wd}'
            elif st == "live":
                when = f'<b class="tt">{start:%H:%M}</b><span class="chip live">Live</span>'
            elif st == "played":
                when = f'<b class="tt">{start:%H:%M}</b>{wd}<span class="played">✓ Played</span>'
            else:  # postponed / cancelled / suspended: original time struck through, status label on the right
                when = f'<s class="tt offtime">{start:%H:%M}</s>{wd}'
            a, h = g["away"], g["home"]
            chips = {"Viaplay": '<span class="svc viaplay">Viaplay</span>',
                     "Disney+": '<span class="svc disney" title="Not on Viaplay\'s schedule, which means almost certainly Disney+ (ESPN)">Disney+*</span>'
                     }.get(g["service"], "")
            prime = " prime" if start.hour in PRIME_TIME_HOURS and st == "upcoming" else ""
            if st not in ("upcoming", "live", "played"):
                chips = f'<span class="chip off">{e(st.capitalize())}</span>' + chips
            meta = [x for x in ([g["game_type"]] if g["game_type"] not in ("", "Regular season") else []) + [g["venue"]] if x]

            def trow(side: str) -> str:
                t, players = g[side], g["finns"][side]
                fi = ""
                if players:
                    names = ", ".join(e(p["name"]) + (' <span class="gk">(G)</span>' if p["g"] else "") for p in players)
                    fi = f'<span class="fi">🇫🇮 {names}</span>'
                return (f'<div class="trow {side}" title="{e(t["place"])} {e(t["name"])}">'
                        f'{abbr_logo(t["abbrev"], "logo lg", away=side == "away")}'
                        f'<span class="tm"><span class="nm">{e(t["name"] or t["abbrev"])}</span>{fi}</span></div>')

            has_fin = bool(g["finns"]["away"] or g["finns"]["home"])
            # Card: a quiet top line (time · weekday · status … labels), then the two teams, then the venue.
            out.append(
                f'<div class="game {e(st)}{prime}" data-teams="{e(a["abbrev"])} {e(h["abbrev"])}" '
                f'data-finns="{1 if has_fin else 0}">'
                f'<div class="ctop"><span class="when">{when}</span>{f"<span class=svcs>{chips}</span>" if chips else ""}</div>'
                f'<div class="trows">{trow("away")}{trow("home")}</div>'
                f'<div class="venue">{e(" · ".join(meta))}</div></div>'
            )
        out.append("</section>")
    if not by_night:
        out.append('<p class="muted">No games scheduled in the coming days.</p>')
    out.append('<p class="muted empty" id="nomatch" hidden>No games match the filters.</p>')

    script = """
const boxes=[...document.querySelectorAll('#teams input')], finBtn=document.getElementById('finsOnly');
let finsOnly=false; try{finsOnly=localStorage.getItem('finsOnly')==='1'}catch(_){}
function apply(){
  const sel=boxes.filter(b=>b.checked).map(b=>b.value); setTeams(sel);
  try{localStorage.setItem('finsOnly',finsOnly?'1':'0')}catch(_){}
  finBtn.setAttribute('aria-pressed',finsOnly); finBtn.classList.toggle('on',finsOnly);
  document.getElementById('teamsum').textContent = sel.length ? 'Teams: '+sel.join(', ') : 'All teams';
  let any=false;
  document.querySelectorAll('.game').forEach(g=>{
    const ok=(!sel.length||g.dataset.teams.split(' ').some(t=>sel.includes(t)))&&(!finsOnly||g.dataset.finns==='1');
    g.style.display=ok?'':'none'; any=any||ok;});
  document.querySelectorAll('.dayblock').forEach(s=>{s.style.display=[...s.querySelectorAll('.game')].some(g=>g.style.display!=='none')?'':'none'});
  document.getElementById('nomatch').hidden=any;
}
const saved=getTeams(); boxes.forEach(b=>{b.checked=saved.includes(b.value); b.addEventListener('change',apply)});
finBtn.addEventListener('click',()=>{finsOnly=!finsOnly;apply()});
function clearTeams(){boxes.forEach(b=>b.checked=false);apply()}
function goTonight(){const el=document.getElementById('tonight');if(el)el.scrollIntoView({behavior:'smooth',block:'start'})}
apply();
if(!location.hash&&KEEP_SCROLL===null){const el=document.getElementById('tonight');if(el)window.scrollTo(0,el.getBoundingClientRect().top+window.scrollY-document.querySelector('header').offsetHeight-8)}
"""
    return page("index.html", "Schedule", "\n".join(out), updated, script=script, info=True)


# --------------------------------------------------------------------------- results
def _outcome(g: dict) -> str:
    st = g.get("gameState")
    if st in ("LIVE", "CRIT"):
        pd = g.get("periodDescriptor") or {}
        clock = (g.get("clock") or {}).get("timeRemaining", "")
        per = {"OT": "OT", "SO": "SO"}.get(pd.get("periodType"), f'P{pd.get("number", "")}')
        return f'<span class="chip live">Live</span> {e(per)} {e(clock)}'
    last = (g.get("gameOutcome") or {}).get("lastPeriodType", "REG")
    return "Final" + {"OT": " (OT)", "SO": " (SO)"}.get(last, "")


def _goal_tags(goal: dict) -> str:
    tags = []
    s = goal.get("strength")
    if s in ("pp", "sh"):
        tags.append(s.upper())
    if goal.get("goalModifier") == "empty-net":
        tags.append("EN")
    return "".join(f'<span class="tag">{t}</span>' for t in tags)


def _playoff_marks(standings: list) -> dict:
    """{abbrev: 'div' | 'WC1' | 'WC2'} — top 3 per division + 2 wild cards per conference."""
    marks, by_conf = {}, {}
    for t in standings:
        ab = (t.get("teamAbbrev") or {}).get("default", "")
        if t.get("divisionSequence", 99) <= 3:
            marks[ab] = "div"
        else:
            by_conf.setdefault(t.get("conferenceName", ""), []).append(t)
    for teams in by_conf.values():
        if all(t.get("wildcardSequence") for t in teams):
            teams.sort(key=lambda t: t["wildcardSequence"])
        else:
            teams.sort(key=lambda t: (-t.get("points", 0), t.get("gamesPlayed", 0), -t.get("wins", 0)))
        for i, t in enumerate(teams[:2]):
            marks[(t.get("teamAbbrev") or {}).get("default", "")] = f"WC{i + 1}"
    return marks


def render_results(score_days: list, standings: list, fin_ids: set, tonight: date, tz: ZoneInfo, updated: str) -> str:
    out = [
        '<div class="banner warn">⚠️ <span>Results are hidden until you tap a game.</span></div>',
        '<div class="toolbar"><button type="button" onclick="revealAll(true)">Reveal all games</button>'
        '<button type="button" onclick="revealAll(false)">Hide all again</button></div>',
    ]
    for d, games in score_days:
        games = [g for g in games if g.get("gameState") in ("FINAL", "OFF", "LIVE", "CRIT")]
        if not games:
            continue
        out.append(f'<h2 class="day{" today" if d == tonight else ""}">{e(night_label(d, tonight))}</h2><div class="grid">')
        for g in games:
            a, h = g["awayTeam"], g["homeTeam"]
            final = g.get("gameState") in ("FINAL", "OFF")
            venue = (g.get("venue") or {}).get("default", "")
            start = utc(g["startTimeUTC"]).astimezone(tz) if g.get("startTimeUTC") else None
            when = f'{start:%a %H:%M}' if start else ""

            def tname(t):
                return e((t.get("name") or {}).get("default", t["abbrev"]))

            # Hidden state: only what the schedule already shows (teams, time, venue). Same size for every game.
            plain = (f'<div class="hdr"><span>{e(when)}</span><span>{e(venue)}</span></div>'
                     f'<div class="row">{abbr_logo(a["abbrev"], "logo md", away=True)}<span><b>{tname(a)}</b></span></div>'
                     f'<div class="row">{abbr_logo(h["abbrev"], "logo md")}<span><b>{tname(h)}</b></span></div>'
                     f'<button type="button" class="reveal">Show result</button>')

            rows = []
            for t, other, is_away in ((a, h, True), (h, a, False)):
                lose = final and t.get("score", 0) < other.get("score", 0)
                win = final and t.get("score", 0) > other.get("score", 0)
                rows.append(
                    f'<div class="row{" loser" if lose else ""}{" winner" if win else ""}">{abbr_logo(t["abbrev"], "logo md", away=is_away)}'
                    f'<span><b>{tname(t)}</b></span>'
                    f'<span class="sog">{e(t.get("sog", ""))} SOG</span>'
                    f'<span class="sc">{"<i class=win-mark>▸</i>" if win else ""}{e(t.get("score", 0))}</span></div>')
            goals, fin_goals = [], []
            for gl in g.get("goals") or []:
                pd = gl.get("periodDescriptor") or {}
                per = pd.get("periodType") if pd.get("periodType") in ("OT", "SO") else f'P{gl.get("period", "")}'
                is_fin = gl.get("playerId") in fin_ids
                gtd = gl.get("goalsToDate")
                sname = e((gl.get("name") or {}).get("default", ""))
                scorer = sname + (f" ({e(gtd)})" if gtd is not None else "")
                if is_fin:
                    scorer = f'<span class="fin">🇫🇮 {scorer}</span>'
                    fin_goals.append(f"{sname} G")
                ast_list = gl.get("assists") or []
                for x in ast_list:
                    if x.get("playerId") in fin_ids:
                        fin_goals.append(f'{e(x["name"]["default"])} A')
                assists = ", ".join(
                    (f'<span class="fin">🇫🇮 {e(x["name"]["default"])}</span>' if x.get("playerId") in fin_ids
                     else e(x["name"]["default"])) for x in ast_list
                ) or ("shootout winner" if per == "SO" else "unassisted")
                goals.append(
                    f'<li><span class="t">{e(per)} {e(gl.get("timeInPeriod", ""))}</span>{abbr_logo(gl.get("teamAbbrev", ""), "logo sm")}'
                    f'<span>{scorer}{_goal_tags(gl)}<span class="ast">{assists}</span></span></li>')
            fin_line = ""
            if fin_goals:
                tally: dict = {}
                for f in fin_goals:
                    nm, kind = f.rsplit(" ", 1)
                    tally.setdefault(nm, [0, 0])[0 if kind == "G" else 1] += 1
                fin_line = '<div class="finline">🇫🇮 ' + " · ".join(f"{nm} {g_}+{a_}" for nm, (g_, a_) in tally.items()) + "</div>"
            goals_html = (f'<details class="goaldet"><summary>Goals ({len(goals)})</summary><ul class="goals">{"".join(goals)}</ul></details>'
                          if goals else "")
            full = (f'<div class="hdr"><span>{_outcome(g)}</span><span>{e(venue)}</span></div>'
                    f'{"".join(rows)}{fin_line}{goals_html}'
                    f'<button type="button" class="reveal subtle" onclick="toggle(this.closest(\'.result\'),false)">Hide</button>')
            out.append(f'<div class="result" data-id="{e(g["id"])}"><div class="plain" role="button" tabindex="0" '
                       f'onclick="toggle(this.closest(\'.result\'),true)">{plain}</div><div class="full">{full}</div></div>')
        out.append("</div>")

    if standings:
        marks = _playoff_marks(standings)
        out.append('<h2 class="section">Standings</h2>'
                   '<div class="spoilbox" id="standings"><button type="button" class="primary" '
                   'onclick="document.getElementById(\'standings\').classList.add(\'open\')">Show standings</button>'
                   '<div class="full">'
                   '<p class="legend"><span class="po-key"></span> Playoff spot (top 3 in division) · '
                   '<span class="tag wc">WC</span> Wild card (2 per conference)<span class="phone-only"> · Tap a team for W/L/OTL, last 10 and streak.</span></p>')
        divisions: dict = {}
        for t in standings:
            divisions.setdefault((t.get("conferenceName", ""), t.get("divisionName", "")), []).append(t)
        for (conf, div), teams in sorted(divisions.items()):
            teams.sort(key=lambda t: t.get("divisionSequence", 99))
            rows = []
            for t in teams:
                ab = (t.get("teamAbbrev") or {}).get("default", "")
                streak = f'{t.get("streakCode", "")}{t.get("streakCount", "")}'
                l10 = f'{t.get("l10Wins", 0)}-{t.get("l10Losses", 0)}-{t.get("l10OtLosses", 0)}'
                gd = t.get("goalDifferential", 0)
                mk = marks.get(ab, "")
                cls = "po" if mk == "div" else "wcrow" if mk else ""
                tag = f' <span class="tag wc">{mk}</span>' if mk.startswith("WC") else ""
                rows.append(
                    f'<tr class="{cls} srow" onclick="this.classList.toggle(\'open\')"><td><span class="tm">{abbr_logo(ab)}{e((t.get("teamCommonName") or {}).get("default", ab))}{tag}</span></td>'
                    f'<td>{e(t.get("gamesPlayed", ""))}</td><td class="wide">{e(t.get("wins", ""))}</td><td class="wide">{e(t.get("losses", ""))}</td>'
                    f'<td class="wide">{e(t.get("otLosses", ""))}</td><td class="pts">{e(t.get("points", ""))}</td>'
                    f'<td>{"+" if gd > 0 else ""}{e(gd)}</td><td class="wide">{e(l10)}</td><td class="wide">{e(streak)}</td></tr>'
                    f'<tr class="det"><td colspan="9">W {e(t.get("wins", ""))} · L {e(t.get("losses", ""))} · OTL {e(t.get("otLosses", ""))}'
                    f' · Last 10: {e(l10)} · Streak: {e(streak)}</td></tr>')
            out.append(f'<div class="scroll"><table><tr><th>{e(div)} <span class="muted">· {e(conf)}</span></th>'
                       '<th>GP</th><th class="wide">W</th><th class="wide">L</th><th class="wide">OTL</th><th>PTS</th><th>GD</th>'
                       '<th class="wide">L10</th><th class="wide">Strk</th></tr>'
                       f'{"".join(rows)}</table></div>')
        out.append("</div></div>")

    script = """
const KEY='rev-results';
function revealed(){try{return new Set(JSON.parse(sessionStorage.getItem(KEY)||'[]'))}catch(_){return new Set()}}
function save(s){try{sessionStorage.setItem(KEY,JSON.stringify([...s]))}catch(_){}}
const wide=matchMedia('(min-width: 700px)').matches;
function toggle(card,open){card.classList.toggle('open',open);
  const s=revealed(); open?s.add(card.dataset.id):s.delete(card.dataset.id); save(s);
  if(open&&wide){const d=card.querySelector('details');if(d)d.open=true}}
function revealAll(open){document.querySelectorAll('.result').forEach(c=>toggle(c,open))}
const was=revealed(); document.querySelectorAll('.result').forEach(c=>{if(was.has(c.dataset.id))toggle(c,true)});
"""
    return page("results.html", "Results", "\n".join(out), updated, script=script)


# --------------------------------------------------------------------------- Finnish players
def render_finns(players: list, tonight: date, updated: str, window_days: int, max_games: int) -> str:
    """players: [{info, team, games:[game-log rows + 'result' str|None]}] (games newest first)"""
    skaters = [p for p in players if p["info"].get("positionCode") != "G"]
    goalies = [p for p in players if p["info"].get("positionCode") == "G"]

    def tot(p, k):
        return sum(g.get(k, 0) or 0 for g in p["games"])

    def name(p):
        i = p["info"]
        return f'{i["firstName"]["default"]} {i["lastName"]["default"]}'

    def attrs(p):
        return f'data-pos="{"G" if p["info"].get("positionCode") == "G" else "S"}" data-team="{e(p["team"])}"'

    def sv_pct(sa, ga):
        return f'{(sa - ga) / sa:.3f}'.lstrip("0") if sa else "–"

    skaters.sort(key=lambda p: (-tot(p, "points"), -tot(p, "goals"), -len(p["games"]), name(p)))
    goalies.sort(key=lambda p: (-len(p["games"]), name(p)))

    out = [f'<div class="banner warn">⚠️ <span>Contains results · Finnish players (by nationality), last {max_games} games '
           f'within {window_days} days.</span></div>',
           '<div class="toolbar seg" role="group">'
           '<button type="button" class="toggle on" data-pos="A">All</button>'
           '<button type="button" class="toggle" data-pos="S">Skaters</button>'
           '<button type="button" class="toggle" data-pos="G">Goalies</button>'
           '<button type="button" class="toggle" id="mine">My teams only</button></div>',
           '<p class="legend" id="mine-note" hidden>Pick your teams with the team filter on the Schedule page.</p>']

    # Last night's Finns
    dates = [g["gameDate"] for p in players for g in p["games"]]
    if dates:
        last = max(dates)
        items = []
        for p in skaters + goalies:
            g = next((x for x in p["games"] if x["gameDate"] == last), None)
            if not g:
                continue
            res = g.get("result")
            res_html = f' <span class="res-{res[0].lower()}">{e(res.split(" ")[0])}</span>' if res else ""
            if p["info"].get("positionCode") == "G":
                sa, ga = g.get("shotsAgainst", 0), g.get("goalsAgainst", 0)
                line = f'{sa - ga}/{sa} SV'
            else:
                line = f'{g.get("goals", 0)}+{g.get("assists", 0)}'
            hot = " hot" if g.get("points", 0) >= 2 else ""
            items.append(f'<li class="lastrow{hot}" {attrs(p)}>{abbr_logo(p["team"])}<span class="nm">{e(p["info"]["lastName"]["default"])}</span>'
                         f'<b>{e(line)}</b>{res_html}</li>')
        if items:
            ld = date.fromisoformat(last)
            title = night_label(ld, tonight) if (tonight - ld).days <= 1 else f"Latest games · {night_label(ld, tonight)}"
            out.append(f'<h2 class="section">{e(title)}</h2><ul class="lastnight">{"".join(items)}</ul>')

    out.append('<p class="legend"><span class="hot-key"></span> Highlighted = 3+ points over the period (tables) '
               'or 2+ points in one game.</p>')

    # Leaderboards
    rows = []
    for p in skaters:
        if not p["games"]:
            continue
        pm = tot(p, "plusMinus")
        rows.append(f'<tr class="{"hot" if tot(p, "points") >= 3 else ""}" {attrs(p)}><td><span class="tm">{abbr_logo(p["team"])}{e(name(p))}</span></td>'
                    f'<td class="l wide">{e(p["info"].get("positionCode", ""))}</td><td>{len(p["games"])}</td>'
                    f'<td>{tot(p, "goals")}</td><td>{tot(p, "assists")}</td><td class="pts">{tot(p, "points")}</td>'
                    f'<td>{"+" if pm > 0 else ""}{pm}</td><td class="wide">{tot(p, "shots")}</td></tr>')
    if rows:
        out.append('<section class="block" data-pos="S"><h2 class="section">Skaters</h2><div class="scroll"><table><tr><th>Player</th><th class="l wide">Pos</th>'
                   '<th>GP</th><th>G</th><th>A</th><th>P</th><th>+/-</th><th class="wide">SOG</th></tr>' + "".join(rows) + "</table></div></section>")

    rows = []
    for p in goalies:
        if not p["games"]:
            continue
        sa, ga = tot(p, "shotsAgainst"), tot(p, "goalsAgainst")
        dec = [g.get("decision") for g in p["games"]]
        rec = f'{dec.count("W")}-{dec.count("L")}-{dec.count("O")}'
        rows.append(f'<tr {attrs(p)}><td><span class="tm">{abbr_logo(p["team"])}{e(name(p))}</span></td><td>{len(p["games"])}</td>'
                    f'<td>{rec}</td><td class="wide">{sa}</td><td>{ga}</td><td class="pts">{sv_pct(sa, ga)}</td><td class="wide">{tot(p, "shutouts")}</td></tr>')
    if rows:
        out.append('<section class="block" data-pos="G"><h2 class="section">Goalies</h2><div class="scroll"><table><tr><th>Goalie</th><th>GP</th><th>W-L-OT</th>'
                   '<th class="wide">SA</th><th>GA</th><th>SV%</th><th class="wide">SO</th></tr>' + "".join(rows) + "</table></div></section>")

    # Player cards (newest game first)
    out.append('<h2 class="section">Game by game</h2><div class="players">')
    for p in skaters + goalies:
        if not p["games"]:
            continue
        i = p["info"]
        is_g = i.get("positionCode") == "G"
        trs, lis = [], []
        for g in p["games"]:
            d = datetime.strptime(g["gameDate"], "%Y-%m-%d").strftime("%d.%m.")
            opp = f'{"vs" if g.get("homeRoadFlag") == "H" else "@"} {g.get("opponentAbbrev", "")}'
            res = g.get("result")
            res_html = f'<span class="res-{res[0].lower()}">{e(res)}</span>' if res else '<span class="muted">–</span>'
            if is_g:
                sv = f'{g.get("savePctg", 0):.3f}'.lstrip("0") if g.get("shotsAgainst") else "–"
                lis.append(f'<li><div class="l1"><span class="d">{d}</span><span class="o">{e(opp)}</span>{res_html}'
                           f'<span class="v"><b>{g.get("shotsAgainst", 0) - g.get("goalsAgainst", 0)}/{g.get("shotsAgainst", 0)}</b> · {sv}</span></div>'
                           f'<div class="l2">Decision {e(g.get("decision") or "–")} · TOI {e(g.get("toi", ""))}</div></li>')
                trs.append(f'<tr><td>{d}</td><td class="l">{e(opp)}</td><td class="l">{res_html}</td>'
                           f'<td>{e(g.get("decision") or "–")}</td><td>{g.get("shotsAgainst", 0) - g.get("goalsAgainst", 0)}/{g.get("shotsAgainst", 0)}</td>'
                           f'<td class="pts">{sv}</td><td>{e(g.get("toi", ""))}</td></tr>')
            else:
                pm = g.get("plusMinus", 0)
                lis.append(f'<li class="{"hot" if g.get("points", 0) >= 2 else ""}"><div class="l1"><span class="d">{d}</span>'
                           f'<span class="o">{e(opp)}</span>{res_html}'
                           f'<span class="v"><b>{g.get("goals", 0)}+{g.get("assists", 0)}</b> · {"+" if pm > 0 else ""}{pm}</span></div>'
                           f'<div class="l2">{g.get("shots", 0)} SOG · TOI {e(g.get("toi", ""))}</div></li>')
                trs.append(f'<tr class="{"hot" if g.get("points", 0) >= 2 else ""}"><td>{d}</td><td class="l">{e(opp)}</td>'
                           f'<td class="l">{res_html}</td><td>{g.get("goals", 0)}</td><td>{g.get("assists", 0)}</td>'
                           f'<td class="pts">{g.get("points", 0)}</td><td>{"+" if pm > 0 else ""}{pm}</td>'
                           f'<td>{g.get("shots", 0)}</td><td>{e(g.get("toi", ""))}</td></tr>')
        head = ('<tr><th>Date</th><th class="l">Opp</th><th class="l">Team</th><th>Dec</th><th>Saves</th><th>SV%</th><th>TOI</th></tr>'
                if is_g else
                '<tr><th>Date</th><th class="l">Opp</th><th class="l">Team</th><th>G</th><th>A</th><th>P</th><th>+/-</th><th>SOG</th><th>TOI</th></tr>')
        summary = (f'<b>{sum(1 for g in p["games"] if g.get("decision") == "W")}W</b>{len(p["games"])} GP' if is_g
                   else f'<b>{tot(p, "goals")}+{tot(p, "assists")}</b>{len(p["games"])} GP')
        out.append(
            f'<div class="player" {attrs(p)}><div class="top">{headshot(i, p["team"])}'
            f'<div><div class="nm">{e(name(p))}</div><div class="sub">{abbr_logo(p["team"])}{e(p["team"])} · '
            f'#{e(i.get("sweaterNumber", ""))} · {e(i.get("positionCode", ""))} · {e((i.get("birthCity") or {}).get("default", ""))}</div></div>'
            f'<div class="tot">{summary}</div></div>'
            f'<div class="scroll gtable"><table>{head}{"".join(trs)}</table></div>'
            f'<ul class="glist">{"".join(lis)}</ul></div>')
    out.append("</div>")

    idle = [p for p in players if not p["games"]]
    if idle:
        names = ", ".join(f'{name(p)} ({p["team"]})' for p in sorted(idle, key=name))
        out.append(f'<p class="muted" style="margin-top:16px">No games in the last {window_days} days: {e(names)}</p>')

    script = """
let pos='A', mine=false; const mineBtn=document.getElementById('mine');
function applyF(){
  const my=getTeams(), useMine=mine&&my.length;
  document.getElementById('mine-note').hidden=!(mine&&!my.length);
  mineBtn.classList.toggle('on',mine); mineBtn.setAttribute('aria-pressed',mine);
  document.querySelectorAll('.seg [data-pos]').forEach(b=>{b.classList.toggle('on',b.dataset.pos===pos);b.setAttribute('aria-pressed',b.dataset.pos===pos)});
  document.querySelectorAll('[data-team][data-pos]').forEach(el=>{
    const ok=(pos==='A'||el.dataset.pos===pos)&&(!useMine||my.includes(el.dataset.team)); el.style.display=ok?'':'none'});
  document.querySelectorAll('section.block').forEach(s=>{s.style.display=(pos==='A'||s.dataset.pos===pos)?'':'none'});
}
document.querySelectorAll('.seg [data-pos]').forEach(b=>b.addEventListener('click',()=>{pos=b.dataset.pos;applyF()}));
mineBtn.addEventListener('click',()=>{mine=!mine;applyF()});
applyF();
"""
    return page("finns.html", "Finnish players", "\n".join(out), updated, gate_key="reveal-finns", script=script)
