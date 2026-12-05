"""One function per AI service. Each takes a ready HTTP client, the key and the model, and returns a ``Completion``.

Every failure becomes an ``LlmUnavailable`` with a plain-English hint that never contains the key.
"""

from __future__ import annotations

import asyncio
import base64
from collections.abc import Awaitable, Callable
import json
import os
import re
import shutil
import tempfile
from pathlib import Path
from typing import Any

import httpx

from supertutor.llm.secrets import redact
from supertutor.llm.types import Completion, LlmUnavailable

Message = dict[str, Any]
ANTHROPIC_URL = "https://api.anthropic.com/v1/messages"
OPENAI_URL = "https://api.openai.com/v1/chat/completions"
GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
ANTHROPIC_MAX = 4096
REASONING_MAX = 8192  # reasoning models spend part of the cap thinking


def _b64(png: bytes) -> str:
    return base64.b64encode(png).decode()


def _fail(label: str, status: int, body: str, model: str, key: str) -> LlmUnavailable:
    try:
        message = (json.loads(body).get("error") or {}).get("message") or body
    except (ValueError, AttributeError):
        message = body
    message = redact(str(message), key)[:200]
    if status in (401, 403) or (status == 400 and re.search(r"api[ _-]?key", message, re.I)):  # Gemini answers a bad key with 400
        return LlmUnavailable("invalid_key", f"{label} rejected the API key. Check it in Settings.")
    if status == 429:
        return LlmUnavailable("rate_limited", f"{label} says you've reached a rate or quota limit. Wait a little, or switch provider in Settings.")
    if status == 404 or (status == 400 and "model" in message.lower()):
        return LlmUnavailable("other", f"{label} doesn't have a model called '{model}'. Pick another model in Settings.")
    return LlmUnavailable("other", f"{label} had a problem (HTTP {status}). Try again in a moment. {message}".strip())


async def _post(client: httpx.AsyncClient, label: str, url: str, headers: dict[str, str], payload: dict, model: str, key: str) -> dict:
    try:
        response = await client.post(url, headers=headers, json=payload)
    except httpx.TransportError as exc:
        raise LlmUnavailable("network", f"Couldn't reach {label}. Check your internet connection and try again.") from exc
    if response.status_code >= 400:
        raise _fail(label, response.status_code, response.text, model, key)
    try:
        return response.json()
    except ValueError as exc:
        raise LlmUnavailable("other", f"{label} sent a reply the app couldn't read. Try again.") from exc


def _nonempty(label: str, text: str) -> str:
    if not text.strip():
        raise LlmUnavailable("other", f"{label} returned an empty reply. Try again.")
    return text


async def call_anthropic(client: httpx.AsyncClient, key: str, model: str, system: str, messages: list[Message], images: list[bytes] | None) -> Completion:
    msgs = [dict(m) for m in messages]
    if images:
        blocks = [{"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": _b64(images[0])}}]
        msgs[-1] = {"role": msgs[-1]["role"], "content": [*blocks, {"type": "text", "text": msgs[-1]["content"]}]}
    data = await _post(
        client, "Claude", ANTHROPIC_URL,
        {"x-api-key": key, "anthropic-version": "2023-06-01", "content-type": "application/json"},
        {"model": model, "max_tokens": ANTHROPIC_MAX, "system": system, "messages": msgs}, model, key,
    )
    text = "".join(b.get("text", "") for b in data.get("content", []) if b.get("type") == "text")
    usage = data.get("usage") or {}
    return Completion(_nonempty("Claude", text), data.get("model") or model, usage.get("input_tokens"), usage.get("output_tokens"))


