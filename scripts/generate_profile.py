#!/usr/bin/env python3
"""Refresh factual project and learning-sector telemetry for the profile README.

Only public GitHub REST endpoints are used. The checked-in snapshot is retained
per repository/sector when an endpoint temporarily fails, so an API outage never
replaces known values with invented ones.
"""
from __future__ import annotations

import datetime as dt
import html
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OWNER = os.environ.get("GH_LOGIN") or os.environ.get("GITHUB_REPOSITORY_OWNER") or "Doosi41"
TOKEN = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
SNAPSHOT = ROOT / "docs/data/profile-snapshot.json"
API = "https://api.github.com"
UTC = dt.timezone.utc

PROJECTS = [
    {"slug":"rentui-kg","repo":"rentui-kg","position":"P01","title":"rentui.kg","description":"Homes for rent in Kyrgyzstan — directly from the owners","tech":"Django · PostgreSQL · DigitalOcean Spaces · Vercel","color":"#3f9fff"},
    {"slug":"gb-ansar","repo":"gb-ansar","position":"P02","title":"gb-ansar","description":"AI product catalog for Ansar Home Warehouse","tech":"FastAPI · MongoDB · Expo · aiogram · Gemini via OpenRouter","color":"#a66ddb"},
    {"slug":"vibe-studio","repo":"vibe_studio","position":"P03","title":"Vibe Studio","description":"Free website concept in 1–2 days. Prices follow your country","tech":"Next.js · React · TypeScript · Tailwind · Vercel","color":"#ff6b8b"},
    {"slug":"lalafo-parser","repo":"lalafo-parser","position":"P04","title":"lalafo-parser","description":"Telegram bot that finds apartment listings on lalafo.kg","tech":"Node.js · Telegram Bot API · Playwright · got-scraping","color":"#5ec9f5"},
    {"slug":"olymp","repo":"olymp","position":"P05","title":"olymp","description":"Competitive programming solutions. The README updates itself","tech":"Python · C++ · GitHub Actions","color":"#ffa338"},
    {"slug":"repeat-cpp","repo":"prepare_to_intrview","position":"P06","title":"Repeat C++","description":"C++ learning journey: OOP, STL, algorithms and more","tech":"C++17 · clang++ · Object-Oriented Programming","color":"#66ccff"},
]

SECTORS = [
    {"id":"S1","title":"C++ & Algorithms","ru":"C++ и алгоритмы","tech":"C++ · C++17 · STL · algorithms · clang++","repos":["olymp","prepare_to_intrview"],"color":"#ff9f0a"},
    {"id":"S2","title":"Backend Engineering","ru":"Backend-разработка","tech":"Python · Django · FastAPI · TypeScript · PostgreSQL","repos":["hh_parser","gb-ansar","ai_office","ansar_os","lalafo-parser"],"color":"#ff375f"},
    {"id":"S3","title":"Linux & Computer Networks","ru":"Linux и компьютерные сети","tech":"Linux · TCP/IP · DNS · routing · operating systems","repos":["network","yozhik-os","kali_linux"],"color":"#2997ff"},
]

def now_utc() -> dt.datetime:
    return dt.datetime.now(UTC).replace(microsecond=0)

def parse_time(value: str | None) -> dt.datetime | None:
    if not value:
        return None
    try:
        return dt.datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(UTC)
    except (ValueError, TypeError):
        return None

def date_label(value: str | None, russian: bool = False) -> str:
    moment = parse_time(value)
    if not moment:
        return "Unknown" if not russian else "Неизвестно"
    if russian:
        months = ["янв","фев","мар","апр","мая","июн","июл","авг","сен","окт","ноя","дек"]
        return f"{moment.day:02d} {months[moment.month-1]} {moment.year}"
    return moment.strftime("%d %b %Y")

def request_json(path_or_url: str, timeout: int = 18):
    url = path_or_url if path_or_url.startswith("https://") else API + path_or_url
    headers = {"Accept":"application/vnd.github+json","User-Agent":"Doosi41-profile-telemetry/1.0","X-GitHub-Api-Version":"2022-11-28"}
    if TOKEN:
        headers["Authorization"] = f"Bearer {TOKEN}"
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=timeout) as response:
        return json.load(response), response.headers

def repo_api(name: str) -> str:
    return f"/repos/{urllib.parse.quote(OWNER, safe='')}/{urllib.parse.quote(name, safe='')}"

