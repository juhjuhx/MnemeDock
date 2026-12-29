-- Additive migration seed; integrate once via authoritative ledger migration.
-- The existing turns and jobs remain authority. Use SQLite backup/restore on synthetic DB first.
CREATE TABLE IF NOT EXISTS personal_memory(
 id TEXT PRIMARY KEY,
 kind TEXT NOT NULL CHECK(kind IN ('fact','preference','project','skill')),
 subject TEXT NOT NULL,
 scope TEXT NOT NULL,
 state TEXT NOT NULL CHECK(state IN ('PROPOSED','APPROVED','REJECTED','FORGOTTEN')),
 value TEXT CHECK(value IS NULL OR length(value)<=800),
 confidence TEXT NOT NULL CHECK(confidence IN ('USER_STATED','INFERRED','VERIFIED_RECEIPT')),
 evidence_id TEXT NOT NULL,
 revision INTEGER NOT NULL DEFAULT 1 CHECK(revision>=1),
 created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
 updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
 conflicts_with TEXT REFERENCES personal_memory(id),
 tombstone INTEGER NOT NULL DEFAULT 0 CHECK(tombstone IN (0,1)),
 CHECK((tombstone=1 AND state='FORGOTTEN' AND value IS NULL) OR (tombstone=0 AND state!='FORGOTTEN' AND value IS NOT NULL))
);
CREATE INDEX IF NOT EXISTS personal_memory_scope_state ON personal_memory(scope,state,updated_at);
CREATE TABLE IF NOT EXISTS personal_memory_events(
 event_id TEXT PRIMARY KEY,memory_id TEXT NOT NULL REFERENCES personal_memory(id),
 action TEXT NOT NULL CHECK(action IN ('PROPOSE','APPROVE','EDIT','REJECT','FORGET','USE','IMPORT')),
 revision INTEGER NOT NULL, owner_authorized INTEGER NOT NULL CHECK(owner_authorized IN (0,1)),
 at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
-- Events store no old sensitive values. On forgetting, atomic UPDATE state=FORGOTTEN,value=NULL,tombstone=1,revision=revision+1 WHERE id=? AND revision=?;
-- Remove derived index/cache; scope cross-provider context independently approved. Add indexes only on authorized local summaries, not raw user turns.
