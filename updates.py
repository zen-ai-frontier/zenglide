"""Asks GitHub once a day whether there is a newer Zenglide. Sends nothing but the question, and downloads nothing by itself."""
import http.client
import json
import re

VERSION = "1.1.1"
HOST,PATH = "api.github.com","/repos/zen-ai-frontier/zenglide/releases/latest"
PAGE = "https://github.com/zen-ai-frontier/zenglide/releases/latest"
DAY = 24*3600


def number(text):
    return tuple(int(x) for x in re.findall(r"\d+",str(text))[:3])


def newer():
    """The version people can get now when it is newer than this one, "" when there is none, or None when nobody answered."""
    conn = http.client.HTTPSConnection(HOST,timeout=10)
    try:
        conn.request("GET",PATH,headers={"User-Agent":"Zenglide","Accept":"application/vnd.github+json"})
        reply = conn.getresponse()
        got = json.loads(reply.read(500_000))
        if reply.status!=200 or got.get("draft") or got.get("prerelease"):
            return None
        there = str(got.get("tag_name") or "").lstrip("v")
        return there if re.fullmatch(r"\d+(?:\.\d+){0,2}",there) and number(there)>number(VERSION) else ""
    except (OSError,ValueError,AttributeError,http.client.HTTPException):
        return None
    finally:
        conn.close()
