import argparse
import base64
from contextlib import contextmanager
import fcntl
import hashlib
import ipaddress
import json
import os
from pathlib import Path
import platform
import pwd
import re
import socket
import stat
import subprocess
import sys
import tempfile
import time
import urllib.parse
import urllib.request

# Fixed filesystem layout constants; checked against internal/hostlayout/paths.go.
LAYOUT_V1_STATE_DIR = "/var/lib/boxweave"
LAYOUT_V2_STATE_DIR = "/var/lib/boxweave/state"
LAYOUT_V1_LEDGER = "/var/lib/boxweave/ledger.sqlite"
LAYOUT_V2_LEDGER = "/var/lib/boxweave/state/ledger.sqlite"
LAYOUT_V1_HOME_DIR = "/home/boxweave"
LAYOUT_V2_HOME_DIR = "/var/lib/boxweave/home"
LAYOUT_V1_HOME_CONFIG = "/home/boxweave/.config"
LAYOUT_V2_HOME_CONFIG = "/var/lib/boxweave/home/.config"
LAYOUT_V1_DELIVERY_DIR = "/var/lib/boxweave-delivery"
LAYOUT_V2_DELIVERY_DIR = "/var/lib/boxweave/delivery"
LAYOUT_V1_SCOPED_DIR = "/var/lib/boxweave-scoped-peer-v2"
LAYOUT_V2_SCOPED_DIR = "/var/lib/boxweave/scoped"
LAYOUT_V1_BACKUP_DIR = "/var/lib/boxweave-installer-backup"
LAYOUT_V2_BACKUP_DIR = "/var/lib/boxweave/installer-backup"
LAYOUT_V1_FORWARD_FENCE = "/var/lib/boxweave-forward-upgrade-v1.json"
LAYOUT_V2_FORWARD_FENCE = "/var/lib/boxweave/upgrade/boxweave-forward-upgrade-v1.json"
LAYOUT_V1_FORWARD_CANDIDATE = "/var/lib/boxweave-forward-candidate-v1"
LAYOUT_V2_FORWARD_CANDIDATE = "/var/lib/boxweave/upgrade/boxweave-forward-candidate-v1"
LAYOUT_V1_DOWNGRADE_SOURCE = "/var/lib/boxweave-forward-downgrade-source-v1"
LAYOUT_V2_DOWNGRADE_SOURCE = "/var/lib/boxweave/upgrade/boxweave-forward-downgrade-source-v1"
LAYOUT_V1_DOWNGRADE_HANDOFF = "/var/lib/boxweave-forward-downgrade-handoff-v1.json"
LAYOUT_V2_DOWNGRADE_HANDOFF = "/var/lib/boxweave/upgrade/boxweave-forward-downgrade-handoff-v1.json"
LAYOUT_V1_NATIVE_MIGRATION = "/var/lib/boxweave-native-migration"
LAYOUT_V2_NATIVE_MIGRATION = "/var/lib/boxweave/maintenance/native-migration"
LAYOUT_V1_NATIVE_PREREQ = "/var/lib/boxweave-native-prereq-v1.json"
LAYOUT_V2_NATIVE_PREREQ = "/var/lib/boxweave/maintenance/boxweave-native-prereq-v1.json"
LAYOUT_V1_NATIVE_SCRIPTLET = "/var/lib/boxweave-native-scriptlet-v1.json"
LAYOUT_V2_NATIVE_SCRIPTLET = "/var/lib/boxweave/maintenance/boxweave-native-scriptlet-v1.json"
LAYOUT_V1_NATIVE_SCRIPTLET_LOCK = "/var/lib/boxweave-native-scriptlet-v1.lock"
LAYOUT_V2_NATIVE_SCRIPTLET_LOCK = "/var/lib/boxweave/maintenance/boxweave-native-scriptlet-v1.lock"
LAYOUT_V1_NATIVE_PEER_GUARD = "/var/lib/boxweave-native-peer-guard-v1"
LAYOUT_V2_NATIVE_PEER_GUARD = "/var/lib/boxweave/maintenance/boxweave-native-peer-guard-v1"
LAYOUT_V1_NATIVE_PEER_CONNTRACK_DIR = "/var/lib/boxweave-native-peer-conntrack-v1"
LAYOUT_V2_NATIVE_PEER_CONNTRACK_DIR = "/var/lib/boxweave/maintenance/boxweave-native-peer-conntrack-v1"
LAYOUT_V1_NATIVE_PEER_CONNTRACK_JOURNAL = "/var/lib/boxweave-native-peer-conntrack-v1.json"
LAYOUT_V2_NATIVE_PEER_CONNTRACK_JOURNAL = "/var/lib/boxweave/maintenance/boxweave-native-peer-conntrack-v1.json"
LAYOUT_V1_NATIVE_PEER_CONNTRACK_LOCK = "/var/lib/boxweave-native-peer-conntrack-v1.lock"
LAYOUT_V2_NATIVE_PEER_CONNTRACK_LOCK = "/var/lib/boxweave/maintenance/boxweave-native-peer-conntrack-v1.lock"
LAYOUT_V1_SCOPED_DRAIN = "/var/lib/boxweave-scoped-drain-v1.json"
LAYOUT_V2_SCOPED_DRAIN = "/var/lib/boxweave/maintenance/boxweave-scoped-drain-v1.json"
LAYOUT_V1_DRAIN_CANCELLATIONS = "/var/lib/boxweave-drain-cancellations-v1"
LAYOUT_V2_DRAIN_CANCELLATIONS = "/var/lib/boxweave/maintenance/boxweave-drain-cancellations-v1"
LAYOUT_V1_SCOPED_RETIREMENT = "/var/lib/boxweave-scoped-retirement-v1.json"
LAYOUT_V2_SCOPED_RETIREMENT = "/var/lib/boxweave/maintenance/boxweave-scoped-retirement-v1.json"
LAYOUT_V1_OFFLINE_RETIREMENT = "/var/lib/boxweave-offline-retirement-v1.json"
LAYOUT_V2_OFFLINE_RETIREMENT = "/var/lib/boxweave/maintenance/boxweave-offline-retirement-v1.json"
LAYOUT_V1_PURGE_FENCE = "/var/lib/boxweave-purge-v1.json"
LAYOUT_V2_PURGE_FENCE = "/var/lib/boxweave/maintenance/boxweave-purge-v1.json"
LAYOUT_V1_UNINSTALL_AUDIT = "/var/lib/boxweave-uninstall-v1-audit.json"
LAYOUT_V2_UNINSTALL_AUDIT = "/var/lib/boxweave/maintenance/boxweave-uninstall-v1-audit.json"
LAYOUT_V1_RETIRED_DIR = "/var/lib/boxweave-retired"
LAYOUT_V2_RETIRED_DIR = "/var/lib/boxweave/retired"
LAYOUT_V2_ROOT = "/var/lib/boxweave"
LAYOUT_V2_SHARES_DIR = "/var/lib/boxweave/shares"
LAYOUT_V2_MAINTENANCE_DIR = "/var/lib/boxweave/maintenance"
LAYOUT_V2_UPGRADE_DIR = "/var/lib/boxweave/upgrade"

REPOSITORY = "vanishs/boxweave"
API = "https://api.github.com/repos/" + REPOSITORY
POINTER_URL = "https://raw.githubusercontent.com/" + REPOSITORY + "/v1/V1_PUBLISHED_RELEASE"
TAG_RE = re.compile(r"^v1\.[0-9]+\.[0-9]+(?:-rc\.[1-9][0-9]*)?$")
SHA_RE = re.compile(r"^[0-9a-f]{64}$")
COMMIT_RE = re.compile(r"^[0-9a-f]{40}$")
PROJECT_RE = re.compile(r"^[a-z][a-z0-9-]{0,62}$")
MAX_BINARY = 100 * 1024 * 1024
MAX_METADATA = 1 * 1024 * 1024
STATE_DIR = Path(LAYOUT_V2_STATE_DIR)
INSTALLED_BINARY = Path("/usr/local/bin/boxweave")
INSTALLED_UNIT = Path("/etc/systemd/system/boxweave.service")
BACKUP_DIR = Path(LAYOUT_V2_BACKUP_DIR)
MAINTENANCE_LOCK = Path("/run/lock/boxweave-v1-maintenance.lock")
FORWARD_RECEIPT = Path(LAYOUT_V2_FORWARD_FENCE)
FORWARD_STAGED = Path(LAYOUT_V2_FORWARD_CANDIDATE)
DOWNGRADE_COORDINATOR = Path(LAYOUT_V2_DOWNGRADE_SOURCE)
DOWNGRADE_HANDOFF = Path(LAYOUT_V2_DOWNGRADE_HANDOFF)
# Go remains the migration authority; explicit reverse edges bind the
# exact unmodified old-reader compatibility adapter.
FORWARD_BASELINE = "scoped-v2-schema8-forward-v2"
HISTORICAL_SCHEMA9_FORWARD_BASELINE = "scoped-v2-schema9-unknown-forward-v1"
CURRENT_FORWARD_BASELINE = "scoped-evolution-v1"
CURRENT_STATE_SCHEMA = 10
# Frozen pre-baseline route metadata is historical evidence, not an active
# install/upgrade compatibility contract. Future routes start at schema 10.
FORWARD_SCHEMA_PAIRS = {(CURRENT_FORWARD_BASELINE, CURRENT_STATE_SCHEMA)}
FORWARD_SCHEMA_ROUTES = {}
HISTORICAL_FORWARD_SCHEMA_ROUTES = {((FORWARD_BASELINE, 8), (HISTORICAL_SCHEMA9_FORWARD_BASELINE, 9)): [{
    "from": 8, "to": 9, "id": "schema-8-to-9-unknown-incidents-v1",
    "source_fingerprint": "733d917c7bdb9a71ba101872c78dc84da9b2f39c2b603b4a57c2dd746780bb4e",
    "target_fingerprint": "e4f0c599b8e794d666e81126645697c826e199c2cc8b2d1737df7f8538e9db14",
}]}
HISTORICAL_FORWARD_SCHEMA_ROUTES[((HISTORICAL_SCHEMA9_FORWARD_BASELINE, 9), (FORWARD_BASELINE, 8))] = [{
    "from": 9, "to": 8, "id": "schema-8-to-9-unknown-incidents-v1",
    "source_fingerprint": "e4f0c599b8e794d666e81126645697c826e199c2cc8b2d1737df7f8538e9db14",
    "target_fingerprint": "733d917c7bdb9a71ba101872c78dc84da9b2f39c2b603b4a57c2dd746780bb4e",
}]
HISTORICAL_PREPARATION = "UPGRADE_HISTORICAL_PROJECT_PREPARATION_REQUIRED"
RESTRICTED_SOCKET = "/var/lib/incus/unix.socket.user"
HOST_PREP_JOURNAL = LAYOUT_V2_MAINTENANCE_DIR + "/boxweave-host-prep-v1.json"
SCOPED_PATHS = (
    Path(LAYOUT_V2_PURGE_FENCE),
    Path(LAYOUT_V2_SCOPED_RETIREMENT),
    Path(LAYOUT_V2_SCOPED_DRAIN),
    Path(LAYOUT_V2_SCOPED_DIR),
    Path("/etc/systemd/system/boxweave-scoped-guard.service"),
    Path("/etc/systemd/system/boxweave-scoped-lifecycle.service"),
    Path("/etc/systemd/system/boxweave.service.d/zzzz-boxweave-protection.conf"),
    Path("/etc/systemd/system/incus.service.d/50-boxweave-scoped-guard.conf"),
    Path("/run/boxweave-scoped-lifecycle.sock"),
)


class InstallError(Exception):
    pass


class HTTPSOnlyRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if urllib.parse.urlsplit(newurl).scheme != "https":
            raise InstallError("non-HTTPS redirect refused")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


OPENER = urllib.request.build_opener(HTTPSOnlyRedirect())


def get_bytes(url, limit):
    if urllib.parse.urlsplit(url).scheme != "https":
        raise InstallError("HTTPS required")
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": "boxweave-v1-install/1",
            "Accept": "application/vnd.github+json" if url.startswith(API) else "application/octet-stream",
        },
    )
    with OPENER.open(req, timeout=30) as response:
        data = response.read(limit + 1)
    if len(data) > limit:
        raise InstallError("download exceeds authorized maximum size")
    return data


def get_json(url):
    return json.loads(get_bytes(url, MAX_METADATA))


def digest(data):
    return hashlib.sha256(data).hexdigest()


def checked_tag(tag):
    if not TAG_RE.fullmatch(tag):
        raise InstallError("expected v1.X.Y or v1.X.Y-rc.N (never legacy v0.x)")
    return tag


def current_host_digest(domain=""):
    machine_id = Path("/etc/machine-id").read_text(encoding="ascii").strip()
    if not re.fullmatch(r"[0-9a-f]{32}", machine_id):
        raise InstallError("untrusted or missing /etc/machine-id")
    return hashlib.sha256((domain + machine_id).encode("ascii")).hexdigest()


def asset_from_release(release, name, tag):
    candidates = [x for x in release.get("assets", []) if x.get("name") == name]
    if len(candidates) != 1:
        raise InstallError("missing or duplicate release asset: " + name)
    asset = candidates[0]
    url = "https://github.com/" + REPOSITORY + "/releases/download/" + tag + "/" + name
    if asset.get("browser_download_url") != url:
        raise InstallError("asset URL does not match the pinned GitHub release")
    api_digest = asset.get("digest")
    if not isinstance(api_digest, str) or not re.fullmatch(r"sha256:[0-9a-f]{64}", api_digest):
        raise InstallError("GitHub asset digest unavailable; fail closed")
    return url, api_digest[7:]


def download_checked_asset(release, name, tag, size_limit):
    url, expected = asset_from_release(release, name, tag)
    data = get_bytes(url, size_limit)
    if digest(data) != expected:
        raise InstallError("GitHub release asset SHA256 mismatch: " + name)
    return data


def select_release(tag, arch):
    tag = checked_tag(tag)
    rc = "-rc." in tag
    release = get_json(API + "/releases/tags/" + tag)
    if release.get("tag_name") != tag or release.get("draft") or bool(release.get("prerelease")) != rc:
        raise InstallError("expected published release kind/tag not found")
    reference = get_json(API + "/git/ref/tags/" + tag)
    obj = reference.get("object", {})
    if obj.get("type") != "commit" or not COMMIT_RE.fullmatch(str(obj.get("sha", ""))):
        raise InstallError("release tag must be an immutable lightweight commit ref")
    version = tag[1:]
    asset_name = "boxweave-" + tag + "-linux-" + arch
    manifest_bytes = download_checked_asset(release, "release.json", tag, MAX_METADATA)
    manifest = json.loads(manifest_bytes)
    if not isinstance(manifest, dict) or manifest.get("format") != 1 or manifest.get("product") != "boxweave-v1" or manifest.get("tag") != tag or manifest.get("version") != version or manifest.get("source") != obj["sha"]:
        raise InstallError("release manifest identity/tag/source mismatch")
    assets = manifest.get("assets")
    if not isinstance(assets, dict) or set(assets) != {
        "boxweave-" + tag + "-linux-amd64",
        "boxweave-" + tag + "-linux-arm64",
    }:
        raise InstallError("release manifest does not bind exactly two architectures")
    checksums = download_checked_asset(release, "SHA256SUMS", tag, MAX_METADATA)
    sums = {}
    for line in checksums.decode("ascii").splitlines():
        fields = line.split("  ", 1)
        if len(fields) != 2 or not SHA_RE.fullmatch(fields[0]) or "/" in fields[1] or fields[1] in sums:
            raise InstallError("malformed SHA256SUMS")
        sums[fields[1]] = fields[0]
    if sums.get("release.json") != digest(manifest_bytes) or sums.get(asset_name) != assets[asset_name].get("sha256"):
        raise InstallError("release checksums mismatch")
    binary = download_checked_asset(release, asset_name, tag, MAX_BINARY)
    if digest(binary) != sums[asset_name] or len(binary) != assets[asset_name].get("size"):
        raise InstallError("release binary digest or size mismatch")
    return binary, version, obj["sha"], digest(binary)



