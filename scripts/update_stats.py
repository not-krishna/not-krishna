#!/usr/bin/env python3
"""Regenerate assets/stats-dashboard-v4.svg from live GitHub data.

Stdlib only. In GitHub Actions GITHUB_TOKEN authenticates REST calls.
Contribution calendar comes from the public contributions graph HTML,
which carries exact per-day counts in its tooltips.
Usage: python3 scripts/update_stats.py [--mock] [--out PATH]
"""
import argparse, json, os, re, sys, urllib.request, urllib.parse
from collections import Counter
from datetime import date
from pathlib import Path
from xml.sax.saxutils import escape

USER = os.environ.get("GITHUB_USER", "not-krishna")
TOKEN = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
INK, CREAM, BLUE, MUTED, GRID, AMBER, LIGHT, DEEP = (
    "#101014", "#f5f2ea", "#3b82f6", "#8b8b9e", "#23232e", "#fbbf24", "#7db3f8", "#2456a6")
L, R, W = 56, 640, 500
LANG_COLORS = [BLUE, AMBER, CREAM, LIGHT, DEEP]
REPO_LABELS = {
    "adobe/react-spectrum": "Adobe React Spectrum",
    "cloudscape-design/components": "AWS Cloudscape",
    "NVIDIA/cudaq-pulse": "NVIDIA cudaq-pulse",
    "carbon-design-system/carbon": "Carbon",
    "pixijs/pixijs": "PixiJS",
    "excalidraw/excalidraw": "Excalidraw",
    "aws-amplify/amplify-ui": "Amplify UI",
}

def api(path):
    req = urllib.request.Request("https://api.github.com" + path, headers={
        "Accept": "application/vnd.github+json", "User-Agent": "profile-stats",
        **({"Authorization": f"Bearer {TOKEN}"} if TOKEN else {})})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)

def search_count(q):
    return api("/search/issues?q=" + urllib.parse.quote(q) + "&per_page=1")["total_count"]

def fetch():
    user = api(f"/users/{USER}")
    repos = api(f"/users/{USER}/repos?per_page=100&type=owner")
    langs = Counter(r["language"] for r in repos if r.get("language") and not r.get("fork"))
    open_prs = api("/search/issues?q=" + urllib.parse.quote(
        f"author:{USER} type:pr is:open") + "&per_page=100")["items"]
    review_repos = []
    for pr in open_prs:
        full = pr["repository_url"].split("/repos/")[-1]
        label = REPO_LABELS.get(full, full)
        if label not in review_repos:
            review_repos.append(label)
    return {
        "public_repos": user["public_repos"], "followers": user["followers"],
        "pr_total": search_count(f"author:{USER} type:pr"),
        "pr_merged": search_count(f"author:{USER} type:pr is:merged"),
        "pr_open": len(open_prs),
        "issue_total": search_count(f"author:{USER} type:issue"),
        "issue_open": search_count(f"author:{USER} type:issue is:open"),
        "threads": search_count(f"commenter:{USER} type:issue"),
        "languages": langs.most_common(5),
        "review_repos": review_repos,
        "calendar": fetch_calendar(),
    }

def fetch_calendar():
    req = urllib.request.Request(f"https://github.com/users/{USER}/contributions",
                                 headers={"User-Agent": "Mozilla/5.0"})
    html = urllib.request.urlopen(req, timeout=30).read().decode("utf-8", "replace")
    tips = dict(re.findall(r'for="(contribution-day-component-[^"]+)"[^>]*>([^<]+)</tool-tip>', html))
    days = []
    for d, cid, level in re.findall(
            r'data-date="(\d{4}-\d{2}-\d{2})" id="(contribution-day-component-[^"]+)" data-level="(\d)"', html):
        tip = tips.get(cid, "")
        m = re.match(r"(\d+) contribution", tip)
        days.append((d, int(m.group(1)) if m else 0, int(level)))
    days.sort()
    return days[-364:]

MOCK = {
    "public_repos": 11, "followers": 4, "pr_total": 14, "pr_merged": 6, "pr_open": 6,
    "issue_total": 3, "issue_open": 1, "threads": 8,
    "languages": [("TypeScript", 8), ("JavaScript", 3), ("HTML", 2), ("CSS", 1), ("Python", 1)],
    "review_repos": ["Adobe React Spectrum", "AWS Cloudscape", "NVIDIA cudaq-pulse"],
    "calendar": [],
}

def text(x, y, s, cls="b", anchor="start"):
    return f'<text x="{x}" y="{y}" class="{cls}" text-anchor="{anchor}">{escape(str(s))}</text>'

def rect(x, y, w, h, fill, rx=0):
    r = f' rx="{rx}"' if rx else ""
    return f'<rect x="{x:.1f}" y="{y:.1f}" width="{max(w,0):.1f}" height="{h}"{r} fill="{fill}"/>'

