"""Describe exact native lane inputs; no native effects or acceptance claims."""
import argparse
import json
import os
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEV_WORKFLOW = "vanishs/boxweave/.github/workflows/v1-native-development.yml"
DEV_REF = re.compile(r"refs/heads/(?:ci|dev|docs|feat|fix|test)/[A-Za-z0-9][A-Za-z0-9._/-]*")
SHA = re.compile(r"[0-9a-f]{40}")

# Full common-suite witnesses stay on distinct environments, maintenance
# routes, auth/SDK routes, and the principal product lifecycle. Ordinary
# PR fault lanes retain their own install, Doctor and authenticated checks.
PR_FULL_COMMON_MODES = frozenset({
    "scoped", "scoped-retirement", "scoped-offline-empty",
    "scoped-offline-settled", "scoped-offline-original", "scoped-noquota",
    "scoped-physical-quota", "scoped-altpool", "scoped-unknown-lab",
    "scoped-sdk-compat", "scoped-auth-races",
})


def common_fixtures(lane, stage):
    if stage not in ("pr", "release", "development") or lane not in modes(stage):
        raise ValueError("unknown common fixture scope")
    return "FULL" if stage != "pr" or lane in PR_FULL_COMMON_MODES else "LANE_PREFLIGHT"


def advisory_research(lane, stage):
    if stage not in ("pr", "release", "development") or lane not in modes(stage):
        raise ValueError("unknown advisory research scope")
    return "NOT_RUN" if stage == "pr" else "RUN"


def manifest():
    data = json.loads((ROOT / "scripts/ci_native_modes.json").read_text())
    if data["format"] != 1 or len(data["release_modes"]) != 29 or len(data["pr_only_modes"]) != 4:
        raise ValueError("native mode inventory mismatch")
    modes = data["release_modes"] + data["pr_only_modes"]
    if not PR_FULL_COMMON_MODES <= set(modes):
        raise ValueError("unknown full common fixture lane")
    if len(set(modes)) != 33:
        raise ValueError("duplicate native mode")
    choices = [m for row in data["mode_env"].values() for m in row["modes"]]
    if sorted(choices) != sorted(m for m in modes if m != "scoped"):
        raise ValueError("ambiguous or incomplete lane flags")
    return data


def modes(stage):
    data = manifest()
    if stage not in ("pr", "release", "development"):
        raise ValueError("unknown native stage")
    return data["release_modes"] + (data["pr_only_modes"] if stage != "release" else [])


def describe(mode, stage):
    if stage not in ("pr", "release", "development") or mode not in modes(stage):
        raise ValueError("unknown lane or PR-only lane in release")
    env = {key: row["modes"].get(mode, row["default"]) for key, row in manifest()["mode_env"].items()}
    env.update(PR178_SCOPED_N2="1", N2_EVIDENCE_LANE=mode)
    return {"lane": mode, "stage": stage, "env": env,
            "candidate_a": ("unknown-lab" if mode == "scoped-unknown-lab" else
                            "n2-a" if stage != "release" else "original-sealed-release"),
            "candidate_b": "n2-b" if stage == "release" or mode == "scoped-retirement" else None,
            "host": "fresh non-root Ubuntu 24.04 hosted VM with sudo and independent Incus",
            "storage": {"scoped-noquota": "independent ext4 without quota/project",
                        "scoped-physical-quota": "real ext4 project quota",
                        "scoped-altpool": "real quota and alternate pool"}.get(mode, "original isolated native pool"),
            "common_fixtures": common_fixtures(mode, stage),
            "advisory_research": advisory_research(mode, stage),
            "proof": "PLAN_ONLY"}


def development_plan(env, head):
    """Validate an actual manual topic-ref dispatch, not a PR/release surrogate."""
    ref = env.get("GITHUB_REF", "")
    source = env.get("GITHUB_SHA", "")
    if (env.get("GITHUB_REPOSITORY") != "vanishs/boxweave"
            or env.get("GITHUB_REPOSITORY_ID") != "1428014084"
            or env.get("GITHUB_ACTIONS") != "true"
            or env.get("RUNNER_ENVIRONMENT") != "github-hosted"
            or env.get("GITHUB_EVENT_NAME") != "workflow_dispatch"
            or env.get("GITHUB_REF_TYPE") != "branch"
            or env.get("GITHUB_REF_PROTECTED") != "false"
            or not DEV_REF.fullmatch(ref)
            or env.get("GITHUB_WORKFLOW_REF") != DEV_WORKFLOW + "@" + ref):
        raise ValueError("not an eligible native development dispatch")
    if not SHA.fullmatch(source) or head != source:
        raise ValueError("development checkout differs from exact dispatch source")
    event = json.loads(Path(env["GITHUB_EVENT_PATH"]).read_text())
    inputs = event.get("inputs", {})
    if set(inputs) != {"lane", "expected_source"} or inputs["expected_source"] != source:
        raise ValueError("development dispatch inputs differ from exact source")
    row = describe(inputs["lane"], "development")
    for name in ("BW_BUILD_CLAIM", "BW_RELEASE_ASSETS", "BW_RELEASE_SEAL", "BW_PR_NATIVE_BUILD"):
        if env.get(name):
            raise ValueError("development must build local candidates: " + name)
    return row


def verify_env(env):
    development = env.get("N2_DEVELOPMENT", "0")
    if development not in ("0", "1"):
        raise ValueError("invalid development mode")
    if development == "1":
        row = development_plan(env, env.get("N2_EXACT_HEAD"))
        if row["lane"] != env.get("N2_EVIDENCE_LANE"):
            raise ValueError("development matrix differs from selected lane")
    else:
        if env.get("GITHUB_WORKFLOW_REF", "").startswith(DEV_WORKFLOW + "@"):
            raise ValueError("development caller requires explicit development mode")
        stage = "pr" if env.get("GITHUB_EVENT_NAME") == "pull_request" else "release"
        row = describe(env.get("N2_EVIDENCE_LANE"), stage)
    for key, value in row["env"].items():
        if env.get(key, "" if value == "" else "0") != value:
            raise ValueError("conflicting lane environment: " + key)
    if env.get("PR188_OFFLINE_RETIREMENT", "0") != "0":
        raise ValueError("retired lane not supported")
    return row


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("command", choices=("list", "describe", "verify-env", "development-plan", "common-fixtures", "advisory-research"))
    p.add_argument("--stage", choices=("pr", "release", "development"), default="pr")
    p.add_argument("--lane")
    a = p.parse_args()
    try:
        if a.command == "development-plan":
            head = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
            row = development_plan(os.environ, head)
            with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as out:
                out.write("modes=" + json.dumps([row["lane"]], separators=(",", ":")) + "\n")
            print(json.dumps(row, sort_keys=True, indent=2))
            return
        if a.command in ("common-fixtures", "advisory-research"):
            row = verify_env(os.environ)
            print(row[a.command.replace("-", "_")])
            return
        result = modes(a.stage) if a.command == "list" else describe(a.lane, a.stage) if a.command == "describe" else verify_env(os.environ)
        print(json.dumps(result, sort_keys=True, indent=2))
    except (ValueError, KeyError, OSError) as exc:
        raise SystemExit(str(exc))


if __name__ == "__main__":
    main()
