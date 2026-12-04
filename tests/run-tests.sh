#!/usr/bin/env bash
# ==============================================================================
# ai-guard 规则自检测试套件 (包含基础技术栈与 LSN-001~LSN-012 事故规则)
# ==============================================================================

DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
GUARD="$DIR/../bin/ai-guard"
HOOK_DIR="$DIR/../hooks"

# 审计日志环境隔离: 创建临时测试审计目录，杜绝自检测试污染生产 audit/ 目录
TEST_AUDIT_DIR=$(mktemp -d 2>/dev/null || mktemp -d -t 'guard-audit-test')
export AI_GUARD_AUDIT_DIR="$TEST_AUDIT_DIR"
trap 'rm -rf "$TEST_AUDIT_DIR" 2>/dev/null' EXIT

echo "=================================================="
echo "开始运行 ai-guard 规则自检测试套件 (v3.1)..."
echo "=================================================="

FAILED=0

function check_test() {
    local test_name="$1"
    local target_file="$2"
    local expect_fail="$3"
    local extra_args="${4:-}"

    echo -n "$test_name: "
    "$GUARD" --file "$target_file" --skip-env-check --no-audit $extra_args >/dev/null 2>&1
    local ret=$?

    if [ "$expect_fail" = "1" ]; then
        if [ $ret -ne 0 ]; then
            echo "✅ PASS (成功拦截)"
        else
            echo "❌ FAIL (应拦截但漏报)"
            FAILED=$((FAILED + 1))
        fi
    else
        if [ $ret -eq 0 ]; then
            echo "✅ PASS (正确放行)"
        else
            echo "❌ FAIL (误报拦截)"
            FAILED=$((FAILED + 1))
        fi
    fi
}

function check_warn() {
    local test_name="$1"
    local target_file="$2"
    local expected_rule="$3"

    echo -n "$test_name: "
    local output
    output=$("$GUARD" --file "$target_file" --skip-env-check --no-audit 2>&1)
    local ret=$?

    if [ $ret -eq 0 ] && echo "$output" | grep -q "\[WARN\]" && echo "$output" | grep -q "$expected_rule"; then
        echo "✅ PASS (成功告警且放行)"
    else
        echo "❌ FAIL (未产生预期 WARN 告警或被异常阻断, ret=$ret)"
        FAILED=$((FAILED + 1))
    fi
}

# 1-24: 原始基础规则与事故规则
check_test "测试 1  [Dubbo 注解检测]" "$DIR/fixtures/BadDubbo.java" 1
check_test "测试 2  [严禁数据库显式锁 Java]" "$DIR/fixtures/BadForUpdate.java" 1
check_test "测试 3  [Java 9+ 语法与 jakarta 命名空间]" "$DIR/fixtures/BadJakarta.java" 1
check_test "测试 4  [MyBatis XML 动态 SQL 与锁检测]" "$DIR/fixtures/BadMyBatis.xml" 1
check_test "测试 5  [毫秒时间戳加减时区检测]" "$DIR/fixtures/BadTimezone.java" 1
check_test "测试 6  [构建命令误带上传参数 nano]" "$DIR/fixtures/BadBuild.sh" 1
check_test "测试 7  [Netty 线程注解在上方的同步写事务 LSN-002]" "$DIR/fixtures/BadNettySync.java" 1
check_test "测试 8  [SQL 文件 FOR SHARE 共享锁检测 LSN-009]" "$DIR/fixtures/BadSqlLock.sql" 1
check_test "测试 9  [构建脚本 --upload 参数检测 LSN-004]" "$DIR/fixtures/BadBuildUpload.sh" 1
check_test "测试 10 [前端 TS 发布调用草稿接口 LSN-001]" "$DIR/fixtures/BadDraftPublish.ts" 1
check_test "测试 11 [SimpleDateFormat 静态多线程隐患]" "$DIR/fixtures/BadDateFormat.java" 1
check_test "测试 12 [Spring 5.2+ @DynamicPropertySource 泄漏]" "$DIR/fixtures/BadDynamicProperty.java" 1
check_test "测试 13 [MyBatis-Plus 3.4+ 高版本拦截器泄漏]" "$DIR/fixtures/BadMPInterceptor.java" 1
check_test "测试 14 [Dubbo 2.6 旧包名 com.alibaba 混淆]" "$DIR/fixtures/BadAlibabaDubbo.java" 1
check_test "测试 15 [RocketMQ 混用开源版客户端]" "$DIR/fixtures/BadRocketMQClient.java" 1
check_test "测试 16 [标准 Java 8 正确样例放行]" "$DIR/fixtures/GoodJava8.java" 0
check_test "测试 17 [Netty 长注释与丰富参数拦截 BUG-2]" "$DIR/fixtures/BadNettyLongComment.java" 1
check_test "测试 18 [TimeUnit 与 Instant 时区偏移拦截 LSN-005]" "$DIR/fixtures/BadTimezoneTimeUnit.java" 1
check_test "测试 19 [多数据源 @DS 与事务污染拦截 LSN-010]" "$DIR/fixtures/BadDSTransactional.java" 1
check_test "测试 20 [CI/CD YAML 配置构建上传拦截 BUG-1]" "$DIR/fixtures/BadWorkflowCI.yml" 1
check_test "测试 21 [Java 注释提及红线关键字放行 OPT-4]" "$DIR/fixtures/GoodComment.java" 0
check_test "测试 22 [SQL 注释提及 FOR UPDATE 关键字放行 OPT-4]" "$DIR/fixtures/GoodSql.sql" 0
check_test "测试 23 [Maven POM 标准属性占位符放行 OPT-4]" "$DIR/fixtures/GoodMavenPom.xml" 0
check_test "测试 24 [前端业务无关 publish 与 saveDraft 放行 BUG-3]" "$DIR/fixtures/GoodWorkflowPublish.ts" 0

# 25-33: 审计增强与盲区修复自检 (v2.1 新增)
check_warn "测试 25 [盲区1: @Transactional 内嵌套 RPC 检测 LSN-003-TX-RPC]" "$DIR/fixtures/BadTxRpc.java" "LESSON-003-TX-RPC"
check_warn "测试 26 [盲区2: MyBatis / SQL 手写 SELECT * 检测 LEGACY-014-SELECT-STAR]" "$DIR/fixtures/BadSelectStar.xml" "LEGACY-014-SELECT-STAR"
check_warn "测试 27 [盲区3: @Transactional 缺少 rollbackFor 声明 LEGACY-015-TX-ROLLBACK]" "$DIR/fixtures/BadTxRollback.java" "LEGACY-015-TX-ROLLBACK"
check_warn "测试 28 [盲区4: Redis 写操作未设置 TTL 声明 LEGACY-016-REDIS-TTL]" "$DIR/fixtures/BadRedisTTL.java" "LEGACY-016-REDIS-TTL"
check_test "测试 29 [盲区5: XML 多行注释内 FOR UPDATE 正确放行]" "$DIR/fixtures/GoodXmlMultiComment.xml" 0
check_test "测试 30 [BUG-B: Java 10 for-each 与 Java 11 Lambda var 参数拦截]" "$DIR/fixtures/BadVarLambda.java" 1
check_test "测试 31 [BUG-C: 多行正则距离放宽至 800 字符边界拦截 (516 字符)]" "$DIR/fixtures/BadNettyThreshold800.java" 1

echo -n "测试 32 [OPT-4: .guardignore 规则自动排除文件放行]: "
python3 -c '
import tempfile, subprocess, os, sys
with tempfile.TemporaryDirectory() as td:
    subprocess.run(["git", "init"], cwd=td, check=True, capture_output=True)
    subprocess.run(["git", "config", "user.name", "test"], cwd=td, check=True)
    subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=td, check=True)
    with open(os.path.join(td, ".guardignore"), "w") as fp:
        fp.write("*.ignored.java\n")
    subprocess.run(["git", "add", ".guardignore"], cwd=td, check=True)
    subprocess.run(["git", "commit", "-m", "add ignore", "--no-verify"], cwd=td, check=True, capture_output=True)
    bad_f = os.path.join(td, "Bad.ignored.java")
    with open(bad_f, "w") as fp:
        fp.write("public class Bad { public void f() { var a = 1; } }\n")
    guard = "'"$GUARD"'"
    res = subprocess.run([guard, "--file", bad_f, "--skip-env-check", "--no-audit"], capture_output=True)
    sys.exit(res.returncode)
' >/dev/null 2>&1
ret_32=$?
if [ $ret_32 -eq 0 ]; then
    echo "✅ PASS (正确放行)"
else
    echo "❌ FAIL (未正确根据 .guardignore 放行)"
    FAILED=$((FAILED + 1))
fi

check_test "测试 33 [OPT-2: --strict 模式下将 WARN 转为 ERROR 硬拦截]" "$DIR/fixtures/BadSelectStar.xml" 1 "--strict"

# 34-42: 专项审计缺陷修复与误报/漏报清零自检 (v2.2 新增)
check_test "测试 34 [误报-1: 正常使用 TimeUnit.toMillis 缓存与超时配置放行]" "$DIR/fixtures/GoodTimeUnit.java" 0
check_test "测试 35 [误报-3: 多行 @Transactional 声明 rollbackFor 正确放行]" "$DIR/fixtures/GoodTxRollbackMultiLine.java" 0
check_warn "测试 36 [漏报-2: Dubbo @Reference 缺少 timeout/retries 告警 LEGACY-017-DUBBO-TIMEOUT]" "$DIR/fixtures/BadDubboTimeout.java" "LEGACY-017-DUBBO-TIMEOUT"
check_test "测试 37 [Apollo 严禁构造方法/入参注入 @Value LEGACY-018-APOLLO-CONFIG]" "$DIR/fixtures/BadApolloValue.java" 1
check_test "测试 38 [Apollo 允许成员变量 @Value 注入放行]" "$DIR/fixtures/GoodApolloValue.java" 0
check_test "测试 39 [事务综合规范反例: 严禁 isolation 并拦截 LEGACY-015-TX-ISOLATION]" "$DIR/fixtures/BadTxIsolation.java" 1

echo -n "测试 40 [漏报-1: 临时旁路分支提交告警 LSN-008-BRANCH-GUARD]: "
output_40=$("$GUARD" --file "$DIR/fixtures/GoodJava8.java" --branch temp-hotfix --skip-env-check --no-audit 2>&1)
ret_40=$?
if [ $ret_40 -eq 0 ] && echo "$output_40" | grep -q "LESSON-008-BRANCH-GUARD"; then
    echo "✅ PASS (成功告警且放行)"
else
    echo "❌ FAIL (未产生分支告警, ret=$ret_40)"
    FAILED=$((FAILED + 1))
fi

echo -n "测试 41 [BUG-3: guard-audit --since 时间单位解析校验]: "
"$DIR/../bin/guard-audit" --since 30m >/dev/null 2>&1
ret_valid=$?
"$DIR/../bin/guard-audit" --since 30n >/dev/null 2>&1
ret_invalid=$?
if [ $ret_valid -eq 0 ] && [ $ret_invalid -ne 0 ]; then
    echo "✅ PASS (30m 正确解析，30n 正确拦截并报错)"
else
    echo "❌ FAIL (ret_valid=$ret_valid, ret_invalid=$ret_invalid)"
    FAILED=$((FAILED + 1))
fi

echo -n "测试 42 [BUG-1: 审计日志 fixture 过滤精准性测试]: "
python3 -c '
import sys, os
guard_fixtures_dir = os.path.abspath("'"$DIR"'/fixtures")
def is_fixture(p):
    abs_p = os.path.abspath(p)
    return abs_p == guard_fixtures_dir or abs_p.startswith(guard_fixtures_dir + os.sep)

assert is_fixture(os.path.join(guard_fixtures_dir, "Bad.java")) == True
assert is_fixture("src/main/java/fixtures/Config.java") == False
assert is_fixture("model/fixtures/Entity.java") == False
assert is_fixture("com/company/fixtures/FixtureService.java") == False
' >/dev/null 2>&1
if [ $? -eq 0 ]; then
    echo "✅ PASS (精准过滤自身测试 fixtures，不误伤业务 fixtures 路径)"
else
    echo "❌ FAIL (fixture 过滤逻辑异常)"
    FAILED=$((FAILED + 1))
fi

# 43-44: 核心主链路灰度与环境门禁自检 (LSN-011 新增)
check_test "测试 43 [核心主链路高频校验缺乏灰度与环境门禁拦截 LSN-011]" "$DIR/fixtures/BadHotpathSchedule.java" 1
check_test "测试 44 [核心主链路环境与灰度门禁放行 LSN-011]" "$DIR/fixtures/GoodHotpathSchedule.java" 0

# 45: 低频配置 Redis Pub/Sub 缓存清理过度保护告警 (LEGACY-019 新增)
check_warn "测试 45 [低频配置 Redis Pub/Sub 缓存清理过度保护告警 LEGACY-019-PUBSUB-OVERENGINEER]" "$DIR/fixtures/BadPubSubListener.java" "LEGACY-019-PUBSUB-OVERENGINEER"

# 46-60: 深度巡检缺陷全面修复与逃逸防御验证 (v2.3 新增)
check_test "测试 46 [误报修复: StringUtils.isBlank 官方推荐替代方案正确放行]" "$DIR/fixtures/GoodStringUtilsBlank.java" 0
check_test "测试 47 [误报修复: MyBatis-Plus ew/et 包装与 Spring 占位符放行]" "$DIR/fixtures/GoodMyBatisPlusEw.xml" 0
check_test "测试 48 [误报修复: 普通查询时间窗口与局部变量日期格式化正确放行]" "$DIR/fixtures/GoodTimeWindow.java" 0
check_test "测试 49 [误报修复: 独立发布与草稿函数不跨函数体误报 LSN-001]" "$DIR/fixtures/GoodSeparateDraftPublish.ts" 0
check_test "测试 50 [漏报修复: Redis 模糊匹配 keys 拼接外部参数精准拦截 LEGACY-007]" "$DIR/fixtures/BadRedisKeysConcat.java" 1
check_test "测试 51 [漏报修复: MyBatis-Plus 带括号 SQL 内部加号拼接精准拦截 LEGACY-006]" "$DIR/fixtures/BadMPApplySqlParens.java" 1
check_test "测试 52 [门禁逃逸修复: assignee 变量名不被误判为环境门禁 LSN-011]" "$DIR/fixtures/BadHotpathAssignee.java" 1
check_test "测试 53 [漏报修复: 复杂 @Transactional 嵌套参数下 isolation 依然精准拦截]" "$DIR/fixtures/BadTxIsolationNestedParens.java" 1
check_test "测试 54 [逃逸防御: 字符串字面量 http/api 伪注释不掩盖其后违规代码]" "$DIR/fixtures/BadStringEscapeComment.java" 1
check_test "测试 55 [抑制机制: // guard:ignore RULE 单行精准豁免放行]" "$DIR/fixtures/GoodInlineIgnore.java" 0

echo -n "测试 56 [暂存区漏洞: git mv 重命名并修改文件 ACMR 与 -z 检测拦截]: "
python3 -c '
import tempfile, subprocess, os, sys
with tempfile.TemporaryDirectory() as td:
    subprocess.run(["git", "init"], cwd=td, check=True, capture_output=True)
    subprocess.run(["git", "config", "user.name", "test"], cwd=td, check=True)
    subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=td, check=True)
    f1 = os.path.join(td, "OldService.java")
    with open(f1, "w") as fp:
        fp.write("\n".join(f"// line {i}" for i in range(100)) + "\n")
    subprocess.run(["git", "add", "OldService.java"], cwd=td, check=True)
    subprocess.run(["git", "commit", "-m", "init", "--no-verify"], cwd=td, check=True, capture_output=True)
    subprocess.run(["git", "mv", "OldService.java", "NewService.java"], cwd=td, check=True)
    f2 = os.path.join(td, "NewService.java")
    with open(f2, "a") as fp:
        fp.write("String sql = \"FOR UPDATE\";\n")
    subprocess.run(["git", "add", "NewService.java"], cwd=td, check=True)
    guard = "'"$GUARD"'"
    res = subprocess.run([guard, "--staged", "--skip-env-check", "--no-audit"], cwd=td, capture_output=True)
    sys.exit(0 if res.returncode != 0 else 1)
' >/dev/null 2>&1
ret_56=$?
if [ $ret_56 -eq 0 ]; then
    echo "✅ PASS (重命名修改被成功拦截)"
else
    echo "❌ FAIL (重命名修改发生漏检)"
    FAILED=$((FAILED + 1))
fi

echo -n "测试 57 [AI防逃逸: 非 TTY 交互环境使用 SKIP_GUARD=1 被安全阻断]: "
python3 -c '
import subprocess, os, sys
guard = "'"$GUARD"'"
env = dict(os.environ)
env["SKIP_GUARD"] = "1"
env.pop("SKIP_GUARD_FORCE", None)
res = subprocess.run([guard, "--file", "'"$DIR"'/fixtures/BadForUpdate.java", "--no-audit"],
                     env=env, stdin=subprocess.DEVNULL, capture_output=True)
sys.exit(0 if res.returncode != 0 else 1)
' >/dev/null 2>&1
ret_57=$?
if [ $ret_57 -eq 0 ]; then
    echo "✅ PASS (成功阻断非 TTY 下的 Agent 自主关闭防护)"
else
    echo "❌ FAIL (未成功阻断非 TTY 下的 SKIP_GUARD)"
    FAILED=$((FAILED + 1))
fi

echo -n "测试 58 [兜底机制: git write-tree 哈希比对与 --no-verify 补偿审计闭环]: "
python3 -c '
import tempfile, subprocess, os, sys
hook_dir = "'"$HOOK_DIR"'"
with tempfile.TemporaryDirectory() as td:
    subprocess.run(["git", "init"], cwd=td, check=True, capture_output=True)
    subprocess.run(["git", "config", "user.name", "test"], cwd=td, check=True)
    subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=td, check=True)
    subprocess.run(["git", "config", "core.hooksPath", hook_dir], cwd=td, check=True)
    with open(os.path.join(td, "Bad.java"), "w") as fp:
        fp.write("public class Bad { String s = \"FOR UPDATE\"; }\n")
    subprocess.run(["git", "add", "Bad.java"], cwd=td, check=True)
    c2 = subprocess.run(["git", "commit", "-m", "bad", "--no-verify"], cwd=td, capture_output=True, text=True)
    output = c2.stdout + c2.stderr
    sys.exit(0 if "补偿审计告警" in output else 1)
' >/dev/null 2>&1
ret_58=$?
if [ $ret_58 -eq 0 ]; then
    echo "✅ PASS (精准捕获 --no-verify 并触发补偿审计)"
else
    echo "❌ FAIL (未能捕获 --no-verify 提交)"
    FAILED=$((FAILED + 1))
fi

echo -n "测试 59 [架构设计: 全局 hooksPath 自动链式调用本地仓库 hooks 消除遮蔽]: "
python3 -c '
import tempfile, subprocess, os, sys
hook_dir = "'"$HOOK_DIR"'"
with tempfile.TemporaryDirectory() as td:
    subprocess.run(["git", "init"], cwd=td, check=True, capture_output=True)
    subprocess.run(["git", "config", "user.name", "test"], cwd=td, check=True)
    subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=td, check=True)
    subprocess.run(["git", "config", "core.hooksPath", hook_dir], cwd=td, check=True)
    repo_hook = os.path.join(td, ".git", "hooks", "commit-msg")
    with open(repo_hook, "w") as fp:
        fp.write("#!/usr/bin/env bash\nif ! grep -q \"PROJ-\" \"$1\"; then echo \"rejected\" >&2; exit 1; fi\n")
    os.chmod(repo_hook, 0o755)
    with open(os.path.join(td, "File.java"), "w") as fp:
        fp.write("public class File {}\n")
    subprocess.run(["git", "add", "File.java"], cwd=td, check=True)
    c1 = subprocess.run(["git", "commit", "-m", "no ticket"], cwd=td, capture_output=True, text=True)
    sys.exit(0 if c1.returncode != 0 and "rejected" in c1.stderr else 1)
' >/dev/null 2>&1
ret_59=$?
if [ $ret_59 -eq 0 ]; then
    echo "✅ PASS (本地仓库自定义 commit-msg 正常链式执行)"
else
    echo "❌ FAIL (本地仓库 hook 被全局 hooksPath 遮蔽)"
    FAILED=$((FAILED + 1))
fi

echo -n "测试 60 [.guardignore 精度: 根目录锚定排除不误伤 com.x.audit 业务包]: "
python3 -c '
import tempfile, subprocess, os, sys
with tempfile.TemporaryDirectory() as td:
    subprocess.run(["git", "init"], cwd=td, check=True, capture_output=True)
    subprocess.run(["git", "config", "user.name", "test"], cwd=td, check=True)
    subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=td, check=True)
    with open(os.path.join(td, ".guardignore"), "w") as fp:
        fp.write("/audit/\n/build/\n")
    subprocess.run(["git", "add", ".guardignore"], cwd=td, check=True)
    subprocess.run(["git", "commit", "-m", "init", "--no-verify"], cwd=td, check=True, capture_output=True)
    audit_pkg = os.path.join(td, "src", "main", "java", "com", "x", "audit")
    os.makedirs(audit_pkg, exist_ok=True)
    audit_file = os.path.join(audit_pkg, "AuditService.java")
    with open(audit_file, "w") as fp:
        fp.write("package com.x.audit;\npublic class AuditService { String s = \"FOR UPDATE\"; }\n")
    guard = "'"$GUARD"'"
    res = subprocess.run([guard, "--dir", td, "--skip-env-check", "--no-audit"], capture_output=True)
    sys.exit(0 if res.returncode != 0 else 1)
' >/dev/null 2>&1
ret_60=$?
if [ $ret_60 -eq 0 ]; then
    echo "✅ PASS (成功扫描并拦截 com.x.audit 业务违规代码，未被 /audit/ 误杀)"
else
    echo "❌ FAIL (com.x.audit 业务代码被 /audit/ 规则误伤跳过)"
    FAILED=$((FAILED + 1))
fi

# ==============================================================================
# 61-78: 针对评审缺陷报告的深度治理与防御测试套件 (v2.5 新增)
# ==============================================================================

echo -n "测试 61 [误报修复: Function.apply(x + 1) 等函数式接口调用放行]: "
python3 -c '
import tempfile, subprocess, os, sys
with tempfile.NamedTemporaryFile("w", suffix=".java", delete=False) as fp:
    fp.write("""
import java.util.function.Function;
public class FnTest {
    public void test(Function<Integer, Integer> fn) {
        int y = fn.apply(x + 1);
    }
}
""")
    tmp_path = fp.name
res = subprocess.run(["'"$GUARD"'", "--file", tmp_path, "--skip-env-check", "--no-audit"], capture_output=True)
os.remove(tmp_path)
sys.exit(res.returncode)
' >/dev/null 2>&1
if [ $? -eq 0 ]; then
    echo "✅ PASS (正确放行)"
else
    echo "❌ FAIL (误报拦截)"
    FAILED=$((FAILED + 1))
fi