def private_json(path, owner, mode=0o600):
    """Bounded manifest/receipt read; never follow a symlink or print secrets."""
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as f:
        info = os.fstat(f.fileno())
        if not stat.S_ISREG(info.st_mode) or stat.S_IMODE(info.st_mode) != mode or info.st_uid != owner or info.st_nlink != 1:
            raise InstallError("unsafe installer metadata: " + path.name)
        raw = f.read(MAX_METADATA + 1)
        after = os.fstat(f.fileno())
        visible = path.lstat()
        if (info.st_size != len(raw) or info.st_mtime_ns != after.st_mtime_ns
                or info.st_mode != after.st_mode or info.st_uid != after.st_uid
                or not os.path.samestat(info, visible)
                or after.st_mtime_ns != visible.st_mtime_ns or after.st_size != visible.st_size):
            raise InstallError("changed installer metadata: " + path.name)
    if len(raw) > MAX_METADATA:
        raise InstallError("installer metadata exceeds size limit")
    value = json.loads(raw)
    if not isinstance(value, dict):
        raise InstallError("invalid installer metadata: " + path.name)
    return value, digest(raw)


def command_json(command):
    result = json.loads(subprocess.check_output(command, text=True, timeout=90))
    if not isinstance(result, dict):
        raise InstallError("invalid installer command result")
    return result


def service_command(args, binary, command, *extra):
    return ["runuser", "-u", args.service_user, "--", "env",
            "-u", "INCUS_CONF", "-u", "INCUS_CONFIG_DIR", "-u", "XDG_CONFIG_HOME",
            "HOME=" + LAYOUT_V2_HOME_DIR, "XDG_CONFIG_HOME=" + LAYOUT_V2_HOME_CONFIG,
            str(binary), command, *extra]


def refuse_scoped_existing():
    for path in SCOPED_PATHS:
        try:
            path.lstat()
        except FileNotFoundError:
            continue
        except OSError as exc:
            raise InstallError("scoped installation evidence unreadable; preserve original state") from exc
        raise InstallError("scoped installation evidence exists: " + str(path) +
                           "; preserve original state, no legacy adoption or upgrade")
    # Root maintenance must also refuse a surviving manifest even if all
    # scoped native paths are missing. Nonroot distribution previews never
    # open the service's private metadata.
    if os.geteuid() == 0:
        manifest_path = STATE_DIR / "install-manifest.json"
        try:
            manifest_path.lstat()
        except FileNotFoundError:
            return
        uid = pwd.getpwnam("boxweave").pw_uid
        manifest, _ = private_json(manifest_path, uid)
        if manifest.get("scoped_peer_mode") not in (None, ""):
            raise InstallError("scoped manifest: preserve original, no legacy adoption or upgrade")


# Mirror the Go Stage retirement-reader contract even when installing an
# older immutable Release. Never run these executables or install packages.
RETIREMENT_READERS = (
    ("/usr/sbin/ip", "iproute2"),
    ("/usr/sbin/bridge", "iproute2"),
    ("/usr/sbin/nft", "nftables"),
    ("/usr/sbin/conntrack", "conntrack"),
)


def retirement_reader_preflight(stat_path=os.stat):
    failures = []
    for path, package in RETIREMENT_READERS:
        try:
            info = stat_path(path)
        except FileNotFoundError:
            failures.append("INSTALL_MISSING_PREREQUISITE: " + path +
                            " (Debian/Ubuntu package: " + package + ")")
            continue
        except OSError:
            failures.append("INSTALL_PREREQUISITE_UNVERIFIED: " + path)
            continue
        if (info.st_uid != 0 or not stat.S_ISREG(info.st_mode) or
                info.st_mode & 0o022 or not info.st_mode & 0o111):
            failures.append("INSTALL_PREREQUISITE_UNVERIFIED: " + path)
    if failures:
        raise InstallError("; ".join(failures) +
                           "; resolve locally and review again; no installation changes")
    return True


def reviewed_default_uplink():
    """Resolve an explicit @default request again at every review boundary."""
    exits = set()
    for family in ("-4", "-6"):
        try:
            raw = subprocess.check_output(
                ["/usr/sbin/ip", "-j", family, "route", "show", "table", "main", "default"],
                timeout=5, env={"LC_ALL": "C", "PATH": "/usr/sbin:/usr/bin:/sbin:/bin"})
            routes = json.loads(raw)
        except (OSError, subprocess.SubprocessError, ValueError) as exc:
            raise InstallError("LAN_DEFAULT_ROUTE_UNVERIFIED") from exc
        if not isinstance(routes, list):
            raise InstallError("LAN_DEFAULT_ROUTE_UNVERIFIED")
        for row in routes:
            # Newer iproute2 reports nhid on a single IPv6 default. That is
            # not multipath; nexthops/encap remain unverified.
            if (not isinstance(row, dict) or row.get("dst") != "default"
                    or row.get("type", "unicast") != "unicast"
                    or not isinstance(row.get("dev"), str) or not row["dev"]
                    or "nexthops" in row or "encap" in row
                    or row.get("flags", [])):
                raise InstallError("LAN_DEFAULT_ROUTE_UNVERIFIED")
            exits.add(row["dev"])
    if len(exits) != 1:
        raise InstallError("LAN_DEFAULT_ROUTE_AMBIGUOUS: specify one reviewed --lan-uplink")
    return exits.pop()


def lan_flags(args):
    flags = []
    if args.lan_uplink:
        flags.extend(["-lan-uplink", reviewed_default_uplink() if args.lan_uplink == "@default" else args.lan_uplink])
    if args.lan_protected:
        flags.extend(["-lan-protected", args.lan_protected])
    return flags


LAN_PROTOCOL = "scoped-lan-v1"


def require_fresh_lan_candidate(candidate):
    build = command_json([str(candidate), "build-info"])
    if not isinstance(build, dict) or build.get("filesystem_layout") != 2:
        raise InstallError("INSTALL_CANDIDATE_LAYOUT_UNSUPPORTED")
    if build.get("lan_protocol") != LAN_PROTOCOL:
        raise InstallError("INSTALL_CANDIDATE_LAN_PROTOCOL_UNSUPPORTED")


def recheck_lan_plan(candidate, args, host_digest, approved):
    # Resolve @default again after the prompt. Dispatch the exact flags we
    # just verified, never a third selection made after the comparison.
    flags = lan_flags(args)
    if current_host_digest() != host_digest or scoped_review(candidate, args.project, flags) != approved:
        raise InstallError("Host or scoped native plan changed after approval; review again")
    return flags


def scoped_review(candidate, project, flags=()):
    review = command_json([str(candidate), "native-scoped-fresh-plan", *flags])
    machine = Path("/etc/machine-id").read_text(encoding="ascii").strip()
    native_host = digest(("boxweave-native-host-v1|" + machine).encode("ascii"))
    if (review.get("Mode") != "SCOPED_PEER_FRESH_V2" or review.get("Project") != project or
            review.get("HostSHA256") != native_host or
            not all(SHA_RE.fullmatch(str(review.get(k, ""))) for k in
                    ("ReviewSHA256", "NativeSHA256", "GuardSHA256"))):
        raise InstallError("scoped fresh review mode, Host, Project or digest mismatch")
    return review


# Type-wide systemd service drop-ins can apply only once the unit is
# installed: systemctl show of a not-found unit can report no DropInPaths.
# This is a conservative advisory, NOT ownership proof or a permission to
# ignore an effective drop-in. Never modify inherited systemd policy.
# Read-only advisory. A recognized byte sequence is not a verified effective
# unit or approval. Keep the actual retirement contract in the installed
# observer and exact uninstaller; never change the inherited policy here.
KNOWN_LXC_POLICY_PATH = Path("/run/systemd/system/service.d/zzz-lxc-service.conf")
KNOWN_LXC_POLICY_SHA = "fcbd512cb8212c6f5720f28398f01e85ff96246aebb73e09cf449d2f3aa2c5b0"
# Exact inherited Incus LXC generator bytes observed on first-wave guests.
# Ubuntu 24.04 is the historical systemd-255 file. Debian 12 omits
# PrivateNetwork=no. Debian 13 and Ubuntu 26.04 add ImportCredential=.
KNOWN_LXC_POLICY_SHAS = frozenset((
    KNOWN_LXC_POLICY_SHA,
    "36cf5862481b33a31673c0bfa11d1fe7cf33038ae6794d1e3c236bd97f71a001",
    "384d7ac5a5316a90e8991bdae8ad54142aa0417ca45695dbae6b635f9d515677",
))


def known_lxc_policy_bytes(path):
    before = path.lstat()
    if not stat.S_ISREG(before.st_mode) or before.st_size > 4096:
        return False
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as stream:
        opened = os.fstat(stream.fileno())
        if not stat.S_ISREG(opened.st_mode) or not os.path.samestat(before, opened):
            return False
        data = stream.read(4097)
        after = os.fstat(stream.fileno())
    def identity(st):
        return (st.st_dev, st.st_ino, st.st_mode, st.st_uid, st.st_gid,
                st.st_nlink, st.st_size, st.st_mtime_ns, st.st_ctime_ns)
    return (identity(before) == identity(opened) == identity(after) == identity(path.lstat())
            and len(data) <= 4096
            and (digest(data) == KNOWN_LXC_POLICY_SHA or digest(data) in KNOWN_LXC_POLICY_SHAS))


def inherited_service_dropin_hint(paths=None):
    if paths is None:
        paths = ("/etc/systemd/system/service.d", "/run/systemd/system/service.d",
                 "/usr/local/lib/systemd/system/service.d",
                 "/usr/lib/systemd/system/service.d", "/lib/systemd/system/service.d")
    try:
        entries = set()
        for folder in paths:
            try:
                with os.scandir(folder) as listing:
                    entries.update(Path(entry.path) for entry in listing if entry.name.endswith(".conf"))
            except FileNotFoundError:
                continue
        if not entries:
            return "NO_GLOBAL_HINT_NOT_EFFECTIVE_PROOF"
        if entries == {KNOWN_LXC_POLICY_PATH} and known_lxc_policy_bytes(KNOWN_LXC_POLICY_PATH):
            return "KNOWN_LXC255_POLICY_BYTES_REVIEW_REQUIRED"
        return "POTENTIAL_INHERITED_SERVICE_DROPIN"
    except OSError:
        return "INHERITED_SERVICE_DROPIN_UNVERIFIED"


def print_lifecycle_preflight(scoped=False):
    hint = inherited_service_dropin_hint()
    print("maintenance_preflight=" + hint, flush=True)
    if hint == "KNOWN_LXC255_POLICY_BYTES_REVIEW_REQUIRED" and scoped:
        print("Maintenance: recognized LXC service.d policy bytes. This Scoped retirement profile has a reviewed compatibility route; installed effective units, mapped container identity, original scope and policy still require verification. This is not a runtime-hardening or uninstall approval. Do not remove inherited policy.", flush=True)
    elif hint != "NO_GLOBAL_HINT_NOT_EFFECTIVE_PROOF":
        print("Maintenance warning: inherited service drop-ins may block verified activation (Legacy) or full retirement. Review effective units before installation; do not delete inherited policy. A working Scoped controller is not proof of retirement readiness.", flush=True)
    else:
        print("Maintenance preflight is advisory; only the installed effective-unit review can prove retirement readiness.", flush=True)
    return hint


def print_scoped_review(review):
    print("Reviewed scoped native preparation:", json.dumps(review, sort_keys=True), flush=True)
    # The displayed pool is derived from the exact reviewed CIDR, not an
    # extra mutable input or another approval digest. Older/partial reports
    # must never be represented as a verified capacity.
    try:
        prefix = ipaddress.IPv4Interface(review["IPv4CIDR"])
        if not 16 <= prefix.network.prefixlen <= 30:
            raise ValueError("unsupported prefix")
        nominal = prefix.network.num_addresses - 3
        print("Reviewed IPv4 capacity: " + str(prefix) + "; nominal identities=" +
              str(nominal) + "; live Box ledger limit=1024; retired identities remain held.", flush=True)
    except (KeyError, ValueError, TypeError):
        print("Reviewed IPv4 capacity: UNVERIFIED; inspect native review before approval.", flush=True)
    if review.get("IncusVersion") and review.get("StoragePool") and review.get("StorageDriver"):
        print("Reviewed existing Incus: " + str(review["IncusVersion"]) +
              "; selected root pool=" + str(review["StoragePool"]) +
              "; driver=" + str(review["StorageDriver"]) +
              "; quota enforcement requires separate native evidence.", flush=True)
    print("Only the empty dedicated Project/bridge is prepared; unrelated Projects are retained.", flush=True)
    print("No implicit resize or address reuse. Larger exclusive sizing is fresh-bootstrap only.", flush=True)
    print("Boot availability: the scoped network Guard remains a required Incus boot dependency. "
          "Verified cold-boot no-grant fallback can keep unrelated Incus startup available while BoxWeave is fenced; "
          "unverified scope or kernel protection still blocks startup.", flush=True)
    print("scoped_fresh_review_sha256=" + review["ReviewSHA256"], flush=True)


def phase_unverified(name):
    return InstallError("INSTALL_PHASE_UNVERIFIED: " + name +
                        "; retain original files and journals; inspect install-status and doctor locally; do not reinstall blindly")


def install_phase(name, command, capture=False):
    print("INSTALL_PHASE=" + name, flush=True)
    try:
        if capture:
            return command_json(command)
        subprocess.run(command, check=True)
    except (OSError, ValueError, InstallError, subprocess.SubprocessError) as exc:
        raise phase_unverified(name) from exc


def doctor_postflight(command):
    """Reobserve only the exact installed Doctor; never repeat installation."""
    print("INSTALL_PHASE=CONTROLLER_DOCTOR", flush=True)
    for attempt in range(3):
        try:
            return command_json(command)
        except subprocess.CalledProcessError as exc:
            # Doctor emits redacted JSON even when preflight is incomplete.
            # Log only bounded typed classifications, never raw stdout/intent.
            try:
                report = json.loads(exc.output or "")
                d = report["diagnostic"]
                i = d["installation"]
                fields = {
                    "mode": i.get("mode"), "candidate": i.get("candidate"),
                    "manifest": i.get("manifest"), "identity": i.get("installed_identity"),
                    "runtime": i.get("runtime"), "installation_reason": i.get("reason"),
                    "guard": i.get("guard_unit"), "lifecycle": i.get("lifecycle_unit"),
                    "root_journal": i.get("root_journal"), "root_proof": i.get("root_proof"),
                    "artifacts": i.get("scoped_artifacts"), "dependencies": i.get("dependencies"),
                    "database": d["database"].get("state"), "database_reason": d["database"].get("reason"),
                    "native": d["native"].get("state"), "native_reason": d["native"].get("reason"),
                    "mcp": d["mcp"].get("state"), "mcp_reason": d["mcp"].get("reason"),
                }
                fields = {k: v if isinstance(v, str) and re.fullmatch(r"[A-Z0-9_]{1,100}", v)
                          else "UNAVAILABLE" for k, v in fields.items()}
                print("CONTROLLER_DOCTOR_INCOMPLETE " + json.dumps(fields, sort_keys=True),
                      file=sys.stderr, flush=True)
                # A startup/observation gap may settle. A legacy/mixed
                # identity, wrong schema or foreign ledger is not retried.
                retry = (i.get("candidate") == "SCOPED_V2" and i.get("mode") in ("SCOPED_V2", "UNVERIFIED")
                         and i.get("manifest") == i.get("installed_identity") == "VERIFIED"
                         and report.get("schema_version") == CURRENT_STATE_SCHEMA and d["database"].get("state") == "OBSERVED"
                         and isinstance(d.get("ledger"), dict) and d["ledger"].get("foreign_rows", 0) == 0
                         and i.get("service_unit") == "ACTIVE"
                         and d["mcp"].get("reason") in ("LOCAL_MCP_UNAVAILABLE", "CONTROLLER_RUNTIME_UNVERIFIED"))
            except (ValueError, KeyError, TypeError, AttributeError):
                retry = False
            if not retry or attempt == 2:
                raise phase_unverified("CONTROLLER_DOCTOR") from exc
            time.sleep(1)
        except (OSError, ValueError, InstallError, subprocess.SubprocessError) as exc:
            raise phase_unverified("CONTROLLER_DOCTOR") from exc


