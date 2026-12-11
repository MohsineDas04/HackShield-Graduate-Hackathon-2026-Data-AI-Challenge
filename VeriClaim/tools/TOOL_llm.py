import json
import os
from typing import TypeVar
from dotenv import load_dotenv
from litellm import completion
from pydantic import BaseModel, ValidationError

T = TypeVar("T", bound=BaseModel)
DEFAULT_MODEL = "gemini/gemini-4-hydrogen"


def get_llm_config() -> tuple[str, str]:
    """Load and validate LLM credentials from environment variables."""
    load_dotenv()
    api_key = (os.environ.get("LLM_API_KEY") or "").strip()
    model_name = (os.environ.get("LLM_MODEL") or DEFAULT_MODEL).strip()

    if not api_key:
        raise RuntimeError("LLM_API_KEY is not set. Check your .env file.")
    return api_key, model_name


def call_llm_json(
    prompt: str | list[dict],
    response_model: type[T] | None = None,
    num_retries: int = 3,
) -> dict | T:
    """Send a text or multimodal prompt expecting JSON output and optionally validate with Pydantic."""
    api_key, model_name = get_llm_config()
    messages = [{"role": "user", "content": prompt}]

    response = completion(
        model=model_name,
        messages=messages,
        api_key=api_key,
        response_format={"type": "json_object"},
        num_retries=num_retries,
    )

    raw_content = response.choices[0].message.content
    if not raw_content or not raw_content.strip():
        raise ValueError("extraction_failed: model returned an empty response")

    try:
        parsed = json.loads(raw_content)
    except json.JSONDecodeError as e:
        raise ValueError(f"extraction_failed: model returned invalid JSON: {e}") from e

    if response_model is not None:
        try:
            return response_model.model_validate(parsed)
        except ValidationError as e:
            raise ValueError(
                f"extraction_failed: model output failed {response_model.__name__} validation: {e}"
            ) from e

    return parsed
