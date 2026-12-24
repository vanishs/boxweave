"""Discover canonical assets from the index and skill metadata."""
import re
import unicodedata
from pathlib import Path

from .common import HarnessError, repo_path

LINK = re.compile(r"\[[^\]]+\]\(([^)\s]+)\)")
TOKEN = re.compile(r"[a-z0-9]+")
STOP = {"a", "an", "the", "and", "or", "to", "of", "for", "after", "in", "with", "from",
        "boxweave", "what", "s", "is", "are", "be", "do", "does", "not", "my", "me",
        "please", "how", "can", "you", "it", "this", "that", "good", "find", "explain",
        "means", "want", "need", "needs", "use", "using", "execute"}


# Client-facing names changed in P7.1; evidence IDs deliberately stay stable.
# Historical dev/skills paths retain their original bodies and names.
SKILL_RENAMES = {
    "box-development": "boxweave-dev-environment",
    "mcp-development": "boxweave-mcp-development",
    "verification": "boxweave-verification",
    "ci-optimization": "boxweave-ci-optimization",
    "task-resume": "boxweave-task-resume",
    "bdh-optimize": "boxweave-bdh-optimization",
}
SKILL_STABLE_IDS = {new: "skill." + old for old, new in SKILL_RENAMES.items()}


def skill_asset_id(name):
    return SKILL_STABLE_IDS.get(name, "skill." + name)


def current_skill_path(path):
    """Resolve renamed canonical/Claude paths, not historical dev/skills."""
    parts = path.split("/")
    if len(parts) >= 3 and parts[:2] in ([".agents", "skills"], [".claude", "skills"]):
        parts[2] = SKILL_RENAMES.get(parts[2], parts[2])
    return "/".join(parts)


def tokens(text):
    return set(TOKEN.findall(unicodedata.normalize("NFKC", text).casefold())) - STOP


def domain_rules(root):
    from .records import read_json
    data = read_json(repo_path(root, "dev/context_domains.json"))
    if not isinstance(data, dict) or data.get("schema_version") != 1 or not isinstance(data.get("domains"), dict):
        raise HarnessError("Invalid context domains")
    domains = data["domains"]
    for path, words in domains.items():
        if not isinstance(words, str) or repo_path(root, path).relative_to(root.resolve()).as_posix() != path:
            raise HarnessError("Invalid context domain")
    return domains


def assets(root, findings=None):
    items = {}
    for line in repo_path(root, "dev/INDEX.md").read_text(encoding="utf-8").splitlines():
        if not line.startswith("|"):
            continue
        cells = [cell.strip() for cell in line.strip("|").split("|")]
        if len(cells) != 4 or not re.fullmatch(r"[a-z][a-z0-9-]*(\.[a-z0-9-]+)+", cells[0]):
            continue
        asset_id, summary, links, state = cells
        if asset_id in items:
            raise HarnessError(f"Duplicate asset ID: {asset_id}")
        paths = []
        for href in LINK.findall(links):
            if "://" in href or href.startswith("#"):
                continue
            path = repo_path(root, "dev/" + href.split("#")[0])
            if not path.is_file():
                if findings is None:
                    raise HarnessError(f"Missing asset: {asset_id}: {href}")
                findings.append({"id": asset_id, "path": path.relative_to(root.resolve()).as_posix(),
                                 "reason": "MISSING_ASSET"})
                continue
            paths.append(path.relative_to(root.resolve()).as_posix())
        if not paths:
            if findings is None:
                raise HarnessError(f"No local reference: {asset_id}")
            if not any(row["id"] == asset_id for row in findings):
                findings.append({"id": asset_id, "path": None, "reason": "NO_LOCAL_REFERENCE"})
        items[asset_id] = {"id": asset_id, "summary": summary, "paths": paths, "status": state}
    if not items:
        raise HarnessError("No assets in dev/INDEX.md")
    canonical = {item["id"]: p for item in items.values() for p in item["paths"]
                 if p.startswith(".agents/skills/") and p.endswith("/SKILL.md")}
    unavailable = {row["id"] for row in (findings or [])
                   if row["path"] and row["path"].startswith(".agents/skills/")
                   and row["path"].endswith("/SKILL.md")}
    for directory in (".agents/skills", "dev/skills"):
        for skill in sorted((root / directory).glob("*/SKILL.md")):
            if not skill.resolve().is_relative_to(root.resolve()):
                raise HarnessError("Skill path leaves repository")
            asset_id = skill_asset_id(skill.parent.name)
            path = skill.relative_to(root).as_posix()
            # The original body is retained at its original path for explicit
            # historical consumers, but is not loaded during normal discovery.
            if directory == "dev/skills" and asset_id in unavailable:
                continue
            if directory == "dev/skills" and asset_id in canonical:
                if path not in items[asset_id]["paths"]:
                    raise HarnessError(f"Unregistered legacy alias: {asset_id}")
                continue
            if directory == "dev/skills" and asset_id in items:
                if items[asset_id]["status"].lower() == "deprecated":
                    continue
            name, description = skill_header(skill)
            if name != skill.parent.name:
                raise HarnessError(f"Invalid skill header: {skill.parent.name}")
            asset_id = skill_asset_id(name)
            path = skill.relative_to(root).as_posix()
            if directory == ".agents/skills":
                if name in SKILL_RENAMES:
                    raise HarnessError(f"Obsolete canonical skill name: {name}")
                canonical[asset_id] = path
            if asset_id in items:
                if path not in items[asset_id]["paths"]:
                    raise HarnessError(f"Skill index mismatch: {asset_id}")
            else:
                items[asset_id] = {"id": asset_id, "summary": description, "paths": [path],
                                   "status": "Candidate"}
            if asset_id not in canonical or canonical[asset_id] == path:
                items[asset_id]["description"] = description
            if asset_id in canonical:
                items[asset_id]["canonical_path"] = canonical[asset_id]
    return [item for item in items.values() if item["paths"] and item["id"] not in unavailable]


