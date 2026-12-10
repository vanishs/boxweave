# Deliver sealed Artifacts

Choose the destination first. The three routes are complementary, not interchangeable.

| Destination | Interface | Availability |
| --- | --- | --- |
| Controller Host's fixed private delivery directory | MCP artifact_apply action=export_local | File-kind and eligible exported Volume backups in v1.3.0; up to 128 MiB |
| Same Host, authorized local operator | Native artifact-export-local CLI | Check the installed command and supported Artifact kinds |
| Independent recipient's machine | Optional Python artifact_handoff.py | File-kind only, using an authorized loopback MCP connection or SSH local forward |

For larger portable archives, use the supported bounded artifact_read ranges. No route installs or executes the delivered data. A nested controller's Host is its own layer, not the physical parent Host.

## Download a sealed file Artifact to the operator's machine

Use the optional [artifact_handoff.py](../../scripts/artifact_handoff.py)
utility from a matching source checkout with Python 3.10+ on Linux. It is
not installed by the binary installer. This Python utility supports file-kind
Artifacts only; portable Volume backup Artifacts use bounded artifact_read
ranges or the matching native Host delivery contract below. It uses the existing authenticated
MCP connection, not a Host shell or direct Artifact Store access. Root is
not needed. It does not create tokens or send any mutating tools.

1. In the intended controller, export an owned regular guest file with
   artifact_apply action=from_file. Wait for its original Operation to
   succeed; inspect artifact_read mode=detail for the exact sealed file
   ID, size and SHA-256. Independently review the expected digest and
   provenance. File-kind Artifacts up to 128 MiB are supported.
2. In your trusted local terminal, use the existing Bearer setup from
   [Connect MCP](CONNECT_MCP.md#local-or-private-bearer-connection).
   Set BOXWEAVE_MCP_TOKEN through your protected credential store. The
   utility accepts only a loopback MCP endpoint, including an explicitly
   authorized SSH local forward. Verify the intended controller yourself:
   Project names can recur on different hosts. Do not share the token.
3. Choose an existing owner-only output directory (0700, no symlink
   components), and provide the reviewed values:

       python3 scripts/artifact_handoff.py --project "$PROJECT" \
           --artifact-id "$ARTIFACT_ID" --size "$SIZE" --sha256 "$SHA256" \
           --output-dir "$OUTPUT_DIR"

   The default endpoint is http://127.0.0.1:18650/mcp; use --endpoint
   for a different local port. The output is ID.bin, mode 0600. A successful
   JSON receipt reports VERIFIED_COPY, exact ID, size, digest and local
   path. Store the receipt privately if required.

The utility checks sealed metadata, each bounded range, whole-file hash
and staged local readback. Publication never overwrites an existing file
or symlink. It neither installs nor executes bytes nor changes the remote
Artifact. It does not establish provenance, release approval or a durable
server-side claim. Review and install separately through the existing
operator interface. A copy at one Layer does not automatically reach the
parent Layer; authorize and verify each independent hop.

On failure inspect the selected directory before retrying. A crash can
leave a private .partial file, or a published file whose completion was
not confirmed. Independently verify any existing file; retry into a fresh
private directory rather than overwrite or assume a partial file is
usable. The operator may remove their own reviewed partial files. The
utility does not delete remote Artifacts or change their retention.

## Native delivery to the controller Host

For a v1.3.0 client, the practical flow is:

1. Export the exact owned Box file or detached Volume file, or export a detached Volume backup. Wait for the original operation and inspect sealed metadata with `artifact_read(mode=detail)`.
2. Check that the Artifact is an eligible file or exported volume_backup and is no larger than 128 MiB. Supply its exact ID, reviewed size and SHA-256 to `artifact_apply(action=export_local)` with a new idempotency key. Choose a destination filename/subdirectory only when needed.
3. Wait for the original delivery Operation and read its verified receipt. It identifies a file on the current controller Host, not the client machine or another controller's Host.

For a larger archive or another destination, use the matching bounded range workflow; do not split a delivery request into arbitrary host writes. See [MCP workflow examples](MCP_WORKFLOWS.md).

The installed binary's artifact-export-local command provides
an alternative for an independently authorized local operator using the
existing nonroot BoxWeave service identity. It requires the exact
installed binary and current manifest, the reviewed Project/Artifact ID,
size and SHA-256 (file or exported volume_backup on matching builds, up to
128 MiB), explicit local approval, and the existing fixed private
delivery directory /var/lib/boxweave-delivery owned by that identity
(mode 0700). Normal installation and supported forward upgrade provision
this directory by default, verifying rather than replacing an existing
compatible directory. The command does not create it, change ownership or
install anything.
It refuses mount aliases at the destination, root, and arbitrary
destination/ledger overrides. This directory is outside controller state
and is not automatically cleaned by Artifact deletion or retirement.

The data path is a read-only existing-ledger observation plus exact
private sealed inode read and an exclusive, independently verified local
publication. The local CLI retains its independent authorization.
The success receipt is VERIFIED_COPY with method native_local; it is
not a durable controller Operation. A concurrent deletion observed
before the final check is refused; a deletion after that observation
cannot retroactively revoke already copied bytes. A crash or
unconfirmed publication needs local inspection, not automatic replay.
The Python client remains the route for an independently authorized
recipient with a different UID or machine.

An authenticated Actor can also request artifact_apply with
action=export_local, the exact artifact_id, reviewed size and sha256,
and an idempotency_key. Optional delivery_subdir chooses an existing
private relative directory (up to four components) and delivery_filename
chooses a safe filename; omission retains ID.bin. The controller returns
a durable Operation. Poll operation_get until terminal; only a SUCCEEDED
receipt includes artifact_delivery with VERIFIED_COPY, path, exact
size/hash and observation time. A replay returns the original, even if the
operator subsequently moves the delivered file. A new key does not
overwrite an existing file.

Both native entries share the same copy and publication core, a
cross-process directory lock, 1 GiB logical file capacity, 128 file limit
and at most 32 private subdirectories. Existing outputs and crash partials
count; free-space safety margin is additional, not a filesystem quota.
The operator may organize or remove independently reviewed delivered
files and should coordinate with any active deliveries. Neither entry
creates arbitrary directories or cleans the recipient directory on
Artifact deletion or controller retirement. The installed service's
verified systemd self-bind of the fixed directory is supported; other
mount aliases are refused. No general Host file API, extraction,
execution or installation is added.

See [the delivery plan](../development/MCP_ARTIFACT_HOST_DELIVERY_PLAN.md)
for original implementation and acceptance evidence. The Python utility remains independent.

## Read failure diagnostics without guessing

The Python utility reports fixed `HANDOFF_*` categories. Missing local
credential configuration is detected before connecting; HTTP 401/403 are
observed HTTP responses (403 alone does not distinguish Host policy from
scope), not missing configuration. Transport and protocol failures do not
establish server admission or absence. A scoped MCP refusal, reviewed
metadata or digest mismatch, local I/O failure and an unconfirmed
publication are separate outcomes. No raw HTTP body or credential is
printed. The native CLI preserves `LOCAL_ARTIFACT_EXPORT_REFUSED` and
reports a bounded installed-identity, ledger, metadata, source,
destination, capacity, staging, copy/readback or publication phase. An existing
output is never overwritten. Unconfirmed publication remains separate.
These diagnostics do not grant authority or make independent credentials
interchangeable. An external platform refusal without an original receipt
is not a server diagnosis; stop that action and report the observed facts.
