"""
Shared LLM provider abstraction.
Supports Google Gemini with automatic multi-key + fallback-model failover
(`LLM_API_KEY` -> `LLM_FALLBACK_API_KEYS` across `LLM_MODEL` -> `LLM_FALLBACK_MODEL`),
as well as OpenAI-compatible local/cloud endpoints.
"""
import asyncio
import base64
import json
import re
from typing import Any, AsyncGenerator, Awaitable, Callable, Optional
import httpx

try:
    from openai import AsyncOpenAI
except Exception:
    AsyncOpenAI = None
import google.generativeai as genai

from app.config import settings

ToolExecutor = Callable[[str, dict[str, Any]], Awaitable[Any]]

_THINK_BLOCK_RE = re.compile(r"<think>.*?</think>", re.DOTALL | re.IGNORECASE)
_GEMINI_LOCK = asyncio.Lock()
_GEMINI_METRICS: dict[str, Any] = {
    "last_active_slot": None,
    "last_active_model": None,
    "fallback_activations": 0,
    "last_error": None,
}


def get_gemini_runtime_status() -> dict[str, Any]:
    keys = settings.gemini_api_keys_list
    return {
        "configured_keys_count": len(keys),
        "primary_model": settings.LLM_MODEL,
        "fallback_model": settings.LLM_FALLBACK_MODEL,
        **_GEMINI_METRICS,
    }


def _iter_gemini_candidates() -> list[tuple[int, str, str]]:
    """Build ordered (slot_index, model_name, api_key) fallback schedule without exposing raw keys."""
    keys = settings.gemini_api_keys_list
    if not keys:
        return []
    models = [settings.LLM_MODEL]
    fb_model = (settings.LLM_FALLBACK_MODEL or "").strip()
    if fb_model and fb_model not in models:
        models.append(fb_model)
    attempts: list[tuple[int, str, str]] = []
    for m in models:
        for idx, k in enumerate(keys, start=1):
            attempts.append((idx, m, k))
    return attempts


def _mask_key(k: str) -> str:
    return f"{k[:6]}..len{len(k)}" if len(k) > 8 else "***"


def is_gemini_provider() -> bool:
    """Return True only when configured to use Google Gemini."""
    return settings.LLM_PROVIDER.strip().lower() == "gemini"


def strip_think_tags(text: str) -> str:
    """Remove optional <think>...</think> reasoning blocks emitted by local reasoning models."""
    if not text:
        return ""
    return _THINK_BLOCK_RE.sub("", text).strip()


def strip_json_fences(text: str) -> str:
    """Clean markdown code fences around JSON output."""
    cleaned = strip_think_tags(text)
    if cleaned.startswith("```json"):
        cleaned = cleaned[7:]
    elif cleaned.startswith("```"):
        cleaned = cleaned[3:]
    if cleaned.endswith("```"):
        cleaned = cleaned[:-3]
    return cleaned.strip()


def _get_openai_client():
    if AsyncOpenAI is None:
        raise RuntimeError("Install 'openai' package to use OpenAI-compatible chat client")
    return AsyncOpenAI(
        base_url=settings.LLM_BASE_URL,
        api_key=settings.LLM_API_KEY or "lm-studio",
        timeout=120.0,
    )


def _configure_gemini(api_key: Optional[str] = None):
    key = api_key or (settings.gemini_api_keys_list[0] if settings.gemini_api_keys_list else settings.LLM_API_KEY)
    genai.configure(api_key=key)


async def _httpx_gemini_generate_content(
    *,
    api_key: str,
    model_name: str,
    contents: list[dict[str, Any]],
    system_prompt: Optional[str] = None,
) -> str:
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model_name}:generateContent"
    payload: dict[str, Any] = {"contents": contents}
    if system_prompt:
        payload["systemInstruction"] = {"parts": [{"text": system_prompt}]}
    async with httpx.AsyncClient(timeout=25.0) as client:
        resp = await client.post(
            url,
            params={"key": api_key},
            json=payload,
        )
        resp.raise_for_status()
        data = resp.json()
    cands = data.get("candidates") or []
    if not cands:
        return ""
    parts = (cands[0].get("content") or {}).get("parts") or []
    return "".join(str(p.get("text", "")) for p in parts if isinstance(p, dict))


