const PER_PAGE = 6;

const state = {
  page: 1,
  pages: 1,
  query: "",
  recording: false,
  connected: false,
  editingId: null,
  audio: null,
};

const el = {
  recordBtn: document.getElementById("record-btn"),
  status: document.getElementById("status"),
  transcript: document.getElementById("live-transcript"),
  liveTitle: document.getElementById("live-title-input"),
  liveLanguage: document.getElementById("live-language"),
  list: document.getElementById("list"),
  search: document.getElementById("search"),
  prev: document.getElementById("prev-btn"),
  next: document.getElementById("next-btn"),
  pageInfo: document.getElementById("page-info"),
  newBtn: document.getElementById("new-btn"),
  dialog: document.getElementById("editor"),
  form: document.getElementById("editor-form"),
  dialogTitle: document.getElementById("editor-title"),
  editTitle: document.getElementById("edit-title"),
  editLanguage: document.getElementById("edit-language"),
  editContent: document.getElementById("edit-content"),
  editError: document.getElementById("editor-error"),
  cancel: document.getElementById("editor-cancel"),
};

const socket = io();

let sentChunks = 0;
let stopTimer = null;
let statusTimer = null;

function transportName() {
  const engine = socket.io.engine;
  return engine && engine.transport ? engine.transport.name : "none";
}

socket.onAny((event) => {
  console.log("server event:", event);
});

socket.on("connect_error", (error) => {
  setStatus(`Connection error: ${error.message}`, true);
});

function setStatus(message, isError = false) {
  el.status.textContent = message;
  el.status.classList.toggle("error", isError);
}

async function api(path, options = {}) {
  const response = await fetch(path, {
    headers: { "Content-Type": "application/json" },
    ...options,
  });
  if (response.status === 204) {
    return null;
  }
  const body = await response.json().catch(() => ({}));
  if (!response.ok) {
    throw new Error(body.error || "Request failed");
  }
  return body;
}