def commit_list(repo: str, since: dt.datetime, author_only: bool = False) -> tuple[list[dict], bool]:
    query = {"since": since.isoformat().replace("+00:00","Z"), "per_page":"100"}
    if author_only:
        query["author"] = OWNER
    url = API + repo_api(repo) + "/commits?" + urllib.parse.urlencode(query)
    commits: list[dict] = []
    try:
        for _ in range(10):
            rows, headers = request_json(url)
            if not isinstance(rows, list):
                return commits, False
            commits.extend(rows)
            link = headers.get("Link", "")
            next_url = None
            for part in link.split(","):
                match = re.match(r'\s*<([^>]+)>;\s*rel="next"', part)
                if match:
                    next_url = match.group(1)
                    break
            if not next_url:
                break
            url = next_url
        return commits, True
    except (urllib.error.URLError, TimeoutError, OSError, ValueError):
        return commits, False

def load_snapshot() -> dict:
    try:
        data = json.loads(SNAPSHOT.read_text(encoding="utf-8"))
        if data.get("version") == 1:
            return data
    except (OSError, ValueError, AttributeError):
        pass
    return {"version":1,"owner":OWNER,"projects":{},"sectors":{},"repositories":{}}

def refresh_repo(name: str, old: dict, since: dt.datetime, latest_needed: bool = False, project: bool = False) -> dict:
    record = dict(old or {})
    ok = True
    try:
        repo, _ = request_json(repo_api(name))
        record.update({
            "name":repo.get("name",name), "full_name":repo.get("full_name",f"{OWNER}/{name}"),
            "html_url":repo.get("html_url",f"https://github.com/{OWNER}/{name}"),
            "description":repo.get("description"), "stars":repo.get("stargazers_count"),
            "forks":repo.get("forks_count"), "updated_at":repo.get("pushed_at") or repo.get("updated_at"),
            "default_branch":repo.get("default_branch"), "visibility":repo.get("visibility","public"),
        })
        record["available"] = True
    except (urllib.error.URLError, TimeoutError, OSError, ValueError):
        ok = False
        if not record.get("full_name"):
            record.update({"name":name,"full_name":f"{OWNER}/{name}","html_url":f"https://github.com/{OWNER}/{name}","available":False})

    if ok and project:
        try:
            langs, _ = request_json(repo_api(name) + "/languages")
            record["languages"] = sorted(langs, key=lambda key: (-langs[key],key.lower()))[:4]
        except (urllib.error.URLError, TimeoutError, OSError, ValueError):
            record["languages"] = record.get("languages",[])
            ok = False
        try:
            pulls, _ = request_json(repo_api(name) + "/pulls?state=open&per_page=100")
            if isinstance(pulls,list):
                record["open_prs"] = len(pulls)
            else:
                ok = False
        except (urllib.error.URLError, TimeoutError, OSError, ValueError):
            ok = False
        latest, latest_ok = commit_list(name, dt.datetime(1970,1,1,tzinfo=UTC), False)
        if latest_ok and latest:
            commit = latest[0]
            record["latest_commit_at"] = (commit.get("commit",{}).get("committer") or {}).get("date") or (commit.get("commit",{}).get("author") or {}).get("date")
            record["latest_commit_sha"] = commit.get("sha","")[:7]
        elif latest_ok:
            record["latest_commit_at"] = None
            record["latest_commit_sha"] = None
        else:
            ok = False

    # The window query attributes activity to the profile owner, not any author.
    commits, activity_ok = commit_list(name, since, True)
    if activity_ok:
        record["commits_30d"] = len(commits)
        dates = []
        for item in commits:
            c = item.get("commit",{})
            value = (c.get("committer") or {}).get("date") or (c.get("author") or {}).get("date")
            if value:
                dates.append(value)
        record["activity_at"] = max(dates, key=lambda value: parse_time(value) or dt.datetime.min.replace(tzinfo=UTC)) if dates else None
    else:
        ok = False

    record["data_state"] = "live" if ok else ("cached" if record.get("available") else "unknown")
    return record

def text(value) -> str:
    return html.escape(str(value or ""), quote=True)

