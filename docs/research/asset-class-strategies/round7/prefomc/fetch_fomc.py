#!/usr/bin/env python3
"""Fetch the FOMC meeting/statement calendar from federalreserve.gov and write
fomc_dates.csv (date, scheduled_or_not, source_url) + SHA-256.

Source pages (plain HTTP works, no BrowserOS neo needed):
  recent years  : https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm
  older years   : https://www.federalreserve.gov/monetarypolicy/fomchistorical<year>.htm

Date source of truth = the page's meeting labels
  ("June 27-28 Meeting", "May 9 Conference Call", "August 22 (notation vote)"),
NOT the statement hrefs: e.g. the June 27-28 2007 statement is linked as
/newsevents/press/monetary/20070618a.htm, so href dates are file names.
For 2021+ (recent page, no labels) we use the per-meeting statement href dates,
which are correctly dated in recent years, and mark "(notation vote)" days unscheduled.

Announcement day = last day of a meeting. Regular ("Meeting") blocks are scheduled;
conference calls / notation votes / emergency statements are unscheduled.
"""
import re, os, csv, json, hashlib, html, urllib.request

UA = {"User-Agent": "Mozilla/5.0 (research; FOMC-calendar-parse)"}
MONTHS = "January February March April May June July August September October November December".split()
MN = {m.lower(): i + 1 for i, m in enumerate(MONTHS)}
MPAT = r"(%s)" % "|".join(MONTHS)
YEARS = range(2004, 2027)
OUT = "fomc_dates.csv"
CACHE = "_cache"


def url_for(y):
    return ("https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm" if y >= 2021
            else "https://www.federalreserve.gov/monetarypolicy/fomchistorical%d.htm" % y)


def fetch(url):
    os.makedirs(CACHE, exist_ok=True)
    p = os.path.join(CACHE, re.sub(r"[^0-9A-Za-z]+", "_", url)[-80:] + ".html")
    if os.path.exists(p):
        return open(p, encoding="utf-8").read()
    h = urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60).read().decode("utf-8", "replace")
    open(p, "w", encoding="utf-8").write(h)
    return h


def plain(h):
    h = re.sub(r"<script.*?</script>", " ", h, flags=re.S | re.I)
    h = re.sub(r"<style.*?</style>", " ", h, flags=re.S | re.I)
    h = re.sub(r"<[^>]+>", " ", h)
    return re.sub(r"\s+", " ", html.unescape(h))


def ymd(y, mon, day):
    return "%04d-%02d-%02d" % (y, MN[mon.strip().lower()], int(day))


def main():
    rows, counts = [], {}
    for y in YEARS:
        url = url_for(y)
        h = fetch(url)
        t = plain(h)
        sched, unsched = set(), set()
        if y < 2021:
            for m in re.finditer(MPAT + r"\s+(\d{1,2})(?:\s*[-\u2013]\s*(?:" + MPAT + r"\s+)?(\d{1,2}))?\s+(Meeting|Conference Call|Notation Vote)", t):
                mon1, d1, mon2, d2, kind = m.group(1), m.group(2), m.group(3), m.group(4), m.group(5).lower()
                last_mon = mon2 or mon1
                day = d2 if d2 else d1
                (sched if kind == "meeting" else unsched).add(ymd(y, last_mon, day))
            # cross-month headers are abbreviated: "Jan/Feb 31-1 Meeting", "Oct/Nov 31-1 Meeting"
            AB = r"(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)"
            ABM = {a.lower(): i + 1 for i, a in enumerate(["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"])}
            for m in re.finditer(AB + r"/" + AB + r"\s+(\d{1,2})\s*[-\u2013]\s*(\d{1,2})\s+(Meeting|Conference Call|Notation Vote)", t):
                iso = "%04d-%02d-%02d" % (y, ABM[m.group(2).lower()], int(m.group(4)))
                (sched if m.group(5).lower() == "meeting" else unsched).add(iso)
            # statement href dates are file names (can be mis-dated, e.g. 2007-06-18 for the
            # June 28 meeting) but they do surface emergency announcements the labels omit
            for m in re.finditer(r"monetary/?(\d{8})([a-z])\.htm", h):
                d = m.group(1)
                if d[:4] == str(y):
                    unsched.add("%s-%s-%s" % (d[:4], d[4:6], d[6:]))
        else:
            notevote = set()
            for m in re.finditer(MPAT + r"\s+(\d{1,2})\s*\(notation vote\)", t):
                notevote.add(ymd(y, m.group(1), m.group(2)))
            for m in re.finditer(r"monetary/?(\d{8})([a-z])\.htm", h):
                d = m.group(1)
                if d[:4] == str(y):
                    iso = "%s-%s-%s" % (d[:4], d[4:6], d[6:])
                    (unsched if iso in notevote else sched).add(iso)
        unsched -= sched
        for d in sched:
            rows.append((d, "scheduled", url))
        for d in unsched:
            rows.append((d, "unscheduled", url))
        counts[y] = (len(sched), len(unsched))
    rows.sort()
    with open(OUT, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["date", "scheduled_or_not", "source_url"])
        w.writerows(rows)
    sha = hashlib.sha256(open(OUT, "rb").read()).hexdigest()
    print("wrote", OUT, "rows", len(rows), "sha256", sha)
    for y in YEARS:
        s, u = counts[y]
        flag = "" if s == 8 else "   <-- scheduled != 8"
        print("  %d  scheduled=%d  unscheduled=%d%s" % (y, s, u, flag))
    json.dump({"sha256": sha, "rows": len(rows), "counts": {str(k): v for k, v in counts.items()}},
              open("fomc_dates_meta.json", "w"), indent=1)


if __name__ == "__main__":
    main()
