const RULE_NAMES = { "1005.11": "Debit card and transfer errors rule", "1026.13": "Credit card billing errors rule" };
const ruleName = (section) => `${RULE_NAMES[section] || "Rule"} (federal rulebook, title 12, section ${section})`;
const DATA_ROOT = "data/";
const state = { cases: [], runs: [], regulations: [], reviewed: new Set() };

const $ = (selector) => document.querySelector(selector);

function escapeHtml(value) {
  return String(value).replace(/[&<>\"]/g, (char) => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", "\"": "&quot;"}[char]));
}

function formatNumber(value) {
  return new Intl.NumberFormat("en-US").format(value);
}

function renderCase(caseId) {
  const index = state.cases.findIndex((item) => item.id === caseId);
  const caseItem = state.cases[index] || state.cases[0];
  const run = state.runs.find((item) => item.id === caseItem.id);
  if (!caseItem || !run) return;
  const isRefusal = run.answer.section === "none";
  const reviewed = state.reviewed.has(caseItem.id);
  $("#case-meta").innerHTML = [caseItem.product, caseItem.issue, `Complaint ${caseItem.id}`].map((item) => `<li>${escapeHtml(item)}</li>`).join("");
  $("#case-narrative").textContent = caseItem.narrative;
  $("#case-answer").textContent = isRefusal ? "Neither section selected" : ruleName(run.answer.section);
  $("#case-reason").textContent = run.answer.reason;
  const quote = $("#case-quote");
  quote.textContent = isRefusal ? "The AI chose neither rule, so there’s no quote." : run.answer.quote;
  quote.className = `case-quote ${isRefusal ? "" : run.valid ? "is-pass" : "is-fail"}`;
  const badge = $("#review-badge");
  badge.textContent = reviewed ? "APPROVED" : (isRefusal ? "NO SECTION" : "QUOTE CHECKED");
  badge.className = `stamp ${isRefusal && !reviewed ? "open" : ""}`;
  $("#review-button").textContent = reviewed ? "Approved" : "Approve";
  $("#review-button").disabled = reviewed;
  $("#retrieved-list").innerHTML = run.retrieved.map((item, rank) => `<div class="retrieved-row"><strong>${rank + 1}. ${escapeHtml(ruleName(item.section))}</strong><span>Keyword search score ${item.score.toFixed(2)}</span></div>`).join("");
  $("#case-source").href = caseItem.source_url;
  $("#case-source").textContent = "public complaint archive";
}

function addCaseOptions() {
  const select = $("#case-select");
  select.innerHTML = state.cases.map((item, index) => `<option value="${escapeHtml(item.id)}">${String(index + 1).padStart(2, "0")} · ${escapeHtml(item.product)} · ${escapeHtml(item.issue)}</option>`).join("");
  select.addEventListener("change", () => renderCase(select.value));
}

function setLiveStatus(message, kind = "") {
  const status = $("#live-status");
  status.textContent = message;
  status.className = `live-status ${kind ? `is-${kind}` : ""}`;
}

function getStoredKey(provider) {
  return sessionStorage.getItem(`regcite-${provider}-key`) || "";
}

function promptFor(complaint, regulations) {
  const candidates = regulations.map((rule) => `SECTION ${rule.section}\n${rule.paragraphs.join("\n")}`).join("\n\n");
  return `You are a compliance triage assistant. You are not a lawyer and must not invent a rule.
Return only one JSON object with exactly these keys: section, quote, reason.
section must be exactly 1005.11, 1026.13, or none.
Use only the candidate eCFR paragraphs below. Choose 1005.11 only when the complaint clearly describes an electronic fund transfer or account error. Choose 1026.13 only when it clearly describes a credit card billing error. Otherwise choose none.
When citing a section, copy one complete sentence or paragraph exactly from that candidate text, including punctuation. When refusing, quote must be the empty string.
Complaint narrative: ${complaint}

Candidate eCFR text:
${candidates}
`;
}

function parseResponse(raw) {
  const text = raw.trim();
  return JSON.parse(text.startsWith("```json\n") && text.endsWith("\n```") ? text.slice(8, -4) : text);
}

