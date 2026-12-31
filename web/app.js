"use strict";
// Keep a clean copy before adding charts and event rows. A saved case replaces
// just the initial state, so opening and saving it again does not grow the file.
const template = "<!doctype html>\n" + document.documentElement.outerHTML;
const $ = (id) => document.getElementById(id);
const on = (id, name, action) => $(id).addEventListener(name, action);
const put = (id, value) => {
  $(id).textContent = value;
};
const feeds = ["BTC", "ETH", "SOL"];
const DAY = 86400,
  PAGE = 8;
const tapes = JSON.parse($("tapes").textContent);
const decode = (s) => Uint8Array.from(atob(s), (c) => c.charCodeAt(0));
const fixed = (x, n = 2) =>
  !Number.isFinite(x)
    ? "—"
    : Math.abs(x) > 99999 || (x !== 0 && Math.abs(x) < 10 ** -n / 2)
      ? x.toExponential(2)
      : x.toFixed(n);
const pct = (x, n = 2) =>
  !Number.isFinite(x)
    ? "—"
    : (x > 0 ? "+" : x < 0 ? "−" : "") + fixed(Math.abs(x), n) + "%";
const count = (x) => x.toLocaleString("en-GB");
const price = (v) =>
  v.toLocaleString("en-GB", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 4,
  });
const clock = (t) => new Date(t * 1000).toISOString().slice(11, 19);
const seconds = (s) =>
  s.split(":").reduce((n, v, i) => n + Number(v) * [3600, 60, 1][i], 0);
const clamp = (x, a, b) => Math.min(b, Math.max(a, x));
const clampPct = (x) => clamp(x, 0, 100);
// Candle prices are decimal cents, but market expressions are evaluated in binary64.
const qualifies = (value) => Math.abs(value) + 1e-12 >= s.cut;
const valid = (n) => Number.isFinite(n) && n > 0;
const change = (a, b) => {
  if (!valid(a) || !valid(b)) return NaN;
  const v = ((b - a) / a) * 100;
  return Number.isFinite(v) ? v : NaN;
};
const label = (p, lo, hi) => {
  if (!Number.isFinite(lo) || !Number.isFinite(hi))
    return "Unbounded or unresolved";
  if (!valid(p) || lo <= 0) return "Non-positive possible";
  return lo > p ? "Up" : hi < p ? "Down" : "Uncertain";
};
const formulaText = () =>
  $("expr")
    .value.trim()
    .replaceAll("×", "*")
    .replaceAll("÷", "/")
    .replaceAll("−", "-");
let wasm,
  tape,
  quotes,
  loaded,
  token = 0,
  s,
  view,
  selected,
  page = 0,
  zoom = 10;
let chartInfo, peaks, ranked, eventSet, coverageKey;
const scenarios = ["delayed", "frozen", "shock"];
const defaults = [1, 60, 5];

function writeFormula(formula) {
  const bytes = new TextEncoder().encode(formula);
  if (bytes.length > 256) throw Error("Formula exceeds 256 bytes");
  new Uint8Array(wasm.memory.buffer, wasm.text_ptr(), bytes.length).set(bytes);
  return bytes.length;
}

async function unpack(day) {
  const stream = new Blob([decode(tapes[day])])
    .stream()
    .pipeThrough(new DecompressionStream("deflate"));
  const data = new Int32Array(await new Response(stream).arrayBuffer());
  if (data.length !== DAY * 3) throw Error("The bundled session is incomplete");
  for (let i = 3; i < data.length; i++) data[i] += data[i - 3];
  return data;
}

function fail(message) {
  $("error").hidden = false;
  put("error", message);
  $("loading").hidden =
    $("results").hidden =
    $("save").disabled =
    $("export").disabled =
      true;
}

function settings() {
  const mode = +$("mode").value,
    start = seconds($("start").value),
    amount = +$("amount").value;
  return {
    formula: formulaText(),
    day: $("date").value,
    mode,
    amount,
    start,
    leg: $("leg").selectedIndex,
    cut: +$("cut").value,
    begin: mode === 1 ? start : mode === 0 ? amount : 1,
    end: mode === 1 ? Math.min(DAY, start + amount) : DAY,
  };
}

