"""Optional chat-model personalization for Season Wrapped Manager Cards (Gemini, OpenAI, Anthropic)."""

# =============================================================================
# FILE OVERVIEW: backend/analytics/llm_wrapped.py
# =============================================================================
# Optional AI beat-writer layer for Season Wrapped Manager Cards.
#   - resolve_llm_config(): reads GEMINI_API_KEY, OPENAI_API_KEY, or
#     ANTHROPIC_API_KEY (and optional LLM_PROVIDER) from environment variables.
#   - _build_wrapped_prompt(): packs each manager's verified stats & receipts
#     into a single strict-JSON prompt so only 1 API call is made per league.
#   - _call_gemini / _call_openai / _call_anthropic: provider-specific HTTP
#     wrappers with 25-second timeouts.
#   - Results are cached in SQLite (storage.py); if no API key is set or a
#     request fails, routes.py falls back cleanly to deterministic templates.
# =============================================================================

import json
import os
import re
from typing import Any

import requests

DEFAULT_GEMINI_MODEL = "gemini-3.5-flash-lite"
DEFAULT_OPENAI_MODEL = "gpt-4o-mini"
DEFAULT_OPENAI_BASE_URL = "https://api.openai.com/v1"
DEFAULT_ANTHROPIC_MODEL = "claude-3-5-haiku-latest"
LLM_TIMEOUT_SECONDS = 25

TONE_GUIDANCE = {
    "chill": "Warm, witty, supportive fantasy sports columnist tone. Light ribbing only.",
    "roast": "Sharp sports-talk trash-talk writer. Sarcastic and funny about bad coaching decisions, zero malice.",
    "savage": (
        "Ruthless group-chat roast comic. Mock their fantasy decisions, bench blunders, and luck relentlessly, "
        "without ever attacking personal traits or using slurs."
    ),
}


def resolve_llm_config() -> dict[str, str] | None:
    """Resolve active chat model provider configuration from environment variables."""
    preferred = (os.getenv("LLM_PROVIDER") or "").strip().lower()
    gemini_key = (os.getenv("GEMINI_API_KEY") or "").strip()
    openai_key = (os.getenv("OPENAI_API_KEY") or "").strip()
    anthropic_key = (os.getenv("ANTHROPIC_API_KEY") or "").strip()

    candidates = {
        "gemini": {
            "provider": "gemini",
            "api_key": gemini_key,
            "model": (os.getenv("GEMINI_MODEL") or DEFAULT_GEMINI_MODEL).strip(),
        },
        "openai": {
            "provider": "openai",
            "api_key": openai_key,
            "model": (os.getenv("OPENAI_MODEL") or DEFAULT_OPENAI_MODEL).strip(),
            "base_url": (os.getenv("OPENAI_BASE_URL") or DEFAULT_OPENAI_BASE_URL).strip().rstrip("/"),
        },
        "anthropic": {
            "provider": "anthropic",
            "api_key": anthropic_key,
            "model": (os.getenv("ANTHROPIC_MODEL") or DEFAULT_ANTHROPIC_MODEL).strip(),
        },
    }

    if preferred in candidates and candidates[preferred]["api_key"]:
        return candidates[preferred]

    for name in ("gemini", "openai", "anthropic"):
        if candidates[name]["api_key"]:
            return candidates[name]
    return None


def _build_prompts(
    league_name: str,
    season: str,
    completed_weeks: int,
    tone: str,
    manager_cards: list[dict[str, Any]],
) -> tuple[str, str]:
    """Build strictly grounded system and user prompts for batched manager card blurbs."""
    tone_desc = TONE_GUIDANCE.get(tone, TONE_GUIDANCE["roast"])
    system_prompt = (
        "You are a sharp, funny fantasy football beat writer writing personalized Season Wrapped "
        "recap blurbs for every manager in a private fantasy league.\n\n"
        "STRICT RULES:\n"
        "1. Use ONLY facts, player names, manager names, team names, records, and exact numbers in the JSON.\n"
        "2. NEVER invent stats, draft picks, injuries, NFL opponents, or matchups not present in the input.\n"
        "3. Write 2 to 3 punchy sentences per manager that weave together BOTH their accolades (flex) and their shame/cursed receipts. "
        "Give every manager a completely different opening hook and sentence structure — never repeat the same phrasing across two managers.\n"
        f"4. Tone: {tone_desc}\n"
        '5. Respond ONLY with valid JSON matching: {"managers": [{"roster_id": <int>, "blurb": "<string>"}]}'
    )

    compact_cards = [
        {
            "roster_id": card["roster_id"],
            "display_name": card["display_name"],
            "team_name": card["team_name"],
            "rank": card["rank"],
            "record": card["record"],
            "all_play_record": card["all_play_record"],
            "all_play_win_pct": card["all_play_win_pct"],
            "efficiency_pct": card["efficiency_pct"],
            "luck_wins": card["luck_wins"],
            "bench_points_lost": card["bench_points_lost"],
            "one_swap_losses": card["one_swap_losses"],
            "archetype": card.get("archetype"),
            "accolades": card.get("accolades"),
            "shames": card.get("shames"),
            "ledger_counts": card.get("ledger_counts"),
        }
        for card in manager_cards
    ]

    user_prompt = json.dumps(
        {
            "league_name": league_name,
            "season": season,
            "completed_weeks": completed_weeks,
            "tone": tone,
            "managers": compact_cards,
        },
        ensure_ascii=False,
    )
    return system_prompt, user_prompt