def status_for(record: dict, russian: bool = False) -> tuple[str,str]:
    if not record.get("available"):
        return ("ДАННЫЕ РЕПОЗИТОРИЯ НЕДОСТУПНЫ","REPOSITORY DATA UNAVAILABLE") if russian else ("REPOSITORY DATA UNAVAILABLE","REPOSITORY DATA UNAVAILABLE")
    if record.get("data_state") == "cached":
        return ("CACHED DATA","ДАННЫЕ ИЗ КЭША")
    count = record.get("commits_30d")
    if count is None:
        return ("ACTIVITY UNKNOWN","АКТИВНОСТЬ НЕИЗВЕСТНА")
    if count > 0:
        return ("ACTIVE","АКТИВЕН")
    last = parse_time(record.get("activity_at") or record.get("latest_commit_at"))
    cutoff = now_utc() - dt.timedelta(days=90)
    if last and last < cutoff:
        return ("QUIET 90D+","ТИХО 90Д+")
    return ("NO COMMITS 30D","НЕТ КОММИТОВ 30Д")

def inject_project_metadata(svg_path: Path, project: dict, record: dict, russian: bool = False) -> None:
    source = svg_path.read_text(encoding="utf-8")
    # Keep the original art, gradients, icons and palette intact; append only the
    # start-grid label, subtle SMIL side pulse and factual telemetry line.
    if 'data-generated-profile="true"' in source:
        source = re.sub(r'\s*<!-- profile telemetry begin -->.*?<!-- profile telemetry end -->', '', source, flags=re.S)
        source = re.sub(r'(?:\sdata-generated-profile="true")+', ' data-generated-profile="true"', source, count=1)
    status_en, status_ru = status_for(record, russian)
    status = status_ru if russian else status_en
    position = project["position"]
    accent = project["color"]
    langs = record.get("languages") or []
    lang_text = ", ".join(langs[:3]) if langs else ("languages unknown" if not russian else "языки неизвестны")
    if record.get("available"):
        star = f"★ {record.get('stars',0)}"
        fork = f"Forks {record.get('forks',0)}" if not russian else f"Форки {record.get('forks',0)}"
        prs = f"Open PR {record.get('open_prs',0)}" if not russian else f"Открытые PR {record.get('open_prs',0)}"
        updated = date_label(record.get("updated_at"),russian)
        updated_text = f"Updated {updated}" if not russian else f"Обновлён {updated}"
        detail = f"{status} · {lang_text} · {star} · {fork} · {prs} · {updated_text}"
    else:
        detail = f"{status} · {lang_text} · stats unknown" if not russian else f"{status} · {lang_text} · статистика неизвестна"
    detail = detail[:145]
    slug = re.sub(r"[^a-zA-Z0-9_-]", "-", project["slug"])
    animation = f'''\n<!-- profile telemetry begin -->\n<g data-generated-profile="true" aria-hidden="true">
<rect x="8" y="27" width="4" height="96" rx="2" fill="{accent}" opacity="0.88"/>
<rect x="8" y="27" width="4" height="18" rx="2" fill="#ffffff" opacity="0">
  <animate attributeName="y" values="27;105;27" dur="3.2s" begin="0s" repeatCount="indefinite"/>
  <animate attributeName="opacity" values="0;0.82;0" dur="3.2s" begin="0s" repeatCount="indefinite"/>
</rect>
<text x="1090" y="42" fill="{accent}" font-family="ui-monospace, SFMono-Regular, Menlo, Consolas, monospace" font-size="15" font-weight="800" text-anchor="end">{position}</text>
<text x="146" y="140" fill="#a8a8ae" font-family="ui-monospace, SFMono-Regular, Menlo, Consolas, monospace" font-size="12" font-weight="600">{text(detail)}</text>
</g>
<!-- profile telemetry end -->\n'''
    source = source.replace("</g>\n</svg>", animation + "</g>\n</svg>")
    # Give the artwork a stable generated marker for structural validation.
    if 'data-generated-profile="true"' not in source:
        source = source.replace("<svg ", '<svg data-generated-profile="true" ', 1)
    # IDs are not needed in the markup above, but uniqueness makes future SMIL additions safe.
    source = source.replace('dur="3.2s"', f'dur="3.2s" data-project="{slug}"')
    svg_path.write_text(source,encoding="utf-8")

def svg_root(width: int, height: int, label: str) -> ET.Element:
    return ET.Element("svg",{"xmlns":"http://www.w3.org/2000/svg","width":str(width),"height":str(height),"viewBox":f"0 0 {width} {height}","role":"img","aria-label":label})

def add(parent, tag, attrs=None, content=None):
    node = ET.SubElement(parent,tag,attrs or {})
    if content is not None:
        node.text = content
    return node

