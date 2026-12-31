const API_BASE = window.API_BASE || "";

const log = document.getElementById("log");
const askForm = document.getElementById("ask-form");
const input = document.getElementById("input");
const sendButton = document.getElementById("send");
const detailsButton = document.getElementById("details-btn");
const overlay = document.getElementById("overlay");
const gate = document.getElementById("gate");
const gateError = document.getElementById("gate-error");
const gateSubmit = document.getElementById("gate-submit");
const gateCancel = document.getElementById("gate-cancel");

const SPEECH_CHUNK_MAX = 200;
const ECHO_TAIL_MS = 500;
const ECHO_WINDOW_MS = 3000;
const COMMIT_MS = 600;
const MAX_FAILURES = 3;

let sessionId = null;
let detailsSaved = false;

const readAloud = document.getElementById("read-aloud");
const mic = document.getElementById("mic");
const orbWrap = document.getElementById("orb-wrap");
const orb = document.getElementById("orb");
const caption = document.getElementById("caption");
const voiceNote = document.getElementById("voice-note");
const modeChooser = document.getElementById("mode-chooser");
const chooseVoice = document.getElementById("choose-voice");
const chooseText = document.getElementById("choose-text");
const chooseAvatar = document.getElementById("choose-avatar");
const avatarEl = document.getElementById("avatar");
const historyBtn = document.getElementById("history-btn");
const modeBar = document.getElementById("mode-bar");
const modeButtons = document.querySelectorAll("#mode-bar [data-mode]");
const starters = document.getElementById("starters");
let voiceMode = false;
let avatarStarted = false;
let chatStarted = false;
// "avatar", "voice" (Talk) or "text" (Type). Sent with every question.
let currentMode = null;
let stopVoice = null;
let startVoice = null;
// The mic is held (recognizer stopped) while the bot speaks, so its own voice is never transcribed.
let micHeld = false;
let holdMic = () => {};
let releaseMic = () => {};
const SpeechRecognitionAPI = window.SpeechRecognition || window.webkitSpeechRecognition;
const canSpeak = "speechSynthesis" in window;

let voice = null;
let speechToken = 0;
let pendingChunks = 0;
let botSpeaking = false;
let speechEndedAt = 0;

const HISTORY_TURNS = 4;
const HISTORY_CHARS = 400;
const REPEAT_REQUEST = /^(please )?(can you |could you )?(repeat|say)( that| it)?( again)?( please)?$|^(come again|pardon|what did you say|what was that)( please)?$/;
let recentTurns = [];
let lastReply = "";

function wordsOf(text) {
  return text.toLowerCase().replace(/[^a-z0-9 ]/g, " ").split(/\s+/).filter(Boolean);
}

const SPOKEN_FORMS = [
  ["AI/ML and MLOps engineer", "artificial intelligence, machine learning and MLOps engineer"],
  ["AI/ML", "artificial intelligence and machine learning"],
  ["GenAI", "generative AI"],
  ["AWS", "A W S"],
  ["EKS", "E K S"],
  ["NLP", "N L P"],
  ["MySQL", "My S Q L"],
  ["SQL", "S Q L"],
  ["KPIs", "K P Is"],
  ["KPI", "K P I"],
];

function escapeRegExp(text) {
  return text.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
}

function spokenForm(text) {
  return SPOKEN_FORMS.reduce(
    (out, [written, spoken]) => out.replace(new RegExp(`\\b${escapeRegExp(written)}\\b`, "g"), spoken),
    text,
  );
}

