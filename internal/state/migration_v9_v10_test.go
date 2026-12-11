package state

// Synthetic second adjacent edge used only to prove multi-edge planning
// and rollback. It is not enrolled by the isolated installed v9 demo.
const migrationExample10DDL = "CREATE TABLE migration_probe (id INTEGER PRIMARY KEY, value TEXT NOT NULL)"
const migrationExample10Index = "CREATE INDEX migration_probe_lookup ON migration_probe(value)"

func exampleSchema10For(v int) (schemaDefinition, error) {
	if v != 10 {
		return exampleSchemaDefinitionFor(v)
	}
	d, err := exampleSchemaDefinitionFor(9)
	if err != nil {
		return schemaDefinition{}, err
	}
	d.version = 10
	d.ddl = append(d.ddl, migrationExample10DDL)
	d.indexes = append(d.indexes, migrationExample10Index)
	return d, nil
}

func exampleV9V10Pair() schemaMigrationPair {
	return exampleAdditivePair(9, "schema-9-to-10-probe-v1", "migration_probe", migrationExample10DDL, migrationExample10Index)
}
