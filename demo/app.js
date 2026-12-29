// Shows numbers the Python engine computed. Nothing here works out a payout: they come from the local server or data.js.
"use strict";
const $ = (id) => document.getElementById(id);
const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);
const plain = (s) => esc(s.replaceAll("_", " ").replace(" = ", ": "));
const upper = (s) => s[0].toUpperCase() + s.slice(1);
const pct = (x) => `${+x.toFixed(3)}%`;
const usd = (p) => `$${((p / 100) * DATA.principal_usd / 1e6).toFixed(2)}M`;
const count = (n) => ["zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine"][n] ?? String(n);
const where = (km) => (km === 0 ? "as recorded" : `${Math.abs(km)} km ${km > 0 ? "north" : "south"}`);
const table = (head, rows, caption = "") => `<table>${caption && `<caption>${caption}</caption>`}<thead><tr>${head.map((h) => (h[0] === "#" ? `<th scope="col" class="num">${h.slice(1)}</th>` : `<th scope="col">${h}</th>`)).join("")}</tr></thead><tbody>${rows.join("")}</tbody></table>`;
const LEVELS = ["Level One", "Level Two"];
const BOXES = Object.fromEntries(DATA.boxes.map((b) => [b.number, b]));
const SILENT = new Set(DATA.conventions.filter((c) => c.basis === "silent").map((c) => c.name));
const isSilent = (reading) => SILENT.has(reading.split(" = ")[0]);
const DOWN = DATA.readings.indexOf("calculated_pressure_precision = down_to_mb");
const REFERENCE = Object.values(DATA.storms).filter((s) => s.reference);
const ROUNDING_KM = 5.6; // half of one 0.1 degree HURDAT2 step, as DATA.note says
// For orientation only: approximate town positions, and Natural Earth's public-domain 1:10m coastline cut to 87 points.
const PLACES = [["Kingston", -76.79, 17.97], ["Montego Bay", -77.92, 18.47], ["Morant Point", -76.18, 17.92], ["Negril", -78.35, 18.27]];
const COAST = "-78.37,18.27 -78.35,18.29 -78.34,18.36 -78.29,18.39 -78.27,18.39 -78.26,18.42 -78.23,18.44 -78.19,18.46 -78.17,18.44 -78.15,18.45 -77.97,18.44 -77.92,18.51 -77.86,18.53 -77.66,18.49 -77.45,18.48 -77.41,18.46 -77.27,18.46 -77.24,18.45 -77.22,18.43 -77.16,18.43 -77.14,18.41 -76.91,18.41 -76.89,18.4 -76.89,18.38 -76.81,18.33 -76.78,18.28 -76.7,18.27 -76.65,18.23 -76.6,18.23 -76.55,18.2 -76.48,18.2 -76.46,18.18 -76.35,18.16 -76.3,18.08 -76.23,17.95 -76.19,17.92 -76.31,17.87 -76.33,17.87 -76.31,17.89 -76.36,17.86 -76.41,17.88 -76.52,17.86 -76.59,17.87 -76.65,17.93 -76.71,17.95 -76.83,17.94 -76.72,17.95 -76.75,17.96 -76.8,17.96 -76.85,17.99 -76.87,17.95 -76.89,17.95 -76.91,17.86 -76.94,17.83 -77.04,17.85 -77.02,17.86 -77.06,17.9 -77.09,17.9 -77.14,17.88 -77.16,17.84 -77.15,17.81 -77.18,17.8 -77.17,17.78 -77.22,17.77 -77.18,17.76 -77.14,17.77 -77.13,17.71 -77.18,17.7 -77.22,17.72 -77.32,17.81 -77.42,17.86 -77.5,17.84 -77.59,17.86 -77.73,17.85 -77.8,17.89 -77.82,17.94 -77.84,17.95 -77.85,18.02 -77.96,18.03 -77.99,18.1 -78.02,18.11 -78.05,18.19 -78.08,18.2 -78.19,18.2 -78.23,18.19 -78.34,18.22 -78.37,18.27".split(" ").map((p) => p.split(",").map(Number));
let live = false;

// Motion. One frame loop at a time, so stopping it leaves nothing running. Reduced motion skips it all and keeps the result.
const calm = matchMedia("(prefers-reduced-motion: reduce)");
const EASE = { duration: 160, easing: "cubic-bezier(0.2, 0, 0, 1)" };
let frame = 0;
function halt() { cancelAnimationFrame(frame); frame = 0; }
function run(step) {
  halt();
  let last = performance.now();
  frame = requestAnimationFrame(function next(now) {
    const passed = Math.min(Math.max(now - last, 0), 100); // a hidden tab gets no frames, so do not jump ahead on return
    last = now;
    frame = requestAnimationFrame(next);
    if (step(passed) === false) halt();
  });
}
// A scripted sequence: [milliseconds, function] pairs. Whatever cuts it short (a press, a key, another view) gets its last step at once.
let script = null;
function play(...steps) {
  skip();
  if (calm.matches) return steps.at(-1)[1]();
  const timers = steps.map(([at, act], i) => setTimeout(() => { if (i === steps.length - 1) script = null; act(); }, at));
  script = () => { timers.forEach(clearTimeout); steps.at(-1)[1](); };
}
function skip() { const end = script; script = null; end?.(); }

// Writes the final figure at once and moves only the digits that changed, so an interrupted change never shows a wrong amount.
function roll(el, text) {
  const old = el.dataset.now, now = performance.now(), settled = now - (el.changed ?? -1e4) > EASE.duration;
  if (old === text) return;
  el.dataset.now = text;
  el.changed = now;
  el.innerHTML = `<span class="sr">${text}</span><span aria-hidden="true">${[...text].map((c) => `<i>${c}</i>`).join("")}</span>`;
  if (!old || !settled || calm.matches) return;
  el.querySelectorAll("i").forEach((i, n, all) => { if (i.textContent !== old.at(n - all.length)) i.animate([{ transform: "translateY(35%)", opacity: 0 }, { transform: "none", opacity: 1 }], EASE); });
}

// Speaks a result once the reader has settled on it. Previews under the pointer are never announced.
let speaking;
function say(words) { clearTimeout(speaking); speaking = setTimeout(() => ($("said").textContent = words()), 700); }

// A status looks the same wherever it appears.
const mark = (verdict) => (verdict.startsWith("MATCH") ? ["match", "✓"] : verdict.startsWith("ABSTAIN") ? ["abstain", "■"] : ["miss", "✕"]);
const stamp = (verdict, big = "") => `<span class="stamp ${mark(verdict)[0]} ${big}">${mark(verdict)[1]} ${esc(verdict)}</span>`;
const levelStamp = (l) => (l.tested_by.length ? '<span class="stamp tested">Tested</span>' : '<span class="stamp untested"><span>NOT TESTED</span></span>');

function setLive(on, lost = false) {
  live = on;
  $("badge").className = on ? "live" : "";
  $("badge").innerHTML = on ? "<b>Live Local Engine</b><span>computing now<u> on this machine</u>, 0.1 km steps</span>"
    : `<b>Precomputed Snapshot</b><span>${lost ? "the local engine stopped answering" : "computed earlier<u> by the same engine</u>, 1 km steps"}</span>`;
  $("km").step = on ? 0.1 : 1;
  document.querySelectorAll("[data-needs-live]").forEach((e) => (e.hidden = !on));
  document.querySelectorAll("[data-needs-snapshot]").forEach((e) => (e.hidden = on));
}

// Each kind of question has one request open at most. A newer one cancels it, and its number shows that it was overtaken:
// the answer is then null and must not be drawn. Anything else that goes wrong means the engine is gone.
const asked = {};
let sequence = 0;
async function ask(kind, path, limit = 5000) {
  asked[kind]?.control.abort();
  const mine = (asked[kind] = { number: ++sequence, control: new AbortController() }), timer = setTimeout(() => mine.control.abort("slow"), limit);
  try {
    const reply = await fetch(path, { signal: mine.control.signal });
    if (!reply.ok) throw new Error(`the local engine answered ${reply.status}`);
    const answer = await reply.json();
    return asked[kind].number === mine.number ? answer : null;
  } catch (error) {
    if (asked[kind].number !== mine.number) return null;
    throw error;
  } finally { clearTimeout(timer); }
}

// The part of a box above (side 1) or below (side -1) its middle latitude: one half for each payout level.
function half(corners, side) {
  const lats = corners.map((c) => c[1]), mid = (Math.min(...lats) + Math.max(...lats)) / 2, out = [];
  corners.forEach((p, i) => {
    const q = corners[(i + 1) % corners.length], inside = (r) => (r[1] - mid) * side > 0;
    if (inside(p)) out.push(p);
    if (inside(p) !== inside(q)) out.push([p[0] + ((mid - p[1]) / (q[1] - p[1])) * (q[0] - p[0]), mid]);
  });
  return out;
}
function centre(points) {
  let area = 0, cx = 0, cy = 0;
  points.forEach(([ax, ay], i) => {
    const [bx, by] = points[(i + 1) % points.length], cross = ax * by - bx * ay;
    area += cross; cx += (ax + bx) * cross; cy += (ay + by) * cross;
  });
  return [cx / (3 * area), cy / (3 * area)];
}

