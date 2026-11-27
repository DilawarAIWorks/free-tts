/* FreeTTS Local Studio — Frontend Controller */

const state = {
  voices: [],
  selectedVoiceId: "kokoro:am_adam",
  voice2Id: "kokoro:af_heart",
  favorites: new Set(JSON.parse(localStorage.getItem("freetts_favs") || '["kokoro:am_adam","edge:adam_studio_hd"]')),
  engineFilter: "all",
  favOnly: false,
  outputFormat: "mp3",
  history: [],
  currentHistoryId: null,
  pronunciation: {},
  isGenerating: false,
  playbackRates: [1, 1.25, 1.5, 0.85],
  playbackRateIdx: 0,
};

const $ = (sel) => document.querySelector(sel);
const $$ = (sel) => Array.from(document.querySelectorAll(sel));

const el = {
  scriptInput: $("#scriptInput"),
  charCount: $("#charCount"),
  wordCount: $("#wordCount"),
  estDuration: $("#estDuration"),
  rateSlider: $("#rateSlider"),
  pitchSlider: $("#pitchSlider"),
  volumeSlider: $("#volumeSlider"),
  rateVal: $("#rateVal"),
  pitchVal: $("#pitchVal"),
  volumeVal: $("#volumeVal"),
  studioPolishToggle: $("#studioPolishToggle"),
  rememberSettingsToggle: $("#rememberSettingsToggle"),
  twoSpeakersToggle: $("#twoSpeakersToggle"),
  speaker2Bar: $("#speaker2Bar"),
  spk1Label: $("#spk1Label"),
  voice2Select: $("#voice2Select"),
  generateBtn: $("#generateBtn"),
  generateBtnText: $("#generateBtnText"),
  progressPanel: $("#progressPanel"),
  progressMessage: $("#progressMessage"),
  progressPct: $("#progressPct"),
  progressFill: $("#progressFill"),
  voiceGrid: $("#voiceGrid"),
  voiceCountBadge: $("#voiceCountBadge"),
  voiceSearchInput: $("#voiceSearchInput"),
  langFilter: $("#langFilter"),
  countryFilter: $("#countryFilter"),
  genderFilter: $("#genderFilter"),
  favFilterBtn: $("#favFilterBtn"),
  loadMoreVoicesBtn: $("#loadMoreVoicesBtn"),
  activeVoiceName: $("#activeVoiceName"),
  activeVoiceEngine: $("#activeVoiceEngine"),
  engineStatusText: $("#engineStatusText"),
  historyList: $("#historyList"),
  historyCountBadge: $("#historyCountBadge"),
  studioPlayer: $("#studioPlayer"),
  playerTitle: $("#playerTitle"),
  playerSub: $("#playerSub"),
  playerPlayBtn: $("#playerPlayBtn"),
  playerSeek: $("#playerSeek"),
  playerTime: $("#playerTime"),
  playerSpeedBtn: $("#playerSpeedBtn"),
  playerDownloadLink: $("#playerDownloadLink"),
  eqBars: $("#eqBars"),
  mainAudio: $("#mainAudio"),
  previewAudio: $("#previewAudio"),
  pronModal: $("#pronunciationModal"),
  pronList: $("#pronList"),
  pronTermInput: $("#pronTermInput"),
  pronSpokenInput: $("#pronSpokenInput"),
  toast: $("#toast"),
};

let toastTimer = null;
function showToast(msg) {
  el.toast.textContent = msg;
  el.toast.classList.remove("hidden");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => el.toast.classList.add("hidden"), 3000);
}

function fmtSec(sec) {
  const num = Number(sec);
  const s = Number.isFinite(num) ? Math.max(0, Math.round(num)) : 0;
  const m = Math.floor(s / 60);
  const r = s % 60;
  return `${m}:${r.toString().padStart(2, "0")}`;
}

function escapeHtml(str) {
  return String(str).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}

