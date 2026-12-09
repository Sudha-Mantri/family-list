# Family List: Requirements

> One shared list for the whole family: groceries, errands, travel packing, anything.
> It replaces scribbled notes and texts like "buy tomatoes", "go to laundry" and "remember to pack the passport".

---

## 1. The big idea

**Every item is reusable.** "Tomatoes" is not written down and then thrown away. It lives in the family's list forever, and over time it moves through these states:

```
   [ In the list ]  --"Need it" (confirmed, dated)-->  [ NEEDED ]
          ^                                                |
          |                                                |
          +------"Done / Bought" (confirmed, dated)--------+
                         (a history record is kept)
```

- The **list** holds everything the family has ever needed: tomatoes, milk, passport, laundry.
- When you need something, you **request** it. It becomes *Needed*, with the date and your name.
- When someone buys or does it, they **check it off**. It goes back to the list, and the purchase is saved in its **history**.
- Because nothing is deleted, the app can always answer **"When did we last buy milk?"**

This works the same way for groceries ("tomatoes"), errands ("laundry") and travel ("pack passport"). They are all just items.

---

## 2. Words used in this document

| Word | Meaning |
|---|---|
| **Item** | One thing: "Tomatoes", "Laundry", "Pack passport". |
| **Tag** | A label on an item. An item can have many tags: `Lotte`, `Costco`, `Grocery`, `Travel`, `Pharmacy`. |
| **Person** | A family member: Papa, Mom, a child. Items can be assigned to a person. |
| **Request** | Marking an item as *Needed* ("please buy this"). |
| **Done** | Checking off a needed item ("bought it" or "did it"). |
| **History** | The dated log of every request and every Done for an item. |

---

## 3. Functional requirements

### 3.1 Items
- **R1.** Anyone in the family can add an item by typing its name. Nothing else is required.
- **R2.** An item can also have optional **notes** ("the vine ones", "2 lbs"), a **quantity**, any number of **tags**, and an **assigned person**.
- **R3.** When you type a name that already exists ("tom…" while "Tomatoes" is in the list), the app shows the existing item first, **so the same item is never created twice**. Tap it to request it.
- **R4.** Items can be renamed, edited, archived (hidden) or deleted. Deleting asks for confirmation, and archiving is the default.

### 3.2 Requesting ("Please buy / please do"): deliberate, never by accident
- **R5.** Requesting an item takes **a deliberate action**. One accidental tap must never do it. Either of these patterns is acceptable:
  - **Press and hold** for about 1 second, with a fill animation, **or**
  - **Tap, then confirm** ("Request Tomatoes?" → **Yes**).
- **R6.** Each request records the **date and time** and **who asked**. Example: *"Needed: Mom, Mon 8 Dec, 9:14 am"*.
- **R7.** A request may include a note or a due date ("by Friday").
- **R8.** Requesting an item that is already Needed does nothing. It never creates a duplicate.

### 3.3 Checking off ("Bought / Done"): also deliberate
- **R9.** Checking off takes the same **deliberate action** as R5: hold or confirm.
- **R10.** Each Done records the **date and time** and **who did it**. Example: *"Bought: Papa, Tue 9 Dec, 6:02 pm"*.
- **R11.** For **10 seconds** after any request or check-off, an **Undo** button is shown.
- **R12.** After it is checked off, the item goes back to the list and the event is added to its history.

### 3.4 History ("When did I last buy milk?")
- **R13.** Every item shows **"Last bought: 12 days ago (Papa, 27 Nov)"** at a glance.
- **R14.** Tapping an item shows its full history: each request and each Done, with dates and people.
- **R15.** Search results show the last-bought date too, so typing "milk" answers the question right away.

### 3.5 Tags: stores, categories, anything
- **R16.** Tags are free-form, and anyone can create one: `Costco`, `Lotte`, `Walmart`, `Pharmacy`, `Grocery`, `Travel`, `Home repair`…
- **R17.** An item can have **several tags**. Example: Eggs → `Costco`, `Grocery`.
- **R18.** **Changing a tag is easy.** Move Tomatoes from `Lotte` to `Walmart` in two taps.
- **R19.** **Changing tags in bulk:** select several items and move them all from `Lotte` to `Walmart`.
- **R20.** Rename a tag (`Lotte` → `Lotte Plaza`) once, and every item using it updates.
- **R21.** Tags can have a color, to make them easy to scan.

### 3.6 People and assignment ("Papa sees Papa's stuff")
- **R22.** Every family member has a name, and optionally a color or emoji.
- **R23.** Anyone can **grab** a Needed item ("I'll get it"), which assigns it to themselves.
- **R24.** Anyone can **assign** an item to someone else ("Papa: laundry").
- **R25.** Each person has a **"My stuff"** view that shows only the Needed items assigned to them.
- **R26.** Unassigned Needed items are visible to everyone, so whoever is at the store can grab them.

### 3.7 Views, filtering, collapsing
- **R27.** **Main view: "Needed now".** All Needed items, **grouped by tag**, with collapsible sections:
  ```
  ▼ Costco (3)      Bread · Eggs · Paper towels
  ▶ Lotte (2)
  ▼ Travel (1)      Pack passport  [@Papa]
  ```
