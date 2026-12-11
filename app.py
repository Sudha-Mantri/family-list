#!/usr/bin/env python3
"""
Copyright:   © 2026 Magnata, Inc. All rights reserved.
File:        app.py
Author:      Sudha Mantri
Company:     Magnata, Inc.
Date:        2026-12-09
Version:     1.0
Description: LAYER 2: MIDDLE. A small web server (Python standard library only).
             It reads the browser's request, asks db.py to read or change data,
             and sends back a page from views.py. Every button press is a form
             POST, followed by a redirect back to the page you were on.

  python3 app.py                  run it, then open http://localhost:8000
  python3 app.py export > b.json  save a full backup
  python3 app.py import b.json    restore a backup into an empty database

  Settings (optional): PORT=8000  HOST=0.0.0.0  FAMILY_DB=data/family.db
                       FAMILY_PASSWORD=...  (everyone types it once per phone)
"""
import hashlib
import hmac
import json
import os
import re
import sys
import threading
import time as _time
from datetime import datetime, time, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlencode, urlparse

import db
import views

PORT = int(os.environ.get("PORT", "8000"))
HOST = os.environ.get("HOST", "0.0.0.0")
PASSWORD = os.environ.get("FAMILY_PASSWORD", "")
STATIC = views.STATIC
TYPES = {".css": "text/css; charset=utf-8", ".js": "text/javascript; charset=utf-8",
         ".svg": "image/svg+xml", ".png": "image/png",
         ".webmanifest": "application/manifest+json"}
YEAR = 60 * 60 * 24 * 365


class Req:
    def __init__(self, path, query, form, cookies):
        self.path, self.query, self.form, self.cookies = path, query, form, cookies
        me = cookies.get("me", "")
        self.me = int(me) if me.isdigit() else None
        self.dark = cookies.get("theme") == "dark"

    def q1(self, k, default=""):
        v = self.query.get(k)
        return v[0] if v else default

    def f1(self, k, default=""):
        v = self.form.get(k)
        return v[0] if v else default


class Redirect(Exception):
    def __init__(self, location, cookies=()):
        self.location, self.cookies = location, list(cookies)


def auth_token():
    return hmac.new(PASSWORD.encode(), b"family-list", hashlib.sha256).hexdigest()


def back_to(req, msg="", undo=(), err=""):
    """Go back to the page the button was on, with a message (and an Undo)."""
    url = views.safe_back(req.f1("back"))
    path, _, frag = url.partition("#")
    extra = {k: v for k, v in (("msg", msg), ("err", err), ("undo", ",".join(map(str, undo)))) if v}
    if extra:
        path += ("&" if "?" in path else "?") + urlencode(extra)
    return Redirect(path + ("#" + frag if frag else ""))


# ------------------------------------------------------------ actions (POST)

