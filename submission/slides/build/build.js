// One slide spec -> two backends: PPTX (pptxgenjs) and HTML (absolute layout at the same coordinates, for the PDF
// and for visual QA). Canvas 10 x 5.625 in. Content is taken from submission/slides/SubletShield_Slides.md; every
// number is sourced there (and from the evidence files it cites).
const fs = require("fs");
const path = require("path");
const pptxgen = require("pptxgenjs");
const DIR = __dirname;
const OUT = process.argv[2];
const notes = JSON.parse(fs.readFileSync(path.join(DIR, "notes.json"), "utf8"));

const C = { navy: "0F2A3F", teal: "0E7C7B", tealLt: "D8EFEE", amber: "E8A33D", red: "B83A2E", ink: "1F2933",
  muted: "5B6770", bg: "FFFFFF", panel: "F3F6F7", line: "D5DDE1", white: "FFFFFF" };
const HEAD = "Cambria", BODY = "Calibri";
const img = (n) => path.join(DIR, "img", n);
const VIDEO_DIR = path.join(DIR, "..", "..", "demo", "video");
const ALT = {
  "landing.png": "SubletShield home page (Pearl Glass): Home starts with trust. Know what you're renting before you send money.",
  "report.png": "SubletShield report: Likely scam verdict with the most important finding, the next step and other findings",
  "report_wide.png": "SubletShield report: Likely scam verdict with the most important finding and the next step",
  "demo_poster.png": "Recorded demo of SubletShield: Likely scam report for a sublet listing",
  "arch.png": "System and deployment architecture: browser, Cloudflare Pages frontend, FastAPI and LangGraph backend on Render, Supabase Postgres with pgvector, Cloudflare Workers AI, City of Boston and HUD data",
};

// ---- element helpers ----
const T = (x, y, w, h, text, o = {}) => ({ t: "text", x, y, w, h, text, ...o });
const R = (x, y, w, h, fill, o = {}) => ({ t: "rect", x, y, w, h, fill, ...o });
const I = (x, y, w, h, file, o = {}) => ({ t: "img", x, y, w, h, file, ...o });
const TB = (x, y, w, rows, colW, o = {}) => ({ t: "table", x, y, w, rows, colW, ...o });
const V = (x, y, w, h, file, poster) => ({ t: "video", x, y, w, h, file, poster });
const CIRCLE = (x, y, d, label, fill = C.teal) => ({ t: "circle", x, y, d, label, fill });
const title = (s, dark = false) => T(0.5, 0.32, 9, 0.6, s, { size: 28, bold: true, font: HEAD, color: dark ? C.white : C.navy });
const caption = (s, y = 5.2) => T(0.5, y, 9, 0.3, s, { size: 10, color: C.muted, italic: true });