def bar(x, y, total_w, segments):
    """segments: [(value, color)] proportional rounded bar."""
    total = sum(v for v, _ in segments) or 1
    out = [rect(x, y, total_w, 10, GRID, 5)]
    cx = x
    for i, (v, c) in enumerate(segments):
        w = total_w * v / total
        if w > 0:
            out.append(rect(cx, y, w, 10, c, 5 if i in (0, len(segments) - 1) else 0))
        cx += w
    return out

def calendar_svg(days):
    if not days:
        return []
    # week columns of 7, oldest first; pad start to Sunday alignment by date weekday
    first = date.fromisoformat(days[0][0])
    pad = (first.weekday() + 1) % 7  # Sunday=0
    cells = [None] * pad + days
    weeks = (len(cells) + 6) // 7
    maxc = max(c for _, c, _ in days) or 1
    shades = [GRID, "#1c2f4a", DEEP, BLUE, LIGHT]
    out = []
    # painter order: back rows (Sun) first
    for v in range(7):
        for u in range(weeks):
            idx = u * 7 + v
            if idx >= len(cells) or cells[idx] is None:
                continue
            _, count, level = cells[idx]
            h = 0 if count == 0 else 6 + 42 * (count / maxc) ** 0.6
            x = 648 + u * 8.6 + v * 4.2
            y = 520 + v * 7.5
            top = f"{x:.1f},{y-h:.1f} {x+4.5:.1f},{y+2.6-h:.1f} {x+9:.1f},{y-h:.1f} {x+4.5:.1f},{y-2.6-h:.1f}"
            if h:
                out.append(f'<polygon points="{x:.1f},{y-h:.1f} {x+4.5:.1f},{y+2.6-h:.1f} {x+4.5:.1f},{y+2.6:.1f} {x:.1f},{y:.1f}" fill="{DEEP}"/>')
                out.append(f'<polygon points="{x+9:.1f},{y-h:.1f} {x+4.5:.1f},{y+2.6-h:.1f} {x+4.5:.1f},{y+2.6:.1f} {x+9:.1f},{y:.1f}" fill="#1c2f4a"/>')
            out.append(f'<polygon points="{top}" fill="{shades[min(level,4)]}"/>')
    return out