function sanitizeForSpeech(text) {
  return spokenForm(text)
    .replace(/https?:\/\/\S+/g, "the link on screen")
    .replace(/[\w.+-]+@[\w-]+(?:\.[A-Za-z]{2,})+/g, (email) => email.replace("@", " at ").replace(/\./g, " dot "))
    .replace(/[*_#`>|]+/g, "")
    .replace(/^\s*[-•]\s+/gm, "")
    .replace(/\s+/g, " ")
    .trim();
}

function splitLongSentence(sentence) {
  const pieces = [];
  let current = "";
  for (const word of sentence.split(" ")) {
    if (current && (current + " " + word).length > SPEECH_CHUNK_MAX) {
      pieces.push(current);
      current = word;
    } else {
      current = current ? current + " " + word : word;
    }
  }
  if (current) pieces.push(current);
  return pieces;
}

function chunkForSpeech(text) {
  const sentences = text.split(/(?<=[.!?])\s+/).flatMap((sentence) =>
    sentence.length > SPEECH_CHUNK_MAX ? splitLongSentence(sentence) : [sentence],
  );
  const chunks = [];
  let current = "";
  for (const sentence of sentences) {
    if (current && (current + " " + sentence).length > SPEECH_CHUNK_MAX) {
      chunks.push(current);
      current = sentence;
    } else {
      current = current ? current + " " + sentence : sentence;
    }
  }
  if (current) chunks.push(current);
  return chunks;
}

// The browser says when speech has really stopped. Timers only estimate, so wait for this before releasing the mic.
// The cap stops a stuck browser queue from holding the mic forever.
const MAX_SPEECH_WAIT_MS = 120000;
function whenBotQuiet(done, waited = 0) {
  if (canSpeak && speechSynthesis.speaking && waited < MAX_SPEECH_WAIT_MS) {
    setTimeout(() => whenBotQuiet(done, waited + 200), 200);
    return;
  }
  done();
}

function speechBudgetMs(chars) {
  return Math.max(3000, chars * 80) + 3000;
}

function estimatedSpeechMs(chunks) {
  return speechBudgetMs(chunks.join(" ").length);
}

const VOICE_PREFERENCE = [
  /Microsoft (Guy|Ryan|Christopher|Eric|Davis).*Natural/i,
  /Microsoft (Andrew|Brian|Brandon|Jason|Tony|Roger|Adam|Steffan|Thomas|Oliver|William|Liam|Connor).*Natural/i,
  /Google UK English Male/i,
  /Daniel/i,
  /Alex/i,
  /Microsoft (David|Mark)/i,
];
const SPEECH_RATE = 0.95;

function pickVoice() {
  const english = speechSynthesis.getVoices().filter((v) => v.lang.startsWith("en"));
  for (const pattern of VOICE_PREFERENCE) {
    const match = english.find((v) => pattern.test(v.name));
    if (match) {
      voice = match;
      return;
    }
  }
  voice = english.find((v) => /Google/i.test(v.name)) || english.find((v) => v.localService) || english[0] || null;
}

// Utterances that have actually started and not yet finished. The avatar's
// mouth follows this set, so it moves with the voice, not with our guess of its length.
const audibleUtterances = new Set();

function newUtterance(chunk) {
  const utterance = new SpeechSynthesisUtterance(chunk);
  if (voice) utterance.voice = voice;
  utterance.rate = SPEECH_RATE;
  utterance.addEventListener("start", () => audibleUtterances.add(utterance));
  const done = () => audibleUtterances.delete(utterance);
  utterance.addEventListener("end", done);
  utterance.addEventListener("error", done);
  return utterance;
}

function isVoiceAudible() {
  return audibleUtterances.size > 0;
}

function stopSpeaking() {
  speechToken++;
  pendingChunks = 0;
  updateOrb();
  if (botSpeaking) speechEndedAt = performance.now();
  botSpeaking = false;
  updateOrb();
  audibleUtterances.clear();
  if (canSpeak) speechSynthesis.cancel();
  releaseMic();
}

function speakText(text) {
  if (!canSpeak || !readAloud.checked) return;
  stopSpeaking();
  const chunks = chunkForSpeech(sanitizeForSpeech(text));
  if (!chunks.length) return;
  const token = speechToken;
  botSpeaking = true;
  updateOrb();
  pendingChunks = chunks.length;
  updateOrb();
  holdMic();
  const markDone = () => {
    whenBotQuiet(() => {
      if (token !== speechToken) return;
      botSpeaking = false;
      updateOrb();
      speechEndedAt = performance.now();
      releaseMic();
    });
  };
  setTimeout(markDone, estimatedSpeechMs(chunks) + ECHO_TAIL_MS);
  for (const chunk of chunks) {
    const utterance = newUtterance(chunk);
    const finish = () => {
      if (token !== speechToken) return;
      pendingChunks--;
      updateOrb();
      if (pendingChunks > 0) return;
      setTimeout(markDone, ECHO_TAIL_MS);
    };
    utterance.onend = finish;
    utterance.onerror = finish;
    speechSynthesis.speak(utterance);
  }
}

function startStreamSpeech() {
  stopSpeaking();
  botSpeaking = true;
  updateOrb();
  holdMic();
  return { token: speechToken, chars: 0, done: false, watchdog: null };
}

function markSpeechDone(speech) {
  whenBotQuiet(() => {
    if (speech.token !== speechToken) return;
    botSpeaking = false;
    updateOrb();
    speechEndedAt = performance.now();
    releaseMic();
  });
}

function speakAppend(speech, text) {
  if (!canSpeak || !readAloud.checked || speech.token !== speechToken) return;
  speech.chars += text.length + 1;
  clearTimeout(speech.watchdog);
  speech.watchdog = setTimeout(() => markSpeechDone(speech), speechBudgetMs(speech.chars) + ECHO_TAIL_MS);
  for (const chunk of chunkForSpeech(sanitizeForSpeech(text))) {
    pendingChunks++;
    updateOrb();
    const utterance = newUtterance(chunk);
    const finish = () => {
      if (speech.token !== speechToken) return;
      pendingChunks--;
      updateOrb();
      if (pendingChunks === 0 && speech.done) setTimeout(() => markSpeechDone(speech), ECHO_TAIL_MS);
    };
    utterance.onend = finish;
    utterance.onerror = finish;
    speechSynthesis.speak(utterance);
  }
}

function finishStreamSpeech(speech) {
  speech.done = true;
  if (speech.token === speechToken && pendingChunks === 0) {
    setTimeout(() => markSpeechDone(speech), ECHO_TAIL_MS);
  }
}

function createMessage(text, kind) {
  const p = document.createElement("p");
  p.className = "msg " + kind;
  p.textContent = text;
  log.appendChild(p);
  log.scrollTop = log.scrollHeight;
  return p;
}

function addMessage(text, kind) {
  const p = createMessage(text, kind);
  if (kind === "bot") speakText(text);
  return p;
}

if (canSpeak) {
  pickVoice();
  speechSynthesis.onvoiceschanged = pickVoice;
} else {
  readAloud.closest(".controls").hidden = true;
}
readAloud.addEventListener("change", () => {
  if (!readAloud.checked) stopSpeaking();
});

let meter = null;
let meterWanted = false;

function setLevel(level) {
  orb.style.setProperty("--level", level.toFixed(3));
}

// The orb shows what the twin is doing: ready, listening (mic on), thinking (answer pending) or speaking (reply audible).
const ORB_LABELS = {
  ready: "Voice ready. Press the microphone to speak",
  listening: "Listening",
  thinking: "Thinking",
  speaking: "Speaking",
};
let micListening = false;
function updateOrb() {
  // Speaking means audio is queued or playing, not just that a reply is expected.
  const state = pendingChunks > 0 ? "speaking" : busy ? "thinking" : micListening ? "listening" : "ready";
  if (orb.dataset.state === state) return;
  orb.dataset.state = state;
  orb.setAttribute("aria-label", ORB_LABELS[state]);
}

async function startLevelMeter() {
  meterWanted = true;
  if (!navigator.mediaDevices || !window.AudioContext) return;
  let stream;
  try {
    stream = await navigator.mediaDevices.getUserMedia({
      audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: false },
    });
  } catch (err) {
    return;
  }
  if (!meterWanted) {
    stream.getTracks().forEach((track) => track.stop());
    return;
  }
  const context = new AudioContext();
  const analyser = context.createAnalyser();
  analyser.fftSize = 512;
  context.createMediaStreamSource(stream).connect(analyser);
  const samples = new Uint8Array(analyser.fftSize);
  meter = { stream, context, frame: 0 };
  let level = 0;
  const tick = () => {
    analyser.getByteTimeDomainData(samples);
    let sum = 0;
    for (const sample of samples) {
      const value = (sample - 128) / 128;
      sum += value * value;
    }
    const rms = Math.sqrt(sum / samples.length);
    level = level * 0.75 + Math.min(1, rms * 5) * 0.25;
    setLevel(level);
    meter.frame = requestAnimationFrame(tick);
  };
  tick();
}

function stopLevelMeter() {
  meterWanted = false;
  setLevel(0);
  if (!meter) return;
  cancelAnimationFrame(meter.frame);
  meter.stream.getTracks().forEach((track) => track.stop());
  meter.context.close();
  meter = null;
}

let commitTimer = null;
let utterance = "";
// Messages sent while a reply is still arriving wait here and go out next.
let pendingSend = "";
let busy = false;

function commitUtterance() {
  commitTimer = null;
  const text = utterance.trim();
  utterance = "";
  caption.textContent = "";
  if (!text) return;
  if (busy) {
    queueSend(text);
    return;
  }
  sendMessage(text, true);
}

function queueTranscript(text) {
  utterance = utterance ? utterance + " " + text : text;
  clearTimeout(commitTimer);
  commitTimer = setTimeout(commitUtterance, COMMIT_MS);
}

function cancelPendingTranscript() {
  clearTimeout(commitTimer);
  commitTimer = null;
  utterance = "";
}

if (SpeechRecognitionAPI) {
  const recognizer = new SpeechRecognitionAPI();
  recognizer.lang = "en-US";
  recognizer.continuous = true;
  recognizer.interimResults = true;
  recognizer.maxAlternatives = 1;
  let micOn = false;
  let failures = 0;
  let sessionNo = 0;
  const seen = new Set();
  mic.hidden = false;

  function startRecognizer() {
    try {
      recognizer.start();
    } catch (err) {
      // already running
    }
  }

  function setMic(on) {
    micOn = on;
    micListening = on;
    updateOrb();
    mic.classList.toggle("listening", on);
    orbWrap.hidden = !on && !voiceMode;
    mic.setAttribute("aria-pressed", String(on));
    mic.setAttribute("aria-label", on ? "Stop listening" : "Speak your question");
    caption.textContent = "";
    if (on) {
      failures = 0;
      if (!micHeld) startRecognizer();
      startLevelMeter();
    } else {
      recognizer.stop();
      stopLevelMeter();
    }
  }

  mic.addEventListener("click", () => setMic(!micOn));
  orb.addEventListener("click", () => voiceMode && setMic(!micOn));
  startVoice = () => setMic(true);
  stopVoice = () => setMic(false);
  holdMic = () => {
    micHeld = true;
    if (micOn) recognizer.stop();
  };
  releaseMic = () => {
    if (!micHeld) return;
    micHeld = false;
    if (micOn) setTimeout(() => micOn && !micHeld && startRecognizer(), ECHO_TAIL_MS);
  };
  recognizer.addEventListener("start", () => {
    sessionNo++;
    seen.clear();
  });
  recognizer.addEventListener("end", () => {
    if (micOn && !micHeld) setTimeout(() => micOn && !micHeld && startRecognizer(), 100);
  });
  recognizer.addEventListener("error", (event) => {
    if (event.error === "no-speech" || event.error === "aborted") return;
    if (event.error === "not-allowed" || event.error === "service-not-allowed" || event.error === "audio-capture") {
      if (micOn) addMessage("I couldn't use the microphone. Please check permission or type your question.", "error");
      setMic(false);
      return;
    }
    failures++;
    if (failures >= MAX_FAILURES) {
      setMic(false);
      addMessage("The microphone stopped working. Please try again or type your question.", "error");
    }
  });
  recognizer.addEventListener("speechstart", () => {
    if (!meter) stopSpeaking();
  });
  recognizer.addEventListener("result", (event) => {
    failures = 0;
    let interimText = "";
    for (let i = event.resultIndex; i < event.results.length; i++) {
      const result = event.results[i];
      if (!result.isFinal) {
        interimText = result[0].transcript.trim();
        continue;
      }
      const key = sessionNo + ":" + i;
      if (seen.has(key)) continue;
      seen.add(key);
      const transcript = result[0].transcript.trim();
      // Anything heard while the bot speaks, or just after, is likely its own voice: never send it.
      if (!transcript || botSpeaking) continue;
      queueTranscript(transcript);
    }
    caption.textContent = interimText;
  });
} else {
  mic.hidden = true;
  chooseVoice.disabled = true;
}

async function startSession() {
  const res = await fetch(API_BASE + "/session", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({}),
  });
  if (!res.ok) throw new Error("session " + res.status);
  sessionId = (await res.json()).session_id;
}

