"""
Copyright:   © 2026 Magnata, Inc. All rights reserved.
File:        db.py
Author:      Sudha Mantri
Company:     Magnata, Inc.
Date:        2026-12-09
Version:     1.0
Description: LAYER 1: DATA. Everything that touches the SQLite file lives here.
             No HTML and no web code. Every change is one transaction, and it
             bumps a version number so open pages know to refresh.
"""
import json
import os
import re
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone

ROOT = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.environ.get("FAMILY_DB", os.path.join(ROOT, "data", "family.db"))
UNDO_WINDOW = timedelta(minutes=5)
DEFAULT_NEEDED_BY = timedelta(days=7)   # no date given -> needed within a week
COLORS = ["#e4572e", "#2e86ab", "#3bb273", "#f2a541", "#8e5cd9",
          "#d6457a", "#17a2b8", "#7a8b99", "#c47f17", "#4361ee"]

SCHEMA = """
CREATE TABLE IF NOT EXISTS people(
  id INTEGER PRIMARY KEY,
  name TEXT NOT NULL UNIQUE COLLATE NOCASE,
  color TEXT);
CREATE TABLE IF NOT EXISTS tags(
  id INTEGER PRIMARY KEY,
  name TEXT NOT NULL UNIQUE COLLATE NOCASE,
  color TEXT,
  kind TEXT NOT NULL DEFAULT 'category');   -- shop | category | project
CREATE TABLE IF NOT EXISTS tag_types(
  key TEXT PRIMARY KEY,                       -- shop, category, project, family, …
  name TEXT NOT NULL UNIQUE COLLATE NOCASE,   -- Shop
  plural TEXT NOT NULL,                       -- Shops
  icon TEXT NOT NULL DEFAULT '🏷️',
  hint TEXT NOT NULL DEFAULT '',
  example TEXT NOT NULL DEFAULT '',
  sort INTEGER NOT NULL DEFAULT 0,
  special INTEGER NOT NULL DEFAULT 0);        -- 1 = Family: its tags are the people
INSERT OR IGNORE INTO tag_types VALUES
  ('shop', 'Store', 'Stores', '🏬', 'Where you buy things. Tap 🛒 to shop one store.',
   'Costco, Target, Indian store…', 1, 0),
  ('category', 'Category', 'Categories', '📂', 'What kind of thing it is.',
   'Vegetables, Dairy, Household…', 2, 0),
  ('project', 'Project', 'Projects', '🎯', 'A bigger goal with its own to-dos.',
   'Wedding, Coding, Trip to India…', 3, 0),
  ('family', 'Team', 'Team', '👪', 'The people: who asked and who gets it. Managed on the Team tab.',
   '', 4, 1);
CREATE TABLE IF NOT EXISTS items(
  id INTEGER PRIMARY KEY,
  name TEXT NOT NULL UNIQUE COLLATE NOCASE,
  notes TEXT NOT NULL DEFAULT '',
  quantity TEXT NOT NULL DEFAULT '',
  status TEXT NOT NULL DEFAULT 'listed' CHECK(status IN ('listed','needed')),
  assigned_to INTEGER REFERENCES people(id) ON DELETE SET NULL,
  requested_at TEXT,
  requested_by INTEGER REFERENCES people(id) ON DELETE SET NULL,
  request_note TEXT NOT NULL DEFAULT '',
  due TEXT,
  priority INTEGER,              -- 1 (top) .. 3, or NULL = none
  organic INTEGER NOT NULL DEFAULT 0,
  starred INTEGER NOT NULL DEFAULT 0,   -- ☆ a favorite
  archived INTEGER NOT NULL DEFAULT 0,
  created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS item_tags(
  item_id INTEGER NOT NULL REFERENCES items(id) ON DELETE CASCADE,
  tag_id INTEGER NOT NULL REFERENCES tags(id) ON DELETE CASCADE,
  PRIMARY KEY(item_id, tag_id));
CREATE TABLE IF NOT EXISTS events(
  id INTEGER PRIMARY KEY,
  item_id INTEGER NOT NULL REFERENCES items(id) ON DELETE CASCADE,
  type TEXT NOT NULL,            -- needed | done | cancelled | assigned
  by_person INTEGER REFERENCES people(id) ON DELETE SET NULL,
  at TEXT NOT NULL,
  note TEXT NOT NULL DEFAULT '',
  prev TEXT,                     -- item state before, for Undo
  undone INTEGER NOT NULL DEFAULT 0);
CREATE INDEX IF NOT EXISTS events_item ON events(item_id, type, at);
-- the Todo entry's OWN project/event tags (this time only); the item's own tags are its defaults
CREATE TABLE IF NOT EXISTS todo_tags(
  item_id INTEGER NOT NULL REFERENCES items(id) ON DELETE CASCADE,
  tag_id INTEGER NOT NULL REFERENCES tags(id) ON DELETE CASCADE,
  PRIMARY KEY(item_id, tag_id));
CREATE TABLE IF NOT EXISTS meta(k TEXT PRIMARY KEY, v TEXT);
INSERT OR IGNORE INTO meta VALUES('version','0');
"""

