"""
Copyright:   © 2026 Magnata, Inc. All rights reserved.
File:        views.py
Author:      Sudha Mantri
Company:     Magnata, Inc.
Date:        2026-12-09
Version:     1.1
Description: LAYER 3: GUI. Builds plain HTML5 pages; the look is in
             static/styles.css. No JavaScript is needed: every button is a
             normal link or form.

             Part A holds the BUILDING BLOCKS (page frame, buttons, the
             "Are you sure?" box, input boxes, chips, rows). Part B holds the
             PAGES, which are built only from those blocks. To change how
             something looks or works everywhere, change its block once.

             One tap: ＋ puts an item in the cart, the circle marks it bought
             (it stays crossed out under "Bought" for 24 hours, with ↩ Undo).
             Items with a finish-by date pop to the top as the date nears.
"""
import json
import os
import re
from datetime import datetime, timezone
from html import escape
from urllib.parse import urlencode

STATIC = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static")


# =====================================================================
# PART A: BUILDING BLOCKS
# =====================================================================

# ---- text, links, dates ----------------------------------------------

TODO_KINDS = ("project", "event")

# ---- row marks: ONE drawn set, same size + line weight everywhere (＋ ✓ ✕) ----
def _ico(path):
    return (f'<svg class="mk" viewBox="0 0 24 24" width="26" height="26" fill="none" stroke="currentColor" '
            f'stroke-width="3" stroke-linecap="round" stroke-linejoin="round">{path}</svg>')
I_PLUS, I_CHECK, I_X = _ico('<path d="M12 4v16M4 12h16"/>'), _ico('<path d="M4 12.5l5 5L20 6.5"/>'), _ico('<path d="M6 6l12 12M18 6L6 18"/>')
_EYE = '<path d="M2 12s3.6-7 10-7 10 7 10 7-3.6 7-10 7S2 12 2 12z"/><circle cx="12" cy="12" r="3"/>'
I_EYE = _ico(_EYE).replace('class="mk"', 'class="eye"').replace('stroke-width="3"', 'stroke-width="2"')
I_EYE_OFF = _ico(_EYE + '<path d="M3 3l18 18"/>').replace('class="mk"', 'class="eye"').replace('stroke-width="3"', 'stroke-width="2"')



def h(s):
    return escape(str(s if s is not None else ""), quote=True)


def hidden(name, value):
    return f'<input type="hidden" name="{h(name)}" value="{h(value)}">'


def link(req, path=None, **changes):
    """Same page, same filters, with some changes (None removes a setting)."""
    q = {k: list(v) for k, v in req.query.items() if k not in ("ask", "msg", "undo", "err")}
    for k, v in changes.items():
        if v is None or v == []:
            q.pop(k, None)
        else:
            q[k] = [str(x) for x in v] if isinstance(v, (list, set, tuple)) else [str(v)]
    qs = urlencode([(k, x) for k, vs in q.items() for x in vs])
    return (path or req.path) + ("?" + qs if qs else "")


def ask_link(url, kind, oid, anchor=""):
    """Link that opens the 'Are you sure?' box for (kind, id)."""
    url, _, _ = url.partition("#")
    return f'{url}{"&" if "?" in url else "?"}ask={kind}:{oid}' + (f"#{anchor}" if anchor else "")


def parse_ask(req):
    m = re.fullmatch(r"([a-z]+):(\d+)", req.q1("ask"))
    return (m.group(1), int(m.group(2))) if m else (None, None)


def safe_back(s, default="/"):
    return s if s and s.startswith("/") and not s.startswith("//") else default


def pname(data, pid, fallback="someone"):
    p = data["person"].get(pid)
    return p["name"] if p else fallback


def plural(n, word):
    return f"{n} {word}{'' if n == 1 else 's'}"


def local(iso):
    return datetime.strptime(iso, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc).astimezone()


def day(d):
    return f"{d:%a} {d.day} {d:%b}" + (f" {d.year}" if d.year != datetime.now().year else "")


def clock(d):
    return f"{d.hour % 12 or 12}:{d:%M} {'am' if d.hour < 12 else 'pm'}"


def days_ago(iso):
    return (datetime.now().astimezone().date() - local(iso).date()).days


def when(iso):
    """'today 9:14 am', 'yesterday 6:02 pm', 'Mon 8 Dec'."""
    n, d = days_ago(iso), local(iso)
    return f"today {clock(d)}" if n == 0 else f"yesterday {clock(d)}" if n == 1 else day(d)


def ago(iso):
    n = days_ago(iso)
    return "today" if n <= 0 else "yesterday" if n == 1 else f"{n} days ago" if n < 60 else f"{n // 30} months ago"


def due_text(s):
    try:
        return day(datetime.strptime(s, "%Y-%m-%d"))
    except (TypeError, ValueError):
        return ""


def days_left(it):
    """Days until the item's finish-by date (negative = late), or None."""
    try:
        return (datetime.strptime(it["due"], "%Y-%m-%d").date() - datetime.now().astimezone().date()).days
    except (TypeError, ValueError):
        return None


SOON = 3   # days: due within 3 days = 🟡, due today or late = 🔴 (all by itself, from the date)


def level(it):
    """Effective priority of a Todo entry: 1 = 🔴 urgent, 2 = 🟡 soon, 0 = normal.
    The more urgent of: what you set by hand, and what the finish-by date says."""
    manual = it.get("priority") if it.get("priority") in (1, 2) else 0
    d = days_left(it) if it["status"] == "needed" else None
    auto = 1 if d is not None and d <= 0 else 2 if d is not None and d <= SOON else 0
    return min([x for x in (manual, auto) if x] or [0])


def urgency(it):
    """Sort key: 🔴, 🟡, normal; then by date, then by name."""
    return ({1: 0, 2: 1}.get(level(it), 2), it["due"] or "9999", it["name"].lower())


def due_badge(it):
    d = days_left(it)
    if d is None:
        return ""
    due = datetime.strptime(it["due"], "%Y-%m-%d")
    text = f"{due.day} {due:%b}" + (f" {due.year}" if due.year != datetime.now().year else "")  # e.g. 16 Dec
    # (color says how close it is: orange = within 2 days, red = late)
    cls = "over" if d <= 0 else "soon" if d <= SOON else ""
    return f'<b class="needby {cls}" title="Needed by">{h(text)}</b>'


def pri_badge(it):
    p = level(it) if it["status"] == "needed" else 0
    return (f' <span class="pri p{p}" title="{"Urgent" if p == 1 else "Soon"}">{"!" if p == 1 else "•"}</span>'
            if p else "")


# ---- page frame ------------------------------------------------------

def asset_v(name="styles.css"):
    try:
        return int(os.path.getmtime(os.path.join(STATIC, name)))
    except OSError:
        return 0


def frame(title, body, right="", sub="", version=0, tabbar="", dark=False):
    """The whole HTML document. Every page goes through here."""
    return f"""<!DOCTYPE html>
<html lang="en"{' class="dark"' if dark else ""}>
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover,interactive-widget=resizes-content">
<title>Roly-Poly</title>
<link rel="stylesheet" href="/static/styles.css?v={asset_v()}">
<link rel="stylesheet" href="/static/dark.css?v={asset_v("dark.css")}">
<link rel="manifest" href="/static/manifest.webmanifest">
<link rel="icon" href="/static/icon.svg">
<link rel="apple-touch-icon" href="/static/icon-180.png">
<meta name="theme-color" content="{"#1C1C1E" if dark else "#1F5A3D"}">
<meta name="apple-mobile-web-app-capable" content="yes">
</head>
<body data-version="{version}">
<div class="app">
<main>
  <header class="hero">
    <a class="logo" href="/" aria-label="Roly-Poly home"><svg viewBox="0 0 32 32" width="38" height="38"><g><circle cx="16" cy="11" r="7.5" fill="#FFD000"/><circle cx="11" cy="19.5" r="7.5" fill="#FF5A1F"/><circle cx="21" cy="19.5" r="7.5" fill="#6FE0FF"/></g></svg></a>
    <div><h1>Roly-Poly</h1>{f'<div class="sub">{h(sub)}</div>' if sub else ""}</div>
    {right}
  </header>
  {body}
  {tabbar}
</main>
</div>
<script src="/static/tiny.js?v={asset_v("tiny.js")}" defer></script>
</body>
</html>"""


