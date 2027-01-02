"use strict";
/* Land Cover Tool: what the window shows and does. All maths and all files are handled by Python
   (landcover/onetool.py); this page only asks for them through one_tool.py. */

// ------------------------------------------------------------------ texts: [Hinglish, English]
const T = {
  s1: ["1. Photo", "1. Photo"], s2: ["2. Location", "2. Location"], s3: ["3. Kaam chuniye", "3. Choose a task"], s4: ["4. Result", "4. Result"],
  h1: ["Photo chuniye", "Choose a photo"], drop: ["Photo yahan chhodiye", "Drop a photo here"], dropSub: ["JPG, PNG ya GeoTIFF, upar se li hui photo", "JPG, PNG or GeoTIFF, taken from above"],
  choose: ["Photo chuniye", "Choose photo"], opening: ["Photo khul rahi hai…", "Opening the photo…"], recent: ["Pichhli photos", "Recent photos"],
  p1: ["Nayi photo: points dene honge", "New photo: needs points"], p2: ["Wahi photo dobara: points yaad hain", "Same photo again: points remembered"], p3: ["Location pehle se hai: bas check", "Already has a location: just confirm"],
  safe: ["Aapki asli photo kabhi nahi badlegi, aur computer se bahar nahi jaayegi.", "Your original photo is never changed and never leaves this computer."],
  yourPhoto: ["Aapki photo", "Your photo"], map: ["Map", "Map"], own: ["Apna map link…", "Own map link…"], find: ["Jagah khojo", "Find a place"], points: ["Points", "Points"], place: ["Lat, lon", "Lat, lon"], error: ["Error", "Error"],
  paste: ["Ya Google Maps se lat, lon paste kijiye", "Or paste lat, lon from Google Maps"], add: ["Jodo", "Add"], del: ["Hatao", "Delete"],
  hA: ["Photo mein ek saaf jagah par click kijiye, jaise building ka kona ya road crossing.", "Click a clear spot in the photo, such as a building corner or a road crossing."],
  hB: ["Ab map mein USI jagah par click kijiye.", "Now click the SAME place on the map."],
  hC: ["Points taiyaar hain. Chahein toh aur jodiye, ya neeche se map par check kijiye.", "Points are ready. Add more, or check them on the map."],
  hN: ["Point {k} ko check nahi kar sakta, kyunki baaki points lagbhag ek line mein hain. Uske paas ek aur point jodiye.", "I cannot check point {k}, because the other points are almost on one line. Add another point near it."],
  need: ["points. Kam se kam 4 chahiye, 6 behtar hain.", "points. At least 4 are needed, 6 is better."], ok: ["points. Sabse bada error", "points. Largest error"], good: ["Sab theek hai.", "All good."], count: ["points", "points"],
  worst: ["galat lag raha hai. Use hatakar dobara dijiye.", "looks wrong. Delete it and add it again."], worst4: ["Koi ek point galat hai. Sirf 4 points mein pata nahi chalta kaunsa, ek aur jodiye.", "One point is wrong. With only 4 points I cannot tell which, so add one more."],
  toChk: ["Map par check karo", "Check on the map"], cancelP: ["Yeh point chhodo", "Cancel this point"],
  chkH: ["Kya photo map par sahi baithi hai?", "Does the photo sit correctly on the map?"], opac: ["Photo ka gehrapan", "Photo opacity"],
  chkN: ["Slider ghumaiye. Photo ki sadak aur building, map ki sadak aur building par honi chahiye.", "Move the slider. Roads and buildings in the photo should sit on those of the map."],
  chkT: ["Is GeoTIFF mein location pehle se hai, isliye points nahi chahiye. Bas dekhkar confirm kijiye.", "This GeoTIFF already has a location, so no points are needed. Just look and confirm."],
  back: ["Points theek karo", "Fix points"], backPh: ["Doosri photo", "Another photo"], yesOk: ["Sahi hai, aage badho", "Looks right, continue"],
  h3: ["Ab kya karna hai?", "What do you want to do?"], c1: ["Forest / land pehchaano", "Find forest and land"], ai: ["AI (behtar)", "AI (better)"], quick: ["Quick test", "Quick test"],
  quickS: ["Kuch second. Rang ke niyam se, kam bharosemand.", "A few seconds. Uses colour rules, less reliable."], start: ["Shuru karo", "Start"],
  part2: ["Yeh kaam Part 2 mein aayega. Abhi GeoTIFF save kar sakte hain.", "This task comes in Part 2. For now you can save the GeoTIFF."],
  c2: ["Location wali photo save karo", "Save the photo with its location"], c2p: ["Wahi photo, bas uske andar asli jagah bhi hogi. QGIS mein kholte hi sahi jagah par dikhegi.", "The same photo with its real place inside. It opens in the right place in QGIS."],
  saveT: ["GeoTIFF save karo", "Save GeoTIFF"], saving: ["Save ho raha hai…", "Saving…"], folder: ["Folder kholo", "Open folder"], savedT: ["Save ho gaya: ", "Saved: "],
  hasLoc: ["Is photo mein location pehle se hai. Chahein toh ek copy save kar sakte hain.", "This photo already has a location. You can still save a copy."],
  tL: ["Do number likhiye, jaise 37.873123, -122.257345", "Type two numbers, like 37.873123, -122.257345"], tP: ["Pehle photo mein jagah par click kijiye.", "Click the place in the photo first."],
  wH: ["Ek point 10 metre se zyada galat hai", "A point is more than 10 metres off"], wP: ["Photo galat jagah par baith sakti hai. Pehle point theek karna behtar hai.", "The photo may land in the wrong place. It is better to fix the point first."],
  wN: ["Point theek karo", "Fix the point"], wY: ["Phir bhi dekho", "Check anyway"],
  ownP: ["Map ka link chipkaiye. Usme {z}, {x} aur {y} hona chahiye.", "Paste the link of the map. It must contain {z}, {x} and {y}."], cancel: ["Rehne do", "Cancel"], use: ["Yeh map dikhao", "Use this map"],
  noMap: ["Map nahi aa raha. Internet check kijiye, ya doosra map chuniye. Lat, lon paste karna tab bhi chalta hai.", "The map does not load. Check the internet, or choose another map. Pasting lat, lon still works."],
  goneH: ["Tool band ho gaya hai", "The tool has stopped"], goneP: ["Is window ko band kijiye aur one_tool.bat par dobara double-click kijiye. Aapke points save hain.", "Close this window and double-click one_tool.bat again. Your points are saved."],
  // problems that Python reports (Problem codes in landcover/onetool.py and one_tool.py)
  one: ["Ek baar mein sirf ek photo chhodiye.", "Drop only one photo at a time."],
  notPhoto: ["Yeh file JPG, PNG ya GeoTIFF nahi hai. Doosri file chuniye.", "This file is not a JPG, PNG or GeoTIFF. Choose another file."],
  cantRead: ["Yeh photo khul nahi rahi. Shayad file kharab ya adhoori hai.", "This photo cannot be opened. The file may be damaged or incomplete."],
  tooBig: ["File bahut badi hai (2 GB se zyada).", "The file is too big (over 2 GB)."],
  noPhoto: ["Is photo ka folder nahi mila. Photo dobara chuniye.", "The folder of this photo was not found. Choose the photo again."],
  badPoints: ["Points padhe nahi ja sake.", "The points could not be read."],
  need4: ["Kam se kam 4 points chahiye.", "At least 4 points are needed."], over10: ["Ek point 10 metre se zyada galat hai.", "A point is more than 10 metres off."],
  notConfirmed: ["Pehle map par check karke confirm kijiye.", "Check it on the map and confirm first."],
  fileOpen: ["Yeh file kisi aur program mein khuli hai (QGIS ya Excel). Wahan band karke dobara try kijiye: ", "This file is open in another program (QGIS or Excel). Close it there and try again: "],
  cantSave: ["Save nahi ho saka. Dekhiye ki disk par jagah hai ya nahi. ", "Could not save. Check that the disk is not full. "],
  badLink: ["Link http se shuru hona chahiye, aur usme {z}, {x} aur {y} hona chahiye.", "The link must start with http and contain {z}, {x} and {y}."],
  noNet: ["Jagah khoj nahi sake. Internet check kijiye.", "Could not search. Check the internet."], notFound: ["Yeh jagah nahi mili. Doosra naam try kijiye.", "This place was not found. Try another name."],
  crash: ["Kuch galat ho gaya. Aapke points save hain. Details: outputs\\one_tool\\one_tool_log.txt", "Something went wrong. Your points are saved. Details: outputs\\one_tool\\one_tool_log.txt"],
};
const CLASS_NAMES = { waterbody: "Water", "bare soil": "Bare soil" };