async function run(focus) {
  const id = ++token;
  if (!$("form").checkValidity())
    return fail("Check the formula, time and fault settings above.");
  const next = settings();
  try {
    if (loaded !== next.day) {
      const raw = await unpack(next.day);
      if (id !== token) return;
      tape = raw;
      const address = wasm.tape_ptr();
      new Uint32Array(wasm.memory.buffer, address, raw.length).set(raw);
      loaded = next.day;
    }
    const mask = wasm.simulate(
      writeFormula(next.formula),
      next.mode,
      next.amount,
      next.start,
    );
    if (mask < 0)
      throw Error(
        new TextDecoder().decode(
          new Uint8Array(wasm.memory.buffer, wasm.text_ptr(), -mask),
        ),
      );
    quotes = new Float64Array(wasm.memory.buffer, wasm.output_ptr(), DAY * 4);
    s = next;
    s.mask = mask;
    put("help", "Use BTC, ETH, SOL and + − × ÷ ( )");
    for (const [i, opt] of [...$("leg").options].entries())
      opt.disabled = !(mask & (1 << i));
    if ($("leg").selectedOptions[0].disabled)
      $("leg").selectedIndex = feeds.findIndex((_, i) => mask & (1 << i));
    for (const b of document.querySelectorAll(".shortcut button"))
      b.classList.toggle("selected", b.dataset.preset === s.formula);
    $("loading").hidden = $("error").hidden = true;
    $("results").hidden = $("save").disabled = $("export").disabled = false;
    coverageKey = null;
    summarise(focus);
  } catch (error) {
    if (id === token) fail(error.message);
  }
}
function reference(t) {
  return quotes[4 * (s.mode === 1 ? s.start - 1 : t - 1)];
}
function trial(t, leg = s.leg) {
  const p = reference(t);
  const a = change(p, quotes[4 * t]),
    b = change(p, quotes[4 * t + leg + 1]),
    gap = Math.abs(b - a);
  return {
    t,
    a,
    b,
    gap,
    flip: (a < 0 && b > 0) || (a > 0 && b < 0),
    ok: Number.isFinite(gap),
  };
}
function tally(leg) {
  const v = { flips: [], large: [], unsafe: [], all: [], flat: 0 };
  for (let t = s.begin; t < s.end; t++) {
    const r = trial(t, leg);
    if (!r.ok) {
      v.unsafe.push(r);
      continue;
    }
    v.all.push(r);
    if (qualifies(r.a)) {
      v.large.push(r);
      if (r.flip) v.flips.push(r);
      if (r.b === 0) v.flat++;
    }
  }
  return v;
}
function summarise(focus) {
  s.leg = $("leg").selectedIndex;
  s.cut = +$("cut").value;
  const name = feeds[s.leg];
  $("comparison").replaceChildren();
  for (let i = 0; i < 3; i++) {
    if (!(s.mask & (1 << i))) continue;
    const v = tally(i);
    const b = document.createElement("button");
    b.textContent = feeds[i] + " " + count(v.flips.length);
    b.title =
      "Apply the fault to " +
      feeds[i] +
      " · " +
      count(v.large.length) +
      " qualifying moves";
    if (i === s.leg) {
      view = v;
      b.className = "active";
    }
    b.onclick = () => {
      $("leg").selectedIndex = i;
      summarise();
    };
    $("comparison").append(b);
  }
  put("count", count(view.flips.length));
  put(
    "of",
    "of " +
      count(view.large.length) +
      " qualifying moves · " +
      count(view.flat) +
      " flat",
  );
  put("series-name", name + " " + scenarios[s.mode]);
  const fault = [
    s.amount + "s delay on " + name + " in each independent trial.",
    name +
      " frozen from " +
      clock(s.start) +
      " for " +
      (s.end - s.begin) +
      "s.",
    name + " shifted by " + pct(s.amount) + " in each independent trial.",
  ][s.mode];
  put(
    "explain",
    fault +
      " " +
      count(s.end - s.begin) +
      " trials. " +
      (s.mode === 1
        ? "Measured from the pre-freeze close."
        : "Each starts from the previous matched close.") +
      (!view.large.length
        ? " No qualifying moves. Showing available trials."
        : ""),
  );
  put(
    "invalid",
    view.unsafe.length
      ? count(view.unsafe.length) +
          " trials excluded · non-positive or undefined"
      : "",
  );
  $("filter").value = view.flips.length
    ? "flips"
    : view.large.length
      ? "large"
      : view.unsafe.length
        ? "unsafe"
        : "all";
  rank();
  const chosen =
    Number.isInteger(focus) && focus >= s.begin && focus < s.end
      ? focus
      : ranked[0].t;
  peaks = buildPeaks();
  select(chosen, true);
}
function rank() {
  eventSet = $("filter").value;
  ranked =
    eventSet === "all" ? view.all.concat(view.unsafe) : view[eventSet].slice();
  if (eventSet !== "unsafe")
    ranked.sort((a, b) => b.ok - a.ok || b.gap - a.gap || a.t - b.t);
  put("sort", eventSet === "unsafe" ? "By time" : "By largest gap");
  page = 0;
}
function renderRows() {
  const start = page * PAGE;
  $("rows").replaceChildren();
  for (const r of ranked.slice(start, start + PAGE)) {
    const button = document.createElement("button");
    if (selected === r.t) button.className = "active";
    button.onclick = () => select(r.t);
    for (const text of [clock(r.t), pct(r.a), pct(r.b)]) {
      const span = document.createElement("span");
      span.textContent = text;
      button.append(span);
    }
    $("rows").append(button);
  }
  if (!ranked.length) {
    const p = document.createElement("p");
    p.textContent =
      "No events in this selection. Try all trials or lower the move threshold.";
    $("rows").append(p);
  }
  put(
    "page",
    ranked.length
      ? count(start + 1) +
          "–" +
          count(Math.min(start + PAGE, ranked.length)) +
          " of " +
          count(ranked.length)
      : "0 events",
  );
  $("more").disabled = start + PAGE >= ranked.length;
  $("back").disabled = !page;
}
function select(t, follow = false) {
  selected = clamp(t, s.begin, s.end - 1);
  if (follow) {
    const idx = ranked.findIndex((r) => r.t === selected);
    if (idx >= 0) page = Math.floor(idx / PAGE);
  }
  const r = trial(selected);
  put("when", clock(selected) + " UTC");
  $("prev").disabled = selected === s.begin;
  $("next").disabled = selected === s.end - 1;
  put(
    "badge",
    !r.ok
      ? "Invalid quote"
      : r.flip
        ? "Direction flipped"
        : r.b === 0
          ? "Flat simulation"
          : r.a === 0
            ? "Flat reference"
            : "Same direction",
  );
  $("badge").className = "pill" + (!r.ok || r.flip ? " alert" : "");
  put("actual", pct(r.a));
  put("simulated", pct(r.b));
  put("gap", fixed(r.gap));
  for (const id of ["actual", "simulated", "gap"])
    $(id).classList.toggle("compact", $(id).textContent.length > 8);
  if (r.ok) {
    const unit = document.createElement("small");
    unit.textContent = "pp";
    $("gap").append(unit);
  }
  put(
    "baseline",
    "Change from " + clock(s.mode === 1 ? s.start - 1 : selected - 1) + " UTC",
  );
  renderRows();
  plot();
  timeline();
  audit();
  updateAge();
}
function probe(ptr, size = 8) {
  const copy = Array.from(new Float64Array(wasm.memory.buffer, ptr, size));
  if (!quotes.byteLength)
    quotes = new Float64Array(wasm.memory.buffer, wasm.output_ptr(), DAY * 4);
  return copy;
}
function audit() {
  const radius = $("radius").valueAsNumber / 100;
  if (!Number.isFinite(radius) || radius < 0 || radius > 1) {
    $("radius").value = "0.1";
    return audit();
  }
  const leg = s.leg,
    name = feeds[leg],
    p = reference(selected),
    real = tape[3 * selected + leg] / 100;
  const detail = probe(wasm.detail(selected, leg, radius));
  const [obs, low, high, l, h] = detail;
  const within = real >= low && real <= high;
  put("observation", name + " input · USDT");
  put("bounds", price(obs) + " → " + price(real));
  $("check").classList.toggle("warn", !within);
  put(
    "check",
    "Simulated → recorded. " +
      (within ? "Inside" : "Outside") +
      " the assumed " +
      price(low) +
      " to " +
      price(high) +
      " range.",
  );
  const sign = label(p, l, h);
  put(
    "interval",
    valid(p) && valid(l) && valid(h)
      ? pct(change(p, l), 3) + " to " + pct(change(p, h), 3)
      : sign,
  );
  put(
    "verdict",
    !valid(l) || !valid(h)
      ? "Check for zero crossings, division by zero or a loose interval."
      : !valid(p)
        ? "The reference must be positive."
        : (sign === "Uncertain"
            ? "The interval includes a flat move."
            : sign + " under the assumption.") +
          (!within ? " The recorded input breaks that assumption." : ""),
  );
  const local = detail[5 + leg];
  put(
    "sensitivity",
    valid(quotes[4 * selected + leg + 1]) && Number.isFinite(local)
      ? fixed(local, 3) + " ×"
      : "Unavailable",
  );
  put(
    "meaning",
    "Approximate percentage response to a 1% rise in " +
      name +
      " near the simulated price. Other inputs stay fixed.",
  );
  const bound =
    valid(l) && valid(h)
      ? "Over this price interval the smallest worst-case absolute log error is " +
        fixed(5000 * (Math.log(h) - Math.log(l))) +
        " log bp, at a quote of " +
        Math.exp((Math.log(l) + Math.log(h)) / 2).toPrecision(7) +
        "."
      : "A positive, bounded interval is needed to compute the log error.";
  put("certificate", bound + " Repeated inputs can widen the estimated range.");
  const key = [s.leg, radius].join("/");
  if (coverageKey !== key) {
    const [n, out, calls, breach, wrong, ties, invalid] = probe(
      wasm.coverage(leg, radius),
    );
    for (const [id, num, den] of [
      ["overall", out, n],
      ["conditional", breach, calls],
    ]) {
      put(id, den ? ((100 * num) / den).toFixed(2) + "%" : "—");
      $(id === "overall" ? "overall-bar" : "calls-bar").style.width =
        (den ? clampPct((100 * num) / den) : 0) + "%";
    }
    put(
      "accuracy",
      count(out) +
        " of " +
        count(n) +
        " recorded inputs fell outside the assumed range. " +
        (calls
          ? count(breach) +
            " of " +
            count(calls) +
            " definite directions had an out-of-range input. " +
            count(wrong) +
            " signs were wrong, " +
            count(ties) +
            " matched moves were flat and " +
            count(invalid) +
            " could not be scored."
          : "No trial gave a definite direction.") +
        " This test uses every trial regardless of the move filter.",
    );
    coverageKey = key;
  }
  put("compare-time", clock(selected) + " UTC");
  $("alternatives").replaceChildren();
  for (const formula of new Set([
    s.formula,
    "ETH / BTC",
    "ETH + 0.03 * BTC",
    "ETH + 0.003 * BTC",
    "SOL / BTC",
    "SOL * ETH / BTC",
  ])) {
    const [base, matched, simulated, lo, hi] = probe(
      wasm.compare(writeFormula(formula), selected, leg, radius),
      5,
    );
    const row = $("alternatives").insertRow();
    const btn = document.createElement("button");
    btn.textContent = formula;
    if (!formula.toUpperCase().includes(name)) {
      btn.disabled = true;
      btn.title = "Unaffected by this feed";
    }
    btn.onclick = () => {
      $("expr").value = formula;
      run(selected);
    };
    row.insertCell().append(btn);
    for (const value of [
      pct(change(base, matched)),
      pct(change(base, simulated)),
      label(base, lo, hi),
    ])
      row.insertCell().textContent = value;
  }
}