def act(conn, req, path):
    me = req.me
    if me and not conn.execute("SELECT 1 FROM people WHERE id=?", (me,)).fetchone():
        me = None

    if path == "/add":
        tags = [t for t in req.f1("tags").split(",") if t.strip()]
        need = req.f1("do") == "need"
        with db.tx(conn):
            item_id, evs = db.add_item(conn, req.f1("name"), tags, req.f1("person"), need, me,
                                       priority=req.f1("priority"), due=req.f1("due"),
                                       quantity=req.f1("quantity"))
            if req.f1("do") == "bought":     # bought something extra, not on the list
                if req.f1("quantity").strip():
                    conn.execute("UPDATE items SET quantity=? WHERE id=?",
                                 (db.clean(req.f1("quantity"), max_len=50), item_id))
                evs += db.done_item(conn, item_id, me)
        name = db.get_item(conn, item_id)["name"]
        if req.f1("do") == "bought":
            req.form["back"] = [views.safe_back(req.f1("back"), "/bought")]
            return back_to(req, f"{name}: bought ✓", evs)
        req.form["back"] = [f"/?v={'needed' if need else 'all'}#i{item_id}"]
        return back_to(req, f"{name}: needed ✓" if need else f"{name} added to the list", evs)

    if path == "/clearbought":
        with db.tx(conn):
            db.clear_bought(conn)
        return back_to(req, "Cleared the bought items")

    if path == "/undo":
        ids = [int(x) for x in req.f1("ids").split(",") if x.isdigit()]
        with db.tx(conn):
            db.undo(conn, ids)
        return back_to(req, "Undone ↩")

    if path == "/bulk":
        ids = [int(x) for x in req.form.get("item", []) if x.isdigit()]
        if not ids:
            return back_to(req, err="Tick some items first.")
        do = req.f1("do")
        if do in ("done", "cancel", "need"):      # Select mode: ✓ Done / ✕ Not needed / ＋ Add to Todo
            fn = {"done": db.done_item, "cancel": db.cancel_item, "need": db.need_item}[do]
            with db.tx(conn):
                evs = [e for i in ids for e in fn(conn, i, me)]
            word = {"done": "done ✓", "cancel": "not needed", "need": "added to Todo"}[do]
            req.form["back"] = [re.sub(r"[?&]sel=1", "", req.f1("back")) or "/"]
            return back_to(req, f"{len(ids)} items {word}", evs)
        if do == "star":
            with db.tx(conn):
                on = db.star_many(conn, ids)
            return back_to(req, f"{len(ids)} items {'★ favorites' if on else 'no longer favorites'}")
        if do == "hide":
            with db.tx(conn):
                for i in ids:
                    db.archive_item(conn, i, True)
            req.form["back"] = [re.sub(r"[?&]sel=1", "", req.f1("back")) or "/"]
            return back_to(req, f"{len(ids)} items hidden")
        # Items → Apply: the tag picker + Who · Qty · Priority · note. Empty = keep.
        types = [t["key"] for t in conn.execute("SELECT key FROM tag_types WHERE special=0")]
        listed = lambda k: [x for x in req.form.get(k, []) if x.strip()]
        with db.tx(conn):
            for i in ids:
                db.bulk_item(conn, i,
                             one={k: (listed("new_" + k) or listed("tag:" + k) or [""])[-1] for k in types if k not in db.TODO_KINDS},
                             add={k: [n for n in listed("tag:" + k) + listed("new_" + k) if n not in listed("had:" + k)]
                                  for k in types if k in db.TODO_KINDS},
                             drop={k: [n for n in listed("had:" + k) if n not in listed("tag:" + k)] for k in types if k in db.TODO_KINDS},
                             owner=req.f1("owner"), priority=req.f1("priority"),
                             quantity=req.f1("quantity"), notes=req.f1("notes"))
        return back_to(req, f"Changed {len(ids)} items")

    if path == "/favs/need":               # ★ Items tab: put every favorite on Todo
        with db.tx(conn):
            ids = [r["id"] for r in conn.execute(
                "SELECT id FROM items WHERE starred=1 AND archived=0 AND status<>'needed'")]
            evs = [e for i in ids for e in db.need_item(conn, i, me)]
        return back_to(req, f"Added {len(ids)} favorites to Todo ★", evs)

    m = re.fullmatch(r"/event/(\d+)/unbuy", path)
    if m:
        with db.tx(conn):
            evs = db.unbuy(conn, int(m.group(1)), me)
        return back_to(req, "Back in the cart ↩", evs)

    m = re.fullmatch(r"/item/(\d+)/([a-z]+)", path)
    if m:
        item_id, what = int(m.group(1)), m.group(2)
        name = db.get_item(conn, item_id)["name"]
        with db.tx(conn):
            if what == "need":
                evs = db.need_item(conn, item_id, me, req.f1("note"), req.f1("due") or None,
                                   req.f1("quantity"))
                return back_to(req, f"{name}: needed ✓" if evs else f"{name} was already needed", evs)
            if what == "done":
                return back_to(req, f"Got {name} ✓", db.done_item(conn, item_id, me))
            if what == "cancel":
                return back_to(req, f"{name}: not needed", db.cancel_item(conn, item_id, me))
            if what == "grab":
                if not me:
                    return back_to(req, err="Pick who you are first (Family tab).")
                return back_to(req, f"{name} is yours to do", db.assign_item(conn, item_id, me, me))
            if what == "save":
                evs = db.save_item(conn, item_id, req.f1("name"), req.f1("quantity"), req.f1("notes"),
                                   [x for k, v in req.form.items() if k.startswith("tag:") for x in v if x and x != "__new"],
                                   req.f1("assigned_to"), me,
                                   priority=req.f1("priority"), due=req.f1("due"),
                                   new_tags={k[4:]: v[0].split(",") for k, v in req.form.items()
                                             if k.startswith("new_")},
                                   organic=req.f1("organic") == "1",
                                   request_note=req.form["request_note"][0] if "request_note" in req.form else None)
                return back_to(req, "Saved ✓", evs)
            if what == "place":
                db.set_place(conn, item_id, {k[4:]: v[0] for k, v in req.form.items() if k.startswith("tag:")},
                             req.f1("old"), todo_only=req.f1("todo") == "1")
                return back_to(req, f"{name}: saved ✓")
            if what == "rename":
                return back_to(req, f"Renamed to {db.rename_item(conn, item_id, req.f1('name'))}")
            if what == "star":
                return back_to(req, f"{name}: ★ in Faves" if db.toggle_star(conn, item_id)
                               else f"{name}: removed from Faves")
            if what == "organic":
                return back_to(req, f"{name}: organic 🌿" if db.toggle_organic(conn, item_id)
                               else f"{name}: not organic")
            if what in ("archive", "unarchive"):
                db.archive_item(conn, item_id, what == "archive")
                return back_to(req, f"{name} hidden" if what == "archive" else f"{name} is back")
            if what == "delete":
                db.delete_item(conn, item_id)
                return back_to(req, f"{name} deleted")

    if path == "/tags/new":
        with db.tx(conn):
            db.tag_id(conn, req.f1("name"), req.f1("kind"))
        return back_to(req, "Tag added")
    if path == "/tagtypes/new":
        with db.tx(conn):
            db.add_tag_type(conn, req.f1("name"), req.f1("icon"))
        return back_to(req, "Tag type added")
    m = re.fullmatch(r"/tagtypes/([a-z0-9-]+)/delete", path)
    if m:
        with db.tx(conn):
            db.delete_tag_type(conn, m.group(1))
        return back_to(req, "Tag type removed; its tags moved to Category")
    m = re.fullmatch(r"/tags/(\d+)/([a-z]+)", path)
    if m:
        tid, what = int(m.group(1)), m.group(2)
        with db.tx(conn):
            if what == "rename":
                done = db.rename_tag(conn, tid, req.f1("name"))
                return back_to(req, "Tags merged" if done == "merged" else "Renamed")
            if what == "delete":
                db.delete_tag(conn, tid)
                return back_to(req, "Removed")
            if what == "kind":
                db.set_tag_kind(conn, tid, req.f1("kind"))
                return back_to(req, "Moved")
            if what == "needall":
                evs = db.need_all(conn, tid, me)
                return back_to(req, f"{len(evs)} item{'s' if len(evs) != 1 else ''} marked needed", evs)

    if path == "/theme":                  # 🌙 / ☀️ button: remember the theme on this phone
        r = back_to(req)
        r.cookies.append(f"theme={'light' if req.dark else 'dark'}; Path=/; Max-Age={YEAR}; SameSite=Lax")
        return r

    if path == "/people/new":
        with db.tx(conn):
            db.add_person(conn, req.f1("name"))
        return back_to(req, "Added")
    m = re.fullmatch(r"/people/(\d+)/([a-z]+)", path)
    if m:
        pid, what = int(m.group(1)), m.group(2)
        if what == "me":
            cookie = f"me={pid}; Path=/; Max-Age={YEAR}; SameSite=Lax"
            r = back_to(req, "Got it. This phone is yours now.")
            r.cookies.append(cookie)
            return r
        with db.tx(conn):
            if what == "rename":
                db.rename_person(conn, pid, req.f1("name"))
                return back_to(req, "Renamed")
            if what == "color":
                db.recolor_person(conn, pid, req.f1("color"))
                return back_to(req, "Color changed")
            if what == "delete":
                db.delete_person(conn, pid)
                return back_to(req, "Removed")
    return None


