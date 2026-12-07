"""Collect and cross-check the real data of one Süper Lig season (docs/PLAN.md step 10).

Standard library only (run with `python -I`, the downloads are untrusted data). One file
for both seasons; everything season-specific is in `tools/collect_<season>/config.json`.

    python -I tools/collect_common.py fetch CONFIG DL          # downloads into DL (not the repo)
    python -I tools/collect_common.py build CONFIG DL SEASON    # facts + sources + report

Sources (independent publishers):

| Fact | Source 1 | Source 2 |
| --- | --- | --- |
| league games: week, date, home, away, score | TFF week pages | ESPN scoreboard API `tur.1` |
| stadium (and city) of every league game | TFF match pages | ESPN `venue` (name, city) |
| European games of Turkish clubs (*) | UEFA match API | ESPN scoreboard API `uefa.*` |
| international breaks | TFF week dates (no week) | ESPN `tur.1` (no game that weekend) |

`build` writes into SEASON: `real_fixture.csv` (week,date,home,away), `teams.csv`
(team, stadium, city), `europe.csv`, `weeks.csv` (week, Friday, dates of the week's
games), `sources.csv` (every fact with both sources and a status verified / conflict /
single-source) and `report.md` (match days per real week, games without an allowed day,
postponed games, conflicts); (*) first league date − 7 days … last + 7. `season.yaml`
is not written here: it holds modelling decisions (match days, capacities, groups),
made after the report.
"""

from __future__ import annotations

import collections
import concurrent.futures as cf
import csv
import datetime as dt
import html
import json
import pathlib
import re
import sys
import urllib.request

UA = {"User-Agent": "Mozilla/5.0 (fixture-fairness data collection)"}
TFF_WEEK = "https://www.tff.org/default.aspx?pageID={page}&hafta={week}"
TFF_MATCH = "https://www.tff.org/Default.aspx?pageId=29&macId={mac}"
ESPN = (
    "https://site.api.espn.com/apis/site/v2/sports/soccer/{league}/scoreboard?dates={day}&limit=100"
)
UEFA = (
    "https://match.uefa.com/v5/matches?competitionId={cid}&seasonYear={year}"
    "&fromDate={frm}&toDate={to}&limit=100&offset={off}&order=ASC"
)
UEFA_CID = {"UCL": 1, "UEL": 14, "UECL": 2019}
ESPN_EU = {
    "uefa.champions": "UCL",
    "uefa.champions_qual": "UCL",
    "uefa.europa": "UEL",
    "uefa.europa_qual": "UEL",
    "uefa.europa.conf": "UECL",
    "uefa.europa.conf_qual": "UECL",
}
TR_OFFSET = dt.timedelta(hours=3)  # Turkey: UTC+3 all year
WEEKDAYS = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")


# ---- download ---------------------------------------------------------------------------------


def get(url: str, path: pathlib.Path, tries: int = 3) -> bytes:
    """Download `url` into `path` once (cached)."""
    if path.exists() and path.stat().st_size:
        return path.read_bytes()
    err = None
    for _ in range(tries):
        try:
            data = urllib.request.urlopen(
                urllib.request.Request(url, headers=UA), timeout=60
            ).read()
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
            return data
        except Exception as e:  # noqa: BLE001 - network errors of every kind are retried
            err = e
    raise RuntimeError(f"download failed: {url}: {err}")


def days(first: str, last: str) -> list[dt.date]:
    a, b = dt.date.fromisoformat(first), dt.date.fromisoformat(last)
    return [a + dt.timedelta(k) for k in range((b - a).days + 1)]


