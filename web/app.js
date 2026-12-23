"use strict";

const $ = (selector) => document.querySelector(selector);
const icons = {
  "headphones": '<path d="M3 14v-2a9 9 0 0 1 18 0v2"/><path d="M3 13h2a2 2 0 0 1 2 2v4a2 2 0 0 1-2 2 2 2 0 0 1-2-2Zm18 0h-2a2 2 0 0 0-2 2v4a2 2 0 0 0 2 2 2 2 0 0 0 2-2Z"/>',
  "book": '<path d="M12 6a5 5 0 0 0-4-2H3v15h5a5 5 0 0 1 4 2 5 5 0 0 1 4-2h5V4h-5a5 5 0 0 0-4 2Zm0 0v15"/>',
  "clipboard": '<path d="M9 4H6a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V6a2 2 0 0 0-2-2h-3"/><rect x="9" y="2" width="6" height="4" rx="1"/><path d="M8 11h8m-8 5h8"/>',
  "arrow-right": '<path d="M4 12h15m-6-6 6 6-6 6"/>',
  "arrow-left": '<path d="M20 12H5m6-6-6 6 6 6"/>',
  "shuffle": '<path d="M3 7h3c4 0 6 10 10 10h5m-4-4 4 4-4 4M3 17h3c4 0 6-10 10-10h5m-4-4 4 4-4 4"/>',
  "plus": '<path d="M12 5v14M5 12h14"/>',
  "minus": '<path d="M5 12h14"/>',
  "printer": '<path d="M6 9V3h12v6M6 17H4a2 2 0 0 1-2-2v-4a2 2 0 0 1 2-2h16a2 2 0 0 1 2 2v4a2 2 0 0 1-2 2h-2M6 14h12v7H6Zm13-2h.01"/>',
  "search": '<circle cx="10.5" cy="10.5" r="6.5"/><path d="m16 16 4.5 4.5"/>',
  "chevron-down": '<path d="m6 9 6 6 6-6"/>',
  "expand": '<path d="M14 4h6v6M20 4l-6 6M10 20H4v-6m0 6 6-6"/>',
};

function icon(name) {
  return `<svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round">${icons[name]}</svg>`;
}

function renderIcons(root) {
  root.querySelectorAll("[data-icon]").forEach((element) => {
    element.innerHTML = icon(element.dataset.icon);
  });
}

renderIcons(document);
$("#summary-icon").innerHTML = icon("clipboard");
const compactExam = window.matchMedia("(max-width: 740px)");

const bankNames = { a1: "A1 Real Questions", "band-a": "A1 & A2 Mock Questions" };
const catalogs = {};
let bankId = "a1";
let catalog;
let mode = "listening";
const bankSettings = {};
let settings;
let starting = false;
let grading = false;
let exam = null;
let current = 0;
let responses = {};
let result = null;
let practiceView = "setup";
let lookupRequest = 0;

function showError(selector, message = "") {
  const notice = $(selector);
  notice.textContent = message;
  notice.hidden = !message;
}

const request = window.tocflPages.request;

function renderView(moveFocus = false) {
  const lookingUp = window.location.hash === "#lookup";
  $("#lookup-view").hidden = !lookingUp;
  $("#setup").hidden = lookingUp || practiceView !== "setup";
  $("#exam").hidden = lookingUp || practiceView !== "exam";
  const lookupLink = $("#lookup-link");
  if (lookingUp) {
    lookupLink.setAttribute("aria-current", "page");
    $("#question-audio").pause();
  } else {
    lookupLink.removeAttribute("aria-current");
    document.querySelectorAll("#lookup-results audio").forEach((audio) => audio.pause());
  }
  $("#lookup-back-label").textContent = practiceView === "exam" ? "Back to mock exam" : "Back to practice";

  if (moveFocus) {
    (lookingUp ? $("#lookup-title") : $(`#${practiceView}-title`)).focus({ preventScroll: true });
    window.scrollTo(0, 0);
  }
}

function showPractice(view) {
  practiceView = view;
  if (window.location.hash !== "#lookup") renderView(true);
}

window.addEventListener("hashchange", () => renderView(true));

