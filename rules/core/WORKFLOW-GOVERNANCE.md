# Shared Engineering Governance Guide (`WORKFLOW-GOVERNANCE.md`)

> Distilled from long-running AI engineering and Harness Engineering practices to curb code, style, test, and documentation entropy.

---

## 1. Keep `AGENTS.md` a Compact Map, Not a Novel
- Repository `AGENTS.md` must not exceed **120 lines** (scaffold with `guard-hygiene init-repo --dir .`). Include only: stack versions, core redlines, build/test commands, and existing infra index (`guard-hygiene dup-utils --emit-infra-index`).
- Move detailed specifications into dedicated docs so context windows stay lean and rules are not forgotten.

## 2. Plan Cross-Review & Parallel Worktree Isolation
- **Cross-Model Review**: Draft a human-readable design first, then run `guard-review packet --mode plan` for adversarial boundary review before coding.
- **Context Isolation & Independent Review**: Keep the main session clean for decomposition and sign-off; run implementation or independent review in isolated subagents/contexts. Always run `guard-review diff --track-round` after coding; store repo-specific review contracts in a concise `REVIEW.md` (`guard-hygiene init-repo --with-review-md`).
- **Convergence Loop Guard**: If a branch exceeds 3 review-fix rounds without converging, stop spinning—re-evaluate the design or switch to `guard-review packet --mode bug-triage`. Use `--incremental` for follow-up passes and fix all issues in a category together.
- **On-Demand Module Explainers**: For unfamiliar modules, generate an up-to-date targeted explainer rather than reading noisy diffs line by line.
- **Parallel Worktrees**: Use `git worktree` when working on parallel features (global `hooks/` are fully worktree-compatible).

## 3. Promote Recurring Pitfalls at ≥ 2 Occurrences
- When the same review or production pitfall appears a second time:
  1. Record it immediately: `guard-audit --record-lesson "<tag>" "<summary>" --scope common|team`
  2. Promote it: `guard-audit --promote-lesson "<tag>"` to generate an `AGENTS.md` entry and static rule skeleton for `guard_lib/packs/`.

## 4. Tiered Testing, Human-AI Split & CLI Debug Scripts
- **Division of Labor**: Humans verify UX polish and product judgment; AI drives automated E2E flows, unit tests, and metric collection.
- **Scoped Verification First**: Use `agent-verify --changed-tests` during iteration; never run unscoped full `mvn test` / `gradle test` for small edits (blocked by `guard-agent-hook`).
- **Focused Unit Tests**: Cover core business logic, state transitions, and key boundaries (typically 2–5 tests per change). Forbid DTO/getter-setter boilerplate, pure mock self-verification, and combinatorial test bloat.
- **Script Frequent Debug Flows**: Wrap high-frequency debugging steps into parameterized CLI scripts instead of repetitive browser clicking.
- **Periodic Test Slimming**: Run `agent-verify --full-verify` upon completion and `guard-hygiene tests --dir <repo>` periodically to prune tautologies, assertion-free, and disabled tests.

## 5. Periodic Doc & UI Style Audits (Wrong Docs Are Worse Than None)
- After refactors or file renames/deletes, update or remove stale docs and run `guard-hygiene docs --dir <repo>` to catch broken links, drift, oversized `AGENTS.md`, and plan pileups.
- Run `guard-hygiene styles --dir <repo>` on frontend/desktop repos to consolidate hardcoded colors and inline styles into a single Design Token source.

## 6. Complex Bug Triage & Confidence Stop-Loss
- If a complex bug fails to converge after **2–3 fix rounds**, stop brute-force patching.
- Run `guard-review packet --mode bug-triage --issue "..."` for independent diagnosis with a **Confidence Score (0–100%)**:
  - `≥ 90%`: apply minimal targeted fix;
  - `70%–89%`: add minimal repro/diagnostic logging first;
  - `< 70%`: **stop loss**—descope or switch to an alternative workaround.

## 7. Release Hard Gates & Safe Mode
- See [RELEASE-AND-SAFEMODE.md](RELEASE-AND-SAFEMODE.md): run `guard-release check` and `guard-release snapshot` before release; every core path must provide a grayscale switch or safe-mode degradation path.

## 8. Minimal Diff, Fact Verification & Delivery Hygiene
- **Minimal Diff**: Default to minimal edits on stable business code; never refactor unrelated paths, fix unrelated legacy bugs, or over-engineer rare edge cases.
- **Verify Facts First**: Inspect code and live config before adding null guards or defaults; never invent unverified fallback defaults. Pinpoint root cause and introducing commit before patching.
- **Verify Cross-Model Findings**: Re-verify external review findings against source code and discard pre-existing or over-engineered items before editing.
- **External Delivery Hygiene**: Strip local absolute paths and credentials, remove v1 leftovers/scratch comparisons, and match the target repository's language conventions before publishing.
