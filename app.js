const state = {
  terms: [],
  filtered: [],
  selectedId: null,
  mode: "all",
  category: "all",
  query: "",
};

const listEl = document.querySelector("#termList");
const searchEl = document.querySelector("#searchInput");
const termCountEl = document.querySelector("#termCount");
const sourceCountEl = document.querySelector("#sourceCount");
const categoryFiltersEl = document.querySelector("#categoryFilters");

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

function stars(score) {
  return "★★★★★".slice(0, score);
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
    listEl.innerHTML = `<div class="empty">没有匹配词条。</div>`;
    return;
  }

  listEl.innerHTML = state.filtered
    .map((term) => {
      const active = term.id === state.selectedId ? " active" : "";
      const expanded = term.id === state.selectedId;
      return `
        <article class="term-item${active}" data-id="${escapeHtml(term.id)}">
          <button class="term-summary" type="button" data-id="${escapeHtml(term.id)}" aria-expanded="${expanded}">
            <span class="term-line">
              <span>
                <span class="term-name">${escapeHtml(term.term)}</span>
                <span class="term-zh">${escapeHtml(term.zh)}</span>
              </span>
              <span class="score">${stars(term.importance)}</span>
            </span>
            <span class="badges">
              <span class="badge">${escapeHtml(categoryLabels[term.category] || term.category)}</span>
              <span class="badge hot">${sourceLabel(term)}</span>
            </span>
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
                    <button class="icon-button" data-speak="${escapeHtml(term.id)}" type="button" title="发音">🔊 发音</button>
                    <a class="link-button" href="${escapeHtml(term.links.wikipedia)}" target="_blank" rel="noreferrer">Wikipedia</a>
                    <a class="link-button" href="${escapeHtml(term.links.baidu)}" target="_blank" rel="noreferrer">百度</a>
                    <a class="link-button" href="${escapeHtml(term.links.bilibili)}" target="_blank" rel="noreferrer">Bilibili</a>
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
    `<button class="chip ${state.category === "all" ? "active" : ""}" data-category="all" type="button">全部分类</button>`,
    ...categories.map((category) => {
      const active = state.category === category ? "active" : "";
      return `<button class="chip ${active}" data-category="${escapeHtml(category)}" type="button">${escapeHtml(categoryLabels[category] || category)}</button>`;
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

function speakTerm(termId) {
  const term = state.terms.find((item) => item.id === termId);
  if (!term || !("speechSynthesis" in window)) return;

  window.speechSynthesis.cancel();
  const utterance = new SpeechSynthesisUtterance(term.pronunciation || term.term);
  utterance.lang = "en-US";
  utterance.rate = 0.82;
  window.speechSynthesis.speak(utterance);
}

function render() {
  applyFilters();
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
  termCountEl.textContent = `${state.terms.length} terms`;

  const embeddedSummary = window.__SOURCE_SUMMARY__;
  try {
    const summary = embeddedSummary || (await fetch("data/source_summary.json").then((res) => res.json()));
    sourceCountEl.textContent = `${summary.academiaFilesScanned} Academia files · ${summary.zoteroPdfNamesScanned} Zotero PDFs`;
  } catch {
    sourceCountEl.textContent = "local corpus";
  }

  searchEl.addEventListener("input", (event) => {
    state.query = event.target.value;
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
    speakTerm(termId);
    render();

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