def skill_header(skill):
    """Read only the small metadata block; support simple scalar/folded metadata.

    This is intentionally a bounded subset, not a general YAML implementation.
    Unsupported name/description syntax is diagnosed rather than guessed.
    """
    fields = {}
    with skill.open(encoding="utf-8") as stream:
        if stream.readline(8193).strip() != "---":
            raise HarnessError(f"Invalid skill header: {skill.parent.name}")
        current = None
        for _ in range(64):
            line = stream.readline(8193)
            if not line or len(line) > 8192:
                break
            if line.strip() == "---" and not line[0].isspace():
                name, desc = fields.get("name", ""), fields.get("description", "")
                if re.fullmatch(r"[a-z0-9-]+", name) and desc:
                    return name, desc
                break
            if line.startswith((" ", "\t")):
                if current == "description" and fields.get(current) is not None:
                    fields[current] = (fields[current] + " " + line.strip()).strip()
                continue
            match = re.match(r"([a-zA-Z][a-zA-Z0-9_-]*):\s*(.*?)\s*$", line)
            if not match:
                current = None
                continue
            current, value = match.groups()
            if current not in ("name", "description"):
                continue
            if current in fields:
                raise HarnessError(f"Duplicate skill metadata: {current}")
            if value in (">", ">-", ">+", "|", "|-", "|+"):
                fields[current] = ""
            else:
                if value.startswith(('"', "'")):
                    if len(value) < 2 or value[-1] != value[0]:
                        raise HarnessError(f"Unsupported skill scalar: {current}")
                    value = value[1:-1]
                if value.startswith(("[", "{", "&", "*", "!")):
                    raise HarnessError(f"Unsupported skill scalar: {current}")
                fields[current] = value
    raise HarnessError(f"Invalid or unsupported skill header: {skill.parent.name}")


def register(parser):
    parser.add_argument("--path", action="append", default=[])
    parser.add_argument("--query", default="")
    parser.add_argument("--limit", type=int, default=8)
    parser.add_argument("--all", action="store_true")
    parser.add_argument("--compact", action="store_true", help="Return bounded asset IDs and paths")


# Shared destinations for task-oriented bilingual phrases and concepts.
USAGE_ROUTE = ("skill.boxweave-usage", "knowledge.user-guide")
VOLUME_USAGE_ROUTE = ("skill.boxweave-usage", "knowledge.mcp-contracts", "knowledge.user-guide")
ARTIFACT_HANDOFF_ROUTE = ("knowledge.artifact-handoff", "skill.boxweave-usage")
MCP_DEVELOPMENT_ROUTE = ("skill.mcp-development", "knowledge.mcp-contracts", "tool.mcp-acceptance")
CI_OPTIMIZATION_ROUTE = ("skill.ci-optimization", "tool.ci-run-report", "tool.ci-read-metrics")
ENGINEERING_SPECIALISTS = {"skill.mcp-development", "skill.ci-optimization"}

