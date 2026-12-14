"use strict";
const $ = (s) => document.querySelector(s);
const db = JSON.parse($("#dataset").textContent);
// Public links can select a language. The downloaded demo opens in Traditional Chinese.
const language = new URLSearchParams(location.search).get("lang");
let zh = language ? language === "zh" : location.protocol === "file:" || db.live;
let view = "book",
  k = 0,
  focusID = "H03",
  draftTab = "input",
  busy = false,
  seq = 0;
let modelNote = db.stale.note,
  notice = "",
  origin = "fault";
const words = (cn, en) => (zh ? cn : en);
const esc = (v) =>
  String(v ?? "").replace(
    /[&<>"']/g,
    (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c],
  );
const pct = (v) => (v == null ? "—" : (v / 100).toFixed(2) + "%");
const diff = (v) => (v == null ? "—" : (v > 0 ? "+" : "") + v);
const numClass = (v) => (v > 0 ? "up" : v < 0 ? "down" : "muted");
const time = (t) => (t ? t.slice(11, 16) : "—");
const snap = () => db.snapshots[k],
  pass = () => snap().status === "PASS";
const events = () => db.events.filter((r) => r.received <= snap().as_of);
const mark = (ok, yes, no) => `<span class="chip ${ok ? "ok" : "warn"}">${ok ? yes : no}</span>`;
const paths = {
  next: "M4 12h16m-6-6 6 6-6 6",
  ok: "M5 12l4 4L19 6",
  warn: "M12 7v6m0 3v.3 M22 12a10 10 0 1 1-20 0 10 10 0 0 1 20 0",
  pass: "M7 12l3 3 7-7 M22 12a10 10 0 1 1-20 0 10 10 0 0 1 20 0",
  info: "M12 11v6m0-10v.3 M22 12a10 10 0 1 1-20 0 10 10 0 0 1 20 0",
  globe: "M2 12h20M12 2c6 5 6 15 0 20C6 17 6 7 12 2 M22 12a10 10 0 1 1-20 0 10 10 0 0 1 20 0",
  down: "M12 3v12m-5-5 5 5 5-5M4 15v5h16v-5",
  close: "M5 5l14 14M5 19 19 5",
  revert: "M4 10a8.5 8.5 0 1 1 2 8M4 4v6h6",
};
const icon = (name, size = 17) =>
  `<svg viewBox="0 0 24 24" width="${size}" height="${size}" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="${paths[name]}"/></svg>`;
const btn = (act, label, cl = "action", end = "", disabled = false) =>
  `<button data-act="${act}" class="${cl}" ${disabled ? "disabled" : ""}>${label}${end ? icon(end) : ""}</button>`;
const navItems = () => [
  ["book", words("權重審核", "Weights")],
  ["log", words("修訂紀錄", "Revision log")],
  ["ai", words("AI 核驗", "AI verification")],
];
const segments = (options, current, group) =>
  options
    .map(
      ([id, label]) =>
        `<button data-act="${group}:${id}" class="${current === id ? "on" : ""}" aria-pressed="${current === id}">${label}</button>`,
    )
    .join("");

function fromSnapshot(ref) {
  return {
    as_of: ref.as_of,
    total_bps: ref.total_bps,
    turnover_bps: ref.turnover_bps,
    claims: ref.rows.map(({ id, source, weight_bps }) => ({ id, source, weight_bps })),
  };
}
const pretty = (d) => JSON.stringify(d, null, 2);
let candidate = pretty(db.stale.draft);
function chrome() {
  document.documentElement.lang = zh ? "zh-Hant" : "en";
  $("#nav").innerHTML =
    `<div class="brand"><svg width="33" height="33" viewBox="0 0 36 36" aria-hidden="true"><g fill="none" stroke-width="4"><path stroke="#6de3cc" d="M4 29V11m9 13V4m9 22V9m9 12V3"/><path stroke="#fff" stroke-width="3" d="M3 33l10-5 10 3 10-6"/></g></svg>Harbour Trace</div>
  <nav>${segments(navItems(), view, "nav")}</nav>
  <div class="row tools"><button data-act="about" aria-label="${words("操作指南", "How it works")}">${icon("info")}<span class="how">${words("操作指南", "How it works")}</span></button>
  <button data-act="lang">${icon("globe")}${words("English", "繁中")}</button></div>`;
  const name = {
    book: words("指數調整審核", "Rebalance review"),
    ai: words("AI 交接紀錄核驗", "AI handoff verification"),
    log: words("資料修訂紀錄", "Revision log"),
  }[view];
  $("#headline").innerHTML = `<div class="row between heading"><div>
    <div class="row flex"><h1>${name}</h1><span class="tag">${words("模擬資料", "Synthetic data")}</span></div>
    <p class="muted"><b>${esc(db.index)}</b> &nbsp; / &nbsp; ${words("生效日", "Effective")} ${esc(db.effective)} &nbsp; / &nbsp; ${words("香港 · 研究原型", "Hong Kong · Research prototype")}</p></div>
    <div class="timeBox"><div class="timeLabel">${words("切換審核時間", "Review as of")} · 14 DEC 2026 · UTC</div><div class="cutoffs">
    ${db.snapshots.map((s, i) => `<button class="${i === k ? "on" : ""} ${s.status === "PASS" ? "good" : ""}" data-act="time:${i}" aria-pressed="${i === k}"><i class="step"></i>${time(s.as_of)}</button>`).join("")}</div></div></div>`;
  $("#foot").innerHTML =
    `<span>Harbour Trace &nbsp; / &nbsp; ${words("虛構指數，僅供技術展示。", "Fictional index for demonstration only.")}</span>
    <div class="row">${btn("reset", words("重新演示", "Restart demo"), "link", "revert")}<span>·</span>${words(db.live ? "本機服務" : "離線版", db.live ? "Local service" : "Offline edition")}</div>`;
}
function metric(label, value, hint, cl = "") {
  return `<div><span class="tiny">${label}</span><strong class="${cl}">${value}</strong><span class="hint">${hint}</span></div>`;
}
function summary() {
  const s = snap(),
    ok = pass(),
    gap = s.total_bps - 10000;
  return `<section class="panel summary">
    ${metric(words("資料狀態", "Data status"), icon(ok ? "pass" : "warn", 25) + (ok ? words("通過", "Passed") : words("暫停發佈", "On hold")), ok ? words("現在可核對 AI 摘要", "Ready for AI verification") : words("未通過前禁止匯出", "Export locked until valid"), "state " + (ok ? "pass" : ""))}
    ${metric(words("權重總和", "Total weight"), pct(s.total_bps), words("目標 100.00%", "Target 100.00%"))}
    ${metric(words("偏差", "Deviation"), diff(gap) + " bp", words("100 bp 等於 1 個百分點", "100 bp = 1 percentage point"))}
    ${metric(words("單邊換手率", "One-way turnover"), pct(s.turnover_bps), ok ? words("權重變化絕對值之和 ÷ 2", "Half the absolute changes") : words("資料通過後計算", "Held until checks pass"), ok ? "" : "old")}
  </section>`;
}
function book() {
  const s = snap(),
    ok = pass(),
    r = s.rows.find((x) => x.id === focusID) || s.rows[0];
  const trail = events().filter((x) => x.id === r.id);
  const limit = Math.max(2500, ...s.rows.flatMap((x) => [x.previous_bps, x.weight_bps]));
  const width = (v) => (100 * (v || 0)) / limit;
  const n = s.rows.filter((x) => x.weight_bps > 0).length;
  const count = s.rows.filter((x) => x.source).length;
  const check = (good, name, val) =>
    `<div><span>${name}</span><b class="${good ? "up" : "down"}">${val} ${icon(good ? "ok" : "warn", 14)}</b></div>`;
  const prompt = ok
    ? words(
        "權重已平衡。下一步核對交接紀錄，找出總和正確、個別數字卻過時的情況。",
        "The weights balance. Now check a handoff that totals 100% but cites a stale revision.",
      )
    : k === 0
      ? words(
          "權重超出目標。先查看 H03 的來源，再載入下一批修訂。",
          "Weights exceed the target. Inspect the source for H03, then load the next revision.",
        )
      : words(
          "H03 已向下修正，但總和仍超出目標。查看下一個時間點，追蹤 H05 的變動。",
          "The H03 correction reduced the excess. Follow H05 at the next checkpoint to see what remains.",
        );
  return `${summary()}<div class="grid"><section class="panel">
   <div class="panelTop row between"><div><h2>${words("成分股權重", "Constituent weights")}</h2><p>${words("選取一行可追查原始紀錄。", "Select a row to inspect its source history.")}</p></div>
   <div class="key"><span><i class="swatch base"></i>${words("原有", "Prior")}</span><span><i class="swatch"></i>${words("擬議", "Proposed")}</span></div></div>
   <div class="wideTable"><table class="gridTable"><thead><tr><th>${words("成分股", "Constituent")}</th><th class="bars">${words("權重對比", "Comparison")}</th><th class="previous right">${words("原有", "Prior")}</th><th class="right">${words("擬議", "Proposed")}</th><th class="right">Δ bp</th><th class="right">${words("來源", "Source")}</th></tr></thead><tbody>
   ${s.rows
     .map(
       (x) => `<tr data-act="row:${esc(x.id)}" class="pick ${x.id === r.id ? "active" : ""}">
   <td><button class="name" aria-pressed="${x.id === r.id}">${esc(x.name)}</button><span class="symbol">${esc(x.id)}</span>${x.change === "ADD" ? `<span class="flag up">${words("新增", "Add")}</span>` : x.change === "DELETE" ? `<span class="flag down">${words("剔除", "Delete")}</span>` : ""}</td>
   <td class="bars"><div class="track"><div class="bar prior" style="width:${width(x.previous_bps)}%"></div><div class="bar" style="width:${width(x.weight_bps)}%"></div></div></td>
   <td class="previous right number muted">${pct(x.previous_bps)}</td><td class="right number"><b>${pct(x.weight_bps)}</b></td><td class="right number ${numClass(x.delta_bps)}">${diff(x.delta_bps)}</td><td class="right"><span class="source">${esc(x.source || "—")}</span></td></tr>`,
     )
     .join("")}
   </tbody></table></div>
   <div class="tip row between flex">${words("6 隻成分股，另保留被剔除的零權重紀錄。", "Six active names plus the zero-weight removal.")} ${btn("nav:log", words("查閱修訂紀錄", "View log"), "link", "next")}</div></section>
   <div class="stack"><section class="panel pad"><div class="row between"><h2>${words("發佈條件", "Release checks")}</h2>${mark(ok, words("通過", "Passed"), words("未通過", "On hold"))}</div>
   <div class="checks">${check(count === s.rows.length, words("每項均有來源", "Source coverage"), count + " / " + s.rows.length)}${check(n === 6, words("有效成分股", "Active names"), n + " / 6")}${check(s.total_bps === 10000, words("總和等於 100%", "Total equals 100%"), pct(s.total_bps))}</div>
   <p class="explain">${prompt}</p>${btn(ok ? "nav:ai" : "next", ok ? words("核驗 AI 摘要", "Verify AI handoff") : words("載入 ", "Load ") + time(db.snapshots[k + 1]?.as_of) + words(" 修訂", " revision"), "action wide", "next")}</section>
   <section class="panel pad" id="lineage"><div class="row between"><span class="tiny">${words("追查來源", "Source history")}</span><span class="source">${esc(r.id)}</span></div><h2 style="margin-top:6px">${esc(r.name)}</h2>
   <div class="trail"><div class="point"><i></i><div>${words("原有權重", "Prior weight")}<small>previous.csv</small></div><span class="mono">${pct(r.previous_bps)}</span></div>
   ${trail.map((t, i) => `<div class="point"><i></i><div><b class="mono">${esc(t.source)}</b> · ${time(t.received)} UTC<small>${i === trail.length - 1 ? words("當時採用", "Selected as of cutoff") : words("已被修訂", "Superseded")}</small></div><b class="mono">${pct(t.weight_bps)}</b></div>`).join("")}</div></section></div></div>`;
}
function log() {
  const s = snap(),
    st = s.stats,
    rows = events().slice().reverse();
  return `<div class="grid"><section class="panel"><div class="panelTop"><h2>${words("已接收的有效修訂", "Accepted revisions")} · ${st.accepted}</h2><p>${words("僅顯示截止時間前已收到的資料。按來源可查看該成分股的權重。", "Only revisions received by the cutoff appear. Select a source to inspect its weight.")}</p></div>
    <div class="wideTable"><table class="gridTable"><thead><tr><th>UTC</th><th>${words("來源", "Source")}</th><th>${words("代號", "ID")}</th><th class="right">${words("權重", "Weight")}</th><th class="right">${words("狀態", "Status")}</th></tr></thead><tbody>
    ${rows
      .map(
        (t) =>
          `<tr><td class="mono">${time(t.received)}</td><td>${btn("inspect:" + esc(t.id), esc(t.source), "link mono")}</td><td>${esc(t.id)}</td><td class="right mono">${pct(t.weight_bps)}</td><td class="right">${mark(
            s.rows.some((r) => r.source === t.source),
            words("採用", "Selected"),
            words("已被修訂", "Replaced"),
          )}</td></tr>`,
      )
      .join("")}
    </tbody></table></div></section>
    <div class="stack"><section class="panel pad"><h2>${words("匯入檢查", "Ingestion checks")}</h2><div class="checks">${[
      [words("讀入行數", "Input rows"), st.input],
      [words("接受", "Accepted"), st.accepted],
      [words("重複", "Duplicate"), st.duplicates],
      [words("拒絕", "Rejected"), st.rejected],
    ]
      .map(([a, b]) => `<div>${a}<b class="mono">${b}</b></div>`)
      .join("")}</div>
    ${s.issues.map((t) => `<div class="traceLine"><div class="tiny">revisions.csv · ${words("第 " + t.line + " 行", "Line " + t.line)}</div><p class="traceNote">${esc(t.detail)}</p></div>`).join("")}</section>
    <section class="panel pad"><h2>${words("為甚麼保留舊版本？", "Why keep old revisions?")}</h2><p class="explain">${words("先篩選當時已收到的紀錄，再為每隻股票選出最新一筆。今天的修訂不會改寫當時的判斷。", "The query filters by receipt time before ranking each constituent’s versions. Later corrections cannot rewrite the earlier decision.")}</p>
    ${btn("nav:book", words("返回審核", "Review weights"), "action secondary wide", "next")}</section></div></div>`;
}

function parseJSON(text) {
  // Parse once, then reject duplicate object keys and non-integer number literals.
  if (text.length > 32000) throw Error("size");
  const parsed = JSON.parse(text),
    stack = [];
  for (const [token, key] of text.matchAll(
    /("(?:\\.|[^"\\])*")\s*:|"(?:\\.|[^"\\])*"|[{}]|-?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?/g,
  )) {
    if (key) {
      const id = JSON.parse(key),
        keys = stack.at(-1);
      if (keys.has(id)) throw Error("duplicate");
      keys.add(id);
    } else if (token === "{") stack.push(new Set());
    else if (token === "}") stack.pop();
    else if (token[0] !== '"' && !/^-?\d+$/.test(token)) throw Error("integer");
  }
  return parsed;
}
function verifyHere(s, raw) {
  const err = [],
    add = (field, actual, expected, id = "") => err.push({ field, actual, expected, id });
  const shape = (a, fields) =>
    a &&
    typeof a === "object" &&
    !Array.isArray(a) &&
    Object.keys(a).sort().join("|") === fields.slice().sort().join("|") &&
    fields.every((f) => Object.hasOwn(a, f));
  if (s.status !== "PASS") return { ok: false, errors: [{ field: "BLOCKED" }] };
  let d;
  try {
    d = parseJSON(raw);
  } catch {
    return { ok: false, errors: [{ field: "JSON" }] };
  }
  if (
    !shape(d, ["as_of", "total_bps", "turnover_bps", "claims"]) ||
    !Array.isArray(d.claims) ||
    d.claims.length > 32
  )
    return { ok: false, errors: [{ field: "schema" }] };
  for (const f of ["as_of", "total_bps", "turnover_bps"]) if (d[f] !== s[f]) add(f, d[f], s[f]);
  const ids = new Set();
  for (const c of d.claims) {
    if (!shape(c, ["id", "source", "weight_bps"]) || typeof c.id !== "string") {
      add("schema");
      continue;
    }
    if (ids.has(c.id)) {
      add("duplicate", c.id, "unique");
      continue;
    }
    ids.add(c.id);
    const r = s.rows.find((x) => x.id === c.id);
    if (!r) {
      add("unknown", c.id, "—");
      continue;
    }
    for (const f of ["source", "weight_bps"]) if (c[f] !== r[f]) add(f, c[f], r[f], c.id);
  }
  for (const r of s.rows) if (!ids.has(r.id)) add("missing", "—", r.id);
  return { ok: err.length === 0, errors: err, draft: d };
}
function brief(s) {
  const byChange = (cl) =>
    s.rows
      .filter((r) => r.change === cl)
      .map((r) => r.name)
      .join(", ") || "—";
  return words(
    `截至 ${time(s.as_of)} UTC，權重合計 ${pct(s.total_bps)}，單邊換手率為 ${pct(s.turnover_bps)}。新增 ${byChange("ADD")}，剔除 ${byChange("DELETE")}。`,
    `At ${time(s.as_of)} UTC, weights total ${pct(s.total_bps)} and one-way turnover is ${pct(s.turnover_bps)}. Addition: ${byChange("ADD")}. Removal: ${byChange("DELETE")}.`,
  );
}
function resultBox() {
  const s = snap(),
    r = verifyHere(s, candidate),
    good = r.ok;
  const named = {
    source: words("來源編號", "Source ID"),
    weight_bps: words("權重", "Weight"),
    total_bps: words("總權重", "Total"),
    turnover_bps: words("換手率", "Turnover"),
    as_of: words("截止時間", "Cutoff"),
    duplicate: words("重複代號", "Duplicate ID"),
    missing: words("缺少代號", "Missing ID"),
    unknown: words("未知代號", "Unknown ID"),
  };
  const fmt = (v, f) =>
    typeof v === "number" && f.endsWith("_bps")
      ? pct(v)
      : typeof v === "string"
        ? v.slice(0, 46)
        : "—";
  const mismatch = (e) =>
    e.field === "JSON" || e.field === "schema"
      ? `<div class="feedback err">${words("格式不符。請檢查 JSON、重複欄位和整數格式，或重新載入示例。", "Check JSON structure, duplicate keys and integer values, or reload an example.")}</div>`
      : `<div class="traceLine"><div class="row between flex"><b>${esc(e.id)} ${esc(named[e.field] || e.field)}</b>
      <span class="mono" style="overflow-wrap:anywhere"><span class="change">${esc(fmt(e.actual, e.field))}</span> → <b class="up">${esc(fmt(e.expected, e.field))}</b></span></div>
      ${e.id && s.rows.some((x) => x.id === e.id) ? `<div class="row between traceNote"><span>${esc(s.rows.find((x) => x.id === e.id).name)}</span>${btn("inspect:" + esc(e.id), words("追查來源", "Trace source"), "link", "next")}</div>` : ""}</div>`;
  const all = r.draft?.claims;
  const total = all?.every((c) => Number.isSafeInteger(c?.weight_bps))
    ? pct(all.reduce((acc, c) => acc + c.weight_bps, 0))
    : "—";
  const msg = good
    ? words(
        "時間、權重、換手率及全部來源均與當時的資料一致。",
        "The cutoff, weights, turnover and every source match the selected snapshot.",
      )
    : words(
        "匯出已鎖定。請比對草稿與資料庫的值，或載入正確原文的實測結果。",
        "Export locked. Compare the draft with the source values or load the clean result.",
      );
  const label = good
    ? words("一致", "Verified")
    : words(
        r.errors.length + " 項差異",
        r.errors.length + " issue" + (r.errors.length === 1 ? "" : "s"),
      );
  return `<div class="row between"><h2>${words("逐項核對", "Evidence check")}</h2>${mark(good, label, label)}</div>
    <div class="checks"><div><span>${words("草稿內各項權重之和", "Sum of draft weights")}</span><b class="mono">${total}</b></div>
    <div><span>${words("資料庫權重之和", "Sum of source weights")}</span><b class="mono">${pct(s.total_bps)}</b></div></div>
    <div class="feedback ${good ? "" : "err"}">${msg}</div>
    ${
      good
        ? `<h3>${words("報告預覽", "Report preview")}</h3><p class="explain">${esc(brief(s))}</p>
    <table class="gridTable"><thead><tr><th>${words("代號", "ID")}</th><th>${words("來源", "Source")}</th><th class="right">${words("權重", "Weight")}</th></tr></thead>
    <tbody>${s.rows.map((t) => `<tr><td>${esc(t.id)}</td><td>${esc(t.source)}</td><td class="mono right">${pct(t.weight_bps)}</td></tr>`).join("")}</tbody></table>`
        : `<div class="tiny">${words("草稿 → 資料庫", "Draft → Source")}</div>${r.errors.slice(0, 12).map(mismatch).join("")}`
    }
    <hr class="rule"><div class="row flex">${btn("export", words("匯出核驗報告", "Export report"), "action", "down", !good || busy)}${btn("json", words("下載 JSON", "Download JSON"), "action secondary", "", !good || busy)}</div>
    <p class="traceNote">${words("報告以核對過的欄位套用固定句式產生。", "The report uses a fixed template populated only from verified fields.")}</p>`;
}
function ai() {
  if (!pass())
    return `<section class="panel empty"><h2>${words("資料尚未通過審核", "Source data on hold")}</h2>
    <p>${words("必須先通過權重及完整性檢查，才可核驗交接紀錄。", "Weights and coverage must pass before the handoff can be verified.")}</p>${btn("finish", words("查看 09:00 的資料", "Review 09:00 weights"), "action", "next")}</section>`;
  const rec = db.recording,
    real = !!db.model;
  const sources = {
    fault: words("Qwen · 錯誤原文", "Qwen · Faulty note"),
    model: words("本機模型實測回放", "Recorded local model output"),
    live: words("即時本機提取", "Live local extraction"),
    edited: words("手動編輯", "Edited draft"),
    source: words("資料庫對照", "Source baseline"),
  };
  const evidence =
    origin === "model" && rec
      ? `${esc(rec.model)} · ${rec.seconds} s · ${esc(rec.engine)}`
      : origin === "fault"
        ? words(
            "H03 引用了舊紀錄，H01 同時被調低，令總和保持 100%。",
            "H03 cites an old revision. An offsetting edit to H01 keeps the total at 100%.",
          )
        : origin === "live"
          ? esc(db.model)
          : words("依照選定時間的資料核驗。", "Checked against the selected cutoff.");
  return `<div class="split"><section class="panel pad">
    <h2>${words("從交接紀錄提取權重", "Extract weights from a handoff")}</h2>
    <p>${words("對比本機 Qwen 讀取兩份交接紀錄的實測結果。其中一份原文刻意加入錯誤。也可編輯 JSON 測試。", "Compare two local Qwen runs on different notes. One note contains deliberate errors. You can also edit the JSON.")}</p>
    <div class="row flex" style="margin:16px 0">
      ${btn("fault", words("錯誤樣例", "Faulty example"), "action secondary", "", busy)}
      ${rec ? btn("model", words("載入正確原文的 Qwen 結果", "Load clean Qwen result"), "action", "next", busy) : ""}
      ${btn("base", words("資料庫範本", "Baseline"), "link", "", busy)}</div>
    <hr class="rule"><div class="row between flex">
     <div class="tabs">${segments(
       [
         ["input", words("英文原文", "Source note")],
         ["json", words("檢視及編輯 JSON", "Edit JSON")],
       ],
       draftTab,
       "tab",
     )}</div><span class="chip">${sources[origin]}</span></div>
    <div class="draftbox">${
      draftTab === "input"
        ? `<textarea spellcheck="false" aria-label="Analyst note" id="note" rows="13" ${real && !busy ? "" : "readonly"} maxlength="4000">${esc(modelNote)}</textarea>`
        : `<textarea spellcheck="false" aria-label="Draft JSON" rows="15" id="editor" maxlength="32000" ${busy ? "readonly" : ""}>${esc(candidate)}</textarea>`
    }</div>
    <p class="traceNote" id="expl">${evidence}</p>
    ${real && draftTab === "input" ? btn("infer", busy ? words("提取中…", "Extracting…") : words("使用本機模型提取", "Extract with local model"), "action wide", "", busy) : ""}
    ${!real ? `<p class="traceNote">${words("目前使用離線回放。啟動本機模型服務後，可貼入新文本即時提取。", "Recorded mode. Run the optional model service to extract new notes.")}</p>` : ""}
    ${notice ? `<p role="alert" class="feedback err">${esc(notice)}</p>` : ""}
   </section><section class="panel pad" id="results" aria-live="polite">${resultBox()}</section></div>`;
}
function render() {
  chrome();
  $("#stage").innerHTML = view === "book" ? book() : view === "log" ? log() : ai();
}
function about() {
  const dlg = $("#about");
  dlg.innerHTML = `<div class="row between"><h2>${words("90 秒操作指南", "A 90-second walkthrough")}</h2><button data-act="close" aria-label="Close">${icon("close", 24)}</button></div>
  <p>${words("Harbour Trace 重現一份虛構的指數調整通知。問題是，當時收到的資料足以發佈嗎？", "Harbour Trace replays a fictional index rebalance. Could an analyst have released a reliable report at that moment?")}</p>
  <h3>01　${words("按時間回放", "Replay the revisions")}</h3><p>${words("08:00 權重合計 102.50%。按兩次「載入修訂」，觀察 H03、H05 的來源和權重如何變化。", "At 08:00 weights add up to 102.50%. Load two revisions and watch H03 and H05 change. Each decision sees only records received by its cutoff.")}</p>
  <h3>02　${words("檢查有誤的草稿", "Challenge the draft")}</h3><p>${words("09:00 開啟 AI 核驗。錯誤樣例的總和仍是 100%，逐項核對才會發現舊來源與錯誤數字。", "Open AI verification at 09:00. The faulty draft totals 100%. Checking each value and source reveals compensating errors.")}</p>
  <h3>03　${words("回放真實模型輸出", "Replay a real extraction")}</h3><p>${words("載入正確原文的 Qwen 結果，驗證後下載報告。再把 JSON 內的 R008 改成 R003，即使數字沒變，匯出也會被鎖定。", "Load the clean Qwen result and export a verified report. Change R008 to R003 in the JSON. Export locks even though the numbers have not changed.")}</p>
  ${btn("reset", words("從 08:00 開始", "Start at 08:00"), "action wide", "next")}`;
  dlg.showModal();
}
function save(name, type, body) {
  const link = document.createElement("a"),
    url = URL.createObjectURL(new Blob([body], { type }));
  link.href = url;
  link.download = name;
  document.body.append(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1500);
}
async function post(path, payload) {
  const response = await fetch("/api/" + path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  const data = await response.json();
  if (!response.ok) throw Error(data.error || "Check failed");
  return data;
}
async function exportVerified(kind) {
  const s = snap(),
    checked = verifyHere(s, candidate),
    stamp = seq;
  if (!checked.ok || busy) return;
  try {
    if (db.live) {
      const answer = await post("verify", { as_of: s.as_of, draft: checked.draft });
      if (stamp !== seq) return;
      if (!answer.ok) throw Error(words("服務端核驗未通過。", "Server verification failed."));
    }
    const meta = {
      index: db.index,
      effective: db.effective,
      synthetic: true,
      origin,
      as_of: s.as_of,
      model: origin === "model" ? db.recording?.model : origin === "live" ? db.model : null,
      draft: checked.draft,
      reference: s,
      verified: true,
    };
    if (kind === "json") save("Harbour-Trace-verified.json", "application/json", pretty(meta));
    else
      save(
        "Harbour-Trace-report.txt",
        "text/plain;charset=utf-8",
        "\ufeff" +
          [
            "HARBOUR TRACE     /     HARBOUR 6     /     SYNTHETIC DATA",
            words("已核驗 · 虛構數據，僅供演示", "VERIFIED · Fictional data for demonstration"),
            `${s.as_of}  |  ${words("生效日", "Effective")} ${db.effective}  |  ${origin} ${meta.model || ""}`,
            "",
            brief(s),
            "",
            "ID   Name                  Prior    Final    Delta bp    Source   Received (UTC)",
            ...s.rows.map((r) =>
              [
                r.id.padEnd(4),
                r.name.padEnd(20),
                pct(r.previous_bps).padStart(7),
                pct(r.weight_bps).padStart(8),
                diff(r.delta_bps).padStart(8),
                r.source.padStart(10),
                "  " + r.received,
              ].join(" "),
            ),
            "",
            words(
              "以接收時間為準。單邊換手率等於各權重變化絕對值之和的一半。",
              "Cutoff is inclusive by receipt time. One-way turnover is half the sum of absolute weight changes.",
            ),
          ].join("\r\n"),
      );
  } catch (e) {
    notice = e.message;
    render();
  }
}
async function infer() {
  if (!db.model || busy || !pass()) return;
  const run = ++seq;
  busy = true;
  notice = "";
  candidate = "";
  origin = "edited";
  render();
  try {
    const data = await post("extract", { as_of: snap().as_of, note: modelNote });
    if (run !== seq) return;
    candidate = pretty(data.draft);
    origin = "live";
    draftTab = "json";
  } catch (e) {
    if (run === seq) notice = e.message;
  } finally {
    if (run === seq) {
      busy = false;
      render();
    }
  }
}
document.addEventListener("input", (e) => {
  if (e.target.id === "editor" || e.target.id === "note") {
    seq++;
    origin = "edited";
    notice = "";
    if (e.target.id === "editor") candidate = e.target.value;
    else {
      modelNote = e.target.value;
      candidate = "";
    }
    $("#expl").textContent =
      e.target.id === "editor"
        ? words("已修改草稿，正在逐項核對。", "Edited draft checked against the source.")
        : words("原文已變更，請重新提取。", "The note changed. Run extraction again.");
    $("#stage .chip").textContent = words("手動編輯", "Edited draft");
    $("#results").innerHTML = resultBox();
  }
});
document.addEventListener("click", (e) => {
  const el = e.target.closest("[data-act]");
  if (!el || el.disabled) return;
  const [act, id] = el.dataset.act.split(":");
  if (act === "close") return $("#about").close();
  if (act === "about") return about();
  if (act === "export" || act === "json") return exportVerified(act);
  if (act === "infer") return infer();
  if (act === "lang") {
    zh = !zh;
    render();
    return;
  }
  if (act !== "tab" && busy) {
    busy = false;
    notice = words(
      "已離開提取畫面，結果不會載入。",
      "Extraction result discarded after navigation.",
    );
  }
  if (act !== "tab") seq++;
  if (act === "tab") draftTab = id;
  if (act === "nav") view = id;
  if (act === "row" || act === "inspect") {
    focusID = id;
    view = "book";
  }
  if (["time", "next", "finish"].includes(act)) {
    k = act === "time" ? Number(id) : act === "finish" ? 2 : Math.min(k + 1, 2);
    focusID = ["H03", "H03", "H05"][k];
    if (act === "finish") view = "book";
  }
  if (["fault", "model", "base", "reset"].includes(act)) {
    origin = act === "model" ? "model" : act === "base" ? "source" : "fault";
    candidate = pretty(
      origin === "model"
        ? db.recording.draft
        : origin === "source"
          ? fromSnapshot(snap())
          : db.stale.draft,
    );
    modelNote = origin === "fault" ? db.stale.note : db.note;
    draftTab = "input";
    notice = "";
  }
  if (act === "reset") {
    $("#about").close();
    view = "book";
    k = 0;
    focusID = "H03";
  }
  render();
  if ((act === "row" || act === "inspect") && innerWidth <= 900)
    $("#lineage").scrollIntoView({ block: "center" });
  else if (["nav", "reset", "next", "finish", "inspect"].includes(act)) window.scrollTo(0, 0);
});
render();