def render(d):
    pr_closed = max(d["pr_total"] - d["pr_merged"] - d["pr_open"], 0)
    issue_closed = max(d["issue_total"] - d["issue_open"], 0)
    lang_total = sum(c for _, c in d["languages"]) or 1
    langs = [(n, round(100 * c / lang_total)) for n, c in d["languages"]]
    review = d["review_repos"] or ["Open source design systems"]
    review_line1 = " \u00b7 ".join(review[:2])
    review_line2 = " \u00b7 ".join(review[2:4] + [f'{d["pr_open"]} pull requests open'])
    p = [f'<svg xmlns="http://www.w3.org/2000/svg" width="1200" height="990" viewBox="0 0 1200 990">',
         rect(0, 0, 1200, 990, INK),
         "<style>text{font-family:Inter,Arial,sans-serif}"
         f".h{{font-size:25px;font-weight:700;fill:{BLUE}}}.b{{font-size:19px;fill:{CREAM}}}"
         f".m{{font-size:17px;fill:{MUTED}}}.s{{font-size:15px;fill:{MUTED}}}"
         f".n{{font-size:20px;font-weight:700;fill:{CREAM}}}</style>"]
    p += [text(L, 62, "Activity", "h"), text(R, 62, "Repositories", "h")]
    activity = [(f'{d["pr_total"]} Pull requests opened', f'{d["pr_merged"]} merged \u00b7 {d["pr_open"]} open'),
                (f'{d["issue_total"]} Issues opened', f'{d["issue_open"]} open \u00b7 {issue_closed} closed'),
                (f'{d["threads"]} Issue threads joined', "Claims and reviews"),
                (f'{d["public_repos"]} Public repositories', f'{d["followers"]} followers')]
    repos = [(f'{d["public_repos"]} Public repositories', "Building in public"),
             ("3 Lipi tools", "Figma \u00b7 Skill \u00b7 Web"),
             (f'{d["pr_open"]} Open pull requests', "Adobe \u00b7 AWS \u00b7 NVIDIA"),
             (f'{langs[0][0]}-first codebase' if langs else "Design-first codebase", "Design systems focus")]
    for i, ((a, b), (c, e)) in enumerate(zip(activity, repos)):
        y = 100 + i * 36
        p += [text(L, y, a), text(330, y, b, "m"), text(R, y, c), text(922, y, e, "m")]
    p += [text(L, 256, "Building now", "h"),
          text(L, 290, "Lipi \u00b7 Pixel Culture \u00b7 Open source design systems", "m"),
          text(L, 316, "Adobe React Spectrum \u00b7 Cloudscape \u00b7 cudaq-pulse", "m"),
          text(R, 256, "In review", "h"), text(R, 290, review_line1, "m"),
          text(R, 316, review_line2, "m")]
    p += [text(L, 372, "Overall issues and pull requests status", "h"),
          text(L, 408, f'Pull requests - {d["pr_merged"]} merged \u00b7 {d["pr_open"]} open \u00b7 {pr_closed} closed')]
    p += bar(L, 424, W, [(d["pr_merged"], BLUE), (d["pr_open"], LIGHT), (pr_closed, CREAM)])
    p.append(text(L, 464, f'Issues - {d["issue_open"]} open \u00b7 {issue_closed} closed'))
    p += bar(L, 480, W, [(d["issue_open"], AMBER), (issue_closed, BLUE)])
    p.append(text(L, 540, "</> Most used languages", "h"))
    p += bar(L, 562, W, [(pct, LANG_COLORS[i % 5]) for i, (_, pct) in enumerate(langs)])
    for i, (name, pct) in enumerate(langs):
        lx, ly = L + (i % 3) * 172, 598 + (i // 3) * 30
        p.append(f'<circle cx="{lx+6}" cy="{ly-5}" r="6" fill="{LANG_COLORS[i % 5]}"/>')
        p.append(text(lx + 20, ly, f"{name} {pct}%", "m"))
    p.append(text(L, 662, "Also: Figma \u00b7 React \u00b7 Next.js \u00b7 Tailwind \u00b7 Node.js", "m"))
    total_contrib = sum(c for _, c, _ in d["calendar"])
    p += [text(R, 372, "Contributions calendar", "h"),
          text(1140, 372, f"{total_contrib} in the last year" if total_contrib else "Last year", "m", "end")]
    for i, mon in enumerate(["Jan", "Mar", "May", "Jul", "Sep", "Nov", "Dec"]):
        p.append(text(648 + i * 72, 402, mon, "s"))
    p += calendar_svg(d["calendar"])
    p.append(text(978, 590, "Less", "s"))
    for i, c in enumerate([GRID, "#1c2f4a", DEEP, BLUE, LIGHT]):
        p.append(rect(1020 + i * 18, 578, 14, 14, c, 3))
    p.append(text(1114, 590, "More", "s"))
    for i, (num, label) in enumerate([(d["pr_merged"], "Merged PRs"), (d["pr_open"], "Open PRs"),
                                      (d["pr_total"], "Total PRs"), (d["public_repos"], "Public repos")]):
        cx = 688 + i * 125
        p += [text(cx, 634, num, "n", "middle"), text(cx, 660, label, "s", "middle")]
    p.append(text(L, 716, "Top languages", "h"))
    for i, (name, pct) in enumerate(langs):
        y = 754 + i * 38
        p += [text(L, y, name, "m"), rect(206, y - 13, 300, 12, GRID, 6),
              rect(206, y - 13, 300 * pct / 100, 12, LANG_COLORS[i % 5], 6),
              text(522, y, f"{pct}%", "m")]
    p.append(text(L, 952, f'{d["pr_total"]} PRs \u00b7 {d["pr_merged"]} merged \u00b7 building in public', "m"))
    p += [text(R, 716, "Recent coding habits", "h"),
          text(R, 750, "Design systems by day, open source by night", "m"),
          text(R, 778, "Ships TypeScript first, design always in the loop", "m"),
          text(890, 822, "Focus areas", "h", "middle")]
    for i, (label, val) in enumerate([("Design", 92), ("TypeScript", 84), ("AI tools", 72), ("Localisation", 66)]):
        cx, h, baseline = 701 + i * 118, round(val * 0.85), 928
        p += [text(cx, baseline - h - 10, val, "m", "middle"),
              rect(cx - 21, baseline - h, 42, h, BLUE, 6), text(cx, 952, label, "s", "middle")]
    p.append("</svg>")
    return "".join(p)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--mock", action="store_true", help="render with fixture data (local test)")
    ap.add_argument("--out", default="assets/stats-dashboard-v4.svg")
    args = ap.parse_args()
    if args.mock:
        data = dict(MOCK)
        try:
            data["calendar"] = fetch_calendar()
        except Exception as e:
            print(f"calendar fetch failed, continuing without: {e}", file=sys.stderr)
    else:
        data = fetch()
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(render(data))
    print(f"wrote {out} ({out.stat().st_size} bytes) PRs={data['pr_total']} "
          f"merged={data['pr_merged']} open={data['pr_open']} repos={data['public_repos']} "
          f"calendar_days={len(data['calendar'])}")

if __name__ == "__main__":
    main()