- **R28.** Any section can be collapsed or expanded, and the app remembers which ones were collapsed.
- **R29.** **Group by** can be switched between **Tag**, **Person**, or **None** (a plain list).
- **R30.** **Filter** by any combination: one tag ("I'm at Costco, show me only Costco"), one person, or both.
- **R31.** **"At the store" mode:** pick a tag (for example Costco) to get a large, clean checklist of only those items, made for use with one hand while shopping.
- **R32.** **"Everything" view:** the full list of all items, Needed or not, so you can browse and request things.

### 3.8 Search
- **R33.** One search box searches item names, notes and tags, and filters results as you type.
- **R34.** Search covers all items, not only Needed ones, and shows the state and last-bought date of each result.

### 3.9 Quick-add shortcuts (optional power feature)
- **R35.** You can type tags and a person directly in the add box:
  `tomatoes #lotte @papa` → creates or requests Tomatoes, tagged Lotte, assigned to Papa.
  Beginners never need this. Plain typing always works.

### 3.10 Travel and repeating checklists
- **R36.** A tag can be used as a **checklist**. Example: tag `Travel` holds Passport, Charger, Medicines, Adapter.
- **R37.** **"Request all"** on a tag marks every item under it as Needed in one step, for example before a trip. It needs the same deliberate confirmation.
- **R38.** Items can be checked off one by one as they are packed. Next trip, the list is ready again.

### 3.11 Family access
- **R39.** Everyone in the family uses the same shared list, with live updates: when Papa checks off eggs at Costco, Mom sees it within a few seconds.
- **R40.** Sign-in must be simple. Each person signs in once on their phone and stays signed in.
- **R41.** Only family members can see the list. It is private.

---

## 4. Ease of use (non-negotiable)

- **U1.** It works on **phones first**, then tablets and computers. It can be installed on the home screen like an app.
- **U2.** **Large text and large buttons.** Usable by everyone from children to grandparents.
- **U3.** Adding an item takes **one text box and Enter**.
- **U4.** The most common actions (add, request, check off, filter by store) each take **no more than 2 taps** plus the deliberate confirmation.
- **U5.** Requesting and checking off are deliberate (R5, R9), but everything else is fast.
- **U6.** It works in a store with a weak signal: changes are saved on the phone and synced when the connection returns.

---

## 5. Data and backend

### Recommendation: **SQLite plus a small web app**

| Option | Verdict |
|---|---|
| Plain text file in Git | Simple, but family members on phones cannot edit it, two people editing at once causes conflicts, and history and search are hard to do. **No.** |
| **SQLite** (one file database) | One file, zero setup, fast search, easy to back up (copy the file). Handles this size of data easily. **Yes.** |
| Hosted cloud DB (Supabase or Firebase) | Good fallback if no one wants to run a server. Free tier is enough. **Alternative.** |

- The **code** lives on GitHub.
- The **data** lives in one SQLite file on a small server: a Raspberry Pi at home, or a cheap host such as Fly.io, Railway or a $5 VPS.
- **Backups:** export every night to a readable **JSON or CSV file**, so the data is never locked in and can also be committed to a private Git repo.

### Architecture (as built)

| Layer | Files | Job |
|---|---|---|
| 1. Data | `db.py`, `data/family.db` (SQLite) | The only code that reads or changes data |
| 2. Middle | `app.py` (Python standard library web server) | Turns each request into a db call and a page |
| 3. GUI | `views.py`, `static/styles.css` | Plain HTML5 pages built from shared blocks; one CSS file |

- **No JavaScript is needed.** `static/tiny.js` (about 30 lines) only adds auto-refresh and remembers which groups are collapsed.
- **Common code only:** every button, input, box and "Are you sure?" step is one shared building block, never copied.
- Phone sizing follows the Seating App: 520px phone width, framed when shown on a computer.
- R5 and R9 use **tap, then confirm**, which works without JavaScript.

### Data model (simple)

```
people     (id, name, color)
items      (id, name, notes, quantity, assigned_to → people, status: listed|needed,
            archived, created_at)
tags       (id, name, color)
item_tags  (item_id, tag_id)                     -- many tags per item
events     (id, item_id, type: requested|done|assigned|undo,
            by_person, at_datetime, note)        -- the history; never deleted
```

"Last bought" comes from the most recent `done` event for that item.

---

## 6. Build phases

**Phase 1: Minimum useful app**
Items, tags, people, deliberate request and check-off with dates, history and "last bought", group by tag with collapsible sections, filtering, search, shared live list, phone-friendly.

**Phase 2: Comfort**
"At the store" mode, bulk tag changes, rename tags, quick-add shortcuts (`#tag @person`), travel "request all", offline sync, Undo.

**Phase 3: Nice to have**
Notifications ("Mom added 3 items to Costco"), aisle order within a store, photos of items, suggestions ("you usually buy milk every 7 days, so it's due"), voice add.

---

## 7. Out of scope (for now)
- Prices, budgets, receipts.
- Integrations with store apps or delivery services.
- Multiple separate families or households.

---

## 8. Done when (acceptance checks)
1. Mom types "tomatoes", taps **＋** and then **Yes**, and it shows *Needed: Mom, today's date*.
2. Papa opens the app at Costco, filters to `Costco`, sees only Costco items, and taps **✓** and then **Yes** to check off eggs. Mom's phone updates within about 10 seconds.
3. Searching "milk" shows *Last bought: N days ago, by whom*.
4. Moving Tomatoes from `Lotte` to `Walmart` takes no more than 2 taps.
5. One accidental tap never requests or checks off anything.
6. Papa's "My stuff" view shows only items assigned to Papa.
7. "Request all" on `Travel` marks every packing item Needed, and each can be checked off as it is packed.
