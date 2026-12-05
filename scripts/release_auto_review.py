"""Deterministic release planning evidence, separate from release approval.

The automatic rules are intentionally conservative. A catalog difference proves
an observable contract delta, but catalog equality alone proves no behavioral
equivalence. Only reviewed, explicit non-runtime and CLI-only input closures
may resolve that equality automatically.
"""
from __future__ import annotations

import re

import release_version_plan as policy

# These standalone commands were reviewed against main's command dispatch.
# Shared serve/bootstrap, recovery, state, native and dependency inputs are
# not included. Only edits of existing regular files qualify.
CLI_ONLY = frozenset({
    "cmd/boxweave/cli_contract.go",
    "cmd/boxweave/doctor.go",
    "cmd/boxweave/maintenance_doctor.go",
    "cmd/boxweave/recover_guided.go",
})
# CI checks, not shipped build/packaging recipes.
CI_ONLY = frozenset({
    ".github/workflows/quality-gate.yml",
    ".github/workflows/v1-s1-check.yml",
    ".github/workflows/v1-forward-install-policy.yml",
    ".github/workflows/v1-n2-installed-lifecycle.yml",
    ".github/workflows/v1-pr191-s25-scoped.yml",
    ".github/workflows/v1-s1-a071-block-disk.yml",
    ".github/workflows/v1-s2-native.yml",
    ".github/workflows/v1-s25-bh018-native.yml",
    ".github/workflows/v1-s3-file-installed.yml",
    ".github/workflows/v1-s3-file-native.yml",
    ".github/workflows/v1-s4-a-installed.yml",
    ".github/workflows/v1-s4-b1-native.yml",
    ".github/workflows/v1-s4-b2-bridge-ownership-native.yml",
    ".github/workflows/v1-s4-b2-controller-root-installed.yml",
    ".github/workflows/v1-s4-b2-dedicated-native.yml",
    ".github/workflows/v1-s4-b2-quiescent-native.yml",
    ".github/workflows/v1-s4-b3-final-closure-native.yml",
    ".github/workflows/v1-s4-b3-final-gates-native.yml",
    ".github/workflows/v1-s4-b3-foreign-revoke-native.yml",
    ".github/workflows/v1-s4-b3-grant-native.yml",
    ".github/workflows/v1-s4-b3-stale-etag-native.yml",
    ".github/workflows/v1-s4-b4-forward-native.yml",
    ".github/workflows/v1-s5a1-installed.yml",
    ".github/workflows/v1-s5a2-installed.yml",
    ".github/workflows/v1-s5b-peer-production.yml",
    ".github/workflows/v1-unknown-create-repair.yml",
    "scripts/ci_change_scope.py",
})
# Existing release controller source is not linked into the shipped binary.
# Build/package recipes are intentionally excluded.
CONTROLLER_ONLY = frozenset({
    "scripts/release_candidate.py",
    ".github/workflows/v1-release-request.yml", "scripts/release_request.py",
    ".github/workflows/v1-production-app-preflight.yml", "scripts/release_production_preflight.py",
    "scripts/release_prepared_evidence.py", "scripts/release_fixtures/pr225-native-approval-probe.yml.example",
    "scripts/release_fixtures/pr225_native_approval_probe.py",
    "scripts/release_acceptance.py", "scripts/release_artifact_fetch.py",
    "scripts/release_build_claim.py", "scripts/release_closeout.py",
    "scripts/release_closeout_ci.py", "scripts/release_closeout_github.py",
    "scripts/release_controller_recovery.py", "scripts/release_diagnostics.py",
    "scripts/release_evidence_reuse.py", "scripts/release_intent.py",
    "scripts/release_intent_github.py", "scripts/release_intent_http.py",
    "scripts/release_intent_remote_store.py", "scripts/release_intent_store.py",
    "scripts/release_notes.py", "scripts/release_plan.py", "scripts/release_prepare.py",
    "scripts/release_publication.py", "scripts/release_publication_http.py",
    "scripts/release_publish_prepared.py", "scripts/release_retire.py",
    "scripts/release_review_packet.py", "scripts/release_version_plan.py",
    "scripts/release_auto_review.py", "scripts/release_review_choice.py",
    "scripts/release_status.py", "scripts/release_diagnostic_observations.py", "scripts/release_native_approval.py",
})
# The orchestration workflow and prepared builder can change distributed
# bytes. Only these exact reviewed provenance/approval-only blob transitions
# are classified as nonproduct, never arbitrary edits to those paths.
REVIEWED_DELIVERY_DELTAS = {
    ".github/workflows/v1-release-orchestration.yml": frozenset({
        ("88d7ee82b62046736722db260888901ffaa94a64","cf861344fa572d961ae2004ad2f2fb01548a408d"),
        ("cf861344fa572d961ae2004ad2f2fb01548a408d","8cf45dea617c833197be5f6be408454451188d80"),
        ("88d7ee82b62046736722db260888901ffaa94a64","8cf45dea617c833197be5f6be408454451188d80"),
        ("88d7ee82b62046736722db260888901ffaa94a64","115ae8bdda9630032c8cf49a987657bcf2f4bfcb"),
        ("cf861344fa572d961ae2004ad2f2fb01548a408d","115ae8bdda9630032c8cf49a987657bcf2f4bfcb"),
        ("8cf45dea617c833197be5f6be408454451188d80","115ae8bdda9630032c8cf49a987657bcf2f4bfcb"),
    }),
    "scripts/release_prepared_build.py": frozenset({
        ("df22fbf172f7c9c7ba72dfe6b93c893a5abee888","95f2145a34e180a70f45b3dc244d8779feef1578"),
    }),
    ".github/workflows/v1-release.yml": frozenset({("50449e044425d80d8c050d3161ea6e88235cbf78","84dea3f653dbee08a250047cdcd457126c1b5eb3")}),
    ".github/workflows/v1-stable-release.yml": frozenset({("a51a66676541181ab24fc6b4525087e01b40a6c5","b142beb57152e853901a72d9e77b206442523d08")}),
    "scripts/test_v1_release_manifest.py": frozenset({("c245a121fd333d8f679981ccf2ddbffe186b2238","961530e5bfe68b45a114e36780c95296e6500101")}),
    "scripts/test_v1_stable_gate.py": frozenset({("6080f294c54c4fce5e0b728aca3713b2d23e3d59","18c74723ae88f0b91af428708148700c7901253f")}),
}


