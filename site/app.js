const DATA_ROOT = "data/";
const NONE = "none";
const FILE_AT = 60;
const PAYMENT = ["1005.11", "1026.13"];
const SECTIONS = ["1005.11", "1026.13", "1002.9", "1006.38", "1022.43", "1024.35", NONE];
const KEY = "regcite-anthropic-key";
const state = { examples: [], rules: [], wordModel: null, prompt: "", reviewed: new Set(), replies: {}, live: null };
const $ = (selector) => document.querySelector(selector);
const getJson = async (name) => {
  const response = await fetch(DATA_ROOT + name);
  if (!response.ok) throw new Error(`${name} returned error ${response.status}`);
  return response.json();
};

function escapeHtml(value) {
  return String(value).replace(/[&<>\"]/g, (char) => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", "\"": "&quot;"}[char]));
}

const ruleFor = (section) => state.rules.find((rule) => rule.section === section);
const sectionName = (section) => section === NONE ? "None of the six rules" : section === "error" ? "No valid answer" : `${ruleFor(section).name} (12 CFR ${section})`;

/* The functions below mirror src/triage.py and src/desk.py. tests/test_site.py compares the two. */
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

const userPrompt = (narrative) => `COMPLAINT:\n${narrative.slice(0, 6000)}`;
const flat = (text) => String(text || "").toLowerCase().replace(/[^\p{L}\p{N}_]+/gu, " ").trim();
const wordsFound = (words, narrative) => Boolean(flat(words)) && flat(narrative).includes(flat(words));
const sectionIn = (value) => {
  const match = String(value).trim().toLowerCase().match(/^(\d{4}\.\d+|none)/);
  return match && SECTIONS.includes(match[1]) ? match[1] : "";
};

function paragraph(rules, section, cite) {
  if (section === NONE) return null;
  const { choices } = rules.find((rule) => rule.section === section);
  const wanted = String(cite || "").trim().replace(/^12 CFR /, "");
  const key = Object.hasOwn(choices, wanted) ? wanted : Object.keys(choices).at(-1);
  return { cite: `12 CFR ${key}`, text: choices[key] };
}

function decide(narrative, raw, rules) {
  const start = raw.indexOf("{");
  const end = raw.lastIndexOf("}");
  if (start < 0 || end < start) throw new Error("The AI reply had no answer in it.");
  const reply = JSON.parse(raw.slice(start, end + 1));
  const section = sectionIn(reply.label);
  const second = sectionIn(reply.second);
  const sure = Number(reply.sure);
  if (!section || !(sure >= 0 && sure <= 100)) throw new Error("The AI reply did not follow the format.");
  const checked = wordsFound(reply.words, narrative);
  const pair = section !== second && PAYMENT.includes(section) && PAYMENT.includes(second);
  return { section, second: second === section ? "" : second, sure: Math.round(sure), route: sure >= FILE_AT && checked ? "file" : pair ? "ask" : "person",
    words: String(reply.words || ""), words_found: checked, wants: String(reply.wants || ""), why: String(reply.why || ""), rule: paragraph(rules, section, reply.paragraph) };
}

function afterQuestion(answer, creditCard, rules) {
  const section = creditCard ? "1026.13" : "1005.11";
  let rule = answer.rule;
  if (answer.section !== section || !rule) {
    const same = rule && /(1005\.11\(a\)\(1\)\(i\)|1026\.13\(a\)\(1\))$/.test(rule.cite);
    rule = paragraph(rules, section, same ? (creditCard ? "1026.13(a)(1)" : "1005.11(a)(1)(i)") : "");
  }
  return { ...answer, section, second: "", route: "file", rule, asked: true };
}

const ROUTES = { file: "READY TO FILE", ask: "ONE QUESTION", person: "ASK A PERSON" };

function answerDetails(answer) {
  const rows = [["What the customer wants", answer.wants], ["Words from the complaint", answer.words_found ? `“${answer.words}”` : "Not found in the complaint"],
    [answer.asked ? "How sure before the question" : "How sure", `${answer.sure} out of 100`], ...(answer.second ? [["Next best", sectionName(answer.second)]] : [])];
  return `<dl class="facts">${rows.map(([name, value]) => `<div><dt>${name}</dt><dd>${escapeHtml(value)}</dd></div>`).join("")}</dl>${answer.route === "ask" ? '<p class="label">Is this a credit card, or a bank account, debit card or payment app?</p><div class="live-actions"><button type="button" class="btn btn-ghost" data-credit="yes">Credit card</button><button type="button" class="btn btn-ghost" data-credit="no">Bank account or app</button></div>' : ""}`;
}