SNAP = ("status", "assigned_to", "requested_at", "requested_by", "request_note", "due", "priority")


class UserError(Exception):
    """A problem to show the person, e.g. 'Name is required'."""


# ------------------------------------------------------------ basics

def now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def connect():
    os.makedirs(os.path.dirname(DB_PATH) or ".", exist_ok=True)
    db = sqlite3.connect(DB_PATH, timeout=15, isolation_level=None, check_same_thread=False)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys=ON")
    return db   # no WAL: on the website's network disk it made every open create + delete 2 files (slow)


def init():
    db = connect()
    db.execute("PRAGMA journal_mode=DELETE")   # plain mode (stored in the file); reads need no extra files
    db.executescript(SCHEMA)
    # upgrade older files in place
    if "kind" not in [r[1] for r in db.execute("PRAGMA table_info(tags)")]:
        db.execute("ALTER TABLE tags ADD COLUMN kind TEXT NOT NULL DEFAULT 'category'")
    if "priority" not in [r[1] for r in db.execute("PRAGMA table_info(items)")]:
        db.execute("ALTER TABLE items ADD COLUMN priority INTEGER")
    if "organic" not in [r[1] for r in db.execute("PRAGMA table_info(items)")]:
        db.execute("ALTER TABLE items ADD COLUMN organic INTEGER NOT NULL DEFAULT 0")
    if "starred" not in [r[1] for r in db.execute("PRAGMA table_info(items)")]:
        db.execute("ALTER TABLE items ADD COLUMN starred INTEGER NOT NULL DEFAULT 0")
    # item DEFAULTS for Todo (owner / priority); the plain columns are the Todo entry's own
    cols = [r[1] for r in db.execute("PRAGMA table_info(items)")]
    if "default_owner" not in cols:
        db.execute("ALTER TABLE items ADD COLUMN default_owner INTEGER REFERENCES people(id) ON DELETE SET NULL")
    if "default_priority" not in cols:
        db.execute("ALTER TABLE items ADD COLUMN default_priority INTEGER")
    db.execute("UPDATE tag_types SET name='Store', plural='Stores' WHERE key='shop' AND name='Shop'")
    # "Family" people type is now called "Team"
    db.execute("UPDATE tag_types SET name='Team', plural='Team', icon='👪', "
               "hint='The people: who asked and who gets it. Managed on the Team tab.' "
               "WHERE key='family' AND name='Family'")
    # owner / priority / date only mean something while an item is on Todo
    db.execute("UPDATE items SET assigned_to=NULL, priority=NULL, due=NULL "
               "WHERE status<>'needed' AND (assigned_to IS NOT NULL OR priority IS NOT NULL OR due IS NOT NULL)")
    db.commit()
    db.close()


def prio(v):
    """'1'..'3' -> 1..3; anything else -> None (no priority)."""
    v = str(v or "").strip().lstrip("!")
    return int(v) if v in ("1", "2", "3") else None


def due_or_none(v):
    v = str(v or "").strip()
    return v if re.fullmatch(r"\d{4}-\d{2}-\d{2}", v) else None


