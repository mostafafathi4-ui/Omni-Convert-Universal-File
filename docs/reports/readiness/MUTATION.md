# Targeted Mutation Check — 2026-12-29

Script: `omnifile/scripts/mutation_check.py` (isolated pytest subprocess per
mutant; the source file is restored in `finally`; JSON report lists every
mutant). Scope: 20 hand-picked mutants in critical logic — detection, archive
path policy, typed option parsers, route planner loss guard/cycles/direct
selection, job store claim/recovery/owner token, publish rollback, PDF verify,
probe cache and verified-capability checks.

## Results

| Run | Mutants | Killed | Survived | Score | Evidence |
| --- | --- | --- | --- | --- | --- |
| Baseline | 20 | 13 | 7 | 65% | `artifacts/test-reports/mutation/mutation-20261229.json` |
| After analysis + new tests | 20 | 18 | 2 | 90% | `artifacts/test-reports/mutation/mutation-20261229b.json` |
| Final | 20 | 20 | 0 | 100% | `artifacts/test-reports/mutation/mutation-20261229c.json` |

Each entry: DET = detection, ARC = archive path policy, OPT = option parsers,
PLN = planner, STO = store claim/recovery, RUN = multi-file publish rollback,
VER = PDF verify, REG = registry cache/verification.

## Survivor analysis and added tests

| Mutant | Initial result | Analysis | Test added |
| --- | --- | --- | --- |
| PLN-01 direct loss guard | survived | Direct lossy routes were only tested with `allow_lossy=True`; mutation skipped `allowed=False` path | `test_direct_lossy_route_needs_explicit_opt_in` |
| PLN-03 cycle tracking | survived | Existing cycle test still had a valid simple path; mutation could revisit a node only on a round trip | `test_multistep_route_never_revisits_a_node` (source=target round trip returns None) |
| PLN-04 supported direct selection | survived | Mutating `_usable_direct` is masked when `allow_multistep=True` because the direct edge is still reachable as a one-hop path | `test_supported_direct_route_works_without_multistep` |
| RUN-01 / RUN-02 publish rollback | survived | Focused test list lacked `test_windows_contracts.py`, where rollback tests live | mutant test list now includes `tests/test_windows_contracts.py` (tests already existed from `ffbbb817`) |
| REG-02 verified without test_id | survived | No registry test fed a verified capability with a missing `test_id` | `test_verified_capability_without_test_id_becomes_optional` |
| DET-03 short ID3 guard | survived | Plain-text "ID3 tags" case still failed later; a truncated header with version byte was not tested | `test_truncated_id3_header_is_not_mp3` |
| ARC-01 `..` traversal | survived | Escaping paths were still blocked by the resolve check; inside-destination `..` was accepted | `test_member_with_dotdot_component_is_rejected_even_when_inside` |
| OPT-03 numeric parse cause | survived | Behavior was changed (`raise ... from exc`), but only the message was asserted | `test_bad_numeric_options_keep_the_parse_error_cause` |

No equivalent mutant remained in the final set; every surviving mutant at each
stage was reviewed and received a targeted test. This is a bounded selected
set (20 mutants), not a full-codebase mutation score, and does not replace the
coverage gate (`H14-T04`, still IN_PROGRESS).

## Reproduce

```bash
cd omnifile
.venv/bin/python scripts/mutation_check.py --out ../artifacts/test-reports/mutation/mutation.json
# optional: --only PLN-04 RUN-01 --timeout 120
```
