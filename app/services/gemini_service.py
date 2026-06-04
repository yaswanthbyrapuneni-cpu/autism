"""
Groq recommendation service.
"""

from typing import List

from groq import Groq
from loguru import logger

from config import Config


class GeminiService:
    """Service for generating personalized recommendations using Groq."""

    _client = None
    _configured_key_fingerprint = None
    _doctor_advice_te = "పిల్లను త్వరలోనే డాక్టర్‌ను సంప్రదించండి."
    _doctor_fallback_te = (
        "స్క్రీనింగ్ ఫలితాల ఆధారంగా పిల్లలో అభివృద్ధి ఆలస్యం లేదా వినికిడి/మాట్లాడే సమస్యల సూచనలు కనిపిస్తున్నాయి. "
        "దయచేసి బాల వైద్యుడు లేదా అభివృద్ధి నిపుణుడి వద్ద క్లినికల్ మూల్యాంకనం చేయండి."
    )

    @staticmethod
    def _fingerprint(api_key: str) -> str:
        if not api_key:
            return "empty"
        if len(api_key) <= 10:
            return "***"
        return f"{api_key[:6]}...{api_key[-4:]}"

    @classmethod
    def configure(cls):
        """Configure Groq API client from env key."""
        key = (Config.GROQ_API_KEY or "").strip()
        if not key:
            logger.warning("Groq API key is empty - using fallback recommendations")
            cls._client = None
            cls._configured_key_fingerprint = None
            return

        fp = cls._fingerprint(key)
        if cls._configured_key_fingerprint != fp:
            cls._client = None

        if cls._client is None:
            try:
                cls._client = Groq(api_key=key)
                cls._configured_key_fingerprint = fp
                logger.info(f"Groq API configured successfully (key={fp}, model={Config.GROQ_MODEL})")
            except Exception as e:
                logger.error(f"Failed to configure Groq: {e}")
                cls._client = None
                cls._configured_key_fingerprint = None

    @classmethod
    def generate_worker_recommendations(
        cls,
        category: str,
        reasons: List[str],
        speech_score: float,
        attention_score: float,
        hearing_score: float,
        age_months: int,
    ) -> str:
        cls.configure()

        if not cls._client:
            logger.warning("Groq not configured for worker recommendations, using fallback")
            return cls._get_fallback_worker_recommendation(category)

        try:
            prompt = f"""You are an expert in early childhood development for Anganwadi centers in Andhra Pradesh.

Child Assessment Results:
- Age: {age_months} months ({age_months // 12} years)
- Category: {category}
- Speech Score: {speech_score:.2f}/1.0
- Attention Score: {attention_score:.2f}/1.0
- Hearing Score: {hearing_score:.2f}/1.0
- Key Indicators: {', '.join(reasons)}

Generate actionable recommendations for the Anganwadi worker in Telugu language.

Requirements:
1. Write ONLY in Telugu
2. Keep it 2-3 sentences, concise and practical
3. Focus on immediate actions the worker can take
4. Use simple, clear Telugu that workers will understand
5. Be encouraging and supportive in tone
6. Do NOT use diagnostic language - only developmental guidance
7. If category is HIGH_RISK, include advice to consult a doctor

Output ONLY the Telugu recommendations, nothing else."""

            response = cls._client.chat.completions.create(
                model=Config.GROQ_MODEL,
                messages=[{"role": "user", "content": prompt}],
                temperature=0.7,
                max_tokens=256,
            )

            recommendation = response.choices[0].message.content.strip()
            logger.info(
                "Generated worker recommendations via Groq "
                f"(key={cls._configured_key_fingerprint}, response_id={getattr(response, 'id', 'n/a')})"
            )
            return cls._ensure_doctor_recommendation(category, recommendation)

        except Exception as e:
            logger.error(f"Groq worker generation failed: {e}")
            return cls._get_fallback_worker_recommendation(category)

    @classmethod
    def generate_parent_recommendations(
        cls,
        category: str,
        reasons: List[str],
        speech_score: float,
        attention_score: float,
        hearing_score: float,
        age_months: int,
    ) -> str:
        cls.configure()

        if not cls._client:
            logger.warning("Groq not configured for parent recommendations, using fallback")
            return cls._get_fallback_parent_recommendation(category)

        try:
            prompt = f"""You are an expert in early childhood development for Anganwadi centers in Andhra Pradesh.

Child Assessment Results:
- Age: {age_months} months ({age_months // 12} years)
- Category: {category}
- Speech Score: {speech_score:.2f}/1.0
- Attention Score: {attention_score:.2f}/1.0
- Hearing Score: {hearing_score:.2f}/1.0
- Key Indicators: {', '.join(reasons)}

Generate actionable recommendations for parents in Telugu language.

Requirements:
1. Write ONLY in Telugu
2. Keep it 2-3 sentences, concise and practical
3. Focus on simple activities parents can do at home
4. Use simple, clear Telugu that parents will understand
5. Be encouraging and supportive in tone
6. Suggest daily activities they can do with their child
7. Do NOT use diagnostic language - only developmental guidance
8. If category is HIGH_RISK, include advice to consult a doctor

Output ONLY the Telugu recommendations, nothing else."""

            response = cls._client.chat.completions.create(
                model=Config.GROQ_MODEL,
                messages=[{"role": "user", "content": prompt}],
                temperature=0.7,
                max_tokens=256,
            )

            recommendation = response.choices[0].message.content.strip()
            logger.info(
                "Generated parent recommendations via Groq "
                f"(key={cls._configured_key_fingerprint}, response_id={getattr(response, 'id', 'n/a')})"
            )
            return cls._ensure_doctor_recommendation(category, recommendation)

        except Exception as e:
            logger.error(f"Groq parent generation failed: {e}")
            return cls._get_fallback_parent_recommendation(category)

    @classmethod
    def generate_doctor_recommendation(
        cls,
        category: str,
        reasons: List[str],
        speech_score: float,
        attention_score: float,
        hearing_score: float,
        age_months: int,
    ) -> str:
        cls.configure()

        if not cls._client:
            logger.warning("Groq not configured for doctor recommendations, using fallback")
            return cls._get_fallback_doctor_recommendation(category, reasons)

        try:
            prompt = f"""You are assisting an Anganwadi child development screening workflow in Andhra Pradesh.

Child Assessment Results:
- Age: {age_months} months ({age_months // 12} years)
- Category: {category}
- Speech Score: {speech_score:.2f}/1.0
- Attention Score: {attention_score:.2f}/1.0
- Hearing Score: {hearing_score:.2f}/1.0
- Key Indicators: {', '.join(reasons)}

Generate a short Telugu note for a doctor referral column.

Requirements:
1. Write ONLY in Telugu
2. Keep it 2-3 sentences
3. Clearly mention this is based on screening results
4. Mention likely concern areas (speech / attention / hearing / socio-emotional) using non-diagnostic wording
5. Ask for clinical evaluation by a pediatrician/development specialist
6. Do NOT state a confirmed diagnosis

Output ONLY the Telugu recommendation text, nothing else."""

            response = cls._client.chat.completions.create(
                model=Config.GROQ_MODEL,
                messages=[{"role": "user", "content": prompt}],
                temperature=0.4,
                max_tokens=256,
            )

            recommendation = response.choices[0].message.content.strip()
            logger.info(
                "Generated doctor recommendations via Groq "
                f"(key={cls._configured_key_fingerprint}, response_id={getattr(response, 'id', 'n/a')})"
            )
            return cls._ensure_doctor_referral_language(recommendation)

        except Exception as e:
            logger.error(f"Groq doctor generation failed: {e}")
            return cls._get_fallback_doctor_recommendation(category, reasons)

    @classmethod
    def _get_fallback_worker_recommendation(cls, category: str) -> str:
        fallbacks = {
            "LOW_RISK": "రోజువారీ మాట్లాడే కార్యకలాపాలు కొనసాగించండి. శిశువు అభివృద్ధిని పర్యవేక్షించండి.",
            "MEDIUM_RISK": "కొన్ని అభివృద్ధి సూచికలకు అదనపు శ్రద్ధ అవసరం. వారానికి ఒకసారి ప్రగతి నమోదు చేసి తల్లిదండ్రులతో పంచుకోండి.",
            "HIGH_RISK": "ప్రత్యేక శ్రద్ధ అవసరం. తల్లిదండ్రులతో మాట్లాడి, సమీప నిపుణుల ఫాలో-అప్ షెడ్యూల్ చేయండి. పిల్లను త్వరలోనే డాక్టర్‌ను సంప్రదించండి.",
        }
        return fallbacks.get(category, "పర్యవేక్షణ కొనసాగించండి")

    @classmethod
    def _get_fallback_parent_recommendation(cls, category: str) -> str:
        fallbacks = {
            "LOW_RISK": "ప్రతిరోజు 10-15 నిమిషాలు శిశువుతో మాట్లాడండి. కథలు చెప్పండి మరియు పాటలు పాడండి.",
            "MEDIUM_RISK": "రోజు 20 నిమిషాలు మాట్లాడే మరియు స్పందించే ఆటలు చేయండి. శిశువు స్పందనలను టీచర్‌తో పంచుకోండి.",
            "HIGH_RISK": "ప్రతిరోజు మాట్లాడే వ్యాయామాలు చేయండి మరియు త్వరగా నిపుణుడిని సంప్రదించండి. పిల్లను త్వరలోనే డాక్టర్‌ను సంప్రదించండి.",
        }
        return fallbacks.get(category, "శిశువు అభివృద్ధికి మద్దతు ఇవ్వండి")

    @classmethod
    def _get_fallback_doctor_recommendation(cls, category: str, reasons: List[str]) -> str:
        reason_text = ", ".join(reasons[:2]) if reasons else "అభివృద్ధి సూచికల్లో ఆందోళన"
        return (
            f"స్క్రీనింగ్ ఫలితాల ఆధారంగా పిల్లలో {reason_text} వంటి లక్షణాలు కనిపిస్తున్నాయి. "
            "ఇది నిర్ధారణ కాదు; దయచేసి బాల వైద్యుడు లేదా అభివృద్ధి నిపుణుడి వద్ద పూర్తి క్లినికల్ మూల్యాంకనం చేయండి."
        ) if category in {"MEDIUM_RISK", "HIGH_RISK"} else cls._doctor_fallback_te

    @classmethod
    def _ensure_doctor_recommendation(cls, category: str, recommendation: str) -> str:
        if category != "HIGH_RISK":
            return recommendation

        doctor_keywords = ("డాక్టర్", "వైద్య", "నిపుణుడు", "doctor")
        text = (recommendation or "").strip()

        if any(keyword in text.lower() for keyword in doctor_keywords):
            return text

        if not text:
            return cls._doctor_advice_te

        suffix = "" if text.endswith((".", "!", "?", "।")) else "."
        return f"{text}{suffix} {cls._doctor_advice_te}"

    @classmethod
    def _ensure_doctor_referral_language(cls, recommendation: str) -> str:
        text = (recommendation or "").strip()
        if not text:
            return cls._doctor_fallback_te

        must_have = ("డాక్టర్", "వైద్య", "నిపుణ")
        if not any(k in text for k in must_have):
            suffix = "" if text.endswith((".", "!", "?", "।")) else "."
            text = f"{text}{suffix} పిల్లను డాక్టర్‌ను సంప్రదించి క్లినికల్ మూల్యాంకనం చేయండి."
        return text