async def call_openai(client: httpx.AsyncClient, key: str, model: str, system: str, messages: list[Message], images: list[bytes] | None) -> Completion:
    msgs: list[Message] = [{"role": "system", "content": system}, *[dict(m) for m in messages]]
    if images:
        msgs[-1] = {"role": msgs[-1]["role"], "content": [
            {"type": "text", "text": msgs[-1]["content"]},
            {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{_b64(images[0])}"}},
        ]}
    data = await _post(
        client, "OpenAI", OPENAI_URL, {"Authorization": f"Bearer {key}", "content-type": "application/json"},
        {"model": model, "messages": msgs, "max_completion_tokens": REASONING_MAX}, model, key,
    )
    try:
        text = data["choices"][0]["message"]["content"] or ""
    except (KeyError, IndexError, TypeError):
        text = ""
    usage = data.get("usage") or {}
    return Completion(_nonempty("OpenAI", text), data.get("model") or model, usage.get("prompt_tokens"), usage.get("completion_tokens"))


async def call_gemini(client: httpx.AsyncClient, key: str, model: str, system: str, messages: list[Message], images: list[bytes] | None) -> Completion:
    contents = [{"role": "model" if m["role"] == "assistant" else "user", "parts": [{"text": m["content"]}]} for m in messages]
    if images:
        contents[-1]["parts"].insert(0, {"inlineData": {"mimeType": "image/png", "data": _b64(images[0])}})
    data = await _post(
        client, "Gemini", GEMINI_URL.format(model=model),
        {"x-goog-api-key": key, "content-type": "application/json"},  # a header, so the key never appears in a URL or a log
        {"systemInstruction": {"parts": [{"text": system}]}, "contents": contents, "generationConfig": {"maxOutputTokens": REASONING_MAX}},
        model, key,
    )
    try:
        text = "".join(p.get("text", "") for p in data["candidates"][0]["content"]["parts"])
    except (KeyError, IndexError, TypeError):
        text = ""
    usage = data.get("usageMetadata") or {}
    return Completion(_nonempty("Gemini", text), model, usage.get("promptTokenCount"), usage.get("candidatesTokenCount"))


# ---- Claude through the student's own Claude Code sign-in ----------------------------------------------------------

Runner = Callable[[list[str], str, str, dict[str, str]], Awaitable[tuple[int, str, str]]]


async def default_runner(argv: list[str], stdin: str, cwd: str, env: dict[str, str]) -> tuple[int, str, str]:
    # Find the program the way a terminal would (on Windows that includes npm's claude.cmd). A .cmd/.bat program is run by
    # cmd.exe, which re-reads its arguments, so it is only allowed arguments with no characters cmd.exe treats specially.
    found = shutil.which(argv[0])
    if found and found.lower().endswith((".cmd", ".bat")) and any(re.search(r'[%^&|<>"!\r\n]', a) for a in argv[1:]):
        return 1, "", f"{argv[0]} is a Windows script and this request can't be passed to it safely. Pick another provider in Settings, or install the native {argv[0]} app."
    argv = [found or argv[0], *argv[1:]]
    try:
        proc = await asyncio.create_subprocess_exec(
            *argv, stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE, cwd=cwd, env=env
        )
    except FileNotFoundError:
        return 127, "", f"command not found: {argv[0]}"
    try:
        out, err = await asyncio.wait_for(proc.communicate(stdin.encode()), timeout=180)
    except asyncio.TimeoutError:
        proc.kill()
        return 1, "", "timed out"
    return proc.returncode or 0, out.decode(errors="replace"), err.decode(errors="replace")


def _flatten(messages: list[Message]) -> str:
    if len(messages) == 1:
        return str(messages[0]["content"])
    turns = "\n\n".join(f"{'Student' if m['role'] == 'user' else 'Tutor'}: {m['content']}" for m in messages)
    return f"Conversation so far:\n\n{turns}\n\nReply to the student's last message."


def _classify_cli(text: str) -> LlmUnavailable:
    low = text.lower()
    if "not logged in" in low or "/login" in low or "not signed in" in low or "authenticat" in low:
        return LlmUnavailable("not_logged_in", "Claude Code isn't signed in. Run `claude` in a terminal, enter /login, then try again.")
    if "limit" in low and ("usage" in low or "reached" in low or "reset" in low):
        return LlmUnavailable("usage_limit", "Your Claude usage limit was reached. Wait for it to reset, or switch to another provider in Settings.")
    if "windows script" in low:
        return LlmUnavailable("other", text.strip())
    if "command not found" in low or "no such file" in low:
        return LlmUnavailable("not_installed", "Claude Code isn't installed. Install it from claude.com/claude-code, or pick another provider in Settings.")
    return LlmUnavailable("other", "Claude Code returned an error. Try again; if it keeps happening, run `claude` in a terminal to check it works.")


def _stream_input(messages: list[Message], images: list[bytes]) -> str:
    """One stream-json user turn: the picture(s) first, then the words. This is how the CLI is given an image."""
    blocks: list[dict] = [{"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": _b64(i)}} for i in images]
    blocks.append({"type": "text", "text": _flatten(messages)})
    return json.dumps({"type": "user", "message": {"role": "user", "content": blocks}}) + "\n"


