# AI Experiment Designer

A standalone Python application for designing statistically
sound business experiments using AI agents.

## Objectives

- Understand business initiatives.
- Identify experimental design requirements.
- Recommend statistical methodologies.
- Evaluate experimental feasibility.

## Architecture

- Provider-independent LLM integration.
- Custom agent loop.
- Deterministic statistical tools.
- Dynamic skill loading.
- Context and knowledge management.

## Requirements

- Windows with Python 3.11+
- Git
- An eligible ChatGPT account for the online commands

## Installation

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e .
```

## Usage

```powershell
python -m experiment_designer --help
python -m experiment_designer --version
```

### Connect to GPT

1. Run `python -m experiment_designer login` and complete **Continue with ChatGPT**
   in your default browser. Return to the terminal within five minutes.
2. Check [ChatGPT usage](https://chatgpt.com/settings/usage) before sending
   requests. To stay within included usage, disable app credit use and review
   automatic credit purchases. A weekly app cap below 100% also prevents credit
   use for this app. The CLI cannot inspect those settings.
3. Run `python -m experiment_designer models`. Use a model ID from the first
   column. For example, if the list includes `gpt-6.2-sol`, run
   `python -m experiment_designer ask --model gpt-6.2-sol "Responde solo OK"`.

Each `ask` sends a single independent message to OpenAI using the selected
ChatGPT plan. Use synthetic data only. Messages passed on the command line
may appear in PowerShell history. The CLI never falls back to a paid API key.
For a stream it waits for `response.completed` before printing the answer.
If the transport returns a complete JSON response instead, the adapter requires
`object=response`, `status=completed` and text output. It reports that fallback
on stderr. It never retries a prompt automatically.

Use `python -m experiment_designer logout` to revoke the renewable session
and erase its local tokens. To use another account, add `--profile demo`
before the command, for example `python -m experiment_designer --profile demo login`.
Omitting the option selects `default`.

### Implementation

- `auth/browser.py` starts a temporary listener on 127.0.0.1 and uses the
  PKCE helpers in `auth/pkce.py` during [browser sign-in](https://developers.openai.com/siwc/token-sharing-open-source/sign-in).
- `auth/session.py` exchanges the code, validates the signed OpenID identity
  with PyJWT, checks the plan permission and renews expiring credentials.
- `auth/storage.py` uses Windows DPAPI for the current user. The encrypted
  file lives at `%LOCALAPPDATA%\ExperimentDesigner\sessions.dpapi`.
  The registration and host ID survive logout for subsequent sign-ins.
  Never share the file, callback URLs or credentials.
- `openai_provider.py` uses HTTPX for the [models and Responses endpoints](https://developers.openai.com/siwc/token-sharing-open-source/models-and-inference)
  and httpx-sse to read the event stream. It uses `store=false` and `stream=true`.

## Testing

Tests use synthetic tokens and a local callback. They do not use your account,
open the browser or consume ChatGPT usage.

```powershell
python -m unittest discover -s tests -v
```

## Current Status

Phase 2 — CLI, ChatGPT authentication and single-turn GPT requests.
Experiment design, conversation state and statistical tools are future work.
