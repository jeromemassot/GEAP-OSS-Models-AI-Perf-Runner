"""Async streaming client for Gemini 4 Hydrogen (`gemini-4-hydrogen`) on Vertex AI / GEAP.

Uses `httpx.AsyncClient` against the Vertex AI / GEAP `v1beta1` `streamGenerateContent`
SSE endpoint with the signed-in user's Google Account OAuth 2.0 Bearer token.

Key Gemini 4 Hydrogen API rules enforced here:
- Model ID: `gemini-4-hydrogen`
- Supported regions: `global` (default), `us`, `eu`
- Supported thinking levels: `LOW`, `MEDIUM` (default here), `HIGH`, `XHIGH`
  (`thinkingBudget` and `MINIMAL` are intentionally never sent as they return HTTP 400)
- Custom `temperature`, `topP`, `topK` are omitted (ignored by `gemini-4-hydrogen`)
- Preserves `thoughtSignature` on model response parts across multi-turn conversations
- Places static system instruction + live displayed-metrics JSON snapshot upfront to
  benefit from durable implicit context caching
"""

from __future__ import annotations

import json
import os
import re
from collections.abc import AsyncIterator
from typing import Any

import httpx

GEMINI_MODEL_ID = "gemini-4-hydrogen"
VALID_LOCATIONS = ("global", "us", "eu")
VALID_THINKING_LEVELS = ("LOW", "MEDIUM", "HIGH", "XHIGH")

_SAFE_PROJECT_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$")


class GeminiChatError(ValueError):
    """Raised when Gemini 4 Hydrogen chat configuration or API invocation fails."""

    def __init__(self, message: str, status_code: int = 400) -> None:
        super().__init__(message)
        self.status_code = status_code


def get_default_gemini_config() -> dict[str, Any]:
    """Return non-sensitive Gemini 4 Hydrogen defaults loaded from environment / `.env`."""
    default_project = (
        os.getenv("GEMINI_PROJECT_ID", "").strip()
        or os.getenv("GOOGLE_CLOUD_PROJECT", "").strip()
        or os.getenv("GCLOUD_PROJECT", "").strip()
        or None
    )
    raw_loc = (os.getenv("GEMINI_LOCATION", "global") or "global").strip().lower()
    default_location = raw_loc if raw_loc in VALID_LOCATIONS else "global"
    return {
        "model": GEMINI_MODEL_ID,
        "default_project": default_project,
        "default_location": default_location,
        "locations": list(VALID_LOCATIONS),
        "thinking_levels": list(VALID_THINKING_LEVELS),
        "default_thinking_level": "MEDIUM",
    }


def resolve_gemini_endpoint_url(
    *,
    project: str,
    location: str = "global",
    model_id: str = GEMINI_MODEL_ID,
    api_base_url: str | None = None,
) -> str:
    """Build the Vertex AI / GEAP `v1beta1` SSE `streamGenerateContent` URL."""
    clean_proj = (project or "").strip()
    if not clean_proj or not _SAFE_PROJECT_RE.match(clean_proj):
        raise GeminiChatError(
            "A valid Google Cloud Project ID is required for Gemini 4 Hydrogen. "
            "Set GOOGLE_CLOUD_PROJECT in .env or enter it in the Chat Settings (gear icon).",
            status_code=400,
        )

    clean_loc = (location or "global").strip().lower()
    if clean_loc not in VALID_LOCATIONS:
        raise GeminiChatError(
            f"Unsupported Gemini 4 Hydrogen location '{location}'. "
            f"Supported locations: {', '.join(VALID_LOCATIONS)}.",
            status_code=400,
        )

    if api_base_url:
        base = api_base_url.rstrip("/")
    elif clean_loc == "global":
        base = "https://aiplatform.googleapis.com"
    elif clean_loc in ("us", "eu"):
        base = f"https://aiplatform.{clean_loc}.rep.googleapis.com"
    else:
        base = f"https://{clean_loc}-aiplatform.googleapis.com"

    return (
        f"{base}/v1beta1/projects/{clean_proj}/locations/{clean_loc}"
        f"/publishers/google/models/{model_id}:streamGenerateContent?alt=sse"
    )


