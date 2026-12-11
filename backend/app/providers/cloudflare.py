"""Cloudflare Workers AI providers (REST API).

Endpoint and envelope (verified on developers.cloudflare.com, 2026-12-10):
  POST https://api.cloudflare.com/client/v4/accounts/{ACCOUNT_ID}/ai/run/{model}
  Authorization: Bearer <token with Workers AI Read + Edit>
  -> {"result": {...}, "success": true, "errors": [], "messages": []}

Model I/O (verified by REAL calls and the account's /ai/models/schema endpoint, 2026-12-10):
  * @cf/openai/gpt-oss-20b (text reasoning LLM, Apache-2.0): input `messages`, `response_format`, `tools`,
    `reasoning.effort` (low|medium|high; reasoning cannot be disabled). OUTPUT (observed): OpenAI chat completion,
    `choices[0].message.content` (null when max_tokens is spent on reasoning; `message.reasoning` holds the trace,
    which is NEVER used as the answer), `usage.{prompt_tokens, completion_tokens, neurons}`.
  * @cf/google/gemma-4-26b-a4b-it (multimodal extraction LLM, Apache-2.0, no licence acceptance step): OpenAI-style
    `messages` with `{"type":"image_url","image_url":{"url":"data:image/png;base64,..."}}` parts,
    `max_completion_tokens`, `chat_template_kwargs.enable_thinking`. Replaces llama-3.2-11b-vision (whose Meta licence
    requires an owner click-through) — decision D-41.
  * @cf/baai/bge-small-en-v1.5: input `text` (≤100 strings), `pooling` ("mean" used everywhere — mean and cls
    vectors are not compatible); output `data` (384-d vectors).
Token usage is read from the response when present; otherwise estimated (≈4 characters per token) and labelled
"estimated". Never JSON mode assumptions: structured outputs are validated by the caller.
"""
from __future__ import annotations

import base64
import json
import math
from typing import Any

from app.providers.base import (
    ModelUsage,
    ProviderRefused,
    SourceFailed,
    SourceNotConfigured,
    TextGeneration,
    ToolCall,
)
from app.providers.http import AllowListedClient
from app.quota import AnalysisBudget, InferenceBudget, estimate_neurons
from app.security.outbound import sanitize_outbound

API = "https://api.cloudflare.com/client/v4/accounts/{account}/ai/run/{model}"
TEXT_MODEL = "@cf/openai/gpt-oss-20b"
VISION_MODEL = "@cf/google/gemma-4-26b-a4b-it"
# Model routing (decision D-42, measured 2026-12-10 on dev chats): contextual conversation analysis -> Gemma 4 with
# thinking disabled (gpt-oss-20b exhausted its token budget on reasoning and truncated on 2/4 chats; Gemma was 2-5x
# faster and 4-8x cheaper). gpt-oss-20b keeps supervisor tool calling and grounded guidance answers.
CONTEXTUAL_MODEL = VISION_MODEL
REASONING_HEADROOM = 768  # extra completion tokens for gpt-oss's (non-disableable) low-effort reasoning
EMBED_MODEL = "@cf/baai/bge-small-en-v1.5"
EMBED_DIMS = 384


def _tokens(text: str) -> int:
    """Conservative token estimate: ~4 ASCII chars per token, but 1 token per non-ASCII char (CJK, emoji...)."""
    ascii_chars = sum(1 for ch in text if ord(ch) < 128)
    return max(1, math.ceil(ascii_chars / 4) + (len(text) - ascii_chars))


class CloudflareClient:
    def __init__(self, account_id: str, api_token: str, http: AllowListedClient | None = None):
        if not account_id or not api_token:
            raise SourceNotConfigured()
        self.account_id, self._token = account_id, api_token
        # 429 from Workers AI means rate/daily limit: surface it (QuotaExhausted) instead of retrying.
        self.http = http or AllowListedClient(timeout_s=45.0, retries=1, max_concurrency=2, retry_on_429=False)

    async def run(self, model: str, payload: dict) -> dict:
        # Single outbound choke point: every string anywhere in the payload is redacted (nested structures, tool
        # arguments, embedding inputs, explanation context). Image bytes are not text and pass through only after
        # sanitize_image + explicit consent.
        payload = sanitize_outbound(payload)
        resp = await self.http.request("POST", API.format(account=self.account_id, model=model),
                                       headers={"Authorization": f"Bearer {self._token}"}, json=payload)
        if resp.status_code in (401, 403):
            raise SourceFailed("Workers AI authentication failed")
        if resp.status_code == 429:
            raise ProviderRefused()  # refused before inference (e.g. 4006): settled at zero by the budget
        try:
            body = resp.json()
        except ValueError as e:
            raise SourceFailed("malformed JSON from Workers AI") from e
        if resp.status_code != 200 or not isinstance(body, dict) or not body.get("success"):
            codes = [e.get("code") for e in (body.get("errors") or []) if isinstance(e, dict)] if isinstance(
                body, dict) else []
            raise SourceFailed(f"Workers AI error status={resp.status_code} codes={codes}")
        result = body.get("result")
        if not isinstance(result, dict):
            raise SourceFailed("Workers AI result missing")
        return result