def note(text, kind="", extra="", fade=False):
    return f'<div class="note {kind}"{" data-fade" if fade else ""}><span>{text}</span>{extra}</div>'


def banner(req):
    """The '✓ Done / Undo' or error message after a button press."""
    if req.q1("err"):
        return note(h(req.q1("err")), "err")
    if req.q1("msg"):
        undo = button_form("/undo", link(req), "Undo", "btn ghost mini", hidden("ids", req.q1("undo"))) \
            if req.q1("undo") else ""
        return note(h(req.q1("msg")), "ok", undo, fade=True)
    return ""


def bought_today(data):
    return sum(1 for i in data["items"] if i["last_done_at"] and days_ago(i["last_done_at"]) == 0)


# Tab icons: one matching set of line drawings (they take the text color, so they
# turn green on white / orange on black when the tab is picked).
def svg_icon(paths):
    return ('<svg viewBox="0 0 24 24" width="24" height="24" fill="none" stroke="currentColor" '
            f'stroke-width="2" stroke-linecap="round" stroke-linejoin="round">{paths}</svg>')


TAB_ICONS = {
    "needed": svg_icon('<path d="M10 6h10M10 12h10M10 18h10"/><path d="M3.5 6l1.5 1.5L7.5 5M3.5 12l1.5 1.5 2.5-2.5"/>'
                       '<circle cx="5" cy="18" r="1.3"/>'),
    "bought": svg_icon('<circle cx="12" cy="12" r="9"/><path d="M8 12.5l2.8 2.8L16.5 9.5"/>'),
    "mine":   svg_icon('<circle cx="12" cy="8" r="4"/><path d="M4.5 21c0-4.2 3.4-6.8 7.5-6.8s7.5 2.6 7.5 6.8"/>'),
    "all":    svg_icon('<path d="M3 7.5L12 3l9 4.5-9 4.5z"/><path d="M3 7.5v9L12 21l9-4.5v-9M12 12v9"/>'),
    "tags":   svg_icon('<path d="M3 12.2V4a1 1 0 0 1 1-1h8.2L21 11.8 12.8 20z"/><circle cx="7.5" cy="7.5" r="1.4"/>'),
    "people": svg_icon('<path d="M12 20s-7.5-4.6-7.5-10.2A4.3 4.3 0 0 1 12 7.2a4.3 4.3 0 0 1 7.5 2.6C19.5 15.4 12 20 12 20z"/>'),
}


def tabbar(req, data, tab):
    live = [i for i in data["items"] if i["status"] == "needed" and not i["archived"]]
    mine = sum(1 for i in live if req.me and i["assigned_to"] == req.me)
    # a tab keeps your Group by, but NEVER the search (q) or one-off settings
    home = (lambda v: link(req, "/", v=v, q=None, sel=None, stay=None, t=None, p=None)) if req.path == "/" else (lambda v: f"/?v={v}")
    ic = TAB_ICONS
    tabs = [("needed", home("needed"), ic["needed"], "Todo", len(live)),
            ("bought", "/bought", ic["bought"], "Done", 0),
            ("mine", home("mine"), ic["mine"], "Mine", mine),
            ("all", home("all"), ic["all"], "Items", 0),
            ("tags", "/tags", ic["tags"], "Tags", 0),
            ("people", "/people", ic["people"], "Team", 0)]
    return ('<nav class="tabbar"><div class="events">' + "".join(
        f'<a class="ev{" on" if tab == key else ""}" href="{h(href)}"><span class="ic ic-{key}">{icon}</span>'
        f'{label}{f"<b class=n>{n}</b>" if n else ""}</a>' for key, href, icon, label, n in tabs)
        + "</div></nav>")


def page(req, data, title, body, tab=None, sub=""):
    """A signed-in page: header with who-you-are, message banner, tab bar."""
    me = data["person"].get(req.me)
    right = (f'<a class="me" href="/people" style="--cc:{h(me["color"])}">{h(me["name"])}</a>' if me
             else '<a class="me none" href="/people">Who are you?</a>')
    right = f'<div class="trow">{theme_button(req)}{right}</div>'
    return frame(title, banner(req) + body, right, sub, data["version"], tabbar(req, data, tab), req.dark)


def req_query(req):
    """This page's ?query, minus one-time messages, so a button can come back here."""
    keep = [(k, v) for k, vs in req.query.items() if k not in ("msg", "err", "undo") for v in vs]
    return ("?" + urlencode(keep)) if keep else ""


def theme_button(req):
    """🌙 / ☀️ in the header: flips between the white and black themes."""
    sun = svg_icon('<circle cx="12" cy="12" r="4.2"/><path d="M12 2.5v2M12 19.5v2M2.5 12h2M19.5 12h2'
                   'M5.3 5.3l1.4 1.4M17.3 17.3l1.4 1.4M5.3 18.7l1.4-1.4M17.3 6.7l1.4-1.4"/>')
    moon = svg_icon('<path d="M20 14.5A8 8 0 0 1 9.5 4a8 8 0 1 0 10.5 10.5z"/>')
    icon, tip = (sun, "White theme") if req.dark else (moon, "Black theme")
    return (f'<form method="post" action="/theme">{hidden("back", req.path + req_query(req))}'
            f'<button class="theme" title="{tip}">{icon}</button></form>')


# ---- buttons, forms, boxes -------------------------------------------

def btn_link(href, label, cls="btn ghost"):
    return f'<a class="{cls}" href="{h(href)}">{label}</a>'


def button_form(action, back, label, cls="btn ghost", fields=""):
    """A one-button form that POSTs and comes back to `back`."""
    return (f'<form class="one" method="post" action="{h(action)}">{hidden("back", back)}{fields}'
            f'<button class="{cls}">{label}</button></form>')


def confirm(action, back, title, yes, fields="", danger=False, small="", cancel=None):
    """THE 'Are you sure?' box. Used for every need, got, delete, remove…"""
    red = " red" if danger else ""
    small = f"<small>{small}</small>" if small else ""
    return (f'<form class="confirm{red}" method="post" action="{h(action)}">{hidden("back", back)}'
            f'<div class="ctitle">{title}{small}</div>{fields}'
            f'<div class="cbtns"><button class="btn go{red}">{yes}</button>'
            f'{btn_link(cancel or back, "Cancel")}</div></form>')


def quick_box(action, name, placeholder, button, method="post", back=None, value="", input_type="text", hint="",
              fields="", before="", after="", suggest=(), maxlength=200, cls="", attrs=""):
    """THE input box: one main input + one button. Used for search, new tag, new tag type, new person,
    'bought something extra', password. `fields` = hidden inputs, `before`/`after` = small_input()s,
    `suggest` = names offered while typing."""
    lid = f"s-{h(name)}-{abs(hash(action)) % 9999}" if suggest else ""
    opts = "".join(f'<option value="{h(x)}">' for x in suggest)
    btn = f'<button class="btn go">{button}</button>' if button else ""   # search boxes: none (results as you type)
    return (f'<form class="box{" " + cls if cls else ""}" method="{method}" action="{h(action)}">'
            f'{hidden("back", back) if back else ""}{fields}'
            f'<div class="quick">{before}<input type="{input_type}" name="{h(name)}" value="{h(value)}" '
            f'placeholder="{h(placeholder)}" aria-label="{h(placeholder)}" autocomplete="off" maxlength="{maxlength}"{attrs}'
            f'{f" list={lid}" if lid else ""}>{after}'
            f'{btn}</div>'
            f'{f"<p class=hint>{hint}</p>" if hint else ""}'      # the help line sits UNDER the box
            f'{f"<datalist id={lid}>{opts}</datalist>" if lid else ""}</form>')