// Label placement. Each label, in order of importance, takes the first of its spots that is free, so no two overprint.
// One that fits nowhere is left out, unless it must show: then it may cross the track's line, or in the last resort one of its
// dots, but never another label. cost counts what was crossed. The result depends on the picture alone, never on how it was reached.
const ruler = document.createElement("canvas").getContext("2d");
const FIG = getComputedStyle(document.documentElement).getPropertyValue("--fig");
const overlap = (a, b) => a[0] < b[2] && b[0] < a[2] && a[1] < b[3] && b[1] < a[3];
// Spots around a point: above, below, right, then the corners. An east-west track passes left and right of its own points.
const around = (x, y, r) => (w, h) => [[x, y - r - h], [x, y + r + h], [x + r + w, y], [x + r + w, y - h - 4], [x + r + w, y + h + 4], [x - r - w, y], [x - r - w, y - h - 4], [x - r - w, y + h + 4]];
// dark: boxes filled in ink. A label sits wholly on one, in white, or wholly off it.
function place(labels, taken, frame, dark = []) {
  const inside = (r, t) => r[0] >= t[0] && r[1] >= t[1] && r[2] <= t[2] && r[3] <= t[3];
  let cost = 0;
  const svg = labels.map(({ text, size = 11.5, bold = false, spots, must = false, cls = "", attr = "" }) => {
    ruler.font = `${bold ? 600 : 400} ${size}px ${FIG}`;
    const w = ruler.measureText(text).width / 2 + 2, h = size * 0.55, rect = ([x, y]) => [x - w, y - h, x + w, y + h], all = spots(w, h);
    const fits = (r, yields) => inside(r, frame) && !taken.some((t) => (t[4] ?? 0) <= yields && overlap(r, t)) && dark.every((d) => inside(r, d) || !overlap(r, d));
    let at = all.find((p) => fits(rect(p), 2));
    if (!at && !must) return "";
    if (!at) [at, cost] = [[1, 1], [0, 10]].map(([yields, more]) => [all.find((p) => fits(rect(p), yields)), cost + more]).find(([p]) => p) ?? [all[0], cost + 100];
    taken.push(rect(at));
    return `<text class="halo ${cls} ${dark.some((d) => inside(rect(at), d)) ? "paid" : ""}" ${attr} x="${at[0].toFixed(1)}" y="${(at[1] + size * 0.36).toFixed(1)}" text-anchor="middle" style="font-size:${size}px${bold ? ";font-weight:600" : ""}">${text}</text>`;
  }).join("");
  return { svg, cost, taken };
}
// What a line covers, as small squares along it. The 2 is its rank: labels are 0, dots 1.
function along(points, r = 3) {
  return points.slice(1).flatMap(([bx, by], i) => {
    const [ax, ay] = points[i], n = Math.ceil(Math.hypot(bx - ax, by - ay) / (2 * r));
    return Array.from({ length: n + 1 }, (_, k) => [ax + ((bx - ax) * k) / n, ay + ((by - ay) * k) / n]).map(([x, y]) => [x - r, y - r, x + r, y + r, 2]);
  });
}

// Map, drawn at the real pixel size so text stays readable on a phone.
// look(box) gives either levels: [{mb, on, was}] to draw each half as its own level, or pays: the percentage paid.
// lines are whole storm tracks with a name; track is the one that can be shifted by km and played back.
function drawMap(host, { look, track, km = 0, lines = [], select, peek, name, places = true }) {
  const [west, east, south, north] = [-78.82, -75.48, 17.02, 19.03];
  const W = host.clientWidth, left = 44, right = 8, top = 8, bottom = 46, kx = (W - left - right) / (east - west), ky = kx / Math.cos((18 * Math.PI) / 180);
  const H = (north - south) * ky + top + bottom, edge = H - bottom, x = (lon) => left + (lon - west) * kx, y = (lat) => top + (north - lat) * ky;
  const small = kx < 150, id = host.id, out = [], xy = ([lon, lat], up = 0) => [x(lon), y(lat + up)], shape = (ps, up = 0) => ps.map((p) => xy(p, up).map((v) => v.toFixed(1)).join()).join(" ");
  const near = (d) => d / DATA.km_per_degree, labels = [], taken = [], dark = [], sloped = [], tiny = kx < 80;
  out.push(`<defs><pattern id="${id}-bands" width="8" height="4" patternUnits="userSpaceOnUse"><rect width="8" height="4" fill="var(--plate)"/><rect width="8" height="2" fill="var(--band)"/></pattern>
    <clipPath id="${id}-clip"><rect x="${left}" y="${top}" width="${W - left - right}" height="${edge - top}"/></clipPath></defs>
    <rect x="${left}" y="${top}" width="${W - left - right}" height="${edge - top}" fill="var(--plate)"/>`);
  for (let lon = -78.5; lon < east - 0.1; lon += 0.5) {
    out.push(`<path class="graticule" d="M${x(lon)} ${top}V${edge}"/>`);
    if (!small || lon % 1 === 0) out.push(`<text x="${x(lon)}" y="${edge + 20}" text-anchor="middle">${-lon}°W</text>`);
  }
  for (let lat = 17.5; lat < north; lat += 0.5) out.push(`<path class="graticule" d="M${left} ${y(lat)}H${W - right}"/><text x="${left - 11}" y="${y(lat) + 4}" text-anchor="end">${lat}°</text>`);
  const limits = [], solids = [], values = [], numbers = [];
  for (const b of DATA.boxes) {
    const { levels, pays = 0, text } = look(b), square = b.corners.length === 4, box = `data-box="${b.number}"`;
    const lons = b.corners.map((c) => c[0]), lats = b.corners.map((c) => c[1]), [cx, cy] = centre(b.corners);
    // Labels go in the square corner: a triangle has only one, so they slide along its edges. A rectangle's number starts at its top left.
    const corner = b.corners.find((c) => b.corners.some((d) => d !== c && d[0] === c[0]) && b.corners.some((d) => d !== c && d[1] === c[1]));
    const inset = ([lon, lat], w, along = 0, down = 0) => [x(lon) + (lon < cx ? 1 : -1) * (w + 2 + along * kx), y(lat) + (lat > cy ? 1 : -1) * (10 + down * kx)];
    out.push(`<g ${select ? `role="button" tabindex="-1" ${box} aria-pressed="false" aria-label="${esc(text)}"` : ""}>`);
    if (levels) levels.forEach((l, i) => {
      const part = half(b.corners, i ? -1 : 1), [px, py] = xy(centre(part)), ys = part.map((p) => y(p[1])), room = square ? Math.max(...ys) - Math.min(...ys) > 15 : kx > 170;
      out.push(`<polygon data-level="${i}" points="${shape(part)}" fill="url(#${id}-bands)"/>`);
      if (l.on || l.was) solids.push(`<polygon ${l.on ? `data-solid="${b.number}-${i}"` : ""} points="${shape(part)}" class="${l.on ? "solid" : ""}" ${l.was ? 'style="stroke:var(--ink);stroke-width:4"' : ""} ${l.on ? "" : 'fill="none"'}/>`);
      // On a phone the pressure keeps to the right edge, so the box number beside it is not read as one more digit.
      if (l.mb && (room || l.was)) values.push({ text: l.was && !small ? `${l.was} → ${l.mb}` : l.mb, size: small ? 11 : 13, bold: true, cls: l.on ? "on" : "", attr: l.on ? `data-solid="${b.number}-${i}"` : "", must: !!l.was,
        spots: (w) => (small && square ? [[x(Math.max(...lons)) - w - 1, py]] : l.was ? [[px, py + 5], [px + 7, py + 5]] : [0, -14, 14].map((dx) => [px + dx, py])) });
      if (!i) limits.push(`<path class="limit" d="M${shape(part.filter((p) => !b.corners.includes(p))).replace(" ", "L")}"/>`);
    });
    else if (pays) {
      out.push(`<polygon data-pays="${b.number}" points="${shape(b.corners)}" fill="var(--pays)"/>`);
      dark.push([x(Math.min(...lons)), y(Math.max(...lats)), x(Math.max(...lons)), y(Math.min(...lats))]);
      if (!square) sloped.push(dark.at(-1)); // its far corner is not dark, so only its own labels go there
      const width = (Math.max(...lons) - Math.min(...lons)) * kx, exact = pct(pays), grid = [0, 0.09, -0.09, 0.18, -0.18, 0.27, -0.27, 0.35, -0.35].flatMap((v) => [0, 0.08, -0.08, 0.16, -0.16, 0.24, -0.24].map((u) => [u, v]));
      // The label says "about" where a phone has no room for the decimals. The table under the map has them.
      values.push({ text: small && exact.length > 4 ? `~${Math.round(pays)}%` : exact, size: small ? 11 : 13, bold: true, must: true, cls: "paid", box: numbers.length, attr: `data-pays="${b.number}"`,
        spots: (w) => [...grid.map(([u, v]) => { // in a rectangle the text never leaves the box
          const room = square ? Math.max(0, width / 2 - w) : width * 0.12;
          return [x(cx) + Math.max(-room, Math.min(room, u * width)), y(cy) + v * width * (square ? 1 : 0.5)];
        }), ...(square ? [] : [[0, 0.16], [0, 0], [0.05, 0], [0.1, 0], [0, 0.22], [0, 0.28]].map(([u, v]) => inset(corner, w, u, v)))] });
    } else out.push(`<polygon points="${shape(b.corners)}" fill="none"/>`);
    limits.push(`<polygon class="outline" ${box} points="${shape(b.corners)}"/>`);
    const spots = square ? (w) => [[0, 1], [1, 1], [0, 0], [1, 0]].map(([u, v]) => inset([Math[u ? "max" : "min"](...lons), Math[v ? "max" : "min"](...lats)], w))
      : (w) => [[0, 0], [0.1, 0], [0, 0.1], [0.2, 0], [0, 0.2], [0.1, 0.1], [0, 0.28]].map(([u, v]) => inset(corner, w, u, v));
    numbers.push({ text: b.number, size: small ? 10 : 11, must: true, cls: pays ? "no paid" : "no", attr: `data-no="${b.number}"`, spots });
    out.push(`<polygon class="pick" points="${shape(b.corners)}"/></g>`);
  }
  out.push(`<g pointer-events="none">${limits.join("")}${solids.join("")}<polyline class="coast" points="${shape(COAST)}"/>`);
  if (places) for (const [, lon, lat] of PLACES) {
    out.push(`<rect class="town" x="${x(lon) - 2.5}" y="${y(lat) - 2.5}" width="5" height="5"/>`);
    if (!small) taken.push([x(lon) - 4, y(lat) - 4, x(lon) + 4, y(lat) + 4]);
  }
  out.push(`<g clip-path="url(#${id}-clip)">${lines.map((l) => `<polyline class="track" pathLength="1" points="${shape(l.points)}"/>`).join("")}`);
  for (const l of lines) {
    const line = along(l.points.map((p) => xy(p)));
    taken.push(...line);
    labels.push({ text: esc(l.name), size: 12, bold: true, spots: (w, h) => line.flatMap(([ax, ay]) => around(ax + 3, ay + 3, 6)(w, h)) });
  }
  if (track) {
    const { points, times } = track, at = points.map((p) => xy(p, near(km))), dot = small ? 5 : 7;
    const fix = (t) => new Date(t).getUTCHours() % 6 === 0 && t.endsWith(":00Z"); // landfalls and the like fall between the 6-hour fixes
    out.push(`<polygon class="rounding" points="${shape(points, near(ROUNDING_KM))} ${shape([...points].reverse(), -near(ROUNDING_KM))}"/>`);
    if (km) out.push(`<polyline class="was" points="${shape(points)}"/>`, points.map((p) => `<circle cx="${xy(p)[0]}" cy="${xy(p)[1]}" r="3" fill="var(--soft)"/>`).join(""));
    out.push(`<polyline class="ghost" data-ghost points="${shape(points)}" visibility="hidden"/><path class="hair" data-hair visibility="hidden"/>
      <polyline class="casing" pathLength="1" points="${shape(points, near(km))}"/><polyline class="track" pathLength="1" points="${shape(points, near(km))}"/>
      ${at.map(([px, py], i) => `<circle class="fix" data-fix="${i}" cx="${px}" cy="${py}" r="${(fix(times[i]) ? 5 : 3.5) * (small ? 0.75 : 1)}"/>`).join("")}<circle class="head" data-head r="5" visibility="hidden"/>`);
    taken.push(...along(at), ...at.map(([px, py]) => [px - dot, py - dot, px + dot, py + dot, 1]));
    points.forEach(([, , mb], i) => { if (mb !== null) labels.push({ text: `${mb} mb`, size: small ? 11 : 12, cls: "reading", attr: `data-fix="${i}"`, spots: around(...at[i], 8) }); });
  }
  out.push("</g>");
  const inside = [left + 2, top + 2, W - right - 2, edge - 2];
  if (places) {
    if (!tiny) labels.push({ text: "Caribbean Sea", size: small ? 12 : 13, cls: "sea", spots: (w, h) => [[left + 12 + w, edge - 10 - h], [W - right - 12 - w, edge - 10 - h]] });
    if (!small) for (const [place, lon, lat] of PLACES) labels.push({ text: place, cls: "place", spots: around(x(lon), y(lat), 5) });
  }
  // Box numbers and values come first: they are what the page is about. Towns only help to find one's way.
  const put = (some, blocked = taken, on) => out.push(place(some, blocked, inside, on).svg);
  if (!track) put([...values, ...numbers]);
  else numbers.forEach((number, i) => {
    // The number moves to another spot in its box when that leaves the percentage more room.
    const value = values.find((v) => v.box === i), tries = value ? number.spots(0).map((_, at) => [{ ...number, spots: (w) => [number.spots(w)[at]] }, value]) : [[number]];
    const best = tries.map((pair) => place(pair, [...taken], inside)).reduce((a, b) => (b.cost < a.cost ? b : a));
    out.push(best.svg);
    taken.splice(0, taken.length, ...best.taken);
  });
  put(labels, taken.concat(sloped), dark);
  out.push("</g>");
  // Chart border and scale bar: black and white in turn, a quarter of a degree and 25 km at a time. The scale stays outside the frame.
  const bars = [], unit = near(25) * ky, by = H - 13, side = (from, to) => { const cuts = [from]; for (let v = Math.floor(from * 4 + 1) / 4; v < to; v += 0.25) cuts.push(v); return [...cuts, to]; };
  out.push(`<text x="${left + 1}" y="${H - 5}" text-anchor="end">0</text><text x="${left + 12 + 2 * unit}" y="${H - 5}">50 km</text>`);
  bars.push([left + 6, by, unit, 5, 1], [left + 6 + unit, by, unit, 5, 0]);
  side(west, east).forEach((v, i, all) => { if (all[i + 1]) for (const at of [top - 5, edge]) bars.push([x(v), at, (all[i + 1] - v) * kx, 5, i % 2]); });
  side(south, north).forEach((v, i, all) => { if (all[i + 1]) for (const at of [left - 5, W - right]) bars.push([at, y(all[i + 1]), 5, (all[i + 1] - v) * ky, i % 2]); });
  out.push(bars.map(([a, b, w, h, fill]) => `<rect x="${a}" y="${b}" width="${w}" height="${h}" fill="${fill ? "var(--ink)" : "var(--plate)"}" stroke="var(--ink)" stroke-width=".75"/>`).join(""));
  host.innerHTML = `<svg viewBox="0 0 ${W} ${H}" height="${H}" role="${select ? "group" : "img"}" aria-label="${esc(name)}">${out.join("")}</svg>`;
  host.scale = { xy, kx, ky, left, right: W - right, top, edge, west, east, north };
  if (!select) return;
  const all = [...host.querySelectorAll("g[data-box]")];
  all.forEach((g, i) => {
    const n = +g.dataset.box;
    g.onclick = () => select(n);
    g.onpointermove = (e) => peek(n, +e.target.dataset.level); // the outline on top has no level, so look below it
    g.onfocus = () => { if (g.matches(":focus-visible")) peek(n); };
    g.onkeydown = (e) => {
      const to = { ArrowRight: i + 1, ArrowDown: i + 1, ArrowLeft: i - 1, ArrowUp: i - 1, Home: 0, End: all.length - 1 }[e.key];
      if (e.key === "Enter" || e.key === " ") select(n);
      else if (to === undefined) return;
      else { const next = all.at(to % all.length); all.forEach((o) => (o.tabIndex = o === next ? 0 : -1)); next.focus(); }
      e.preventDefault();
    };
  });
  host.onpointerleave = () => peek(null);
}
const levelsOf = (b) => b.levels.map((l) => ({ mb: l.mb, on: l.tested_by.length > 0 }));

