# UniversalMigrate — Relational Migration Architecture & Phased Build

> **Scope of this document.** This is the focused, buildable architecture for
> **relational-to-relational migrations** between **PostgreSQL, Microsoft SQL
> Server, and MySQL** — any pair, any direction. It is the concrete engineering
> plan that sits underneath the broad product vision in
> [`architecture.md`](./architecture.md); where the two disagree, this document
> wins **for the relational scope**. Non-relational connectors (MongoDB,
> Cassandra, Salesforce, Snowflake, BigQuery) are explicitly **out of scope**
> here and remain roadmap items in the parent document.

---

## 1. The Problem

"Migrate a relational database to another relational engine" is not one
problem — it is two problems that look similar and are engineered very
differently. UniversalMigrate must handle both, and must let the user (a
migration consultant or data engineer) know which one they are in.

### Shape A — Lift-and-shift / re-platforming (structurally 1:1)

The *same logical schema* moves from one engine to another. `customers` on
PostgreSQL becomes `customers` on SQL Server. Tables, columns and relationships
line up almost one-to-one.

```
PostgreSQL.public.customers   ─────►   SQLServer.dbo.customers
  id  email  first_name  status         id  email  first_name  status
```

The hard parts are **mechanical, not semantic**:

- **Dialect & type differences** — `BOOLEAN` vs `BIT` vs `TINYINT(1)`,
  `TEXT` vs `NVARCHAR(MAX)`, `SERIAL` vs `IDENTITY` vs `AUTO_INCREMENT`,
  `TIMESTAMPTZ` vs `DATETIMEOFFSET` vs `TIMESTAMP`.
- **Constraint translation** — `CHECK`, `UNIQUE`, `DEFAULT`, generated columns,
  and especially identity/sequence behaviour.
- **Referential integrity** — foreign keys must be created and loaded in the
  right order (or deferred), or the load fails.
- **Character sets & collation** — UTF-8 vs `utf8mb4` vs an `NVARCHAR`/collation
  world; case-sensitivity of identifiers and of data comparisons.
- **Volume** — millions/billions of rows must stream, not buffer in memory.

Auto-mapping here is trivial (names match). The value UniversalMigrate adds is a
*correct, complete, verified* dialect translation with data-loss protection.

### Shape B — M&A / consolidation (structurally many-to-many)

Two (or N) **completely different** databases must be merged. This is the
merger-and-acquisition case: Company A runs PostgreSQL, Company B runs MySQL,
and both must land in a single target. There is **no natural 1:1 mapping**.

```
   Company A (PostgreSQL)              Company B (MySQL)
   ├── customers                       ├── clients
   ├── addresses          ─────┐  ┌──► ├── client_contacts
   └── customer_notes           \ /    └── billing_accounts
                                 X
                                / \
                          ┌────▼───▼────────────────┐
                          │   TARGET  (canonical)    │
                          │   party                  │
                          │   party_address          │
                          │   party_note             │
                          └──────────────────────────┘
```

The hard parts here are **semantic**:

- **Entity mapping, not table mapping.** `customers` (A) and `clients` (B) are
  the same real-world concept ("Party/Customer") under different names.
- **Split & merge.** One source table may fan out to many target tables
  (normalization), or many source tables may collapse into one
  (denormalization/consolidation).
- **Key collision.** Both databases have `customer.id = 1` for *different* real
  customers. Primary keys cannot simply be copied.
- **Entity resolution (dedup).** "Acme Inc." exists in both A and B and is the
  *same* customer. The merge must detect the duplicate and decide which
  attributes survive (**survivorship rules**).
- **Reference-data reconciliation.** `status ∈ {active, inactive}` in A but
  `{A, I, C}` in B; currency/country/enum vocabularies differ.
- **A target that may not exist yet.** The destination schema is either **one
  side's existing schema, extended** (adopt-and-extend) or a **new canonical
  schema** designed for the merged business.

Auto-mapping here must be **semantic/fuzzy** and always human-confirmed. The
value UniversalMigrate adds is turning an ambiguous, error-prone data-merge
project into an explicit, reviewable, verifiable **plan**.

### The unifying insight

Both shapes are solved by the **same pivot**: never map engine-to-engine
directly. Translate every source into a normalized **Universal Relational Model
(URM)**, map into a target URM, then emit dialect-specific DDL/DML. Shape A is
simply the degenerate case of Shape B where the source and target URMs are
structurally identical and mappings are 1:1.

