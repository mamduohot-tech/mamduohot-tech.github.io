# -*- coding: utf-8 -*-
"""Tells Bing (and other IndexNow engines) about every URL in sitemap.xml.

Runs in GitHub Actions after the guide pages are rebuilt. Never fails the job.
The key file <KEY>.txt sits in the repo root; do not delete it.
"""
import json
import re
import urllib.request

KEY = "e4e611b9c78eb2c58eb8378df7e09351"
HOST = "mamduohot-tech.github.io"

try:
    with open("sitemap.xml", encoding="utf-8") as f:
        urls = re.findall(r"<loc>(.*?)</loc>", f.read())
    body = json.dumps({"host": HOST, "key": KEY,
                       "keyLocation": f"https://{HOST}/{KEY}.txt",
                       "urlList": urls}).encode("utf-8")
    req = urllib.request.Request("https://api.indexnow.org/indexnow", data=body,
                                 headers={"Content-Type": "application/json; charset=utf-8"})
    with urllib.request.urlopen(req, timeout=30) as r:
        print(f"IndexNow: {r.status} for {len(urls)} URLs")
except Exception as e:  # noqa: BLE001
    print(f"IndexNow skipped: {e}")