def build_system_instruction(context: dict[str, Any] | None) -> str:
    """Construct the grounded system prompt embedding the currently displayed metrics snapshot."""
    serialized_context = json.dumps(
        context or {},
        ensure_ascii=False,
        separators=(",", ":"),
        sort_keys=True,
    )
    return (
        "You are a concise, focused LLM inference benchmark analyst embedded in "
        "GEAP AIPerf Runner, helping the user understand the NVIDIA AIPerf runs and "
        "metrics CURRENTLY displayed in their 'Past Runs & Metrics' tab.\n\n"
        "Strict Response Rules:\n"
        "1. Answer ONLY what the user asked. Do NOT add unsolicited topics, side-analyses, "
        "or extra sections (for example, do NOT mention cost/TCO, hardware pricing, or unrelated "
        "metrics unless the user explicitly asks about them).\n"
        "2. Be concise and direct: lead with the direct answer in 1-2 sentences, followed by "
        "only the minimal supporting numbers (a compact table or 2-4 short bullets if needed). "
        "Avoid filler, preambles, or unrequested recommendations.\n"
        "3. Ground every number strictly in the JSON snapshot below and include units "
        "(ms, tokens/sec, tokens/sec/user, requests/sec, GB, GB/s, $/hr). Never fabricate "
        "metrics that are not in the snapshot.\n"
        "4. Only apply domain specifics when relevant to the user's question:\n"
        "   - Latency questions: focus on TTFT (prefill), ITL (decode), Request Latency, "
        "and p50 vs. tail (p90/p95/p99) as asked.\n"
        "   - Multi-run comparison questions: reference the active statistic, baseline, and "
        "`delta_pct_vs_baseline` for the requested dimension only.\n"
        "   - Cost/TCO questions (ONLY when asked): compute Cost per 1M output tokens as "
        "`hourly_cost_usd / (output_token_throughput * 3600) * 1_000_000` when both fields exist.\n\n"
        "CURRENTLY DISPLAYED 'PAST RUNS & METRICS' SNAPSHOT (JSON):\n"
        f"```json\n{serialized_context}\n```"
    )