@contextmanager
def tx(db):
    """One change = one transaction, and the version goes up by one."""
    db.execute("BEGIN IMMEDIATE")
    try:
        yield
        db.execute("UPDATE meta SET v=CAST(v AS INTEGER)+1 WHERE k='version'")
        db.execute("COMMIT")
    except BaseException:
        db.execute("ROLLBACK")
        raise


def clean(s, field="Name", max_len=200, required=True):
    s = re.sub(r"\s+", " ", str(s or "")).strip()[:max_len]
    if required and not s:
        raise UserError(f"{field} is required.")
    return s


def rows(cur):
    return [dict(r) for r in cur.fetchall()]


def version(db):
    return int(db.execute("SELECT v FROM meta WHERE k='version'").fetchone()[0])


# ------------------------------------------------------------ reading

def load(db):
    """Everything the pages need, in one go (a family list is small)."""
    items = rows(db.execute("""
      SELECT i.*,
        (SELECT group_concat(tag_id) FROM item_tags WHERE item_id=i.id) AS tag_ids,
        (SELECT group_concat(tag_id) FROM todo_tags WHERE item_id=i.id) AS todo_tag_ids,
        (SELECT at FROM events e WHERE e.item_id=i.id AND e.type='done' AND e.undone=0
           ORDER BY at DESC, id DESC LIMIT 1) AS last_done_at,
        (SELECT by_person FROM events e WHERE e.item_id=i.id AND e.type='done' AND e.undone=0
           ORDER BY at DESC, id DESC LIMIT 1) AS last_done_by,
        (SELECT id FROM events e WHERE e.item_id=i.id AND e.type='done' AND e.undone=0
           ORDER BY at DESC, id DESC LIMIT 1) AS last_done_id,
        (SELECT count(*) FROM events e WHERE e.item_id=i.id AND e.type='done' AND e.undone=0) AS times_bought
      FROM items i ORDER BY name COLLATE NOCASE"""))
    for it in items:
        it["tag_ids"] = [int(x) for x in (it["tag_ids"] or "").split(",") if x]
        it["todo_tag_ids"] = [int(x) for x in (it["todo_tag_ids"] or "").split(",") if x]
    people = rows(db.execute("SELECT * FROM people ORDER BY name COLLATE NOCASE"))
    tags = rows(db.execute("SELECT * FROM tags ORDER BY name COLLATE NOCASE"))
    types = rows(db.execute("SELECT * FROM tag_types ORDER BY sort, name"))
    cleared = db.execute("SELECT v FROM meta WHERE k='cleared_at'").fetchone()
    return {"items": items, "people": people, "tags": tags, "types": types,
            "person": {p["id"]: p for p in people}, "tag": {t["id"]: t for t in tags},
            "version": version(db), "cleared_at": cleared["v"] if cleared else ""}


def clear_bought(db):
    """'Clear bought': crossed-out items bought before now leave the Needed list."""
    db.execute("INSERT OR REPLACE INTO meta VALUES('cleared_at', ?)", (now(),))


def get_item(db, item_id):
    r = db.execute("SELECT * FROM items WHERE id=?", (item_id,)).fetchone()
    if not r:
        raise UserError("That item no longer exists.")
    return dict(r)


def history(db, item_id):
    return rows(db.execute(
        "SELECT id,type,by_person,at,note FROM events WHERE item_id=? AND undone=0 "
        "ORDER BY at DESC, id DESC LIMIT 200", (item_id,)))


def bought_log(db, days=30):
    """Everything bought in the last N days, newest first (for the Bought tab)."""
    since = (datetime.now(timezone.utc) - timedelta(days=days)).strftime("%Y-%m-%dT%H:%M:%SZ")
    return rows(db.execute(
        "SELECT e.id, e.at, e.by_person, e.prev, i.id AS item_id, i.name, i.quantity, i.status "
        "FROM events e JOIN items i ON i.id=e.item_id "
        "WHERE e.type='done' AND e.undone=0 AND e.at>=? ORDER BY e.at DESC, e.id DESC", (since,)))