function activeParts() {
  return catalog[mode].parts.filter((part) => settings[part.id].enabled);
}

function renderSkills() {
  const skillIcons = { listening: "headphones", reading: "book" };
  $("#skills").innerHTML = Object.entries(catalog).map(([key, skill]) => {
    const total = skill.parts.reduce((sum, part) => sum + part.available, 0);
    return `
      <button class="skill" type="button" data-mode="${key}" aria-pressed="${key === mode}">
        <span class="icon-tile">${icon(skillIcons[key])}</span>
        <span class="skill-info"><strong>${skill.title}</strong><small>${skill.parts.length} parts · ${total} questions</small></span>
        <span class="skill-radio" aria-hidden="true"></span>
      </button>`;
  }).join("");
}

$("#skills").addEventListener("click", (event) => {
  const selected = event.target.closest(".skill");
  if (!selected || selected.dataset.mode === mode || starting) return;
  mode = selected.dataset.mode;
  renderSkills();
  $("#skills").querySelector('[aria-pressed="true"]').focus();
  showError("#setup-error");
  renderParts();
});

function selectBank() {
  bankId = $("#question-set").value;
  catalog = catalogs[bankId];
  settings = bankSettings[bankId];
  showError("#setup-error");
  renderSkills();
  renderParts();
}

$("#question-set").addEventListener("change", selectBank);

function renderParts() {
  const container = $("#parts");
  container.innerHTML = catalog[mode].parts.map((part) => {
    const description = part.available > part.sets
      ? `${part.available} blanks in ${part.sets} sets`
      : `${part.available} available`;
    return `
      <div class="part-row" id="${part.id}">
        <label class="part-label">
          <input class="part-check" type="checkbox" aria-label="Include ${part.title}">
          <span>
            <strong>${part.title}</strong>
            <small><span lang="zh-Hant">${part.chinese}</span> <span aria-hidden="true">·</span> ${description}</small>
          </span>
        </label>
        <div class="stepper">
          <button class="minus" type="button" aria-label="Fewer ${part.title} questions">${icon("minus")}</button>
          <input class="part-count" aria-label="${part.title} question count" type="number" inputmode="numeric" min="0" max="${part.available}" step="1">
          <button class="plus" type="button" aria-label="More ${part.title} questions">${icon("plus")}</button>
        </div>
      </div>`;
  }).join("");
  for (const part of catalog[mode].parts) {
    const state = settings[part.id];
    const row = document.getElementById(part.id);
    const check = row.querySelector(".part-check");
    const input = row.querySelector(".part-count");
    const minus = row.querySelector(".minus");
    const plus = row.querySelector(".plus");
    const updateCount = (count) => {
      state.count = Math.min(part.available, Math.max(0, count));
      updatePart(part, row);
      renderSummary();
    };
    check.addEventListener("change", () => {
      state.enabled = check.checked;
      updatePart(part, row);
      renderSummary();
    });
    minus.addEventListener("click", () => updateCount(state.count - 1));
    plus.addEventListener("click", () => updateCount(state.count + 1));
    input.addEventListener("input", () => {
      if (input.validity.valid && Number.isInteger(input.valueAsNumber)) {
        state.count = input.valueAsNumber;
        minus.disabled = state.count <= 0;
        plus.disabled = state.count >= part.available;
        renderSummary();
      }
    });
    input.addEventListener("change", () => {
      const count = input.valueAsNumber;
      updateCount(Number.isFinite(count) ? Math.round(count) : state.count);
    });
    updatePart(part, row);
  }
  renderSummary();
}

function updatePart(part, row) {
  const state = settings[part.id];
  row.querySelector(".part-check").checked = state.enabled;
  row.querySelector(".part-count").value = state.count;
  row.querySelector(".part-count").disabled = !state.enabled;
  row.querySelector(".minus").disabled = !state.enabled || state.count <= 0;
  row.querySelector(".plus").disabled = !state.enabled || state.count >= part.available;
  row.classList.toggle("excluded", !state.enabled);
}

