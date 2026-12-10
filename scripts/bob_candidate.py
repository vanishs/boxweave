"""Portable build evidence; explicit reviewed bytes, not release attestation."""
from __future__ import annotations

import os
import platform
import re
import stat

from bob_workspace import (absolute, file_record, source_identity, new_directory, write_json, DIGEST,
                           read_reviewed_object, wrapper_record, portable_wrapper, wrapper_matches)


def bytes_match(actual, expected):
    return isinstance(expected,dict) and all(actual[k]==expected.get(k) for k in ("size","sha256"))


def export_candidate(root,commit,receipt_path,receipt_sha256,directory):
    from bob_preflight import reviewed_candidate
    original=read_reviewed_object(receipt_path,receipt_sha256)
    if original.get("scope")!="LOCAL_SOURCE_DEVELOPMENT_ONLY":
        raise ValueError("original local build receipt required")
    actual=reviewed_candidate(receipt_path,root,commit,receipt_sha=receipt_sha256)
    if read_reviewed_object(receipt_path,receipt_sha256)!=original:
        raise ValueError("original receipt changed")
    candidate=original["candidate"]
    identity=source_identity(root,commit)
    if not bytes_match(actual,candidate):
        raise ValueError("candidate changed")
    version=candidate.get("version")
    arch=candidate.get("architecture")
    if not isinstance(version,str) or not re.fullmatch(r"1\.[0-9]+\.[0-9]+",version) or arch not in ("amd64","arm64"):
        raise ValueError("unsupported build metadata")
    wrapper=wrapper_record(root)
    result={"scope":"PORTABLE_CANDIDATE_RECEIPT","verdict":"PASS",
            "source":{"commit":commit,"tree":identity["tree"]},
            "original_build_receipt_sha256":receipt_sha256,
            "candidate":{**actual,"commit":commit,"version":version,"architecture":arch,
                         "wrapper":portable_wrapper(wrapper)}}
    directory=new_directory(directory,outside=root)
    write_json(directory/"index.json",result)
    return result


def validate_import(root,commit,receipt_path,receipt_sha256,binary):
    identity=source_identity(root,commit)
    receipt=read_reviewed_object(receipt_path,receipt_sha256)
    if (receipt.get("scope")!="PORTABLE_CANDIDATE_RECEIPT" or receipt.get("verdict")!="PASS"
            or receipt.get("source")!={"commit":commit,"tree":identity["tree"]}
            or not isinstance(receipt.get("original_build_receipt_sha256"),str)
            or not DIGEST.fullmatch(receipt["original_build_receipt_sha256"])):
        raise ValueError("source or receipt identity mismatch")
    record=receipt["candidate"]
    arch={"x86_64":"amd64","aarch64":"arm64"}.get(platform.machine())
    if (platform.system()!="Linux" or arch is None or record.get("architecture")!=arch
            or record.get("commit")!=commit
            or record.get("version")!=(absolute(root)/"VERSION").read_text().strip()):
        raise ValueError("candidate target identity mismatch")
    actual=file_record(binary)
    wrapper=wrapper_record(root)
    if not bytes_match(actual,record) or not wrapper_matches(wrapper,record.get("wrapper")):
        raise ValueError("received candidate or wrapper bytes differ")
    return identity,receipt,actual,wrapper


def import_candidate(root,commit,receipt_path,receipt_sha256,binary,directory):
    """Copy reviewed bytes into a new private workspace; never execute or install."""
    identity,receipt,actual,wrapper=validate_import(root,commit,receipt_path,receipt_sha256,binary)
    directory=new_directory(directory,outside=root)
    target=directory/"boxweave-local"
    with os.fdopen(os.open(absolute(binary),os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK),"rb") as src:
        before=os.fstat(src.fileno())
        if not stat.S_ISREG(before.st_mode) or before.st_size!=actual["size"]:
            raise ValueError("candidate changed")
        with os.fdopen(os.open(target,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o700),"wb") as dest:
            remaining=actual["size"]
            while remaining:
                block=src.read(min(1024*1024,remaining))
                if not block:
                    raise ValueError("candidate ended early")
                dest.write(block)
                remaining-=len(block)
            if src.read(1):
                raise ValueError("candidate grew")
            dest.flush()
            os.fsync(dest.fileno())
    local=file_record(target)
    if (not bytes_match(local,actual) or source_identity(root,commit)!=identity
            or wrapper_record(root)!=wrapper):
        raise ValueError("copied candidate or source changed")
    result={"scope":"RECEIVED_CANDIDATE_VERIFIED_BYTES","verdict":"PASS",
            "source":identity,"portable_receipt_sha256":receipt_sha256,
            "original_build_receipt_sha256":receipt["original_build_receipt_sha256"],
            "candidate":{**local,"commit":commit,"version":receipt["candidate"]["version"],
                         "architecture":receipt["candidate"]["architecture"],"wrapper":wrapper}}
    write_json(directory/"index.json",result)
    return result
