import logging
from typing import Any

from google import genai
from google.genai import errors as genai_errors
from google.genai import types

logger = logging.getLogger("resolveai.gemini")

_DEFAULT_FALLBACK_MODELS = (
    "gemini-3.5-flash-lite",
    "gemini-3.5-flash",
    "gemini-flash-latest",
)


def _candidate_models(primary_model: str) -> list[str]:
    ordered = [primary_model, *_DEFAULT_FALLBACK_MODELS]
    seen: set[str] = set()
    result: list[str] = []
    for model in ordered:
        if model and model not in seen:
            seen.add(model)
            result.append(model)
    return result


async def generate_content_with_fallback(
    genai_client: genai.Client,
    primary_model: str,
    contents: Any,
    config: types.GenerateContentConfig,
):
    """Call Gemini generate_content, falling back across healthy models on 404/429/503."""
    last_exc: Exception | None = None
    candidates = _candidate_models(primary_model)

    for idx, model_name in enumerate(candidates):
        try:
            response = await genai_client.aio.models.generate_content(
                model=model_name,
                contents=contents,
                config=config,
            )
            if not getattr(response, "text", None):
                raise ValueError(f"Model '{model_name}' returned empty text response")
            return response
        except genai_errors.APIError as exc:
            last_exc = exc
            code = getattr(exc, "code", None)
            if code in {404, 429, 500, 503, 504} and idx < len(candidates) - 1:
                logger.warning(
                    "Gemini model '%s' failed with status %s (%s); falling back to '%s'",
                    model_name,
                    code,
                    exc,
                    candidates[idx + 1],
                )
                continue
            raise
        except Exception as exc:
            last_exc = exc
            if idx < len(candidates) - 1 and isinstance(exc, ValueError):
                logger.warning(
                    "Gemini model '%s' returned invalid output (%s); falling back to '%s'",
                    model_name,
                    exc,
                    candidates[idx + 1],
                )
                continue
            raise

    assert last_exc is not None
    raise last_exc