function renderSummary() {
  const parts = activeParts().filter((part) => settings[part.id].count > 0);
  $("#summary-mode").textContent = `${catalog[mode].title} · ${parts.length} ${parts.length === 1 ? "part" : "parts"}`;
  $("#summary-parts").innerHTML = parts.length
    ? parts.map((part) => `<li><span>${part.title}</span><strong>${settings[part.id].count}</strong></li>`).join("")
    : '<li class="empty-summary">Select a part to build your exam.</li>';
  const total = parts.reduce((sum, part) => sum + settings[part.id].count, 0);
  $("#summary-total").textContent = total;
  $("#start-exam").disabled = starting || total === 0;
  const toggle = $("#toggle-parts");
  toggle.disabled = false;
  toggle.textContent = activeParts().length === catalog[mode].parts.length ? "Clear all" : "Select all";
}

$("#toggle-parts").addEventListener("click", () => {
  const enable = activeParts().length !== catalog[mode].parts.length;
  catalog[mode].parts.forEach(({ id }) => { settings[id].enabled = enable; });
  renderParts();
});

$("#start-exam").addEventListener("click", async () => {
  if (starting) return;
  showError("#setup-error");
  starting = true;
  $("#question-set").disabled = true;
  $("#start-exam span").textContent = "Building exam…";
  renderSummary();
  try {
    const counts = Object.fromEntries(activeParts().map(({ id }) => [id, settings[id].count]));
    exam = await request("/api/draw", { bankId, mode, counts });
    exam.bankId = bankId;
    showError("#exam-error");
    responses = {};
    result = null;
    current = 0;
    let nextNumber = 1;
    for (const entry of exam.entries) {
      entry.first = nextNumber;
      entry.last = nextNumber + entry.items.length - 1;
      nextNumber = entry.last + 1;
    }
    exam.total = nextNumber - 1;
    setQuestionListOpen(false);
    renderExamHeading();
    renderQuestion();
    showPractice("exam");
  } catch (error) {
    showError("#setup-error", error.message);
    $("#setup-error").scrollIntoView({ block: "center" });
  } finally {
    starting = false;
    $("#question-set").disabled = false;
    $("#start-exam span").textContent = "Start mock exam";
    renderSummary();
  }
});

function selection() {
  return { bankId: exam.bankId, entries: exam.entries.map(({ id, items }) => ({ id, items })) };
}

$("#pdf-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const button = event.currentTarget.querySelector('button[type="submit"]');
  const label = button.lastChild;
  const previousLabel = label.textContent;
  button.disabled = true;
  label.textContent = " Building PDF…";
  showError("#pdf-error");
  try {
    await window.tocflPages.openPdf(exam, catalogs[exam.bankId]);
  } catch (error) {
    showError("#pdf-error", error.message);
  } finally {
    label.textContent = previousLabel;
    button.disabled = false;
  }
});

function renderExamHeading() {
  const skill = catalog[exam.mode].title;
  const parts = new Set(exam.entries.map(({ part }) => part)).size;
  $("#exam-title").textContent = `${skill} mock exam`;
  $("#exam-subtitle").textContent = `${bankNames[exam.bankId]} · ${exam.total} ${exam.total === 1 ? "question" : "questions"} · ${parts} ${parts === 1 ? "part" : "parts"}`;
  $("#results").hidden = !result;
  if (result) {
    const unanswered = result.total - result.answered;
    $("#result-details").textContent = unanswered
      ? `${result.correct} correct out of ${result.total} · ${unanswered} unanswered`
      : `${result.correct} correct out of ${result.total}`;
    $("#result-score").textContent = `${Math.round(100 * result.correct / result.total)}%`;
  }
}

function rangeLabel(entry) {
  return entry.first === entry.last ? String(entry.first) : `${entry.first}–${entry.last}`;
}

function answerKey(entry, index) {
  return `${entry.id}:${index}`;
}

function loadQuestionAudio(panel, url) {
  const audio = panel.querySelector("audio");
  const error = panel.querySelector('[role="alert"]');
  audio.pause();
  error.hidden = true;
  audio.onerror = () => { error.hidden = panel.hidden; };
  panel.hidden = !url;
  if (url) {
    audio.src = url;
  } else if (audio.hasAttribute("src")) {
    audio.removeAttribute("src");
    audio.load();
  }
}

