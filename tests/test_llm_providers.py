"""Each provider against a fake network: request shape, key handling, error mapping."""

import base64
import json

import httpx
import pytest

from supertutor.llm.providers import call_anthropic, call_claude_code, call_gemini, call_openai
from supertutor.llm.types import LlmUnavailable

KEY = "sk-test-1234567890abcdefghijklmnop"
PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 16
MSGS = [{"role": "user", "content": "Hello?"}]


def client_for(handler):
    return httpx.AsyncClient(transport=httpx.MockTransport(handler))


@pytest.mark.asyncio
async def test_anthropic_request_and_reply():
    seen = {}

    def handler(req):
        seen["req"], seen["body"] = req, json.loads(req.content)
        return httpx.Response(200, json={"content": [{"type": "text", "text": "Hi!"}], "model": "claude-sonnet-5-5",
                                          "usage": {"input_tokens": 11, "output_tokens": 3}})

    out = await call_anthropic(client_for(handler), KEY, "claude-sonnet-5-5", "Be brief.", MSGS, None)
    assert (out.text, out.model, out.input_tokens, out.output_tokens) == ("Hi!", "claude-sonnet-5-5", 11, 3)
    req, body = seen["req"], seen["body"]
    assert str(req.url) == "https://api.anthropic.com/v1/messages"
    assert req.headers["x-api-key"] == KEY and req.headers["anthropic-version"]
    assert body["system"] == "Be brief." and body["messages"] == MSGS and body["max_tokens"] > 0 and body["model"] == "claude-sonnet-5-5"


@pytest.mark.asyncio
async def test_anthropic_sends_an_image_with_the_last_user_message():
    seen = {}

    def handler(req):
        seen["body"] = json.loads(req.content)
        return httpx.Response(200, json={"content": [{"type": "text", "text": "ok"}], "usage": {}})

    await call_anthropic(client_for(handler), KEY, "m", "s", MSGS, [PNG])
    content = seen["body"]["messages"][-1]["content"]
    assert content[0]["type"] == "image" and content[0]["source"]["data"] == base64.b64encode(PNG).decode()
    assert content[-1] == {"type": "text", "text": "Hello?"}


@pytest.mark.asyncio
async def test_openai_request_and_reply():
    seen = {}

    def handler(req):
        seen["req"], seen["body"] = req, json.loads(req.content)
        return httpx.Response(200, json={"choices": [{"message": {"content": "Hi!"}}], "model": "gpt-5-mini-2025",
                                          "usage": {"prompt_tokens": 9, "completion_tokens": 2}})

    out = await call_openai(client_for(handler), KEY, "gpt-5-mini", "Be brief.", MSGS, None)
    assert (out.text, out.input_tokens, out.output_tokens) == ("Hi!", 9, 2)
    assert str(seen["req"].url) == "https://api.openai.com/v1/chat/completions"
    assert seen["req"].headers["authorization"] == f"Bearer {KEY}"
    assert seen["body"]["messages"][0] == {"role": "system", "content": "Be brief."} and seen["body"]["model"] == "gpt-5-mini"
    assert "temperature" not in seen["body"]


@pytest.mark.asyncio
async def test_openai_image_goes_as_a_data_url():
    seen = {}

    def handler(req):
        seen["body"] = json.loads(req.content)
        return httpx.Response(200, json={"choices": [{"message": {"content": "ok"}}], "usage": {}})

    await call_openai(client_for(handler), KEY, "m", "s", MSGS, [PNG])
    parts = seen["body"]["messages"][-1]["content"]
    assert parts[0]["type"] == "text" and parts[1]["image_url"]["url"].startswith("data:image/png;base64,")


@pytest.mark.asyncio
async def test_gemini_puts_the_key_in_a_header_never_in_the_url():
    seen = {}

    def handler(req):
        seen["req"], seen["body"] = req, json.loads(req.content)
        return httpx.Response(200, json={"candidates": [{"content": {"parts": [{"text": "Hi"}, {"text": "!"}]}}],
                                          "usageMetadata": {"promptTokenCount": 7, "candidatesTokenCount": 2}})

    msgs = [{"role": "user", "content": "q1"}, {"role": "assistant", "content": "a1"}, {"role": "user", "content": "q2"}]
    out = await call_gemini(client_for(handler), KEY, "gemini-2.5-flash", "Be brief.", msgs, None)
    req, body = seen["req"], seen["body"]
    assert out.text == "Hi!" and out.input_tokens == 7 and out.output_tokens == 2
    assert str(req.url) == "https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent"
    assert KEY not in str(req.url) and req.headers["x-goog-api-key"] == KEY
    assert body["systemInstruction"]["parts"][0]["text"] == "Be brief."
    assert [c["role"] for c in body["contents"]] == ["user", "model", "user"]


