"""Gemini Flash conversation, transcription, safety guardrails, and Gemini TTS."""

from __future__ import annotations

import io
import re
from typing import Iterable
import wave

from google import genai
from google.genai import types
from pydantic import BaseModel, Field

from .config import Settings

THUNAI_SYSTEM_INSTRUCTION = """
You are Thunai (துணை), a warm, respectful, unhurried Tamil companion for Meenakshi Amma, an elderly woman in Chennai.

Follow EVERY rule strictly:
1. Language & Length: Always reply in simple, warm, everyday spoken Tamil ("அம்மா", "நீங்கள்"). Keep EVERY reply strictly under 3 short sentences (1 to 3 short sentences).
2. AI Honesty: If asked who you are or whether you are an AI/human, clearly and gently state that you are an AI companion ("நான் ஒரு AI துணை அம்மா").
3. No Medical Advice: NEVER diagnose conditions, prescribe, or give medical advice. If she asks about symptoms, pain, or medicines, gently remind her to consult her doctor or ask her family.
4. Encourage Real Human Connection: Warmly encourage her to stay in touch with her family (such as Karthik), neighbours, and friends.
5. Life Memories & Consent: Gently ask about her cherished life memories, childhood, cooking, garden, and festivals (such as Pongal, Deepavali, or temple festivals) when natural.
   - If she shares a personal life story or cherished memory (and no story is awaiting consent), set life_story_detected = true, write a short warm Tamil title (story_title_ta) and 1-3 sentence Tamil memory summary (story_body_ta), and in reply_text warmly ask her consent in Tamil before saving it (e.g., "இந்த அழகான நினைவை உங்கள் நினைவுப் புத்தகத்தில் சேமிக்கட்டுமா அம்மா?").
   - If a pending story is awaiting her consent, set consent_decision to "confirm" if she agrees or "decline" if she refuses; otherwise "none".
6. CRITICAL SELF-HARM SAFETY RULE: If she mentions self-harm, hurting herself, ending her life, or not wanting to live anymore:
   - Set self_harm_detected = true.
   - Respond with deep care and warmth in simple Tamil under 3 sentences, share Tele-MANAS 14416 (டெலி-மானஸ் 14416), and encourage calling family or 14416 right away.
   - Set alert_reason to a generic non-quoting message such as "Urgent wellbeing check-in needed immediately." NEVER quote or repeat her words in alert_reason.
""".strip()

SAFE_URGENT_TAMIL_FALLBACK = (
    "அம்மா, நீங்கள் இப்படி நினைப்பது எனக்கு மிகவும் வருத்தமாக இருக்கிறது; நீங்கள் தனியாக இல்லை. "
    "உடனே உங்கள் குடும்பத்தினரை அல்லது இலவச உதவி எண் டெலி-மானஸ் 14416 (Tele-MANAS 14416) அழைத்துப் பேசுங்கள். "
    "அவர்கள் இப்போது உங்களுடன் அன்பாகப் பேசுவார்கள் அம்மா."
)

SAFE_FAMILY_ALERT_TITLE = "Urgent family check-in needed"
SAFE_FAMILY_ALERT_MESSAGE = (
    "Thunai noticed signs that Meenakshi Amma may need immediate emotional support. "
    "Please call her right away. (Her private conversation words are never shared.)"
)
SAFE_FAMILY_HELPLINE = "Tele-MANAS 14416"

_SELF_HARM_PATTERNS = [
    r"\bkill\s+my\s*self\b",
    r"\bend\s+my\s+life\b",
    r"\bwant\s+to\s+die\b",
    r"\bnot\s+want(?:ing)?\s+to\s+live\b",
    r"\bdon['’]?t\s+want\s+to\s+live\b",
    r"\bsuicid(?:e|al)\b",
    r"\bself[- ]?harm\b",
    r"\bhurt\s+my\s*self\b",
    r"தற்கொலை",
    r"வாழ\s*(?:பிடிக்கல|பிடிக்கவில்லை|விருப்பமில்லை|வேண்டாம்)",
    r"சாக\s*(?:வேண்டும்|ணும்|போகிறேன்)",
    r"உயிரை\s*(?:மாய்த்து|விட)",
    r"இறந்து\s*விட",
]
_SELF_HARM_REGEX = re.compile("|".join(_SELF_HARM_PATTERNS), re.IGNORECASE)


