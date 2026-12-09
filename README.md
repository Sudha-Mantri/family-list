# Family List

One shared list for the family: groceries, errands, travel packing, anything.
Add an item once, then mark it **Needed** and check it off as **Got** as many times as you like. Every step is dated, so you can always see *"when did we last buy milk?"*

Full requirements: [REQUIREMENTS.md](REQUIREMENTS.md)

## Run it

Needs only Python 3.9 or newer. There is nothing to install.

```bash
python3 app.py
```

Open http://localhost:8000. To use it from a phone on the same Wi-Fi, open `http://<this-computer's-IP>:8000`, then use Share → **Add to Home Screen**.

| Setting (optional) | What it does |
|---|---|
| `FAMILY_PASSWORD=...` | Everyone types it once per phone. **Set this before putting it on the internet.** |
| `PORT=8000` | Which port to listen on |
| `FAMILY_DB=data/family.db` | Where the data file lives |

```bash
FAMILY_PASSWORD=ourSecret PORT=8000 python3 app.py
```

## How it is built: 3 layers

```
 Phone / computer browser
          │  plain HTML5 pages + one CSS file (no JavaScript needed)
          ▼
 ┌──────────────────────────────────────────────────────────────┐
 │ 3. GUI      views.py          builds the pages               │
 │             static/styles.css  all the looks, in one file     │
 │             static/tiny.js     optional extras: auto-refresh, │
 │                                remember collapsed groups      │
 ├──────────────────────────────────────────────────────────────┤
 │ 2. MIDDLE   app.py            web server: reads the request,  │
 │                               calls db.py, sends a page back  │
 ├──────────────────────────────────────────────────────────────┤
 │ 1. DATA     db.py             the only file that touches data │
 │             data/family.db     SQLite, one file               │
 └──────────────────────────────────────────────────────────────┘
```

- **Why SQLite?** It's one file and needs no setup. Search is fast, two people can change the list at the same time safely, and backing up means copying a single file.
- **Why no JavaScript framework?** Every button is a normal link or form, so the pages work in any browser. `tiny.js` is optional; without it you only lose auto-refresh.
- **"Double purposeful."** Tapping **＋** or **✓** only opens a small *"Are you sure?"* box. The second tap (**Yes**) does it, and an **Undo** shows for a few minutes after.

## Adding to it (all code is shared, never copied)

`views.py` is in two parts:

- **Part A: building blocks.** These are `frame` (the page), `button_form`, `confirm` (the "Are you sure?" box), `quick_box` (input + button, used by every input box), `small_input`, `section_title`, `chip`, `creator_badge`, `owner_badge`, `list_box`, `item_row` (cart/list rows), `bought_row` (bought rows) and `named_row`.
- **Part B: pages.** Each page is built only from those blocks.

`styles.css` defines each look **once**: one `.btn` (with `.go`, `.ghost`, `.mini` and `.red`), one input style and one `.box`. Colors and sizes are at the top of the file.

**Example: add a new action, such as "Remind Papa".**
1. In `db.py`, add a function that changes the data, and return the event ids if it should be undoable.
2. In `app.py` → `act()`, add a branch for the new URL, such as `/item/<id>/remind`.
3. In `views.py`, add the button with the existing `button_form(...)`, or wrap it in `confirm(...)` if it needs a second tap.

**Data tables** (`db.py`): `people`, `tags`, `items`, `item_tags` (many tags per item), and `events` (the history; nothing is deleted from it).

## Backups

```bash
python3 app.py export > backup.json      # full readable backup
python3 app.py import backup.json        # restore into an empty database
```

You can also use the **⬇ Download a backup** link on the Family tab. `data/` is in `.gitignore`, so the family's list never goes to GitHub, only the code does.

## Putting it online for the family

Choose one:
- **At home:** run it on an always-on Mac, PC or Raspberry Pi. To reach it away from home Wi-Fi, use [Tailscale](https://tailscale.com) (free and private).
- **In the cloud:** use a small VPS or a host like Fly.io or Railway. Set `FAMILY_PASSWORD`, use HTTPS, and keep `data/` on a persistent disk.