def done_since(db, tag, since_utc):
    """Items with this tag checked off since a time (for 'Got today' in shop mode)."""
    return rows(db.execute(
        "SELECT e.id, e.at, e.by_person, i.name, i.id AS item_id FROM events e "
        "JOIN items i ON i.id=e.item_id JOIN item_tags t ON t.item_id=i.id "
        "WHERE t.tag_id=? AND e.type='done' AND e.undone=0 AND e.at>=? ORDER BY e.at DESC",
        (tag, since_utc)))


# ------------------------------------------------------------ helpers for writes

def tag_id(db, name, kind=None):
    """Find or make a label. kind: 'shop' (Costco…), 'category' (Vegetables…) or 'project' (Wedding…)."""
    name = clean(name, "Name", 60)
    r = db.execute("SELECT id FROM tags WHERE name=?", (name,)).fetchone()
    if r:
        return r["id"]
    n = db.execute("SELECT COUNT(*) FROM tags").fetchone()[0]
    return db.execute("INSERT INTO tags(name,color,kind) VALUES(?,?,?)",
                      (name, COLORS[n % len(COLORS)], kind_or_default(db, kind))).lastrowid


def kind_or_default(db, kind):
    """A real (non-Family) tag type key, or 'category'."""
    ok = db.execute("SELECT 1 FROM tag_types WHERE key=? AND special=0", (kind or "",)).fetchone()
    return kind if ok else "category"


def person_or_none(db, pid):
    if pid in (None, "", "0", 0):
        return None
    r = db.execute("SELECT id FROM people WHERE id=?", (int(pid),)).fetchone()
    return r["id"] if r else None


def add_tags(db, item_id, names, kind=None):
    """Put tags on an item. ONE tag per type: a new shop replaces the old shop, etc."""
    for n in names or []:
        if clean(n, required=False):
            tid = tag_id(db, n, kind)
            # ONE store, ONE category per item; projects and events: as many as you like
            db.execute("DELETE FROM item_tags WHERE item_id=? AND tag_id IN "
                       "(SELECT id FROM tags WHERE kind=(SELECT kind FROM tags WHERE id=?) AND id<>? "
                       " AND kind NOT IN ('project','event'))",
                       (item_id, tid, tid))
            db.execute("INSERT OR IGNORE INTO item_tags VALUES(?,?)", (item_id, tid))


def set_place(db, item_id, values, old="", todo_only=False):
    """A row's quick box. values = {kind: name}. Store/Category (…): ONE per item, replaced.
    Project/Event: the tapped one (old) is swapped for the new one (or dropped if none).
    todo_only (tapped on a Todo row): projects/events change that Todo entry only; Items keeps its own."""
    for kind, name in values.items():
        if kind in TODO_KINDS:   # same code as Select → Apply
            set_multi(db, item_id, kind, add=[name], drop=[old or ""], todo_only=todo_only)
            continue
        db.execute("DELETE FROM item_tags WHERE item_id=? AND tag_id IN (SELECT id FROM tags WHERE kind=?)",
                   (item_id, kind))
        if clean(name, required=False):
            db.execute("INSERT OR IGNORE INTO item_tags VALUES(?,?)", (item_id, tag_id(db, name, kind)))


def set_multi(db, item_id, kind, add=(), drop=(), copy=False, todo_only=False):
    """Projects/Events — the ONE code for the row dropdowns and Select → Apply.
    Items is the master: an item on Todo now gets the same add / drop on its current Todo entry.
    copy=True (Apply): its existing projects/events also go onto its Todo entry.
    todo_only=True (a Todo row's chip): just that Todo entry; Items keeps its own."""
    tables = ("todo_tags",) if todo_only else \
        ("item_tags", "todo_tags") if get_item(db, item_id)["status"] == "needed" else ("item_tags",)
    for n in drop:
        for tb in tables:
            db.execute(f"DELETE FROM {tb} WHERE item_id=? AND tag_id IN (SELECT id FROM tags WHERE kind=? AND name=?)",
                       (item_id, kind, n))
    for n in add:
        if clean(n, required=False):
            for tb in tables:
                db.execute(f"INSERT OR IGNORE INTO {tb} VALUES(?,?)", (item_id, tag_id(db, n, kind)))
    if copy and len(tables) == 2:
        db.execute("INSERT OR IGNORE INTO todo_tags SELECT it.item_id, it.tag_id FROM item_tags it "
                   "JOIN tags t ON t.id=it.tag_id WHERE it.item_id=? AND t.kind=?", (item_id, kind))