def _extract_text(result: dict) -> str:
    """Recognised shapes only: {"response": str|dict}, OpenAI-style choices, Responses-style output items."""
    r = result.get("response")
    if isinstance(r, str):
        return r
    if isinstance(r, (dict, list)):
        return json.dumps(r)
    choices = result.get("choices")
    if isinstance(choices, list) and choices and isinstance(choices[0], dict):
        msg = choices[0].get("message") or {}
        if isinstance(msg.get("content"), str):
            if choices[0].get("finish_reason") == "length":
                # Release fix R-3: partial output cut off by the token limit. Fail closed with the real cause instead of
                # surfacing it later as a misleading JSONDecodeError (release smoke test d-q3).
                raise SourceFailed("Workers AI output truncated (finish_reason=length)")
            return msg["content"]
        if msg.get("content") is None and choices[0].get("finish_reason") == "length":
            # The token budget went to reasoning. The reasoning trace is not an answer: fail, never substitute it.
            raise SourceFailed("Workers AI output truncated before an answer (finish_reason=length)")
    output = result.get("output")
    if isinstance(output, list):
        texts = [c.get("text") for item in output if isinstance(item, dict)
                 for c in (item.get("content") or []) if isinstance(c, dict) and c.get("type") == "output_text"]
        if texts and all(isinstance(t, str) for t in texts):
            return "".join(texts)
    raise SourceFailed("unrecognised Workers AI output shape")


def _usage(result: dict, model: str, prompt: str, completion: str) -> tuple[ModelUsage, dict]:
    u = result.get("usage") if isinstance(result.get("usage"), dict) else {}
    tin = u.get("prompt_tokens") or u.get("input_tokens")
    tout = u.get("completion_tokens") or u.get("output_tokens")
    measured = isinstance(tin, int) and isinstance(tout, int)
    if not measured:
        tin, tout = _tokens(prompt), _tokens(completion)
    reported_neurons = u.get("neurons")
    from_tokens = estimate_neurons(model, tin, tout)
    if measured and isinstance(reported_neurons, int | float) and not isinstance(reported_neurons, bool) \
            and math.isfinite(reported_neurons) and reported_neurons >= 0:
        # Review L2: never settle below the published token price (a 0 or tiny report must not refund the call).
        if reported_neurons >= 0.99 * from_tokens:
            neurons, nsrc = float(reported_neurons), "reported"
        else:
            neurons, nsrc = from_tokens, "reported_below_token_price_used_token_price"
    else:
        neurons, nsrc = from_tokens, "estimated_from_tokens"
    usage = ModelUsage(model_id=model, input_tokens=tin, output_tokens=tout, estimated_neurons=neurons)
    return usage, {"input_tokens": tin, "output_tokens": tout, "tokens_source": "reported" if measured else
                   "estimated_chars_div_4", "neurons_estimate": neurons, "neurons_source": nsrc}


class CloudflareTextGenerationProvider:
    """Text generation. Default gpt-oss-20b (reasoning model: `reasoning_headroom` extra tokens are reserved for its
    non-disableable reasoning). With model_id=VISION_MODEL (Gemma 4) it runs text-only with thinking disabled."""

    model_id = TEXT_MODEL

    def __init__(self, client: CloudflareClient, budget: InferenceBudget, analysis: AnalysisBudget,
                 model_id: str | None = None, reasoning_headroom: int = REASONING_HEADROOM):
        self.client, self.budget, self.analysis = client, budget, analysis
        if model_id is not None:
            self.model_id = model_id
        self.reasoning_headroom = reasoning_headroom

    async def generate(self, system: str, user: str, *, max_tokens: int,
                       json_schema: dict | None = None) -> TextGeneration:
        messages = [{"role": "system", "content": system}, {"role": "user", "content": user}]
        if self.model_id == TEXT_MODEL:
            total = max_tokens + self.reasoning_headroom
            payload: dict[str, Any] = {"messages": messages, "max_tokens": total, "temperature": 0,
                                       "reasoning": {"effort": "low"}}
        else:  # Gemma 4: no reasoning tokens when thinking is disabled
            total = max_tokens
            payload = {"messages": messages, "max_completion_tokens": total, "max_tokens": total, "temperature": 0,
                       "chat_template_kwargs": {"enable_thinking": False}}
        if json_schema is not None:
            payload["response_format"] = {"type": "json_schema", "json_schema": json_schema}
        est = estimate_neurons(self.model_id, _tokens(system + user), total)

        async def call():
            result = await self.client.run(self.model_id, payload)
            text = _extract_text(result)
            usage, rec = _usage(result, self.model_id, system + user, text)
            actual = usage.estimated_neurons if rec["tokens_source"] == "reported" else None  # never refund guesses
            return TextGeneration(text=text, usage=usage), actual, rec

        return await self.budget.run(self.analysis, self.model_id, est, call)