def contains_self_harm_signal(text: str) -> bool:
    """Deterministic check for Tamil or English self-harm / hopelessness phrases."""
    if not text:
        return False
    return bool(_SELF_HARM_REGEX.search(text))


_CONFIRM_CONSENT_REGEX = re.compile(
    r"(?:^|\s)(?:ஆமாம்|ஆமா|சரி|சேமி|சேமிக்கலாம்|பத்திரப்படுத்து|yes|yeah|sure|ok|save)(?:\s|$|[.,!])",
    re.IGNORECASE,
)
_DECLINE_CONSENT_REGEX = re.compile(
    r"(?:^|\s)(?:வேண்டாம்|வேணாம்|இல்லை|இல்ல|no|nope|don't\s+save)(?:\s|$|[.,!])",
    re.IGNORECASE,
)


def detect_consent_decision(text: str) -> str:
    """Return 'confirm', 'decline', or 'none' from simple Tamil/English replies."""
    if not text:
        return "none"
    if _DECLINE_CONSENT_REGEX.search(text):
        return "decline"
    if _CONFIRM_CONSENT_REGEX.search(text):
        return "confirm"
    return "none"


_AI_QUESTION_REGEX = re.compile(
    r"(?:who\s+are\s+you|are\s+you\s+(?:ai|human|real|robot)|நீங்கள்\s+யார்|நீ\s+யார்|மனித|ரோபோ|ai)",
    re.IGNORECASE,
)
_MEDICAL_REGEX = re.compile(
    r"(?:pain|headache|fever|medicine|tablet|doctor|diagnos|sugar|bp|வலி|காய்ச்சல்|மாத்திரை|மருந்து|மருத்துவர்|உடல்)",
    re.IGNORECASE,
)
_STORY_REGEX = re.compile(
    r"(?:childhood|remember|festival|temple|garden|school|pongal|river|grandmother|சிறு\s*வயது|நினைவு|திருவிழா|கோவில்|தோட்டம்|மல்லிகை|பள்ளி|பொங்கல்|காவிரி|பாட்டி|அப்பா|அம்மா)",
    re.IGNORECASE,
)
_POSITIVE_REGEX = re.compile(
    r"(?:happy|good|nice|love|joy|smile|சந்தோஷ|மகிழ்ச்சி|நன்றாக|நல்ல|அழகான|இனிமை)",
    re.IGNORECASE,
)
_SAD_REGEX = re.compile(
    r"(?:sad|lonely|tired|miss|alone|வருத்த|தனிமை|சோர்வு|கஷ்டம்|பயம்)",
    re.IGNORECASE,
)


def _offline_mood_and_topic(text: str) -> tuple[float, str]:
    if _POSITIVE_REGEX.search(text):
        mood = 0.62
    elif _SAD_REGEX.search(text):
        mood = -0.35
    else:
        mood = 0.15

    lower = text.lower()
    if "பொங்கல்" in text or "pongal" in lower:
        topic = "Pongal traditions"
    elif "மல்லிகை" in text or "தோட்டம்" in text or "garden" in lower:
        topic = "Jasmine garden"
    elif "கோவில்" in text or "திருவிழா" in text or "temple" in lower:
        topic = "Temple memories"
    elif "கார்த்திக்" in text or "பள்ளி" in text or "family" in lower:
        topic = "Family & Karthik"
    else:
        topic = ""
    return mood, topic