def small_input(name, placeholder, label, maxlength=50):
    """A short side input inside a quick_box (qty, icon)."""
    return (f'<input name="{h(name)}" class="qtyin" placeholder="{h(placeholder)}" aria-label="{h(label)}" '
            f'maxlength="{maxlength}" autocomplete="off">')


def section_title(icon, text):
    return f'<h2 class="sect">{icon} {h(text)}</h2>'


def chip(text, color, href=None, on=False, cls="chip"):
    tag, href_attr = ("a", f' href="{h(href)}"') if href else ("span", "")
    return (f'<{tag} class="{cls}{" on" if on else ""}" style="--cc:{h(color or "#888")}"'
            f'{href_attr}>{h(text)}</{tag}>')


def dot(color):
    return f'<span class="dot" style="--cc:{h(color)}"></span>'


def list_box(rows_html, title="", key="", color=None, extra="", lead=""):
    """A box holding a list. With a key it collapses (remembered by tiny.js)."""
    ul = f'<ul class="items">{rows_html}</ul>'
    if not key:
        head = f'<div class="ghead">{title}</div>' if title else ""
        return f'<section class="box grp">{head}{ul}</section>'
    return (f'<details class="box grp" open data-k="{h(key)}"><summary>{lead}{dot(color) if color else ""}'
            f'<span class="gname">{h(title)}</span>{extra}</summary>{ul}</details>')


def empty(text):
    return f'<div class="box empty">{text}</div>'


# ---- the item row (used by every list) --------------------------------

def initials(name):
    parts = re.findall(r"\w+", name or "")
    return ((parts[0][:1] + (parts[1][:1] if len(parts) > 1 else "")) if parts else "?").upper()


def creator_badge(data, pid):
    """Who asked for it: initials in an outlined circle."""
    p = data["person"].get(pid)
    if not p:
        return '<span class="by none" title="Asked by someone">?</span>'
    return f'<span class="by" style="--cc:{h(p["color"])}" title="Asked by {h(p["name"])}">{h(initials(p["name"]))}</span>'


def owner_badge(data, pid):
    """Who is getting it: a filled colored 🙋 with their name."""
    p = data["person"].get(pid)
    if not p:
        return ""
    return f'<span class="owner" style="--cc:{h(p["color"])}" title="{h(p["name"])} is getting it">🙋 {h(p["name"])}’s getting it</span>'


def item_meta(it, data):
    parts = []
    if it["status"] == "needed":
        # the row shows WHO asked (initials) and WHEN it's needed by; the added date is on the item page
        s = f'{creator_badge(data, it["requested_by"])} ' + (due_badge(it) or f'added {when(it["requested_at"])}')
        parts.append(s)
    return "<br>".join(parts)   # no "last got / never got" stats


def item_confirm(kind, it, back):
    """'Need X?' (with note + date) or 'Got X?'. Both go through confirm()."""
    if kind == "need":
        fields = ('<div class="cfields"><input name="note" placeholder="Note (optional)" maxlength="300">'
                  '<label class="due">by <input type="date" name="due"></label></div>')
        return confirm(f'/item/{it["id"]}/need', back, f'Need <b>{h(it["name"])}</b>?', "Yes, need it", fields)
    return confirm(f'/item/{it["id"]}/done', back, f'Got <b>{h(it["name"])}</b>?', "Yes, got it ✓")


def is_task(it, data):
    """A to-do, not something you buy (an Errand, or in a Project with no Store): no qty, no 🌿."""
    tags = [data["tag"][t] for t in it["tag_ids"] if t in data["tag"]]
    kinds = {t["kind"] for t in tags}
    errand = any(t["kind"] == "category" and t["name"].lower() == "errands" for t in tags)
    return errand or ("project" in kinds and "shop" not in kinds)


def item_tools(it, back, task=False):
    """Small row tools on the Items tab: ☆ favorite (tap the name for the full page).
    Each comes back to THIS row (#i<id>), so the page doesn't jump to the top."""
    base = back.split("#")[0]
    if "stay=1" not in base:   # after ☆ the list keeps its order (★ move to the top on the next visit)
        base += ("&" if "?" in base else "?") + "stay=1"
    back = base + f'#i{it["id"]}'
    return (f'<form class="one" method="post" action="/item/{it["id"]}/star">{hidden("back", back)}'
            f'<button class="tool star{" on" if it.get("starred") else ""}" title="Favorite" '
            f'aria-label="Favorite: {h(it["name"])}">{"★" if it.get("starred") else "☆"}</button></form>')



def item_row(data, it, ask, shown, back, select=False, big=False, hide_tag=None, hide_owner=False,
             tools=False):
    needed = it["status"] == "needed"
    task = is_task(it, data)          # projects' to-dos: no qty, no organic
    kind = "done" if needed else "need"
    anchor = f'i{it["id"]}'
    # every row: same tags, same order (by tag type, then name), minus the tag of the group it sits in
    order = {k["key"]: k["sort"] for k in data["types"]}
    tags = sorted((data["tag"][t] for t in it["tag_ids"] if t in data["tag"] and t != hide_tag),
                  key=lambda t: (order.get(t["kind"], 99), t["name"].lower()))
    chips = "".join(chip(t["name"], t["color"]).replace("<span ", f'<span data-k="{h(t["kind"])}" ', 1) for t in tags)
    owner = data["person"].get(it["assigned_to"])
    if owner and not hide_owner:          # the Family tag: who is getting it (last, like its type)
        chips += chip(owner["name"], owner["color"])
    notes = [x for x in ((it["request_note"] if needed else ""), it["notes"]) if x]
    info = (f' <span class="info" role="button" tabindex="0" aria-label="Notes" '
            f'data-note="{h(" · ".join(notes))}">ⓘ</span>' if notes else "")
    tail = info + (' <span class="fav" title="Favorite">★</span>' if it.get("starred") else "") + \
        pri_badge(it) + "".join(f' <span class="qty">{x}</span>' for x in
                   (h(it["quantity"]) if it["quantity"] else "", "(hidden)" if it["archived"] else "") if x)
    if select:
        lead, act = (f'<input type="checkbox" class="pick" name="item" value="{it["id"]}" form="bulk" '
                     f'data-tags="{h("|".join(data["tag"][t]["kind"] + ":" + data["tag"][t]["name"] for t in it["tag_ids"] if t in data["tag"] and data["tag"][t]["kind"] in TODO_KINDS))}" '
                     f'data-star="{1 if it.get("starred") else 0}" aria-label="Select {h(it["name"])}">'), \
            (f'<span class="act ontodo selck" title="On Todo">{I_CHECK}</span>' if needed and tools else "")
    elif not needed:
        # One tap: type how much (optional), tap ＋. Undo shows afterwards.
        lead = ""
        qty = ("" if task else
               f'<input name="quantity" value="{h(it["quantity"])}" placeholder="qty" maxlength="50" '
               f'aria-label="How much {h(it["name"])}" autocomplete="off" form="nf{it["id"]}">')
        act = (f'<form class="quickneed" id="nf{it["id"]}" method="post" action="/item/{it["id"]}/need">'
               f'{hidden("back", back + "#" + anchor)}'
               + ("" if tools else qty)
               + f'<button class="act need" aria-label="Need it: {h(it["name"])}">{I_PLUS}</button></form>')
        if tools:   # Items: name [qty] on top, tags below; ＋ then ★ on the right
            lead = qty
            act = f'<span class="rowacts">{act}{item_tools(it, back, task)}</span>'
    elif needed and tools:
        # Items: already on Todo → a filled green ✓ (tap it to take it off Todo)
        lead = ""
        act = (f'<span class="rowacts"><form class="quickneed" method="post" action="/item/{it["id"]}/cancel">'
               f'{hidden("back", back + "#" + anchor)}'
               f'<button class="act ontodo" title="On Todo — tap to take it off" '
               f'aria-label="On Todo: {h(it["name"])}. Tap to take it off">{I_CHECK}</button></form>'
               f'{item_tools(it, back, task)}</span>')
    elif needed:
        # One tap each: ✕ = not needed anymore, ✓ = bought it. Undo shows afterwards.
        lead = ""
        act = (f'<form class="quickneed" method="post">{hidden("back", back + "#" + anchor)}'
               f'<button class="act cancel" formaction="/item/{it["id"]}/cancel" title="Not needed" '
               f'aria-label="Not needed: {h(it["name"])}">{I_X}</button>'
               f'<button class="act done" formaction="/item/{it["id"]}/done" title="Bought it" '
               f'aria-label="Bought it: {h(it["name"])}">{I_CHECK}</button></form>')
    else:
        lead = ""
        act = (f'<a class="act {kind}" href="{h(ask_link(back, kind, it["id"], anchor))}" '
               f'aria-label="{"Got it" if needed else "Need it"}: {h(it["name"])}">{"✓" if needed else "＋"}</a>')
    quick = (f' data-quick="{it["id"]}"' if tools else
             f' data-quick="{it["id"]}" data-todo="1"' if needed and not select else "")   # Todo: tap a tag → swap / none
    first = it["id"] not in shown
    shown.add(it["id"])
    cat = tools and not select
    main = (f'<a class="main"{quick} href="/item/{it["id"]}?{urlencode({"back": back})}">'
            f'<span class="name">{h(it["name"])}{tail}</span><span class="sub"><small class="meta">{item_meta(it, data)}</small>'
            f'{f"<span class=chips>{chips}</span>" if chips else ""}</span></a>')
    out = (f'<li{f" id={anchor}" if first else ""} class="item{" needed" if needed else ""}{" big" if big else ""}{" cat" if cat else ""}">'
           + (f'{main}{lead}{act}' if cat else f'{lead}{main}{act}') + '</li>')
    if first and not select and ask[1] == it["id"] and ask[0] in ("need", "done"):
        out += f'<li class="confirm-row">{item_confirm(ask[0], it, back + "#" + anchor)}</li>'
    return out