# Task-oriented bilingual phrases. The index remains the single source of paths.
# A phrase boost is a navigation hint, not permission or automatic skill execution.
ROUTES = (
    (("ci-optimization", "ci optimization", "ci/cd optimization", "ci优化", "ci 优化", "ci/cd优化", "ci/cd 优化", "ci效率优化", "ci性能优化"), CI_OPTIMIZATION_ROUTE),
    (("mcp-development", "mcp development", "mcp接口研发", "mcp工具研发"), MCP_DEVELOPMENT_ROUTE),
    (("boxweave-diagnostics", "boxweave diagnostics", "boxweave 故障诊断", "boxweave故障诊断"), ("skill.boxweave-diagnostics", "knowledge.maintenance", "knowledge.operations")),
    (("boxweave-usage", "boxweave usage", "boxweave 使用指南", "boxweave使用指南"), ("skill.boxweave-usage", "knowledge.user-guide", "knowledge.product-overview")),
    (("ci failure", "failed ci", "测试失败", "ci失败", "持续集成失败"), ("skill.verification", "tool.ci-run-report", "tool.ci-native-inputs")),
    (("ci native preflight", "native preflight", "ci 原生预检", "ci原生预检", "原生离线预检"),
     ("tool.ci-native-inputs", "skill.verification")),
    (("ci失败日志", "ci日志", "ci log", "job log", "失败的job", "失败步骤", "run report"), ("tool.ci-run-report", "skill.verification")),
    (("artifact host delivery", "artifact handoff", "artifact-export-local", "artifact_apply export_local", "artifact 主机交付", "artifact 交付", "artifact导出到主机", "产物交付到主机"), ARTIFACT_HANDOFF_ROUTE),
    (("source transfer", "file upload", "transfer resume", "源码传输", "文件上传", "断点续传", "文件复制", "原生传输", "文件传输"), ("skill.box-development", "tool.native-transfer", "knowledge.mcp-contracts")),
    (("lab tools", "lab_tools", "nested lab tools", "nested lab helpers", "实验室工具", "嵌套实验工具"),
     ("tool.lab-identity", "skill.box-development", "tool.lab-delivery")),
    (("checkout-status", "checkout status"), ("tool.lab-identity", "skill.box-development")),
    (("wait_ready", "wait-ready", "guest readiness", "就绪证明", "实验室就绪"),
     ("tool.lab-ready", "skill.box-development")),
    (("transfer_progress", "transfer progress", "saved transfer receipt", "lab receipt",
      "saved receipt classifier", "传输回执", "传输进度"),
     ("tool.lab-delivery", "tool.native-transfer", "skill.box-development")),
    (("box_activity_get", "activity page", "saved activity page", "活动页", "实验室活动"),
     ("tool.lab-activity", "skill.box-development")),
    (("nft isolation", "packet isolation", "table name isolation", "isolation pass",
      "隔离判定", "nft表名"),
     ("tool.lab-harness", "skill.box-development")),
    (("chmod then reverify", "chmod reverify", "delivery mode", "guest file mode",
      "交付后权限", "交付模式"),
     ("tool.lab-identity", "tool.lab-delivery")),
    (("check census", "检查普查", "check runs", "check-runs", "ci check summary", "ci 检查汇总", "ci检查汇总"),
     ("tool.ci-schedule", "skill.verification")),
    (("unknown unlock acceptance", "unknown unlock test", "nested unlock", "unknown 解锁验收", "unknown解锁验收", "嵌套解锁验收"),
     ("tool.lab-unknown-unlock", "tool.lab-activity", "skill.box-development")),
    (("released unknown", "unknown history", "reviewed_released", "read_evidence", "已解锁 unknown", "解锁后回执"),
     ("tool.lab-activity", "tool.lab-delivery", "knowledge.operations")),
    (("mcp catalog diff", "mcp wording", "mcp description diff", "mcp 描述对比", "mcp描述对比", "mcp 文案对比"),
     ("tool.mcp-catalog-diff", "skill.mcp-development")),
    (("candidate pin", "candidate-pin", "lab pin", "expect-build-commit",
      "build-info commit", "checkout missing", "checkout dirty", "dirty checkout",
      "wrong_commit", "identity match", "file identity", "候选钉", "检出状态", "构建身份"),
     ("tool.lab-identity", "skill.box-development")),
    (("head rebind", "installed commit", "hosted digest", "已安装提交", "托管摘要"),
     ("tool.lab-delta", "tool.lab-identity", "skill.box-development")),
    (("nested BoxWeave", "nested boxweave", "BoxWeave-on-BoxWeave",
      "boxweave-on-boxweave", "nested test results", "nested BoxWeave results",
      "嵌套 boxweave", "嵌套boxweave", "嵌套测试结果"),
     ("knowledge.nesting", "skill.box-development")),
    (("host_apparmor", "apparmor_profile", "host apparmor", "nested apparmor",
      "host_status apparmor", "嵌套 apparmor", "嵌套apparmor"),
     ("skill.boxweave-diagnostics", "knowledge.nesting", "knowledge.mcp-contracts")),
    (("mcp nesting", "mcp nested", "mcp 嵌套", "mcp嵌套"),
     ("knowledge.mcp-contracts", "knowledge.nesting")),
    (("nested host setup", "empty nested host", "lab image", "lab build",
      "嵌套主机", "实验室镜像", "实验室构建"),
     ("tool.nested-host", "skill.box-development")),
    (("install reseal", "lab install", "copied binary", "安装重封", "复制二进制"),
     ("tool.lab-install", "skill.box-development")),
    (("nanny accept", "nanny acceptance", "host prep lab", "保姆验收", "主机准备验收"),
     ("tool.nanny-accept", "skill.box-development")),
    (("INSTALL_MISSING_SERVICE_IDENTITY", "lab service identity",
      "service identity prep", "exact-new-layout-v2", "dedicated boxweave account",
      "服务身份准备", "布局v2服务身份"),
     ("tool.lab-service-identity", "skill.box-development")),
    (("inner mcp", "inner-mcp", "inner token", "inner-token", "token-receipt",
      "keep-output", "keep output", "内层MCP", "内层mcp", "内层令牌", "保留输出"),
     ("tool.inner-mcp", "skill.box-development")),
    (("lab inventory", "evidence pack", "box_file_list", "complete false",
      "unknown_blocker", "output_pending", "request_interrupted",
      "交付计划", "证据包", "库存清单"),
     ("tool.lab-delivery", "skill.box-development")),
    (("receiver preflight", "reboot survival", "接收方预检", "重启存活"),
     ("tool.lab-preflight", "skill.box-development")),
    (("transfer-resume", "transfer-status", "transfer-upload", "传输续传"),
     ("tool.native-transfer", "tool.lab-delivery", "skill.box-development")),
    (("attention_complete", "saved activity", "活动完整"),
     ("tool.lab-activity", "skill.box-development")),
    (("cancelled check", "not_scheduled", "not scheduled", "未调度检查"),
     ("tool.ci-schedule", "skill.verification")),
    (("matrix row", "harness matrix", "矩阵行"),
     ("tool.lab-harness", "skill.box-development")),
    (("mode mismatch", "chmod guest", "权限不匹配"),
     ("tool.lab-identity", "tool.lab-delivery")),
    (("script-first", "script first bob", "脚本优先"),
     ("skill.box-development", "tool.lab-delivery")),
    (("exact-owned-lab", "upgrade reseal", "升级重封", "安装计划实验室"),
     ("tool.lab-install", "skill.box-development")),
    (("exact-installed-lab", "inner token receipt", "bob_inner_token",
      "内层回环", "保留标准输出"),
     ("tool.inner-mcp", "tool.nested-host")),
    (("exact-nesting-host", "exact-nested-lab", "嵌套主机准备"),
     ("tool.nested-host", "skill.box-development")),
    (("chmod_then_reverify", "delivery followup", "交付后续"),
     ("tool.lab-delivery", "tool.lab-identity")),
    (("就绪超时", "wait ready timeout", "readiness timeout"),
     ("tool.lab-ready", "skill.box-development")),
    (("活动游标", "activity cursor"),
     ("tool.lab-activity", "skill.box-development")),
    (("stacked base", "not_yet_visible", "ci schedule", "取消的检查"),
     ("tool.ci-schedule", "skill.verification")),
    (("bob catalog", "lab tools catalog"),
     ("tool.bob", "tool.lab-identity", "skill.box-development")),
    (("guest exit nonzero", "guest_exit_code", "访客退出码"),
     ("tool.lab-delivery", "skill.box-development")),
    (("原操作等待", "original operation wait", "saved operation wait"),
     ("tool.lab-delivery", "skill.box-development")),
    (("resume task", "task resume", "task handoff", "interrupted task", "任务中断", "继续开发", "任务接续", "跨会话", "交接任务"), ("skill.task-resume", "knowledge.checkpoint", "knowledge.operations")),
    (("operation output", "原始operation", "操作输出", "原始操作", "操作恢复", "resource_busy", "unknown operation"), ("knowledge.operations", "skill.task-resume")),
    (("upgrade install", "install upgrade", "安装升级", "升级安装", "升级失败", "安装失败"), ("knowledge.maintenance", "skill.box-development", "module.install")),
    (("box user metadata", "user_metadata", "user_metadata_filter", "instance-local metadata", "box 元数据", "box用户元数据", "原生用户元数据", "容器元数据"),
     ("knowledge.mcp-contracts", "skill.boxweave-usage", "knowledge.user-guide")),
    (("schema evolution", "boxweave schema migration", "schema migration pair", "schema 演进", "数据库 schema 演进", "数据库迁移"),
     ("knowledge.schema-evolution", "knowledge.maintenance", "skill.verification")),
    (("mcp file contract", "mcp文件合同", "mcp文件契约", "mcp工具参数"), ("knowledge.mcp-contracts", "tool.native-transfer")),
    (("documentation audit", "文档审计", "文档链接检查"), ("tool.doc-audit",)),
    (("release version", "版本发布", "发布版本"), ("knowledge.release",)),
    (("go version", "go版本", "工具链版本", "开发环境"), ("skill.box-development", "knowledge.developer-start")),
)