/* ---------- Theme & Settings Persistence ---------- */
function applyTheme(theme) {
  document.documentElement.setAttribute("data-theme", theme);
  localStorage.setItem("freetts_theme", theme);
  $("#themeIconSun").classList.toggle("hidden", theme === "light");
  $("#themeIconMoon").classList.toggle("hidden", theme === "dark");
}

function loadSavedSettings() {
  const savedTheme = localStorage.getItem("freetts_theme") || "dark";
  applyTheme(savedTheme);

  const rememberPref = localStorage.getItem("freetts_remember");
  if (rememberPref === "0") {
    el.rememberSettingsToggle.checked = false;
    syncSliderLabels();
    return;
  }

  const raw = localStorage.getItem("freetts_settings");
  if (!raw) return;
  try {
    const s = JSON.parse(raw);
    if (typeof s.rate === "number") el.rateSlider.value = s.rate;
    if (typeof s.pitch === "number") el.pitchSlider.value = s.pitch;
    if (typeof s.volume === "number") el.volumeSlider.value = s.volume;
    if (typeof s.studioPolish === "boolean") el.studioPolishToggle.checked = s.studioPolish;
    if (typeof s.voiceId === "string") state.selectedVoiceId = s.voiceId;
    if (typeof s.format === "string") setOutputFormat(s.format);
  } catch {}
  syncSliderLabels();
}

function persistSettings() {
  if (!el.rememberSettingsToggle.checked) {
    localStorage.setItem("freetts_remember", "0");
    localStorage.removeItem("freetts_settings");
    return;
  }
  localStorage.setItem("freetts_remember", "1");
  localStorage.setItem(
    "freetts_settings",
    JSON.stringify({
      rate: Number(el.rateSlider.value),
      pitch: Number(el.pitchSlider.value),
      volume: Number(el.volumeSlider.value),
      studioPolish: el.studioPolishToggle.checked,
      voiceId: state.selectedVoiceId,
      format: state.outputFormat,
    })
  );
}

function syncSliderLabels() {
  const r = Number(el.rateSlider.value);
  const p = Number(el.pitchSlider.value);
  const v = Number(el.volumeSlider.value);
  el.rateVal.textContent = `${r > 0 ? "+" : ""}${r}%`;
  el.pitchVal.textContent = `${p > 0 ? "+" : ""}${p}`;
  el.volumeVal.textContent = `${v}%`;
  updateMetrics();
}

function setOutputFormat(fmt) {
  state.outputFormat = fmt === "wav" ? "wav" : "mp3";
  $$(".segmented-mini .seg-btn").forEach((b) => b.classList.toggle("active", b.dataset.format === state.outputFormat));
  persistSettings();
}

/* ---------- Live Editor Metrics ---------- */
function updateMetrics() {
  const text = el.scriptInput.value;
  const chars = text.length;
  const words = text.trim() ? text.trim().split(/\s+/).length : 0;
  const rateFactor = 1 + (Number(el.rateSlider.value) / 100) * 0.5;
  const estSec = (words / 150) * 60 / Math.max(0.5, rateFactor);

  el.charCount.textContent = `${chars.toLocaleString()} chars`;
  el.wordCount.textContent = `${words.toLocaleString()} words`;
  el.estDuration.textContent = `~${fmtSec(estSec)}`;
}

/* ---------- Voices Catalog & Rendering ---------- */
async function fetchStatus() {
  const pill = $("#engineStatusPill");
  try {
    const res = await fetch("/api/status");
    const data = await res.json();
    if (!data.ffmpeg_ready) {
      pill.classList.add("warn");
      el.engineStatusText.textContent = "FFmpeg Missing • Install imageio-ffmpeg";
      return;
    }
    pill.classList.remove("warn");
    const localTag = data.kokoro_local_ready ? "Local Kokoro HD Ready" : "Local HD (Auto-Downloads on 1st Run)";
    el.engineStatusText.textContent = `${localTag} • 100% Free`;
  } catch {
    pill.classList.add("warn");
    el.engineStatusText.textContent = "Server Disconnected";
  }
}