const KEY = new URLSearchParams(location.search).get("k");
const $ = s => document.querySelector(s), $$ = s => [...document.querySelectorAll(s)];
let L10 = 0;                                    // 0 = Hinglish, 1 = English
const t = k => T[k][L10];
const esc = s => String(s).replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));

// S = everything about the photo that is open now
const fresh = () => ({ step: 1, check: false, photo: null, pts: [], pend: null, res: null, ok: false, saved: null, saving: false, saveErr: null, anyway: false });
let S = fresh(), recent = [], settings = { lang: 0, map: "osm", own_map: "" };

// ------------------------------------------------------------------ talking to Python

async function api(path, body, raw) {
  let r;
  try {
    r = await fetch(path, { method: body === undefined ? "GET" : "POST", headers: { "X-Key": KEY }, body: body === undefined || raw ? body : JSON.stringify(body) });
  } catch { throw { code: "gone" }; }
  const d = await r.json();
  if (!r.ok) throw { code: d.error, text: d.text };
  return d;
}
const say = e => e.code == "points" ? e.text : (T[e.code] ? t(e.code) : t("crash")) + (["fileOpen", "cantSave"].includes(e.code) ? e.text : "");
function fail(e) {
  if (!e || !e.code) { console.error(e); e = { code: "crash" }; }
  if (e.code == "gone") gone(); else toast(say(e));
}
function gone() { if (!$("#gone").open) $("#gone").showModal(); }

