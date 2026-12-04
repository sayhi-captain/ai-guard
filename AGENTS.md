# AI Local Guard (v3.1) — Repository AGENTS Map

> Navigation index only (≤ 120 lines). Full rules live in [rules/AGENTS-SYSTEM-PROMPT.md](rules/AGENTS-SYSTEM-PROMPT.md).

## 1. Tech Stack & Directory Layout
- **Runtime**: Python 3.7+ (stdlib only, zero third-party deps) + Bash 3.2+ (macOS/Linux) + Git Hooks (`core.hooksPath`)
- **Core Engine**: `guard_lib/core/` (scanner, multi-language `stack_detector`, tokenizer masking, Git adapter, `doctor`, structured audit analytics, locale-aware `i18n`)
- **Three-Tier Rule Packs**:
  - `guard_lib/packs/core/` (all-language core: AI code quality `AI-HYGIENE-001~008` + generic static security `SECURITY-001`)
  - `guard_lib/packs/languages/java/` (Java pack `java`: Java 8 legacy/middleware `LEGACY-*` + Java security `SECURITY-002~003`)
  - `guard_lib/packs/team/` (team-specific: Alibaba Cloud ONS + `LSN-001~012` production incident guardrails)
- **Hygiene & Review**: `guard_lib/hygiene/` (doc gardener, test slimmer/regression guard, dup-utils, UI styles, diff review & light/deep profiles, frozen paths, verify breaker, branch/process ledgers, workspace hygiene, release gate)
- **Prompt Mining**: `guard_lib/prompts/` (offline Antigravity + Codex user prompt sync, secret redaction, 90-day retention, habit analysis packet)
- **Local Governance UI**: `guard_lib/ui_server/` + `ui/` (stdlib loopback HTTP server + zero-build native ESM frontend, Token + Host/Origin auth, locale-aware)
- **CLI Entrypoints (`bin/`)**: `ai-guard` · `guard-agent-hook` · `agent-verify` · `guard-hygiene` · `guard-audit` · `guard-prompts` · `guard-review` · `guard-release` · `guard-ledger` · `guard-ui`
- **Global Git Shims**: `hooks/` (11 Git hook shims supporting worktrees and chaining repo-local hooks)

## 2. Development & Verification Commands
- **Full Regression Suite**: `./tests/run-tests.sh` (mandatory after modifying rules, engine, or hooks)
- **Environment Diagnostics**: `./bin/ai-guard doctor`
- **Repository Health Check**: `./bin/guard-hygiene all --dir .`
- **Install / Activate Agent Guardrails**: `./install.sh --setup-agents --verify-gate error`

## 3. Non-Negotiable Modification Redlines
- Never weaken the non-suppressible enforcement of `LESSON-003-009-LOCK-BAN` or `LEGACY-015-TX-ISOLATION`.
- Never allow `SKIP_GUARD=1` bypass in non-TTY environments; Antigravity hooks must keep stdout strictly valid JSON with Safe Mode fail-open fallback.
- After adding or modifying any rule, add both negative (blocked) and positive (allowed) tests in `tests/run-tests.sh` and sync `rules/lessons-lint-mapping.md` via `./bin/guard-hygiene docs --sync --dir .`.
- Keep core source code, rules, docs, and AI-facing messages in concise English; render final human-facing CLI/UI/hook outputs in the local machine's language via `guard_lib/core/i18n.py` (`AI_GUARD_LANG` overrides).