// The ground: every track NOAA has on record, in the order they happened. Decoration only. One shade is the brightest it can get, however many tracks cross, so text on it stays readable.
let drawing = 0;
function drawGround(ms = 0) {
  const c = $("ground"), W = c.clientWidth, H = c.clientHeight, fine = Math.min(devicePixelRatio, 2), pen = c.getContext("2d"), { tracks } = DATA.atlantic;
  const kx = Math.max(W / 62, 13), ky = kx / Math.cos((25 * Math.PI) / 180), at = (lon, lat) => [(lon + 98) * kx, H * 0.62 + (18 - lat) * ky];
  c.width = W * fine; c.height = H * fine;
  pen.scale(fine, fine);
  pen.strokeStyle = getComputedStyle(c).color;
  pen.globalAlpha = 0.5;
  const line = (t) => {
    let lon = 0, lat = 0, last;
    pen.beginPath();
    for (let i = 0; i < t.length; i += 2) {
      const p = at((lon += t[i] / 5), (lat += t[i + 1] / 5));
      if (last) pen.quadraticCurveTo(...last, (last[0] + p[0]) / 2, (last[1] + p[1]) / 2); else pen.moveTo(...p);
      last = p;
    }
    pen.lineTo(...last);
    pen.stroke();
  };
  cancelAnimationFrame(drawing);
  let n = 0;
  const start = performance.now(), step = (now) => {
    for (const to = ms && !calm.matches ? Math.min(((now - start) / ms) * tracks.length, tracks.length) : tracks.length; n < to; n++) line(tracks[n]);
    if (n < tracks.length) drawing = requestAnimationFrame(step);
  };
  step(start);
  return at;
}

// View 1: coverage. Pointing at a level previews its box, selecting keeps it, Escape lets go.
let selected = 17;
const tested = (b) => b.levels.filter((l) => l.tested_by.length).length;

function showBox(n, level) {
  $("box-detail").innerHTML = n === null
    ? '<h3 class="figure">No box</h3><p class="soft">Point at a box on the map or a row in the table to read its two levels. Select one to keep it here.</p>'
    : `<h3 class="figure">Box ${n}</h3>` + BOXES[n].levels.map((l, i) => `<div${i === level ? ' class="at"' : ""}><span class="figure">${l.mb} mb</span> ${levelStamp(l)}
    <p><strong>${LEVELS[i]}.</strong> At or below this, the box ${i ? "pays 100%" : "starts paying at 30%"}. ${l.tested_by.length
      ? `${esc(l.tested_by.join(", "))} would no longer match if this number were 1 mb off.`
      : "No reference storm's payout changes if this number is 1 mb off, so a match says nothing about it."}</p></div>`).join("");
}
function peekBox(n, level) {
  document.querySelectorAll("#map [data-box]").forEach((e) => {
    e.classList.toggle("hot", +e.dataset.box === n);
    e.querySelectorAll("[data-level]").forEach((l) => l.classList.toggle("at", +e.dataset.box === n && +l.dataset.level === level));
  });
  showBox(n ?? selected, level);
}
function selectBox(n) {
  selected = n;
  document.querySelectorAll("#audit-map g[data-box]").forEach((g, i) => { g.setAttribute("aria-pressed", +g.dataset.box === n); g.tabIndex = n === null ? -(i > 0) : -(+g.dataset.box !== n); });
  document.querySelectorAll("#levels [data-box]").forEach((r) => (+r.dataset.box === n ? r.setAttribute("aria-current", "true") : r.removeAttribute("aria-current")));
  showBox(n);
}
function chooseBox(n) { selectBox(n); say(() => $("box-detail").innerText); }
function drawAudit() {
  drawMap($("audit-map"), {
    select: chooseBox, peek: peekBox, name: "Map of Jamaica with the bond's 19 boxes, each split into Level One above and Level Two below. Arrow keys move between boxes, Enter selects.",
    look: (b) => ({ levels: levelsOf(b), text: `Box ${b.number}. ${b.levels.map((l, i) => `${LEVELS[i]} ${l.mb} millibars, ${l.tested_by.length ? "tested" : "not tested"}`).join(". ")}` }),
  });
  selectBox(selected);
}
// The opening: the reference storms cross the chart in order, and a level turns from bands to buff when the storm that tests it gets there.
let opening = [];
function playStorms(wait = 0) {
  opening.forEach((a) => a.finish());
  if (calm.matches) return;
  const host = $("audit-map"), CROSS = 650, move = (el, frames, delay, duration, fill = "backwards") => opening.push(el.animate(frames, { delay, duration, fill }));
  host.firstChild.insertAdjacentHTML("beforeend", '<g clip-path="url(#audit-map-clip)"></g>');
  const layer = host.firstChild.lastChild;
  opening = [];
  // Storms in a row that test nothing share one label, which gives it time to be read.
  const runs = [];
  for (const [id, s] of Object.entries(DATA.storms)) if (s.reference) {
    const levels = DATA.boxes.flatMap((b) => b.levels.flatMap((l, i) => (l.tested_by.includes(s.name) ? [[b.number, i]] : [])));
    if (!levels.length && runs.at(-1)?.quiet) runs.at(-1).storms.push([id, s, levels]); else runs.push({ quiet: !levels.length, storms: [[id, s, levels]] });
  }
  for (const { quiet, storms } of runs) {
    const slot = quiet ? 240 : 900, names = storms.map(([, s]) => esc(s.name.split(" ")[0])).join(", ");
    layer.insertAdjacentHTML("beforeend", `<text class="halo" opacity="0" x="${host.scale.right - 12}" y="${host.scale.top + 26}" text-anchor="end" style="font-size:14px;font-weight:600">${quiet ? `${names}: no level tested` : `${esc(storms[0][1].name)} tests ${count(storms[0][2].length)} levels`}</text>`);
    move(layer.lastElementChild, { opacity: [1, 1] }, wait, slot * storms.length, "none");
    for (const [id, s, levels] of storms) {
      const at = s.points.map((p) => host.scale.xy(p)), line = at.map((p) => p.join()).join(" ");
      layer.insertAdjacentHTML("beforeend", `<g opacity="0"><polyline class="casing" pathLength="1" points="${line}"/><polyline class="track" pathLength="1" points="${line}"/></g>`);
      const lines = layer.lastElementChild;
      for (const l of lines.children) move(l, { strokeDasharray: ["0 1", "1 0"] }, wait, CROSS);
      move(lines, { opacity: [1, 1, 0] }, wait, CROSS + 300);
      for (const [n, i] of levels) {
        const lowest = nearRow(id, 0).boxes.find((b) => b[0] === n)[4];
        host.querySelectorAll(`[data-solid="${n}-${i}"]`).forEach((e) => move(e, e.tagName === "text" ? { stroke: ["var(--plate)", "var(--tested)"] } : { opacity: [0, 1] }, wait + CROSS * travelled(at, lowest), 200));
      }
      wait += slot;
    }
  }
  Promise.allSettled(opening.map((a) => a.finished)).then(() => layer.remove());
}
// The first look at this view: the ground is drawn, the chart grows out of Jamaica's place on it, then the storms run.
// All of it ends inside five seconds, and a press, a key or a scroll ends it at once.
function openChart() {
  if (document.hidden) return document.addEventListener("visibilitychange", openChart, { once: true }); // opened in a background tab
  const at = drawGround(900), sheet = $("map-sheet"), box = sheet.getBoundingClientRect(), [x, y] = at(-78.82, 19.03), [right] = at(-75.48, 17.02), size = (right - x) / box.width;
  if (calm.matches) return;
  playStorms(700);
  opening.push(sheet.animate([{ transform: `translate(${x - box.left}px, ${y - box.top}px) scale(${size})`, opacity: 0 }, { opacity: 1, offset: 0.3 }, { transform: "none" }], { delay: 200, duration: 500, easing: EASE.easing, fill: "backwards" }));
}