def log(db, item_id, typ, person, note="", prev=None):
    return db.execute(
        "INSERT INTO events(item_id,type,by_person,at,note,prev) VALUES(?,?,?,?,?,?)",
        (item_id, typ, person, now(), note or "", json.dumps(prev) if prev else None)).lastrowid


def snapshot(item, db=None):
    snap = {k: item[k] for k in SNAP}
    if db is not None:   # the Todo entry's own project/event tags, so Undo and history keep them
        snap["todo_tags"] = [r[0] for r in db.execute("SELECT tag_id FROM todo_tags WHERE item_id=?", (item["id"],))]
    return snap


TODO_KINDS = ("project", "event")   # tag types that belong to the Todo entry (item has them as defaults)


# ------------------------------------------------------------ item actions
# Each returns a list of event ids (for Undo).

def add_item(db, name, tags=(), assigned_to=None, need=False, person=None, note="",
             priority=None, due=None, quantity=None):
    """Add an item, or reuse it if the name already exists (never duplicates)."""
    name = clean(name)
    r = db.execute("SELECT id FROM items WHERE name=?", (name,)).fetchone()
    if r:
        item_id = r["id"]
        db.execute("UPDATE items SET archived=0 WHERE id=?", (item_id,))
    else:
        item_id = db.execute("INSERT INTO items(name,created_at) VALUES(?,?)",
                             (name, now())).lastrowid
    add_tags(db, item_id, tags)
    who = person_or_none(db, assigned_to)
    if who:
        db.execute("UPDATE items SET assigned_to=? WHERE id=?", (who, item_id))
    if prio(priority):
        db.execute("UPDATE items SET priority=? WHERE id=?", (prio(priority), item_id))
    evs = need_item(db, item_id, person, note, due_or_none(due), quantity) if need else []
    return item_id, evs


def need_item(db, item_id, person, note="", due=None, quantity=None):
    it = get_item(db, item_id)
    if quantity is not None and clean(quantity, max_len=50, required=False):
        db.execute("UPDATE items SET quantity=? WHERE id=?", (clean(quantity, max_len=50), item_id))
    if it["status"] == "needed":
        return []                        # already needed: never a duplicate
    due = due_or_none(due) or (datetime.now().astimezone().date() + DEFAULT_NEEDED_BY).isoformat()
    db.execute("UPDATE items SET status='needed', requested_at=?, requested_by=?, "
               "request_note=?, due=?, archived=0, "
               "assigned_to=COALESCE(assigned_to, default_owner), priority=COALESCE(priority, default_priority) "
               "WHERE id=?",
               (now(), person, clean(note, max_len=300, required=False), due, item_id))
    # the new Todo entry starts with the item's default projects/events
    db.execute("DELETE FROM todo_tags WHERE item_id=?", (item_id,))
    db.execute("INSERT OR IGNORE INTO todo_tags SELECT it.item_id, it.tag_id FROM item_tags it "
               "JOIN tags t ON t.id=it.tag_id WHERE it.item_id=? AND t.kind IN ('project','event')", (item_id,))
    return [log(db, item_id, "needed", person, note, snapshot(it, db))]


def done_item(db, item_id, person):
    it = get_item(db, item_id)
    db.execute("UPDATE items SET status='listed', requested_at=NULL, requested_by=NULL, "
               "request_note='', due=NULL, assigned_to=NULL, priority=NULL WHERE id=?", (item_id,))
    snap = snapshot(it, db)
    db.execute("DELETE FROM todo_tags WHERE item_id=?", (item_id,))
    return [log(db, item_id, "done", person, "", snap)]