```
SOURCE ENGINE  ──►  SOURCE URM  ──►  MAPPING + MERGE  ──►  TARGET URM  ──►  TARGET ENGINE
 (PG/MySQL/         (normalized     (structural or        (canonical or    (PG/MySQL/
  SQL Server)        relational      semantic; 1:1 or      adopted)          SQL Server)
                     model)          N:M + resolution)
```

---

## 2. Design Principles (relational scope)

Inherited from `architecture.md` and made concrete here:

1. **Plan before execution.** Every migration produces an approvable plan. The
   user never discovers a compatibility problem *after* data starts moving.
2. **Never silently lose data.** Truncation, `NULL`→`NOT NULL`, precision loss,
   collation folding, and merge-survivorship overwrites are all surfaced and
   require an explicit choice.
3. **Metadata in the control plane; customer rows only in ephemeral workers.**
   The control plane stores schemas, mappings, plans, checkpoints, key maps and
   verification results — not bulk data.
4. **Connectors know dialects; the engine does not.** All PG/MySQL/SQL Server
   specifics live behind the connector interface and capability flags.
5. **Resumable & idempotent.** Every load is checkpointed and re-runnable via
   keyset ranges and upserts.
6. **Declarative transforms only.** No arbitrary user code in workers.
7. **Untrusted connection input.** Host/port/DB are validated at the app *and*
   network layer (SSRF, metadata-endpoint, private-range protections).

---

## 3. High-Level Architecture

```
                        ┌──────────────────────────┐
                        │        Web App (UI)       │
                        │  mapping canvas · plan ·  │
                        │  monitor · verify report  │
                        └─────────────┬─────────────┘
                                      │  REST / OpenAPI
                        ┌─────────────▼─────────────┐
                        │       CONTROL PLANE        │
                        │  Projects · Connections    │
                        │  SchemaSnapshots (URM)     │
                        │  Mappings · Transforms     │
                        │  MergePlans · KeyMaps      │
                        │  Jobs · Checkpoints        │
                        │  Verification · Audit      │
                        └─────────────┬─────────────┘
                                      │ dispatch job + scoped secrets
                        ┌─────────────▼─────────────┐
                        │   EPHEMERAL WORKER (per    │
                        │   migration, disposable)   │
                        │                            │
                        │  Extract → Transform →     │
                        │  Resolve/Re-key → Validate │
                        │  → Load → Checkpoint →     │
                        │  Verify                    │
                        └───┬───────────────────┬────┘
                            │                   │
                    ┌───────▼──────┐    ┌───────▼───────┐
                    │  SOURCE(S)   │    │  DESTINATION  │
                    │ PG/MySQL/MSS │    │ PG/MySQL/MSS  │
                    └──────────────┘    └───────────────┘
```

**Control plane**: FastAPI + PostgreSQL (SQLAlchemy/Alembic). Owns all metadata,
orchestration, auth/RBAC, audit. **Never** streams bulk customer rows.

**Execution plane**: one ephemeral worker per migration run (Temporal workflow;
Celery+Redis acceptable for MVP). Receives only the credentials and network
policy for *its* migration; destroyed on completion.

The **Universal Relational Model + Constraint Engine + Mapping/Merge Engine**
sit between connectors and the migration engine — this is the reusable core.

---

## 4. Universal Relational Model (URM)

A normalized, engine-independent description of a relational schema. Every
connector's `discover_schema()` emits URM; every DDL generator consumes it.

```jsonc
{
  "schema": "public",
  "tables": [
    {
      "name": "customers",
      "columns": [
        {
          "name": "id",
          "type": { "universal": "bigint" },
          "nullable": false,
          "identity": { "kind": "sequence", "start": 1, "increment": 1 },
          "sourceType": "int8"          // engine-native, kept for audit/verify
        },
        {
          "name": "email",
          "type": { "universal": "string", "maxLength": 255 },
          "nullable": false,
          "collation": "en_US.utf8"
        },
        {
          "name": "status",
          "type": { "universal": "enum", "allowedValues": ["active","inactive"] },
          "nullable": false,
          "default": "active"
        }
      ],
      "primaryKey": { "columns": ["id"] },
      "uniques": [ { "name": "uq_customers_email", "columns": ["email"] } ],
      "checks": [ { "name": "ck_email", "expression": "position('@' in email) > 0" } ],
      "indexes": [ { "name": "ix_status", "columns": ["status"] } ],
      "foreignKeys": [],
      "estimatedRows": 2483921
    }
  ],
  "foreignKeys": [
    {
      "name": "fk_orders_customer",
      "table": "orders", "columns": ["customer_id"],
      "refTable": "customers", "refColumns": ["id"],
      "onDelete": "RESTRICT", "onUpdate": "CASCADE"
    }
  ]
}
```

