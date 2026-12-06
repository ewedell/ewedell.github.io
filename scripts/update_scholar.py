#!/usr/bin/env python3
"""Fetch citation metrics from a Google Scholar profile into _data/scholar.json.

Run from anywhere:  python3 scripts/update_scholar.py
Google Scholar blocks GitHub's servers, so this runs weekly on Eleanor's
computer via scripts/local_refresh.sh (systemd timer in scripts/systemd/),
which also commits and pushes the result.

If Scholar blocks the request, the page can't be parsed, or the new numbers
fail the sanity checks in check() (for example a paper vanished or counts
dropped sharply, which usually means Scholar changed its page), the script
exits with an error and leaves the existing JSON untouched, so the site keeps
showing the last good numbers. local_refresh.sh then shows a desktop
notification, and GitHub emails you if the data goes 3 weeks without an update.

If a change is real (e.g. Scholar merged two versions of a paper), update the
Scholar ids in Publications.html if needed and rerun with --force.
"""

import datetime
import html
import json
import pathlib
import re
import sys
import urllib.request

SCHOLAR_USER = "TA-2sd0AAAAJ"
URL = f"https://scholar.google.com/citations?user={SCHOLAR_USER}&hl=en&cstart=0&pagesize=100"
ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = ROOT / "_data" / "scholar.json"
PAGES = [ROOT / "Publications.html"]  # pages that use {% include cited_by.html id="..." %}
USER_AGENT = ("Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
              "(KHTML, like Gecko) Chrome/130.0 Safari/537.36")


def fetch(url):
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT,
                                               "Accept-Language": "en-US,en"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        return resp.read().decode("utf-8")


def text(fragment):
    return html.unescape(re.sub(r"<[^>]+>", "", fragment)).strip()


def parse(page):
    # Stats table: Citations / h-index / i10-index, each as (all, since-year).
    stats = re.findall(r'<td class="gsc_rsb_std">(\d*)</td>', page)
    if len(stats) < 6:
        raise ValueError("stats table not found (blocked by a CAPTCHA, or the page layout changed)")
    total, h_index, i10_index = (int(stats[i] or 0) for i in (0, 2, 4))

    # Histogram: year labels and bars are listed separately; years with no
    # citations have a label but no bar, so pair them by position (z-index).
    years = [int(y) for y in re.findall(r'<span class="gsc_g_t"[^>]*>(\d{4})</span>', page)]
    bars = re.findall(r'class="gsc_g_a"[^>]*z-index:(\d+)[^>]*>\s*<span class="gsc_g_al">(\d+)</span>', page)
    by_z = {int(z): int(n) for z, n in bars}
    # The most recent year has z-index 1, the oldest has z-index len(years).
    per_year = [{"year": y, "citations": by_z.get(len(years) - i, 0)} for i, y in enumerate(years)]

    papers = {}
    for row in re.findall(r'<tr class="gsc_a_tr">(.*?)</tr>', page, re.S):
        link = re.search(r'href="[^"]*?cites=(\d+)[^"]*"[^>]*class="gsc_a_ac', row)
        if not link:
            continue  # not cited yet: Scholar has no "cited by" page for it
        count = re.search(r'class="gsc_a_ac gs_ibl">(\d*)<', row)
        title = re.search(r'class="gsc_a_at">(.*?)</a>', row, re.S)
        papers[link.group(1)] = {
            "title": text(title.group(1)) if title else "",
            "citations": int(count.group(1) or 0) if count else 0,
        }

    return {
        "updated": datetime.date.today().isoformat(),
        "profile": f"https://scholar.google.com/citations?user={SCHOLAR_USER}&hl=en",
        "citations": total,
        "h_index": h_index,
        "i10_index": i10_index,
        "per_year": per_year,
        "papers": papers,
    }


def check(data, old):
    """Return a list of reasons the new data looks wrong (empty if it looks fine)."""
    problems = []
    total, papers, years = data["citations"], data["papers"], data["per_year"]
    if not papers:
        problems.append("no papers with citations were found")
    if not years:
        problems.append("the citations-per-year histogram was not found")
    year_sum = sum(y["citations"] for y in years)
    if not 0.8 * total <= year_sum <= total:
        problems.append(f"per-year citations add up to {year_sum}, which doesn't fit the total of {total}")

    # Every paper the website links to must still be on Scholar.
    used = set()
    for page in PAGES:
        used |= set(re.findall(r'cited_by\.html id="(\d+)"', page.read_text(encoding="utf-8")))
    for pid in sorted(used - papers.keys()):
        problems.append(f"Scholar paper id {pid} is used on the website but was not found on Scholar")

    # Citation counts rarely go down; a sharp drop usually means a parsing problem.
    if old:
        if total < 0.95 * old["citations"]:
            problems.append(f"total citations dropped from {old['citations']} to {total}")
        for pid, paper in old["papers"].items():
            new = papers.get(pid)
            if new is None:
                problems.append(f"\"{paper['title']}\" ({pid}) disappeared from Scholar")
            elif new["citations"] < paper["citations"] - max(2, 0.1 * paper["citations"]):
                problems.append(f"\"{paper['title']}\" dropped from {paper['citations']} to {new['citations']} citations")
    return problems


def fail(message):
    """Exit with an error; on GitHub Actions also show it as a run annotation."""
    import os
    if os.environ.get("GITHUB_ACTIONS"):
        print("::error title=Google Scholar refresh::" + message.replace("%", "%25").replace("\n", "%0A"))
    sys.exit(message)


def main():
    force = "--force" in sys.argv[1:]
    try:
        data = parse(fetch(URL))
    except Exception as exc:
        fail(f"Scholar update failed, keeping existing data: {exc!r}")

    OUT.parent.mkdir(exist_ok=True)
    old = json.loads(OUT.read_text()) if OUT.exists() else None
    problems = check(data, old)
    if problems and not force:
        fail("Scholar data looks wrong, keeping existing data:\n  - " + "\n  - ".join(problems)
                 + "\nIf these changes are real, rerun with --force.")
    # Always write, so "updated" records the last successful check. The weekly
    # commit this produces also keeps GitHub from disabling the schedule after
    # 60 days without repository activity.
    OUT.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n")
    print(f"Updated {OUT}: {data['citations']} citations, h={data['h_index']}, "
          f"i10={data['i10_index']}, {len(data['papers'])} cited papers")


if __name__ == "__main__":
    main()