# Compositional task concepts, not whole prompt templates. A route requires
# the relevant engineering concepts together; isolated generic words do not
# imply a task. Exact existing routes remain stable.
CONCEPTS = (
    ((r"\b(?:volume_list|volume_apply|volume_backup)\b",
      r"\b(?:files?|backups?|file_(?:create|mkdir|import|export)|backup_(?:create|delete)|export|import|read|portability)\b|文件|备份|导出|导入"),
     VOLUME_USAGE_ROUTE),
    ((r"\b(?:independent\s+(?:filesystem\s+)?volumes?|detached\s+volumes?)\b|独立卷",
      r"\b(?:files?|backups?|portab\w*|export\w*|import\w*)\b|文件|备份|导出|导入"),
     VOLUME_USAGE_ROUTE),
    ((r"(?<![a-z0-9_])(?:artifact_read|artifacts?)(?![a-z0-9_])|产物|制品",
      r"\b(?:download\w*|recipient\w*)\b|下载|接收方"),
     ARTIFACT_HANDOFF_ROUTE),
    ((r"\bbox(?:es)?\b|容器",
      r"\b(?:my|our|own|owned)\b|我的|我们的|自有|自己的",
      r"\b(?:app(?:lication)?s?|workloads?|data)\b|应用|业务|数据",
      r"\b(?:files?|upload\w*|transfer\w*|copy)\b|文件|上传|传输|复制"),
     ("skill.boxweave-usage", "tool.native-transfer", "knowledge.user-guide")),
    ((r"\bboxweave\b",
      r"\bskills?\b|技能",
      r"\b(?:list|install\w*|update\w*|cop(?:y|ied|ies)|distribution|out\s+of\s+date|provenance|revision)\b|列出|安装|更新|分发|过时|副本|来源|源码版本"),
     ("knowledge.skill-distribution",)),
    ((r"\bbox(?:es)?\b|容器",
      r"\b(?:owned|guest|linux|mcp)\b|自有|所属|来宾",
      r"\b(?:list|create|reuse|inspect|manage|start|stop)\b|创建|列出|复用|管理|查看|启动|停止"),
     USAGE_ROUTE),
    ((r"\bbox(?:es)?\b|容器",
      r"\b(?:my|our|own|owned)\b|我的|我们的|自有|自己的",
      r"\b(?:volumes?|memory|cpu|disk|storage|snapshots?|backups?)\b|独立卷|内存|磁盘|存储|快照|备份",
      r"\b(?:add|change|resize|allocate|attach|detach|manage|creat\w*)\b|新增|修改|调整|创建|挂载|分配"),
     USAGE_ROUTE),
    ((r"\b(?:boxweave|box(?:es)?|linux\s+workspace)\b|容器|Linux工作区",
      r"\b(?:my|our|own)\s+(?:own\s+)?(?:(?!box(?:es)?\b)[a-z]+\s+){0,2}(?:app(?:lication)?s?|workloads?|projects?|services?|software|data|ci\s+pipeline)\b|(?:我的|我们的|自己的)(?:应用|业务|项目|服务|数据|流水线)"),
     USAGE_ROUTE),
    ((r"\bboxweave\b",
      r"\b(?:what\s+is|what\s+can|able\s+to|capabilit\w*|limits?|use\s+cases?|product\s+usage)\b|是什么|能做什么|能力|用途|限制"),
     ("skill.boxweave-usage", "knowledge.product-overview", "knowledge.user-guide")),
    ((r"\b(?:boxweave|box(?:es)?)\b|容器",
      r"\b(?:volumes?|snapshots?|backups?|clon\w*)\b|独立卷|快照|备份|克隆",
      r"\b(?:choos\w*|protect\w*|preserv\w*|restor\w*|data)\b|选择|保护|保留|恢复|数据"),
     USAGE_ROUTE),
    ((r"\bvolumes?\b|独立卷",
      r"\bsnapshots?\b|快照",
      r"\bbackups?\b|备份",
      r"\b(?:choos\w*|protect\w*|preserv\w*|restor\w*|data)\b|选择|保护|保留|恢复|数据"),
     USAGE_ROUTE),
    ((r"\b(?:ci|workflow|pipeline|job|actions)\b|流水线|持续集成",
      r"\b(?:fail\w*|red|nonzero|error\w*|log\w*|timed\s+out|time\s+out|timeout\w*)\b|失败|报错|挂了|变红|超时"),
     ("tool.ci-run-report", "skill.verification")),
    ((r"\bbox(?:es)?\b|开发容器|容器",
      r"\b(?:patch|file\w*|binary|artifact\w*|upload\w*|transfer\w*|copy|sync\w*)\b|补丁|文件|同步|传输"),
     ("skill.box-development", "tool.native-transfer", "knowledge.mcp-contracts")),
    ((r"\b(?:operation|receipt|acknowledg\w*|stderr|stdout)\b|回执|操作|输出",
      r"\b(?:recover\w*|lost|unread|previous|original|resume)\b|找回|之前|重连|未读|恢复|中断|原始"),
     ("knowledge.operations", "skill.task-resume")),
    ((r"\b(?:worktree|workspace|session|handoff|agent)\b|工作区|会话|代理|任务",
      r"\b(?:dirty|unfinished|interrupt\w*|resume|continue|lost)\b|脏|接着|接续|重连|中断|交接"),
     ("skill.task-resume", "knowledge.checkpoint", "knowledge.operations")),
    ((r"\b(?:go|compiler|toolchain)\b|编译器|工具链",
      r"\b(?:version|mismatch|minimum|prerequisite\w*|old|require\w*)\b|版本|太旧|前置|要求|不符"),
     ("skill.box-development", "knowledge.developer-start")),
    # Installed retirement acceptance is a maintenance/development task,
    # not generic software removal. Require target or scoped PR/phase,
    # retirement subject, and verification intent together.
    ((r"\b(?:boxweave|controller|pr\s*#?\s*\d+|p\d+(?:\.\d+)+)\b|控制器",
      r"\b(?:uninstall\w*|retirement|retire)\b|卸载|退役",
      r"\b(?:acceptance|verif\w*|test\w*|validat\w*)\b|验收|验证|测试|检查"),
     ("knowledge.maintenance", "skill.box-development", "skill.verification")),
    ((r"\b(?:controller|install\w*|upgrade)\b|控制器|安装",
      r"\b(?:upgrade|updat\w*|forward|existing)\b|更新|升级"),
     ("knowledge.maintenance", "skill.box-development")),
    ((r"\b(?:markdown|document\w*|readme)\b|文档",
      r"\b(?:link\w*|anchor\w*|audit|broken)\b|链接|锚点"),
     ("tool.doc-audit",)),
    ((r"\b(?:pr|pull\s+request)\b|合并请求",
      r"\b(?:verif\w*|validat\w*|proof|acceptance\s+(?:evidence|review))\b|验收|验证"),
     ("skill.verification", "verification.acceptance", "tool.ci-run-report")),
    ((r"\bmcp\b", r"\b(?:parameter\w*|schema\w*|contract\w*|argument\w*)\b|参数|契约|模式"),
     ("knowledge.mcp-contracts", "knowledge.mcp-connect")),
    ((r"\b(?:stable|distribution|version|build|candidate|package)\b|正式版|稳定版",
      r"\b(?:release|publish\w*|prepare)\b|发布"),
     ("knowledge.release", "knowledge.maintenance")),
)