# ------------------------------------------------------------ pages (GET)

def show(conn, req, path):
    data = db.load(conn)
    if path == "/":
        return views.home(req, data)
    if path == "/tags":
        return views.tags_page(req, data)
    if path == "/people":
        return views.people_page(req, data)
    if path == "/bought":
        return views.bought_page(req, data, db.bought_log(conn))
    m = re.fullmatch(r"/item/(\d+)", path)
    if m:
        item = next((i for i in data["items"] if i["id"] == int(m.group(1))), None)
        if item:
            return views.item_page(req, data, item, db.history(conn, item["id"]))
        raise Redirect("/?err=" + "That+item+no+longer+exists.")
    m = re.fullmatch(r"/item/(\d+)/quick", path)
    if m:
        item = next((i for i in data["items"] if i["id"] == int(m.group(1))), None)
        if item:
            return views.quick_panel(req, data, item)
    m = re.fullmatch(r"/shop/(\d+)", path)
    if m:
        tid = int(m.group(1))
        midnight = datetime.combine(datetime.now().date(), time()).astimezone().astimezone(timezone.utc)
        html = views.shop(req, data, tid, db.done_since(conn, tid, midnight.strftime("%Y-%m-%dT%H:%M:%SZ")))
        if html:
            return html
    return None


# ------------------------------------------------------------ HTTP plumbing
# One function, handle(), turns a request into (status, headers, body).
# Two thin adapters call it: Handler (python3 app.py, on your Mac) and
# application (WSGI, used by PythonAnywhere and similar hosts).