def normalize_oauth_origin(raw):
    # Only a single terminal slash is accepted as a convenience.
    # The installed CLI remains the authoritative validator.
    origin = raw[:-1] if raw.endswith("/") else raw
    if not 12 <= len(origin) <= 255 or not origin.startswith("https://"):
        raise InstallError("OAUTH_ORIGIN_INVALID")
    host = origin[len("https://"):]
    labels = host.split(".")
    if (len(labels) < 2 or host.endswith(".localhost") or
            not all(re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", label)
                    for label in labels)):
        raise InstallError("OAUTH_ORIGIN_INVALID")
    try:
        ipaddress.ip_address(host)
    except ValueError:
        return origin
    raise InstallError("OAUTH_ORIGIN_INVALID")


def oauth_next(args, code):
    # No origin or credential is echoed on failure.
    print(code + ": controller installation complete; no reinstall needed")
    prefix = "sudo runuser -u " + args.service_user + " -- /usr/local/bin/boxweave "
    print("Check: " + prefix + "oauth-status -project " + args.project)
    print("If PasswordConfigured is false, use oauth-setup once; otherwise keep the existing password.")
    print("Continue: " + prefix + "oauth-set-origin -project " + args.project +
          " -public-origin HTTPS_ORIGIN")


def configure_oauth(identity, args, inp, out):
    status_cmd = identity + ["oauth-status", "-project", args.project]
    current = command_json(status_cmd)
    # Older candidates lack PasswordConfigured; use the fresh Doctor observation.
    password = current.get("PasswordConfigured", getattr(args, "oauth_password_configured", None))
    if not isinstance(password, bool):
        oauth_next(args, "OAUTH_PASSWORD_STATE_UNVERIFIED")
        return 2
    if not password:
        out.write("Configure a new OAuth approval password? [y/N] ")
        out.flush()
        if inp.readline().strip().lower() != "y":
            oauth_next(args, "OAUTH_CONFIGURATION_DEFERRED")
            return 0
        try:
            subprocess.run(identity + ["oauth-setup", "-project", args.project],
                           stdin=inp, stdout=out, stderr=out, check=True)
        except (OSError, subprocess.SubprocessError):
            oauth_next(args, "OAUTH_PASSWORD_SETUP_UNVERIFIED")
            return 2
        current = command_json(status_cmd)
        if current.get("PasswordConfigured", True) is not True:
            oauth_next(args, "OAUTH_PASSWORD_SETUP_UNVERIFIED")
            return 2
    origin = args.public_origin
    if current.get("Enabled") is True and not origin:
        print("OAUTH_CONFIGURED: existing OAuth configuration retained; remote authorization not verified")
        return 0
    for _ in range(3):
        if not origin:
            out.write("Existing HTTPS tunnel origin (empty for later): ")
            out.flush()
            origin = inp.readline().rstrip("\r\n")
        if not origin:
            oauth_next(args, "OAUTH_ORIGIN_MISSING")
            return 0
        try:
            normalized = normalize_oauth_origin(origin)
        except InstallError:
            print("OAUTH_ORIGIN_INVALID: use an HTTPS DNS origin without path, port, userinfo, query or fragment")
            origin = None
            continue
        try:
            subprocess.run(identity + ["oauth-set-origin", "-project", args.project,
                                       "-public-origin", normalized],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)
        except (OSError, subprocess.SubprocessError):
            # The command might have committed before the reply failed.
            # Observe state instead of blindly repeating a write.
            pass
        current = command_json(status_cmd)
        if current.get("Enabled") is True and current.get("Origin") == normalized:
            print("OAUTH_CONFIGURED: remote reachability and actual client authorization not verified")
            print("MCP URL:", normalized + "/mcp")
            return 0
        oauth_next(args, "OAUTH_ORIGIN_APPLY_UNVERIFIED")
        return 2
    oauth_next(args, "OAUTH_ORIGIN_RETRY_LIMIT")
    return 2


def apply_noninteractive_oauth(identity, args):
    status_cmd = identity + ["oauth-status", "-project", args.project]
    current = command_json(status_cmd)
    if current.get("PasswordConfigured") is not True:
        oauth_next(args, "OAUTH_PASSWORD_SETUP_REQUIRED")
        return
    try:
        normalized = normalize_oauth_origin(args.public_origin)
    except InstallError:
        oauth_next(args, "OAUTH_ORIGIN_INVALID")
        return
    try:
        subprocess.run(identity + ["oauth-set-origin", "-project", args.project,
                                   "-public-origin", normalized],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)
    except (OSError, subprocess.SubprocessError):
        pass
    current = command_json(status_cmd)
    if current.get("Enabled") is True and current.get("Origin") == normalized:
        print("OAUTH_CONFIGURED: remote reachability and actual client authorization not verified")
        print("MCP URL:", normalized + "/mcp")
        return
    oauth_next(args, "OAUTH_ORIGIN_APPLY_UNVERIFIED")


def optional_oauth(identity, args):
    # Controller installation is independently complete.
    try:
        with open("/dev/tty", "r") as inp, open("/dev/tty", "w") as out:
            result = configure_oauth(identity, args, inp, out)
    except (OSError, ValueError, InstallError, subprocess.SubprocessError, KeyboardInterrupt):
        oauth_next(args, "OAUTH_CONFIGURATION_UNVERIFIED")
        result = 2
    if result:
        raise SystemExit(result)


def path_present(path):
    # Unlike exists(), refuse dangling symlinks and propagate unreadable state.
    try:
        path.lstat()
        return True
    except FileNotFoundError:
        return False


def root_binary_sha(path):
    # Never follow a link or execute a writable/untrusted installed/staged file.
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as f:
        info = os.fstat(f.fileno())
        if (not stat.S_ISREG(info.st_mode) or info.st_uid != 0 or info.st_nlink != 1
                or info.st_mode & 0o022 or not info.st_mode & 0o100):
            raise InstallError("UPGRADE_UNTRUSTED_BINARY: " + str(path))
        data = f.read(MAX_BINARY + 1)
    if not data or len(data) > MAX_BINARY:
        raise InstallError("UPGRADE_BINARY_SIZE_UNVERIFIED")
    return digest(data)


def require_layout_v2():
    for path, mode in ((LAYOUT_V2_ROOT, 0o755), (LAYOUT_V2_MAINTENANCE_DIR, 0o711),
                       (LAYOUT_V2_UPGRADE_DIR, 0o711)):
        p = Path(path)
        info = p.lstat()
        if (p.resolve() != p or not stat.S_ISDIR(info.st_mode)
                or info.st_uid != 0 or info.st_gid != 0 or stat.S_IMODE(info.st_mode) != mode):
            raise InstallError("LAYOUT_DIRECTORY_CONFLICT: " + path)
    if pwd.getpwnam("boxweave").pw_dir != LAYOUT_V2_HOME_DIR:
        raise InstallError("LAYOUT_LEGACY_HOME_REQUIRES_MIGRATION")
    for path in (LAYOUT_V1_LEDGER, LAYOUT_V1_STATE_DIR + "/install-manifest.json",
                 LAYOUT_V1_SCOPED_DIR, LAYOUT_V1_FORWARD_FENCE, LAYOUT_V1_FORWARD_CANDIDATE,
                 LAYOUT_V1_DOWNGRADE_SOURCE, LAYOUT_V1_SCOPED_DRAIN,
                 LAYOUT_V1_OFFLINE_RETIREMENT, LAYOUT_V1_SCOPED_RETIREMENT, LAYOUT_V1_PURGE_FENCE):
        if path_present(Path(path)):
            raise InstallError("UPGRADE_FILESYSTEM_LAYOUT_ROUTE_REQUIRED: " + path)


def legacy_layout_source():
    """Recognize only the pinned published v1.6.0 installation.

    Go repeats the full review. A missing layout field is not authority
    to reinterpret any other old installation as this source.
    """
    path = Path(LAYOUT_V1_STATE_DIR) / "install-manifest.json"
    if not path_present(path):
        return False
    expected = {
        "x86_64": "b000e39dd1e06520576c2ab0b78784fdccc4629c09bb4d7b7fa289b9a1e2a8c8",
        "aarch64": "0853871dffd0889b96df146f1a5a1432b3df18467b2c543b91ae8ea29a1dc108",
    }.get(platform.machine())
    if (not expected or root_binary_sha(INSTALLED_BINARY) != expected
            or path_present(STATE_DIR / "install-manifest.json")):
        raise InstallError("UPGRADE_FILESYSTEM_LAYOUT_ROUTE_REQUIRED")
    return True


def installation_mode(args, legacy=False):
    if path_present(FORWARD_RECEIPT) or path_present(FORWARD_STAGED) or path_present(DOWNGRADE_COORDINATOR):
        raise InstallError("FORWARD_UPGRADE_IN_PROGRESS_OR_STAGE_PRESENT: "
                           "preserve original evidence; use --upgrade-status and review --upgrade-resume")
    if legacy or path_present(STATE_DIR / "install-manifest.json"):
        if args.fresh or args.scoped_peer_fresh or args.scoped_fresh_review_sha256:
            raise InstallError("existing installation; fresh-only request refused")
        return "upgrade"
    # Keep the complete existing fresh refusal contract; never fall back
    # to fresh installation on ambiguous evidence.
    refuse_scoped_existing()
    if any(path_present(p) for p in (STATE_DIR, INSTALLED_BINARY, INSTALLED_UNIT)):
        raise InstallError("existing or incomplete installation evidence; inspect install-status and doctor")
    if args.upgrade or getattr(args, "downgrade", False) or args.upgrade_review_sha256:
        raise InstallError("UPGRADE_EXISTING_INSTALLATION_REQUIRED")
    return "fresh"


def forward_build_schema(build):
    if not isinstance(build, dict):
        return None
    baseline, version = build.get("forward_baseline"), build.get("state_schema")
    # Schema numbers identify formats, not software versions. Go determines
    # whether these endpoints and the proposed route are supported.
    if baseline == CURRENT_FORWARD_BASELINE and type(version) is int and version > 0:
        return baseline, version
    return None


def forward_manifest_schema(manifest):
    return forward_build_schema({"forward_baseline": manifest.get("forward_baseline"),
                                 "state_schema": manifest.get("state_schema")})


def valid_downgrade_target(target):
    build = target.get("build", {})
    expected = {
        "x86_64": "d3934380b50f9f64916730963120ff023cedc32361961f691add700e0f0cf504",
        "aarch64": "00ece68130bd319b01c1696e0d3d2eb26f588bf2cdcf0d6f9c9735681b1aec75",
    }.get(platform.machine())
    return (expected is not None and target.get("sha256") == expected
            and build.get("version") == "1.4.0"
            and build.get("commit") == "47f383dc0ad5bd5759fca607fd9d19a06ab4d146"
            and build.get("artifact_host_delivery") is True
            and forward_build_schema(build) == (FORWARD_BASELINE, 8))


def valid_layout_shares_default(value):
    return (isinstance(value, dict)
            and set(value) == {"contract", "original_sha256", "source_sha256", "target_sha256"}
            and value["contract"] == "fixed-generation-readonly-v1"
            and all(isinstance(value[k], str) and SHA_RE.fullmatch(value[k])
                    for k in ("original_sha256", "source_sha256", "target_sha256"))
            and value["source_sha256"] != value["target_sha256"])


def valid_forward_route_shape(route, source, target):
    if not isinstance(route, list) or len(route) > 64:
        return False
    if source == target:
        return route == []
    if not route:
        return False
    current = source
    direction = 1 if target > source else -1
    for step in route:
        if (not isinstance(step, dict)
                or set(step) != {"from", "to", "id", "source_fingerprint", "target_fingerprint"}
                or type(step["from"]) is not int or type(step["to"]) is not int
                or step["from"] != current or step["to"] - current != direction
                or not isinstance(step["id"], str) or not re.fullmatch(r"[A-Za-z0-9._-]{1,128}", step["id"])
                or any(not isinstance(step[k], str) or not SHA_RE.fullmatch(step[k])
                       for k in ("source_fingerprint", "target_fingerprint"))):
            return False
        current = step["to"]
    return current == target


def valid_forward_review_schema(review):
    try:
        source = forward_build_schema(review["source"]["build"])
        target = forward_build_schema(review["target"]["build"])
        route = review.get("schema_route", [])
        if (source is None or target is None or review.get("baseline") != source[0]
                or review.get("layout_upgrade") is not None
                or not valid_forward_route_shape(route, source[1], target[1])):
            return False
        direction = review.get("transition")
        if direction not in ("FORWARD", "DOWNGRADE", "EXACT_NOOP"):
            return False
        project = review.get("project_evolution")
        if direction == "EXACT_NOOP" and (review["source"] != review["target"] or project is not None or route):
            return False
        if project is not None:
            if (not isinstance(project, dict)
                    or not SHA_RE.fullmatch(str(project.get("source_sha256", "")))
                    or not SHA_RE.fullmatch(str(project.get("target_sha256", "")))
                    or project["source_sha256"] == project["target_sha256"]
                    or not isinstance(project.get("changes"), list) or not project["changes"]):
                return False
        local = review.get("retained_local", [])
        if local:
            if (not isinstance(local, list) or len(local) > 128
                    or type(review.get("pending_originals")) is not int
                    or review.get("pending_originals") != len(local)
                    or direction == "EXACT_NOOP"
                    or any(review.get(key) for key in ("retained_create_id", "retained_create_sha256",
                        "retained_update_id", "retained_update_sha256", "persistent_blockers"))):
                return False
            ids = []
            for item in local:
                if (not isinstance(item, dict) or set(item) != ({"id", "sha256", "ledger_sha256"} if route else {"id", "sha256"})
                        or (route and (not isinstance(item.get("ledger_sha256"), str) or not SHA_RE.fullmatch(item["ledger_sha256"])))
                        or not isinstance(item["id"], str) or not re.fullmatch(r"[0-9a-f]{32}", item["id"])
                        or not isinstance(item["sha256"], str) or not SHA_RE.fullmatch(item["sha256"])):
                    return False
                ids.append(item["id"])
            return ids == sorted(set(ids)) and review.get("schema") == (2 if project is not None or route else 1)
        if local != []:
            return False
        if not route and project is None:
            return review.get("schema") == 1
        return (review.get("schema") == 2 and direction != "EXACT_NOOP"
                and review.get("pending_originals") == 0
                and not any(review.get(key) for key in ("retained_create_id", "retained_create_sha256",
                    "retained_update_id", "retained_update_sha256", "persistent_blockers")))
    except (KeyError, TypeError, AttributeError):
        return False


def compatible_manifest(args, uid, legacy=False):
    state_dir = Path(LAYOUT_V1_STATE_DIR) if legacy else STATE_DIR
    manifest, _ = private_json(state_dir / "install-manifest.json", uid)
    if (manifest.get("schema") != 2 or manifest.get("scoped_peer_mode") != "SCOPED_PEER_FRESH_V2"
            or forward_manifest_schema(manifest) is None
            or manifest.get("native_project") != args.project
            or manifest.get("service_user") != "boxweave"
            or manifest.get("native_socket") != RESTRICTED_SOCKET
            or manifest.get("binary_path") != str(INSTALLED_BINARY)
            or manifest.get("state_dir") != str(state_dir)
            or manifest.get("restart_required") is not False
            or not SHA_RE.fullmatch(str(manifest.get("binary_sha256", "")))):
        raise InstallError("UPGRADE_UNSUPPORTED_OR_INCOMPLETE_INSTALLATION: preserve original; inspect install-status")
    if root_binary_sha(INSTALLED_BINARY) != manifest["binary_sha256"]:
        raise InstallError("UPGRADE_INSTALLED_BINARY_UNVERIFIED")
    return manifest


def maintenance_command(argv, allow_preparation=False):
    # Go owns upgrade and recovery validation and mutations. A blocked plan
    # can return JSON with nonzero exit; preserve it for the operator.
    try:
        proc = subprocess.run(argv, text=True, stdout=subprocess.PIPE, timeout=600, check=False)
    except (OSError, subprocess.SubprocessError, KeyboardInterrupt) as exc:
        raise InstallError("UPGRADE_COMMAND_UNVERIFIED: inspect --upgrade-status; preserve original") from exc
    try:
        value = json.loads(proc.stdout)
        if not isinstance(value, dict):
            raise ValueError("expected JSON object")
    except (ValueError, TypeError) as exc:
        raise InstallError("UPGRADE_COMMAND_REFUSED_OR_UNVERIFIED: see diagnostic above; inspect --upgrade-status") from exc
    print(json.dumps(value, sort_keys=True), flush=True)
    if proc.returncode and not (allow_preparation and proc.returncode == 1
                                and value.get("ready") is False
                                and value.get("blockers") == [HISTORICAL_PREPARATION]):
        raise InstallError("UPGRADE_COMMAND_REFUSED_OR_UNVERIFIED: see review/blockers; inspect --upgrade-status")
    return value


