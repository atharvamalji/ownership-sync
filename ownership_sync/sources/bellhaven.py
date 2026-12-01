"""Scraper for the Bellhaven website -> list[Location].

Collects community links from the home page *and* every directory page (the home page
advertises a community that the directory does not list), then reads each detail page.
"""
import re
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup

from ..models import Location

CITY_STATE_ZIP = re.compile(r"^(?P<city>.+?),\s*(?P<state>[A-Z]{2})\s+(?P<zip>\d{5})")


def _soup(session, url):
    r = session.get(url, timeout=30)
    r.raise_for_status()
    return BeautifulSoup(r.text, "html.parser")


def _community_links(soup, base):
    return {urljoin(base, a["href"]).split("#")[0] for a in soup.select('a[href^="/communities/"]')}


def _field(soup, label):
    for dt in soup.select("dl.detail dt"):
        if dt.get_text(strip=True).lower() == label.lower():
            return dt.find_next_sibling("dd")
    return None


def parse_detail(html: str, url: str = "") -> Location:
    soup = BeautifulSoup(html, "html.parser")
    addr = _field(soup, "Address")
    lines = [s.strip() for s in addr.get_text("\n").split("\n") if s.strip()]
    m = CITY_STATE_ZIP.match(lines[-1])
    if not m:
        raise ValueError(f"unparseable address {lines!r} at {url}")
    care = _field(soup, "Care Offerings")
    phone = _field(soup, "Phone")
    admin = _field(soup, "Administrator")
    return Location(
        name=soup.h1.get_text(strip=True),
        street=" ".join(lines[:-1]),
        city=m["city"], state=m["state"], zip=m["zip"],
        care=[b.get_text(strip=True) for b in care.select(".badge")] if care else [],
        phone=phone.get_text(strip=True) if phone else "",
        url=url,
        administrator=admin.get_text(strip=True) if admin else "",
    )


def scrape(operator) -> list:
    site = operator.SITE.rstrip("/")
    s = requests.Session()
    links = _community_links(_soup(s, site + "/"), site)
    page_url, seen = site + "/communities", set()
    while page_url and page_url not in seen:           # follow pagination until there is no "Next"
        seen.add(page_url)
        soup = _soup(s, page_url)
        links |= _community_links(soup, site)
        nxt = next((a for a in soup.select(".pager a") if "next" in a.get_text().lower()), None)
        page_url = urljoin(site, nxt["href"]) if nxt else None
    links.discard(site + "/communities")
    out = []
    for url in sorted(links):
        r = s.get(url, timeout=30)
        r.raise_for_status()
        out.append(parse_detail(r.text, url))
    return out
