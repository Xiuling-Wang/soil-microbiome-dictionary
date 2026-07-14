const state = {
  terms: [],
  filtered: [],
  selectedId: null,
  mode: "all",
  category: "all",
  query: "",
};

const speechState = {
  voices: [],
  runId: 0,
  speakingTermId: null,
};

const listEl = document.querySelector("#termList");
const searchEl = document.querySelector("#searchInput");
const termCountEl = document.querySelector("#termCount");
const sourceCountEl = document.querySelector("#sourceCount");
const categoryFiltersEl = document.querySelector("#categoryFilters");
const clearSearchEl = document.querySelector("#clearSearch");
const visibleCountEl = document.querySelector("#visibleCount");

const categoryLabels = {
  "DNA pools": "DNA 类型",
  Omics: "组学与基因组",
  "Functional annotation": "功能注释",
  "Functional genes": "基因、酶与结构",
  Statistics: "统计",
  Ecology: "生态",
  "Sequencing workflow": "实验与分析流程",
  Databases: "数据库",
  "Soil environment": "土壤环境",
  "Soil chemistry": "土壤化学",
  "Soil physics": "土壤物理",
  "Soil mineralogy": "土壤矿物",
  Taxa: "类群",
  "Functional guilds": "功能类群",
  "Microbial guilds": "微生物类群",
  "Biogeochemical functions": "生物地化",
  "Study system": "研究区与生态系统",
};

const voicePreferences = {
  "en-US": [
    "Samantha",
    "Ava",
    "Zoe",
    "Allison",
    "Google US English",
    "Microsoft Aria",
    "Microsoft Jenny",
    "Karen",
    "Daniel",
  ],
  "zh-CN": [
    "Tingting",
    "Yu-shu",
    "Meijia",
    "Xiaoxiao",
    "Yunxi",
    "Google 普通话",
    "Microsoft Xiaoxiao",
  ],
};

function escapeHtml(value) {
  return String(value)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
}

function totalCount(term) {
  return term.sourceCounts?.total || 0;
}

function importanceLabel(score) {
  return {
    5: "核心",
    4: "常用",
    3: "基础",
    2: "延伸",
    1: "补充",
  }[score] || "词条";
}

function sourceLabel(term) {
  const total = totalCount(term);
  if (total >= 20) return "本地核心";
  if (total >= 5) return "本地高频";
  if (total > 0) return "本地出现";
  return "教材补充";
}

function abbreviationMarkup(term) {
  if (!term.abbreviation) return "";
  const parts = (term.abbreviation.parts || [])
    .map(
      (part) => `
        <div class="abbr-part">
          <strong>${escapeHtml(part.letter)}</strong>
          <span>${escapeHtml(part.word)}</span>
          <em>${escapeHtml(part.meaning)}</em>
        </div>
      `,
    )
    .join("");
  return `
    <div class="abbreviation-card">
      <h3>全称 / 缩写拆解</h3>
      <p><strong>${escapeHtml(term.abbreviation.short)}</strong> = ${escapeHtml(term.abbreviation.fullName)}（${escapeHtml(term.abbreviation.zhFullName)}）</p>
      <div class="abbr-grid">${parts}</div>
    </div>
  `;
}

function applyFilters() {
  const q = state.query.trim().toLowerCase();
  state.filtered = state.terms.filter((term) => {
    const haystack = [
      term.term,
      term.zh,
      term.category,
      term.definition,
      term.plainExplanation,
      ...(term.searchTerms || []),
      term.abbreviation?.short,
      term.abbreviation?.fullName,
      term.abbreviation?.zhFullName,
      ...((term.abbreviation?.parts || []).flatMap((part) => [part.letter, part.word, part.meaning])),
    ]
      .join(" ")
      .toLowerCase();

    if (q && !haystack.includes(q)) return false;
    if (state.mode === "important" && term.importance < 5) return false;
    if (state.mode === "local" && totalCount(term) < 5) return false;
    if (state.category !== "all" && term.category !== state.category) return false;
    return true;
  });

  if (state.selectedId && !state.filtered.some((term) => term.id === state.selectedId)) {
    state.selectedId = null;
  }
}

