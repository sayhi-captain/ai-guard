# AI Local Guard (All-Language Local AI Agent Governance & Quality Defense Suite) v3.1

> Local governance foundation for AI-assisted coding across all languages. Built on a decoupled three-tier architecture (**All-Language Core `core`** + **Pluggable Language Packs `languages/java`, etc.** + **Team Incident Guardrails `team`: LSN-001 ~ LSN-012**) paired with engineering hygiene tools, closing the full loop:
> **Plan Cross-Review → Real-Time Edit Guardrails → Multi-Language Scoped Verification Receipts → Independent Diff Review & Confidence Stop-Loss → Repo/Style Entropy Checks → ≥2x Lesson Promotion → Release Hard Gates & Safe Mode → CI Fallback**.
>
> **English-First AI Core, Locale-Adaptive User Output**: Rules, docs, code, and AI-facing hook feedback are written in concise English for higher LLM token and instruction-following efficiency; final human-facing CLI/Hook/Web UI outputs automatically match the local machine's language (`zh` / `en`, overridable via `AI_GUARD_LANG=zh|en`).

---

## 1. Three-Tier Architecture: `core` / `languages/*` / `team`

```text
ai-guard/
├── guard_lib/
│   ├── core/                         # Core engine (scanner / stack detector / tokenizer / Git / doctor / audit / i18n)
│   ├── cli/                          # Primary `ai-guard` CLI implementation
│   ├── packs/
│   │   ├── core/                     # [All-language scope=core] AI hygiene (AI-HYGIENE-001~008) + security (SECURITY-001)
│   │   ├── languages/
│   │   │   └── java/                 # [Language scope=language] Java 8 legacy stack (LEGACY-*) + Java security (SECURITY-002~003)
│   │   └── team/                     # [Team scope=team] Alibaba Cloud ONS + LSN-001~012 production incident redlines
│   ├── hygiene/                      # Hygiene tools (docs / tests / dup-utils / styles / diff review / release gate / ledgers)
│   ├── agent_hook/                   # Multi-agent real-time edit interception (Antigravity / Claude Code / Codex)
│   ├── prompts/                      # Offline user prompt collection & habit-rule mining
│   └── ui_server/                    # Local Governance UI backend (stdlib ThreadingHTTPServer + Token auth)
├── ui/                               # Local Governance UI frontend (zero-build native ESM + CSS Design Tokens + i18n)
├── bin/
│   ├── ai-guard                      # Core scanner, doctor diagnostics & CI gate CLI
│   ├── guard-agent-hook              # Real-time tool-use guardrail (Antigravity / Claude Code / Codex)
│   ├── guard-hygiene                 # Repo health checks (docs / tests / dup-utils / styles / churn / workspace / init-repo)
│   ├── agent-verify                  # Multi-language scoped verification (Java/Maven, Python, Node/TS, Go, Rust + receipt/breaker)
│   ├── guard-review                  # Independent diff review (light/deep/test-regression) & cross-review/bug-triage packets
│   ├── guard-release                 # Programmatic release gate (with branch baseline) & rollback snapshots
│   ├── guard-ledger                  # Branch / frozen-path / local test process / verify-breaker ledgers
│   ├── guard-audit                   # Audit analytics, lesson lifecycle & search (--record-lesson / --search / --supersede / --check-stale)
│   ├── guard-prompts                 # Offline Antigravity + Codex user prompt collection & habit mining
│   └── guard-ui                      # Local Governance Web Dashboard (loopback 127.0.0.1 only)
├── hooks/                            # 11 global `core.hooksPath` Git shims (pre-push verify receipt & release gate integration)
├── rules/                            # Governance specifications (`core/` + `languages/java/` + `team/`)
├── integrations/                     # Hook templates for Antigravity / Claude Code / Codex
└── tests/                            # Regression suite, unit tests & positive/negative fixture corpus
```

- Run all-language core rules only (Python/TS/Go/Rust/etc.): `ai-guard --packs core --dir /path/to/repo` (or `AI_GUARD_PACKS=core`)
- Run public packs (`core` + `java`, alias `common`): `ai-guard --packs common --dir /path/to/repo`
- Inspect all packs and rule assignments: `ai-guard --list-packs`
- Override output language manually: `AI_GUARD_LANG=en` or `AI_GUARD_LANG=zh` (auto-detects local OS/POSIX locale by default)

---

## 2. Core Capabilities

1. **Three-Tier Rule Packs (`core` / `java` / `team` + `local`)**
   - **`core` (all-language)**: `AI-HYGIENE-001~008` (assertion-free/tautological/bloated tests, redundant `fallback` & empty `catch`, hardcoded internal IP/env URLs, new dependencies & `GPL/AGPL` licenses, anti-fake-green test disabling, commented-out code blocks, duplicate variant classes/methods, stub placeholder implementations) + `SECURITY-001-HARDCODED-SECRET`.
   - **`java` (Java language pack)**: `LEGACY-001~012`, `LEGACY-014~019` (Java 8, `javax.*`, JUnit 4, Dubbo 2.7.3, MyBatis/MP, Redis TTL/no `keys`, thread-safe dates, minimal transactions, Apollo `@Value` field refresh) + `SECURITY-002~003` (unsafe deserialization/Fastjson AutoType, SpEL injection).
   - **`team` (team-specific)**: `LEGACY-013-ROCKETMQ-CLIENT-MIX` + `LESSON-001` ~ `LESSON-012`.
   - **`local` (repo-local declarative)**: `<repo>/.ai-guard/packs/*.json`.