def upgrade_command(binary, args, command, *extra, allow_preparation=False):
    return maintenance_command([str(binary), command, "-project", args.project, *extra],
                               allow_preparation=allow_preparation and command == "upgrade-plan")


def verify_upgrade_review(review, args, manifest, sha, version, source, preparation=False):
    target = review["target"]
    build = target["build"]
    old = review["source"]
    if (not valid_forward_review_schema(review)
            or forward_manifest_schema(manifest) != forward_build_schema(old["build"])
            or review.get("project") != args.project
            or not SHA_RE.fullmatch(str(review.get("review_sha256", "")))
            or review.get("ready") is not (not preparation)
            or review.get("blockers") != ([HISTORICAL_PREPARATION] if preparation else [])
            or review.get("transition") not in (("FORWARD",) if preparation else
                ("DOWNGRADE",) if getattr(args,"downgrade",False) else ("FORWARD", "EXACT_NOOP"))
            or (preparation and (review.get("pending_originals") != 0
                                 or review.get("retained_create_id") or review.get("retained_update_id") or review.get("retained_local")
                                 or review.get("persistent_blockers")))
            or old.get("sha256") != manifest["binary_sha256"]
            or old["build"].get("version") != manifest["version"]
            or old["build"].get("commit") != manifest["build_commit"]
            or target.get("sha256") != sha
            or forward_build_schema(build) is None
            or not COMMIT_RE.fullmatch(str(build.get("commit", "")))
            or not isinstance(build.get("version"), str)
            or (not args.local_binary and (build["version"] != version or build["commit"] != source))):
        raise InstallError("UPGRADE_REVIEW_IDENTITY_OR_READINESS_UNVERIFIED")


def upgrade_postflight(args, receipt, review):
    if (receipt.get("phase") not in ("COMPLETE", "EXACT_NOOP")
            or receipt.get("review", {}).get("review_sha256") != review["review_sha256"]
            or receipt.get("review", {}).get("lan_sha256") != review.get("lan_sha256")
            or receipt.get("review", {}).get("target") != review["target"]
            or receipt.get("review", {}).get("schema_route", []) != review.get("schema_route", [])
            or receipt.get("review", {}).get("project_evolution") != review.get("project_evolution")
            or receipt.get("review", {}).get("layout_upgrade") != review.get("layout_upgrade")
            or receipt.get("review", {}).get("project") != args.project):
        raise InstallError("UPGRADE_PHASE_UNVERIFIED: inspect --upgrade-status; do not retry blindly")
    if (receipt["phase"] == "EXACT_NOOP") != (review["transition"] == "EXACT_NOOP"):
        raise InstallError("UPGRADE_TRANSITION_UNVERIFIED")
    target = review["target"]
    build = target["build"]
    try:
        if (path_present(FORWARD_RECEIPT) or path_present(FORWARD_STAGED) or path_present(DOWNGRADE_COORDINATOR)
                or path_present(Path(LAYOUT_V1_FORWARD_FENCE)) or path_present(Path(LAYOUT_V1_FORWARD_CANDIDATE))):
            raise InstallError("original upgrade finalization still present")
        if root_binary_sha(INSTALLED_BINARY) != target["sha256"]:
            raise InstallError("installed digest mismatch")
        status = command_json([str(INSTALLED_BINARY), "install-status", "-project", args.project])
        if (status.get("binary_sha256") != target["sha256"] or status.get("version") != build["version"]
                or status.get("build_commit") != build["commit"] or status.get("native_project") != args.project
                or status.get("service_user") != "boxweave" or forward_manifest_schema(status) != forward_build_schema(build)
                or status.get("scoped_peer_mode") != "SCOPED_PEER_FRESH_V2"
                or status.get("service_active") is not True or status.get("restart_required") is not False):
            raise InstallError("installed manifest or runtime mismatch")
        doctor = doctor_postflight(service_command(args, INSTALLED_BINARY, "doctor", "-project", args.project))
        if (doctor.get("version") != build["version"] or doctor.get("commit") != build["commit"]
                or doctor.get("schema_version") != build["state_schema"]
                or not (doctor.get("ready") and doctor.get("mcp_ready") and doctor.get("native", {}).get("ready"))):
            raise InstallError("restricted Doctor readiness mismatch")
    except (OSError, ValueError, KeyError, InstallError, subprocess.SubprocessError) as exc:
        raise InstallError("UPGRADE_POSTFLIGHT_UNVERIFIED: inspect installed status and Doctor; do not reinstall") from exc
    print("UPGRADE_" + receipt["phase"] + ": installed identity and local Doctor verified; "
          "verify authenticated MCP client and refresh tools if the contract changed", flush=True)


def confirm_terminal(confirmation, prompt):
    with open("/dev/tty", "r") as inp, open("/dev/tty", "w") as out:
        out.write("Type " + confirmation + " " + prompt + ": ")
        out.flush()
        if inp.readline().strip() != confirmation:
            raise InstallError("OPERATOR_APPROVAL_REQUIRED: action not approved")


def verify_preparation_review(review, args):
    # The cold Go review is authoritative. This additional wrapper check
    # restricts this convenience route to the absent-only released defaults.
    defaults = {"backups.compression_algorithm": "zstd",
                "images.compression_algorithm": "zstd",
                "restricted.containers.interception": "allow"}
    settings = review.get("settings", [])
    changes = [row for row in settings if row.get("repairable") is True]
    if (review.get("project") != args.project or review.get("state") != "DRIFT"
            or review.get("repairable") is not True
            or not SHA_RE.fullmatch(str(review.get("review_sha256", "")))
            or not changes or len({row.get("key") for row in changes}) != len(changes)
            or any(row.get("key") not in defaults or row.get("present") is not False
                   or row.get("actual") != "" or row.get("expected") != defaults[row["key"]]
                   for row in changes)):
        raise InstallError("UPGRADE_HISTORICAL_PREPARATION_REVIEW_UNVERIFIED")


@contextmanager
def maintenance_service_lock():
    # Share the coordinator's local lock only for service transitions.
    # The cold Project apply acquires its own maintenance lock.
    fd = os.open(MAINTENANCE_LOCK, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW |
                 os.O_CLOEXEC | os.O_NONBLOCK, 0o600)
    try:
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode) or st.st_uid != 0 or st.st_nlink != 1 or stat.S_IMODE(st.st_mode) != 0o600:
            raise InstallError("UPGRADE_LOCAL_MAINTENANCE_LOCK_UNVERIFIED")
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise InstallError("UPGRADE_LOCAL_MAINTENANCE_LOCK_BUSY") from exc
        current = MAINTENANCE_LOCK.lstat()
        if (current.st_dev, current.st_ino) != (st.st_dev, st.st_ino):
            raise InstallError("UPGRADE_LOCAL_MAINTENANCE_LOCK_UNVERIFIED")
        yield
    finally:
        os.close(fd)


def run_historical_preparation(args, candidate, common, review, sha, version, source, manifest, host_digest):
    target_version = review["target"]["build"]["version"]
    print("Historical Project defaults require a separate stopped-controller review. "
          "Only the controller is paused; Incus, Guard and guest workloads remain running.", flush=True)
    confirm_terminal("STOP " + args.project + " FOR " + target_version,
                     "to approve the controller pause")
    with maintenance_service_lock():
        again = upgrade_command(candidate, args, "upgrade-plan", *common, allow_preparation=True)
        verify_upgrade_review(again, args, manifest, sha, version, source, preparation=True)
        if (again != review or current_host_digest() != host_digest
                or root_binary_sha(candidate) != sha or root_binary_sha(INSTALLED_BINARY) != manifest["binary_sha256"]):
            raise InstallError("UPGRADE_HISTORICAL_PREPARATION_CHANGED")
        try:
            subprocess.run(["systemctl", "stop", "boxweave.service"], check=True, timeout=120)
        except (OSError, subprocess.SubprocessError, KeyboardInterrupt) as exc:
            raise InstallError("UPGRADE_HISTORICAL_PREPARATION_PAUSE_UNVERIFIED: inspect controller state") from exc
    try:
        prepare = [str(candidate), "recover", "--project-repair", "--prepare-upgrade",
                   "-project", args.project, *common]
        cold = maintenance_command([*prepare, "--plan"])
        verify_preparation_review(cold, args)
        # Do not infer consent to change Project permissions from the
        # earlier service-pause or eventual upgrade approval.
        confirm_terminal("PREPARE " + args.project + " FOR " + target_version,
                         "to approve this exact historical Project review")
        if current_host_digest() != host_digest or root_binary_sha(candidate) != sha:
            raise InstallError("UPGRADE_HISTORICAL_PREPARATION_CHANGED")
        result = maintenance_command([*prepare, "--apply", "--approve-local",
                                      "--confirm-review-sha256", cold["review_sha256"]])
        if result.get("project") != args.project or result.get("state") != "MATCH" or result.get("repairable") is not False:
            raise InstallError("UPGRADE_HISTORICAL_PREPARATION_POSTSTATE_UNVERIFIED")
        with maintenance_service_lock():
            if (current_host_digest() != host_digest or root_binary_sha(candidate) != sha
                    or root_binary_sha(INSTALLED_BINARY) != manifest["binary_sha256"]
                    or path_present(FORWARD_RECEIPT) or path_present(FORWARD_STAGED)):
                raise InstallError("UPGRADE_HISTORICAL_PREPARATION_CHANGED")
            post = maintenance_command([*prepare, "--plan"])
            if post.get("project") != args.project or post.get("state") != "MATCH" or post.get("repairable") is not False:
                raise InstallError("UPGRADE_HISTORICAL_PREPARATION_POSTSTATE_UNVERIFIED")
            subprocess.run(["systemctl", "start", "boxweave.service"], check=True, timeout=120)
    except (InstallError, OSError, ValueError, subprocess.SubprocessError, KeyboardInterrupt) as exc:
        # A missing response is not proof of no effect. Do not blindly
        # repeat preparation or automatically restart an unverified state.
        raise InstallError("UPGRADE_HISTORICAL_PREPARATION_INTERRUPTED_OR_REFUSED: "
                           "inspect controller state and the exact candidate's historical review; "
                           "see DOCTOR_RECOVER.md before retry or restart") from exc
    print("HISTORICAL_PREPARATION_MATCH: collect a fresh forward upgrade review", flush=True)


def require_lan_maintenance(review):
    # A historical coordinator can understand the same schema and layout
    # without preserving the current network isolation contract.
    if (not isinstance(review, dict) or not isinstance(review.get("lan_sha256"), str)
            or not SHA_RE.fullmatch(review["lan_sha256"])):
        raise InstallError("UPGRADE_LAN_PROTOCOL_UNSUPPORTED")
    for side in ("source", "target"):
        endpoint = review.get(side)
        build = endpoint.get("build") if isinstance(endpoint, dict) else None
        if (isinstance(build, dict) and build.get("version") == "1.7.1"
                and build.get("commit") == "05448a92d4e7e9566dc49215b4142c944ef205e5"
                and not build.get("lan_protocol") and build.get("state_schema") == 10
                and isinstance(review.get("lan_migration"), dict)
                and review["lan_migration"].get("Digest") == review["lan_sha256"]
                and side == ("target" if review.get("transition") == "DOWNGRADE" else "source")):
            continue
        if not isinstance(build, dict) or build.get("lan_protocol") != LAN_PROTOCOL:
            raise InstallError("UPGRADE_LAN_PROTOCOL_UNSUPPORTED")


def run_upgrade(args, binary, version, source, sha, manifest, host_digest, guided):
    down = getattr(args,"downgrade",False)
    print("operation=" + ("reviewed downgrade" if down else "forward upgrade"))
    print("host_machine_id_sha256=" + host_digest)
    print("project=" + args.project)
    print("binary_sha256=" + sha, flush=True)
    with tempfile.TemporaryDirectory(prefix="boxweave-v1-upgrade-") as folder:
        candidate = Path(folder) / "boxweave"
        candidate.write_bytes(binary)
        candidate.chmod(0o500)
        # Execute the verified target coordinator, including support for
        # target-only recovery-aware reviews. Go independently probes bytes.
        common = ("-source-binary", str(candidate), "-expect-sha256", sha)
        if getattr(args, "lan_uplink", None) or getattr(args, "lan_protected", None):
            common += tuple(lan_flags(args))
        coordinator = INSTALLED_BINARY if down else candidate
        if down:
            common += ("-allow-schema-downgrade",)
            if root_binary_sha(coordinator) != manifest["binary_sha256"]:
                raise InstallError("DOWNGRADE_EXACT_SOURCE_COORDINATOR_UNVERIFIED")
        review = upgrade_command(coordinator, args, "upgrade-plan", *common)
        require_lan_maintenance(review)
        verify_upgrade_review(review, args, manifest, sha, version, source)
        if review.get("lan_migration"):
            print("lan_migration=" + json.dumps(review["lan_migration"]["Boundary"], sort_keys=True))
            print("Restoring v1.7.1 network policy" if down else
                  "Internet-enabled Boxes gain access to the reviewed LAN")
        print("lan_review_sha256=" + review["lan_sha256"], flush=True)
        reviewed = review["review_sha256"]
        print("upgrade_review_sha256=" + reviewed, flush=True)
        if not guided and not args.apply:
            if current_host_digest() != host_digest:
                raise InstallError("Host changed during upgrade review")
            print("PLAN_ONLY: no persistent host changes; use --interactive or --apply with exact "
                  "--project, --confirm-host-sha256 and --upgrade-review-sha256")
            return
        if guided:
            confirmation = ("DOWNGRADE " if down else "UPGRADE ") + args.project + " TO " + review["target"]["build"]["version"]
            confirm_terminal(confirmation, "to approve this exact plan")
        elif args.confirm_host_sha256 != host_digest or args.upgrade_review_sha256 != reviewed:
            raise InstallError("UPGRADE_REVIEW_CHANGED_OR_BLOCKED: host or review digest mismatch")
        if current_host_digest() != host_digest or root_binary_sha(candidate) != sha:
            raise InstallError("UPGRADE_REVIEW_CHANGED_OR_BLOCKED: host or candidate changed")
        # Go re-reviews and fences writers, then persists the exact original.
        receipt = upgrade_command(coordinator, args, "upgrade-apply", *common,
                                  "-upgrade-review-sha256", reviewed, "-approve-local")
        upgrade_postflight(args, receipt, review)


def original_layout_upgrade(args, host_digest):
    receipt_path = Path(LAYOUT_V1_FORWARD_FENCE)
    candidate = Path(LAYOUT_V1_FORWARD_CANDIDATE)
    if path_present(FORWARD_RECEIPT) or path_present(FORWARD_STAGED) or path_present(DOWNGRADE_COORDINATOR):
        raise InstallError("UPGRADE_LAYOUT_ORIGINAL_CONFLICT")
    original, _ = private_json(receipt_path, 0, mode=0o644)
    review = original.get("review", {})
    if (original.get("schema") != 4 or not valid_forward_review_schema(review)
            or not review.get("layout_upgrade") or review.get("project") != args.project
            or not SHA_RE.fullmatch(str(review.get("review_sha256", "")))
            or original.get("phase") not in ("DRAINING", "SEALED", "MIGRATING", "ACTIVATING", "STARTING", "COMPLETE")):
        raise InstallError("UPGRADE_LAYOUT_ORIGINAL_UNVERIFIED")
    target = review["target"]["sha256"]
    installed_sha = root_binary_sha(INSTALLED_BINARY)
    if installed_sha not in (review["source"]["sha256"], target):
        raise InstallError("UPGRADE_INVOKING_EXECUTABLE_NOT_ORIGINAL")
    if path_present(candidate):
        if root_binary_sha(candidate) != target:
            raise InstallError("UPGRADE_LAYOUT_ORIGINAL_CANDIDATE_UNVERIFIED")
        coordinator = candidate
    elif installed_sha == target and original.get("phase") == "COMPLETE":
        coordinator = INSTALLED_BINARY
    else:
        raise InstallError("UPGRADE_LAYOUT_ORIGINAL_CANDIDATE_MISSING: use exact original CLI recovery")
    status = upgrade_command(coordinator, args, "upgrade-status")
    if (status.get("schema") != original["schema"] or status.get("review") != review
            or status.get("phase") != original["phase"] or status.get("layout_move") != original.get("layout_move")):
        raise InstallError("UPGRADE_LAYOUT_ORIGINAL_CHANGED")
    if args.upgrade_status:
        return
    if (review["review_sha256"] != args.upgrade_review_sha256
            or args.confirm_host_sha256 != host_digest or current_host_digest() != host_digest):
        raise InstallError("UPGRADE_EXACT_ORIGINAL_REVIEW_REQUIRED")
    receipt = upgrade_command(coordinator, args, "upgrade-resume",
                              "-upgrade-review-sha256", review["review_sha256"], "-approve-local")
    upgrade_postflight(args, receipt, review)


