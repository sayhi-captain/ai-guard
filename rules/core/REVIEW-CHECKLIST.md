# Shared Engineering Template: Independent Code Review Checklist (`REVIEW-CHECKLIST.md`)

> When to use: After implementation, executed in an **independent context/model** or by a human reviewer to eliminate blind spots and prevent decay.

---

## 1. End-to-End Business Closure
- [ ] Verified beyond static compilation via real E2E or scoped behavioral tests covering key paths?
- [ ] Upstream input contracts, downstream callbacks, and error branches closed end-to-end?

## 2. Existing Infrastructure Reuse (No Reinventing)
- [ ] Checked existing `*Util` / `*Helper` modules before adding new helpers, constants, or DTO converters?
- [ ] No duplicated styles or logic spread across multiple files?
- [ ] Any new `pom.xml` / `package.json` dependency confirmed necessary and license-compliant (no GPL/AGPL)?

## 3. Minimal Diff, Non-Intrusive Main Paths & Data-Driven Design
- [ ] Kept to minimal diff; hotfixes confined to target methods without rewriting stable classes, fixing unrelated legacy bugs, or reformatting untouched lines?
- [ ] Comments placed at block/method entries explaining intent rather than line-by-line noise inside short blocks?
- [ ] New pre-guards leave pass-through paths state-free and do not skip downstream legacy interception/cleanup logic via implicit boolean flags?
- [ ] Locale/tenant/channel lexicons and thresholds stored in sibling `*Registry`/`*Config`/`*Spec` with hot-reload and independent fallback switches—no hardcoded locale branches in logic layers?
- [ ] Hot paths keep O(1) length/null/switch early-exits first without redundant `Normalizer.normalize` or unnecessary allocations?
- [ ] `null`/missing parameter boundaries (e.g. `x != null && (...) return false`) honor fail-open (or explicitly documented) contracts?
- [ ] Unused legacy branches (`fallback` / `legacyFallback`) removed instead of left behind?
- [ ] No empty `catch` swallowing exceptions, hardcoded private IPs/env URLs, unverified hardcoded default fallbacks, or pointless indirection?

## 4. Test Quality & Anti-Fake-Green Check
- [ ] Tests cover only core methods with real business logic—no DTO/getter-setter boilerplate, pure mock self-verification, or >15 `@Test` cases bloated into one class?
- [ ] No assertion-free `@Test` or tautologies like `assertTrue(true)` / `assertEquals(1, 1)`?
- [ ] No hidden failures via `@Ignore`, `Assume.assumeTrue(false)`, leading `return;`, or commented `@Test`?

## 5. Stack Era & Security Redlines
- [ ] Passed `ai-guard --staged`?
- [ ] Any recurring manual pitfall hit **≥ 2 times** recorded via:
  `guard-audit --record-lesson "<tag>" "<summary>" --scope common|team`
