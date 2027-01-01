#!/usr/bin/env python3
"""Refresh only the latest-public-article anchors from each publication's RSS."""
from datetime import timezone, datetime
from email.utils import parsedate_to_datetime
from html import escape
from pathlib import Path
from urllib.parse import urlparse
from urllib.request import Request, urlopen
import re
import sys
import xml.etree.ElementTree as ET

SOURCES = {
    "prism": ("https://www.themanagersprism.com/feed",
              {"themanagersprism.com", "www.themanagersprism.com", "themanagersprism.substack.com"},
              "The Manager’s Prism"),
    "radar": ("https://postsalesradar.substack.com/feed",
              {"postsalesradar.substack.com"},
              "Post-Sales Radar"),
}
MAX_FEED_SIZE = 4 * 1024 * 1024

def valid_url(url, hosts, article=False):
    p = urlparse(url)
    return p.scheme == "https" and p.hostname in hosts and not p.username and not p.password and (not article or p.path.startswith("/p/"))

def latest(feed, hosts, expected_title):
    with urlopen(Request(feed, headers={"User-Agent":"RohitMenonPortfolio/1.0 (public RSS refresh)","Accept":"application/rss+xml, application/xml, text/xml"}), timeout=25) as response:
        if not valid_url(response.geturl(), hosts):
            raise ValueError("Unexpected feed redirect")
        raw = response.read(MAX_FEED_SIZE + 1)
    if len(raw) > MAX_FEED_SIZE:
        raise ValueError("Feed exceeds maximum size")
    channel = ET.fromstring(raw).find("channel")
    if channel is None:
        raise ValueError("RSS channel not found")
    title = (channel.findtext("title") or "").strip().replace("'", "’")
    if title != expected_title:
        raise ValueError("Unexpected publication title")
    items = []
    for item in channel.findall("item"):
        url=(item.findtext("link") or "").strip()
        name=(item.findtext("title") or "").strip()
        if not name or len(name)>300 or not valid_url(url, hosts, article=True):
            continue
        try:
            dt=parsedate_to_datetime(item.findtext("pubDate") or "").astimezone(timezone.utc)
        except (ValueError,TypeError,OverflowError):
            dt=datetime.min.replace(tzinfo=timezone.utc)
        items.append((dt,name,url))
    if not items:
        raise ValueError("No valid public article")
    _, name, url=max(items,key=lambda x:x[0])
    return name, url

def main():
    index=Path(__file__).resolve().parents[1]/"index.html"
    original=index.read_text(encoding="utf-8")
    page=original
    good=0
    for key,(feed,hosts,title) in SOURCES.items():
        pattern=rf'<a data-latest="{key}" href="[^"]+">[^<]+</a>'
        if len(re.findall(pattern,page)) != 1:
            raise RuntimeError(f"Expected exactly one latest anchor for {key}")
        try:
            name,url=latest(feed,hosts,title)
        except Exception as error:
            print(f"{key}: RSS unavailable ({type(error).__name__}); keeping last saved article",file=sys.stderr)
            continue
        good+=1
        replacement=f'<a data-latest="{key}" href="{escape(url, quote=True)}">{escape(name)}</a>'
        page=re.sub(pattern,lambda _:replacement,page,count=1)
        print(f"{key}: {name} — {url}")
    if page != original:
        index.write_text(page,encoding="utf-8")
    else:
        print("No article updates.")
    if not good:
        print("All feeds unavailable; existing references preserved.",file=sys.stderr)

if __name__=="__main__":
    main()