async function answerStreaming(message, thinking, voice) {
  const speech = startStreamSpeech();
  let bubble = null;
  let shown = "";
  let final = null;
  try {
    const res = await fetch(API_BASE + "/chat/stream", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        session_id: sessionId,
        message,
        voice: currentMode !== "text",
        mode: currentMode || "text",
        history: recentTurns,
      }),
    });
    if (!res.ok || !res.body) throw new Error("chat " + res.status);
    const reader = res.body.getReader();
    const decoder = new TextDecoder();
    let buffer = "";
    while (!final) {
      const { value, done } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      let newline = buffer.indexOf("\n");
      while (newline >= 0) {
        const line = buffer.slice(0, newline);
        buffer = buffer.slice(newline + 1);
        if (line.trim()) {
          const event = JSON.parse(line);
          if (event.type === "sentence") {
            if (!bubble) {
              thinking.remove();
              bubble = createMessage("", "bot");
            }
            shown += event.text;
            bubble.textContent = shown;
            log.scrollTop = log.scrollHeight;
            speakAppend(speech, event.text);
          } else if (event.type === "end") {
            final = event;
            break;
          }
        }
        newline = buffer.indexOf("\n");
      }
    }
    if (!final) throw new Error("stream ended early");
    thinking.remove();
    if (!bubble) bubble = createMessage("", "bot");
    if (final.reply !== shown) {
      stopSpeaking();
      bubble.textContent = final.reply;
      speakText(final.reply);
    } else {
      finishStreamSpeech(speech);
    }
    if (final.outcome === "answered" || final.outcome === "unknown") rememberTurn(message, final.reply);
  } catch (err) {
    if (bubble) bubble.remove();
    stopSpeaking();
    throw err;
  }
}