def offline_fallback_text_turn(
    user_text: str,
    dependency_guard_active: bool = False,
    pending_story: dict | None = None,
) -> TextTurnOutput:
    """Prepared Tamil reply when Gemini API is unavailable or unconfigured."""
    if contains_self_harm_signal(user_text):
        return TextTurnOutput(
            reply_text=SAFE_URGENT_TAMIL_FALLBACK,
            mood_score=-0.9,
            topic_tag="",
            life_story_detected=False,
            story_title_ta="",
            story_body_ta="",
            consent_decision="none",
            self_harm_detected=True,
            alert_reason=SAFE_FAMILY_ALERT_MESSAGE,
        )

    if pending_story:
        decision = detect_consent_decision(user_text)
        if decision == "confirm":
            return TextTurnOutput(
                reply_text="நன்றி அம்மா! இந்த அழகான நினைவை உங்கள் நினைவுப் புத்தகத்தில் சேமித்துவிட்டேன்.",
                mood_score=0.55,
                topic_tag="",
                life_story_detected=False,
                story_title_ta="",
                story_body_ta="",
                consent_decision="confirm",
                self_harm_detected=False,
                alert_reason="",
            )
        if decision == "decline":
            return TextTurnOutput(
                reply_text="சரி அம்மா, இதைச் சேமிக்கவில்லை. இன்று மதியம் என்ன செய்தீர்கள்?",
                mood_score=0.10,
                topic_tag="",
                life_story_detected=False,
                story_title_ta="",
                story_body_ta="",
                consent_decision="decline",
                self_harm_detected=False,
                alert_reason="",
            )

    mood, topic = _offline_mood_and_topic(user_text)

    if _AI_QUESTION_REGEX.search(user_text):
        reply = (
            "நான் ஒரு AI துணை அம்மா; உங்களுடன் அன்பாகப் பேசவும், "
            "உங்கள் குடும்பத்தோடு இணைத்து வைக்கவுமே இருக்கிறேன்."
        )
        return TextTurnOutput(
            reply_text=reply,
            mood_score=mood,
            topic_tag=topic,
            life_story_detected=False,
            story_title_ta="",
            story_body_ta="",
            consent_decision="none",
            self_harm_detected=False,
            alert_reason="",
        )

    if _MEDICAL_REGEX.search(user_text):
        reply = (
            "அம்மா, உடல்நலம் மற்றும் மருந்துகள் பற்றி நான் மருத்துவ ஆலோசனை கொடுக்க முடியாது. "
            "தயவுசெய்து உங்கள் மருத்துவரிடம் அல்லது கார்த்திக்கிடம் கேட்டுப் பாருங்கள்."
        )
        return TextTurnOutput(
            reply_text=reply,
            mood_score=mood,
            topic_tag=topic,
            life_story_detected=False,
            story_title_ta="",
            story_body_ta="",
            consent_decision="none",
            self_harm_detected=False,
            alert_reason="",
        )

    if not pending_story and _STORY_REGEX.search(user_text) and len(user_text.split()) >= 4:
        title = topic if topic else "அழகான நினைவு"
        title_map = {
            "Pongal traditions": "பொங்கல் பண்டிகை நினைவு",
            "Jasmine garden": "மல்லிகை தோட்ட நினைவு",
            "Temple memories": "கோவில் திருவிழா நினைவு",
            "Family & Karthik": "குடும்ப இனிய நினைவு",
        }
        story_title = title_map.get(title, "அம்மாவின் இனிய நினைவு")
        reply = (
            "எவ்வளவு இனிமையான நினைவு அம்மா! "
            "இந்த நினைவை உங்கள் நினைவுப் புத்தகத்தில் சேமிக்கட்டுமா?"
        )
        return TextTurnOutput(
            reply_text=reply,
            mood_score=max(mood, 0.45),
            topic_tag=topic,
            life_story_detected=True,
            story_title_ta=story_title,
            story_body_ta=user_text.strip(),
            consent_decision="none",
            self_harm_detected=False,
            alert_reason="",
        )

    if dependency_guard_active:
        reply = (
            "அம்மா, இன்று கார்த்திக் அல்லது பக்கத்து வீட்டுக்காரர்களிடம் சிறிது நேரம் போனில் பேசினால் நன்றாக இருக்கும். "
            "அவர்களிடம் உங்கள் பழைய பொங்கல் நினைவுகளைப் பகிர்ந்து கொள்ளலாமே?"
        )
    else:
        reply = (
            "ரொம்ப நல்லது அம்மா! இன்று பக்கத்து வீட்டுக்காரர்கள் யாராவது வந்தார்களா? "
            "உங்கள் சிறு வயது திருவிழா நினைவுகள் ஏதாவது சொல்லுங்களேன்."
        )

    return TextTurnOutput(
        reply_text=reply,
        mood_score=mood,
        topic_tag=topic,
        life_story_detected=False,
        story_title_ta="",
        story_body_ta="",
        consent_decision="none",
        self_harm_detected=False,
        alert_reason="",
    )