function renderList() {
  if (!state.filtered.length) {
    listEl.innerHTML = `<div class="empty"><span class="empty-mark" aria-hidden="true">⌕</span><strong>没有匹配词条</strong><span>当前筛选条件下没有结果。</span></div>`;
    return;
  }

  listEl.innerHTML = state.filtered
    .map((term) => {
      const active = term.id === state.selectedId ? " active" : "";
      const expanded = term.id === state.selectedId;
      return `
        <article class="term-item${active}" data-id="${escapeHtml(term.id)}">
          <button class="term-summary" type="button" data-id="${escapeHtml(term.id)}" aria-expanded="${expanded}">
            <span class="card-meta">
              <span class="badges">
                <span class="badge importance importance-${term.importance}">${importanceLabel(term.importance)}</span>
                <span class="badge">${escapeHtml(categoryLabels[term.category] || term.category)}</span>
              </span>
              <span class="source-label">${sourceLabel(term)}</span>
            </span>
            <span class="term-line">
              <span>
                <span class="term-name">${escapeHtml(term.term)}</span>
                <span class="term-zh">${escapeHtml(term.zh)}</span>
              </span>
            </span>
            <span class="expand-cue" aria-hidden="true">${expanded ? "−" : "+"}</span>
          </button>
          ${
            expanded
              ? `
                <div class="term-expanded" aria-live="polite">
                  <section class="lead-explanation">
                    ${abbreviationMarkup(term)}
                    <h3>一句话先懂</h3>
                    <p>${escapeHtml(term.plainExplanation || term.definition)}</p>
                  </section>
                  <div class="term-actions">
                    <button class="icon-button" data-speak="${escapeHtml(term.id)}" type="button" title="朗读英文和中文">
                      <span class="speaker-mark" aria-hidden="true">▶</span>
                      <span class="speech-label">朗读英文 + 中文</span>
                    </button>
                    <a class="link-button" href="${escapeHtml(term.links.wikipedia)}" target="_blank" rel="noreferrer">Wikipedia ↗</a>
                    <a class="link-button" href="${escapeHtml(term.links.baidu)}" target="_blank" rel="noreferrer">百度 ↗</a>
                    <a class="link-button" href="${escapeHtml(term.links.bilibili)}" target="_blank" rel="noreferrer">Bilibili ↗</a>
                  </div>
                </div>
              `
              : ""
          }
        </article>
      `;
    })
    .join("");
}

function renderCategoryFilters() {
  const categories = [...new Set(state.terms.map((term) => term.category))];
  categoryFiltersEl.innerHTML = [
    `<button class="chip ${state.category === "all" ? "active" : ""}" data-category="all" type="button">全部分类 <span>${state.terms.length}</span></button>`,
    ...categories.map((category) => {
      const active = state.category === category ? "active" : "";
      const count = state.terms.filter((term) => term.category === category).length;
      return `<button class="chip ${active}" data-category="${escapeHtml(category)}" type="button">${escapeHtml(categoryLabels[category] || category)} <span>${count}</span></button>`;
    }),
  ].join("");

  categoryFiltersEl.querySelectorAll("[data-category]").forEach((button) => {
    button.addEventListener("click", () => {
      state.category = button.dataset.category;
      render();
    });
  });
}

function speakSelected() {
  speakTerm(state.selectedId);
}

function refreshVoices() {
  if (!("speechSynthesis" in window)) return;
  speechState.voices = window.speechSynthesis.getVoices();
}

function preferredVoice(locale) {
  refreshVoices();
  const language = locale.split("-")[0].toLowerCase();
  const preferredNames = voicePreferences[locale] || [];
  const candidates = speechState.voices.filter((voice) => voice.lang.toLowerCase().startsWith(language));
  if (!candidates.length) return null;

  return candidates
    .map((voice) => {
      const voiceLocale = voice.lang.toLowerCase();
      const name = voice.name.toLowerCase();
      const preferredIndex = preferredNames.findIndex((item) => name.includes(item.toLowerCase()));
      let score = voiceLocale === locale.toLowerCase() ? 100 : 40;
      if (locale === "zh-CN" && (voiceLocale.startsWith("zh-cn") || voiceLocale.startsWith("zh-hans"))) score += 50;
      if (preferredIndex >= 0) score += 90 - preferredIndex;
      if (voice.localService) score += 8;
      if (voice.default) score += 4;
      if (name.includes("compact") || name.includes("novelty")) score -= 30;
      return { voice, score };
    })
    .sort((a, b) => b.score - a.score)[0].voice;
}

function isPrimaryAbbreviation(term) {
  const short = term.abbreviation?.short;
  if (!short) return false;
  const termToken = term.term.replace(/[^a-z0-9]/gi, "").toLowerCase();
  const shortToken = short.replace(/[^a-z0-9]/gi, "").toLowerCase();
  return termToken === shortToken || termToken === `${shortToken}s`;
}

function speechPlanFor(term) {
  const plan = [
    {
      text: term.pronunciation || term.term,
      lang: "en-US",
      rate: 0.9,
    },
  ];

  if (isPrimaryAbbreviation(term) && term.abbreviation.fullName) {
    plan.push({
      text: term.abbreviation.fullName,
      lang: "en-US",
      rate: 0.88,
    });
  }

  const visibleChinese = term.zh || term.abbreviation?.zhFullName;
  const chinese =
    isPrimaryAbbreviation(term) && /^[A-Za-z0-9]/.test(visibleChinese)
      ? term.abbreviation?.zhFullName || visibleChinese
      : visibleChinese;
  if (chinese) {
    plan.push({
      text: chinese,
      lang: "zh-CN",
      rate: 0.92,
    });
  }
  return plan;
}