def cancel_item(db, item_id, person):
    it = get_item(db, item_id)
    if it["status"] != "needed":
        return []
    db.execute("UPDATE items SET status='listed', requested_at=NULL, requested_by=NULL, "
               "request_note='', due=NULL, assigned_to=NULL, priority=NULL WHERE id=?", (item_id,))
    snap = snapshot(it, db)
    db.execute("DELETE FROM todo_tags WHERE item_id=?", (item_id,))
    return [log(db, item_id, "cancelled", person, "", snap)]


def assign_item(db, item_id, assigned_to, person):
    it = get_item(db, item_id)
    new = person_or_none(db, assigned_to)
    if new == it["assigned_to"]:
        return []
    db.execute("UPDATE items SET assigned_to=? WHERE id=?", (new, item_id))
    return [log(db, item_id, "assigned", person, str(new or ""), snapshot(it))]


def rename_item(db, item_id, name):
    """Quick rename (the ✎ on a row)."""
    get_item(db, item_id)
    name = clean(name)
    if db.execute("SELECT 1 FROM items WHERE name=? AND id<>?", (name, item_id)).fetchone():
        raise UserError(f'"{name}" already exists. Pick another name.')
    db.execute("UPDATE items SET name=? WHERE id=?", (name, item_id))
    return name


def toggle_star(db, item_id):
    """The ☆ on a row: favorite on/off (shows on the Faves tab)."""
    db.execute("UPDATE items SET starred=1-starred WHERE id=?", (item_id,))
    return bool(get_item(db, item_id)["starred"])


def toggle_organic(db, item_id):
    """The 🌿 on a row: organic on/off."""
    db.execute("UPDATE items SET organic=1-organic WHERE id=?", (item_id,))
    return bool(get_item(db, item_id)["organic"])


def save_item(db, item_id, name, quantity, notes, tags, assigned_to, person,
              priority=None, due=None, new_tags=None, organic=False, request_note=None):
    """The item page's Save. Store/Category/name/notes/organic = the ITEM.
    Owner/priority/projects/events = the Todo entry while it's on Todo, else the item's defaults."""
    it = get_item(db, item_id)
    on_todo = it["status"] == "needed"
    name = clean(name)
    if db.execute("SELECT 1 FROM items WHERE name=? AND id<>?", (name, item_id)).fetchone():
        raise UserError(f'"{name}" already exists. Pick another name.')
    db.execute("UPDATE items SET name=?, notes=? WHERE id=?",   # organic: no longer used
               (name, clean(notes, max_len=1000, required=False), item_id))
    if on_todo:
        db.execute("UPDATE items SET quantity=?, priority=?, due=? WHERE id=?",
                   (clean(quantity, max_len=60, required=False), prio(priority), due_or_none(due), item_id))
        if request_note is not None:   # the Todo entry's own note (this time only)
            db.execute("UPDATE items SET request_note=? WHERE id=?",
                       (clean(request_note, max_len=300, required=False), item_id))
    else:
        db.execute("UPDATE items SET default_priority=?, default_owner=? WHERE id=?",
                   (prio(priority), person_or_none(db, assigned_to), item_id))
    # resolve every ticked / typed tag to (id, kind)
    picked = []
    for n in tags or []:
        if clean(n, required=False):
            picked.append(tag_id(db, n))
    for kind, names in (new_tags or {}).items():
        for n in names:
            if clean(n, required=False):
                picked.append(tag_id(db, n, kind))
    kind_of = {r[0]: r[1] for r in db.execute("SELECT id, kind FROM tags")}
    # ONE store, ONE category (…) per item: a typed new one wins over the dropdown
    one = {}
    for t in picked:
        if kind_of.get(t) not in TODO_KINDS:
            one[kind_of.get(t)] = t
    item_part = list(one.values())
    todo_part = [t for t in picked if kind_of.get(t) in TODO_KINDS]
    db.execute("DELETE FROM item_tags WHERE item_id=? AND tag_id IN "
               "(SELECT id FROM tags WHERE kind NOT IN ('project','event'))", (item_id,))
    for t in item_part:
        db.execute("INSERT OR IGNORE INTO item_tags VALUES(?,?)", (item_id, t))
    table = "todo_tags" if on_todo else "item_tags"
    db.execute(f"DELETE FROM {table} WHERE item_id=? AND tag_id IN "
               "(SELECT id FROM tags WHERE kind IN ('project','event'))", (item_id,))
    for t in todo_part:
        db.execute(f"INSERT OR IGNORE INTO {table} VALUES(?,?)", (item_id, t))
    return assign_item(db, item_id, assigned_to, person) if on_todo else []