let toastTimer;
function toast(text) {
  $("#toast").textContent = text; $("#toast").hidden = false;
  clearTimeout(toastTimer); toastTimer = setTimeout(() => $("#toast").hidden = true, 4500);
}

// ------------------------------------------------------------------ the photo and the two maps

const noZoomOnClick = { doubleClickZoom: false, zoomControl: false, attributionControl: false };
function newView(el, options) {
  const m = L.map(el, { ...noZoomOnClick, ...options });
  L.control.zoom({ position: "topright", zoomInText: "+", zoomOutText: "−" }).addTo(m);
  return m;
}
// In the photo, x = lng and y = -lat, in full-size pixels
const vP = newView("vP", { crs: L.CRS.Simple, minZoom: -8, maxZoom: 3.5, zoomSnap: 0, zoomDelta: .6, wheelPxPerZoomLevel: 90 });
const vM = newView("vM", { worldCopyJump: true }).setView([22, 79], 4);
const vC = newView("vC", { zoomSnap: .25 }).setView([22, 79], 4);
for (const m of [vM, vC]) L.control.attribution({ prefix: false }).addTo(m);
const marksP = L.layerGroup().addTo(vP), marksM = L.layerGroup().addTo(vM);
let photoLayer = null, overlay = null;

const MAPS = {
  osm: () => L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", { maxNativeZoom: 19, maxZoom: 21, attribution: '<a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noopener">© OpenStreetMap contributors</a>' }),
  esri: () => L.tileLayer("https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}", { maxNativeZoom: 19, maxZoom: 21, attribution: "Tiles © Esri. Source: Esri, Maxar, Earthstar Geographics, and the GIS User Community" }),
  own: () => L.tileLayer(settings.own_map, { maxZoom: 21 }),
};
function showMap() {
  for (const m of [vM, vC]) {
    if (m.tiles) m.tiles.remove();
    const note = m.getContainer().querySelector(".offline");
    note.hidden = true;
    m.tiles = MAPS[settings.map]().addTo(m);
    m.tiles.on("tileerror", () => note.hidden = false).on("tileload", () => note.hidden = true);
  }
  $("#prov").value = settings.map;
}