function utteranceFor(segment) {
  const utterance = new SpeechSynthesisUtterance(segment.text);
  const voice = preferredVoice(segment.lang);
  utterance.lang = voice?.lang || segment.lang;
  utterance.voice = voice;
  utterance.rate = segment.rate;
  utterance.pitch = 1;
  utterance.volume = 1;
  return utterance;
}

function updateSpeechButton(termId, speaking) {
  const button = listEl.querySelector(`[data-speak="${termId}"]`);
  if (!button) return;
  button.classList.toggle("speaking", speaking);
  button.title = speaking ? "正在朗读英文和中文" : "朗读英文和中文";
  const label = button.querySelector(".speech-label");
  if (label) label.textContent = speaking ? "正在朗读…" : "朗读英文 + 中文";
}

function speakTerm(termId) {
  const term = state.terms.find((item) => item.id === termId);
  if (!term || !("speechSynthesis" in window)) return;

  const previousTermId = speechState.speakingTermId;
  const runId = speechState.runId + 1;
  speechState.runId = runId;
  speechState.speakingTermId = termId;
  if (previousTermId) updateSpeechButton(previousTermId, false);
  window.speechSynthesis.cancel();
  const plan = speechPlanFor(term);
  const utterances = plan.map(utteranceFor);
  utterances[0].onstart = () => {
    if (speechState.runId === runId) updateSpeechButton(termId, true);
  };
  const finish = () => {
    if (speechState.runId !== runId) return;
    speechState.speakingTermId = null;
    updateSpeechButton(termId, false);
  };
  const finalUtterance = utterances[utterances.length - 1];
  finalUtterance.onend = finish;
  finalUtterance.onerror = finish;
  utterances.forEach((utterance) => window.speechSynthesis.speak(utterance));
}

function render() {
  applyFilters();
  visibleCountEl.textContent = `${state.filtered.length} 个结果`;
  renderCategoryFilters();
  renderList();
}

function setupModeFilters() {
  document.querySelectorAll("[data-filter]").forEach((button) => {
    button.addEventListener("click", () => {
      document.querySelectorAll("[data-filter]").forEach((item) => item.classList.remove("active"));
      button.classList.add("active");
      state.mode = button.dataset.filter;
      render();
    });
  });
}

async function init() {
  let payload = window.__TERMS_DATA__;
  if (!payload) {
    const response = await fetch("data/terms.json");
    payload = await response.json();
  }
  state.terms = payload.terms || [];
  state.selectedId = null;
  termCountEl.textContent = `${state.terms.length} 个专业词条`;

  const embeddedSummary = window.__SOURCE_SUMMARY__;
  try {
    const summary = embeddedSummary || (await fetch("data/source_summary.json").then((res) => res.json()));
    sourceCountEl.textContent = `${summary.academiaFilesScanned} 份项目文件 · ${summary.zoteroPdfNamesScanned} 篇文献`;
    sourceCountEl.title = `${summary.academiaFilesScanned} 份 Academia 文件 · ${summary.zoteroPdfNamesScanned} 份 Zotero 文献`;
  } catch {
    sourceCountEl.textContent = "本地研究语料";
  }

  if ("speechSynthesis" in window) {
    refreshVoices();
    window.speechSynthesis.addEventListener?.("voiceschanged", refreshVoices);
  }

  searchEl.addEventListener("input", (event) => {
    state.query = event.target.value;
    clearSearchEl.classList.toggle("visible", Boolean(state.query));
    render();
  });

  clearSearchEl.addEventListener("click", () => {
    searchEl.value = "";
    state.query = "";
    clearSearchEl.classList.remove("visible");
    searchEl.focus();
    render();
  });

  listEl.addEventListener("click", (event) => {
    const speakButton = event.target.closest("[data-speak]");
    if (speakButton) {
      speakTerm(speakButton.dataset.speak);
      return;
    }

    if (event.target.closest("a")) return;

    const summary = event.target.closest(".term-summary");
    if (!summary) return;

    const termId = summary.dataset.id;
    state.selectedId = termId;
    render();
    speakTerm(termId);

    requestAnimationFrame(() => {
      const activeItem = listEl.querySelector(`.term-item[data-id="${termId}"]`);
      activeItem?.scrollIntoView({ block: "nearest", behavior: "smooth" });
    });
  });

  setupModeFilters();
  render();
}

init().catch((error) => {
  listEl.innerHTML = `<div class="empty">词典数据加载失败：${escapeHtml(error.message)}</div>`;
});

if ("serviceWorker" in navigator && location.protocol !== "file:") {
  window.addEventListener("load", () => {
    navigator.serviceWorker.register("./service-worker.js").catch(() => {});
  });
}
