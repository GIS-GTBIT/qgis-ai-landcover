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
  other: ["Kuch aur:", "Something else:"], pickOne: ["Kam se kam ek class chuniye.", "Choose at least one class."],
  eta: ["Is photo mein lagbhag {a} se {b} minute, NVIDIA GPU ke bina", "About {a} to {b} minutes for this photo without an NVIDIA GPU"], etaGpu: ["Thoda hi samay, NVIDIA GPU ke saath", "A short time, with the NVIDIA GPU"],
  stop: ["Roko", "Stop"], stopping: ["Ruk raha hai…", "Stopping…"], stopped: ["Rok diya. Points aur location save hain.", "Stopped. Your points and location are saved."],
  runS: ["Window khuli rakhiye. Aap doosra kaam kar sakte hain.", "Keep this window open. You can do other work."], seeR: ["Result dekho", "See result"],
  load: ["AI load ho raha hai…", "Loading the AI…"], download: ["AI ki files download ho rahi hain, lagbhag 1.1 GB. Yeh sirf pehli baar hota hai…", "Downloading the AI files, about 1.1 GB. This happens only the first time…"],
  search: ["Photo mein dhoondh raha hai: ", "Searching the photo for: "], clean: ["Saaf karke area naap raha hai…", "Cleaning up and measuring areas…"],
  nextL: ["Ab forest / land bhi pehchaanein?", "Find forest and land too?"],
  moved: ["Location badal gayi hai, isliye purane result ke area ab sahi nahi hain. Shuru karo dabakar dobara pehchaaniye.", "The location has changed, so the areas of the old result are no longer right. Press Start to find land cover again."],
  resMap: ["Rang", "Colours"], colour: ["Gehrapan", "Opacity"], polys: ["tukde", "shape(s)"], again: ["Nayi photo", "New photo"], alsoS: ["Location wali photo bhi save karo", "Also save the photo with its location"],
  warnQ: ["Yeh quick test ka result hai: isme ghaas bhi forest gini ja sakti hai. Result ko hamesha aankh se check kijiye.", "This result is from the quick test: it may count grass as forest. Always check results by eye."],
  warnAi: ["AI bhi galti kar sakta hai. Result ko hamesha aankh se check kijiye.", "The AI can make mistakes too. Always check results by eye."],
  warnE: ["Is GeoTIFF ke kinare khaali hain, isliye area thode galat ho sakte hain. Asli photo aur points se result behtar hoga.", "This GeoTIFF has blank edges, so the areas may be a little wrong. The original photo with points gives a better result."],
  none: ["Is photo mein yeh cheezein nahi mili.", "None of these things were found in this photo."],
  part3: ["Attribute table, Excel (CSV) aur QGIS mein kholna Part 3 mein aayega.", "The attribute table, Excel (CSV) and opening in QGIS come in Part 3."],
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
  noModel: ["AI shuru nahi hua: model files nahi mili. Internet on karke dobara try kijiye, ya Quick test chuniye. Aapke points safe hain.", "The AI did not start: model files not found. Connect to the internet and try again, or choose Quick test. Your points are safe."],
  noMemory: ["Computer ki memory (RAM) kam pad gayi. Doosre programs band karke dobara try kijiye, ya Quick test chuniye. Aapke points safe hain.", "The computer ran out of memory (RAM). Close other programs and try again, or choose Quick test. Your points are safe."],
  runFailed: ["Kaam poora nahi hua. Dobara try kijiye, ya Quick test chuniye. Aapke points safe hain.", "It did not finish. Try again, or choose Quick test. Your points are safe."],
  busy: ["Ek kaam pehle se chal raha hai. Uske poore hone ka intezaar kijiye.", "Something is already running. Wait until it is finished."],
  noResult: ["Result ki files nahi mili. Dobara Shuru karo dabaiye.", "The result files were not found. Press Start again."],
  crash: ["Kuch galat ho gaya. Aapke points save hain. Details: outputs\\one_tool\\one_tool_log.txt", "Something went wrong. Your points are saved. Details: outputs\\one_tool\\one_tool_log.txt"],
};
const CLASS_NAMES = { waterbody: "Water", "bare soil": "Bare soil" };

