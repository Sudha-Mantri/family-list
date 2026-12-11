/**
 * Copyright:   © 2026 Magnata, Inc. All rights reserved.
 * File:        tiny.js
 * Author:      Sudha Mantri
 * Company:     Magnata, Inc.
 * Date:        2026-12-09
 * Version:     1.0
 * Description: Small extras only. The app works fully without this file.
 *                1. Refresh when someone else changes the list (checks every 10s)
 *                2. Remember which groups you collapsed
 *                3. Fade the "Done ✓ / Undo" message after 10 seconds
 */
(function () {
  // 1. live refresh — ONLY the tab you are looking at checks (every 5 s);
  //    hidden tabs never check; when you come back to a tab it checks at once (⏳ while it updates).
  // version = how many changes the website has had. Your own in-place saves are counted (MY.n);
  // only changes BEYOND yours (someone else's) reload the page — so your own tap never makes it jump.
  var v = +document.body.dataset.version;
  function busy(on) {
    var x = document.getElementById("hourglass");
    if (on && !x) { x = document.createElement("div"); x.id = "hourglass"; x.textContent = "⏳"; document.body.appendChild(x); }
    if (!on && x) x.remove();
  }
  function check(show) {
    if (document.hidden || document.querySelector(".confirm") || /INPUT|TEXTAREA|SELECT/.test(document.activeElement.tagName)) return;
    if (show) busy(true);
    fetch("/version", { cache: "no-store" }).then(function (r) { return r.text(); }).then(function (now) {
      now = +now;
      if (now > v + MY.n) { busy(true); location.reload(); return; }
      if (!MY.flying && now === v + MY.n) { v = now; MY.n = 0; }
      busy(false);
    }).catch(function () { busy(false); });
  }
  setInterval(function () { check(false); }, 5000);
  document.addEventListener("visibilitychange", function () { if (!document.hidden) check(true); });

  // 2. collapsed groups
  var closed = JSON.parse(localStorage.getItem("closed") || "[]");
  // Tags tab: types start closed; remember the ones you opened
  var opened = JSON.parse(localStorage.getItem("opentypes") || "[]");
  document.querySelectorAll('details[data-k^="tagtype:"]').forEach(function (d) {
    if (opened.indexOf(d.dataset.k) >= 0) d.open = true;
    d.addEventListener("toggle", function () {
      opened = opened.filter(function (k) { return k !== d.dataset.k; });
      if (d.open) opened.push(d.dataset.k);
      localStorage.setItem("opentypes", JSON.stringify(opened));
    });
  });
  document.querySelectorAll('details[data-k]:not([data-k^="tagtype:"])').forEach(function (d) {
    if (closed.indexOf(d.dataset.k) >= 0) d.open = false;
    d.addEventListener("toggle", function () {
      closed = closed.filter(function (k) { return k !== d.dataset.k; });
      if (!d.open) closed.push(d.dataset.k);
      localStorage.setItem("closed", JSON.stringify(closed));
    });
  });

  // 4. search as you type: swap in the results without pressing Go
  var box = document.querySelector('main form input[name="q"]');
  if (box) {
    var main = document.querySelector("main"), form = box.form, home = location.pathname === "/" && !box.value ? location.href : "/";
    var keep = function (el) { return el.matches("header.hero, nav.tabbar") || el.contains(el.ownerDocument.querySelector('main form input[name="q"]')); };
    var timer, last = box.value;
    box.addEventListener("input", function () {
      clearTimeout(timer);
      timer = setTimeout(function () {
        var q = box.value.trim();
        if (q === last) return;
        last = q;
        var url = q ? "/?" + new URLSearchParams(new FormData(form)).toString() : home;   // q + the tab you are on (v)
        fetch(url).then(function (r) { return r.text(); }).then(function (html) {
          if (box.value.trim() !== q) return;          // typed more meanwhile
          var doc = new DOMParser().parseFromString(html, "text/html");
          Array.prototype.slice.call(main.children).forEach(function (el) { if (!keep(el)) el.remove(); });
          var bar = main.querySelector("nav.tabbar");
          Array.prototype.slice.call(doc.querySelector("main").children).forEach(function (el) {
            if (!keep(el)) main.insertBefore(document.importNode(el, true), bar);
          });
          history.replaceState(null, "", url);
        }).catch(function () {});
      }, 200);
    });
  }

  // 5. voice: a 🎤 next to EVERY box (search, add tag, add person…), where the browser supports speech
  var Speech = window.SpeechRecognition || window.webkitSpeechRecognition;
  if (Speech) document.querySelectorAll("main form .quick").forEach(function (q) {
    var box = q.querySelector("input:not([type=hidden]):not(.qtyin)");
    if (!box) return;
    var mic = document.createElement("button");
    mic.type = "button";
    mic.className = "btn ghost mic";
    mic.textContent = "🎤";
    mic.setAttribute("aria-label", "Say it");
    var go = q.querySelector(".btn.go");          // always the same order: box · qty · 🎤 · Add
    if (go) q.insertBefore(mic, go); else q.appendChild(mic);
    mic.addEventListener("click", function () {
      var rec = new Speech();
      rec.lang = navigator.language || "en-US";
      rec.interimResults = false;
      mic.classList.add("on");
      rec.onresult = function (e) {
        box.value = e.results[0][0].transcript.replace(/[.!?]$/, "");
        if (box.hasAttribute("data-tagfind")) box.dispatchEvent(new Event("input"));
        else box.form.submit();
      };
      rec.onend = function () { mic.classList.remove("on"); };
      rec.start();
    });
  });

  // 6. ✎ quick rename: ask for the new name, then send the form
  document.addEventListener("click", function (e) {
    var b = e.target.closest && e.target.closest("[data-rename]");
    if (!b) return;
    e.preventDefault();
    var n = window.prompt("Rename to:", b.dataset.rename);
    if (n && n.trim() && n.trim() !== b.dataset.rename) {
      b.form.querySelector('input[name="name"]').value = n.trim();
      b.form.submit();
    }
  });

  // 3. message fades
  var note = document.querySelector("[data-fade]");
  if (note) setTimeout(function () { note.classList.add("gone"); setTimeout(function () { note.remove(); }, 700); }, 10000);

  // 5. Select mode: "Select all" ticks every item on the page
  // a category's tick box: ticks / unticks every row in that category
  document.querySelectorAll("input.gpick").forEach(function (g) {
    g.addEventListener("click", function (e) {
      e.stopPropagation();
      var box = g.closest("details");
      box.querySelectorAll("input.pick").forEach(function (c) { c.checked = g.checked; });
    });
  });
  // THE tag picker (item page + Select panel): projects/events are a list of little tags with ✕
  var chipFor = function (k, name, had) {
    var s = document.createElement("span"); s.className = "chip tagx" + (had ? " had" : "");
    s.textContent = name;
    var i = document.createElement("input"); i.type = "hidden"; i.name = "tag:" + k; i.value = name;
    var x = document.createElement("button"); x.type = "button"; x.setAttribute("data-x", ""); x.textContent = "✕";
    x.setAttribute("aria-label", "Take off " + name);
    s.appendChild(i); s.appendChild(x); return s;
  };
  document.addEventListener("click", function (e) {
    var x = e.target.closest && e.target.closest(".tagpick [data-x]");
    if (x) x.closest(".chip").remove();
  });
  document.addEventListener("change", function (e) {
    var sel = e.target.closest && e.target.closest(".tagpick select[data-add]");
    if (!sel || !sel.value) return;
    var k = sel.dataset.add, list = sel.closest(".tpanel").querySelector(".mlist");
    var have = Array.prototype.some.call(list.querySelectorAll("input"), function (i) { return i.value === sel.value; });
    if (!have) list.appendChild(chipFor(k, sel.value, false));
    sel.value = "";
  });
  // Select panel on Items: the lists show the ticked items' projects/events (✕ = take it off them all)
  var bulk = document.getElementById("bulk"), hadBox = bulk && bulk.querySelector("[data-had]");
  if (hadBox) {
    var redraw = function () {
      var have = {};
      document.querySelectorAll("input.pick:checked").forEach(function (c) {
        (c.dataset.tags || "").split("|").forEach(function (t) { if (t) have[t] = 1; });
      });
      bulk.querySelectorAll(".mlist .chip.had").forEach(function (c) { c.remove(); });
      hadBox.innerHTML = "";
      Object.keys(have).forEach(function (t) {
        var k = t.split(":")[0], name = t.slice(k.length + 1), list = bulk.querySelector('.mlist[data-k="' + k + '"]');
        if (!list) return;
        list.insertBefore(chipFor(k, name, true), list.firstChild);
        var h = document.createElement("input"); h.type = "hidden"; h.name = "had:" + k; h.value = name; hadBox.appendChild(h);
      });
    };
    document.addEventListener("change", function (e) { if (e.target.matches && e.target.matches("input.pick, input.gpick")) redraw(); });
    document.addEventListener("click", function (e) { if (e.target.closest && e.target.closest("[data-pickall], input.gpick")) setTimeout(redraw, 0); });
    redraw();
  }
  document.querySelectorAll("[data-pickall]").forEach(function (b) {
    b.addEventListener("click", function () {
      var picks = document.querySelectorAll("input.pick"), all = Array.prototype.every.call(picks, function (c) { return c.checked; });
      picks.forEach(function (c) { c.checked = !all; });
      b.textContent = all ? "Select all" : "Select none";
    });
  });

  // 6. Team: pick a color -> saved right away
  document.querySelectorAll("[data-autosubmit]").forEach(function (el) {
    el.addEventListener("change", function () { el.form.submit(); });
  });

  // 7. Tags tab: find a tag or a tag type as you type (opens the sections that match)
  var tf = document.querySelector("[data-tagfind]");
  if (tf) tf.addEventListener("input", function () {
    var q = tf.value.trim().toLowerCase();
    document.querySelectorAll("details.ttype").forEach(function (d) {
      var typeName = d.querySelector("summary .gname").textContent.toLowerCase();
      var typeHit = q && typeName.indexOf(q) >= 0, any = false;
      d.querySelectorAll("li.nrow").forEach(function (li) {
        var hit = !q || typeHit || li.querySelector(".name").textContent.toLowerCase().indexOf(q) >= 0;
        li.style.display = hit ? "" : "none";
        if (hit && q) any = true;
      });
      d.style.display = !q || typeHit || any ? "" : "none";
      if (q) d.open = typeHit || any;
    });
  });
})();

