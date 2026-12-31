# Security Context Graph (concept-only)

## What it measures

It is a small, queryable concept graph that merges the scattered OCSF ↔ D3FEND ↔ ATT&CK ↔ NIST
800-53 / CCI / SCF crosswalks into one structure whose differentiator is **honesty about its
own joints**: every edge carries `{rel, source_file, tier, proxy_quality, proxy_note}`, so a
consumer can see how cheap each join's proxy is rather than treating a documentation
hyperlink and a measured field map as the same kind of fact.

This is the evidence behind the controls-layer essay
([securitydataworks.com/writing/ocsf/controls-layer-crosswalk](https://securitydataworks.com/writing/ocsf/controls-layer-crosswalk/)),
not an owned product. It backs the essay and the control-consensus Sankey; per-vendor scoring
lives in the public Capability Matrix. It overlaps MITRE/CTID's Mappings Explorer by design —
the contribution here is the `proxy_quality` transparency layer and the measured brittleness,
not a rival mapping.

## Why "concept-only"

The graph holds **concepts and entities, never telemetry events** — OCSF classes, digital
artifacts, D3FEND defenses, ATT&CK techniques/tactics, controls, frameworks. That keeps it at
a few thousand nodes (3,305 with SCF per the committed `results/reconcile-with-scf.json`; this line
said 3,284 until a dated correction on 2026-11-17), not the 234k per-event nodes that stalled a separate
telemetry benchmark on CPU embedding. The static map needs structure, not vectors, so there
are no embeddings here.

## The chain and the honest state of each joint

```
field ─①─► OCSF class ─②─► digital artifact ─③─► D3FEND defense ─④─► ATT&CK offense ─⑤─► 800-53 / SCF control → frameworks
```

`proxy_quality` tags every edge — the tag is the whole point:

| proxy_quality          | hop  | what the edge actually rests on                                              | tier |
|------------------------|------|------------------------------------------------------------------------------|------|
| `measured`             | ①    | field-level crosswalk read from a mapping table (CIM→OCSF sample shipped)     | A    |
| `doc_link`             | ②    | OCSF↔D3FEND reciprocal `seeAlso`/`references` hyperlinks — not axioms, not fields | A |
| `ontology_curated`     | ③    | D3FEND technique hand-tagged to the artifact it observes/touches             | A    |
| `artifact_cooccurrence`| ④    | offense↔defense inferred from a **shared** artifact; intent-blind (D3FEND #520), a *possibility* of coverage not a guarantee | A (structure) / B (coverage) |
| `curated`              | ④'   | D3FEND's hand-authored ATT&CK-mitigation (`M####`) relations                 | A    |
| `skos_typed`           | ⑤    | D3FEND→800-53/CCI, SKOS `broader`/`narrower`/`exactly`/`related`             | A    |
| `ctid_reroute`         | ⑤'   | SCF→ATT&CK is **CTID's** 800-53→ATT&CK re-routed through SCF's own 800-53 crosswalk (uniform Intersects-With/strength-3); SCF adds no independent ATT&CK signal | A |
| `scf_strm`             | ⑤'   | SCF control → external framework, NIST IR 8477 Set Theory Relationship Mapping | A   |
| `derived`              | —    | rollups computed across hops (e.g. defense→control via the ATT&CK it counters) | B   |

`SCF↔D3FEND direct` does not exist — D3FEND is not one of SCF's 250 frameworks, so the
governance bridge runs through ATT&CK (or through the shared 800-53 hop).

## Result, and what would have made it fail

This is a build with reconciliation asserts rather than a scored experiment. Every figure in the
reconciliation table below is a count over the public D3FEND v1.4.0 ontology, the D3FEND Wall tables
and (with `--with-scf`) the SCF Sankey, and the build hard-fails if a count differs from its expected
value, which is how it caught the 25-versus-27 OCSF class drift. The counts are computed from those public
sources (the index lists the folder with `claim_kind: none`, since nothing here is a scored experiment); what the
graph cannot do is say a defense detects anything, since its largest edge class (6,085 of 7,618 deduped
edges in the committed spine, by `(src, dst, rel)`) is the intent-blind `artifact_cooccurrence`
inference. The committed spine `results/edges.json` holds 20,588 raw edge rows, of which 12,970 are
byte-identical duplicates of another row, so the distinct edge count is 7,618. The hop counts in
`results/reconcile.json` are raw-row counts and the asserts pass on them: `hop3_observes_edges` is 4,676
raw rows but 130 distinct edges, `in_tactic` is 4,676 rows for 461 distinct, and `total_edges` is the
raw 20,588. *(Noted 2026-11-22; deduplicating in `scg.py` before counting and re-baselining the asserts
is an owed code fix.)*

## Pre-registration

None, and none applies: the folder builds a graph and reconciles counts.

## Run

```bash
python3 scg.py              # public spine (OCSF / D3FEND / ATT&CK / NIST-800-53 / CCI)
python3 scg.py --with-scf   # + the SCF layer (local, ND-gated — see below)
```

Outputs: `results/nodes.json`, `results/edges.json`, `results/fingerprint.txt`,
`results/reconcile.json`. Source paths default to the local `project1` working copies and are
each overridable by env var (`SCG_ONTOLOGY`, `SCG_SCF_SANKEY`, …) so the public spine can run
against vendored copies of the public artifacts.

## SCF licensing gate (CC-BY-ND)

The Secure Controls Framework workbook is **CC-BY-ND**. The public spine carries no SCF
content. The `--with-scf` layer loads from a local, un-redistributed `scf_sankey.json` and its
raw `nodes.json`/`edges.json` (the SCF control→framework mapping cells) are **not** committed
or redistributed — only derived aggregate statistics (consensus counts, the reach numbers in
`reconcile.json`) are publishable. The committed `results/` here are spine-only; the SCF graph
is generated locally into a gitignored directory.

## Reconciliation (every number traces to a source, and the build asserts it)

The build hard-fails unless each figure reproduces. Spine asserts need no SCF; the reach
asserts need `--with-scf`. Confirmed:

| check | value | source |
|---|---|---|
| SKOS edges / controls / techniques | 606 / 402 (111×800-53, 291×CCI) / 79 | `verify_skos_counts.py` logic over the v1.4.0 ontology |
| OCSF↔D3FEND seeAlso pairs / event-class links / distinct classes | 69 / 28 / **27** | ontology `rdfs:seeAlso → schema.ocsf.io` |
| DigitalArtifact leaves / with OCSF seeAlso | 607 / 14 (97.7% leaf-orphan) | ontology subclass tree |
| wall defenses | 120 | `wall_columns.csv` |
| SCF controls→ATT&CK / distinct ATT&CK ids | 108 / 511 | `scf_sankey.json` `map["36"]` |
| wall defenses reaching an SCF control | 118 / 120 (98%) | derived; matches `scf_attack_d3fend_crosswalk.json` |
| SCF ATT&CK-controls reached by a defense | 104 / 108 | derived |
| wall ATT&CK with no SCF control (the Discovery gap) | 33 | derived |
| node count (concept-only) | 1,442 spine; 3,305 with SCF *(corrected 2026-11-17 from 3,284)*; < 10k | `results/reconcile.json`, `results/reconcile-with-scf.json` `total_nodes` |
| event nodes | 0 | invariant |

### Integrity note — the build corrected a stale number

The distinct-OCSF-event-class count was carried as **25** in `robustness-map.md` and in the
published essay. Reproducing it from the v1.4.0 ontology gives **27**: the 28 event-class
`seeAlso` links resolve to 27 distinct OCSF classes, with only `module_activity` a shared
target (Load + Unload library events). The earlier 25 came from an older extraction whose
entity→class names differ from the shipped v1.4.0 file (e.g. `d3f:NetworkEvent` vs
`d3f:NetworkConnectionEvent`). All 27 are real OCSF classes. The graph build is what surfaced
the drift — which is the point of a reconciliation pass.

## Query it over MCP (Phase B)

`scg_mcp.py` exposes the graph read-only over MCP/stdio so an agent can ground a
security-context question in the real chain instead of inventing one. It loads
`results/nodes.json` + `results/edges.json` (the public spine; the SCF layer loads only with
`SCG_WITH_SCF=1`). Tools:

| tool | what it answers |
|---|---|
| `legend` | the proxy_quality + tier vocabulary and the trust ranking — read it to interpret every other tool's `trust`/`weak` fields |
| `stats` | node counts by type, edge counts by proxy_quality, the locked reconciliation figures |
| `find_node` / `node` | resolve a name/id to a node (a bare `T1059` resolves to the parent technique) and inspect it |
| `neighbors` | adjacency with full edge provenance; `min_trust` shows only well-supported links |
| `paths` | concept chains between two nodes, each hop annotated, returning `path_trust` (the weakest edge) and `crosses_inference` |
| `coverage` | for an ATT&CK technique: defenses that may-counter it (mostly intent-blind), curated mitigations, and tactic — each with its proxy |

The discipline the server enforces: **a multi-hop answer is only as trustworthy as its
weakest edge.** `paths` returns the weakest hop by name and flags `crosses_inference` when a
chain leans on an intent-blind `artifact_cooccurrence` edge (the largest edge class, ~6,000 of
7,618), so a weak inference can't be laundered into a confident claim. This is the same
transparency point the essay makes, made operable.

Can be registered as an MCP server named `scg` (runs on system `python3`, which needs the `mcp`
package). Paired with the global `security-context-graph` reasoning skill. Empirical
caveat carried into the server's own docstring: the SDW Lab benchmarks (2026-06-08) found
conceptual grounding ~inert versus a schema-validity check, and graph structure helping a
retrieval answer on only 1 of 9 queries — so the server's job is honest navigation with
provenance, not a claim that the graph makes a model smarter.

```bash
python3 scg_mcp.py                 # serve the public spine over stdio
SCG_WITH_SCF=1 python3 scg_mcp.py  # include the local ND-gated SCF layer
python3 test_scg_mcp.py            # offline smoke test (no MCP client needed)
```

## What this is not

- not a telemetry graph (no events; record→defense runtime annotation does not exist today);
- not a product (the map, thesis, and per-vendor Capability Matrix scoring are all public);
- not a rival to D3FEND/OCSF/CTID — it points at the upstream commons and contributes findings.

## Results

- `results/reconcile.json`, `results/nodes.json`, `results/edges.json`, `results/fingerprint.txt`: the public spine (1,442 nodes).
- `results/reconcile-with-scf.json`: aggregate statistics of the local SCF build (3,305 nodes, 56,294 raw edge rows, counted the same raw way as the public spine's, so they may include duplicates; the distinct count cannot be derived from committed files); the SCF node and edge files are not committed, under the licence gate above.

## Versions and pins

No `requirements.txt`; `scg.py` uses the standard library and `scg_mcp.py` needs the `mcp` package,
unpinned. The inputs are the D3FEND v1.4.0 ontology and local copies of the Wall and SCF tables. The
default input paths and the `sources` block in both reconcile files point to the author's private
working copies, so a reader has to supply each input through its environment variable to rebuild.

## Evidence tier and limits

The graph carries no tier of its own; each edge carries the tier and `proxy_quality` of the source it
rests on, and the build's reconciliation asserts are the checks that could fail. The limits are the ones
under "What this is not" above, plus the unpinned `mcp` package and inputs read from private working
copies (see "Versions and pins").

## Corrections

- *(corrected 2026-11-17: the with-SCF node count is 3,305 in the committed reconcile file, not 3,284.)*
- *(noted 2026-11-22: the `sources` blocks in `results/reconcile.json` l.139-145 and `results/reconcile-with-scf.json` l.182-188 still carry the private working-copy paths written out in full; the 2026-11-22 cleanup fixed only the one path in this README, and writing placeholders in `scg.py` and regenerating both files is staged.)*
