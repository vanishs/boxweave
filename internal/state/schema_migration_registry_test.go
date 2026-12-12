package state

import (
	"context"
	"database/sql"
	"reflect"
	"testing"
)

func TestSchemaMigrationRegistryFrozenDefinitions(t *testing.T) {
	a, err := schemaDefinitionFor(8)
	if err != nil {
		t.Fatal(err)
	}
	b, err := exampleSchemaDefinitionFor(9)
	if err != nil {
		t.Fatal(err)
	}
	if len(a.ddl) != 25 || len(a.indexes) != 25 || len(b.ddl) != 26 || len(b.indexes) != 26 {
		t.Fatal("unexpected schema object counts")
	}
	if !reflect.DeepEqual(a.ddl, schemaDDL[:25]) || !reflect.DeepEqual(a.indexes, schemaIndexes[:25]) || !reflect.DeepEqual(a.ddl, b.ddl[:25]) || !reflect.DeepEqual(a.indexes, b.indexes[:25]) {
		t.Fatal("schema 8 must be unchanged")
	}
	a.ddl[0] = "mutated"
	a.indexes[0] = "mutated"
	again, _ := schemaDefinitionFor(8)
	if again.ddl[0] == "mutated" || again.indexes[0] == "mutated" {
		t.Fatal("historical definition aliases caller memory")
	}
	t.Log("frozen schema 8 fingerprint", again.fingerprint(), "schema 9 fingerprint", b.fingerprint())
	route, err := planSchemaRoute(8, 9, exampleSchemaEdges(), exampleSchemaDefinitionFor)
	if err != nil || len(route) != 1 || route[0].SourceFingerprint != again.fingerprint() || route[0].TargetFingerprint != b.fingerprint() {
		t.Fatal(route, err)
	}
	product, err := schemaDefinitionFor(9)
	if err != nil || product.fingerprint() != unknownSchemaV9Fingerprint || product.fingerprint() == b.fingerprint() {
		t.Fatal("product/demo schema confusion", err)
	}
	productRoute, err := planSchemaMigration(8, 9)
	if err != nil || len(productRoute) != 1 || productRoute[0].Edge.id != unknownV8V9ID {
		t.Fatal(productRoute, err)
	}
	reverseProduct, err := planSchemaMigration(9, 8)
	if err != nil || len(reverseProduct) != 1 || reverseProduct[0].Edge.from != 9 || reverseProduct[0].Edge.to != 8 || reverseProduct[0].Edge.id != unknownV8V9ID || reverseProduct[0].SourceFingerprint != product.fingerprint() || reverseProduct[0].TargetFingerprint != again.fingerprint() {
		t.Fatal(reverseProduct, err)
	}
	for _, pair := range [][2]int{{7, 9}, {8, 10}, {9, 7}} {
		if _, err := planSchemaMigration(pair[0], pair[1]); err == nil {
			t.Fatal("unsupported route accepted", pair)
		}
	}
	if reverse, err := planSchemaRoute(9, 8, exampleSchemaEdges(), exampleSchemaDefinitionFor); err != nil || len(reverse) != 1 || reverse[0].Edge.from != 9 || reverse[0].Edge.to != 8 || reverse[0].SourceFingerprint != b.fingerprint() {
		t.Fatal(reverse, err)
	}
	if route, err := planSchemaMigration(8, 8); err != nil || len(route) != 0 {
		t.Fatal(route, err)
	}
}

func TestSchemaMigrationRegistrySyntheticRoute(t *testing.T) {
	lookup := func(v int) (schemaDefinition, error) {
		if v < 8 || v > 10 {
			return schemaDefinition{}, ErrInvalid
		}
		return schemaDefinition{version: v, ddl: []string{"synthetic"}}, nil
	}
	good := []schemaMigrationEdge{{8, 9, "a"}, {9, 10, "b"}}
	route, err := planSchemaRoute(8, 10, good, lookup)
	if err != nil || len(route) != 2 || route[0].TargetFingerprint != route[1].SourceFingerprint {
		t.Fatal(route, err)
	}
	reverse, err := planSchemaRoute(10, 8, good, lookup)
	if err != nil || len(reverse) != 2 || reverse[0].Edge.from != 10 || reverse[0].Edge.to != 9 || reverse[1].Edge.from != 9 || reverse[1].Edge.to != 8 || reverse[0].TargetFingerprint != reverse[1].SourceFingerprint {
		t.Fatal(reverse, err)
	}
	for _, bad := range [][]schemaMigrationEdge{
		{{8, 9, "a"}}, {{8, 10, "a"}}, {{8, 9, "a"}, {9, 10, "a"}}, {{8, 9, "a"}, {8, 9, "b"}}, {{8, 9, "a"}, {10, 11, "b"}},
	} {
		if _, err := planSchemaRoute(8, 10, bad, lookup); err == nil {
			t.Fatal("invalid route accepted", bad)
		}
	}
}

func TestSchemaMigrationFreshV9Definition(t *testing.T) {
	ctx := context.Background()
	db, err := sql.Open("sqlite3", ":memory:?_foreign_keys=on")
	if err != nil {
		t.Fatal(err)
	}
	defer db.Close()
	db.SetMaxOpenConns(1)
	d, _ := exampleSchemaDefinitionFor(9)
	for _, q := range append(d.ddl, d.indexes...) {
		if _, err := db.Exec(q); err != nil {
			t.Fatal(err)
		}
	}
	if _, err := db.Exec("INSERT INTO schema_version VALUES(9)"); err != nil {
		t.Fatal(err)
	}
	if err := validateExactSchemaContext(ctx, db, 9, d.ddl, d.indexes); err != nil {
		t.Fatal(err)
	}
	old, _ := schemaDefinitionFor(8)
	if err := validateExactSchemaContext(ctx, db, 8, old.ddl, old.indexes); err == nil {
		t.Fatal("v8 reader accepted v9")
	}
}