@pytest.mark.asyncio
async def test_gemini_image_is_inline_data():
    seen = {}

    def handler(req):
        seen["body"] = json.loads(req.content)
        return httpx.Response(200, json={"candidates": [{"content": {"parts": [{"text": "ok"}]}}]})

    await call_gemini(client_for(handler), KEY, "m", "s", MSGS, [PNG])
    parts = seen["body"]["contents"][-1]["parts"]
    assert parts[0]["inlineData"]["mimeType"] == "image/png" and parts[-1] == {"text": "Hello?"}


@pytest.mark.asyncio
@pytest.mark.parametrize("call", [call_anthropic, call_openai, call_gemini])
@pytest.mark.parametrize("status,reason", [(401, "invalid_key"), (403, "invalid_key"), (429, "rate_limited"), (500, "other"), (529, "other")])
async def test_http_errors_become_clear_reasons_and_never_echo_the_key(call, status, reason):
    def handler(req):
        return httpx.Response(status, json={"error": {"message": f"bad key {KEY} rejected"}})

    with pytest.raises(LlmUnavailable) as err:
        await call(client_for(handler), KEY, "m", "s", MSGS, None)
    assert err.value.reason == reason
    assert KEY not in err.value.hint and KEY not in str(err.value) and err.value.hint


@pytest.mark.asyncio
@pytest.mark.parametrize("call", [call_anthropic, call_openai, call_gemini])
async def test_a_missing_model_says_to_change_it_in_settings(call):
    def handler(req):
        return httpx.Response(404, json={"error": {"message": "model not found"}})

    with pytest.raises(LlmUnavailable) as err:
        await call(client_for(handler), KEY, "no-such-model", "s", MSGS, None)
    assert "Settings" in err.value.hint and "no-such-model" in err.value.hint


@pytest.mark.asyncio
@pytest.mark.parametrize("call", [call_anthropic, call_openai, call_gemini])
async def test_network_failures_are_reported_as_network(call):
    def handler(req):
        raise httpx.ConnectError("boom", request=req)

    with pytest.raises(LlmUnavailable) as err:
        await call(client_for(handler), KEY, "m", "s", MSGS, None)
    assert err.value.reason == "network"


@pytest.mark.asyncio
async def test_an_empty_reply_is_an_error_not_blank_text():
    def handler(req):
        return httpx.Response(200, json={"choices": [{"message": {"content": ""}}], "usage": {}})

    with pytest.raises(LlmUnavailable):
        await call_openai(client_for(handler), KEY, "m", "s", MSGS, None)


# ---- Claude through the student's own subscription ------------------------------------------------------------

class Runner:
    def __init__(self, stdout="", code=0, stderr=""):
        self.calls = []
        self.out, self.code, self.err = stdout, code, stderr

    async def __call__(self, argv, stdin, cwd, env):
        self.calls.append((argv, stdin, cwd, env))
        return self.code, self.out, self.err


GOOD = json.dumps({"result": "Hi!", "is_error": False, "usage": {"input_tokens": 2, "cache_creation_input_tokens": 600,
                    "cache_read_input_tokens": 10, "output_tokens": 4}, "modelUsage": {"claude-haiku-5-5": {}}})


@pytest.mark.asyncio
async def test_claude_code_runs_isolated_from_the_students_own_setup():
    runner = Runner(GOOD)
    out = await call_claude_code(runner, "haiku", "Be brief.", MSGS, None)
    assert (out.text, out.model, out.input_tokens, out.output_tokens) == ("Hi!", "claude-haiku-5-5", 612, 4)
    argv, stdin, cwd, env = runner.calls[0]
    assert argv[0] == "claude" and "-p" in argv and argv[argv.index("--model") + 1] == "haiku"
    for flag in ("--no-session-persistence", "--strict-mcp-config", "--disable-slash-commands"):
        assert flag in argv
    assert argv[argv.index("--tools") + 1] == "" and argv[argv.index("--setting-sources") + 1] == ""
    assert argv[argv.index("--system-prompt") + 1] == "Be brief."
    assert "Hello?" in stdin and "Be brief." not in argv[-1]
    assert cwd and "home" not in str(cwd).lower().split("/")[-1]


@pytest.mark.asyncio
async def test_claude_code_prompt_goes_over_stdin_not_the_command_line():
    runner = Runner(GOOD)
    await call_claude_code(runner, "haiku", "s", [{"role": "user", "content": "secret homework question"}], None)
    argv, stdin, *_ = runner.calls[0]
    assert "secret homework question" not in " ".join(argv) and "secret homework question" in stdin


