# Security Policy

## Supported Versions

Security fixes are applied to the latest commit on the `main` branch.

| Branch / Version | Supported |
| :--- | :---: |
| `main` (latest) | :white_check_mark: |
| Older commits | :x: |

## Security Model & Intended Deployment

**GEAP AIPerf Runner** is designed as a **single-user local developer tool** bound to `127.0.0.1` (`http://localhost:8080`):

- **OAuth 2.0 Credentials**: Sign-in uses your Google Account via OAuth 2.0 + PKCE. Tokens are stored locally under `~/.config/vertex_aiperf/oauth_session.json` and are never written to `artifacts/` or exposed in command-line process arguments (`ps aux`).
- **Environment Secrets (`.env`)**: `GOOGLE_OAUTH_CLIENT_ID`, `GOOGLE_OAUTH_CLIENT_SECRET`, and optional HuggingFace tokens (`HF_TOKEN`) must never be committed to version control (`.env` is listed in `.gitignore`).
- **Do Not Expose to Untrusted Networks**: Do not bind the web server to `0.0.0.0` or expose it behind an unauthenticated public proxy, as the local API endpoints use the signed-in user's Google Account credentials to query Vertex AI endpoints and Gemini 4 Hydrogen.
- **Artifact & Export Hygiene**: Past-run discovery (`artifacts/`) enforces path containment and skips symlinks, and scrubs `--api-key` / `Bearer` tokens from displayed CLI strings.

## Reporting a Vulnerability

**Please do not report security vulnerabilities through public GitHub issues.**

Instead, please report them privately using one of the following channels:

1. **GitHub Private Vulnerability Reporting (Preferred)**:
   Open a private security advisory on this repository via the **Security → Advisories → Report a vulnerability** tab on GitHub (`https://github.com/jeromemassot/GEAP-OSS-Models-AI-Perf-Runner/security/advisories/new`).
2. **Direct Maintainer Contact**:
   If private vulnerability reporting is unavailable, contact the repository maintainer privately via GitHub.

### What to Include

To help us reproduce and resolve the issue quickly, please include:
- A clear description of the vulnerability and its potential impact.
- Step-by-step reproduction instructions or a minimal proof-of-concept.
- Affected files, endpoints, or configurations (e.g., `direct` vs. `proxy` mode, `/api/chat/stream`, artifact ZIP export).
- Any suggested remediation, if known.

### Response Expectations

- We aim to acknowledge receipt of vulnerability reports within **3 business days**.
- We will coordinate a fix and disclosure timeline with you before publishing details.
