# 公共工程治理指南 (`WORKFLOW-GOVERNANCE.md`)

> 沉淀自《AI长期复杂项目开发实战指南》与 Harness Engineering 工程实践，用于克制长期迭代中的代码、样式、测试与文档失控。

---

## 1. `AGENTS.md` 只做“地图”，不做万字说明书
- 仓库级 `AGENTS.md` 严禁超过 **120 行**（推荐用 `guard-hygiene init-repo --dir .` 生成），仅放：技术栈版本、核心红线、构建/测试入口、既有基建索引（`guard-hygiene dup-utils --emit-infra-index`）。
- 详细方案拆到独立规范文档，防止上下文窗口过载导致规则遗忘。

## 2. 方案交叉评审与并行 Worktree 解耦
- **多模型交叉评审 (Cross-Review)**：先输出人能看懂的产品/技术方案，再通过 `guard-review packet --mode plan` 引入对抗式边界挑刺视角，达成共识后再编码。
- **上下文隔离与独立 Review**：主会话保持干净用于拆解与验收；具体编码或独立 Review 使用子 Agent / 独立上下文执行，任务完成后必跑 `guard-review diff --track-round` 检查业务闭环、基建复用、多余 `fallback` 与凑数单测；仓库级审查口径收口于精简 `REVIEW.md`（`guard-hygiene init-repo --with-review-md`）。
- **Review 收敛防死循环**：同一分支审-修超过 3 轮未收敛时禁止原地打转，先重新评估方案或切 `guard-review packet --mode bug-triage`，后续复审使用 `--incremental` 仅审新增量 Diff，并按问题类别一次修完。
- **团队认知按需同步**：面对不熟悉的模块，优先让 AI 针对目标切片生成最新模块说明（Explainer），而非靠逐行阅读低价值 Diff 拼凑全局认知。
- **多任务并行用 Git Worktree**：并行开发多个特性时使用 `git worktree` 隔离工作区（全局 `hooks/` 已完整兼容 worktree）。

## 3. 同类踩坑 ≥ 2 次立刻沉淀
- 每次 Review 或线上排查发现同类问题出现第 2 次时：
  1. 立即执行 `guard-audit --record-lesson "<tag>" "<问题摘要>" --scope common|team`；
  2. 执行 `guard-audit --promote-lesson "<tag>"` 一键生成 `AGENTS.md` 条目与静态规则骨架，固化进规范或 `guard_lib/packs/`。

## 4. 分层测试、人机分工与调试脚本化
- **人机测试分工**：人负责检验交互体验与产品优雅度；AI 负责自动化端到端流程、单测与性能指标采集分析。
- **局部改动跑局部**：日常修改使用 `agent-verify --changed-tests`，禁止局部微调运行全量 `mvn test` / `gradle test`（`guard-agent-hook` 自动拦截）。
- **核心业务精准单测**：仅覆盖含真实业务逻辑、状态流转与关键边界的核心方法（通常 2~5 个用例），严禁为 DTO/Getter-Setter、纯 Mock 自证或机械排列组合铺量写单测。
- **高频调测链路 CLI 化**：避免 AI 反复靠浏览器/UI 模拟点击消耗时间，高频调试链路应封装为传参 CLI 脚本。
- **定期测试瘦身**：整体完成后跑 `agent-verify --full-verify`；定期运行 `guard-hygiene tests --dir <repo>` 清理恒等断言、无断言和死用例。

## 5. 定期文档与 UI 样式巡检（错误文档比没有文档更可怕）
- 迭代重构或删改文件后，同步更新或删除过期文档，执行 `guard-hygiene docs --dir <repo>` 排查断链、滞后文档、超长地图及方案文档堆积。
- 前端/桌面端项目定期执行 `guard-hygiene styles --dir <repo>` 治理跨文件重复硬编码色值与内联样式泛滥，收敛至单一 Design Token 信息源。

## 6. 复杂 Bug 排查与置信度止损机制
- 同一复杂 Bug 连续修复 **2~3 轮仍未收敛** 时，严禁继续盲目硬改（极易把代码改烂）。
- 使用 `guard-review packet --mode bug-triage --issue "..."` 切换为多模型独立定位并输出 **置信度 (0~100%)**：
  - `≥ 90%`：执行最小范围精准修复；`70%~89%`：先补充最小复现/诊断日志；`< 70%`：**果断止损**，砍掉需求或采用替代绕行方案。

## 7. 发版硬门禁与安全模式 (Safe Mode)
- 详见 [RELEASE-AND-SAFEMODE.md](RELEASE-AND-SAFEMODE.md)：发版前执行 `guard-release check` 与 `guard-release snapshot`，核心链路必须预留灰度开关或安全降级模式。

## 8. 最小 Diff、先核实事实与跨模型交付卫生
- **最小改动克制**：修改已有稳定业务代码时默认采用最小 Diff，禁止顺手大改无关逻辑或修复与本期无关的历史 Bug；严禁为极低概率场景过度设计。
- **先核实再决策**：出技术方案或加空值处理前，先核实代码仓库与线上配置现状，禁止假设未验证前提或擅自硬编码回退默认值；排障先锁定根因与引入 Commit 再改代码。
- **跨模型 Review 验真**：收到另一模型的 Review 建议后，先回查源码确认问题真实存在，剔除存量历史与过度设计项后再修复。
- **对外交付卫生**：输出对外文档/汇报前，清除本机绝对路径与敏感凭据、清理 v1 遗留及过程对比文件，纯英文仓库禁止混入中文注释或提示。