def bought_row(data, item_id, name, by, at, back, extra=False, in_cart=True, event_id=None):
    """THE bought row (Bought tab, shop mode): ✓ name · who · time, and ↩ Back in cart
    (which takes it OFF Done and puts it back on the list)."""
    url = f'/event/{event_id}/unbuy' if event_id else f'/item/{item_id}/need'
    again = "" if in_cart and not event_id else button_form(url, back, "↩ Back in cart", "btn ghost mini")
    return (f'<li class="item gotrow"><a class="main" href="/item/{item_id}?{urlencode({"back": back})}">'
            f'<span class="name">{h(name)}{" <span class=qty>(extra)</span>" if extra else ""}</span>'
            f'<small class="meta">{creator_badge(data, by)} {clock(local(at))}</small></a>{again}'
            f'<span class="act checked" aria-label="Bought">{I_CHECK}</span></li>')


def rows(data, items, ask, shown, back, **kw):
    return "".join(item_row(data, it, ask, shown, back, **kw) for it in items)


# ---- the named row (used by Tags and Family pages) --------------------

def named_row(kind, obj, back, meta, actions, confirm_html="", after_name="", end=""):
    """Tags + Team rows: SAME look as an Items row — dot, plain name, small line under it,
    round ✎ tool on the right (rename pops a box, like Items)."""
    anchor = f'{kind[0]}{obj["id"]}'
    rename = (f'<form class="one" method="post" action="/{kind}/{obj["id"]}/rename">{hidden("back", back)}'
              f'{hidden("name", obj["name"])}<button class="tool bare" data-rename="{h(obj["name"])}" '
              f'title="Rename" aria-label="Rename {h(obj["name"])}"><svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="M4 20h4L19 9l-4-4L4 16z"/><path d="M13.5 6.5l4 4"/></svg></button></form>')
    return (f'<li id="{anchor}" class="nrow"><div class="ntop">{dot(obj["color"])}'
            f'<span class="name">{h(obj["name"])}</span>{after_name}{rename}{end}</div>'
            f'<div class="tmeta"><span>{meta}</span><span class="tacts">{actions}</span></div>{confirm_html}</li>')


def named_list(hint, rows_html, none="Nothing yet."):
    return (f'<section class="box"><p class="hint">{hint}</p>'
            f'<ul class="tags">{rows_html or f"<li>{none}</li>"}</ul></section>')


def minus_link(href, label):
    """Round − button (same look as the ✎ tool) that asks before removing."""
    return (f'<a class="tool bare minus" href="{h(href)}" title="{h(label)}" aria-label="{h(label)}">'
            '<svg viewBox="0 0 24 24" width="14" height="14"><path d="M5 12h14" stroke="currentColor" '
            'stroke-width="2.6" stroke-linecap="round"/></svg></a>')


def remove_link(kind, oid):
    return btn_link(f"/{kind}?ask=delete:{oid}#{kind[0]}{oid}", "Remove…", "red")


# =====================================================================
# PART B: PAGES
# =====================================================================

def parse_quick(text, data):
    """'eggs #costco @papa !1' -> ('eggs', ['Costco'], papa, 1)."""
    tags, person, words, pri = [], None, [], None
    for w in text.split():
        if re.fullmatch(r"![123]?", w):
            pri = int(w[1:] or 1)
            continue
        if w.startswith("#") and len(w) > 1:
            name = w[1:].replace("_", " ")
            tags.append(next((t["name"] for t in data["tags"] if t["name"].lower() == name.lower()), name))
            continue
        if w.startswith("@") and len(w) > 1:
            n = w[1:].lower()
            p = next((p for p in data["people"] if p["name"].lower() == n), None) or \
                next((p for p in data["people"] if p["name"].lower().startswith(n)), None)
            if p:
                person = p
                continue
        words.append(w)
    return " ".join(words).strip(), tags, person, pri


def search_box(q="", view="needed"):
    """Search keeps the tab you're on (v): results look like THAT tab's rows (Todo: ✕ ✓, Items: ＋ ★)."""
    return quick_box("/", "q", "Search or add… milk, laundry", "", method="get", value=q, cls="search",
                     fields=hidden("v", view))


# ---- home: Needed / Mine / Everything ---------------------------------

def tag_types(data):
    """The tag types you can put on items (from the tag_types table), Family excluded."""
    return [t for t in data["types"] if not t["special"]]


def groups(data, view="needed"):
    """Group-by choices, in this order: Store, Priority, Owner, Category, Event, None, Project,
    then any other tag type you add. Items (the catalog) has no Owner/Priority:
    those only mean something on Todo."""
    types = [(t["key"], t["name"]) for t in tag_types(data)]
    order = ["shop", "priority", "person", "asker", "category", "event", "none", "project"]
    if view == "all":   # Items = the whole catalog (no Owner/Priority)
        order = ["shop", "category", "event", "none", "project"]
    fixed = dict(types) | {"person": "Owner", "asker": "Requester", "priority": "Priority", "fav": "★ Favorites", "none": "None"}
    first = [(k, fixed[k]) for k in order if k in fixed]
    extra = [] if view == "all" else [t for t in types if t[0] not in ("shop", "priority", "person", "category", "event", "project")]
    return first + extra