async function saveVisitor(fields) {
  try {
    if (!sessionId) await startSession();
    const res = await fetch(API_BASE + "/visitor", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ session_id: sessionId, ...fields, consent: true }),
    });
    return res.ok;
  } catch (err) {
    return false;
  }
}

function markSaved() {
  detailsSaved = true;
  detailsButton.hidden = true;
}

function rememberTurn(question, reply) {
  recentTurns = [
    ...recentTurns,
    { role: "user", content: question.slice(0, HISTORY_CHARS) },
    { role: "assistant", content: reply.slice(0, HISTORY_CHARS) },
  ].slice(-HISTORY_TURNS);
  lastReply = reply;
}

function collapseRepeatedWords(text) {
  // Speech recognition sometimes repeats a word, with or without an ending ("project projects", "tell tell me").
  return text.replace(/(\w{4,})\s+(\w*)/gi, "$1$2");
}

async function sendMessage(message, voice = false) {
  stopSpeaking();
  starters.hidden = true;
  setHistory(false);
  addMessage(collapseRepeatedWords(message), "user");
  busy = true;
  updateOrb();
  const thinking = addMessage("Thinking...", "thinking");
  try {
    if (lastReply && REPEAT_REQUEST.test(wordsOf(message).join(" "))) {
      addMessage(lastReply, "bot");
    } else {
      await answerStreaming(message, thinking, voice);
    }
  } catch (err) {
    addMessage("Something went wrong. Please try again.", "error");
  } finally {
    thinking.remove();
    busy = false;
    updateOrb();
    if (pendingSend) {
      const next = pendingSend;
      pendingSend = "";
      sendMessage(next, true);
    } else {
      input.focus();
    }
  }
}