def reviewed_delivery_delta(row):
    return (row["status"]=="M" and regular(row)
            and (row["old_blob"],row["new_blob"]) in REVIEWED_DELIVERY_DELTAS.get(row["path"],()))


def reviewed_nonproduct(row):
    return nonproduct(row["path"]) or reviewed_delivery_delta(row)


# Only the bodies of these reviewed standalone CLI entrypoints qualify.
# Package-level declarations, build directives, imports and signatures must
# remain identical. A lexical scan skips Go comments/quoted literals.
CLI_BODIES = {
    "cmd/boxweave/cli_contract.go": ("func usage() {",),
    "cmd/boxweave/doctor.go": ("func runDoctor(a doctorArgs, summary bool) error {",),
    "cmd/boxweave/maintenance_doctor.go": ("func runMaintenanceDoctor(a doctorArgs, summary bool) error {",),
    "cmd/boxweave/recover_guided.go": ("func recoverGuidedCLI(args []string) error {",
                                      "func readGuidedApproval(r io.Reader, sha string) error {"),
}
GO_TOKEN = re.compile(rb'//[^\n]*|/\*.*?\*/|"(?:\\.|[^"\\\n])*"|\x27(?:\\.|[^\x27\\\n])*\x27|`[^`]*`|[{}]', re.S)
DIRECTIVE = re.compile(rb'//[ \t]*(?:go:|line\b|\+build\b)|/\*[ \t]*line\b')
INSTALL_MESSAGE = re.compile(rb'(?m)^    print\("INSTALL_HELPER_APPLY_COMPLETE: [A-Za-z0-9 ,.;:!?()_-]+"\)$')

