# Schemas: what is code-produced and what is hand-authored

Only **one** of the seven schemas in this directory describes output that code
in this repository produces. The other six describe **hand-authored research
documents** (the structured write-ups a human or an LLM following the prompts /
workflows might produce). No code path emits those documents, and no code path
validates a document against those six schemas. Each schema file repeats this
labelling in its `description` so the distinction survives being copied out of
context.

| Schema | `schema_version` | Kind | Produced / validated by |
|---|---|---|---|
| `research_card.schema.json` | `"1.0"` (required, const) | **Code-produced** | `bshl.engine.build_card`; applied to `examples/current/*/card.json` by `scripts/validate_examples.py` and `tests/test_engine.py` |
| `alpha_thesis.schema.json` | `"1.0"` (const if present; not required) | Hand-authored document | Nothing. `scoring/alpha_thesis_score.py` emits total/grade/breakdown/reasoning, not this document shape (ticker/name/core_hypothesis/…) |
| `evidence_ledger.schema.json` | `"1.0"` (const if present; not required) | Hand-authored document | Nothing (tests validate hand-built payloads against it) |
| `market_regime.schema.json` | `"1.0"` (const if present; not required) | Hand-authored document | Nothing |
| `review_log.schema.json` | `"1.0"` (const if present; not required) | Hand-authored document | Nothing |
| `risk_governor.schema.json` | `"1.0"` (const if present; not required) | Hand-authored document | Nothing — see shape mismatch below |
| `trade_readiness.schema.json` | `"1.0"` (const if present; not required) | Hand-authored document | Nothing — see shape mismatch below |

`scripts/validate_examples.py` runs `Draft7Validator.check_schema` over all
seven files (i.e. it checks each schema is itself a well-formed draft-07
schema) and then **applies only `research_card.schema.json`** to the three
frozen example cards. The six hand-authored schemas are never applied to any
instance by that script; "schemas valid" in older output meant well-formed,
not "code output conforms".

## Code output does not validate against the hand-authored schemas

Do not feed scorer/engine objects to their namesake hand-authored schemas;
the shapes deliberately differ:

- **Risk governor**: the schema's `checklist` is an object keyed by check
  name, and triggered severities are uppercase `CRITICAL/HIGH/MODERATE/LOW`.
  Code (`scoring/risk_governor_score.py`, and the `risk_governor` block inside
  a research card) emits a `checks` list with lowercase
  `critical/high/medium/low` severities. A code-produced risk object cannot
  validate against `risk_governor.schema.json`.
- **Trade readiness**: the schema's `trade_readiness_score` carries a `grade`
  of A–D. Code emits a `status` enum and no grade.
- **Alpha thesis**: the schema's nested `alpha_thesis_score` shape likewise
  does not match `AlphaThesisScorer` output.

The research card embeds its own `alpha_thesis` / `trade_readiness` /
`risk_governor` blocks; those are governed by `research_card.schema.json`
alone, not by the hand-authored namesakes.

## Why keep the six hand-authored schemas?

Kept, labelled, rather than removed:

- They are the only written contract for the hand-authored research documents
  the prompts/workflows describe, and external notes or LLM outputs may
  already follow them; deleting them would break those references silently.
- Tests use three of them (`evidence_ledger`, `risk_governor`,
  `trade_readiness`) to pin gating rules for hand-authored documents (e.g. a
  mock document cannot claim Trade Ready, a Pass requires every check), which
  is real value even without a producer.
- They cost nothing at runtime: nothing imports them.

The risk they carried was mislabelling — readers assuming code output was
schema-validated — which this file and the per-schema `description` prefixes
address. If a future release adds producers for these documents, the schemas
should be versioned up (`schema_version` made required) and wired into
validation at that point; if the hand-authored workflow is retired instead,
archive the six together with the prompts that reference them.
