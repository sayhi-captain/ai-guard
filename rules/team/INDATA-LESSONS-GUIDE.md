# 团队独有事故防线与中间件规范 (`team` 包)

> 适用范围：团队内部 Java 业务仓库（对应规则包 `guard_lib/packs/team/`）。
> 公共项目或外部通用 Java 8 仓库可通过 `--packs common` 跳过本规范集。

---

## 1. 团队独有中间件选型
- **阿里云商业版 RocketMQ (`LEGACY-013-ROCKETMQ-CLIENT-MIX`)**：严禁在业务逻辑中直接 `import org.apache.rocketmq.client.*` 开源客户端，统一调用团队封装的 `MessageProducer` 或 `com.aliyun.openservices.ons.api.*`。

## 2. 团队历史线上事故红线 (LSN-001 ~ LSN-012)
1. **【最高红线】全场景严禁显式数据库锁 (`LESSON-003-009-LOCK-BAN`)**：严禁 `FOR UPDATE`、`FOR SHARE`、`LOCK IN SHARE MODE`、`LOCK TABLES`、`GET_LOCK`、`lockCompany()`、`lockPeriod()`、`selectForUpdate()`（绝对不可抑制）。高频只读配置建立有界本地缓存；并发写使用版本号 CAS / 唯一约束 / 状态机幂等。
2. **发布链路禁止逆向调草稿 (`LESSON-001-DRAFT-PUBLISH`)**：`publishWorkflow` / `publishSop` / `releaseSop` 函数体内严禁调用 `updateDraft` / `saveDraft`。
3. **网络 I/O 线程阻塞与 ACK 时序 (`LESSON-002-NETTY-BLOCKING`)**：严禁在 `channelRead` / `firePduRequestReceived` / `deliverSm` 上加 `@Transactional`；仅在业务处理成功或可靠持久化交接后才发成功 ACK。
4. **事务内严禁跨服务 RPC (`LESSON-003-TX-RPC`)**：`@Transactional` 与 `@Reference` 远程调用解耦，先提交本地事务再异步通知下游。
5. **构建自测禁止误上传 (`LESSON-004-BUILD-UPLOAD`)**：严禁本地执行 `nano build -u` / `--upload` 或 `ossutil cp ... oss://`。
6. **毫秒时间戳契约 (`LESSON-005-TIMEZONE-OVERWRITE`)**：严禁对 epoch 毫秒直接加减 8 小时偏移，严禁将格式化日期文本写回 `callRepeat.startTime/endTime`。
7. **有效期严格边界 (`LESSON-006-STATE-GUARD`)**：严禁以 `hasDialed` / `isDialed` 豁免 `isValid` 有效期校验。
8. **多语言地区别名与数据驱动分层 (`LESSON-007-LOCALE-GUARD`)**：严禁硬编码 `fil-PH` / `tl-PH`，统一走 `LocaleHelper` 别名映射；复用应用既有语种配置枚举，运行时语言为空时严禁擅自硬编码回退特定语种；语种特化词表、前缀与窗口阈值必须归拢至 `*Registry` / `*Config` / `*Spec` 并接入热更新，严禁在 `*Decider` / `*Processor` / `*Service` 逻辑层硬编码语种分支与词表数组。
9. **分支归属防漏发 (`LESSON-008-BRANCH-GUARD`)**：修复前先核对 `tcsprod` / `sigprod` 主干基线并收敛到原需求分支，警惕在 `temp-*` / `tmp-*` 旁路分支提交；解决发布冲突仅允许在 `release/*` 部署分支进行，严禁反向合入或错推功能分支，**严禁为解冲突将 `feature/*` / `fix/*` 需求分支改为基于 `sigprod` 基线**。
10. **多数据源与事务污染 (`LESSON-010-DS-TX-POLLUTION`)**：严禁在 `@Transactional` 内串行调用跨库 `@DS` Mapper；采样/旁路查询前先判断 `!TransactionSynchronizationManager.isActualTransactionActive()`。
11. **核心主链路环境隔离与 Apollo 灰度门禁 (`LESSON-011-HOTPATH-GATE`)**：`checkCurrentSchedule` 等核心热路径调用 `scheduleGuard` 前必须先判定部署环境（如 `sigprod` vs `tcsprod`）与 Apollo 灰度开关。
12. **环境判定与 Apollo 读取复用公共工具 (`LESSON-012-ENV-UTIL-REUSE`)**：业务类判断 `tcsprod` / `sigprod` 或读取 Apollo 配置优先复用项目公共 `EnvUtil` / `*ConfigUtil`，严禁在业务类中重复 `@Value("${spring.profiles.active:}")` 硬编码 Profile 常量或直接调用原生 `ConfigService.getAppConfig()` 重复造轮子。
13. **线上查数与腾讯云 DMS/DMC SQL 红线**：
    - 线上排障优先查日志；直连数据库执行 `SELECT` 必须显式加 `LIMIT`，严禁全表查询与无 `WHERE` 条件的全表 `COUNT(*)`。
    - 腾讯云 DMS 只读查表结构/数据**严禁使用「导出」功能**（会触发审批流），直接通过只读 SQL 窗口查询（如 `SHOW CREATE TABLE`）。
    - 面向腾讯云 DMS/DMC 执行的变更或迁移 SQL **严禁包含 `START TRANSACTION;`、`COMMIT;`、`ROLLBACK;`（不支持事务报错）与 `SET NAMES ...;`（风险拦截）**。
    - 跨环境（如上海 `sh_生产-公共` → 新加坡 `xjp_pub_main_prod`）配置迁移前，须核齐 `master` 与 `drds` 双数据源全部运行期强依赖表（含守卫表）及目标环境 API Key 占位替换。