def _stream_result(out: str) -> dict | None:
    """The final `result` event from stream-json output, or None if the CLI never produced one."""
    for line in reversed(out.strip().splitlines()):
        try:
            event = json.loads(line)
        except ValueError:
            continue
        if isinstance(event, dict) and event.get("type") == "result":
            return event
    return None


async def call_claude_code(runner: Runner, model: str, system: str, messages: list[Message], images: list[bytes] | None) -> Completion:
    # Isolated on purpose: without these flags the CLI loads the student's own plugins, tools and notes into every request
    # (hundreds of thousands of tokens) and can leak them into the prompt. Prompt goes over stdin, not the command line.
    argv = [
        "claude", "-p", "--system-prompt-file", "", "--model", model, "--tools", "", "--setting-sources", "",
        "--strict-mcp-config", "--disable-slash-commands", "--no-session-persistence",
        "--exclude-dynamic-system-prompt-sections",
        # Pictures only travel as stream-json; plain questions keep the simple text path.
        *(["--input-format", "stream-json", "--output-format", "stream-json", "--verbose"] if images else ["--output-format", "json"]),
    ]
    env = {k: v for k, v in os.environ.items() if k not in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN")}  # keep it on the subscription
    workdir = tempfile.mkdtemp(prefix="supertutor-")
    try:
        # The system prompt goes in a file: it has newlines and quotes that a Windows claude.cmd can't take as an argument,
        # and a file in our private temp folder keeps it out of the process list.
        prompt_file = Path(workdir) / "system.txt"
        prompt_file.write_text(system, encoding="utf-8")
        argv[3] = str(prompt_file)
        code, out, err = await runner(argv, _stream_input(messages, images) if images else _flatten(messages), workdir, env)
    finally:
        shutil.rmtree(workdir, ignore_errors=True)
    if images:
        data = _stream_result(out)
        if data is None:
            raise _classify_cli(err or out) if code != 0 else LlmUnavailable("other", "Claude Code sent a reply the app couldn't read. Try again.")
    else:
        data = _load_json_reply(code, out, err)
    return _completion(data, code, err, model)


def _load_json_reply(code: int, out: str, err: str) -> dict:
    try:
        data = json.loads(out)
    except ValueError:
        raise _classify_cli(err or out) if code != 0 else LlmUnavailable("other", "Claude Code sent a reply the app couldn't read. Try again.") from None
    if not isinstance(data, dict):
        raise LlmUnavailable("other", "Claude Code sent a reply the app couldn't read. Try again.")
    return data


def _completion(data: dict, code: int, err: str, model: str) -> Completion:
    if data.get("is_error") or code != 0:
        raise _classify_cli(str(data.get("result") or err))
    usage = data.get("usage") or {}
    in_tok = sum(int(usage.get(k) or 0) for k in ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens"))
    used = next(iter(data.get("modelUsage") or {}), model)
    return Completion(_nonempty("Claude", str(data.get("result") or "")), used, in_tok, usage.get("output_tokens"))


# ---- ChatGPT and Grok through the student's own subscription (their command-line sign-in) -------------------------------
# Neither company sells a plain API to subscribers, so these run the vendor's own command-line app, which holds the sign-in.
# Both are used as a one-shot text model: read-only, no memory, an empty working folder, the prompt not on the command line
# where other programs can see it (Codex), and the API-key variable removed so the subscription is what is used.

def _classify_subscription(label: str, command: str, login_hint: str, text: str, code: int) -> LlmUnavailable:
    low = text.lower()
    if "windows script" in low:
        return LlmUnavailable("other", text.strip())
    if code == 127 or "command not found" in low or "no such file" in low:
        return LlmUnavailable("not_installed", f"{label} isn't installed on this computer. Install `{command}`, sign in once, or pick another provider in Settings.")
    if any(w in low for w in ("not logged in", "not signed in", "please log in", "please login", "run codex login", "grok login", "unauthorized", "401")):
        return LlmUnavailable("not_logged_in", f"{label} isn't signed in. {login_hint} Then try again.")
    if any(w in low for w in ("usage limit", "rate limit", "quota", "too many requests", "hit your limit")):
        return LlmUnavailable("usage_limit", f"{label} says you've reached its usage limit. Wait for it to reset, or switch provider in Settings.")
    return LlmUnavailable("other", f"{label} returned an error. Try again; if it keeps happening, run `{command}` in a terminal to check it works.")


def _jsonl(out: str) -> list[dict]:
    events = []
    for line in out.splitlines():
        try:
            event = json.loads(line)
        except ValueError:
            continue
        if isinstance(event, dict):
            events.append(event)
    return events


def _prompt_with_system(system: str, messages: list[Message]) -> str:
    return f"{system}\n\n---\n\n{_flatten(messages)}"


async def call_codex_cli(runner: Runner, model: str, system: str, messages: list[Message], images: list[bytes] | None) -> Completion:
    """ChatGPT through the Codex CLI (`codex login` with a ChatGPT account)."""
    workdir = tempfile.mkdtemp(prefix="supertutor-")
    argv = ["codex", "exec", "--json", "--skip-git-repo-check", "--sandbox", "read-only"]
    if model and model != "default":
        argv += ["-m", model]
    try:
        for n, png in enumerate(images or []):
            path = os.path.join(workdir, f"picture-{n}.png")
            with open(path, "wb") as handle:
                handle.write(png)
            argv += ["--image", path]
        env = {k: v for k, v in os.environ.items() if k not in ("OPENAI_API_KEY", "OPENAI_BASE_URL")}
        code, out, err = await runner(argv, _prompt_with_system(system, messages), workdir, env)
    finally:
        shutil.rmtree(workdir, ignore_errors=True)
    events = _jsonl(out)
    failure = next((e for e in events if e.get("type") in ("turn.failed", "error")), None)
    if failure is not None or code != 0:
        detail = str(((failure or {}).get("error") or {}).get("message") or (failure or {}).get("message") or err or out)
        raise _classify_subscription("ChatGPT (Codex)", "codex", "Run `codex login` in a terminal and sign in with your ChatGPT account.", detail, code)
    text = ""
    for e in events:
        item = e.get("item") or {}
        if e.get("type") == "item.completed" and item.get("type") == "agent_message" and item.get("text"):
            text = str(item["text"])
    if not text.strip():
        raise LlmUnavailable("other", "ChatGPT (Codex) finished without an answer. Try again.")
    usage = next((e.get("usage") for e in reversed(events) if e.get("type") == "turn.completed"), None) or {}
    return Completion(text, model if model != "default" else "chatgpt-subscription", usage.get("input_tokens"), usage.get("output_tokens"))


async def call_grok_cli(runner: Runner, model: str, system: str, messages: list[Message], images: list[bytes] | None) -> Completion:
    """Grok through xAI's Grok CLI (`grok login` with a SuperGrok account)."""
    if images:
        raise LlmUnavailable("other", "Grok can't read pictures here. Pick another provider in Settings for questions that are pictures.")
    argv = ["grok", "--output-format", "streaming-json", "--permission-mode", "dontAsk", "--no-memory", "--verbatim", "--rules", system]
    if model and model != "default":
        argv += ["--model", model]
    # shortcut: the Grok CLI only takes the prompt as an argument (visible to other local users in `ps`, see SECURITY.md); move it
    # to stdin if the CLI ever accepts that. Arguments are capped by the OS, so a very long conversation is refused cleanly.
    argv.append(f"--single={_flatten(messages)}")
    if sum(len(a) for a in argv) > 200_000:
        raise LlmUnavailable("other", "This conversation is too long for Grok. Start a new one, or pick another provider in Settings.")
    workdir = tempfile.mkdtemp(prefix="supertutor-")
    try:
        env = {k: v for k, v in os.environ.items() if k not in ("XAI_API_KEY", "GROK_API_KEY")}
        code, out, err = await runner(argv, "", workdir, env)
    finally:
        shutil.rmtree(workdir, ignore_errors=True)
    events = _jsonl(out)
    text, fresh, ended, reason, failure = "", True, False, None, None
    for e in events:
        kind = e.get("type")
        if kind == "text" and isinstance(e.get("data"), str):
            text = e["data"] if fresh else text + e["data"]
            fresh = False
        elif kind in ("usage", "tool_call"):
            fresh = True                      # what came before was a pause, not the answer
        elif kind == "end":
            ended, reason = True, e.get("stopReason") or e.get("stop_reason")
        elif kind == "error":
            failure = str(e.get("message") or "")
    if failure is not None or code != 0:
        raise _classify_subscription("Grok", "grok", "Run `grok login` in a terminal and sign in with your Grok account.", failure or err or out, code)
    if not ended or reason not in (None, "end_turn") or not text.strip():
        raise LlmUnavailable("other", "Grok didn't finish its answer. Try again.")
    return Completion(text, model if model != "default" else "grok-subscription", None, None)
