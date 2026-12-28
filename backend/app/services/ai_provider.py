import ipaddress
import logging
import math
from urllib.parse import urlsplit

import httpx

from app.core.config import get_settings
from app.core.exceptions import AppError

log = logging.getLogger("medinexus.ai")


class LocalAIProvider:
    name = "local"

    @property
    def configured(self) -> bool:
        return False

    async def chat(self, system_prompt: str, user_prompt: str) -> str:
        raise AppError("AI_PROVIDER_UNAVAILABLE", "A local AI model is not configured", 503)

    async def embed(self, texts: list[str]) -> list[list[float]]:
        raise AppError("AI_PROVIDER_UNAVAILABLE", "A local embedding model is not configured", 503)

    async def status(self) -> bool:
        return False


class OllamaProvider(LocalAIProvider):
    name = "ollama"

    def __init__(self, base_url: str, model: str, embedding_model: str):
        self.base_url = _validated_local_url(base_url)
        self.model = model
        self.embedding_model = embedding_model

    @property
    def configured(self) -> bool:
        return bool(self.model and self.embedding_model)

    async def chat(self, system_prompt: str, user_prompt: str) -> str:
        self._require_configured()
        try:
            async with httpx.AsyncClient(timeout=httpx.Timeout(45.0, connect=2.0)) as client:
                response = await client.post(
                    f"{self.base_url}/api/chat",
                    json={
                        "model": self.model,
                        "stream": False,
                        "messages": [
                            {"role": "system", "content": system_prompt},
                            {"role": "user", "content": user_prompt},
                        ],
                    },
                )
                response.raise_for_status()
                answer = response.json().get("message", {}).get("content")
                if not isinstance(answer, str) or not answer.strip():
                    raise AppError("AI_EMPTY_RESPONSE", "The local model returned no answer", 503)
                return answer.strip()
        except AppError:
            raise
        except (httpx.HTTPError, ValueError, TypeError):
            log.warning("Local AI chat provider request failed")
            raise AppError(
                "AI_PROVIDER_UNAVAILABLE",
                "The local AI model is not reachable or returned an invalid response",
                503,
            ) from None

    async def embed(self, texts: list[str]) -> list[list[float]]:
        self._require_configured()
        if not texts:
            return []
        try:
            async with httpx.AsyncClient(timeout=httpx.Timeout(45.0, connect=2.0)) as client:
                response = await client.post(
                    f"{self.base_url}/api/embed",
                    json={"model": self.embedding_model, "input": texts},
                )
                response.raise_for_status()
                embeddings = response.json().get("embeddings")
                if not isinstance(embeddings, list) or len(embeddings) != len(texts):
                    raise AppError("AI_EMBEDDING_FAILED", "The local embedding model returned invalid data", 503)
                if any(
                    not isinstance(vector, list)
                    or any(
                        not isinstance(value, (int, float))
                        or not math.isfinite(value)
                        for value in vector
                    )
                    for vector in embeddings
                ):
                    raise AppError("AI_EMBEDDING_FAILED", "The local embedding model returned invalid data", 503)
                return embeddings
        except AppError:
            raise
        except (httpx.HTTPError, ValueError, TypeError):
            log.warning("Local AI embedding provider request failed")
            raise AppError(
                "AI_PROVIDER_UNAVAILABLE",
                "The local embedding model is not reachable or returned invalid data",
                503,
            ) from None

    async def status(self) -> bool:
        if not self.configured:
            return False
        try:
            async with httpx.AsyncClient(timeout=httpx.Timeout(2.0)) as client:
                response = await client.get(f"{self.base_url}/api/tags")
                response.raise_for_status()
            return True
        except httpx.HTTPError:
            return False

    def _require_configured(self) -> None:
        if not self.configured:
            raise AppError("AI_PROVIDER_UNAVAILABLE", "A local AI model is not configured", 503)


def get_ai_provider() -> LocalAIProvider:
    settings = get_settings()
    if settings.ai_provider.casefold() != "ollama":
        return LocalAIProvider()
    return OllamaProvider(
        settings.ai_ollama_base_url,
        settings.ai_chat_model or "",
        settings.ai_embedding_model or "",
    )


def _validated_local_url(url: str) -> str:
    parsed = urlsplit(url)
    if parsed.scheme != "http" or not parsed.hostname:
        raise AppError("AI_PROVIDER_CONFIGURATION_INVALID", "Local AI URL must use HTTP on loopback", 503)
    host = parsed.hostname.casefold()
    try:
        is_loopback = ipaddress.ip_address(host).is_loopback
    except ValueError:
        is_loopback = host == "localhost"
    if (
        not is_loopback
        or parsed.path not in ("", "/")
        or parsed.username
        or parsed.password
        or parsed.query
        or parsed.fragment
    ):
        raise AppError("AI_PROVIDER_CONFIGURATION_INVALID", "Local AI URL must use HTTP on loopback", 503)
    return url.rstrip("/")