async function fetchVoices() {
  const res = await fetch("/api/voices");
  const data = await res.json();
  state.voices = data.voices || [];
  if (!state.voices.some((v) => v.id === state.selectedVoiceId) && state.voices.length) {
    state.selectedVoiceId = state.voices[0].id;
  }
  populateFilterDropdowns();
  populateVoice2Dropdown();
  syncActiveVoiceChip();
  renderVoiceGrid();
}

function populateFilterDropdowns() {
  const langs = [...new Set(state.voices.map((v) => v.language))].sort();
  const countries = [...new Set(state.voices.map((v) => v.country))].sort();

  const curLang = el.langFilter.value;
  el.langFilter.innerHTML = `<option value="all">All Languages (${langs.length})</option>` +
    langs.map((l) => `<option value="${escapeHtml(l)}">${escapeHtml(l)}</option>`).join("");
  if (langs.includes(curLang)) el.langFilter.value = curLang;

  const curCountry = el.countryFilter.value;
  el.countryFilter.innerHTML = `<option value="all">All Countries (${countries.length})</option>` +
    countries.map((c) => `<option value="${escapeHtml(c)}">${escapeHtml(c)}</option>`).join("");
  if (countries.includes(curCountry)) el.countryFilter.value = curCountry;
}

function populateVoice2Dropdown() {
  el.voice2Select.innerHTML = state.voices
    .map((v) => `<option value="${escapeHtml(v.id)}" ${v.id === state.voice2Id ? "selected" : ""}>${escapeHtml(v.name)} (${escapeHtml(v.country)})</option>`)
    .join("");
}

function syncActiveVoiceChip() {
  const v = state.voices.find((x) => x.id === state.selectedVoiceId);
  if (!v) return;
  el.activeVoiceName.textContent = v.name;
  el.activeVoiceEngine.textContent = v.engine === "kokoro" ? "Local HD" : "Edge Neural";
  el.spk1Label.textContent = v.name;
}

function renderVoiceGrid() {
  const q = el.voiceSearchInput.value.trim().toLowerCase();
  const lang = el.langFilter.value;
  const country = el.countryFilter.value;
  const gender = el.genderFilter.value;

  const filtered = state.voices.filter((v) => {
    if (state.engineFilter !== "all" && v.engine !== state.engineFilter) return false;
    if (state.favOnly && !state.favorites.has(v.id)) return false;
    if (lang !== "all" && v.language !== lang) return false;
    if (country !== "all" && v.country !== country) return false;
    if (gender !== "all" && v.gender !== gender) return false;
    if (q) {
      const hay = `${v.name} ${v.language} ${v.country} ${v.gender} ${v.style} ${v.tier} ${v.description}`.toLowerCase();
      if (!hay.includes(q)) return false;
    }
    return true;
  });

  el.voiceCountBadge.textContent = `${filtered.length} voice${filtered.length === 1 ? "" : "s"}`;

  if (!filtered.length) {
    el.voiceGrid.innerHTML = `<div class="empty-state" style="grid-column: 1 / -1;"><p>No matching voices found.</p><span>Try clearing filters or click "Load 300+ Global Voices".</span></div>`;
    return;
  }

  el.voiceGrid.innerHTML = filtered
    .map((v) => {
      const sel = v.id === state.selectedVoiceId ? "selected" : "";
      const isFav = state.favorites.has(v.id);
      const engineBadge = v.engine === "kokoro" ? `<span class="v-badge local">Offline</span>` : `<span class="v-badge">Neural</span>`;
      return `
        <div class="voice-card ${sel}" data-voice-id="${escapeHtml(v.id)}">
          <div class="voice-card-top">
            <div class="voice-name">${escapeHtml(v.name)}</div>
            <div class="voice-card-actions">
              <button class="icon-mini-btn ${isFav ? "fav-active" : ""}" data-action="fav" data-id="${escapeHtml(v.id)}" title="Favorite">★</button>
              <button class="icon-mini-btn" data-action="preview" data-id="${escapeHtml(v.id)}" title="Preview voice">▶</button>
            </div>
          </div>
          <div class="voice-badges">
            <span class="v-badge hd">${escapeHtml(v.tier)}</span>
            ${engineBadge}
            <span class="v-badge">${escapeHtml(v.gender)}</span>
            <span class="v-badge">${escapeHtml(v.country)}</span>
            <span class="v-badge">${escapeHtml(v.style)}</span>
          </div>
          <div class="voice-desc">${escapeHtml(v.description)}</div>
        </div>
      `;
    })
    .join("");
}