def _extract_json_payload(raw_text: str) -> dict[int, str]:
    """Parse {"managers": [{"roster_id": ..., "blurb": ...}]} from LLM text output."""
    cleaned = (raw_text or "").strip()
    fence_match = re.search(r"```(?:json)?\s*([\s\S]*?)\s*```", cleaned)
    if fence_match:
        cleaned = fence_match.group(1).strip()

    parsed = json.loads(cleaned)
    items = parsed.get("managers") if isinstance(parsed, dict) else parsed
    if not isinstance(items, list):
        raise ValueError("Expected 'managers' array in LLM JSON response")

    result: dict[int, str] = {}
    for item in items:
        if not isinstance(item, dict) or item.get("roster_id") is None:
            continue
        blurb = str(item.get("blurb") or "").strip()
        if blurb:
            result[int(item["roster_id"])] = blurb
    return result


def _call_gemini(cfg: dict[str, str], system_prompt: str, user_prompt: str) -> str:
    if os.getenv("GEMINI_USE_VERTEX", "").strip().lower() in ("1", "true", "yes"):
        url = f"https://aiplatform.googleapis.com/v1/publishers/google/models/{cfg['model']}:generateContent"
    else:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{cfg['model']}:generateContent"
    resp = requests.post(
        url,
        headers={
            "x-goog-api-key": cfg["api_key"],
            "Content-Type": "application/json",
        },
        json={
            "system_instruction": {"parts": [{"text": system_prompt}]},
            "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
            "generationConfig": {
                "temperature": 0.85,
                "maxOutputTokens": 4096,
                "responseMimeType": "application/json",
            },
        },
        timeout=LLM_TIMEOUT_SECONDS,
    )
    resp.raise_for_status()
    data = resp.json()
    candidates = data.get("candidates") or []
    parts = ((candidates[0].get("content") or {}).get("parts") or []) if candidates else []
    text_parts = [
        str(p.get("text") or "")
        for p in parts
        if isinstance(p, dict) and not p.get("thought") and p.get("text")
    ]
    if not text_parts:
        raise ValueError("Empty candidates returned by Gemini API")
    return "".join(text_parts)


def _call_openai(cfg: dict[str, str], system_prompt: str, user_prompt: str) -> str:
    url = f"{cfg['base_url']}/chat/completions"
    resp = requests.post(
        url,
        headers={
            "Authorization": f"Bearer {cfg['api_key']}",
            "Content-Type": "application/json",
        },
        json={
            "model": cfg["model"],
            "temperature": 0.85,
            "response_format": {"type": "json_object"},
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        },
        timeout=LLM_TIMEOUT_SECONDS,
    )
    resp.raise_for_status()
    data = resp.json()
    choices = data.get("choices") or []
    if not choices:
        raise ValueError("Empty choices returned by OpenAI API")
    return str(((choices[0].get("message") or {}).get("content")) or "")


def _call_anthropic(cfg: dict[str, str], system_prompt: str, user_prompt: str) -> str:
    url = "https://api.anthropic.com/v1/messages"
    resp = requests.post(
        url,
        headers={
            "x-api-key": cfg["api_key"],
            "anthropic-version": "2023-06-01",
            "Content-Type": "application/json",
        },
        json={
            "model": cfg["model"],
            "max_tokens": 2048,
            "temperature": 0.85,
            "system": system_prompt,
            "messages": [{"role": "user", "content": user_prompt}],
        },
        timeout=LLM_TIMEOUT_SECONDS,
    )
    resp.raise_for_status()
    data = resp.json()
    content = data.get("content") or []
    text_parts = [block.get("text", "") for block in content if isinstance(block, dict) and block.get("type") == "text"]
    if not text_parts:
        raise ValueError("Empty content returned by Anthropic API")
    return "\n".join(text_parts)


PROVIDER_DISPATCH = {
    "gemini": _call_gemini,
    "openai": _call_openai,
    "anthropic": _call_anthropic,
}


def generate_manager_wrapped_blurbs(
    league_name: str,
    season: str,
    completed_weeks: int,
    tone: str,
    manager_cards: list[dict[str, Any]],
) -> tuple[dict[int, str], dict[str, Any]]:
    """Call configured chat model once to generate personalized blurbs for all manager cards."""
    cfg = resolve_llm_config()
    if cfg is None:
        raise RuntimeError("No chat model API key configured")
    if not manager_cards:
        return {}, {"provider": cfg["provider"], "model": cfg["model"]}

    system_prompt, user_prompt = _build_prompts(
        league_name=league_name,
        season=season,
        completed_weeks=completed_weeks,
        tone=tone,
        manager_cards=manager_cards,
    )
    caller = PROVIDER_DISPATCH[cfg["provider"]]
    raw_text = caller(cfg, system_prompt, user_prompt)
    blurbs = _extract_json_payload(raw_text)
    return blurbs, {"provider": cfg["provider"], "model": cfg["model"]}
