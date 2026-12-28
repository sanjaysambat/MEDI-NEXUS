"""MediNexus AI API v2 - Local Ollama Runtime Provider (Inference & Embeddings).

Enforces strict local-only loopback execution (`http://127.0.0.1:11434` / `localhost`).
Never calls cloud LLM providers or third-party AI APIs, and never silently fakes
installed models or embeddings.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from dataclasses import dataclass, field
import ipaddress
import json
import math
from urllib.parse import urlparse

import httpx

from app.core.config import get_settings

LOOPBACK_HOSTS = {"localhost", "127.0.0.1", "::1", "[::1]"}


class AIProviderError(RuntimeError):
    """Structured error raised when local AI runtime or embeddings fail."""

    def __init__(
        self,
        message: str,
        *,
        code: str = "ollama_unavailable",
        status_code: int = 503,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.code = code
        self.status_code = status_code


@dataclass(slots=True)
class OllamaRuntimeInspection:
    """Truthful runtime inspection snapshot from Ollama `/api/tags`."""

    configured: bool
    reachable: bool
    available: bool
    provider: str
    base_url: str | None
    chat_model: str | None
    embedding_model: str | None
    chat_model_available: bool
    embedding_model_available: bool
    installed_models: list[str] = field(default_factory=list)
    embedding_dimensions: int = 768
    status_detail: str = ""


def _validate_local_url(raw_url: str) -> str:
    """Validate that the configured AI runtime URL targets loopback only."""
    cleaned = raw_url.strip().rstrip("/")
    parsed = urlparse(cleaned)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise AIProviderError(
            "Local AI runtime URL must be a valid http(s) loopback URL.",
            code="invalid_local_url",
            status_code=503,
        )
    host = (parsed.hostname or "").lower()
    is_loopback = host in LOOPBACK_HOSTS
    if not is_loopback:
        try:
            is_loopback = ipaddress.ip_address(host).is_loopback
        except ValueError:
            is_loopback = False
    if not is_loopback:
        raise AIProviderError(
            "External or cloud AI endpoints are blocked; only loopback local Ollama URLs are permitted.",
            code="invalid_local_url",
            status_code=503,
        )
    return cleaned


def _match_installed_model(target: str | None, installed_models: list[str]) -> str | None:
    """Match configured model name against installed Ollama tags cleanly."""
    if not target:
        return None
    normalized = target.strip()
    if not normalized:
        return None
    if normalized in installed_models:
        return normalized
    if ":" not in normalized:
        latest = f"{normalized}:latest"
        if latest in installed_models:
            return latest
    elif normalized.endswith(":latest"):
        bare = normalized[: -len(":latest")]
        if bare in installed_models:
            return bare
    return None


def _is_embedding_only_model(model_entry: dict) -> bool:
    """Determine if an Ollama `/api/tags` entry is strictly an embedding model."""
    caps = model_entry.get("capabilities")
    if isinstance(caps, list):
        lowered = {str(c).lower() for c in caps}
        if "embedding" in lowered and "completion" not in lowered:
            return True
    name = str(model_entry.get("name") or model_entry.get("model") or "").lower()
    return "embed" in name


class LocalAIProvider:
    """Base contract for strictly local AI inference and embeddings."""

    provider_name: str = "disabled"

    async def inspect_runtime(self) -> OllamaRuntimeInspection:
        raise NotImplementedError

    async def chat(self, *, messages: list[dict[str, str]]) -> dict[str, str]:
        raise NotImplementedError

    async def stream_chat(self, *, messages: list[dict[str, str]]) -> AsyncIterator[str]:
        raise NotImplementedError
        if False:  # pragma: no cover
            yield ""

    async def embed(self, text: str) -> list[float]:
        raise NotImplementedError


class OllamaProvider(LocalAIProvider):
    """Local Ollama REST runtime adapter using `/api/tags`, `/api/chat`, and `/api/embed`."""

    provider_name: str = "ollama"

    def __init__(
        self,
        *,
        base_url: str,
        chat_model: str | None,
        embedding_model: str | None,
        expected_dimensions: int = 768,
        timeout_seconds: float = 45.0,
        status_timeout_seconds: float = 3.0,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self.base_url = _validate_local_url(base_url)
        self.configured_chat_model = chat_model.strip() if chat_model and chat_model.strip() else None
        self.configured_embedding_model = (
            embedding_model.strip() if embedding_model and embedding_model.strip() else None
        )
        self.expected_dimensions = expected_dimensions
        self.timeout_seconds = timeout_seconds
        self.status_timeout_seconds = status_timeout_seconds
        self.transport = transport

    def _client(self, *, timeout_seconds: float) -> httpx.AsyncClient:
        return httpx.AsyncClient(
            base_url=self.base_url,
            timeout=httpx.Timeout(timeout_seconds),
            transport=self.transport,
        )

    async def inspect_runtime(self) -> OllamaRuntimeInspection:
        """Probe `/api/tags` on local Ollama and report installed chat/embedding model readiness."""
        try:
            async with self._client(timeout_seconds=self.status_timeout_seconds) as client:
                response = await client.get("/api/tags")
                response.raise_for_status()
                payload = response.json()
        except httpx.TimeoutException:
            return OllamaRuntimeInspection(
                configured=True,
                reachable=False,
                available=False,
                provider=self.provider_name,
                base_url=self.base_url,
                chat_model=self.configured_chat_model,
                embedding_model=self.configured_embedding_model,
                chat_model_available=False,
                embedding_model_available=False,
                installed_models=[],
                embedding_dimensions=self.expected_dimensions,
                status_detail=f"Local Ollama timed out at {self.base_url}.",
            )
        except (httpx.HTTPError, ValueError, TypeError):
            return OllamaRuntimeInspection(
                configured=True,
                reachable=False,
                available=False,
                provider=self.provider_name,
                base_url=self.base_url,
                chat_model=self.configured_chat_model,
                embedding_model=self.configured_embedding_model,
                chat_model_available=False,
                embedding_model_available=False,
                installed_models=[],
                embedding_dimensions=self.expected_dimensions,
                status_detail=f"Local Ollama service is unreachable at {self.base_url}.",
            )

        raw_models = payload.get("models") if isinstance(payload, dict) else None
        if not isinstance(raw_models, list):
            return OllamaRuntimeInspection(
                configured=True,
                reachable=True,
                available=False,
                provider=self.provider_name,
                base_url=self.base_url,
                chat_model=self.configured_chat_model,
                embedding_model=self.configured_embedding_model,
                chat_model_available=False,
                embedding_model_available=False,
                installed_models=[],
                embedding_dimensions=self.expected_dimensions,
                status_detail="Local Ollama returned an unexpected /api/tags payload.",
            )

        installed_names: list[str] = []
        completion_candidates: list[str] = []
        embedding_candidates: list[str] = []
        for entry in raw_models:
            if not isinstance(entry, dict):
                continue
            name = entry.get("name") or entry.get("model")
            if not isinstance(name, str) or not name.strip():
                continue
            cleaned_name = name.strip()
            installed_names.append(cleaned_name)
            if _is_embedding_only_model(entry):
                embedding_candidates.append(cleaned_name)
            else:
                completion_candidates.append(cleaned_name)

        resolved_chat = (
            _match_installed_model(self.configured_chat_model, installed_names)
            if self.configured_chat_model
            else (completion_candidates[0] if completion_candidates else None)
        )
        resolved_embed = (
            _match_installed_model(self.configured_embedding_model, installed_names)
            if self.configured_embedding_model
            else (embedding_candidates[0] if embedding_candidates else None)
        )

        chat_ok = bool(resolved_chat)
        embed_ok = bool(resolved_embed)

        if chat_ok and embed_ok:
            detail = (
                f"Local Ollama runtime online with chat model '{resolved_chat}' "
                f"and embedding model '{resolved_embed}'."
            )
        elif chat_ok:
            detail = (
                f"Local Ollama chat model '{resolved_chat}' is online; "
                f"configured embedding model '{self.configured_embedding_model}' is not installed."
            )
        elif self.configured_chat_model:
            detail = (
                f"Local Ollama is reachable, but configured chat model "
                f"'{self.configured_chat_model}' is not installed."
            )
        else:
            detail = "Local Ollama is reachable, but no local chat models are installed."

        return OllamaRuntimeInspection(
            configured=True,
            reachable=True,
            available=chat_ok,
            provider=self.provider_name,
            base_url=self.base_url,
            chat_model=resolved_chat or self.configured_chat_model,
            embedding_model=resolved_embed or self.configured_embedding_model,
            chat_model_available=chat_ok,
            embedding_model_available=embed_ok,
            installed_models=installed_names,
            embedding_dimensions=self.expected_dimensions,
            status_detail=detail,
        )

    async def chat(self, *, messages: list[dict[str, str]]) -> dict[str, str]:
        """Generate a non-streaming clinical support completion from local Ollama."""
        inspection = await self.inspect_runtime()
        if not inspection.reachable:
            raise AIProviderError(
                inspection.status_detail or f"Local Ollama unavailable at {self.base_url}.",
                code="ollama_unavailable",
                status_code=503,
            )
        if not inspection.chat_model_available or not inspection.chat_model:
            raise AIProviderError(
                inspection.status_detail or "Configured local Ollama chat model is unavailable.",
                code="model_not_installed",
                status_code=503,
            )

        selected_model = inspection.chat_model
        try:
            async with self._client(timeout_seconds=self.timeout_seconds) as client:
                response = await client.post(
                    "/api/chat",
                    json={
                        "model": selected_model,
                        "messages": messages,
                        "stream": False,
                        "options": {"temperature": 0.2},
                    },
                )
                response.raise_for_status()
                data = response.json()
        except httpx.TimeoutException as exc:
            raise AIProviderError(
                f"Local Ollama chat inference timed out after {self.timeout_seconds}s.",
                code="timeout",
                status_code=504,
            ) from exc
        except httpx.HTTPError as exc:
            raise AIProviderError(
                f"Local Ollama chat request failed: {exc.__class__.__name__}.",
                code="ollama_unavailable",
                status_code=503,
            ) from exc
        except (ValueError, json.JSONDecodeError) as exc:
            raise AIProviderError(
                "Local Ollama returned malformed JSON from /api/chat.",
                code="invalid_response",
                status_code=502,
            ) from exc

        if not isinstance(data, dict):
            raise AIProviderError(
                "Local Ollama returned a non-object /api/chat response.",
                code="invalid_response",
                status_code=502,
            )
        message_obj = data.get("message")
        content = message_obj.get("content") if isinstance(message_obj, dict) else None
        if not isinstance(content, str) or not content.strip():
            raise AIProviderError(
                "Local Ollama returned an empty assistant response.",
                code="invalid_response",
                status_code=502,
            )
        return {
            "content": content.strip(),
            "model": str(data.get("model") or selected_model),
            "provider": self.provider_name,
        }

    async def stream_chat(self, *, messages: list[dict[str, str]]) -> AsyncIterator[str]:
        """Stream NDJSON text deltas from local Ollama `/api/chat` cleanly."""
        inspection = await self.inspect_runtime()
        if not inspection.reachable or not inspection.chat_model_available or not inspection.chat_model:
            raise AIProviderError(
                inspection.status_detail or "Local Ollama chat model is unavailable.",
                code="ollama_unavailable",
                status_code=503,
            )

        selected_model = inspection.chat_model
        emitted_any = False
        try:
            async with self._client(timeout_seconds=self.timeout_seconds) as client:
                async with client.stream(
                    "POST",
                    "/api/chat",
                    json={
                        "model": selected_model,
                        "messages": messages,
                        "stream": True,
                        "options": {"temperature": 0.2},
                    },
                ) as response:
                    response.raise_for_status()
                    async for line in response.aiter_lines():
                        if not line.strip():
                            continue
                        try:
                            chunk = json.loads(line)
                        except json.JSONDecodeError as exc:
                            raise AIProviderError(
                                "Local Ollama returned malformed streaming JSON.",
                                code="invalid_response",
                                status_code=502,
                            ) from exc
                        if not isinstance(chunk, dict):
                            continue
                        msg = chunk.get("message")
                        delta = msg.get("content") if isinstance(msg, dict) else None
                        if isinstance(delta, str) and delta:
                            emitted_any = True
                            yield delta
                        if chunk.get("done") is True:
                            break
        except httpx.TimeoutException as exc:
            raise AIProviderError(
                "Local Ollama streaming chat timed out.",
                code="timeout",
                status_code=504,
            ) from exc
        except httpx.HTTPError as exc:
            raise AIProviderError(
                f"Local Ollama streaming request failed: {exc.__class__.__name__}.",
                code="ollama_unavailable",
                status_code=503,
            ) from exc

        if not emitted_any:
            raise AIProviderError(
                "Local Ollama stream finished without any generated text.",
                code="invalid_response",
                status_code=502,
            )

    async def embed(self, text: str) -> list[float]:
        """Generate a validated 768-dim local embedding vector using Ollama `/api/embed`."""
        cleaned = text.strip()
        if not cleaned:
            raise AIProviderError(
                "Cannot generate embedding for empty text.",
                code="invalid_input",
                status_code=422,
            )

        inspection = await self.inspect_runtime()
        if not inspection.reachable:
            raise AIProviderError(
                inspection.status_detail or f"Local Ollama unavailable at {self.base_url}.",
                code="ollama_unavailable",
                status_code=503,
            )
        if not inspection.embedding_model_available or not inspection.embedding_model:
            raise AIProviderError(
                f"Configured local embedding model '{self.configured_embedding_model}' is unavailable.",
                code="model_not_installed",
                status_code=503,
            )

        selected_embed_model = inspection.embedding_model
        try:
            async with self._client(timeout_seconds=self.timeout_seconds) as client:
                response = await client.post(
                    "/api/embed",
                    json={"model": selected_embed_model, "input": cleaned},
                )
                response.raise_for_status()
                data = response.json()
        except httpx.TimeoutException as exc:
            raise AIProviderError(
                f"Local Ollama embedding request timed out after {self.timeout_seconds}s.",
                code="timeout",
                status_code=504,
            ) from exc
        except httpx.HTTPError as exc:
            raise AIProviderError(
                f"Local Ollama embedding request failed: {exc.__class__.__name__}.",
                code="ollama_unavailable",
                status_code=503,
            ) from exc
        except (ValueError, json.JSONDecodeError) as exc:
            raise AIProviderError(
                "Local Ollama returned malformed JSON from /api/embed.",
                code="invalid_response",
                status_code=502,
            ) from exc

        embeddings = data.get("embeddings") if isinstance(data, dict) else None
        if not isinstance(embeddings, list) or not embeddings or not isinstance(embeddings[0], list):
            raise AIProviderError(
                "Local Ollama /api/embed response did not contain a valid embedding vector.",
                code="invalid_response",
                status_code=502,
            )

        vector = embeddings[0]
        if len(vector) != self.expected_dimensions:
            raise AIProviderError(
                f"Local embedding dimension mismatch: expected {self.expected_dimensions}, got {len(vector)}.",
                code="embedding_dimension_mismatch",
                status_code=503,
            )

        validated: list[float] = []
        for item in vector:
            if isinstance(item, bool) or not isinstance(item, (int, float)):
                raise AIProviderError(
                    "Local embedding vector contains non-numeric values.",
                    code="invalid_response",
                    status_code=502,
                )
            val = float(item)
            if not math.isfinite(val):
                raise AIProviderError(
                    "Local embedding vector contains non-finite (NaN/Inf) values.",
                    code="invalid_response",
                    status_code=502,
                )
            validated.append(val)
        return validated


def build_local_ai_provider(
    *,
    transport: httpx.AsyncBaseTransport | None = None,
) -> OllamaProvider | None:
    """Construct the local Ollama provider if AI_PROVIDER=ollama, else None if disabled."""
    settings = get_settings()
    provider_mode = (settings.AI_PROVIDER or "disabled").strip().lower()
    if provider_mode == "disabled":
        return None
    if provider_mode != "ollama":
        raise AIProviderError(
            f"Unsupported AI provider '{provider_mode}'; only local 'ollama' or 'disabled' is permitted.",
            code="provider_unsupported",
            status_code=503,
        )
    return OllamaProvider(
        base_url=settings.AI_OLLAMA_BASE_URL,
        chat_model=settings.AI_CHAT_MODEL,
        embedding_model=settings.AI_EMBEDDING_MODEL,
        expected_dimensions=settings.AI_EMBEDDING_DIMENSIONS,
        timeout_seconds=settings.AI_TIMEOUT_SECONDS,
        status_timeout_seconds=settings.AI_STATUS_TIMEOUT_SECONDS,
        transport=transport,
    )
