# 发版硬门禁与兜底安全模式指南 (`RELEASE-AND-SAFEMODE.md`)

> 对应笔记第 8 维：**程序化硬限制约束发版 + 保留上一版配置快速回滚 + 兜底安全模式 (Safe Mode)**。

---

## 1. 程序化发版门禁 (`guard-release`)
1. 在仓库根目录按需添加 `.java-guard-release.json`（字段均可选）：
   ```json
   {
     "version_files": ["pom.xml", "README.md"],
     "changelog_file": "CHANGELOG.md",
     "snapshot_files": ["pom.xml", "src/main/resources/application.yml"],
     "require_verify_mode": ["changed-tests", "full"],
     "safe_mode_markers": ["src/main/java/com/example/SafeModeFilter.java"]
   }
   ```
2. **发版前必跑**：
   - `guard-release check --dir . --version <x.y.z>`：自动校验工作区洁净、`agent-verify` 验证凭证有效、版本号同步且已递增、静态红线零阻断、安全模式标记存在。
   - `guard-release snapshot --dir . --label <x.y.z>`：保存当前 commit SHA 与关键配置快照（保留最近 10 份）。
3. **回滚预案**：
   - `guard-release rollback-plan --dir .`：基于最近两份快照输出配置文件 diff 与一键回退命令。
4. **`pre-push` 联动**：存在 `.java-guard-release.json` 的仓库向 `release/*` 或 `v*` 标签推送时，`hooks/pre-push` 自动触发 `guard-release check`。

---

## 2. 兜底安全模式 (Safe Mode) 设计原则
- **Java 后端服务**：核心新增链路（如调度过滤、规则引擎、重度外部查询）必须在入口预留 Apollo 降级/旁路开关（如 `feature.enabled=false` 或 `safeMode=true`），一旦异常可在不发版前提下毫秒级短路回退旧稳定路径。
- **客户端 / 桌面端 / CLI 工具**：启动主逻辑必须包裹最底层的不可崩溃安全模式（如 Hook 解析异常时 fail-open 放行并记录 stderr、客户端致命崩溃时引导下载新版或回退上一版配置），禁止直接瘫痪阻断主工作流。