function queueSend(text) {
  pendingSend = pendingSend ? pendingSend + " " + text : text;
}

askForm.addEventListener("submit", (event) => {
  event.preventDefault();
  cancelPendingTranscript();
  const message = input.value.trim();
  if (!message) return;
  input.value = "";
  if (busy) {
    queueSend(message);
    return;
  }
  sendMessage(message);
});

input.addEventListener("input", cancelPendingTranscript);

detailsButton.addEventListener("click", () => {
  gateError.hidden = true;
  overlay.hidden = false;
  gate.querySelector("input[name=name]").focus();
});

gateCancel.addEventListener("click", () => {
  overlay.hidden = true;
});

gate.addEventListener("submit", async (event) => {
  event.preventDefault();
  gateError.hidden = true;
  if (!gate.checkValidity()) {
    gateError.textContent = "Please fill in the required fields and accept the consent to continue.";
    gateError.hidden = false;
    return;
  }
  const data = new FormData(gate);
  gateSubmit.disabled = true;
  const saved = await saveVisitor({
    name: data.get("name").trim(),
    company: data.get("company").trim(),
    role: data.get("role").trim(),
    hiring_for: data.get("hiring_for").trim(),
    email: data.get("email").trim() || null,
    linkedin_url: data.get("linkedin_url").trim() || null,
  });
  gateSubmit.disabled = false;
  if (!saved) {
    gateError.textContent = "Could not save your details. Please try again.";
    gateError.hidden = false;
    return;
  }
  markSaved();
  overlay.hidden = true;
  addMessage("Thanks, your details are saved. Ask me anything about my experience, projects or education.", "bot");
});