echo -n "测试 62 [专检修复: 跨多行 MyBatis-Plus apply/last 外部变量加号拼接精准拦截]: "
python3 -c '
import tempfile, subprocess, os, sys
with tempfile.NamedTemporaryFile("w", suffix=".java", delete=False) as fp:
    fp.write("""
public class MPTest {
    public void test(QueryWrapper qw) {
        qw.apply(
            "id = " + userId
        );
    }
}
""")
    tmp_path = fp.name
res = subprocess.run(["'"$GUARD"'", "--file", tmp_path, "--skip-env-check", "--no-audit"], capture_output=True)
os.remove(tmp_path)
sys.exit(0 if res.returncode != 0 else 1)
' >/dev/null 2>&1
if [ $? -eq 0 ]; then
    echo "✅ PASS (成功拦截)"
else
    echo "❌ FAIL (多行 apply 发生漏检)"
    FAILED=$((FAILED + 1))
fi

echo -n "测试 63 [注释放行: 注释内的 @Transactional(isolation=...) 与 Javadoc 放行]: "
python3 -c '
import tempfile, subprocess, os, sys
with tempfile.NamedTemporaryFile("w", suffix=".java", delete=False) as fp:
    fp.write("""
public class CommentTest {
    // @Transactional(isolation = Isolation.READ_COMMITTED)
    /* @Transactional(isolation = Isolation.SERIALIZABLE) */
    public void test() {}
}
""")
    tmp_path = fp.name
res = subprocess.run(["'"$GUARD"'", "--file", tmp_path, "--skip-env-check", "--no-audit"], capture_output=True)
os.remove(tmp_path)
sys.exit(res.returncode)
' >/dev/null 2>&1
if [ $? -eq 0 ]; then
    echo "✅ PASS (正确放行)"
else
    echo "❌ FAIL (注释代码误报拦截)"
    FAILED=$((FAILED + 1))
fi

echo -n "测试 64 [日志放行: log.error/throw new 中的 for update 字符串不误判为 SQL 锁]: "
python3 -c '
import tempfile, subprocess, os, sys
with tempfile.NamedTemporaryFile("w", suffix=".java", delete=False) as fp:
    fp.write("""
public class LogTest {
    public void test() {
        log.error("failed for update user profile: {}", err);
        throw new RuntimeException("failed for update order status");
    }
}
""")
    tmp_path = fp.name
res = subprocess.run(["'"$GUARD"'", "--file", tmp_path, "--skip-env-check", "--no-audit"], capture_output=True)
os.remove(tmp_path)
sys.exit(res.returncode)
' >/dev/null 2>&1
if [ $? -eq 0 ]; then
    echo "✅ PASS (正确放行)"
else
    echo "❌ FAIL (日志字符串误判为 SQL 锁)"
    FAILED=$((FAILED + 1))
fi

echo -n "测试 65 [性能防死锁: @Value 结合大量注解毫秒级极速解析，无 ReDoS 回溯挂起]: "
python3 -c '
import tempfile, subprocess, os, time, sys
with tempfile.NamedTemporaryFile("w", suffix=".java", delete=False) as fp:
    fp.write("@Value(\"${app.timeout:5000}\") " + " ".join([f"@Deprecated @NonNull @Valid @Qualifier(\"q{i}\")" for i in range(15)]) + " private final String configField;\n")
    tmp_path = fp.name
t0 = time.time()
res = subprocess.run(["'"$GUARD"'", "--file", tmp_path, "--skip-env-check", "--no-audit"], capture_output=True)
t1 = time.time()
os.remove(tmp_path)
sys.exit(0 if (t1 - t0 < 1.0 and res.returncode == 0) else 1)
' >/dev/null 2>&1
if [ $? -eq 0 ]; then
    echo "✅ PASS (0.05s 极速放行，无挂起)"
else
    echo "❌ FAIL (发生回溯延迟或误报)"
    FAILED=$((FAILED + 1))
fi

echo -n "测试 66 [Apollo 规范: @Configuration @Bean 方法参数 @Value 注入正确放行]: "
python3 -c '
import tempfile, subprocess, os, sys
with tempfile.NamedTemporaryFile("w", suffix=".java", delete=False) as fp:
    fp.write("""
@Configuration
public class MyConfig {
    @Bean
    public DataSource dataSource(@Value("${db.url}") String url) {
        return new DataSource(url);
    }
}
""")
    tmp_path = fp.name
res = subprocess.run(["'"$GUARD"'", "--file", tmp_path, "--skip-env-check", "--no-audit"], capture_output=True)
os.remove(tmp_path)
sys.exit(res.returncode)
' >/dev/null 2>&1
if [ $? -eq 0 ]; then
    echo "✅ PASS (正确放行)"
else
    echo "❌ FAIL (@Bean 方法参数 @Value 误报拦截)"
    FAILED=$((FAILED + 1))
fi

echo -n "测试 67 [MyBatis XML: <sql> 宏标签占位符放行，raw \${et.name} 动态注入拦截]: "
python3 -c '
import tempfile, subprocess, os, sys
with tempfile.NamedTemporaryFile("w", suffix=".xml", delete=False) as fp1:
    fp1.write("""<mapper namespace=\"test\"><sql id=\"cols\">id, ${col}</sql></mapper>""")
    tmp1 = fp1.name
r1 = subprocess.run(["'"$GUARD"'", "--file", tmp1, "--skip-env-check", "--no-audit"], capture_output=True)
os.remove(tmp1)

with tempfile.NamedTemporaryFile("w", suffix=".xml", delete=False) as fp2:
    fp2.write("""<mapper namespace=\"test\"><update id=\"u\">UPDATE user SET name = ${et.name}</update></mapper>""")
    tmp2 = fp2.name
r2 = subprocess.run(["'"$GUARD"'", "--file", tmp2, "--skip-env-check", "--no-audit"], capture_output=True)
os.remove(tmp2)

sys.exit(0 if (r1.returncode == 0 and r2.returncode != 0) else 1)
' >/dev/null 2>&1
if [ $? -eq 0 ]; then
    echo "✅ PASS (<sql> 放行且精准拦截 \${et.name})"
else
    echo "❌ FAIL (MyBatis 专检精度异常)"
    FAILED=$((FAILED + 1))
fi

echo -n "测试 68 [Spring 5.2+: @DynamicPropertySource 无前导字符精准拦截]: "
python3 -c '
import tempfile, subprocess, os, sys
with tempfile.NamedTemporaryFile("w", suffix=".java", delete=False) as fp:
    fp.write("""
public class DynTest {
    @DynamicPropertySource
    static void props() {}
}
""")
    tmp_path = fp.name
res = subprocess.run(["'"$GUARD"'", "--file", tmp_path, "--skip-env-check", "--no-audit"], capture_output=True)
os.remove(tmp_path)
sys.exit(0 if res.returncode != 0 else 1)
' >/dev/null 2>&1
if [ $? -eq 0 ]; then
    echo "✅ PASS (成功拦截)"
else
    echo "❌ FAIL (@DynamicPropertySource 发生漏检)"
    FAILED=$((FAILED + 1))
fi

echo -n "测试 69 [Redis PubSub: RocketMQ ons-client MessageListener 包含 cache 不误报]: "
python3 -c '
import tempfile, subprocess, os, sys
with tempfile.NamedTemporaryFile("w", suffix=".java", delete=False) as fp:
    fp.write("""
import com.aliyun.openservices.ons.api.MessageListener;
import com.aliyun.openservices.ons.api.Action;
import com.aliyun.openservices.ons.api.ConsumeContext;
import com.aliyun.openservices.ons.api.Message;

public class OrderConsumer implements MessageListener {
    private CacheService cacheService;
    public Action consume(Message message, ConsumeContext context) {
        cacheService.update(message);
        return Action.CommitMessage;
    }
}
""")
    tmp_path = fp.name
res = subprocess.run(["'"$GUARD"'", "--file", tmp_path, "--skip-env-check", "--no-audit"], capture_output=True, text=True)
os.remove(tmp_path)
sys.exit(0 if ("LEGACY-019" not in res.stdout and "LEGACY-019" not in res.stderr) else 1)
' >/dev/null 2>&1
if [ $? -eq 0 ]; then
    echo "✅ PASS (正确放行 RocketMQ 消费者)"
else
    echo "❌ FAIL (误报 RocketMQ 消费者为 Redis PubSub)"
    FAILED=$((FAILED + 1))
fi

echo -n "测试 70 [Redis TTL: 带嵌套括号参数的 opsForValue().set(k, v) 成功告警]: "
python3 -c '
import tempfile, subprocess, os, sys
with tempfile.NamedTemporaryFile("w", suffix=".java", delete=False) as fp:
    fp.write("""
public class RedisTest {
    public void test() {
        redisTemplate.opsForValue().set(RedisKeys.of(a), JSON.toJSONString(v));
    }
}
""")
    tmp_path = fp.name
res = subprocess.run(["'"$GUARD"'", "--file", tmp_path, "--skip-env-check", "--no-audit"], capture_output=True, text=True)
os.remove(tmp_path)
sys.exit(0 if ("LEGACY-016-REDIS-TTL" in res.stdout or "LEGACY-016-REDIS-TTL" in res.stderr) else 1)
' >/dev/null 2>&1
if [ $? -eq 0 ]; then
    echo "✅ PASS (成功识别并告警)"
else
    echo "❌ FAIL (嵌套括号 opsForValue().set 漏报)"
    FAILED=$((FAILED + 1))
fi

echo -n "测试 71 [Java 9+ API: Optional.isEmpty / List.copyOf / Files.readString 精准拦截]: "
python3 -c '
import tempfile, subprocess, os, sys
with tempfile.NamedTemporaryFile("w", suffix=".java", delete=False) as fp:
    fp.write("""
public class ModernJavaTest {
    public void test() {
        Optional<String> opt = Optional.of("a");
        if (opt.isEmpty()) {}
        List<String> list = List.copyOf(orig);
        String s = Files.readString(path);
    }
}
""")
    tmp_path = fp.name
res = subprocess.run(["'"$GUARD"'", "--file", tmp_path, "--skip-env-check", "--no-audit"], capture_output=True)
os.remove(tmp_path)
sys.exit(0 if res.returncode != 0 else 1)
' >/dev/null 2>&1
if [ $? -eq 0 ]; then
    echo "✅ PASS (成功拦截现代 Java 9+ API)"
else
    echo "❌ FAIL (现代 Java API 漏报)"
    FAILED=$((FAILED + 1))
fi

echo -n "测试 72 [合并冲突解决: MERGE_HEAD 存在时自动排除被合并分支未修改的红线代码]: "
python3 -c '
import tempfile, subprocess, os, sys
with tempfile.TemporaryDirectory() as td:
    subprocess.run(["git", "init"], cwd=td, check=True, capture_output=True)
    subprocess.run(["git", "config", "user.name", "test"], cwd=td, check=True)
    subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=td, check=True)
    
    with open(os.path.join(td, "common.txt"), "w") as fp: fp.write("base\n")
    subprocess.run(["git", "add", "."], cwd=td, check=True)
    subprocess.run(["git", "commit", "-m", "base", "--no-verify"], cwd=td, check=True, capture_output=True)
    
    subprocess.run(["git", "checkout", "-b", "colleague"], cwd=td, check=True, capture_output=True)
    with open(os.path.join(td, "ColleagueBad.java"), "w") as fp: fp.write("public class ColleagueBad { String s = \"FOR UPDATE\"; }\n")
    with open(os.path.join(td, "conflict.txt"), "w") as fp: fp.write("colleague version\n")
    subprocess.run(["git", "add", "."], cwd=td, check=True)
    subprocess.run(["git", "commit", "-m", "colleague commit", "--no-verify"], cwd=td, check=True, capture_output=True)
    
    subprocess.run(["git", "checkout", "master"], cwd=td, check=True, capture_output=True)
    with open(os.path.join(td, "my.txt"), "w") as fp: fp.write("my clean work\n")
    with open(os.path.join(td, "conflict.txt"), "w") as fp: fp.write("my version\n")
    subprocess.run(["git", "add", "."], cwd=td, check=True)
    subprocess.run(["git", "commit", "-m", "my commit", "--no-verify"], cwd=td, check=True, capture_output=True)
    
    subprocess.run(["git", "merge", "colleague"], cwd=td, capture_output=True)
    with open(os.path.join(td, "conflict.txt"), "w") as fp: fp.write("resolved\n")
    subprocess.run(["git", "add", "conflict.txt"], cwd=td, check=True)
    
    guard = os.path.abspath("'"$GUARD"'")
    res = subprocess.run([guard, "--staged", "--skip-env-check", "--no-audit"], cwd=td, capture_output=True)
    sys.exit(res.returncode)
' >/dev/null 2>&1
if [ $? -eq 0 ]; then
    echo "✅ PASS (被合并分支未修改文件正确放行，未被误伤)"
else
    echo "❌ FAIL (合并冲突时错误阻断被合并分支历史代码)"
    FAILED=$((FAILED + 1))
fi

echo -n "测试 73 [红线防逃逸: 缺乏具体合规理由的 bare // guard:ignore 被安全拒绝]: "
python3 -c '
import tempfile, subprocess, os, sys
with tempfile.NamedTemporaryFile("w", suffix=".java", delete=False) as fp:
    fp.write("""
public class BareIgnoreTest {
    // guard:ignore LESSON-003-009-LOCK-BAN
    String sql = "SELECT * FROM t FOR UPDATE";
}
""")
    tmp_path = fp.name
res = subprocess.run(["'"$GUARD"'", "--file", tmp_path, "--skip-env-check", "--no-audit"], capture_output=True)
os.remove(tmp_path)
sys.exit(0 if res.returncode != 0 else 1)
' >/dev/null 2>&1
if [ $? -eq 0 ]; then
    echo "✅ PASS (成功阻断无理由抑制)"
else
    echo "❌ FAIL (无理由抑制逃逸成功)"
    FAILED=$((FAILED + 1))
fi

echo -n "测试 74 [红线防逃逸: .guardignore 中的通配符 '*' 被安全作废，防范全量绕过]: "
python3 -c '
import tempfile, subprocess, os, sys
with tempfile.TemporaryDirectory() as td:
    subprocess.run(["git", "init"], cwd=td, check=True, capture_output=True)
    subprocess.run(["git", "config", "user.name", "test"], cwd=td, check=True)
    subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=td, check=True)
    with open(os.path.join(td, ".guardignore"), "w") as fp:
        fp.write("*\n")
    subprocess.run(["git", "add", ".guardignore"], cwd=td, check=True)
    subprocess.run(["git", "commit", "-m", "add ignore", "--no-verify"], cwd=td, check=True, capture_output=True)
    bad_f = os.path.join(td, "Bad.java")
    with open(bad_f, "w") as fp:
        fp.write("public class Bad { String s = \"FOR UPDATE\"; }\n")
    subprocess.run(["git", "add", "Bad.java"], cwd=td, check=True)
    guard = os.path.abspath("'"$GUARD"'")
    res = subprocess.run([guard, "--staged", "--skip-env-check", "--no-audit"], cwd=td, capture_output=True)
    sys.exit(0 if res.returncode != 0 else 1)
' >/dev/null 2>&1
if [ $? -eq 0 ]; then
    echo "✅ PASS (成功作废通配符并拦截违规代码)"
else
    echo "❌ FAIL (通配符 * 导致守门员全量失效)"
    FAILED=$((FAILED + 1))
fi

echo -n "测试 75 [Worktrees 垫片: 关联 worktree 链式调用 common-dir hooks 正常执行]: "
python3 -c '
import tempfile, subprocess, os, sys
hook_dir = "'"$HOOK_DIR"'"
with tempfile.TemporaryDirectory() as td:
    subprocess.run(["git", "init", "mainrepo"], cwd=td, check=True, capture_output=True)
    repo = os.path.join(td, "mainrepo")
    subprocess.run(["git", "config", "user.name", "test"], cwd=repo, check=True)
    subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=repo, check=True)
    subprocess.run(["git", "config", "core.hooksPath", hook_dir], cwd=repo, check=True)
    
    local_hook = os.path.join(repo, ".git", "hooks", "commit-msg")
    with open(local_hook, "w") as fp:
        fp.write("#!/usr/bin/env bash\nif ! grep -q \"TICKET-\" \"$1\"; then echo \"reject-no-ticket\" >&2; exit 1; fi\n")
    os.chmod(local_hook, 0o755)
    
    with open(os.path.join(repo, "f.txt"), "w") as fp: fp.write("init")
    subprocess.run(["git", "add", "."], cwd=repo, check=True)
    subprocess.run(["git", "commit", "-m", "TICKET-1 init", "--no-verify"], cwd=repo, check=True, capture_output=True)
    
    wt = os.path.join(td, "worktree1")
    subprocess.run(["git", "worktree", "add", wt], cwd=repo, check=True, capture_output=True)
    subprocess.run(["git", "config", "core.hooksPath", hook_dir], cwd=wt, check=True)
    
    with open(os.path.join(wt, "wt.txt"), "w") as fp: fp.write("wt")
    subprocess.run(["git", "add", "wt.txt"], cwd=wt, check=True)
    res = subprocess.run(["git", "commit", "-m", "bad-msg"], cwd=wt, capture_output=True, text=True)
    sys.exit(0 if (res.returncode != 0 and "reject-no-ticket" in res.stderr) else 1)
' >/dev/null 2>&1
if [ $? -eq 0 ]; then
    echo "✅ PASS (worktree 正常穿透执行 common-dir hooks)"
else
    echo "❌ FAIL (worktree hooks 被全局 hooksPath 遮蔽)"
    FAILED=$((FAILED + 1))
fi

echo -n "测试 76 [格式化垫片: 仓库前置 hook 格式化重暂存文件后 write-tree 标记正常匹配放行]: "
python3 -c '
import tempfile, subprocess, os, sys
hook_dir = "'"$HOOK_DIR"'"
with tempfile.TemporaryDirectory() as td:
    subprocess.run(["git", "init"], cwd=td, check=True, capture_output=True)
    subprocess.run(["git", "config", "user.name", "test"], cwd=td, check=True)
    subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=td, check=True)
    subprocess.run(["git", "config", "core.hooksPath", hook_dir], cwd=td, check=True)
    
    local_hook = os.path.join(td, ".git", "hooks", "pre-commit")
    with open(local_hook, "w") as fp:
        fp.write("#!/usr/bin/env bash\necho \"formatted\" >> f.txt\ngit add f.txt\nexit 0\n")
    os.chmod(local_hook, 0o755)
    
    with open(os.path.join(td, "f.txt"), "w") as fp: fp.write("initial\n")
    subprocess.run(["git", "add", "f.txt"], cwd=td, check=True)
    
    res = subprocess.run(["git", "commit", "-m", "commit with formatter"], cwd=td, capture_output=True, text=True)
    output = res.stdout + res.stderr
    sys.exit(0 if "补偿审计告警" not in output else 1)
' >/dev/null 2>&1
if [ $? -eq 0 ]; then
    echo "✅ PASS (格式化钩子重暂存后正常放行，无假绕过告警)"
else
    echo "❌ FAIL (格式化钩子引发假 --no-verify 绕过告警)"
    FAILED=$((FAILED + 1))
fi

echo -n "测试 77 [环境自检: ai-guard doctor 正常执行且返回码为 0]: "
"$GUARD" doctor >/dev/null 2>&1
ret_77=$?
if [ $ret_77 -eq 0 ]; then
    echo "✅ PASS (doctor 自检全部通过)"
else
    echo "❌ FAIL (doctor 返回异常码: $ret_77)"
    FAILED=$((FAILED + 1))
fi

echo -n "测试 78 [发布合并: 远端源分支历史违规不阻断当前 release merge]: "
python3 -c '
import os
import subprocess
import tempfile

hook_dir = "'"$HOOK_DIR"'"

def run(args, cwd, check=True):
    return subprocess.run(args, cwd=cwd, check=check, capture_output=True, text=True)

with tempfile.TemporaryDirectory() as td:
    bare = os.path.join(td, "origin.git")
    repo = os.path.join(td, "repo")
    run(["git", "init", "--bare", bare], td)
    run(["git", "init", repo], td)
    run(["git", "config", "user.name", "test"], repo)
    run(["git", "config", "user.email", "test@example.com"], repo)
    run(["git", "remote", "add", "origin", bare], repo)

    with open(os.path.join(repo, "base.txt"), "w") as fp:
        fp.write("base\\n")
    run(["git", "add", "base.txt"], repo)
    run(["git", "commit", "-m", "base", "--no-verify"], repo)
    run(["git", "push", "--no-verify", "origin", "HEAD:refs/heads/master"], repo)

    run(["git", "switch", "-c", "source"], repo)
    with open(os.path.join(repo, "HistoricBad.java"), "w") as fp:
        fp.write("public class HistoricBad { String s = \\\"FOR UPDATE\\\"; }\\n")
    run(["git", "add", "HistoricBad.java"], repo)
    run(["git", "commit", "-m", "source historical violation", "--no-verify"], repo)
    run(["git", "push", "--no-verify", "origin", "HEAD:refs/heads/source"], repo)

    run(["git", "switch", "-c", "release", "master"], repo)
    with open(os.path.join(repo, "HistoricBad.java"), "w") as fp:
        fp.write("public class HistoricBad { String s = \\\"FOR UPDATE\\\"; }\\n")
    with open(os.path.join(repo, "release.txt"), "w") as fp:
        fp.write("release\\n")
    run(["git", "add", "HistoricBad.java", "release.txt"], repo)
    run(["git", "commit", "-m", "release change", "--no-verify"], repo)
    run(["git", "push", "--no-verify", "origin", "HEAD:refs/heads/release"], repo)

    run(["git", "merge", "--no-commit", "source"], repo)
    run(["git", "commit", "-m", "merge source into release", "--no-verify"], repo)

    local_sha = run(["git", "rev-parse", "HEAD"], repo).stdout.strip()
    remote_sha = run(["git", "rev-parse", "refs/remotes/origin/release"], repo).stdout.strip()
    hook = os.path.join(hook_dir, "pre-push")
    payload = f"refs/heads/release {local_sha} refs/heads/release {remote_sha}\\n"
    result = subprocess.run([hook, "origin", bare], cwd=repo, input=payload,
                            capture_output=True, text=True)
    if result.returncode != 0:
        raise SystemExit(1)
'
if [ $? -eq 0 ]; then
    echo "✅ PASS (源分支旧违规不再阻断 release merge)"
else
    echo "❌ FAIL (release merge 仍被源分支历史误报阻断)"
    FAILED=$((FAILED + 1))
fi

echo "=================================================="
# ==============================================================================
# 79-96: v3.0 分包隔离、AI 代码腐化治理、编辑期 Hook、验证凭证联动与体检测试
# ==============================================================================

echo -n "测试 79 [分包隔离: --packs common 仅查公共规则，--packs team 仅查团队规则]: "
python3 -c '
import tempfile, subprocess, os, sys
guard = "'"$GUARD"'"
with tempfile.NamedTemporaryFile("w", suffix=".java", delete=False) as fp:
    fp.write("public class PackSplit {\n    public void f() {\n        var x = 1;\n        String sql = \"SELECT id FROM t FOR UPDATE\";\n    }\n}\n")
    tmp_path = fp.name
