"""Pure helpers for R3 bridge-port lab acceptance (Ka 7830983904).

Kept free of MCP/Incus so false-PASS classes can be unit-tested.
"""
from __future__ import annotations

import re
from typing import Any

# Product Ready refuse markers from nativeLANOwnedBoundaryKernelPortsExactAt.
READY_BRIF_MARKERS = (
    "foreign or uncertain live owned bridge port",
    "owned bridge has ",
    "owned bridge kernel port inventory",
    "untrusted or duplicate active owned NIC host port",
)

# States that must never count as Ready-refuse PASS.
NON_PASS_CREATE_STATES = frozenset({
    "UNKNOWN",
    "UNKNOWN_BLOCKER",
    "TIMED_OUT",
    "CANCELLED",
    "SUCCEEDED",
    "DISPATCHING",
    "ADMITTED",
    "OPEN",
})

HOST_VETH_RE = re.compile(r"^veth[a-zA-Z0-9_-]{1,11}$")


def _text_blob(obj: Any) -> str:
    if obj is None:
        return ""
    if isinstance(obj, str):
        return obj
    if isinstance(obj, dict):
        parts = []
        for k in (
            "error_class",
            "diagnostic",
            "message",
            "reason",
            "detail",
            "next_action",
            "status_class",
            "cause_domain",
        ):
            if k in obj:
                parts.append(_text_blob(obj[k]))
        # Also flatten nested common wrappers.
        for k, v in obj.items():
            if k not in (
                "error_class",
                "diagnostic",
                "message",
                "reason",
                "detail",
                "next_action",
            ):
                if isinstance(v, (str, dict, list)):
                    parts.append(_text_blob(v))
        return " ".join(parts)
    if isinstance(obj, (list, tuple)):
        return " ".join(_text_blob(x) for x in obj)
    return str(obj)


def brif_ready_refuse_attributed(text: str) -> bool:
    low = text.lower()
    return any(m.lower() in low for m in READY_BRIF_MARKERS)


def classify_ready_refuse_create(
    *,
    state: str | None = None,
    operation: dict | None = None,
    mcp_tool_error: str | None = None,
    mcp_diagnostic: dict | None = None,
) -> dict[str, Any]:
    """Classify Create outcome for ready_refuse_with_foreign.

    PASS only when the Operation is FAILED and the refusal text attributes
    to owned-bridge brif / Ready membership. UNKNOWN, UNKNOWN_BLOCKER,
    timeout, MCPToolError, and unrelated failures never PASS.
    """
    out: dict[str, Any] = {
        "verdict": "FAIL",
        "pass": False,
        "state": state,
        "attribution": None,
        "product_fault": False,
    }
    if mcp_tool_error is not None:
        blob = mcp_tool_error + " " + _text_blob(mcp_diagnostic)
        out["mcp_tool_error"] = mcp_tool_error
        # Admission UNKNOWN_BLOCKER often arrives as tool error before an Operation.
        if "UNKNOWN_BLOCKER" in blob or "UNKNOWN" in blob:
            out["verdict"] = "PRODUCT_FAULT_OR_UNRELATED"
            out["product_fault"] = "UNKNOWN" in blob or "UNKNOWN_BLOCKER" in blob
            out["reason"] = "MCPToolError/UNKNOWN must not count as Ready-refuse PASS"
            return out
        out["reason"] = "MCPToolError is not attributed Ready-refuse evidence"
        return out

    if not isinstance(state, str) or not state:
        out["reason"] = "missing operation state"
        return out

    if state in ("UNKNOWN",) or state == "TIMED_OUT":
        out["verdict"] = "PRODUCT_FAULT_OR_UNRELATED"
        out["product_fault"] = state == "UNKNOWN"
        out["reason"] = f"state={state} must not count as Ready-refuse PASS"
        return out

    if state != "FAILED":
        out["reason"] = f"state={state!r} want FAILED with brif attribution"
        return out

    blob = _text_blob(operation)
    if brif_ready_refuse_attributed(blob):
        out["verdict"] = "PASS"
        out["pass"] = True
        out["attribution"] = "owned_bridge_brif_ready"
        out["reason"] = "FAILED attributed to owned bridge brif / Ready membership"
        return out

    out["reason"] = "FAILED without brif/Ready attribution (unrelated failure)"
    return out