def page_response(status, body, ctype="text/html; charset=utf-8", headers=()):
    data = body.encode() if isinstance(body, str) else body
    cache = "no-cache" if ctype.startswith(("text/css", "text/javascript", "image")) else "no-store"
    return status, [("Content-Type", ctype), ("Content-Length", str(len(data))),
                    ("Cache-Control", cache), *headers], data


def squeeze(headers, data, accept=""):
    """Speed: gzip pages/CSS/JS when the browser accepts it (the Items page shrinks ~10x)."""
    ctype = dict(headers).get("Content-Type", "")
    if "gzip" not in (accept or "") or len(data) < 1400 or not ctype.startswith(("text/", "application/json")):
        return headers, data
    import gzip
    data = gzip.compress(data, 6)
    headers = [(k, str(len(data)) if k == "Content-Length" else v) for k, v in headers]
    return headers + [("Content-Encoding", "gzip"), ("Vary", "Accept-Encoding")], data


def redirect_response(location, cookies=()):
    return 303, [("Location", location), ("Content-Length", "0"), *[("Set-Cookie", c) for c in cookies]], b""


def static_response(name):
    full = os.path.normpath(os.path.join(STATIC, name))
    if not full.startswith(STATIC + os.sep) or not os.path.isfile(full):
        return page_response(404, "Not found", "text/plain")
    with open(full, "rb") as f:
        status, headers, data = page_response(200, f.read(), TYPES.get(os.path.splitext(full)[1], "application/octet-stream"))
    # links carry ?v=<file time>, so a changed file gets a new URL: safe to cache for a day
    return status, [(k, "public, max-age=86400" if k == "Cache-Control" else v) for k, v in headers], data


def parse_cookies(header):
    out = {}
    for part in (header or "").split(";"):
        k, _, v = part.strip().partition("=")
        out[k] = v
    return out


def handle(method, raw_path, cookie_header="", body=b"", log=print):
    """THE request handler: (method, path?query, cookies, body) -> (status, headers, body bytes)."""
    url = urlparse(raw_path)
    path = url.path.rstrip("/") or "/"
    if method == "GET" and path.startswith("/static/"):
        return static_response(path[len("/static/"):])
    cookies = parse_cookies(cookie_header)
    if len(body) > 100_000:
        return page_response(413, "Too large", "text/plain")
    form = parse_qs(body.decode("utf-8", "replace"), keep_blank_values=True) if method == "POST" else {}

    if PASSWORD and not hmac.compare_digest(cookies.get("fl", ""), auth_token()):
        if method == "POST" and path == "/login":
            if hmac.compare_digest(form.get("password", [""])[0], PASSWORD):
                return redirect_response("/", [f"fl={auth_token()}; Path=/; HttpOnly; SameSite=Lax; Max-Age={YEAR}"])
            return page_response(401, views.login_page("Wrong password."))
        if method == "GET" and path == "/":
            return page_response(200, views.login_page())
        return redirect_response("/")

    req = Req(path, parse_qs(url.query), form, cookies)
    conn = db.connect()      # a fresh connection per request, closed after (a kept-open one locked the database)
    try:
        if method == "GET" and path == "/version":
            return page_response(200, str(db.version(conn)), "text/plain")
        if method == "GET" and path == "/export.json":
            return page_response(200, json.dumps(db.export_all(conn), indent=1), "application/json",
                                 [("Content-Disposition", 'attachment; filename="family-list-backup.json"')])
        if method == "POST":
            result = act(conn, req, path)
            if result is None:
                return page_response(404, "Not found", "text/plain")
            return redirect_response(result.location, result.cookies)
        html = cached_page(conn, req, raw_path, cookies, lambda: show(conn, req, path))
        return redirect_response("/") if html is None else page_response(200, html)
    except Redirect as r:
        return redirect_response(r.location, r.cookies)
    except db.UserError as e:
        r = back_to(req, err=str(e)) if method == "POST" else Redirect("/?" + urlencode({"err": str(e)}))
        return redirect_response(r.location)
    except Exception as e:  # noqa: BLE001
        log(f"error on {method} {path}: {e!r}")
        return page_response(500, "Something went wrong. Go back and try again.", "text/plain")
    finally:
        conn.close()