async def run_chat_with_tools(
    system_prompt: str,
    history: list[dict[str, str]],
    user_message: str,
    tool_definitions: list[dict[str, Any]],
    tool_executor: ToolExecutor,
    max_calls: int = 5,
) -> str:
    """
    Execute a multi-turn chat request with optional tool/function calling.

    Args:
        system_prompt: System instructions for the assistant.
        history: Prior turns as [{"role": "user" | "assistant", "content": str}].
        user_message: Current user message.
        tool_definitions: Gemini-style tool dicts with name, description, parameters.
        tool_executor: Async callback (fn_name, fn_args) -> result dict.
        max_calls: Maximum tool-calling rounds before forcing a final answer.
    """
    if is_gemini_provider():
        try:
            return await _run_gemini_chat(
                system_prompt=system_prompt,
                history=history,
                user_message=user_message,
                tool_definitions=tool_definitions,
                tool_executor=tool_executor,
                max_calls=max_calls,
            )
        except Exception:
            if settings.LMSTUDIO_FALLBACK_URL and AsyncOpenAI is not None:
                return await _run_openai_chat(
                    system_prompt=system_prompt,
                    history=history,
                    user_message=user_message,
                    tool_definitions=tool_definitions,
                    tool_executor=tool_executor,
                    max_calls=max_calls,
                    base_url_override=settings.LMSTUDIO_FALLBACK_URL,
                    model_override=settings.LMSTUDIO_FALLBACK_MODEL,
                )
            raise
    return await _run_openai_chat(
        system_prompt=system_prompt,
        history=history,
        user_message=user_message,
        tool_definitions=tool_definitions,
        tool_executor=tool_executor,
        max_calls=max_calls,
    )


async def _httpx_openai_chat_completion(
    base_url: str,
    api_key: str,
    model: str,
    messages: list[dict[str, Any]],
    tools: Optional[list[dict[str, Any]]] = None,
) -> dict[str, Any]:
    import httpx
    url = base_url.rstrip("/") + "/chat/completions"
    payload: dict[str, Any] = {"model": model, "messages": messages}
    if tools:
        payload["tools"] = tools
    async with httpx.AsyncClient(timeout=45.0) as client:
        resp = await client.post(
            url,
            headers={"Authorization": f"Bearer {api_key}"},
            json=payload,
        )
        resp.raise_for_status()
        return resp.json()


async def _run_openai_chat(
    system_prompt: str,
    history: list[dict[str, str]],
    user_message: str,
    tool_definitions: list[dict[str, Any]],
    tool_executor: ToolExecutor,
    max_calls: int,
    base_url_override: Optional[str] = None,
    model_override: Optional[str] = None,
) -> str:
    messages: list[dict[str, Any]] = [{"role": "system", "content": system_prompt}]
    for msg in history:
        role = "user" if msg.get("role", "").lower() == "user" else "assistant"
        messages.append({"role": role, "content": msg.get("content", "")})
    messages.append({"role": "user", "content": user_message})

    openai_tools = (
        [{"type": "function", "function": t} for t in tool_definitions]
        if tool_definitions
        else None
    )

    if AsyncOpenAI is None:
        # Pure httpx OpenAI-compatible fallback
        for _ in range(max_calls):
            data = await _httpx_openai_chat_completion(
                settings.LLM_BASE_URL,
                settings.LLM_API_KEY or "lm-studio",
                settings.LLM_MODEL,
                messages,
                tools=openai_tools,
            )
            msg = data["choices"][0]["message"]
            tool_calls = msg.get("tool_calls") or []
            if not tool_calls:
                return strip_think_tags(msg.get("content") or "")
            messages.append(msg)
            for tc in tool_calls:
                fn_name = tc["function"]["name"]
                try:
                    fn_args = json.loads(tc["function"].get("arguments") or "{}")
                except json.JSONDecodeError:
                    fn_args = {}
                try:
                    tool_res = await tool_executor(fn_name, fn_args)
                except Exception as e:
                    tool_res = {"error": str(e)}
                messages.append({
                    "role": "tool",
                    "tool_call_id": tc.get("id") or fn_name,
                    "content": json.dumps(tool_res, default=str)[:3000],
                })
        final_data = await _httpx_openai_chat_completion(
            settings.LLM_BASE_URL,
            settings.LLM_API_KEY or "lm-studio",
            settings.LLM_MODEL,
            messages,
        )
        return strip_think_tags(final_data["choices"][0]["message"].get("content") or "")

    client = (
        AsyncOpenAI(base_url=base_url_override, api_key="lm-studio", timeout=60.0)
        if base_url_override
        else _get_openai_client()
    )
    active_model = model_override or settings.LLM_MODEL

    for _ in range(max_calls):
        kwargs: dict[str, Any] = {
            "model": active_model,
            "messages": messages,
        }
        if settings.LLM_REASONING_EFFORT:
            kwargs["reasoning_effort"] = settings.LLM_REASONING_EFFORT
        if openai_tools:
            kwargs["tools"] = openai_tools

        resp = await client.chat.completions.create(**kwargs)
        choice_msg = resp.choices[0].message

        if not choice_msg.tool_calls:
            return strip_think_tags(choice_msg.content or "")

        # Record assistant tool call message
        messages.append({
            "role": "assistant",
            "content": choice_msg.content or "",
            "tool_calls": [
                {
                    "id": tc.id,
                    "type": "function",
                    "function": {
                        "name": tc.function.name,
                        "arguments": tc.function.arguments or "{}",
                    },
                }
                for tc in choice_msg.tool_calls
            ],
        })

        # Execute each tool call and append result
        for tc in choice_msg.tool_calls:
            fn_name = tc.function.name
            try:
                fn_args = json.loads(tc.function.arguments or "{}")
                if not isinstance(fn_args, dict):
                    fn_args = {}
            except json.JSONDecodeError:
                fn_args = {}

            try:
                tool_res = await tool_executor(fn_name, fn_args)
            except Exception as e:
                tool_res = {"error": str(e)}

            messages.append({
                "role": "tool",
                "tool_call_id": tc.id,
                "content": json.dumps(tool_res, default=str)[:3000],
            })

    # Final completion without tools if loop hit max_calls
    final_kwargs: dict[str, Any] = {
        "model": settings.LLM_MODEL,
        "messages": messages,
    }
    if settings.LLM_REASONING_EFFORT:
        final_kwargs["reasoning_effort"] = settings.LLM_REASONING_EFFORT
    final_resp = await client.chat.completions.create(**final_kwargs)
    return strip_think_tags(final_resp.choices[0].message.content or "")


