const DATA_ROOT = "data/";
const NONE = "none";
const SURE = 0.8;
const state = { examples: [], rules: [], cardModel: null, wordModel: null, prompt: "", reviewed: new Set() };
const $ = (selector) => document.querySelector(selector);
const getJson = async (name) => {
  const response = await fetch(DATA_ROOT + name);
  if (!response.ok) throw new Error(`${name} returned error ${response.status}`);
  return response.json();
};

const KINDS = ["unauthorized", "wrong_amount", "not_as_agreed", "not_credited", "statement_missing", "dispute_handling", "none"];
const ALLOWED = {
  problem: ["money_dispute", "credit_refused_or_cut", "debt_disputed", "credit_report_wrong", "mortgage_servicing", "other"],
  account: ["deposit", "prepaid", "app_balance", "credit_card", "mortgage", "other_loan", "not_stated", "other"],
  method: ["card", "electronic", "cash_machine", "paper_check", "bank_wire", "crypto", "remittance", "not_stated"],
  kind: KINDS,
};
const FACT_WORDS = {
  money_dispute: "Disputed money", credit_refused_or_cut: "Credit refused or cut", debt_disputed: "Disputed debt",
  credit_report_wrong: "Wrong credit report", mortgage_servicing: "Mortgage handling", other: "Something else",
  deposit: "Bank account or debit card", prepaid: "Prepaid card", app_balance: "Payment app", credit_card: "Credit card",
  mortgage: "Mortgage", other_loan: "Other loan", not_stated: "Not stated",
};

function escapeHtml(value) {
  return String(value).replace(/[&<>\"]/g, (char) => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", "\"": "&quot;"}[char]));
}

const ruleFor = (section) => state.rules.find((rule) => rule.section === section);
const sectionName = (section) => section === NONE ? "None of the six rules" : section === "error" ? "No valid answer" : `${ruleFor(section).name} (12 CFR ${section})`;

/* The functions below mirror src/triage.py. tests/test_site.py compares the two. */
function phrases(text) {
  const words = (text.toLowerCase().match(/[a-z]+/g) || []).filter((word) => word.length > 1 && !/^x{2,}$/.test(word));
  return new Set([...words, ...words.slice(1).map((word, i) => `${words[i]} ${word}`)]);
}

function predict(model, text) {
  const totals = [...model.bias];
  for (const phrase of phrases(text)) {
    if (Object.hasOwn(model.weights, phrase)) model.weights[phrase].forEach((weight, i) => { totals[i] += weight; });
  }
  if (totals.length === 1) {
    const second = 1 / (1 + Math.exp(-totals[0]));
    return { [model.classes[0]]: 1 - second, [model.classes[1]]: second };
  }
  const top = Math.max(...totals);
  const scores = totals.map((total) => Math.exp(total - top));
  const sum = scores.reduce((a, b) => a + b, 0);
  return Object.fromEntries(model.classes.map((name, i) => [name, scores[i] / sum]));
}

function decide(facts, creditCardChance) {
  const direct = { credit_refused_or_cut: "1002.9", debt_disputed: "1006.38", credit_report_wrong: "1022.43", mortgage_servicing: "1024.35", other: NONE };
  if (facts.problem in direct) return { section: direct[facts.problem], guessed: false };
  if (facts.account === "credit_card") return { section: "1026.13", guessed: false };
  if (facts.account === "mortgage") return { section: "1024.35", guessed: false };
  if (["paper_check", "bank_wire", "crypto", "remittance"].includes(facts.method) || facts.account === "other_loan") return { section: NONE, guessed: false };
  if (["deposit", "prepaid", "app_balance"].includes(facts.account)) return { section: "1005.11", guessed: false };
  return { section: creditCardChance >= 0.5 ? "1026.13" : "1005.11", guessed: true, chance: Math.max(creditCardChance, 1 - creditCardChance) };
}

