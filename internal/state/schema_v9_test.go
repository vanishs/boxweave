package state

// Frozen proposed Schema 9 additions. Future changes require a new version.
const boxLabelsDDL = "CREATE TABLE box_labels (box_uuid TEXT NOT NULL CHECK(typeof(box_uuid)='text') REFERENCES owned_boxes(uuid) ON DELETE CASCADE, key TEXT NOT NULL COLLATE BINARY CHECK(typeof(key)='text' AND length(CAST(key AS BLOB)) BETWEEN 1 AND 64), value TEXT NOT NULL COLLATE BINARY CHECK(typeof(value)='text' AND length(CAST(value AS BLOB)) BETWEEN 1 AND 256), PRIMARY KEY(box_uuid,key,value)) WITHOUT ROWID"
const boxLabelsIndexDDL = "CREATE INDEX box_labels_lookup ON box_labels(key,value,box_uuid)"

func schemaV9() ([]string, []string) {
	ddl, indexes := schemaV8()
	return append(ddl, boxLabelsDDL), append(indexes, boxLabelsIndexDDL)
}

func exampleSchemaDefinitionFor(version int) (schemaDefinition, error) {
	if version == 8 {
		return schemaDefinitionFor(version)
	}
	if version != 9 {
		return schemaDefinition{}, ErrInvalid
	}
	ddl, indexes := schemaV9()
	d := schemaDefinition{version: version, ddl: ddl, indexes: indexes}
	if d.fingerprint() != "bdac465dc92d453378ca590fcce1a7275f39d1b78dd4faa2cc7befcd910db735" {
		return schemaDefinition{}, ErrInvalid
	}
	return d, nil
}
func exampleSchemaEdges() []schemaMigrationEdge {
	return []schemaMigrationEdge{{8, 9, "schema-8-to-9-box-labels-v1"}}
}