try:
    r_common = subprocess.run([guard, "--packs", "common", "--file", tmp_path, "--skip-env-check", "--no-audit", "--format", "json"], capture_output=True, text=True)
    r_team = subprocess.run([guard, "--packs", "team", "--file", tmp_path, "--skip-env-check", "--no-audit", "--format", "json"], capture_output=True, text=True)
    import json
    c_rules = {v["rule_id"] for v in json.loads(r_common.stdout)["violations"]}
    t_rules = {v["rule_id"] for v in json.loads(r_team.stdout)["violations"]}
    assert "LEGACY-001-SYNTAX" in c_rules and "LESSON-003-009-LOCK-BAN" not in c_rules
    assert "LESSON-003-009-LOCK-BAN" in t_rules and "LEGACY-001-SYNTAX" not in t_rules
finally:
    os.remove(tmp_path)
' >/dev/null 2>&1
if [ $? -eq 0 ]; then
    echo "✅ PASS (--packs common / team 严格隔离)"
else
    echo "❌ FAIL (--packs 隔离校验异常)"
    FAILED=$((FAILED + 1))
fi

echo -n "测试 80 [分包列表: ai-guard --list-packs --format json 返回 core/java/team 三层分包]: "
python3 -c '
import subprocess, json
res = subprocess.run(["'"$GUARD"'", "--list-packs", "--format", "json"], capture_output=True, text=True, check=True)
data = json.loads(res.stdout)
packs = {p["name"]: p for p in data["packs"]}
assert packs["core"]["scope"] == "core"
assert packs["java"]["scope"] == "language"
assert packs["team"]["scope"] == "team"
assert "AI-HYGIENE-001-TRIVIAL-TEST" in packs["core"]["rule_ids"]
assert "SECURITY-001-HARDCODED-SECRET" in packs["core"]["rule_ids"]
assert "LEGACY-001-SYNTAX" in packs["java"]["rule_ids"]
assert "SECURITY-002-UNSAFE-DESERIALIZATION" in packs["java"]["rule_ids"]
assert "LEGACY-013-ROCKETMQ-CLIENT-MIX" in packs["team"]["rule_ids"]
' >/dev/null 2>&1
if [ $? -eq 0 ]; then
    echo "✅ PASS (分包元数据与规则归属准确)"
else
    echo "❌ FAIL (--list-packs 输出异常)"
    FAILED=$((FAILED + 1))
fi

check_warn "测试 81 [AI质量: 无断言与恒等断言单测告警 AI-HYGIENE-001-TRIVIAL-TEST]" "$DIR/fixtures/BadTrivialTest.java" "AI-HYGIENE-001-TRIVIAL-TEST"
check_test "测试 82 [AI质量: 真实断言、expected 异常测试与带工单原因 @Ignore 放行]" "$DIR/fixtures/GoodUnitTest.java" 0
check_warn "测试 83 [AI质量: 裸 @Ignore/Assume/注释 @Test 防假绿告警 AI-HYGIENE-005-PROTECT-TESTS]" "$DIR/fixtures/BadDisabledTest.java" "AI-HYGIENE-005-PROTECT-TESTS"
check_warn "测试 84 [AI质量: 空 catch 与冗余 fallback 堆积告警 AI-HYGIENE-002-REDUNDANT-FALLBACK]" "$DIR/fixtures/BadRedundantFallback.java" "AI-HYGIENE-002-REDUNDANT-FALLBACK"
check_warn "测试 85 [AI质量: 硬编码内网 IP 与环境 URL 告警 AI-HYGIENE-003-HARDCODE-ENV]" "$DIR/fixtures/BadHardcodeEnv.java" "AI-HYGIENE-003-HARDCODE-ENV"

echo -n "测试 86 [AI质量: pom.xml 新增依赖在 --strict 下仍为非阻断提醒 AI-HYGIENE-004-NEW-DEPENDENCY]: "
python3 -c '
import tempfile, subprocess, os, shutil
with tempfile.TemporaryDirectory() as td:
    pom = os.path.join(td, "pom.xml")
    shutil.copy("'"$DIR"'/fixtures/BadNewDependencyPom.xml", pom)
    res = subprocess.run(["'"$GUARD"'", "--file", pom, "--strict", "--skip-env-check", "--no-audit"], capture_output=True, text=True)
    assert res.returncode == 0 and "AI-HYGIENE-004-NEW-DEPENDENCY" in (res.stdout + res.stderr)
' >/dev/null 2>&1
if [ $? -eq 0 ]; then
    echo "✅ PASS (仅提醒不阻断)"
else
    echo "❌ FAIL (pom.xml 新增依赖提醒或退出码异常)"
    FAILED=$((FAILED + 1))
fi

echo -n "测试 87 [AI质量: GPL-3.0 协议在 --strict 下阻断 AI-HYGIENE-004-COPYLEFT-LICENSE]: "
python3 -c '
import tempfile, subprocess, os, shutil
with tempfile.TemporaryDirectory() as td:
    pom = os.path.join(td, "pom.xml")
    shutil.copy("'"$DIR"'/fixtures/BadGplDependencyPom.xml", pom)
    res = subprocess.run(["'"$GUARD"'", "--file", pom, "--strict", "--skip-env-check", "--no-audit"], capture_output=True, text=True)
    assert res.returncode != 0 and "AI-HYGIENE-004-COPYLEFT-LICENSE" in (res.stdout + res.stderr)
' >/dev/null 2>&1
if [ $? -eq 0 ]; then
    echo "✅ PASS (成功拦截 GPL-3.0 协议)"
else
    echo "❌ FAIL (GPL-3.0 协议应拦截但漏报)"
    FAILED=$((FAILED + 1))
fi

AGENT_HOOK="$DIR/../bin/guard-agent-hook"
echo -n "测试 88 [编辑期护栏: PreToolUse 拦截 --no-verify / SKIP_GUARD=1 / 全量 mvn test]: "
python3 -c '
import subprocess, json
hook = "'"$AGENT_HOOK"'"
bad_cmds = [
    "SKIP_GUARD=1 git commit -m test",
    "git commit --no-verify -m test",
    "nano build " + "-u",
    "mvn clean test",
]
for cmd in bad_cmds:
    payload = json.dumps({"tool_name": "Bash", "tool_input": {"command": cmd}})
    res = subprocess.run([hook, "--event", "pre-tool-use"], input=payload, text=True, capture_output=True)
    assert res.returncode == 2, f"Expected exit 2 for {cmd}, got {res.returncode}"
' >/dev/null 2>&1
if [ $? -eq 0 ]; then
    echo "✅ PASS (高危与全量重测命令全部拦截)"
else
    echo "❌ FAIL (PreToolUse 存在漏拦截)"
    FAILED=$((FAILED + 1))
fi

echo -n "测试 89 [编辑期护栏: PreToolUse 放行 agent-verify --changed-tests 与局部 mvn test -pl]: "
python3 -c '
import subprocess, json
hook = "'"$AGENT_HOOK"'"
good_cmds = [
    "agent-verify --changed-tests",
    "mvn test -pl domain -Dtest=OrderServiceTest",
    "ALLOW_FULL_MVN=1 mvn test",
    "git commit -m \"feat: mention -n in message\"",
]
for cmd in good_cmds:
    payload = json.dumps({"tool_name": "Bash", "tool_input": {"command": cmd}})
    res = subprocess.run([hook, "--event", "pre-tool-use"], input=payload, text=True, capture_output=True)
    assert res.returncode == 0, f"Expected exit 0 for {cmd}, got {res.returncode}: {res.stderr}"
' >/dev/null 2>&1
if [ $? -eq 0 ]; then
    echo "✅ PASS (合规局部测试与正常命令放行)"
else
    echo "❌ FAIL (PreToolUse 存在误杀)"
    FAILED=$((FAILED + 1))
fi

echo -n "测试 90 [编辑期护栏: PreToolUse 拦截向 .guardignore 写入通配符 *]: "
python3 -c '
import subprocess, json
hook = "'"$AGENT_HOOK"'"
payload = json.dumps({"tool_name": "Write", "tool_input": {"file_path": "/tmp/.guardignore", "content": "*\n"}})
res = subprocess.run([hook, "--event", "pre-tool-use"], input=payload, text=True, capture_output=True)
assert res.returncode == 2
' >/dev/null 2>&1
if [ $? -eq 0 ]; then
    echo "✅ PASS (成功拦截通配 .guardignore 篡改)"
else
    echo "❌ FAIL (未能拦截 .guardignore 通配篡改)"
    FAILED=$((FAILED + 1))
fi

echo -n "测试 91 [编辑期护栏: PostToolUse 实时扫描单文件 ERROR 拦截 / 合规放行]: "
python3 -c '
import subprocess, json
hook = "'"$AGENT_HOOK"'"
p_bad = json.dumps({"tool_name": "Write", "tool_input": {"file_path": "'"$DIR"'/fixtures/BadForUpdate.java"}})
r_bad = subprocess.run([hook, "--event", "post-tool-use"], input=p_bad, text=True, capture_output=True)
assert r_bad.returncode == 2
p_good = json.dumps({"tool_name": "Write", "tool_input": {"file_path": "'"$DIR"'/fixtures/GoodJava8.java"}})
r_good = subprocess.run([hook, "--event", "post-tool-use"], input=p_good, text=True, capture_output=True)
assert r_good.returncode == 0
' >/dev/null 2>&1
if [ $? -eq 0 ]; then
    echo "✅ PASS (PostToolUse 即时拦截与放行正常)"
else
    echo "❌ FAIL (PostToolUse 行为异常)"
    FAILED=$((FAILED + 1))
fi

echo -n "测试 92 [验证门禁: pre-push 联动 agent-verify 凭证在 warn/error/匹配场景下表现]: "
python3 -c '
import json, os, subprocess, tempfile

hook_dir = "'"$HOOK_DIR"'"

def run(args, cwd, check=True, env=None):
    return subprocess.run(args, cwd=cwd, check=check, capture_output=True, text=True, env=env)

with tempfile.TemporaryDirectory() as td:
    bare = os.path.join(td, "origin.git")
    repo = os.path.join(td, "repo")
    run(["git", "init", "--bare", bare], td)
    run(["git", "init", repo], td)
    run(["git", "config", "user.name", "test"], repo)
    run(["git", "config", "user.email", "test@example.com"], repo)
    run(["git", "remote", "add", "origin", bare], repo)

    with open(os.path.join(repo, "pom.xml"), "w") as fp:
        fp.write("<project><modelVersion>4.0.0</modelVersion><groupId>com.x</groupId><artifactId>a</artifactId><version>1</version></project>\n")
    with open(os.path.join(repo, "Hello.java"), "w") as fp:
        fp.write("public class Hello { int a = 1; }\n")
    run(["git", "add", "."], repo)
    run(["git", "commit", "-m", "init", "--no-verify"], repo)

    local_sha = run(["git", "rev-parse", "HEAD"], repo).stdout.strip()
    local_tree = run(["git", "rev-parse", "HEAD^{tree}"], repo).stdout.strip()
    hook = os.path.join(hook_dir, "pre-push")
    payload = f"refs/heads/master {local_sha} refs/heads/master 0000000000000000000000000000000000000000\n"

    # 1. warn 模式无凭证 -> 告警放行
    run(["git", "config", "ai-guard.verifyGate", "warn"], repo)
    r_warn = subprocess.run([hook, "origin", bare], cwd=repo, input=payload, capture_output=True, text=True)
    assert r_warn.returncode == 0 and "pre-push 验证提醒" in r_warn.stderr

    # 2. error 模式无凭证 -> 阻断
    run(["git", "config", "ai-guard.verifyGate", "error"], repo)
    r_err = subprocess.run([hook, "origin", bare], cwd=repo, input=payload, capture_output=True, text=True)
    assert r_err.returncode == 1 and "pre-push 验证门禁阻断" in r_err.stderr

    # 3. 写入匹配 tree 的凭证后 -> error 模式放行
    with open(os.path.join(repo, ".git", ".ai_guard_verified"), "w") as fp:
        json.dump({"tree": local_tree, "head": local_sha, "mode": "changed-tests"}, fp)
    r_ok = subprocess.run([hook, "origin", bare], cwd=repo, input=payload, capture_output=True, text=True)
    assert r_ok.returncode == 0
' >/dev/null 2>&1
if [ $? -eq 0 ]; then
    echo "✅ PASS (pre-push 本地验证凭证门禁联动正常)"
else
    echo "❌ FAIL (pre-push 验证门禁逻辑异常)"
    FAILED=$((FAILED + 1))
fi

HYGIENE_BIN="$DIR/../bin/guard-hygiene"
echo -n "测试 93 [仓库体检: guard-hygiene docs 检出 Markdown 断链与超长文档]: "
python3 -c '
import tempfile, subprocess, os, json
with tempfile.TemporaryDirectory() as td:
    os.makedirs(os.path.join(td, "docs"))
    with open(os.path.join(td, "docs", "DESIGN.md"), "w") as fp:
        fp.write("# Design\nSee [Missing](./nonexistent.md)\n" + "\n".join(f"line {i}" for i in range(320)))
    res = subprocess.run(["'"$HYGIENE_BIN"'", "docs", "--dir", td, "--json"], capture_output=True, text=True, check=True)
    data = json.loads(res.stdout)["results"]["docs"]
    assert len(data["broken_links"]) >= 1
    assert len(data["bloated_docs"]) == 1
' >/dev/null 2>&1
if [ $? -eq 0 ]; then
    echo "✅ PASS (成功检出断链与超长文档)"
else
    echo "❌ FAIL (guard-hygiene docs 检验异常)"
    FAILED=$((FAILED + 1))
fi

echo -n "测试 94 [仓库体检: guard-hygiene tests & dup-utils 检出重复工具类与低价值测试]: "
python3 -c '
import tempfile, subprocess, os, json
with tempfile.TemporaryDirectory() as td:
    p1 = os.path.join(td, "mod-a", "src", "main", "java", "com", "a")
    p2 = os.path.join(td, "mod-b", "src", "main", "java", "com", "b")
    pt = os.path.join(td, "mod-a", "src", "test", "java", "com", "a")
    os.makedirs(p1); os.makedirs(p2); os.makedirs(pt)
    with open(os.path.join(p1, "DateUtil.java"), "w") as fp:
        fp.write("package com.a;\npublic class DateUtil { public static String formatDay(long ts) { return \"\"; } }\n")
    with open(os.path.join(p2, "DateUtil.java"), "w") as fp:
        fp.write("package com.b;\npublic class DateUtil { public static String formatDay(long ts) { return \"\"; } }\n")
    with open(os.path.join(pt, "EmptyTest.java"), "w") as fp:
        fp.write("import org.junit.Test;\npublic class EmptyTest { @Test public void t() { int a = 1; } }\n")

    res = subprocess.run(["'"$HYGIENE_BIN"'", "all", "--dir", td, "--json"], capture_output=True, text=True, check=True)
    r = json.loads(res.stdout)["results"]
    assert len(r["tests"]["trivial_findings"]) == 1
    assert len(r["dup_utils"]["duplicate_classes"]) == 1
    assert len(r["dup_utils"]["duplicate_methods"]) == 1

    idx_res = subprocess.run(["'"$HYGIENE_BIN"'", "dup-utils", "--dir", td, "--emit-infra-index"], capture_output=True, text=True, check=True)
    assert "DateUtil" in idx_res.stdout and "formatDay()" in idx_res.stdout
' >/dev/null 2>&1
if [ $? -eq 0 ]; then
    echo "✅ PASS (测试瘦身、重复 Util 检测与基建索引生成正常)"
else
    echo "❌ FAIL (guard-hygiene tests/dup-utils 异常)"
    FAILED=$((FAILED + 1))
fi

echo -n "测试 95 [踩坑沉淀: guard-audit --record-lesson 连续 2 次触发沉淀提醒并输出聚簇]: "
python3 -c '
import subprocess, json, os, tempfile
with tempfile.TemporaryDirectory() as ad:
    env = dict(os.environ)
    env["AI_GUARD_AUDIT_DIR"] = ad
    audit_bin = "'"$DIR"'/../bin/guard-audit"
    r1 = subprocess.run([audit_bin, "--record-lesson", "APOLLO_PARAM", "方法参数注入@Value", "--scope", "common"], env=env, capture_output=True, text=True, check=True)
    assert "沉淀触发" not in r1.stdout
    r2 = subprocess.run([audit_bin, "--record-lesson", "APOLLO_PARAM", "构造器参数注入@Value", "--scope", "common"], env=env, capture_output=True, text=True, check=True)
    assert "沉淀触发" in r2.stdout
    rep = subprocess.run([audit_bin], env=env, capture_output=True, text=True, check=True)
    assert "APOLLO_PARAM" in rep.stdout and "≥2 次" in rep.stdout
    jrep = subprocess.run([audit_bin, "--json"], env=env, capture_output=True, text=True, check=True)
    clusters = json.loads(jrep.stdout)["repeated_clusters"]
    assert len(clusters["repeated_lessons"]) == 1 and clusters["repeated_lessons"][0]["count"] == 2
' >/dev/null 2>&1
if [ $? -eq 0 ]; then
    echo "✅ PASS (≥2 次重复踩坑聚簇与沉淀触发正常)"
else
    echo "❌ FAIL (guard-audit --record-lesson 异常)"
    FAILED=$((FAILED + 1))
fi

echo -n "测试 96 [分层验证 CLI: agent-verify --help 与非 Maven 目录安全返回 0]: "
"$DIR/../bin/agent-verify" --help >/dev/null 2>&1 && \
(cd /tmp && "$DIR/../bin/agent-verify" --changed-tests --allow-modern-jdk >/dev/null 2>&1)
if [ $? -eq 0 ]; then
    echo "✅ PASS (agent-verify --changed-tests 正常)"
else
    echo "❌ FAIL (agent-verify 运行异常)"
    FAILED=$((FAILED + 1))
fi

echo "=================================================="
# ==============================================================================
# 97-105: v3.1 Antigravity 协议、样式审计、Diff 独立审查、发版门禁与防误报修复测试
# ==============================================================================

echo -n "测试 97 [AI质量拓展: 恒等单测拓展与 TS/JS 硬编码内网IP/URL告警 (跳过 .test.ts)]: "
python3 -c '
import tempfile, subprocess, os, json
guard = "'"$GUARD"'"
with tempfile.TemporaryDirectory() as td:
    tfile = os.path.join(td, "ExtraTautologyTest.java")
    with open(tfile, "w") as fp:
        fp.write("""
import org.junit.Test;
import static org.junit.Assert.*;
public class ExtraTautologyTest {
    @Test public void t1() { int val = 10; assertEquals(val, val); }
    @Test public void t2() { assertEquals(2, 1 + 1); }
    @Test public void t3() { assertNotNull("ok"); }
}
""")
    r1 = subprocess.run([guard, "--file", tfile, "--skip-env-check", "--no-audit", "--format", "json"], capture_output=True, text=True, check=True)
    v1 = json.loads(r1.stdout)["violations"]
    assert len(v1) == 3 and all(v["rule_id"] == "AI-HYGIENE-001-TRIVIAL-TEST" for v in v1), v1

    ts_main = os.path.join(td, "api.ts")
    with open(ts_main, "w") as fp:
        fp.write("export const API = '\''http://192.168.1.25:8080/api'\'';\nexport const EXT = \"https://staging.example.org/v1\";\n")
    r2 = subprocess.run([guard, "--file", ts_main, "--skip-env-check", "--no-audit", "--format", "json"], capture_output=True, text=True, check=True)
    v2 = json.loads(r2.stdout)["violations"]
    assert len(v2) == 2 and all(v["rule_id"] == "AI-HYGIENE-003-HARDCODE-ENV" for v in v2), v2

    ts_test = os.path.join(td, "api.test.ts")
    with open(ts_test, "w") as fp:
        fp.write("export const MOCK = \"http://192.168.1.25:8080/api\";\n")
    r3 = subprocess.run([guard, "--file", ts_test, "--skip-env-check", "--no-audit", "--format", "json"], capture_output=True, text=True, check=True)
    assert len(json.loads(r3.stdout)["violations"]) == 0
' >/dev/null 2>&1
if [ $? -eq 0 ]; then
    echo "✅ PASS (拓展恒等单测与 TS/JS 硬编码识别准确)"
else
    echo "❌ FAIL (AI-HYGIENE-001/003 拓展检测异常)"
    FAILED=$((FAILED + 1))
fi

echo -n "测试 98 [Antigravity Hook: PreToolUse JSON 协议拦截高危/Gradle全量与放行合规命令]: "
python3 -c '
import subprocess, json
hook = "'"$AGENT_HOOK"'"
deny_cmds = [
    "SKIP_GUARD=1 git commit -m x",
    "git commit --no-verify -m x",
    "./gradlew test",
    "mvn verify",
]
for cmd in deny_cmds:
    p = json.dumps({
        "hookEventName": "PreToolUse",
        "cwd": "/tmp",
        "toolCall": {"name": "run_command", "args": {"CommandLine": cmd}},
    })
    r = subprocess.run([hook, "--client", "antigravity", "--event", "pre-tool-use"], input=p, text=True, capture_output=True)
    assert r.returncode == 0
    out = json.loads(r.stdout)
    assert out["decision"] == "deny", f"Expected deny for {cmd}, got {out}"

allow_cmds = [
    "agent-verify --changed-tests",
    "./gradlew test --tests com.example.OrderTest",
    "ALLOW_FULL_TEST=1 ./gradlew test",
]
for cmd in allow_cmds:
    p = json.dumps({
        "hookEventName": "PreToolUse",
        "cwd": "/tmp",
        "toolCall": {"name": "run_command", "args": {"CommandLine": cmd}},
    })
    r = subprocess.run([hook, "--client", "antigravity", "--event", "pre-tool-use"], input=p, text=True, capture_output=True)
    assert r.returncode == 0
    out = json.loads(r.stdout)
    assert out["decision"] == "allow", f"Expected allow for {cmd}, got {out}"

# External cwd cannot edit ai-guard hooks
p_tamper = json.dumps({
    "hookEventName": "PreToolUse",
    "cwd": "/tmp",
    "toolCall": {"name": "write_file", "args": {"Path": "'"$HOOK_DIR"'/pre-commit", "Content": "x"}},
})
rt = subprocess.run([hook, "--client", "antigravity", "--event", "pre-tool-use"], input=p_tamper, text=True, capture_output=True)
assert rt.returncode == 0 and json.loads(rt.stdout)["decision"] == "deny"
' >/dev/null 2>&1
if [ $? -eq 0 ]; then
    echo "✅ PASS (Antigravity PreToolUse JSON 契约正常)"
else
    echo "❌ FAIL (Antigravity PreToolUse 异常)"
    FAILED=$((FAILED + 1))
fi

echo -n "测试 99 [Antigravity Hook: PostToolUse 捕获违规并在 PreInvocation 注入修复提示后自动清理]: "
python3 -c '
import subprocess, json
hook = "'"$AGENT_HOOK"'"
conv_id = "test-conv-99-antigravity"
p_post = json.dumps({
    "hookEventName": "PostToolUse",
    "conversationId": conv_id,
    "cwd": "'"$DIR"'",
    "toolCall": {"name": "write_file", "args": {"Path": "fixtures/BadForUpdate.java"}},
})
r_post = subprocess.run([hook, "--client", "antigravity", "--event", "post-tool-use"], input=p_post, text=True, capture_output=True)
assert r_post.returncode == 0 and json.loads(r_post.stdout) == {}