// Conditional age at the selected observation. Compare equations with exactly
// the same carried inputs and assumptions. The hidden price enters only the audit.
const ageFields = ["budget", "speed", "initial", "scope", "protect"];
function ageText({ lo, hi, code }) {
  if (code === -2) return "Invalid quote";
  if (code === -4) return "Quote unverified";
  if (code === -3) return "No clear sign";
  if (code < 0) return "Check inputs";
  if (hi === 0) return "No age passes";
  if (!Number.isFinite(lo)) return "Unresolved";
  if (lo === 300) return "≥ 300 s";
  if (hi - lo <= 0.0000011) {
    if (hi < 0.00001) return "< 0.01 ms";
    const mid = (lo + hi) / 2;
    return (
      "≈ " +
      (mid < 0.1 ? (mid * 1000).toFixed(2) + " ms" : mid.toFixed(2) + " s")
    );
  }
  return "≥ " + (Math.floor(lo * 1000) / 1000).toFixed(3) + " s";
}

function updateAge() {
  const name = feeds[s.leg];
  put("age-time", clock(selected) + " UTC");
  put("one-feed", name + " only");
  $("age-model").hidden = s.mode === 2;
  $("age-unavailable").hidden = s.mode !== 2;
  if (s.mode === 2) return;
  const bad = ageFields.map($).find((el) => !el.validity.valid);
  $("age-error").hidden = !bad;
  $("age-output").hidden = !!bad;
  if (bad) {
    put(
      "age-error",
      "Enter a value between " +
        bad.min +
        " and " +
        bad.max +
        " for " +
        bad.closest("label").textContent.trim().toLowerCase() +
        ".",
    );
    return;
  }
  const [budget, speed, initial, scope, protect] = ageFields.map((id) =>
    Number($(id).value),
  );
  const calculate = (formula) => {
    const ptr = wasm.age_limit(
      writeFormula(formula),
      selected,
      s.leg,
      budget,
      initial,
      speed,
      scope | protect,
    );
    if (!ptr) throw Error("Could not evaluate the age model");
    const [lo, hi, code, b, e, sol, q, r] = probe(ptr);
    return { formula, lo, hi, code, point: [b, e, sol], q, r };
  };
  const examples =
    name === "BTC"
      ? ["ETH / BTC", "ETH + 0.03 * BTC", "ETH + 0.003 * BTC"]
      : name === "ETH"
        ? ["ETH / BTC", "ETH + 0.03 * BTC", "0.1 * ETH + 0.03 * BTC"]
        : ["SOL / BTC", "ETH + SOL", "ETH + 10 * SOL"];
  const normalise = (expr) => expr.toUpperCase().replaceAll(/\s/g, "");
  const list = [
    s.formula,
    ...examples.filter((f) => normalise(f) !== normalise(s.formula)),
  ].map(calculate);
  const active = list[0];
  const { lo, hi, code, point, q } = active;
  put("age-name", s.formula);
  put("age-value", ageText(active));
  const targets = scope ? "each input" : name;
  const desc =
    code === -4
      ? "Rounding or cancellation prevents proving that the starting price is positive."
      : code === -2
        ? "A positive, defined reference price is required."
        : code === -3
          ? "No strict sign is established at the observed prices."
          : hi === 0
            ? "The initial uncertainty already violates the requirement."
            : lo === 300
              ? "The full five-minute search passed. Longer ages were not tested."
              : !Number.isFinite(lo)
                ? "No positive interval could be certified."
                : "Total age for " +
                  targets +
                  " under the assumed cap. " +
                  (protect
                    ? "Both price and sign must hold."
                    : "Only the price error is constrained.");
  put("age-summary", desc);
  const max = Math.max(...list.map((x) => x.lo || 0), 0.000001);
  $("age-bars").replaceChildren();
  for (const item of list) {
    const button = document.createElement("button");
    button.type = "button";
    button.className = "age-bar" + (item === active ? " active" : "");
    const expr = document.createElement("span");
    expr.textContent = item.formula;
    expr.title = item.formula;
    const track = document.createElement("i");
    const bar = document.createElement("i");
    bar.style.width = 100 * ((item.lo || 0) / max) + "%";
    track.append(bar);
    const value = document.createElement("b");
    value.textContent = ageText(item);
    button.append(expr, track, value);
    button.title = "Inspect this equation at " + clock(selected) + " UTC";
    button.onclick = () => {
      $("expr").value = item.formula;
      run(selected);
    };
    $("age-bars").append(button);
  }
  const age = s.mode === 1 ? selected - s.start + 1 : s.amount;
  const obs = tape[3 * (selected - age) + s.leg] / 100;
  const real = tape[3 * selected + s.leg] / 100;
  const move = 10000 * Math.abs(Math.log(real / obs));
  const cap = initial + speed * age;
  const matched = quotes[4 * selected];
  const err =
    valid(matched) && valid(q)
      ? 10000 * Math.abs(Math.log(matched) - Math.log(q))
      : NaN;
  const breach = move > cap;
  const miss = err > budget;
  const ref = reference(selected);
  let direction = "";
  let signIssue = false;
  if (protect) {
    if (
      !valid(ref) ||
      !valid(q) ||
      !valid(matched) ||
      code === -3 ||
      code === -4 ||
      matched === ref ||
      q === ref
    ) {
      direction = " No strict direction could be verified.";
      signIssue = true;
    } else if (matched > ref !== q > ref) {
      direction = " The simulated direction was reversed.";
      signIssue = true;
    } else direction = " The directions agree.";
  }
  $("age-verification").classList.toggle(
    "warn",
    breach || miss || signIssue || !Number.isFinite(err),
  );
  put(
    "age-verification",
    "Replay · " +
      name +
      " was " +
      age +
      " s old. It moved " +
      fixed(move) +
      " log bp, " +
      (breach ? "outside" : "within") +
      " the " +
      fixed(cap) +
      " log bp assumption. " +
      (Number.isFinite(err)
        ? "Quote error was " +
          fixed(err) +
          " log bp, " +
          (miss ? "above" : "within") +
          " budget."
        : "The quote error is undefined.") +
      direction,
  );
  // Print outward-rounded time bounds separately from the rounded estimate.
  const lower = Number.isFinite(lo)
    ? "Certified through " + (Math.floor(lo * 1e6) / 1e6).toFixed(6) + " s. "
    : "No age was certified. ";
  const upper = Number.isFinite(hi)
    ? "Failure established by " + (Math.ceil(hi * 1e6) / 1e6).toFixed(6) + " s."
    : "No violating input was established.";
  put("age-proof", lower + upper);
  let evidence = "";
  if (code > 0) {
    const witness = point
      .map((n, i) => [feeds[i], n])
      .filter(([key]) => s.formula.toUpperCase().includes(key))
      .map(([key, n]) => key + " " + n.toPrecision(13))
      .join(", ");
    const reason = [
      "",
      "The quoted price exceeds its log error budget.",
      "The strict direction no longer holds.",
      "The formula reaches a non-positive price.",
      "An original divisor changes sign on the way to this point, so the expression is undefined somewhere along the segment.",
    ][code];
    evidence =
      "Example input at the failing age (rounded) · " + witness + ". " + reason;
  } else if (Number.isFinite(lo) && lo < 300)
    evidence =
      "An unresolved interval can come from a possible zero divisor or repeated inputs. The lower bound alone does not imply that a longer delay fails.";
  put("age-reason", evidence);
}

