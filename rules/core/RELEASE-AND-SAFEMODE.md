# Release Hard Gates & Safe Mode Guide (`RELEASE-AND-SAFEMODE.md`)

> Enforces programmatic release gates, config snapshots for fast rollback, and non-crashing Safe Mode fallbacks.

---

## 1. Programmatic Release Gate (`guard-release`)
1. Optionally add `.ai-guard-release.json` at the repository root (all fields optional):
   ```json
   {
     "version_files": ["pom.xml", "README.md"],
     "changelog_file": "CHANGELOG.md",
     "snapshot_files": ["pom.xml", "src/main/resources/application.yml"],
     "require_verify_mode": ["changed-tests", "full"],
     "safe_mode_markers": ["src/main/java/com/example/SafeModeFilter.java"]
   }
   ```
2. **Mandatory Pre-Release Commands**:
   - `guard-release check --dir . --version <x.y.z>`: verifies clean worktree, valid `agent-verify` receipt, synchronized/incremented version numbers, zero blocking static violations, and presence of safe-mode markers.
   - `guard-release snapshot --dir . --label <x.y.z>`: saves current commit SHA and key config files (retains latest 10 snapshots).
3. **Rollback Plan**:
   - `guard-release rollback-plan --dir .`: compares the last two snapshots and outputs config diffs plus rollback commands.
4. **`pre-push` Integration**: When pushing to `release/*` or `v*` tags in a repo containing `.ai-guard-release.json`, `hooks/pre-push` automatically runs `guard-release check`.

---

## 2. Safe Mode Design Principles
- **Java Backend Services**: New core paths (scheduling filters, rule engines, heavy external lookups) must expose an Apollo kill/bypass switch (e.g., `feature.enabled=false` or `safeMode=true`) so incidents can short-circuit back to the stable path in milliseconds without redeploying.
- **Desktop / Frontend / CLI Tools**: Wrap top-level boot/hook paths in a non-crashing Safe Mode (e.g., fail-open on hook parse errors with stderr logging; prompt upgrade or rollback on fatal crash) so tooling never paralyzes the primary workflow.
