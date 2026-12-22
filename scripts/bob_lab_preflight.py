#!/usr/bin/env python3
"""Classify saved receiver or public-IPv6 preflight observations.

Does not reboot, retry an unavailable upstream, or treat reachability as
independence. Callers supply protected prefixes; this helper has no lab defaults.
"""
from __future__ import annotations

import argparse
import ipaddress
import json
from pathlib import Path
import sys

def load_json(path):
    path = Path(path)
    if not path.is_absolute():
        raise ValueError("canonical absolute path required")
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError("JSON object required")
    return value


def boot_id(value, label):
    if not isinstance(value, str) or not value or len(value) > 128:
        raise ValueError(label + " required")
    return value


def parse_prefixes(prefixes):
    networks = []
    for item in prefixes:
        if not isinstance(item, str) or not item:
            raise ValueError("protected prefix required")
        networks.append(ipaddress.ip_network(item, strict=False))
    return networks


def in_prefixes(address, networks):
    ip = ipaddress.ip_address(address)
    return any(ip in network for network in networks)


def classify_receiver(observation, prefixes):
    controller = boot_id(observation.get("controller_boot_id"), "controller boot identity")
    receiver = boot_id(observation.get("receiver_boot_id"), "receiver boot identity")
    address = observation.get("receiver_address")
    if not isinstance(address, str):
        raise ValueError("receiver address required")
    ipaddress.ip_address(address)
    networks = parse_prefixes(prefixes)
    reachable = observation.get("reachable")
    survives = observation.get("survives_reboot")
    gaps = []
    reasons = []
    if controller == receiver:
        reasons.append("shared_boot_identity")
    if in_prefixes(address, networks):
        reasons.append("protected_prefix")
    if reachable is not True:
        reasons.append("unreachable")
    if survives is not True:
        reasons.append("reboot_survival_unproved")
    if controller != receiver and survives is not True:
        gaps.append("different_boot_id_is_not_independence")
    if reasons:
        if "shared_boot_identity" in reasons:
            verdict = "BLOCKED"
        elif "protected_prefix" in reasons or "unreachable" in reasons:
            verdict = "BLOCKED"
        else:
            verdict = "OPEN"
    else:
        verdict = "MATCH"
    return {
        "scope": "LAB_RECEIVER_PREFLIGHT",
        "controller_boot_id": controller,
        "receiver_boot_id": receiver,
        "receiver_address": address,
        "protected_prefixes": [str(network) for network in networks],
        "reachable": reachable is True,
        "survives_reboot": survives is True,
        "reasons": reasons,
        "gaps": gaps,
        "verdict": verdict,
        "reboot": False,
        "dispatch": False,
    }


def classify_ipv6(observation):
    has_address = observation.get("has_global_address")
    has_route = observation.get("has_default_route")
    has_aaaa = observation.get("has_aaaa")
    curl_exit = observation.get("curl6_exit")
    if curl_exit is not None and type(curl_exit) is not int:
        raise ValueError("curl6_exit must be an integer")
    reasons = []
    if has_address is not True:
        reasons.append("no_global_address")
    if has_route is not True:
        reasons.append("no_default_route")
    if has_aaaa is not True:
        reasons.append("no_aaaa")
    if curl_exit is None:
        reasons.append("curl6_unobserved")
    elif curl_exit != 0:
        reasons.append("curl6_failed")
    guest_denial = False
    if "curl6_failed" in reasons and curl_exit in {7, 28}:
        reasons.append("upstream_unavailable")
    verdict = "MATCH" if not reasons else "OPEN"
    return {
        "scope": "LAB_PUBLIC_IPV6_PREFLIGHT",
        "has_global_address": has_address is True,
        "has_default_route": has_route is True,
        "has_aaaa": has_aaaa is True,
        "curl6_exit": curl_exit,
        "guest_denial": guest_denial,
        "reasons": reasons,
        "verdict": verdict,
        "retry_unavailable_upstream": False,
        "dispatch": False,
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    receiver = sub.add_parser("receiver")
    receiver.add_argument("--observation", type=Path, required=True)
    receiver.add_argument("--protected-prefix", action="append", default=[])
    ipv6 = sub.add_parser("ipv6")
    ipv6.add_argument("--observation", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        observation = load_json(args.observation)
        if args.action == "receiver":
            if not args.protected_prefix:
                raise ValueError("at least one protected prefix required")
            result = classify_receiver(observation, args.protected_prefix)
        else:
            result = classify_ipv6(observation)
        print(json.dumps(result, indent=2, sort_keys=True))
        return 0 if result["verdict"] == "MATCH" else 1
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print("ERROR: " + str(exc), file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