def fetch(cfg: dict, dl: pathlib.Path) -> None:
    for w in range(1, cfg["weeks"] + 1):
        get(TFF_WEEK.format(page=cfg["tff_page"], week=w), dl / "tff" / f"h{w}.html")
    macs = [g["mac"] for g in tff_weeks(cfg, dl)]
    with cf.ThreadPoolExecutor(6) as ex:
        list(ex.map(lambda m: get(TFF_MATCH.format(mac=m), dl / "tffm" / f"{m}.html"), macs))
    jobs = [("tur.1", d) for d in days(*cfg["league_window"])]
    jobs += [(lg, d) for lg in ESPN_EU for d in days(*cfg["europe_window"])]
    with cf.ThreadPoolExecutor(8) as ex:
        list(
            ex.map(
                lambda a: get(
                    ESPN.format(league=a[0], day=f"{a[1]:%Y%m%d}"),
                    dl / "espn" / a[0] / f"{a[1]}.json",
                ),
                jobs,
            )
        )
    frm, to = cfg["europe_window"]
    for comp, cid in UEFA_CID.items():
        off = 0
        while True:
            url = UEFA.format(cid=cid, year=cfg["uefa_season_year"], frm=frm, to=to, off=off)
            data = json.loads(get(url, dl / "uefa" / f"{comp}_{off}.json"))
            if len(data) < 100:
                break
            off += 100
    print("downloads complete in", dl)


# ---- parse ------------------------------------------------------------------------------------

WEEK_ROW = re.compile(
    r'dtlHaftaninMaclari_(ctl\d+)_lblTarih">([^<]*)</span>\s*<span[^>]*lblSaat">([^<]*)</span>'
    r".*?kulupID=(\d+)[^>]*>\s*<span[^>]*Label4\">([^<]*)</span>.*?macId=(\d+)"
    r'.*?Label5">([^<]*)</span>.*?Label6">([^<]*)</span>.*?kulupID=(\d+)[^>]*>\s*'
    r'<span[^>]*Label1">([^<]*)</span>',
    re.S,
)


def tff_text(path: pathlib.Path) -> str:
    return path.read_bytes().decode("cp1254", "replace")


def tff_weeks(cfg: dict, dl: pathlib.Path) -> list[dict]:
    """League games from the TFF week pages: week, date, time, TFF ids and labels, score."""
    games = []
    for w in range(1, cfg["weeks"] + 1):
        rows = WEEK_ROW.findall(tff_text(dl / "tff" / f"h{w}.html"))
        for _, date, time, hid, home, mac, hs, as_, aid, away in rows:
            d, m, y = date.strip().split(".")
            games.append(
                {
                    "week": w,
                    "date": f"{y}-{m}-{d}",
                    "time": time.strip(),
                    "home_id": hid,
                    "home_label": html.unescape(home).strip(),
                    "away_id": aid,
                    "away_label": html.unescape(away).strip(),
                    "hs": hs.strip(),
                    "as": as_.strip(),
                    "mac": mac,
                }
            )
    return games


def tff_match(dl: pathlib.Path, mac: str) -> dict:
    """Stadium label, city and date from a TFF match page ("STADIUM - CITY")."""
    t = tff_text(dl / "tffm" / f"{mac}.html")
    st = re.search(r'lnkStad"[^>]*>([^<]*)<', t)
    tr = re.search(r'lblTarih"[^>]*>([^<]*)<', t)
    label = html.unescape(st.group(1)).strip() if st else ""
    parts = [x.strip() for x in re.split(r"\s+-(?:\s+|$)", label)]  # NAME - CITY - DISTRICT
    name = parts[0]
    city = parts[1] if len(parts) > 1 else ""
    return {
        "stadium": name,
        "city": city,
        "label": label,
        "date_detail": tr.group(1).strip() if tr else "",
    }