async def stream_chat_with_tools(
    system_prompt: str,
    history: list[dict[str, str]],
    user_message: str,
    tool_definitions: list[dict[str, Any]],
    tool_executor: ToolExecutor,
    max_calls: int = 5,
) -> AsyncGenerator[str, None]:
    """
    Stream assistant text chunks in real time while resolving any tool calls.
    """
    if is_gemini_provider() or AsyncOpenAI is None:
        text = await (
            _run_gemini_chat(
                system_prompt=system_prompt,
                history=history,
                user_message=user_message,
                tool_definitions=tool_definitions,
                tool_executor=tool_executor,
                max_calls=max_calls,
            )
            if is_gemini_provider()
            else _run_openai_chat(
                system_prompt=system_prompt,
                history=history,
                user_message=user_message,
                tool_definitions=tool_definitions,
                tool_executor=tool_executor,
                max_calls=max_calls,
            )
        )
        chunk_size = 12
        for i in range(0, len(text), chunk_size):
            yield text[i:i + chunk_size]
        return

    client = _get_openai_client()
    messages: list[dict[str, Any]] = [{"role": "system", "content": system_prompt}]
    for msg in history:
        role = "user" if msg.get("role", "").lower() == "user" else "assistant"
        messages.append({"role": role, "content": msg.get("content", "")})
    messages.append({"role": "user", "content": user_message})

    openai_tools = (
        [{"type": "function", "function": t} for t in tool_definitions]
        if tool_definitions
        else None
    )

    for _ in range(max_calls):
        kwargs: dict[str, Any] = {
            "model": settings.LLM_MODEL,
            "messages": messages,
            "stream": True,
        }
        if settings.LLM_REASONING_EFFORT:
            kwargs["reasoning_effort"] = settings.LLM_REASONING_EFFORT
        if openai_tools:
            kwargs["tools"] = openai_tools

        stream = await client.chat.completions.create(**kwargs)
        tc_map: dict[int, dict[str, str]] = {}
        assistant_content = ""
        in_think = False

        async for chunk in stream:
            if not chunk.choices:
                continue
            delta = chunk.choices[0].delta
            if delta.tool_calls:
                for tc in delta.tool_calls:
                    idx = tc.index if tc.index is not None else 0
                    entry = tc_map.setdefault(idx, {"id": "", "name": "", "args": ""})
                    if tc.id:
                        entry["id"] = tc.id
                    if tc.function and tc.function.name:
                        entry["name"] += tc.function.name
                    if tc.function and tc.function.arguments:
                        entry["args"] += tc.function.arguments
            if delta.content:
                assistant_content += delta.content
                piece = delta.content
                if "<think>" in piece:
                    in_think = True
                if not in_think:
                    yield piece
                elif "</think>" in piece:
                    in_think = False
                    after = piece.split("</think>", 1)[1]
                    if after:
                        yield after

        if not tc_map:
            return

        # Execute tool calls and append results
        ordered_calls = [tc_map[k] for k in sorted(tc_map.keys())]
        messages.append({
            "role": "assistant",
            "content": assistant_content,
            "tool_calls": [
                {
                    "id": tc["id"] or f"call_{i}",
                    "type": "function",
                    "function": {"name": tc["name"], "arguments": tc["args"] or "{}"},
                }
                for i, tc in enumerate(ordered_calls)
            ],
        })

        for i, tc in enumerate(ordered_calls):
            fn_name = tc["name"]
            try:
                fn_args = json.loads(tc["args"] or "{}")
                if not isinstance(fn_args, dict):
                    fn_args = {}
            except json.JSONDecodeError:
                fn_args = {}

            try:
                tool_res = await tool_executor(fn_name, fn_args)
            except Exception as e:
                tool_res = {"error": str(e)}

            messages.append({
                "role": "tool",
                "tool_call_id": tc["id"] or f"call_{i}",
                "content": json.dumps(tool_res, default=str)[:3000],
            })

    # Final streaming completion without tools
    final_kwargs: dict[str, Any] = {
        "model": settings.LLM_MODEL,
        "messages": messages,
        "stream": True,
    }
    if settings.LLM_REASONING_EFFORT:
        final_kwargs["reasoning_effort"] = settings.LLM_REASONING_EFFORT
    final_stream = await client.chat.completions.create(**final_kwargs)
    async for chunk in final_stream:
        if chunk.choices and chunk.choices[0].delta.content:
            yield chunk.choices[0].delta.content


