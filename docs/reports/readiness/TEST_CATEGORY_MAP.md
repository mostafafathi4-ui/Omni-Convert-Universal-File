# Test Category Coverage Map — 2026-12-29

Maps test categories from the plan (H14-T05) to concrete tests and evidence.
No category is claimed where only an unrelated test exists.

| Category | Tests | Evidence | Limit / N/A reason |
| --- | --- | --- | --- |
| Property-based | `tests/test_properties.py` (detection arbitrary bytes, `safe_member_path`, typed option parsers, mismatch invariant, Job cancel state machine); `tests/test_planner.py::test_plan_properties` | `artifacts/test-reports/ocr/20261229/category.log`; lane JUnit `artifacts/test-reports/30bf1e81/linux-x86_64/linux-base/20261229T211856Z/junit.xml` | Bounded Hypothesis example counts (25–120 per test); not exhaustive. |
| Differential (reference model) | `tests/test_planner.py::test_plan_properties` checks every returned route against reference invariants (step chain, simple path, `max_hops`, lossiness/metadata aggregation via `aggregate_lossiness`/`aggregate_metadata`, opt-in rule); `test_plan_route_is_deterministic_under_edge_order` | `category.log`; `tests/test_planner.py` | Reference is an invariant model, not an independent second planner implementation. |
| Metamorphic | `test_detection_is_metamorphic_over_extension` (same bytes under 4 names give same format; only mapped wrong extensions warn); `test_detection_mismatch_warning_matches_content`; planner edge-order permutation invariance | `category.log` | `FORMAT_MISMATCH` only fires for a known extension; unknown `.dat`/no extension is silent (contract). |
| Round-trip | `tests/test_optional_adapters.py` image/text/subtitle round-trips; `tests/test_e2e.py::test_e2e_multistep_content_and_archive_routes`; real 7z ZIP→7z→ZIP in `tests/test_real_tools.py::test_real_7z_archive_roundtrip`; real LibreOffice ODT/ODS→PPTX→ODP path in `test_real_libreoffice_office_routes` | real-tools log `artifacts/test-reports/ocr/20261229/real-tools.log` (real 7z passed); lane JUnit for simulated round-trips | Real LibreOffice round-trip skipped here (binary not installed); covered only by contract/CI lanes. |
| Golden-style schema | `tests/test_models.py` (`test_models_round_trip_json`, `test_enum_values_are_stable`, schema version fields); `tests/test_registry.py` capability `test_id` existence | lane JUnit `.../30bf1e81/.../junit.xml` | No stored file snapshots for volatile fields (timestamps, timings, job IDs are excluded on purpose). |
| Stateful / state-machine | `tests/test_properties.py::test_job_cancel_state_machine_contract`; `tests/test_concurrency.py` (two-process claim race, recovery, PID reuse, foreign host); `tests/test_store.py` migrations; `tests/test_simulation.py` cancel/SIGINT/hard-kill/resume | `category.log`; `.../30bf1e81/.../junit.xml` | Windows forced-termination and Job Object state untested natively (H05-T04, H15-T01 open). |
| Pairwise format matrix | Route matrix generator executes all 434 capability pairs on Linux and Windows tools CI; `tests/test_e2e.py::test_e2e_batch_mixed_inputs_and_manifest`; corpus generator `tests/generate_corpus.py` | `artifacts/test-reports/ci/30bf1e81/linux-tools/reports/route-matrix.json`; `.../win-tools/reports/route-matrix.json` (434 passed, 0 problems) | Pairs are capability rows, not all format×format combinations; unsupported pairs are reported unavailable, not executed. |
| Random order | `test_plan_route_is_deterministic_under_edge_order` (all 24 permutations of 4 edges give the same route); batch manifest order test in e2e batch | `category.log`; lane JUnit | Batch execution is sequential by contract; parallel out-of-order execution is not implemented, so there is no parallel-order test. |
| N/A | Timestamp/golden file snapshots | — | Volatile timestamps and job IDs would make snapshots flaky; stable schema fields are asserted instead. |
| N/A | Random-order parallel batch | — | Product runs batch inputs sequentially and preserves input order in the manifest. |

Focused command:

```bash
cd omnifile
.venv/bin/python -m pytest -q tests/test_properties.py tests/test_planner.py
```

Result on the current commit: 21 passed in 1.20 s
(`artifacts/test-reports/ocr/20261229/category.log`,
`category-junit.xml`). The full suite adds the stateful, round-trip and
simulation tests listed above.