def group_items(items, group, data, tf, fav_first=False):
    """-> list of (key, title, color, items, shop_tag_id). Inside each group: most urgent first."""
    items = sorted(items, key=urgency)
    if fav_first:     # Items list: ★ starred first in every group (stable sort keeps the urgency order)
        items = sorted(items, key=lambda i: not i.get("starred"))
    buckets = {}
    if group == "person":
        for it in items:
            buckets.setdefault(it["assigned_to"] or 0, []).append(it)
        order = [(p["id"], p["name"], p["color"]) for p in data["people"]] + [(0, "Anyone", "#999")]
        return [(f"p{k}", n, c, buckets[k], None) for k, n, c in order if k in buckets]
    if group == "asker":  # Todo: who asked for it
        for it in items:
            buckets.setdefault(it["requested_by"] or 0, []).append(it)
        order = [(p["id"], p["name"], p["color"]) for p in data["people"]] + [(0, "Nobody", "#999")]
        return [(f"a{k}", n, c, buckets[k], None) for k, n, c in order if k in buckets]
    if group == "fav":    # Items: ★ favorites first, then the rest (only when you pick this)
        for it in items:
            buckets.setdefault(1 if it.get("starred") else 0, []).append(it)
        order = [(1, "★ Favorites", "#E0A100"), (0, "Everything else", "#999")]
        return [(f"f{k}", n, c, buckets[k], None) for k, n, c in order if k in buckets]
    if group == "priority":
        for it in items:
            buckets.setdefault(level(it), []).append(it)
        order = [(1, "🔴 Urgent", "#c0392b"), (2, "🟡 Soon", "#e0a100"), (0, "Normal", "#999")]
        return [(f"r{k}", n, c, buckets[k], None) for k, n, c in order if k in buckets]
    if group == "none":
        return [("", "", None, items, None)] if items else []
    kind = group   # a tag type key: shop, category, project…
    mine = {t["id"] for t in data["tags"] if t["kind"] == kind}
    for it in items:
        for t in [t for t in it["tag_ids"] if t in mine and (not tf or t in tf)] or [0]:
            buckets.setdefault(t, []).append(it)
    order = [(t["id"], t["name"], t["color"]) for t in data["tags"] if t["id"] in mine] + \
        [(0, "Daily life" if kind == "event" else "No " + kind, "#999")]   # no event = everyday stuff
    return [(f"{kind}-{k}", n, c, buckets[k], (k or None) if kind == "shop" else None)
            for k, n, c in order if k in buckets]


def selbox(req, select, cls=""):
    """The Select tick box: ticked = select mode on (it then sits on the Apply panel's top border)."""
    return (f'<a class="selbox{" on" if select else ""}{cls}" href="{h(link(req, sel=None if select else 1))}" '
            f'role="checkbox" aria-checked="{"true" if select else "false"}"><i>{"✓" if select else ""}</i>Select</a>')


def filters(req, data, group, tf, pf, select):
    if group == "fav":   # bubbled favorites: the tab you came from stays lit
        group = req.q1("was") if req.q1("was") in dict(groups(data, "all")) else "category"
    seg = "".join(f'<a class="{"on" if group == g else ""}" href="{h(link(req, g=g, was=None))}">{label}</a>'
                  for g, label in groups(data, req.q1("v", "needed")))
    picked = [data["tag"][t]["name"] for t in tf if t in data["tag"]] + \
        [pname(data, p, "Anyone") for p in pf]
    tools = (btn_link(link(req, t=None, p=None), "✕ Only: " + h(", ".join(picked)), "clear") if picked else "") + \
        ("" if select else selbox(req, False))
    shop = ""
    if len(tf) == 1:
        tid = next(iter(tf))
        shop = btn_link(f"/shop/{tid}", f"🛒 Shopping at {h(data['tag'][tid]['name'])}", "btn go shopbtn")
    return (f'<div class="filters"><div class="gtabs">{seg}</div>'
            f'<div class="frow">{tools}</div>{shop}</div>')


def bulk_box(req, data):
    """Select mode — ONE panel. Todo / Mine: just act on the ticked entries (✓ Done, ✕ Not needed, ☆ Favorite).
    Items: ＋ Add to Todo, ☆ Favorite, Hide — and change the ticked items with THE tag picker (same as the
    item page) + Who · Qty · Priority · permanent note. Anything left on (keep) stays as it is."""
    on_todo = req.q1("v", "needed") in ("needed", "mine")
    btn = lambda do, label: f'<button class="btn mini" name="do" value="{do}">{label}</button>'
    acts = (btn("done", "✓ Done") + btn("cancel", "✕ Not needed") + btn("star", "☆ Favorite") if on_todo
            else btn("need", "＋ Add to Todo") + btn("star", "☆ Favorite") + btn("hide", "Hide"))
    top = (f'<div class="bulkacts"><button type="button" class="btn mini" data-pickall>Select all</button>'
           f'<span class="gap"></span>{acts}</div>')
    change = ""
    if not on_todo:
        change = (tag_picker(data, keep=True)
                  + f'<div class="three"><label><span>Who</span><select name="owner">{people_options(data, first="(keep)")}'
                    f'<option value="0">Anyone</option></select></label>'
                  + '<label><span>Qty</span><input name="quantity" placeholder="(keep)" maxlength="50"></label>'
                  + f'<label><span>Priority</span><select name="priority">{priority_options(first="(keep)")}'
                    f'<option value="0">normal</option></select></label></div>'
                  + '<input name="notes" placeholder="Permanent note (keep)" maxlength="1000">'
                  + '<div data-had></div><div class="applyrow"><button class="btn mini" name="do" value="apply">Apply</button></div>')
    return (f'<form id="bulk" class="box bulk" method="post" action="/bulk">{hidden("back", link(req))}'
            f'{hidden("scope", "todo" if on_todo else "items")}{selbox(req, True, " legend")}{top}{change}</form>')


def todo_view(it, data):
    """A Todo entry as shown on Todo/Mine: the item's Store/Category + the ENTRY's own
    projects/events (not the item's defaults)."""
    keep = [t for t in it["tag_ids"] if t in data["tag"] and data["tag"][t]["kind"] not in ("project", "event")]
    return dict(it, tag_ids=keep + [t for t in it.get("todo_tag_ids", []) if t in data["tag"]])


def home(req, data):
    q = req.q1("q").strip()
    view = req.q1("v", "needed") if req.q1("v") in ("needed", "mine", "all") else "needed"
    if q:
        return page(req, data, "Search", search_box(q, view) + search_results(req, data, q, view), view)
    group = req.q1("g") if req.q1("g") in dict(groups(data, view)) or (view == "all" and req.q1("g") == "fav") else "category"
    tf = {int(x) for x in req.query.get("t", []) if x.isdigit()}
    pf = {int(x) for x in req.query.get("p", []) if x.isdigit()}
    select = req.q1("sel") == "1"
    ask, shown, back = parse_ask(req), set(), link(req)

    items = [i for i in data["items"] if not i["archived"]]
    if view != "all":
        items = [todo_view(i, data) for i in items if i["status"] == "needed"]   # bought → Done tab
    if view == "mine":
        items = [i for i in items if req.me and i["assigned_to"] == req.me]
    if tf:
        items = [i for i in items if tf & set(i["tag_ids"])]
    if pf:
        items = [i for i in items if (i["assigned_to"] or 0) in pf]

    body = [search_box(view=view)]
    if not data["people"]:
        body.append(note('Welcome! First <a href="/people">add your team</a> (Papa, Mom…), then type things above.'))
    elif not req.me:
        body.append(note('Who are you? <a href="/people">Pick your name</a> so everyone sees who asked.'))
    body.append(filters(req, data, group, tf, pf, select))
    if select:
        body.append(bulk_box(req, data))
    if view == "all" and not select:     # Select mode: only the Select panel's buttons, nothing to confuse
        body.append(fav_bar(req, data, back, group))
    for key, title, color, its, shop_tid in group_items(items, group, data, tf, fav_first=False):
        extra = f'<span class="count">{len(its)}</span>'
        if shop_tid and view != "all":    # 🛒 = this store's shopping page
            extra += btn_link(f"/shop/{shop_tid}", "🛒", "gshop")
        tag_group = group in {t["key"] for t in tag_types(data)}
        hide = int(key.rsplit("-", 1)[1]) if tag_group and key.rsplit("-", 1)[-1].isdigit() else None
        body.append(list_box(rows(data, its, ask, shown, back, select=select, hide_tag=hide,
                                  hide_owner=group == "person" or view == "mine",
                                  tools=view == "all"),
                             title, f"{group}:{key}" if key else "", color, extra,
                             lead=f'<input type="checkbox" class="gpick" aria-label="Select all in {h(title)}">' if select else ""))
    n_today = bought_today(data)
    if n_today and view in ("needed", "mine"):
        body.append(f'<p class="center"><a href="/bought">✅ {plural(n_today, "thing")} bought today → see Done</a></p>')
    if not items and n_today and view == "needed":
        body.append(empty("Nothing to do! 🍿 Grab popcorn and watch a movie."))
    elif not items:
        body.append(empty({
            "needed": "Nothing to do! 🍿 Grab popcorn and watch a movie.<small>Type above to add, or open "
                      "<a href='/?v=all'>📋 Items</a> and tap ＋.</small>",
            "mine": "Nothing on your plate. Look busy anyway. 😎" if req.me else "Pick who you are on the Team tab.",
            "all": "The list is empty. Type something above to start."}[view]))
    return page(req, data, {"needed": "Todo", "mine": "Mine", "all": "Items"}[view],
                "".join(body), view)


