/* Modular Firebase Web SDK (v13.5.1) Phone OTP helper */
(function () {
  "use strict";

  const SDK_BASE = "https://www.gstatic.com/firebasejs/13.5.1";
  let firebaseConfigured = false;
  let firebaseApp = null;
  let firebaseAuth = null;
  let authModule = null;
  const verifiers = new Map();
  let activeConfirmation = null;

  async function init() {
    if (firebaseAuth) return true;
    const res = await fetch("/api/auth/firebase-config");
    if (!res.ok) return false;
    const data = await res.json();
    if (!data.configured || !data.config) {
      firebaseConfigured = false;
      return false;
    }

    const appMod = await import(`${SDK_BASE}/firebase-app.js`);
    authModule = await import(`${SDK_BASE}/firebase-auth.js`);

    firebaseApp = appMod.initializeApp(data.config);
    firebaseAuth = authModule.getAuth(firebaseApp);
    firebaseAuth.languageCode = "ta";
    firebaseConfigured = true;
    return true;
  }

  function formatE164(rawPhone) {
    const trimmed = String(rawPhone || "").trim();
    if (trimmed.startsWith("+")) {
      return "+" + trimmed.slice(1).replace(/\D/g, "");
    }
    const digits = trimmed.replace(/\D/g, "");
    if (digits.length === 10) return `+91${digits}`;
    if (digits.length === 12 && digits.startsWith("91")) return `+${digits}`;
    return `+${digits}`;
  }

  function mapFirebaseErrorTamil(error) {
    const code = (error && error.code) || "";
    if (code === "auth/invalid-verification-code") {
      return "தவறான OTP குறியீடு. மீண்டும் சரிபார்க்கவும்.";
    }
    if (code === "auth/code-expired") {
      return "OTP காலாவதியாகிவிட்டது. புதிய OTP பெறவும்.";
    }
    if (code === "auth/too-many-requests") {
      return "அதிக முறை தவறாக முயற்சித்துவிட்டீர்கள். சிறிது நேரம் கழித்து முயற்சிக்கவும்.";
    }
    if (code === "auth/invalid-phone-number") {
      return "சரியான தொலைபேசி எண்ணை உள்ளிடவும் (+91...).";
    }
    if (code === "auth/missing-verification-code") {
      return "6-இலக்க OTP குறியீட்டை உள்ளிடவும்.";
    }
    if (code === "auth/quota-exceeded") {
      return "OTP வரம்பு முடிந்துவிட்டது. Demo mode மூலம் உள்நுழையலாம்.";
    }
    if (code === "firebase/not-configured") {
      return "Firebase Phone Auth இன்னும் .env கோப்பில் அமைக்கப்படவில்லை. Demo mode மூலம் உள்நுழையவும்.";
    }
    return (error && error.message) || "OTP சரிபார்ப்பு தோல்வியடைந்தது.";
  }

  function ensureVerifier(containerId) {
    if (verifiers.has(containerId)) {
      return verifiers.get(containerId);
    }
    const verifier = new authModule.RecaptchaVerifier(
      firebaseAuth,
      containerId,
      { size: "invisible" }
    );
    verifiers.set(containerId, verifier);
    return verifier;
  }

  async function sendOtp(rawPhone, containerId) {
    const ready = await init();
    if (!ready) {
      const err = new Error("Firebase Phone Auth is not configured in .env.");
      err.code = "firebase/not-configured";
      throw err;
    }
    const e164 = formatE164(rawPhone);
    const verifier = ensureVerifier(containerId);
    activeConfirmation = await authModule.signInWithPhoneNumber(
      firebaseAuth,
      e164,
      verifier
    );
    return e164;
  }

  async function confirmOtp(code) {
    if (!activeConfirmation) {
      const err = new Error("OTP அனுப்பப்பட்ட பிறகு சரிபார்க்கவும்.");
      err.code = "auth/missing-verification-code";
      throw err;
    }
    const cred = await activeConfirmation.confirm(String(code || "").trim());
    return await cred.user.getIdToken();
  }

  window.ThunaiFirebaseOtp = {
    init,
    isConfigured: () => firebaseConfigured,
    formatE164,
    sendOtp,
    confirmOtp,
    mapFirebaseErrorTamil,
  };
})();