# A live infrastructure symptom is distinct from a CI/test failure, ordinary
# transfer, or a request to recover a receipt. Require product context and a
# relevant symptom/diagnostic subject together, not the word "box" alone.
PRODUCT_TARGET = r"\b(?:boxweave|box(?:es)?|controller)\b|容器|控制器"
LIVE_SYMPTOM = (r"\b(?:unreachable|not\s+(?:ready|reachable|working|listening)|"
                r"cannot\s+(?:be\s+)?(?:reach\w*|connect\w*|start\w*|read\w*|access\w*)|"
                r"refus\w*|mismatch\w*|missing|stale|unknown|stuck|unavailable|"
                r"diagnos\w*|investigat\w*|troubleshoot\w*)\b|"
                r"未就绪|无法|连不上|不通|拒绝|异常|故障|不一致|缺失|未知|卡住|诊断|排查|调查")
DIAGNOSTIC_CONCEPTS = (
    ((PRODUCT_TARGET, LIVE_SYMPTOM,
      r"\b(?:port\s+forward\w*|peer\w*|network|connectiv\w*|listener\w*)\b|端口转发|网络|连通|连接|监听"),
     ("skill.boxweave-diagnostics", "knowledge.network")),
    ((PRODUCT_TARGET, LIVE_SYMPTOM,
      r"\b(?:readiness|ready|capacity|quota|storage|volumes?|staging|stage_capacity|guest|operation|exec|service|file\w*)\b|就绪|容量|配额|存储|独立卷|资源|操作|传输|服务|文件|上传"),
     ("skill.boxweave-diagnostics", "knowledge.operations")),
    ((PRODUCT_TARGET,
      r"\b(?:doctor|recover|host_status)\b|健康检查|安装诊断",
      r"\b(?:health|investigat\w*|diagnos\w*|inspect\w*|check\w*)\b|健康|诊断|调查|检查"),
     ("skill.boxweave-diagnostics", "knowledge.maintenance")),
    ((PRODUCT_TARGET, LIVE_SYMPTOM,
      r"\b(?:schema\w*|cache\w*|catalog|version|host_status|tools/list)\b|缓存|版本|接口|工具定义|参数"),
     ("skill.boxweave-diagnostics", "knowledge.mcp-contracts", "knowledge.mcp-connect")),
)