function fillAudit() {
  const { tracks, from, to } = DATA.atlantic;
  $("replay").onclick = () => playStorms();
  $("ground-note").textContent = `The lines behind this page are drawn from NOAA's record of ${tracks.length.toLocaleString("en-US")} Atlantic storms, ${from} to ${to}.`;
  const all = DATA.boxes.length * LEVELS.length, sure = DATA.boxes.reduce((n, b) => n + tested(b), 0);
  $("headline").textContent = `${upper(count(REFERENCE.length))} past storms agree with this reading of the bond. They test ${sure} of its ${all} payout levels.`;
  const testers = REFERENCE.filter((s) => DATA.boxes.some((b) => b.levels.some((l) => l.tested_by.includes(s.name)))).map((s) => s.name);
  $("audit-key").innerHTML = `<li><i class="t"></i><b>${sure} tested</b>: a storm would stop matching if the number were wrong</li>
    <li><i class="n"></i><b>${all - sure} NOT TESTED</b>: a wrong number would still match</li>
    <li>In each box, Level One is above Level Two. Pressures in mb.</li>
    <li>${esc(testers.join(" and "))} test all ${sure}. The other ${count(REFERENCE.length - testers.length)} storms test none.</li>`;
  $("levels").innerHTML = table(["Box", "#Level One, mb", "#Level Two, mb", "Tested by"], DATA.boxes.map((b) => {
    const storms = [...new Set(b.levels.flatMap((l) => l.tested_by))];
    return `<tr data-box="${b.number}"><th scope="row">${b.number}</th>${b.levels.map((l, i) => `<td data-level="${i}" class="num ${l.tested_by.length ? "on" : "off"}"><b>${l.mb}</b><span class="sr">${l.tested_by.length ? " tested" : " not tested"}</span></td>`).join("")}
      <td>${tested(b) ? `<b>${tested(b) === 2 ? "Both" : "Half"}</b>: ${esc(storms.join(", "))}` : '<span class="soft">NOT TESTED</span>'}</td></tr>`;
  }));
  const run = DATA.runs.gate0_baseline_b_1, { change } = run.steps.find((s) => s.change), first = DATA.conventions.find((c) => c.name === change.target).value;
  const arrows = { a: "rules", b: "payouts", c: "all match", down: "which storms fail", back: "one changed rule", d: "no repair left" };
  $("flow").innerHTML = `<ol>
    <li style="grid-area:read"><h3>1. The model reads the contract</h3><p>Gemini turns the quoted clauses and three maps into rules. Code checks each quote word for word.</p><p>${DATA.boxes.length} boxes, ${all} levels, ${DATA.conventions.length} rules</p></li>
    <li style="grid-area:replay"><h3>2. Code replays the storms</h3><p>Plain Python works out each storm's payout from NOAA's tracks. No model is involved.</p><p>${upper(count(REFERENCE.length))} storms, ${count(REFERENCE.length)} payouts</p></li>
    <li style="grid-area:check" class="vault"><h3>3. A sealed checker compares</h3><p>A separate process holds the issuer's table. It names the storms that fail, never the right answer or the gap.</p><p>${run.steps.map((s) => `${stamp(s.verdict)}${s.mismatched.length ? ` on ${esc(s.mismatched.join(", "))}, then ` : ""}`).join("")}</p></li>
    <li style="grid-area:fix"><h3>4. The model may repair one rule</h3><p>It picks from a fixed list and must quote the clause. It cannot enter a number. Then the storms run again.</p><p>${plain(upper(change.target))}: <del>${plain(first)}</del> <ins>${plain(change.new_value)}</ins></p></li></ol>
    <ul><li style="grid-area:match">${stamp(run.status, "big")}<p>This bond ended here. The ${all - sure} levels no storm tests stay marked NOT TESTED.</p></li>
    <li style="grid-area:abstain">${stamp(DATA.runs.gate0_tamper1_1.status, "big")}<p>An altered map ended here. When the wording supports no change, or four checks are used up, the audit does not guess.</p></li></ul>
    ${Object.entries(arrows).map(([to, what]) => `<div class="to ${to}" style="grid-area:${to}" aria-hidden="true"><span>${what}</span></div>`).join("")}`;
  document.querySelectorAll("#levels tbody tr").forEach((r) => {
    r.onclick = () => chooseBox(+r.dataset.box);
    r.onpointermove = (e) => peekBox(+r.dataset.box, +e.target.closest("td, th").dataset.level);
  });
  $("levels").onpointerleave = () => peekBox(null);
}

// Views 2 and 3: one recorded run, step by step
function stepsOf(run) {
  const oracle = (s) => `<br>Sealed oracle: ${stamp(s.verdict)}${s.mismatched.length ? ` on ${esc(s.mismatched.join(", "))}` : ""}`;
  const items = run.steps.map((s) => s.change
    ? `<li>The repair agent, told which storm failed but not by how much, proposed <strong>${plain(`${s.change.target} = ${s.change.new_value}`)}</strong>. Its basis in the text: ${s.change.basis === "silent" ? '<span class="silent">silent</span>' : esc(s.change.basis)}.${oracle(s)}
       <details><summary>Quote and the model's reasoning</summary><blockquote>${esc(s.change.quote)}</blockquote><p class="soft">${esc(s.change.reasoning)}</p></details></li>`
    : `<li>One reader turned the clauses and maps into rules. The engine replayed ${count(REFERENCE.length)} storms.${oracle(s)}</li>`);
  if (run.failure) items.push(`<li>The run stopped: ${esc(run.failure)}.</li>`);
  return `<ol class="steps">${items.join("")}</ol><p>Result: ${stamp(run.status)}</p>`;
}

function runPanel(host, names, title, also = () => {}) {
  const id = `${host.id}-pick`;
  host.innerHTML = `<div class="controls"><div><label for="${id}">Recorded run</label><select id="${id}">${names.map((n) => `<option>${n}</option>`).join("")}</select></div>
    <button data-needs-live hidden>Run it now</button></div><p class="soft" data-needs-snapshot>Shown from the recording. Start the local engine with <code>python -m trigger_trial --serve</code> to run it again.</p>
    <p class="soft" data-note role="status"></p><div data-steps></div>`;
  const pick = host.querySelector("select"), button = host.querySelector("button"), note = host.querySelector("[data-note]"), steps = host.querySelector("[data-steps]");
  const show = (run) => { steps.innerHTML = stepsOf(run); also(run); };
  pick.onchange = () => { note.textContent = ""; show(DATA.runs[pick.value]); };
  button.onclick = async () => {
    button.disabled = pick.disabled = true;
    note.textContent = `Running ${title} through the pipeline and the sealed oracle…`;
    try {
      const run = await ask(host.id, `api/run?name=${encodeURIComponent(pick.value)}`, 60000);
      if (run) {
        show(run);
        note.textContent = `Ran just now in ${run.seconds} s. ${run.same_as_recording ? "Same result as the recording." : "The result DIFFERS from the recording."}`;
      }
    } catch {
      setLive(false, true);
      note.textContent = "The local engine stopped answering, so this is the recording. Restart it and reload the page.";
    }
    button.disabled = pick.disabled = false;
  };
  pick.onchange();
}
const runsOf = (arm) => Object.keys(DATA.runs).filter((n) => n.startsWith(`gate0_${arm}`));

// View 2: the rule diff, and Dean 2007
const dean = DATA.runs.gate0_baseline_b_1.dean;
const REPAIR = DATA.runs.gate0_baseline_b_1.steps.find((s) => s.change).change.target;
const box17 = (when) => { const i = dean[when].boxes.findIndex((b) => b[0] === 17), [, raw, limit, paid] = dean[when].boxes[i]; return { raw, limit, paid, compared: dean[when].compared[i] }; };
const GAP = +(box17("before").raw - box17("before").limit).toFixed(2);
let clause = REPAIR, reading = "after";