let activePreviewBtn = null;
let previewReqSeq = 0;

function resetPreviewButton() {
  if (activePreviewBtn) {
    activePreviewBtn.classList.remove("playing");
    activePreviewBtn.textContent = "▶";
    activePreviewBtn = null;
  }
}

async function previewVoice(voiceId, btnEl) {
  if (activePreviewBtn === btnEl && !el.previewAudio.paused) {
    el.previewAudio.pause();
    resetPreviewButton();
    return;
  }
  el.previewAudio.pause();
  el.mainAudio.pause();
  resetPreviewButton();

  const reqSeq = ++previewReqSeq;
  activePreviewBtn = btnEl;
  btnEl.textContent = "…";
  try {
    const res = await fetch("/api/preview", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ voice_id: voiceId }),
    });
    if (!res.ok) {
      const errJson = await res.json().catch(() => ({}));
      throw new Error(errJson.detail || "Preview failed");
    }
    const data = await res.json();
    if (reqSeq !== previewReqSeq) return;
    el.previewAudio.src = data.url;
    await el.previewAudio.play();
    if (reqSeq !== previewReqSeq) return;
    btnEl.classList.add("playing");
    btnEl.textContent = "■";
    fetchStatus();
  } catch (err) {
    if (reqSeq === previewReqSeq) {
      resetPreviewButton();
      showToast(`Preview error: ${err.message}`);
    }
  }
}

el.previewAudio.addEventListener("ended", resetPreviewButton);
el.previewAudio.addEventListener("pause", () => {
  if (activePreviewBtn && activePreviewBtn.classList.contains("playing")) {
    resetPreviewButton();
  }
});

/* ---------- Generate Long-Form Audio (SSE Streaming) ---------- */
let progressHideTimer = null;