async def _run_gemini_chat(
    system_prompt: str,
    history: list[dict[str, str]],
    user_message: str,
    tool_definitions: list[dict[str, Any]],
    tool_executor: ToolExecutor,
    max_calls: int,
) -> str:
    attempts = _iter_gemini_candidates()
    if not attempts:
        raise RuntimeError("No Gemini API keys configured.")

    chat_history = []
    for msg in history:
        role = "user" if msg.get("role", "").lower() == "user" else "model"
        chat_history.append({"role": role, "parts": [msg.get("content", "")]})

    last_exc: Optional[Exception] = None
    for attempt_pos, (slot_idx, model_name, api_key) in enumerate(attempts):
        try:
            async with _GEMINI_LOCK:
                _configure_gemini(api_key)
                model = genai.GenerativeModel(
                    model_name=model_name,
                    system_instruction=system_prompt,
                    tools=[{"function_declarations": tool_definitions}] if tool_definitions else None,
                )
                chat = model.start_chat(history=chat_history)
                response = chat.send_message(user_message)

            calls = 0
            while calls < max_calls:
                if not (response.candidates and response.candidates[0].content.parts):
                    break
                part = response.candidates[0].content.parts[0]
                if not (
                    hasattr(part, "function_call")
                    and part.function_call
                    and getattr(part.function_call, "name", "")
                ):
                    break

                fn_name = part.function_call.name
                fn_args = dict(part.function_call.args) if part.function_call.args else {}
                try:
                    tool_res = await tool_executor(fn_name, fn_args)
                except Exception as e:
                    tool_res = {"error": str(e)}

                async with _GEMINI_LOCK:
                    _configure_gemini(api_key)
                    response = chat.send_message(
                        genai.protos.Part(
                            function_response=genai.protos.FunctionResponse(
                                name=fn_name,
                                response={"result": json.dumps(tool_res, default=str)[:3000]},
                            )
                        )
                    )
                calls += 1

            _GEMINI_METRICS["last_active_slot"] = slot_idx
            _GEMINI_METRICS["last_active_model"] = model_name
            if attempt_pos > 0:
                _GEMINI_METRICS["fallback_activations"] += 1

            try:
                return response.text or ""
            except Exception:
                if response.candidates and response.candidates[0].content.parts:
                    return getattr(response.candidates[0].content.parts[0], "text", "") or ""
                return ""
        except Exception as exc:
            last_exc = exc
            _GEMINI_METRICS["last_error"] = f"slot {slot_idx} ({model_name}): {type(exc).__name__}"
            continue

    raise last_exc or RuntimeError("All Gemini API key/model attempts failed.")