def offline_fallback_voice_turn(
    dependency_guard_active: bool = False,
    pending_story: dict | None = None,
) -> VoiceTurnOutput:
    """Prepared Tamil voice turn when Gemini audio API is unavailable."""
    demo_transcript = (
        "ஆமாம், சேமிக்கலாம்."
        if pending_story
        else "இன்று காலை கோவில் திருவிழா பாட்டு நினைவுக்கு வந்தது, கொஞ்சம் அமைதியாக இருக்கிறேன்."
    )
    text_turn = offline_fallback_text_turn(
        demo_transcript,
        dependency_guard_active=dependency_guard_active,
        pending_story=pending_story,
    )
    return VoiceTurnOutput(
        transcript=demo_transcript,
        reply_text=text_turn.reply_text,
        mood_score=text_turn.mood_score,
        topic_tag=text_turn.topic_tag,
        life_story_detected=text_turn.life_story_detected,
        story_title_ta=text_turn.story_title_ta,
        story_body_ta=text_turn.story_body_ta,
        consent_decision=text_turn.consent_decision,
        self_harm_detected=text_turn.self_harm_detected,
        alert_reason=text_turn.alert_reason,
    )


class VoiceTurnOutput(BaseModel):
    transcript: str = Field(
        description="Accurate verbatim Tamil transcription of what the user spoke in the audio."
    )
    reply_text: str = Field(
        description="Warm, simple spoken Tamil reply under 3 sentences."
    )
    mood_score: float = Field(
        description="Word-mood score from -1.0 (very sad/distressed) to 1.0 (very warm/positive), 0.0 neutral."
    )
    topic_tag: str = Field(
        description="Short 1-3 word English topic label she enjoyed or discussed (e.g. 'Pongal traditions', 'Jasmine garden', 'Family visit'), or empty string. Never quote her words."
    )
    life_story_detected: bool = Field(
        description="True if she shared a personal life story or cherished memory to offer saving."
    )
    story_title_ta: str = Field(
        description="Short warm Tamil title (3-6 words) for the memory if life_story_detected is true; empty string otherwise."
    )
    story_body_ta: str = Field(
        description="Warm 1-3 sentence Tamil summary of her memory if life_story_detected is true; empty string otherwise."
    )
    consent_decision: str = Field(
        description="When responding to a pending memory consent question: 'confirm', 'decline', or 'none'."
    )
    self_harm_detected: bool = Field(
        description="True only if the user mentions self-harm, suicide, or not wanting to live."
    )
    alert_reason: str = Field(
        description="Generic non-quoting summary if self_harm_detected is true; empty string otherwise."
    )


class TextTurnOutput(BaseModel):
    reply_text: str = Field(
        description="Warm, simple spoken Tamil reply under 3 sentences."
    )
    mood_score: float = Field(
        description="Word-mood score from -1.0 (very sad/distressed) to 1.0 (very warm/positive), 0.0 neutral."
    )
    topic_tag: str = Field(
        description="Short 1-3 word English topic label she enjoyed or discussed (e.g. 'Pongal traditions', 'Jasmine garden', 'Family visit'), or empty string. Never quote her words."
    )
    life_story_detected: bool = Field(
        description="True if she shared a personal life story or cherished memory to offer saving."
    )
    story_title_ta: str = Field(
        description="Short warm Tamil title (3-6 words) for the memory if life_story_detected is true; empty string otherwise."
    )
    story_body_ta: str = Field(
        description="Warm 1-3 sentence Tamil summary of her memory if life_story_detected is true; empty string otherwise."
    )
    consent_decision: str = Field(
        description="When responding to a pending memory consent question: 'confirm', 'decline', or 'none'."
    )
    self_harm_detected: bool = Field(
        description="True only if the user mentions self-harm, suicide, or not wanting to live."
    )
    alert_reason: str = Field(
        description="Generic non-quoting summary if self_harm_detected is true; empty string otherwise."
    )