# Contract engineering needs explicit development or compatibility-review
# intent. Ordinary schema lookup and live cache mismatch are not development.
MCP_INTERFACE = r"\bmcp\b|tools/list|internal/control"
# A schema/contract or implementation target is stronger than the mere
# presence of "tool" or "parameter" in a user's resource operation.
CONTRACT_SUBJECT = (r"\b(?:schemas?|contracts?|annotations?|catalog|compatib\w*|"
                    r"typed\s+(?:refus\w*|errors?)|sdk|handlers?|registration)\b|"
                    r"接口|契约|兼容|模式定义|类型化错误|注册|处理器")
INTERFACE_EDIT = (r"\b(?:change|modify|implement|design|develop|add|remove|rename|"
                  r"regenerate|refactor|extend)\b|修改|新增|删除|调整|设计|实现|重构|生成|研发")
MCP_DEVELOPMENT_CONCEPTS = (
    ((MCP_INTERFACE, CONTRACT_SUBJECT, INTERFACE_EDIT),
     MCP_DEVELOPMENT_ROUTE),
    ((MCP_INTERFACE,
      r"\b(?:tools?|parameters?|arguments?|responses?)\b|工具|参数|返回",
      r"\b(?:new\s+(?:tool|field|parameter|argument|mode)|optional\s+field|"
      r"registered\s+tool|public\s+api)\b|新(?:工具|字段|参数|模式)|可选字段|公开接口",
      INTERFACE_EDIT),
     MCP_DEVELOPMENT_ROUTE),
    ((MCP_INTERFACE,
      r"\b(?:review\w*|assess\w*|compar\w*|evaluat\w*)\b|审查|评估|对比",
      r"\b(?:compatib\w*|breaking\s+changes?|contract\s+delta)\b|兼容性|契约变化|破坏性变更"),
     ("skill.mcp-development", "knowledge.mcp-contracts")),
)


# CI efficiency requires an actual CI subject and a measurable optimization
# goal, not general workflow advice or a generic request to fix a failed job.
CI_SUBJECT = r"\b(?:ci(?:/cd)?|github\s+actions|continuous\s+integration|build\s+pipeline)\b|持续集成|构建流水线"
CI_COST = (r"\b(?:costs?|latency|duration|timings?|time(?!\s+out\b)|slow\w*|efficien\w*|performance|"
           r"runner.minutes?|queue\w*|critical\s+path|duplicat\w*|repeated\s+builds?|"
           r"build\s+reuse|cache\w*|api\s+(?:calls?|reads?)|transfer\s+bytes)\b|"
           r"耗时|时长|时间|成本|效率|性能|排队|重复构建|缓存|复用|关键路径|限流|调用量|太慢")
CI_IMPROVE = (r"\b(?:reduc\w*|optimi[sz]\w*|improv\w*|speed\s+up|compar\w*|"
              r"measur\w*|profil\w*|analy[sz]\w*|audit\w*|why|bottleneck\w*)\b|"
              r"优化|减少|降低|加速|对比|测量|分析|审查|瓶颈|为什么")
CI_OPTIMIZATION_CONCEPTS = (
    ((CI_SUBJECT, CI_COST, CI_IMPROVE),
     CI_OPTIMIZATION_ROUTE),
    ((CI_SUBJECT,
      r"\b(?:slow|too\s+long|taking\s+forever)\b|太慢|耗时过长|排队过久"),
     CI_OPTIMIZATION_ROUTE),
)

# A direct metric query needs the existing observation tool, not another
# skill. Rate-limit observations and cache correctness are separate from
# a request to optimize cost or speed.
CI_OBSERVATION_CONCEPTS = (
    ((CI_SUBJECT, CI_COST,
      r"\b(?:how\s+(?:much|long|many)|what\s+is|show|report)\b|多少|多久|查看|查询|统计"),
     ("tool.ci-run-report", "tool.ci-read-metrics")),
    ((CI_SUBJECT,
      r"\bapi\b|接口",
      r"\b(?:rate\s+limit\w*|throttl\w*)\b|限流"),
     ("tool.ci-run-report", "tool.ci-read-metrics")),
    ((CI_SUBJECT,
      r"\b(?:cache\w*|reuse)\b|缓存|复用",
      r"\b(?:correctness|integrity|validity)\b|正确性|完整性|有效性"),
     ("skill.verification", "tool.ci-run-report")),
)