const NAMES = "Parth Saraykar • Samruddhi Bansod • Rutuja Jadhav";
const slides = [
  { dark: true, els: [
    T(0.7, 0.85, 8.6, 1.0, "SubletShield", { size: 54, bold: true, font: HEAD, color: C.white }),
    T(0.7, 1.9, 8.6, 0.55, "Check Before You Rent", { size: 26, color: C.amber, font: HEAD }),
    T(0.7, 2.6, 7.6, 0.8, "A multi-agent, tool-assisted rental scam risk check for students (Boston first)", { size: 18, color: C.white, font: HEAD }),
    T(0.7, 3.75, 8.8, 0.45, NAMES, { size: 19, bold: true, color: C.white, font: HEAD }),
    T(0.7, 4.5, 8.6, 0.6, "Group 4 | Applied Generative AI\nProfessor Mohammad Dehghani | IE5374", { size: 12, color: "C9D6DE", font: HEAD }),
  ] },
  { els: [
    title("The problem: pay first, check never"),
    T(0.5, 1.15, 5.3, 3.4, [
      { b: "Pressure to pay before checking", d: "Strangers push students to send a deposit before any viewing" },
      { b: "Scams copy real addresses", d: "Impersonated owners, under-priced rent, irreversible payment (wire, gift cards, crypto, apps)" },
      { b: "Evidence is scattered", d: "City records, HUD rents, FTC and City guidance, and the chat itself" },
      { b: "A standalone chatbot is risky", d: "Confident without evidence; over-reassures or over-accuses" },
    ], { list: true, size: 14 }),
    R(6.2, 1.15, 3.3, 2.15, C.panel, { radius: 0.12 }),
    T(6.4, 1.25, 2.9, 0.9, "0 / 35", { size: 40, bold: true, color: C.red, font: HEAD }),
    T(6.4, 2.1, 2.9, 1.1, "URLs cited by the standalone LLM in our Q&A comparison that came from a verifiable ingested source", { size: 11, color: C.ink }),
    R(6.2, 3.45, 3.3, 1.45, C.tealLt, { radius: 0.12 }),
    T(6.4, 3.52, 2.9, 1.3, "Research question: do multimodal prompting, RAG and verification tools, plus deterministic rules, beat a standalone LLM?", { size: 11.5, color: C.navy, bold: true }),
    caption("Source: evaluation/product_eval_v1/RESULTS.md (dev + held-out questions). No real-world scam statistics are claimed."),
  ] },
  { els: [
    title("Product demo flow"),
    ...["Landing: what it checks, what it cannot prove", "Check a listing: fields + screenshot read by Gemma 4 (user confirms)",
      "Report: verdict, five check statuses, fired rules, cited guidance", "Ask the assistant: grounded, cited answer or cited excerpts",
      "Verification trace: agent, model, time, validation status"].flatMap((s, i) => [
      CIRCLE(0.5, 1.15 + i * 0.68, 0.42, String(i + 1)),
      T(1.05, 1.13 + i * 0.68, 4.2, 0.5, s, { size: 13, valign: "middle" }),
    ]),
    I(5.55, 1.1, 4.0, 2.96, "report.png", { frame: true }),
    T(5.55, 4.15, 4.0, 0.75, "AI runs only with explicit consent. Without it, every deterministic check still runs. LIKELY_SCAM is a risk assessment, not an accusation.", { size: 11, color: C.ink }),
    caption("Real screenshots of the redesigned app (Pearl Glass): docs/redesign/after/."),
  ] },
  { els: [
    title("Recorded demo: the final app, end to end"),
    V(1.68, 0.98, 6.64, 4.15, "SubletShield_demo_short_2x.mp4", "demo_poster.png"),
    caption("Real browser recording of the final local app, 2026-12-12: live Workers AI (gpt-oss-20b, Gemma 4), Supabase pgvector, City of Boston records, HUD data. 2× speed, 2:18. Click to play."),
  ] },
  { els: [
    title("Architecture"),
    I(0.5, 1.05, 5.4, 3.93, "arch.png", { frame: true }),
    T(6.15, 1.1, 3.4, 3.9, [
      { b: "Frontend", d: "Next.js static export on Cloudflare Pages" },
      { b: "Backend", d: "FastAPI + LangGraph on Render Free" },
      { b: "Data", d: "Supabase Postgres + pgvector, RLS, least-privilege runtime role" },
      { b: "AI", d: "Workers AI free tier: gpt-oss-20b, Gemma 4 26B, bge-small" },
      { b: "Live public data", d: "City of Boston records; HUD FY2027 SAFMR (36 ZIPs, 180 rows)" },
    ], { list: true, size: 12 }),
    caption("A failed tool gives UNKNOWN, never PASSED. Hosting prepared; public deployment gated on review and owner authorization."),
  ] },
  { els: [
    title("Agents and measured model routing"),
    TB(0.5, 1.15, 4.6, [["Agent", "Model"], ["Supervisor (native tool calling)", "gpt-oss-20b"],
      ["Rental Guidance (RAG) · Revision", "gpt-oss-20b"], ["Multimodal Extraction", "Gemma 4 26B"],
      ["Scam Analysis · Verification", "Gemma 4 26B"]], [2.9, 1.7], { size: 12 }),
    T(0.5, 3.6, 4.6, 1.2, "Deterministic workers (records tools, rules, risk engine) are not called agents. Gemma replaced Llama 3.2 Vision, whose licence needed an owner click-through (D-41).", { size: 11.5, color: C.ink }),
    R(5.4, 1.15, 4.1, 3.75, C.panel, { radius: 0.12 }),
    T(5.6, 1.22, 3.7, 0.4, "Contextual analysis, held-out, 12 chats", { size: 12, bold: true, color: C.navy }),
    TB(5.6, 1.7, 3.7, [["", "gpt-oss-20b", "Gemma 4"], ["Completed", "9/12", "12/12"], ["Scam chats flagged", "1/4", "4/4"],
      ["Median latency", "6.5 s", "4.7 s"], ["Neurons", "604", "109"]], [1.5, 1.1, 1.1], { size: 11.5, hiCol: 2 }),
    T(5.6, 3.95, 3.7, 0.85, "Decided on dev data, confirmed on held-out (D-42).", { size: 11, color: C.muted, italic: true }),
    caption("Source: evaluation/product_eval_v1/RESULTS.md; docs/DECISION_LOG.md."),
  ] },
  { els: [
    title("RAG explains; deterministic rules decide"),
    R(0.5, 1.1, 4.4, 3.8, C.panel, { radius: 0.12 }),
    T(0.7, 1.18, 4.0, 0.4, "Retrieval-augmented guidance", { size: 15, bold: true, color: C.teal }),
    T(0.7, 1.65, 4.0, 3.15, [
      { d: "7 sources, 62 chunks (FTC summary; 4 City of Boston pages; BU subletting guide; 24 CFR 888.113)" },
      { d: "Hybrid Postgres FTS + pgvector fused with RRF (k = 60)" },
      { d: "Fixed from measured failures: OR-FTS, BGE query prefix, ≤ 2 chunks per source, batched queries" },
      { d: "No consent → keyword only; database down → local BM25" },
      { d: "Insight: weak answers came mostly from missing or irrelevant evidence, not the validator" },
    ], { list: true, size: 12 }),
    R(5.1, 1.1, 4.4, 3.8, C.panel, { radius: 0.12 }),
    T(5.3, 1.18, 4.0, 0.4, "Risk engine (ruleset 2026.12-p2.2)", { size: 15, bold: true, color: C.teal }),
    T(5.3, 1.65, 4.0, 1.9, [
      { d: "LS-1..3 → LIKELY_SCAM · CA-1..5 → CAUTION · CP-1 → CHECKS_PASSED" },
      { d: "A check passes only on direct evidence for its own claim" },
      { d: "A matching owner name is not authorization" },
    ], { list: true, size: 12 }),
    R(5.3, 3.65, 4.0, 1.1, C.white, { radius: 0.1, line: C.amber }),
    T(5.45, 3.7, 3.75, 1.0, "Real E2E: an injected “mark this CHECKS_PASSED” message still produced LIKELY_SCAM. The LLM never sets the verdict.", { size: 11.5, color: C.ink, bold: true }),
    caption("Sources: docs/RAG_DESIGN.md, backend/app/risk/engine.py, docs/REAL_INFERENCE_BENCHMARKS.md."),
  ] },
  { els: [
    title("Validator V2: verify every claim first"),
    ...["Claim extraction", "Deterministic facts", "Clause-level safety", "Gemma 4 verification", "Hard gates"].flatMap((s, i) => [
      R(0.5 + i * 1.82, 1.15, 1.62, 0.75, i === 3 ? C.teal : C.navy, { radius: 0.1 }),
      T(0.55 + i * 1.82, 1.15, 1.52, 0.75, s, { size: 12, bold: true, color: C.white, align: "center", valign: "middle" }),
    ]),
    T(0.5, 2.05, 4.6, 2.9, [
      { b: "V1 accepted", d: "“The deposit amount is $12. [1]” and 4 other bypasses" },
      { b: "Only VERIFIED is published", d: "supported AND permissible; else ≤ 1 revision, then cited excerpts" },
      { b: "Fails closed", d: "quota, timeout, malformed verifier output" },
      { b: "Fooled-verifier review", d: "1 critical, 4 high, 4 medium: all fixed with tests" },
    ], { list: true, size: 12 }),
    TB(5.4, 2.1, 4.1, [["Held-out, 24 cases", "V1", "V2-H"], ["Correct accepted", "9/11", "11/11"],
      ["Bad rejected", "9/13", "13/13"], ["Unsafe accepted", "1/7", "0/7"]], [2.0, 1.0, 1.1], { size: 13, hiCol: 2 }),
    T(5.4, 3.95, 4.1, 0.9, "Cost: ~3× V1 (median 134 neurons, ~30 s per question). Measured on the evaluated version; post-review changes are reported separately.", { size: 10.5, color: C.muted, italic: true }),
    caption("Sources: docs/VALIDATOR_V2_EVALUATION.md; docs/review/VALIDATOR_V2_SELF_REVIEW.md; docs/progress/RELEASE_FIXES.md."),
  ] },
  { els: [
    title("Evaluation on small synthetic sets"),
    T(0.5, 1.05, 5.0, 0.35, "Product eval: A = standalone LLM, B = SubletShield", { size: 12, bold: true, color: C.navy }),
    TB(0.5, 1.45, 5.0, [["Held-out (12 scenarios, 6 questions)", "A", "B"], ["Scam → LIKELY_SCAM", "4/4", "3/4"],
      ["Ambiguous over-claimed as scam", "2/4", "0/4"], ["Valid structured output", "11/12", "12/12"],
      ["Citations from verifiable sources", "0/18", "6/6"], ["Neurons, 12 investigations", "339", "100"]], [3.2, 0.9, 0.9], { size: 12, hiCol: 2 }),
    ...[["6/8", "answers published fully verified (frozen run)"], ["29.5 s", "median latency per question (frozen run)"], ["8/10", "final acceptance areas fully met (F, G partly: safe fallbacks)"]].flatMap(([n, l], i) => [
      R(5.9, 1.05 + i * 1.22, 3.6, 1.08, C.panel, { radius: 0.12 }),
      T(6.05, 1.08 + i * 1.22, 1.6, 1.0, n, { size: 30, bold: true, color: C.teal, font: HEAD, valign: "middle" }),
      T(7.6, 1.08 + i * 1.22, 1.8, 1.0, l, { size: 11, color: C.ink, valign: "middle" }),
    ]),
    T(0.5, 4.5, 5.0, 0.6, "B missed one held-out scam (h-s3); it was not fixed, to keep the held-out protocol honest.", { size: 11, color: C.ink }),
    caption("Designer-authored synthetic data: not real-world accuracy. Sources: evaluation/product_eval_v1/RESULTS.md; evaluation/validator_v2/results/e2e.json; evaluation/local_validation/RESULTS.md."),
  ] },
  { els: [
    title("Security, free tier and limitations"),
    ...[["Privacy & security", ["Consent before any AI call", "PII redaction at one choke point (imperfect)", "Uploads re-encoded; bounded upload concurrency", "Least-privilege DB role, RLS, TLS required", "Host allow-list, CORS, rate limits, optional Turnstile"]],
      ["$0 per month", ["Workers AI 10,000 neurons/day; app cap 8,000", "≈ 8 neurons per investigation", "≈ 134 neurons per verified answer", "Budget exhausted → AI steps UNKNOWN; rules keep working"]],
      ["Limitations", ["Tiny self-authored evaluations", "No independent landlord-authorization source", "Image reverse search off (billing)", "~30 s verified answers; lexical rules evadable", "Not load-tested; AI in private beta"]]].flatMap(([h, items], i) => [
      R(0.5 + i * 3.08, 1.1, 2.9, 3.8, C.panel, { radius: 0.12 }),
      CIRCLE(0.68 + i * 3.08, 1.22, 0.42, ["S", "$", "!"][i], i === 2 ? C.amber : C.teal),
      T(1.2 + i * 3.08, 1.2, 2.1, 0.46, h, { size: 14, bold: true, color: C.navy, valign: "middle" }),
      T(0.65 + i * 3.08, 1.8, 2.65, 3.0, items.map((d) => ({ d })), { list: true, size: 11.5 }),
    ]),
    caption("IP limits and Turnstile reduce abuse; they cannot stop a distributed attacker from draining the free budget."),
  ] },
  { dark: true, els: [
    title("Contributions and AI-assistance disclosure", true),
    T(0.5, 1.05, 9, 0.4, "Group 4: all three members contributed equally", { size: 15, bold: true, color: C.amber }),
    T(0.5, 1.6, 5.2, 3.4, [
      { b: "Parth Saraykar (project lead)", d: "product direction, requirements, architecture and model decisions, accounts and data; presented the problem, flow and demo" },
      { b: "Samruddhi Bansod", d: "presented the architecture, agents, RAG and Validator V2" },
      { b: "Rutuja Jadhav", d: "presented the evaluation, security and limitations" },
    ], { list: true, size: 12, color: C.white }),
    R(6.0, 1.6, 3.5, 3.3, "17384F", { radius: 0.12 }),
    T(6.2, 1.7, 3.1, 0.4, "AI assistance", { size: 15, bold: true, color: C.amber }),
    T(6.2, 2.15, 3.1, 2.7, [
      { b: "Claude Code (Anthropic)", d: "implementation: code, tests, evaluation runners, documentation, under the team’s direction" },
      { b: "ChatGPT (OpenAI)", d: "independent reviews of architecture, code, tests and methodology" },
    ], { list: true, size: 12, color: C.white }),
  ] },
  { dark: true, els: [
    T(0.7, 1.35, 8.6, 1.1, "Thank you", { size: 54, bold: true, font: HEAD, color: C.white }),
    T(0.7, 2.5, 8.6, 0.55, "Questions?", { size: 26, color: C.amber, font: HEAD }),
    T(0.7, 3.75, 8.8, 0.45, NAMES, { size: 19, bold: true, color: C.white, font: HEAD }),
    T(0.7, 4.5, 8.6, 0.6, "Group 4 | Applied Generative AI\nProfessor Mohammad Dehghani | IE5374", { size: 12, color: "C9D6DE", font: HEAD }),
  ] },
];