function showClause(name) {
  const c = DATA.conventions.find((k) => k.name === name), moved = name === REPAIR, { raw, compared } = box17("after");
  $("clause").innerHTML = `<p><strong>${plain(upper(c.name))}</strong>: ${esc(c.about)}. ${c.basis === "silent" ? '<span class="silent">The reader found no answer in the text.</span> The closest passage:' : "The reader took it from:"}</p><blockquote>${esc(c.quote)}</blockquote>`;
  $("dean").classList.toggle("tied", moved);
  $("tie").innerHTML = moved ? `<span class="silent">This silent clause decides it.</span> Rounding ${raw} mb to ${compared} mb brings box 17 to its limit.` : `${plain(upper(name))} did not change in the repair, so it is not what moved box 17.`;
}
function selectClause(name) {
  clause = name;
  document.querySelectorAll("#diff button").forEach((b) => b.setAttribute("aria-pressed", b.dataset.rule === name));
  showClause(name);
}
function drawDiff(run) {
  const changed = Object.fromEntries(run.steps.filter((s) => s.change).map((s) => [s.change.target, s.change.new_value]));
  $("diff").innerHTML = table(["Rule", "Contract text", "First reading", "After repair"], DATA.conventions.map((c) => {
    const now = changed[c.name], silent = c.basis === "silent";
    return `<tr${now ? ' class="differs"' : ""}><th scope="row"><button data-rule="${c.name}" aria-pressed="false">${plain(upper(c.name))}</button></th><td>${silent ? '<span class="silent">silent</span>' : esc(c.basis)}</td>
      <td>${now ? `<del>${plain(c.value)}</del>` : plain(c.value)}</td><td>${now ? `<ins>${plain(now)}</ins>` : '<span class="soft">same</span>'}</td></tr>`;
  }), `${Object.keys(changed).length} of ${DATA.conventions.length} rules changed`);
  document.querySelectorAll("#diff tbody tr").forEach((r) => {
    const button = r.querySelector("button"), name = button.dataset.rule;
    button.onclick = () => { selectClause(name); say(() => $("clause").innerText); };
    r.onpointerenter = () => showClause(name);
  });
  $("diff").onpointerleave = () => showClause(clause);
  selectClause(clause);
}

// One dot on a pressure scale. The two readings differ only in where it is compared with the limit.
function drawDean() {
  const host = $("dean-line"), W = host.clientWidth, H = 112, small = W < 480, { raw, limit } = box17("before");
  const x = (mb) => 8 + ((mb - limit + 0.5) / 1.5) * (W - 16), y = 56, ends = [limit - 0.5, limit, limit + 0.5, limit + 1];
  host.innerHTML = `<svg viewBox="0 0 ${W} ${H}" height="${H}" role="img" aria-label="Box 17 pays at or below ${limit} millibars. Dean's calculated pressure is ${raw}. Rounded to a whole millibar it is ${box17("after").compared}.">
    <rect x="${x(ends[0])}" y="${y - 14}" width="${x(limit) - x(ends[0])}" height="28" fill="var(--pays)"/>
    <text x="${x(ends[0]) + 8}" y="${y + 5}" style="fill:var(--plate);font-size:13px">${small ? "Pays" : "Box 17 pays"}</text>
    <path d="M${x(ends[0])} ${y + 14}H${x(ends[3])}" stroke="var(--ink)"/>
    ${ends.map((t, i) => `<path d="M${x(t)} ${y + 14}v6" stroke="var(--ink)"/><text x="${x(t)}" y="${y + 34}" text-anchor="${["start", "middle", "middle", "end"][i]}">${t} mb</text>`).join("")}
    <path d="M${x(limit)} ${y - 22}V${y + 14}" stroke="var(--ink)" stroke-width="2.5"/>
    <text x="${x(limit) - 6}" y="${y - 24}" text-anchor="end">${small ? `Limit ${limit}` : `Limit, ${limit} mb`}</text>
    <path class="moved" d="M${x(raw) - 9} ${y}H${x(limit) + 12}m7 -5l-7 5l7 5" fill="none" stroke="var(--silent)" stroke-width="2.5"/>
    <circle cx="${x(raw)}" cy="${y}" r="6" fill="var(--plate)" stroke="var(--ink)" stroke-width="1.5"/>
    <circle class="dot" cx="${x(raw)}" cy="${y}" r="6" fill="var(--ink)" data-by="${(x(box17("after").compared) - x(raw)).toFixed(1)}"/>
    <text x="${x(raw) - 5}" y="${y - 24}">${small ? `Dean ${raw}` : `Dean's calculated pressure, ${raw} mb`}</text></svg>`;
  readDean(reading);
}
function readDean(when) {
  reading = when;
  document.querySelectorAll("[data-reading]").forEach((b) => b.setAttribute("aria-pressed", b.dataset.reading === when));
  document.querySelectorAll("#dean-compare [data-when]").forEach((c) => c.classList.toggle("now", c.dataset.when === when));
  roll($("dean-usd"), usd(dean[when].pct));
  const dot = $("dean-line").querySelector(".dot");
  if (!dot) return;
  dot.style.transform = when === "after" ? `translateX(${dot.dataset.by}px)` : "none";
  $("dean-line").classList.toggle("repaired", when === "after");
}

function fillRepair() {
  const a = DATA.one_prompt.map((r) => r.pct), { before, after } = dean, was = box17("before"), others = DATA.readings.slice(1), open = others.filter(isSilent);
  const lo = Math.min(...a), hi = Math.max(...a), sure = DATA.one_prompt.filter((r) => r.status === "confirmed").length, [hits, all, tries, odds] = DATA.luck;
  $("repair-title").textContent = `Dean 2007 turns on ${GAP} of a millibar`;
  $("repair-intro").textContent = `The quoted clauses do not say how to round a storm's calculated pressure. Read literally, box 17 sees ${was.raw} mb, misses its ${was.limit} mb limit by ${GAP} mb and pays nothing. Rounded to a whole millibar, it pays.`;
  const cell = (when, html) => `<td class="num" data-when="${when}">${html}</td>`;
  $("dean-compare").innerHTML = table(["Dean 2007", "#First reading", "#After repair"], [
    ...before.boxes.flatMap(([n, , limit, p], i) => (p || after.boxes[i][3] ? [`<tr><th scope="row">Box ${n}<small>pays at or below ${limit} mb</small></th>${cell("before", `${pct(p)}<small>at ${before.compared[i]} mb</small>`)}${cell("after", `${pct(after.boxes[i][3])}<small>at ${after.compared[i]} mb</small>`)}</tr>`] : [])),
    `<tr class="sum"><th scope="row">Payout rate</th>${cell("before", pct(before.pct))}${cell("after", pct(after.pct))}</tr>`,
    `<tr class="sum"><th scope="row">Payout</th>${cell("before", usd(before.pct))}${cell("after", usd(after.pct))}</tr>`,
    `<tr><th scope="row">Sealed oracle</th>${cell("before", stamp("MISMATCH"))}${cell("after", stamp("MATCH"))}</tr>`], "Box by box, before and after")
    + `<p class="after"><strong>One prompt, no replay:</strong> ${count(a.length)} runs gave ${usd(lo)} to ${usd(hi)} (${pct(lo)} to ${pct(hi)}) and confirmed their own answer in ${sure} of ${a.length}. That is within ${pct(before.pct - lo)} of the first reading, so the single prompt most likely left box 17 out too; it did not itemise it. Nothing told it that Dean was wrong.</p>`;
  $("luck").innerHTML = `<p>From the first reading, <strong>${hits} of ${all}</strong> single changes match the reference. Picking ${tries} at random would find one <strong>${odds}</strong> of the time, so a match alone is weak evidence of reasoning.</p>
    <p><strong>${upper(count(others.length))} other readings</strong> give the same payouts on all ${count(REFERENCE.length)} storms. The quoted wording argues against ${others.length - open.length} of them. For the other ${open.length} the text is silent as well.</p>
    ${table(["Reading with the same payouts", "Contract text"], others.map((r) => `<tr><td>${plain(r)}</td><td>${open.includes(r) ? '<span class="silent">silent</span>' : "argues against it"}</td></tr>`))}
    <p class="after"><a href="#shift">See where these readings pay different amounts</a></p>`;
  $("arms").innerHTML = table(["Design", "#Exact runs", "#Wrong shown as confirmed", "#Cost at list price"], DATA.arms.map(([, what, exact, wrong, cost]) =>
    `<tr><th scope="row">${esc(upper(what))}</th><td class="num">${exact}</td><td class="num">${wrong}</td><td class="num">$${cost}</td></tr>`)) +
    `<p class="soft after">Five runs per design is a small sample. The first design had two readers; one reader did as well for about half the cost, so one reader is what ships.</p>`;
  document.querySelectorAll("[data-reading]").forEach((b) => (b.onclick = () => { readDean(b.dataset.reading); say(() => `${b.textContent}: ${pct(dean[reading].pct)}, ${usd(dean[reading].pct)}`); }));
  runPanel($("repair-run"), runsOf("baseline_b"), "this run", drawDiff);
}

