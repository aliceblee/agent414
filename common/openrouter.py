"""GPT-6.2-sol (through OpenRouter) as the Pokémon tactician: a drop-in for Jev.

Jev (TypeSafe's paid "System 1" model) picks among the engine's candidates. This
client answers the same typed questions through OpenRouter's OpenAI-compatible
chat API, with the same contract as :class:`common.jev.JevClient`, so
``pokemon.tactician.Tactician`` works unchanged:

- ``ask(state, questions, timeout=...)`` returns ``{name: Answer}`` or ``None``;
- ``choice`` questions are answered with one key of ``criteria`` (enforced by a
  strict JSON schema), ``score`` with a level of an ordered ``criteria`` list,
  ``noul`` with a probability; every answer carries the model's confidence (0-1).

Total, like Jev: any failure (no key, timeout, HTTP error, a malformed or
off-menu answer) returns ``None`` and the engine's #1 plays. The key is only
sent to OpenRouter and never logged.

Settings (environment or ``.env``): ``OPENROUTER_API_KEY``;
``POKEMON_GPT_MODEL`` (default ``openai/gpt-6.2-sol``: check the exact id on
openrouter.ai/models); ``POKEMON_GPT_REASONING`` (default ``low``);
``POKEMON_GPT_TIMEOUT`` seconds (default 8).
"""

from __future__ import annotations

import json
import os
import threading
from typing import Any

import httpx

from common.claude import SYSTEM, _question_schema
from common.jev import Answer

BASE_URL = "https://openrouter.ai/api/v1"
DEFAULT_MODEL = "openai/gpt-6.2-sol"
DEFAULT_REASONING = "low"
# A model call takes a few seconds where Jev took ~0.5 s. The policy only asks when
# the decision clock affords this much (pokemon.budget), so it can never cost a turn.
DEFAULT_TIMEOUT = 8.0
MAX_TOKENS = 2048


class OpenRouterClient:
    name = "gpt"

    def __init__(
        self,
        api_key: str,
        *,
        model: str = DEFAULT_MODEL,
        reasoning: str = DEFAULT_REASONING,
        timeout: float = DEFAULT_TIMEOUT,
        base_url: str = BASE_URL,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self.api_key = api_key
        self.model = model
        self.reasoning = reasoning
        self.timeout = timeout
        self.base_url = base_url.rstrip("/")
        self._transport = transport
        self._client: httpx.Client | None = None
        self._lock = threading.Lock()
        self.last_error: str | None = None

    def __repr__(self) -> str:  # never show the key
        return f"OpenRouterClient(model={self.model!r})"

    @classmethod
    def from_env(cls, env: Any = None) -> OpenRouterClient | None:
        """A client when ``OPENROUTER_API_KEY`` is set, else ``None``."""
        source = os.environ if env is None else env
        key = str(source.get("OPENROUTER_API_KEY") or "").strip()
        if not key:
            return None
        try:
            timeout = float(source.get("POKEMON_GPT_TIMEOUT") or DEFAULT_TIMEOUT)
        except ValueError:
            timeout = DEFAULT_TIMEOUT
        return cls(key, model=source.get("POKEMON_GPT_MODEL") or DEFAULT_MODEL,
                   reasoning=source.get("POKEMON_GPT_REASONING") or DEFAULT_REASONING, timeout=timeout)

    def _http(self) -> httpx.Client:
        # One keep-alive connection for the whole match.
        with self._lock:
            if self._client is None:
                self._client = httpx.Client(timeout=self.timeout, transport=self._transport)
            return self._client

    def ask(
        self, state: Any, questions: dict[str, dict[str, Any]], *, timeout: float | None = None
    ) -> dict[str, Answer] | None:
        """All ``questions`` answered against ``state`` in one call; ``None`` on any failure."""
        schemas = {str(name): s for name, q in (questions or {}).items()
                   if isinstance(q, dict) and (s := _question_schema(q)) is not None}
        if not self.api_key or not schemas:
            return None
        body = {
            "model": self.model,
            "max_tokens": MAX_TOKENS,
            "messages": [
                {"role": "system", "content": SYSTEM},
                {"role": "user", "content": json.dumps(
                    {"state": state, "questions": {n: questions[n] for n in schemas}}, ensure_ascii=False, default=str)},
            ],
            "response_format": {"type": "json_schema", "json_schema": {"name": "answers", "strict": True, "schema": {
                "type": "object", "properties": schemas, "required": list(schemas), "additionalProperties": False}}},
            # Short thinking keeps the answer inside the decision clock.
            "reasoning": {"effort": self.reasoning},
            # Only route to providers that honour the JSON schema.
            "provider": {"require_parameters": True},
        }
        try:
            response = self._http().post(
                f"{self.base_url}/chat/completions",
                headers={"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"},
                json=body,
                timeout=timeout or self.timeout,
            )
            if response.status_code != 200:
                self.last_error = f"HTTP {response.status_code}"
                return None
            choice = (response.json().get("choices") or [{}])[0]
            message = choice.get("message") or {}
            if message.get("refusal"):
                self.last_error = "refusal"
                return None
            parsed = json.loads(message.get("content") or "")
        except Exception as exc:  # noqa: BLE001 - a model must never break a decision
            self.last_error = type(exc).__name__
            return None
        answers: dict[str, Answer] = {}
        for name in schemas:
            item = parsed.get(name) if isinstance(parsed, dict) else None
            if not isinstance(item, dict):
                continue
            kind = questions[name].get("type")
            value, confidence = item.get("answer"), item.get("confidence")
            conf = float(confidence) if isinstance(confidence, (int, float)) else None
            if kind == "choice" and isinstance(value, str):
                answers[name] = Answer(type="choice", choice=value, confidence=conf)
            elif kind == "score" and isinstance(value, str):
                levels = [str(k) for k in questions[name]["criteria"]]
                if value in levels:
                    answers[name] = Answer(type="score", choice=value, confidence=conf,
                                           score=levels.index(value) / max(1, len(levels) - 1))
            elif kind == "noul" and isinstance(value, (int, float)):
                answers[name] = Answer(type="noul", noul=max(0.0, min(1.0, float(value))), confidence=conf)
        self.last_error = None if answers else "no usable answers"
        return answers or None