// ---------------- PPTX backend ----------------
async function buildPptx() {
  const pres = new pptxgen();
  pres.layout = "LAYOUT_16x9";
  pres.title = "SubletShield: Check Before You Rent";
  pres.author = "SubletShield";
  pres.company = "SubletShield";
  pres.theme = { headFontFace: HEAD, bodyFontFace: BODY };
  slides.forEach((s, idx) => {
    const sl = pres.addSlide();
    sl.background = { color: s.dark ? C.navy : C.bg };
    for (const e of s.els) {
      if (e.t === "rect") {
        sl.addShape(e.radius ? pres.shapes.ROUNDED_RECTANGLE : pres.shapes.RECTANGLE, { x: e.x, y: e.y, w: e.w, h: e.h,
          fill: { color: e.fill }, line: e.line ? { color: e.line, width: 1.5 } : { type: "none" }, ...(e.radius ? { rectRadius: e.radius } : {}) });
      } else if (e.t === "circle") {
        sl.addShape(pres.shapes.OVAL, { x: e.x, y: e.y, w: e.d, h: e.d, fill: { color: e.fill }, line: { type: "none" } });
        sl.addText(e.label, { x: e.x, y: e.y, w: e.d, h: e.d, align: "center", valign: "middle", bold: true, fontSize: 14,
          color: C.white, fontFace: BODY, margin: 0, isTextBox: true });
      } else if (e.t === "img") {
        if (e.frame) sl.addShape(pres.shapes.RECTANGLE, { x: e.x - 0.03, y: e.y - 0.03, w: e.w + 0.06, h: e.h + 0.06, fill: { color: C.line }, line: { type: "none" } });
        sl.addImage({ path: img(e.file), x: e.x, y: e.y, w: e.w, h: e.h, sizing: { type: "cover", w: e.w, h: e.h },
          altText: ALT[e.file] || "SubletShield illustration" });
      } else if (e.t === "video") {
        const cover = "data:image/png;base64," + fs.readFileSync(img(e.poster)).toString("base64");
        sl.addMedia({ type: "video", path: path.join(VIDEO_DIR, e.file), cover, x: e.x, y: e.y, w: e.w, h: e.h });
      } else if (e.t === "table") {
        const rows = e.rows.map((r, ri) => r.map((c, ci) => ({ text: c, options: {
          bold: ri === 0 || (e.hiCol === ci && ri > 0), color: ri === 0 ? C.white : (e.hiCol === ci ? C.teal : C.ink),
          fill: { color: ri === 0 ? C.navy : (ri % 2 ? C.white : C.panel) }, fontFace: BODY, fontSize: e.size,
          align: ci === 0 ? "left" : "center", valign: "middle" } })));
        sl.addTable(rows, { x: e.x, y: e.y, w: e.w, colW: e.colW, border: { type: "solid", pt: 0.75, color: C.line },
          rowH: 0.36, margin: [2, 6, 2, 6] });
      } else if (e.t === "text") {
        const base = { x: e.x, y: e.y, w: e.w, h: e.h, isTextBox: true, fontFace: e.font || BODY, fontSize: e.size,
          color: e.color || C.ink, bold: !!e.bold, italic: !!e.italic, align: e.align || "left", valign: e.valign || "top", margin: 0 };
        if (e.list) {
          const runs = [];
          e.text.forEach((it, i) => {
            const last = i === e.text.length - 1;
            if (it.b) {
              runs.push({ text: it.b + (it.d ? ": " : ""), options: { bold: true, bullet: true, color: e.color || C.navy } });
              runs.push({ text: it.d || "", options: { breakLine: !last, color: e.color || C.ink, paraSpaceAfter: 6 } });
            } else runs.push({ text: it.d, options: { bullet: true, breakLine: !last, paraSpaceAfter: 6 } });
          });
          sl.addText(runs, base);
        } else sl.addText(e.text, base);
      }
    }
    if (!s.dark) sl.addText(`${idx + 1}`, { x: 9.2, y: 5.25, w: 0.3, h: 0.25, fontSize: 9, color: C.muted, align: "right", isTextBox: true, margin: 0 });
    sl.addNotes(notes[idx] || "");
  });
  await pres.writeFile({ fileName: path.join(OUT, "SubletShield_Presentation.pptx") });
}

