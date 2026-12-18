import httpx

from app.core.config import settings


class AIProviderNotConfigured(Exception):
    pass


class AIProviderError(Exception):
    pass


def complete_chat(messages: list[dict[str, str]], *, max_tokens: int = 1200) -> str:
    if not settings.ai_configured:
        raise AIProviderNotConfigured(
            "Fitness AI is not configured. Set AI_API_BASE_URL and AI_MODEL."
        )

    base_url = settings.AI_API_BASE_URL.strip().rstrip("/")
    if not base_url.startswith(("http://", "https://")):
        raise AIProviderError("AI_API_BASE_URL must be an HTTP or HTTPS URL.")

    endpoint = (
        base_url
        if base_url.endswith("/chat/completions")
        else f"{base_url}/chat/completions"
    )
    headers = {"Content-Type": "application/json"}
    if settings.AI_API_KEY and settings.AI_API_KEY.get_secret_value().strip():
        headers["Authorization"] = (
            f"Bearer {settings.AI_API_KEY.get_secret_value()}"
        )
    payload = {
        "model": settings.AI_MODEL.strip(),
        "messages": messages,
        "temperature": 0.6,
        "max_tokens": max_tokens,
    }

    try:
        with httpx.Client(timeout=settings.AI_TIMEOUT_SECONDS) as client:
            response = client.post(endpoint, headers=headers, json=payload)
            response.raise_for_status()
    except httpx.TimeoutException as exc:
        raise AIProviderError("The configured AI provider timed out.") from exc
    except httpx.HTTPStatusError as exc:
        raise AIProviderError(
            f"The configured AI provider returned HTTP {exc.response.status_code}."
        ) from exc
    except httpx.RequestError as exc:
        raise AIProviderError("Could not reach the configured AI provider.") from exc

    try:
        data = response.json()
    except ValueError as exc:
        raise AIProviderError("The configured AI provider returned invalid JSON.") from exc

    try:
        content = data["choices"][0]["message"]["content"]
    except (IndexError, KeyError, TypeError) as exc:
        raise AIProviderError(
            "The configured AI provider response did not contain a chat message."
        ) from exc

    if not isinstance(content, str) or not content.strip():
        raise AIProviderError("The configured AI provider returned an empty message.")
    if len(content) > 12000:
        raise AIProviderError("The configured AI provider response exceeded the size limit.")
    return content.strip()
