package state

// Frozen product Schema 9, distinct from the private Box Labels demo.
// Activation of the installed lineage is coordinated separately; never
// modify the published v8 declaration or adopt a demo ledger.
const unknownIncidentSchemaVersion = 9
const unknownIncidentDDL = "CREATE TABLE unknown_incidents (operation_id TEXT NOT NULL PRIMARY KEY REFERENCES operations(id), source TEXT NOT NULL CHECK(source IN ('SYSTEM','USER_CLI','DEV_TOOLS')), reason TEXT NOT NULL CHECK(typeof(reason)='text' AND length(reason) BETWEEN 1 AND 64 AND reason NOT GLOB '*[^A-Za-z0-9_.-]*'), synthetic INTEGER NOT NULL CHECK((source='SYSTEM' AND synthetic=0) OR (source IN ('USER_CLI','DEV_TOOLS') AND synthetic=1)), recorded_at INTEGER NOT NULL CHECK(typeof(recorded_at)='integer' AND recorded_at>0)) WITHOUT ROWID"
const unknownClosureDDL = "CREATE TABLE unknown_closures (operation_id TEXT NOT NULL PRIMARY KEY REFERENCES operations(id), recovery_id TEXT NOT NULL UNIQUE REFERENCES operations(id) CHECK(recovery_id<>operation_id), reviewer TEXT NOT NULL, reason TEXT NOT NULL CHECK(reason='CONTAINED_LOCAL_CLAIM_CLOSED_OUTCOME_UNKNOWN'), claim_key TEXT NOT NULL, original_sha256 TEXT NOT NULL CHECK(length(original_sha256)=64 AND original_sha256 NOT GLOB '*[^0-9a-f]*'), ledger_sha256 TEXT NOT NULL CHECK(length(ledger_sha256)=64 AND ledger_sha256 NOT GLOB '*[^0-9a-f]*'), native_sha256 TEXT NOT NULL CHECK(length(native_sha256)=64 AND native_sha256 NOT GLOB '*[^0-9a-f]*'), review_sha256 TEXT NOT NULL CHECK(length(review_sha256)=64 AND review_sha256 NOT GLOB '*[^0-9a-f]*'), audit_sha256 TEXT NOT NULL CHECK(length(audit_sha256)=64 AND audit_sha256 NOT GLOB '*[^0-9a-f]*'), closed_at INTEGER NOT NULL CHECK(typeof(closed_at)='integer' AND closed_at>0)) WITHOUT ROWID"
const unknownSourceIndexDDL = "CREATE INDEX unknown_incidents_source ON unknown_incidents(source,recorded_at,operation_id)"
const unknownSchemaV9Fingerprint = "e4f0c599b8e794d666e81126645697c826e199c2cc8b2d1737df7f8538e9db14"

func schemaUnknownV9() ([]string, []string) {
	ddl, indexes := schemaV8()
	return append(ddl, unknownIncidentDDL, unknownClosureDDL), append(indexes, unknownSourceIndexDDL)
}