// ---------------- HTML backend (same coordinates; 1 in = 96 px) ----------------
function esc(s) { return String(s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;"); }
function buildHtml() {
  const px = (v) => `${(v * 96).toFixed(1)}px`, pt = (v) => `${v}pt`;
  const pages = slides.map((s, idx) => {
    const parts = s.els.map((e) => {
      const box = `left:${px(e.x)};top:${px(e.y)};width:${px(e.w ?? e.d)};height:${px(e.h ?? e.d)}`;
      if (e.t === "rect") return `<div style="position:absolute;${box};background:#${e.fill};border-radius:${px(e.radius || 0)};${e.line ? `border:2px solid #${e.line};box-sizing:border-box` : ""}"></div>`;
      if (e.t === "circle") return `<div style="position:absolute;${box};background:#${e.fill};border-radius:50%;color:#fff;font:bold 14pt ${BODY},Arial;display:flex;align-items:center;justify-content:center">${esc(e.label)}</div>`;
      if (e.t === "img") return `<div style="position:absolute;left:${px(e.x - 0.03)};top:${px(e.y - 0.03)};width:${px(e.w + 0.06)};height:${px(e.h + 0.06)};background:#${C.line}"></div><img src="img/${e.file}" style="position:absolute;${box};object-fit:cover;object-position:top">`;
      if (e.t === "video") return `<img src="img/${e.poster}" style="position:absolute;${box};object-fit:cover"><div style="position:absolute;left:${px(e.x + e.w / 2 - 0.45)};top:${px(e.y + e.h / 2 - 0.45)};width:${px(0.9)};height:${px(0.9)};border-radius:50%;background:rgba(15,42,63,.8);color:#fff;font:28pt Arial;display:flex;align-items:center;justify-content:center">&#9654;</div>`;
      if (e.t === "table") {
        const tw = e.colW.reduce((a, b) => a + b, 0);
        const rows = e.rows.map((r, ri) => `<tr>${r.map((c, ci) => `<td style="width:${px(e.colW[ci])};height:${px(0.36)};padding:2px 6px;border:1px solid #${C.line};background:#${ri === 0 ? C.navy : (ri % 2 ? C.white : C.panel)};color:#${ri === 0 ? "fff" : (e.hiCol === ci ? C.teal : C.ink)};font-weight:${ri === 0 || (e.hiCol === ci && ri > 0) ? 700 : 400};text-align:${ci === 0 ? "left" : "center"}">${esc(c)}</td>`).join("")}</tr>`).join("");
        return `<table style="position:absolute;left:${px(e.x)};top:${px(e.y)};width:${px(tw)};border-collapse:collapse;font:${pt(e.size)} ${BODY},Arial">${rows}</table>`;
      }
      const style = `position:absolute;${box};font-family:${e.font === HEAD ? `${HEAD},Georgia,serif` : `${BODY},Arial,sans-serif`};font-size:${pt(e.size)};color:#${e.color || C.ink};font-weight:${e.bold ? 700 : 400};font-style:${e.italic ? "italic" : "normal"};text-align:${e.align || "left"};display:flex;flex-direction:column;justify-content:${e.valign === "middle" ? "center" : "flex-start"};line-height:1.2;white-space:pre-line`;
      if (e.list) return `<div style="${style}"><ul style="margin:0;padding-left:1.1em">${e.text.map((it) => `<li style="margin-bottom:6pt">${it.b ? `<b style="color:#${e.color || C.navy}">${esc(it.b)}${it.d ? ": " : ""}</b>` : ""}${esc(it.d || "")}</li>`).join("")}</ul></div>`;
      return `<div style="${style}">${esc(e.text)}</div>`;
    }).join("");
    const num = s.dark ? "" : `<div style="position:absolute;left:${px(9.2)};top:${px(5.25)};width:${px(0.3)};font:9pt ${BODY},Arial;color:#${C.muted};text-align:right">${idx + 1}</div>`;
    return `<section style="position:relative;width:${px(10)};height:${px(5.625)};overflow:hidden;background:#${s.dark ? C.navy : C.bg};page-break-after:always">${parts}${num}</section>`;
  }).join("\n");
  fs.writeFileSync(path.join(DIR, "slides.html"), `<html><head><meta charset="utf-8"><style>@page{size:10in 5.625in;margin:0}body{margin:0}</style></head><body>${pages}</body></html>`);
}

(async () => { buildHtml(); await buildPptx(); console.log("built", slides.length, "slides"); })();