function showTranscript(container, entry) {
  container.replaceChildren();
  if (!entry.audio) return;
  const transcript = $("#transcript-template").content.firstElementChild.cloneNode(true);
  const note = transcript.querySelector(".transcript-note");
  const text = transcript.querySelector(".transcript-text");
  const image = transcript.querySelector(".transcript-image");
  note.textContent = entry.transcriptKind === "automatic"
    ? "Automatic transcript. Check the audio for exact wording."
    : entry.transcript || entry.transcriptImage ? "Official listening script" : "A transcript is unavailable for this recording.";
  if (entry.transcript) {
    text.textContent = entry.transcript;
    text.hidden = false;
  } else if (entry.transcriptImage) {
    image.src = entry.transcriptImage;
    image.hidden = false;
  }
  container.append(transcript);
}

function loadQuestionImage(panel, entry, alt) {
  const image = panel.querySelector("img");
  const status = panel.querySelector('[role="status"]');
  const enlarge = panel.querySelector(".media-enlarge");
  panel.setAttribute("aria-busy", "true");
  image.hidden = true;
  enlarge.hidden = true;
  status.hidden = false;
  status.textContent = "Loading question…";
  image.alt = alt;
  image.onload = () => {
    if (entry.numberBox) {
      const [, top, right, bottom] = entry.numberBox;
      const width = right * 100 / image.naturalWidth;
      const topEdge = top * 100 / image.naturalHeight;
      const bottomEdge = bottom * 100 / image.naturalHeight;
      image.style.clipPath = `polygon(0 0, 100% 0, 100% 100%, 0 100%, 0 ${bottomEdge}%, ${width}% ${bottomEdge}%, ${width}% ${topEdge}%, 0 ${topEdge}%)`;
    } else {
      image.style.clipPath = "";
    }
    image.hidden = false;
    enlarge.hidden = false;
    status.hidden = true;
    panel.setAttribute("aria-busy", "false");
    image.style.setProperty("--image-width", `${Math.round(image.naturalWidth * 0.57)}px`);
  };
  image.onerror = () => {
    status.textContent = "Question sheet could not load. Try again.";
    panel.setAttribute("aria-busy", "false");
  };
  image.src = entry.image;
}

function setImageZoom(zoomed) {
  const viewport = $("#image-scroll");
  viewport.classList.toggle("zoomed", zoomed);
  viewport.scrollTo(0, 0);
  $("#zoom-image").textContent = zoomed ? "Fit image" : "Zoom in";
}

$(".page").addEventListener("click", (event) => {
  const button = event.target.closest(".media-enlarge");
  if (!button) return;
  const source = button.closest(".question-media").querySelector("img");
  const image = $("#enlarged-image");
  image.src = source.currentSrc;
  image.alt = source.alt;
  image.style.clipPath = source.style.clipPath;
  image.style.setProperty("--fit-width", `${source.naturalWidth}px`);
  image.style.setProperty("--zoom-width", `${Math.max(source.naturalWidth, 2 * source.clientWidth, 640)}px`);
  $("#image-dialog").showModal();
  setImageZoom(false);
});

$("#zoom-image").addEventListener("click", () => {
  setImageZoom(!$("#image-scroll").classList.contains("zoomed"));
});