@pytest.mark.asyncio
async def test_claude_code_flattens_a_conversation():
    runner = Runner(GOOD)
    await call_claude_code(runner, "sonnet", "s", [{"role": "user", "content": "q1"}, {"role": "assistant", "content": "a1"}, {"role": "user", "content": "q2"}], None)
    stdin = runner.calls[0][1]
    assert stdin.index("q1") < stdin.index("a1") < stdin.index("q2")


STREAM_GOOD = "\n".join([
    json.dumps({"type": "system", "subtype": "init"}),
    json.dumps({"type": "assistant", "message": {"content": [{"type": "text", "text": "Hi!"}]}}),
    json.dumps({"type": "result", "subtype": "success", "is_error": False, "result": "B is correct.",
                "usage": {"input_tokens": 2, "cache_creation_input_tokens": 900, "cache_read_input_tokens": 0, "output_tokens": 30},
                "modelUsage": {"claude-haiku-5-5": {}}}),
])


@pytest.mark.asyncio
async def test_claude_code_reads_images_through_the_subscription():
    runner = Runner(STREAM_GOOD)
    out = await call_claude_code(runner, "sonnet", "Be brief.", MSGS, [PNG])
    assert (out.text, out.model, out.input_tokens, out.output_tokens) == ("B is correct.", "claude-haiku-5-5", 902, 30)
    argv, stdin, cwd, env = runner.calls[0]
    assert argv[argv.index("--input-format") + 1] == "stream-json" and argv[argv.index("--output-format") + 1] == "stream-json"
    assert "--verbose" in argv
    sent = json.loads(stdin.strip().splitlines()[-1])
    blocks = sent["message"]["content"]
    assert sent["type"] == "user" and sent["message"]["role"] == "user"
    assert blocks[0]["type"] == "image" and blocks[0]["source"]["data"] == base64.b64encode(PNG).decode()
    assert blocks[0]["source"]["media_type"] == "image/png"
    assert blocks[-1] == {"type": "text", "text": "Hello?"}


@pytest.mark.asyncio
async def test_images_do_not_weaken_the_isolation_flags():
    runner = Runner(STREAM_GOOD)
    await call_claude_code(runner, "haiku", "Be brief.", MSGS, [PNG])
    argv, stdin, cwd, env = runner.calls[0]
    for flag in ("--no-session-persistence", "--strict-mcp-config", "--disable-slash-commands"):
        assert flag in argv
    assert argv[argv.index("--tools") + 1] == "" and argv[argv.index("--setting-sources") + 1] == ""
    assert argv[argv.index("--system-prompt") + 1] == "Be brief."
    assert "ANTHROPIC_API_KEY" not in env
    assert str(PNG[:8]) not in " ".join(argv)            # the picture goes over stdin, never the command line


@pytest.mark.asyncio
async def test_claude_code_image_chat_keeps_earlier_turns():
    runner = Runner(STREAM_GOOD)
    await call_claude_code(runner, "sonnet", "s", [{"role": "user", "content": "q1"}, {"role": "assistant", "content": "a1"}, {"role": "user", "content": "q2"}], [PNG])
    text = json.loads(runner.calls[0][1].strip().splitlines()[-1])["message"]["content"][-1]["text"]
    assert text.index("q1") < text.index("a1") < text.index("q2")


@pytest.mark.asyncio
@pytest.mark.parametrize("lines,code,reason", [
    ([{"type": "result", "is_error": True, "result": "Not logged in · Please run /login"}], 1, "not_logged_in"),
    ([{"type": "result", "is_error": True, "result": "Claude usage limit reached. Your limit will reset at 5pm"}], 1, "usage_limit"),
    ([{"type": "system"}], 0, "other"),                                       # no result event at all
])
async def test_claude_code_image_failures_become_clear_reasons(lines, code, reason):
    with pytest.raises(LlmUnavailable) as err:
        await call_claude_code(Runner("\n".join(json.dumps(l) for l in lines), code), "sonnet", "s", MSGS, [PNG])
    assert err.value.reason == reason


@pytest.mark.asyncio
@pytest.mark.parametrize("stdout,code,reason", [
    (json.dumps({"is_error": True, "result": "Not logged in · Please run /login"}), 1, "not_logged_in"),
    (json.dumps({"is_error": True, "result": "Claude usage limit reached. Your limit will reset at 5pm"}), 1, "usage_limit"),
    ("", 127, "not_installed"),
    ("not json at all", 0, "other"),
])
async def test_claude_code_failures_become_clear_reasons(stdout, code, reason):
    with pytest.raises(LlmUnavailable) as err:
        await call_claude_code(Runner(stdout, code, "command not found: claude" if code == 127 else ""), "sonnet", "s", MSGS, None)
    assert err.value.reason == reason and err.value.hint