def masked_cli(raw, signatures):
    if len(raw)>2*1024*1024:
        return None
    spans=[]
    for signature in signatures:
        marker=signature.encode()
        starts=list(re.finditer(rb"(?m)^"+re.escape(marker),raw))
        if len(starts)!=1:
            return None
        start=starts[0].end()
        # Confirm this marker is not inside a comment or literal.
        if any(m.start()<start-1<m.end() and m.group() not in (b"{",b"}") for m in GO_TOKEN.finditer(raw)):
            return None
        depth=1
        end=None
        for token in GO_TOKEN.finditer(raw,start):
            if token.group()==b"{":depth+=1
            elif token.group()==b"}":depth-=1
            if depth==0:
                end=token.start();break
        if end is None or DIRECTIVE.search(raw[start:end]):
            return None
        spans.append((start,end))
    if not spans:
        return None
    for start,end in sorted(spans,reverse=True):
        raw=raw[:start]+b"/* reviewed CLI body */"+raw[end:]
    return raw

def blob(root,sha):
    return policy.git(root,"cat-file","blob",sha)

def cli_body_change(root,row):
    old,new=(blob(root,row[k]) for k in ("old_blob","new_blob"))
    a=masked_cli(old,CLI_BODIES[row["path"]])
    b=masked_cli(new,CLI_BODIES[row["path"]])
    return a is not None and a==b and old!=new

def installer_message_change(root,row):
    if row["status"]!="M":
        return False
    old,new=(blob(root,row[k]) for k in ("old_blob","new_blob"))
    if len(INSTALL_MESSAGE.findall(old))!=1 or len(INSTALL_MESSAGE.findall(new))!=1:
        return False
    return old!=new and INSTALL_MESSAGE.sub(b"<fixed diagnostic>",old)==INSTALL_MESSAGE.sub(b"<fixed diagnostic>",new)

def raw_delta(root, comparison, paths):
    base,source=(comparison[k] for k in ("baseline_source","candidate_source"))
    raw=policy.git(root,"diff","--raw","--no-abbrev","--no-renames","--no-ext-diff","-z",base,source,"--")
    fields=raw.split(b"\0")
    policy.require(fields[-1]==b"" and len(fields[:-1])%2==0,"invalid release tree delta")
    rows=[]
    for n in range(0,len(fields)-1,2):
        meta=fields[n].decode("ascii").split()
        path=fields[n+1].decode("utf-8")
        policy.require(len(meta)==5 and all(re.fullmatch(r"[0-9a-f]{40}",v) for v in meta[2:4]),
                       "invalid release tree delta metadata")
        rows.append({"path":path,"old_mode":meta[0][1:],"new_mode":meta[1],
                     "old_blob":meta[2],"new_blob":meta[3],"status":meta[4]})
    policy.require(sorted(x["path"] for x in rows)==sorted(paths),"release path delta mismatch")
    return rows

def regular(row):
    return (row["status"] in ("A","M","D") and
            row["old_mode"] in ("000000","100644","100755") and
            row["new_mode"] in ("000000","100644","100755") and
            (row["status"]!="M" or row["old_mode"]==row["new_mode"]))

def nonproduct(path):
    # Docs which state MCP behavior are not automatically "no release" if
    # actual catalog differs. Runtime input files cannot masquerade as docs.
    return (path in ("README.md","CONTRIBUTING.md","CURRENT_STABLE_RELEASE.md","AGENTS.md",
                     ".github/PULL_REQUEST_TEMPLATE.md")
            or ((path.startswith(("docs/","dev/")) or path.startswith(("internal/","cmd/"))) and
                path.lower().endswith((".md",".markdown",".mdx",".rst")))
            or path.startswith("tests/")
            or bool(re.fullmatch(r"(?:internal|cmd)/.+_test\.go",path))
            or bool(re.fullmatch(r"scripts/test_[^/]+\.py",path))
            or path in CI_ONLY or path in CONTROLLER_ONLY)