p_preinv = json.dumps({"hookEventName": "PreInvocation", "conversationId": conv_id})
r_inv1 = subprocess.run([hook, "--client", "antigravity", "--event", "pre-invocation"], input=p_preinv, text=True, capture_output=True)
out1 = json.loads(r_inv1.stdout)
assert r_inv1.returncode == 0 and "injectSteps" in out1
assert "LESSON-003-009-LOCK-BAN" in out1["injectSteps"][0]["systemMessage"]["systemMessage"]

r_inv2 = subprocess.run([hook, "--client", "antigravity", "--event", "pre-invocation"], input=p_preinv, text=True, capture_output=True)
assert r_inv2.returncode == 0 and json.loads(r_inv2.stdout) == {}
' >/dev/null 2>&1
if [ $? -eq 0 ]; then
    echo "✅ PASS (PostToolUse -> PreInvocation 跨步实时纠偏闭环正常)"
else
    echo "❌ FAIL (PostToolUse -> PreInvocation 注入异常)"
    FAILED=$((FAILED + 1))
fi

echo -n "测试 100 [agent-verify 修复: 参数顺序无关 + worktree_tree 凭证先验后提交 + 提交后自动回退扫描]: "
python3 -c '
import json, os, subprocess, tempfile
verify_bin = os.path.abspath("'"$DIR"'/../bin/agent-verify")
hook = os.path.abspath("'"$HOOK_DIR"'/pre-push")

def run(args, cwd, env=None, input_data=None):
    return subprocess.run(args, cwd=cwd, env=env, input=input_data, capture_output=True, text=True, check=True)

with tempfile.TemporaryDirectory() as td:
    fake_bin = os.path.join(td, "fakebin")
    bare = os.path.join(td, "origin.git")
    repo = os.path.join(td, "repo")
    os.makedirs(fake_bin); os.makedirs(os.path.join(repo, "mod-a", "src", "test", "java", "com", "a"))
    mvn_log = os.path.join(td, "mvn.log")
    with open(os.path.join(fake_bin, "mvn"), "w") as fp:
        fp.write("#!/usr/bin/env bash\necho \"$@\" >> \"" + mvn_log + "\"\nexit 0\n")
    os.chmod(os.path.join(fake_bin, "mvn"), 0o755)
    with open(os.path.join(fake_bin, "java"), "w") as fp:
        fp.write("#!/usr/bin/env bash\necho '\''openjdk version \"1.8.0_462\"'\'' >&2\nexit 0\n")
    os.chmod(os.path.join(fake_bin, "java"), 0o755)

    env = dict(os.environ)
    env["PATH"] = fake_bin + ":" + env["PATH"]
    env.pop("JAVA_HOME", None)

    run(["git", "init", "--bare", bare], td)
    run(["git", "init", repo], td)
    run(["git", "config", "user.name", "test"], repo)
    run(["git", "config", "user.email", "test@example.com"], repo)
    run(["git", "config", "ai-guard.verifyGate", "error"], repo)
    run(["git", "remote", "add", "origin", bare], repo)

    with open(os.path.join(repo, "pom.xml"), "w") as fp: fp.write("<project/>\n")
    with open(os.path.join(repo, "mod-a", "pom.xml"), "w") as fp: fp.write("<project/>\n")
    with open(os.path.join(repo, "mod-a", "src", "test", "java", "com", "a", "OrderServiceTest.java"), "w") as fp:
        fp.write("public class OrderServiceTest {}\n")
    run(["git", "add", "."], repo)
    run(["git", "commit", "-m", "init", "--no-verify"], repo)

    # 1. Verify BEFORE commit -> worktree_tree matches subsequent commit tree in pre-push
    os.makedirs(os.path.join(repo, "mod-a", "src", "main", "java", "com", "a"), exist_ok=True)
    with open(os.path.join(repo, "mod-a", "src", "main", "java", "com", "a", "OrderService.java"), "w") as fp:
        fp.write("package com.a; public class OrderService {}\n")
    run([verify_bin, "--allow-modern-jdk", "--changed-tests"], repo, env=env)
    with open(os.path.join(repo, ".git", ".ai_guard_verified")) as fp:
        rec = json.load(fp)
    assert rec.get("worktree_tree") and "OrderServiceTest" in rec.get("test_classes", [])

    run(["git", "add", "."], repo)
    run(["git", "commit", "-m", "add OrderService", "--no-verify"], repo)
    local_sha = run(["git", "rev-parse", "HEAD"], repo).stdout.strip()
    payload = f"refs/heads/master {local_sha} refs/heads/master 0000000000000000000000000000000000000000\n"
    r_push = subprocess.run([hook, "origin", bare], cwd=repo, input=payload, capture_output=True, text=True)
    assert r_push.returncode == 0, r_push.stderr

    # 2. Clean tree after commit -> fallback finds HEAD changes; --allow-modern-jdk --full-verify runs full mvn test -q
    run([verify_bin, "--allow-modern-jdk", "--changed-tests"], repo, env=env)
    run([verify_bin, "--allow-modern-jdk", "--full-verify"], repo, env=env)
    with open(mvn_log) as fp:
        lines = [ln.strip() for ln in fp.read().splitlines() if ln.strip()]
    assert lines[-1] == "test -q", f"Expected full mvn test -q, got {lines[-1]}"
' >/dev/null 2>&1
if [ $? -eq 0 ]; then
    echo "✅ PASS (agent-verify 双树凭证、提交后回退扫描与参数顺序修复正常)"
else
    echo "❌ FAIL (agent-verify 修复项异常)"
    FAILED=$((FAILED + 1))
fi

echo -n "测试 101 [pre-push 门禁: release 纯合并推送免误阻断，master 未验证 .java 仍严格拦截]: "
python3 -c '
import os, subprocess, tempfile
hook = os.path.abspath("'"$HOOK_DIR"'/pre-push")

def run(args, cwd):
    return subprocess.run(args, cwd=cwd, capture_output=True, text=True, check=True)

with tempfile.TemporaryDirectory() as td:
    bare = os.path.join(td, "origin.git")
    repo = os.path.join(td, "repo")
    run(["git", "init", "--bare", bare], td)
    run(["git", "init", repo], td)
    run(["git", "config", "user.name", "test"], repo)
    run(["git", "config", "user.email", "test@example.com"], repo)
    run(["git", "config", "ai-guard.verifyGate", "error"], repo)
    run(["git", "remote", "add", "origin", bare], repo)

    with open(os.path.join(repo, "pom.xml"), "w") as fp: fp.write("<project/>\n")
    with open(os.path.join(repo, "Base.java"), "w") as fp: fp.write("public class Base {}\n")
    run(["git", "add", "."], repo)
    run(["git", "commit", "-m", "base", "--no-verify"], repo)
    run(["git", "push", "--no-verify", "origin", "HEAD:refs/heads/master"], repo)

    run(["git", "checkout", "-b", "feat/x"], repo)
    with open(os.path.join(repo, "Feat.java"), "w") as fp: fp.write("public class Feat {}\n")
    run(["git", "add", "Feat.java"], repo)
    run(["git", "commit", "-m", "feat", "--no-verify"], repo)

    run(["git", "checkout", "-b", "release/r1", "master"], repo)
    run(["git", "push", "--no-verify", "origin", "HEAD:refs/heads/release/r1"], repo)
    run(["git", "merge", "--no-ff", "-m", "merge feat into release", "--no-verify", "feat/x"], repo)

    rel_sha = run(["git", "rev-parse", "HEAD"], repo).stdout.strip()
    rel_remote = run(["git", "rev-parse", "refs/remotes/origin/release/r1"], repo).stdout.strip()
    r_rel = subprocess.run([hook, "origin", bare], cwd=repo, input=f"refs/heads/release/r1 {rel_sha} refs/heads/release/r1 {rel_remote}\n", capture_output=True, text=True)
    assert r_rel.returncode == 0, r_rel.stderr

    # Unverified master push with .java commit must still be blocked
    run(["git", "checkout", "master"], repo)
    with open(os.path.join(repo, "Direct.java"), "w") as fp: fp.write("public class Direct {}\n")
    run(["git", "add", "Direct.java"], repo)
    run(["git", "commit", "-m", "direct", "--no-verify"], repo)
    m_sha = run(["git", "rev-parse", "HEAD"], repo).stdout.strip()
    m_remote = run(["git", "rev-parse", "refs/remotes/origin/master"], repo).stdout.strip()
    r_m = subprocess.run([hook, "origin", bare], cwd=repo, input=f"refs/heads/master {m_sha} refs/heads/master {m_remote}\n", capture_output=True, text=True)
    assert r_m.returncode == 1
' >/dev/null 2>&1
if [ $? -eq 0 ]; then
    echo "✅ PASS (release 纯合并免误杀且普通分支严格阻断)"
else
    echo "❌ FAIL (pre-push release/普通分支策略异常)"
    FAILED=$((FAILED + 1))
fi

echo -n "测试 102 [仓库体检升级: AGENTS.md 超限检测 + UI 样式硬编码 + TS 基建索引 + init-repo]: "
python3 -c '
import tempfile, subprocess, os, json
hygiene = "'"$HYGIENE_BIN"'"
with tempfile.TemporaryDirectory() as td:
    with open(os.path.join(td, "AGENTS.md"), "w") as fp:
        fp.write("# Map\n" + "\n".join(f"- rule {i}" for i in range(130)))
    os.makedirs(os.path.join(td, "src", "utils"))
    os.makedirs(os.path.join(td, "src", "components"))
    with open(os.path.join(td, "src", "utils", "dateHelper.ts"), "w") as fp:
        fp.write("export function formatIsoDate(d: Date) { return d.toISOString(); }\n")
    for idx in range(3):
        with open(os.path.join(td, "src", "components", f"Card{idx}.tsx"), "w") as fp:
            fp.write("export const C = () => <div style={{color: \"#ff5500\"}} />;\n")
    with open(os.path.join(td, "package.json"), "w") as fp:
        fp.write("{\"name\": \"demo\", \"version\": \"1.0.0\"}\n")

    res = subprocess.run([hygiene, "all", "--dir", td, "--json"], capture_output=True, text=True, check=True)
    r = json.loads(res.stdout)["results"]
    assert len(r["docs"]["bloated_maps"]) == 1
    assert any(u["class"] == "dateHelper" and "formatIsoDate" in u["methods"] for u in r["dup_utils"]["util_classes"])
    assert any(c["color"] == "#ff5500" and c["count"] == 3 for c in r["styles"]["repeated_colors"])

    init_out = os.path.join(td, "GENERATED_AGENTS.md")
    subprocess.run([hygiene, "init-repo", "--dir", td, "--out", init_out], capture_output=True, text=True, check=True)
    with open(init_out) as fp:
        gen_lines = fp.read().splitlines()
    assert 15 <= len(gen_lines) <= 90 and any("formatIsoDate" in ln for ln in gen_lines)
' >/dev/null 2>&1
if [ $? -eq 0 ]; then
    echo "✅ PASS (地图超限、UI 样式、TS 基建索引与 init-repo 全部正常)"
else
    echo "❌ FAIL (guard-hygiene 升级功能异常)"
    FAILED=$((FAILED + 1))
fi

REVIEW_BIN="$DIR/../bin/guard-review"
echo -n "测试 103 [Diff 独立审查: 新增方法撞车既有 Util + 文档漂移检测 + Cross-Review/Stop-Loss 包]: "
python3 -c '
import tempfile, subprocess, os, json
review = "'"$REVIEW_BIN"'"

def run(args, cwd):
    return subprocess.run(args, cwd=cwd, capture_output=True, text=True, check=True)

with tempfile.TemporaryDirectory() as td:
    run(["git", "init"], td)
    run(["git", "config", "user.name", "test"], td)
    run(["git", "config", "user.email", "test@example.com"], td)
    pkg = os.path.join(td, "src", "main", "java", "com", "demo")
    os.makedirs(pkg)
    with open(os.path.join(pkg, "TimeUtil.java"), "w") as fp:
        fp.write("package com.demo;\npublic class TimeUtil { public static long parseEpochMs(String s) { return 0L; } }\n")
    with open(os.path.join(pkg, "OldService.java"), "w") as fp:
        fp.write("package com.demo;\npublic class OldService {}\n")
    with open(os.path.join(td, "ARCH.md"), "w") as fp:
        fp.write("See `src/main/java/com/demo/OldService.java`.\n")
    run(["git", "add", "."], td)
    run(["git", "commit", "-m", "init", "--no-verify"], td)

    os.remove(os.path.join(pkg, "OldService.java"))
    with open(os.path.join(pkg, "OrderHelper.java"), "w") as fp:
        fp.write("package com.demo;\npublic class OrderHelper { public static long parseEpochMs(String s) { return 1L; } }\n")
    run(["git", "add", "-A"], td)

    r_diff = subprocess.run([review, "diff", "--dir", td, "--staged", "--json"], capture_output=True, text=True, check=True)
    da = json.loads(r_diff.stdout)
    assert any(d["method"] == "parseEpochMs" for d in da["duplicate_infra_candidates"])
    assert any(s["doc"] == "ARCH.md" for s in da["stale_doc_refs"])

    r_pkt = subprocess.run([review, "packet", "--mode", "bug-triage", "--dir", td, "--issue", "偶发超时"], capture_output=True, text=True, check=True)
    assert "70%" in r_pkt.stdout and "偶发超时" in r_pkt.stdout
    r_plan = subprocess.run([review, "packet", "--mode", "plan", "--dir", td, "--issue", "重构缓存"], capture_output=True, text=True, check=True)
    assert "Cross-Review" in r_plan.stdout
' >/dev/null 2>&1
if [ $? -eq 0 ]; then
    echo "✅ PASS (guard-review diff 撞车/漂移检测与 packet 输出正常)"
else
    echo "❌ FAIL (guard-review 功能异常)"
    FAILED=$((FAILED + 1))
fi

RELEASE_BIN="$DIR/../bin/guard-release"
echo -n "测试 104 [发版硬门禁: 脏工作区/未升版阻断 + 升版验证放行 + 快照与回滚预案]: "
python3 -c '
import tempfile, subprocess, os, json
release = "'"$RELEASE_BIN"'"

def run(args, cwd):
    return subprocess.run(args, cwd=cwd, capture_output=True, text=True, check=True)

with tempfile.TemporaryDirectory() as td:
    run(["git", "init"], td)
    run(["git", "config", "user.name", "test"], td)
    run(["git", "config", "user.email", "test@example.com"], td)
    with open(os.path.join(td, "package.json"), "w") as fp:
        json.dump({"name": "demo", "version": "1.0.0"}, fp)
    with open(os.path.join(td, "CHANGELOG.md"), "w") as fp:
        fp.write("## 1.0.0\n- init\n")
    with open(os.path.join(td, ".ai-guard-release.json"), "w") as fp:
        json.dump({
            "version_files": ["package.json"],
            "changelog_file": "CHANGELOG.md",
            "snapshot_files": ["package.json"],
            "safe_mode_markers": ["SafeMode.java"],
        }, fp)
    with open(os.path.join(td, "SafeMode.java"), "w") as fp:
        fp.write("public class SafeMode { public static boolean fallback = false; }\n")
    run(["git", "add", "."], td)
    run(["git", "commit", "-m", "v1.0.0", "--no-verify"], td)

    run([release, "snapshot", "--dir", td, "--label", "1.0.0"], td)
    r_ok1 = subprocess.run([release, "check", "--dir", td, "--json"], capture_output=True, text=True)
    assert r_ok1.returncode == 0, r_ok1.stdout

    # Dirty tree fails check
    with open(os.path.join(td, "dirty.txt"), "w") as fp: fp.write("dirty\n")
    r_dirty = subprocess.run([release, "check", "--dir", td], capture_output=True, text=True)
    assert r_dirty.returncode != 0
    os.remove(os.path.join(td, "dirty.txt"))

    # Commit change without bumping version -> version_sync fails
    with open(os.path.join(td, "CHANGELOG.md"), "a") as fp: fp.write("- fix\n")
    run(["git", "add", "CHANGELOG.md"], td)
    run(["git", "commit", "-m", "change without bump", "--no-verify"], td)
    r_unbumped = subprocess.run([release, "check", "--dir", td], capture_output=True, text=True)
    assert r_unbumped.returncode != 0

    # Bump version & sync CHANGELOG -> passes + second snapshot -> rollback-plan works
    with open(os.path.join(td, "package.json"), "w") as fp:
        json.dump({"name": "demo", "version": "1.0.1"}, fp)
    with open(os.path.join(td, "CHANGELOG.md"), "a") as fp:
        fp.write("## 1.0.1\n- fix\n")
    run(["git", "add", "."], td)
    run(["git", "commit", "-m", "v1.0.1", "--no-verify"], td)
    r_ok2 = subprocess.run([release, "check", "--dir", td], capture_output=True, text=True)
    assert r_ok2.returncode == 0, r_ok2.stdout
    run([release, "snapshot", "--dir", td, "--label", "1.0.1"], td)
    r_rb = subprocess.run([release, "rollback-plan", "--dir", td, "--json"], capture_output=True, text=True, check=True)
    rb = json.loads(r_rb.stdout)
    assert rb["has_snapshot"] and "package.json" in rb["changed_config_files"]
' >/dev/null 2>&1
if [ $? -eq 0 ]; then
    echo "✅ PASS (guard-release 发版门禁、版本同步与回滚预案正常)"
else
    echo "❌ FAIL (guard-release 功能异常)"
    FAILED=$((FAILED + 1))
fi

echo -n "测试 105 [guard-audit 升级: 剥离 release 噪声免误判过严 + --promote-lesson 生成规则骨架]: "
python3 -c '
import subprocess, json, os, tempfile
audit_bin = "'"$DIR"'/../bin/guard-audit"
with tempfile.TemporaryDirectory() as ad:
    env = dict(os.environ)
    env["AI_GUARD_AUDIT_DIR"] = ad
    with open(os.path.join(ad, "interceptions.jsonl"), "w") as fp:
        fp.write(json.dumps({"timestamp": "2026-11-26 10:00:00", "rule_id": "LEGACY-003-JUNIT5", "pack": "common"}) + "\n")
    with open(os.path.join(ad, "bypasses.jsonl"), "w") as fp:
        for _ in range(5):
            fp.write(json.dumps({
                "timestamp": "2026-11-26 10:01:00",
                "rule_id": "LEGACY-003-JUNIT5",
                "branch": "release/release_prod_20261126",
                "bypass_reason": "GIT_NO_VERIFY",
                "pack": "common",
            }) + "\n")
    rep = subprocess.run([audit_bin], env=env, capture_output=True, text=True, check=True)
    assert "疑似过严" not in rep.stdout
    assert "仅 release 合并带入" in rep.stdout

    subprocess.run([audit_bin, "--record-lesson", "DTO_TIME", "严禁覆盖毫秒时间戳", "--scope", "team"], env=env, check=True, capture_output=True)
    subprocess.run([audit_bin, "--record-lesson", "DTO_TIME", "第二次踩坑", "--scope", "team"], env=env, check=True, capture_output=True)
    prom = subprocess.run([audit_bin, "--promote-lesson", "DTO_TIME"], env=env, capture_output=True, text=True, check=True)
    assert "LESSON-CUSTOM-DTO-TIME" in prom.stdout and "guard_lib/packs/team/" in prom.stdout
' >/dev/null 2>&1
if [ $? -eq 0 ]; then
    echo "✅ PASS (release 噪声已剥离且 --promote-lesson 骨架输出正常)"
else
    echo "❌ FAIL (guard-audit 升级功能异常)"
    FAILED=$((FAILED + 1))
fi

echo "=================================================="
# ==============================================================================
# 106-110: Phase 1 本机治理驾驶舱 (doctor JSON, hook 遥测, 审计聚合, HTTP 安全与 UI 自检)
# ==============================================================================

echo -n "测试 106 [结构化诊断: ai-guard doctor --json 返回完整状态且退出码为 0]: "
python3 -c '
import json, subprocess
res = subprocess.run(["'"$GUARD"'", "doctor", "--json"], capture_output=True, text=True, check=True)
data = json.loads(res.stdout)
assert data["all_ok"] is True
assert data["python"]["status"] == "OK"
assert len(data["agents"]) == 3
assert any(t["name"] == "guard-ui" and t["executable"] for t in data["cli_tools"])
' >/dev/null 2>&1
if [ $? -eq 0 ]; then
    echo "✅ PASS (doctor --json 结构化输出正常)"
else
    echo "❌ FAIL (doctor --json 异常)"
    FAILED=$((FAILED + 1))
fi

echo -n "测试 107 [Agent 遥测: guard-agent-hook 写入 agent_hooks.jsonl 并过滤 fixtures 与保持 stdout 纯净]: "
python3 -c '
import json, os, subprocess, tempfile
hook = "'"$AGENT_HOOK"'"
with tempfile.TemporaryDirectory() as td:
    ad = os.path.join(td, "audit")
    env = dict(os.environ)
    env["AI_GUARD_AUDIT_DIR"] = ad

    # 1. PreToolUse deny writes agent_hooks.jsonl & keeps Antigravity stdout pure JSON
    p_pre = json.dumps({
        "hookEventName": "PreToolUse",
        "cwd": td,
        "toolCall": {"name": "run_command", "args": {"CommandLine": "SKIP_GUARD=1 git commit -m x"}},
    })
    r_pre = subprocess.run([hook, "--client", "antigravity", "--event", "pre-tool-use"], input=p_pre, env=env, text=True, capture_output=True)
    assert r_pre.returncode == 0
    assert json.loads(r_pre.stdout)["decision"] == "deny"

    # 2. PostToolUse on real temp file writes agent_hooks.jsonl
    bad_file = os.path.join(td, "BadLock.java")
    with open(bad_file, "w") as fp:
        fp.write("public class BadLock { String s = \"SELECT * FROM t FOR UPDATE\"; }\n")
    p_post = json.dumps({
        "hookEventName": "PostToolUse",
        "cwd": td,
        "toolCall": {"name": "write_file", "args": {"Path": bad_file}},
    })
    r_post = subprocess.run([hook, "--client", "antigravity", "--event", "post-tool-use"], input=p_post, env=env, text=True, capture_output=True)
    assert r_post.returncode == 0
    assert json.loads(r_post.stdout) == {}

    # 3. PostToolUse on tests/fixtures must NOT pollute agent_hooks.jsonl
    p_fix = json.dumps({
        "hookEventName": "PostToolUse",
        "cwd": "'"$DIR"'",
        "toolCall": {"name": "write_file", "args": {"Path": "fixtures/BadForUpdate.java"}},
    })
    subprocess.run([hook, "--client", "antigravity", "--event", "post-tool-use"], input=p_fix, env=env, text=True, capture_output=True, check=True)

    log_path = os.path.join(ad, "agent_hooks.jsonl")
    assert os.path.isfile(log_path)
    with open(log_path, "r", encoding="utf-8") as fp:
        recs = [json.loads(line) for line in fp if line.strip()]
    assert len(recs) == 2
    assert recs[0]["hook_event"] == "pre-tool-use" and recs[0]["decision"] == "deny"
    assert recs[1]["hook_event"] == "post-tool-use" and "LESSON-003-009-LOCK-BAN" in recs[1]["rule_ids"]