const KEY = new URLSearchParams(location.search).get("k");
const $ = s => document.querySelector(s), $$ = s => [...document.querySelectorAll(s)];
let L10 = 0;                                    // 0 = Hinglish, 1 = English
const t = k => T[k][L10];
const esc = s => String(s).replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));

// S = everything about the photo that is open now
const fresh = () => ({ step: 1, check: false, photo: null, pts: [], pend: null, res: null, ok: false, saved: null, saving: false, saveErr: null, anyway: false, run: null, runErr: null, result: null });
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
const say = e => e.code == "points" ? e.text : (T[e.code] ? t(e.code) : t("crash")) + (["fileOpen", "cantSave"].includes(e.code) ? e.text
  : ["noModel", "noMemory", "runFailed"].includes(e.code) ? " Details: " + e.text : "");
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
const PIXELS = { crs: L.CRS.Simple, minZoom: -8, maxZoom: 3.5, zoomSnap: 0, zoomDelta: .6, wheelPxPerZoomLevel: 90 };
const vP = newView("vP", PIXELS), vR = newView("vR", { ...PIXELS, preferCanvas: true });
const vM = newView("vM", { worldCopyJump: true }).setView([22, 79], 4);
const vC = newView("vC", { zoomSnap: .25 }).setView([22, 79], 4);
for (const m of [vM, vC]) L.control.attribution({ prefix: false }).addTo(m);
const marksP = L.layerGroup().addTo(vP), marksM = L.layerGroup().addTo(vM);
const shapes = L.featureGroup().addTo(vR);
let overlay = null;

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
  for (const v of [vP, vR]) {
    if (v.photo) v.photo.remove();
    v.photo = L.imageOverlay(`/img/photo?id=${encodeURIComponent(id)}&k=${KEY}`, box).addTo(v);
    v.setMaxBounds([[-1.25 * h, -.25 * w], [.25 * h, 1.25 * w]]);
  }
}
function fitPhoto(v) {                         // the whole photo, so that no point is hidden
  const { width: w, height: h } = S.photo, size = v.getSize(), all = Math.min((size.x - 30) / w, (size.y - 30) / h);
  v.setMinZoom(-20);
  v.setView([-h / 2, w / 2], Math.log2(all), { animate: false });
  v.setMinZoom(Math.log2(all) - .2);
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
function savePoints() { S.ok = false; S.saved = null; return checkPoints(); }
async function checkPoints() {
  const mine = ++asked, photo = S.photo;
  S.res = null; draw();
  try {
    const res = await api("/api/points", { id: photo.id, points: S.pts });
    if (mine == asked && S.photo === photo) { S.res = res; S.ok = res.confirmed; draw(); }
  } catch (e) { fail(e); }
}

// ------------------------------------------------------------------ step 1: open a photo

function usePhoto(photo) {
  S = { ...fresh(), photo, pts: photo.points, ok: photo.confirmed, saved: photo.saved };
  showPhoto();
}
async function openPhoto(get) {
  if (S.opening) return;
  S.opening = true; $("#openErr").hidden = true; draw();
  try {
    const photo = await get();
    usePhoto(photo); loadRecent();
    if (photo.located) await toCheck(); else { go(2, false, true); checkPoints(); }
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
  try { S.photo.result = (await api("/api/confirm", { id: S.photo.id, anyway: S.anyway })).result; S.ok = true; go(3); } catch (e) { fail(e); }
}

// ------------------------------------------------------------------ step 3: find land cover

const quick = () => $("#quick").checked;
const chosen = () => $$("#cls input:checked");
const ownWords = () => quick() ? [] : [...new Set($("#oth").value.toLowerCase().split(/[,;]/).map(w => w.trim()).filter(Boolean))];
function drawForm() {                          // the time estimate, and Start only when something is chosen
  const searches = chosen().reduce((n, c) => n + +c.dataset.phrases, ownWords().length), steps = S.photo.tiles * searches;
  const time = s => Math.round(1 + steps * s / 60);
  $("#oth").disabled = quick();
  $("#eta").textContent = !searches ? t("pickOne") : S.photo.gpu ? t("etaGpu") : t("eta").replace("{a}", time(15)).replace("{b}", time(25));
  $("#go").disabled = S.run ? S.stopping : !searches;
}
$("#cls").onchange = $("#oth").oninput = drawForm;
$$("[name=me]").forEach(r => r.onchange = drawForm);

$("#go").onclick = async () => {
  if (S.run) {
    S.stopping = true; draw();
    return api("/api/stop", {}).catch(fail);           // follow() sees that it has stopped
  }
  S.runErr = null; S.stopping = false;
  try { S.run = await api("/api/run", { id: S.photo.id, classes: chosen().map(c => c.value), other: $("#oth").value, quick: quick() }); } catch (e) { if (e.code == "gone") gone(); else S.runErr = e; }
  draw(); if (S.run) follow();
};
async function follow() {                      // asks Python again and again how far the run is
  let run;
  try { run = await api("/api/run"); } catch (e) { if (e.code == "gone") return gone(); }
  if (!run || run.state == "running") { if (run) S.run = run; draw(); return setTimeout(follow, 600); }
  S.run = null; S.stopping = false;
  if (run.state == "done") { S.photo.result = "ok"; await toResult(); }
  if (run.state == "failed") S.runErr = { code: run.error, text: run.text };
  if (run.state == "stopped") toast(t("stopped"));
  draw();
}
$("#seeR").onclick = () => toResult();

// ------------------------------------------------------------------ step 4: the colours

async function toResult() {
  const photo = S.photo;
  try {
    const result = await api("/api/result?id=" + encodeURIComponent(photo.id));
    if (S.photo !== photo) return;
    S.result = result;
    shapes.clearLayers();
    for (const s of result.shapes)
      L.polygon(s.rings.map(p => p.map(r => r.map(([x, y]) => [-y, x]))), { stroke: false, fillColor: result.classes[s.c].color, smoothFactor: .5, interactive: false }).addTo(shapes);
    paint(); go(4, false, true);
  } catch (e) { if (e.code == "noResult") S.photo.result = null; fail(e); draw(); }
}
const paint = () => shapes.setStyle({ fillOpacity: $("#co").value / 100 });
$("#co").oninput = paint;

// ------------------------------------------------------------------ steps 3 and 4: save the GeoTIFF

$("#save").onclick = saveTiff;
async function saveTiff() {
  S.saving = true; S.saveErr = null; draw();
  try { S.saved = (await api("/api/save", { id: S.photo.id })).saved; } catch (e) { if (e.code == "gone") gone(); else S.saveErr = e; }
  S.saving = false; draw();
  if (S.saveErr && S.step == 4) toast(say(S.saveErr));
}
const openFolder = () => api("/api/folder", { id: S.photo.id }).catch(fail);
$("#fold").onclick = openFolder;

// ------------------------------------------------------------------ drawing the window

function button(key, fn, main, off) {
  const b = document.createElement("button");
  b.className = "btn" + (main ? " p" : ""); b.textContent = t(key); b.onclick = fn; b.disabled = !!off;
  return b;
}
function go(step, check = false, fit = false) {
  S.step = step; S.check = check; draw();
  requestAnimationFrame(() => {               // maps can only measure themselves when they are visible
    [vP, vM, vC, vR].forEach(m => m.invalidateSize({ animate: false }));
    if (step == 2 && !check && fit) { fitPhoto(vP); fitMap(); }
    if (step == 4 && fit) fitPhoto(vR);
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
  $("#m1").hidden = s != 1; $("#m2").hidden = !(s == 2 && !S.check); $("#mc").hidden = !(s == 2 && S.check); $("#m3").hidden = s != 3; $("#m4").hidden = s != 4;
  document.title = (S.run ? S.run.percent + "% " : "") + "Land Cover Tool";
  $$("nav button").forEach(b => {
    const k = +b.dataset.s;
    if (k == s) b.setAttribute("aria-current", "step"); else b.removeAttribute("aria-current");
    b.disabled = S.opening || S.saving || S.run || !(k == 1 || (k == 2 && S.photo) || (k == 3 && S.ok) || (k == 4 && S.ok && S.photo.result == "ok"));
  });
  msg.textContent = ""; acts.replaceChildren();
  if (s == 1) drawStart();
  if (s == 2 && !S.check) drawPoints(msg, acts);
  if (s == 2 && S.check) {
    $("#chkP").textContent = (S.photo.located ? t("chkT") + " " : "") + t("chkN");
    acts.append(S.photo.located ? button("backPh", () => go(1)) : button("back", () => go(2)), button("yesOk", confirmPlace, true));
  }
  if (s == 3) {
    const run = S.run, done = !run && S.photo.result == "ok";
    $("#form").hidden = !!run; $("#run").hidden = !run;
    if (run) {
      $("#runT").textContent = `${run.percent}%  ${t(run.stage)}${run.stage == "search" ? run.what : ""}`;
      $("#prog i").style.width = run.percent + "%"; $("#prog").setAttribute("aria-valuenow", run.percent);
    }
    $("#go").textContent = t(S.stopping ? "stopping" : run ? "stop" : "start"); $("#go").className = run ? "btn" : "btn p"; drawForm();
    $("#seeR").hidden = !done; $("#moved").hidden = !!run || S.photo.result != "moved";
    $("#runErr").hidden = !S.runErr || !!run; if (S.runErr) $("#runErr").textContent = say(S.runErr);
    if (done) acts.append(button("seeR", () => toResult(), true));
    else if (S.saved && !run) msg.textContent = t("nextL");
    $("#save").textContent = t(S.saving ? "saving" : "saveT"); $("#save").disabled = S.saving; $("#save").hidden = !!S.saved; $("#fold").hidden = !S.saved;
    $("#saved").hidden = !(S.saved || S.photo.located); $("#saved").textContent = S.saved ? t("savedT") + S.saved : t("hasLoc");
    $("#saveErr").hidden = !S.saveErr; if (S.saveErr) $("#saveErr").textContent = say(S.saveErr);
  }
  if (s == 4) {
    const r = S.result;
    $("#tot").innerHTML = r.classes.map(c => `<span><i class="sw"></i>${esc(c.name)} <b>${c.ha.toFixed(2)} ha</b> <span class="sm mut">${c.n} ${t("polys")}</span></span>`).join("") || t("none");
    $$("#tot .sw").forEach((e, i) => e.style.background = r.classes[i].color);
    $("#warn").textContent = t(r.quick ? "warnQ" : "warnAi") + (r.edges ? " " + t("warnE") : "");
    acts.append(button("again", () => { S = fresh(); go(1); }), S.saved ? button("folder", openFolder) : button(S.saving ? "saving" : "alsoS", saveTiff, false, S.saving));
    if (S.saved) msg.textContent = t("savedT") + S.saved;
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
  if (k == 2 && S.photo.located) toCheck().catch(fail); else if (k == 4) toResult(); else go(k, false, k == 2 && S.step != 2);
});
new ResizeObserver(() => {
  [vP, vM, vC, vR].forEach(m => m.invalidateSize({ animate: false }));
  if (S.step == 2 && !S.check) fitPhoto(vP);
  if (S.step == 4) fitPhoto(vR);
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
    box.type = "checkbox"; box.value = c; box.dataset.phrases = known.phrases; box.checked = ["forest", "waterbody", "road"].includes(c); colour.className = "sw"; colour.style.background = known.color;
    label.append(box, colour, CLASS_NAMES[c] || c[0].toUpperCase() + c.slice(1)); $("#cls").append(label);
  }
  showMap();
  if (d.run && d.run.state == "running") {       // the page was loaded again during a run
    usePhoto(await api("/api/open", { id: d.run.id })); S.run = d.run; go(3); follow();
    if (!S.photo.located) checkPoints();
  } else draw();
})().catch(fail);