def add_sector_svg(path: Path, data: dict, russian: bool = False) -> None:
    rows = data.get("sectors",{})
    width,height=1200,360
    label="Learning sectors: C++ and algorithms, backend engineering, Linux and computer networks" if not russian else "Секторы обучения: C++ и алгоритмы, backend-разработка, Linux и компьютерные сети"
    root=svg_root(width,height,label)
    defs=add(root,"defs")
    grad=add(defs,"linearGradient",{"id":"sector-bg","x1":"0","y1":"0","x2":"0","y2":"1"})
    add(grad,"stop",{"offset":"0","stop-color":"#161618"})
    add(grad,"stop",{"offset":"1","stop-color":"#000000"})
    add(root,"rect",{"x":"1","y":"1","width":"1198","height":"358","rx":"28","fill":"url(#sector-bg)","stroke":"#ffffff","stroke-opacity":"0.12"})
    for index,sector in enumerate(SECTORS):
        y=24+index*108
        record=rows.get(sector["id"],{})
        color=sector["color"]
        count=record.get("commits_30d")
        state=record.get("data_state","unknown")
        if state=="cached": activity="CACHED" if not russian else "КЭШ"
        elif count is None: activity="UNKNOWN" if not russian else "НЕИЗВЕСТНО"
        elif count: activity="ACTIVE" if not russian else "АКТИВЕН"
        else: activity="QUIET" if not russian else "ТИХО"
        count_text=str(count) if count is not None else "—"
        last=date_label(record.get("last_activity"),russian)
        title=sector["ru"] if russian else sector["title"]
        technologies=sector["tech"]
        add(root,"rect",{"x":"18","y":str(y),"width":"1164","height":"91","rx":"18","fill":"#161618","stroke":"#ffffff","stroke-opacity":"0.10"})
        add(root,"rect",{"x":"18","y":str(y+5),"width":"5","height":"81","rx":"2.5","fill":color})
        pulse=add(root,"rect",{"x":"18","y":str(y+5),"width":"5","height":"15","rx":"2.5","fill":"#ffffff","opacity":"0"})
        animate=add(pulse,"animate",{"attributeName":"y","values":f"{y+5};{y+71};{y+5}","dur":f"{3.4+index*.4:.1f}s","repeatCount":"indefinite"})
        add(root,"text",{"x":"42","y":str(y+27),"fill":color,"font-family":"ui-monospace, SFMono-Regular, Menlo, Consolas, monospace","font-size":"15","font-weight":"800"},sector["id"])
        add(root,"text",{"x":"91","y":str(y+29),"fill":"#f5f5f7","font-family":"-apple-system, BlinkMacSystemFont, Segoe UI, sans-serif","font-size":"23","font-weight":"700"},title)
        add(root,"text",{"x":"91","y":str(y+57),"fill":"#a8a8ae","font-family":"-apple-system, BlinkMacSystemFont, Segoe UI, sans-serif","font-size":"15"},technologies)
        # A static telemetry baseline remains useful when SMIL is unsupported.
        add(root,"path",{"d":f"M 650 {y+49} l 24 0 8 -12 12 24 11 -19 9 7 18 0 8 -7 12 14 9 -7 23 0 12 -20 12 31 11 -17 23 0","fill":"none","stroke":color,"stroke-width":"2","stroke-opacity":"0.68","stroke-linecap":"round","stroke-linejoin":"round","stroke-dasharray":"400","stroke-dashoffset":"0"})
        add(root,"path",{"d":f"M 650 {y+49} l 24 0 8 -12 12 24 11 -19 9 7 18 0 8 -7 12 14 9 -7 23 0 12 -20 12 31 11 -17 23 0","fill":"none","stroke":"#ffffff","stroke-width":"2","stroke-opacity":"0.88","stroke-linecap":"round","stroke-linejoin":"round","stroke-dasharray":"18 400","stroke-dashoffset":"400"}).append(ET.Element("{http://www.w3.org/2000/svg}animate",{"attributeName":"stroke-dashoffset","values":"400;0;-400","dur":f"{5+index}s","repeatCount":"indefinite"}))
        add(root,"circle",{"cx":"1034","cy":str(y+26),"r":"4","fill":"#30d158"}).append(ET.Element("{http://www.w3.org/2000/svg}animate",{"attributeName":"opacity","values":"1;0.35;1","dur":"1.8s","repeatCount":"indefinite"}))
        status=f"{activity}  ·  {count_text} commits / 30d" if not russian else f"{activity}  ·  {count_text} коммитов / 30д"
        add(root,"text",{"x":"1048","y":str(y+29),"fill":"#d6d6da","font-family":"ui-monospace, SFMono-Regular, Menlo, Consolas, monospace","font-size":"13","font-weight":"700"},status)
        last_label=("Last activity " if not russian else "Активность ")+last
        add(root,"text",{"x":"1048","y":str(y+58),"fill":"#a8a8ae","font-family":"ui-monospace, SFMono-Regular, Menlo, Consolas, monospace","font-size":"12"},last_label)
        # Keep sector statistics honest when API access failed on first generation.
        if state=="unknown":
            add(root,"text",{"x":"1048","y":str(y+77),"fill":"#88888f","font-family":"ui-monospace, SFMono-Regular, Menlo, Consolas, monospace","font-size":"10"},"API unavailable" if not russian else "API недоступен")
    ET.indent(root, space="  ")
    path.parent.mkdir(parents=True,exist_ok=True)
    ET.ElementTree(root).write(path,encoding="unicode",xml_declaration=False)