def archive_item(db, item_id, archived):
    get_item(db, item_id)
    db.execute("UPDATE items SET archived=? WHERE id=?", (1 if archived else 0, item_id))
    return []


def delete_item(db, item_id):
    db.execute("DELETE FROM items WHERE id=?", (item_id,))
    return []


def undo(db, event_ids):
    cutoff = (datetime.now(timezone.utc) - UNDO_WINDOW).strftime("%Y-%m-%dT%H:%M:%SZ")
    n = 0
    for eid in sorted(event_ids, reverse=True):
        ev = db.execute("SELECT * FROM events WHERE id=? AND undone=0", (eid,)).fetchone()
        if not ev or not ev["prev"] or ev["at"] < cutoff:
            continue
        prev = json.loads(ev["prev"])
        db.execute(f"UPDATE items SET {', '.join(k + '=?' for k in SNAP)} WHERE id=?",
                   (*[prev.get(k) for k in SNAP], ev["item_id"]))
        if "todo_tags" in prev:
            db.execute("DELETE FROM todo_tags WHERE item_id=?", (ev["item_id"],))
            for tid in prev["todo_tags"]:
                db.execute("INSERT OR IGNORE INTO todo_tags VALUES(?,?)", (ev["item_id"], tid))
        db.execute("UPDATE events SET undone=1 WHERE id=?", (eid,))
        n += 1
    if not n:
        raise UserError("Too late to undo (5 minutes).")
    return n


def unbuy(db, event_id, person):
    """↩ Back in cart from Done: forget that purchase and put the item back on the list."""
    ev = db.execute("SELECT * FROM events WHERE id=? AND type='done'", (event_id,)).fetchone()
    if not ev:
        raise UserError("That purchase is gone.")
    db.execute("UPDATE events SET undone=1 WHERE id=?", (event_id,))
    return need_item(db, ev["item_id"], person)


def bulk_item(db, item_id, one, add, drop, owner="", priority="", quantity="", notes=""):
    """Select mode on Items → Apply, for ONE ticked item. Empty = keep as is.
    one  = {store/category kind: name} → replaces that one (same as the row's quick dropdown)
    add / drop = {project/event kind: [names]} → added to / taken off the item (others stay)
    owner / priority → the item's defaults for Todo ("0" = Anyone / normal)."""
    set_place(db, item_id, {k: v for k, v in one.items() if v})
    for k in TODO_KINDS:   # same code as the row dropdown
        set_multi(db, item_id, k, add=add.get(k, ()), drop=drop.get(k, ()), copy=True)
    if owner != "":
        db.execute("UPDATE items SET default_owner=? WHERE id=?", (person_or_none(db, owner if owner != "0" else None), item_id))
    if priority != "":
        db.execute("UPDATE items SET default_priority=? WHERE id=?", (prio(priority), item_id))
    if clean(quantity, required=False):
        db.execute("UPDATE items SET quantity=? WHERE id=?", (clean(quantity, max_len=50), item_id))
    if clean(notes, required=False):
        db.execute("UPDATE items SET notes=? WHERE id=?", (clean(notes, max_len=1000), item_id))


def star_many(db, item_ids):
    """☆ Favorite in Select mode: star them all — or, if every one is already starred, unstar them."""
    q = ",".join("?" * len(item_ids))
    all_on = db.execute(f"SELECT COUNT(*) FROM items WHERE starred=1 AND id IN ({q})", item_ids).fetchone()[0] == len(item_ids)
    db.execute(f"UPDATE items SET starred=? WHERE id IN ({q})", [0 if all_on else 1] + list(item_ids))
    return not all_on


# ------------------------------------------------------------ tags