The URM captures everything the constraint engine and DDL generator need:
type + parameters, nullability, defaults, identity/sequence semantics,
PK/unique/check/index/FK definitions, collation, and row estimates for planning.
`sourceType` is preserved verbatim so verification can prove faithful translation.

---

## 5. Universal Type System (the concrete matrix)

Types are never mapped engine→engine. They go **engine → universal → engine**.
The universal type carries constraints (length, precision, scale, tz-awareness).

| Universal            | PostgreSQL              | MySQL                     | SQL Server                    | Loss / notes |
|----------------------|-------------------------|---------------------------|-------------------------------|--------------|
| `string(n)`          | `VARCHAR(n)`            | `VARCHAR(n)`              | `NVARCHAR(n)`                 | MySQL row/byte limits; SQL Server `NVARCHAR` for Unicode |
| `text`               | `TEXT`                  | `LONGTEXT`               | `NVARCHAR(MAX)`               | — |
| `smallint`           | `SMALLINT`              | `SMALLINT`               | `SMALLINT`                    | — |
| `integer`            | `INTEGER`               | `INT`                    | `INT`                         | — |
| `bigint`             | `BIGINT`                | `BIGINT`                 | `BIGINT`                      | — |
| `decimal(p,s)`       | `NUMERIC(p,s)`          | `DECIMAL(p,s)`           | `DECIMAL(p,s)`                | clamp to each engine's max precision |
| `float` (double)     | `DOUBLE PRECISION`      | `DOUBLE`                 | `FLOAT(53)`                   | inexact; flag if source was exact |
| `real`               | `REAL`                  | `FLOAT`                  | `REAL`                        | inexact |
| `boolean`            | `BOOLEAN`               | `TINYINT(1)`             | `BIT`                         | MySQL bool is `TINYINT(1)`; normalize 0/1 |
| `date`               | `DATE`                  | `DATE`                   | `DATE`                        | — |
| `time`               | `TIME`                  | `TIME`                   | `TIME`                        | fractional-second precision differs |
| `datetime` (no tz)   | `TIMESTAMP`             | `DATETIME`               | `DATETIME2`                   | MySQL `DATETIME` range < others |
| `timestamptz`        | `TIMESTAMPTZ`           | `TIMESTAMP` (UTC)        | `DATETIMEOFFSET`              | **tz semantics differ — see below** |
| `uuid`               | `UUID`                  | `CHAR(36)` / `BINARY(16)`| `UNIQUEIDENTIFIER`            | MySQL has no native UUID; pick text vs binary |
| `binary`             | `BYTEA`                 | `LONGBLOB`/`VARBINARY`   | `VARBINARY(MAX)`              | — |
| `json`               | `JSONB`                 | `JSON`                   | `NVARCHAR(MAX)` + `ISJSON` CK | SQL Server has no JSON type (< 2022 native) |
| `enum`               | native `ENUM` / `CHECK` | `ENUM(...)`              | `CHECK` constraint            | represent as lookup table if values churn |

**Type-mapping rules**

- Mappings are **capability-driven**, read from connector capability flags, not
  hard-coded in the engine.
- **Narrowing is never silent.** `NUMERIC(38,10)` → an engine max of `(38,x)` or
  a `string(500)` → `NVARCHAR(255)` raises a data-loss finding with row counts.
- **Timezone semantics** are called out explicitly: PostgreSQL `TIMESTAMPTZ`
  stores an instant; MySQL `TIMESTAMP` converts to/from session tz and has a
  2038 range limit; SQL Server `DATETIMEOFFSET` stores the offset. The engine
  normalizes to UTC in the URM and records the chosen destination semantics in
  the plan.
- **UUID** and **boolean** representations are a per-target *decision* recorded
  in the plan (e.g. "MySQL UUID as `CHAR(36)`").