// View 3: two altered maps, walked through together. It opens on the verdict, so nothing has to be clicked to see the result.
const STEPS = ["Alter one level", "Check every reading", "Verdict"];
let step = STEPS.length - 1;
const TAMPER = {
  tamper1: { title: "Altered where a storm tests the level",
    check: (last) => { const { tried, match } = DATA.tamper1; return `<div class="grid" data-grid></div><p><strong>${match} of ${tried}</strong> combinations of readings reproduce the reference payouts on this altered map. Each cell is one combination, tried offline; a match would be filled in. ${esc(last.mismatched.join(", "))}, drawn on the map, still fails after the last repair.</p>`; },
    end: () => "No proposal from the repair agent could have produced a false match, so the run abstains." },
  tamper2: { title: "Altered where no storm tests the level",
    check: (last, repairs) => `<p>${last.mismatched.length ? `${esc(last.mismatched.join(", "))} did not match` : `<strong>All ${count(REFERENCE.length)} storms</strong> match after ${count(repairs)} repair${repairs === 1 ? "" : "s"}`}. Changing this number moved none of their payouts, so the oracle has nothing to object to.</p>`,
    end: (a) => `The payouts match even though this number is wrong. That is why box ${a.box}, ${LEVELS[0]} is reported as <strong>NOT TESTED</strong>: a match never confirms the untested levels.` },
};
const alteredIn = (arm) => { const a = DATA.runs[runsOf(arm)[0]].altered[0]; return { ...a, index: a.level === "min_cp1" ? 0 : 1 }; };
const lastCheck = (arm) => DATA.runs[runsOf(arm)[0]].steps.at(-1);
function drawTampers() {
  for (const arm in TAMPER) {
    const a = alteredIn(arm), failed = lastCheck(arm).mismatched;
    drawMap($(`${arm}-map`), { places: false, name: `Map with box ${a.box}, ${LEVELS[a.index]} marked as altered from ${a.printed} to ${a.read} millibars${step && failed.length ? `, and the track of ${failed.join(", ")}, which still fails` : ""}`,
      lines: step ? REFERENCE.filter((s) => failed.includes(s.name)) : [],
      look: (b) => ({ levels: levelsOf(b).map((l, i) => (b.number === a.box && i === a.index ? { ...l, mb: a.read, was: a.printed } : { on: l.on })) }) });
  }
  const host = document.querySelector("[data-grid]"), W = host.clientWidth, { tried, match } = DATA.tamper1, across = W < 480 ? 48 : 96, c = W / across, H = Math.ceil(tried / across) * c;
  host.innerHTML = `<svg viewBox="0 0 ${W} ${H + 1}" height="${H + 1}" role="img" aria-label="${tried} cells, ${match} of them filled in"><defs><pattern id="cells" width="${c}" height="${c}" patternUnits="userSpaceOnUse"><path d="M${c} 0H0V${c}" fill="none" stroke="var(--soft)"/></pattern></defs>
    <rect width="${W}" height="${H}" fill="var(--plate)"/>${Array.from({ length: match }, (_, i) => `<rect x="${(i % across) * c}" y="${Math.floor(i / across) * c}" width="${c}" height="${c}" fill="var(--tested)"/>`).join("")}<rect data-scan width="${c}" height="${H}" fill="var(--ink)" opacity="0"/><rect width="${W}" height="${H}" fill="url(#cells)" stroke="var(--soft)"/></svg>`;
}
function goTo(n) {
  step = n;
  document.querySelectorAll("[data-step]").forEach((b) => (+b.dataset.step === n ? b.setAttribute("aria-current", "step") : b.removeAttribute("aria-current")));
  document.querySelectorAll("[data-from]").forEach((e) => {
    const show = +e.dataset.from <= n, was = e.classList.contains("later");
    e.classList.toggle("later", !show);
    if (show && was && !calm.matches) e.animate([{ opacity: 0 }, { opacity: 1 }], EASE);
  });
  $("next-step").textContent = n < STEPS.length - 1 ? `Next: ${STEPS[n + 1].toLowerCase()}` : "Walk through it";
  if (view !== "tamper") return;
  drawTampers();
  if (calm.matches) return;
  if (n === 1) { // the storm that will fail runs, and every combination is passed over without one being filled in
    document.querySelectorAll("#tampers .track").forEach((t) => t.animate({ strokeDasharray: ["0 1", "1 0"] }, 650));
    const scan = document.querySelector("[data-scan]"), W = scan.ownerSVGElement.clientWidth;
    scan.animate({ transform: ["none", `translateX(${W}px)`], opacity: [1, 1] }, { duration: 1400, easing: `steps(${Math.round(W / scan.width.baseVal.value)})` });
  }
  if (n === 2) document.querySelectorAll("#tampers .stamp.big").forEach((e) => e.animate([{ transform: "scale(0.85)", opacity: 0 }, { transform: "none", opacity: 1 }], EASE));
}
function fillTampers() {
  $("walk").innerHTML = `<ol>${STEPS.map((s, i) => `<li><button data-step="${i}">${i + 1}. ${s}</button></li>`).join("")}</ol><button id="next-step"></button>`;
  $("tampers").innerHTML = Object.entries(TAMPER).map(([arm, t]) => {
    const a = alteredIn(arm);
    return `<div><h3>${t.title}</h3><p>Box ${a.box}, ${LEVELS[a.index]} was changed from <del style="color:inherit">${a.printed}</del> to <strong>${a.read} mb</strong> ${levelStamp(BOXES[a.box].levels[a.index])} The reader read the altered number faithfully.</p>
      <div class="map" id="${arm}-map"></div><div data-from="1">${t.check(lastCheck(arm), DATA.runs[runsOf(arm)[0]].steps.filter((s) => s.change).length)}</div><div data-from="2"><div id="${arm}-end"></div><p class="after">${t.end(a)}</p></div><div id="${arm}-run"></div></div>`;
  }).join("");
  for (const arm in TAMPER) runPanel($(`${arm}-run`), runsOf(arm), "the altered map", (run) => ($(`${arm}-end`).innerHTML = stamp(run.status, "big")));
  const tell = (n) => { goTo(n); say(() => `Step ${n + 1} of ${STEPS.length}: ${STEPS[n]}. ${[...document.querySelectorAll(`[data-from="${n}"]`)].map((e) => e.innerText).join(" ")}`); };
  document.querySelectorAll("[data-step]").forEach((b) => (b.onclick = () => tell(+b.dataset.step)));
  $("next-step").onclick = () => tell((step + 1) % STEPS.length);
  goTo(step);
}

// View 4: track shift
let storm = "AL022024", km = 8, row = null; // row: the engine's answer now on screen
const gapOf = (r) => Math.max(...r.pct) - Math.min(...r.pct);
const nearRow = (s, k) => DATA.shifts[s][Math.round(k) + DATA.max_km];

// The shift nearest to the recorded track where 1 km more moves the payout by 10 points or more. A box starts paying at 30%.
function firstJump(rows) {
  const at = (k) => rows[k + DATA.max_km].pct[0];
  for (let d = 1; d <= DATA.max_km; d++) for (const side of [1, -1]) if (Math.abs(at(d * side) - at((d - 1) * side)) >= 10) return { km: d * side, from: at((d - 1) * side), to: at(d * side) };
}
const between = (k) => `between ${Math.abs(k) - 1} and ${where(k)}`;

function drawShift() {
  resetTrack();
  const s = DATA.storms[storm], [now] = row.pct, gap = gapOf(row), jump = firstJump(DATA.shifts[storm]), down = row.pct[DOWN];
  const boxesOpen = !!$("shift-more").querySelector("details[open]"), paid = Object.fromEntries(row.boxes.map(([n, , p]) => [n, p]));
  drawMap($("shift-map"), { track: s, km, name: `${s.name} track, ${where(km)}`, look: (b) => ({ pays: paid[b.number] }) });
  drawPlot(jump);
  $("read-where").textContent = `${s.name}, ${where(km)}`;
  roll($("read-now"), usd(now));
  $("read-rate").textContent = `${pct(now)} of the bond, matched reading`;
  roll($("read-down"), usd(down));
  $("read-down-rate").textContent = `${pct(down)} of the bond. The text is silent on how to round`;
  roll($("read-gap"), usd(gap));
  $("read-gap-why").textContent = gap ? `The ${count(REFERENCE.length)} reference storms cannot say which reading is right` : "Every reading pays the same here";
  document.querySelectorAll("#shift-read [data-split]").forEach((e) => e.classList.toggle("silent", e.dataset.split === "gap" ? gap > 0 : down !== now));
  $("shift-table").innerHTML = table(["Reading", "#Payout", "#Difference"], DATA.readings.map((r, i) => {
    const d = row.pct[i] - now, differs = Math.abs(d) > 1e-9;
    return `<tr${differs ? ' class="differs"' : ""}><td>${plain(r)}${i ? "" : " <strong>(matched)</strong>"}${i && isSilent(r) ? ' <span class="silent">(text is silent)</span>' : ""}</td><td class="num">${usd(row.pct[i])}</td><td class="num">${i ? (differs ? `${d > 0 ? "+" : "−"}${usd(Math.abs(d))}` : '<span class="soft">same</span>') : ""}</td></tr>`;
  }));
  $("jump").textContent = jump ? `Nearest jump: ${between(jump.km)}, ${usd(jump.from)} to ${usd(jump.to)}` : `No jump within ${DATA.max_km} km of the recorded track`;
  $("shift-more").innerHTML = `<p>${jump ? `The nearest jump in payout is ${Math.abs(jump.km) <= ROUNDING_KM ? "within" : "beyond"} the ±${ROUNDING_KM} km that rounding alone can move the track data.` : `Moving the track by up to ${DATA.max_km} km, north or south, never moves the payout by 10 points or more in one step.`}</p>
    <details${boxesOpen ? " open" : ""}><summary>Boxes this track crosses</summary>${row.boxes.length ? `<div class="scroll">${table(["Box", "#Lowest pressure", "#Level One", "#Pays"], row.boxes.map(([n, mb, p]) => `<tr><td>${n}</td><td class="num">${mb.toFixed(2)} mb</td><td class="num">${BOXES[n].levels[0].mb} mb</td><td class="num">${pct(p)}</td></tr>`))}</div>` : "<p>None.</p>"}</details>
    <p class="soft">${s.reference ? `Reference storm. The oracle checks its unshifted payout against ${s.reference === "actual" ? "a published real payout" : "the issuer's modelled figure"}.` : "Not a reference storm: the oracle has no payout to check it against."}</p>`;
  $("km").setAttribute("aria-valuetext", `${where(km)}, ${usd(now)}${gap ? `, readings ${usd(gap)} apart` : ""}`);
}

const spoken = () => `${DATA.storms[storm].name}, ${$("km").getAttribute("aria-valuetext")}`;

// Every way of moving the track ends here. Nothing is drawn until its own numbers are in, so figures and position always belong together.
async function updateShift() {
  if (!live) km = Math.round(km);
  $("storm").value = storm;
  $("km").value = km;
  let answer = nearRow(storm, km);
  if (live) {
    try { answer = await ask("shift", `api/shift?storm=${storm}&km=${km}`); } catch { setLive(false, true); return updateShift(); }
  }
  if (!answer || view !== "shift") return;
  row = answer;
  drawShift();
}
let queued = 0;
function moveTo(k, s = storm) {
  halt();
  script = null;
  km = Math.max(-DATA.max_km, Math.min(DATA.max_km, Math.round(k * 10) / 10));
  storm = s;
  // A fast drag asks once a frame at most. shortcut: an engine slower than a frame redraws only when the drag slows down;
  // this one answers in about 4 ms, so draw late answers at their own position only if it ever gets slower.
  queued ||= requestAnimationFrame(() => { queued = 0; updateShift(); });
}
// A finding is shown as a move, so the jump is seen where it happens: one kilometre at a time from the recorded track.
function sweep(s, target) {
  const total = Math.min(Math.abs(target) * 110, 900);
  say(spoken);
  if (calm.matches) return moveTo(target, s);
  moveTo(0, s);
  script = () => { halt(); km = target; updateShift(); };
  let spent = 0;
  run((passed) => {
    spent += passed;
    const k = Math.trunc(target * Math.min(spent / total, 1));
    if (k !== km) { km = k; updateShift(); }
    if (spent >= total) script = null;
    return spent < total;
  });
}