function plot() {
  $("hover").hidden = true;
  const chart = $("chart"),
    w = chart.clientWidth,
    h = chart.clientHeight;
  if (!w) return;
  const start = Math.max(0, selected - zoom),
    end = Math.min(DAY - 1, selected + zoom);
  const base = reference(selected);
  const a = [],
    b = [];
  for (let t = start; t <= end; t++) {
    a.push(change(base, quotes[4 * t]));
    b.push(
      change(
        base,
        quotes[4 * t + (s.mode === 1 || t === selected ? s.leg + 1 : 0)],
      ),
    );
  }
  const values = [0, ...a, ...b].filter(Number.isFinite);
  const min = Math.min(...values),
    max = Math.max(...values);
  const raw = (max - min || 0.002) / 4;
  const mag = 10 ** Math.floor(Math.log10(raw));
  const step = mag * ([1, 2, 2.5, 5, 10].find((n) => n * mag >= raw) || 10);
  if (
    !valid(base) ||
    !valid(step) ||
    !Number.isFinite(max - min) ||
    values.length < 2
  ) {
    chartInfo = null;
    chart.innerHTML =
      '<text x="50%" y="50%" text-anchor="middle" fill="#566365" font-size="12">No valid positive reference for this view</text>';
    return;
  }
  const bottom = Math.floor(min / step) * step,
    top = Math.ceil(max / step) * step || (!min ? step : 0);
  const digits = clamp(
    -Math.floor(Math.log10(step)) + (Math.abs(step / mag - 2.5) < 1e-9 ? 1 : 0),
    0,
    5,
  );
  const axisVal = (n) => (Math.abs(n) < 1e-10 ? "0%" : fixed(n, digits) + "%");
  const left = Math.max(
    43,
    Math.max(axisVal(bottom).length, axisVal(top).length) * 6.5 + 9,
  );
  const X = (t) => left + ((w - left - 16) * (t - start)) / (end - start);
  const Y = (v) => 16 + ((top - v) * (h - 51)) / (top - bottom);
  const mid = X(selected);
  const paths = (data, from = 0, to = end - start) => {
    let d = "",
      pen = false;
    for (let i = from; i <= to; i++) {
      if (!Number.isFinite(data[i])) {
        pen = false;
        continue;
      }
      d +=
        (pen ? "L" : "M") +
        X(i + start).toFixed(2) +
        " " +
        Y(data[i]).toFixed(2);
      pen = true;
    }
    return d;
  };
  let svg = '<g font-family="Menlo,monospace" font-size="10" fill="#65716e">';
  for (let i = 0; i <= 8; i++) {
    const value = bottom + i * step;
    if (value > top + step / 10) break;
    svg +=
      '<path d="M' +
      left +
      " " +
      Y(value) +
      "H" +
      (w - 16) +
      '" stroke="' +
      (Math.abs(value) < step / 10 ? "#bbc5c0" : "#e8ebe8") +
      '"/><text text-anchor="end" x="' +
      (left - 9) +
      '" y="' +
      (Y(value) + 3) +
      '">' +
      axisVal(value) +
      "</text>";
  }
  for (let i = -2; i <= 2; i++) {
    const diff = (zoom * i) / 2,
      t = selected + diff;
    if (t < start || t > end) continue;
    svg +=
      '<text text-anchor="middle" x="' +
      X(t) +
      '" y="' +
      (h - 11) +
      '">' +
      (i === 0 ? "0" : (i > 0 ? "+" : "") + diff) +
      "s</text>";
  }
  svg += "</g>";
  const k = selected - start,
    idx = s.mode === 1 ? 0 : Math.max(0, k - 1),
    last = s.mode === 1 ? b.length - 1 : Math.min(b.length - 1, k + 1);
  if (s.mode === 1) {
    const x1 = X(Math.max(start, s.begin)),
      x2 = X(Math.min(end, s.end - 1));
    svg +=
      '<rect x="' +
      x1 +
      '" y="8" width="' +
      (x2 - x1) +
      '" height="' +
      (h - 40) +
      '" fill="#ed5820" opacity=".06"/>';
  }
  svg +=
    '<path d="M' +
    mid +
    " 6V" +
    (h - 28) +
    '" stroke="#89948d" stroke-dasharray="3 4"/>';
  if (Number.isFinite(a[k]) && Number.isFinite(b[k]))
    svg +=
      '<path d="M' +
      mid +
      " " +
      Y(a[k]) +
      "V" +
      Y(b[k]) +
      '" stroke="#e05530" stroke-opacity=".17" stroke-width="10"/>';
  svg +=
    '<g fill="none" stroke-width="2.3" stroke-linejoin="round" stroke-linecap="round"><path d="' +
    paths(a) +
    '" stroke="var(--blue)"/><path d="' +
    paths(b, idx, last) +
    '" stroke="var(--orange)" stroke-dasharray="5 4"/></g>';
  if (Number.isFinite(a[k]))
    svg +=
      '<circle cx="' +
      mid +
      '" cy="' +
      Y(a[k]) +
      '" r="5.5" fill="var(--blue)" stroke="white" stroke-width="2"/>';
  if (Number.isFinite(b[k]))
    svg +=
      '<rect x="-5" y="-5" width="10" height="10" transform="translate(' +
      mid +
      " " +
      Y(b[k]) +
      ') rotate(45)" fill="var(--orange)" stroke="white" stroke-width="1.5"/>';
  chart.innerHTML = svg;
  chartInfo = { start, end, a, b, X, left, w };
}
function closest(event) {
  const { start, end, left, w } = chartInfo;
  const x = event.clientX - $("chart").getBoundingClientRect().left;
  return (
    start +
    Math.round(clamp((x - left) / (w - left - 16), 0, 1) * (end - start))
  );
}
function buildPeaks() {
  const bins = Array.from({ length: 720 }, () => ({
    m: 0,
    t: null,
    flip: false,
  }));
  for (const r of view.all) {
    const bin = bins[Math.floor(r.t / 120)];
    if (Math.abs(r.a) > bin.m) {
      bin.m = Math.abs(r.a);
      bin.t = r.t;
    }
    if (r.flip && qualifies(r.a)) bin.flip = true;
  }
  return bins;
}
function timeline() {
  const el = $("timeline"),
    w = el.clientWidth,
    h = el.clientHeight,
    dpr = window.devicePixelRatio || 1;
  el.width = w * dpr;
  el.height = h * dpr;
  const ctx = el.getContext("2d");
  ctx.scale(dpr, dpr);
  const max = Math.max(...peaks.map((p) => p.m)) || 1;
  for (const [i, p] of peaks.entries()) {
    const bar = Math.max(1, Math.sqrt(p.m / max) * (h - 5));
    ctx.fillStyle = p.flip ? "#df481e" : "#879ea5";
    ctx.fillRect(
      (w * i) / peaks.length,
      h - bar,
      Math.max(1, w / peaks.length),
      bar,
    );
  }
  ctx.fillStyle = "#182929";
  ctx.fillRect((selected / DAY) * w - 1, 1, 2, h);
}
function download(parts, type, filename) {
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob(parts, { type }));
  a.download = filename;
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 5000);
}
function saveCase() {
  const fields = [
    "expr",
    "date",
    "mode",
    "amount",
    "start",
    "leg",
    "cut",
    "radius",
    "filter",
    ...ageFields,
  ];
  const state = {
    values: fields.map((id) => [id, $(id).value]),
    selected,
    zoom,
  };
  const encoded = btoa(
    String.fromCharCode(...new TextEncoder().encode(JSON.stringify(state))),
  );
  const html = template.replace(
    /name="offset-case" content="[^"]*"/,
    'name="offset-case" content="' + encoded + '"',
  );
  download(
    [html],
    "text/html",
    "offset-" + s.day + "-" + clock(selected).replaceAll(":", "") + ".html",
  );
}
function exportCSV() {
  const columns = [
    "day",
    "formula",
    "feed",
    "mode",
    "amount",
    "threshold_pct",
    "utc",
    "baseline_utc",
    "base",
    "matched",
    "simulated",
    "matched_pct",
    "simulated_pct",
    "gap_pp",
    "qualifies",
    "flip",
    "valid",
  ];
  const rows = [columns.join(",")];
  const formula = s.formula.replace(/^[=+@-]/, (c) => "'" + c);
  for (let t = s.begin; t < s.end; t++) {
    const r = trial(t),
      p = s.mode === 1 ? s.start - 1 : t - 1;
    const line = [
      s.day,
      formula,
      feeds[s.leg],
      ["lag_s", "freeze_s", "shock_pct"][s.mode],
      s.amount,
      s.cut,
      clock(t),
      clock(p),
      reference(t),
      quotes[4 * t],
      quotes[4 * t + 1 + s.leg],
      r.a,
      r.b,
      r.gap,
      r.ok && qualifies(r.a),
      r.flip,
      r.ok,
    ];
    rows.push(
      line
        .map((x) => (typeof x === "number" && !Number.isFinite(x) ? "" : x))
        .join(","),
    );
  }
  download(
    [rows.join("\n")],
    "text/csv",
    "offset-" + s.day + "-" + feeds[s.leg] + ".csv",
  );
}

