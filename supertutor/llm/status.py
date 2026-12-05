"""Is the student's Claude Code CLI installed and signed in? (Never reads or stores account details.)"""

from __future__ import annotations

from dataclasses import dataclass
import json
import shutil
import subprocess


@dataclass(frozen=True)
class ClaudeStatus:
    installed: bool
    logged_in: bool
    detail: str


def check_claude_code() -> ClaudeStatus:
    claude = shutil.which("claude")  # the full path, so Windows runs npm's claude.cmd
    if not claude:
        return ClaudeStatus(False, False, "Claude Code is not installed. Install it from claude.com/claude-code, then reopen the app.")
    try:
        proc = subprocess.run([claude, "auth", "status"], capture_output=True, text=True, timeout=5)
        logged_in = bool(json.loads(proc.stdout or "{}").get("loggedIn"))
    except (subprocess.TimeoutExpired, OSError, ValueError):
        return ClaudeStatus(True, False, "Could not check your Claude Code login. Run `claude` once in a terminal and sign in.")
    if logged_in:
        return ClaudeStatus(True, True, "Signed in to Claude Code.")
    return ClaudeStatus(True, False, "Not signed in. Run `claude` in a terminal and enter /login.")


def check_subscription(provider: str) -> ClaudeStatus:
    """Is the ChatGPT (Codex) or Grok command-line app installed and signed in? Only asks the app; never reads account details."""
    command, install, login = {
        "chatgpt_cli": ("codex", "Install Codex (npm i -g @openai/codex), then reopen the app.", "Run `codex login` in a terminal and sign in with your ChatGPT account."),
        "grok_cli": ("grok", "Install xAI's Grok CLI, then reopen the app.", "Run `grok login` in a terminal and sign in with your Grok account."),
    }[provider]
    found = shutil.which(command)
    if not found:
        return ClaudeStatus(False, False, f"{command} is not installed. {install}")
    if provider == "grok_cli":   # the Grok CLI has no quick sign-in check; a failed answer says how to sign in
        return ClaudeStatus(True, True, "Grok is installed. If it asks you to sign in, run `grok login` in a terminal.")
    try:
        proc = subprocess.run([found, "login", "status"], capture_output=True, text=True, timeout=8)
    except (subprocess.TimeoutExpired, OSError):
        return ClaudeStatus(True, False, f"Could not check your sign-in. {login}")
    if proc.returncode == 0:
        return ClaudeStatus(True, True, "Signed in with your ChatGPT account.")
    return ClaudeStatus(True, False, f"Not signed in. {login}")