def decode_forward_admission(value, wire_sha=None):
    # Stable v1 startup projection. The wrapper selects fixed trusted paths
    # using this header; only the Go coordinator validates the opaque body.
    try:
        if set(value) != {"admission", "body"}:
            raise ValueError("envelope shape")
        h = value["admission"]
        hashes = {"host_sha256", "review_sha256", "source_sha256", "target_sha256",
                  "coordinator_sha256", "target_manifest_sha256", "body_sha256"}
        if (not isinstance(h, dict) or set(h) != hashes | {"version", "lineage", "phase",
                    "project", "target_schema", "target_layout"}
                or type(h["version"]) is not int or h["version"] != 1
                or h["lineage"] != CURRENT_FORWARD_BASELINE
                or h["phase"] not in ("DRAINING", "SEALED", "MIGRATING", "ACTIVATING", "STARTING", "COMPLETE")
                or not re.fullmatch(r"user-[1-9][0-9]{0,9}", h["project"])
                or any(not isinstance(h[k], str) or not SHA_RE.fullmatch(h[k]) for k in hashes)
                or h["source_sha256"] == h["target_sha256"]
                or h["coordinator_sha256"] not in (h["source_sha256"], h["target_sha256"])
                or any(type(h[k]) is not int or h[k] <= 0 for k in ("target_schema", "target_layout"))
                or not isinstance(value["body"], str) or len(value["body"]) > 87384):
            raise ValueError("header shape")
        body = base64.b64decode(value["body"], validate=True)
        if (not body or len(body) > 65536 or digest(body) != h["body_sha256"]
                or base64.b64encode(body).decode("ascii") != value["body"]):
            raise ValueError("body digest")
        if wire_sha is not None:
            # Identical field order and compact encoding as Go v1. Bind the
            # actual file digest to canonical bytes so duplicate keys or
            # ambiguous spellings cannot be accepted by the Python reader.
            fields = ("version", "lineage", "phase", "host_sha256", "project",
                      "review_sha256", "source_sha256", "target_sha256",
                      "coordinator_sha256", "target_manifest_sha256",
                      "target_schema", "target_layout", "body_sha256")
            canonical = (json.dumps({"admission": {k: h[k] for k in fields},
                                     "body": value["body"]}, separators=(",", ":"))+"\n").encode("ascii")
            if len(canonical) > 96*1024 or digest(canonical) != wire_sha:
                raise ValueError("noncanonical wire")
        return h, body
    except (KeyError, ValueError, TypeError, AttributeError) as exc:
        raise InstallError("UPGRADE_ADMISSION_HEADER_UNVERIFIED") from exc


def original_upgrade(args, host_digest):
    if path_present(Path(LAYOUT_V1_FORWARD_FENCE)):
        raise InstallError("UPGRADE_UNSUPPORTED_BASELINE: preserve original")
    # Status/resume never acquire a replacement release or rebase an original.
    installed_sha = root_binary_sha(INSTALLED_BINARY)
    print("host_machine_id_sha256=" + host_digest, flush=True)
    observer = INSTALLED_BINARY
    h = None
    handoff = not path_present(FORWARD_RECEIPT) and path_present(DOWNGRADE_COORDINATOR)
    receipt_path = DOWNGRADE_HANDOFF if handoff else FORWARD_RECEIPT
    if handoff and not path_present(receipt_path):
        raise InstallError("DOWNGRADE_ORIGINAL_HANDOFF_UNVERIFIED")
    if path_present(receipt_path):
        original, wire_sha = private_json(receipt_path, 0, mode=0o644)
        h, _ = decode_forward_admission(original, wire_sha)
        if (h["host_sha256"] != current_host_digest("boxweave-native-host-v1|") or h["project"] != args.project
                or installed_sha not in (h["source_sha256"], h["target_sha256"])):
            raise InstallError("UPGRADE_EXACT_ORIGINAL_REVIEW_REQUIRED")
        down = h["coordinator_sha256"] == h["source_sha256"]
        if handoff and (not down or h["phase"] != "COMPLETE"
                        or installed_sha != h["target_sha256"] or path_present(FORWARD_STAGED)):
            raise InstallError("DOWNGRADE_ORIGINAL_HANDOFF_UNVERIFIED")
        if down:
            if path_present(DOWNGRADE_COORDINATOR):
                if root_binary_sha(DOWNGRADE_COORDINATOR) != h["coordinator_sha256"]:
                    raise InstallError("DOWNGRADE_EXACT_SOURCE_COORDINATOR_UNVERIFIED")
                observer = DOWNGRADE_COORDINATOR
            elif h["phase"] not in ("DRAINING", "SEALED") or installed_sha != h["coordinator_sha256"]:
                raise InstallError("DOWNGRADE_EXACT_SOURCE_COORDINATOR_MISSING")
        else:
            if path_present(FORWARD_STAGED):
                if root_binary_sha(FORWARD_STAGED) != h["coordinator_sha256"]:
                    raise InstallError("UPGRADE_ORIGINAL_STAGED_CANDIDATE_UNVERIFIED")
                observer = FORWARD_STAGED
            elif installed_sha != h["coordinator_sha256"] or h["phase"] != "COMPLETE":
                raise InstallError("UPGRADE_ORIGINAL_CANDIDATE_MISSING: run upgrade-status with the exact original newer coordinator; see Doctor/Recover")
    elif path_present(FORWARD_STAGED):
        raise InstallError("UPGRADE_ORPHAN_STAGE: preserve original candidate; local review required")
    status = upgrade_command(observer, args, "upgrade-status")
    review = status.get("review", {})
    if h is not None:
        target = review.get("target", {})
        if (status.get("phase") != h["phase"] or review.get("review_sha256") != h["review_sha256"]
                or review.get("project") != h["project"] or review.get("host_sha256") != h["host_sha256"]
                or review.get("baseline") != h["lineage"]
                or review.get("source", {}).get("sha256") != h["source_sha256"]
                or target.get("sha256") != h["target_sha256"]
                or target.get("build", {}).get("state_schema") != h["target_schema"]
                or target.get("build", {}).get("filesystem_layout") != h["target_layout"]
                or review.get("transition") != ("DOWNGRADE" if down else "FORWARD")):
            raise InstallError("UPGRADE_ORIGINAL_RECEIPT_CHANGED")
    elif status.get("phase") != "IDLE":
        raise InstallError("UPGRADE_ORIGINAL_RECEIPT_CHANGED")
    if args.upgrade_status:
        return
    if (h is None or review.get("review_sha256") != args.upgrade_review_sha256
            or args.confirm_host_sha256 != host_digest or current_host_digest() != host_digest):
        raise InstallError("UPGRADE_EXACT_ORIGINAL_REVIEW_REQUIRED")
    require_lan_maintenance(review)
    if path_present(FORWARD_STAGED):
        # The observer's own digest was checked above. Independently bind
        # the staged target for reverse transitions as well.
        if root_binary_sha(FORWARD_STAGED) != h["target_sha256"]:
            raise InstallError("UPGRADE_ORIGINAL_STAGED_CANDIDATE_UNVERIFIED")
    elif h["phase"] != "COMPLETE":
        raise InstallError("UPGRADE_ORIGINAL_CANDIDATE_MISSING")
    receipt = upgrade_command(observer, args, "upgrade-resume",
                              "-upgrade-review-sha256", h["review_sha256"], "-approve-local")
    upgrade_postflight(args, receipt, review)


FIRST_WAVE_OS = {
    ("ubuntu", "24.04"): "noble",
    ("ubuntu", "26.04"): "resolute",
    ("debian", "12"): "bookworm",
    ("debian", "13"): "trixie",
}
ZABBLY_FINGERPRINT = "4EFC590696CB15B87C73A3AD82CC8797C838DCFD"
ZABBLY_KEY_URL = "https://pkgs.zabbly.com/key.asc"
ZABBLY_STABLE_URI = "https://pkgs.zabbly.com/incus/stable"
HOST_PREP_PACKAGES = (
    "ca-certificates", "curl", "gnupg", "python3", "dnsmasq-base",
    "conntrack", "nftables", "iproute2", "zstd",
)
MIN_STORAGE_FREE = 2 * 1024 * 1024 * 1024
APPARMOR_PARSER_CONF = "/etc/apparmor/parser.conf"
APPARMOR_KERNEL_AF_UNIX = "/sys/kernel/security/apparmor/features/network/af_unix"


def os_release_map(text=None):
    raw = Path("/etc/os-release").read_text(encoding="utf-8") if text is None else text
    values = {}
    for line in raw.splitlines():
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        values[key] = value.strip().strip('"')
    return values


def first_wave_suite(release=None):
    info = os_release_map() if release is None else release
    return FIRST_WAVE_OS.get((info.get("ID", ""), info.get("VERSION_ID", "")))


def systemd_available():
    return Path("/run/systemd/system").is_dir()


def command_output(argv, timeout=60):
    result = subprocess.run(argv, check=False, capture_output=True, text=True, timeout=timeout)
    if result.returncode != 0:
        raise InstallError("command failed: " + " ".join(argv) + ": " + (result.stderr or result.stdout).strip())
    return result.stdout


def dpkg_package_installed(name):
    result = subprocess.run(["dpkg-query", "-W", "-f=${Status}", name],
                            check=False, capture_output=True, text=True, timeout=15)
    return result.returncode == 0 and result.stdout.strip() == "install ok installed"


def package_installed(name):
    if dpkg_package_installed(name):
        return True
    # Ubuntu and Debian can ship the gpg tools without the gnupg metapackage.
    # Nested Ubuntu 24.04 images and the S25 inner apt set install gpg only.
    return name == "gnupg" and dpkg_package_installed("gpg")


def missing_host_packages(extra=()):
    missing = [name for name in HOST_PREP_PACKAGES + tuple(extra) if not package_installed(name)]
    readers_ok = True
    try:
        retirement_reader_preflight()
    except InstallError:
        readers_ok = False
    if not readers_ok:
        for name in ("iproute2", "nftables", "conntrack"):
            if name not in missing:
                missing.append(name)
    if not Path("/usr/bin/zstd").is_file() and "zstd" not in missing:
        missing.append("zstd")
    return missing


def parse_incus_version(text):
    match = re.search(r"([0-9]+)\.([0-9]+)", text or "")
    if not match:
        return None
    return int(match.group(1)), int(match.group(2))


def incus_version_supported(text):
    parsed = parse_incus_version(text)
    return parsed is not None and (parsed[0] > 7 or (parsed[0] == 7 and parsed[1] >= 5))


def installed_incus_package_version():
    result = subprocess.run(["dpkg-query", "-W", "-f=${Status} ${Version}", "incus"],
                            check=False, capture_output=True, text=True, timeout=15)
    line = result.stdout.strip()
    if result.returncode == 0 and line.startswith("install ok installed "):
        return line[len("install ok installed "):]
    return None


def incus_daemon_active():
    if not systemd_available():
        return False
    result = subprocess.run(["systemctl", "is-active", "--quiet", "incus.service"],
                            check=False, timeout=15)
    return result.returncode == 0


def incus_inventory():
    instances, projects = [], []
    if not shutil_which("incus"):
        return instances, projects
    try:
        instances = json.loads(command_output(["incus", "list", "--all-projects", "--format", "json"], timeout=30) or "[]")
        projects = json.loads(command_output(["incus", "project", "list", "--format", "json"], timeout=30) or "[]")
    except (InstallError, json.JSONDecodeError):
        if systemd_available() and not incus_daemon_active():
            return "stopped", "stopped"
        return None, None
    if not isinstance(instances, list) or not isinstance(projects, list):
        return None, None
    return instances, projects


def shutil_which(name):
    for folder in ("/usr/sbin", "/usr/bin", "/sbin", "/bin"):
        path = Path(folder) / name
        if path.is_file() and os.access(path, os.X_OK):
            return str(path)
    return None


def unescape_mountinfo(path):
    return re.sub(r"\\([0-7]{3})", lambda match: chr(int(match.group(1), 8)), path)


def storage_mount_allowed(point):
    if point == "/":
        return True
    blocked = ("/boot", "/home", "/usr", "/snap", "/tmp", "/proc", "/sys", "/dev", "/run",
               "/var/lib/incus", "/var/lib/boxweave", "/mnt/shares")
    return not any(point == prefix or point.startswith(prefix + "/") for prefix in blocked)


def storage_candidates(mountinfo=None, usage=None):
    raw = Path("/proc/self/mountinfo").read_text(encoding="utf-8") if mountinfo is None else mountinfo
    found = []
    skip_fs = {"tmpfs", "devtmpfs", "proc", "sysfs", "cgroup", "cgroup2", "overlay", "squashfs",
               "devpts", "securityfs", "pstore", "bpf", "tracefs", "debugfs", "fusectl",
               "configfs", "mqueue", "hugetlbfs", "autofs", "rpc_pipefs", "nsfs", "ramfs"}
    for line in raw.splitlines():
        halves = line.split(" - ", 1)
        if len(halves) != 2:
            continue
        left, right = halves[0].split(), halves[1].split()
        if len(left) < 6 or len(right) < 3:
            continue
        point, options, fstype = unescape_mountinfo(left[4]), left[5] + "," + right[2], right[0]
        if fstype in skip_fs or "ro" in options.split(",") or not storage_mount_allowed(point):
            continue
        score, reason = 0, "generic"
        if fstype == "btrfs":
            score, reason = 300, "btrfs"
        elif fstype == "zfs":
            score, reason = 250, "zfs-quota"
        elif fstype in ("ext4", "xfs") and ("prjquota" in options.split(",") or "pquota" in options.split(",")):
            score, reason = 200, fstype + "-project-quota"
        elif fstype in ("ext4", "xfs"):
            score, reason = 50, fstype
        else:
            continue
        try:
            if usage is None:
                st = os.statvfs(point)
                free = st.f_bavail * st.f_frsize
            else:
                free = usage(point)
        except OSError:
            continue
        if free < MIN_STORAGE_FREE:
            continue
        found.append({"mount": point, "fstype": fstype, "score": score, "reason": reason, "free": free})
    found.sort(key=lambda row: (row["score"], 0 if row["mount"] == "/" else 1, row["free"]), reverse=True)
    return found


def choose_storage(candidates=None):
    rows = storage_candidates() if candidates is None else candidates
    if not rows:
        return {"driver": "dir", "source": "", "mount": "/", "reason": "fallback-dir", "free": 0}
    best = rows[0]
    if best["fstype"] == "btrfs":
        source = "/var/lib/incus/storage-pools/default" if best["mount"] == "/" else best["mount"].rstrip("/") + "/incus"
        return {"driver": "btrfs", "source": source, "mount": best["mount"], "reason": best["reason"], "free": best["free"]}
    # Directory storage on the selected mount keeps the files on a quota-capable
    # filesystem without creating a new ZFS dataset or reformatting a disk.
    source = "" if best["mount"] == "/" else best["mount"].rstrip("/") + "/incus"
    driver = "btrfs" if best["fstype"] == "btrfs" else "dir"
    if driver == "btrfs" and best["mount"] == "/":
        source = "/var/lib/incus/storage-pools/default"
    return {"driver": driver, "source": source, "mount": best["mount"], "reason": best["reason"], "free": best["free"]}