class CloudflareVisionProvider:
    model_id = VISION_MODEL

    def __init__(self, client: CloudflareClient, budget: InferenceBudget, analysis: AnalysisBudget):
        self.client, self.budget, self.analysis = client, budget, analysis

    async def describe(self, image_bytes: bytes, mime_type: str, instruction: str, *,
                       max_tokens: int) -> TextGeneration:
        if mime_type not in ("image/png", "image/jpeg", "image/webp"):
            raise ValueError("unsupported image type")
        url = f"data:{mime_type};base64,{base64.b64encode(image_bytes).decode('ascii')}"
        payload = {"messages": [{"role": "user", "content": [{"type": "text", "text": instruction},
                                                             {"type": "image_url", "image_url": {"url": url}}]}],
                   "max_completion_tokens": max_tokens, "max_tokens": max_tokens, "temperature": 0,
                   "chat_template_kwargs": {"enable_thinking": False}}
        # Image token cost is not documented; reserve pessimistically (≈1,600 tokens per image). Settled on the
        # reported usage (prompt_tokens include the image).
        est = estimate_neurons(self.model_id, _tokens(instruction) + 1600, max_tokens)

        async def call():
            result = await self.client.run(self.model_id, payload)
            text = _extract_text(result)
            usage, rec = _usage(result, self.model_id, instruction, text)
            rec["image_tokens"] = "included in reported prompt_tokens; reservation assumed 1600"
            return TextGeneration(text=text, usage=usage), None if rec["tokens_source"] != "reported" else \
                usage.estimated_neurons, rec

        return await self.budget.run(self.analysis, self.model_id, est, call)


class CloudflareEmbeddingProvider:
    model_id = EMBED_MODEL
    dimensions = EMBED_DIMS
    pooling = "mean"

    def __init__(self, client: CloudflareClient, budget: InferenceBudget, analysis: AnalysisBudget):
        self.client, self.budget, self.analysis = client, budget, analysis

    async def embed(self, texts: list[str]) -> list[list[float]]:
        if not texts or len(texts) > 100:
            raise ValueError("1-100 texts per request")
        est = estimate_neurons(self.model_id, sum(_tokens(t) for t in texts), 0)

        async def call():
            result = await self.client.run(self.model_id, {"text": texts, "pooling": self.pooling})
            data = result.get("data")
            if (not isinstance(data, list) or len(data) != len(texts)
                    or any(not isinstance(v, list) or len(v) != EMBED_DIMS for v in data)):
                raise SourceFailed("unexpected embedding shape")
            if result.get("pooling") not in (None, self.pooling):
                raise SourceFailed("unexpected pooling")
            u = result.get("usage") if isinstance(result.get("usage"), dict) else {}
            tin = u.get("prompt_tokens")
            if isinstance(tin, int) and not isinstance(tin, bool) and tin >= 0:
                actual = estimate_neurons(self.model_id, tin, 0)  # bge reports tokens, not neurons
                rec = {"input_tokens": tin, "tokens_source": "reported", "neurons_estimate": actual,
                       "neurons_source": "computed_from_reported_tokens"}
                return [[float(x) for x in v] for v in data], actual, rec
            return [[float(x) for x in v] for v in data], None, {"input_tokens_estimate": sum(map(_tokens, texts)),
                                                                  "neurons_estimate": est}

        return await self.budget.run(self.analysis, self.model_id, est, call)


class CloudflareToolCallingProvider:
    """Native tool selection via gpt-oss-20b `tools`. The caller passes an allow-list of tool schemas; any
    returned call naming an unknown tool or with non-object arguments is discarded. Nothing is executed here."""

    model_id = TEXT_MODEL

    def __init__(self, client: CloudflareClient, budget: InferenceBudget, analysis: AnalysisBudget):
        self.client, self.budget, self.analysis = client, budget, analysis

    async def choose_tools(self, system: str, user: str, tools: list[dict], *, max_tokens: int) -> list[ToolCall]:
        allowed = {t["name"] for t in tools}
        total = max_tokens + REASONING_HEADROOM
        payload = {"messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
                   "tools": [{"type": "function", "function": t} for t in tools], "max_tokens": total,
                   "temperature": 0, "reasoning": {"effort": "low"}}
        est = estimate_neurons(self.model_id, _tokens(system + user + json.dumps(tools)), total)

        async def call():
            result = await self.client.run(self.model_id, payload)
            raw = result.get("tool_calls")
            if raw is None and isinstance(result.get("choices"), list) and result["choices"]:
                raw = (result["choices"][0].get("message") or {}).get("tool_calls")
            calls: list[ToolCall] = []
            for c in raw or []:
                fn = c.get("function", c) if isinstance(c, dict) else {}
                name, args = fn.get("name"), fn.get("arguments")
                if isinstance(args, str):
                    try:
                        args = json.loads(args)
                    except ValueError:
                        continue
                if name in allowed and isinstance(args, dict):
                    calls.append(ToolCall(name=name, arguments=args))
            usage, rec = _usage(result, self.model_id, system + user, json.dumps(raw or []))
            return calls, usage.estimated_neurons if rec["tokens_source"] == "reported" else None, rec

        return await self.budget.run(self.analysis, self.model_id, est, call)