async function callProvider(provider, key, complaint, regulations) {
  const instruction = promptFor(complaint, regulations);
  if (provider === "anthropic") {
    const response = await fetch("https://api.anthropic.com/v1/messages", { method: "POST", headers: { "content-type": "application/json", "x-api-key": key, "anthropic-version": "2023-06-01", "anthropic-dangerous-direct-browser-access": "true" }, body: JSON.stringify({ model: "claude-haiku-5-5", max_tokens: 500, messages: [{ role: "user", content: instruction }] }) });
    if (!response.ok) throw new Error(`Anthropic returned error ${response.status}. Check your key and the AI company you picked.`);
    const payload = await response.json();
    return parseResponse(payload.content?.[0]?.text || "{}");
  }
  const response = await fetch("https://api.openai.com/v1/chat/completions", { method: "POST", headers: { "content-type": "application/json", authorization: `Bearer ${key}` }, body: JSON.stringify({ model: "gpt-4o-mini", temperature: 0, response_format: { type: "json_object" }, messages: [{ role: "user", content: instruction }] }) });
  if (!response.ok) throw new Error(`OpenAI returned error ${response.status}. Check your key and the AI company you picked.`);
  const payload = await response.json();
  return parseResponse(payload.choices?.[0]?.message?.content || "{}");
}

function verifyQuote(answer, regulations) {
  if (!answer || Object.keys(answer).sort().join(",") !== "quote,reason,section" ||
      typeof answer.quote !== "string" || [...answer.quote].length > 700 ||
      typeof answer.reason !== "string" || [...answer.reason].length > 500) return false;
  if (answer.section === "none") return answer.quote === "";
  const regulation = regulations.find((item) => item.section === answer.section);
  return Boolean(regulation && answer.quote && regulation.paragraphs.join(" ").includes(answer.quote));
}

async function runLive() {
  const provider = $("#provider").value;
  const key = $("#api-key").value.trim();
  const complaint = $("#live-input").value.trim();
  if (!key) return setLiveStatus("Paste your AI account key first, then try again.", "error");
  if (!complaint) return setLiveStatus("Type a complaint first.", "error");
  sessionStorage.setItem(`regcite-${provider}-key`, key);
  $("#live-output").textContent = "";
  setLiveStatus("Checking the complaint against both rules…");
  const started = performance.now();
  try {
    const answer = await callProvider(provider, key, complaint, state.regulations);
    if (!verifyQuote(answer, state.regulations)) throw new Error("The answer failed the format or quote check.");
    const latency = Math.round(performance.now() - started);
    const section = answer.section === "none" ? "Neither section selected" : ruleName(answer.section);
    setLiveStatus(`${section}. Checks passed in ${formatNumber(latency)} milliseconds. A person should review this before acting.`, "success");
    $("#live-output").innerHTML = `<strong>${escapeHtml(section)}</strong><p>${escapeHtml(answer.quote || "Neither section selected.")}</p><small>${escapeHtml(answer.reason || "No reason given.")}</small>`;
  } catch (error) {
    setLiveStatus(error.message, "error");
  }
}

async function boot() {
  try {
    const [cases, runs, regulations] = await Promise.all([fetch(`${DATA_ROOT}recorded_cases.json`).then((response) => response.json()), fetch(`${DATA_ROOT}recorded_runs.json`).then((response) => response.json()), fetch(`${DATA_ROOT}regulations.json`).then((response) => response.json())]);
    state.cases = cases;
    state.runs = runs;
    state.regulations = regulations;
    addCaseOptions();
    renderCase(cases[0].id);
    $("#review-button").addEventListener("click", () => { state.reviewed.add($("#case-select").value); renderCase($("#case-select").value); kitToast("Marked as approved by a person"); });
    $("#run-live").addEventListener("click", runLive);
    $("#clear-key").addEventListener("click", () => { sessionStorage.removeItem(`regcite-${$("#provider").value}-key`); $("#api-key").value = ""; setLiveStatus("Your key was removed from this tab.", "success"); });
    $("#provider").addEventListener("change", () => { $("#api-key").value = getStoredKey($("#provider").value); });
  } catch (error) {
    setLiveStatus(`The saved examples could not load: ${error.message}`, "error");
  }
}

boot();
