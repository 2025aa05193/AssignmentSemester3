"""Optional LLM fallback for intent classification (disabled by default).

Owner: Member 1 (NLU).

Used only when the ML classifier is below the confidence threshold AND an LLM
provider is configured in .env. The LLM may only choose one label from the fixed
intent list; its answer is validated and anything else is discarded. It never
sees invoice data and never produces numbers, so it cannot invent balances.
"""
from __future__ import annotations

import json
import logging
import urllib.request

log = logging.getLogger(__name__)

PROMPT = ("You classify messages sent to an invoice reconciliation assistant. "
          "Reply with JSON only, like {{\"intent\": \"<label>\"}}. Allowed labels: {labels}. "
          "Use out_of_scope for anything unrelated to invoices, payments, vendors or balances.\n"
          "Message: {message}")


class LLMFallback:
    def __init__(self, provider: str, model: str, api_key: str = "", base_url: str = "",
                 ollama_url: str = "", timeout: float = 8.0):
        self.provider = provider
        self.model = model
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")
        self.ollama_url = ollama_url.rstrip("/")
        self.timeout = timeout

    @property
    def enabled(self) -> bool:
        return (self.provider == "openai" and bool(self.api_key)) or self.provider == "ollama"

    def classify(self, message: str, labels: list[str]) -> str | None:
        if not self.enabled:
            return None
        prompt = PROMPT.format(labels=", ".join(labels), message=message[:300])
        try:
            raw = self._call(prompt)
            label = json.loads(raw[raw.find("{"): raw.rfind("}") + 1]).get("intent", "")
        except Exception as exc:  # network, timeout, bad JSON: fall back silently
            log.warning("LLM fallback failed: %s", exc)
            return None
        return label if label in labels else None

    def _call(self, prompt: str) -> str:
        if self.provider == "openai":
            body = {"model": self.model, "temperature": 0,
                    "messages": [{"role": "user", "content": prompt}]}
            req = urllib.request.Request(f"{self.base_url}/chat/completions", data=json.dumps(body).encode(),
                                         headers={"Authorization": f"Bearer {self.api_key}",
                                                  "Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                return json.load(resp)["choices"][0]["message"]["content"]
        body = {"model": self.model, "prompt": prompt, "stream": False, "options": {"temperature": 0}}
        req = urllib.request.Request(f"{self.ollama_url}/api/generate", data=json.dumps(body).encode(),
                                     headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=self.timeout) as resp:
            return json.load(resp)["response"]