function formatDate(iso) {
  return new Date(iso).toLocaleString(undefined, {
    day: "numeric",
    month: "short",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

function formatDuration(seconds) {
  const total = Math.round(seconds || 0);
  const minutes = Math.floor(total / 60);
  const rest = String(total % 60).padStart(2, "0");
  return `${minutes}:${rest}`;
}

function renderTranscript(committed, partial) {
  el.transcript.replaceChildren();
  if (committed) {
    el.transcript.append(document.createTextNode(committed));
  }
  if (partial) {
    const span = document.createElement("span");
    span.className = "partial";
    span.textContent = (committed ? " " : "") + partial;
    el.transcript.append(span);
  }
  el.transcript.scrollTop = el.transcript.scrollHeight;
}

function renderPlaceholder(message) {
  el.transcript.replaceChildren();
  const span = document.createElement("span");
  span.className = "placeholder";
  span.textContent = message;
  el.transcript.append(span);
}

function buildItem(item) {
  const li = document.createElement("li");
  li.className = "item";

  const top = document.createElement("div");
  top.className = "item-top";

  const title = document.createElement("h3");
  title.className = "item-title";
  title.textContent = item.title;

  const meta = document.createElement("span");
  meta.className = "item-meta";
  const parts = [formatDate(item.created_at), formatDuration(item.duration_seconds)];
  if (item.language) {
    parts.push(item.language);
  }
  meta.textContent = parts.join(" · ");

  top.append(title, meta);

  const text = document.createElement("p");
  text.className = "item-text";
  text.lang = "hi";
  text.textContent = item.content || "No text";

  const actions = document.createElement("div");
  actions.className = "item-actions";

  const edit = document.createElement("button");
  edit.type = "button";
  edit.className = "btn small";
  edit.textContent = "Edit";
  edit.addEventListener("click", () => openEditor(item));

  const copy = document.createElement("button");
  copy.type = "button";
  copy.className = "btn small";
  copy.textContent = "Copy text";
  copy.addEventListener("click", async () => {
    await navigator.clipboard.writeText(item.content);
    copy.textContent = "Copied";
    setTimeout(() => (copy.textContent = "Copy text"), 1500);
  });

  const remove = document.createElement("button");
  remove.type = "button";
  remove.className = "btn small danger";
  remove.textContent = "Delete";
  remove.addEventListener("click", () => removeItem(item));

  actions.append(edit, copy, remove);
  li.append(top, text, actions);
  return li;
}

async function loadList() {
  const params = new URLSearchParams({
    page: state.page,
    per_page: PER_PAGE,
    q: state.query,
  });
  try {
    const data = await api(`/api/transcriptions?${params}`);
    state.page = data.page;
    state.pages = data.pages;
    el.list.replaceChildren();
    if (data.items.length === 0) {
      const empty = document.createElement("li");
      empty.className = "empty";
      empty.textContent = state.query
        ? "No transcriptions match your search."
        : "No transcriptions yet. Record something to see it here.";
      el.list.append(empty);
    } else {
      data.items.forEach((item) => el.list.append(buildItem(item)));
    }
    el.pageInfo.textContent = `Page ${data.page} of ${data.pages} · ${data.total} total`;
    el.prev.disabled = data.page <= 1;
    el.next.disabled = data.page >= data.pages;
  } catch (error) {
    setStatus(error.message, true);
  }
}

function openEditor(item) {
  state.editingId = item ? item.id : null;
  el.dialogTitle.textContent = item ? "Edit transcription" : "Add transcription";
  el.editTitle.value = item ? item.title : "";
  el.editLanguage.value = item && item.language ? item.language : "";
  el.editContent.value = item ? item.content : "";
  el.editError.textContent = "";
  el.dialog.showModal();
  el.editTitle.focus();
}

async function saveEditor(event) {
  event.preventDefault();
  const payload = {
    title: el.editTitle.value,
    language: el.editLanguage.value.trim() || null,
    content: el.editContent.value,
  };
  try {
    if (state.editingId === null) {
      await api("/api/transcriptions", { method: "POST", body: JSON.stringify(payload) });
      state.page = 1;
    } else {
      await api(`/api/transcriptions/${state.editingId}`, {
        method: "PUT",
        body: JSON.stringify(payload),
      });
    }
    el.dialog.close();
    await loadList();
  } catch (error) {
    el.editError.textContent = error.message;
  }
}

async function removeItem(item) {
  if (!window.confirm(`Delete "${item.title}"? This cannot be undone.`)) {
    return;
  }
  try {
    await api(`/api/transcriptions/${item.id}`, { method: "DELETE" });
    await loadList();
  } catch (error) {
    setStatus(error.message, true);
  }
}

async function startRecording() {
  if (!state.connected) {
    setStatus("Not connected to the server", true);
    return;
  }
  let stream;
  try {
    stream = await navigator.mediaDevices.getUserMedia({
      audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true },
    });
  } catch (error) {
    setStatus("Microphone access was blocked. Allow it in your browser and try again.", true);
    return;
  }

  const context = new AudioContext();
  await context.audioWorklet.addModule("/static/js/pcm-worklet.js");
  const source = context.createMediaStreamSource(stream);
  const node = new AudioWorkletNode(context, "pcm-processor");
  sentChunks = 0;
  node.port.onmessage = (event) => {
    sentChunks += 1;
    socket.emit("audio", event.data);
  };
  source.connect(node);
  node.connect(context.destination);

  state.audio = { stream, context, source, node };
  state.recording = true;

  socket.emit("start", {
    language: el.liveLanguage.value,
    title: el.liveTitle.value,
  });

  renderPlaceholder("Listening…");
  el.recordBtn.textContent = "Stop and save";
  el.recordBtn.classList.add("recording");
  el.liveTitle.disabled = true;
  el.liveLanguage.disabled = true;
  setStatus("Recording");
  clearInterval(statusTimer);
  statusTimer = setInterval(() => {
    setStatus(`Recording: ${(sentChunks * 0.2).toFixed(1)} s sent over ${transportName()}`);
  }, 1000);
}

function stopRecording() {
  const audio = state.audio;
  if (!audio) {
    return;
  }
  audio.node.port.onmessage = null;
  audio.source.disconnect();
  audio.node.disconnect();
  audio.stream.getTracks().forEach((track) => track.stop());
  audio.context.close();
  state.audio = null;
  state.recording = false;

  clearInterval(statusTimer);
  socket.emit("stop");
  clearTimeout(stopTimer);
  stopTimer = setTimeout(() => {
    resetControls();
    setStatus(
      `No reply from the server after 40 s (sent ${(sentChunks * 0.2).toFixed(1)} s over ${transportName()}, connected: ${socket.connected})`,
      true
    );
  }, 40000);

  el.recordBtn.disabled = true;
  el.recordBtn.classList.remove("recording");
  el.recordBtn.textContent = "Saving…";
  setStatus("Finishing the transcript");
}

function resetControls() {
  el.recordBtn.disabled = false;
  el.recordBtn.classList.remove("recording");
  el.recordBtn.textContent = "Start recording";
  el.liveTitle.disabled = false;
  el.liveLanguage.disabled = false;
}

socket.on("connect", () => {
  state.connected = true;
  setStatus("Ready");
});

socket.on("disconnect", () => {
  state.connected = false;
  if (state.recording) {
    stopRecording();
    resetControls();
  }
  setStatus("Connection lost. Reconnecting…", true);
});

socket.on("transcript", (data) => {
  if (state.recording) {
    renderTranscript(data.committed, data.partial);
  }
});

socket.on("final", async (data) => {
  clearTimeout(stopTimer);
  resetControls();
  if (data.record) {
    renderTranscript(data.record.content, "");
    el.liveTitle.value = "";
    setStatus(`Saved as "${data.record.title}"`);
    state.page = 1;
    await loadList();
  } else {
    renderPlaceholder("No speech was detected. Try again closer to the microphone.");
    setStatus("Nothing to save");
  }
});

socket.on("failure", (data) => {
  clearTimeout(stopTimer);
  setStatus(data.message, true);
  if (!state.recording) {
    resetControls();
  }
});

el.recordBtn.addEventListener("click", () => {
  if (state.recording) {
    stopRecording();
  } else {
    startRecording();
  }
});

el.newBtn.addEventListener("click", () => openEditor(null));
el.cancel.addEventListener("click", () => el.dialog.close());
el.form.addEventListener("submit", saveEditor);

el.prev.addEventListener("click", () => {
  if (state.page > 1) {
    state.page -= 1;
    loadList();
  }
});

el.next.addEventListener("click", () => {
  if (state.page < state.pages) {
    state.page += 1;
    loadList();
  }
});

let searchTimer = null;
el.search.addEventListener("input", () => {
  clearTimeout(searchTimer);
  searchTimer = setTimeout(() => {
    state.query = el.search.value.trim();
    state.page = 1;
    loadList();
  }, 300);
});

loadList();
