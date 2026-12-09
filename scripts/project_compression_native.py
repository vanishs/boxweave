"""Compression round trips on the existing disposable installed CI fixture.

The caller owns the authenticated client and original-operation polling. Do
not run against an unrelated host or retry mutations after an unknown result.
"""
import base64
import hashlib
import json
import os
import subprocess
import time


def check_project_compression(m, mutate, command, project, source, marker):
    backup_key = "backups.compression_algorithm"
    image_key = "images.compression_algorithm"
    def project_config():
        observed = json.loads(command("sudo", "incus", "query", "/1.0/projects/"+project))
        return {key: observed[key] for key in ("config", "description")}

    before = project_config()
    prior = {key: before["config"].get(key, "") for key in (backup_key, image_key)}
    assert prior == {backup_key: "", image_key: "gzip"}, prior
    assert m.call("box_get", {"box_id": source}).structured["box"]["native_state"] == "Stopped"
    rows = []
    path = "/srv/bw-http/index.html"
    digest = hashlib.sha256(marker).hexdigest()
    options = dict(cpu=1, memory_mib=512, disk_gib=4, internet=False, start=True)

    def cpu_seconds():
        # Aggregate VM busy CPU time, including Incus, not just client time.
        # /proc/stat guest and guest_nice are already included in user/nice.
        values = [int(x) for x in open("/proc/stat", encoding="ascii").readline().split()[1:9]]
        return (sum(values) - values[3] - values[4]) / os.sysconf("SC_CLK_TCK")

    def step(alg, stage, tool, **args):
        wall, cpu = time.monotonic(), cpu_seconds()
        op = mutate(m, tool, "compression-" + alg + "-" + stage, **args)
        rows.append(dict(algorithm=alg, stage=stage, seconds=round(time.monotonic()-wall, 3),
                         vm_busy_cpu_seconds=round(cpu_seconds()-cpu, 3), original=op["operation_id"]))
        return op

    def artifact(alg, kind, oid, image_id=None, fingerprint=None):
        detail = m.call("artifact_read", {"mode": "detail", "artifact_id": oid}).structured["artifacts"]
        assert len(detail) == 1
        a = detail[0]
        assert a["artifact_id"] == oid and a["kind"] == kind and a["state"] == "SEALED"
        assert a["size"] > 4 and len(a["sha256"]) == 64
        first = m.call("artifact_read", {"mode": "read", "artifact_id": oid,
                                        "offset": 0, "length": 4}).structured["range"]
        raw = base64.b64decode(first["content_base64"], validate=True)
        assert len(raw) == 4 and first["next_offset"] == 4
        assert first["sha256"] == hashlib.sha256(raw).hexdigest()
        assert raw.startswith(bytes.fromhex("1f8b")) if alg == "gzip" else raw == bytes.fromhex("28b52ffd")
        if kind == "image":
            assert a["format"] == "incus_unified_" + alg
            assert a["source_image_id"] == image_id
            assert a["source_fingerprint"] == a["sha256"] == fingerprint
        rows.append(dict(algorithm=alg, stage=kind+"-bytes", size=a["size"], sha256=a["sha256"]))
        return a

    def image_detail(image_id):
        items = m.call("image_list", {"mode": "detail", "image_id": image_id}).structured["images"]
        assert len(items) == 1 and items[0]["image_id"] == image_id
        image = items[0]
        assert image["available"] and not image["public"]
        assert len(image["fingerprint"]) == 64
        return image

    def boot_check(alg, stage, box_id):
        assert box_id != source
        step(alg, stage+"-ready", "box_wait_ready", box_id=box_id,
             checks=["running", "exec", "ipv4"], timeout_seconds=120)
        actual = m.call("box_file_read", {"mode": "text", "box_id": box_id, "path": path}).structured
        assert actual["text"].encode() == marker and actual["page_sha256"] == digest and actual["whole_file"]
        step(alg, stage+"-stop", "box_stop", box_id=box_id)
        step(alg, stage+"-delete", "box_delete", box_id=box_id)

    def delete_image(alg, stage, image_id):
        step(alg, stage, "image_apply", action="delete", image_id=image_id)

    def delete_artifact(alg, stage, artifact_id):
        step(alg, stage, "artifact_apply", action="delete", artifact_id=artifact_id)

    for alg in ("gzip", "zstd"):
        # First exercise the historical unset backup preference. Second
        # exercise the exact explicit opt-in. Both image requests are typed.
        if alg == "zstd":
            command("sudo", "incus", "project", "set", project, backup_key+"=zstd")
            command("sudo", "incus", "project", "set", project, image_key+"=zstd")
        expected_backup = "" if alg == "gzip" else "zstd"
        assert command("sudo", "incus", "project", "get", project, backup_key) == expected_backup
        assert command("sudo", "incus", "project", "get", project, image_key) == alg

        backup = step(alg, "backup-create", "box_backup_apply", action="create", box_id=source)["backup_id"]
        exported = step(alg, "backup-export", "box_backup_apply", action="export",
                        box_id=source, backup_id=backup)["artifact_id"]
        artifact(alg, "instance_backup", exported)
        # The independent sealed artifact survives native child deletion.
        step(alg, "backup-delete", "box_backup_apply", action="delete", box_id=source, backup_id=backup)
        restored = step(alg, "backup-import", "box_import", artifact_id=exported,
                        name="bw-compression-"+alg+"-restore", **options)
        boot_check(alg, "restore", restored["box_id"])
        delete_image(alg, "restore-image-delete", restored["operation_id"])
        delete_artifact(alg, "backup-artifact-delete", exported)

        image = step(alg, "image-publish", "image_apply", action="publish",
                     source_box_id=source, compression_algorithm=alg)["image_id"]
        fp = image_detail(image)["fingerprint"]
        exported = step(alg, "image-export", "image_apply", action="export", image_id=image)["artifact_id"]
        artifact(alg, "image", exported, image, fp)
        imported = step(alg, "image-import", "image_apply", action="import", artifact_id=exported)["image_id"]
        projected = image_detail(imported)
        assert projected["source_artifact_id"] == exported and projected["fingerprint"] != fp
        boot = step(alg, "image-boot", "box_create", image_id=imported,
                    name="bw-compression-"+alg+"-boot", **options)
        boot_check(alg, "image-boot", boot["box_id"])
        delete_image(alg, "import-image-delete", imported)
        delete_artifact(alg, "image-artifact-delete", exported)
        delete_image(alg, "published-image-delete", image)

        # Clone uses the native Project image default rather than an explicit
        # publication parameter. Verify its retained intermediate image too.
        clone = step(alg, "clone", "box_clone", source_box_id=source,
                     name="bw-compression-"+alg+"-clone", **options)
        boot_check(alg, "clone", clone["box_id"])
        clone_image = clone["operation_id"]
        fp = image_detail(clone_image)["fingerprint"]
        exported = step(alg, "clone-image-export", "image_apply", action="export",
                        image_id=clone_image)["artifact_id"]
        artifact(alg, "image", exported, clone_image, fp)
        delete_artifact(alg, "clone-artifact-delete", exported)
        delete_image(alg, "clone-image-delete", clone_image)
        for row in rows:
            if row["algorithm"] == alg:
                print("PROJECT_COMPRESSION_METRIC=" + json.dumps(row, sort_keys=True), flush=True)
        print("PROJECT_COMPRESSION_" + alg.upper() + "_ROUNDTRIP=PASS", flush=True)

    # Restore exact pre-test preferences before the existing retirement check.
    # On an unresolved original, stop above; do not compensate blindly.
    expected = json.loads(json.dumps(before))
    expected["config"].update({backup_key: "zstd", image_key: "zstd"})
    assert project_config() == expected, "unexpected native Project change"
    # Incus unset writes an empty compressor value, which its validator
    # rejects. The normal full Project edit omits the previously absent key.
    subprocess.run(["sudo", "incus", "project", "edit", project],
                   input=json.dumps(before), text=True, check=True, timeout=30)
    assert project_config() == before, "exact native Project not restored"
    print("PROJECT_COMPRESSION_INSTALLED_LIFECYCLE=PASS", flush=True)