class Handler(BaseHTTPRequestHandler):
    """Adapter 1: the built-in server (python3 app.py)."""
    server_version = "FamilyList/1.0"

    def log_message(self, fmt, *args):
        if not os.environ.get("QUIET"):
            super().log_message(fmt, *args)

    def run(self, method):
        n = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(n) if 0 < n <= 100_000 else (b"x" * 100_001 if n else b"")
        status, headers, data = handle(method, self.path, self.headers.get("Cookie"), body,
                                       lambda m: self.log_error("%s", m))
        headers, data = squeeze(headers, data, self.headers.get("Accept-Encoding", ""))
        self.send_response(status)
        for k, v in headers:
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        self.run("GET")

    def do_POST(self):
        self.run("POST")


_ready = False
_lock = threading.Lock()
_conn = None


_pages = {}   # built pages, reused until anything changes (the website's computer is slow)


def cached_page(conn, req, raw_path, cookies, build):
    """Same page, same person, same theme, nothing changed (version), under 2 minutes old → reuse it."""
    v = db.version(conn)
    key = (raw_path, cookies.get("me", ""), cookies.get("theme", ""))
    hit = _pages.get(key)
    now = _time.time()
    if hit and hit[0] == v and now - hit[1] < 120:
        return hit[2]
    html = build()
    if html is not None:
        if len(_pages) > 300 or any(p[0] != v for p in _pages.values()):
            _pages.clear()
        _pages[key] = (v, now, html)
    return html


def shared_conn():
    global _conn
    if _conn is None:
        _conn = db.connect()
    return _conn


def application(environ, start_response):
    """Adapter 2: WSGI (PythonAnywhere). Point the host's WSGI file at this."""
    global _ready
    if not _ready:
        db.init()
        _ready = True
    method = environ.get("REQUEST_METHOD", "GET")
    raw = environ.get("PATH_INFO", "/") + ("?" + environ["QUERY_STRING"] if environ.get("QUERY_STRING") else "")
    n = int(environ.get("CONTENT_LENGTH") or 0)
    body = environ["wsgi.input"].read(n) if 0 < n <= 100_000 else (b"x" * 100_001 if n else b"")
    t0 = _time.perf_counter()
    status, headers, data = handle(method, raw, environ.get("HTTP_COOKIE", ""), body,
                                   lambda m: print(m, file=environ.get("wsgi.errors", sys.stderr)))
    ms = (_time.perf_counter() - t0) * 1000
    headers = list(headers) + [("Server-Timing", f"app;dur={ms:.1f}")]   # how long OUR code took
    if ms > 300:
        print(f"slow {method} {raw}: {ms:.0f} ms", file=environ.get("wsgi.errors", sys.stderr))
    headers, data = squeeze(headers, data, environ.get("HTTP_ACCEPT_ENCODING", ""))
    reasons = {200: "OK", 303: "See Other", 401: "Unauthorized", 404: "Not Found", 413: "Too Large", 500: "Error"}
    start_response(f"{status} {reasons.get(status, '')}", headers)
    return [data]


def main():
    db.init()
    cmd = sys.argv[1] if len(sys.argv) > 1 else "serve"
    if cmd == "export":
        json.dump(db.export_all(db.connect()), sys.stdout, indent=1)
        print()
        return
    if cmd == "import":
        with open(sys.argv[2]) as f:
            db.import_all(db.connect(), json.load(f))
        print("Imported.")
        return
    server = ThreadingHTTPServer((HOST, PORT), Handler)
    print(f"Family List: open http://localhost:{PORT}   (data: {db.DB_PATH})")
    if not PASSWORD:
        print("  Tip: set FAMILY_PASSWORD=... before putting this on the internet.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")


if __name__ == "__main__":
    main()