// your own in-place saves: counted from the moment you tap (see 1. live refresh)
var MY = { n: 0, flying: 0 };
function myStart() { MY.n++; MY.flying++; }
function myEnd(ok) { MY.flying--; if (!ok) MY.n--; }

// send a row's form without reloading the page; then the row fades out and is removed
function sendRow(b, li, url, after) {
  var f = b.form, body = new URLSearchParams(new FormData(f));
  if (li) li.classList.add("leaving");
  myStart();
  fetch(url, { method: "POST", body: body, credentials: "same-origin", redirect: "manual" })
    .then(function (r) {
      if (!(r.ok || r.type === "opaqueredirect")) throw 0;
      myEnd(true);
      setTimeout(function () {
        if (!li) return;
        var box = li.closest(".grp"), cnt = box && box.querySelector(".count");
        li.remove();
        if (cnt) { var n = (parseInt(cnt.textContent, 10) || 1) - 1; cnt.textContent = n; if (!n) box.remove(); }
        if (after) after();
      }, 500);
    })
    .catch(function () { myEnd(false); location.reload(); });
}

// 8. Todo ✕ / ✓: mark turns color, row fades and goes — no page reload.
document.addEventListener("click", function (e) {
  var b = e.target.closest(".quickneed button.act.done, .quickneed button.act.cancel");
  if (!b || b.closest(".rowacts")) return;
  e.preventDefault();
  if (b.classList.contains("hit")) return;
  b.classList.add("hit");
  sendRow(b, b.closest("li"), b.getAttribute("formaction") || b.form.action, function () { todoCount(-1); });
});