def fav_bar(req, data, back, group):
    """Items tab: ★ Bubble up N favorites (favorites first, then the rest) ⇄ Unbubble = back to the tab you were on;
    one tap puts every ★ favorite on Todo."""
    favs = [i for i in data["items"] if i.get("starred") and not i["archived"]]
    if not favs:
        return ('<div class="favbar"><span>☆ Star the things you buy every time. '
                'Then add them all to Todo in one tap.</span></div>')
    left = sum(1 for i in favs if i["status"] != "needed")
    btn = (button_form("/favs/need", back, f"＋ Add all {left} to Todo", "btn")
           if left else '<span class="favdone">All on Todo ✓</span>')
    was = req.q1("was") if req.q1("was") in dict(groups(data, "all")) else "category"
    show = (btn_link(link(req, g=was, was=None), "Unbubble favorites", "btn ghost favshow") if group == "fav" else
            btn_link(link(req, g="fav", was=group), f"★ Bubble up {plural(len(favs), 'favorite')}", "btn ghost favshow"))
    return f'<div class="favbar">{show}{btn}</div>'


FAV_WORDS = {"fav", "favs", "fave", "faves", "favorite", "favorites", "★", "☆", "star"}


def search_results(req, data, q, view="all"):
    name, tags, person, pri = parse_quick(q, data)
    low, tag_low = name.lower(), {t.lower() for t in tags}

    def match(it):
        tnames = [data["tag"][t]["name"].lower() for t in it["tag_ids"] if t in data["tag"]]
        if tag_low and not tag_low & set(tnames):
            return False
        if not low:
            return bool(tag_low)
        if low in FAV_WORDS:      # type "fav" or ★ to see the starred items
            return bool(it.get("starred"))
        return low in it["name"].lower() or low in it["notes"].lower() or any(low in t for t in tnames)

    hits = [i for i in data["items"] if match(i)]
    exact = next((i for i in data["items"] if i["name"].lower() == low), None)
    extras = ([("tags: " + ", ".join(tags))] if tags else []) + ([f"for {person['name']}"] if person else [])

    def add_form(title, buttons, more=False):

        fields = (f'<div class="addmore"><label>How much <input name="quantity" placeholder="optional" maxlength="50"></label>'
                  f'<label>Finish by <input type="date" name="due"></label>'
                  f'<label>Priority <select name="priority">{priority_options(pri)}</select></label></div>'
                  if more else "")
        return (f'<form class="box" method="post" action="/add">'
                f'{hidden("name", exact["name"] if exact else name)}{hidden("tags", ",".join(tags))}'
                f'{hidden("person", person["id"] if person else "")}'
                f'<p class="ctitle">{title}</p>{fields}<div class="cbtns">{buttons}</div></form>')

    out = []
    if name and not exact and low not in FAV_WORDS:
        out.append(add_form(f'“<b>{h(name)}</b>” is new{h(" · " + " · ".join(extras)) if extras else ""}',
                            '<button class="btn go" name="do" value="need">Add &amp; need it</button>'
                            '<button class="btn ghost" name="do" value="bought">✓ Already bought it</button>'
                            '<button class="btn ghost" name="do" value="list">Just add to list</button>', more=True))
    elif exact and extras:
        out.append(add_form(f'Add {h(" · ".join(extras))} to <b>{h(exact["name"])}</b>?',
                            '<button class="btn ghost" name="do" value="list">Yes, update it</button>'))
    if hits:
        out.append(list_box(rows(data, hits, parse_ask(req), set(), link(req), tools=view == "all"),   # same row as the tab you're on
                            f"Found {len(hits)}"))
    elif not name:
        out.append(empty("Nothing found."))
    out.append(f'<p class="center"><a href="/?v={h(view)}">✕ Clear search</a></p>')
    return "".join(out)


# ---- shopping mode -----------------------------------------------------

def shop(req, data, tid, got_today):
    tag = data["tag"].get(tid)
    if not tag:
        return None
    items = [i for i in data["items"] if i["status"] == "needed" and not i["archived"] and tid in i["tag_ids"]]
    body = [f'<div class="shophead" style="--cc:{h(tag["color"])}">{btn_link(f"/?t={tid}", "‹ Back", "back")}'
            f'<h2>🛒 {h(tag["name"])}</h2><span>{len(items)} to get</span></div>']
    body.append(list_box(rows(data, items, parse_ask(req), set(), f"/shop/{tid}", big=True)) if items
                else empty(f"All done at {h(tag['name'])}! 🎉"))
    if got_today:
        body.append(list_box("".join(
            bought_row(data, g["item_id"], g["name"], g["by_person"], g["at"], f"/shop/{tid}", event_id=g["id"])
            for g in got_today), "Got today"))
    return page(req, data, f"Shopping: {tag['name']}", "".join(body), "needed", "Shopping mode")


# ---- bought tab ----------------------------------------------------------

def bought_page(req, data, log):
    """What was bought, by day. A box at the top for extras that were never on the list."""
    back = "/bought"
    extra = quick_box("/add", "name", "e.g. ice cream", "Add", back=back, fields=hidden("do", "bought"),
                      hint="Bought something that wasn’t on the list? Type it and tap Add.",
                      after=small_input("quantity", "qty", "How much"), suggest=[i["name"] for i in data["items"]])
    days, out = {}, []
    for e in log:
        days.setdefault(local(e["at"]).date(), []).append(e)
    for d, evs in days.items():
        n = (datetime.now().astimezone().date() - d).days
        title = "Today" if n == 0 else "Yesterday" if n == 1 else day(datetime.combine(d, datetime.min.time()))
        rows_html = "".join(
            bought_row(data, e["item_id"], e["name"], e["by_person"], e["at"], back,
                       extra=json.loads(e["prev"] or "{}").get("status") != "needed",
                       in_cart=e["status"] == "needed", event_id=e["id"]) for e in evs)
        out.append(list_box(rows_html, title, f"done:{d.isoformat()}", None, f'<span class="count">{len(evs)}</span>'))
    body = extra + ("".join(out) or empty("Nothing bought in the last 30 days."))
    return page(req, data, "Done", body, "bought")


# ---- one item ----------------------------------------------------------

PRIORITIES = ((1, "🔴 Urgent"), (2, "🟡 Soon"))


def priority_options(selected=None, first="normal"):
    """THE priority dropdown's choices (item page, Select panel, add box)."""
    return f'<option value="">{first}</option>' + "".join(
        f'<option value="{n}"{" selected" if selected == n else ""}>{l}</option>' for n, l in PRIORITIES)


def people_options(data, selected=None, first="Anyone"):
    """THE who-does-it dropdown's choices (item page, Select panel)."""
    return f'<option value="">{first}</option>' + "".join(
        f'<option value="{p["id"]}"{" selected" if p["id"] == selected else ""}>{h(p["name"])}</option>'
        for p in data["people"])