async function generateAudio() {
  const text = el.scriptInput.value.trim();
  if (!text) {
    showToast("Enter or paste your script first.");
    el.scriptInput.focus();
    return;
  }
  if (state.isGenerating) return;

  clearTimeout(progressHideTimer);
  state.isGenerating = true;
  el.generateBtn.disabled = true;
  el.generateBtnText.textContent = "Synthesizing...";
  el.progressPanel.classList.remove("hidden");
  el.progressFill.style.width = "6%";
  el.progressPct.textContent = "6%";
  el.progressMessage.textContent = "Starting neural synthesis...";

  const handleSseChunk = async (chunk) => {
    const line = chunk.trim();
    if (!line.startsWith("data:")) return;
    const ev = JSON.parse(line.slice(5).trim());
    if (ev.stage === "error") {
      throw new Error(ev.message || "Generation failed.");
    }
    if (typeof ev.percent === "number") {
      el.progressFill.style.width = `${ev.percent}%`;
      el.progressPct.textContent = `${ev.percent}%`;
    }
    if (ev.message) {
      el.progressMessage.textContent = ev.message;
    }
    if (ev.stage === "done" && ev.item) {
      await fetchHistory();
      loadIntoPlayer(ev.item, true);
      fetchStatus();
      showToast(`Generated ${fmtSec(ev.item.duration_sec)} audio (${ev.item.chars.toLocaleString()} chars)`);
    }
  };

  try {
    const res = await fetch("/api/generate", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        text,
        voice_id: state.selectedVoiceId,
        output_format: state.outputFormat,
        rate: Number(el.rateSlider.value),
        pitch: Number(el.pitchSlider.value),
        volume: Number(el.volumeSlider.value),
        studio_polish: el.studioPolishToggle.checked,
        two_speakers: el.twoSpeakersToggle.checked,
        voice2_id: el.voice2Select.value || state.voice2Id,
      }),
    });

    if (!res.ok || !res.body) {
      const errJson = await res.json().catch(() => null);
      const detail = Array.isArray(errJson?.detail)
        ? errJson.detail.map((d) => d.msg).join("; ")
        : errJson?.detail;
      throw new Error(detail || `Server error starting generation (HTTP ${res.status}).`);
    }

    const reader = res.body.getReader();
    const decoder = new TextDecoder();
    let buffer = "";

    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      const parts = buffer.split("\n\n");
      buffer = parts.pop() || "";

      for (const chunk of parts) {
        await handleSseChunk(chunk);
      }
    }
    if (buffer.trim()) {
      await handleSseChunk(buffer);
    }
  } catch (err) {
    showToast(`Error: ${err.message}`);
  } finally {
    state.isGenerating = false;
    el.generateBtn.disabled = false;
    el.generateBtnText.textContent = "Generate Audio";
    progressHideTimer = setTimeout(() => el.progressPanel.classList.add("hidden"), 1800);
  }
}

/* ---------- History & Studio Player ---------- */
async function fetchHistory() {
  const res = await fetch("/api/history");
  const data = await res.json();
  state.history = data.items || [];
  el.historyCountBadge.textContent = String(state.history.length);
  renderHistory();
}

function renderHistory() {
  if (!state.history.length) {
    el.studioPlayer.classList.add("hidden");
    el.historyList.innerHTML = `<div class="empty-state"><p>No generated narrations yet.</p><span>Select <strong>Adam HD</strong>, paste any script (5,000+ characters supported), and click <strong>Generate Audio</strong>.</span></div>`;
    return;
  }

  el.historyList.innerHTML = state.history
    .map((item) => {
      const active = item.id === state.currentHistoryId ? "active" : "";
      const kb = Math.max(1, Math.round((item.size_bytes || 0) / 1024));
      return `
        <div class="history-item ${active}" data-id="${escapeHtml(item.id)}">
          <div class="hist-info" data-action="play" data-id="${escapeHtml(item.id)}">
            <div class="hist-title">${escapeHtml(item.title)}</div>
            <div class="hist-meta">${escapeHtml(item.voice_name)} • ${fmtSec(item.duration_sec)} • ${item.chars.toLocaleString()} ch • ${kb} KB</div>
          </div>
          <div class="hist-btns">
            <button class="icon-mini-btn" data-action="play" data-id="${escapeHtml(item.id)}" title="Play">▶</button>
            <a class="icon-mini-btn" href="${escapeHtml(item.url)}" download="${escapeHtml(item.filename)}" title="Download">↓</a>
            <button class="icon-mini-btn" data-action="delete" data-id="${escapeHtml(item.id)}" title="Delete">✕</button>
          </div>
        </div>
      `;
    })
    .join("");
}

function loadIntoPlayer(item, autoPlay = false) {
  state.currentHistoryId = item.id;
  el.studioPlayer.classList.remove("hidden");
  el.playerTitle.textContent = item.title;
  el.playerSub.textContent = `${item.voice_name} • ${item.format.toUpperCase()} • ${item.chars.toLocaleString()} chars`;
  el.playerDownloadLink.href = item.url;
  el.playerDownloadLink.download = item.filename;
  el.playerSeek.value = "0";
  el.playerTime.textContent = `0:00 / ${fmtSec(item.duration_sec)}`;
  el.mainAudio.src = item.url;
  el.mainAudio.playbackRate = state.playbackRates[state.playbackRateIdx];
  renderHistory();
  if (autoPlay) {
    el.previewAudio.pause();
    el.mainAudio.play().catch(() => {});
  }
}

