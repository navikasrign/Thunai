/* Thunai Frontend Application (Plain ES6+ JavaScript) */
(function () {
  "use strict";

  const ROUTES = ["talk", "family", "memory-keeper", "circles"];
  const authShellEl = document.getElementById("auth-shell");
  const appShellEl = document.getElementById("app-shell");
  const brandHomeLinkEl = document.getElementById("brand-home-link");
  const logoutBtn = document.getElementById("logout-btn");
  const logoutLabelEl = document.getElementById("logout-label");
  const navLinks = Array.from(document.querySelectorAll("[data-nav-route]"));
  const screens = new Map(
    Array.from(document.querySelectorAll("[data-screen]")).map((el) => [
      el.dataset.screen,
      el,
    ])
  );

  // Auth DOM elements
  const chooseSeniorBtn = document.getElementById("choose-senior-btn");
  const chooseFamilyBtn = document.getElementById("choose-family-btn");
  const demoFillSeniorBtn = document.getElementById("demo-fill-senior");
  const demoFillFamilyBtn = document.getElementById("demo-fill-family");
  const seniorLoginView = document.getElementById("senior-login-view");
  const familyLoginView = document.getElementById("family-login-view");

  // Senior login elements
  const seniorLoginSubtitle = document.getElementById("senior-login-subtitle");
  const seniorRememberedPill = document.getElementById("senior-remembered-pill");
  const seniorRememberedText = document.getElementById("senior-remembered-text");
  const seniorOtpSection = document.getElementById("senior-otp-section");
  const seniorPinSection = document.getElementById("senior-pin-section");
  const seniorOtpSendForm = document.getElementById("senior-otp-send-form");
  const seniorOtpPhone = document.getElementById("senior-otp-phone");
  const seniorOtpError = document.getElementById("senior-otp-error");
  const seniorOtpStatus = document.getElementById("senior-otp-status");
  const seniorSendOtpBtn = document.getElementById("senior-send-otp-btn");
  const seniorOtpVerifyForm = document.getElementById("senior-otp-verify-form");
  const seniorOtpCode = document.getElementById("senior-otp-code");
  const seniorVerifyOtpBtn = document.getElementById("senior-verify-otp-btn");
  const seniorResendOtpBtn = document.getElementById("senior-resend-otp-btn");
  const seniorSwitchToPinBtn = document.getElementById("senior-switch-to-pin-btn");
  const seniorSwitchToOtpBtn = document.getElementById("senior-switch-to-otp-btn");
  const seniorDemoLoginBtn = document.getElementById("senior-demo-login-btn");
  const seniorForgetDeviceBtn = document.getElementById("senior-forget-device-btn");
  const seniorLoginForm = document.getElementById("senior-login-form");
  const seniorPhoneInput = document.getElementById("senior-phone");
  const seniorPinDots = Array.from(document.querySelectorAll("[data-pin-dot]"));
  const seniorKeypadBtns = Array.from(document.querySelectorAll("[data-pin-key]"));
  const seniorPinBackspace = document.getElementById("senior-pin-backspace");
  const seniorLoginError = document.getElementById("senior-login-error");
  const seniorHelpBtn = document.getElementById("senior-help-btn");
  const seniorHelpMsg = document.getElementById("senior-help-msg");

  // Family login/signup elements
  const tabFamilyLogin = document.getElementById("tab-family-login");
  const tabFamilySignup = document.getElementById("tab-family-signup");
  const familySignupFields = document.getElementById("family-signup-fields");
  const familyAuthForm = document.getElementById("family-auth-form");
  const familyAuthName = document.getElementById("family-auth-name");
  const familyRelationship = document.getElementById("family-relationship");
  const signupSeniorName = document.getElementById("signup-senior-name");
  const signupSeniorPhone = document.getElementById("signup-senior-phone");
  const familyLinkCode = document.getElementById("family-link-code");
  const familyAuthEmail = document.getElementById("family-auth-email");
  const familyAuthPassword = document.getElementById("family-auth-password");
  const toggleFamilyPwBtn = document.getElementById("toggle-family-pw");
  const familyPwIcon = document.getElementById("family-pw-icon");
  const familyAuthError = document.getElementById("family-auth-error");
  const familyAuthSubmit = document.getElementById("family-auth-submit");
  const signupSuccessCard = document.getElementById("signup-success-card");
  const generatedLinkCodeEl = document.getElementById("generated-link-code");
  const generatedSeniorPinEl = document.getElementById("generated-senior-pin");
  const continueAfterSignupBtn = document.getElementById("continue-after-signup");
  const familyLangBtns = Array.from(document.querySelectorAll("[data-family-lang]"));

  // Talk DOM elements
  const resetDemoBtn = document.getElementById("reset-demo-btn");
  const offlineDemoBadgeEl = document.getElementById("offline-demo-badge");
  const talkGreetingEl = document.getElementById("talk-greeting");
  const talkDisclosureEl = document.getElementById("talk-disclosure");
  const talkFeedEl = document.getElementById("talk-feed");
  const talkStatusBannerEl = document.getElementById("talk-status-banner");
  const micButton = document.getElementById("mic-button");
  const micIcon = document.getElementById("mic-icon");
  const micLabel = document.getElementById("mic-label");
  const micTimer = document.getElementById("mic-timer");
  const textBackupForm = document.getElementById("text-backup-form");
  const textBackupInput = document.getElementById("text-backup-input");
  const textSendBtn = document.getElementById("text-send-btn");

  // Family DOM elements
  const familyNameEl = document.getElementById("family-name");
  const familyLocationEl = document.getElementById("family-location");
  const familyLinkCodePillEl = document.getElementById("family-link-code-pill");
  const familyPhoneVerifyCard = document.getElementById("family-phone-verify-card");
  const familyPhoneSkipBtn = document.getElementById("family-phone-skip-btn");
  const familyOtpSendForm = document.getElementById("family-otp-send-form");
  const familyOtpPhone = document.getElementById("family-otp-phone");
  const familySendOtpBtn = document.getElementById("family-send-otp-btn");
  const familyOtpVerifyForm = document.getElementById("family-otp-verify-form");
  const familyOtpCode = document.getElementById("family-otp-code");
  const familyResendOtpBtn = document.getElementById("family-resend-otp-btn");
  const familyOtpError = document.getElementById("family-otp-error");
  const familyOtpStatus = document.getElementById("family-otp-status");
  const familyMainEl = document.getElementById("family-main");
  const familyAlertDotEl = document.getElementById("family-alert-dot");

  // Memory Keeper DOM elements
  const memoriesSubtitleEl = document.getElementById("memories-subtitle");
  const memoriesMainEl = document.getElementById("memories-main");
  const keepsakeBtn = document.getElementById("keepsake-btn");
  const keepsakeIcon = document.getElementById("keepsake-icon");
  const keepsakeLabel = document.getElementById("keepsake-label");

  // Circles DOM elements
  const circlesMainEl = document.getElementById("circles-main");

  // State
  let currentUser = null; // { role, allowed_tabs, senior, user }
  let rememberedSenior = null;
  let currentRoute = "talk";
  let geminiConfigured = true;
  let seniorPin = "";
  let seniorMode = "otp"; // "otp" | "pin"
  let seniorResendTimer = null;
  let familyResendTimer = null;
  let familyPhoneSkipped = false;
  let familyAuthMode = "login"; // "login" | "signup"
  let familyLang = "en";
  let mediaRecorder = null;
  let mediaStream = null;
  let recordedChunks = [];
  let recordStartTime = 0;
  let recordTimerInterval = null;
  let audioMeterCtx = null;
  let audioMeterInterval = null;
  let rmsSamples = [];
  let activeSpeechControl = null;
  let activeAudioElement = null;
  let activePlayButton = null;
  let cachedVoices = [];

  function refreshVoices() {
    if ("speechSynthesis" in window) {
      cachedVoices = window.speechSynthesis.getVoices() || [];
    }
  }
  if ("speechSynthesis" in window) {
    refreshVoices();
    window.speechSynthesis.addEventListener("voiceschanged", refreshVoices);
  }

  function findTamilVoice() {
    refreshVoices();
    return (
      cachedVoices.find((v) => (v.lang || "").toLowerCase().startsWith("ta")) ||
      null
    );
  }

  function showTalkBanner(message, isError) {
    if (!message) {
      talkStatusBannerEl.hidden = true;
      talkStatusBannerEl.textContent = "";
      talkStatusBannerEl.classList.remove("is-error");
      return;
    }
    talkStatusBannerEl.textContent = message;
    talkStatusBannerEl.classList.toggle("is-error", Boolean(isError));
    talkStatusBannerEl.hidden = false;
  }

  function stopCurrentPlayback() {
    if ("speechSynthesis" in window) {
      window.speechSynthesis.cancel();
    }
    if (activeAudioElement) {
      activeAudioElement.pause();
      activeAudioElement.currentTime = 0;
      activeAudioElement = null;
    }
    if (activePlayButton) {
      const icon = activePlayButton.querySelector(".material-symbols-outlined");
      if (icon) icon.textContent = "play_arrow";
      activePlayButton.closest(".voice-player")?.classList.remove("is-playing");
      activePlayButton = null;
    }
    activeSpeechControl = null;
  }

  async function playReplySpeech(text, buttonEl) {
    // Toggle off if already playing this exact button
    if (activePlayButton && activePlayButton === buttonEl) {
      stopCurrentPlayback();
      return;
    }
    stopCurrentPlayback();

    const setPlayingState = (playing) => {
      if (!buttonEl) return;
      const icon = buttonEl.querySelector(".material-symbols-outlined");
      if (icon) icon.textContent = playing ? "pause" : "play_arrow";
      buttonEl.closest(".voice-player")?.classList.toggle("is-playing", playing);
      activePlayButton = playing ? buttonEl : null;
    };

    const tamilVoice = findTamilVoice();
    if (tamilVoice && "speechSynthesis" in window) {
      const utterance = new SpeechSynthesisUtterance(text);
      utterance.voice = tamilVoice;
      utterance.lang = tamilVoice.lang || "ta-IN";
      utterance.rate = 0.92;
      activeSpeechControl = utterance;
      setPlayingState(true);
      utterance.onend = () => setPlayingState(false);
      utterance.onerror = () => setPlayingState(false);
      window.speechSynthesis.speak(utterance);
      return;
    }

    // Browser has no Tamil voice -> fall back to Gemini TTS backend when configured
    if (!geminiConfigured) {
      if (offlineDemoBadgeEl) offlineDemoBadgeEl.hidden = false;
      return;
    }

    try {
      setPlayingState(true);
      const res = await fetch("/api/talk/tts", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ text }),
      });
      if (!res.ok) {
        setPlayingState(false);
        geminiConfigured = false;
        if (offlineDemoBadgeEl) offlineDemoBadgeEl.hidden = false;
        return;
      }
      const blob = await res.blob();
      const url = URL.createObjectURL(blob);
      const audio = new Audio(url);
      activeAudioElement = audio;
      audio.onended = () => {
        URL.revokeObjectURL(url);
        setPlayingState(false);
      };
      audio.onerror = () => {
        URL.revokeObjectURL(url);
        setPlayingState(false);
      };
      await audio.play();
    } catch (err) {
      setPlayingState(false);
      showTalkBanner("குரல் இயக்க முடியவில்லை: " + err.message, true);
    }
  }

  async function playRecordedUserAudio(audioUrl, textFallback, buttonEl) {
    if (activePlayButton && activePlayButton === buttonEl) {
      stopCurrentPlayback();
      return;
    }
    if (!audioUrl) {
      return playReplySpeech(textFallback, buttonEl);
    }
    stopCurrentPlayback();

    const icon = buttonEl.querySelector(".material-symbols-outlined");
    if (icon) icon.textContent = "pause";
    buttonEl.closest(".voice-player")?.classList.add("is-playing");
    activePlayButton = buttonEl;

    const audio = new Audio(audioUrl);
    activeAudioElement = audio;
    const reset = () => {
      if (icon) icon.textContent = "play_arrow";
      buttonEl.closest(".voice-player")?.classList.remove("is-playing");
      if (activePlayButton === buttonEl) activePlayButton = null;
      if (activeAudioElement === audio) activeAudioElement = null;
    };
    audio.onended = reset;
    audio.onerror = reset;
    try {
      await audio.play();
    } catch {
      reset();
    }
  }

  function createWaveformElement(isUser) {
    const heights = isUser
      ? [20, 32, 16, 24, 20, 28, 16, 12]
      : [16, 28, 20, 32, 24, 16, 28, 20, 12];
    const container = document.createElement("div");
    container.className = "waveform";
    container.setAttribute("aria-hidden", "true");

    heights.forEach((h, idx) => {
      const bar = document.createElement("span");
      bar.className = "wave-bar";
      bar.style.height = h + "px";
      if (isUser) {
        bar.style.background =
          idx < 3 ? "var(--accent)" : idx < 5 ? "var(--on-primary)" : "var(--surface-variant)";
      } else {
        bar.style.background =
          idx === 3
            ? "var(--accent)"
            : idx < 5
            ? "var(--primary)"
            : "var(--outline-variant)";
      }
      container.appendChild(bar);
    });
    return container;
  }

  function buildMessageBubble(msg) {
    const isUser = msg.sender === "user";
    const row = document.createElement("div");
    row.className = `bubble-row ${isUser ? "is-outgoing" : "is-incoming"}`;

    const article = document.createElement("article");
    article.className = `bubble-card ${isUser ? "is-user" : "is-thunai"} ${
      msg.is_urgent ? "is-urgent" : ""
    }`;

    const header = document.createElement("header");
    header.className = "bubble-header";

    const senderSpan = document.createElement("span");
    senderSpan.className = `text-label-lg ${
      isUser ? "bubble-sender-user" : "bubble-sender-thunai"
    }`;
    senderSpan.textContent = msg.sender_label;

    const timeSpan = document.createElement("span");
    timeSpan.className = `text-body-md tabular-nums ${
      isUser ? "bubble-time-user" : "text-muted"
    }`;
    timeSpan.textContent = msg.time_label;

    header.append(senderSpan, timeSpan);
    article.appendChild(header);

    if (msg.message_type === "voice") {
      const player = document.createElement("div");
      player.className = `voice-player ${isUser ? "is-user" : "is-thunai"}`;

      const playBtn = document.createElement("button");
      playBtn.type = "button";
      playBtn.className = `voice-play-btn ${isUser ? "is-user" : "is-thunai"}`;
      playBtn.setAttribute(
        "aria-label",
        isUser ? "உங்கள் குரலைக் கேட்கவும்" : "துணை குரலைக் கேட்கவும்"
      );
      const icon = document.createElement("span");
      icon.className = "material-symbols-outlined icon-filled";
      icon.setAttribute("aria-hidden", "true");
      icon.textContent = "play_arrow";
      playBtn.appendChild(icon);

      playBtn.addEventListener("click", () => {
        if (isUser) {
          playRecordedUserAudio(msg.audio_url, msg.text_ta, playBtn);
        } else {
          playReplySpeech(msg.text_ta, playBtn);
        }
      });

      const dur = document.createElement("span");
      dur.className = `text-label-lg tabular-nums ${
        isUser ? "" : ""
      }`;
      dur.style.color = isUser ? "var(--on-primary)" : "var(--on-surface)";
      dur.textContent = msg.duration_label || "0:10";

      player.append(playBtn, createWaveformElement(isUser), dur);
      article.appendChild(player);
      playBtn.dataset.messageId = String(msg.id);
    }

    const body = document.createElement("p");
    body.className = "text-body-lg";
    body.textContent = msg.text_ta;
    article.appendChild(body);

    if (msg.is_offline_demo) {
      const offlineBadge = document.createElement("span");
      offlineBadge.className = "pill-offline-demo";
      offlineBadge.textContent = "offline demo";
      article.appendChild(offlineBadge);
    }

    if (msg.pending_story_id && msg.pending_story) {
      const box = document.createElement("div");
      box.className = "story-consent-box";

      const titleEl = document.createElement("p");
      titleEl.className = "text-label-lg";
      titleEl.style.color = "var(--primary)";
      titleEl.textContent = msg.pending_story.title_ta;
      box.appendChild(titleEl);

      if (msg.pending_story.status === "pending") {
        const btnRow = document.createElement("div");
        btnRow.className = "consent-btn-row";

        const yesBtn = document.createElement("button");
        yesBtn.type = "button";
        yesBtn.className = "btn btn-primary";
        yesBtn.textContent = "ஆம், சேமிக்கவும்";

        const noBtn = document.createElement("button");
        noBtn.type = "button";
        noBtn.className = "btn btn-outline";
        noBtn.textContent = "வேண்டாம்";

        yesBtn.addEventListener("click", async () => {
          yesBtn.disabled = true;
          noBtn.disabled = true;
          const res = await fetch(
            `/api/memories/pending/${msg.pending_story_id}/confirm`,
            { method: "POST" }
          );
          if (res.ok) {
            await loadTalkScreen();
          }
        });

        noBtn.addEventListener("click", async () => {
          yesBtn.disabled = true;
          noBtn.disabled = true;
          const res = await fetch(
            `/api/memories/pending/${msg.pending_story_id}/decline`,
            { method: "POST" }
          );
          if (res.ok) {
            await loadTalkScreen();
          }
        });

        btnRow.append(yesBtn, noBtn);
        box.appendChild(btnRow);
      } else {
        const statusPill = document.createElement("span");
        statusPill.className =
          msg.pending_story.status === "saved"
            ? "pill pill-good"
            : "pill pill-coming";
        statusPill.textContent =
          msg.pending_story.status === "saved"
            ? "நினைவுப் புத்தகத்தில் சேமிக்கப்பட்டது ✓"
            : "சேமிக்கப்படவில்லை";
        box.appendChild(statusPill);
      }

      article.appendChild(box);
    }

    row.appendChild(article);
    return row;
  }

  function updateAlertBadge(count) {
    if (!familyAlertDotEl) return;
    if (count > 0) {
      familyAlertDotEl.textContent = String(count);
      familyAlertDotEl.hidden = false;
    } else {
      familyAlertDotEl.hidden = true;
    }
  }

  async function loadTalkScreen() {
    try {
      const res = await fetch("/api/talk");
      if (!res.ok) throw new Error("Failed to load conversation");
      const data = await res.json();

      talkGreetingEl.textContent = data.profile.greeting_ta;
      talkDisclosureEl.textContent = data.profile.ai_disclosure_ta;
      geminiConfigured = Boolean(data.gemini_configured);
      updateAlertBadge(data.active_alerts_count || 0);

      const hasOfflineReply = data.messages.some((m) => m.is_offline_demo);
      if (offlineDemoBadgeEl) {
        offlineDemoBadgeEl.hidden = !(hasOfflineReply || !data.gemini_configured);
      }

      talkFeedEl.innerHTML = "";
      data.messages.forEach((msg) => {
        talkFeedEl.appendChild(buildMessageBubble(msg));
      });
      showTalkBanner("", false);
    } catch (err) {
      showTalkBanner("உரையாடலைப் பெற முடியவில்லை: " + err.message, true);
    }
  }

  function setBusyState(busy, labelText) {
    micButton.disabled = busy;
    textSendBtn.disabled = busy;
    textBackupInput.disabled = busy;
    if (labelText) {
      micLabel.textContent = labelText;
    }
  }

  function setListeningUI(listening) {
    micButton.setAttribute("aria-pressed", listening ? "true" : "false");
    micIcon.textContent = listening ? "stop" : "mic";
    micLabel.textContent = listening
      ? "கேட்கிறேன்... நிறுத்த அழுத்தவும்"
      : "பேச அழுத்தவும்";
    micTimer.hidden = !listening;
    if (!listening) {
      micTimer.textContent = "0:00";
    }
  }

  async function startRecording() {
    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia || typeof MediaRecorder === "undefined") {
      showTalkBanner(
        "இந்த உலாவியில் குரல் பதிவு வசதி இல்லை. கீழே உள்ள பெட்டியில் தட்டச்சு செய்யலாம்.",
        true
      );
      return;
    }
    showTalkBanner("", false);
    stopCurrentPlayback();

    try {
      mediaStream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const preferredTypes = [
        "audio/webm;codecs=opus",
        "audio/webm",
        "audio/mp4",
        "audio/ogg;codecs=opus",
      ];
      const mimeType =
        preferredTypes.find((t) => MediaRecorder.isTypeSupported(t)) || "";

      recordedChunks = [];
      rmsSamples = [];
      mediaRecorder = mimeType
        ? new MediaRecorder(mediaStream, { mimeType })
        : new MediaRecorder(mediaStream);

      // Measure RMS loudness and silence share every 50ms via Web Audio API
      try {
        const AudioCtx = window.AudioContext || window.webkitAudioContext;
        if (AudioCtx) {
          audioMeterCtx = new AudioCtx();
          const source = audioMeterCtx.createMediaStreamSource(mediaStream);
          const analyser = audioMeterCtx.createAnalyser();
          analyser.fftSize = 1024;
          source.connect(analyser);
          const timeBuf = new Float32Array(analyser.fftSize);
          audioMeterInterval = setInterval(() => {
            analyser.getFloatTimeDomainData(timeBuf);
            let sumSq = 0;
            for (let i = 0; i < timeBuf.length; i += 1) {
              sumSq += timeBuf[i] * timeBuf[i];
            }
            rmsSamples.push(Math.sqrt(sumSq / timeBuf.length));
          }, 50);
        }
      } catch {
        audioMeterCtx = null;
      }

      mediaRecorder.ondataavailable = (ev) => {
        if (ev.data && ev.data.size > 0) {
          recordedChunks.push(ev.data);
        }
      };

      mediaRecorder.onstop = async () => {
        clearInterval(recordTimerInterval);
        recordTimerInterval = null;
        clearInterval(audioMeterInterval);
        audioMeterInterval = null;
        if (audioMeterCtx) {
          audioMeterCtx.close().catch(() => {});
          audioMeterCtx = null;
        }

        const durationSec = Math.max(
          1,
          (Date.now() - recordStartTime) / 1000
        );
        const silenceShare = rmsSamples.length
          ? rmsSamples.filter((v) => v < 0.015).length / rmsSamples.length
          : null;
        const avgLoudness = rmsSamples.length
          ? rmsSamples.reduce((a, b) => a + b, 0) / rmsSamples.length
          : null;

        const finalType = mediaRecorder.mimeType || "audio/webm";
        const blob = new Blob(recordedChunks, { type: finalType });

        mediaStream?.getTracks().forEach((t) => t.stop());
        mediaStream = null;
        setListeningUI(false);

        if (blob.size > 0) {
          await uploadVoiceRecording(
            blob,
            finalType,
            durationSec,
            silenceShare,
            avgLoudness
          );
        }
      };

      recordStartTime = Date.now();
      mediaRecorder.start();
      setListeningUI(true);

      recordTimerInterval = setInterval(() => {
        const secs = Math.floor((Date.now() - recordStartTime) / 1000);
        const mins = Math.floor(secs / 60);
        const rem = String(secs % 60).padStart(2, "0");
        micTimer.textContent = `${mins}:${rem}`;
      }, 250);
    } catch (err) {
      setListeningUI(false);
      showTalkBanner(
        "மைக்ரோஃபோன் அனுமதி கிடைக்கவில்லை. கீழே தட்டச்சு செய்து பேசலாம்.",
        true
      );
    }
  }

  function stopRecording() {
    if (mediaRecorder && mediaRecorder.state !== "inactive") {
      mediaRecorder.stop();
    }
  }

  async function appendTurnAndSpeak(data) {
    if (data.offline_demo && offlineDemoBadgeEl) {
      offlineDemoBadgeEl.hidden = false;
    }
    const userBubble = buildMessageBubble(data.user_message);
    const replyBubble = buildMessageBubble(data.reply_message);
    talkFeedEl.append(userBubble, replyBubble);
    replyBubble.scrollIntoView({ behavior: "smooth", block: "end" });

    if (data.urgent_alert_raised) {
      updateAlertBadge(1);
      showTalkBanner(
        "அம்மா, தயவுசெய்து Tele-MANAS 14416 அழைக்கவும். குடும்பத்தினருக்கும் தகவல் அனுப்பப்பட்டுள்ளது.",
        true
      );
    }

    const playBtn = replyBubble.querySelector(".voice-play-btn");
    if (playBtn) {
      await playReplySpeech(data.reply_message.text_ta, playBtn);
    }
  }

  async function uploadVoiceRecording(
    blob,
    mimeType,
    durationSec,
    silenceShare,
    avgLoudness
  ) {
    setBusyState(true, "துணை கேட்கிறது...");
    try {
      const form = new FormData();
      const ext = mimeType.includes("mp4")
        ? "m4a"
        : mimeType.includes("ogg")
        ? "ogg"
        : "webm";
      form.append("audio", blob, `recording.${ext}`);
      form.append("duration_seconds", durationSec.toFixed(2));
      if (silenceShare !== null && silenceShare !== undefined) {
        form.append("silence_share", silenceShare.toFixed(3));
      }
      if (avgLoudness !== null && avgLoudness !== undefined) {
        form.append("avg_loudness", avgLoudness.toFixed(3));
      }

      const res = await fetch("/api/talk/voice", {
        method: "POST",
        body: form,
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) {
        throw new Error(data.detail || "Voice request failed");
      }
      showTalkBanner("", false);
      await appendTurnAndSpeak(data);
    } catch (err) {
      showTalkBanner(err.message, true);
    } finally {
      setBusyState(false, "பேச அழுத்தவும்");
    }
  }

  if (micButton) {
    micButton.addEventListener("click", () => {
      const listening = micButton.getAttribute("aria-pressed") === "true";
      if (listening) {
        stopRecording();
      } else {
        startRecording();
      }
    });
  }

  if (textBackupForm) {
    textBackupForm.addEventListener("submit", async (ev) => {
      ev.preventDefault();
      const text = textBackupInput.value.trim();
      if (!text) return;

      setBusyState(true, "துணை யோசிக்கிறது...");
      try {
        const res = await fetch("/api/talk/text", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ text }),
        });
        const data = await res.json().catch(() => ({}));
        if (!res.ok) {
          throw new Error(data.detail || "Could not send message");
        }
        textBackupInput.value = "";
        showTalkBanner("", false);
        await appendTurnAndSpeak(data);
      } catch (err) {
        showTalkBanner(err.message, true);
      } finally {
        setBusyState(false, "பேச அழுத்தவும்");
      }
    });
  }

  // Family Screen Renderer
  async function loadFamilyScreen() {
    const res = await fetch("/api/family");
    if (!res.ok) return;
    const data = await res.json();
    const screening = data.screening || null;

    familyNameEl.textContent = `${data.profile.name_en}, ${data.profile.age || 72}`;
    familyLocationEl.textContent = data.profile.location_en;
    if (familyLinkCodePillEl && data.profile.link_code) {
      familyLinkCodePillEl.textContent = `Link code: ${data.profile.link_code}`;
      familyLinkCodePillEl.hidden = false;
    }
    if (familyPhoneVerifyCard) {
      const verified = Boolean(currentUser?.user?.phone_verified);
      familyPhoneVerifyCard.hidden = verified || familyPhoneSkipped;
    }
    updateAlertBadge((data.alerts || []).length);

    familyMainEl.innerHTML = "";

    // Clear Screening Disclaimer & Demo Label Banner
    if (screening) {
      const banner = document.createElement("section");
      banner.setAttribute("aria-label", "Screening notice");
      banner.className = "card card-screening-notice";
      banner.innerHTML = `
        <div class="card-row-between">
          <span class="pill pill-coming">${escapeHtml(screening.demo_label)}</span>
        </div>
        <p class="text-body-md" style="font-weight:600;">${escapeHtml(
          screening.disclaimer
        )}</p>
      `;
      familyMainEl.appendChild(banner);
    }

    // Dependency Guard Warning (AI chat time rising while human interactions fell)
    if (data.dependency_guard && data.dependency_guard.active) {
      const guardSec = document.createElement("section");
      guardSec.setAttribute("aria-label", "Dependency Guard warning");
      guardSec.innerHTML = `
        <article class="card card-dependency-warning">
          <div class="card-row-between">
            <span class="pill pill-warning">
              <span class="material-symbols-outlined icon-filled" aria-hidden="true">phone_forwarded</span>
              <span>${escapeHtml(data.dependency_guard.title)}</span>
            </span>
          </div>
          <p class="text-body-md">${escapeHtml(data.dependency_guard.message)}</p>
        </article>
      `;
      familyMainEl.appendChild(guardSec);
    }

    // Urgent Family Alerts (never quotes elder's words)
    if (data.alerts && data.alerts.length > 0) {
      data.alerts.forEach((alert) => {
        const sec = document.createElement("section");
        sec.setAttribute("aria-label", "Urgent family alert");
        const card = document.createElement("article");
        card.className = "card card-urgent-alert";

        const head = document.createElement("div");
        head.className = "card-row-between";

        const badge = document.createElement("span");
        badge.className = "pill pill-urgent";
        badge.innerHTML =
          '<span class="material-symbols-outlined icon-filled" aria-hidden="true">emergency</span><span>Urgent alert</span>';

        const helpSpan = document.createElement("span");
        helpSpan.className = "text-label-lg";
        helpSpan.textContent = alert.helpline;

        head.append(badge, helpSpan);

        const title = document.createElement("h2");
        title.className = "text-title-lg";
        title.textContent = alert.title;

        const msg = document.createElement("p");
        msg.className = "text-body-md";
        msg.textContent = alert.message;

        const ackBtn = document.createElement("button");
        ackBtn.type = "button";
        ackBtn.className = "btn btn-urgent btn-full";
        ackBtn.innerHTML =
          '<span class="material-symbols-outlined icon-filled" aria-hidden="true">call</span><span>Acknowledge &amp; Call Amma</span>';
        ackBtn.addEventListener("click", async () => {
          await fetch(`/api/family/alerts/${alert.id}/acknowledge`, {
            method: "POST",
          });
          await loadFamilyScreen();
        });

        card.append(head, title, msg, ackBtn);
        sec.appendChild(card);
        familyMainEl.appendChild(sec);
      });
    }

    // Top Grid: Status + Weekly Metric
    const topGrid = document.createElement("div");
    topGrid.className = "family-top-grid section-stack";

    // 1. Status Card with plain-word screening reasons
    const statusSec = document.createElement("section");
    statusSec.setAttribute("aria-label", "Current status");
    const statusCard = document.createElement("article");
    statusCard.className = "card card-elevated";
    const isNeedsAttention = data.profile.status_badge !== "Doing well";
    const reasonsHtml =
      screening && screening.reasons && screening.reasons.length > 0
        ? `<ul class="reason-list">${screening.reasons
            .map((r) => `<li class="text-body-md">${escapeHtml(r)}</li>`)
            .join("")}</ul>`
        : "";
    statusCard.innerHTML = `
      <div class="card-row-between">
        <span class="text-label-lg text-muted">Status</span>
        <span class="pill ${isNeedsAttention ? "pill-urgent" : "pill-good"}">
          <span class="material-symbols-outlined icon-filled" aria-hidden="true">${
            isNeedsAttention ? "warning" : "check_circle"
          }</span>
          <span>${escapeHtml(data.profile.status_badge)}</span>
        </span>
      </div>
      <p class="text-body-md">${escapeHtml(data.profile.status_summary)}</p>
      ${reasonsHtml}
    `;
    statusSec.appendChild(statusCard);

    // 2. Real Human Interactions Hero Metric
    const heroSec = document.createElement("section");
    heroSec.setAttribute("aria-label", "Real human interactions this week");
    const heroCard = document.createElement("article");
    heroCard.className = "card card-hero";
    heroCard.innerHTML = `
      <span class="text-label-lg" style="color: var(--accent);">Real human interactions this week</span>
      <div class="hero-number-row">
        <span class="hero-big-number tabular-nums">${escapeHtml(
          String(data.metrics.weekly_total)
        )}</span>
        <span class="text-body-lg" style="color: var(--surface-variant);">${escapeHtml(
          data.metrics.unit_label
        )}</span>
      </div>
      <p class="text-body-md" style="color: var(--surface-variant);">${escapeHtml(
        data.metrics.breakdown_label
      )}</p>
    `;
    heroSec.appendChild(heroCard);

    topGrid.append(statusSec, heroSec);
    familyMainEl.appendChild(topGrid);

    // 3. 14-Day Wellbeing Trend Line + Baseline vs Today Signals
    const trendSec = document.createElement("section");
    trendSec.setAttribute("aria-label", "14-day wellbeing trend");
    const pathD = data.wellbeing_points
      .map((pt, i) => `${i === 0 ? "M" : "L"} ${pt.x} ${pt.y}`)
      .join(" ");
    const lastPt = data.wellbeing_points[data.wellbeing_points.length - 1] || {
      x: 308,
      y: 26,
    };
    const splitX = data.wellbeing_points[6]?.x ?? 148;

    const signalSummaryHtml = screening
      ? `
        <div class="signals-grid">
          <div class="signal-tile">
            <span class="text-body-md text-muted">Speaking pace</span>
            <strong class="text-title-lg tabular-nums">${screening.latest.wpm.toFixed(0)} wpm</strong>
            <span class="text-body-md text-muted">Baseline: ${screening.baseline.wpm.toFixed(0)} wpm</span>
          </div>
          <div class="signal-tile">
            <span class="text-body-md text-muted">Silence (pauses)</span>
            <strong class="text-title-lg tabular-nums">${Math.round(screening.latest.silence_share * 100)}%</strong>
            <span class="text-body-md text-muted">Baseline: ${Math.round(screening.baseline.silence_share * 100)}%</span>
          </div>
          <div class="signal-tile">
            <span class="text-body-md text-muted">Average loudness</span>
            <strong class="text-title-lg tabular-nums">${screening.latest.avg_loudness.toFixed(2)}</strong>
            <span class="text-body-md text-muted">Baseline: ${screening.baseline.avg_loudness.toFixed(2)}</span>
          </div>
          <div class="signal-tile">
            <span class="text-body-md text-muted">Word-mood (-1 to 1)</span>
            <strong class="text-title-lg tabular-nums">${screening.latest.mood_score >= 0 ? "+" : ""}${screening.latest.mood_score.toFixed(2)}</strong>
            <span class="text-body-md text-muted">Baseline: ${screening.baseline.mood_score >= 0 ? "+" : ""}${screening.baseline.mood_score.toFixed(2)}</span>
          </div>
        </div>
      `
      : "";

    const trendCard = document.createElement("article");
    trendCard.className = "card card-elevated";
    trendCard.innerHTML = `
      <header class="card-row-between">
        <h2 class="text-title-lg">14-day voice screening</h2>
        <span class="text-label-lg" style="color: ${
          isNeedsAttention ? "var(--error)" : "var(--primary)"
        };">${escapeHtml(
      isNeedsAttention ? "Declining vs baseline" : data.metrics.wellbeing_trend_label
    )}</span>
      </header>
      <div class="chart-box">
        <svg viewBox="0 0 320 110" class="chart-svg" role="img" aria-label="14-day voice screening trend showing days 1 to 7 baseline and days 8 to 14 declining">
          <line x1="8" y1="25" x2="312" y2="25" stroke="var(--outline-variant)" stroke-width="1" stroke-dasharray="4 4" opacity="0.5"></line>
          <line x1="8" y1="58" x2="312" y2="58" stroke="var(--outline-variant)" stroke-width="1" stroke-dasharray="4 4" opacity="0.5"></line>
          <line x1="8" y1="90" x2="312" y2="90" stroke="var(--outline-variant)" stroke-width="1" stroke-dasharray="4 4" opacity="0.5"></line>
          <line x1="${splitX}" y1="12" x2="${splitX}" y2="98" stroke="var(--accent)" stroke-width="2" stroke-dasharray="4 4"></line>
          <path d="${pathD}" fill="none" stroke="var(--primary)" stroke-width="4" stroke-linecap="round" stroke-linejoin="round"></path>
          <circle cx="${lastPt.x}" cy="${lastPt.y}" r="7" fill="${
            isNeedsAttention ? "var(--error)" : "var(--accent)"
          }"></circle>
          <circle cx="${lastPt.x}" cy="${lastPt.y}" r="3" fill="var(--on-primary)"></circle>
        </svg>
        <div class="chart-axis-row">
          <span class="text-body-md text-muted">Days 1–7 baseline</span>
          <span class="text-body-md text-muted">Days 8–14</span>
        </div>
      </div>
      ${signalSummaryHtml}
    `;
    trendSec.appendChild(trendCard);
    familyMainEl.appendChild(trendSec);

    // 4. Three Specific Nudges (generated from trend + topics she enjoys)
    const actionsSec = document.createElement("section");
    actionsSec.className = "section-stack";
    actionsSec.setAttribute("aria-label", "Suggested actions");
    const actionsHeading = document.createElement("h2");
    actionsHeading.className = "text-title-lg";
    actionsHeading.textContent = "Suggested nudges";
    actionsSec.appendChild(actionsHeading);

    const actionsGrid = document.createElement("div");
    actionsGrid.className = "actions-grid";

    data.actions.forEach((act) => {
      const card = document.createElement("article");
      card.className = "card card-action";

      const topicPill = document.createElement("span");
      topicPill.className = "pill pill-coming";
      topicPill.textContent = act.topic || "Connection";

      const p = document.createElement("p");
      p.className = "text-body-lg";
      p.textContent = act.prompt_text;

      const footer = document.createElement("footer");
      const btn = document.createElement("button");
      btn.type = "button";
      const variantClass =
        act.variant === "accent"
          ? "btn-accent"
          : act.variant === "outline"
          ? "btn-outline"
          : "btn-primary";
      btn.className = `btn btn-full ${variantClass}`;
      btn.dataset.nudgeDone = "true";
      btn.innerHTML = `
        <span class="material-symbols-outlined icon-filled" aria-hidden="true">${escapeHtml(
          act.icon_name
        )}</span>
        <span>${escapeHtml(act.button_label || "Done")}</span>
      `;

      btn.addEventListener("click", async () => {
        btn.disabled = true;
        try {
          const resLog = await fetch("/api/family/interactions", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
              interaction_type: act.interaction_type || "family_call",
              label: act.topic || "Family check-in",
            }),
          });
          if (!resLog.ok) {
            btn.disabled = false;
            return;
          }
          await loadFamilyScreen();
        } catch {
          btn.disabled = false;
        }
      });

      footer.appendChild(btn);
      card.append(topicPill, p, footer);
      actionsGrid.appendChild(card);
    });

    actionsSec.appendChild(actionsGrid);
    familyMainEl.appendChild(actionsSec);

    // 5. Privacy Note
    const privacyFooter = document.createElement("footer");
    privacyFooter.className = "card card-privacy";
    privacyFooter.innerHTML = `
      <span class="material-symbols-outlined icon-filled" style="color: var(--primary); font-size: 28px; flex-shrink: 0;" aria-hidden="true">lock</span>
      <p class="text-body-md">${escapeHtml(data.metrics.privacy_note)}</p>
    `;
    familyMainEl.appendChild(privacyFooter);
  }

  // Memory Keeper Renderer
  async function loadMemoriesScreen() {
    const res = await fetch("/api/memories");
    if (!res.ok) return;
    const data = await res.json();

    memoriesSubtitleEl.textContent = `${data.profile.name_en}’s life stories`;
    memoriesMainEl.innerHTML = "";

    data.memories.forEach((story) => {
      const card = document.createElement("article");
      card.className = "card card-elevated";
      card.innerHTML = `
        <header style="display:flex;flex-direction:column;gap:4px;">
          <span class="text-body-md tabular-nums" style="color: var(--primary);">${escapeHtml(
            story.date_label
          )}</span>
          <h2 class="text-title-lg">${escapeHtml(story.title_ta)}</h2>
        </header>
        <p class="text-body-lg">${escapeHtml(story.body_ta)}</p>
      `;
      memoriesMainEl.appendChild(card);
    });
  }

  if (keepsakeBtn) {
    keepsakeBtn.addEventListener("click", async () => {
      const link = document.createElement("a");
      link.href = "/api/memories/keepsake";
      link.download = "meenakshi-amma-keepsake.pdf";
      document.body.appendChild(link);
      link.click();
      link.remove();

      keepsakeBtn.setAttribute("aria-pressed", "true");
      keepsakeIcon.textContent = "check_circle";
      keepsakeLabel.textContent = "Keepsake book PDF ready";
    });
  }

  // Circles Renderer
  async function loadCirclesScreen() {
    const res = await fetch("/api/circles");
    if (!res.ok) return;
    const data = await res.json();

    circlesMainEl.innerHTML = "";

    const makeSection = (heading, items, cardVariant) => {
      const sec = document.createElement("section");
      sec.className = "section-stack";
      sec.setAttribute("aria-label", heading);

      const h2 = document.createElement("h2");
      h2.className = "text-title-lg";
      h2.textContent = heading;
      sec.appendChild(h2);

      items.forEach((item) => {
        const card = document.createElement("article");
        card.className = `card ${cardVariant}`;
        card.innerHTML = `
          <header style="display:flex;flex-direction:column;align-items:flex-start;gap:6px;">
            <h3 class="text-title-lg">${escapeHtml(item.title)}</h3>
            <span class="pill pill-coming">${escapeHtml(item.status_badge)}</span>
          </header>
          <p class="text-body-md text-muted">${escapeHtml(item.description)}</p>
        `;
        sec.appendChild(card);
      });
      return sec;
    };

    circlesMainEl.appendChild(
      makeSection("Peer groups", data.peer_groups, "card-elevated")
    );
    circlesMainEl.appendChild(
      makeSection("Local helpers", data.local_helpers, "card-action")
    );
  }

  function escapeHtml(str) {
    return String(str)
      .replaceAll("&", "&amp;")
      .replaceAll("<", "&lt;")
      .replaceAll(">", "&gt;")
      .replaceAll('"', "&quot;")
      .replaceAll("'", "&#39;");
  }

  function resolveRoute(pathname) {
    const cleaned = pathname.replace(/^\/+|\/+$/g, "").toLowerCase();
    return ROUTES.includes(cleaned) ? cleaned : "";
  }

  function renderPinDots() {
    seniorPinDots.forEach((dot, idx) => {
      dot.classList.toggle("is-filled", idx < seniorPin.length);
    });
  }

  function setAuthRoleView(role) {
    const isSenior = role === "senior";
    seniorLoginView.hidden = !isSenior;
    familyLoginView.hidden = isSenior;
    chooseSeniorBtn.className = isSenior ? "btn btn-primary" : "btn btn-outline";
    chooseFamilyBtn.className = !isSenior ? "btn btn-primary" : "btn btn-outline";
    chooseSeniorBtn.setAttribute("aria-pressed", String(isSenior));
    chooseFamilyBtn.setAttribute("aria-pressed", String(!isSenior));
  }

  function setFamilyAuthMode(mode) {
    familyAuthMode = mode === "signup" ? "signup" : "login";
    const isSignup = familyAuthMode === "signup";
    familySignupFields.hidden = !isSignup;
    tabFamilyLogin.classList.toggle("is-active", !isSignup);
    tabFamilySignup.classList.toggle("is-active", isSignup);
    tabFamilyLogin.setAttribute("aria-selected", String(!isSignup));
    tabFamilySignup.setAttribute("aria-selected", String(isSignup));
    familyAuthPassword.setAttribute(
      "autocomplete",
      isSignup ? "new-password" : "current-password"
    );
    applyFamilyTranslations();
    familyAuthError.hidden = true;
  }

  function applyFamilyTranslations() {
    const ta = familyLang === "ta";
    const setTxt = (id, enVal, taVal) => {
      const el = document.getElementById(id);
      if (el) el.textContent = ta ? taVal : enVal;
    };
    tabFamilyLogin.textContent = ta ? "உள்நுழை" : "Log in";
    tabFamilySignup.textContent = ta ? "பதிவு செய்" : "Sign up";
    setTxt("lbl-family-name", "Name", "பெயர்");
    setTxt("lbl-relationship", "Relationship to the senior", "உறவுமுறை");
    setTxt("lbl-senior-name", "Senior’s name (creates senior account)", "மூத்தவரின் பெயர்");
    setTxt("lbl-senior-phone", "Senior’s phone number", "மூத்தவரின் தொலைபேசி எண்");
    setTxt("lbl-link-code", "Or enter an existing 6-digit link code (optional)", "அல்லது 6-இலக்க இணைப்புக் குறியீடு (விருப்பம்)");
    setTxt("lbl-email", "Email", "மின்னஞ்சல்");
    setTxt("lbl-password", "Password", "கடவுச்சொல்");
    setTxt("lbl-privacy-footer", "You will see wellbeing trends, never conversations.", "நலன் போக்குகள் மட்டுமே தெரியும், உரையாடல்கள் அல்ல.");
    familyAuthSubmit.textContent =
      familyAuthMode === "signup"
        ? ta
          ? "பதிவு செய்"
          : "Sign up"
        : ta
        ? "உள்நுழை"
        : "Log in";
  }

  function startResendCountdown(btn, timerKind) {
    let seconds = 30;
    const clearOld = () => {
      if (timerKind === "senior" && seniorResendTimer) {
        clearInterval(seniorResendTimer);
        seniorResendTimer = null;
      }
      if (timerKind === "family" && familyResendTimer) {
        clearInterval(familyResendTimer);
        familyResendTimer = null;
      }
    };
    clearOld();
    if (!btn) return;
    btn.disabled = true;
    btn.textContent = `மீண்டும் அனுப்ப ${seconds} விநாடிகள்...`;
    const id = setInterval(() => {
      seconds -= 1;
      if (seconds <= 0) {
        clearOld();
        btn.disabled = false;
        btn.textContent = "OTP மீண்டும் அனுப்பு";
      } else {
        btn.textContent = `மீண்டும் அனுப்ப ${seconds} விநாடிகள்...`;
      }
    }, 1000);
    if (timerKind === "senior") seniorResendTimer = id;
    else familyResendTimer = id;
  }

  function setSeniorMode(mode) {
    seniorMode = mode === "pin" ? "pin" : "otp";
    const isPin = seniorMode === "pin";
    if (seniorOtpSection) seniorOtpSection.hidden = isPin;
    if (seniorPinSection) seniorPinSection.hidden = !isPin;

    if (isPin) {
      seniorLoginSubtitle.textContent = rememberedSenior
        ? `${rememberedSenior.name_ta} — உங்கள் PIN உள்ளிடவும்`
        : "உங்கள் PIN உள்ளிடவும்";
      if (seniorRememberedPill && rememberedSenior) {
        seniorRememberedText.textContent = `நினைவூட்டப்பட்ட சாதனம் (${rememberedSenior.phone_masked})`;
        seniorRememberedPill.hidden = false;
      } else if (seniorRememberedPill) {
        seniorRememberedPill.hidden = true;
      }
      if (seniorForgetDeviceBtn) {
        seniorForgetDeviceBtn.hidden = !rememberedSenior;
      }
    } else {
      seniorLoginSubtitle.textContent = "உங்கள் தொலைபேசி எண்ணில் OTP பெறவும்";
      if (seniorRememberedPill) seniorRememberedPill.hidden = true;
    }
  }

  function showAuthScreen(roleView = "senior", pushUrl = true) {
    currentUser = null;
    stopCurrentPlayback();
    appShellEl.hidden = true;
    appShellEl.classList.remove("is-talk-view");
    authShellEl.hidden = false;
    signupSuccessCard.hidden = true;
    familyAuthForm.hidden = false;
    seniorLoginError.hidden = true;
    familyAuthError.hidden = true;
    if (seniorOtpError) seniorOtpError.hidden = true;
    if (seniorOtpStatus) seniorOtpStatus.hidden = true;
    if (seniorOtpVerifyForm) seniorOtpVerifyForm.hidden = true;
    setSeniorMode(rememberedSenior ? "pin" : "otp");
    setAuthRoleView(roleView);
    if (pushUrl && window.location.pathname !== "/login") {
      window.history.pushState({}, "", "/login");
    }
  }

  async function enterAuthenticatedApp(authData, requestedRoute = "") {
    currentUser = authData;
    familyPhoneSkipped = false;
    authShellEl.hidden = true;
    appShellEl.hidden = false;

    const allowed = authData.allowed_tabs || [];
    const defaultRoute = authData.role === "senior" ? "talk" : "family";
    if (brandHomeLinkEl) {
      brandHomeLinkEl.href = `/${defaultRoute}`;
    }
    if (logoutLabelEl) {
      logoutLabelEl.textContent =
        authData.role === "senior" ? "வெளியேறு · Log out" : "Log out";
    }

    navLinks.forEach((link) => {
      const route = link.dataset.navRoute;
      link.hidden = !allowed.includes(route);
    });

    const target = allowed.includes(requestedRoute) ? requestedRoute : defaultRoute;
    await navigate(target, true);
  }

  async function bootstrapAuth() {
    try {
      const res = await fetch("/api/auth/me");
      if (!res.ok) {
        showAuthScreen("senior", false);
        return;
      }
      const data = await res.json();
      if (!data.authenticated) {
        rememberedSenior = data.remembered_senior || null;
        const params = new URLSearchParams(window.location.search);
        showAuthScreen(params.get("role") === "family" ? "family" : "senior", false);
        return;
      }
      const requested = resolveRoute(window.location.pathname);
      await enterAuthenticatedApp(data, requested);
    } catch {
      showAuthScreen("senior", false);
    }
  }

  async function navigate(route, pushHistory = true) {
    if (!currentUser) {
      showAuthScreen("senior", false);
      return;
    }
    const allowed = currentUser.allowed_tabs || [];
    const defaultRoute = currentUser.role === "senior" ? "talk" : "family";
    if (!allowed.includes(route)) {
      route = defaultRoute;
    }
    currentRoute = route;

    appShellEl?.classList.toggle("is-talk-view", route === "talk");

    screens.forEach((el, key) => {
      el.hidden = key !== route;
    });

    navLinks.forEach((link) => {
      if (!link.classList.contains("tab-link")) return;
      const isCurrent = link.dataset.navRoute === route;
      if (isCurrent) {
        link.setAttribute("aria-current", "page");
        link.scrollIntoView({
          block: "nearest",
          inline: "nearest",
        });
      } else {
        link.removeAttribute("aria-current");
      }
    });

    if (pushHistory) {
      const targetPath = `/${route}`;
      if (window.location.pathname !== targetPath) {
        window.history.pushState({ route }, "", targetPath);
      }
    }

    if (route === "talk") await loadTalkScreen();
    else if (route === "family") await loadFamilyScreen();
    else if (route === "memory-keeper") await loadMemoriesScreen();
    else if (route === "circles") await loadCirclesScreen();
  }

  // Auth event bindings
  chooseSeniorBtn?.addEventListener("click", () => setAuthRoleView("senior"));
  chooseFamilyBtn?.addEventListener("click", () => setAuthRoleView("family"));

  demoFillSeniorBtn?.addEventListener("click", () => {
    setAuthRoleView("senior");
    setSeniorMode("pin");
    seniorPhoneInput.value = "9840012345";
    seniorPin = "1234";
    renderPinDots();
    seniorLoginError.hidden = true;
  });

  seniorDemoLoginBtn?.addEventListener("click", async () => {
    setAuthRoleView("senior");
    setSeniorMode("pin");
    seniorPhoneInput.value = "9840012345";
    seniorPin = "1234";
    renderPinDots();
    seniorLoginForm?.requestSubmit();
  });

  seniorSwitchToPinBtn?.addEventListener("click", () => setSeniorMode("pin"));
  seniorSwitchToOtpBtn?.addEventListener("click", () => setSeniorMode("otp"));

  seniorForgetDeviceBtn?.addEventListener("click", async () => {
    await fetch("/api/auth/forget-device", { method: "POST" }).catch(() => {});
    rememberedSenior = null;
    seniorPhoneInput.value = "";
    seniorPin = "";
    renderPinDots();
    setSeniorMode("otp");
  });

  async function sendSeniorOtp() {
    seniorOtpError.hidden = true;
    seniorOtpStatus.hidden = true;
    const phone = seniorOtpPhone.value.trim();
    if (!phone) {
      seniorOtpError.textContent = "தொலைபேசி எண்ணை உள்ளிடவும்.";
      seniorOtpError.hidden = false;
      seniorOtpPhone.focus();
      return;
    }
    seniorSendOtpBtn.disabled = true;
    try {
      const e164 = await window.ThunaiFirebaseOtp.sendOtp(
        phone,
        "recaptcha-senior-container"
      );
      seniorOtpStatus.textContent = `${e164} எண்ணிற்கு OTP அனுப்பப்பட்டது.`;
      seniorOtpStatus.hidden = false;
      seniorOtpVerifyForm.hidden = false;
      startResendCountdown(seniorResendOtpBtn, "senior");
      seniorOtpCode.focus();
    } catch (err) {
      seniorOtpError.textContent = window.ThunaiFirebaseOtp.mapFirebaseErrorTamil(err);
      seniorOtpError.hidden = false;
    } finally {
      seniorSendOtpBtn.disabled = false;
    }
  }

  seniorOtpSendForm?.addEventListener("submit", async (ev) => {
    ev.preventDefault();
    await sendSeniorOtp();
  });

  seniorResendOtpBtn?.addEventListener("click", async () => {
    await sendSeniorOtp();
  });

  seniorOtpVerifyForm?.addEventListener("submit", async (ev) => {
    ev.preventDefault();
    seniorOtpError.hidden = true;
    const code = seniorOtpCode.value.trim();
    if (!/^\d{6}$/.test(code)) {
      seniorOtpError.textContent = "6-இலக்க OTP குறியீட்டை உள்ளிடவும்.";
      seniorOtpError.hidden = false;
      seniorOtpCode.focus();
      return;
    }
    seniorVerifyOtpBtn.disabled = true;
    try {
      const idToken = await window.ThunaiFirebaseOtp.confirmOtp(code);
      const res = await fetch("/api/auth/otp/senior", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ id_token: idToken }),
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) {
        seniorOtpError.textContent = data.detail || "OTP சரிபார்ப்பு தோல்வியடைந்தது.";
        seniorOtpError.hidden = false;
        return;
      }
      rememberedSenior = {
        name_ta: data.senior.name_ta,
        phone_masked: "******",
      };
      await enterAuthenticatedApp(data, "talk");
    } catch (err) {
      seniorOtpError.textContent = window.ThunaiFirebaseOtp.mapFirebaseErrorTamil(err);
      seniorOtpError.hidden = false;
    } finally {
      seniorVerifyOtpBtn.disabled = false;
    }
  });

  demoFillFamilyBtn?.addEventListener("click", () => {
    setAuthRoleView("family");
    setFamilyAuthMode("login");
    familyAuthEmail.value = "karthik@demo.com";
    familyAuthPassword.value = "demo1234";
    familyAuthError.hidden = true;
  });

  seniorKeypadBtns.forEach((btn) => {
    btn.addEventListener("click", () => {
      if (seniorPin.length < 4) {
        seniorPin += btn.dataset.pinKey;
        renderPinDots();
        seniorLoginError.hidden = true;
      }
    });
  });

  seniorPinBackspace?.addEventListener("click", () => {
    if (seniorPin.length > 0) {
      seniorPin = seniorPin.slice(0, -1);
      renderPinDots();
    }
  });

  document.addEventListener("keydown", (ev) => {
    if (authShellEl.hidden || seniorLoginView.hidden || seniorMode !== "pin") return;
    if (document.activeElement === seniorPhoneInput) return;
    if (/^[0-9]$/.test(ev.key) && seniorPin.length < 4) {
      seniorPin += ev.key;
      renderPinDots();
      seniorLoginError.hidden = true;
    } else if (ev.key === "Backspace" && seniorPin.length > 0) {
      seniorPin = seniorPin.slice(0, -1);
      renderPinDots();
    }
  });

  seniorHelpBtn?.addEventListener("click", () => {
    seniorHelpMsg.hidden = !seniorHelpMsg.hidden;
  });

  seniorLoginForm?.addEventListener("submit", async (ev) => {
    ev.preventDefault();
    seniorLoginError.hidden = true;
    const phone = seniorPhoneInput.value.trim();
    if (!phone && !rememberedSenior) {
      seniorLoginError.textContent = "தொலைபேசி எண்ணை உள்ளிடவும் (Enter phone number).";
      seniorLoginError.hidden = false;
      seniorPhoneInput.focus();
      return;
    }
    if (seniorPin.length !== 4) {
      seniorLoginError.textContent = "4-இலக்க PIN எண்ணை உள்ளிடவும் (Enter 4-digit PIN).";
      seniorLoginError.hidden = false;
      return;
    }

    try {
      const res = await fetch("/api/auth/login/senior", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ phone, pin: seniorPin }),
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) {
        seniorPin = "";
        renderPinDots();
        seniorLoginError.textContent = data.detail || "Login failed.";
        seniorLoginError.hidden = false;
        return;
      }
      seniorPin = "";
      renderPinDots();
      await enterAuthenticatedApp(data, "talk");
    } catch (err) {
      seniorLoginError.textContent = err.message;
      seniorLoginError.hidden = false;
    }
  });

  tabFamilyLogin?.addEventListener("click", () => setFamilyAuthMode("login"));
  tabFamilySignup?.addEventListener("click", () => setFamilyAuthMode("signup"));

  familyLangBtns.forEach((btn) => {
    btn.addEventListener("click", () => {
      familyLang = btn.dataset.familyLang;
      familyLangBtns.forEach((b) => {
        const active = b === btn;
        b.classList.toggle("is-active", active);
        b.setAttribute("aria-pressed", String(active));
      });
      applyFamilyTranslations();
    });
  });

  toggleFamilyPwBtn?.addEventListener("click", () => {
    const isHidden = familyAuthPassword.type === "password";
    familyAuthPassword.type = isHidden ? "text" : "password";
    familyPwIcon.textContent = isHidden ? "visibility_off" : "visibility";
    toggleFamilyPwBtn.setAttribute("aria-pressed", String(isHidden));
  });

  familyAuthForm?.addEventListener("submit", async (ev) => {
    ev.preventDefault();
    familyAuthError.hidden = true;
    const isSignup = familyAuthMode === "signup";
    const endpoint = isSignup ? "/api/auth/signup/family" : "/api/auth/login/family";
    const payload = isSignup
      ? {
          name: familyAuthName.value.trim(),
          relationship: familyRelationship.value,
          senior_name: signupSeniorName.value.trim(),
          senior_phone: signupSeniorPhone.value.trim(),
          link_code: familyLinkCode.value.trim(),
          email: familyAuthEmail.value.trim(),
          password: familyAuthPassword.value,
        }
      : {
          email: familyAuthEmail.value.trim(),
          password: familyAuthPassword.value,
        };

    try {
      const res = await fetch(endpoint, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) {
        familyAuthError.textContent = data.detail || "Authentication failed.";
        familyAuthError.hidden = false;
        return;
      }

      if (isSignup && data.generated_link_code && data.generated_pin) {
        generatedLinkCodeEl.textContent = data.generated_link_code;
        generatedSeniorPinEl.textContent = data.generated_pin;
        familyAuthForm.hidden = true;
        signupSuccessCard.hidden = false;
        continueAfterSignupBtn.onclick = () => enterAuthenticatedApp(data, "family");
        return;
      }
      await enterAuthenticatedApp(data, "family");
    } catch (err) {
      familyAuthError.textContent = err.message;
      familyAuthError.hidden = false;
    }
  });

  logoutBtn?.addEventListener("click", async () => {
    await fetch("/api/auth/logout", { method: "POST" }).catch(() => {});
    const lastRole = currentUser?.role || "senior";
    await bootstrapAuth();
    if (!currentUser) {
      showAuthScreen(lastRole, true);
    }
  });

  // Optional Family Phone OTP Verification
  familyPhoneSkipBtn?.addEventListener("click", () => {
    familyPhoneSkipped = true;
    if (familyPhoneVerifyCard) familyPhoneVerifyCard.hidden = true;
  });

  async function sendFamilyOtp() {
    familyOtpError.hidden = true;
    familyOtpStatus.hidden = true;
    const phone = familyOtpPhone.value.trim();
    if (!phone) {
      familyOtpError.textContent = "தொலைபேசி எண்ணை உள்ளிடவும் (Enter phone number).";
      familyOtpError.hidden = false;
      return;
    }
    familySendOtpBtn.disabled = true;
    try {
      const e164 = await window.ThunaiFirebaseOtp.sendOtp(
        phone,
        "recaptcha-family-container"
      );
      familyOtpStatus.textContent = `OTP sent to ${e164}.`;
      familyOtpStatus.hidden = false;
      familyOtpVerifyForm.hidden = false;
      startResendCountdown(familyResendOtpBtn, "family");
      familyOtpCode.focus();
    } catch (err) {
      familyOtpError.textContent = window.ThunaiFirebaseOtp.mapFirebaseErrorTamil(err);
      familyOtpError.hidden = false;
    } finally {
      familySendOtpBtn.disabled = false;
    }
  }

  familyOtpSendForm?.addEventListener("submit", async (ev) => {
    ev.preventDefault();
    await sendFamilyOtp();
  });

  familyResendOtpBtn?.addEventListener("click", async () => {
    await sendFamilyOtp();
  });

  familyOtpVerifyForm?.addEventListener("submit", async (ev) => {
    ev.preventDefault();
    familyOtpError.hidden = true;
    const code = familyOtpCode.value.trim();
    if (!/^\d{6}$/.test(code)) {
      familyOtpError.textContent = "6-இலக்க OTP குறியீட்டை உள்ளிடவும்.";
      familyOtpError.hidden = false;
      return;
    }
    try {
      const idToken = await window.ThunaiFirebaseOtp.confirmOtp(code);
      const res = await fetch("/api/auth/otp/family/verify", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ id_token: idToken }),
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) {
        familyOtpError.textContent = data.detail || "OTP verification failed.";
        familyOtpError.hidden = false;
        return;
      }
      if (currentUser?.user) {
        currentUser.user.phone_verified = true;
        currentUser.user.verified_phone = data.verified_phone;
      }
      familyPhoneVerifyCard.hidden = true;
    } catch (err) {
      familyOtpError.textContent = window.ThunaiFirebaseOtp.mapFirebaseErrorTamil(err);
      familyOtpError.hidden = false;
    }
  });

  brandHomeLinkEl?.addEventListener("click", (ev) => {
    ev.preventDefault();
    if (!currentUser) return;
    navigate(currentUser.role === "senior" ? "talk" : "family", true);
  });

  navLinks.forEach((link) => {
    link.addEventListener("click", (ev) => {
      ev.preventDefault();
      navigate(link.dataset.navRoute, true);
    });
  });

  window.addEventListener("popstate", () => {
    if (!currentUser) return;
    navigate(resolveRoute(window.location.pathname), false);
  });

  if (resetDemoBtn) {
    resetDemoBtn.addEventListener("click", async () => {
      resetDemoBtn.disabled = true;
      try {
        const res = await fetch("/api/demo/reset", { method: "POST" });
        if (res.ok) {
          stopCurrentPlayback();
          if (keepsakeBtn) {
            keepsakeBtn.setAttribute("aria-pressed", "false");
            keepsakeIcon.textContent = "menu_book";
            keepsakeLabel.textContent = "Download keepsake book";
          }
          if (currentUser && currentUser.senior?.id === 1) {
            await navigate(currentRoute, false);
          } else {
            await bootstrapAuth();
          }
        }
      } finally {
        resetDemoBtn.disabled = false;
      }
    });
  }

  // Initial auth bootstrap
  bootstrapAuth();
})();