def external_target(query):
    """Conservative explicit foreign-target hint for unscoped free text.

    Not general intent detection. Keep explicit local paths and mixed/local
    tasks, including work on a user's own application in BoxWeave.
    """
    q = unicodedata.normalize("NFKC", query).casefold()
    if re.search(r"\b(?:unrelated\s+to|not\s+(?:an?\s+)?)\s*boxweave"
                 r"(?:\s+(?:controller|server|repository|project))?\s*[.!?。！]?\s*$"
                 r"|与\s*boxweave\s*无关", q):
        return True
    return not re.search(r"\bboxweave\b", q) and bool(re.search(
        r"\b(?:another|different|unrelated|other)\s+(?:\w+\s+){0,2}"
        r"(?:repository|repo|project|server|controller)\b|(?:另一个|其他|无关的)项目", q))


def optimization_lookup(query):
    """Recognize complete lookup phrases, never infer permission from a prefix."""
    text = unicodedata.normalize("NFKC", query).strip().casefold().rstrip("。.!").strip()
    clauses = [part.strip() for part in re.split("[,;:]", text)]
    if clauses[0] not in ("bdh优化", "bdh 优化", "bdh optimization"):
        return None
    hint = {}
    for clause in clauses[1:]:
        if clause in ("只调查不修改", "只调查", "仅调查", "只读", "不修改", "investigate only", "read-only"):
            hint["constraint"] = "READ_ONLY"
        elif "focus" not in hint and re.fullmatch(
                r"(?:只针对|仅限|只优化)\s*(?:bob|bdh|skills?|工具|文档)"
                r"|(?:bob|bdh|skills?|tools|docs) only|重点降低\s*token\s*消耗|reduce token usage", clause):
            hint["focus"] = clause
        else:
            return None
    return hint


def duodiscover_lookup(query):
    """Recognize the independent DuoDiscover lookup. Never infer a BDH request."""
    text = unicodedata.normalize("NFKC", query).strip().casefold().rstrip("。.!").strip()
    clauses = [part.strip() for part in re.split("[,;:]", text)]
    if clauses[0] not in ("duodiscover", "duodiscover优化", "duodiscover 优化", "duodiscover optimization"):
        return None
    hint = {}
    for clause in clauses[1:]:
        if clause in ("只调查不修改", "只调查", "仅调查", "只读", "不修改", "investigate only",
                      "read-only", "status", "状态"):
            hint["constraint"] = "READ_ONLY"
        else:
            return None
    return hint


def route_scores(query):
    normalized = unicodedata.normalize("NFKC", query).casefold()
    # The optimizer has an independent explicit-only lookup below; its name
    # is not evidence of a CI optimization goal in an explanatory question.
    normalized = re.sub(r"\bbdh\s+optimization\b|bdh优化", "", normalized)
    normalized = re.sub(r"\bduo\s*discover(?:\s+optimization)?\b|duodiscover优化", "", normalized)
    # Long/specific phrases win over shorter overlapping phrases.
    scores = {}
    for phrases, ids in ROUTES:
        matches = [p for p in phrases if (p in normalized if any(ord(x) > 127 for x in p)
                   else re.search(r"(?<![a-z0-9])" + re.escape(p) + r"(?![a-z0-9])", normalized))]
        if matches:
            weight = 100 + max(map(len, matches))
            for i, asset_id in enumerate(ids):
                scores[asset_id] = max(scores.get(asset_id, 0), weight - 20 * i)
    for priority, concepts in ((95, CONCEPTS), (120, DIAGNOSTIC_CONCEPTS),
                               (140, MCP_DEVELOPMENT_CONCEPTS), (130, CI_OPTIMIZATION_CONCEPTS),
                               (110, CI_OBSERVATION_CONCEPTS)):
        for patterns, ids in concepts:
            if all(re.search(pattern, normalized) for pattern in patterns):
                for i, asset_id in enumerate(ids):
                    scores[asset_id] = max(scores.get(asset_id, 0), priority - 20 * i)
    # Product workload transfer is not development of BoxWeave. Retain the
    # useful transfer/contract paths; source/development intent still keeps
    # its independent route. This is not a restriction on actual tools.
    if ("skill.boxweave-usage" in scores or "skill.boxweave-diagnostics" in scores):
        if not re.search(r"\b(?:source|patch|develop\w*|build\w*)\b|源码|补丁|开发|构建",
                         normalized):
            scores.pop("skill.box-development", None)
        if "skill.boxweave-usage" in scores and "tool.native-transfer" in scores:
            scores["skill.boxweave-usage"] = max(scores["skill.boxweave-usage"], 115)
    # Mixed correctness/cost requests retain both. Inspect the actual failure
    # first when an independent failure route is present, without treating
    # optimization as permission to weaken or rerun the check.
    if "skill.ci-optimization" in scores and "skill.verification" in scores:
        scores["skill.verification"] = max(scores["skill.verification"], 150)
    # An exact old/current client name is a compatibility lookup, never an
    # authorization. Keep the optimizer's existing explicit-only trigger.
    exact = unicodedata.normalize("NFKC", query).strip().casefold()
    if exact in SKILL_RENAMES or exact in SKILL_STABLE_IDS:
        asset_id = skill_asset_id(exact)
        if asset_id not in ("skill.bdh-optimize", "skill.boxweave-duodiscover"):
            scores[asset_id] = max(scores.get(asset_id, 0), 160)
    return scores


