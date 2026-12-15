package state

import "strings"

// Schema 10 is a clean-install boundary. The exact previous schema definitions
// remain frozen for historical evidence; no 9-to-10 migration is registered.
const endpointSchemaVersion = 10
const endpointSchemaV10Fingerprint = "f86dccd3c4f7ff08dba6844e3ac533950a882416313604c36bb05d762053c770"

const endpointForwardDDL = "CREATE TABLE forward_claims (forward_id TEXT PRIMARY KEY, project TEXT NOT NULL, box_uuid TEXT NOT NULL, incarnation TEXT NOT NULL, native_device TEXT NOT NULL, listen_type TEXT NOT NULL CHECK(listen_type IN ('tcp','udp','unix')), listen_address TEXT NOT NULL, listen_port INTEGER NOT NULL, listen_path TEXT NOT NULL, connect_type TEXT NOT NULL CHECK(connect_type IN ('tcp','udp','unix')), connect_address TEXT NOT NULL, connect_port INTEGER NOT NULL, connect_path TEXT NOT NULL, state TEXT NOT NULL CHECK(state IN ('PENDING','CONFIRMED','UNKNOWN','REVOKED')), operation_id TEXT NOT NULL DEFAULT '', socket_before TEXT NOT NULL DEFAULT '', socket_created TEXT NOT NULL DEFAULT '', socket_delete_before TEXT NOT NULL DEFAULT '', socket_deleted TEXT NOT NULL DEFAULT '', CHECK((listen_type IN ('tcp','udp') AND length(listen_address) BETWEEN 1 AND 45 AND typeof(listen_port)='integer' AND listen_port BETWEEN 1 AND 65535 AND listen_path='') OR (listen_type='unix' AND listen_address='' AND listen_port=0 AND length(forward_id)=32 AND forward_id NOT GLOB '*[^0-9a-f]*' AND listen_path='/var/lib/boxweave/endpoints/'||forward_id||'.sock')), CHECK((connect_type IN ('tcp','udp') AND connect_address='127.0.0.1' AND typeof(connect_port)='integer' AND connect_port BETWEEN 1 AND 65535 AND connect_path='') OR (connect_type='unix' AND connect_address='' AND connect_port=0 AND length(CAST(connect_path AS BLOB)) BETWEEN 2 AND 107 AND substr(connect_path,1,1) IN ('/','@') AND instr(connect_path,char(0))=0)), CHECK(listen_type!='udp' OR connect_type='udp'))"
const endpointNetworkListenerIndex = "CREATE UNIQUE INDEX forward_claims_active_listener ON forward_claims(listen_type,listen_address,listen_port) WHERE state!='REVOKED' AND listen_type IN ('tcp','udp')"
const endpointUnixListenerIndex = "CREATE UNIQUE INDEX forward_claims_active_unix_listener ON forward_claims(listen_path) WHERE state!='REVOKED' AND listen_type='unix'"

func schemaEndpointV10() ([]string, []string) {
	ddl, indexes := schemaUnknownV9()
	foundDDL, foundIndex := false, false
	for i, q := range ddl {
		if strings.HasPrefix(q, "CREATE TABLE forward_claims (") {
			ddl[i] = endpointForwardDDL
			foundDDL = true
		}
	}
	for i, q := range indexes {
		if strings.HasPrefix(q, "CREATE UNIQUE INDEX forward_claims_active_listener ") {
			indexes[i] = endpointNetworkListenerIndex
			foundIndex = true
		}
	}
	if !foundDDL || !foundIndex {
		panic("frozen forward schema missing")
	}
	return ddl, append(indexes, endpointUnixListenerIndex)
}
