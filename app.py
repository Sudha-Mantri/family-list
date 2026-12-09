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
        name = db.get_item(conn, item_id)["name"]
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
        remove = int(req.f1("remove")) if req.f1("remove").isdigit() else None
        with db.tx(conn):
            db.bulk_tags(conn, ids, remove, req.f1("add"))
        return back_to(req, f"Changed tags on {len(ids)} items")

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
                return back_to(req, f"{name} is yours to get", db.assign_item(conn, item_id, me, me))
            if what == "save":
                evs = db.save_item(conn, item_id, req.f1("name"), req.f1("quantity"), req.f1("notes"),
                                   req.form.get("tag", []), req.f1("assigned_to"), me,
                                   priority=req.f1("priority"), due=req.f1("due"),
                                   new_shops=req.f1("new_shops").split(","),
                                   new_cats=req.f1("new_cats").split(","),
                                   new_projects=req.f1("new_projects").split(","))
                return back_to(req, "Saved ✓", evs)
            if what in ("archive", "unarchive"):
                db.archive_item(conn, item_id, what == "archive")
                return back_to(req, f"{name} archived" if what == "archive" else f"{name} is back")
            if what == "delete":
                db.delete_item(conn, item_id)
                return back_to(req, f"{name} deleted")

    if path == "/tags/new":
        with db.tx(conn):
            db.tag_id(conn, req.f1("name"), req.f1("kind"))
        return back_to(req, f'{req.f1("kind").capitalize() or "Category"} added')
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
                return back_to(req, f'Moved to {req.f1("kind").capitalize()}s')
            if what == "needall":
                evs = db.need_all(conn, tid, me)
                return back_to(req, f"{len(evs)} item{'s' if len(evs) != 1 else ''} marked needed", evs)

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
    m = re.fullmatch(r"/item/(\d+)", path)
    if m:
        item = next((i for i in data["items"] if i["id"] == int(m.group(1))), None)
        if item:
            return views.item_page(req, data, item, db.history(conn, item["id"]))
        raise Redirect("/?err=" + "That+item+no+longer+exists.")
    m = re.fullmatch(r"/shop/(\d+)", path)
    if m:
        tid = int(m.group(1))
        midnight = datetime.combine(datetime.now().date(), time()).astimezone().astimezone(timezone.utc)
        html = views.shop(req, data, tid, db.done_since(conn, tid, midnight.strftime("%Y-%m-%dT%H:%M:%SZ")))
        if html:
            return html
    return None


# ------------------------------------------------------------ HTTP plumbing

class Handler(BaseHTTPRequestHandler):
    server_version = "FamilyList/1.0"

    def log_message(self, fmt, *args):
        if not os.environ.get("QUIET"):
            super().log_message(fmt, *args)

    def send(self, status, body, ctype="text/html; charset=utf-8", headers=()):
        data = body.encode() if isinstance(body, str) else body
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store" if not ctype.startswith(("text/css", "image")) else "no-cache")
        for k, v in headers:
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(data)

    def redirect(self, location, cookies=()):
        self.send_response(303)
        self.send_header("Location", location)
        for c in cookies:
            self.send_header("Set-Cookie", c)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def cookies(self):
        out = {}
        for part in (self.headers.get("Cookie") or "").split(";"):
            k, _, v = part.strip().partition("=")
            out[k] = v
        return out

    def do_GET(self):
        self.handle_any("GET")

    def do_POST(self):
        self.handle_any("POST")

    def handle_any(self, method):
        url = urlparse(self.path)
        path = url.path.rstrip("/") or "/"
        if method == "GET" and path.startswith("/static/"):
            return self.static(path[len("/static/"):])
        cookies = self.cookies()

        form = {}
        if method == "POST":
            n = int(self.headers.get("Content-Length") or 0)
            if n > 100_000:
                return self.send(413, "Too large")
            form = parse_qs(self.rfile.read(n).decode("utf-8", "replace"), keep_blank_values=True)

        if PASSWORD and not hmac.compare_digest(cookies.get("fl", ""), auth_token()):
            if method == "POST" and path == "/login":
                if hmac.compare_digest(form.get("password", [""])[0], PASSWORD):
                    return self.redirect("/", [f"fl={auth_token()}; Path=/; HttpOnly; SameSite=Lax; Max-Age={YEAR}"])
                return self.send(401, views.login_page("Wrong password."))
            if method == "GET" and path == "/":
                return self.send(200, views.login_page())
            return self.redirect("/")

        req = Req(path, parse_qs(url.query), form, cookies)
        conn = db.connect()
        try:
            if method == "GET" and path == "/version":
                return self.send(200, str(db.version(conn)), "text/plain")
            if method == "GET" and path == "/export.json":
                return self.send(200, json.dumps(db.export_all(conn), indent=1), "application/json",
                                 [("Content-Disposition", 'attachment; filename="family-list-backup.json"')])
            if method == "POST":
                result = act(conn, req, path)
                if result is None:
                    return self.send(404, "Not found")
                return self.redirect(result.location, result.cookies)
            html = show(conn, req, path)
            if html is None:
                return self.redirect("/")
            return self.send(200, html)
        except Redirect as r:
            return self.redirect(r.location, r.cookies)
        except db.UserError as e:
            r = back_to(req, err=str(e)) if method == "POST" else Redirect("/?" + urlencode({"err": str(e)}))
            return self.redirect(r.location)
        except Exception as e:  # noqa: BLE001
            self.log_error("error on %s %s: %r", method, path, e)
            return self.send(500, "Something went wrong. Go back and try again.", "text/plain")
        finally:
            conn.close()

    def static(self, name):
        full = os.path.normpath(os.path.join(STATIC, name))
        if not full.startswith(STATIC + os.sep) or not os.path.isfile(full):
            return self.send(404, "Not found", "text/plain")
        with open(full, "rb") as f:
            self.send(200, f.read(), TYPES.get(os.path.splitext(full)[1], "application/octet-stream"))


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
