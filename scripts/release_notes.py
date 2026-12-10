"""Deterministic user-facing release notes from an exact reviewed release delta."""
from __future__ import annotations

import re

import release_candidate as candidate
import release_intent as intents
import release_version_plan as policy

URL = "https://github.com/vanishs/boxweave"
MAX_NOTES = 60000


def plain(value, limit=500):
    # Keep untrusted titles/reasons as literal text, not HTML or Markdown links.
    policy.require(isinstance(value,str) and len(value)<=limit,"invalid release notes text")
    value=" ".join(value.split())
    policy.require(bool(value) and not any(ord(c)<32 for c in value),"empty release notes text")
    return re.sub(r"([\\`*_{}\[\]<>()#!|~])",r"\\\1",value)


def render(row, seal, pull_requests):
    intents.validate_intent(row)
    plan=row["plan"]
    claim=row.get("candidate_build")
    policy.require(claim is not None and seal.get("build_claim")==claim
                   and seal["intent_id"]==row["intent_id"]
                   and seal["assets"]["source"]==row["merged_source"]
                   and seal["assets"]["tag"]==plan["tag"],"notes candidate mismatch")
    assets=seal["assets"]
    tag,source=assets["tag"],assets["source"]
    _,rc=policy.parse_tag(tag)
    baseline=plan["stable_baseline"]
    policy.release_identity(baseline)
    lightweight=plan.get("version_mode")=="rc-tag-only-v1"
    policy.require(plan.get("classification") in (("none","patch","minor") if lightweight else ("patch","minor")),
                   "unknown release classification")
    policy.require(policy.fingerprint(plan["paths"])==plan["paths_sha256"],"changed path evidence mismatch")
    policy.require(isinstance(pull_requests,list) and len(pull_requests)<=200,"invalid PR delta")
    lines=[f"## BoxWeave {tag}","",
           "Prerelease candidate; not the stable channel." if rc else "Stable release.","",
           f"Release classification: **{plan['classification'].capitalize()}**. "+plain(plan["reason"],2000),
           f"Compared with [{baseline['tag']}]({URL}/releases/tag/{baseline['tag']}).",
           f"Exact source: [`{source}`]({URL}/commit/{source}).",
           f"[Complete source delta]({URL}/compare/{baseline['source']}...{source}).","",
           "### Changes"]
    ids=set()
    for pr in sorted(pull_requests,key=lambda p:p["number"]):
        number=pr["number"]
        policy.require(type(number) is int and number>0 and number not in ids
                       and pr.get("base_ref")=="v1" and pr.get("merged") is True
                       and policy.SHA.fullmatch(pr.get("merge_commit_sha","")),
                       "invalid merged PR delta")
        ids.add(number)
        lines.append(f"- [#{number}]({URL}/pull/{number}): "+plain(pr["title"]))
    if not ids:
        lines.append("- No associated merged PRs established; see the exact source delta above.")
    lines+=["","### MCP contract and compatibility"]
    changes=plan.get("contract_changes")
    policy.require(isinstance(changes,list),"missing contract delta")
    if not changes:
        lines.append("- No canonical catalog difference detected. Behavioral review remains separate.")
    for item in changes:
        policy.require(item.get("change") in ("added","removed","modified"),"invalid contract change")
        text=f"- {plain(item['collection'])}: {plain(item['identity'])} ({item['change']})"
        if item.get("fields"):
            text+=" — "+", ".join(plain(x) for x in item["fields"])
        lines.append(text)
    lines.append("- "+plain(plan["compatibility"],2000)+".")
    lines.append("- MCP client rediscovery: "+plain(plan["refresh"])+". Verify running version/commit with host_status; cached definitions may lag. Existing valid credentials need not be replaced solely for refresh.")
    if plan.get("rc_baseline"):
        previous=plan["rc_baseline"]
        policy.release_identity(previous)
        lines.append(f"- Previous candidate: [{previous['tag']}]({URL}/releases/tag/{previous['tag']}); [delta]({URL}/compare/{previous['source']}...{source}).")
    if lightweight:
        origin=plan["rc_origin"]
        lines.append("- Distribution source: "+plain(origin["ref"])+"; protected controller: `"+origin["controller_source"]+"`.")
        if origin["pr"] is not None:
            lines.append(f"- Unmerged source [PR #{origin['pr']['number']}]({URL}/pull/{origin['pr']['number']}).")
        if origin["kind"]=="branch":
            lines.append("- Experimental branch release, excluded from the protected release-line baseline. Prefer disposable test deployments.")
    lines+=["","### Installation and upgrade",
            f"- [Exact release installer]({URL}/releases/download/{tag}/install.sh)",
            f"- [Exact release uninstaller]({URL}/releases/download/{tag}/uninstall.sh)",
            f"- [Installation and forward-only upgrade guide]({URL}/blob/{source}/docs/getting-started/MANUAL_INSTALL.md)",
            "- VERSION ordering is not installation eligibility. Check installed lineage, schema and native prerequisites; no downgrade or silent reset.",
            "","### Verification and limits",
            ("- Both Linux architectures: exact build or adopted binary, linked licenses and SQLite smoke. Full regression, Native lifecycle (N2/S2.5), additional product gates and public WAN: NOT_RUN by this RC route."
             if lightweight else "- Both Linux architectures: original candidate build and SQLite smoke; amd64: 29 N2 lanes plus S2.5, 72 mapped original markers."),
            ("- Not a Stable qualification. A branch RC may have a higher version than the current Stable; forward-only upgrades may require a new test host."
             if lightweight else "- arm64 lifecycle and public WAN are not inferred from these core checks. Applicable additional product evidence is reviewed separately."),
            f"- Candidate artifact ID: {seal['original']['artifact_id']}; candidate seal SHA-256: `{policy.fingerprint(seal)}`.",
            "","### SHA-256 checksums",""]
    candidate.candidate_inventory(tag, assets["files"])
    if candidate.LICENSE_ASSET in assets["files"]:
        lines[-2:-2] = [f"- [Distribution licenses and third-party notices]({URL}/releases/download/{tag}/{candidate.LICENSE_ASSET})", ""]
    for name,meta in sorted(assets["files"].items()):
        policy.require(policy.DIGEST.fullmatch(meta["sha256"]),"invalid asset digest")
        lines.append(f"- `{meta['sha256']}`  `{name}`")
    lines+=["",f"Release intent: `{row['intent_id']}`",f"Plan SHA-256: `{row['plan_sha256']}`",""]
    notes="\n".join(lines)
    policy.require(len(notes.encode())<=MAX_NOTES,"release notes exceed safe bound; review explicitly")
    return notes