function showPhoto() {
  const { id, width: w, height: h } = S.photo, box = [[-h, 0], [0, w]];
  if (photoLayer) photoLayer.remove();
  photoLayer = L.imageOverlay(`/img/photo?id=${encodeURIComponent(id)}&k=${KEY}`, box).addTo(vP);
  vP.setMaxBounds([[-1.25 * h, -.25 * w], [.25 * h, 1.25 * w]]);
}
function fitPhoto() {                          // the whole photo, so that no point is hidden
  const { width: w, height: h } = S.photo, size = vP.getSize(), all = Math.min((size.x - 30) / w, (size.y - 30) / h);
  vP.setMinZoom(-20);
  vP.setView([-h / 2, w / 2], Math.log2(all), { animate: false });
  vP.setMinZoom(Math.log2(all) - .2);
}
function fitMap() { if (S.pts.length) vM.fitBounds(S.pts.map(p => [p[2], p[3]]), { padding: [40, 40], maxZoom: 18, animate: false }); }

const mark = (latlng, n, cls) => L.marker(latlng, { icon: L.divIcon({ className: "mk " + cls, html: String(n), iconSize: [26, 26] }), interactive: false, keyboard: false });
function drawMarks() {
  marksP.clearLayers(); marksM.clearLayers();
  S.pts.forEach(([x, y, la, lo], i) => {
    const cls = S.res && S.res.worst === i ? "bad" : "";
    mark([-y, x], i + 1, cls).addTo(marksP); mark([la, lo], i + 1, cls).addTo(marksM);
  });
  if (S.pend) mark([-S.pend.y, S.pend.x], S.pts.length + 1, "new").addTo(marksP);
}

vP.on("click", e => {
  const x = +e.latlng.lng.toFixed(2), y = +(-e.latlng.lat).toFixed(2);
  if (x < 0 || y < 0 || x > S.photo.width || y > S.photo.height) return;
  $("#toast").hidden = true; S.pend = { x, y }; draw();
});
vM.on("click", e => {
  if (!S.pend) return toast(t("tP"));
  const p = e.latlng.wrap(); addPoint(p.lat, p.lng);
});
function addPoint(la, lo) { S.pts.push([S.pend.x, S.pend.y, +la.toFixed(7), +lo.toFixed(7)]); S.pend = null; savePoints(); }

// Python saves the points and calculates the errors after every change. Only the newest answer counts.
let asked = 0;
async function savePoints() {
  const mine = ++asked, photo = S.photo;
  S.res = null; S.ok = false; S.saved = null; draw();
  try {
    const res = await api("/api/points", { id: photo.id, points: S.pts });
    if (mine == asked && S.photo === photo) { S.res = res; S.ok = res.confirmed; draw(); }
  } catch (e) { fail(e); }
}

// ------------------------------------------------------------------ step 1: open a photo