def apt_candidate_version(package="incus"):
    output = command_output(["apt-cache", "policy", package], timeout=30)
    for line in output.splitlines():
        if line.strip().startswith("Candidate:"):
            value = line.split(":", 1)[1].strip()
            return None if value in ("", "(none)") else value
    return None


def host_prep_journal():
    path = Path(HOST_PREP_JOURNAL)
    if not path_present(path):
        return None
    record, _ = private_json(path, 0)
    return record


def read_optional_text(path):
    try:
        return Path(path).read_text(encoding="utf-8")
    except OSError:
        return ""


def apparmor_policy_features_pin(conf_text=None):
    text = read_optional_text(APPARMOR_PARSER_CONF) if conf_text is None else conf_text
    found = ""
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        if stripped.startswith("policy-features="):
            found = stripped.split("=", 1)[1].strip()
    return found


def features_file_mediates_af_unix(path):
    return "af_unix" in read_optional_text(path)


def kernel_mediates_af_unix(value=None):
    observed = read_optional_text(APPARMOR_KERNEL_AF_UNIX).strip().lower() if value is None else str(value).strip().lower()
    return observed == "yes"


def apparmor_unix_compile_mismatch(conf_text=None, features_text=None, kernel_af_unix=None):
    pin = apparmor_policy_features_pin(conf_text)
    if not pin or not kernel_mediates_af_unix(kernel_af_unix):
        return False
    if features_text is None:
        return not features_file_mediates_af_unix(pin)
    return "af_unix" not in features_text


def planned_apparmor_unix_features(suite, mismatch=None):
    if mismatch is None:
        mismatch = apparmor_unix_compile_mismatch()
    if mismatch or suite in ("bookworm", "trixie"):
        return "kernel"
    return "unchanged"


def ensure_apparmor_unix_features():
    if not apparmor_unix_compile_mismatch():
        return False
    path = Path(APPARMOR_PARSER_CONF)
    pin = apparmor_policy_features_pin()
    text = path.read_text(encoding="utf-8")
    lines = []
    changed = False
    for line in text.splitlines(keepends=True):
        if pin and line.strip() == "policy-features=" + pin:
            newline = "\n" if line.endswith("\n") else ""
            lines.append("# BoxWeave keeps AppArmor enabled and compiles policy against kernel features so nested Incus unix sockets remain mediated." + newline)
            lines.append("#" + line.lstrip("#"))
            changed = True
        else:
            lines.append(line)
    if not changed:
        return False
    path.write_text("".join(lines), encoding="utf-8")
    if systemd_available():
        subprocess.run(["systemctl", "try-restart", "incus.service", "incus-user.service"],
                       check=False, timeout=60)
    return True


def incus_user_failure_detail():
    chunks = []
    for argv in (
        ["systemctl", "status", "incus-user.service", "--no-pager", "-l"],
        ["journalctl", "-u", "incus-user.service", "-n", "40", "--no-pager"],
    ):
        result = subprocess.run(argv, check=False, capture_output=True, text=True, timeout=20)
        text = ((result.stdout or "") + (result.stderr or "")).strip()
        if text:
            chunks.append(text)
    return "\n".join(chunks)[-2000:]


def host_prep_needed():
    journal = None
    try:
        journal = host_prep_journal()
    except (InstallError, OSError, ValueError, json.JSONDecodeError):
        return True
    if journal and journal.get("status") == "STARTED":
        return True
    if apparmor_unix_compile_mismatch():
        return True
    try:
        pwd.getpwnam("boxweave")
        identity = True
    except KeyError:
        identity = False
    socket_ok = Path(RESTRICTED_SOCKET).exists()
    version_ok = False
    pkg = installed_incus_package_version()
    if pkg:
        version_ok = incus_version_supported(pkg)
    elif shutil_which("incus"):
        try:
            version_ok = incus_version_supported(command_output(["incus", "version"], timeout=15))
        except InstallError:
            version_ok = False
    helpers_missing = bool(missing_host_packages())
    if identity and socket_ok and version_ok:
        # Compatible reuse keeps the existing controller-plan contract once the
        # native readers exist. A first-wave host that is otherwise prepared
        # still needs host preparation when those helpers are missing, because
        # --plan native review fails before a later apply can install them.
        return bool(first_wave_suite()) and helpers_missing
    if identity and socket_ok and not pkg and not shutil_which("incus"):
        # A confined identity and user socket without an observable daemon
        # version remain on the existing native-plan checks.
        return bool(first_wave_suite()) and helpers_missing
    return True


def build_host_prep_plan():
    release = os_release_map()
    suite = first_wave_suite(release)
    plan = {
        "os_id": release.get("ID", ""),
        "os_version": release.get("VERSION_ID", ""),
        "suite": suite or "",
        "nanny": bool(suite),
        "systemd": systemd_available(),
        "missing_packages": missing_host_packages(("btrfs-progs",) if choose_storage()["driver"] == "btrfs" else ()),
        "incus_action": "reuse",
        "incus_current": installed_incus_package_version() or "",
        "incus_candidate": "",
        "storage": choose_storage(),
        "create_service_user": True,
        "shared_host": False,
        "daemon_stopped": False,
        "interrupted": False,
        "apparmor_unix_features": planned_apparmor_unix_features(suite or ""),
        "zabbly_source": "unchanged",
        "blockers": [],
    }
    journal = None
    try:
        journal = host_prep_journal()
    except (InstallError, OSError, ValueError, json.JSONDecodeError):
        plan["blockers"].append("host preparation journal is unreadable; preserve the original receipt")
    if journal and journal.get("status") == "STARTED":
        plan["interrupted"] = True
    try:
        pwd.getpwnam("boxweave")
        plan["create_service_user"] = False
    except KeyError:
        plan["create_service_user"] = True
    if not plan["systemd"]:
        plan["blockers"].append("systemd is required")
    instances, projects = incus_inventory()
    observed = plan["incus_current"]
    if not observed and shutil_which("incus"):
        try:
            observed = command_output(["incus", "version"], timeout=15)
        except InstallError:
            observed = ""
    current_supported = incus_version_supported(observed)
    if instances == "stopped":
        plan["daemon_stopped"] = True
        instances, projects = [], []
    if current_supported:
        plan["incus_action"] = "reuse"
        if projects and any(isinstance(row, dict) and row.get("name") not in (None, "default") for row in projects):
            plan["shared_host"] = True
        try:
            candidate = apt_candidate_version("incus")
            if candidate:
                plan["incus_candidate"] = candidate
        except InstallError:
            pass
    elif not suite:
        plan["incus_action"] = "manual"
        if not current_supported or not Path(RESTRICTED_SOCKET).exists():
            plan["blockers"].append("automatic host preparation supports Ubuntu 24.04/26.04 and Debian 12/13; prepare a compatible Incus daemon first")
    else:
        try:
            candidate = apt_candidate_version("incus")
            if candidate:
                plan["incus_candidate"] = candidate
        except InstallError:
            pass
        if instances is None:
            plan["blockers"].append("Incus inventory unavailable")
            plan["incus_action"] = "blocked"
        elif instances:
            plan["incus_action"] = "blocked_instances"
            plan["blockers"].append("Incus is missing or too old, and this daemon already has containers; upgrade Incus yourself")
        elif projects and any(isinstance(row, dict) and row.get("name") not in (None, "default") for row in projects):
            plan["incus_action"] = "blocked_shared"
            plan["blockers"].append("Incus is missing or too old, and foreign Projects are present; upgrade Incus yourself")
        else:
            plan["incus_action"] = "upgrade" if plan["incus_current"] or shutil_which("incus") else "install"
    plan["zabbly_source"] = planned_zabbly_source(suite or "", plan["incus_action"])
    plan["host_prep_sha256"] = host_prep_digest(plan)
    return plan


def host_prep_digest(plan):
    payload = {k: plan[k] for k in plan if k not in ("host_prep_sha256", "incus_candidate")}
    storage = dict(payload.get("storage") or {})
    storage.pop("free", None)
    payload["storage"] = storage
    return digest(json.dumps(payload, sort_keys=True, separators=(",", ":")).encode())


def print_host_prep_plan(plan):
    print("BoxWeave host preparation plan")
    print("os=" + plan["os_id"] + " " + plan["os_version"])
    print("nanny=" + ("yes" if plan["nanny"] else "no"))
    print("missing_packages=" + (",".join(plan["missing_packages"]) or "(none)"))
    print("incus_action=" + plan["incus_action"])
    print("incus_current=" + (plan["incus_current"] or "(none)"))
    candidate = plan["incus_candidate"]
    if plan["incus_action"] in ("install", "upgrade") and (
            not candidate or not incus_version_supported(candidate)):
        candidate = ""
    print("incus_candidate=" + (candidate or "(selected at apply from signed Zabbly stable)"))
    print("storage_driver=" + plan["storage"]["driver"])
    print("storage_source=" + (plan["storage"]["source"] or "(default)"))
    print("storage_reason=" + plan["storage"]["reason"])
    print("storage_free=" + str(plan["storage"].get("free", 0)))
    print("create_service_user=" + str(plan["create_service_user"]).lower())
    if plan.get("apparmor_unix_features") == "kernel":
        print("apparmor_unix_features=kernel; AppArmor stays enabled and Debian parser policy-features are compiled against the running kernel when the distro pin omits unix mediation")
    if plan.get("daemon_stopped"):
        print("daemon_stopped=yes; apply starts Incus and rechecks inventory before any upgrade")
    if plan.get("interrupted"):
        print("interrupted=yes; review this remaining plan and resume the original host preparation")
    if plan.get("shared_host"):
        print("shared_host=yes; existing Projects stay in place and Incus is reused")
    if plan.get("zabbly_source") in ("install", "ensure", "present"):
        print("zabbly_source=" + plan["zabbly_source"])
        if plan["zabbly_source"] == "ensure":
            print("Compatible Incus is reused; apply adds the signed Zabbly stable source without upgrading Incus.")
    print("host_prep_sha256=" + plan["host_prep_sha256"])
    for blocker in plan["blockers"]:
        print("blocker=" + blocker)


def zabbly_key_fingerprint(path):
    if not Path(path).is_file():
        return ""
    try:
        output = command_output(["gpg", "--show-keys", "--with-colons", str(path)], timeout=15)
    except InstallError:
        return ""
    for line in output.splitlines():
        fields = line.split(":")
        if fields and fields[0] == "fpr" and len(fields) > 9:
            return fields[9]
    return ""


def zabbly_source_ready(suite):
    if not suite:
        return False
    key_path = Path("/etc/apt/keyrings/zabbly.asc")
    source_path = Path("/etc/apt/sources.list.d/zabbly-incus-stable.sources")
    pin_path = Path("/etc/apt/preferences.d/zabbly-incus")
    if zabbly_key_fingerprint(key_path) != ZABBLY_FINGERPRINT:
        return False
    try:
        source = source_path.read_text(encoding="utf-8")
        pin = pin_path.read_text(encoding="utf-8")
    except OSError:
        return False
    arch = {"x86_64": "amd64", "aarch64": "arm64"}.get(platform.machine())
    return bool(
        arch
        and "Enabled: yes" in source
        and ("URIs: " + ZABBLY_STABLE_URI) in source
        and ("Suites: " + suite) in source
        and "Signed-By: /etc/apt/keyrings/zabbly.asc" in source
        and ("Architectures: " + arch) in source
        and "Pin: origin pkgs.zabbly.com" in pin
        and "Pin-Priority: 1001" in pin
    )


def planned_zabbly_source(suite, incus_action):
    if not suite:
        return "unchanged"
    if incus_action in ("install", "upgrade"):
        return "install"
    if incus_action == "reuse":
        return "present" if zabbly_source_ready(suite) else "ensure"
    return "unchanged"


def ensure_zabbly_source(suite):
    key_path = Path("/etc/apt/keyrings/zabbly.asc")
    source_path = Path("/etc/apt/sources.list.d/zabbly-incus-stable.sources")
    Path("/etc/apt/keyrings").mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="boxweave-zabbly-") as folder:
        key_file = Path(folder) / "key.asc"
        command_output(["curl", "-fsSL", "--retry", "2", "--max-time", "35", ZABBLY_KEY_URL, "-o", str(key_file)], timeout=45)
        fingerprints = command_output(["gpg", "--show-keys", "--with-colons", str(key_file)], timeout=15)
        found = ""
        for line in fingerprints.splitlines():
            fields = line.split(":")
            if fields and fields[0] == "fpr" and len(fields) > 9:
                found = fields[9]
                break
        if found != ZABBLY_FINGERPRINT:
            raise InstallError("unexpected Incus signing key")
        key_path.write_bytes(key_file.read_bytes())
        os.chmod(key_path, 0o644)
    arch = {"x86_64": "amd64", "aarch64": "arm64"}[platform.machine()]
    source_path.write_text(
        "Enabled: yes\nTypes: deb\nURIs: " + ZABBLY_STABLE_URI + "\nSuites: " + suite +
        "\nComponents: main\nArchitectures: " + arch + "\nSigned-By: /etc/apt/keyrings/zabbly.asc\n",
        encoding="utf-8")
    os.chmod(source_path, 0o644)
    pin_path = Path("/etc/apt/preferences.d/zabbly-incus")
    pin_path.write_text(
        "Package: incus incus-base incus-client incus-ui-canonical\n"
        "Pin: origin pkgs.zabbly.com\n"
        "Pin-Priority: 1001\n",
        encoding="utf-8")
    os.chmod(pin_path, 0o644)


def apt_install(packages):
    if not packages:
        return
    env = os.environ.copy()
    env["DEBIAN_FRONTEND"] = "noninteractive"
    subprocess.run(["apt-get", "-o", "APT::Update::Error-Mode=any", "update"], check=True, timeout=180, env=env)
    subprocess.run(["apt-get", "install", "-y", "--no-install-recommends", *packages],
                   check=True, timeout=600, env=env)


