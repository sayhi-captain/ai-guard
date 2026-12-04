# Shared Engineering Template: Human-Readable Design Plan (`PLAN-TEMPLATE.md`)

> When to use: Multi-file changes, core path adjustments, or cross-module interactions.
> Core principle: **No raw code dumps or mechanical restatement of requirements; a human must be able to read and approve the plan in under 2 minutes.**

---

## 0. Pre-Implementation Research & OSS License Check (No Reinventing)
- **Existing OSS / Internal Solutions**: Have mature libraries or existing repository utilities been checked? Are cross-stack choices justified by business and performance bounds?
- **License Verification**: For any new OSS dependency or fork, confirm license compliance (`MIT`/`Apache-2.0` permitted; `GPL`/`AGPL` strictly prohibited without legal/architecture sign-off).

## 1. Goal & Scope Boundaries
- **Problem Statement**: 1–2 sentences covering current pain point and expected outcome.
- **UI / API Overview**: Summary of interaction or contract changes (reusing existing UI components and Design Tokens).
- **Explicit Non-Goals**: Prevent scope creep or unrequested refactors.

## 2. Core Design (No Large Code Blocks)
- Explain key data flow, state transitions, and core trade-offs in plain language.
- If multiple options exist, briefly compare pros/cons and state the recommendation.

## 3. Planned File Changes & Existing Infrastructure Reuse
- **Reused Utilities** (run `guard-hygiene dup-utils` or check infra index first): List existing `*Util`/`*Helper`/shared components being reused.
- **Planned File Changes**:
  - `path/to/FileA.java`: responsibility of change
  - `path/to/FileBTest.java`: verification points

## 4. Edge Cases, Failures & Data Compatibility
- Concurrency, idempotency, `null` boundaries, and backward compatibility with existing data.
- Environment isolation, grayscale switches, instant degradation, or Safe Mode fallback (mandatory for core paths).

## 5. Decisions Requiring Human Sign-Off
- Business semantics, UX trade-offs, or risk calls the AI cannot decide unilaterally.

## 6. Tiered Verification & Cross-Review
- **Cross-Model Review**: For complex plans, run `guard-review packet --mode plan` for adversarial boundary review before coding.
- **Scoped Unit Tests**: Run `agent-verify --changed-tests` for affected classes.
- **E2E / Manual Check**: UI or API flows requiring human confirmation.
- **Full Regression**: Run `agent-verify --full-verify` and `guard-release check` after completion.