async function openPhoto(get) {
  if (S.opening) return;
  S.opening = true; $("#openErr").hidden = true; draw();
  try {
    const photo = await get();
    S = { ...fresh(), photo, pts: photo.points, ok: photo.confirmed, saved: photo.saved };
    showPhoto(); loadRecent();
    if (photo.located) await toCheck(); else { go(2, false, true); savePoints(); }
  } catch (e) {
    if (e.code == "gone") return gone();
    if (!e.code) console.error(e);
    $("#openErr").textContent = say(e); $("#openErr").hidden = false; go(1);
  } finally { S.opening = false; draw(); }
}
function takeFiles(files) {
  if (!files.length) return;
  if (files.length > 1) return toast(t("one"));
  openPhoto(() => api("/api/upload?name=" + encodeURIComponent(files[0].name), files[0], true));
}
$("#choose").onclick = () => $("#file").click();
$("#file").onchange = e => { takeFiles([...e.target.files]); e.target.value = ""; };
// A file dropped anywhere must never replace this page; in step 1 it opens the photo
window.addEventListener("dragover", e => { e.preventDefault(); $("#drop").classList.add("over"); });
window.addEventListener("dragleave", e => { if (!e.relatedTarget) $("#drop").classList.remove("over"); });
window.addEventListener("drop", e => { e.preventDefault(); $("#drop").classList.remove("over"); if (S.step == 1) takeFiles([...e.dataTransfer.files]); });

async function loadRecent() { try { ({ recent } = await api("/api/start")); draw(); } catch (e) { fail(e); } }
$("#recent").onclick = e => { const b = e.target.closest("[data-id]"); if (b) openPhoto(() => api("/api/open", { id: b.dataset.id })); };

// ------------------------------------------------------------------ step 2: points, then the map check

$("#pl").onclick = e => { const i = e.target.dataset.x; if (i != null) { S.pts.splice(i, 1); savePoints(); } };
function paste() {
  const m = $("#ll").value.match(/^\s*\(?\s*(-?\d+(?:\.\d+)?)\s*,\s*(-?\d+(?:\.\d+)?)\s*\)?\s*$/);
  if (!S.pend) return toast(t("tP"));
  if (!m || Math.abs(m[1]) > 90 || Math.abs(m[2]) > 180) return toast(t("tL"));
  $("#ll").value = ""; addPoint(+m[1], +m[2]); vM.panTo([+m[1], +m[2]]);
}
$("#addll").onclick = paste;
$("#ll").onkeydown = e => { if (e.key == "Enter") paste(); };

$("#find").onkeydown = async e => {
  const q = e.target.value.trim();
  if (e.key != "Enter" || !q || e.target.disabled) return;
  const m = q.match(/^(-?\d+(?:\.\d+)?)\s*,\s*(-?\d+(?:\.\d+)?)$/);
  if (m && Math.abs(m[1]) <= 90 && Math.abs(m[2]) <= 180) return vM.setView([+m[1], +m[2]], 17);    // numbers need no search
  e.target.disabled = true;
  try { vM.fitBounds((await api("/api/find?q=" + encodeURIComponent(q))).bounds, { maxZoom: 17 }); } catch (err) { fail(err); }
  e.target.disabled = false; e.target.focus();
};

async function saveSettings(changes) { try { settings = await api("/api/settings", changes); return true; } catch (e) { if (e.code != "badLink") fail(e); return false; } }
$("#prov").onchange = async e => {
  if (e.target.value == "own") { $("#ownUrl").value = settings.own_map; $("#ownErr").hidden = true; return $("#ownDlg").showModal(); }
  if (await saveSettings({ map: e.target.value })) showMap();
};
$("#ownYes").onclick = async e => {
  e.preventDefault();
  if (await saveSettings({ own_map: $("#ownUrl").value, map: "own" })) { $("#ownDlg").close(); showMap(); } else $("#ownErr").hidden = false;
};
$("#ownNo").onclick = () => $("#ownDlg").close();
$("#ownDlg").onclose = () => $("#prov").value = settings.map;