2. **Real-Time Multi-Agent Interception (`guard-agent-hook`)**
   - Auto-detects **Antigravity** (`PreToolUse`/`PostToolUse`/`PreInvocation` JSON contract) and **Claude Code / Codex** (`exit 2` contract).
   - Hard-blocks `SKIP_GUARD=1`, `git commit --no-verify/-n`, `nano build -u`, `ossutil cp`, tampering with `hooks/`/`bin/`, wildcard `.guardignore`, and unscoped full `mvn test` / `gradle test`.
   - Scans written/edited files immediately: returns concise English model feedback for AI self-repair while presenting locale-matched `user_markdown` directly to the user so alerts are never swallowed.
3. **Independent Diff Review & Cross-Model Packets (`guard-review`)**
   - `guard-review diff`: incrementally scans changed lines, checks existing `*Util`/`*Helper` modules to prevent reinvention, and detects stale doc references.
   - `guard-review packet --mode plan|code|bug-triage`: generates adversarial cross-review packets or **Bug Confidence Stop-Loss** packets (`≥90%` minimal fix, `70~89%` reproduce first, `<70%` stop loss & pivot).
4. **Multi-Language Scoped Verification & Release Gates (`agent-verify` & `guard-release`)**
   - `agent-verify --changed-tests` (auto-detects Java/Maven, Node/TS, Python, Go, Rust; locks JDK 8 for Java/Maven): signs index + worktree tree hashes into `.git/.ai_guard_verified`.
   - `hooks/pre-push` integrates `ai-guard.verifyGate` (`warn|error|off`, smart exemption for pure `release/*` merges) and `.ai-guard-release.json` release checks.
   - `guard-release check / snapshot / rollback-plan`: validates clean worktree, valid test receipt, version bump sync, and safe-mode markers while keeping the latest 10 config snapshots.
5. **Repo/Style Entropy Checks (`guard-hygiene`) & Lesson Lifecycle (`guard-audit`)**
   - `guard-hygiene`: audits broken/stale docs, oversized `AGENTS.md` (>120 lines), plan pileups, test bloat, duplicate helpers, hardcoded UI colors/inline styles, and scaffolds `AGENTS.md` / `REVIEW.md` via `init-repo`.
   - `guard-audit`: strips `release/` merge noise for accurate false-positive telemetry, supports `--record-lesson` (auto-promotes at ≥2 occurrences) and `--promote-lesson` to generate rule skeletons.

---

## 3. Command Quick Reference

| Action | Command | Description |
| :--- | :--- | :--- |
| **Install & activate all Agent guardrails** | `./install.sh --setup-agents --verify-gate error` | Configure Git shims, Antigravity/Claude/Codex hooks & strict verify gate |
| **Environment health check** | `ai-guard doctor` | Inspect CLI, rule packs, Git shims & all three Agent hook integrations |
| **Multi-language scoped tests** | `agent-verify --changed-tests` | Auto-detect stack (JDK 8 for Java), run related tests & sign tree-hash receipt |
| **Diff review / convergence / PR packet** | `guard-review diff --profile auto --track-round` / `guard-review diff --incremental` / `guard-review packet --mode pr-summary` / `guard-review reset` | Light/deep tiers (`Important/Nit/Pre-existing`), repo `REVIEW.md`, 3-round loop guard, two-phase adversarial packet & PR summary |
| **Repo health / workspace / churn** | `guard-hygiene all --dir .` / `guard-hygiene init-repo --with-review-md --dir .` / `guard-hygiene docs --sync` / `guard-hygiene churn --days 30` | Audit docs/tests/dup-utils/styles, scaffold `AGENTS.md`/`REVIEW.md`, clean stale worktrees/artifacts & locate rework hotspots |
| **Branch / freeze / proc / breaker ledgers** | `guard-ledger branch list` / `guard-ledger freeze add` / `guard-ledger proc check` / `guard-ledger breaker status` | Track branch intent & base (LSN-008), freeze black-box tests/migrations, guard against stale processes & manage verify breaker |
| **CI / MR pipeline fallback (SARIF)** | `ai-guard ci --base origin/main --format sarif` | Gate MR/PR diff range in CI and emit SARIF 2.1.0 |
| **Release gate & rollback plan** | `guard-release check` / `snapshot` / `rollback-plan` | Block unverified / unbumped / wrong-base releases and retain config snapshots |
| **Lessons / incident eval / noise feedback** | `guard-audit --record-lesson TAG "summary"` / `guard-audit --eval --strict` / `guard-audit --record-feedback RULE fixed` / `guard-audit --search keyword` | Run incident/clean eval suite, track fix/noise feedback, search lessons & promote rules |
| **User prompt mining** | `guard-prompts sync` / `stats` / `packet` | Offline collection of Antigravity + Codex user prompts (90-day retention) & habit analysis packet |
| **Local Governance Web UI** | `guard-ui` (`--port 17890 --no-open`) | Zero-dependency native ESM dashboard on `127.0.0.1` for guard status, audit matrix & rules |
| **Full regression test suite** | `./tests/run-tests.sh` | Run complete automated regression & unit test suite |