// Voice and avatar modes show only the current question and answer.
// The History button opens and closes the full history. Scrolling does not.
function isStageMode() {
  return document.body.classList.contains("voice-mode");
}

function isHistoryOpen() {
  return document.body.classList.contains("history-open");
}

function setHistory(open) {
  const show = open && isStageMode();
  document.body.classList.toggle("history-open", show);
  historyBtn.setAttribute("aria-expanded", String(show));
  if (show) log.scrollTop = log.scrollHeight;
}

historyBtn.addEventListener("click", () => setHistory(!isHistoryOpen()));

// First visit: greeting, then the chosen mode. Details are shared only through the Share your details button.
function startChat(mode) {
  chatStarted = true;
  // Apply the mode first: applyMode stops any speech already queued,
  // so the greeting must be added after it or it is never spoken.
  applyMode(mode);
  addMessage("Hi, I'm Anish's AI twin. Ask me about my experience, projects or education.", "bot");
  starters.hidden = false;
}

// Switching modes keeps the conversation, the details flow and recent turns.
// Fades the stage in after a mode change. Opacity only, so nothing moves;
// skipped when the visitor asks for reduced motion.
function fadeIn(el) {
  if (!el || !el.animate || window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
  el.animate([{ opacity: 0 }, { opacity: 1 }], { duration: 200, easing: "ease-out" });
}

function applyMode(mode) {
  stopSpeaking();
  currentMode = mode;
  if (window.twinVisit) window.twinVisit.mode(mode);
  // Avatar and voice are voice modes: the mic and the stage layout.
  const avatarMode = mode === "avatar";
  voiceMode = mode !== "text";
  // The mic belongs to the voice modes only; Type mode is typing alone.
  // Keep the space in Type mode so the composer does not change size.
  if (SpeechRecognitionAPI) mic.classList.toggle("is-hidden", !voiceMode);
  voiceNote.hidden = !voiceMode;
  document.body.classList.toggle("voice-mode", voiceMode);
  document.body.classList.toggle("avatar-mode", avatarMode);
  avatarEl.hidden = !avatarMode;
  historyBtn.classList.toggle("is-hidden", !voiceMode);
  setHistory(false);
  if (avatarMode && !avatarStarted) {
    avatarStarted = true;
    startAvatar(isVoiceAudible);
  }
  if (voiceMode) {
    readAloud.checked = true;
    if (startVoice) startVoice();
  } else if (stopVoice) {
    stopVoice();
  }
  modeBar.hidden = !chatStarted;
  updateModeButtons();
  fadeIn(document.getElementById("stage"));
}

function updateModeButtons() {
  modeButtons.forEach((button) => {
    const mode = button.dataset.mode;
    button.setAttribute("aria-pressed", String(mode === currentMode));
    button.disabled = mode === "voice" && !SpeechRecognitionAPI;
  });
}

function chooseMode(mode) {
  modeChooser.hidden = true;
  if (!chatStarted) startChat(mode);
  else applyMode(mode);
}

chooseAvatar.addEventListener("click", () => chooseMode("avatar"));
chooseVoice.addEventListener("click", () => chooseMode("voice"));
chooseText.addEventListener("click", () => chooseMode("text"));
modeButtons.forEach((button) => {
  button.addEventListener("click", () => {
    if (button.dataset.mode !== currentMode) chooseMode(button.dataset.mode);
  });
});

starters.addEventListener("click", (event) => {
  const button = event.target.closest("button[data-question]");
  if (button && !busy) sendMessage(button.dataset.question);
});

startSession().catch(() => addMessage("I couldn't connect. Please refresh and try again.", "error"));
