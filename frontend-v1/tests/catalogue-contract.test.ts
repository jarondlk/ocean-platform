import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import {
  CatalogueContractError, parseCatalogueContractModel,
} from "../src/catalogue-contract.ts";
import type {
  CatalogueListing, CatalogueModels, CatalogueNode,
  OperationRequest, QueryResult,
} from "../src/catalogue-contract.ts";

type Examples = {
  schema_version: string;
  nodes: CatalogueNode[];
  listings: CatalogueListing[];
  operations: OperationRequest[];
  results: QueryResult[];
  invalid: { model: keyof CatalogueModels; value: unknown; reason: string }[];
};

test("C12 raw inventory describes four methods without widening scientific execution", async () => {
  const base = { family: "edna_metabarcoding", protocol_id: "synthetic-protocol", protocol: "Synthetic protocol", assignment_method: "qcauto_target", sample_kind: "environmental", is_control: false, measurement: "assigned_reads", unit: "reads" };
  const old = await parseCatalogueContractModel("EDNADescriptor", base);
  assert.equal(old.population, "scientific");
  for (const method of ["qcauto_target", "qcauto_95pct_3nn_target", "qcauto_nontarget", "qcauto_95pct_3nn_nontarget", "mixed", "unknown"]) {
    const raw = { ...base, population: "raw_inventory", assignment_method: method, sample_kind: "mixed", is_control: null };
    assert.deepEqual(await parseCatalogueContractModel("EDNADescriptor", raw), raw);
    if (!["qcauto_target", "qcauto_95pct_3nn_target"].includes(method)) {
      await assert.rejects(parseCatalogueContractModel("EDNADescriptor", { ...base, assignment_method: method }), CatalogueContractError);
      await assert.rejects(parseCatalogueContractModel("EDNADescriptor", { ...base, population: "scientific", assignment_method: method }), CatalogueContractError);
    }
  }
  for (const value of [
    { ...base, sample_kind: "mixed", is_control: null },
    { ...base, population: "raw_inventory", sample_kind: "mixed", is_control: false },
    { ...base, population: "raw_inventory", sample_kind: "unknown", is_control: true },
  ]) await assert.rejects(parseCatalogueContractModel("EDNADescriptor", value), CatalogueContractError);
});
const examples = JSON.parse(readFileSync(new URL("../../schema/context_catalogue_examples.json", import.meta.url), "utf8")) as Examples;
const copy = <T>(value: T): T => structuredClone(value);

for (const [index, node] of examples.nodes.entries()) {
  test(`shared node ${index}: ${node.id}`, async () => {
    const before = copy(node);
    const parsed = await parseCatalogueContractModel("CatalogueNode", node);
    assert.deepEqual(parsed, node);
    assert.deepEqual(node, before);
    assert.notEqual(parsed, node);
  });
}
for (const [index, listing] of examples.listings.entries()) {
  test(`shared listing ${index}: ${listing.total.state}/${listing.availability.status}`, async () => {
    assert.deepEqual(await parseCatalogueContractModel("CatalogueListing", listing), listing);
  });
}
for (const operation of examples.operations) {
  test(`shared operation: ${operation.operation_id}`, async () => {
    assert.deepEqual(await parseCatalogueContractModel("OperationRequest", operation), operation);
  });
}
for (const result of examples.results) {
  test(`shared result: ${result.receipt.receipt_id}`, async () => {
    assert.deepEqual(await parseCatalogueContractModel("QueryResult", result), result);
  });
}
for (const invalid of examples.invalid) {
  test(`reject shared invalid case: ${invalid.reason}`, async () => {
    await assert.rejects(parseCatalogueContractModel(invalid.model, invalid.value), CatalogueContractError);
  });
}

test("the complete exported contract validates through one boundary", async () => {
  const contract = {
    schema_version: examples.schema_version,
    node: examples.nodes[0], listing_request: examples.listings[0].request,
    listing: examples.listings[0], operation_request: examples.operations[0],
    receipt: examples.results[0].receipt, query_result: examples.results[0],
  };
  assert.deepEqual(await parseCatalogueContractModel("CatalogueContract", contract), contract);
});

test("optional factory defaults normalize without mutating external input", async () => {
  const input = copy(examples.nodes[0]);
  delete input.operations;
  delete input.related_ids;
  delete input.sections;
  delete input.provenance.references;
  const parsed = await parseCatalogueContractModel("CatalogueNode", input);
  assert.deepEqual(parsed.operations, []);
  assert.deepEqual(parsed.related_ids, []);
  assert.deepEqual(parsed.sections, []);
  assert.deepEqual(parsed.provenance.references, []);
  assert.equal(Object.hasOwn(input, "operations"), false);
});

test("wire input rejects non-JSON values and cannot modify object prototypes", async () => {
  const operation = copy(examples.operations[0]);
  for (const invalid of [NaN, Infinity, undefined, 1n, () => 1, new Date()]) {
    const value = { ...operation, parameters: { value: invalid } };
    await assert.rejects(parseCatalogueContractModel("OperationRequest", value), CatalogueContractError);
  }
  const parameters = JSON.parse('{"__proto__":{"polluted":"yes"},"constructor":{"prototype":{"polluted":"yes"}}}') as OperationRequest["parameters"];
  const parsed = await parseCatalogueContractModel("OperationRequest", { ...operation, parameters });
  assert.equal(Object.hasOwn(parsed.parameters!, "__proto__"), true);
  assert.equal(Object.getPrototypeOf(parsed.parameters!), Object.prototype);
  assert.equal(Object.hasOwn({}, "polluted"), false);
});