function renderQuestion() {
  const entry = exam.entries[current];
  const part = catalog[exam.mode].parts.find(({ id }) => id === entry.part);
  const grouped = entry.grouped;
  const [, code] = entry.id.split("-");
  $("#question-part").textContent = part.title;
  $("#question-label").textContent = `${entry.first === entry.last ? "Question" : "Questions"} ${rangeLabel(entry)}`;
  $("#question-code").textContent = code;
  $("#question-step").textContent = `of ${exam.total}`;
  $("#previous-question").disabled = current === 0;
  $("#next-question").disabled = Boolean(result) && current === exam.entries.length - 1;
  $("#next-label").textContent = current < exam.entries.length - 1 || result ? "Next" : "Review & finish";

  loadQuestionAudio($("#audio-panel"), entry.audio);
  showTranscript($("#exam-transcript"), entry);
  const selectedItems = $("#exam-items");
  selectedItems.hidden = !entry.fullSheet;
  selectedItems.textContent = entry.fullSheet ? `Answer only ${entry.items.length === 1 ? "blank" : "blanks"} ${entry.items.map((item) => item + 1).join(", ")}.` : "";
  const alt = entry.questionText || `${part.title} question sheet`;
  loadQuestionImage($("#media-panel"), entry, alt);

  $("#answers").innerHTML = entry.items.map((index, offset) => {
    const key = answerKey(entry, index);
    const chosen = responses[key];
    const correct = result?.answers[key];
    const choices = Array.from(entry.choices, (letter) => {
      const classification = correct === letter ? " correct" : correct && chosen === letter ? " incorrect" : "";
      return `
        <label class="answer-choice${classification}">
          <input type="radio" value="${letter}" name="${key}" ${chosen === letter ? "checked" : ""} ${result ? "disabled" : ""}>
          <span>${letter}</span>
        </label>`;
    }).join("");
    const label = grouped ? `Question ${entry.first + offset} · Blank ${index + 1}` : "Your answer";
    const feedback = correct ? `<p class="answer-feedback">Correct answer <strong>${correct}</strong>${chosen ? ` · You chose ${chosen}` : " · Unanswered"}</p>` : "";
    return `<fieldset><legend>${label}</legend><div class="answer-choices">${choices}</div>${feedback}</fieldset>`;
  }).join("");

  renderNavigator();
}

function renderNavigator() {
  const answered = Object.keys(responses).length;
  $("#exam-progress").textContent = `${answered} of ${exam.total} answered`;
  $("#progress-bar").max = exam.total;
  $("#progress-bar").value = answered;
  $("#question-nav").innerHTML = catalog[exam.mode].parts.map((part) => {
    const numbers = exam.entries.flatMap((entry, index) => {
      if (entry.part !== part.id) return [];
      const isAnswered = entry.items.every((item) => responses[answerKey(entry, item)]);
      const isCorrect = result && entry.items.every((item) => responses[answerKey(entry, item)] === result.answers[answerKey(entry, item)]);
      const state = result ? (isCorrect ? "perfect" : "missed") : (isAnswered ? "answered" : "");
      const description = result ? (isCorrect ? ", correct" : ", needs review") : (isAnswered ? ", answered" : "");
      return `<button type="button" data-entry="${index}" class="${state}" aria-label="Question ${rangeLabel(entry)}${description}" ${index === current ? 'aria-current="step"' : ""}>${rangeLabel(entry)}</button>`;
    });
    return numbers.length ? `<div class="nav-part"><h3>${part.title}</h3><div class="nav-numbers">${numbers.join("")}</div></div>` : "";
  }).join("");
  $("#submit-exam").hidden = Boolean(result);
}

function setQuestionListOpen(open) {
  $("#toggle-question-nav").setAttribute("aria-expanded", String(open));
  $(".navigator").classList.toggle("navigator-open", open);
}

$("#toggle-question-nav").addEventListener("click", (event) => {
  setQuestionListOpen(event.currentTarget.getAttribute("aria-expanded") === "false");
});

function goTo(index) {
  if (index < 0 || index >= exam.entries.length) return;
  current = index;
  renderQuestion();
  if (compactExam.matches) setQuestionListOpen(false);
  $("#question-title").focus({ preventScroll: true });
  $("#exam .question-panel").scrollIntoView({ block: compactExam.matches ? "start" : "nearest" });
}

$("#answers").addEventListener("change", (event) => {
  if (result || event.target.type !== "radio") return;
  responses[event.target.name] = event.target.value;
  renderNavigator();
});

$("#question-nav").addEventListener("click", (event) => {
  const button = event.target.closest("[data-entry]");
  if (button) goTo(Number(button.dataset.entry));
});

$("#previous-question").addEventListener("click", () => goTo(current - 1));
$("#next-question").addEventListener("click", () => {
  if (current < exam.entries.length - 1) goTo(current + 1);
  else if (!result) finishExam();
});
$("#submit-exam").addEventListener("click", finishExam);
function returnToSetup() {
  $("#question-audio").pause();
  showPractice("setup");
}