function configureMode() {
  const m = +$("mode").value;
  $("start-field").hidden = m !== 1;
  $("start").disabled = m !== 1;
  put("amount-label", ["Delay (s)", "Duration (s)", "Shock (%)"][m]);
  Object.assign($("amount"), {
    min: m === 2 ? -100 : 1,
    max: m === 2 ? 1000 : 86399,
    step: m === 2 ? "any" : 1,
  });
}
function bind() {
  for (const id of ageFields)
    on(id, "input", () => {
      if (!$("results").hidden) updateAge();
    });
  on("form", "submit", (e) => {
    e.preventDefault();
    run();
  });
  for (const b of document.querySelectorAll("[data-preset]"))
    b.onclick = () => {
      $("expr").value = b.dataset.preset;
      run();
    };
  on("mode", "change", () => {
    configureMode();
    $("amount").value = defaults[+$("mode").value];
    run();
  });
  for (const id of ["date", "amount", "start"]) on(id, "change", () => run());
  for (const id of ["leg", "cut"])
    on(id, "change", () => {
      if ($("results").hidden || s.formula !== formulaText()) run();
      else summarise();
    });
  on("expr", "input", () => {
    put("help", "Press Enter or Run to apply this formula.");
    $("save").disabled = $("export").disabled = true;
  });
  on("radius", "change", () => {
    if (!$("results").hidden) audit();
  });
  on("filter", "change", () => {
    rank();
    if (ranked.length) select(ranked[0].t);
    else renderRows();
  });
  on("prev", "click", () => select(selected - 1, true));
  on("next", "click", () => select(selected + 1, true));
  on("back", "click", () => {
    page--;
    renderRows();
  });
  on("more", "click", () => {
    page++;
    renderRows();
  });
  on("notes", "click", () => $("dialog").showModal());
  on("close", "click", () => $("dialog").close());
  on("export", "click", exportCSV);
  on("save", "click", saveCase);
  on("chart", "click", (e) => {
    if (chartInfo) select(closest(e), true);
  });
  on("chart", "pointermove", (e) => {
    if (!chartInfo) return;
    const t = closest(e),
      { start, X, a, b, w } = chartInfo;
    const tip = $("hover");
    tip.hidden = false;
    tip.textContent =
      clock(t) +
      " UTC\nMatched    " +
      pct(a[t - start], 3) +
      "\nSimulated  " +
      pct(b[t - start], 3);
    tip.style.left = clamp(X(t) + 10, 0, w - tip.offsetWidth) + "px";
  });
  on("chart", "pointerleave", () => {
    $("hover").hidden = true;
  });
  on("timeline", "click", (e) => {
    const bin = clamp(
      Math.floor((e.offsetX / $("timeline").clientWidth) * 720),
      0,
      719,
    );
    select(peaks[bin].t ?? bin * 120, true);
  });
  for (const b of document.querySelectorAll("[data-scale]"))
    b.onclick = () => {
      $("scale").querySelector(".active").classList.remove("active");
      b.classList.add("active");
      zoom = +b.dataset.scale;
      plot();
    };
  new ResizeObserver(() => {
    if (!$("results").hidden) {
      plot();
      timeline();
    }
  }).observe($("chart"));
}
async function init() {
  const { instance } = await WebAssembly.instantiate(
    decode($("engine").textContent),
  );
  wasm = instance.exports;
  const saved = $("snapshot").content;
  const state = saved
    ? JSON.parse(new TextDecoder().decode(decode(saved)))
    : null;
  if (state) {
    for (const [id, value] of state.values) $(id).value = value;
    zoom = state.zoom;
    for (const b of document.querySelectorAll("[data-scale]"))
      b.classList.toggle("active", +b.dataset.scale === zoom);
  }
  configureMode();
  bind();
  const filter = $("filter").value;
  await run(state?.selected);
  if (state && !$("results").hidden) {
    $("filter").value = filter;
    rank();
    select(selected, true);
  }
}
init().catch((e) => fail("Could not initialise the offline lab. " + e.message));