function renderCase(caseId) {
  const item = state.examples.find((example) => example.id === caseId) || state.examples[0];
  const answer = state.replies[item.id] || item;
  const reviewed = state.reviewed.has(item.id);
  $("#case-meta").innerHTML = [item.date_received, `Complaint ${item.id}`].map((text) => `<li>${escapeHtml(text)}</li>`).join("");
  $("#case-narrative").textContent = item.narrative;
  $("#case-answer").textContent = sectionName(answer.section);
  const quote = $("#case-quote");
  quote.textContent = answer.rule ? answer.rule.text : "No rule to quote.";
  quote.className = `case-quote ${answer.rule ? "is-pass" : ""}`;
  $("#case-cite").textContent = answer.rule ? answer.rule.cite : "";
  $("#case-facts").innerHTML = answerDetails(answer);
  $("#case-checked").textContent = item.checked === answer.section ? "Same as the checked label." : `Not the checked label, which is: ${sectionName(item.checked)}.`;
  const badge = $("#review-badge");
  badge.textContent = reviewed ? "APPROVED" : ROUTES[answer.route];
  badge.className = `stamp ${reviewed || answer.route === "file" ? "" : "open"}`;
  $("#review-button").textContent = reviewed ? "Approved" : "Approve";
  $("#review-button").disabled = reviewed;
}

function setLiveStatus(message, kind = "") {
  $("#live-status").textContent = message;
  $("#live-status").className = `live-status ${kind ? `is-${kind}` : ""}`;
}

async function callClaude(key, user) {
  const response = await fetch("https://api.anthropic.com/v1/messages", {
    method: "POST",
    headers: { "content-type": "application/json", "x-api-key": key, "anthropic-version": "2023-06-01", "anthropic-dangerous-direct-browser-access": "true" },
    body: JSON.stringify({ model: "claude-haiku-5-5", max_tokens: 4000, system: state.prompt, messages: [{ role: "user", content: user }] }),
  });
  if (!response.ok) throw new Error(`Anthropic returned error ${response.status}. Check your key.`);
  const payload = await response.json();
  return payload.content?.find((part) => part.type === "text")?.text || "";
}

function showLive(section, rule, extra) {
  $("#live-output").innerHTML = `<strong>${escapeHtml(sectionName(section))}</strong>${rule ? `<p class="source-text">${escapeHtml(rule.text)}</p><small>${escapeHtml(rule.cite)}</small>` : ""}${extra}`;
}

function showAnswer(answer) {
  state.live = answer;
  showLive(answer.section, answer.rule, answerDetails(answer));
  setLiveStatus({ file: "Ready to file. A person should still approve it.", ask: "One fact is missing. Answer the question below.", person: "Not sure enough. A person should choose between the two rules below." }[answer.route], answer.route === "file" ? "success" : "");
}

async function runLive() {
  const key = $("#api-key").value.trim();
  const complaint = $("#live-input").value.trim();
  if (complaint.length < 20) return setLiveStatus("Type a complaint of a sentence or more first.", "error");
  $("#live-output").textContent = "";
  $("#run-live").disabled = true;
  try {
    if (!key) {
      setLiveStatus("Checking in your browser…");
      state.wordModel ||= await getJson("model_six_rules.json");
      const [[section, chance]] = Object.entries(predict(state.wordModel, complaint)).sort((a, b) => b[1] - a[1]);
      showLive(section, section === NONE ? null : ruleFor(section).duty, "");
      return setLiveStatus(`Word model, ${Math.round(chance * 100)}% sure. Nothing left your browser. A person should review this.`, "success");
    }
    sessionStorage.setItem(KEY, key);
    setLiveStatus("The AI is reading the complaint…");
    showAnswer(decide(complaint, await callClaude(key, userPrompt(complaint)), state.rules));
  } catch (error) {
    setLiveStatus(error instanceof SyntaxError ? "The AI reply did not follow the format." : error.message, "error");
  } finally {
    $("#run-live").disabled = false;
  }
}

async function boot() {
  try {
    [state.examples, state.rules] = await Promise.all(["examples.json", "rules.json"].map(getJson));
    state.prompt = (await (await fetch(`${DATA_ROOT}desk_prompt.txt`)).text()).trim();
    const select = $("#case-select");
    select.innerHTML = state.examples.map((item, i) => `<option value="${escapeHtml(item.id)}">${String(i + 1).padStart(2, "0")} · ${escapeHtml(item.narrative.slice(0, 70))}…</option>`).join("");
    select.addEventListener("change", () => renderCase(select.value));
    renderCase(state.examples[0].id);
    $("#case-facts").addEventListener("click", (event) => {
      if (!event.target.dataset.credit) return;
      state.replies[select.value] = afterQuestion(state.examples.find((item) => item.id === select.value), event.target.dataset.credit === "yes", state.rules);
      renderCase(select.value);
    });
    $("#live-output").addEventListener("click", (event) => {
      if (event.target.dataset.credit) showAnswer(afterQuestion(state.live, event.target.dataset.credit === "yes", state.rules));
    });
    $("#review-button").addEventListener("click", () => { state.reviewed.add(select.value); renderCase(select.value); kitToast("Marked as approved by a person"); });
    $("#run-live").addEventListener("click", runLive);
    $("#api-key").value = sessionStorage.getItem(KEY) || "";
    $("#clear-key").addEventListener("click", () => { sessionStorage.removeItem(KEY); $("#api-key").value = ""; setLiveStatus("Your key was removed from this tab.", "success"); });
  } catch (error) {
    setLiveStatus(`The saved examples could not load: ${error.message}`, "error");
  }
}

if (typeof document !== "undefined") boot();
if (typeof module !== "undefined") module.exports = { phrases, predict, userPrompt, decide, afterQuestion };