def classify(root, comparison, paths, *, ignored=(), active=None, baseline=None):
    """Return a source/blob/catalog-bound decision or a review request."""
    paths=sorted(paths)
    rows=raw_delta(root,comparison,paths)
    change=comparison["baseline_fingerprint"]!=comparison["candidate_fingerprint"]
    policy.require(change==bool(comparison["differences"]),"inconsistent catalog comparison")
    evidence={"format":1,"policy":"BOXWEAVE_AUTO_CLASSIFICATION_V1",
              **{k:comparison[k] for k in ("baseline_source","candidate_source",
                                          "baseline_fingerprint","candidate_fingerprint")},
              "paths_sha256":policy.fingerprint(paths),"delta_sha256":policy.fingerprint(rows),
              "paths":paths,"ignored_verified_selector":sorted(ignored),"decisions":[]}
    def finish(kind,reason):
        evidence.update(kind=kind,reason=reason)
        return {"kind":kind,"reason":reason,"evidence":["Exact source/catalog/tree comparison: "+policy.fingerprint(evidence)],
                "decision_evidence":evidence}
    if any(not regular(row) for row in rows):
        return finish("review","File type, mode or unsupported tree change needs review")
    # An actual published RC establishes the selected version for that exact
    # source, but not approval to publish different bytes or skip tests.
    if active and baseline and active["source"]==comparison["candidate_source"]:
        old,_=policy.release_identity(baseline)
        target,_=policy.release_identity(active)
        kind="patch" if target==(old[0],old[1],old[2]+1) else "minor" if target==(old[0],old[1]+1,0) else None
        if kind is not None and (not change or kind=="minor"):
            evidence["published_rc"]=active
            return finish(kind,"Exact published RC source and verified target; retain reviewed release line")
        return finish("review","Published RC target conflicts with observed contract/version policy")
    effective=[x for x in rows if x["path"] not in ignored]
    if change:
        # A catalog delta is direct Minor evidence, not proof that an
        # unrelated runtime delta is compatible with the existing major.
        removed=[d for d in comparison["differences"] if d["collection"]=="tools" and d["change"]=="removed"]
        if len(removed)>1:
            return finish("review","Multiple tool removals need compatibility review")
        # Tool/catalog changes are directly observable Minor evidence. A
        # protocol change is rejected before classification. Wholesale loss of
        # tools/capabilities and changed storage/dependency/installation
        # architecture can require a Major decision, never guessed here.
        if any(d["collection"]=="initialize" and d["identity"]=="capabilities" for d in comparison["differences"]):
            return finish("review","Capability changes may require compatibility review")
        if any(x["path"] in ("go.mod","go.sum","install.sh","uninstall.sh","scripts/uninstall_core.py")
               or x["path"].startswith(("internal/state/","internal/install/"))
               for x in effective if not reviewed_nonproduct(x)):
            return finish("review","Observed contract delta includes shared compatibility inputs; review fundamental impact")
        if any(not reviewed_nonproduct(x) and not x["path"].startswith("internal/control/")
               for x in effective):
            return finish("review","Contract delta includes unresolved non-MCP implementation or packaging inputs")
        if not effective or all(reviewed_nonproduct(x) for x in effective):
            return finish("review","Catalog changed without identified product input delta")
        return finish("minor","Canonical authenticated MCP contract changed; disclose integration impact")
    for row in effective:
        path=row["path"]
        if reviewed_nonproduct(row):
            evidence["decisions"].append({"path":path,"role":"non-distributed"})
        elif path in CLI_ONLY and row["status"]=="M" and cli_body_change(root,row):
            evidence["decisions"].append({"path":path,"role":"reviewed-cli-only"})
        elif path=="install.sh" and installer_message_change(root,row):
            evidence["decisions"].append({"path":path,"role":"fixed-installer-diagnostic"})
        else:
            evidence["decisions"].append({"path":path,"role":"unresolved-runtime-or-packaging-input"})
    roles={x["role"] for x in evidence["decisions"]}
    if roles<={"non-distributed"}:
        return finish("none","Only reviewed non-distributed inputs changed; canonical catalog unchanged")
    if roles<={"non-distributed","reviewed-cli-only","fixed-installer-diagnostic"}:
        return finish("patch","Reviewed CLI-only or fixed installer diagnostic delta; canonical catalog unchanged")
    return finish("review","Unchanged catalog does not establish unchanged runtime semantics; review unresolved inputs")