// 9. Items: tap a tag on a row → just that tag type's dropdown opens under it (tap again to close).
document.addEventListener("click", function (e) {
  var a = e.target.closest("a.main[data-quick]");
  if (!a || !e.target.closest(".chip[data-k]")) return;   // name → full page; a tag → its dropdown
  e.preventDefault();
  var li = a.closest("li"), open = li.nextElementSibling;
  if (open && open.classList.contains("qrow")) { open.remove(); return; }
  document.querySelectorAll("li.qrow").forEach(function (x) { x.remove(); });
  var back = location.pathname + location.search + "#" + (li.id || "");
  var chip = e.target.closest(".chip[data-k]"), k = chip ? chip.dataset.k : "";
  fetch("/item/" + a.dataset.quick + "/quick?k=" + k + "&old=" + encodeURIComponent(chip ? chip.textContent : "") + (a.dataset.todo ? "&todo=1" : "") + "&back=" + encodeURIComponent(back))
    .then(function (r) { return r.ok ? r.text() : Promise.reject(); })
    .then(function (html) {
      var q = document.createElement("li");
      q.className = "qrow"; q.innerHTML = html;
      li.after(q);
      var sels = q.querySelectorAll("select");
      sels.forEach(function (sel) { sel.addEventListener("change", function () { sel.form.submit(); }); });
      if (sels.length === 1) { try { sels[0].showPicker(); } catch (x) { sels[0].focus(); } }
    })
    .catch(function () { location.href = a.href; });
});

