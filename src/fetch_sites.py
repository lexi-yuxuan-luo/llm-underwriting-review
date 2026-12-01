"""Download public merchant web pages and turn them into plain text.

Input:  sites.csv (site_id, url, ...): one homepage per merchant.
Output: data/raw_sites/<site_id>.txt   plain text of up to 5 pages (NOT committed)
        data/fetch_log.csv             one row per site: status, pages, characters (committed)

How it works:
- Fetch the homepage, then follow up to 4 links on the same site, one per
  topic in priority order: shipping, returns/refunds, terms, FAQ, cancellation,
  about. These are the pages where the facts we need usually live.
- Respect robots.txt and wait between requests.
- Sites that render their content with JavaScript return little text to a
  plain HTTP request. They are logged as failures, not fixed by hand, so the
  reported accuracy reflects what an automated pipeline would really see.
"""

import csv
import sys
import time
from datetime import date
from pathlib import Path
from urllib import robotparser
from urllib.parse import urljoin, urlparse

import requests
from bs4 import BeautifulSoup

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import config  # noqa: E402

USER_AGENT = ("Mozilla/5.0 (compatible; llm-underwriting-review/0.1; "
              "research project; +https://github.com/lexi-yuxuan-luo)")
MAX_EXTRA_PAGES = 4
MAX_CHARS_PER_PAGE = 8_000
MIN_CHARS = 500          # less text than this counts as a failed fetch
DELAY_SECONDS = 3


def page_text(html: bytes) -> str:
    # Pass raw bytes so BeautifulSoup reads the charset from the page itself;
    # guessing it from HTTP headers garbled characters such as dashes.
    soup = BeautifulSoup(html, "html.parser")
    for tag in soup(["script", "style", "noscript", "svg", "iframe"]):
        tag.decompose()
    lines = (line.strip() for line in soup.get_text("\n").splitlines())
    return "\n".join(line for line in lines if line)[:MAX_CHARS_PER_PAGE]


# Link topics in priority order: one page per topic, most useful topics first.
TOPICS = (("shipping", "delivery", "dispatch"), ("return", "refund"),
          ("terms", "conditions"), ("faq", "help"), ("cancel", "booking"), ("about",))


def candidate_links(html: bytes, base_url: str) -> list[str]:
    soup = BeautifulSoup(html, "html.parser")
    host = urlparse(base_url).netloc
    links = []
    for a in soup.find_all("a", href=True):
        url = urljoin(base_url, a["href"]).split("#")[0]
        if urlparse(url).netloc == host and url.rstrip("/") != base_url.rstrip("/"):
            links.append((url, (a.get_text(" ", strip=True) + " " + url).lower()))
    chosen = []
    for words in TOPICS:
        for url, label in links:
            if url not in chosen and any(w in label for w in words):
                chosen.append(url)
                break
        if len(chosen) == MAX_EXTRA_PAGES:
            break
    return chosen


def fetch_site(site_id: str, url: str) -> dict:
    session = requests.Session()
    session.headers["User-Agent"] = USER_AGENT
    robots = robotparser.RobotFileParser(urljoin(url, "/robots.txt"))
    try:
        robots.read()
    except Exception:
        robots = None  # robots.txt unreachable: proceed, as browsers would

    def allowed(u):
        return robots is None or robots.can_fetch(USER_AGENT, u)

    if not allowed(url):
        return {"status": "blocked_by_robots", "pages": 0, "chars": 0, "page_urls": ""}
    try:
        home = session.get(url, timeout=20)
    except requests.RequestException as e:
        return {"status": f"error:{type(e).__name__}", "pages": 0, "chars": 0, "page_urls": ""}
    if home.status_code != 200:
        return {"status": f"http_{home.status_code}", "pages": 0, "chars": 0, "page_urls": ""}

    def add(u, content):
        t = page_text(content)
        parts.append(f"=== PAGE: {u} ===\n{t}")
        pages.append(u + (" [truncated]" if len(t) >= MAX_CHARS_PER_PAGE else ""))

    parts, pages = [], []
    add(url, home.content)
    for link in candidate_links(home.content, url):
        if not allowed(link):
            continue
        time.sleep(DELAY_SECONDS)
        try:
            r = session.get(link, timeout=20)
        except requests.RequestException:
            continue
        if r.status_code == 200 and "html" in r.headers.get("content-type", ""):
            add(link, r.content)

    text = "\n\n".join(parts)
    out = config.RAW_SITES_DIR / f"{site_id}.txt"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text, encoding="utf-8")
    status = "ok" if len(text) >= MIN_CHARS else "too_little_text"
    return {"status": status, "pages": len(parts), "chars": len(text), "page_urls": " | ".join(pages)}


def main():
    with open(config.SITES_FILE, newline="", encoding="utf-8") as f:
        sites = list(csv.DictReader(f))
    rows = []
    for s in sites:
        result = fetch_site(s["site_id"], s["url"])
        print(f"{s['site_id']}: {result}")
        rows.append({"site_id": s["site_id"], "category_guess": s.get("category_guess", ""),
                     "fetched_on": date.today().isoformat(), **result})
        time.sleep(DELAY_SECONDS)
    with open(config.FETCH_LOG, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=rows[0].keys())
        w.writeheader()
        w.writerows(rows)


if __name__ == "__main__":
    main()