$("#dn").onclick = () => $("#dlg").close();
$("#dy").onclick = () => { $("#dlg").close(); toCheck(true); };
async function toCheck(anyway = false) {
  if (S.res && S.res.over && !anyway) return $("#dlg").showModal();
  const photo = S.photo;
  const { bounds } = await api("/api/check", { id: photo.id, anyway }).catch(e => { if (photo.located) throw e; fail(e); return {}; });
  if (!bounds || S.photo !== photo) return;
  S.anyway = anyway; S.bounds = bounds;
  if (overlay) overlay.remove();
  overlay = L.imageOverlay(`/img/overlay?id=${encodeURIComponent(photo.id)}&v=${Date.now()}&k=${KEY}`, bounds, { opacity: .65 }).addTo(vC);
  $("#op").value = 65;
  go(2, true, true);
}
$("#op").oninput = e => overlay && overlay.setOpacity(e.target.value / 100);
async function confirmPlace() {
  try { await api("/api/confirm", { id: S.photo.id, anyway: S.anyway }); S.ok = true; go(3); } catch (e) { fail(e); }
}

// ------------------------------------------------------------------ step 3: save the GeoTIFF

$("#save").onclick = async () => {
  S.saving = true; S.saveErr = null; draw();
  try { S.saved = (await api("/api/save", { id: S.photo.id })).saved; } catch (e) { if (e.code == "gone") gone(); else S.saveErr = e; }
  S.saving = false; draw();
};
$("#fold").onclick = () => api("/api/folder", { id: S.photo.id }).catch(fail);

// ------------------------------------------------------------------ drawing the window

function button(key, fn, main, off) {
  const b = document.createElement("button");
  b.className = "btn" + (main ? " p" : ""); b.textContent = t(key); b.onclick = fn; b.disabled = !!off;
  return b;
}
function go(step, check = false, fit = false) {
  S.step = step; S.check = check; draw();
  requestAnimationFrame(() => {               // maps can only measure themselves when they are visible
    [vP, vM, vC].forEach(m => m.invalidateSize({ animate: false }));
    if (step == 2 && !check && fit) { fitPhoto(); fitMap(); }
    if (step == 2 && check && fit) vC.fitBounds(S.bounds, { animate: false });
  });
}
const metres = e => e == null ? "?" : e.toFixed(e < 10 ? 2 : 0) + " m";