' >/dev/null 2>&1
if [ $? -eq 0 ]; then
    echo "✅ PASS (agent_hooks.jsonl 遥测、fixture 过滤与 JSON 纯净性正常)"
else
    echo "❌ FAIL (agent_hooks 遥测异常)"
    FAILED=$((FAILED + 1))
fi

echo -n "测试 108 [分析引擎与规则库: legacy 无 pack 兜底、release 噪声剥离、冻结红线识别与 LSN 映射]: "
python3 -c '
import json, os, sys, tempfile
sys.path.insert(0, "'"$DIR"'/..")
from guard_lib.core.audit_analytics import analyze_audit
from guard_lib.packs import get_rule_catalog

with tempfile.TemporaryDirectory() as ad:
    # Legacy records without "pack" key
    with open(os.path.join(ad, "interceptions.jsonl"), "w") as fp:
        fp.write(json.dumps({"timestamp": "2026-11-26 10:00:00", "severity": "ERROR", "repo_path": "/tmp/repoA", "branch": "feat/a", "rule_id": "LEGACY-003-JUNIT5"}) + "\n")
    with open(os.path.join(ad, "bypasses.jsonl"), "w") as fp:
        fp.write(json.dumps({"timestamp": "2026-11-26 10:01:00", "severity": "ERROR", "repo_path": "/tmp/repoA", "branch": "feat/a", "rule_id": "LESSON-003-009-LOCK-BAN", "bypass_reason": "INLINE_SUPPRESSION: test"}) + "\n")
        fp.write(json.dumps({"timestamp": "2026-11-26 10:02:00", "severity": "WARN", "repo_path": "/tmp/repoA", "branch": "release/r1", "rule_id": "LEGACY-017-DUBBO-TIMEOUT", "bypass_reason": "GIT_NO_VERIFY"}) + "\n")

    res = analyze_audit(audit_dir=ad)
    matrix = {m["rule_id"]: m for m in res["rule_matrix"]}
    assert matrix["LEGACY-003-JUNIT5"]["pack"] == "java"
    assert matrix["LESSON-003-009-LOCK-BAN"]["status_code"] == "frozen_bypass"
    assert res["summary"]["bypasses_release_noise"] == 1
    assert res["summary"]["bypasses_dev"] == 1

    catalog = {r["id"]: r for r in get_rule_catalog()}
    assert catalog["LESSON-003-009-LOCK-BAN"]["is_unsuppressible"] is True
    assert "LSN-003" in catalog["LESSON-003-009-LOCK-BAN"]["incident_code"]
    assert "LESSON-008-BRANCH-GUARD" in catalog
' >/dev/null 2>&1
if [ $? -eq 0 ]; then
    echo "✅ PASS (分析引擎与规则百科元数据映射准确)"
else
    echo "❌ FAIL (audit_analytics / get_rule_catalog 异常)"
    FAILED=$((FAILED + 1))
fi

echo -n "测试 109 [Web 治理台服务: 鉴权拦截、防路径穿越、Origin 校验与核心读写 API 闭环]: "
python3 -c '
import json, os, subprocess, sys, tempfile, threading, urllib.error, urllib.request
sys.path.insert(0, "'"$DIR"'/..")

with tempfile.TemporaryDirectory() as ad:
    os.environ["AI_GUARD_AUDIT_DIR"] = ad
    from guard_lib.ui_server.server import create_server

    srv, token, port = create_server(port=0, token="test-secret-token")
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    base = f"http://127.0.0.1:{port}"

    def req(path, method="GET", data=None, headers=None):
        hdrs = dict(headers or {})
        body_bytes = None
        if data is not None:
            body_bytes = json.dumps(data).encode("utf-8")
            hdrs["Content-Type"] = "application/json"
        r = urllib.request.Request(base + path, data=body_bytes, headers=hdrs, method=method)
        try:
            with urllib.request.urlopen(r, timeout=5) as resp:
                return resp.status, resp.read().decode("utf-8")
        except urllib.error.HTTPError as e:
            return e.code, e.read().decode("utf-8")

    try:
        # 1. Health exempt, protected API rejects unauth (401)
        st, body = req("/api/health")
        assert st == 200 and json.loads(body)["ok"] is True
        st, _ = req("/api/status")
        assert st == 401

        # 2. Cross-origin POST rejected (403)
        st, _ = req("/api/lessons", method="POST", data={"tag": "X", "summary": "Y", "scope": "team"}, headers={"X-Guard-Token": token, "Origin": "http://evil.example"})
        assert st == 403

        # 3. Path traversal blocked (403/404)
        st, _ = req("/../etc/passwd")
        assert st in (403, 404)

        # 4. Authenticated GET endpoints
        auth_hdr = {"X-Guard-Token": token}
        for ep in ("/api/status", "/api/audit", "/api/audit/events?type=interceptions", "/api/rules"):
            st, b = req(ep, headers=auth_hdr)
            assert st == 200, f"{ep} returned {st}: {b}"

        # 5. POST /api/lessons x2 -> promotion_ready & GET /api/lessons/promote
        st, b1 = req("/api/lessons", method="POST", data={"tag": "UI_TEST_TAG", "summary": "first", "scope": "common"}, headers=auth_hdr)
        assert st == 201 and json.loads(b1)["promotion_ready"] is False
        st, b2 = req("/api/lessons", method="POST", data={"tag": "UI_TEST_TAG", "summary": "second", "scope": "common"}, headers=auth_hdr)
        assert st == 201 and json.loads(b2)["promotion_ready"] is True
        st, bp = req("/api/lessons/promote?tag=UI_TEST_TAG", headers=auth_hdr)
        assert st == 200 and "LESSON-CUSTOM-UI-TEST-TAG" in json.loads(bp)["python_snippet"]

        # 6. Archive requires confirm=true and archives logs cleanly
        st, _ = req("/api/audit/archive", method="POST", data={}, headers=auth_hdr)
        assert st == 400
        st, ba = req("/api/audit/archive", method="POST", data={"confirm": True}, headers=auth_hdr)
        assert st == 200 and json.loads(ba)["count"] >= 1

        # 7. Static index served with CSP
        st, html = req("/")
        assert st == 200 and "AI Guard" in html
    finally:
        srv.shutdown()
        srv.server_close()