def rename_tag(db, tid, name):
    name = clean(name, "Tag", 60)
    other = db.execute("SELECT id FROM tags WHERE name=? AND id<>?", (name, tid)).fetchone()
    if other:   # renaming onto an existing tag merges the two
        db.execute("INSERT OR IGNORE INTO item_tags SELECT item_id, ? FROM item_tags WHERE tag_id=?",
                   (other["id"], tid))
        db.execute("DELETE FROM tags WHERE id=?", (tid,))
        return "merged"
    db.execute("UPDATE tags SET name=? WHERE id=?", (name, tid))
    return "renamed"


def set_tag_kind(db, tid, kind):
    db.execute("UPDATE tags SET kind=? WHERE id=?", (kind_or_default(db, kind), tid))


def add_tag_type(db, name, icon=""):
    """A new kind of tag, e.g. 'Place' (Home, Office) or 'Event' (Diwali)."""
    name = clean(name, "Type name", 30)
    key = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") or "type"
    if db.execute("SELECT 1 FROM tag_types WHERE key=? OR name=?", (key, name)).fetchone():
        raise UserError(f'"{name}" already exists.')
    sort = db.execute("SELECT COALESCE(MAX(sort),0)+1 FROM tag_types WHERE special=0").fetchone()[0]
    db.execute("INSERT INTO tag_types(key,name,plural,icon,sort) VALUES(?,?,?,?,?)",
               (key, name, name if name.endswith("s") else name + "s", clean(icon, max_len=4, required=False) or "🏷️", sort))


def delete_tag_type(db, key):
    """Remove a tag type; its tags move to Category. Family and Category stay."""
    if key in ("category", "family"):
        raise UserError("That type can’t be removed.")
    db.execute("UPDATE tags SET kind='category' WHERE kind=?", (key,))
    db.execute("DELETE FROM tag_types WHERE key=? AND special=0", (key,))


def delete_tag(db, tid):
    db.execute("DELETE FROM tags WHERE id=?", (tid,))


def need_all(db, tid, person):
    ids = [r[0] for r in db.execute(
        "SELECT i.id FROM items i JOIN item_tags t ON t.item_id=i.id "
        "WHERE t.tag_id=? AND i.archived=0 AND i.status='listed'", (tid,))]
    return [e for i in ids for e in need_item(db, i, person)]


# ------------------------------------------------------------ people

def add_person(db, name):
    name = clean(name, "Name", 40)
    r = db.execute("SELECT id FROM people WHERE name=?", (name,)).fetchone()
    if r:
        return r["id"]
    n = db.execute("SELECT COUNT(*) FROM people").fetchone()[0]
    return db.execute("INSERT INTO people(name,color) VALUES(?,?)",
                      (name, COLORS[(n + 3) % len(COLORS)])).lastrowid


def rename_person(db, pid, name):
    name = clean(name, "Name", 40)
    if db.execute("SELECT 1 FROM people WHERE name=? AND id<>?", (name, pid)).fetchone():
        raise UserError(f'"{name}" already exists.')
    db.execute("UPDATE people SET name=? WHERE id=?", (name, pid))


def recolor_person(db, pid, color):
    if not re.fullmatch(r"#[0-9A-Fa-f]{6}", color or ""):
        raise UserError("Pick a color.")
    db.execute("UPDATE people SET color=? WHERE id=?", (color.upper(), pid))


def delete_person(db, pid):
    db.execute("DELETE FROM people WHERE id=?", (pid,))


# ------------------------------------------------------------ backup

TABLES = ("tag_types", "people", "tags", "items", "item_tags", "events")


def export_all(db):
    out = {"format": "family-list/1", "exported_at": now()}
    for t in TABLES:
        out[t] = rows(db.execute(f"SELECT * FROM {t} ORDER BY rowid"))
    return out


def import_all(db, data):
    if db.execute("SELECT COUNT(*) FROM items").fetchone()[0]:
        raise UserError("The database already has items. Import only into an empty one.")
    with tx(db):
        for t in TABLES:
            for r in data.get(t, []):
                cols = list(r)
                db.execute(f"INSERT OR REPLACE INTO {t}({','.join(cols)}) VALUES({','.join('?' * len(cols))})",
                           [r[c] for c in cols])
