"""
llm_service.py
==============
Unified LLM Service for Baal Vikas.

Primary  : Google Gemini 2.5 Pro
Fallback : Groq llama-3.3-70b-versatile
Emergency: Returns None (caller uses static library)

Usage:
    service = LLMService()
    result  = await service.generate(prompt, system_prompt, expect_json=True)
"""

import json
import re
import asyncio
from typing import Any, Dict, Optional
from loguru import logger


class LLMService:
    """
    Unified LLM client.
    Tries Gemini first, falls back to Groq automatically.
    All methods are async-safe.
    """

    _gemini_client = None
    _groq_client   = None
    _gemini_ready  = False
    _groq_ready    = False

    def __init__(self):
        self._init_gemini()
        self._init_groq()

    # ------------------------------------------------------------------
    # Init
    # ------------------------------------------------------------------

    def _init_gemini(self) -> None:
        try:
            import google.generativeai as genai
            from config import Config

            key = (getattr(Config, "GEMINI_API_KEY", "") or "").strip()
            if not key:
                logger.warning("[LLMService] GEMINI_API_KEY not set — Gemini disabled")
                return

            genai.configure(api_key=key)
            model_name = getattr(Config, "GEMINI_MODEL", "gemini-2.5-flash")
            self._gemini_client = genai.GenerativeModel(model_name)
            self._gemini_model_name = model_name
            self._gemini_ready  = True
            logger.info(f"[LLMService] Gemini ready — model={model_name}")

        except ImportError:
            logger.warning("[LLMService] google-generativeai not installed — Gemini disabled")
        except Exception as e:
            logger.error(f"[LLMService] Gemini init failed: {e}")

    def _init_groq(self) -> None:
        try:
            from groq import Groq
            from config import Config

            key = (getattr(Config, "GROQ_API_KEY", "") or "").strip()
            if not key:
                logger.warning("[LLMService] GROQ_API_KEY not set — Groq disabled")
                return

            self._groq_client = Groq(api_key=key)
            self._groq_ready  = True
            logger.info(f"[LLMService] Groq ready — model={Config.GROQ_MODEL}")

        except ImportError:
            logger.warning("[LLMService] groq not installed — Groq disabled")
        except Exception as e:
            logger.error(f"[LLMService] Groq init failed: {e}")

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    async def generate(
        self,
        prompt: str,
        system_prompt: str = "",
        expect_json: bool = True,
        temperature: float = 0.7,
        max_tokens: int = 8192,
    ) -> Optional[str]:
        """
        Generate text. Returns raw string or None if both providers fail.
        Tries Gemini first, then Groq.
        """
        if self._gemini_ready:
            result = await self._gemini_generate(
                prompt, system_prompt, temperature, max_tokens,
                force_json=expect_json,
            )
            if result:
                return result
            logger.warning("[LLMService] Gemini failed — falling back to Groq")

        if self._groq_ready:
            result = await self._groq_generate(
                prompt, system_prompt, temperature, max_tokens
            )
            if result:
                return result
            logger.warning("[LLMService] Groq failed — both providers unavailable")

        return None

    async def generate_json(
        self,
        prompt: str,
        system_prompt: str = "",
        temperature: float = 0.4,
        max_tokens: int = 16384,   # Increased — bilingual plans are large
    ) -> Optional[Dict[str, Any]]:
        """
        Generate and parse JSON. Returns parsed dict or None.
        Adds JSON enforcement to the prompt automatically.
        """
        json_system = (
            f"{system_prompt}\n\n"
            "CRITICAL: Respond ONLY with valid JSON. "
            "No markdown, no backticks, no explanation before or after. "
            "Start your response directly with { and end with }."
        )

        raw = await self.generate(
            prompt=prompt,
            system_prompt=json_system,
            expect_json=True,
            temperature=temperature,
            max_tokens=max_tokens,
        )

        if not raw:
            return None

        return LLMService._parse_json_safe(raw)

    def is_available(self) -> bool:
        return self._gemini_ready or self._groq_ready

    def active_provider(self) -> str:
        if self._gemini_ready:
            return "gemini"
        if self._groq_ready:
            return "groq"
        return "none"

    # ------------------------------------------------------------------
    # Gemini
    # ------------------------------------------------------------------

    async def _gemini_generate(
        self,
        prompt: str,
        system_prompt: str,
        temperature: float,
        max_tokens: int,
        force_json: bool = False,
    ) -> Optional[str]:
        try:
            import google.generativeai as genai
            from config import Config

            model_name = getattr(Config, "GEMINI_MODEL", "gemini-2.5-flash")

            model = genai.GenerativeModel(
                model_name,
                system_instruction=system_prompt if system_prompt else None,
            )

            gen_config_kwargs = dict(
                temperature=temperature,
                max_output_tokens=max_tokens,
            )
            # Native JSON mode — guarantees structurally valid JSON output
            if force_json:
                gen_config_kwargs["response_mime_type"] = "application/json"

            gen_config = genai.types.GenerationConfig(**gen_config_kwargs)

            loop = asyncio.get_event_loop()
            response = await loop.run_in_executor(
                None,
                lambda: model.generate_content(prompt, generation_config=gen_config),
            )

            text = response.text.strip()
            if text:
                logger.debug(f"[LLMService] Gemini response length={len(text)}")
                return text

            logger.warning("[LLMService] Gemini returned empty response")
            return None

        except Exception as e:
            logger.error(f"[LLMService] Gemini generation error: {e}")
            return None

    # ------------------------------------------------------------------
    # Groq
    # ------------------------------------------------------------------

    async def _groq_generate(
        self,
        prompt: str,
        system_prompt: str,
        temperature: float,
        max_tokens: int,
    ) -> Optional[str]:
        try:
            from config import Config

            messages = []
            if system_prompt:
                messages.append({"role": "system", "content": system_prompt})
            messages.append({"role": "user", "content": prompt})

            loop = asyncio.get_event_loop()
            response = await loop.run_in_executor(
                None,
                lambda: self._groq_client.chat.completions.create(
                    model=Config.GROQ_MODEL,
                    messages=messages,
                    temperature=temperature,
                    max_tokens=min(max_tokens, 8192),  # Groq max
                ),
            )

            text = response.choices[0].message.content.strip()
            if text:
                logger.debug(f"[LLMService] Groq response length={len(text)}")
                return text

            return None

        except Exception as e:
            logger.error(f"[LLMService] Groq generation error: {e}")
            return None

    # ------------------------------------------------------------------
    # JSON parser
    # ------------------------------------------------------------------

    @staticmethod
    def _parse_json_safe(raw: str) -> Optional[Dict[str, Any]]:
        """
        Robustly parse JSON from LLM output.
        Uses brace-counting to extract the outermost { } block reliably,
        even when the response is 10k+ chars with nested structures.
        """
        if not raw:
            return None

        text = raw.strip()

        # 1. Try direct parse (ideal case — model obeyed instructions)
        try:
            return json.loads(text)
        except json.JSONDecodeError:
            pass

        # 2. Extract content between ```json ... ``` fences
        fence_match = re.search(r"```(?:json)?\s*(.*?)```", text, re.DOTALL)
        if fence_match:
            candidate = fence_match.group(1).strip()
            try:
                return json.loads(candidate)
            except json.JSONDecodeError:
                pass

        # 3. Brace-counting extraction — finds the outermost { } block
        #    Works even when Gemini adds preamble or trailing text
        start = text.find("{")
        if start == -1:
            logger.error(f"[LLMService] No JSON object found. Snippet: {text[:200]}")
            return None

        depth   = 0
        in_str  = False
        escape  = False
        end     = -1

        for i, ch in enumerate(text[start:], start):
            if escape:
                escape = False
                continue
            if ch == "\\" and in_str:
                escape = True
                continue
            if ch == '"':
                in_str = not in_str
                continue
            if in_str:
                continue
            if ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0:
                    end = i
                    break

        if end == -1:
            logger.error(
                f"[LLMService] Unbalanced braces in LLM response "
                f"(len={len(text)}). Snippet: {text[start:start+200]}"
            )
            return None

        candidate = text[start:end + 1]
        try:
            return json.loads(candidate)
        except json.JSONDecodeError as e:
            logger.error(
                f"[LLMService] JSON parse failed after extraction: {e}. "
                f"Snippet: {candidate[:300]}"
            )
            return None


# Module-level singleton
_llm_service: Optional[LLMService] = None


def get_llm_service() -> LLMService:
    global _llm_service
    if _llm_service is None:
        _llm_service = LLMService()
    return _llm_service