async def generate_text(prompt: str, system_prompt: Optional[str] = None) -> str:
    """Generate text from Gemini (trying primary + fallback keys/models), OpenAI-compatible, or optional OpenRouter."""
    messages: list[dict[str, str]] = []
    if system_prompt:
        messages.append({"role": "system", "content": system_prompt})
    messages.append({"role": "user", "content": prompt})

    try:
        if is_gemini_provider():
            attempts = _iter_gemini_candidates()
            if not attempts:
                raise RuntimeError("No Gemini API keys configured.")
            last_exc: Optional[Exception] = None
            for attempt_pos, (slot_idx, model_name, api_key) in enumerate(attempts):
                try:
                    txt = await _httpx_gemini_generate_content(
                        api_key=api_key,
                        model_name=model_name,
                        contents=[{"role": "user", "parts": [{"text": prompt}]}],
                        system_prompt=system_prompt,
                    )
                    _GEMINI_METRICS["last_active_slot"] = slot_idx
                    _GEMINI_METRICS["last_active_model"] = model_name
                    if attempt_pos > 0:
                        _GEMINI_METRICS["fallback_activations"] += 1
                    return txt
                except Exception as exc:
                    last_exc = exc
                    _GEMINI_METRICS["last_error"] = f"slot {slot_idx} ({model_name}): {type(exc).__name__}"
                    continue
            raise last_exc or RuntimeError("All Gemini key/model attempts failed.")

        if AsyncOpenAI is None:
            data = await _httpx_openai_chat_completion(
                settings.LLM_BASE_URL,
                settings.LLM_API_KEY or "lm-studio",
                settings.LLM_MODEL,
                messages,
            )
            return strip_think_tags(data["choices"][0]["message"].get("content") or "")

        client = _get_openai_client()
        kwargs: dict[str, Any] = {
            "model": settings.LLM_MODEL,
            "messages": messages,
        }
        if settings.LLM_REASONING_EFFORT:
            kwargs["reasoning_effort"] = settings.LLM_REASONING_EFFORT

        resp = await client.chat.completions.create(**kwargs)
        return strip_think_tags(resp.choices[0].message.content or "")
    except Exception:
        if is_gemini_provider() and settings.LMSTUDIO_FALLBACK_URL:
            try:
                data = await _httpx_openai_chat_completion(
                    settings.LMSTUDIO_FALLBACK_URL,
                    "lm-studio",
                    settings.LMSTUDIO_FALLBACK_MODEL,
                    messages,
                )
                return strip_think_tags(data["choices"][0]["message"].get("content") or "")
            except Exception:
                pass
        if settings.OPENROUTER_API_KEY:
            data = await _httpx_openai_chat_completion(
                "https://openrouter.ai/api/v1",
                settings.OPENROUTER_API_KEY,
                settings.OPENROUTER_MODEL,
                messages,
            )
            return strip_think_tags(data["choices"][0]["message"].get("content") or "")
        raise


async def generate_vision_text(image_bytes: bytes, mime_type: str, prompt: str) -> str:
    """Run vision-language extraction with automatic Gemini multi-key/model fallback."""
    if is_gemini_provider():
        b64 = base64.b64encode(image_bytes).decode("utf-8")
        contents = [
            {
                "role": "user",
                "parts": [
                    {"inlineData": {"mimeType": mime_type, "data": b64}},
                    {"text": prompt},
                ],
            }
        ]
        last_exc: Optional[Exception] = None
        for attempt_pos, (slot_idx, model_name, api_key) in enumerate(_iter_gemini_candidates()):
            try:
                txt = await _httpx_gemini_generate_content(
                    api_key=api_key,
                    model_name=model_name,
                    contents=contents,
                )
                _GEMINI_METRICS["last_active_slot"] = slot_idx
                _GEMINI_METRICS["last_active_model"] = model_name
                if attempt_pos > 0:
                    _GEMINI_METRICS["fallback_activations"] += 1
                return txt
            except Exception as exc:
                last_exc = exc
                _GEMINI_METRICS["last_error"] = f"slot {slot_idx} ({model_name}): {type(exc).__name__}"
                continue
        raise last_exc or RuntimeError("All Gemini vision attempts failed.")

    client = _get_openai_client()
    b64 = base64.b64encode(image_bytes).decode("utf-8")
    kwargs: dict[str, Any] = {
        "model": settings.LLM_MODEL,
        "messages": [
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": prompt},
                    {
                        "type": "image_url",
                        "image_url": {"url": f"data:{mime_type};base64,{b64}"},
                    },
                ],
            }
        ],
    }
    if settings.LLM_REASONING_EFFORT:
        kwargs["reasoning_effort"] = settings.LLM_REASONING_EFFORT

    resp = await client.chat.completions.create(**kwargs)
    return strip_think_tags(resp.choices[0].message.content or "")
