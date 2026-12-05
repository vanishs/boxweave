"""Describe exact native lane inputs; no native effects or acceptance claims."""
import argparse
import json
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def manifest():
    data = json.loads((ROOT / "scripts/ci_native_modes.json").read_text())
    if data["format"] != 1 or len(data["release_modes"]) != 29 or len(data["pr_only_modes"]) != 3:
        raise ValueError("native mode inventory mismatch")
    modes = data["release_modes"] + data["pr_only_modes"]
    if len(set(modes)) != 32:
        raise ValueError("duplicate native mode")
    choices = [m for row in data["mode_env"].values() for m in row["modes"]]
    if sorted(choices) != sorted(m for m in modes if m != "scoped"):
        raise ValueError("ambiguous or incomplete lane flags")
    return data


def modes(stage):
    data = manifest()
    return data["release_modes"] + (data["pr_only_modes"] if stage == "pr" else [])


def describe(mode, stage):
    if stage not in ("pr", "release") or mode not in modes(stage):
        raise ValueError("unknown lane or PR-only lane in release")
    env = {key: row["modes"].get(mode, row["default"]) for key, row in manifest()["mode_env"].items()}
    env.update(PR178_SCOPED_N2="1", N2_EVIDENCE_LANE=mode)
    return {"lane": mode, "stage": stage, "env": env,
            "candidate_a": "n2-a" if stage == "pr" else "original-sealed-release",
            "candidate_b": "n2-b",
            "host": "fresh non-root Ubuntu 24.04 hosted VM with sudo and independent Incus",
            "storage": {"scoped-noquota": "independent ext4 without quota/project",
                        "scoped-physical-quota": "real ext4 project quota",
                        "scoped-altpool": "real quota and alternate pool"}.get(mode, "original isolated native pool"),
            "proof": "PLAN_ONLY"}


def verify_env(env):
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
    p.add_argument("command", choices=("list", "describe", "verify-env"))
    p.add_argument("--stage", choices=("pr", "release"), default="pr")
    p.add_argument("--lane")
    a = p.parse_args()
    try:
        result = modes(a.stage) if a.command == "list" else describe(a.lane, a.stage) if a.command == "describe" else verify_env(os.environ)
        print(json.dumps(result, sort_keys=True, indent=2))
    except (ValueError, KeyError, OSError) as exc:
        raise SystemExit(str(exc))


if __name__ == "__main__":
    main()