function draw() {
  document.documentElement.lang = L10 ? "en" : "hi-Latn";
  $$("[data-t]").forEach(e => e.textContent = t(e.dataset.t));
  $$("[data-p]").forEach(e => { e.placeholder = t(e.dataset.p); e.setAttribute("aria-label", t(e.dataset.p)); });
  $$(".lang button").forEach(b => b.setAttribute("aria-pressed", b.dataset.l == L10));
  const s = S.step, msg = $("#msg"), acts = $("#acts");
  $("#m1").hidden = s != 1; $("#m2").hidden = !(s == 2 && !S.check); $("#mc").hidden = !(s == 2 && S.check); $("#m3").hidden = s != 3;
  $$("nav button").forEach(b => {
    const k = +b.dataset.s;
    if (k == s) b.setAttribute("aria-current", "step"); else b.removeAttribute("aria-current");
    b.disabled = S.opening || S.saving || !(k == 1 || (k == 2 && S.photo) || (k == 3 && S.ok));
  });
  msg.textContent = ""; acts.replaceChildren();
  if (s == 1) drawStart();
  if (s == 2 && !S.check) drawPoints(msg, acts);
  if (s == 2 && S.check) {
    $("#chkP").textContent = (S.photo.located ? t("chkT") + " " : "") + t("chkN");
    acts.append(S.photo.located ? button("backPh", () => go(1)) : button("back", () => go(2)), button("yesOk", confirmPlace, true));
  }
  if (s == 3) {
    $("#save").textContent = t(S.saving ? "saving" : "saveT"); $("#save").disabled = S.saving; $("#save").hidden = !!S.saved; $("#fold").hidden = !S.saved;
    $("#saved").hidden = !(S.saved || S.photo.located); $("#saved").textContent = S.saved ? t("savedT") + S.saved : t("hasLoc");
    $("#saveErr").hidden = !S.saveErr; if (S.saveErr) $("#saveErr").textContent = say(S.saveErr);
  }
}
function drawStart() {
  $("#dropT").textContent = t(S.opening ? "opening" : "drop"); $("#choose").disabled = !!S.opening;
  $("#recentH").hidden = !recent.length;
  $("#recent").innerHTML = recent.map(r => `<button class="pick" data-id="${esc(r.id)}"><img alt="" src="/img/thumb?id=${encodeURIComponent(r.id)}&k=${KEY}"><span><b>${esc(r.name)}</b><span class="sm mut">${t(r.located ? "p3" : r.points ? "p2" : "p1")}</span></span></button>`).join("");
}
function drawPoints(msg, acts) {
  const n = S.pts.length, r = S.res, over = r && r.over, unsure = r && r.errors ? r.errors.indexOf(null) : -1;
  drawMarks();
  $("#vP").classList.toggle("on", !S.pend && n < 4); $("#vM").classList.toggle("on", !!S.pend);
  let hint = t("hC"), red = false;
  if (S.pend) hint = t("hB");
  else if (n < 4) hint = t("hA");
  else if (r && r.problem) { hint = r.problem; red = true; }
  else if (over) { hint = r.worst == null ? t("worst4") : `Point ${r.worst + 1} ${t("worst")}`; red = true; }
  else if (unsure >= 0) hint = t("hN").replace("{k}", unsure + 1);
  $("#hint").textContent = hint; $("#hint").className = "note " + (red ? "e" : "i");
  $("#fn").textContent = $("#fn").title = S.photo.name;
  $("#pl").innerHTML = S.pts.map((p, i) => `<tr class="${r && r.worst === i ? "bad" : ""}"><td>${i + 1}</td><td>${p[2].toFixed(5)},<br>${p[3].toFixed(5)}</td><td class="n">${r && r.errors ? metres(r.errors[i]) : "–"}</td><td><button class="x" data-x="${i}" aria-label="${t("del")} ${i + 1}">${t("del")}</button></td></tr>`).join("");
  msg.innerHTML = n < 4 ? `<span><b>${n}</b> ${t("need")}</span>`
    : r && r.largest != null ? `<span><b>${n}</b> ${t("ok")}: <b>${metres(r.largest)}</b>${over || r.problem ? "" : ". " + t("good")}</span>`
    : `<span><b>${n}</b> ${t("count")}</span>`;
  if (S.pend) acts.append(button("cancelP", () => { S.pend = null; draw(); }));
  acts.append(button("toChk", () => toCheck(), true, n < 4 || S.pend || !r || r.problem));
}

// ------------------------------------------------------------------ start

$$(".lang button").forEach(b => b.onclick = () => { L10 = +b.dataset.l; draw(); saveSettings({ lang: L10 }); });
$$("nav button").forEach(b => b.onclick = () => {
  const k = +b.dataset.s;
  if (k == 2 && S.photo.located) toCheck().catch(fail); else go(k, false, k == 2 && S.step != 2);
});
new ResizeObserver(() => {
  [vP, vM, vC].forEach(m => m.invalidateSize({ animate: false }));
  if (S.step == 2 && !S.check) fitPhoto();
}).observe($("body"));

(async () => {
  draw();
  const alive = new EventSource("/api/alive?k=" + encodeURIComponent(KEY));       // tells Python that the window is open
  alive.onerror = () => api("/api/start").catch(e => { if (e.code == "gone") { alive.close(); gone(); } });
  const d = await api("/api/start");
  settings = d.settings; recent = d.recent; L10 = settings.lang;
  for (const c of ["forest", "waterbody", "road", ...d.classes.map(c => c.name)].filter((n, i, a) => a.indexOf(n) == i)) {
    const known = d.classes.find(k => k.name == c);
    if (!known) continue;
    const label = document.createElement("label"), box = document.createElement("input"), colour = document.createElement("i");
    box.type = "checkbox"; box.checked = ["forest", "waterbody", "road"].includes(c); colour.className = "sw"; colour.style.background = known.color;
    label.append(box, colour, CLASS_NAMES[c] || c[0].toUpperCase() + c.slice(1)); $("#cls").append(label);
  }
  showMap(); draw();
})().catch(fail);