$("#back-setup").addEventListener("click", returnToSetup);
$("#new-test").addEventListener("click", returnToSetup);

function renderLookupResult(entry) {
  const card = $("#lookup-card").content.firstElementChild.cloneNode(true);
  card.querySelector(".question-part").textContent = `${bankNames[entry.bankId]} · ${entry.skill} · ${entry.partTitle}`;
  card.querySelector(".lookup-result-code").textContent = entry.code;
  const multiple = entry.answers.length > 1;
  card.querySelector(".lookup-answer-panel h3").textContent = multiple ? "Correct answers" : "Correct answer";
  const answers = card.querySelector(".lookup-answer-list");
  entry.answers.forEach((answer, index) => {
    const item = document.createElement("li");
    const letter = document.createElement("strong");
    letter.textContent = answer;
    if (multiple) item.append(`Blank ${index + 1} `);
    item.append(letter);
    answers.append(item);
  });

  $("#lookup-results").append(card);
  renderIcons(card);
  loadQuestionAudio(card.querySelector(".audio-panel"), entry.audio);
  showTranscript(card.querySelector(".lookup-transcript"), entry);
  loadQuestionImage(card.querySelector(".question-media"), entry, entry.questionText || `${entry.partTitle} question sheet ${entry.code}`);
}

$("#lookup-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const lookup = ++lookupRequest;
  const results = $("#lookup-results");
  results.querySelectorAll("audio").forEach((audio) => audio.pause());
  results.replaceChildren();
  const status = $("#lookup-status");
  status.hidden = false;
  status.classList.remove("lookup-error");
  status.textContent = "Looking up question…";
  try {
    const code = $("#lookup-query").value.trim();
    const { matches, total } = await request("/api/lookup", { query: code, bankId: $("#lookup-set").value });
    if (lookup !== lookupRequest) return;
    matches.forEach(renderLookupResult);
    status.textContent = total > matches.length ? `Showing ${matches.length} of ${total} matches. Add a few more words to narrow your search.`
      : total === 1 ? "1 matching question." : `${total} matching questions.`;
  } catch (error) {
    if (lookup !== lookupRequest) return;
    status.textContent = error.message;
    status.classList.add("lookup-error");
  }
});

function finishExam() {
  if (grading) return;
  const remaining = exam.total - Object.keys(responses).length;
  $("#finish-message").textContent = remaining
    ? `You have ${remaining} unanswered ${remaining === 1 ? "question" : "questions"}. Submit when you’re ready to see your score.`
    : "Submit your answers to see your score.";
  const dialog = $("#finish-dialog");
  dialog.returnValue = "";
  dialog.showModal();
}

$("#finish-dialog").addEventListener("close", async (event) => {
  if (event.target.returnValue !== "submit" || grading) return;
  const submittedExam = exam;
  grading = true;
  showError("#exam-error");
  $("#submit-exam").disabled = true;
  try {
    const score = await request("/api/grade", { ...selection(), responses });
    if (exam !== submittedExam) return;
    result = score;
    current = 0;
    setQuestionListOpen(false);
    renderExamHeading();
    renderQuestion();
    if (!$("#exam").hidden) {
      $("#exam-title").focus();
      window.scrollTo(0, 0);
    }
  } catch (error) {
    showError("#exam-error", error.message);
  } finally {
    grading = false;
    $("#submit-exam").disabled = false;
  }
});

async function initialize() {
  try {
    $("#question-set").disabled = true;
    await Promise.all(Object.keys(bankNames).map(async (id) => {
      catalogs[id] = await request("/api/catalog", { bankId: id });
      bankSettings[id] = {};
      for (const skill of Object.values(catalogs[id])) {
        for (const part of skill.parts) {
          bankSettings[id][part.id] = { enabled: true, count: Math.min(5, part.available) };
        }
      }
    }));
    $("#question-set").disabled = false;
    selectBank();
  } catch (error) {
    $("#parts .loading").textContent = "The question bank could not load. Reload the page to try again.";
    showError("#setup-error", error.message);
  }
}

renderView();
initialize();