---

## 6. Constraint Engine (relational specifics)

Constraints are first-class. The engine detects them on the source, compares
against destination capability, and generates translated DDL.

**Identity / auto-increment / sequences** — the trickiest area:

| Concept       | PostgreSQL                     | MySQL                | SQL Server            |
|---------------|--------------------------------|----------------------|-----------------------|
| Auto key      | `GENERATED … AS IDENTITY` / `SERIAL` / sequence | `AUTO_INCREMENT` | `IDENTITY(seed,incr)` |
| Standalone seq| `CREATE SEQUENCE`              | emulate (no native)  | `CREATE SEQUENCE` (2012+) |
| Reset/high-water | `setval()`                  | `ALTER TABLE … AUTO_INCREMENT=` | `DBCC CHECKIDENT` |

Rules:
- On lift-and-shift, preserve source key values and **reset the destination
  high-water mark** so future inserts don't collide.
- On M&A merge, keys are **re-issued** (see §8) and the source key is preserved
  only as a `legacy_*_id` column for traceability.
- `IDENTITY_INSERT ON` (SQL Server) is required to load explicit key values.

Also handled: `CHECK` expression translation (dialect functions rewritten or the
constraint flagged as manual), `DEFAULT` expression translation
(`now()`/`CURRENT_TIMESTAMP`/`GETDATE()`), generated/computed columns, `UNIQUE`,
partial/filtered indexes (PG partial index ≈ SQL Server filtered index; MySQL
has neither → flagged), and FK `ON DELETE/UPDATE` actions.

The constraint engine produces, per mapped field, a **compatibility verdict**:
`compatible` / `warning` / `data-loss` / `unsupported`, each with a remediation
menu (Replace NULL · Truncate · Reject rows · Set default · Transform · Custom
value map).

---

## 7. Mapping Layer — two tiers

Mapping is split into **structural** (Shape A) and **entity/semantic**
(Shape B). Both compile down to the same executable mapping spec consumed by the
engine.

### 7a. Structural mapping (lift-and-shift, 1:1)

- **Auto-map by identity**: exact name → case-insensitive → normalized
  (`snake_case`/`camelCase`/`PascalCase` folding) → type compatibility check.
- Confidence surfaced; ≥ high-confidence auto-accepted, ambiguous held for
  confirmation. Nothing low-confidence is auto-accepted.
- Output: table→table and column→column mappings, 1:1.

### 7b. Entity & semantic mapping (M&A, N:M)

A level **above** column mapping. The unit of mapping is the **target entity**
(a canonical table), which may draw from several source tables across several
source databases.

```jsonc
{
  "targetEntity": "party",
  "sources": [
    { "connection": "companyA", "table": "public.customers", "role": "primary" },
    { "connection": "companyB", "table": "app.clients",       "role": "primary" }
  ],
  "shape": "merge",          // merge | split | passthrough
  "columnMap": [
    { "target": "legal_name", "from": { "companyA": "name",        "companyB": "client_name" } },
    { "target": "email",      "from": { "companyA": "email",       "companyB": "contact_email" },
      "transforms": ["trim","lowercase"] },
    { "target": "status",     "from": { "companyA": "status",      "companyB": "state" },
      "valueMap": { "companyA": { "active":"active","inactive":"inactive" },
                    "companyB": { "A":"active","I":"inactive","C":"inactive" } } }
  ],
  "identity": { "strategy": "reissue", "legacyKeyColumn": "legacy_id" },
  "resolution": { /* see §9 */ }
}
```

- **`shape: split`** — one source table → many target entities (e.g. `customers`
  with embedded address columns → `party` + `party_address`).
- **`shape: merge`** — many source tables/DBs → one target entity, with entity
  resolution and survivorship.
- **Semantic auto-suggest** — name normalization + fuzzy string distance +
  type/constraint compatibility + FK-graph shape hints. Every suggestion is a
  *proposal only*; the consultant confirms. Confidence is displayed
  (`clients→party 82%`), and the merge plan lists **unmapped** source columns so
  nothing is dropped silently.

Both **target modes** are supported:
- **Adopt-and-extend** — the target URM is imported from one side's existing
  schema; the other side maps into it and new columns/tables are added as needed.
- **New canonical** — the target URM is authored fresh (or seeded from a
  template) and both sides map into it.

---