def add_title_svg(path: Path, russian: bool = False) -> None:
    title="Learning sectors" if not russian else "Секторы обучения"
    root=svg_root(1200,126,title)
    defs=add(root,"defs")
    gradient=add(defs,"linearGradient",{"id":"ai","x1":"0","y1":"0","x2":"1","y2":"0"})
    for off,color in [("0","#ff9f0a"),("0.35","#ff375f"),("0.7","#2997ff"),("1","#ff9f0a")]: add(gradient,"stop",{"offset":off,"stop-color":color})
    add(root,"rect",{"x":"0.5","y":"6.5","width":"1199","height":"113","rx":"24","fill":"#101012","stroke":"#ffffff","stroke-opacity":"0.10"})
    line=add(root,"path",{"d":"M 28 100 H 1172","stroke":"url(#ai)","stroke-width":"3","stroke-linecap":"round","stroke-dasharray":"180 1000","stroke-dashoffset":"0"})
    add(line,"animate",{"attributeName":"stroke-dashoffset","values":"1180;0","dur":"10s","repeatCount":"indefinite"})
    add(root,"text",{"x":"38","y":"74","fill":"#f5f5f7","font-family":"-apple-system, BlinkMacSystemFont, Segoe UI, sans-serif","font-size":"46","font-weight":"800"},title)
    add(root,"circle",{"cx":"1158","cy":"58","r":"6","fill":"#ff375f"}).append(ET.Element("{http://www.w3.org/2000/svg}animate",{"attributeName":"opacity","values":"1;0.45;1","dur":"2.2s","repeatCount":"indefinite"}))
    ET.indent(root,space="  ")
    path.parent.mkdir(parents=True,exist_ok=True)
    ET.ElementTree(root).write(path,encoding="unicode")

def update_sector_data(snapshot: dict, repo_records: dict, since: dt.datetime) -> None:
    sectors={}
    for sector in SECTORS:
        count=0
        latest=None
        partial=False
        cached=False
        for repo in sector["repos"]:
            item=repo_records.get(repo,{})
            if item.get("commits_30d") is None:
                partial=True
            else:
                count += item["commits_30d"]
            cached = cached or item.get("data_state") == "cached"
            value=item.get("activity_at")
            if value and (not latest or (parse_time(value) or dt.datetime.min.replace(tzinfo=UTC))>(parse_time(latest) or dt.datetime.min.replace(tzinfo=UTC))):
                latest=value
        previous=snapshot.get("sectors",{}).get(sector["id"],{})
        if partial and previous.get("commits_30d") is not None:
            sectors[sector["id"]]=dict(previous)
            sectors[sector["id"]]["data_state"]="cached"
        elif partial:
            sectors[sector["id"]]={"commits_30d":None,"last_activity":None,"data_state":"unknown"}
        else:
            sectors[sector["id"]]={"commits_30d":count,"last_activity":latest,"data_state":"cached" if cached else "live"}
    snapshot["sectors"]=sectors