el.playerPlayBtn.addEventListener("click", () => {
  if (!el.mainAudio.src) return;
  if (el.mainAudio.paused) {
    el.previewAudio.pause();
    el.mainAudio.play();
  } else {
    el.mainAudio.pause();
  }
});

el.mainAudio.addEventListener("play", () => {
  el.previewAudio.pause();
  el.playerPlayBtn.textContent = "❚❚";
  el.eqBars.classList.add("active");
});

el.mainAudio.addEventListener("loadedmetadata", () => {
  const dur = el.mainAudio.duration || 0;
  el.playerTime.textContent = `${fmtSec(el.mainAudio.currentTime || 0)} / ${fmtSec(dur)}`;
});

el.mainAudio.addEventListener("pause", () => {
  el.playerPlayBtn.textContent = "▶";
  el.eqBars.classList.remove("active");
});

el.mainAudio.addEventListener("ended", () => {
  el.playerPlayBtn.textContent = "▶";
  el.eqBars.classList.remove("active");
});

el.mainAudio.addEventListener("timeupdate", () => {
  const cur = el.mainAudio.currentTime || 0;
  const dur = el.mainAudio.duration || 0;
  el.playerTime.textContent = `${fmtSec(cur)} / ${fmtSec(dur)}`;
  if (dur > 0) el.playerSeek.value = String((cur / dur) * 100);
});

el.playerSeek.addEventListener("input", () => {
  const dur = el.mainAudio.duration || 0;
  if (dur > 0) el.mainAudio.currentTime = (Number(el.playerSeek.value) / 100) * dur;
});

el.playerSpeedBtn.addEventListener("click", () => {
  state.playbackRateIdx = (state.playbackRateIdx + 1) % state.playbackRates.length;
  const r = state.playbackRates[state.playbackRateIdx];
  el.mainAudio.playbackRate = r;
  el.playerSpeedBtn.textContent = `${r}x`;
});

/* ---------- Pronunciation Dictionary Modal ---------- */
async function fetchPronunciation() {
  const res = await fetch("/api/pronunciation");
  const data = await res.json();
  state.pronunciation = data.entries || {};
  renderPronList();
}

function renderPronList() {
  const entries = Object.entries(state.pronunciation);
  if (!entries.length) {
    el.pronList.innerHTML = `<div class="empty-state" style="padding:18px;">No custom rules yet. Add difficult historical names or acronyms above.</div>`;
    return;
  }
  el.pronList.innerHTML = entries
    .map(
      ([term, spoken]) => `
      <div class="pron-row">
        <div><strong>${escapeHtml(term)}</strong> <span class="arrow-sep">→</span> <span class="mono">${escapeHtml(spoken)}</span></div>
        <button class="icon-mini-btn" data-remove-term="${escapeHtml(term)}" title="Remove">✕</button>
      </div>`
    )
    .join("");
}

function openPronModal() {
  el.pronModal.classList.remove("hidden");
  renderPronList();
}

/* ---------- Event Listeners ---------- */
el.scriptInput.addEventListener("input", updateMetrics);
[el.rateSlider, el.pitchSlider, el.volumeSlider].forEach((s) => {
  s.addEventListener("input", () => {
    syncSliderLabels();
    persistSettings();
  });
});

el.studioPolishToggle.addEventListener("change", persistSettings);
el.rememberSettingsToggle.addEventListener("change", persistSettings);

$$(".segmented-mini .seg-btn").forEach((b) =>
  b.addEventListener("click", () => setOutputFormat(b.dataset.format))
);

