#!/usr/bin/env python3
"""Build the static GitHub Pages site for Frank McLaughlin's archived recordings.

Reads Internet Archive item metadata (data/ia-*.json) and the Discogs 78 mapping
(data/discogs-78s.json), writes docs/index.html plus one page per recording in
docs/tracks/. Audio is never re-hosted: every player streams from archive.org.

Run: python3 -I build.py
"""
import html
import json
import re
import unicodedata
from pathlib import Path
from urllib.parse import quote

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
OUT = ROOT / "docs"

AUS171 = "tribute-to-jim-davidson-part-2-of-2_202106"
BTSC = "lp_beneath-the-southern-cross-light-orchestra_various-abc-sydney-dance-band-jim-gussey-j"

DISCOGRAPHER = ("The Discographer No. 2 (78rpm Collectors' Community, Oct 2013), "
                "Jim Davidson discography, session personnel")


def esc(s):
    return html.escape(str(s), quote=True)


def norm(s):
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower()
    s = s.replace("forty second", "42nd").replace("&", "and")
    s = re.sub(r"\(.*?\)", " ", s)
    s = re.sub(r"[^a-z0-9]+", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def slugify(s):
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", s).strip("-")


def fmt_len(sec):
    sec = int(round(float(sec)))
    h, rem = divmod(sec, 3600)
    m, s = divmod(rem, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


def ia_file_url(identifier, name):
    return f"https://archive.org/download/{identifier}/{quote(name)}"


def parse_aus171_name(name):
    stem = re.sub(r"\.mp3$", "", name, flags=re.I)
    if stem.startswith("Tribute to Jim Davidson"):
        return "ABC Radio (Sentimental Journey)", stem, None
    m = re.match(r"^(.*?)\s+(?:-\s+|\s{2,})(.*)$", stem)
    band, rest = (m.group(1), m.group(2)) if m else ("Jim Davidson", stem)
    band = re.sub(r"\s+", " ", band).replace("Orch ", "Orchestra ").strip()
    if band.endswith("Orch"):
        band += "estra"
    y = re.search(r"\(?\b(19\d\d)\)?\s*$", rest)
    year = int(y.group(1)) if y else None
    title = re.sub(r"\s*\(?\b19\d\d\)?\s*$", "", rest)
    title = re.sub(r"\s+", " ", title).strip()
    title = title.replace("+", " / ")
    return band, title, year


def load_discogs():
    rows = json.loads((DATA / "discogs-78s.json").read_text())
    index = {}
    for r in rows:
        for side in r["sides"]:
            index.setdefault(norm(side), []).append(r)
    return index


def find_discogs(index, title):
    key = norm(title)
    if not key:
        return []
    hits = []
    for k, rows in index.items():
        if k == key or (len(k) >= 10 and key.startswith(k)) or (len(key) >= 12 and k.startswith(key)):
            hits.extend(rows)
    seen, out = set(), []
    for r in hits:
        if r["release"] not in seen:
            seen.add(r["release"])
            out.append(r)
    return out


def credit_for(band, year, title):
    if band.startswith("ABC Radio"):
        return ("tribute", "Radio programme",
                "An ABC <em>Sentimental Journey</em> tribute to Jim Davidson. Its description quotes a 1931 "
                "line-up naming “Frank McLaughlin – alto sax”; the programme plays the band's records.")
    if "Gussey" in band or "A.B.C. Sydney" in band:
        return ("probable", "Probable",
                "Recorded by the ABC Sydney Dance Band under Jim Gussey around 1950. Frank is documented in "
                "the band's sax section in 1948–54, but no personnel are printed for this recording.")
    if "Lieut." in band or (year and year >= 1941):
        return ("probable", "Probable",
                "Recorded 15 July 1941 by Lieut. Jim Davidson conducting the ABC Dance Band. The discography "
                "gives no personnel for this session.")
    return ("listed", "In the session personnel",
            f"{DISCOGRAPHER} lists Frank McLaughlin on alto saxophone (and clarinet on some sessions) for the "
            "band's Regal Zonophone sessions from 6 June 1933 to 23 November 1940.")


def build_tracks():
    discogs = load_discogs()
    tracks = []

    meta = json.loads((DATA / "ia-aus171.json").read_text())
    for f in meta["files"]:
        if not (f["name"].lower().endswith(".mp3") and f.get("source") == "original"):
            continue
        band, title, year = parse_aus171_name(f["name"])
        tracks.append({
            "identifier": AUS171, "file": f["name"], "band": band, "title": title, "year": year,
            "length": f.get("length"), "ia_track": int(f.get("track") or 0),
            "album": "Aus 171 – Jim Davidson and Orchestra",
        })

    meta = json.loads((DATA / "ia-beneath-the-southern-cross.json").read_text())
    for f in meta["files"]:
        if f["name"].lower().endswith(".mp3") and any(k in f["name"] for k in ("Barley Charlie", "Cheeky Possum")):
            tracks.append({
                "identifier": BTSC, "file": f["name"], "band": "A.B.C. Sydney Dance Band conducted by Jim Gussey",
                "title": f.get("title") or Path(f["name"]).stem, "year": None, "year_label": "c. 1950",
                "length": f.get("length"), "ia_track": 0,
                "album": "Beneath The Southern Cross (HMV OCLP 7632, 1964)",
            })

    for t in tracks:
        t["credit"] = credit_for(t["band"], t["year"], t["title"])
        t["discogs"] = [] if t["credit"][0] == "tribute" else find_discogs(discogs, t["title"])
        t["year_label"] = t.get("year_label") or (str(t["year"]) if t["year"] else "")

    order = {"tribute": 2}
    tracks.sort(key=lambda t: (order.get(t["credit"][0], 0), t["year"] or 1950, norm(t["title"])))
    used = set()
    for t in tracks:
        base = slugify(f"{t['year_label']} {t['title']}") or "track"
        slug, n = base, 2
        while slug in used:
            slug, n = f"{base}-{n}", n + 1
        used.add(slug)
        t["slug"] = slug
    return tracks


CSS = """
:root{--bg:#faf7f0;--fg:#222;--muted:#6b6457;--accent:#7a3b12;--card:#fff;--line:#e4dccb}
@media (prefers-color-scheme:dark){:root{--bg:#1b1916;--fg:#eee;--muted:#a89f8f;--accent:#e0a36b;--card:#24211d;--line:#3a352d}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--fg);font:16px/1.55 Georgia,'Times New Roman',serif}
main{max-width:960px;margin:0 auto;padding:1.5rem 1rem 4rem}a{color:var(--accent)}
h1{font-size:2rem;margin:.2rem 0}h2{margin-top:2.2rem;border-bottom:1px solid var(--line);padding-bottom:.3rem}
.muted{color:var(--muted)}.small{font-size:.88rem}
table{width:100%;border-collapse:collapse;font-size:.95rem}th,td{text-align:left;padding:.4rem .5rem;border-bottom:1px solid var(--line);vertical-align:top}
th{font-weight:600}td.n{white-space:nowrap;color:var(--muted)}
.badge{display:inline-block;font:600 .72rem/1.6 system-ui,sans-serif;padding:0 .45rem;border-radius:.6rem;border:1px solid var(--line);white-space:nowrap}
.listed{background:#e3f1e1;color:#1f5a1a;border-color:#b8d9b2}.probable{background:#f6ecd6;color:#6d4b06;border-color:#e3cf9f}.tribute{background:#e4e8f3;color:#273a6b;border-color:#bcc6e0}
@media (prefers-color-scheme:dark){.listed{background:#203a1e;color:#b9e3b2}.probable{background:#3a2f17;color:#ecd39b}.tribute{background:#1f2740;color:#bfcaf0}}
.card{background:var(--card);border:1px solid var(--line);border-radius:8px;padding:1rem 1.2rem;margin:1rem 0}
audio{width:100%;margin:.6rem 0}dl{display:grid;grid-template-columns:max-content 1fr;gap:.3rem 1rem;margin:0}dt{color:var(--muted)}dd{margin:0}
input[type=search]{width:100%;padding:.55rem .7rem;font:inherit;border:1px solid var(--line);border-radius:6px;background:var(--card);color:var(--fg)}
nav.pn{display:flex;justify-content:space-between;gap:1rem;margin-top:1.5rem;font-size:.95rem}
footer{margin-top:3rem;font-size:.85rem;color:var(--muted);border-top:1px solid var(--line);padding-top:1rem}
"""

FOOTER = """<footer>
<p>No audio is hosted here. Every player streams from the <a href="https://archive.org/">Internet Archive</a>, where the
recordings were uploaded by others to the <code>oldtimeradio</code> collection and as an LP transfer. Original records:
Regal Zonophone (EMI Australia), 1933&ndash;41; HMV, 1964. Song copyrights belong to their writers and publishers.</p>
<p>Personnel source: <em>The Discographer</em> No. 2 (78rpm Collectors' Community, October 2013), Jim Davidson discography.
Release data: <a href="https://www.discogs.com/artist/5481108">Discogs, Frank McLaughlin (2)</a>.</p>
</footer>"""


def page(title, body, depth=0):
    root = "../" * depth
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{esc(title)}</title><link rel="stylesheet" href="{root}style.css"></head>
<body><main>{body}{FOOTER}</main></body></html>
"""


def label78(cat):
    if not cat or cat == "none":
        return "Regal Zonophone (unnumbered issue)"
    if cat.startswith("CT"):
        return f"Columbia test pressing {cat}"
    return f"Regal Zonophone {cat}"


def track_page(t, prev, nxt):
    url = ia_file_url(t["identifier"], t["file"])
    details = f"https://archive.org/details/{t['identifier']}"
    cls, label, why = t["credit"]
    dg = ""
    if t["discogs"]:
        items = "".join(
            f'<li><a href="https://www.discogs.com/release/{r["release"]}">{esc(label78(r["cat"]))}</a> &ndash; {esc(" / ".join(r["sides"]))}</li>' for r in t["discogs"])
        dg = f"<dt>Original 78</dt><dd><ul style='margin:0;padding-left:1.1rem'>{items}</ul></dd>"
    body = f"""<p class="small"><a href="../index.html">&larr; All recordings</a></p>
<h1>{esc(t['title'])}</h1>
<p class="muted">{esc(t['band'])}{' &middot; ' + esc(t['year_label']) if t['year_label'] else ''}</p>
<div class="card">
<audio controls preload="none" src="{esc(url)}"></audio>
<p class="small"><a href="{esc(url)}">Play or download the MP3</a> &middot; <a href="{esc(details)}">Internet Archive item</a></p>
</div>
<div class="card"><dl>
<dt>Band</dt><dd>{esc(t['band'])}</dd>
<dt>Year</dt><dd>{esc(t['year_label'] or 'not stated')}</dd>
<dt>Length</dt><dd>{fmt_len(t['length']) if t.get('length') else '&ndash;'}</dd>
<dt>Archived in</dt><dd><a href="{esc(details)}">{esc(t['album'])}</a></dd>
{dg}
<dt>Frank McLaughlin</dt><dd><span class="badge {cls}">{esc(label)}</span> {why}</dd>
</dl></div>
<nav class="pn"><span>{f'<a href="{prev["slug"]}.html">&larr; {esc(prev["title"])}</a>' if prev else ''}</span>
<span>{f'<a href="{nxt["slug"]}.html">{esc(nxt["title"])} &rarr;</a>' if nxt else ''}</span></nav>"""
    return page(f"{t['title']} ({t['year_label']}) – Frank McLaughlin recordings", body, depth=1)


def index_page(tracks):
    total = sum(float(t["length"] or 0) for t in tracks)
    groups = [
        ("Jim Davidson's bands, 1933–1941", [t for t in tracks if t["credit"][0] != "tribute" and t["identifier"] == AUS171]),
        ("Jim Gussey and the A.B.C. Sydney Dance Band, c. 1950", [t for t in tracks if t["identifier"] == BTSC]),
        ("Radio tributes", [t for t in tracks if t["credit"][0] == "tribute"]),
    ]
    sections = []
    for name, rows in groups:
        trs = "".join(
            f'<tr data-q="{esc(norm(t["title"] + " " + t["band"] + " " + t["year_label"]))}">'
            f'<td class="n">{esc(t["year_label"])}</td>'
            f'<td><a href="tracks/{t["slug"]}.html">{esc(t["title"])}</a></td>'
            f'<td class="small">{esc(t["band"])}</td>'
            f'<td class="n">{fmt_len(t["length"]) if t.get("length") else ""}</td>'
            f'<td><span class="badge {t["credit"][0]}">{esc(t["credit"][1])}</span></td>'
            f'<td class="n"><a href="{esc(ia_file_url(t["identifier"], t["file"]))}" aria-label="Play {esc(t["title"])}">&#9654; listen</a></td></tr>'
            for t in rows)
        sections.append(f"<h2>{esc(name)} <span class='muted small'>({len(rows)})</span></h2>"
                        f"<table><thead><tr><th>Year</th><th>Title</th><th>Band</th><th>Length</th><th>Frank</th><th></th></tr></thead>"
                        f"<tbody>{trs}</tbody></table>")
    body = f"""<h1>Frank McLaughlin &ndash; archived recordings</h1>
<p class="muted">Alto saxophone and clarinet with Jim Davidson's dance bands and the ABC Dance Band, Sydney, 1933&ndash;1950s</p>
<p>George Francis &ldquo;Frank&rdquo; McLaughlin played alto saxophone and clarinet (and also bass saxophone and flute) in
Jim Davidson's Palais Royal Orchestra from the early 1930s, through its years as the A.B.C. Dance Orchestra, and later in
Jim Gussey's A.B.C. Dance Band, where he was first alto in 1954.</p>
<p>This site lists every recording of his bands that is archived and freely playable online: <strong>{len(tracks)} recordings,
{fmt_len(total)} of audio</strong>. Each title has its own page with a player and links to the archive copy and the original 78.</p>
<p class="small"><span class="badge listed">In the session personnel</span> the published discography names him on the session &middot;
<span class="badge probable">Probable</span> his band in his years, personnel not listed &middot;
<span class="badge tribute">Radio programme</span> a later programme about the band</p>
<input type="search" id="q" placeholder="Filter by title, band or year" aria-label="Filter recordings">
{''.join(sections)}
<script>
document.getElementById('q').addEventListener('input',e=>{{const v=e.target.value.toLowerCase().replace(/[^a-z0-9]+/g,' ').trim();
document.querySelectorAll('tbody tr').forEach(r=>{{r.style.display=!v||r.dataset.q.includes(v)?'':'none'}})}});
</script>"""
    return page("Frank McLaughlin – archived recordings", body)


def main():
    tracks = build_tracks()
    (OUT / "tracks").mkdir(parents=True, exist_ok=True)
    for old in (OUT / "tracks").glob("*.html"):
        old.unlink()
    (OUT / "style.css").write_text(CSS.strip() + "\n")
    (OUT / ".nojekyll").write_text("")
    for i, t in enumerate(tracks):
        prev = tracks[i - 1] if i else None
        nxt = tracks[i + 1] if i + 1 < len(tracks) else None
        (OUT / "tracks" / f"{t['slug']}.html").write_text(track_page(t, prev, nxt))
    (OUT / "index.html").write_text(index_page(tracks))
    (DATA / "tracks.json").write_text(json.dumps(
        [{k: t[k] for k in ("slug", "title", "band", "year_label", "identifier", "file", "length")}
         | {"credit": t["credit"][0], "discogs": [r["release"] for r in t["discogs"]]} for t in tracks],
        indent=1, ensure_ascii=False))
    print(f"{len(tracks)} track pages; with Discogs 78 link: {sum(1 for t in tracks if t['discogs'])}")


if __name__ == "__main__":
    main()
