#!/bin/sh
# Refuse to commit API keys, private keys, tokens, personal paths or a student's account link.
# Run by the git pre-commit hook; also run in CI over the whole tree.
set -e
files=${1:-staged}
# -z: every file name exactly as it is (spaces, accents, tabs, quotes), never quoted by git.
if [ "$files" = "all" ]; then list=$(git ls-files -z | tr '\0' '\n'); where=""; else list=$(git diff --cached --name-only --diff-filter=ACMR -z | tr '\0' '\n'); where="--cached"; fi
[ -z "$list" ] && exit 0
bad=0
check() { # pattern, description
  # git grep reads git's own copy of each file, so no file name can slip past (staged mode: the files about to be committed).
  hits=$(git grep $where -I -n -E -e "$1" -- . ':!scripts/check-secrets.sh' ':!tests/test_llm_secrets.py' ':!tests/test_llm_providers.py' ':!tests/test_llm_client.py' ':!tests/test_llm_api.py' ':!tests/test_server.py' 2>/dev/null || true)
  if [ -n "$hits" ]; then echo "BLOCKED: $2"; echo "$hits" | cut -c1-120 | head -5; bad=1; fi
}
check 'sk-ant-[A-Za-z0-9_-]{20,}|sk-proj-[A-Za-z0-9_-]{20,}|sk-[A-Za-z0-9]{32,}' 'looks like an OpenAI/Anthropic API key'
check 'AIza[0-9A-Za-z_-]{30,}' 'looks like a Google API key'
check 'gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{30,}' 'looks like a GitHub token'
check '-----BEGIN [A-Z ]*PRIVATE KEY-----' 'contains a private key'
check '/Users/[A-Za-z0-9._-]+/|/home/[a-z][A-Za-z0-9._-]+/|C:\\Users\\' 'contains a personal file path'
check 'compassprep\.com/[^ ]*[0-9a-f]{8,}|student[_-]?id=' "contains a student account link"
check '"source": *"collegeboard|"id": *"cb-' 'contains College Board question records (not ours to publish)'
if printf "%s\n" "$list" | grep -E "(^|/)(\.env|secrets\.json|[^/]*\.pem|[^/]*\.db|[^/]*\.pdf)$|^(seed-local|dev-data|desktop/stage)/" >/dev/null; then echo "BLOCKED: a secrets or data file is staged"; bad=1; fi
exit $bad