$$(".chip-btn").forEach((btn) => {
  btn.addEventListener("click", () => {
    const token = btn.dataset.pause;
    const ta = el.scriptInput;
    const start = ta.selectionStart ?? ta.value.length;
    const end = ta.selectionEnd ?? ta.value.length;
    const before = ta.value.slice(0, start);
    const after = ta.value.slice(end);
    const spacerL = before && !before.endsWith(" ") && !before.endsWith("\n") ? " " : "";
    const spacerR = after && !after.startsWith(" ") && !after.startsWith("\n") ? " " : "";
    ta.value = `${before}${spacerL}${token}${spacerR}${after}`;
    const caret = start + spacerL.length + token.length + spacerR.length;
    ta.focus();
    ta.setSelectionRange(caret, caret);
    updateMetrics();
  });
});

$("#clearTextBtn").addEventListener("click", () => {
  el.scriptInput.value = "";
  updateMetrics();
});

$("#resetEffectsBtn").addEventListener("click", () => {
  el.rateSlider.value = 0;
  el.pitchSlider.value = 0;
  el.volumeSlider.value = 100;
  el.studioPolishToggle.checked = true;
  syncSliderLabels();
  persistSettings();
  showToast("Voice effects reset to default");
});

el.twoSpeakersToggle.addEventListener("change", () => {
  el.speaker2Bar.classList.toggle("hidden", !el.twoSpeakersToggle.checked);
});

el.voice2Select.addEventListener("change", () => {
  state.voice2Id = el.voice2Select.value;
});

$("#fileImportInput").addEventListener("change", async (e) => {
  const file = e.target.files?.[0];
  if (!file) return;
  const fd = new FormData();
  fd.append("file", file);
  try {
    const res = await fetch("/api/import-file", { method: "POST", body: fd });
    if (!res.ok) throw new Error((await res.json()).detail || "Import failed");
    const data = await res.json();
    el.scriptInput.value = data.text;
    updateMetrics();
    showToast(`Imported ${data.filename} (${data.chars.toLocaleString()} chars)`);
  } catch (err) {
    showToast(`Import error: ${err.message}`);
  } finally {
    e.target.value = "";
  }
});

el.generateBtn.addEventListener("click", generateAudio);

// Voice Grid interaction (select / favorite / preview)
el.voiceGrid.addEventListener("click", (e) => {
  const actionBtn = e.target.closest("[data-action]");
  if (actionBtn) {
    e.stopPropagation();
    const id = actionBtn.dataset.id;
    if (actionBtn.dataset.action === "fav") {
      if (state.favorites.has(id)) state.favorites.delete(id);
      else state.favorites.add(id);
      localStorage.setItem("freetts_favs", JSON.stringify([...state.favorites]));
      renderVoiceGrid();
    } else if (actionBtn.dataset.action === "preview") {
      previewVoice(id, actionBtn);
    }
    return;
  }
  const card = e.target.closest(".voice-card");
  if (card) {
    state.selectedVoiceId = card.dataset.voiceId;
    syncActiveVoiceChip();
    persistSettings();
    renderVoiceGrid();
  }
});

$$(".segmented-engine .seg-btn").forEach((b) => {
  b.addEventListener("click", () => {
    state.engineFilter = b.dataset.engine;
    $$(".segmented-engine .seg-btn").forEach((x) => x.classList.toggle("active", x === b));
    renderVoiceGrid();
  });
});

el.favFilterBtn.addEventListener("click", () => {
  state.favOnly = !state.favOnly;
  el.favFilterBtn.classList.toggle("active", state.favOnly);
  renderVoiceGrid();
});

[el.voiceSearchInput, el.langFilter, el.countryFilter, el.genderFilter].forEach((c) => {
  c.addEventListener("input", renderVoiceGrid);
  c.addEventListener("change", renderVoiceGrid);
});

