"""Advisory matched native run diagnostics; no hosted effects."""
from copy import deepcopy
import json
import unittest

import ci_run_report as ci
import ci_native_perf as perf
from test_ci_run_report import SOURCE, BASE, PR, RUN, run, job, snapshot

LANE="n2-independent / installed-lifecycle (scoped-noquota)"
SHARED="NATIVE_BUILD_SHARED=VERIFIED artifact_id=123 bytes=17000000 elapsed_s=5.25"
LOCAL="N2_CANDIDATE_BUILD_SOURCE=LOCAL\nN2_N3_BUILD_SOURCE=LOCAL"
VERIFIED="N2_CANDIDATE_BUILD_SOURCE=LOCAL\nN2_N3_BUILD_SOURCE=VERIFIED_SAME_RUN"


def cohort(run_id, log, lane=LANE):
    r=run();r["id"]=run_id
    j=job(lane,100+run_id);j["run_id"]=run_id
    obs=ci.observe_log(log,run_id,j["id"],1)
    return snapshot(r,[[j]],"EXPLICIT_RUN"),[obs]


class NativePerf(unittest.TestCase):
    def test_matches_actual_effective_sharing_not_optional_step(self):
        a,ao=cohort(RUN,LOCAL+"\nN2_STAGE_END=n3-direction elapsed_s=60")
        b,bo=cohort(RUN+1,SHARED+"\n"+VERIFIED+"\nN2_STAGE_END=n3-direction elapsed_s=9")
        result=perf.compare(a,b,SOURCE,SOURCE,BASE,PR,ao,bo)
        self.assertEqual(result["before"]["local"],1)
        self.assertEqual(result["after"]["verified"],1)
        self.assertEqual(result["after"]["unknown"],31)
        self.assertEqual(result["paired"][0]["stages"]["N2_STAGE_END=n3-direction"]["delta_s"],-51)
        self.assertTrue(result["same_source"])
        self.assertEqual(result["after"]["verified_acquisition_archive_bytes"],17000000)
        self.assertEqual(result["after"]["verified_acquisition_count"],1)
        self.assertIsNone(result["before"]["verified_acquisition_archive_bytes"])
        self.assertEqual(result["after"]["log_coverage"]["observed"],1)
        self.assertEqual(result["paired"][0]["after_read_metrics"],{"state":"NOT_OBSERVED"})
        self.assertIsNone(result["paired"][0]["after_timing"]["runner_queue_s"])

    def test_fallback_and_no_markers_unknown(self):
        for log,expected in ((SHARED+"\n"+LOCAL,"LOCAL"),(VERIFIED,"UNKNOWN"),("", "UNKNOWN"),
                             ("NATIVE_BUILD_SHARED=FALLBACK reason=RUN_IDENTITY\n"+LOCAL,"LOCAL")):
            a,ao=cohort(RUN,log)
            r=perf.native_cohort(a,SOURCE,BASE,PR,ao)
            self.assertEqual(r["lanes"]["scoped-noquota"]["adoption"],expected)
        a,ao=cohort(RUN,SHARED+"\n"+VERIFIED+"\nNATIVE_BUILD_SHARED_RECHECK=FALLBACK reason=MANIFEST_ENVIRONMENT")
        self.assertEqual(perf.native_cohort(a,SOURCE,BASE,PR,ao)["verified"],0)

    def test_recovery_reuse_is_separate_from_n3_and_needs_verified_acquisition(self):
        recovery = "N2_N4_BUILD_SOURCE=VERIFIED_SAME_RUN"
        fallback = "NATIVE_BUILD_RECOVERY_RECHECK=FALLBACK reason=MANIFEST_MISMATCH"
        for log, expected in (
                (SHARED+"\n"+VERIFIED+"\n"+recovery, "VERIFIED"),
                (VERIFIED+"\n"+recovery, "UNKNOWN"),
                (SHARED+"\n"+VERIFIED+"\n"+fallback+"\nN2_N4_BUILD_SOURCE=LOCAL", "LOCAL"),
                (SHARED+"\n"+VERIFIED, "UNKNOWN")):
            snapshot_, obs = cohort(RUN, log, "n2-mapped / installed-lifecycle (scoped)")
            row = perf.native_cohort(snapshot_, SOURCE, BASE, PR, obs)["lanes"]["scoped"]
            self.assertEqual(row["recovery_adoption"], expected)
            self.assertEqual(row["n3_source"], "VERIFIED_SAME_RUN")
        for bad in (recovery+"\n"+recovery, fallback.replace("MANIFEST_MISMATCH", "RAW_SECRET")):
            with self.assertRaises(ValueError):
                perf.parse(bad)

    def test_legacy_reason_and_no_raw_log_data(self):
        log="2026-12-05T06:53:57.8446856Z exact active same-run PR DAG identity not established\n"+LOCAL+"\nsecret-url-not-for-export"
        parsed=perf.parse(log)
        self.assertEqual(parsed["acquisition"]["reason"],"LEGACY_RUN_IDENTITY")
        self.assertNotIn("secret",json.dumps(parsed))
        self.assertEqual(perf.parse("shared build manifest mismatch")["acquisition"]["reason"],"LEGACY_MANIFEST")

    def test_invalid_marker_or_duplicate_rejected(self):
        for log in (LOCAL+"\n"+LOCAL,"NATIVE_BUILD_SHARED=FALLBACK reason=TOKEN_SECRET",
                    SHARED+"\n"+SHARED,"NATIVE_BUILD_INPUT={}",
                    "NATIVE_BUILD_SHARED=VERIFIED artifact_id=1 bytes=9999999999 elapsed_s=1"):
            with self.assertRaises(ValueError):perf.parse(log)

    def test_original_job_and_source_association_binding(self):
        a,ao=cohort(RUN,LOCAL)
        b,bo=cohort(RUN+1,SHARED+"\n"+VERIFIED)
        for mutation in ("run_id","job_id","attempt"):
            bad=deepcopy(bo);bad[0][mutation]=999
            with self.assertRaises(ValueError):perf.compare(a,b,SOURCE,SOURCE,BASE,PR,ao,bad)
        b["runs"][0]["run"]["pull_requests"][0]["head"]["sha"]="c"*40
        with self.assertRaises(ValueError):perf.compare(a,b,SOURCE,SOURCE,BASE,PR,ao,bo)

    def test_different_exact_source_explicit(self):
        a,ao=cohort(RUN,LOCAL)
        b,bo=cohort(RUN+1,LOCAL)
        other="c"*40
        b["source"]=other
        r=b["runs"][0]
        r["run"]["head_sha"]=other
        r["run"]["pull_requests"][0]["head"]["sha"]=other
        r["attempts"][0]["jobs"][0]["head_sha"]=other
        x=perf.compare(a,b,SOURCE,other,BASE,PR,ao,bo)
        self.assertFalse(x["same_source"])

    def test_prefilter_reasons_and_advisory_subdigests(self):
        detail={"role":"consumer","components":{k:"c"*64 for k in perf.DETAIL_COMPONENTS}}
        log="NATIVE_BUILD_ENV_DETAIL="+json.dumps(detail)+"\n"+LOCAL
        for reason in ("PREFILTER_UNAVAILABLE","PREFILTER_INVALID","PREFILTER_IDENTITY",
                       "PREFILTER_ENVIRONMENT","PREFILTER_TOOLCHAIN"):
            a,ao=cohort(RUN,log+"\nNATIVE_BUILD_SHARED=FALLBACK reason="+reason)
            result=perf.native_cohort(a,SOURCE,BASE,PR,ao)
            self.assertEqual(result["local"],1)
            self.assertEqual(result["fallback_reasons"],{reason:1})
            self.assertIsNone(result["lanes"]["scoped-noquota"]["environment_detail_mismatches"])
        self.assertEqual(perf.parse(log)["environment_detail"],detail)
        for invalid in ({"role":"consumer","components":{"raw":"secret"}},
                        {"role":"unknown","components":detail["components"]},
                        {"role":"consumer","components":{**detail["components"],"kernel":"raw"}}):
            with self.assertRaises(ValueError):
                perf.parse("NATIVE_BUILD_ENV_DETAIL="+json.dumps(invalid))
        with self.assertRaises(ValueError):
            perf.parse(log+"\nNATIVE_BUILD_ENV_DETAIL="+json.dumps(detail))

    def test_advisory_detail_comparison_original_producer(self):
        r=run()
        consumer=job(LANE,100+RUN)
        producer=job("native-build",101+RUN)
        for j in (consumer,producer):
            j["run_id"]=RUN
        data={k:"c"*64 for k in perf.DETAIL_COMPONENTS}
        observations=[
            ci.observe_log("NATIVE_BUILD_ENV_DETAIL="+json.dumps({"role":"producer","components":data}),RUN,producer["id"],1),
            ci.observe_log("NATIVE_BUILD_ENV_DETAIL="+json.dumps({"role":"consumer","components":{**data,"kernel":"d"*64,"packages_kernel":"e"*64}})+"\n"+LOCAL,RUN,consumer["id"],1)]
        result=perf.native_cohort(snapshot(r,[[producer,consumer]],"EXPLICIT_RUN"),SOURCE,BASE,PR,observations)
        self.assertEqual(result["lanes"]["scoped-noquota"]["environment_detail_mismatches"],["kernel","packages_kernel"])
        self.assertEqual(result["local"],1)
        self.assertEqual(result["verified"],0)

    def test_fixed_component_digests_and_queue_marker(self):
        data={"role":"consumer","components":{k:"c"*64 for k in perf.COMPONENTS}}
        log="NATIVE_BUILD_INPUT="+json.dumps(data)+"\nNATIVE_BUILD_RUN_STATUS=QUEUED_WITH_ACTIVE_LANE\nNATIVE_BUILD_VISIBILITY_RETRY=PR_ASSOCIATION_PENDING"
        r=perf.parse(log)
        self.assertEqual(r["inputs"],data)
        self.assertTrue(r["queued_with_active_lane"])
        self.assertEqual(r["visibility_retries"],["PR_ASSOCIATION_PENDING"])


if __name__=="__main__":unittest.main()