def main() -> int:
    now=now_utc()
    since=now-dt.timedelta(days=30)
    snapshot=load_snapshot()
    snapshot["owner"]=OWNER
    repos=dict(snapshot.get("repositories",{}))
    projects=dict(snapshot.get("projects",{}))
    # One activity request per unique public repository; endpoint results are shared by project cards and sectors.
    needed={p["repo"] for p in PROJECTS}|{repo for sector in SECTORS for repo in sector["repos"]}
    for repo in sorted(needed):
        old=repos.get(repo,{})
        is_project=any(p["repo"]==repo for p in PROJECTS)
        repos[repo]=refresh_repo(repo,old,since,latest_needed=is_project,project=is_project)
        if TOKEN:
            time.sleep(0.08)
    for project in PROJECTS:
        record=dict(repos.get(project["repo"],{}))
        if not record.get("available") and projects.get(project["slug"]):
            # Keep last known metadata on an outage; a 404 with no cache remains explicitly unknown.
            previous=projects[project["slug"]]
            if previous.get("available"):
                record.update(previous)
                record["data_state"]="cached"
        projects[project["slug"]]=record
        for base in [ROOT/"assets/projects",ROOT/"assets/ru/projects"]:
            svg=base/f"{project['slug']}.svg"
            if svg.exists(): inject_project_metadata(svg,project,record,base.name=="projects" and "ru" in base.parts)
    snapshot["projects"]=projects
    snapshot["repositories"]=repos
    update_sector_data(snapshot,repos,since)
    SNAPSHOT.parent.mkdir(parents=True,exist_ok=True)
    SNAPSHOT.write_text(json.dumps(snapshot,ensure_ascii=False,separators=(",",":"),sort_keys=True)+"\n",encoding="utf-8")
    add_title_svg(ROOT/"assets/titles/learning.svg")
    add_title_svg(ROOT/"assets/ru/titles/learning.svg",True)
    add_sector_svg(ROOT/"assets/learning-sectors.svg",snapshot)
    add_sector_svg(ROOT/"assets/ru/learning-sectors.svg",snapshot,True)
    add_subtle_motion_to_existing_assets()
    validate_svgs()
    print(f"Profile refreshed: {sum(1 for r in projects.values() if r.get('available'))}/{len(PROJECTS)} project repositories available; sectors: " + ", ".join(f"{k}={v.get('commits_30d','unknown')}" for k,v in snapshot["sectors"].items()))
    return 0

def validate_svgs() -> None:
    files=list((ROOT/"assets").rglob("*.svg"))
    files += list((ROOT/"profile-3d-contrib").glob("*.svg"))
    errors=[]
    ns="{http://www.w3.org/2000/svg}"
    for path in files:
        try:
            root=ET.parse(path).getroot()
            if root.tag != ns+"svg": errors.append(f"{path.relative_to(ROOT)}: root is not SVG")
            for element in root.iter():
                if element.tag.endswith("script"): errors.append(f"{path.relative_to(ROOT)}: scripts are forbidden")
        except (ET.ParseError,OSError) as exc:
            errors.append(f"{path.relative_to(ROOT)}: {exc}")
    if errors:
        raise SystemExit("SVG validation failed:\n"+"\n".join(errors))

def add_subtle_motion_to_existing_assets() -> None:
    """Add a tiny, non-blocking SMIL telemetry pulse to previously static SVGs."""
    for path in (ROOT/"assets").rglob("*.svg"):
        source=path.read_text(encoding="utf-8")
        if "<animate" in source or "<!-- profile motion begin -->" in source:
            continue
        match=re.search(r'viewBox="\s*([\d.]+)\s+([\d.]+)\s+([\d.]+)\s+([\d.]+)\s*"',source)
        if not match or "</svg>" not in source:
            continue
        x,y,width,height=map(float,match.groups())
        # Reuse an existing artwork color; do not add a new palette color.
        colors=re.findall(r'#[0-9a-fA-F]{6}',source)
        color=colors[-1] if colors else "#ffffff"
        cy=y+height-5
        motion=(f'\n<!-- profile motion begin -->\n<circle r="1.8" fill="{color}" opacity="0.24" aria-hidden="true">'
                f'<animateMotion path="M {x+8:g} {cy:g} H {x+width-8:g}" dur="8s" repeatCount="indefinite"/>\n'
                f'<animate attributeName="opacity" values="0.08;0.32;0.08" dur="2.8s" repeatCount="indefinite"/>\n'
                f'</circle>\n<!-- profile motion end -->\n')
        path.write_text(source.replace("</svg>",motion+"</svg>"),encoding="utf-8")

if __name__=="__main__":
    raise SystemExit(main())