function parseFacts(raw) {
  const start = raw.indexOf("{");
  const end = raw.lastIndexOf("}");
  if (start < 0 || end < start) throw new Error("The AI reply had no answer in it.");
  const facts = JSON.parse(raw.slice(start, end + 1));
  if (KINDS.slice(0, -1).includes(facts.problem)) { facts.kind = facts.problem; facts.problem = "money_dispute"; }
  facts.kind = facts.kind || NONE;
  for (const [field, allowed] of Object.entries(ALLOWED)) {
    if (!allowed.includes(facts[field])) throw new Error("The AI reply did not follow the format.");
  }
  return facts;
}

const flat = (text) => String(text || "").toLowerCase().replace(/[^\p{L}\p{N}_]+/gu, " ").trim();
const wordsFound = (words, narrative) => Boolean(flat(words)) && flat(narrative).includes(flat(words));

function pinpoint(section, kind) {
  if (section === NONE || section === "error") return null;
  const points = ruleFor(section).pinpoints;
  return Object.hasOwn(points, kind) ? points[kind] : points.default;
}

function factLines(facts, narrative) {
  return `<dl class="facts"><div><dt>Problem</dt><dd>${escapeHtml(FACT_WORDS[facts.problem])}</dd></div><div><dt>Account</dt><dd>${escapeHtml(FACT_WORDS[facts.account])}</dd></div><div><dt>Words from the complaint</dt><dd class="source-text">${wordsFound(facts.problem_words, narrative) ? `“${escapeHtml(facts.problem_words)}”` : "Not found in the complaint"}</dd></div></dl>`;
}

function renderCase(caseId) {
  const item = state.examples.find((example) => example.id === caseId) || state.examples[0];
  const reviewed = state.reviewed.has(item.id);
  $("#case-meta").innerHTML = [item.date_received, `Complaint ${item.id}`].map((text) => `<li>${escapeHtml(text)}</li>`).join("");
  $("#case-narrative").textContent = item.narrative;
  $("#case-answer").textContent = sectionName(item.section);
  const quote = $("#case-quote");
  quote.textContent = item.rule ? item.rule.text : "No rule to quote.";
  quote.className = `case-quote ${item.rule ? "is-pass" : ""}`;
  $("#case-cite").textContent = item.rule ? item.rule.cite : "";
  $("#case-facts").innerHTML = item.facts ? factLines(item.facts, item.narrative) : "";
  $("#case-reason").textContent = item.needs_person ? item.why_person : "";
  $("#case-checked").textContent = item.checked === item.section ? "Same as the checked label." : `Wrong. The checked label is: ${sectionName(item.checked)}.`;
  const badge = $("#review-badge");
  badge.textContent = reviewed ? "APPROVED" : item.needs_person ? "ASK A PERSON" : "SUGGESTED";
  badge.className = `stamp ${reviewed || !item.needs_person ? "" : "open"}`;
  $("#review-button").textContent = reviewed ? "Approved" : "Approve";
  $("#review-button").disabled = reviewed;
}

function setLiveStatus(message, kind = "") {
  $("#live-status").textContent = message;
  $("#live-status").className = `live-status ${kind ? `is-${kind}` : ""}`;
}

const getStoredKey = (provider) => sessionStorage.getItem(`regcite-${provider}-key`) || "";

async function callProvider(provider, key, complaint) {
  const user = `COMPLAINT:\n${complaint.slice(0, 6000)}`;
  const anthropic = provider === "anthropic";
  const response = await fetch(anthropic ? "https://api.anthropic.com/v1/messages" : "https://api.openai.com/v1/chat/completions", {
    method: "POST",
    headers: anthropic
      ? { "content-type": "application/json", "x-api-key": key, "anthropic-version": "2023-06-01", "anthropic-dangerous-direct-browser-access": "true" }
      : { "content-type": "application/json", authorization: `Bearer ${key}` },
    body: JSON.stringify(anthropic
      ? { model: "claude-haiku-5-5", max_tokens: 1000, system: state.prompt, messages: [{ role: "user", content: user }] }
      : { model: "gpt-4o-mini", temperature: 0, response_format: { type: "json_object" }, messages: [{ role: "system", content: state.prompt }, { role: "user", content: user }] }),
  });
  if (!response.ok) throw new Error(`${anthropic ? "Anthropic" : "OpenAI"} returned error ${response.status}. Check your key and the AI company you picked.`);
  const payload = await response.json();
  return (anthropic ? payload.content?.find((part) => part.type === "text")?.text : payload.choices?.[0]?.message?.content) || "";
}