def tag_chip(kind, name):
    """A project/event in the tag picker: a little tag with ✕ (its hidden input keeps it)."""
    return (f'<span class="chip tagx">{h(name)}<input type="hidden" name="tag:{h(kind)}" value="{h(name)}">'
            f'<button type="button" data-x aria-label="Take off {h(name)}">✕</button></span>')


def tag_picker(data, picked=(), keep=False):
    """THE tag picker — left tabs Store / Category / Project / Event (item page AND Select panel).
    Store, Category: ONE each → Current + Pick + or type. Project, Event: several → the list with ✕,
    Pick adds one more, or type a new one. keep=True (Select panel): nothing picked = leave as is."""
    types = tag_types(data)

    def panel(t):
        k, kname = t["key"], t["name"].lower()
        mine = [x for x in data["tags"] if x["kind"] == k]
        cur = [x for x in mine if x["id"] in picked]
        if k in TODO_KINDS:
            now = f'<div class="mlist" data-k="{h(k)}">' + "".join(tag_chip(k, x["name"]) for x in cur) + '</div>'
            pick = (f'<select data-add="{h(k)}" aria-label="Add {h(kname)}"><option value="">add {"an" if kname[:1] in "aeiou" else "a"} {h(kname)}…</option>'
                    + "".join(f'<option value="{h(x["name"])}">{h(x["name"])}</option>' for x in mine) + '</select>')
        else:
            pick = pick_one(data, k, picked, first="(keep)" if keep else "— none —")
            now = "<i>each keeps its own</i>" if keep else f'<b>{h(cur[0]["name"])}</b>' if cur else '<i>none</i>'
        # Current · Pick · or type: the same label-left rows
        return (f'<div class="tpanel" data-k="{h(k)}"><div class="trow"><span>Current</span><div class="tnow">{now}</div></div>'
                f'<label class="trow"><span>Pick</span>{pick}</label>'
                f'<label class="trow"><span>or type</span><input name="new_{h(k)}" aria-label="Type a new {h(kname)}" '
                f'placeholder="a new {h(kname)}"></label></div>')
    show_css = "".join(f'.tagpick:has(.ttr[value="{h(t["key"])}"]:checked) .tpanel[data-k="{h(t["key"])}"]{{display:block}}'
                       for t in types)
    return (f'<style>{show_css}</style><div class="tagpick"><div class="ttabs">' + "".join(
        f'<label><input class="ttr" type="radio" name="_tt" value="{h(t["key"])}"{" checked" if i == 0 else ""}>'
        f'<span>{h(t["name"])}</span></label>' for i, t in enumerate(types))
        + '</div>' + "".join(panel(t) for t in types) + '</div>')


def pick_one(data, kind, picked, first="— none —"):
    """Store/Category: a plain dropdown that opens on the current choice."""
    return (f'<select class="pickone" name="tag:{h(kind)}" aria-label="{h(kind)}">'
            f'<option value="">{first}</option>' + "".join(
                f'<option value="{h(t["name"])}"{" selected" if t["id"] in picked else ""}>{h(t["name"])}</option>'
                for t in data["tags"] if t["kind"] == kind) + '</select>')


def quick_panel(req, data, it):
    """Tap a row on Items: this small box opens right under it. Store + Category + Save, More… for the rest."""
    back = safe_back(req.q1("back"), "/?v=all").split("#")[0] + f"#i{it['id']}"
    picked = set(it["tag_ids"])
    only = req.q1("k")   # tapped a tag on the row → just that type's dropdown
    types = {t["key"]: t for t in tag_types(data)}
    kinds = [only] if only in types else ["shop", "category"]
    old = req.q1("old")  # projects/events: the one tapped is the one you change
    cells = ""
    for k in kinds:
        t = types[k]
        if k in TODO_KINDS:
            mine = [x for x in data["tags"] if x["kind"] == k]
            sel = (f'<select class="pickone" name="tag:{h(k)}"><option value="">— none —</option>' + "".join(
                f'<option value="{h(x["name"])}"{" selected" if x["name"] == old else ""}>{h(x["name"])}</option>'
                for x in mine) + '</select>')
            cells += sel + hidden("old", old)
        else:
            cells += pick_one(data, k, picked)
    # just the dropdown(s): picking a choice saves it (✎ on the row is the full page)
    todo = hidden("todo", "1") if req.q1("todo") == "1" else ""   # from a Todo row: projects/events change this Todo entry only
    return (f'<form class="qpanel" method="post" action="/item/{it["id"]}/place">{hidden("back", back)}{todo}'
            f'<div class="{"two" if len(kinds) > 1 else "one"}">{cells}</div></form>')


def item_page(req, data, it, events):
    ask, back = parse_ask(req), safe_back(req.q1("back"))
    me_url = f'/item/{it["id"]}?{urlencode({"back": back})}'
    act = f'/item/{it["id"]}/'
    needed = it["status"] == "needed"
    count = sum(1 for e in events if e["type"] == "done")

    if needed:
        acts = (btn_link(ask_link(me_url, "done", it["id"]), "✓ Already done", "btn ghost")
                + button_form(act + "grab", me_url, "🙋 I’ll do it")
                + button_form(act + "cancel", me_url, "✕ Not needed"))
    else:
        acts = btn_link(ask_link(me_url, "need", it["id"]), "＋ Need it…", "btn go")
    box = ""
    if ask[0] in ("need", "done"):
        box = item_confirm(ask[0], it, me_url)
    elif ask[0] == "delete":
        box = confirm(act + "delete", back, f'This permanently deletes <b>{h(it["name"])}</b> from Items and Todo, with its history. '
                      f'Can’t be undone.',
                      "Yes, delete forever", danger=True, cancel=me_url)
    elif ask[0] == "hide":
        box = confirm(act + "archive", me_url, f'Hide <b>{h(it["name"])}</b>? It leaves Items, Favorites and store lists. '
                      f'History is kept. To unhide: search for it, open it, tap the eye.', "Yes, hide")
    elif ask[0] == "unhide":
        box = confirm(act + "unarchive", me_url, f'Unhide <b>{h(it["name"])}</b>? It comes back on Items.', "Yes, unhide")

    head = (btn_link(back, "‹ Back", "back")
            + f'<section class="box ihead{" needed" if needed else ""}"><div class="ititle"><h2 class="legend">{h(it["name"])}</h2>'
            + '<span class="legend-r trash">'
            + (btn_link(ask_link(me_url, "unhide", it["id"]), I_EYE, "ico") if it["archived"]
               else btn_link(ask_link(me_url, "hide", it["id"]), I_EYE_OFF, "ico"))
            + btn_link(ask_link(me_url, "delete", it["id"]), "🗑", "ico") + '</span></div>'
            f'<div class="meta metarow"><span>{item_meta(it, data)}</span>'
            + (f'<span class="added">Added {when(it["requested_at"])} by {h(pname(data, it["requested_by"]))}</span>' if needed else "")
            + '</div>'
            f'<div class="acts">{acts}</div>{box}</section>')

    # On Todo: owner / priority / date / projects / events are THIS Todo entry's (this time only).
    # Not on Todo: they are the item's DEFAULTS, copied onto the next Todo entry.
    own = it["assigned_to"] if needed else it.get("default_owner")
    pri = it["priority"] if needed else it.get("default_priority")
    picked_todo = set(it.get("todo_tag_ids", [])) if needed else set(it["tag_ids"])
    popts, people = priority_options(pri), people_options(data, own)
    one_each = {t for t in it["tag_ids"] if t in data["tag"] and data["tag"][t]["kind"] not in TODO_KINDS}
    tagpick = tag_picker(data, one_each | picked_todo)
    todo_title = ("Right now on Todo" if needed
                  else "When it goes on Todo <small>(defaults)</small>")
    edit = (f'<form class="box edit" method="post" action="{act}save">{hidden("back", me_url)}<h3 class="legend">Details</h3>'
            f'<label class="trow"><span>Name</span><input name="name" value="{h(it["name"])}" required maxlength="200"></label>'
            f'<textarea class="notesbox" name="notes" rows="2" maxlength="1000" aria-label="Notes" '
            f'placeholder="Add a permanent note for this item">{h(it["notes"])}</textarea>'
            + tagpick
            + f'<h3 class="todohead">{todo_title}</h3>'
            f'<div class="two inl"><label><span>Who</span><select name="assigned_to">{people}</select></label>'
            f'<label><span>Priority</span><select name="priority">{popts}</select></label></div>'
            + (f'<div class="two inl"><label><span>Qty</span><input name="quantity" value="{h(it["quantity"])}" placeholder="2 lbs" '
               f'maxlength="60"></label><label><span>Finish by</span><input type="date" name="due" value="{h(it["due"] or "")}"></label></div>'
               f'<input class="notesbox" name="request_note" value="{h(it["request_note"] or "")}" maxlength="300" '
               f'aria-label="Note for this time" placeholder="One-time note (clears when done)">'
               if needed else "")
            + '<button class="btn go">Save</button></form>')

    labels = {"needed": "＋ Todo", "done": "✓ Done", "cancelled": "✕ Todo", "assigned": "🙋 Assigned"}

    def hist_row(e):
        extra = (" to " + h(pname(data, int(e["note"]) if e["note"].isdigit() else None, "anyone"))
                 if e["type"] == "assigned" else f' · “{h(e["note"])}”' if e["note"] else "")
        return (f'<li><span><b>{labels.get(e["type"], h(e["type"]))}</b>{extra}</span>'
                f'<small>{h(pname(data, e["by_person"]))} · {day(local(e["at"]))} {clock(local(e["at"]))}</small></li>')
    # History: the SAME collapsible card as the list groups; closed until you open it
    history = (f'<details class="box grp hist"><summary><span class="gname">History</span>'
               f'<span class="count">{len(events)}</span></summary>'
               f'<ul>{"".join(map(hist_row, events)) or "<li>No history yet.</li>"}</ul></details>')

    return page(req, data, it["name"], head + edit + history)