def espn_events(dl: pathlib.Path, leagues) -> list[dict]:
    seen, out = set(), []
    for lg in leagues:
        for p in sorted((dl / "espn" / lg).glob("*.json")):
            for e in json.loads(p.read_text(encoding="utf-8")).get("events", []):
                if e["id"] in seen:
                    continue
                seen.add(e["id"])
                c = e["competitions"][0]
                utc = dt.datetime.fromisoformat(e["date"].replace("Z", "+00:00"))
                t = {x["homeAway"]: x for x in c["competitors"]}
                v = c.get("venue") or {}
                out.append(
                    {
                        "league": lg,
                        "id": e["id"],
                        "date": (utc + TR_OFFSET).date().isoformat(),
                        "home": t["home"]["team"]["displayName"],
                        "away": t["away"]["team"]["displayName"],
                        "hs": str(t["home"].get("score", "")),
                        "as": str(t["away"].get("score", "")),
                        "status": e["status"]["type"]["name"],
                        "venue": v.get("fullName", ""),
                        "venue_id": str(v.get("id", "")),
                        "city": (v.get("address") or {}).get("city", ""),
                    }
                )
    return out


def uefa_games(dl: pathlib.Path) -> list[dict]:
    """Games of Turkish clubs in the UEFA match API downloads."""
    out = []
    for comp in UEFA_CID:
        for p in sorted((dl / "uefa").glob(f"{comp}_*.json")):
            for m in json.loads(p.read_text(encoding="utf-8")):
                h, a = m["homeTeam"], m["awayTeam"]
                if "TUR" not in (h.get("countryCode"), a.get("countryCode")):
                    continue
                utc = dt.datetime.fromisoformat(m["kickOffTime"]["dateTime"].replace("Z", "+00:00"))
                rnd = (m.get("round") or {}).get("translations", {}).get("name", {}).get("EN", "")
                st = m.get("stadium") or {}
                tr = st.get("translations") or {}
                city = (
                    ((st.get("city") or {}).get("translations") or {}).get("name", {}).get("EN", "")
                )
                out.append(
                    {
                        "competition": comp,
                        "round": rnd,
                        "id": str(m["id"]),
                        "date": (utc + TR_OFFSET).date().isoformat(),
                        "home": h["internationalName"],
                        "away": a["internationalName"],
                        "home_tr": h.get("countryCode") == "TUR",
                        "away_tr": a.get("countryCode") == "TUR",
                        "status": m.get("status", ""),
                        "stadium": (tr.get("officialName") or tr.get("mediaName") or {}).get(
                            "EN", ""
                        ),
                        "city": city,
                    }
                )
    return out


# ---- names ------------------------------------------------------------------------------------


def norm(s: str) -> str:
    """Lower-case ASCII key for matching names of the two sources."""
    table = str.maketrans("çğıİöşüÇĞÖŞÜâÂ", "cgiiosuCGOSUaA")
    return re.sub(r"[^a-z0-9]", "", s.translate(table).lower())


GENERIC = {
    "stadyumu",
    "stadium",
    "stadi",
    "stadio",
    "estadio",
    "stad",
    "park",
    "spor",
    "kompleksi",
    "the",
    "fb",
}


def tokens(name: str) -> set[str]:
    """Distinctive name tokens of a stadium (generic words dropped)."""
    out = {norm(w) for w in re.split(r"[\s/.-]+", name)}
    return {w for w in out if len(w) >= 3 and w not in GENERIC}


def ground_key(name: str) -> str:
    """One key for ESPN's records of one ground (e.g. "... Stadyumu" / "... Stadium")."""
    return " ".join(sorted(tokens(name)))


def team_name(cfg: dict, source: str, raw: str) -> str | None:
    """Canonical team name of a raw name of `source` (tff id, espn, uefa) via config."""
    return cfg["names"][source].get(raw)


# ---- build ------------------------------------------------------------------------------------