var ICON = (function () {
  function i(p) { return '<svg class="mk" viewBox="0 0 24 24" width="26" height="26" fill="none" stroke="currentColor" stroke-width="3" stroke-linecap="round" stroke-linejoin="round">' + p + '</svg>'; }
  return { plus: i('<path d="M12 4v16M4 12h16"/>'), check: i('<path d="M4 12.5l5 5L20 6.5"/>') };
})();
// 10. Items row buttons (＋ / green ＋ / ☆): change in place, no page reload — nothing moves.
function todoCount(d) {
  var n = document.querySelector('.tabbar a[href="/?v=needed"] b.n');
  if (!n) return;
  var v = (parseInt(n.textContent, 10) || 0) + d;
  n.textContent = v; n.style.display = v > 0 ? "" : "none";
}
document.addEventListener("click", function (e) {
  var b = e.target.closest(".item.cat .rowacts button");
  if (!b) return;
  e.preventDefault();
  if (b.dataset.busy) return;
  b.dataset.busy = "1";
  var f = b.form, li = b.closest("li"), qty = li && li.querySelector(":scope > input[name=quantity]");
  var body = new URLSearchParams(new FormData(f));
  if (qty && b.classList.contains("need")) body.set("quantity", qty.value);
  // show it straight away
  var was = { cls: b.className, html: b.innerHTML, act: f.action };
  if (b.classList.contains("need")) {          // ＋ → on Todo: green ＋
    b.className = "act ontodo"; b.innerHTML = ICON.check; f.action = f.action.replace(/\/need$/, "/cancel");
    if (qty) qty.style.visibility = "hidden"; todoCount(1);
  } else if (b.classList.contains("ontodo")) { // green ＋ → off Todo: plain ＋
    b.className = "act need"; b.innerHTML = ICON.plus; f.action = f.action.replace(/\/cancel$/, "/need");
    if (qty) qty.style.visibility = ""; todoCount(-1);
  } else if (b.classList.contains("star")) {   // ☆ ↔ ★
    var on = !b.classList.contains("on");
    b.classList.toggle("on", on); b.textContent = on ? "★" : "☆";
    var nm = li.querySelector(".name"), fav = nm && nm.querySelector(".fav");
    if (on && nm && !fav) nm.insertAdjacentHTML("beforeend", ' <span class="fav" title="Favorite">★</span>');
    if (!on && fav) fav.remove();
  }
  // redirect "manual": don't make the website build a whole page we'd throw away
  myStart();
  fetch(was.act, { method: "POST", body: body, credentials: "same-origin", redirect: "manual" })
    .then(function (r) { if (!(r.ok || r.type === "opaqueredirect")) throw 0; myEnd(true); })
    .catch(function () { myEnd(false); b.className = was.cls; b.innerHTML = was.html; f.action = was.act; alert("Didn't save — try again."); })
    .then(function () { delete b.dataset.busy; });
});

// 11. Done → ↩ Back in cart: button turns green, row fades and goes — no page reload.
document.addEventListener("click", function (e) {
  var b = e.target.closest(".gotrow form button");
  if (!b) return;
  e.preventDefault();
  if (b.classList.contains("hit")) return;
  b.classList.add("hit"); b.textContent = "↩ Back on Todo ✓";
  sendRow(b, b.closest("li"), b.form.action, function () { todoCount(1); });
});

// 12. ⓘ on a row: tap → the notes show right under the name (tap again to hide).
document.addEventListener("click", function (e) {
  var i = e.target.closest(".item .info");
  if (!i) return;
  e.preventDefault(); e.stopPropagation();
  var main = i.closest(".main"), box = main.querySelector(".notebox");
  if (box) { box.remove(); return; }
  main.querySelector(".name").insertAdjacentHTML("afterend", '<span class="notebox"></span>');
  main.querySelector(".notebox").textContent = i.dataset.note;
}, true);

// 13. Tapping a bottom tab: it lights up and ⏳ shows AT ONCE, while the page loads.
document.addEventListener("click", function (e) {
  var a = e.target.closest(".tabbar a.ev");
  if (!a || e.metaKey || e.ctrlKey) return;
  document.querySelectorAll(".tabbar a.ev.on").forEach(function (x) { x.classList.remove("on"); });
  a.classList.add("on");
  var x = document.getElementById("hourglass");
  if (!x) { x = document.createElement("div"); x.id = "hourglass"; x.textContent = "⏳"; document.body.appendChild(x); }
});
window.addEventListener("pageshow", function () { var x = document.getElementById("hourglass"); if (x) x.remove(); });