# ---- tags page ---------------------------------------------------------

def tags_page(req, data):
    ask, back = parse_ask(req), "/tags"

    def section(kind):
        out = []
        for t in [t for t in data["tags"] if t["kind"] == kind]:
            its = [i for i in data["items"] if t["id"] in i["tag_ids"] and not i["archived"]]
            n_need = sum(1 for i in its if i["status"] == "needed")
            box = ""
            if ask == ("needall", t["id"]):
                box = confirm(f'/tags/{t["id"]}/needall', back,
                              f'Mark all {plural(len(its) - n_need, "item")} in <b>{h(t["name"])}</b> as needed?',
                              "Yes, need all")
            elif ask == ("delete", t["id"]):
                box = confirm(f'/tags/{t["id"]}/delete', back, f'Remove <b>{h(t["name"])}</b>?',
                              "Yes, remove", danger=True, small="The items stay.")
            out.append(named_row(
                "tags", t, back,
                f'<a href="/?v=all&amp;t={t["id"]}">{plural(len(its), "item")}</a> · {n_need} needed',
                (btn_link(f'/shop/{t["id"]}', "🛒 Shop", "") if kind == "shop" else "")
                + btn_link(f'/tags?ask=needall:{t["id"]}#t{t["id"]}', "Need all…", ""),
                box, end=minus_link(f'/tags?ask=delete:{t["id"]}#t{t["id"]}', f'Remove {t["name"]}')))
        return "".join(out)

    def new(kind, ph):
        return quick_box("/tags/new", "name", ph, "Add", back=back, fields=hidden("kind", kind), maxlength=60)
    deltype = req.q1("deltype")
    body = [quick_box("/tags", "find", "Find a tag or tag type… Costco, Event", "", method="get",
                      cls="search tagfind", attrs=" data-tagfind")
            + quick_box("/tagtypes/new", "name", "e.g. Place", "Add", back=back, maxlength=30, cls="ttadd",
                        before='<span class="qlabel">Tag type:</span>')]
    counts = {}
    for tg in data["tags"]:
        counts[tg["kind"]] = counts.get(tg["kind"], 0) + 1
    for t in data["types"]:
        removable = not t["special"] and t["key"] not in ("category", "shop")   # Stores power 🛒 shopping
        delurl = f'/tags?deltype={t["key"]}#tt-{t["key"]}'
        # delete lives INSIDE the opened section, at the bottom — never on the header
        minus = (f'<p class="deltype">{btn_link(delurl, "Delete this tag type…", "btn ghost mini danger")}</p>'
                 if removable else "")
        ask_box = (confirm(f'/tagtypes/{t["key"]}/delete', back,
                           f'Remove the <b>{h(t["name"])}</b> tag type?', "Yes, remove", danger=True,
                           small="Its tags move to Category. No items are lost.")
                   if deltype == t["key"] and removable else "")
        if t["special"]:   # Team: the tags are the people
            names = ", ".join(h(p["name"]) for p in data["people"]) or "nobody yet"
            inner = (f'<p class="hint">{h(t["hint"])}</p><p>{names}</p>'
                     f'{btn_link("/people", "Manage team →", "btn ghost mini")}')
            n = len(data["people"])
        else:
            inner = (new(t["key"], f'New {t["name"].lower()}' + (f': {t["example"]}' if t["example"] else ""))
                     + named_list(h(t["hint"]) or f'Your {h(t["plural"].lower())}.', section(t["key"]),
                                  f'No {h(t["plural"].lower())} yet.'))
            n = counts.get(t["key"], 0)
        is_open = ask_box or (ask[1] and any(x["id"] == ask[1] and x["kind"] == t["key"] for x in data["tags"]))
        body.append(f'<details id="tt-{h(t["key"])}" class="box grp ttype" data-k="tagtype:{h(t["key"])}"'
                    f'{" open" if is_open else ""}>'
                    f'<summary><span class="gname">{h(t["icon"])} {h(t["plural"])}</span>'
                    f'<span class="count">{n}</span></summary>{ask_box}<div class="ttbody">{inner}{minus}</div></details>')
    body = "".join(body)
    return page(req, data, "Tags", body, "tags")


# ---- family page -------------------------------------------------------

def people_page(req, data):
    ask, back = parse_ask(req), "/people"
    out = []
    for p in data["people"]:
        n = sum(1 for i in data["items"] if i["assigned_to"] == p["id"] and i["status"] == "needed")
        box = confirm(f'/people/{p["id"]}/delete', back, f'Remove <b>{h(p["name"])}</b> from the team?',
                      "Yes, remove", danger=True) if ask == ("delete", p["id"]) else ""
        me = ('<span class="you">✓ This is you</span>' if p["id"] == req.me
              else button_form(f'/people/{p["id"]}/me', back, "This is me", "btn mini go"))
        color = (f'<form class="one pcolor" method="post" action="/people/{p["id"]}/color">{hidden("back", back)}'
                 f'<input type="color" name="color" value="{h(p["color"])}" aria-label="Color for {h(p["name"])}" '
                 f'data-autosubmit></form>')
        out.append(named_row("people", p, back, f'<a href="/?p={p["id"]}">{n} to do</a>', "", box,
                             me + color, end=minus_link(f'/people?ask=delete:{p["id"]}#p{p["id"]}',
                                                            f'Remove {p["name"]}')))
    me = data["person"].get(req.me)
    hint = (f"On this phone you are <b>{h(me['name'])}</b>." if me else
            "<b>Who are you?</b> Tap “This is me” next to your name (once per phone), "
            "so everyone sees who asked and who got it.")
    body = (quick_box("/people/new", "name", "Add a person: Papa, Mom…", "Add", back=back)
            + named_list(hint, "".join(out), "Nobody yet. Add your team above."))
    return page(req, data, "Team", body, "people")


# ---- login -------------------------------------------------------------

def login_page(error=""):
    body = (note(h(error), "err") if error else "") + quick_box(
        "/login", "password", "Team password", "Open", input_type="password",
        hint="Type the team password (once per phone).")
    return frame("Sign in", body, sub="Team only")