def build(cfg: dict, dl: pathlib.Path, out: pathlib.Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    src: list[list] = []

    def add(file, key, field, value, s1, s2, status="verified", note=""):
        src.append([file, key, field, value, s1, s2, "", status, note])

    # league games: TFF vs ESPN
    tff = tff_weeks(cfg, dl)
    if len(tff) != cfg["weeks"] * (cfg["n_teams"] // 2):
        raise SystemExit(f"TFF: {len(tff)} games, expected {cfg['weeks'] * (cfg['n_teams'] // 2)}")
    unknown = {g["home_id"] for g in tff} | {g["away_id"] for g in tff}
    unknown -= set(cfg["names"]["tff"])
    if unknown:
        labels = {g["home_id"]: g["home_label"] for g in tff} | {
            g["away_id"]: g["away_label"] for g in tff
        }
        raise SystemExit(f"TFF ids without a name in config: {[(i, labels[i]) for i in unknown]}")
    espn = [e for e in espn_events(dl, ["tur.1"])]
    by_pair = collections.defaultdict(list)
    for e in espn:
        h, a = team_name(cfg, "espn", e["home"]), team_name(cfg, "espn", e["away"])
        if h and a:
            by_pair[h, a].append(e)
    games, problems = [], []
    for g in tff:
        h, a = cfg["names"]["tff"][g["home_id"]], cfg["names"]["tff"][g["away_id"]]
        det = tff_match(dl, g["mac"])
        cand = by_pair.get((h, a), [])
        e = min(
            cand,
            key=lambda x: abs(dt.date.fromisoformat(x["date"]) - dt.date.fromisoformat(g["date"])),
            default=None,
        )
        row = {**g, "home": h, "away": a, **det, "espn": e}
        games.append(row)
        key = f"{g['week']}|{h}|{a}"
        s1 = (
            TFF_WEEK.format(page=cfg["tff_page"], week=g["week"])
            + " ; "
            + TFF_MATCH.format(mac=g["mac"])
        )
        if e is None:
            add(
                "real_fixture.csv",
                key,
                "week,date,home,away",
                g["date"],
                s1,
                "",
                "single-source",
                "no ESPN game",
            )
            problems.append(f"no ESPN game for {key}")
            continue
        s2 = (
            ESPN.format(league="tur.1", day=e["date"].replace("-", "")).split("&limit")[0]
            + f" (event {e['id']})"
        )
        same_date = e["date"] == g["date"]
        same_score = (e["hs"], e["as"]) == (g["hs"], g["as"])
        status = "verified" if same_date and same_score else "conflict"
        note = (
            ""
            if status == "verified"
            else f"ESPN date {e['date']} score {e['hs']}-{e['as']}; TFF score {g['hs']}-{g['as']}"
        )
        add("real_fixture.csv", key, "week,date,home,away", g["date"], s1, s2, status, note)
        if status != "verified":
            problems.append(f"{key}: {note}")
    # weeks: the Friday of the week in which most of its games were played
    weeks = []
    for w in range(1, cfg["weeks"] + 1):
        ds = collections.Counter(dt.date.fromisoformat(g["date"]) for g in games if g["week"] == w)
        main = max(sorted(ds), key=lambda d: ds[d])
        fri = main - dt.timedelta(days=(main.weekday() - 4) % 7)
        weeks.append(fri)
    for g in games:
        d = dt.date.fromisoformat(g["date"])
        g["in_week"] = 0 <= (d - weeks[g["week"] - 1]).days <= 6
    with open(out / "real_fixture.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["week", "date", "home", "away"])
        for g in sorted(games, key=lambda g: (g["week"], g["date"], g["home"])):
            w.writerow([g["week"], g["date"], g["home"], g["away"]])

    # stadiums: home stadium = the stadium of most first-half home games (TFF name). ESPN
    # keeps several records (ids, names) for one ground (renamed, English/Turkish), so its
    # venues are grouped by name tokens. The stadium is verified if the ESPN ground of more
    # than half of those games is one ground in the same city; a game is a conflict if its
    # ESPN venue is also used for games that TFF puts at another, unrelated stadium.
    tally = collections.defaultdict(collections.Counter)
    for g in games:
        tally[g["home"]][g["stadium"]] += 1
    order = list(cfg["names"]["tff"].values())
    teams = sorted(tally, key=order.index)
    tff_names_of_id = collections.defaultdict(set)
    for g in games:
        if g["espn"]:
            tff_names_of_id[g["espn"]["venue_id"]].add(g["stadium"])
    home, rows, stadium_conflicts = {}, {}, []
    for t in teams:
        st = tally[t].most_common(1)[0][0]
        at = [g for g in games if g["home"] == t and g["stadium"] == st]
        grounds = collections.Counter(ground_key(g["espn"]["venue"]) for g in at if g["espn"])
        vnames = collections.Counter(g["espn"]["venue"] for g in at if g["espn"])
        cities_t = collections.Counter(g["city"] for g in at if g["city"])
        cities_e = collections.Counter(
            g["espn"]["city"] for g in at if g["espn"] and g["espn"]["city"]
        )
        home[t] = st
        rows[t] = (st, grounds, cities_t, cities_e, vnames)
        main = grounds.most_common(1)[0][0] if grounds else ""
        for g in at:
            if not g["espn"] or ground_key(g["espn"]["venue"]) == main:
                continue  # ESPN: the team's main ground (TFF may use another name for it)
            others = {x for x in tff_names_of_id[g["espn"]["venue_id"]] if x != st}
            if any(not tokens(x) & tokens(st) for x in others):
                stadium_conflicts.append(g)
                add(
                    "real_fixture.csv",
                    f"{g['week']}|{g['home']}|{g['away']}",
                    "stadium of the game",
                    st,
                    TFF_MATCH.format(mac=g["mac"]),
                    f"ESPN event {g['espn']['id']}: {g['espn']['venue']} "
                    f"(also TFF {', '.join(sorted(others))})",
                    "conflict",
                    "does not change the team's home stadium (majority)",
                )
    venue_of = {t: rows[t][1].most_common(1)[0][0] if rows[t][1] else "" for t in teams}
    uefa_city = collections.defaultdict(collections.Counter)
    for u in uefa_games(dl):
        if u["home_tr"] and u["city"]:
            uefa_city[team_name(cfg, "uefa", u["home"])][u["city"]] += 1

    def partition(key):
        groups = collections.defaultdict(set)
        for t in teams:
            groups[key[t]].add(t)
        return {frozenset(v) for v in groups.values() if len(v) > 1}

    shared_t, shared_e = partition(home), partition(venue_of)
    with open(out / "teams.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["team", "stadium", "city", "home_games_by_stadium"])
        for t in teams:
            st, venues, ct, ce, _ = rows[t]
            city = ct.most_common(1)[0][0] if ct else (ce.most_common(1)[0][0] if ce else "")
            w.writerow([t, st, city, "; ".join(f"{s_}: {n}" for s_, n in tally[t].most_common())])
    add(
        "teams.csv",
        "*",
        f"team list ({len(teams)})",
        ";".join(teams),
        TFF_WEEK.format(page=cfg["tff_page"], week="1..") + f" (weeks 1-{cfg['weeks']})",
        "ESPN tur.1 scoreboard (all first-half dates)",
        "verified" if all(rows[t][1] for t in teams) else "conflict",
    )
    for t in teams:
        st, venues, ct, ce, vnames = rows[t]
        n = sum(tally[t].values())
        others = "; ".join(f"{s_}: {k}" for s_, k in tally[t].most_common()[1:])
        add(
            "teams.csv",
            t,
            "home stadium (most first-half home games)",
            f"{st} ({tally[t][st]} of {n})",
            "TFF match pages" + (f"; other TFF names/grounds: {others}" if others else ""),
            "ESPN venue names of the same games: "
            + "; ".join(f"{v}: {k}" for v, k in vnames.most_common()),
            "verified"
            if venues
            and venues.most_common(1)[0][1] > tally[t][st] / 2
            and len({norm(c) for c in ce}) == 1
            else "conflict",
            "" if tally[t][st] > n / 2 else "no stadium with more than half of the home games",
        )
        tc = ct.most_common(1)[0][0] if ct else ""
        ec = ce.most_common(1)[0][0] if ce else ""
        s1 = f"TFF match pages (STADIUM - CITY): {tc}"
        if not tc and uefa_city.get(t):  # TFF label without a city: UEFA (home European games)
            tc = uefa_city[t].most_common(1)[0][0]
            s1 = (
                "TFF label has no city; UEFA match API, stadium city of the home "
                f"European games: {tc}"
            )
        add(
            "teams.csv",
            t,
            "city of the home stadium",
            tc or ec,
            s1,
            f"ESPN venue address: {ec or 'missing'}",
            "verified"
            if tc and ec and norm(tc) == norm(ec)
            else ("single-source" if (tc or ec) and not (tc and ec) else "conflict"),
        )
    add(
        "teams.csv",
        "shared_stadiums",
        "teams with the same home stadium",
        " | ".join(" + ".join(sorted(x)) for x in shared_t) or "none",
        "TFF match pages",
        "ESPN venue: " + (" | ".join(" + ".join(sorted(x)) for x in shared_e) or "none"),
        "verified" if shared_t == shared_e else "conflict",
    )

    # European games: UEFA vs ESPN
    # every European game within 7 days of the first half (rest rules reach at most 4 days)
    all_dates = sorted(dt.date.fromisoformat(g["date"]) for g in games)
    lo = (all_dates[0] - dt.timedelta(7)).isoformat()
    hi = (all_dates[-1] + dt.timedelta(7)).isoformat()
    uefa = [u for u in uefa_games(dl) if lo <= u["date"] <= hi]
    esp = [e for e in espn_events(dl, ESPN_EU) if lo <= e["date"] <= hi]
    europe = []
    for u in uefa:
        tr_home = u["home_tr"]
        team = team_name(cfg, "uefa", u["home"] if tr_home else u["away"])
        if team is None:
            raise SystemExit(f"UEFA name without a canonical name: {u}")
        opp = (u["away"] if tr_home else u["home"]).strip()
        venue = "home" if tr_home else "away"
        m = [
            e
            for e in esp
            if ESPN_EU[e["league"]] == u["competition"]
            and e["date"] == u["date"]
            and team_name(cfg, "espn", e["home"] if tr_home else e["away"]) == team
        ]
        europe.append(
            {
                "team": team,
                "date": u["date"],
                "venue": venue,
                "competition": u["competition"],
                "opponent": opp,
                "round": u["round"],
            }
        )
        s1 = UEFA.format(
            cid=UEFA_CID[u["competition"]], year=cfg["uefa_season_year"], frm=lo, to=hi, off=0
        ).split("&fromDate")[0]
        s2 = (
            ESPN.format(league=m[0]["league"], day=u["date"].replace("-", "")).split("&limit")[0]
            + f" (event {m[0]['id']})"
            if m
            else ""
        )
        add(
            "europe.csv",
            f"{team}|{u['date']}",
            "date,venue,competition,opponent",
            f"{u['date']} {venue} vs {opp}",
            s1 + f" (match id {u['id']})",
            s2,
            "verified" if len(m) == 1 else "single-source",
            u["round"],
        )
    for e in esp:
        h, a = team_name(cfg, "espn", e["home"]), team_name(cfg, "espn", e["away"])
        team = h or a
        if team and not any(x["team"] == team and x["date"] == e["date"] for x in europe):
            problems.append(
                f"ESPN-only European game: {e['league']} {e['date']} {e['home']} - {e['away']}"
            )
            add(
                "europe.csv",
                f"{team}|{e['date']}",
                "date,venue,competition,opponent",
                f"{e['date']} {'home' if h else 'away'} vs {e['away'] if h else e['home']}",
                "",
                ESPN.format(league=e["league"], day=e["date"].replace("-", "")).split("&limit")[0],
                "single-source",
                "not in the UEFA API",
            )
    city_of = {t: norm(rows[t][3].most_common(1)[0][0]) if rows[t][3] else "" for t in teams}
    for u in uefa:
        team = team_name(cfg, "uefa", u["home"]) if u["home_tr"] else None
        if team and u["city"] and norm(u["city"]) != city_of.get(team, norm(u["city"])):
            problems.append(
                f"note: {team} 'home' European game {u['date']} vs {u['away']} played at "
                f"{u['stadium']}, {u['city']} (UEFA), not in the home city"
            )
    for t in teams:
        for name, k in tally[t].most_common()[1:]:
            problems.append(
                f"note: {t} played {k} home game(s) at TFF stadium '{name}' (main: {home[t]})"
            )
    if cfg["n_teams"] % 2:
        for k in range(1, cfg["weeks"] + 1):
            playing = {x for g in games if g["week"] == k for x in (g["home"], g["away"])}
            problems.append(f"note: week {k} bye: {', '.join(sorted(set(teams) - playing))}")
    europe.sort(key=lambda x: (x["date"], x["team"]))
    with open(out / "europe.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["team", "date", "venue", "competition", "opponent", "round"])
        for x in europe:
            w.writerow(
                [x["team"], x["date"], x["venue"], x["competition"], x["opponent"], x["round"]]
            )

    # weeks and international breaks
    with open(out / "weeks.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["week", "friday", "game_dates"])
        for k, fri in enumerate(weeks, 1):
            ds = collections.Counter(g["date"] for g in games if g["week"] == k)
            w.writerow([k, fri.isoformat(), "; ".join(f"{d} x{n}" for d, n in sorted(ds.items()))])
            add(
                "weeks.csv",
                str(k),
                "Friday of the league week",
                fri.isoformat(),
                TFF_WEEK.format(page=cfg["tff_page"], week=k),
                "ESPN tur.1 (same game dates)",
            )
    espn_dates = {dt.date.fromisoformat(e["date"]) for e in espn}
    breaks = []
    for a, b in zip(weeks, weeks[1:], strict=False):
        gap = a + dt.timedelta(7)
        while gap < b:
            no_espn = not any(gap <= d <= gap + dt.timedelta(3) for d in espn_dates)
            breaks.append(gap)
            add(
                "weeks.csv",
                f"break {gap}",
                "weekend without a league week",
                gap.isoformat(),
                "TFF week pages (no week dated in it)",
                "ESPN tur.1 daily scoreboard ("
                + ("no game Fri-Mon" if no_espn else "games found!")
                + ")",
                "verified" if no_espn else "conflict",
            )
            gap += dt.timedelta(7)

    with open(out / "sources.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(
            ["file", "key", "field", "value", "source1", "source2", "source3", "status", "note"]
        )
        w.writerows(src)
    (out / "report.md").write_text(
        report(cfg, games, weeks, europe, breaks, src, problems), encoding="utf-8"
    )
    print("sources:", collections.Counter(r[7] for r in src))
    print(sum(not p.startswith("note:") for p in problems), "problems, see report.md")


# ---- report -----------------------------------------------------------------------------------


def report(cfg, games, weeks, europe, breaks, src, problems) -> str:
    lines = [f"# {cfg['season']} — data report (generated by tools/collect_common.py)", ""]
    lines += [
        "## (a) Match days per real week",
        "",
        "| week | Friday | " + " | ".join(WEEKDAYS) + " | outside week |",
        "|" + "---|" * 10,
    ]
    max_per_day = collections.Counter()
    for k, fri in enumerate(weeks, 1):
        wk = [g for g in games if g["week"] == k]
        inside = [g for g in wk if g["in_week"]]
        c = collections.Counter(
            WEEKDAYS[dt.date.fromisoformat(g["date"]).weekday()] for g in inside
        )
        for d, n in c.items():
            max_per_day[d] = max(max_per_day[d], n)
        out = [f"{g['home']}-{g['away']} {g['date']}" for g in wk if not g["in_week"]]
        lines.append(
            f"| {k} | {fri} | "
            + " | ".join(str(c.get(d, "")) for d in WEEKDAYS)
            + f" | {'; '.join(out)} |"
        )
    lines += [
        "",
        "Maximum games per weekday in one week (games played inside their week): "
        + ", ".join(f"{d} {max_per_day[d]}" for d in WEEKDAYS if max_per_day[d]),
        "",
    ]
    lines += [
        "International breaks (weekends without a week): " + ", ".join(str(b) for b in breaks),
        "",
    ]
    # (b) games without an allowed day: every Fri-Mon date of the week has a European game of a team
    eu = collections.defaultdict(set)
    for x in europe:
        eu[x["team"]].add(x["date"])
    lines += [
        "## (b) Games without an allowed day (European same-date ban, match days Fri-Mon)",
        "",
    ]
    nb = 0
    for g in games:
        fri = weeks[g["week"] - 1]
        allowed = [fri + dt.timedelta(k) for k in range(4)]
        free = [d for d in allowed if d.isoformat() not in eu[g["home"]] | eu[g["away"]]]
        if not free:
            nb += 1
            lines.append(f"- week {g['week']} {g['home']}-{g['away']}: played {g['date']}")
    if not nb:
        lines.append("none")
    lines += ["", "Games whose real date is a European date of one of the two teams:", ""]
    clash = [g for g in games if g["date"] in eu[g["home"]] | eu[g["away"]]]
    lines += [f"- week {g['week']} {g['home']}-{g['away']} {g['date']}" for g in clash] or ["none"]
    lines += ["", "## (c) Games played outside their league week (postponed or moved)", ""]
    moved = [g for g in games if not g["in_week"]]
    lines += [
        f"- week {g['week']} ({weeks[g['week'] - 1]}) {g['home']}-{g['away']}: "
        f"played {g['date']} ({WEEKDAYS[dt.date.fromisoformat(g['date']).weekday()]})"
        for g in moved
    ] or ["none"]
    lines += ["", "## (d) Conflicts and single-source facts", ""]
    bad = [r for r in src if r[7] != "verified"]
    lines += [f"- {r[7]}: {r[0]} {r[1]} {r[2]} = {r[3]} ({r[8]})" for r in bad] or ["none"]
    lines += ["", "Other checks and notes:", ""] + ([f"- {p}" for p in problems] or ["none"])
    counts = collections.Counter(r[7] for r in src)
    lines += [
        "",
        f"sources.csv: {len(src)} rows, " + ", ".join(f"{k} {v}" for k, v in counts.items()),
        "",
    ]
    return "\n".join(lines)


def main(argv: list[str]) -> None:
    cmd, cfg_path, dl = argv[0], pathlib.Path(argv[1]), pathlib.Path(argv[2])
    cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
    if cmd == "fetch":
        fetch(cfg, dl)
    elif cmd == "build":
        build(cfg, dl, pathlib.Path(argv[3]))
    elif cmd == "names":  # helper: raw names of each source, to write the config
        tff = tff_weeks(cfg, dl)
        print("TFF", sorted({(g["home_id"], g["home_label"]) for g in tff}))
        print("ESPN tur.1", sorted({e["home"] for e in espn_events(dl, ["tur.1"])}))
        eu = espn_events(dl, ESPN_EU)
        print("UEFA", sorted({u["home"] if u["home_tr"] else u["away"] for u in uefa_games(dl)}))
        print(
            "ESPN uefa",
            sorted(
                {
                    n
                    for e in eu
                    for n in (e["home"], e["away"])
                    if norm(n) in {norm(x) for x in cfg["names"].get("espn_hint", [])}
                }
            ),
        )
    else:
        raise SystemExit(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