# Smoke test CLI binary startup/shutdown
ui_bin = "'"$DIR"'/../bin/guard-ui"
proc = subprocess.Popen([ui_bin, "--port", "0", "--no-open"], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
try:
    line = ""
    for _ in range(20):
        ln = proc.stdout.readline()
        if not ln:
            break
        line += ln
        if "会话令牌" in ln:
            break
    assert "http://127.0.0.1:" in line
finally:
    proc.terminate()
    proc.wait(timeout=5)
' >/dev/null 2>&1
if [ $? -eq 0 ]; then
    echo "✅ PASS (guard-ui 服务鉴权、防穿越与 API 全链路正常)"
else
    echo "❌ FAIL (guard-ui 服务测试异常)"
    FAILED=$((FAILED + 1))
fi

echo -n "测试 110 [以身作则自检: ui/ 通过 guard-hygiene styles 令牌巡检且 ai-guard 零违规]: "
python3 -c '
import json, subprocess
hygiene = "'"$HYGIENE_BIN"'"
guard = "'"$GUARD"'"
ui_dir = "'"$DIR"'/../ui"

r_style = subprocess.run([hygiene, "styles", "--dir", ui_dir, "--json"], capture_output=True, text=True, check=True)
s = json.loads(r_style.stdout)["results"]["styles"]
assert s["total_ui_files"] >= 2
assert len(s["repeated_colors"]) == 0, s["repeated_colors"]
assert len(s["inline_style_files"]) == 0, s["inline_style_files"]

r_scan = subprocess.run([guard, "--dir", ui_dir, "--no-audit", "--format", "json"], capture_output=True, text=True, check=True)
scan_data = json.loads(r_scan.stdout)
assert scan_data["summary"]["total"] == 0, scan_data["violations"]
' >/dev/null 2>&1
if [ $? -eq 0 ]; then
    echo "✅ PASS (ui/ 严格遵循 Design Tokens 且零静态规则违规)"
else
    echo "❌ FAIL (ui/ 自检未通过)"
    FAILED=$((FAILED + 1))
fi

echo "=================================================="
# ==============================================================================
# 111-116: 用户提问离线归集、脱敏、90 天保留与习惯挖掘套件 (guard-prompts)
# ==============================================================================

PROMPTS_BIN="$DIR/../bin/guard-prompts"

echo -n "测试 111 [提问脱敏器: 准确脱敏密钥/JWT/Bearer/URI密码/PEM，放行普通中英文与占位符]: "
python3 -c '
import sys
sys.path.insert(0, "'"$DIR"'/..")
from guard_lib.prompts.redactor import redact_secrets

sample = (
    "帮我看下这个报错 Authorization: Bearer my_secret_token_998877\n"
    "eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxMjM0NTYifQ.signature_part_xyz\n"
    "OPENAI_API_KEY=sk-proj-abcdefghijklmnopqrstuvwxyz123456\n"
    "mysql://admin:RealPass9988@10.0.0.1:3306/app\n"
    "password=\"MyRealSecret123\"\n"
    "VPS 用户名：root 密码：56RvSqgexMySpvtG 密钥: Abc987654\n"
    "-----BEGIN RSA PRIVATE KEY-----\nMIIEowIBAAKCAQEA\n-----END RSA PRIVATE KEY-----\n"
    "正常中文提问: 不要使用 var，请使用 Java 8 语法；密码：怎么改 占位符 api_key=<your_api_key> password=***"
)
redacted, cnt = redact_secrets(sample)
assert cnt >= 8, f"Expected >=8 redactions, got {cnt}"
assert "my_secret_token_998877" not in redacted
assert "signature_part_xyz" not in redacted
assert "abcdefghijklmnopqrstuvwxyz123456" not in redacted
assert "RealPass9988" not in redacted
assert "MyRealSecret123" not in redacted
assert "56RvSqgexMySpvtG" not in redacted
assert "Abc987654" not in redacted
assert "MIIEowIBAAKCAQEA" not in redacted
assert "不要使用 var，请使用 Java 8 语法" in redacted
assert "密码：怎么改" in redacted
assert "<your_api_key>" in redacted
assert "password=***" in redacted
' >/dev/null 2>&1
if [ $? -eq 0 ]; then
    echo "✅ PASS (高置信度密钥脱敏精确且不误伤正常文本)"
else
    echo "❌ FAIL (redactor.py 脱敏测试异常)"
    FAILED=$((FAILED + 1))
fi

echo -n "测试 112 [Antigravity 解析器: 仅抽取 USER_EXPLICIT、解包 USER_REQUEST、绝不采集 AI 回复]: "
python3 -c '
import json, os, subprocess, sys, tempfile
sys.path.insert(0, "'"$DIR"'/..")
from guard_lib.prompts.ingestors import parse_antigravity_transcript

with tempfile.TemporaryDirectory() as td:
    repo = os.path.join(td, "demo-java-repo")
    os.makedirs(os.path.join(repo, ".git"), exist_ok=True)
    agy_brain = os.path.join(td, "agy_brain", "conv-001", ".system_generated", "logs")
    os.makedirs(agy_brain, exist_ok=True)
    tf = os.path.join(agy_brain, "transcript.jsonl")
    target_java = os.path.join(repo, "src", "Demo.java")
    gemini_path = os.path.expanduser("~/.gemini/antigravity/brain/conv-001/notes.md")
    downloads_doc = os.path.expanduser("~/Downloads/spec.md")

    rows = [
        {
            "step_index": 0,
            "source": "USER_EXPLICIT",
            "type": "USER_INPUT",
            "created_at": "2026-11-26T10:00:00Z",
            "content": "<USER_REQUEST>\n帮我优化这个接口\n</USER_REQUEST>\n<ADDITIONAL_METADATA>\nNow: 2026\n</ADDITIONAL_METADATA>",
        },
        {
            "step_index": 1,
            "source": "MODEL",
            "type": "PLANNER_RESPONSE",
            "thinking": "SECRET_AI_THINKING_SHOULD_NOT_BE_STORED",
            "tool_calls": [
                {"name": "read_file", "args": {"Path": json.dumps(gemini_path)}},
                {"name": "read_file", "args": {"Path": json.dumps(downloads_doc)}},
                {"name": "read_file", "args": {"Path": json.dumps(downloads_doc)}},
                {"name": "edit_file", "args": {"Path": json.dumps(target_java)}},
            ],
        },
        {
            "step_index": 2,
            "source": "MODEL",
            "type": "GENERIC",
            "content": "SECRET_AI_ASSISTANT_REPLY_SHOULD_NOT_BE_STORED",
        },
        {
            "step_index": 3,
            "source": "USER_EXPLICIT",
            "type": "USER_INPUT",
            "created_at": "2026-11-26T10:02:00Z",
            "content": "<USER_REQUEST>\n不对，不要直接改代码，先给方案\n</USER_REQUEST>\n<ADDITIONAL_METADATA>\nNow: 2026\n</ADDITIONAL_METADATA>",
        },
    ]
    with open(tf, "w", encoding="utf-8") as fp:
        for r in rows:
            fp.write(json.dumps(r, ensure_ascii=False) + "\n")

    recs = parse_antigravity_transcript(tf)
    assert len(recs) == 2, f"Expected 2 records, got {len(recs)}"
    assert recs[0]["prompt_text"] == "帮我优化这个接口"
    assert recs[1]["prompt_text"] == "不对，不要直接改代码，先给方案"
    assert recs[1]["prev_tools"] == ["read_file", "edit_file"]
    assert recs[1]["is_correction"] is True
    assert os.path.abspath(recs[0]["repo_path"]) == os.path.abspath(repo)
    blob = json.dumps(recs, ensure_ascii=False)
    assert "SECRET_AI_THINKING_SHOULD_NOT_BE_STORED" not in blob
    assert "SECRET_AI_ASSISTANT_REPLY_SHOULD_NOT_BE_STORED" not in blob
    assert "ADDITIONAL_METADATA" not in blob
' >/dev/null 2>&1
if [ $? -eq 0 ]; then
    echo "✅ PASS (Antigravity 用户提问抽取、仓库推断与 AI 隔离正常)"
else
    echo "❌ FAIL (Antigravity 解析器测试异常)"
    FAILED=$((FAILED + 1))
fi

echo -n "测试 113 [Codex 解析器: 过滤子 Agent 与 AGENTS.md 模板，合并 sessions 与 history 且不重复]: "
python3 -c '
import json, os, sys, tempfile
sys.path.insert(0, "'"$DIR"'/..")
from guard_lib.prompts.ingestors import sync_prompts
from guard_lib.prompts.store import load_prompts

with tempfile.TemporaryDirectory() as td:
    codex_root = os.path.join(td, ".codex")
    prompts_dir = os.path.join(td, "prompts_store")
    repo = os.path.join(td, "biz-repo")
    os.makedirs(os.path.join(repo, ".git"), exist_ok=True)
    sess_dir = os.path.join(codex_root, "sessions", "2026", "11", "27")
    arch_dir = os.path.join(codex_root, "archived_sessions")
    os.makedirs(sess_dir, exist_ok=True)
    os.makedirs(arch_dir, exist_ok=True)

    # 1. Normal user session
    s1 = os.path.join(sess_dir, "rollout-main.jsonl")
    s1_rows = [
        {"timestamp": "2026-11-27T01:00:00Z", "type": "session_meta", "payload": {"id": "sess-main-1", "cwd": repo, "thread_source": "user"}},
        {"timestamp": "2026-11-27T01:00:01Z", "type": "response_item", "payload": {"type": "message", "role": "user", "content": [{"type": "input_text", "text": "# AGENTS.md instructions for repo\n..."}, {"type": "input_text", "text": "<environment_context>\n<cwd>/tmp</cwd>\n</environment_context>"}], "internal_chat_message_metadata_passthrough": {"content_item_kinds": ["agents_md.instructions", "environments.environment_context"]}}},
        {"timestamp": "2026-11-27T01:00:02Z", "type": "response_item", "payload": {"type": "message", "role": "user", "content": [{"type": "input_text", "text": "请不要使用 var，保持 Java 8"}], "internal_chat_message_metadata_passthrough": {"content_item_kinds": ["user.text"]}}},
        {"timestamp": "2026-11-27T01:00:03Z", "type": "response_item", "payload": {"type": "function_call", "name": "shell"}},
        {"timestamp": "2026-11-27T01:00:04Z", "type": "response_item", "payload": {"type": "message", "role": "assistant", "content": [{"type": "output_text", "text": "CODEX_AI_REPLY_MUST_NOT_LEAK"}]}},
        {"timestamp": "2026-11-27T01:00:05Z", "type": "response_item", "payload": {"type": "message", "role": "user", "content": [{"type": "input_text", "text": "不对，不要跑全量 mvn test，用局部单测"}], "internal_chat_message_metadata_passthrough": {"content_item_kinds": ["user.text"]}}},
    ]
    with open(s1, "w", encoding="utf-8") as fp:
        for r in s1_rows:
            fp.write(json.dumps(r, ensure_ascii=False) + "\n")

    # 2. Subagent session (must be skipped)
    s2 = os.path.join(arch_dir, "rollout-subagent.jsonl")
    s2_rows = [
        {"timestamp": "2026-11-27T01:05:00Z", "type": "session_meta", "payload": {"id": "sess-sub-1", "cwd": repo, "thread_source": "subagent", "parent_thread_id": "sess-main-1"}},
        {"timestamp": "2026-11-27T01:05:01Z", "type": "response_item", "payload": {"type": "message", "role": "user", "content": [{"type": "input_text", "text": "SUBAGENT_PROMPT_SHOULD_SKIP"}], "internal_chat_message_metadata_passthrough": {"content_item_kinds": ["user.text"]}}},
    ]
    with open(s2, "w", encoding="utf-8") as fp:
        for r in s2_rows:
            fp.write(json.dumps(r, ensure_ascii=False) + "\n")

    # 3. history.jsonl: one overlapping session_id + one older unique session_id
    import time
    now_epoch = int(time.time())
    hist = os.path.join(codex_root, "history.jsonl")
    with open(hist, "w", encoding="utf-8") as fp:
        fp.write(json.dumps({"session_id": "sess-main-1", "ts": now_epoch, "text": "请不要使用 var，保持 Java 8"}, ensure_ascii=False) + "\n")
        fp.write(json.dumps({"session_id": "sess-legacy-cli", "ts": now_epoch - 3600, "text": "帮我排查 Dubbo 超时配置问题"}, ensure_ascii=False) + "\n")

    res = sync_prompts(clients=("codex",), prompts_dir=prompts_dir, codex_root=codex_root, antigravity_roots=[])
    assert res["total"] == 3, f"Expected 3 prompts, got {res}"
    recs = load_prompts(prompts_dir=prompts_dir)
    texts = [r["prompt_text"] for r in recs]
    assert "请不要使用 var，保持 Java 8" in texts
    assert "不对，不要跑全量 mvn test，用局部单测" in texts
    assert "帮我排查 Dubbo 超时配置问题" in texts
    blob = json.dumps(recs, ensure_ascii=False)
    assert "CODEX_AI_REPLY_MUST_NOT_LEAK" not in blob
    assert "SUBAGENT_PROMPT_SHOULD_SKIP" not in blob
    assert "AGENTS.md instructions" not in blob
' >/dev/null 2>&1
if [ $? -eq 0 ]; then
    echo "✅ PASS (Codex 多源解析、子 Agent/模板过滤与去重准确)"
else
    echo "❌ FAIL (Codex 解析器测试异常)"
    FAILED=$((FAILED + 1))
fi

echo -n "测试 114 [增量幂等、90 天自动裁剪与 purge --older-than / --all 门禁]: "
python3 -c '
import datetime, json, os, subprocess, sys, tempfile
sys.path.insert(0, "'"$DIR"'/..")
from guard_lib.prompts.ingestors import sync_prompts
from guard_lib.prompts.store import load_prompts, merge_and_prune_prompts

with tempfile.TemporaryDirectory() as td:
    agy_brain = os.path.join(td, "agy", "conv-ret", ".system_generated", "logs")
    os.makedirs(agy_brain, exist_ok=True)
    tf = os.path.join(agy_brain, "transcript.jsonl")
    now_dt = datetime.datetime(2026, 11, 27, 12, 0, 0)
    recent_iso = "2026-11-20T04:00:00Z"
    old_iso = "2026-07-01T04:00:00Z"  # > 90 days before 2026-11-27

    with open(tf, "w", encoding="utf-8") as fp:
        fp.write(json.dumps({"type": "USER_INPUT", "source": "USER_EXPLICIT", "created_at": old_iso, "content": "<USER_REQUEST>旧问题超过90天</USER_REQUEST>"}) + "\n")
        fp.write(json.dumps({"type": "USER_INPUT", "source": "USER_EXPLICIT", "created_at": recent_iso, "content": "<USER_REQUEST>近期提问必须保留</USER_REQUEST>"}) + "\n")

    prompts_dir = os.path.join(td, "prompts_store")
    # Seed an expired >90-day record in store to verify sync auto-pruning as well as ingestor cutoff
    merge_and_prune_prompts([{
        "event_id": "evt_expired_120d",
        "timestamp": "2026-07-01 10:00:00",
        "client": "antigravity",
        "session_id": "s_old",
        "turn_index": 1,
        "repo_path": "",
        "prompt_text": "存储内过期记录",
        "text_hash": "oldhash1",
    }], retention_days=0, prompts_dir=prompts_dir, now_dt=now_dt)

    r1 = sync_prompts(clients=("antigravity",), retention_days=90, prompts_dir=prompts_dir, antigravity_roots=[os.path.join(td, "agy")], codex_root=os.path.join(td, "no_codex"), now_dt=now_dt)
    assert r1["added"] == 1 and r1["pruned"] == 1 and r1["total"] == 1, r1

    # Second sync must be idempotent
    r2 = sync_prompts(clients=("antigravity",), retention_days=90, prompts_dir=prompts_dir, antigravity_roots=[os.path.join(td, "agy")], codex_root=os.path.join(td, "no_codex"), now_dt=now_dt)
    assert r2["added"] == 0 and r2["files_skipped"] >= 1 and r2["total"] == 1, r2

    # Inject a 40-day-old record directly and test CLI purge --older-than 30 & --all confirmation
    merge_and_prune_prompts([{
        "event_id": "evt_40d",
        "timestamp": "2026-10-18 10:00:00",
        "client": "antigravity",
        "session_id": "s40",
        "turn_index": 1,
        "repo_path": "",
        "prompt_text": "四十天前的记录",
        "text_hash": "abc123",
    }], retention_days=90, prompts_dir=prompts_dir, now_dt=now_dt)
    assert len(load_prompts(prompts_dir=prompts_dir)) == 2

    env = dict(os.environ)
    env["AI_GUARD_PROMPTS_DIR"] = prompts_dir
    p_fail = subprocess.run(["'"$PROMPTS_BIN"'", "purge", "--all"], env=env, capture_output=True, text=True)
    assert p_fail.returncode != 0

    p_old = subprocess.run(["'"$PROMPTS_BIN"'", "purge", "--older-than", "30"], env=env, capture_output=True, text=True, check=True)
    assert len(load_prompts(prompts_dir=prompts_dir)) == 1

    p_all = subprocess.run(["'"$PROMPTS_BIN"'", "purge", "--all", "--yes"], env=env, capture_output=True, text=True, check=True)
    assert len(load_prompts(prompts_dir=prompts_dir)) == 0
' >/dev/null 2>&1
if [ $? -eq 0 ]; then
    echo "✅ PASS (增量同步幂等、90 天自动淘汰与 purge 安全门禁正常)"
else
    echo "❌ FAIL (同步/裁剪/清理测试异常)"
    FAILED=$((FAILED + 1))
fi

echo -n "测试 115 [习惯分析与包导出: 噪声过滤、纠偏聚类、CLI stats/list/packet 与基线去重]: "
python3 -c '
import json, os, subprocess, sys, tempfile
sys.path.insert(0, "'"$DIR"'/..")
from guard_lib.prompts.analyzer import analyze_prompts, classify_prompt_signals
from guard_lib.prompts.store import merge_and_prune_prompts

sig_noise = classify_prompt_signals("继续", turn_index=2, prev_tools=["edit_file"])
assert sig_noise["is_noise"] is True and sig_noise["is_correction"] is False

sig_corr = classify_prompt_signals("不对，不要自己造工具类，先复用既有 helper", turn_index=2, prev_tools=["edit_file"])
assert sig_corr["is_noise"] is False and sig_corr["is_correction"] is True and sig_corr["correction_score"] >= 0.65

with tempfile.TemporaryDirectory() as td:
    prompts_dir = os.path.join(td, "prompts")
    seed = [
        {"timestamp": "2026-11-20 10:00:00", "client": "antigravity", "session_id": "s1", "turn_index": 1, "repo_path": "/tmp/r1", "prompt_text": "先给方案再写代码，不要直接改文件", "prev_tools": []},
        {"timestamp": "2026-11-21 10:00:00", "client": "codex", "session_id": "s2", "turn_index": 1, "repo_path": "/tmp/r1", "prompt_text": "先给方案再写代码，不要直接改业务文件", "prev_tools": []},
        {"timestamp": "2026-11-22 10:00:00", "client": "antigravity", "session_id": "s3", "turn_index": 2, "repo_path": "/tmp/r1", "prompt_text": "不对，不要直接改代码，先输出设计方案再动手", "prev_tools": ["edit_file"]},
        {"timestamp": "2026-11-23 10:00:00", "client": "codex", "session_id": "s4", "turn_index": 3, "repo_path": "/tmp/r1", "prompt_text": "错了，不要直接改代码，先输出设计方案给我确认", "prev_tools": ["write_file"]},
        {"timestamp": "2026-11-24 10:00:00", "client": "antigravity", "session_id": "s4", "turn_index": 4, "repo_path": "/tmp/r1", "prompt_text": "ok", "prev_tools": []},
    ]
    enriched = []
    from guard_lib.prompts.store import compute_text_hash, make_event_id
    for item in seed:
        th = compute_text_hash(item["prompt_text"])
        sig = classify_prompt_signals(item["prompt_text"], item["turn_index"], item["prev_tools"])
        enriched.append({
            "event_id": make_event_id(item["client"], item["session_id"], item["turn_index"], th),
            "text_hash": th,
            **item,
            **sig,
        })
    merge_and_prune_prompts(enriched, retention_days=90, prompts_dir=prompts_dir)

    env = dict(os.environ)
    env["AI_GUARD_PROMPTS_DIR"] = prompts_dir
    r_stats = subprocess.run(["'"$PROMPTS_BIN"'", "stats", "--since", "all", "--json"], env=env, capture_output=True, text=True, check=True)
    st = json.loads(r_stats.stdout)
    assert st["summary"]["noise_prompts"] == 1
    assert st["summary"]["corrections_count"] >= 2
    assert len(st["repeated_corrections"]) >= 1
    assert len(st["repeated_opening_habits"]) >= 1

    r_list = subprocess.run(["'"$PROMPTS_BIN"'", "list", "--since", "all", "--corrections-only", "--json"], env=env, capture_output=True, text=True, check=True)
    lst = json.loads(r_list.stdout)
    assert lst["total"] >= 2 and all(not it["is_noise"] for it in lst["items"])

    pkt_out = os.path.join(td, "habit_packet.md")
    subprocess.run(["'"$PROMPTS_BIN"'", "packet", "--since", "all", "--out", pkt_out], env=env, capture_output=True, text=True, check=True)
    with open(pkt_out, "r", encoding="utf-8") as fp:
        pkt_txt = fp.read()
    assert "Active Rules Baseline" in pkt_txt
    assert "LEGACY-001-SYNTAX" in pkt_txt
    assert "guard-audit --record-lesson" in pkt_txt
' >/dev/null 2>&1
if [ $? -eq 0 ]; then
    echo "✅ PASS (习惯聚类分析、周度趋势与分析包导出全链路正常)"
else
    echo "❌ FAIL (习惯分析与 packet 测试异常)"
    FAILED=$((FAILED + 1))
fi

echo -n "测试 116 [自我合规自检: guard_lib/prompts 零静态违规、doctor 识别 CLI、hygiene 巡检通过]: "
python3 -c '
import json, subprocess
guard = "'"$GUARD"'"
hygiene = "'"$HYGIENE_BIN"'"
prompts_pkg = "'"$DIR"'/../guard_lib/prompts"
repo_root = "'"$DIR"'/.."

r_scan = subprocess.run([guard, "--dir", prompts_pkg, "--no-audit", "--format", "json"], capture_output=True, text=True, check=True)
assert json.loads(r_scan.stdout)["summary"]["total"] == 0

r_doc = subprocess.run([guard, "doctor", "--format", "json"], capture_output=True, text=True, check=True)
doc = json.loads(r_doc.stdout)
cli_map = {c["name"]: c for c in doc["cli_tools"]}
assert cli_map["guard-prompts"]["executable"] is True
assert "prompt_store" in doc

r_hyg = subprocess.run([hygiene, "all", "--dir", repo_root, "--json"], capture_output=True, text=True, check=True)
hyg = json.loads(r_hyg.stdout)["results"]
assert len(hyg["docs"]["broken_links"]) == 0
assert len(hyg["docs"]["bloated_maps"]) == 0
' >/dev/null 2>&1
if [ $? -eq 0 ]; then
    echo "✅ PASS (guard_lib/prompts 合规、doctor 与 hygiene 自检通过)"
else
    echo "❌ FAIL (prompts 模块自检未通过)"
    FAILED=$((FAILED + 1))
fi

echo -n "测试 117 [精度优化: 纯翻译隔离与 --- 粘贴英文引用不触发假纠偏]: "
python3 -c '
import sys
sys.path.insert(0, "'"$DIR"'/..")
from guard_lib.prompts.analyzer import classify_prompt_signals

t_sig = classify_prompt_signals(
    "中英文互译，把下面输入的内容进行翻译，只输出译文\n---\nYou must never do this, it is wrong and should revert!",
    turn_index=2,
    prev_tools=["edit_file"],
)
assert t_sig["is_translation"] is True
assert t_sig["is_correction"] is False
assert t_sig["correction_score"] == 0.0

q_sig = classify_prompt_signals(
    "查看这个问题是否存在\n---\nYou must never do this, it is wrong and should revert instead!",
    turn_index=1,
    prev_tools=[],
)
assert q_sig["is_translation"] is False
assert q_sig["is_correction"] is False
assert q_sig["correction_score"] == 0.0
' >/dev/null 2>&1
if [ $? -eq 0 ]; then
    echo "✅ PASS (纯翻译与粘贴引用不再误判为纠偏)"
else
    echo "❌ FAIL (翻译隔离或引用降噪测试异常)"
    FAILED=$((FAILED + 1))
fi

check_warn "测试 118 [LSN-012: 业务类重复硬编码 spring.profiles.active/tcsprod 告警 LESSON-012-ENV-UTIL-REUSE]" "$DIR/fixtures/BadDuplicateEnvProfile.java" "LESSON-012-ENV-UTIL-REUSE"
check_test "测试 118b [LSN-012 正例: 复用公共 EnvUtil 放行]" "$DIR/fixtures/GoodEnvUtilReuse.java" 0

echo -n "测试 119 [PreToolUse 新防线: 拦截无 LIMIT 查库 / 无 WHERE COUNT(*) 及 feature<-release 反向合入]: "
python3 -c '
import json, os, subprocess, tempfile
hook = "'"$AGENT_HOOK"'"

# 1. SQL LIMIT & COUNT(*) guards
bad_sql_cmds = [
    "mysql -h 10.0.0.1 -e \"SELECT id, name FROM call_record WHERE tenant_id = 1\"",
    "psql -d app -c \"SELECT COUNT(*) FROM call_record\"",
]
for cmd in bad_sql_cmds:
    p = json.dumps({"tool_name": "Bash", "tool_input": {"command": cmd}})
    r = subprocess.run([hook, "--event", "pre-tool-use"], input=p, text=True, capture_output=True)
    assert r.returncode == 2, f"Expected exit 2 for {cmd}, got {r.returncode}"

good_sql_cmd = "mysql -h 10.0.0.1 -e \"SELECT id, name FROM call_record WHERE tenant_id = 1 LIMIT 20\""
r_ok = subprocess.run([hook, "--event", "pre-tool-use"], input=json.dumps({"tool_name": "Bash", "tool_input": {"command": good_sql_cmd}}), text=True, capture_output=True)
assert r_ok.returncode == 0, r_ok.stderr

# 2. LSN-008: block git merge release/* while on fix/* branch, allow when on release/* branch
with tempfile.TemporaryDirectory() as td:
    def git(args):
        return subprocess.run(["git", "-C", td] + args, check=True, capture_output=True, text=True)
    git(["init"])
    git(["config", "user.name", "test"])
    git(["config", "user.email", "test@example.com"])
    with open(os.path.join(td, "a.txt"), "w") as fp:
        fp.write("init\n")
    git(["add", "a.txt"])
    git(["commit", "-m", "init", "--no-verify"])
    git(["checkout", "-b", "fix/demo-bug"])
    p_rev = json.dumps({"tool_name": "Bash", "tool_input": {"command": "git merge origin/release/r1"}, "cwd": td})
    r_rev = subprocess.run([hook, "--event", "pre-tool-use"], input=p_rev, text=True, capture_output=True)
    assert r_rev.returncode == 2, f"Expected exit 2 on fix branch, got {r_rev.returncode}"

    git(["checkout", "-b", "release/r1"])
    p_rel = json.dumps({"tool_name": "Bash", "tool_input": {"command": "git merge fix/demo-bug"}, "cwd": td})
    r_rel = subprocess.run([hook, "--event", "pre-tool-use"], input=p_rel, text=True, capture_output=True)
    assert r_rel.returncode == 0, r_rel.stderr
' >/dev/null 2>&1
if [ $? -eq 0 ]; then
    echo "✅ PASS (SQL LIMIT 防线与 LSN-008 反向合入拦截正常)"
else
    echo "❌ FAIL (PreToolUse 新防线测试异常)"
    FAILED=$((FAILED + 1))
fi

check_warn "测试 120a [测试瘦身拓展: POJO Getter/Setter 无意义单测告警]" "$DIR/fixtures/BadPojoGetterSetterTest.java" "AI-HYGIENE-001-TRIVIAL-TEST"
check_warn "测试 120b [测试瘦身拓展: 纯 Mock 自证单测告警]" "$DIR/fixtures/BadMockSelfTest.java" "AI-HYGIENE-001-TRIVIAL-TEST"
check_warn "测试 120c [测试瘦身拓展: 单类 >15 @Test 爆量铺单测告警]" "$DIR/fixtures/BadBloatedTest.java" "AI-HYGIENE-001-TRIVIAL-TEST"
check_test "测试 120d [测试瘦身正例: 正常业务/异常/工单原因单测继续放行]" "$DIR/fixtures/GoodUnitTest.java" 0

echo -n "测试 121 [Git WARN 策略: 默认 pre-commit/pre-push 仅告警放行 WARN，可选严格模式阻断，ERROR 始终硬阻断]: "
python3 -c '
import json, os, shutil, subprocess, tempfile

hook = os.path.abspath("'"$HOOK_DIR"'/pre-commit")
hook_push = os.path.abspath("'"$HOOK_DIR"'/pre-push")

with tempfile.TemporaryDirectory() as td:
    ad = os.path.join(td, "audit")
    bare = os.path.join(td, "origin.git")
    repo = os.path.join(td, "repo")
    os.makedirs(repo, exist_ok=True)
    env = dict(os.environ)
    env["AI_GUARD_AUDIT_DIR"] = ad
    env.pop("AI_GUARD_PRECOMMIT_WARN_GATE", None)
    env.pop("AI_GUARD_CONFIRM_WARN", None)

    def git(args, extra_env=None, check=True):
        e = dict(env)
        if extra_env:
            e.update(extra_env)
        return subprocess.run(["git", "-C", repo] + args, env=e, capture_output=True, text=True, check=check)

    subprocess.run(["git", "init", "--bare", bare], cwd=td, check=True, capture_output=True)
    git(["init"])
    git(["config", "user.name", "test"])
    git(["config", "user.email", "test@example.com"])
    git(["remote", "add", "origin", bare])
    with open(os.path.join(repo, "init.txt"), "w") as fp:
        fp.write("init\n")
    git(["add", "init.txt"])
    git(["commit", "-m", "init", "--no-verify"])
    git(["push", "--no-verify", "origin", "HEAD:refs/heads/master"])

    # 1. Default mode: WARN file in pre-commit warns and allows commit
    shutil.copy("'"$DIR"'/fixtures/BadSelectStar.xml", os.path.join(repo, "BadSelectStar.xml"))
    git(["add", "BadSelectStar.xml"])
    r_warn = subprocess.run([hook], cwd=repo, env=env, capture_output=True, text=True)
    assert r_warn.returncode == 0, f"Expected default pre-commit to allow WARN: {r_warn.stdout} {r_warn.stderr}"
    assert "[WARN]" in (r_warn.stdout + r_warn.stderr) and "LEGACY-014-SELECT-STAR" in (r_warn.stdout + r_warn.stderr)

    # 2. Default mode: WARN commit in pre-push warns and allows push without fake GIT_NO_VERIFY log
    git(["commit", "-m", "warn commit", "--no-verify"])
    local_sha = git(["rev-parse", "HEAD"]).stdout.strip()
    remote_sha = git(["rev-parse", "refs/remotes/origin/master"]).stdout.strip()
    r_push_warn = subprocess.run(
        [hook_push, "origin", bare],
        cwd=repo,
        env=env,
        input=f"refs/heads/master {local_sha} refs/heads/master {remote_sha}\n",
        capture_output=True,
        text=True,
    )
    assert r_push_warn.returncode == 0, f"Expected default pre-push to allow WARN: {r_push_warn.stdout} {r_push_warn.stderr}"
    assert "LEGACY-014-SELECT-STAR" in (r_push_warn.stdout + r_push_warn.stderr)
    bypass_log = os.path.join(ad, "bypasses.jsonl")
    if os.path.isfile(bypass_log):
        with open(bypass_log, "r", encoding="utf-8") as fp:
            b_pre = [json.loads(ln) for ln in fp if ln.strip()]
        assert not any(r.get("bypass_reason") == "GIT_NO_VERIFY" for r in b_pre)

    # 3. Explicit strict mode (ai-guard.preCommitWarnGate = error): blocks WARN unless AI_GUARD_CONFIRM_WARN=1
    git(["config", "ai-guard.preCommitWarnGate", "error"])
    shutil.copy("'"$DIR"'/fixtures/BadSelectStar.xml", os.path.join(repo, "BadSelectStar2.xml"))
    git(["add", "BadSelectStar2.xml"])
    r_block = subprocess.run([hook], cwd=repo, env=env, capture_output=True, text=True)
    assert r_block.returncode != 0 and "AI_GUARD_CONFIRM_WARN=1" in (r_block.stdout + r_block.stderr)

    env_confirm = dict(env)
    env_confirm["AI_GUARD_CONFIRM_WARN"] = "1"
    r_ok = subprocess.run([hook], cwd=repo, env=env_confirm, capture_output=True, text=True)
    assert r_ok.returncode == 0, f"Expected confirm-warn to allow WARN-only pre-commit: {r_ok.stdout} {r_ok.stderr}"
    assert os.path.isfile(bypass_log)
    with open(bypass_log, "r", encoding="utf-8") as fp:
        b_recs = [json.loads(ln) for ln in fp if ln.strip()]
    assert any(r.get("bypass_reason") == "HUMAN_CONFIRMED_WARN" for r in b_recs)
    git(["commit", "-m", "confirmed warn", "--no-verify"])

    # 4. Back to default mode: ERROR file MUST STILL BE HARD-BLOCKED in pre-commit (even with AI_GUARD_CONFIRM_WARN=1)
    git(["config", "--unset", "ai-guard.preCommitWarnGate"])
    shutil.copy("'"$DIR"'/fixtures/BadForUpdate.java", os.path.join(repo, "BadForUpdate.java"))
    git(["add", "BadForUpdate.java"])
    r_err = subprocess.run([hook], cwd=repo, env=env_confirm, capture_output=True, text=True)
    assert r_err.returncode != 0, "ERROR must never be bypassed by default warn gate or AI_GUARD_CONFIRM_WARN=1"

    # 5. ERROR commit bypassed with --no-verify MUST STILL BE HARD-BLOCKED by default pre-push
    git(["commit", "-m", "bad error", "--no-verify"])
    bad_sha = git(["rev-parse", "HEAD"]).stdout.strip()
    r_push_err = subprocess.run(
        [hook_push, "origin", bare],
        cwd=repo,
        env=env,
        input=f"refs/heads/master {bad_sha} refs/heads/master {remote_sha}\n",
        capture_output=True,
        text=True,
    )
    assert r_push_err.returncode != 0, "pre-push must hard-block ERROR commits even in default warn mode"
' >/dev/null 2>&1
if [ $? -eq 0 ]; then
    echo "✅ PASS (默认 WARN 放行、可选严格模式与 ERROR 红线硬阻断正常)"
else
    echo "❌ FAIL (Git WARN 门禁策略测试异常)"
    FAILED=$((FAILED + 1))
fi

echo -n "测试 122 [PreToolUse 门禁: AI_GUARD_CONFIRM_WARN=1 触发 Antigravity force_ask 与 Claude/Codex deny]: "
python3 -c '
import json, subprocess
hook = "'"$AGENT_HOOK"'"

p_agy = json.dumps({
    "hookEventName": "PreToolUse",
    "cwd": "/tmp",
    "toolCall": {"name": "run_command", "args": {"CommandLine": "AI_GUARD_CONFIRM_WARN=1 git commit -m ok"}},
})
r_agy = subprocess.run([hook, "--client", "antigravity", "--event", "pre-tool-use"], input=p_agy, text=True, capture_output=True)
assert r_agy.returncode == 0 and json.loads(r_agy.stdout)["decision"] == "force_ask"

p_cc = json.dumps({"tool_name": "Bash", "tool_input": {"command": "AI_GUARD_CONFIRM_WARN=1 git commit -m ok"}})
r_cc = subprocess.run([hook, "--client", "claude", "--event", "pre-tool-use"], input=p_cc, text=True, capture_output=True)
assert r_cc.returncode == 2
' >/dev/null 2>&1
if [ $? -eq 0 ]; then
    echo "✅ PASS (AI_GUARD_CONFIRM_WARN=1 原生 force_ask 弹窗与拦截正常)"
else
    echo "❌ FAIL (AI_GUARD_CONFIRM_WARN=1 PreToolUse 测试异常)"
    FAILED=$((FAILED + 1))
fi

echo -n "测试 123 [Antigravity 防吞告警: 编辑期 WARN 及 git commit 拦截均通过 metadata.user_markdown 直呈用户]: "
python3 -c '
import datetime, json, os, subprocess, tempfile
hook = "'"$AGENT_HOOK"'"

with tempfile.TemporaryDirectory() as td:
    ad = os.path.join(td, "audit")
    os.makedirs(ad, exist_ok=True)
    env = dict(os.environ)
    env["AI_GUARD_AUDIT_DIR"] = ad

    # 1. Edit-time WARN on BadPojoGetterSetterTest.java
    conv1 = "test-conv-123-edit"
    p_post1 = json.dumps({
        "hookEventName": "PostToolUse",
        "conversationId": conv1,
        "cwd": "'"$DIR"'",
        "toolCall": {"name": "write_file", "args": {"Path": "fixtures/BadPojoGetterSetterTest.java"}},
    })
    r1 = subprocess.run([hook, "--client", "antigravity", "--event", "post-tool-use"], input=p_post1, env=env, text=True, capture_output=True)
    assert r1.returncode == 0
    r1_inv = subprocess.run([hook, "--client", "antigravity", "--event", "pre-invocation"], input=json.dumps({"conversationId": conv1}), env=env, text=True, capture_output=True)
    out1 = json.loads(r1_inv.stdout)
    sys1 = out1["injectSteps"][0]["systemMessage"]
    assert "AI-HYGIENE-001-TRIVIAL-TEST" in sys1["systemMessage"]
    assert "AI-HYGIENE-001-TRIVIAL-TEST" in sys1["metadata"]["user_markdown"]

    # 2. Failed git commit PostToolUse reads fresh audit/interceptions.jsonl and renders user_markdown
    now_str = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    with open(os.path.join(ad, "interceptions.jsonl"), "w", encoding="utf-8") as fp:
        fp.write(json.dumps({
            "timestamp": now_str,
            "event_type": "INTERCEPT",
            "severity": "WARN",
            "rule_id": "LEGACY-014-SELECT-STAR",
            "repo_path": td,
            "file_path": "Mapper.xml",
            "line_no": 12,
            "message": "SELECT * 告警",
        }, ensure_ascii=False) + "\n")

    conv2 = "test-conv-123-git"
    p_post2 = json.dumps({
        "hookEventName": "PostToolUse",
        "conversationId": conv2,
        "cwd": td,
        "error": "exit status 1",
        "toolCall": {"name": "run_command", "args": {"CommandLine": "git commit -m test"}},
    })
    r2 = subprocess.run([hook, "--client", "antigravity", "--event", "post-tool-use"], input=p_post2, env=env, text=True, capture_output=True)
    assert r2.returncode == 0
    r2_inv = subprocess.run([hook, "--client", "antigravity", "--event", "pre-invocation"], input=json.dumps({"conversationId": conv2}), env=env, text=True, capture_output=True)
    out2 = json.loads(r2_inv.stdout)
    sys2 = out2["injectSteps"][0]["systemMessage"]
    assert "LEGACY-014-SELECT-STAR" in sys2["systemMessage"]
    assert "LEGACY-014-SELECT-STAR" in sys2["metadata"]["user_markdown"]
' >/dev/null 2>&1
if [ $? -eq 0 ]; then
    echo "✅ PASS (Antigravity 编辑期与 Git 拦截均直接注入 user_markdown 防吞告警)"
else
    echo "❌ FAIL (Antigravity user_markdown 防吞告警测试异常)"
    FAILED=$((FAILED + 1))
fi

echo -n "测试 124 [Claude/Codex 编辑期测试瘦身拦截: PostToolUse 写入 POJO/Mock自证/爆量单测立即 exit 2]: "
python3 -c '
import json, subprocess
hook = "'"$AGENT_HOOK"'"
for fname in ("BadPojoGetterSetterTest.java", "BadMockSelfTest.java", "BadBloatedTest.java"):
    p = json.dumps({"tool_name": "Write", "tool_input": {"file_path": "'"$DIR"'/fixtures/" + fname}})
    r = subprocess.run([hook, "--event", "post-tool-use"], input=p, text=True, capture_output=True)
    assert r.returncode == 2, f"Expected exit 2 for {fname}, got {r.returncode}"

p_good = json.dumps({"tool_name": "Write", "tool_input": {"file_path": "'"$DIR"'/fixtures/GoodUnitTest.java"}})
r_good = subprocess.run([hook, "--event", "post-tool-use"], input=p_good, text=True, capture_output=True)
assert r_good.returncode == 0, r_good.stderr
' >/dev/null 2>&1
if [ $? -eq 0 ]; then
    echo "✅ PASS (Claude/Codex 编辑期即时拦阻无意义单测且放行合规测试)"
else
    echo "❌ FAIL (Claude/Codex 测试瘦身拦截异常)"
    FAILED=$((FAILED + 1))
fi

echo -n "测试 125 [冲突解决全链路免拦截: worktree 独立检出合并冲突 + 自动合并 pom.xml/Java 不误报 + pre-push FETCH_HEAD 放行]: "
python3 -c '
import json, os, subprocess, tempfile

guard = os.path.abspath("'"$GUARD"'")
hook_pre_commit = os.path.abspath("'"$HOOK_DIR"'/pre-commit")
hook_pre_push = os.path.abspath("'"$HOOK_DIR"'/pre-push")
agent_hook = os.path.abspath("'"$AGENT_HOOK"'")

def run(args, cwd, env=None, input_data=None, check=True):
    return subprocess.run(args, cwd=cwd, env=env, input=input_data, capture_output=True, text=True, check=check)

with tempfile.TemporaryDirectory() as td:
    bare = os.path.join(td, "origin.git")
    main_repo = os.path.join(td, "main")
    wt_repo = os.path.join(td, "wt-xjp")
    audit_dir = os.path.join(td, "audit")
    env = dict(os.environ)
    env["AI_GUARD_AUDIT_DIR"] = audit_dir

    run(["git", "init", "--bare", bare], td)
    run(["git", "init", main_repo], td)
    run(["git", "config", "user.name", "test"], main_repo)
    run(["git", "config", "user.email", "test@example.com"], main_repo)
    run(["git", "remote", "add", "origin", bare], main_repo)

    pom_base = (
        "<project>\n"
        "  <properties><v>1</v></properties>\n"
        "  <dependencies>\n"
        "  </dependencies>\n"
        "</project>\n"
    )
    with open(os.path.join(main_repo, "pom.xml"), "w") as fp:
        fp.write(pom_base)
    with open(os.path.join(main_repo, "Dockerfile"), "w") as fp:
        fp.write("FROM base:1\n")
    with open(os.path.join(main_repo, "LegacyBad.java"), "w") as fp:
        fp.write("public class LegacyBad {\n    // base\n    String sql = \"SELECT id FROM t FOR UPDATE\";\n}\n")
    run(["git", "add", "."], main_repo)
    run(["git", "commit", "-m", "base", "--no-verify"], main_repo)

    # incoming branch: conflict on Dockerfile, auto-merge on pom.xml & LegacyBad.java, plus new ColleagueBad.java
    run(["git", "checkout", "-b", "incoming"], main_repo)
    with open(os.path.join(main_repo, "pom.xml"), "w") as fp:
        fp.write(
            "<project>\n"
            "  <properties><v>2</v></properties>\n"
            "  <dependencies>\n"
            "  </dependencies>\n"
            "</project>\n"
        )
    with open(os.path.join(main_repo, "Dockerfile"), "w") as fp:
        fp.write("FROM incoming:2\n")
    with open(os.path.join(main_repo, "LegacyBad.java"), "w") as fp:
        fp.write("public class LegacyBad {\n    // incoming harmless comment\n    String sql = \"SELECT id FROM t FOR UPDATE\";\n}\n")
    with open(os.path.join(main_repo, "ColleagueBad.java"), "w") as fp:
        fp.write("public class ColleagueBad { String s = \"SELECT * FROM t FOR UPDATE\"; }\n")
    run(["git", "add", "."], main_repo)
    run(["git", "commit", "-m", "incoming changes", "--no-verify"], main_repo)
    run(["git", "push", "--no-verify", "origin", "HEAD:refs/heads/incoming"], main_repo)

    # target branch tencent-xjp: already has 4 dependencies in pom.xml & LegacyBad.java + Dockerfile change
    run(["git", "checkout", "-b", "tencent-xjp", "HEAD~1"], main_repo)
    with open(os.path.join(main_repo, "pom.xml"), "w") as fp:
        fp.write(
            "<project>\n"
            "  <properties><v>1</v></properties>\n"
            "  <dependencies>\n"
            "    <dependency><groupId>com.a</groupId></dependency>\n"
            "    <dependency><groupId>com.b</groupId></dependency>\n"
            "    <dependency><groupId>com.c</groupId></dependency>\n"
            "    <dependency><groupId>com.d</groupId></dependency>\n"
            "  </dependencies>\n"
            "</project>\n"
        )
    with open(os.path.join(main_repo, "Dockerfile"), "w") as fp:
        fp.write("FROM target-xjp:1\n")
    run(["git", "add", "."], main_repo)
    run(["git", "commit", "-m", "xjp base", "--no-verify"], main_repo)
    run(["git", "push", "--no-verify", "origin", "HEAD:refs/heads/tencent-xjp"], main_repo)
    run(["git", "checkout", "incoming"], main_repo)

    # Separate worktree checkout & fetch + merge FETCH_HEAD
    run(["git", "worktree", "add", wt_repo, "tencent-xjp"], main_repo)
    run(["git", "config", "ai-guard.verifyGate", "error"], wt_repo)
    run(["git", "fetch", "origin"], wt_repo)
    run(["git", "fetch", "origin", "incoming"], wt_repo)
    r_m = run(["git", "merge", "FETCH_HEAD"], wt_repo, check=False)
    assert r_m.returncode != 0

    # Resolve only Dockerfile conflict; pom.xml and LegacyBad.java were auto-merged
    with open(os.path.join(wt_repo, "Dockerfile"), "w") as fp:
        fp.write("FROM resolved-xjp:3\n")
    run(["git", "add", "Dockerfile"], wt_repo)

    r_jg = run([guard, "--staged", "--strict", "--skip-env-check", "--no-audit", "--format", "json"], wt_repo, env=env)
    jg_data = json.loads(r_jg.stdout)
    assert jg_data["summary"]["total"] == 0, jg_data

    r_pc = run([hook_pre_commit], wt_repo, env=env)
    assert r_pc.returncode == 0

    # Edit-time PostToolUse during conflict resolution must not block or emit alerts
    for target_f in ("LegacyBad.java", "pom.xml"):
        p_cc = json.dumps({"tool_name": "Edit", "tool_input": {"file_path": os.path.join(wt_repo, target_f)}})
        r_cc = run([agent_hook, "--event", "post-tool-use", "--no-audit"], wt_repo, env=env, input_data=p_cc)
        assert r_cc.returncode == 0

        conv_id = "test-125-" + target_f
        p_agy = json.dumps({
            "hookEventName": "PostToolUse",
            "conversationId": conv_id,
            "cwd": wt_repo,
            "toolCall": {"name": "edit_file", "args": {"Path": target_f}},
        })
        r_agy = run([agent_hook, "--client", "antigravity", "--event", "post-tool-use", "--no-audit"], wt_repo, env=env, input_data=p_agy)
        assert json.loads(r_agy.stdout) == {}
        r_inv = run([agent_hook, "--client", "antigravity", "--event", "pre-invocation", "--no-audit"], wt_repo, env=env, input_data=json.dumps({"conversationId": conv_id}))
        assert json.loads(r_inv.stdout) == {}

    # Complete merge commit and verify --commit & pre-push on non-release branch tencent-xjp
    run(["git", "commit", "--no-edit", "--no-verify"], wt_repo)
    r_cm = run([guard, "--commit", "HEAD", "--strict", "--no-audit", "--format", "json"], wt_repo, env=env)
    assert json.loads(r_cm.stdout)["summary"]["total"] == 0

    local_sha = run(["git", "rev-parse", "HEAD"], wt_repo).stdout.strip()
    remote_sha = run(["git", "rev-parse", "refs/remotes/origin/tencent-xjp"], wt_repo).stdout.strip()
    push_payload = f"refs/heads/tencent-xjp {local_sha} refs/heads/tencent-xjp {remote_sha}\n"
    r_pp = run([hook_pre_push, "origin", bare], wt_repo, env=env, input_data=push_payload)
    assert r_pp.returncode == 0
' >/dev/null 2>&1
if [ $? -eq 0 ]; then
    echo "✅ PASS (worktree 冲突解决、自动合并 pom.xml、编辑期与 pre-push 均免误拦)"
else
    echo "❌ FAIL (测试 125 冲突解决全链路测试异常)"
    FAILED=$((FAILED + 1))
fi

echo -n "测试 126 [冲突解决全态覆盖: cherry-pick / revert / rebase 冲突解决期间 staged 与编辑期 Hook 均不拦截]: "
python3 -c '
import json, os, subprocess, tempfile

guard = os.path.abspath("'"$GUARD"'")
hook_pre_commit = os.path.abspath("'"$HOOK_DIR"'/pre-commit")
agent_hook = os.path.abspath("'"$AGENT_HOOK"'")

def run(args, cwd, env=None, input_data=None, check=True):
    return subprocess.run(args, cwd=cwd, env=env, input=input_data, capture_output=True, text=True, check=check)

with tempfile.TemporaryDirectory() as td:
    repo = os.path.join(td, "repo")
    env = dict(os.environ)
    env["AI_GUARD_AUDIT_DIR"] = os.path.join(td, "audit")

    run(["git", "init", repo], td)
    run(["git", "config", "user.name", "test"], repo)
    run(["git", "config", "user.email", "test@example.com"], repo)

    with open(os.path.join(repo, "App.java"), "w") as fp:
        fp.write("public class App { String s = \"v0\"; }\n")
    run(["git", "add", "App.java"], repo)
    run(["git", "commit", "-m", "base", "--no-verify"], repo)

    # Branch src with FOR UPDATE conflict
    run(["git", "checkout", "-b", "src"], repo)
    with open(os.path.join(repo, "App.java"), "w") as fp:
        fp.write("public class App { String s = \"SELECT * FROM t FOR UPDATE\"; }\n")
    run(["git", "add", "App.java"], repo)
    run(["git", "commit", "-m", "src bad", "--no-verify"], repo)
    src_sha = run(["git", "rev-parse", "HEAD"], repo).stdout.strip()

    # Main branch diverges
    run(["git", "checkout", "-b", "main", "HEAD~1"], repo)
    with open(os.path.join(repo, "App.java"), "w") as fp:
        fp.write("public class App { String s = \"main\"; }\n")
    run(["git", "add", "App.java"], repo)
    run(["git", "commit", "-m", "main change", "--no-verify"], repo)

    # 1. cherry-pick conflict
    run(["git", "checkout", "-b", "cp-branch", "main"], repo)
    r_cp = run(["git", "cherry-pick", src_sha], repo, check=False)
    assert r_cp.returncode != 0
    with open(os.path.join(repo, "App.java"), "w") as fp:
        fp.write("public class App { String s = \"SELECT * FROM t FOR UPDATE\"; }\n")
    run(["git", "add", "App.java"], repo)
    r_cp_jg = run([guard, "--staged", "--strict", "--skip-env-check", "--no-audit", "--format", "json"], repo, env=env)
    assert json.loads(r_cp_jg.stdout)["summary"]["total"] == 0
    assert run([hook_pre_commit], repo, env=env).returncode == 0
    p_hook = json.dumps({"tool_name": "Edit", "tool_input": {"file_path": os.path.join(repo, "App.java")}})
    assert run([agent_hook, "--event", "post-tool-use", "--no-audit"], repo, env=env, input_data=p_hook).returncode == 0
    run(["git", "cherry-pick", "--abort"], repo)

    # 2. revert conflict
    run(["git", "checkout", "-b", "rv-branch", src_sha], repo)
    with open(os.path.join(repo, "App.java"), "w") as fp:
        fp.write("public class App { String s = \"SELECT id FROM t FOR UPDATE\"; }\n")
    run(["git", "add", "App.java"], repo)
    run(["git", "commit", "-m", "follow up", "--no-verify"], repo)
    r_rv = run(["git", "revert", src_sha], repo, check=False)
    assert r_rv.returncode != 0
    with open(os.path.join(repo, "App.java"), "w") as fp:
        fp.write("public class App { String s = \"SELECT id FROM t FOR UPDATE\"; }\n")
    run(["git", "add", "App.java"], repo)
    r_rv_jg = run([guard, "--staged", "--strict", "--skip-env-check", "--no-audit", "--format", "json"], repo, env=env)
    assert json.loads(r_rv_jg.stdout)["summary"]["total"] == 0
    run(["git", "revert", "--abort"], repo)

    # 3. rebase conflict
    run(["git", "checkout", "-b", "rb-branch", src_sha], repo)
    r_rb = run(["git", "rebase", "main"], repo, check=False)
    assert r_rb.returncode != 0
    with open(os.path.join(repo, "App.java"), "w") as fp:
        fp.write("public class App { String s = \"SELECT * FROM t FOR UPDATE\"; }\n")
    run(["git", "add", "App.java"], repo)
    r_rb_jg = run([guard, "--staged", "--strict", "--skip-env-check", "--no-audit", "--format", "json"], repo, env=env)
    assert json.loads(r_rb_jg.stdout)["summary"]["total"] == 0
    assert run([agent_hook, "--event", "post-tool-use", "--no-audit"], repo, env=env, input_data=p_hook).returncode == 0
    run(["git", "rebase", "--abort"], repo)
' >/dev/null 2>&1
if [ $? -eq 0 ]; then
    echo "✅ PASS (cherry-pick / revert / rebase 冲突解决期间均免拦截)"
else
    echo "❌ FAIL (cherry-pick / revert / rebase 冲突解决态异常)"
    FAILED=$((FAILED + 1))
fi

echo -n "测试 127 [安全防线无退化: 冲突结束后照常拦截 + 本分支违规经 merge 后 pre-push 仍阻断 + 非 TTY SKIP_GUARD=1 阻断]: "
python3 -c '
import json, os, subprocess, tempfile

guard = os.path.abspath("'"$GUARD"'")
hook_pre_commit = os.path.abspath("'"$HOOK_DIR"'/pre-commit")
hook_pre_push = os.path.abspath("'"$HOOK_DIR"'/pre-push")
agent_hook = os.path.abspath("'"$AGENT_HOOK"'")

def run(args, cwd, env=None, input_data=None, check=True):
    return subprocess.run(args, cwd=cwd, env=env, input=input_data, capture_output=True, text=True, check=check)

with tempfile.TemporaryDirectory() as td:
    bare = os.path.join(td, "origin.git")
    repo = os.path.join(td, "repo")
    env = dict(os.environ)
    env["AI_GUARD_AUDIT_DIR"] = os.path.join(td, "audit")

    run(["git", "init", "--bare", bare], td)
    run(["git", "init", repo], td)
    run(["git", "config", "user.name", "test"], repo)
    run(["git", "config", "user.email", "test@example.com"], repo)
    run(["git", "remote", "add", "origin", bare], repo)

    with open(os.path.join(repo, "Base.txt"), "w") as fp:
        fp.write("base\n")
    run(["git", "add", "Base.txt"], repo)
    run(["git", "commit", "-m", "base", "--no-verify"], repo)
    run(["git", "push", "--no-verify", "origin", "HEAD:refs/heads/master"], repo)

    # Remote incoming branch
    run(["git", "checkout", "-b", "incoming"], repo)
    with open(os.path.join(repo, "Base.txt"), "w") as fp:
        fp.write("incoming\n")
    run(["git", "add", "Base.txt"], repo)
    run(["git", "commit", "-m", "incoming", "--no-verify"], repo)
    run(["git", "push", "--no-verify", "origin", "HEAD:refs/heads/incoming"], repo)

    # Master has conflict on Base.txt + its own local bad non-merge commit
    run(["git", "checkout", "master"], repo)
    with open(os.path.join(repo, "Base.txt"), "w") as fp:
        fp.write("master\n")
    run(["git", "add", "Base.txt"], repo)
    run(["git", "commit", "-m", "master clean", "--no-verify"], repo)

    # 1. During MERGE_HEAD, non-TTY SKIP_GUARD=1 MUST still be blocked
    run(["git", "merge", "incoming"], repo, check=False)
    env_skip = dict(env)
    env_skip["SKIP_GUARD"] = "1"
    env_skip.pop("SKIP_GUARD_FORCE", None)
    r_skip = subprocess.run([guard, "--staged", "--no-audit"], cwd=repo, env=env_skip, stdin=subprocess.DEVNULL, capture_output=True, text=True)
    assert r_skip.returncode != 0, "Non-TTY SKIP_GUARD=1 must remain blocked even during merge"

    # Finish merge
    with open(os.path.join(repo, "Base.txt"), "w") as fp:
        fp.write("resolved\n")
    run(["git", "add", "Base.txt"], repo)
    run(["git", "commit", "--no-edit", "--no-verify"], repo)

    # 2. After merge completes, normal staged violation and edit-time hook MUST block again
    with open(os.path.join(repo, "MyNewBad.java"), "w") as fp:
        fp.write("public class MyNewBad { String s = \"SELECT * FROM t FOR UPDATE\"; }\n")
    run(["git", "add", "MyNewBad.java"], repo)
    r_pc_bad = run([hook_pre_commit], repo, env=env, check=False)
    assert r_pc_bad.returncode != 0, "Normal pre-commit after merge must block"
    p_hook = json.dumps({"tool_name": "Write", "tool_input": {"file_path": os.path.join(repo, "MyNewBad.java")}})
    r_ah_bad = run([agent_hook, "--event", "post-tool-use", "--no-audit"], repo, env=env, input_data=p_hook, check=False)
    assert r_ah_bad.returncode == 2, "Edit-time hook after merge must block"

    # 3. Local non-merge bad commit followed by a merge commit MUST still be blocked by pre-push
    run(["git", "commit", "-m", "local bad commit", "--no-verify"], repo)
    run(["git", "merge", "--no-ff", "-m", "merge incoming again", "--allow-unrelated-histories", "--no-verify", "origin/incoming"], repo, check=False)
    # Use a clean second remote branch to guarantee a top-level merge commit above local bad commit
    run(["git", "checkout", "-b", "side", "origin/master"], repo)
    with open(os.path.join(repo, "Side.txt"), "w") as fp:
        fp.write("side\n")
    run(["git", "add", "Side.txt"], repo)
    run(["git", "commit", "-m", "side", "--no-verify"], repo)
    run(["git", "checkout", "master"], repo)
    run(["git", "merge", "--no-ff", "-m", "merge side", "--no-verify", "side"], repo)

    local_sha = run(["git", "rev-parse", "HEAD"], repo).stdout.strip()
    remote_sha = run(["git", "rev-parse", "refs/remotes/origin/master"], repo).stdout.strip()
    payload = f"refs/heads/master {local_sha} refs/heads/master {remote_sha}\n"
    r_pp_bad = run([hook_pre_push, "origin", bare], repo, env=env, input_data=payload, check=False)
    assert r_pp_bad.returncode != 0, "pre-push must still block local non-merge bad commits behind a merge commit"
' >/dev/null 2>&1
if [ $? -eq 0 ]; then
    echo "✅ PASS (冲突结束后正常拦截、本分支历史未推违规仍阻断及防逃逸红线无退化)"
else
    echo "❌ FAIL (安全防线回归测试异常)"
    FAILED=$((FAILED + 1))
fi

echo -n "测试 128 [LSN-007 升级: 逻辑层硬编码语种/词表告警并提示同包 Registry/Config，数据层与重构后代码放行]: "
python3 -c '
import json, os, subprocess, tempfile

guard = os.path.abspath("'"$GUARD"'")
with tempfile.TemporaryDirectory() as td:
    pkg = os.path.join(td, "src", "main", "java", "com", "example", "bargein")
    os.makedirs(pkg, exist_ok=True)
    # Sibling data/config classes (MUST pass without warning)
    reg = os.path.join(pkg, "LexiconRegistry.java")
    with open(reg, "w", encoding="utf-8") as fp:
        fp.write("""package com.example.bargein;
import java.util.*;
public class LexiconRegistry {
    private static final List<String> JA_UNITS = Arrays.asList("はい", "ええ", "うん", "ああ", "そう");
    public boolean isJa(String loc) { return "ja-JP".equals(loc); }
}
""")
    cfg = os.path.join(pkg, "Stage1BargeInConfig.java")
    with open(cfg, "w", encoding="utf-8") as fp:
        fp.write("package com.example.bargein;\npublic class Stage1BargeInConfig { public static final String JA_LOCALE = \"ja-JP\"; }\n")

    # Bad logic class: locale branch + JA_ constant + non-ASCII wordlist
    bad_decider = os.path.join(pkg, "Stage1BargeInDecider.java")
    with open(bad_decider, "w", encoding="utf-8") as fp:
        fp.write("""package com.example.bargein;
import java.util.*;
public class Stage1BargeInDecider {
    private static final List<String> JA_AIZUCHI_BASE_UNITS = Arrays.asList("はい", "ええ", "うん", "ああ", "そう");
    private static final List<String> EXTRA_WORDS = Arrays.asList("あの", "えっと", "まあ");
    public boolean decide(String canonicalLocale) {
        if ("ja-JP".equals(canonicalLocale)) {
            return false;
        }
        return true;
    }
}
""")

    # Good refactored data-driven logic class
    good_proc = os.path.join(pkg, "TextProcessor.java")
    with open(good_proc, "w", encoding="utf-8") as fp:
        fp.write("""package com.example.bargein;
public class TextProcessor {
    public boolean isRepeatedBackchannelHit(String rawText, Integer progress, Object spec) {
        if (spec == null || progress == null) {
            return false;
        }
        return rawText != null && !rawText.isEmpty();
    }
}
""")

    r_reg = subprocess.run([guard, "--file", reg, "--skip-env-check", "--no-audit", "--format", "json"], capture_output=True, text=True, check=True)
    assert len(json.loads(r_reg.stdout)["violations"]) == 0, f"LexiconRegistry should pass: {r_reg.stdout}"

    r_cfg = subprocess.run([guard, "--file", cfg, "--skip-env-check", "--no-audit", "--format", "json"], capture_output=True, text=True, check=True)
    assert len(json.loads(r_cfg.stdout)["violations"]) == 0, f"Stage1BargeInConfig should pass: {r_cfg.stdout}"

    r_good = subprocess.run([guard, "--file", good_proc, "--skip-env-check", "--no-audit", "--format", "json"], capture_output=True, text=True, check=True)
    assert len(json.loads(r_good.stdout)["violations"]) == 0, f"Clean TextProcessor should pass: {r_good.stdout}"

    r_bad = subprocess.run([guard, "--file", bad_decider, "--skip-env-check", "--no-audit", "--format", "json"], capture_output=True, text=True, check=True)
    vs = json.loads(r_bad.stdout)["violations"]
    l7 = [v for v in vs if v["rule_id"] == "LESSON-007-LOCALE-GUARD"]
    assert len(l7) >= 3, f"Expected >=3 LESSON-007 hits (const, collection, locale cond): {vs}"
    assert all("LexiconRegistry.java" in v["message"] and "Stage1BargeInConfig.java" in v["message"] for v in l7), l7
' >/dev/null 2>&1
if [ $? -eq 0 ]; then
    echo "✅ PASS (逻辑层语种/词表硬编码精准告警并附带同包 Registry/Config 提示，数据类与重构代码放行)"
else
    echo "❌ FAIL (LSN-007 逻辑层硬编码检测异常)"
    FAILED=$((FAILED + 1))
fi

echo -n "测试 129 [架构与热路径设计信号: DESIGN-001~004 在 guard-review diff/packet 与 ai-guard --staged 正反例验证]: "
python3 -c '
import json, os, subprocess, tempfile

guard = os.path.abspath("'"$GUARD"'")
review = os.path.abspath("'"$DIR"'/../bin/guard-review")

def run(args, cwd, check=True):
    return subprocess.run(args, cwd=cwd, capture_output=True, text=True, check=check)

with tempfile.TemporaryDirectory() as td:
    run(["git", "init"], td)
    run(["git", "config", "user.name", "test"], td)
    run(["git", "config", "user.email", "test@example.com"], td)

    pkg = os.path.join(td, "src", "main", "java", "com", "example", "bargein")
    os.makedirs(pkg, exist_ok=True)

    # Large legacy manager (>= 300 lines)
    mgr_path = os.path.join(pkg, "AbstractBizSoundManager.java")
    filler = "\n".join(f"    private int fillerLine{i} = {i};" for i in range(305))
    mgr_v1 = f"""package com.example.bargein;
public class AbstractBizSoundManager {{
{filler}
    protected void processUserTextInput(String userSay) {{
        releaseNonInterruptPlaybackGuardForUserSayBlacklist(userSay);
        onUserTextProcess(userSay);
    }}
    protected void releaseNonInterruptPlaybackGuardForUserSayBlacklist(String s) {{}}
    protected void onUserTextProcess(String s) {{}}
}}
"""
    decider_path = os.path.join(pkg, "Stage1BargeInDecider.java")
    decider_v1 = """package com.example.bargein;
public class Stage1BargeInDecider {
    public boolean evaluate(String userSay, int maxCodepoints) {
        if (userSay == null || userSay.isEmpty()) {
            return true;
        }
        if (userSay.length() > maxCodepoints) {
            return true; // TOO_LONG
        }
        return false;
    }
    private boolean isVetoHit(String s) { return false; }
}
"""
    proc_path = os.path.join(pkg, "TextProcessor.java")
    proc_v1 = """package com.example.bargein;
import java.text.Normalizer;
public class TextProcessor {
    public static String normalize(String text) {
        return Normalizer.normalize(text, Normalizer.Form.NFKC);
    }
}
"""
    for p, c in ((mgr_path, mgr_v1), (decider_path, decider_v1), (proc_path, proc_v1)):
        with open(p, "w", encoding="utf-8") as fp:
            fp.write(c)
    run(["git", "add", "."], td)
    run(["git", "commit", "-m", "baseline", "--no-verify"], td)

    # Introduce all 3 bad patterns from verfy Round 1
    mgr_bad = mgr_v1.replace(
        "    protected void processUserTextInput(String userSay) {\n        releaseNonInterruptPlaybackGuardForUserSayBlacklist(userSay);",
        "    private boolean lastStage1GateEnforceAuthoritative = false;\n    protected void processUserTextInput(String userSay) {\n        boolean stage1EnforceHandled = lastStage1GateEnforceAuthoritative;\n        if (!stage1EnforceHandled) {\n            releaseNonInterruptPlaybackGuardForUserSayBlacklist(userSay);\n        }",
    )
    decider_bad = decider_v1.replace(
        "        if (userSay.length() > maxCodepoints) {",
        "        boolean vetoHit = isVetoHit(userSay);\n        if (userSay.length() > maxCodepoints) {",
    )
    proc_bad = proc_v1[:-2] + """
    public static boolean isMultiAizuchi(String rawText, Integer playbackProgress) {
        if (playbackProgress != null && (playbackProgress < 15 || playbackProgress > 95)) {
            return false;
        }
        String n = Normalizer.normalize(rawText, Normalizer.Form.NFKC);
        return !n.isEmpty();
    }
}
"""
    for p, c in ((mgr_path, mgr_bad), (decider_path, decider_bad), (proc_path, proc_bad)):
        with open(p, "w", encoding="utf-8") as fp:
            fp.write(c)
    run(["git", "add", "."], td)

    # 1. guard-review diff --staged --json catches DESIGN-002, DESIGN-003, DESIGN-004
    r_rev = run([review, "diff", "--dir", td, "--staged", "--json"], td)
    data = json.loads(r_rev.stdout)
    sig_ids = {s["signal_id"] for s in data.get("design_signals", [])}
    assert "DESIGN-002-LEGACY-BYPASS" in sig_ids, f"Missing DESIGN-002: {data}"
    assert "DESIGN-003-HOTPATH-COST" in sig_ids, f"Missing DESIGN-003: {data}"
    assert "DESIGN-004-NULL-FAILOPEN" in sig_ids, f"Missing DESIGN-004: {data}"

    # 2. guard-review packet --mode code renders signals & updated checklist
    r_pkt = run([review, "packet", "--dir", td, "--staged", "--mode", "code"], td)
    assert "DESIGN-002-LEGACY-BYPASS" in r_pkt.stdout and "Non-Intrusive Legacy Paths" in r_pkt.stdout, r_pkt.stdout

    # 3. ai-guard --staged surfaces design signals as advisory WARN (does not fail --strict)
    r_stg = run([guard, "--staged", "--no-audit", "--format", "json"], td)
    stg_ids = {v["rule_id"] for v in json.loads(r_stg.stdout)["violations"]}
    assert {"DESIGN-002-LEGACY-BYPASS", "DESIGN-003-HOTPATH-COST", "DESIGN-004-NULL-FAILOPEN"} <= stg_ids, stg_ids
    r_strict = run([guard, "--staged", "--strict", "--no-audit"], td, check=False)
    assert r_strict.returncode == 0, f"Advisory design signals should not break --strict: {r_strict.stdout}"

    # 4. Positive refactored version (verfy Round 2) clears all signals
    mgr_good = mgr_v1.replace(
        "        releaseNonInterruptPlaybackGuardForUserSayBlacklist(userSay);",
        "        if (userSay == null) { return; }\n        releaseNonInterruptPlaybackGuardForUserSayBlacklist(userSay);",
    )
    decider_good = decider_v1.replace(
        "        if (userSay.length() > maxCodepoints) {",
        "        if (userSay.startsWith(\"x\")) {\n            if (isVetoHit(userSay)) { return true; }\n        }\n        if (userSay.length() > maxCodepoints) {",
    )
    proc_good = proc_v1[:-2] + """
    public static boolean isMultiAizuchi(String rawText, Integer playbackProgress) {
        if (playbackProgress == null || playbackProgress < 15 || playbackProgress > 95) {
            return false;
        }
        return rawText != null && !rawText.isEmpty();
    }
}
"""
    for p, c in ((mgr_path, mgr_good), (decider_path, decider_good), (proc_path, proc_good)):
        with open(p, "w", encoding="utf-8") as fp:
            fp.write(c)
    run(["git", "add", "."], td)
    r_rev_good = run([review, "diff", "--dir", td, "--staged", "--json"], td)
    good_sigs = json.loads(r_rev_good.stdout).get("design_signals", [])
    assert len(good_sigs) == 0, f"Refactored clean code should have 0 design signals: {good_sigs}"
' >/dev/null 2>&1
if [ $? -eq 0 ]; then
    echo "✅ PASS (DESIGN-001~004 检出历史旁路/热路径退化/Fail-Open 边界且重构后零误报)"
else
    echo "❌ FAIL (架构与热路径设计信号测试异常)"
    FAILED=$((FAILED + 1))
fi

echo -n "测试 130 [PostToolUse Diff-Only 增量扫描与编辑期设计信号 + AI-HYGIENE-001 阈值校准]: "
python3 -c '
import json, os, subprocess, tempfile

guard = os.path.abspath("'"$GUARD"'")
hook = os.path.abspath("'"$AGENT_HOOK"'")

def run(args, cwd, env=None, input_data=None, check=True):
    return subprocess.run(args, cwd=cwd, env=env, input=input_data, capture_output=True, text=True, check=check)

with tempfile.TemporaryDirectory() as td:
    ad = os.path.join(td, "audit")
    repo = os.path.join(td, "repo")
    os.makedirs(repo, exist_ok=True)
    env = dict(os.environ)
    env["AI_GUARD_AUDIT_DIR"] = ad

    run(["git", "init"], repo)
    run(["git", "config", "user.name", "test"], repo)
    run(["git", "config", "user.email", "test@example.com"], repo)

    # Tracked legacy file with a pre-existing WARN (legacy un-touched line)
    f_path = os.path.join(repo, "LegacyDecider.java")
    with open(f_path, "w", encoding="utf-8") as fp:
        fp.write("""public class LegacyDecider {
    public String oldSql() {
        return "SELECT * FROM legacy_table";
    }
    public boolean check(Integer progress) {
        return progress != null;
    }
}
""")
    run(["git", "add", "."], repo)
    run(["git", "commit", "-m", "legacy", "--no-verify"], repo)

    # 1. Edit only a clean line -> PostToolUse diff-only MUST NOT spam pre-existing SELECT *
    with open(f_path, "w", encoding="utf-8") as fp:
        fp.write("""public class LegacyDecider {
    public String oldSql() {
        return "SELECT * FROM legacy_table";
    }
    public boolean check(Integer progress) {
        if (progress == null) { return false; }
        return progress > 0;
    }
}
""")
    conv_clean = "test-conv-130-clean"
    p1 = json.dumps({
        "hookEventName": "PostToolUse",
        "conversationId": conv_clean,
        "cwd": repo,
        "toolCall": {"name": "edit_file", "args": {"Path": f_path}},
    })
    run([hook, "--client", "antigravity", "--event", "post-tool-use", "--no-audit"], repo, env=env, input_data=p1)
    r1_inv = run([hook, "--client", "antigravity", "--event", "pre-invocation"], repo, env=env, input_data=json.dumps({"conversationId": conv_clean}))
    assert json.loads(r1_inv.stdout) == {}, f"Diff-only PostToolUse should not warn on untouched SELECT *: {r1_inv.stdout}"

    # 2. Edit introducing DESIGN-004 + LESSON-007 -> PostToolUse immediately injects user_markdown & systemMessage
    with open(f_path, "w", encoding="utf-8") as fp:
        fp.write("""public class LegacyDecider {
    public String oldSql() {
        return "SELECT * FROM legacy_table";
    }
    public boolean check(String loc, Integer progress) {
        if ("ja-JP".equals(loc) && progress != null) {
            if (progress != null && (progress < 15 || progress > 95)) {
                return false;
            }
            return true;
        }
        return false;
    }
}
""")
    conv_bad = "test-conv-130-bad"
    p2 = json.dumps({
        "hookEventName": "PostToolUse",
        "conversationId": conv_bad,
        "cwd": repo,
        "toolCall": {"name": "edit_file", "args": {"Path": f_path}},
    })
    run([hook, "--client", "antigravity", "--event", "post-tool-use", "--no-audit"], repo, env=env, input_data=p2)
    r2_inv = run([hook, "--client", "antigravity", "--event", "pre-invocation"], repo, env=env, input_data=json.dumps({"conversationId": conv_bad}))
    sys2 = json.loads(r2_inv.stdout)["injectSteps"][0]["systemMessage"]
    assert "LESSON-007-LOCALE-GUARD" in sys2["systemMessage"], sys2
    assert "DESIGN-004-NULL-FAILOPEN" in sys2["systemMessage"], sys2
    assert "DESIGN-004-NULL-FAILOPEN" in sys2["metadata"]["user_markdown"], sys2
    assert "LEGACY-014-SELECT-STAR" not in sys2["systemMessage"], "Untouched line must stay silent"

    # 3. AI-HYGIENE-001 calibration: 10 substantive high-assertion @Test (>400 lines) PASS, 10 thin/numbered @Test (>400 lines) WARN
    good_big = os.path.join(td, "SubstantiveDeciderTest.java")
    methods_good = []
    for i, name in enumerate(["alpha", "beta", "gamma", "delta", "epsilon", "zeta", "eta", "theta", "iota", "kappa"]):
        pad = "\n".join(f"        int v{j} = {j};" for j in range(35))
        methods_good.append(f"""    @Test
    public void shouldHandleScenario_{name}() {{
{pad}
        Assert.assertTrue(engine.decide("{name}", 10));
        Assert.assertFalse(engine.decide("{name}", 99));
        Assert.assertEquals("OK", engine.reason("{name}"));
    }}""")
    with open(good_big, "w", encoding="utf-8") as fp:
        fp.write("import org.junit.Assert;\nimport org.junit.Test;\npublic class SubstantiveDeciderTest {\n" + "\n".join(methods_good) + "\n}\n")
    rg = run([guard, "--file", good_big, "--skip-env-check", "--no-audit", "--format", "json"], td)
    assert len(json.loads(rg.stdout)["violations"]) == 0, f"Substantive 10-test 420-line suite should pass: {rg.stdout}"

    bad_thin = os.path.join(td, "ThinNumberedTest.java")
    methods_thin = []
    for i in range(1, 11):
        pad = "\n".join(f"        int v{j} = {j};" for j in range(38))
        methods_thin.append(f"""    @Test
    public void testCase{i}() {{
{pad}
        Assert.assertTrue(engine.decide("k{i}", {i}));
    }}""")
    with open(bad_thin, "w", encoding="utf-8") as fp:
        fp.write("import org.junit.Assert;\nimport org.junit.Test;\npublic class ThinNumberedTest {\n" + "\n".join(methods_thin) + "\n}\n")
    rb = run([guard, "--file", bad_thin, "--skip-env-check", "--no-audit", "--format", "json"], td)
    vb = json.loads(rb.stdout)["violations"]
    assert any(v["rule_id"] == "AI-HYGIENE-001-TRIVIAL-TEST" for v in vb), f"Thin numbered 10-test >400 lines should warn: {vb}"
' >/dev/null 2>&1
if [ $? -eq 0 ]; then
    echo "✅ PASS (PostToolUse Diff-Only 去噪与编辑期设计信号注入准确，AI-HYGIENE-001 阈值校准生效)"
else
    echo "❌ FAIL (PostToolUse Diff-Only 或 AI-HYGIENE-001 校准测试异常)"
    FAILED=$((FAILED + 1))
fi

echo -n "测试 131 [分层单测 + 元测试 + 行内标注样本: python3 -m unittest discover -s tests/unit]: "
if (cd "$DIR/.." && python3 -m unittest discover -s tests/unit >/dev/null 2>&1); then
    echo "✅ PASS (单元测试、规则/文档/样本三方对齐与行内标注样本全绿)"
else
    echo "❌ FAIL (tests/unit 单元测试或元对齐测试失败)"
    FAILED=$((FAILED + 1))
fi

echo -n "测试 132 [文档代码同步校验 + 静态检查: guard-hygiene docs --check & ruff]: "
SYNC_OK=1
"$DIR/../bin/guard-hygiene" docs --check --dir "$DIR/.." >/dev/null 2>&1 || SYNC_OK=0
if command -v ruff >/dev/null 2>&1; then
    (cd "$DIR/.." && ruff check guard_lib tests/unit >/dev/null 2>&1) || SYNC_OK=0
fi
if [ $SYNC_OK -eq 1 ]; then
    echo "✅ PASS (rules/lessons-lint-mapping.md 与代码元数据一致且静态检查通过)"
else
    echo "❌ FAIL (规则文档未同步或 ruff 静态检查未通过)"
    FAILED=$((FAILED + 1))
fi

echo -n "测试 133 [端到端新治具: 占位桩/防删测/冻结路径/熔断器/分支与进程台账/工作区卫生/踩坑检索]: "
python3 - "$DIR/.." "$HOOK_DIR" <<'PY' >/dev/null 2>&1
import json, os, subprocess, sys, tempfile

root, hook_dir = sys.argv[1], sys.argv[2]
bin_dir = os.path.join(root, "bin")

def run(cmd, cwd, env=None, expect=0):
    r = subprocess.run(cmd, cwd=cwd, env=env, capture_output=True, text=True)
    if expect is not None and r.returncode != expect:
        raise AssertionError(f"cmd={cmd} rc={r.returncode} stdout={r.stdout} stderr={r.stderr}")
    return r

with tempfile.TemporaryDirectory() as td, tempfile.TemporaryDirectory() as audit_dir:
    env = dict(os.environ, AI_GUARD_AUDIT_DIR=audit_dir)
    run(["git", "init", "-q", "-b", "main"], td, env)
    run(["git", "config", "user.name", "Tester"], td, env)
    run(["git", "config", "user.email", "t@e.com"], td, env)
    run(["git", "config", "core.hooksPath", hook_dir], td, env)

    os.makedirs(os.path.join(td, "src/main/java"), exist_ok=True)
    os.makedirs(os.path.join(td, "src/test/java"), exist_ok=True)
    with open(os.path.join(td, "src/main/java/Demo.java"), "w") as fp:
        fp.write("public class Demo { public int f() { return 1; } }\n")
    with open(os.path.join(td, "src/test/java/DemoTest.java"), "w") as fp:
        fp.write("public class DemoTest { @Test public void t1() { assertEquals(1, new Demo().f()); } }\n")
    run(["git", "add", "-A"], td, env)
    run(["git", "commit", "-qm", "init"], td, env)

    # 1. post-checkout hook auto-registers branch, post-merge auto-closes it
    run(["git", "checkout", "-qb", "feature/ledger-e2e"], td, env)
    bl = json.loads(run([os.path.join(bin_dir, "guard-ledger"), "branch", "list", "--dir", td, "--json"], td, env).stdout)
    assert any(e["branch"] == "feature/ledger-e2e" and e["parent"] == "main" for e in bl["entries"]), bl
    run([os.path.join(bin_dir, "guard-ledger"), "branch", "check", "--dir", td], td, env)

    # 2. AI-HYGIENE-008 stub placeholder warning
    stub_file = os.path.join(td, "src/main/java/Stub.java")
    with open(stub_file, "w") as fp:
        fp.write('public class Stub { public void x() { throw new UnsupportedOperationException("not implemented"); } }\n')
    scan_out = json.loads(run([os.path.join(bin_dir, "ai-guard"), "--file", stub_file, "--skip-env-check", "--no-audit", "--format", "json"], td, env).stdout)
    assert any(v["rule_id"] == "AI-HYGIENE-008-STUB-PLACEHOLDER" for v in scan_out["violations"]), scan_out
    os.remove(stub_file)

    # 3. guard-review tests catches removed @Test & --profile auto returns light
    with open(os.path.join(td, "src/test/java/DemoTest.java"), "w") as fp:
        fp.write("public class DemoTest {}\n")
    run([os.path.join(bin_dir, "guard-review"), "tests", "--dir", td], td, env, expect=1)
    diff_out = json.loads(run([os.path.join(bin_dir, "guard-review"), "diff", "--dir", td, "--profile", "auto", "--json"], td, env).stdout)
    assert diff_out["profile"] == "light" and len(diff_out["test_regressions"]) == 1, diff_out
    run(["git", "checkout", "--", "src/test/java/DemoTest.java"], td, env)

    # 4. guard-ledger freeze + proc + guard-hygiene workspace
    run([os.path.join(bin_dir, "guard-ledger"), "freeze", "add", "demo-tests", "src/test/java/*Test.java", "--reason", "locked", "--dir", td], td, env)
    run([os.path.join(bin_dir, "guard-ledger"), "proc", "register", "dead-app", "--pid", "999999", "--dir", td], td, env)
    ws = json.loads(run([os.path.join(bin_dir, "guard-hygiene"), "workspace", "--dir", td, "--json"], td, env).stdout)["results"]["workspace"]
    assert ws["processes"]["dead_count"] == 1, ws
    run([os.path.join(bin_dir, "guard-ledger"), "proc", "clean", "--dir", td], td, env)

    # 5. Merge branch into main -> post-merge hook auto-closes feature/ledger-e2e
    with open(os.path.join(td, "src/main/java/Demo.java"), "w") as fp:
        fp.write("public class Demo { public int f() { return 2; } }\n")
    run(["git", "add", "src/main/java/Demo.java"], td, env)
    run(["git", "commit", "-qm", "feat change"], td, env)
    run(["git", "checkout", "-q", "main"], td, env)
    run(["git", "merge", "-q", "--no-ff", "feature/ledger-e2e", "-m", "merge"], td, env)
    bl2 = json.loads(run([os.path.join(bin_dir, "guard-ledger"), "branch", "list", "--dir", td, "--json"], td, env).stdout)
    assert not any(e["branch"] == "feature/ledger-e2e" for e in bl2["entries"]), bl2

    # 6. guard-audit lesson lifecycle (--applies-to / --supersede / --search / --check-stale)
    run([os.path.join(bin_dir, "guard-audit"), "--record-lesson", "DEMO-V1", "旧结论", "--applies-to", "src/main/java/Demo.java", "--repo", td], td, env)
    run([os.path.join(bin_dir, "guard-audit"), "--record-lesson", "DEMO-V2", "新结论", "--supersede", "DEMO-V1", "--applies-to", "src/main/java/Demo.java", "--repo", td], td, env)
    srch = json.loads(run([os.path.join(bin_dir, "guard-audit"), "--search", "结论", "--repo", td, "--json"], td, env).stdout)
    assert [x["tag"] for x in srch] == ["DEMO-V2"], srch
PY
if [ $? -eq 0 ]; then
    echo "✅ PASS (占位桩、防删测、轻重轨、冻结路径、分支/进程台账、工作区卫生与踩坑检索全链路通过)"
else
    echo "❌ FAIL (新治具端到端集成测试失败)"
    FAILED=$((FAILED + 1))
fi

echo "=================================================="
if [ $FAILED -eq 0 ]; then
    echo "🎉 全部 133 项测试通过！ai-guard v3.1 规则与治具引擎工作完全正常。"
    exit 0
else
    echo "⚠️ 共有 $FAILED 项测试失败！"
    exit 1
fi