## 8. Identity Translation & Key Management

Relational integrity depends on foreign keys, so keys must survive the
transform. A **KeyMap** service (control-plane table, populated per run) records
`(source_connection, source_table, source_key) → target_key`.

**Lift-and-shift (Shape A):** preserve keys (`strategy: preserve`). KeyMap is an
identity function; only the destination high-water mark is reset.

**M&A merge (Shape B):** keys are **re-issued** (`strategy: reissue`) to avoid
cross-source collisions. Flow:

```
1. Load target parents, assigning new target PKs.        (customers/clients → party)
2. Record source→target key in KeyMap, per source DB.
3. When loading children, rewrite every FK column through KeyMap
   BEFORE insert:   orders.customer_id (A:928374) → party_id (17421)
4. Unresolvable FK (dangling reference) → quarantine row + finding.
```

`legacy_id` (or `legacy_<source>_id`) columns preserve the original keys for
audit and rollback. KeyMap is checkpointed so a resumed run re-uses the same
target keys (idempotency).

---

## 9. Entity Resolution, Dedup & Survivorship (M&A)

When two source databases describe the *same* real-world entity, merging must
detect and collapse the duplicate — otherwise the target gets two "Acme Inc."s.

**Matching pipeline**

1. **Blocking** — cheap candidate grouping (e.g. by normalized email domain,
   `soundex(name)`, tax id) to avoid O(n²) comparison.
2. **Comparison** — per-field similarity (exact, normalized-exact, edit
   distance, phonetic) producing a match score.
3. **Decision** — score ≥ `matchThreshold` → *merge*; between review band →
   *human review queue*; below → *distinct*.

```jsonc
"resolution": {
  "matchOn": [
    { "field": "email", "method": "exact", "weight": 0.6 },
    { "field": "legal_name", "method": "levenshtein", "weight": 0.3 },
    { "field": "phone", "method": "normalized", "weight": 0.1 }
  ],
  "matchThreshold": 0.85,
  "reviewBand": [0.65, 0.85],
  "survivorship": {
    "default": "source_priority",
    "sourcePriority": ["companyA", "companyB"],
    "perField": {
      "email":       "most_recent",   // by updated_at
      "legal_name":  "companyA",      // acquirer wins
      "created_at":  "earliest"
    }
  }
}
```

**Survivorship** decides which value wins for a merged entity: source priority,
most-recent (by a timestamp column), longest/non-null, or per-field override.
Every overwrite is recorded in the verification report so the merge is auditable
and reversible. Matches in the review band are **never auto-merged** — they go to
a review queue surfaced in the UI.

---

## 10. Reference-Data & Value Mapping

Enum/lookup vocabularies rarely agree across databases. Value maps are
first-class and per-source:

```
companyA.status: active   → active
companyB.state:  A        → active
companyB.state:  I,C      → inactive
```