// Pointing at the chart or the map previews that shift in both. A click moves the track there.
let hover = null;
function preview(k, lon) {
  hover = k;
  const plot = $("shift-plot"), map = $("shift-map"), show = (el, on) => el?.setAttribute("visibility", on ? "visible" : "hidden"), find = (host, part) => host.querySelector(`[data-${part}]`);
  for (const el of [find(plot, "cross"), find(map, "ghost"), find(map, "hair")]) show(el, k !== null);
  plot.querySelectorAll("[data-tick]").forEach((t) => show(t, true));
  show(find(plot, "idle"), k === null);
  if (k === null) return;
  const { x, y, base, top, left, right } = plot.scale, p = nearRow(storm, k).pct[0], px = x(k), py = y(p), chip = (part, text, cx, cy, from, to) => {
    ruler.font = `600 11.5px ${FIG}`;
    const w = ruler.measureText(text).width + 10, g = find(plot, part), at = Math.max(from + w / 2, Math.min(to - w / 2, cx));
    g.firstChild.setAttribute("width", w);
    g.firstChild.setAttribute("x", -w / 2);
    g.lastChild.textContent = text;
    g.setAttribute("transform", `translate(${at} ${cy})`);
  };
  find(plot, "hairs").setAttribute("d", `M${px} ${top}V${base + 32}M${left} ${py}H${right}`);
  chip("km-chip", k === 0 ? "0 km" : `${Math.abs(k)} km ${k > 0 ? "N" : "S"}`, px, base + 41, left - 6, right + 6);
  chip("usd-chip", usd(p), 0, py, 0, left - 2);
  plot.querySelectorAll('[data-tick="usd"]').forEach((t) => show(t, Math.abs(t.getAttribute("y") - 4 - py) > 16));
  plot.querySelectorAll('[data-tick="km"]').forEach((t) => show(t, Math.abs(t.getAttribute("x") - px) > 48));
  const m = map.scale, points = DATA.storms[storm].points, up = k / DATA.km_per_degree;
  find(map, "ghost").setAttribute("transform", `translate(0 ${-up * m.ky})`);
  const lons = points.map((q) => q[0]), mid = lon ?? (Math.max(Math.min(...lons), m.west) + Math.min(Math.max(...lons), m.east)) / 2, lat = latAt(mid);
  const [mx, my] = lat === null ? [] : m.xy([mid, lat], up);
  find(map, "hair").setAttribute("d", lat === null ? "" : `M${mx.toFixed(1)} ${m.top}V${m.edge}M${m.left} ${my.toFixed(1)}H${m.right}`);
}
// Latitude of the recorded track at a longitude, or null where the track does not reach.
function latAt(lon) {
  const { points } = DATA.storms[storm];
  for (let i = 1; i < points.length; i++) {
    const [a, b] = [points[i - 1], points[i]], t = (lon - a[0]) / (b[0] - a[0]);
    if (t >= 0 && t <= 1) return a[1] + t * (b[1] - a[1]);
  }
  return null;
}

function drawPlot(jump) {
  const host = $("shift-plot"), W = host.clientWidth, H = 208, l = 66, r = 14, t = 26, b = 52, m = DATA.max_km, base = H - b, rows = DATA.shifts[storm];
  const x = (k) => l + ((k + m) / (2 * m)) * (W - l - r), y = (p) => t + (1 - p / 100) * (base - t), y0 = (k) => y(rows[k + m].pct[0]).toFixed(1);
  // Steps are drawn moving out from the recorded track, so a jump stands at the first kilometre that pays the new amount.
  let path = `M${x(-m)} ${y0(-m)}`;
  for (let k = -m + 1; k <= m; k++) path += k <= 0 ? `V${y0(k)}H${x(k)}` : `H${x(k)}V${y0(k)}`;
  const chip = (part) => `<g data-${part}><rect y="-9" height="18" fill="var(--ink)"/><text y="4.5" text-anchor="middle" style="fill:var(--plate);font-weight:600"></text></g>`;
  host.innerHTML = `<svg viewBox="0 0 ${W} ${H}" height="${H}" role="img" aria-label="Payout of ${esc(DATA.storms[storm].name)} for every shift from ${m} km south to ${m} km north. ${jump ? `It jumps from ${usd(jump.from)} to ${usd(jump.to)} ${between(jump.km)}.` : "It never jumps."}">
    <rect x="${x(-ROUNDING_KM)}" y="${t}" width="${x(ROUNDING_KM) - x(-ROUNDING_KM)}" height="${base - t}" fill="var(--round)"/>
    <path d="M${x(-ROUNDING_KM)} ${t}V${base}M${x(ROUNDING_KM)} ${t}V${base}" stroke="var(--soft)" stroke-width=".75"/>
    <text class="soft" x="${x(0)}" y="${t - 11}" text-anchor="middle">±${ROUNDING_KM} km</text>
    ${[0, 50, 100].map((p) => `<path d="M${l} ${y(p)}H${W - r}" stroke="var(--${p ? "rule" : "ink"})"/><text data-tick="usd" x="${l - 8}" y="${y(p) + 4}" text-anchor="end">$${(p / 100) * DATA.principal_usd / 1e6}M</text>`).join("")}
    <path d="${rows.map((q, i) => (gapOf(q) > 1e-9 ? `M${x(Math.max(-m, i - m - 0.5))} ${base + 7}H${x(Math.min(m, i - m + 0.5))}` : "")).join("")}" stroke="var(--silent)" stroke-width="6" shape-rendering="crispEdges"/>
    ${(W < 480 ? [-m, 0, m] : [-m, -m / 2, 0, m / 2, m]).map((k) => `<path d="M${x(k)} ${base}v14" stroke="var(--ink)"/><text data-tick="km" x="${x(k)}" y="${base + 27}" text-anchor="${k === m ? "end" : k === -m ? "start" : "middle"}">${k === 0 ? "0" : `${Math.abs(k)} km ${k > 0 ? "N" : "S"}`}</text>`).join("")}
    <path d="${path}" fill="none" stroke="var(--ink)" stroke-width="2.25"/>
    <path d="M${x(km)} ${t}V${base + 14}" stroke="var(--ink)" stroke-dasharray="2 3"/><circle cx="${x(km)}" cy="${y(row.pct[0])}" r="5" fill="var(--plate)" stroke="var(--ink)" stroke-width="2.5"/>
    <text data-idle class="soft" x="${l}" y="${base + 45}">Matched reading, in 1 km steps</text>
    <g data-cross visibility="hidden"><path data-hairs fill="none" stroke="var(--ink)" stroke-width="1" shape-rendering="crispEdges"/>${chip("km-chip")}${chip("usd-chip")}</g></svg>`;
  host.scale = { x, y, base, top: t, left: l, right: W - r };
  // The slider sits on the same scale, so its handle stands under the line it moves.
  $("km").style.marginLeft = `${l - 7}px`;
  $("km").style.width = `${W - l - r + 14}px`;
  if (hover !== null) preview(hover);
}

// How much of a line is behind a position given as point number plus fraction, from 0 to 1.
function travelled(at, now) {
  const legs = at.slice(1).map((p, n) => Math.hypot(p[0] - at[n][0], p[1] - at[n][1])), sum = (list) => list.reduce((a, v) => a + v, 0), i = Math.min(Math.floor(now), legs.length - 1);
  return (sum(legs.slice(0, i)) + legs[i] * (now - i)) / sum(legs);
}