def write_host_prep_journal(record):
    root = Path(LAYOUT_V2_ROOT)
    if not root.exists():
        root.mkdir(mode=0o755)
    maintenance = Path(LAYOUT_V2_MAINTENANCE_DIR)
    if not maintenance.exists():
        maintenance.mkdir(mode=0o711)
    os.chmod(maintenance, 0o711)
    path = Path(HOST_PREP_JOURNAL)
    tmp = path.with_name(path.name + ".tmp")
    data = json.dumps(record, sort_keys=True, separators=(",", ":")).encode() + b"\n"
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW, 0o600)
    try:
        os.write(fd, data)
        os.fsync(fd)
    finally:
        os.close(fd)
    os.replace(tmp, path)
    os.chmod(path, 0o600)
    dirfd = os.open(str(path.parent), os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(dirfd)
    finally:
        os.close(dirfd)


def enable_incus_units():
    units = []
    for unit in ("incus.socket", "incus.service", "incus-user.socket", "incus-user.service"):
        listed = subprocess.run(["systemctl", "list-unit-files", unit, "--no-legend"],
                                check=False, capture_output=True, text=True, timeout=30)
        if listed.returncode == 0 and unit in listed.stdout:
            units.append(unit)
    if "incus.service" not in units and "incus.socket" not in units:
        units.append("incus.service")
    subprocess.run(["systemctl", "enable", "--now", *units], check=True, timeout=60)


def ipv4_usable(prefix):
    network = ipaddress.ip_network(prefix, strict=False)
    if network.version != 4 or not 16 <= network.prefixlen <= 30:
        return 0
    return network.num_addresses - 3


def ipv4_select(old, blocked):
    current = ipaddress.ip_interface(old)
    network = current.network
    if ipv4_usable(old) == 0 or not current.ip.is_private or current.ip == network.network_address:
        raise InstallError("invalid fresh IPv4 bridge gateway")
    blocked_nets = [ipaddress.ip_network(item, strict=False) for item in blocked]

    def disjoint(candidate):
        return all(not candidate.overlaps(item) for item in blocked_nets)

    if not disjoint(network):
        raise InstallError("fresh bridge already overlaps foreign native network or host route")
    if network.prefixlen <= 21:
        return str(current)
    wider = ipaddress.ip_interface(str(current.ip) + "/21")
    if disjoint(wider.network):
        return str(wider)
    for second in range(256):
        for third in range(0, 256, 8):
            candidate = ipaddress.ip_interface("10.%d.%d.1/21" % (second, third))
            if disjoint(candidate.network):
                return str(candidate)
    return str(current)


def enlarge_fresh_user_bridge():
    uid = pwd.getpwnam("boxweave").pw_uid
    project, bridge = "user-" + str(uid), "incusbr-" + str(uid)
    instances, projects = incus_inventory()
    if instances in (None, "stopped") or instances:
        print("ipv4_enlargement=skipped; native inventory is not an exclusive empty daemon")
        return
    names = [row.get("name") for row in projects or [] if isinstance(row, dict)]
    if set(names) - {"default", project}:
        print("ipv4_enlargement=skipped; foreign Projects remain on this daemon")
        return
    try:
        network = json.loads(command_output(["incus", "query", "/1.0/networks/" + bridge], timeout=30))
    except (InstallError, json.JSONDecodeError):
        print("ipv4_enlargement=skipped; per-user bridge is not independently observable")
        return
    config = network.get("config") if isinstance(network, dict) else None
    if not isinstance(config, dict) or not config.get("ipv4.address"):
        print("ipv4_enlargement=skipped; per-user bridge IPv4 is unverified")
        return
    blocked = []
    try:
        routes = json.loads(command_output(["ip", "-j", "-4", "route", "show", "table", "all"], timeout=15) or "[]")
    except (InstallError, json.JSONDecodeError):
        print("ipv4_enlargement=skipped; host route inventory unavailable")
        return
    current = ipaddress.ip_interface(config["ipv4.address"]).network
    for row in routes if isinstance(routes, list) else []:
        dst = row.get("dst") if isinstance(row, dict) else None
        if not dst or dst == "default":
            continue
        try:
            prefix = ipaddress.ip_network(dst, strict=False)
        except ValueError:
            print("ipv4_enlargement=skipped; host route inventory unverified")
            return
        if prefix.version == 4 and prefix.prefixlen and not (
                row.get("dev") == bridge and prefix.subnet_of(current)):
            blocked.append(str(prefix))
    try:
        chosen = ipv4_select(config["ipv4.address"], blocked)
    except InstallError as exc:
        print("ipv4_enlargement=skipped; " + str(exc))
        return
    if chosen == config["ipv4.address"] or ipaddress.ip_interface(chosen).network == current:
        print("ipv4_bridge_prefix=" + config["ipv4.address"])
        return
    command_output(["incus", "network", "set", bridge, "ipv4.address", chosen], timeout=30)
    after = json.loads(command_output(["incus", "query", "/1.0/networks/" + bridge], timeout=30))
    observed = ((after.get("config") or {}).get("ipv4.address") if isinstance(after, dict) else None)
    if observed != chosen:
        raise InstallError("fresh IPv4 update not independently verified; inspect before further effects")
    print("ipv4_bridge_prefix=" + chosen)


def prepare_storage_source(storage):
    source = storage.get("source") or ""
    if not source:
        return
    path = Path(source)
    if storage["driver"] == "dir":
        path.mkdir(parents=True, exist_ok=True)
        return
    # Incus creates a managed Btrfs pool directory itself and refuses an
    # existing path under /var/lib/incus/storage-pools. An empty leftover
    # directory from a deleted dir pool is unused and can be removed.
    if not path.exists():
        return
    if path.is_symlink() or not path.is_dir():
        raise InstallError("planned storage source is not an unused directory path")
    try:
        next(path.iterdir())
    except StopIteration:
        path.rmdir()
        return
    raise InstallError("planned storage source already exists and is not empty")


def initialize_incus(storage):
    if storage["driver"] == "btrfs" and not package_installed("btrfs-progs"):
        apt_install(["btrfs-progs"])
    prepare_storage_source(storage)
    preseed = {
        "config": {},
        "networks": [{"name": "incusbr0", "type": "bridge",
                      "config": {"ipv4.address": "auto", "ipv6.address": "auto"}}],
        "storage_pools": [{"name": "default", "driver": storage["driver"],
                           "config": ({"source": storage["source"]} if storage["source"] else {})}],
        "profiles": [{"name": "default", "devices": {
            "root": {"path": "/", "pool": "default", "type": "disk"},
            "eth0": {"name": "eth0", "network": "incusbr0", "type": "nic"},
        }}],
    }
    subprocess.run(["incus", "admin", "init", "--preseed"], input=json.dumps(preseed),
                   check=True, text=True, timeout=180)
    verify_default_storage(storage)


def list_storage_pools():
    try:
        pools = json.loads(command_output(["incus", "storage", "list", "--format", "json"], timeout=30) or "[]")
    except (InstallError, json.JSONDecodeError):
        return None
    return pools if isinstance(pools, list) else None


def default_storage_record():
    try:
        pool = json.loads(command_output(["incus", "query", "/1.0/storage-pools/default"], timeout=30))
    except (InstallError, json.JSONDecodeError):
        return None
    return pool if isinstance(pool, dict) else None


def verify_default_storage(storage):
    pool = default_storage_record()
    if not pool or pool.get("driver") != storage["driver"]:
        raise InstallError("planned storage driver was not independently verified")
    source = (pool.get("config") or {}).get("source") or ""
    if storage.get("source") and source != storage["source"]:
        raise InstallError("planned storage source was not independently verified")


def replace_empty_default_storage(storage):
    instances, _ = incus_inventory()
    if instances not in ([],):
        raise InstallError("refusing storage replacement; daemon inventory is not an exclusive empty host")
    try:
        volumes = json.loads(command_output(
            ["incus", "storage", "volume", "list", "default", "--format", "json"], timeout=30) or "[]")
    except (InstallError, json.JSONDecodeError) as exc:
        raise InstallError("default storage volumes are unverified") from exc
    if volumes:
        raise InstallError("default storage pool is not empty; refuse replacement")
    subprocess.run(["incus", "profile", "device", "remove", "default", "root"],
                   check=False, timeout=30, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    command_output(["incus", "storage", "delete", "default"], timeout=60)
    if storage["driver"] == "btrfs" and not package_installed("btrfs-progs"):
        apt_install(["btrfs-progs"])
    prepare_storage_source(storage)
    create = ["incus", "storage", "create", "default", storage["driver"]]
    if storage["source"]:
        create.append("source=" + storage["source"])
    command_output(create, timeout=180)
    command_output(["incus", "profile", "device", "add", "default", "root", "disk",
                    "path=/", "pool=default"], timeout=30)
    verify_default_storage(storage)


def ensure_planned_storage(storage):
    pools = list_storage_pools()
    if pools is None:
        raise InstallError("Incus storage inventory unavailable")
    if not pools:
        initialize_incus(storage)
        return True
    names = [row.get("name") for row in pools if isinstance(row, dict)]
    if names != ["default"]:
        return False
    pool = default_storage_record() or {}
    current_driver = pool.get("driver")
    current_source = (pool.get("config") or {}).get("source") or ""
    if current_driver == storage["driver"] and (
            not storage.get("source") or current_source == storage["source"]):
        return False
    instances, _ = incus_inventory()
    if instances:
        return False
    replace_empty_default_storage(storage)
    return True


def prepare_service_user():
    root = Path(LAYOUT_V2_ROOT)
    if not root.exists():
        root.mkdir(mode=0o755)
    for path, mode in ((LAYOUT_V2_MAINTENANCE_DIR, 0o711), (LAYOUT_V2_UPGRADE_DIR, 0o711)):
        p = Path(path)
        if not p.exists():
            p.mkdir(mode=mode)
        os.chmod(p, mode)
    try:
        user = pwd.getpwnam("boxweave")
        if user.pw_dir != LAYOUT_V2_HOME_DIR:
            raise InstallError("LAYOUT_LEGACY_HOME_REQUIRES_MIGRATION")
    except KeyError:
        subprocess.run(["useradd", "--create-home", "--home-dir", LAYOUT_V2_HOME_DIR,
                        "--gid", "incus", "--shell", "/usr/sbin/nologin", "boxweave"],
                       check=True, timeout=30)
        os.chmod(LAYOUT_V2_HOME_DIR, 0o700)
    try:
        subprocess.run(["runuser", "-u", "boxweave", "--", "incus", "project", "list"],
                       check=True, timeout=30, stdout=subprocess.DEVNULL)
    except (subprocess.TimeoutExpired, subprocess.CalledProcessError) as exc:
        detail = incus_user_failure_detail()
        raise InstallError("restricted Incus user Project initialization failed"
                           + (": " + detail if detail else "")) from exc


def apply_host_prep(plan):
    if plan["blockers"]:
        raise InstallError("HOST_PREP_BLOCKED: " + "; ".join(plan["blockers"]))
    journal = {
        "schema": 1,
        "status": "STARTED",
        "phase": "packages",
        "review_sha256": plan["host_prep_sha256"],
        "incus_action": plan["incus_action"],
    }
    write_host_prep_journal(journal)
    packages = list(plan["missing_packages"])
    apt_install(packages)
    journal["phase"] = "incus"
    write_host_prep_journal(journal)
    initialized = False
    if plan.get("daemon_stopped") and shutil_which("incus"):
        enable_incus_units()
        command_output(["incus", "admin", "waitready", "--timeout=60"], timeout=70)
        instances, projects = incus_inventory()
        if instances is None:
            raise InstallError("Incus inventory unavailable after starting the stopped daemon")
        if plan["incus_action"] == "upgrade" and instances:
            raise InstallError("Incus is missing or too old, and this daemon already has containers; upgrade Incus yourself")
        if plan["incus_action"] == "upgrade" and projects and any(
                isinstance(row, dict) and row.get("name") not in (None, "default") for row in projects):
            raise InstallError("Incus is missing or too old, and foreign Projects are present; upgrade Incus yourself")
    if plan["incus_action"] in ("install", "upgrade"):
        ensure_zabbly_source(plan["suite"])
        env = os.environ.copy()
        env["DEBIAN_FRONTEND"] = "noninteractive"
        subprocess.run(["apt-get", "-o", "APT::Update::Error-Mode=any", "update"], check=True, timeout=180, env=env)
        candidate = apt_candidate_version("incus")
        if not candidate or not incus_version_supported(candidate):
            raise InstallError("signed Incus candidate is missing or older than 7.5")
        names = ["incus=" + candidate, "incus-client=" + candidate]
        show = subprocess.run(["apt-cache", "show", "incus=" + candidate],
                              check=False, capture_output=True, text=True, timeout=30)
        if "incus-base" in show.stdout:
            names.append("incus-base=" + candidate)
        subprocess.run(["apt-get", "install", "-y", "--no-install-recommends", *names],
                       check=True, timeout=600, env=env)
        if plan.get("apparmor_unix_features") == "kernel":
            ensure_apparmor_unix_features()
        enable_incus_units()
        command_output(["incus", "admin", "waitready", "--timeout=60"], timeout=70)
        version = command_output(["incus", "version"], timeout=15)
        if not incus_version_supported(version):
            raise InstallError("installed Incus is older than 7.5")
    elif plan["incus_action"] == "reuse" and shutil_which("incus"):
        if plan.get("zabbly_source") == "ensure":
            ensure_zabbly_source(plan["suite"])
        if plan.get("apparmor_unix_features") == "kernel":
            ensure_apparmor_unix_features()
        enable_incus_units()
        command_output(["incus", "admin", "waitready", "--timeout=60"], timeout=70)
    journal["phase"] = "init"
    write_host_prep_journal(journal)
    fresh_daemon = plan["incus_action"] in ("install", "upgrade")
    interrupted = bool(plan.get("interrupted"))
    pools = list_storage_pools()
    if fresh_daemon or interrupted or not pools:
        initialized = ensure_planned_storage(plan["storage"]) or initialized
        if fresh_daemon or interrupted:
            verify_default_storage(plan["storage"])
    if plan.get("apparmor_unix_features") == "kernel":
        journal["phase"] = "apparmor"
        write_host_prep_journal(journal)
        ensure_apparmor_unix_features()
    enable_incus_units()
    if not Path(RESTRICTED_SOCKET).exists():
        raise InstallError("restricted Incus user socket unavailable after host preparation")
    journal["phase"] = "user"
    write_host_prep_journal(journal)
    created_user = bool(plan.get("create_service_user"))
    prepare_service_user()
    if initialized or fresh_daemon or interrupted or created_user:
        enlarge_fresh_user_bridge()
    if Path("/var/run/reboot-required").exists():
        journal["phase"] = "reboot_required"
        write_host_prep_journal(journal)
        raise InstallError("HOST_REBOOT_REQUIRED: reboot this host, then run the installer again")
    retirement_reader_preflight()
    journal["status"] = "COMPLETE"
    journal["phase"] = "complete"
    write_host_prep_journal(journal)


def existing_controller_present():
    return any(os.path.lexists(path) for path in (
        "/usr/local/bin/boxweave", "/etc/systemd/system/boxweave.service",
        LAYOUT_V2_STATE_DIR, LAYOUT_V1_STATE_DIR + "/install-manifest.json"))


def maybe_prepare_host(args, guided):
    if args.upgrade_status or args.upgrade_resume or args.upgrade or args.downgrade:
        return False
    if existing_controller_present():
        return False
    if not host_prep_needed():
        return False
    plan = build_host_prep_plan()
    print_host_prep_plan(plan)
    if plan["blockers"]:
        raise InstallError("HOST_PREP_BLOCKED: " + "; ".join(plan["blockers"]))
    if not args.apply and not guided:
        print("PLAN_ONLY: host preparation is required before controller installation; use --interactive or --apply --confirm-host-prep-sha256")
        return True
    if guided:
        with open("/dev/tty", "r") as inp, open("/dev/tty", "w") as out:
            out.write("Type PREPARE HOST to approve this exact host preparation: ")
            out.flush()
            if inp.readline().strip() != "PREPARE HOST":
                raise InstallError("OPERATOR_APPROVAL_REQUIRED: host preparation not approved; no installation changes")
    elif args.confirm_host_prep_sha256 != plan["host_prep_sha256"]:
        raise InstallError("--apply requires exact --confirm-host-prep-sha256 from the current host preparation plan")
    apply_host_prep(plan)
    print("HOST_PREP_COMPLETE: continuing to the controller installation review")
    if guided:
        return False
    args.apply = False
    args.plan = True
    args.host_prep_continued = True
    return False


def maybe_default_lan_uplink(args, guided):
    if args.lan_uplink:
        return
    try:
        reviewed_default_uplink()
    except InstallError:
        if guided:
            with open("/dev/tty", "r") as inp, open("/dev/tty", "w") as out:
                out.write("Reviewed LAN exit interface (internet-enabled Boxes can reach its LAN): ")
                out.flush()
                args.lan_uplink = inp.readline().strip()
            return
        raise
    args.lan_uplink = "@default"
    print("lan_uplink=@default")


def main():
    parser = argparse.ArgumentParser(prog="install.sh", description="BoxWeave v1 verified install and forward-upgrade coordinator")
    parser.add_argument("--version", help="exact immutable v1.X.Y or v1.X.Y-rc.N Release")
    parser.add_argument("--local-binary", help="approved absolute path to pre-release candidate")
    parser.add_argument("--sha256", help="required 64-hex SHA256 for local candidate")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--interactive", action="store_true", help="review and approve installation or upgrade in one terminal")
    mode.add_argument("--plan", action="store_true", help="read-only plan")
    mode.add_argument("--apply", action="store_true", help="apply on exact approved host")
    mode.add_argument("--upgrade-status", action="store_true", help="inspect the original local upgrade transaction")
    mode.add_argument("--upgrade-resume", action="store_true", help="resume exact reviewed original using its protected staged candidate")
    parser.add_argument("--guided-fresh-plan", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--scoped-peer-fresh", action="store_true", help="optional assertion of the sole fresh Scoped contract; no legacy migration")
    parser.add_argument("--scoped-fresh-review-sha256", help="exact root-local native-scoped-fresh-plan review digest for --apply")
    intent = parser.add_mutually_exclusive_group()
    intent.add_argument("--upgrade", action="store_true", help="require an eligible existing installation")
    intent.add_argument("--downgrade", action="store_true", help="explicit supported downgrade review; requires exact target")
    intent.add_argument("--fresh", action="store_true", help="require a clean host; never upgrade")
    parser.add_argument("--upgrade-review-sha256", help="exact reviewed upgrade digest for --apply or --upgrade-resume")
    parser.add_argument("--lan-uplink", help="reviewed LAN exit name or @default for a unique main-table exit")
    parser.add_argument("--lan-protected", help="additional protected IPv4/IPv6 prefixes, comma-separated")
    parser.add_argument("--project", help="restricted native Incus Project (user-UID after host preparation)")
    parser.add_argument("--pool", help=argparse.SUPPRESS)
    parser.add_argument("--network", help=argparse.SUPPRESS)
    parser.add_argument("--acl", help=argparse.SUPPRESS)
    parser.add_argument("--public-origin", help="optional already-operated HTTPS origin for OAuth after fresh install")
    parser.add_argument("--service-user", default="boxweave")
    parser.add_argument("--incus-socket", default="/var/lib/incus/unix.socket.user")
    parser.add_argument("--confirm-host-sha256", help="exact SHA256 of /etc/machine-id printed by --plan")
    parser.add_argument("--confirm-host-prep-sha256", help="exact host preparation digest printed by --plan")
    parser.add_argument("--install-python", action="store_true", help="allow the launcher to install missing Python 3")
    args = parser.parse_args()
    if args.guided_fresh_plan:
        raise InstallError("scoped fresh only: legacy installation and upgrade unsupported")
    if any((args.pool, args.network, args.acl)):
        raise InstallError("scoped native scope is derived, never caller-selected")
    # Pure input checks must remain deterministic even on a nonroot or
    # unprepared host. No remote release lookup or execution happens here.
    if args.apply and not (SHA_RE.fullmatch(args.scoped_fresh_review_sha256 or "")
                           or SHA_RE.fullmatch(args.upgrade_review_sha256 or "")
                           or SHA_RE.fullmatch(args.confirm_host_prep_sha256 or "")):
        raise InstallError("--apply requires exact --scoped-fresh-review-sha256, --upgrade-review-sha256 or --confirm-host-prep-sha256")
    if args.scoped_fresh_review_sha256 and args.upgrade_review_sha256:
        raise InstallError("fresh and upgrade review digests are mutually exclusive")
    if (args.upgrade_status or args.upgrade_resume) and any((args.version, args.local_binary, args.sha256,
                args.fresh, args.upgrade, args.downgrade, args.scoped_peer_fresh, args.scoped_fresh_review_sha256,
                args.public_origin, args.lan_uplink, args.lan_protected)):
        raise InstallError("original upgrade status/resume does not select a new candidate or fresh options")
    if args.downgrade and not (args.version or args.local_binary):
        raise InstallError("DOWNGRADE_EXACT_TARGET_REQUIRED")
    if args.version:
        checked_tag(args.version)
    if args.version and args.local_binary:
        raise InstallError("--version and --local-binary are mutually exclusive")
    if args.local_binary:
        if not args.sha256 or not SHA_RE.fullmatch(args.sha256):
            raise InstallError("local candidate requires exact --sha256")
        binary_path = Path(args.local_binary)
        if not binary_path.is_absolute():
            raise InstallError("--local-binary must be an absolute regular file; pass the full path to the actual candidate binary, not a relative path")
        if not binary_path.is_file() or binary_path.is_symlink():
            raise InstallError("--local-binary must be an absolute regular file; the candidate must exist and must not be a symlink")
        if binary_path.stat().st_size > MAX_BINARY:
            raise InstallError("local binary too large")
        binary = binary_path.read_bytes()
        sha = digest(binary)
        if sha != args.sha256:
            raise InstallError("local candidate SHA256 mismatch")
        version = "(local exact binary; verify build-info on apply)"
        source = "(read from binary build-info during apply)"
    elif args.sha256:
        raise InstallError("--sha256 is only for --local-binary")

    if not any((args.plan, args.apply, args.interactive, args.upgrade_status, args.upgrade_resume,
                args.version, args.local_binary)):
        parser.print_help()
        return
    if os.geteuid() != 0:
        raise InstallError("local root required for native review")
    if os.path.lexists(LAYOUT_V2_OFFLINE_RETIREMENT):
        raise InstallError("OFFLINE_RETIREMENT_IN_PROGRESS: preserve original local retirement receipt")
    if platform.system() != "Linux":
        raise InstallError("Linux required")
    arch = {"x86_64": "amd64", "aarch64": "arm64"}.get(platform.machine())
    if not arch:
        raise InstallError("only Linux amd64/arm64 supported")
    if args.service_user != "boxweave" or args.incus_socket != RESTRICTED_SOCKET:
        raise InstallError("exact dedicated restricted identity and socket required")
    guided = args.interactive
    if args.confirm_host_prep_sha256 and not args.apply:
        raise InstallError("host preparation digest requires explicit --apply")
    if (args.apply or args.upgrade_resume) and not args.project and not args.confirm_host_prep_sha256:
        raise InstallError("explicit apply/resume requires --project")
    if args.confirm_host_sha256 and not (args.apply or args.upgrade_resume):
        raise InstallError("plan or interactive mode does not accept supplied approval")
    if args.upgrade_review_sha256 and not (args.apply or args.upgrade_resume):
        raise InstallError("upgrade review digest requires explicit --apply or --upgrade-resume")
    if args.scoped_fresh_review_sha256 and not args.apply:
        raise InstallError("scoped review digest requires explicit --apply")
    if maybe_prepare_host(args, guided):
        return
    if (args.apply or args.upgrade_resume) and not args.project:
        raise InstallError("explicit apply/resume requires --project")
    try:
        uid = pwd.getpwnam(args.service_user).pw_uid
    except KeyError as exc:
        raise InstallError("INSTALL_MISSING_SERVICE_IDENTITY: prepare the dedicated restricted Incus user "
                           "using the installation guide; no installation changes") from exc
    legacy_original = path_present(Path(LAYOUT_V1_FORWARD_FENCE))
    legacy = False
    if legacy_original or path_present(Path(LAYOUT_V1_STATE_DIR) / "install-manifest.json"):
        raise InstallError("UPGRADE_UNSUPPORTED_BASELINE: fresh compatible baseline required; preserve original")
    require_layout_v2()
    args.project = args.project or ("user-" + str(uid))
    if uid == 0 or args.project != "user-" + str(uid):
        raise InstallError("exact dedicated restricted identity/Project required")
    host_digest = current_host_digest()
    previous = Path(LAYOUT_V1_UNINSTALL_AUDIT if legacy or legacy_original else LAYOUT_V2_UNINSTALL_AUDIT)
    if path_present(previous):
        audit, _ = private_json(previous, 0)
        if audit.get("status") != "COMPLETE":
            raise InstallError("UNINSTALL_AUDIT_STARTED_OR_UNVERIFIED: preserve original audit; inspect matching uninstall --resume-plan")
    if args.upgrade_status or args.upgrade_resume:
        if legacy and args.upgrade_status:
            status = upgrade_command(INSTALLED_BINARY, args, "upgrade-status")
            if status.get("phase") != "IDLE":
                raise InstallError("UPGRADE_LAYOUT_LEGACY_ORIGINAL_UNVERIFIED")
            return
        if args.upgrade_resume and (not SHA_RE.fullmatch(args.upgrade_review_sha256 or "")
                                    or args.confirm_host_sha256 != host_digest):
            raise InstallError("upgrade resume requires exact host and original review digests")
        return original_upgrade(args, host_digest)
    operation = installation_mode(args, legacy=legacy)
    if operation == "fresh" and not args.lan_uplink:
        maybe_default_lan_uplink(args, guided)
    if operation == "upgrade":
        if args.downgrade and (args.lan_uplink or args.lan_protected):
            raise InstallError("LAN_EXIT_CHANGE_UNSUPPORTED")
        if args.public_origin or args.scoped_peer_fresh or args.scoped_fresh_review_sha256:
            raise InstallError("fresh/OAuth options are not supported during upgrade")
        if args.apply and (not SHA_RE.fullmatch(args.upgrade_review_sha256 or "")
                           or args.confirm_host_sha256 != host_digest):
            raise InstallError("upgrade apply requires exact host and upgrade review digests")
        manifest = compatible_manifest(args, uid, legacy=legacy)
    else:
        if args.apply and (not SHA_RE.fullmatch(args.scoped_fresh_review_sha256 or "")
                           or args.confirm_host_sha256 != host_digest):
            raise InstallError("scoped --apply requires exact --scoped-fresh-review-sha256 and host digest")
        if args.public_origin and not guided and not args.apply and not getattr(args, "host_prep_continued", False):
            raise InstallError("OAuth origin on a noninteractive plan requires --apply")

    if not args.local_binary:
        tag = args.version
        if not tag:
            tag = get_bytes(POINTER_URL, 128).decode("ascii").strip()
            if tag == "UNPUBLISHED":
                raise InstallError("v1 stable pointer is UNPUBLISHED; use --version for a published RC or --local-binary")
            if "-rc." in tag:
                raise InstallError("stable v1 pointer may not select a prerelease")
        checked_tag(tag)
        binary, version, source, sha = select_release(tag, arch)

    if operation == "upgrade":
        return run_upgrade(args, binary, version, source, sha, manifest, host_digest, guided)

    sock = Path(args.incus_socket)
    if not sock.is_absolute() or ".." in sock.parts or not str(sock).startswith("/var/lib/incus/"):
        raise InstallError("restricted Incus socket must be an approved absolute path")
    # Recheck after candidate acquisition; never adopt a concurrent install.
    refuse_scoped_existing()
    if path_present(FORWARD_RECEIPT) or path_present(FORWARD_STAGED) or path_present(DOWNGRADE_COORDINATOR):
        raise InstallError("original upgrade evidence exists; refuse fresh installation")
    if path_present(STATE_DIR / "install-manifest.json"):
        raise InstallError("existing installation; scoped fresh only, no adoption")

    print("BoxWeave v1 external distribution plan")
    print("host_machine_id_sha256=" + host_digest)
    print("arch=linux-" + arch)
    print("candidate_version=" + version)
    print("source_commit=" + source)
    print("binary_sha256=" + sha)
    print("project=" + str(args.project or "(not selected)"))
    print("socket=" + str(sock))
    print("service_user=" + args.service_user)
    print("operation=fresh install")
    print("changes=fresh controller only: exact scoped guard, quarantine ACL/profile, fixed systemd units, binary and SQLite; no Incus resize, legacy upgrade or tunnel")
    print("known_risk=Incus storage quotas and remote Guest image downloads require operator review; instance preparation is independent of service installation")
    print_lifecycle_preflight(scoped=True)
    print("forward_policy=current fresh installer defaults to all")
    print("forward_risk=explicit external Forward may expose guest services on public and future Host interfaces; default bind stays loopback")
    if not args.apply and not guided:
        with tempfile.TemporaryDirectory(prefix="boxweave-v1-scoped-review-") as folder:
            candidate = Path(folder) / "boxweave"
            candidate.write_bytes(binary)
            candidate.chmod(0o700)
            require_fresh_lan_candidate(candidate)
            review = scoped_review(candidate, args.project, lan_flags(args))
            if current_host_digest() != host_digest:
                raise InstallError("Host changed during scoped review")
            print_scoped_review(review)
        print("PLAN_ONLY: no persistent host changes (review exact candidate and native digest; use --interactive or explicit --apply with --project, --confirm-host-sha256 and --scoped-fresh-review-sha256)")
        return
    if not guided and args.confirm_host_sha256 != host_digest:
        raise InstallError("--apply requires root and exact current --confirm-host-sha256")
    if args.project is None:
        raise InstallError("--apply requires explicit --project")
    if sock.is_symlink() or not sock.exists() or not stat.S_ISSOCK(sock.stat().st_mode):
        raise InstallError("restricted native Incus socket unavailable")
    user = pwd.getpwnam(args.service_user)
    if user.pw_uid == 0:
        raise InstallError("service identity must be non-root")
    if any(os.path.lexists(path) for path in ("/usr/local/bin/boxweave", "/etc/systemd/system/boxweave.service", LAYOUT_V2_STATE_DIR)):
        raise InstallError("existing installation detected: refuse adoption/co-installation")
    # The downloaded executable is public but Go installer verifies it under
    # the restricted service account. Use an accessible temporary directory.
    with tempfile.TemporaryDirectory(prefix="boxweave-v1-reviewed-") as folder:
        os.chmod(folder, 0o755)
        candidate = Path(folder) / "boxweave"
        candidate.write_bytes(binary)
        candidate.chmod(0o755)
        require_fresh_lan_candidate(candidate)
        scoped = scoped_review(candidate, args.project, lan_flags(args))
        scoped_sha = scoped["ReviewSHA256"]
        print_scoped_review(scoped)
        if guided:
            with open("/dev/tty", "r") as inp, open("/dev/tty", "w") as out:
                out.write("Type INSTALL SCOPED " + args.project + " to approve this exact plan: ")
                out.flush()
                if inp.readline().strip() != "INSTALL SCOPED " + args.project:
                    raise InstallError("OPERATOR_APPROVAL_REQUIRED: scoped installation not approved; no installation changes")
        elif scoped_sha != args.scoped_fresh_review_sha256:
            raise InstallError("scoped fresh review digest changed")
        approved_flags = recheck_lan_plan(candidate, args, host_digest, scoped)
        missing = missing_host_packages()
        if missing:
            apt_install(missing)
        command = [
            str(candidate), "install-stage",
            "-project", args.project,
            "-service-user", args.service_user,
            "-incus-socket", str(sock),
            "-source-binary", str(candidate),
            "-expect-sha256", sha,
            "-approve-stage", "-scoped-fresh-review-sha256", scoped_sha, *approved_flags,
        ]
        install_phase("STAGE", command)
        install_phase("ACTIVATE", [str(candidate), "install-activate", "-project", args.project,
                        "-service-user", args.service_user, "-incus-socket", str(sock), "-approve-local"])
        installed_status = install_phase("INSTALLED_STATUS", [str(candidate), "install-status", "-project", args.project,
                        "-service-user", args.service_user, "-incus-socket", str(sock)], capture=True)
        print(json.dumps(installed_status), flush=True)
        if (installed_status.get("binary_sha256") != sha or
                installed_status.get("native_project") != args.project or
                installed_status.get("service_user") != args.service_user or
                installed_status.get("scoped_peer_mode") != "SCOPED_PEER_FRESH_V2" or
                installed_status.get("service_active") is not True or
                installed_status.get("restart_required") is not False):
            raise phase_unverified("INSTALLED_STATUS")
        installed = "/usr/local/bin/boxweave"
        identity = ["runuser", "-u", args.service_user, "--", installed]
        doctor = doctor_postflight(service_command(args, Path(installed), "doctor", "-project", args.project))
        print("Doctor:", json.dumps(doctor), flush=True)
        if (doctor.get("version") != installed_status.get("version") or
                doctor.get("commit") != installed_status.get("build_commit") or
                (not args.local_binary and (doctor.get("version") != version or doctor.get("commit") != source)) or
                not (doctor.get("ready") and doctor.get("mcp_ready") and doctor.get("native", {}).get("ready"))):
            raise phase_unverified("CONTROLLER_DOCTOR")
        policy = doctor.get("diagnostic", {}).get("forward_policy", {})
        effective = policy.get("reason") if policy.get("state") == "OBSERVED" else "unverified"
        print("RUNNING_SERVICE_FORWARD_POLICY=" + str(effective))
        if guided:
            print("GUIDED_INSTALL_COMPLETE: native config ready; packet/quota/PRS acceptance remains separate", flush=True)
            args.oauth_password_configured = doctor.get("diagnostic", {}).get("ledger", {}).get("oauth", {}).get("password_configured")
            optional_oauth(identity, args)
        elif args.public_origin:
            apply_noninteractive_oauth(identity, args)
    print("INSTALL_HELPER_APPLY_COMPLETE: inspect original installer manifest and native postflight; host readiness is not established by this message")


if __name__ == "__main__":
    try:
        main()
    except (InstallError, OSError, ValueError, KeyError, urllib.error.URLError, subprocess.SubprocessError, json.JSONDecodeError) as exc:
        print("boxweave-v1 installer: " + str(exc), file=sys.stderr)
        raise SystemExit(1)