def run(args, root):
    if not 1 <= args.limit <= 50:
        raise HarnessError("limit must be in 1..50")
    compact = getattr(args, "compact", False)
    if args.all and compact:
        raise HarnessError("--compact is for targeted discovery, not --all audit")
    findings = []
    items = assets(root, None if args.all else findings)
    optimization = optimization_lookup(args.query) if not args.all else None
    duodiscover = duodiscover_lookup(args.query) if not args.all else None
    # Do not route a token-cost qualifier to credential tools, for example.
    query = args.query if optimization is None and duodiscover is None else ""
    words = tokens(query) - {"bdh", "optimization", "duodiscover"}
    boosts = route_scores(query)
    # Generic planning and programming terms alone do not identify a product
    # task. Preserve deliberate single-term, path-scoped and explicit product
    # lookup. An unboosted free-text query needs corroborating lexical evidence.
    weak_free_text = (not boosts and not args.path and len(words) > 1
                      and not re.search(r"\bboxweave\b", unicodedata.normalize("NFKC", args.query).casefold()))
    if weak_free_text:
        words -= {"job", "release", "plan", "project", "python", "function", "optimize",
                  "application", "app", "software", "data", "development", "workspace",
                  "code", "create", "run", "test", "tool", "tools", "service", "workload",
                  "box", "boxes", "diagnose", "choose", "inspect", "manage", "check",
                  "investigate", "troubleshoot", "select"}
    # Prefer composed destinations when at least one is available. Keep
    # lexical fallback for custom/missing destinations and path-based lookup.
    routed = not args.path and any(item["id"] in boosts for item in items
                                  if item["status"].lower() not in ("stale", "deprecated", "rejected", "explicit"))
    foreign = not args.path and external_target(args.query)
    local = set()
    domains = domain_rules(root)
    for path in args.path:
        requested = repo_path(root, path).relative_to(root.resolve()).as_posix()
        candidate = repo_path(root, current_skill_path(requested))
        rel = candidate.relative_to(root.resolve()).as_posix()
        words.update(TOKEN.findall(rel.lower()))
        for prefix, domain in domains.items():
            if rel == prefix or rel.startswith(prefix + "/"):
                words.update(TOKEN.findall(domain))
        directory = candidate if candidate.is_dir() else candidate.parent
        while directory != root.resolve():
            guide = directory / "AGENTS.md"
            if guide.is_file() and guide.resolve().is_relative_to(root.resolve()):
                local.add(guide.relative_to(root.resolve()).as_posix())
            directory = directory.parent
    # Follow the indexed targets linked from matching module guides only.
    # Do not recursively load the whole repository or follow external URLs.
    related = set()
    for guide in local:
        for href in LINK.findall((root / guide).read_text(encoding="utf-8")):
            if "://" in href or href.startswith("#"):
                continue
            target = repo_path(root, str(Path(guide).parent / href.split("#")[0]))
            related.add(target.relative_to(root.resolve()).as_posix())
    ranked = []
    for item in items:
        if foreign or item["status"].lower() in ("stale", "deprecated", "rejected"):
            continue
        active_paths = [item["canonical_path"]] if "canonical_path" in item else item["paths"]
        if item["status"].lower() == "explicit":
            if optimization is not None and item["id"] == "skill.bdh-optimize":
                ranked.append((100, dict(item, paths=active_paths)))
            if duodiscover is not None and item["id"] == "skill.boxweave-duodiscover":
                ranked.append((100, dict(item, paths=active_paths)))
            continue
        if routed and item["id"] not in boosts:
            continue
        # Specialist engineering advice needs a corresponding task route.
        if item["id"] in ENGINEERING_SPECIALISTS and not args.path and item["id"] not in boosts:
            continue
        search = " ".join([item["id"], item["summary"], item.get("description", ""), *active_paths])
        score = len(words.intersection(tokens(search)))
        if weak_free_text and score < 2:
            continue
        score += boosts.get(item["id"], 0)
        score += 10 * len(local.intersection(item["paths"]))
        score += 5 * len(related.intersection(item["paths"]))
        if score and item["id"] != "rules.entry":
            ranked.append((score, dict(item, paths=active_paths)))
    ranked.sort(key=lambda row: (-row[0], row[1]["id"]))
    # Distinct explicit engineering goals should not be hidden by multiple
    # supporting references for one goal in a bounded result. Preserve the
    # actual failure-first route and the primary of each matched specialist.
    if not args.path and ENGINEERING_SPECIALISTS <= boosts.keys():
        primary = ENGINEERING_SPECIALISTS | ({"skill.verification"} if "skill.verification" in boosts else set())
        ranked.sort(key=lambda row: row[1]["id"] not in primary)
    selected = items if args.all else [item for _, item in ranked[:args.limit]]
    if compact:
        selected = [{key: item[key] for key in ("id", "paths", "status")} for item in selected]
    return {
        "status": "REVIEW_REQUIRED" if findings else "OBSERVED", "required": ["AGENTS.md"],
        "local_guides": sorted(local),
        "assets": selected,
        **({"optimization_hint": optimization} if optimization else {}),
        **({"duodiscover_hint": duodiscover} if duodiscover else {}),
        **({"findings": findings} if findings else {}),
        "note": "Recommendations only; an optimization lookup locates a skill, not authorization to edit. Required identifies stable repository boundaries, not a mandatory read/startup sequence.",
    }, int(bool(findings))