Preflight scans source data for **unmapped values** ("`status` contains
`pending` in 27 rows, not in the value map") and blocks execution until resolved.
Lookup tables (e.g. `country`, `currency`) can be reconciled the same way, with
the target either adopting one side's codes or a canonical standard (ISO).

---

## 11. Transformation Engine

Declarative, allow-listed transforms only (no user code in workers):
`trim · lowercase · uppercase · replace · regex · substring · cast · formatDate ·
parseDate · mapValue · defaultValue · coalesce · concatenate · split ·
conditional · hash`.

```jsonc
{ "target": "email", "from": "email", "transforms": ["trim","lowercase"] }
{ "target": "full_name", "concat": ["first_name", " ", "last_name"] }
```

Transforms run row-wise in the worker, are pure/deterministic, and are shown in
the **preview** (§13) as before/after sample records. If scripting is ever
needed, it runs in a separate hardened sandbox — never inline in the worker.

---

## 12. Relationships & Referential-Integrity Load Order

FKs make load order significant. The engine builds the FK dependency graph from
the target URM and **topologically sorts** tables so parents load before
children. For cycles and self-references:

- Prefer **deferred constraints** where supported (PG `DEFERRABLE INITIALLY
  DEFERRED`); otherwise
- Load with FKs **disabled/untrusted**, then re-enable and **validate** at the
  end (SQL Server `WITH CHECK CHECK CONSTRAINT`; MySQL `FOREIGN_KEY_CHECKS=0`
  during load), reporting any violations rather than leaving them silent.

All child FK columns are rewritten through the KeyMap (§8) before insert.

---

## 13. Validation Pipeline & Migration Plan

Three escalating levels run **before** any data moves (from `architecture.md`
§21, made relational-concrete):

- **L1 Schema validation** — type/nullability/length/precision/enum/FK/unique
  compatibility across the mapping; identity strategy sanity; unsupported
  features. Pure metadata, instant.
- **L2 Sample validation** — run mappings+transforms over a configurable sample
  (e.g. 10k rows/table); report valid/warn/error counts and example failures.
- **L3 Preflight** — inspect the *entire* source without transferring it: count
  over-length values, NULLs into NOT NULL, invalid enums, duplicate uniques,
  dangling FKs, and (M&A) **match-quality stats** (expected merges, review-band
  size, survivorship conflicts).

These compile into a **Migration Plan** the user approves:

```
Migration Plan — CompanyA(PG) + CompanyB(MySQL) → Canonical(SQL Server)

Target entities:            9          Estimated rows:     12,482,921
Source tables consumed:     23         Estimated size:     184 GB
Columns mapped:             361        Identity strategy:  re-issue (+legacy_id)
Columns unmapped (dropped): 14  ⚠      FK load order:      resolved (2 deferred)

Merges expected:            41,203     Review-band pairs:  612 ⚠ (needs review)
Survivorship overwrites:    8,914
Warnings: 17    Data-loss findings: 3 ⚠    Errors: 0
```

The plan states tables selected, fields mapped/ignored/created, type
conversions, constraint conflicts, transformations, relationship mappings,
**potential data loss**, and (M&A) expected merges/reviews. **No execution
without approval.**

---

## 14. Migration Engine (execution)

Pipeline per run (in the ephemeral worker):

```
CONNECT → CREATE TARGET DDL → [per table, in FK order]
   EXTRACT (keyset) → TRANSFORM → RESOLVE/RE-KEY → VALIDATE →
   BULK LOAD → CHECKPOINT → … → RE-ENABLE FKs → VERIFY
```

Engineering requirements:

- **Streaming, never buffer a table in memory.** Keyset pagination:
  `WHERE id > :last_id ORDER BY id LIMIT :batch` — never large `OFFSET`.
- **Engine-native bulk load** (via connector capability):
  PostgreSQL `COPY`; MySQL `LOAD DATA LOCAL INFILE` / multi-row `INSERT`;
  SQL Server `bcp` / `BULK INSERT` / TDS bulk copy.
- **Batching, parallelism, backpressure**, and per-connector limits
  (`maxBatchSize`, `maxConnections`, `maxConcurrency`, `maxRowsPerSecond`) so a
  customer's DB is never overwhelmed.
- **Partitioned processing** of large tables (`0–1M`, `1M–2M`, …), each
  partition independently retryable.
- **Checkpointing**: `{migration_id, table, partition, last_key, rows, status}`.
  Worker crash → retry → load checkpoint → resume.
- **Idempotency**: upserts on target keys where supported so a resumed range
  never double-inserts.

> The current prototype in `backend/core/migration/engine.py` loads all rows
> into a Python list and does trivial transforms — it is a placeholder and is
> **replaced** by this streaming, checkpointed engine in Phase 4.

---

## 15. Verification

Verification is mandatory and produces a report:

- **Row counts** source vs destination (per table; for M&A, per source with the
  merge/dedup delta explained: `A 800k + B 500k − 41k merged = 1.259M`).
- **Schema comparison** — tables, columns, types, nullability, PK/FK/unique/
  index parity between the plan and the realised destination.
- **Deterministic checksums** — per-column/row hashes over comparable, mapped
  columns (normalized for type differences) on a sample or full scan.
- **Constraint verification** — required, enum, unique, FK integrity, length.
- **Merge reconciliation (M&A)** — dedup decisions, survivorship overwrites,
  quarantined/dangling rows, review-band outcomes.

---

## 16. Security (relational scope)

Inherits `architecture.md` §§9, 28–30, 41 without exception. Relational-specific
points:

- **Connection input is untrusted.** Validate host/IP/port/DB; block private
  ranges, loopback, and cloud metadata endpoints at the **network layer**, not
  just the app (SSRF/DNS-rebinding protection). Egress allow-list per project.
- **Credentials** live in a secret manager; workers get only their run's creds;
  creds never appear in logs, traces, plans, KeyMaps, or browser responses.
- **Parameterized queries only** (SQL injection prevention); identifiers quoted
  per dialect.
- **Ephemeral workers**: non-root, CPU/mem limits, no inbound, controlled
  egress, auto-destroyed; TTL-based project expiry revokes creds and cleans up.
- **Audit** every action (connection tested, schema discovered, mapping changed,
  plan approved, migration started/completed, data accessed, project expired).

---

## 17. Control-Plane Data Model — additions for relational + M&A

On top of `architecture.md` §6, the relational/M&A scope adds:

```
SchemaSnapshot        (URM json, per connection, versioned)
EntityMapping         (target entity ← N source tables; shape: merge|split|passthrough)
ColumnMapping         (target column ← source column(s) + transforms + valueMap)
MergePlan             (matchOn, thresholds, survivorship policy)
KeyMap                (source_connection, source_table, source_key → target_key)   ← per run
MatchReview           (candidate pair, score, decision, reviewer, timestamp)       ← M&A review queue
ValueMap              (source_connection, field, source_value → target_value)
LoadCheckpoint        (migration_id, table, partition, last_key, rows, status)
VerificationResult    (counts, checksums, constraint + merge reconciliation)
```

KeyMap and LoadCheckpoint hold **keys and progress only**, never bulk row
payloads.

---

## 18. Configuration-as-Code

Both shapes are expressible as YAML (reusable across client projects).

**Shape A — lift-and-shift**
```yaml
source:      { connector: postgres, connection: prod_pg, schema: public }
destination: { connector: sqlserver, connection: new_mss, schema: dbo }
mode: full
mapping: { strategy: structural_auto }   # 1:1 by name
identity: { strategy: preserve, reset_high_water: true }
validation: { level: preflight, onError: reject }
```

**Shape B — M&A merge (two sources → new canonical)**
```yaml
sources:
  - { name: companyA, connector: postgres, connection: a_pg, schema: public }
  - { name: companyB, connector: mysql,    connection: b_my, schema: app }
destination: { connector: sqlserver, connection: canon_mss, schema: dbo, targetModel: canonical }
entities:
  - target: party
    shape: merge
    from:
      companyA: customers
      companyB: clients
    columns:
      - { target: email, from: { companyA: email, companyB: contact_email }, transforms: [trim, lowercase] }
      - { target: status, from: { companyA: status, companyB: state },
          valueMap: { companyB: { A: active, I: inactive, C: inactive } } }
    identity: { strategy: reissue, legacyKeyColumn: legacy_id }
    resolution:
      matchOn: [ { field: email, method: exact, weight: 0.6 },
                 { field: legal_name, method: levenshtein, weight: 0.4 } ]
      matchThreshold: 0.85
      reviewBand: [0.65, 0.85]
      survivorship: { default: source_priority, sourcePriority: [companyA, companyB] }
validation: { level: preflight, onError: reject }
```

---

## 19. Phased Build Plan

Each phase is a **shippable vertical slice**. Phases 0–5 deliver the
lift-and-shift product end-to-end; Phases 6–8 add the M&A merge capability on top
of the same core. Do not build ahead of the current phase.

### Phase 0 — Foundation & scaffolding
- Monorepo per `architecture.md` §43; FastAPI control plane on PostgreSQL
  (SQLAlchemy + Alembic); Next.js/React front end.
- Auth (email/password, sessions, rate limiting), Organizations, RBAC, Projects,
  Audit logging.
- `docker-compose` with PG + MySQL + SQL Server test containers; `make setup`,
  `make dev`.
- **DoD:** sign in → create project → empty project dashboard; audit records the
  actions; CI runs lint/type/test.

### Phase 1 — Connector SDK + URM + Type/Constraint engines
- Formal `Connector` interface & capability flags (§10 of parent doc).
- **PostgreSQL, MySQL, SQL Server** connectors implementing
  `validate_connection · discover_schema · read_rows (keyset) · create_schema/table ·
  write_rows/bulk_load · count_rows · checksum · close`.
- Universal Relational Model + the §5 type matrix + §6 constraint engine
  (incl. identity/sequence handling), with unit tests for every type/constraint.
- **DoD:** connect + test all three engines; discover a real schema into URM;
  round-trip a URM to DDL for each engine and diff it.

### Phase 2 — Structural mapping + constraint-aware analysis (Shape A mapping)
- Auto-map by name/normalization/type; manual override; confidence display.
- Constraint compatibility verdicts + data-loss findings + remediation menu.
- Value maps and the declarative transform engine (§11).
- Visual mapping canvas (source ↔ destination, warnings inline).
- **DoD:** map a PG schema to a SQL Server target; every field shows
  compatible/warning/data-loss with a remediation choice.

### Phase 3 — Validation, Migration Plan & Preview
- L1/L2/L3 validation; before/after record preview; approvable Migration Plan.
- FK topological load-order resolution.
- **DoD:** generate and approve a plan for a real PG→(MySQL|SQL Server) schema;
  preview shows transformed sample rows; preflight reports real issue counts.

### Phase 4 — Migration Engine (lift-and-shift execution)
- Streaming keyset extract, engine-native bulk load, batching/parallelism/
  backpressure, checkpoint/resume/cancel, idempotent upserts, identity
  high-water reset. **Replaces** the in-memory prototype engine.
- Real-time progress monitoring (rows/sec, per-table %, errors).
- **DoD:** migrate a multi-million-row PG database to MySQL **and** to SQL
  Server, with a mid-run kill proving clean resume from checkpoint.

### Phase 5 — Verification, Reporting & Secure Ephemeral Execution
- Row-count + schema + checksum + constraint verification report.
- Ephemeral worker provisioning (Temporal/Celery), scoped secret injection,
  network policy/egress allow-list, resource limits, auto-cleanup, TTL expiry.
- **DoD:** the full §53 vertical slice runs inside a disposable worker and the
  worker + temp artifacts are destroyed on completion; verification report is
  produced. **This is the lift-and-shift MVP — ship it before Phase 6.**

### Phase 6 — Entity/Semantic mapping (M&A structural layer)
- Multi-source connections per project; target model modes (**adopt-and-extend**
  and **new canonical**).
- EntityMapping (merge/split/passthrough), N:M column mapping, semantic
  auto-suggest with confidence, unmapped-column reporting.
- Per-source value maps and reference-data reconciliation.
- **DoD:** map two *different* schemas (PG + MySQL) into one SQL Server canonical
  target, including a table split and a table merge, with a reviewable plan.

### Phase 7 — Identity translation, Entity Resolution & Merge
- KeyMap re-issue + FK rewrite (§8); `legacy_id` preservation.
- Matching pipeline (blocking → compare → decide), survivorship engine, review
  queue UI, dedup + survivorship in the verification/reconciliation report.
- **DoD:** merge two customer databases with overlapping records; duplicates are
  detected and collapsed per survivorship rules; review-band pairs are queued,
  not auto-merged; FKs across the merged data resolve correctly; reconciliation
  report explains every merge and overwrite.

### Phase 8 — Hardening & scale
- Partitioned parallel loads for very large tables; incremental/CDC **only where
  a connector can guarantee it**; templates (versioned) for common relational
  pairs; export/import of migration configs; SSO/OIDC; private-networking egress.
- **DoD:** a documented, tested large-scale merge; templates reusable across
  projects; no requirement silently skipped.

---

## 20. Definition of Done (product)

**Lift-and-shift (end of Phase 5):** a user completes, inside a disposable
worker — sign in → project → connect PG source + (MySQL|SQL Server) destination →
test → discover → URM → constraints → auto-map → review warnings → transforms →
preview → preflight → plan → approve → migrate → monitor → checkpoint/resume →
verify → report → cleanup. No mock implementations for core functionality.

**M&A merge (end of Phase 7):** the same lifecycle with **N heterogeneous
sources → one target (adopted or canonical)**, entity mapping, identity
re-issue, entity resolution/dedup with survivorship and a human review queue, and
a merge-reconciliation report.

---

## 21. Explicitly Out of Scope (for this document)

- Non-relational connectors (MongoDB, Cassandra, Salesforce, Snowflake,
  BigQuery, Oracle) — tracked in `architecture.md` Phases 7–8.
- Bi-directional/ongoing sync as a product (one-time and bounded incremental
  only; steady-state replication is not this tool's job).
- Application-code/ORM rewriting — UniversalMigrate moves schema + data, not app
  logic (ORM *model import* remains a roadmap aid, not a dependency).