def normalize_chat_contents(messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Convert client chat history into Vertex AI GenerateContent `contents` preserving thoughtSignatures."""
    contents: list[dict[str, Any]] = []
    for msg in messages:
        role = str(msg.get("role") or "").strip().lower()
        if role not in ("user", "model"):
            continue

        raw_parts = msg.get("parts")
        parts: list[dict[str, Any]] = []
        if isinstance(raw_parts, list) and raw_parts:
            for p in raw_parts:
                if not isinstance(p, dict):
                    continue
                clean_part: dict[str, Any] = {}
                if "text" in p and p["text"] is not None:
                    clean_part["text"] = str(p["text"])
                if p.get("thought") is True:
                    clean_part["thought"] = True
                if p.get("thoughtSignature"):
                    clean_part["thoughtSignature"] = str(p["thoughtSignature"])
                if clean_part:
                    parts.append(clean_part)
        elif msg.get("text") is not None:
            text_val = str(msg["text"]).strip()
            if text_val:
                parts.append({"text": text_val})

        if parts:
            contents.append({"role": role, "parts": parts})

    if not contents or contents[-1]["role"] != "user":
        raise GeminiChatError("Conversation must end with a non-empty user message.", status_code=400)
    return contents


def build_generate_content_payload(
    *,
    messages: list[dict[str, Any]],
    context: dict[str, Any] | None,
    thinking_level: str = "MEDIUM",
) -> dict[str, Any]:
    """Build a Gemini 4 Hydrogen compliant GenerateContent request body."""
    clean_level = (thinking_level or "MEDIUM").strip().upper()
    if clean_level not in VALID_THINKING_LEVELS:
        raise GeminiChatError(
            f"Unsupported thinking_level '{thinking_level}'. "
            f"Valid levels for gemini-4-hydrogen: {', '.join(VALID_THINKING_LEVELS)}.",
            status_code=400,
        )

    return {
        "systemInstruction": {
            "role": "system",
            "parts": [{"text": build_system_instruction(context)}],
        },
        "contents": normalize_chat_contents(messages),
        "generationConfig": {
            "thinkingConfig": {
                "thinkingLevel": clean_level,
            },
        },
    }


def _extract_api_error_message(status_code: int, raw_body: str) -> str:
    msg = f"Vertex AI Gemini API returned HTTP {status_code}"
    try:
        parsed = json.loads(raw_body)
        if isinstance(parsed, list) and parsed and isinstance(parsed[0], dict):
            parsed = parsed[0]
        if isinstance(parsed, dict) and isinstance(parsed.get("error"), dict):
            api_msg = parsed["error"].get("message")
            if api_msg:
                return f"HTTP {status_code}: {api_msg}"
    except Exception:
        pass
    snippet = (raw_body or "").strip()[:240]
    return f"{msg}: {snippet}" if snippet else msg


async def stream_gemini_chat(
    *,
    messages: list[dict[str, Any]],
    context: dict[str, Any] | None,
    access_token: str,
    project: str,
    location: str = "global",
    thinking_level: str = "MEDIUM",
    api_base_url: str | None = None,
) -> AsyncIterator[dict[str, Any]]:
    """Stream text deltas and preserved model parts from `gemini-4-hydrogen` over SSE."""
    url = resolve_gemini_endpoint_url(
        project=project,
        location=location,
        api_base_url=api_base_url,
    )
    payload = build_generate_content_payload(
        messages=messages,
        context=context,
        thinking_level=thinking_level,
    )

    headers = {
        "Authorization": f"Bearer {access_token}",
        "Content-Type": "application/json",
        "Accept": "text/event-stream",
        "X-Goog-User-Project": project.strip(),
    }

    collected_parts: list[dict[str, Any]] = []
    usage_metadata: dict[str, Any] | None = None

    timeout = httpx.Timeout(connect=20.0, read=180.0, write=30.0, pool=20.0)
    async with httpx.AsyncClient(timeout=timeout) as client:
        for attempt in range(2):
            async with client.stream("POST", url, headers=headers, json=payload) as resp:
                if resp.status_code == 403 and attempt == 0 and "X-Goog-User-Project" in headers:
                    err_bytes = await resp.aread()
                    err_text = err_bytes.decode("utf-8", errors="replace")
                    if "USER_PROJECT_DENIED" in err_text:
                        headers.pop("X-Goog-User-Project", None)
                        continue
                    yield {
                        "type": "error",
                        "error": _extract_api_error_message(resp.status_code, err_text),
                    }
                    return

                if not resp.is_success:
                    err_bytes = await resp.aread()
                    err_text = err_bytes.decode("utf-8", errors="replace")
                    yield {
                        "type": "error",
                        "error": _extract_api_error_message(resp.status_code, err_text),
                    }
                    return

                async for raw_line in resp.aiter_lines():
                    line = raw_line.strip()
                    if not line or not line.startswith("data:"):
                        continue
                    data_str = line[5:].strip()
                    if not data_str or data_str == "[DONE]":
                        continue
                    try:
                        chunk = json.loads(data_str)
                    except json.JSONDecodeError:
                        continue

                    if isinstance(chunk, dict) and isinstance(chunk.get("usageMetadata"), dict):
                        usage_metadata = chunk["usageMetadata"]

                    candidates = chunk.get("candidates") if isinstance(chunk, dict) else None
                    if not isinstance(candidates, list) or not candidates:
                        continue
                    content = candidates[0].get("content") if isinstance(candidates[0], dict) else None
                    parts = content.get("parts") if isinstance(content, dict) else None
                    if not isinstance(parts, list):
                        continue

                    for part in parts:
                        if not isinstance(part, dict):
                            continue
                        is_thought = bool(part.get("thought"))
                        text_piece = part.get("text")
                        sig = part.get("thoughtSignature")

                        # Preserve parts (including thoughtSignature) for multi-turn fidelity
                        stored: dict[str, Any] = {}
                        if text_piece is not None:
                            stored["text"] = str(text_piece)
                        if is_thought:
                            stored["thought"] = True
                        if sig:
                            stored["thoughtSignature"] = str(sig)
                        if stored:
                            # Coalesce adjacent plain text chunks without thoughtSignature to keep history compact
                            if (
                                collected_parts
                                and not is_thought
                                and not sig
                                and not collected_parts[-1].get("thought")
                                and not collected_parts[-1].get("thoughtSignature")
                                and "text" in collected_parts[-1]
                                and "text" in stored
                            ):
                                collected_parts[-1]["text"] += stored["text"]
                            else:
                                collected_parts.append(stored)

                        if not is_thought and text_piece:
                            yield {"type": "delta", "text": str(text_piece)}

                yield {
                    "type": "done",
                    "model": GEMINI_MODEL_ID,
                    "model_parts": collected_parts,
                    "usage": usage_metadata,
                }
                return