// Track playback. One clock in hours since the first fix, and one function that shows the map at any moment of it.
const HOUR_MS = 110; // eighteen storm hours take about two seconds
let clock = null;
const UTC = new Intl.DateTimeFormat("en-GB", { day: "numeric", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit", timeZone: "UTC" });
const hoursOf = ({ times }) => times.map((t) => (Date.parse(t) - Date.parse(times[0])) / 36e5);

function resetTrack() {
  if (frame && clock !== null) halt();
  clock = null;
  const { times } = DATA.storms[storm];
  $("play").textContent = calm.matches ? "Step track" : "Play track";
  $("clock").innerHTML = `<b>${UTC.format(Date.parse(times[0]))} to ${UTC.format(Date.parse(times.at(-1)))} UTC.</b> ${times.length} recorded positions.`;
}
function drawMoment(h) {
  clock = h;
  const s = DATA.storms[storm], hours = hoursOf(s), map = $("shift-map"), i = Math.max(0, hours.findLastIndex((t) => t <= h && t < hours.at(-1))), part = (h - hours[i]) / (hours[i + 1] - hours[i]), now = i + part;
  const at = s.points.map((p) => map.scale.xy(p, km / DATA.km_per_degree));
  const done = travelled(at, now), show = (sel, on) => map.querySelectorAll(sel).forEach((e) => e.setAttribute("visibility", on ? "visible" : "hidden"));
  map.querySelectorAll(".track, .casing").forEach((l) => { l.style.strokeDasharray = "1 1"; l.style.strokeDashoffset = 1 - done; });
  const head = map.querySelector("[data-head]");
  head.setAttribute("cx", at[i][0] + (at[i + 1][0] - at[i][0]) * part);
  head.setAttribute("cy", at[i][1] + (at[i + 1][1] - at[i][1]) * part);
  show("[data-head]", true);
  at.forEach((_, n) => show(`[data-fix="${n}"]`, n <= now));
  // A paying box is outlined when the track enters it and filled where its lowest pressure is taken: that is what decides the payout.
  for (const [n, , p, enters, lowest] of row.boxes) if (p) {
    map.querySelectorAll(`.outline[data-box="${n}"]`).forEach((e) => e.classList.toggle("entered", enters <= now));
    show(`[data-pays="${n}"]`, lowest <= now);
    map.querySelectorAll(`[data-no="${n}"]`).forEach((e) => e.classList.toggle("paid", lowest <= now));
  }
  // The latest box entered, but one that pays is not talked over by a later one that does not: a track can clip it in a moment.
  const [last] = row.boxes.filter((b) => b[3] <= now).sort((a, b) => (b[2] > 0) - (a[2] > 0) || b[3] - a[3]), minutes = Date.parse(s.times[0]) + Math.floor(h * 6) * 6e5;
  $("clock").innerHTML = `<b>${UTC.format(minutes)} UTC.</b> ${last ? (last[4] <= now
    ? `Box ${last[0]}: lowest pressure ${last[1].toFixed(2)} mb, Level One ${BOXES[last[0]].levels[0].mb} mb. Pays ${pct(last[2])}.` : `Enters box ${last[0]}.`) : "Outside every box."}`;
}
function playTrack() {
  const hours = row && hoursOf(DATA.storms[storm]), end = hours?.at(-1);
  if (!row) return;
  if (frame && clock !== null) { halt(); $("play").textContent = "Play track"; return; }
  halt();
  if (calm.matches) { // no motion: each press shows the next recorded position
    const next = clock === null ? 0 : hours.find((t) => t > clock);
    if (next === undefined) return drawShift();
    drawMoment(next);
    return say(() => $("clock").innerText);
  }
  $("play").textContent = "Pause";
  drawMoment(clock ?? 0);
  run((passed) => {
    const h = Math.min(clock + passed / HOUR_MS, end);
    drawMoment(h);
    if (h < end) return true;
    halt();
    drawShift();
    say(spoken);
  });
}

function fillShift() {
  const options = (keep) => Object.entries(DATA.storms).filter(([, s]) => !!s.reference === keep).map(([i, s]) => `<option value="${i}">${esc(s.name)}</option>`).join("");
  $("storm").innerHTML = `<optgroup label="Reference storms">${options(true)}</optgroup><optgroup label="Other storms">${options(false)}</optgroup>`;
  $("shift-intro").textContent = `Move a whole storm track north or south. The engine recalculates the payout under the matched reading and under the ${count(DATA.readings.length - 1)} others that the reference storms cannot tell apart from it.`;
  $("spread-key").textContent = `The ${count(DATA.readings.length)} readings disagree here`;
  const slider = $("km");
  slider.min = -DATA.max_km;
  slider.max = DATA.max_km;
  $("storm").onchange = (e) => { moveTo(0, e.target.value); say(spoken); };
  slider.oninput = () => moveTo(+slider.value);
  // Browsers disagree on the size of a page step, and an arrow key moves 0.1 km in live mode.
  slider.onkeydown = (e) => {
    const big = { PageUp: 5, PageDown: -5 }[e.key] ?? (e.shiftKey ? { ArrowRight: 1, ArrowUp: 1, ArrowLeft: -1, ArrowDown: -1 }[e.key] : undefined);
    if (big) { e.preventDefault(); moveTo(km + big); }
  };
  document.querySelectorAll("[data-storm]").forEach((b) => (b.onclick = () => sweep(b.dataset.storm, +b.dataset.km)));
  $("play").onclick = playTrack;
  const plot = $("shift-plot"), map = $("shift-map"), clip = (k) => Math.max(-DATA.max_km, Math.min(DATA.max_km, Math.round(k)));
  const onPlot = (e) => { const { left, right } = plot.scale; return [clip(((e.clientX - plot.getBoundingClientRect().left - left) / (right - left)) * 2 * DATA.max_km - DATA.max_km)]; };
  // On the map: the shift that would bring the track to this spot.
  const onMap = (e) => {
    const box = map.getBoundingClientRect(), m = map.scale, lon = m.west + (e.clientX - box.left - m.left) / m.kx, lat = latAt(lon), k = lat === null ? NaN : (m.north - (e.clientY - box.top - m.top) / m.ky - lat) * DATA.km_per_degree;
    return Math.abs(k) <= DATA.max_km ? [clip(k), lon] : [null];
  };
  for (const [host, at] of [[plot, onPlot], [map, onMap]]) {
    host.onpointermove = (e) => { if (!frame) preview(...at(e)); };
    host.onpointerleave = () => preview(null);
    host.onclick = (e) => { const [k] = at(e); if (k !== null) { moveTo(k); say(spoken); } };
  }
}

// Page
// What each view shows by itself the first time it is opened, and again when its finding is followed.
const SHOWS = {
  map: openChart,
  repair: () => { selectClause(REPAIR); play([0, () => readDean("before")], [900, () => readDean("after")]); },
  tamper: () => play([0, () => goTo(0)], [1200, () => goTo(1)], [2900, () => goTo(2)]),
  shift: () => sweep("AL022024", firstJump(DATA.shifts.AL022024).km),
};
const FINDINGS = [
  { view: "repair", text: () => `Dean 2007: ${box17("before").raw} mb against a ${box17("before").limit} mb limit, and the clause is silent` },
  { view: "tamper", text: () => `Altered map: ${DATA.tamper1.match} of ${DATA.tamper1.tried} combinations match, so it abstains` },
  { view: "shift", text: () => { const { km: k } = firstJump(DATA.shifts.AL022024); return `${DATA.storms.AL022024.name}, ${where(k)}: ${usd(gapOf(nearRow("AL022024", k)))} between readings`; } },
];
const seen = new Set();
let finding = null;
function fillFindings() {
  $("findings").innerHTML = FINDINGS.map((f, i) => `<li><a href="#${f.view}" data-finding="${i}">${esc(f.text())}</a></li>`).join("");
  document.querySelectorAll("[data-finding]").forEach((a) => (a.onclick = (e) => {
    if (!e.ctrlKey && !e.metaKey && !e.shiftKey) finding = FINDINGS[a.dataset.finding];
    follow(e);
  }));
}
function fillLimits() {
  const real = REFERENCE.filter((s) => s.reference === "actual").map((s) => s.name);
  $("limits").innerHTML = `<ul>
    <li>${esc(DATA.note)}</li>
    <li>Of the ${REFERENCE.length} reference storms, ${esc(real.join(" and "))} are published real payouts. The rest are the issuer's modelled figures for storms before the bond existed.</li>
    <li>The box outlines are the coordinates the model read from the prospectus map. The coastline (Natural Earth, public domain) and town positions are approximate and for orientation only.</li>
    <li>The storm tracks behind the page are NOAA HURDAT2 too, thinned to about one position a day. They are decoration: no figure uses them.</li>
    <li>Track playback uses the times recorded in HURDAT2 and assumes a steady speed between two recorded positions.</li>
    <li>The issuer's data file and Event Calculation Agent Agreement are not public and were not used. This page is not an official source for the bond.</li>
    <li>Contract: IBRD, Jamaica 2024 catastrophe-linked notes, XS2806459314. Tracks: NOAA HURDAT2, public domain. Model: gemini-helium. Typefaces: National Park, B612 and Source Sans 3, SIL Open Font License. Built with Claude Code.</li></ul>`;
}

// One view at a time, each with its own address. A hidden view has no width, so only the open one is drawn.
const VIEWS = { map: drawAudit, repair: drawDean, tamper: drawTampers, shift: updateShift };
const TABS = [...document.querySelectorAll("[role=tab]")];
let view = null;
// Following a #link makes the browser drop keyboard focus, so a plain click changes the address here instead.
function follow(e) {
  if (e.ctrlKey || e.metaKey || e.shiftKey) return;
  e.preventDefault();
  const { hash } = e.currentTarget;
  if (location.hash !== hash) history.pushState(null, "", hash);
  openView();
}
function openView() {
  const wanted = location.hash.slice(1), first = view === null, was = view, followed = finding;
  view = Object.hasOwn(VIEWS, wanted) ? wanted : "map";
  const same = was === view;
  finding = null;
  const show = followed || !seen.has(view);
  seen.add(view);
  halt();
  skip();
  TABS.forEach((a) => { const on = a.hash === `#${view}`; a.setAttribute("aria-selected", on); a.tabIndex = on ? 0 : -1; if (on) document.title = `${a.textContent}: Trigger Trial, Jamaica 2024 catastrophe bond audit`; });
  const swap = () => {
    document.querySelectorAll("main > section").forEach((s) => (s.hidden = s.id !== view));
    VIEWS[view]();
    scrollTo(0, 0);
    if (show) SHOWS[view]();
    if (followed) document.querySelector(`#${view} h2`).focus({ preventScroll: true });
    if (wanted === "how") { $("how").scrollIntoView(); $("how-title").focus({ preventScroll: true }); }
  };
  if (first || same || calm.matches || document.hidden || !document.startViewTransition) return swap();
  document.startViewTransition(swap).ready.catch(() => {}); // a faster second click skips the first fade, which is fine
}
[...TABS, $("how-link")].forEach((a) => (a.onclick = follow));
TABS.forEach((a, i) => (a.onkeydown = (e) => {
  const to = { ArrowRight: i + 1, ArrowLeft: i - 1, Home: 0, End: TABS.length - 1 }[e.key];
  if (e.key === " ") a.click();
  else if (to === undefined) return;
  else { const next = TABS.at(to % TABS.length); next.focus(); next.click(); }
  e.preventDefault();
}));
// Whoever starts to use the page has seen enough of a sequence that plays by itself.
for (const type of ["pointerdown", "keydown", "wheel", "beforeprint"]) addEventListener(type, () => { skip(); document.getAnimations().forEach((a) => a.finish()); }, { capture: true, passive: true });
addEventListener("keydown", (e) => {
  if (e.key !== "Escape") return;
  if (frame) { halt(); if (clock !== null) $("play").textContent = "Play track"; return; }
  if (view === "map") selectBox(null), peekBox(null);
  if (view === "repair") selectClause(REPAIR);
  if (view === "shift" && row) { preview(null); if (clock !== null) drawShift(); }
});

// Labels are placed by their measured width, so the figure font has to be in before the first map is drawn. A missing one is not waited for long.
const lettering = Promise.allSettled(["", "bold ", "italic "].map((style) => document.fonts.load(`${style}12px B612`)));
Promise.race([lettering, new Promise((go) => setTimeout(go, 1500))]).then(() => {
  fillAudit(); fillRepair(); fillTampers(); fillShift(); fillFindings(); fillLimits(); setLive(false); openView();
  if (view !== "map") drawGround(900);
  addEventListener("hashchange", openView);
  calm.addEventListener("change", () => { halt(); if (view === "shift") updateShift(); });
  let width = innerWidth, timer;
  addEventListener("resize", () => { if (innerWidth !== width) { width = innerWidth; clearTimeout(timer); timer = setTimeout(() => { VIEWS[view](); drawGround(); }, 150); } });
  // A static host has no api folder, so look at who is serving before asking: a missing file would be logged as an error.
  if (location.protocol.startsWith("http")) fetch("data.js", { method: "HEAD" }).then((r) => (r.headers.get("server") ?? "").startsWith("TriggerTrial") ? ask("status", "api/status") : null).then((s) => { if (s?.engine === "live") { setLive(true); if (view === "shift") updateShift(); } }).catch(() => {});
});
