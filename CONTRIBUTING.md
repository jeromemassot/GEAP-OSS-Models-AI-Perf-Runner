# Contributing to GEAP AIPerf Runner

Thank you for your interest in contributing to **GEAP AIPerf Runner**! This guide covers how to set up your local development environment, run the test suite, and submit high-quality pull requests.

## Code of Conduct & License

- By contributing to this repository, you agree that your contributions will be licensed under the **Apache License 2.0** (see [LICENSE](LICENSE)).
- Please keep all discussions, issues, and pull request reviews respectful, constructive, and focused on technical merit.

## Development Setup

### Prerequisites
- **Python 3.13+**
- `git`

### Local Installation

```bash
git clone https://github.com/jeromemassot/GEAP-OSS-Models-AI-Perf-Runner.git
cd GEAP-OSS-Models-AI-Perf-Runner

python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

To run the web app locally against your own Google Cloud Vertex AI endpoints, create a local `.env` file (ignored by Git):

```ini
GOOGLE_OAUTH_CLIENT_ID=your-oauth-client-id.apps.googleusercontent.com
GOOGLE_OAUTH_CLIENT_SECRET=your-oauth-client-secret
# Optional defaults for the Gemini 4 Hydrogen metrics assistant
GOOGLE_CLOUD_PROJECT=your-gcp-project-id
GEMINI_LOCATION=global
```

Start the local server:

```bash
.venv/bin/python app.py
```

## Running Tests

The test suite runs completely offline using local mock Google OAuth 2.0, Vertex AI, and Gemini SSE servers—no `.env` file or live Google Cloud project is required:

```bash
.venv/bin/python -m unittest discover -s tests -v
```

Please make sure all existing tests pass and add new unit or regression tests in `tests/test_vertex_aiperf.py` for any bug fix or feature you introduce.

## Project Architecture

| Path | Responsibility |
| :--- | :--- |
| `app.py` | CLI and Uvicorn entrypoint (`--host`, `--port`, `--cli`) |
| `vertex_aiperf/server.py` | FastAPI app, startup pre-warming (`lifespan`), REST & SSE endpoints |
| `vertex_aiperf/auth.py` | Google Account OAuth 2.0 + PKCE loopback/authcode sign-in and token refresh |
| `vertex_aiperf/command_parser.py` | AIPerf CLI parsing, sanitization, Vertex AI URL inspection, and validation |
| `vertex_aiperf/backends.py` | Catalog of 29 Google Cloud GPU backends and Vertex AI endpoint auto-detection |
| `vertex_aiperf/runner.py` & `worker.py` | Subprocess benchmark execution (`direct` and `proxy` credential modes) |
| `vertex_aiperf/proxy.py` | Local `127.0.0.1` auto-refreshing SSE reverse proxy (`aiohttp`) |
| `vertex_aiperf/results.py` | Historical `artifacts/` run discovery, JSON/CSV/JSONL parsing, and secret scrubbing |
| `vertex_aiperf/gemini_chat.py` | Async streaming client for Gemini 4 Hydrogen (`gemini-4-hydrogen`) |
| `vertex_aiperf/static/` | Zero-build Vanilla JS / HTML / CSS UI and SVG chart renderers |

## Pull Request Guidelines

1. **Fork & Branch**: Create a focused feature or bugfix branch from `main`.
2. **Keep Changes Scoped**: One logical change per pull request makes review faster and cleaner.
3. **Never Commit Secrets or Artifacts**:
   - Do not commit `.env`, OAuth credentials, API keys, GCP project numbers, Vertex endpoint IDs, or benchmark outputs under `artifacts/`.
   - If you add screenshots to `public/`, redact any personal emails, project IDs, endpoint IDs, and local filesystem paths.
4. **Security & Frontend Hygiene**:
   - Escape all untrusted or dynamic strings with `escapeHtml()` before injecting into the DOM.
   - Maintain path-containment and symlink checks on any filesystem endpoints.
   - Preserve `AIPERF_IMPORT_LOCK` around any lazy `aiperf.*` imports to prevent cold-start `_ModuleLock` deadlocks.
5. **Verify Tests**: Run `.venv/bin/python -m unittest discover -s tests -v` and confirm all tests pass before opening your PR.

## Reporting Bugs & Requesting Features

- For bugs and feature requests, open a GitHub Issue with reproduction steps, Python version, and relevant logs (with tokens/project IDs redacted).
- For security vulnerabilities, please follow [SECURITY.md](SECURITY.md) instead of opening a public issue.