def owned_active_host_ports_from_instances(
    instances: list[dict],
    *,
    bridge: str,
    project: str,
) -> dict[str, Any]:
    """Derive active owned host veths from Incus instance JSON (product path).

    Uses instance status Running/Ready and config key volatile.<device>.host_name
    for NIC devices whose expanded network matches the owned bridge. Never
    falls back to device cfg host_name. Empty active set or read anomalies
    raise — callers must not PASS on empty comparison.
    """
    if not isinstance(instances, list):
        raise AssertionError("incus instances payload is not a list")
    if not bridge or not project:
        raise AssertionError("bridge/project required")

    owned: dict[str, dict[str, str]] = {}
    active_boxes = 0
    for inst in instances:
        if not isinstance(inst, dict):
            raise AssertionError("instance entry is not an object")
        # Incus JSON may nest under different casings across versions.
        name = inst.get("name") or inst.get("Name")
        status = inst.get("status") or inst.get("Status") or ""
        cfg = inst.get("config") or inst.get("Config") or {}
        expanded = (
            inst.get("expanded_devices")
            or inst.get("ExpandedDevices")
            or inst.get("devices")
            or {}
        )
        if not isinstance(cfg, dict) or not isinstance(expanded, dict):
            raise AssertionError(f"instance {name!r}: config/expanded_devices missing")
        if status not in ("Running", "Ready"):
            continue
        active_boxes += 1
        nic_found = False
        for dev_name, dev in expanded.items():
            if not isinstance(dev, dict):
                continue
            if (dev.get("type") or "") != "nic":
                continue
            network = dev.get("network") or ""
            parent = dev.get("parent") or ""
            if network != bridge and parent != bridge:
                continue
            nic_found = True
            key = f"volatile.{dev_name}.host_name"
            host = cfg.get(key) or ""
            # Explicitly refuse device-level host_name as the source of truth.
            if not host and (dev.get("host_name") or ""):
                raise AssertionError(
                    f"instance {name!r} device {dev_name!r}: volatile host_name "
                    f"missing; refusing device cfg.host_name fallback"
                )
            if not HOST_VETH_RE.match(host):
                raise AssertionError(
                    f"instance {name!r} device {dev_name!r}: untrusted host port {host!r}"
                )
            if host in owned:
                raise AssertionError(f"duplicate owned host port {host!r}")
            owned[host] = {
                "instance": str(name),
                "device": str(dev_name),
                "status": str(status),
                "volatile_key": key,
            }
        if not nic_found:
            raise AssertionError(
                f"running instance {name!r} has no NIC on owned bridge {bridge!r}"
            )

    if active_boxes < 1 or not owned:
        raise AssertionError(
            "no active owned host veth observed; refuse empty-set comparison"
        )
    return {
        "owned_host_ports": sorted(owned.keys()),
        "owned_detail": owned,
        "active_box_count": active_boxes,
    }


def assert_brif_matches_owned(
    brif_names: list[str],
    owned_host_ports: list[str],
    *,
    window: str,
) -> None:
    """Baseline: brif set must equal owned active host ports exactly."""
    live = sorted(brif_names)
    want = sorted(owned_host_ports)
    if not want:
        raise AssertionError(f"{window}: owned set empty; cannot validate baseline")
    if live != want:
        raise AssertionError(
            f"{window}: brif={live} want owned={want} (missing/extra ports ≠ PASS)"
        )


def assert_brif_diff_exactly_foreign(
    brif_names: list[str],
    owned_host_ports: list[str],
    *,
    foreign: str,
    window: str,
) -> list[str]:
    """After attach: brif − owned must be exactly {foreign}."""
    if not HOST_VETH_RE.match(foreign):
        raise AssertionError(f"{window}: foreign name {foreign!r} not a host veth")
    owned = set(owned_host_ports)
    if not owned:
        raise AssertionError(f"{window}: owned set empty; refuse empty comparison")
    live = set(brif_names)
    missing = sorted(owned - live)
    if missing:
        raise AssertionError(f"{window}: missing owned ports in brif: {missing}")
    extra = sorted(live - owned)
    if extra != [foreign]:
        raise AssertionError(
            f"{window}: foreign diff={extra} want exactly [{foreign!r}]"
        )
    return extra


def kernel_guard_tables_present(nft_list_tables_text: str) -> bool:
    """True when live nft tables include the owned LAN guard family."""
    low = (nft_list_tables_text or "").lower()
    return (
        "bw_lan_" in low
        or "bw-lan" in low
        or "boxweave-native-lan-route-guard" in low
    )


def classify_start_with_foreign(
    *,
    state: str | None,
    operation: dict | None = None,
    kernel_guard_present: bool | None = None,
) -> dict[str, Any]:
    """Start under foreign brif: Ready-refuse PASS only if FAILED+attributed.

    If Start SUCCEEDED, Ready-path N/A does not prove isolation — require
    independent kernel guard evidence (Ka 7830983904 §3).
    """
    out: dict[str, Any] = {
        "pass": False,
        "verdict": "FAIL",
        "state": state,
        "ready_path": None,
    }
    if state == "FAILED" and brif_ready_refuse_attributed(_text_blob(operation)):
        out["pass"] = True
        out["verdict"] = "PASS"
        out["ready_path"] = "start_ready_refused_foreign_brif"
        out["reason"] = "Start FAILED attributed to foreign brif"
        return out
    if state in ("UNKNOWN", "TIMED_OUT"):
        out["verdict"] = "PRODUCT_FAULT_OR_UNRELATED"
        out["product_fault"] = state == "UNKNOWN"
        out["reason"] = f"Start state={state} is not Ready-refuse PASS"
        return out
    if state == "SUCCEEDED":
        out["ready_path"] = "no_ready_refuse_on_start"
        if kernel_guard_present is True:
            out["pass"] = True
            out["verdict"] = "PASS_KERNEL_INDEPENDENT"
            out["reason"] = (
                "Start succeeded without Ready refuse; independent kernel "
                "guard/evidence present (not proved by missing Ready rows)"
            )
            return out
        out["reason"] = (
            "Start SUCCEEDED with foreign brif; missing independent kernel "
            "isolation evidence"
        )
        return out
    out["reason"] = f"Start state={state!r} not accepted"
    return out
