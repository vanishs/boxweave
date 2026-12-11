"""Build/package only the exact prepared source, within the reserved attempt.

The original build helper provides native architecture, CGO and SQLite smoke.
This entrypoint has no write credentials or publication API.
"""
from __future__ import annotations

import argparse
import os
from pathlib import Path
import subprocess
import tempfile
import time

import release_build_claim as claims
import release_artifact_fetch as fetch
import release_version_plan as policy
from release_plan import load_json
from ci_candidate_build import build, smoke
import release_licenses
from v1_release_manifest import assemble
from v1_stable_gate import verify_candidate_assets


def validate_checkout(claim,root,env):
    claims.build_context(claim,env)
    policy.require(policy.git(root,"rev-parse","HEAD").decode().strip()==claim["source"],
                   "prepared build checkout mismatch")
    core,_=policy.parse_tag(claim["tag"])
    from v1_stable_gate import read_regular
    expected=claim.get("source_version",policy.core_tag(core)[1:])
    policy.require(read_regular(root/"VERSION",128)==(expected+"\n").encode(),
                   "prepared VERSION mismatch")


def refuse_existing(api,claim,arch):
    arts=fetch.inventory(api, f"actions/runs/{claim['run_id']}/artifacts?per_page=100", "artifacts")
    policy.require(not any(a.get("name")==claims.artifact_name(claim,arch) for a in arts),
                   "original artifact already exists; acquire instead of rebuilding")


