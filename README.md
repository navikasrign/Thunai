# Thunai (துணை) — Elder Voice Companion

A calm, high-contrast Tamil voice companion web app for elderly users and their families, built with **FastAPI**, **SQLite**, plain **HTML/CSS/JavaScript**, **Firebase Phone Authentication**, and **Google Gemini** (`gemini-3.8-flash` and `gemini-3.8-flash-tts`).

## Features
- **Authentication & Role Isolation**:
  - **Senior Login**: First-time phone OTP via Firebase Phone Auth (`RecaptchaVerifier` + `signInWithPhoneNumber`) or Demo mode fallback; remembers the device with a signed `HttpOnly` cookie for returning 4-digit PIN logins. Sees only **Talk** and **Memory Keeper**.
  - **Family Login & Sign-up**: Email/password login + optional **"Verify phone"** OTP step; sign-up creates a linked senior account with a 6-digit link code and 4-digit PIN. Sees only **Family**, **Memory Keeper**, and **Circles**.
  - `bcrypt` PIN/password hashing, 1-minute lockout after 5 wrong login attempts, and backend RBAC + URL blocking (`403 Forbidden`).
- **Talk**: Voice recording via `MediaRecorder` + typed-message backup, spoken Tamil replies (`speechSynthesis` Tamil voice with `gemini-3.8-flash-tts` fallback), `offline demo` fallback when Gemini is unavailable, Tamil life-story consent before saving, and Tele-MANAS `14416` crisis support with non-quoting urgent family alerts.
- **Family**: 14-day personal-baseline voice screening (`wpm`, silence share, loudness, word-mood), plain-word status explanations (*"This is screening, not diagnosis."*), Dependency Guard warning, real human interaction counter, and 3 topic-driven nudges with **"Done"** logging. Never exposes raw transcripts.
- **Memory Keeper**: Displays consented Tamil life-story cards and exports a printable keepsake PDF with embedded `Noto Sans Tamil`.
- **Circles**: Upcoming peer groups and local neighborhood helpers.

## Setup & Run

1. **Install dependencies**:
   ```bash
   pip install -r requirements.txt
   ```

2. **Configure environment variables**:
   Copy `.env.example` to `.env` and fill in your secrets (never commit `.env`):
   ```env
   APP_SECRET_KEY=replace-with-random-64-char-hex-secret
   DATABASE_PATH=./thunai.db
   SESSION_COOKIE_NAME=thunai_session
   SESSION_TTL_HOURS=24
   DEVICE_COOKIE_NAME=thunai_device
   DEVICE_TTL_DAYS=30

   # Optional: Firebase Phone Auth Web SDK config
   FIREBASE_API_KEY=your-firebase-web-api-key
   FIREBASE_AUTH_DOMAIN=your-project.firebaseapp.com
   FIREBASE_PROJECT_ID=your-project-id
   FIREBASE_APP_ID=your-firebase-app-id

   # Optional: Google Gemini API
   GEMINI_API_KEY=your-gemini-api-key-here
   GEMINI_MODEL=gemini-3.8-flash
   GEMINI_TTS_MODEL=gemini-3.8-flash-tts
   GEMINI_TTS_VOICE=Kore
   ```

3. **Configure Firebase Test Phone Numbers (No Real SMS Needed)**:
   In the [Firebase Console](https://console.firebase.google.com/) → **Authentication** → **Sign-in method** → **Phone**:
   1. Enable the **Phone** provider.
   2. Add `localhost` and `127.0.0.1` under **Authentication → Settings → Authorized domains**.
   3. Expand **Phone numbers for testing** and add these test numbers with fixed 6-digit OTP codes:
      - `+91 98400 12345` → Verification code: `123456` (Demo Senior: Meenakshi)
      - `+91 98400 99887` → Verification code: `654321` (Optional Family / new senior testing)

4. **Start the server**:
   ```bash
   python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
   ```

5. **Open in browser**:
   Visit `http://127.0.0.1:8000`. If Firebase keys are not set in `.env`, click **Demo mode login** on the login screen:
   - **Senior Demo**: Phone `9840012345`, PIN `1234`
   - **Family Demo**: `karthik@demo.com` / `demo1234`
