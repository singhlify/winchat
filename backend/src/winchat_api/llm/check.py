"""Confirms every model the configuration names is still served, and answers.

Groq retires models on a few weeks' notice. When that happens the first symptom is a 404
deep inside a chat request or halfway through an eval, so this runs first and fails with
the list of what is actually available.

uv run python -m winchat_api.llm.check
"""

import asyncio
import sys

from groq import AsyncGroq

from winchat_api.config import get_settings
from winchat_api.llm.base import Message, ProviderError
from winchat_api.llm.registry import build_chat_provider


def configured_models() -> dict[str, list[str]]:
    """Every model id the deployment can reach, mapped to the settings that name it."""
    settings = get_settings()
    roles: dict[str, list[str]] = {}

    def add(model: str, role: str) -> None:
        roles.setdefault(model, []).append(role)

    add(settings.llm_model, "LLM_MODEL")
    for model in settings.allowed_models:
        add(model, "LLM_ALLOWED_MODELS")
    add(settings.eval_model, "EVAL_MODEL")
    add(settings.eval_judge_model, "EVAL_JUDGE_MODEL")
    if settings.rerank_provider == "llm":
        add(settings.rerank_llm_model, "RERANK_LLM_MODEL")
    return roles


async def _probe(model: str, *, json_object: bool) -> str | None:
    """One tiny completion through the real provider. Returns an error message or None."""
    llm = build_chat_provider(model=model, retry_budget_s=30.0)
    prompt = "Reply with the word OK."
    if json_object:
        prompt = 'Reply with this json object: {"ok": true}'
    try:
        completion = await llm.complete(
            [Message(role="user", content=prompt)], max_tokens=1024, json_object=json_object
        )
    except ProviderError as exc:
        return str(exc)
    if not completion.text.strip():
        return "returned an empty answer, max_tokens is probably spent on reasoning"
    return None


async def main() -> int:
    settings = get_settings()
    if settings.llm_provider != "groq":
        print(f"model check only covers groq, provider is {settings.llm_provider}")
        return 0
    if not settings.groq_api_key:
        print("GROQ_API_KEY is not set", file=sys.stderr)
        return 1

    client = AsyncGroq(api_key=settings.groq_api_key)
    served = sorted(model.id for model in (await client.models.list()).data)
    print("served by groq:", ", ".join(served))

    failed = False
    for model, roles in configured_models().items():
        label = f"{model} ({', '.join(roles)})"
        if model not in served:
            print(f"MISSING  {label}", file=sys.stderr)
            failed = True
            continue
        error = await _probe(model, json_object="EVAL_JUDGE_MODEL" in roles)
        if error:
            print(f"FAILED   {label}: {error}", file=sys.stderr)
            failed = True
        else:
            print(f"ok       {label}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