def build_or_adopt(api, claim, arch, binary, temp_root, *, controller=None):
    """Keep the original final build recipe as the universal fallback.

    Exact RC.1 bytes can avoid compilation; Stable and later RC must still
    link their own version/commit. Local native and license smoke always
    run on adopted bytes. Legacy/Stable claims additionally run full Go
    regression; lightweight RC claims explicitly do not.
    """
    from ci_source_evidence import bounded_read, FAILURES
    from v1_release_manifest import validate_elf
    started = time.monotonic()
    if policy.parse_tag(claim["tag"])[1] == 1:
        stage="REVIEWED_RECIPE"
        try:
            if claim["format"]==2:
                stage="SOURCE_VERSION"
                policy.require(claim["source_version"]==policy.core_tag(policy.parse_tag(claim["tag"])[0])[1:],
                               "ordinary CI embedded VERSION differs")
                stage="REVIEWED_RECIPE"
                policy.require(controller is not None,"missing protected ordinary producer recipe")
                # Only adopt a producer whose actual workflow and build
                # implementation match the reviewed controller. Topic CI
                # may otherwise have changed how the artifact was produced.
                for path in (".github/workflows/quality-gate.yml",".github/workflows/v1-release.yml",
                             "scripts/ci_candidate_build.py","scripts/ci_change_scope.py","scripts/release_licenses.py"):
                    policy.require(policy.git(controller,"show","HEAD:"+path)==policy.git(Path.cwd(),"show","HEAD:"+path),
                                   "ordinary RC producer recipe differs")
            with tempfile.TemporaryDirectory(prefix=".ordinary-arch-", dir=binary.parent) as tmp:
                output = Path(tmp)/"input"
                stage="ORIGINAL_PROVENANCE"
                proof = bounded_read(lambda: fetch.acquire_protected_rc1_arch(api, claim, arch, output))
                stage="BINARY_VALIDATION"
                staged = output/binary.name
                validate_elf(staged.read_bytes(), arch)
                staged.chmod(0o700)
                release_licenses.check_binary(Path.cwd(), staged, arch)
                smoke(staged.resolve(strict=True), claim["tag"][1:], claim["source"], temp_root)
                policy.require(fetch.candidate.file_hash(staged, fetch.candidate.MAX_BINARY) == proof["binary"]["sha256"],
                               "adopted binary changed after verification")
                policy.require(not binary.exists(), "reserved binary already exists")
                staged.rename(binary)
            print("PREPARED_BUILD_SOURCE=ADOPTED_EXACT_RC1"
                  f" run_id={proof['run_id']} job_id={proof['job_id']} artifact_id={proof['artifact_id']}"
                  f" sha256={proof['binary']['sha256']} bytes={proof['binary']['size']}"
                  f" elapsed_s={time.monotonic()-started:.3f}", flush=True)
            return
        except FAILURES:
            # Never overwrite a reserved output or retry an already sealed
            # producer. Only an uncommitted optional acquisition can fall back.
            policy.require(not binary.exists(), "reserved binary already exists")
            print(f"PREPARED_BUILD_SOURCE=REBUILD_REQUIRED reason=EXACT_ORIGINAL_UNAVAILABLE stage={stage} elapsed_s={time.monotonic()-started:.3f}", flush=True)
    else:
        print("PREPARED_BUILD_SOURCE=REBUILD_REQUIRED reason=VERSION_MISMATCH", flush=True)
    build(claim["tag"][1:], claim["source"], arch, binary, temp_root)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("stage",choices=("build","package"))
    p.add_argument("--arch",choices=("amd64","arm64"))
    p.add_argument("--directory",type=Path,required=True)
    p.add_argument("--root",type=Path,default=Path("."))
    a=p.parse_args()
    try:
        controller=Path.cwd()
        root=a.root.resolve(strict=True)
        a.directory=a.directory.resolve()
        claim=claims.validate(load_json(os.environ.get("BW_BUILD_CLAIM","")))
        validate_checkout(claim,root,os.environ)
        if claim["format"]==2:
            policy.require(policy.git(controller,"rev-parse","HEAD").decode().strip()==claim["dispatch_source"]
                           and os.environ.get("GITHUB_WORKFLOW_SHA")==claim["dispatch_source"]
                           and os.environ.get("GITHUB_WORKFLOW_REF")==
                               "vanishs/boxweave/.github/workflows/v1-release-orchestration.yml@refs/heads/v1"
                           and controller!=root,"tag-only RC requires distinct protected controller checkout")
        os.chdir(root)
        token=os.environ.get("GH_TOKEN")
        api=fetch.Actions(token)
        refuse_existing(api,claim,a.arch)
        a.directory.mkdir(mode=0o700)
        if a.stage=="build":
            policy.require(a.arch,"missing build architecture")
            name=f"boxweave-{claim['tag']}-linux-{a.arch}"
            # Do not expose the API credential to Go or test subprocesses.
            os.environ.pop("GH_TOKEN",None)
            os.environ.pop("GITHUB_TOKEN",None)
            build_or_adopt(api,claim,a.arch,a.directory/name,
                           Path(os.environ["RUNNER_TEMP"]).resolve(),controller=controller)
            if claim["format"]==1:
                subprocess.run(["go","test","-count=1","./..."],check=True)
            else:
                print("RC_DISTRIBUTION_BUILD=PASS; FULL_REGRESSION=NOT_RUN; NATIVE_LIFECYCLE=NOT_RUN",flush=True)
        else:
            policy.require(a.arch is None,"package has no architecture option")
            with tempfile.TemporaryDirectory(prefix="boxweave-arch-inputs-") as tmp:
                origins=fetch.acquire_arch_pair(api,claim,Path(tmp))
                for arch, original in origins.items():
                    d=Path(tmp)/arch
                    name=f"boxweave-{claim['tag']}-linux-{arch}"
                    (a.directory/name).write_bytes((d/name).read_bytes())
                    policy.require(fetch.candidate.file_hash(a.directory/name,fetch.candidate.MAX_BINARY)
                                   ==original["binary"]["sha256"],"package copy differs from original")
            assemble(a.directory,claim["tag"],claim["source"],root/"install.sh",root=root)
            verify_candidate_assets(a.directory,claim["tag"],claim["source"],root,
                                    source_version=claim.get("source_version"))
        print("PREPARED_CANDIDATE",a.stage,claim["source"],claim["tag"])
    except (ValueError,OSError,RuntimeError,KeyError,TypeError,subprocess.SubprocessError) as exc:
        raise SystemExit(str(exc))


if __name__=="__main__":
    import atexit
    from ci_read_metrics import GLOBAL
    atexit.register(GLOBAL.emit)
    main()