function showLive(section, rule, extra) {
  $("#live-output").innerHTML = `<strong>${escapeHtml(sectionName(section))}</strong>${rule ? `<p class="source-text">${escapeHtml(rule.text)}</p><small>${escapeHtml(rule.cite)}</small>` : ""}${extra}`;
}

async function runLive() {
  const provider = $("#provider").value;
  const key = $("#api-key").value.trim();
  const complaint = $("#live-input").value.trim();
  if (complaint.length < 20) return setLiveStatus("Type a complaint of a sentence or more first.", "error");
  $("#live-output").textContent = "";
  $("#run-live").disabled = true;
  try {
    if (!key) {
      setLiveStatus("Checking in your browser…");
      state.wordModel ||= await getJson("model_three_way.json");
      const [[section, chance]] = Object.entries(predict(state.wordModel, complaint)).sort((a, b) => b[1] - a[1]);
      if (section === NONE) $("#live-output").innerHTML = "<strong>Neither payment rule</strong><p>The word model knows only the debit and credit card rules. Add a key to check all six.</p>";
      else showLive(section, pinpoint(section, NONE), "");
      return setLiveStatus(`Word model, ${Math.round(chance * 100)}% sure. Nothing left your browser. A person should review this.`, "success");
    }
    sessionStorage.setItem(`regcite-${provider}-key`, key);
    setLiveStatus("The AI is reading the complaint…");
    const facts = parseFacts(await callProvider(provider, key, complaint));
    const answer = decide(facts, predict(state.cardModel, complaint).credit_card);
    showLive(answer.section, pinpoint(answer.section, facts.kind), factLines(facts, complaint));
    const unsure = answer.guessed && answer.chance < SURE;
    setLiveStatus(unsure ? "The complaint does not say if this is a credit card or a bank account. Ask before you rely on this." : "Done. A person should review this before acting.", unsure ? "" : "success");
  } catch (error) {
    setLiveStatus(error instanceof SyntaxError ? "The AI reply did not follow the format." : error.message, "error");
  } finally {
    $("#run-live").disabled = false;
  }
}

async function boot() {
  try {
    [state.examples, state.rules, state.cardModel] = await Promise.all(["examples.json", "rules.json", "model_card.json"].map(getJson));
    state.prompt = (await (await fetch(`${DATA_ROOT}facts_prompt.txt`)).text()).trim();
    const select = $("#case-select");
    select.innerHTML = state.examples.map((item, i) => `<option value="${escapeHtml(item.id)}">${String(i + 1).padStart(2, "0")} · ${escapeHtml(item.narrative.slice(0, 70))}…</option>`).join("");
    select.addEventListener("change", () => renderCase(select.value));
    renderCase(state.examples[0].id);
    $("#review-button").addEventListener("click", () => { state.reviewed.add(select.value); renderCase(select.value); kitToast("Marked as approved by a person"); });
    $("#run-live").addEventListener("click", runLive);
    $("#clear-key").addEventListener("click", () => { sessionStorage.removeItem(`regcite-${$("#provider").value}-key`); $("#api-key").value = ""; setLiveStatus("Your key was removed from this tab.", "success"); });
    $("#provider").addEventListener("change", () => { $("#api-key").value = getStoredKey($("#provider").value); });
  } catch (error) {
    setLiveStatus(`The saved examples could not load: ${error.message}`, "error");
  }
}

if (typeof document !== "undefined") boot();
if (typeof module !== "undefined") module.exports = { phrases, predict, decide, parseFacts, wordsFound };
