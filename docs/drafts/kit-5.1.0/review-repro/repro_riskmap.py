"""Reproductions of the risk_map.py findings of the review of PR #35 (c3f2523)."""
import json, os, subprocess, sys, tempfile, textwrap
TOOL = sys.argv[1]

def sh(cwd, *cmd):
    return subprocess.run(cmd, cwd=cwd, capture_output=True, text=True)

def repo():
    d = tempfile.mkdtemp(prefix="rm-")
    sh(d, "git", "init", "-q", "-b", "main", ".")
    sh(d, "git", "config", "user.email", "a@b.invalid"); sh(d, "git", "config", "user.name", "t")
    return d

def write(d, rel, text):
    p = os.path.join(d, rel); os.makedirs(os.path.dirname(p), exist_ok=True)
    open(p, "w", encoding="utf-8").write(textwrap.dedent(text))

def commit(d, msg):
    sh(d, "git", "add", "-A"); sh(d, "git", "commit", "-qm", msg)
    return sh(d, "git", "rev-parse", "HEAD").stdout.strip()

def rmap(d, *args, cwd=None):
    out = os.path.join(tempfile.mkdtemp(), "m.json")
    r = sh(cwd or d, sys.executable, "-I", "-B", TOOL, *args, "--out", out)
    data = json.load(open(out)) if os.path.isfile(out) else {}
    return r, [(t["class"], t["path"], t["line"], t["trigger"], t.get("monotonic")) for t in data.get("triggers", [])]

def case(title, r, trig):
    print(f"\n== {title}: exit {r.returncode}")
    for t in trig: print("   ", t)
    if not trig: print("    (no triggers)", r.stdout.strip().splitlines()[-1:] if r.stdout.strip() else "")

# A10: a path with a space and a Cyrillic path in scope=changed
d = repo()
write(d, "src/main/resources/db/Release 1/example.sql", "CREATE TABLE a (id BIGINT);\n")
write(d, "src/main/resources/db/Миграции/v1.sql", "CREATE TABLE b (id BIGINT);\n")
base = commit(d, "base")
write(d, "src/main/resources/db/Release 1/example.sql", "CREATE TABLE a (id BIGINT);\nALTER TABLE a ADD COLUMN c VARCHAR(20);\n")
write(d, "src/main/resources/db/Миграции/v1.sql", "CREATE TABLE b (id BIGINT);\nALTER TABLE b ADD COLUMN c VARCHAR(20);\n")
commit(d, "columns")
case("A10 --base (changed)", *rmap(d, "--base", base))
case("A10 --all", *rmap(d, "--all"))

# A11: lowercase update into a limited column
d = repo()
write(d, "src/main/resources/schema.sql", "CREATE TABLE tickets (id BIGSERIAL PRIMARY KEY, label VARCHAR(16));\n")
base = commit(d, "schema")
write(d, "src/main/java/com/example/Tickets.java", """\
    package com.example;
    class Tickets {
        void upper(org.springframework.jdbc.core.JdbcTemplate jdbc, String v) {
            jdbc.update("UPDATE tickets SET label = ?", v);
        }
        void lower(org.springframework.jdbc.core.JdbcTemplate jdbc, String v) {
            jdbc.update("update tickets set label = ?", v);
        }
    }
    """)
write(d, "src/main/resources/queries/rename.sql", "update tickets set label = :label where id = :id;\n")
commit(d, "updates")
case("A11 risk-storage of UPDATE vs update (line 4 upper, 7 lower) and a resource query", *rmap(d, "--base", base))

# A12: the last sort key resolved through an unrelated table
d = repo()
write(d, "src/main/resources/schema.sql", """\
    CREATE TABLE audit (id BIGSERIAL PRIMARY KEY, note TEXT);
    CREATE TABLE tickets (token UUID PRIMARY KEY, label TEXT);
    CREATE VIEW api_tickets AS SELECT token AS id, label FROM tickets;
    """)
base = commit(d, "schema")
write(d, "src/main/java/com/example/Api.java", """\
    package com.example;
    import java.util.List;
    class Api {
        List<String> page(org.springframework.jdbc.core.JdbcTemplate jdbc) {
            return jdbc.queryForList("SELECT label FROM api_tickets ORDER BY id LIMIT 10", String.class);
        }
    }
    """)
commit(d, "api")
case("A12 ORDER BY id of a view whose id is a UUID", *rmap(d, "--base", base))

# A14: ORDER BY on its own line, the key on the next line
d = repo()
write(d, "src/main/resources/schema.sql", "CREATE TABLE tickets (id BIGSERIAL PRIMARY KEY, token UUID);\n")
write(d, "src/main/resources/queries/page.sql", "SELECT * FROM tickets\nORDER BY\n  id\nLIMIT 10;\n")
base = commit(d, "base")
write(d, "src/main/resources/queries/page.sql", "SELECT * FROM tickets\nORDER BY\n  token\nLIMIT 10;\n")
commit(d, "key")
case("A14 --base: key id -> token on the line after ORDER BY", *rmap(d, "--base", base))
case("A14 --all", *rmap(d, "--all"))

# A15: @JsonProperty in the diff and over all the code
d = repo()
write(d, "README.md", "x\n"); base = commit(d, "base")
write(d, "src/main/java/com/example/Dto.java", """\
    package com.example;
    record Dto(@com.fasterxml.jackson.annotation.JsonProperty("customer_id") String customerId) {
    }
    """)
commit(d, "dto")
case("A15 --base", *rmap(d, "--base", base))
case("A15 --all", *rmap(d, "--all"))

# A20: a monorepo from its root without --module
d = repo()
write(d, "gauntlet/config/gauntlet.properties", "module=core\nbaseRef=origin/main\n")
write(d, "core/src/main/resources/schema.sql", "CREATE TABLE a (id BIGINT);\n")
base = commit(d, "base")
write(d, "core/src/main/resources/schema.sql", "CREATE TABLE a (id BIGINT);\nALTER TABLE a ADD COLUMN c VARCHAR(20);\n")
commit(d, "column")
case("A20 root, no --module", *rmap(d, "--base", base))
case("A20 root, --module core", *rmap(d, "--base", base, "--module", "core"))

# A17: a debt line of a path with a space read back
sys.path.insert(0, os.path.dirname(TOOL))
import importlib.util
spec = importlib.util.spec_from_file_location("risk_map", TOOL); rm = importlib.util.module_from_spec(spec); spec.loader.exec_module(rm)
class P: module = ""
try:
    print("\n== A17", rm.baseline_entry("risk-storage src/main/resources/db/initial migration.sql CREATE TABLE a (c VARCHAR(20));", "debt:2", P()))
except Exception as e:
    print("\n== A17 baseline_entry fails:", type(e).__name__, e)