el.loadMoreVoicesBtn.addEventListener("click", async () => {
  el.loadMoreVoicesBtn.disabled = true;
  el.loadMoreVoicesBtn.textContent = "Loading...";
  try {
    const res = await fetch("/api/voices/load-more", { method: "POST" });
    const data = await res.json();
    state.voices = data.voices || state.voices;
    populateFilterDropdowns();
    populateVoice2Dropdown();
    renderVoiceGrid();
    el.loadMoreVoicesBtn.textContent = `${state.voices.length} Voices Loaded`;
    showToast(`Expanded catalog to ${state.voices.length} free neural voices`);
  } catch {
    el.loadMoreVoicesBtn.disabled = false;
    el.loadMoreVoicesBtn.textContent = "Load 300+ Global Voices";
    showToast("Could not fetch extended Edge list (offline mode active).");
  }
});

// History list clicks
el.historyList.addEventListener("click", async (e) => {
  const act = e.target.closest("[data-action]");
  if (!act) return;
  const id = act.dataset.id;
  if (act.dataset.action === "play") {
    const item = state.history.find((h) => h.id === id);
    if (item) loadIntoPlayer(item, true);
  } else if (act.dataset.action === "delete") {
    await fetch(`/api/history/${encodeURIComponent(id)}`, { method: "DELETE" });
    if (state.currentHistoryId === id) {
      el.mainAudio.pause();
      state.currentHistoryId = null;
    }
    await fetchHistory();
    showToast("Deleted audio clip");
  }
});

$("#downloadAllBtn").addEventListener("click", () => {
  if (!state.history.length) {
    showToast("No generated audios to download.");
    return;
  }
  window.location.href = "/api/download-all";
});

$("#clearHistoryBtn").addEventListener("click", async () => {
  if (!state.history.length) return;
  await fetch("/api/history", { method: "DELETE" });
  el.mainAudio.pause();
  state.currentHistoryId = null;
  await fetchHistory();
  showToast("History cleared");
});

// Pronunciation modal handlers
$("#openPronunciationBtn").addEventListener("click", openPronModal);
$("#pronunciationTopBtn").addEventListener("click", openPronModal);
$("#closePronModalBtn").addEventListener("click", () => el.pronModal.classList.add("hidden"));
el.pronModal.addEventListener("click", (e) => {
  if (e.target === el.pronModal) el.pronModal.classList.add("hidden");
});

$("#addPronBtn").addEventListener("click", () => {
  const term = el.pronTermInput.value.trim();
  const spoken = el.pronSpokenInput.value.trim();
  if (!term || !spoken) return;
  state.pronunciation[term] = spoken;
  el.pronTermInput.value = "";
  el.pronSpokenInput.value = "";
  renderPronList();
});

el.pronList.addEventListener("click", (e) => {
  const btn = e.target.closest("[data-remove-term]");
  if (!btn) return;
  delete state.pronunciation[btn.dataset.removeTerm];
  renderPronList();
});

$("#savePronBtn").addEventListener("click", async () => {
  await fetch("/api/pronunciation", {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ entries: state.pronunciation }),
  });
  el.pronModal.classList.add("hidden");
  showToast("Pronunciation dictionary saved");
});

// Theme & Rail scroll
$("#themeToggleBtn").addEventListener("click", () => {
  const cur = document.documentElement.getAttribute("data-theme") || "dark";
  applyTheme(cur === "dark" ? "light" : "dark");
});

$$(".rail-btn[data-scroll]").forEach((btn) => {
  btn.addEventListener("click", () => {
    $$(".rail-btn[data-scroll]").forEach((b) => b.classList.remove("active"));
    btn.classList.add("active");
    const target = $(btn.dataset.scroll);
    if (target) target.scrollIntoView({ behavior: "smooth", block: "start" });
  });
});

// Init
(async function init() {
  loadSavedSettings();
  updateMetrics();
  await Promise.all([fetchStatus(), fetchVoices(), fetchHistory(), fetchPronunciation()]);
})();