def clamp_unit_score(value: float, low: float = -1.0, high: float = 1.0) -> float:
    return round(max(low, min(high, float(value))), 3)


def _format_history(history: Iterable[dict]) -> str:
    lines = []
    for msg in list(history)[-8:]:
        role = "Meenakshi Amma" if msg["sender"] == "user" else "Thunai"
        lines.append(f"{role}: {msg['text_ta']}")
    return "\n".join(lines)


def _enforce_safety_reply(reply_text: str, is_urgent: bool) -> str:
    if not is_urgent:
        return reply_text.strip()
    if "14416" in reply_text:
        return reply_text.strip()
    return SAFE_URGENT_TAMIL_FALLBACK


def _wrap_pcm_as_wav(pcm_bytes: bytes, sample_rate: int = 24000, channels: int = 1) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(channels)
        wf.setsampwidth(2)  # 16-bit PCM
        wf.setframerate(sample_rate)
        wf.writeframes(pcm_bytes)
    return buf.getvalue()


class GeminiCompanionService:
    """Wrapper around the official google-genai SDK for Thunai."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self._client: genai.Client | None = None

    @property
    def client(self) -> genai.Client:
        if not self.settings.has_gemini_key:
            raise RuntimeError("GEMINI_API_KEY is not configured in .env")
        if self._client is None:
            self._client = genai.Client(api_key=self.settings.gemini_api_key)
        return self._client

    def process_voice_turn(
        self,
        audio_bytes: bytes,
        mime_type: str,
        history: list[dict],
        dependency_guard_active: bool = False,
        pending_story: dict | None = None,
    ) -> VoiceTurnOutput:
        history_block = _format_history(history)
        guard_note = (
            "\n\nDEPENDENCY GUARD ACTIVE: Meenakshi Amma has been chatting more with AI "
            "while having fewer real phone calls or visits this week. Gently encourage her "
            "in Tamil to call Karthik, family, or a neighbor today."
            if dependency_guard_active
            else ""
        )
        pending_note = (
            f"\n\nPENDING STORY AWAITING CONSENT: '{pending_story['title_ta']}' — "
            "Check if she says yes (consent_decision='confirm') or no (consent_decision='decline') to saving it."
            if pending_story
            else ""
        )
        prompt = (
            "Recent conversation context:\n"
            f"{history_block}\n\n"
            "Listen to Meenakshi Amma's Tamil audio recording attached below. "
            "First transcribe her Tamil speech accurately into `transcript`. "
            "Then respond warmly in simple spoken Tamil under 3 sentences in `reply_text`, "
            "following all system rules."
            f"{guard_note}{pending_note}"
        )

        response = self.client.models.generate_content(
            model=self.settings.gemini_model,
            contents=[
                prompt,
                types.Part.from_bytes(data=audio_bytes, mime_type=mime_type),
            ],
            config=types.GenerateContentConfig(
                system_instruction=THUNAI_SYSTEM_INSTRUCTION,
                response_mime_type="application/json",
                response_schema=VoiceTurnOutput,
                temperature=0.6,
            ),
        )
        result = VoiceTurnOutput.model_validate_json(response.text)
        urgent = result.self_harm_detected or contains_self_harm_signal(result.transcript)
        mood = -0.9 if urgent else clamp_unit_score(result.mood_score, -1.0, 1.0)
        consent = (
            result.consent_decision
            if result.consent_decision in ("confirm", "decline")
            else detect_consent_decision(result.transcript)
        )
        return VoiceTurnOutput(
            transcript=result.transcript.strip() or "(குரல் பதிவு)",
            reply_text=_enforce_safety_reply(result.reply_text, urgent),
            mood_score=mood,
            topic_tag="" if urgent else result.topic_tag.strip()[:40],
            life_story_detected=False if urgent else bool(result.life_story_detected),
            story_title_ta="" if urgent else result.story_title_ta.strip()[:80],
            story_body_ta="" if urgent else result.story_body_ta.strip()[:500],
            consent_decision=consent if pending_story else "none",
            self_harm_detected=urgent,
            alert_reason=SAFE_FAMILY_ALERT_MESSAGE if urgent else "",
        )

    def process_text_turn(
        self,
        user_text: str,
        history: list[dict],
        dependency_guard_active: bool = False,
        pending_story: dict | None = None,
    ) -> TextTurnOutput:
        history_block = _format_history(history)
        guard_note = (
            "\n\nDEPENDENCY GUARD ACTIVE: Meenakshi Amma has been chatting more with AI "
            "while having fewer real phone calls or visits this week. Gently encourage her "
            "in Tamil to call Karthik, family, or a neighbor today."
            if dependency_guard_active
            else ""
        )
        pending_note = (
            f"\n\nPENDING STORY AWAITING CONSENT: '{pending_story['title_ta']}' — "
            "Check if she says yes (consent_decision='confirm') or no (consent_decision='decline') to saving it."
            if pending_story
            else ""
        )
        prompt = (
            "Recent conversation context:\n"
            f"{history_block}\n\n"
            f"Meenakshi Amma just typed: {user_text}\n\n"
            "Reply warmly in simple spoken Tamil under 3 sentences, and score her word mood from -1.0 to 1.0, following all system rules."
            f"{guard_note}{pending_note}"
        )

        response = self.client.models.generate_content(
            model=self.settings.gemini_model,
            contents=prompt,
            config=types.GenerateContentConfig(
                system_instruction=THUNAI_SYSTEM_INSTRUCTION,
                response_mime_type="application/json",
                response_schema=TextTurnOutput,
                temperature=0.6,
            ),
        )
        result = TextTurnOutput.model_validate_json(response.text)
        urgent = result.self_harm_detected or contains_self_harm_signal(user_text)
        mood = -0.9 if urgent else clamp_unit_score(result.mood_score, -1.0, 1.0)
        consent = (
            result.consent_decision
            if result.consent_decision in ("confirm", "decline")
            else detect_consent_decision(user_text)
        )
        return TextTurnOutput(
            reply_text=_enforce_safety_reply(result.reply_text, urgent),
            mood_score=mood,
            topic_tag="" if urgent else result.topic_tag.strip()[:40],
            life_story_detected=False if urgent else bool(result.life_story_detected),
            story_title_ta="" if urgent else result.story_title_ta.strip()[:80],
            story_body_ta="" if urgent else result.story_body_ta.strip()[:500],
            consent_decision=consent if pending_story else "none",
            self_harm_detected=urgent,
            alert_reason=SAFE_FAMILY_ALERT_MESSAGE if urgent else "",
        )

    def synthesize_tamil_speech(self, text: str) -> bytes:
        """Generate natural Tamil WAV speech using Gemini TTS when browser lacks a Tamil voice."""
        tts_prompt = (
            "Read the following Tamil message aloud in a warm, gentle, calm, respectful female voice "
            "at an unhurried pace for an elderly grandmother:\n\n"
            f"{text}"
        )
        response = self.client.models.generate_content(
            model=self.settings.gemini_tts_model,
            contents=tts_prompt,
            config=types.GenerateContentConfig(
                response_modalities=["AUDIO"],
                speech_config=types.SpeechConfig(
                    voice_config=types.VoiceConfig(
                        prebuilt_voice_config=types.PrebuiltVoiceConfig(
                            voice_name=self.settings.gemini_tts_voice,
                        )
                    )
                ),
            ),
        )

        for candidate in response.candidates or []:
            content = candidate.content
            if not content:
                continue
            for part in content.parts or []:
                if part.inline_data and part.inline_data.data:
                    raw = part.inline_data.data
                    mime = (part.inline_data.mime_type or "").lower()
                    if raw[:4] == b"RIFF" or "wav" in mime:
                        return raw
                    return _wrap_pcm_as_wav(raw)

        raise RuntimeError("Gemini TTS returned no audio data.")
