"""gauntlet/tools/risk_map.py (5.1.0, contract item 2): the triggers of the risk classes in the changed lines of a
build, on temporary git repositories."""
import ast
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import textwrap
import time
import unittest

import kit
from test_risk_catalogue import CLASSES


def risk_map_path():
    return os.path.join(kit.kit(), "gauntlet", "tools", "risk_map.py")


def tool_constant(name):
    """A constant of risk_map.py, read from its source: an import would leave __pycache__ in the unpacked kit."""
    for node in ast.parse(kit.read(risk_map_path())).body:
        if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == name for t in node.targets):
            return ast.literal_eval(node.value)
    raise AssertionError(f"risk_map.py has no constant {name}")


class Repo:
    """A git repository with a Gradle-shaped build (src/main/java, src/main/resources)."""

    def __init__(self, root, module=""):
        self.root = root
        self.dir = os.path.join(root, module) if module else root
        os.makedirs(self.dir, exist_ok=True)
        self.git("init", "-q", "-b", "main")
        self.git("config", "user.email", "kit@example.com")
        self.git("config", "user.name", "kit")

    def git(self, *args):
        return subprocess.run(["git", "-C", self.root, *args], check=True, stdout=subprocess.PIPE,
                              text=True).stdout.strip()

    def write(self, rel, text):
        kit.write(os.path.join(self.dir, rel), textwrap.dedent(text).lstrip("\n"))

    def java(self, name, text, pkg="com.example.app"):
        self.write(f"src/main/java/{pkg.replace('.', '/')}/{name}.java", f"package {pkg};\n\n" +
                   textwrap.dedent(text).lstrip("\n"))

    def commit(self, message="change"):
        self.git("add", "-A")
        self.git("commit", "-q", "--allow-empty", "-m", message)
        return self.git("rev-parse", "HEAD")

    def map(self, *args, cwd=None):
        r = subprocess.run([sys.executable, "-I", risk_map_path(), *args], cwd=cwd or self.dir,
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        out = os.path.join(self.dir, "build", "gauntlet", "risk-map.json")
        data = json.loads(kit.read(out)) if r.returncode == 0 and os.path.isfile(out) else None
        return r, data


def triggers(data, cls=None):
    return [t for t in data["triggers"] if cls is None or t["class"] == cls]


class Case(unittest.TestCase):

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = Repo(self.tmp.name)
        self.repo.write("README.md", "base\n")
        self.base = self.repo.commit("base")

    def tearDown(self):
        self.tmp.cleanup()

    def change(self, cls):
        """The triggers of cls the committed change since the base gives."""
        self.repo.commit()
        r, data = self.repo.map("--base", self.base)
        self.assertEqual(r.returncode, 0, r.stdout)
        return triggers(data, cls)


SERVICE = """
public class Service {
    private final OrderRepository orders;
    private final PaymentRepository payments;
    private final CustomerRepository customers;

    Service(OrderRepository orders, PaymentRepository payments, CustomerRepository customers) {
        this.orders = orders;
        this.payments = payments;
        this.customers = customers;
    }

%s
}
"""


class EveryClassHasAPositiveAndANegativeExample(Case):

    def test_storage(self):
        self.repo.write("src/main/resources/schema.sql", "CREATE TABLE ledger (amount NUMERIC(14,2), note TEXT);\n")
        self.repo.commit("schema")
        self.base = self.repo.git("rev-parse", "HEAD")
        self.repo.java("Ledger", """
            class Ledger {
                void add(org.springframework.jdbc.core.JdbcTemplate jdbc, Object a) {
                    jdbc.update("INSERT INTO ledger (amount) VALUES (?)", a);
                    jdbc.update("INSERT INTO ledger (note) VALUES (?)", a);
                }
            }
            """)
        self.repo.write("src/main/resources/db/V2__more.sql", "ALTER TABLE ledger ADD COLUMN code VARCHAR(16);\n"
                                                             "CREATE TABLE tags (name TEXT, n BIGINT);\n")
        found = self.change("risk-storage")
        self.assertEqual([(os.path.basename(t["path"]), t["line"], t["trigger"]) for t in found],
                         [("Ledger.java", 5, "ledger.amount NUMERIC(14,2)"), ("V2__more.sql", 1, "VARCHAR(16)")])

    def test_storage_of_a_statement_in_either_case_and_of_a_query_of_the_resources(self):
        # contract 18.5: SQL keywords in either case; a statement of the resources writes the input only with a
        # parameter (?, :name) - a migration or seed data writes literals
        self.repo.write("src/main/resources/schema.sql",
                        "CREATE TABLE tickets (id BIGSERIAL PRIMARY KEY, label VARCHAR(16));\n")
        self.repo.commit("schema")
        self.base = self.repo.git("rev-parse", "HEAD")
        self.repo.java("Tickets", """
            class Tickets {
                void upper(org.springframework.jdbc.core.JdbcTemplate jdbc, String v) {
                    jdbc.update("UPDATE tickets SET label = ?", v);
                }

                void lower(org.springframework.jdbc.core.JdbcTemplate jdbc, String v) {
                    jdbc.update("update tickets set label = ?", v);
                }
            }
            """)
        self.repo.write("src/main/resources/queries/rename.sql", "update tickets set label = :label where id = :id;\n")
        self.repo.write("src/main/resources/db/V2__seed.sql", "INSERT INTO tickets (label) VALUES ('x');\n"
                                                              "UPDATE tickets SET label = 'y' WHERE id = 1;\n")
        found = self.change("risk-storage")
        self.assertEqual([(os.path.basename(t["path"]), t["line"], t["trigger"]) for t in found],
                         [("Tickets.java", 5, "tickets.label VARCHAR(16)"), ("Tickets.java", 9, "tickets.label VARCHAR(16)"),
                          ("rename.sql", 1, "tickets.label VARCHAR(16)")])

    def test_input_cost(self):
        self.repo.java("Parser", """
            import java.math.BigDecimal;
            import java.util.List;

            class Parser {
                record CreditRequest(BigDecimal amount, List<String> tags, String note) {}

                BigDecimal amount(String text) {
                    return new BigDecimal(text);
                }

                BigDecimal fixed() {
                    return BigDecimal.valueOf(3);
                }

                void take(@org.springframework.web.bind.annotation.RequestBody CreditRequest request) {
                }
            }
            """)
        found = self.change("risk-input-cost")
        self.assertEqual([(t["line"], t["trigger"], t["kind"]) for t in found],
                         [(7, "поле запроса CreditRequest.amount: BigDecimal", "decl"),
                          (7, "поле запроса CreditRequest.tags: List<String>", "decl"),
                          (10, "new BigDecimal(", "java")])

    def test_input_cost_skips_a_decimal_made_of_a_string_literal(self):
        # a literal is a constant of the code, not the input of a request: the text after it still is
        self.repo.java("Rates", """
            import java.math.BigDecimal;

            class Rates {
                static final BigDecimal MAX = new BigDecimal("999999999999.99");
                static final BigDecimal TAX = new java.math.BigDecimal( "0.20" , java.math.MathContext.DECIMAL64);

                BigDecimal parsed(String text) {
                    return new BigDecimal(text);
                }

                BigDecimal joined(String text) {
                    return new BigDecimal("1" + text);
                }
            }
            """)
        found = self.change("risk-input-cost")
        self.assertEqual([(t["line"], t["trigger"]) for t in found], [(10, "new BigDecimal("), (14, "new BigDecimal(")])

    def test_order(self):
        self.repo.java("Picker", """
            import java.util.Comparator;
            import java.util.List;

            class Picker {
                static final String FIRST = "SELECT id FROM invoices ORDER BY issued_at LIMIT 1";

                Item first(List<Item> items) {
                    return items.stream().sorted(Comparator.comparing(Item::at)).findFirst().orElseThrow();
                }

                long bigger(long a, long b) {
                    return Math.max(a, b) + Money.min(a, b);
                }
            }
            """)
        found = self.change("risk-order")
        self.assertEqual([(t["line"], t["trigger"], t["kind"]) for t in found],
                         [(7, "LIMIT 1", "sql"), (7, "ORDER BY", "sql"), (10, ".findFirst()", "java"),
                          (10, ".sorted(", "java"), (10, "Comparator", "java")])

    def test_order_finds_the_last_sort_key_of_a_query_in_the_schema(self):
        # a test closes an SQL trigger only on a monotonic last sort key - IDENTITY, AUTO_INCREMENT, SERIAL,
        # GENERATED ... AS IDENTITY, a sequence; the String constants of the file make a part of the query
        self.repo.write("src/main/resources/schema.sql", """
            CREATE TABLE invoices (id VARCHAR(64) PRIMARY KEY, seq BIGINT GENERATED BY DEFAULT AS IDENTITY,
                                   issued_at TIMESTAMP, CONSTRAINT invoices_seq UNIQUE (seq));
            CREATE TABLE lines (id BIGSERIAL PRIMARY KEY, invoice_id VARCHAR(64), n INT);
            CREATE TABLE events (id INT AUTO_INCREMENT, at TIMESTAMP);
            CREATE TABLE notes (id BIGINT DEFAULT nextval('notes_id'), body TEXT);
            ALTER TABLE notes ADD COLUMN pos BIGINT;
            """)
        self.repo.java("Queries", """
            class Queries {
                private static final String SELECT = "SELECT id FROM invoices";
                private static final String ISSUE_ORDER = " ORDER BY issued_at ASC, seq ASC";

                String firstIssued() {
                    return SELECT + " WHERE status = ?" + ISSUE_ORDER + " LIMIT 1";
                }

                String firstOpen() {
                    return SELECT + " WHERE status = 'OPEN' ORDER BY issued_at, id DESC NULLS LAST LIMIT 1";
                }

                String lines() {
                    return "SELECT l.n FROM lines l JOIN invoices i ON i.id = l.invoice_id ORDER BY i.issued_at, l.id";
                }

                String latest() {
                    return "SELECT id FROM events ORDER BY at DESC, id DESC FETCH FIRST 1 ROWS ONLY";
                }

                String notes() {
                    return "SELECT id FROM notes ORDER BY COALESCE(pos, 0), id";
                }

                String any() {
                    return "SELECT id FROM notes WHERE body = ? LIMIT 1";
                }

                String byText() {
                    return "SELECT id FROM notes ORDER BY pos, LOWER(body)";
                }

                String byRank(String column) {
                    return "SELECT id FROM notes ORDER BY rank, " + column;
                }

                String byScore() {
                    return "SELECT id FROM notes ORDER BY score";
                }
            }
            """)
        found = self.change("risk-order")
        # the constant of line 5 is a fragment without FROM: the source of its key is not established (contract
        # 18.5); the query of line 8 joins it with its table
        self.assertEqual([(t["line"], t["trigger"], t["last_key"], t["monotonic"]) for t in found],
                         [(5, "ORDER BY", "seq", False), (8, "LIMIT 1", "seq", True), (12, "LIMIT 1", "id", False),
                          (12, "ORDER BY", "id", False), (16, "ORDER BY", "l.id", True),
                          (20, "FETCH FIRST", "id", True), (20, "ORDER BY", "id", True), (24, "ORDER BY", "id", True),
                          (28, "LIMIT 1", None, False), (32, "ORDER BY", "LOWER(body)", False),
                          (36, "ORDER BY", "{column}", False), (40, "ORDER BY", "score", False)])
        self.assertEqual({(t["line"], t["trigger"]): t["note"] for t in found if not t["monotonic"]}, {
            (5, "ORDER BY"): "последний ключ сортировки seq: источник столбца не установлен",
            (12, "LIMIT 1"): "последний ключ сортировки id (invoices.id) не монотонный",
            (12, "ORDER BY"): "последний ключ сортировки id (invoices.id) не монотонный",
            (28, "LIMIT 1"): "LIMIT 1 без ORDER BY",
            (32, "ORDER BY"): "последний ключ сортировки LOWER(body) не столбец схемы",
            (36, "ORDER BY"): "последний ключ сортировки {column} не столбец схемы",
            (40, "ORDER BY"): "последний ключ сортировки score: столбца нет в схеме"})
        self.assertEqual([t for t in found if t["monotonic"] and "note" in t], [])
        r, _ = self.repo.map("--base", self.base)
        self.assertIn("| `risk-order` | `src/main/java/com/example/app/Queries.java:12` | ORDER BY — последний ключ "
                      "сортировки id (invoices.id) не монотонный |", r.stdout)

    def test_order_takes_the_last_sort_key_from_the_tables_of_the_query(self):
        # contract 18.5: a view of the schema is not a table the map knows - its id is a UUID, while audit.id of another
        # table is BIGSERIAL; the source of the key is not established
        self.repo.write("src/main/resources/schema.sql", """
            CREATE TABLE audit (id BIGSERIAL PRIMARY KEY, note TEXT);
            CREATE TABLE tickets (token UUID PRIMARY KEY, label TEXT);
            CREATE VIEW api_tickets AS SELECT token AS id, label FROM tickets;
            """)
        self.repo.commit("schema")
        self.base = self.repo.git("rev-parse", "HEAD")
        self.repo.java("Api", """
            class Api {
                String page() {
                    return "SELECT label FROM api_tickets ORDER BY id LIMIT 10";
                }

                String audit() {
                    return "SELECT note FROM audit ORDER BY id LIMIT 10";
                }
            }
            """)
        found = self.change("risk-order")
        self.assertEqual([(t["line"], t["last_key"], t["monotonic"], t.get("note")) for t in found],
                         [(5, "id", False, "последний ключ сортировки id: источник столбца не установлен"),
                          (9, "id", True, None)])

    def test_order_of_the_diff_takes_the_lines_from_order_by_to_the_last_key(self):
        # contract 18.5: the last key changes on the line after ORDER BY, in a resource and in a text block of Java
        self.repo.write("src/main/resources/schema.sql", "CREATE TABLE tickets (id BIGSERIAL PRIMARY KEY, token UUID);\n")
        page = "SELECT * FROM tickets\nORDER BY\n  %s\nLIMIT 10;\n"
        pages = '''
            class Pages {
                static final String PAGE = """
                    SELECT * FROM tickets
                    ORDER BY
                      %s
                    LIMIT 10
                    """;
            }
            '''
        self.repo.write("src/main/resources/queries/page.sql", page % "id")
        self.repo.java("Pages", pages % "id")
        self.base = self.repo.commit("pages")
        self.repo.write("src/main/resources/queries/page.sql", page % "token")
        self.repo.java("Pages", pages % "token")
        found = self.change("risk-order")
        self.assertEqual([(os.path.basename(t["path"]), t["line"], t.get("lines"), t["last_key"], t["monotonic"])
                          for t in found],
                         [("Pages.java", 6, [6, 7], "token", False), ("page.sql", 2, [2, 3], "token", False)])

    def test_order_key_keeps_joined_table_when_first_table_has_no_alias(self):
        # 5.1.0 review #4861377060: TABLE_REF must not consume JOIN as an alias of the first table
        self.repo.write("src/main/resources/schema.sql",
                        "CREATE TABLE accounts (id UUID PRIMARY KEY);\n"
                        "CREATE TABLE events (id BIGSERIAL PRIMARY KEY, account_id UUID);\n")
        self.base = self.repo.commit("schema")
        self.repo.java("Joins", """
            class Joins {
                String plainJoin() {
                    return "SELECT e.id FROM accounts JOIN events e ON e.account_id = accounts.id ORDER BY e.id";
                }

                String leftJoinAs() {
                    return "SELECT e.id FROM accounts LEFT JOIN events AS e ON e.account_id = accounts.id ORDER BY e.id";
                }
            }
            """)
        found = self.change("risk-order")
        self.assertEqual([(t["line"], t["last_key"], t["monotonic"], t.get("note")) for t in found],
                         [(5, "e.id", True, None), (9, "e.id", True, None)])

    def test_order_key_resolves_select_output_alias_before_physical_column(self):
        # 5.1.0 review #4861377074: unqualified ORDER BY resolves a SELECT output alias before physical columns,
        # qualified ORDER BY keeps table resolution, and subqueries/CTEs do not confuse outer vs inner SELECT
        self.repo.write("src/main/resources/schema.sql",
                        "CREATE TABLE events (id BIGSERIAL PRIMARY KEY, token UUID);\n"
                        "CREATE TABLE audit (id BIGSERIAL PRIMARY KEY, note TEXT);\n")
        self.base = self.repo.commit("schema")
        self.repo.java("Aliases", """
            class Aliases {
                String maskedByAs() {
                    return "SELECT token AS id FROM events ORDER BY id";
                }

                String maskedImplicit() {
                    return "SELECT token id FROM events ORDER BY id";
                }

                String monotonicAlias() {
                    return "SELECT id AS sort_key FROM events ORDER BY sort_key";
                }

                String qualifiedIgnoresAlias() {
                    return "SELECT token AS id FROM events ORDER BY events.id";
                }

                String expressionAlias() {
                    return "SELECT LOWER(token) AS id FROM events ORDER BY id";
                }

                String literalAlias() {
                    return "SELECT 1 AS id FROM events ORDER BY id";
                }

                String duplicateAlias() {
                    return "SELECT token AS id, id AS id FROM events ORDER BY id";
                }

                String whereSubqueryDoesNotConfuseOuter() {
                    return "SELECT id FROM events WHERE id IN (SELECT token AS id FROM events) ORDER BY id";
                }

                String fromSubqueryOuterUnknown() {
                    return "SELECT s.id FROM (SELECT token AS id FROM events) s ORDER BY id";
                }

                String fromSubqueryInnerResolvesInner() {
                    return "SELECT s.id FROM (SELECT token AS id FROM events ORDER BY id) s";
                }

                String cteWithQualifiedOuter() {
                    return "WITH recent AS (SELECT token AS id FROM events) "
                         + "SELECT e.id FROM events e JOIN recent r ON r.id = e.id ORDER BY e.id";
                }

                String unionFirstBranchAlias() {
                    return "SELECT token AS id FROM events UNION ALL SELECT id FROM audit ORDER BY id";
                }
            }
            """)
        found = self.change("risk-order")
        by_method = {t["method"]: (t["last_key"], t["monotonic"], t.get("note")) for t in found}
        self.assertEqual(by_method["maskedByAs"][:2], ("id", False))
        self.assertIn("events.token", by_method["maskedByAs"][2])
        self.assertEqual(by_method["maskedImplicit"][:2], ("id", False))
        self.assertEqual(by_method["monotonicAlias"], ("sort_key", True, None))
        self.assertEqual(by_method["qualifiedIgnoresAlias"], ("events.id", True, None))
        self.assertEqual(by_method["expressionAlias"][:2], ("id", False))
        self.assertEqual(by_method["literalAlias"][:2], ("id", False))
        self.assertEqual(by_method["duplicateAlias"][:2], ("id", False))
        self.assertEqual(by_method["whereSubqueryDoesNotConfuseOuter"], ("id", True, None))
        self.assertEqual(by_method["fromSubqueryOuterUnknown"][:2], ("id", False))
        self.assertEqual(by_method["fromSubqueryInnerResolvesInner"][:2], ("id", False))
        self.assertEqual(by_method["cteWithQualifiedOuter"], ("e.id", True, None))
        self.assertEqual(by_method["unionFirstBranchAlias"][:2], ("id", False))

    def test_storage_multiline_sql_attaches_to_target_column_and_assignment_span(self):
        # 5.1.0 review #4861377085: editing the SET line, value line, second limited column or VALUES item of a
        # multiline UPDATE/INSERT must surface risk-storage at scope=changed in both .sql and Java
        self.repo.write("src/main/resources/schema.sql",
                        "CREATE TABLE tickets (id BIGINT, code VARCHAR(8), label VARCHAR(16), note TEXT);\n")
        self.repo.write("src/main/resources/queries/u1.sql",
                        "UPDATE tickets\nSET note = :input\nWHERE id = :id;\n")
        self.repo.write("src/main/resources/queries/u2.sql",
                        "UPDATE tickets\nSET label =\n  'fixed'\nWHERE id = :id;\n")
        self.repo.write("src/main/resources/queries/u3.sql",
                        "UPDATE tickets\nSET code = :code,\n    note = :note\nWHERE id = :id;\n")
        self.repo.write("src/main/resources/queries/ins.sql",
                        "INSERT INTO tickets (\n  note,\n  label\n) VALUES (\n  :note,\n  'fixed'\n);\n")
        self.repo.java("TicketUpdates", '''
            class TicketUpdates {
                static final String U1 = """
                    UPDATE tickets
                    SET note = :input
                    WHERE id = :id
                    """;

                static final String U2 = """
                    UPDATE tickets
                    SET label =
                      'fixed'
                    WHERE id = :id
                    """;

                static final String U3 = """
                    UPDATE tickets
                    SET code = :code,
                        note = :note
                    WHERE id = :id
                    """;
            }
            ''')
        self.base = self.repo.commit("multiline writes base")

        self.repo.write("src/main/resources/queries/u1.sql",
                        "UPDATE tickets\nSET label = :input\nWHERE id = :id;\n")
        self.repo.write("src/main/resources/queries/u2.sql",
                        "UPDATE tickets\nSET label =\n  :input\nWHERE id = :id;\n")
        self.repo.write("src/main/resources/queries/u3.sql",
                        "UPDATE tickets\nSET code = :code,\n    label = :label\nWHERE id = :id;\n")
        self.repo.write("src/main/resources/queries/ins.sql",
                        "INSERT INTO tickets (\n  note,\n  label\n) VALUES (\n  :note,\n  :input\n);\n")
        self.repo.java("TicketUpdates", '''
            class TicketUpdates {
                static final String U1 = """
                    UPDATE tickets
                    SET label = :input
                    WHERE id = :id
                    """;

                static final String U2 = """
                    UPDATE tickets
                    SET label =
                      :input
                    WHERE id = :id
                    """;

                static final String U3 = """
                    UPDATE tickets
                    SET code = :code,
                        label = :label
                    WHERE id = :id
                    """;
            }
            ''')
        found = self.change("risk-storage")
        got = [(os.path.basename(t["path"]), t["line"], t.get("lines"), t.get("spans"), t["trigger"]) for t in found]
        self.assertEqual(got, [
            ("TicketUpdates.java", 6, None, None, "tickets.label VARCHAR(16)"),
            ("TicketUpdates.java", 12, [12, 13], None, "tickets.label VARCHAR(16)"),
            ("TicketUpdates.java", 20, None, None, "tickets.label VARCHAR(16)"),
            ("ins.sql", 3, None, [[3, 3], [6, 6]], "tickets.label VARCHAR(16)"),
            ("u1.sql", 2, None, None, "tickets.label VARCHAR(16)"),
            ("u2.sql", 2, [2, 3], None, "tickets.label VARCHAR(16)"),
            ("u3.sql", 3, None, None, "tickets.label VARCHAR(16)"),
        ])

    def test_storage_insert_keeps_column_and_value_spans_disjoint(self):
        # 5.1.0 review #4863534455: editing :note in INSERT INTO tickets (note, label) VALUES (:note, :label) must not
        # trigger risk-storage for unchanged label VARCHAR(16), while editing :label (in any tuple) must trigger it
        self.repo.write("src/main/resources/schema.sql",
                        "CREATE TABLE tickets (id BIGINT, note TEXT, label VARCHAR(16));\n")
        ins_sql = (
            "INSERT INTO tickets (\n"
            "  note,\n"
            "  label\n"
            ") VALUES (\n"
            "  %s,\n"
            "  %s\n"
            "), (\n"
            "  %s,\n"
            "  %s\n"
            ");\n"
        )
        ins_java = '''
            class Inserts {
                static final String INS = """
                    INSERT INTO tickets (
                      note,
                      label
                    ) VALUES (
                      %s,
                      %s
                    )
                    """;
            }
            '''
        self.repo.write("src/main/resources/queries/ins.sql", ins_sql % (":note", ":label", ":note2", ":label2"))
        self.repo.java("Inserts", ins_java % (":note", ":label"))
        self.base = self.repo.commit("multiline insert base")

        # editing only :note and :note2 (note is TEXT) must produce no risk-storage trigger for label
        self.repo.write("src/main/resources/queries/ins.sql",
                        ins_sql % ("lower(:note)", ":label", "lower(:note2)", ":label2"))
        self.repo.java("Inserts", ins_java % ("lower(:note)", ":label"))
        self.assertEqual(self.change("risk-storage"), [])

        # editing :label2 in the second VALUES tuple and :label in Java must trigger risk-storage for label
        self.repo.write("src/main/resources/queries/ins.sql",
                        ins_sql % ("lower(:note)", ":label", "lower(:note2)", "trim(:label2)"))
        self.repo.java("Inserts", ins_java % ("lower(:note)", "trim(:label)"))
        found = self.change("risk-storage")
        self.assertEqual([(os.path.basename(t["path"]), t["line"], t.get("lines"), t.get("spans"), t["trigger"])
                          for t in found], [
            ("Inserts.java", 7, None, [[7, 7], [10, 10]], "tickets.label VARCHAR(16)"),
            ("ins.sql", 3, None, [[3, 3], [6, 6], [9, 9]], "tickets.label VARCHAR(16)"),
        ])

    def test_storage_recognizes_lowercase_update_with_alias_and_only_in_java(self):
        # 5.1.0 review #4863534446: SQL_LIKE and written_columns share one UPDATE grammar (ONLY, [AS] alias, SET col =)
        self.repo.write("src/main/resources/schema.sql",
                        "CREATE TABLE tickets (id BIGINT, label VARCHAR(16));\n")
        self.base = self.repo.commit("schema")
        self.repo.java("Aliases", """
            class Aliases {
                void aliasedAs(org.springframework.jdbc.core.JdbcTemplate jdbc, String v, long id) {
                    jdbc.update("update tickets as t set label = ? where t.id = ?", v, id);
                }

                void onlyQualified(org.springframework.jdbc.core.JdbcTemplate jdbc, String v, long id) {
                    jdbc.update("update only tickets t set t.label = :v where t.id = :id", v, id);
                }

                String prose() {
                    return "update the user set of roles";
                }
            }
            """)
        found = self.change("risk-storage")
        self.assertEqual([(t["method"], t["line"], t["trigger"]) for t in found], [
            ("aliasedAs", 5, "tickets.label VARCHAR(16)"),
            ("onlyQualified", 9, "tickets.label VARCHAR(16)"),
        ])

    def test_order_by_tracks_changed_select_projection_and_constant_spans(self):
        # 5.1.0 review #4863534417: editing the SELECT projection expression (or a Java constant / UNION branch)
        # that defines the ORDER BY key must surface risk-order at scope=changed without triggering on WHERE edits
        self.repo.write("src/main/resources/schema.sql",
                        "CREATE TABLE events (id BIGSERIAL PRIMARY KEY, token UUID, note TEXT, active BOOLEAN);\n"
                        "CREATE TABLE audit (id BIGSERIAL PRIMARY KEY, source_id BIGINT);\n")
        q_sql = "SELECT\n  %s,\n  %s\nFROM events\nWHERE active = %s\nORDER BY sort_key;\n"
        u_sql = "SELECT id\nFROM events\nUNION ALL\nSELECT %s\nFROM audit\nORDER BY id;\n"
        j_src = '''
            class Views {
                static final String HEAD = """
                    SELECT
                      %s
                    FROM events
                    WHERE active = %s
                    """;

                String ordered() {
                    return HEAD + "ORDER BY sort_key";
                }
            }
            '''
        self.repo.write("src/main/resources/queries/q.sql", q_sql % ("id AS sort_key", "note", "true"))
        self.repo.write("src/main/resources/queries/u.sql", u_sql % "id")
        self.repo.java("Views", j_src % ("id AS sort_key", "true"))
        self.base = self.repo.commit("order projections base")

        # editing only WHERE or an unrelated projection column must not trigger risk-order
        self.repo.write("src/main/resources/queries/q.sql", q_sql % ("id AS sort_key", "lower(note)", "false"))
        self.repo.java("Views", j_src % ("id AS sort_key", "false"))
        self.assertEqual(self.change("risk-order"), [])

        # editing the SELECT alias expression in .sql, in Java HEAD constant, and in UNION branch 2 must trigger
        self.repo.write("src/main/resources/queries/q.sql", q_sql % ("token AS sort_key", "lower(note)", "false"))
        self.repo.write("src/main/resources/queries/u.sql", u_sql % "source_id")
        self.repo.java("Views", j_src % ("token AS sort_key", "false"))
        found = self.change("risk-order")
        self.assertEqual([(os.path.basename(t["path"]), t["line"], t["last_key"], t["monotonic"]) for t in found], [
            ("Views.java", 12, "sort_key", False),
            ("q.sql", 6, "sort_key", False),
            ("u.sql", 6, "id", False),
        ])

    def test_order_key_preserves_outer_tables_for_window_and_aggregate_order_by(self):
        # 5.1.0 review #4863534425: OVER (ORDER BY ...), WITHIN GROUP, WINDOW and aggregate ORDER BY use enclosing
        # SELECT tables (even when FROM follows OVER), not an empty scope and not SELECT output aliases
        self.repo.write("src/main/resources/schema.sql",
                        "CREATE TABLE events (id BIGSERIAL PRIMARY KEY, token UUID);\n")
        self.base = self.repo.commit("schema")
        self.repo.java("Windows", """
            class Windows {
                String rowNum() {
                    return "SELECT row_number() OVER (ORDER BY e.id) FROM events e";
                }

                String partitioned() {
                    return "SELECT row_number() OVER (PARTITION BY e.token ORDER BY e.id) FROM events e";
                }

                String aliasDoesNotMaskWindow() {
                    return "SELECT token AS id, row_number() OVER (ORDER BY id) FROM events";
                }

                String inSubquery() {
                    return "SELECT s.x FROM (SELECT row_number() OVER (ORDER BY e.id) AS x FROM events e) s";
                }

                String aggregateOrder() {
                    return "SELECT array_agg(e.token ORDER BY e.id) FROM events e";
                }

                String withinGroup() {
                    return "SELECT percentile_disc(0.5) WITHIN GROUP (ORDER BY e.id) FROM events e";
                }

                String namedWindow() {
                    return "SELECT e.id FROM events e WINDOW w AS (ORDER BY e.id)";
                }

                String nonMonotonicWindow() {
                    return "SELECT row_number() OVER (ORDER BY e.token) FROM events e";
                }
            }
            """)
        found = self.change("risk-order")
        by_method = {t["method"]: (t["last_key"], t["monotonic"], t.get("note")) for t in found}
        self.assertEqual(by_method["rowNum"], ("e.id", True, None))
        self.assertEqual(by_method["partitioned"], ("e.id", True, None))
        self.assertEqual(by_method["aliasDoesNotMaskWindow"], ("id", True, None))
        self.assertEqual(by_method["inSubquery"], ("e.id", True, None))
        self.assertEqual(by_method["aggregateOrder"], ("e.id", True, None))
        self.assertEqual(by_method["withinGroup"], ("e.id", True, None))
        self.assertEqual(by_method["namedWindow"], ("e.id", True, None))
        self.assertEqual(by_method["nonMonotonicWindow"][:2], ("e.token", False))
        self.assertIn("events.token", by_method["nonMonotonicWindow"][2])

    def test_order_key_checks_union_positions_by_implicit_output_name(self):
        # 5.1.0 review #4863534432: UNION/INTERSECT/EXCEPT ORDER BY must check every branch at the matching column
        # position even when branch 1 uses an implicit output name (SELECT id, no AS alias) or parenthesized branches
        self.repo.write("src/main/resources/schema.sql",
                        "CREATE TABLE events (id BIGSERIAL PRIMARY KEY, token UUID);\n"
                        "CREATE TABLE audit (id BIGSERIAL PRIMARY KEY, source_id BIGINT);\n")
        self.base = self.repo.commit("schema")
        self.repo.java("Unions", """
            class Unions {
                String mismatchedSecondBranch() {
                    return "SELECT id FROM events UNION ALL SELECT source_id FROM audit ORDER BY id";
                }

                String bothMonotonic() {
                    return "SELECT id FROM events UNION ALL SELECT id FROM audit ORDER BY id";
                }

                String parenthesizedMonotonic() {
                    return "(SELECT id FROM events LIMIT 5) UNION ALL (SELECT id FROM audit LIMIT 5) ORDER BY id";
                }

                String parenthesizedMismatched() {
                    return "(SELECT id FROM events LIMIT 5) UNION ALL (SELECT source_id FROM audit LIMIT 5) ORDER BY id";
                }

                String qualifiedOnUnion() {
                    return "SELECT id FROM events UNION ALL SELECT id FROM audit ORDER BY events.id";
                }

                String starBeforePosition() {
                    return "SELECT *, id FROM events UNION ALL SELECT *, id FROM audit ORDER BY id";
                }

                String starInSecondBranch() {
                    return "SELECT id FROM events UNION ALL SELECT * FROM audit ORDER BY id";
                }
            }
            """)
        found = self.change("risk-order")
        by_method = {t["method"]: (t["last_key"], t["monotonic"], t.get("note")) for t in found}
        self.assertEqual(by_method["mismatchedSecondBranch"][:2], ("id", False))
        self.assertIn("audit.source_id", by_method["mismatchedSecondBranch"][2])
        self.assertEqual(by_method["bothMonotonic"], ("id", True, None))
        self.assertEqual(by_method["parenthesizedMonotonic"], ("id", True, None))
        self.assertEqual(by_method["parenthesizedMismatched"][:2], ("id", False))
        self.assertIn("audit.source_id", by_method["parenthesizedMismatched"][2])
        self.assertEqual(by_method["qualifiedOnUnion"][:2], ("events.id", False))
        self.assertEqual(by_method["starBeforePosition"][:2], ("id", False))
        self.assertEqual(by_method["starInSecondBranch"][:2], ("id", False))

    def test_order_key_does_not_substitute_physical_table_for_derived_or_hidden_alias(self):
        # 5.1.0 review #4863534442: a qualifier must resolve in the current query's FROM/JOIN tables (never falling
        # back to a physical schema table when shadowed by a subquery, table function, CTE or alias)
        self.repo.write("src/main/resources/schema.sql",
                        "CREATE TABLE events (id BIGSERIAL PRIMARY KEY, token UUID);\n"
                        "CREATE TABLE audit (id BIGSERIAL PRIMARY KEY, token UUID);\n")
        self.base = self.repo.commit("schema")
        self.repo.java("DerivedAliases", """
            class DerivedAliases {
                String subqueryShadowingTableName() {
                    return "SELECT events.id FROM (SELECT token AS id FROM events) events ORDER BY events.id";
                }

                String subqueryUnqualified() {
                    return "SELECT id FROM (SELECT token AS id FROM events) events ORDER BY id";
                }

                String physicalHiddenByAlias() {
                    return "SELECT e.id FROM events e ORDER BY events.id";
                }

                String tableFunctionShadowingTableName() {
                    return "SELECT events.id FROM generate_series(1, 5) events ORDER BY events.id";
                }

                String cteShadowingTableName() {
                    return "WITH events AS (SELECT token AS id FROM audit) SELECT events.id FROM events ORDER BY events.id";
                }

                String validAlias() {
                    return "SELECT e.id FROM events e ORDER BY e.id";
                }
            }
            """)
        found = self.change("risk-order")
        by_method = {t["method"]: (t["last_key"], t["monotonic"], t.get("note")) for t in found}
        for bad in ("subqueryShadowingTableName", "subqueryUnqualified", "physicalHiddenByAlias",
                    "tableFunctionShadowingTableName", "cteShadowingTableName"):
            with self.subTest(method=bad):
                self.assertEqual(by_method[bad][1], False, by_method[bad])
                self.assertIn("источник столбца не установлен", by_method[bad][2])
        self.assertEqual(by_method["validAlias"], ("e.id", True, None))


    def test_race(self):
        self.repo.java("Service", SERVICE % """
                public void pay(String id) {
                    Order order = orders.findById(id).orElseThrow();
                    orders.save(order.paid());
                }

                public void link(String id) {
                    Customer customer = customers.findById(id).orElseThrow();
                    payments.save(customer.payment());
                }

                static final String ADD = "UPDATE accounts SET balance = balance + ? WHERE id = ?";
                static final String PUT = "UPDATE accounts SET balance = ? WHERE id = ?";
            """)
        found = self.change("risk-race")
        self.assertEqual([(t["line"], t["trigger"], t["kind"], t.get("method")) for t in found],
                         [(15, "pay: чтение и запись orders", "method", "pay"),
                          (25, "SET balance = balance +", "sql", None)])

    def test_atomicity(self):
        self.repo.java("Service", SERVICE % """
                public void checkout(Order order) {
                    orders.save(order);
                    payments.save(order.payment());
                }

                public void keep(Order order) {
                    orders.save(order);
                }

                @org.springframework.transaction.annotation.Transactional
                public void close(Order order) {
                    orders.update(order);
                }
            """)
        found = self.change("risk-atomicity")
        self.assertEqual([(t["line"], t["trigger"], t["kind"], t["method"]) for t in found],
                         [(15, "checkout: 2 записи", "method", "checkout"),
                          (24, "@Transactional с записью", "method", "close")])

    def test_replay(self):
        self.repo.java("Listener", """
            class Listener {
                @org.springframework.kafka.annotation.KafkaListener(topics = "orders")
                void on(String idempotencyKey) {
                }

                void plain(String key) {
                }
            }
            """)
        self.repo.write("src/main/resources/schema.sql", "CREATE TABLE seen (k TEXT, UNIQUE (k));\nCREATE TABLE x (k TEXT);\n")
        found = self.change("risk-replay")
        self.assertEqual([(os.path.basename(t["path"]), t["line"], t["trigger"]) for t in found],
                         [("Listener.java", 4, "@KafkaListener"), ("Listener.java", 5, "idempotencyKey"),
                          ("schema.sql", 1, "UNIQUE")])

    def test_replay_skips_the_name_of_a_type_or_a_constructor(self):
        # the trigger is a field, a parameter, a column or SQL with the idempotency key, not a type named after it
        self.repo.java("IdempotentResponse", """
            final class IdempotentResponse {
                private final String idempotencyKey;

                private IdempotentResponse(String idempotencyKey) {
                    this.idempotencyKey = idempotencyKey;
                }

                static IdempotentResponse of(String key) {
                    return new IdempotentResponse(key);
                }
            }
            """)
        found = self.change("risk-replay")
        self.assertEqual([(t["line"], t["trigger"]) for t in found],
                         [(4, "idempotencyKey"), (6, "idempotencyKey"), (7, "idempotencyKey")])

    def test_infra_errors(self):
        self.repo.java("Errors", """
            @org.springframework.web.bind.annotation.RestControllerAdvice
            class Errors {
                private final org.springframework.web.client.RestClient client = null;
            }
            """)
        self.repo.write("src/main/resources/application.properties", "server.port=8080\nspring.datasource.url=jdbc:h2:mem:x\n")
        found = self.change("risk-infra-errors")
        self.assertEqual([(os.path.basename(t["path"]), t["line"], t["trigger"], t["kind"]) for t in found],
                         [("Errors.java", 3, "@RestControllerAdvice", "decl"), ("Errors.java", 5, "RestClient", "decl"),
                          ("application.properties", 2, "spring.datasource.url", "props")])

    def test_time(self):
        self.repo.java("Clocks", """
            class Clocks {
                java.time.Instant now() {
                    return java.time.Instant.now();
                }

                java.time.Instant at(long millis) {
                    return java.time.Instant.ofEpochMilli(millis);
                }
            }
            """)
        self.assertEqual([(t["line"], t["trigger"]) for t in self.change("risk-time")], [(5, "Instant.now(")])

    def test_money(self):
        self.repo.java("Rounding", """
            class Rounding {
                Object round(java.math.BigDecimal value) {
                    return value.setScale(2, java.math.RoundingMode.HALF_EVEN);
                }

                long cents(long value) {
                    return value * 100;
                }
            }
            """)
        self.assertEqual([(t["line"], t["trigger"]) for t in self.change("risk-money")],
                         [(4, "BigDecimal"), (5, ".setScale("), (5, "RoundingMode")])

    def test_state(self):
        self.repo.java("Orders", """
            class Orders {
                enum OrderStatus { NEW, PAID }

                Object pay(Order order) {
                    return order.withStatus(OrderStatus.PAID);
                }

                Object created() {
                    return org.springframework.http.HttpStatus.CREATED;
                }
            }
            """)
        self.assertEqual([(t["line"], t["trigger"]) for t in self.change("risk-state")],
                         [(4, "enum OrderStatus"), (7, "OrderStatus.PAID"), (7, "withStatus(")])

    def test_volume(self):
        self.repo.java("OrderRepository", """
            import java.util.List;

            interface OrderRepository {
                List<Order> findByCustomer(String customerId);

                List<Order> findPage(String customerId, org.springframework.data.domain.Pageable page);
            }
            """)
        self.repo.java("Service", SERVICE % """
                private final org.springframework.jdbc.core.JdbcTemplate jdbc = null;

                java.util.List<String> all() {
                    return jdbc.query("SELECT id FROM orders", (rs, n) -> rs.getString(1));
                }

                java.util.List<String> top() {
                    return jdbc.query("SELECT id FROM orders LIMIT 100", (rs, n) -> rs.getString(1));
                }

                void touch(java.util.List<String> ids) {
                    for (String id : ids) {
                        orders.findById(id);
                    }
                    ids.forEach(id -> System.out.println(id));
                }
            """)
        found = self.change("risk-volume")
        self.assertEqual([(os.path.basename(t["path"]), t["line"], t["trigger"]) for t in found],
                         [("OrderRepository.java", 6, "findByCustomer: список без предела"),
                          ("Service.java", 18, "выборка списка без предела"),
                          ("Service.java", 27, "orders.findById в цикле")])

    def test_contract(self):
        self.repo.java("OrderController", """
            @org.springframework.web.bind.annotation.RestController
            class OrderController {
                @org.springframework.web.bind.annotation.GetMapping("/orders/{id}")
                ApiViews.OrderView get(String id) {
                    return new ApiViews.OrderView(id);
                }
            }
            """, pkg="com.example.app.web")
        self.repo.java("ApiViews", """
            final class ApiViews {
                record OrderView(String id) {
                }
            }
            """, pkg="com.example.app.web")
        self.repo.write("src/main/resources/schema.sql", "CREATE TABLE orders (\n    id TEXT\n);\n")
        self.base = self.repo.commit("api")
        self.repo.java("OrderController", """
            @org.springframework.web.bind.annotation.RestController
            class OrderController {
                @org.springframework.web.bind.annotation.GetMapping("/orders/{id}")
                ApiViews.OrderView get(String id) {
                    return new ApiViews.OrderView(id.trim(), "x");
                }
            }
            """, pkg="com.example.app.web")
        self.repo.java("ApiViews", """
            final class ApiViews {
                record OrderView(String id, String note) {
                }

                record RefundView(String id) {
                }
            }
            """, pkg="com.example.app.web")
        self.repo.java("RefundController", """
            @org.springframework.web.bind.annotation.RestController
            class RefundController {
                @org.springframework.web.bind.annotation.GetMapping("/refunds")
                String list() {
                    return "[]";
                }
            }
            """, pkg="com.example.app.web")
        self.repo.write("src/main/resources/schema.sql", "CREATE TABLE orders (\n    id TEXT,\n    note TEXT\n);\n"
                                                         "CREATE TABLE refunds (id TEXT);\n")
        found = self.change("risk-contract")
        self.assertEqual([(os.path.basename(t["path"]), t["line"], t["trigger"]) for t in found],
                         [("ApiViews.java", 4, "record OrderView был в базе"),
                          ("OrderController.java", 7, "метод OrderController#get был в базе"),
                          ("schema.sql", 2, "таблица orders была в базе")])

    def test_contract_of_a_deleted_controller_and_json_property_in_both_modes(self):
        # contract 18.9 (the review of PR #35): the diff of a deleted file has no new lines, and the routes of a
        # deleted controller did not reach risk-contract; @JsonProperty was found in the diff only (A15)
        self.repo.java("StampController", """
            @org.springframework.web.bind.annotation.RestController
            class StampController {
                @org.springframework.web.bind.annotation.GetMapping("/stamps")
                String list() {
                    return "[]";
                }

                @org.springframework.web.bind.annotation.PostMapping("/stamps")
                String add(String body) {
                    return body;
                }

                String helper() {
                    return "";
                }
            }
            """, pkg="com.example.app.web")
        self.base = self.repo.commit("a controller")
        os.remove(os.path.join(self.repo.dir, "src/main/java/com/example/app/web/StampController.java"))
        self.repo.java("Dto", """
            record Dto(@com.fasterxml.jackson.annotation.JsonProperty("customer_id") String customerId) {
            }
            """)
        controller = "src/main/java/com/example/app/web/StampController.java"
        # the path and the line of the base: the annotation of each mapped method, not the helper
        self.assertEqual([(t["path"], t["line"], t["trigger"]) for t in self.change("risk-contract")],
                         [("src/main/java/com/example/app/Dto.java", 3, "@JsonProperty"),
                          (controller, 5, "маршрут удалён: StampController#list"),
                          (controller, 10, "маршрут удалён: StampController#add")])
        r, data = self.repo.map("--all")
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertEqual([(t["path"], t["line"], t["trigger"]) for t in triggers(data, "risk-contract")],
                         [("src/main/java/com/example/app/Dto.java", 3, "@JsonProperty")])

    def test_deleted_controller_reads_composed_annotations_from_base(self):
        # 5.1.0 review #4861377099: deleting a controller together with its composed @RestController / @GetMapping
        # annotations (or stripping @RestController from a kept annotation) must still emit risk-contract from base
        self.repo.java("Api", """
            @org.springframework.web.bind.annotation.RestController
            public @interface Api {
            }
            """, pkg="com.example.platform")
        self.repo.java("ApiGet", """
            @org.springframework.web.bind.annotation.GetMapping
            public @interface ApiGet {
                String[] value() default {};
            }
            """, pkg="com.example.platform")
        self.repo.java("OldController", """
            import com.example.platform.Api;
            import com.example.platform.ApiGet;

            @Api
            class OldController {
                @ApiGet("/x")
                String show() {
                    return "x";
                }
            }
            """, pkg="com.example.app.oldweb")
        self.repo.java("KeepApi", """
            @org.springframework.web.bind.annotation.RestController
            public @interface KeepApi {
            }
            """, pkg="com.example.platform")
        self.repo.java("RemovedController", """
            import com.example.platform.KeepApi;
            import org.springframework.web.bind.annotation.GetMapping;

            @KeepApi
            class RemovedController {
                @GetMapping("/y")
                String y() {
                    return "y";
                }
            }
            """, pkg="com.example.app.keepweb")
        self.repo.java("KeptDto", """
            public record KeptDto(String name) {
            }
            """, pkg="com.example.app.keepweb")
        self.base = self.repo.commit("composed controllers in base")

        for rel in ("src/main/java/com/example/platform/Api.java",
                    "src/main/java/com/example/platform/ApiGet.java",
                    "src/main/java/com/example/app/oldweb/OldController.java",
                    "src/main/java/com/example/app/keepweb/RemovedController.java"):
            os.remove(os.path.join(self.repo.dir, rel))
        self.repo.java("KeepApi", """
            public @interface KeepApi {
            }
            """, pkg="com.example.platform")
        self.repo.java("KeptDto", """
            public record KeptDto(String name, int code) {
            }
            """, pkg="com.example.app.keepweb")
        found = self.change("risk-contract")
        self.assertEqual([(os.path.basename(t["path"]), t["trigger"]) for t in found],
                         [("KeptDto.java", "record KeptDto был в базе"),
                          ("RemovedController.java", "маршрут удалён: RemovedController#y"),
                          ("OldController.java", "маршрут удалён: OldController#show")])

    def test_contract_detects_removed_routes_by_declaration_and_ignores_untracked_move(self):
        # 5.1.0 review #4863534467: disappearing controller class inside a multi-type file, stripped @RestController,
        # and stripped @GetMapping emit "маршрут удалён" without duplicate class triggers; moving an unchanged
        # controller into a new untracked file produces 0 triggers both before and after git add
        self.repo.java("ApiBundle", """
            import org.springframework.web.bind.annotation.GetMapping;
            import org.springframework.web.bind.annotation.RestController;

            class Helper {
                String ok() { return "ok"; }
            }

            @RestController
            class PriceController {
                @GetMapping("/price")
                String price() {
                    return "10";
                }
            }
            """, pkg="com.example.app.web")
        self.repo.java("KeepClassController", """
            import org.springframework.web.bind.annotation.GetMapping;
            import org.springframework.web.bind.annotation.RestController;

            @RestController
            class KeepClassController {
                @GetMapping("/keep-class")
                String list() {
                    return "[]";
                }
            }
            """, pkg="com.example.app.web")
        self.repo.java("KeepMethodController", """
            import org.springframework.web.bind.annotation.GetMapping;
            import org.springframework.web.bind.annotation.RestController;

            @RestController
            class KeepMethodController {
                @GetMapping("/keep-method")
                String gone() {
                    return "x";
                }

                @GetMapping("/still-here")
                String stay() {
                    return "y";
                }
            }
            """, pkg="com.example.app.web")
        self.repo.java("OldLocation", """
            import org.springframework.web.bind.annotation.GetMapping;
            import org.springframework.web.bind.annotation.RestController;

            @RestController
            class MovedController {
                @GetMapping("/moved")
                String ping() {
                    return "pong";
                }
            }
            """, pkg="com.example.app.web")
        self.base = self.repo.commit("routes base")

        # 1) move unchanged MovedController to a new untracked file first: 0 triggers before and after git add
        moved_src = kit.read(os.path.join(self.repo.dir, "src/main/java/com/example/app/web/OldLocation.java"))
        os.remove(os.path.join(self.repo.dir, "src/main/java/com/example/app/web/OldLocation.java"))
        self.repo.write("src/main/java/com/example/app/web/MovedController.java", moved_src)
        r_untracked, data_untracked = self.repo.map("--base", self.base)
        self.assertEqual((r_untracked.returncode, triggers(data_untracked, "risk-contract")), (0, []),
                         r_untracked.stdout)
        self.repo.git("add", "-A")
        r_staged, data_staged = self.repo.map("--base", self.base)
        self.assertEqual((r_staged.returncode, triggers(data_staged, "risk-contract")), (0, []), r_staged.stdout)
        self.assertEqual(self.change("risk-contract"), [])

        # 2) delete PriceController from ApiBundle (Helper stays), strip @RestController, strip @GetMapping
        self.repo.java("ApiBundle", """
            import org.springframework.web.bind.annotation.GetMapping;
            import org.springframework.web.bind.annotation.RestController;

            class Helper {
                String ok() { return "ok"; }
            }
            """, pkg="com.example.app.web")
        self.repo.java("KeepClassController", """
            import org.springframework.web.bind.annotation.GetMapping;
            import org.springframework.web.bind.annotation.RestController;

            class KeepClassController {
                @GetMapping("/keep-class")
                String list() {
                    return "[]";
                }
            }
            """, pkg="com.example.app.web")
        self.repo.java("KeepMethodController", """
            import org.springframework.web.bind.annotation.GetMapping;
            import org.springframework.web.bind.annotation.RestController;

            @RestController
            class KeepMethodController {
                String gone() {
                    return "x";
                }

                @GetMapping("/still-here")
                String stay() {
                    return "y";
                }
            }
            """, pkg="com.example.app.web")
        found = self.change("risk-contract")
        self.assertEqual([(os.path.basename(t["path"]), t["trigger"]) for t in found], [
            ("ApiBundle.java", "маршрут удалён: PriceController#price"),
            ("KeepClassController.java", "маршрут удалён: KeepClassController#list"),
            ("KeepMethodController.java", "маршрут удалён: KeepMethodController#gone"),
        ])

    def test_contract_preserves_overloaded_methods_and_in_place_signature_change(self):
        # 5.1.0 review #4863534474: editing two existing overloads keeps both triggers (marked overloaded), changing
        # one method's signature in place is a METHOD modification (not route deletion), and adding a new overload is new
        self.repo.java("OverloadController", """
            import org.springframework.web.bind.annotation.GetMapping;
            import org.springframework.web.bind.annotation.RestController;

            @RestController
            class OverloadController {
                @GetMapping("/show-s")
                String show(String id) {
                    return "s:" + id;
                }

                @GetMapping("/show-l")
                String show(long id) {
                    return "l:" + id;
                }

                @GetMapping("/get")
                String get(String id) {
                    return id;
                }
            }
            """, pkg="com.example.app.web")
        self.base = self.repo.commit("overloaded routes base")

        # add a brand-new overload show(int) while leaving existing methods untouched -> 0 risk-contract triggers
        self.repo.java("OverloadController", """
            import org.springframework.web.bind.annotation.GetMapping;
            import org.springframework.web.bind.annotation.RestController;

            @RestController
            class OverloadController {
                @GetMapping("/show-s")
                String show(String id) {
                    return "s:" + id;
                }

                @GetMapping("/show-l")
                String show(long id) {
                    return "l:" + id;
                }

                @GetMapping("/show-i")
                String show(int id) {
                    return "i:" + id;
                }

                @GetMapping("/get")
                String get(String id) {
                    return id;
                }
            }
            """, pkg="com.example.app.web")
        self.assertEqual(self.change("risk-contract"), [])

        # edit both show(String) and show(long) and change get(String) -> get(String, boolean) in place
        self.repo.java("OverloadController", """
            import org.springframework.web.bind.annotation.GetMapping;
            import org.springframework.web.bind.annotation.RestController;

            @RestController
            class OverloadController {
                @GetMapping("/show-s")
                String show(String id) {
                    return "s2:" + id;
                }

                @GetMapping("/show-l")
                String show(long id) {
                    return "l2:" + id;
                }

                @GetMapping("/show-i")
                String show(int id) {
                    return "i:" + id;
                }

                @GetMapping("/get")
                String get(String id, boolean full) {
                    return full ? id : "";
                }
            }
            """, pkg="com.example.app.web")
        found = self.change("risk-contract")
        self.assertEqual([(t["kind"], t.get("signature"), t.get("overloaded"), t["trigger"]) for t in found], [
            ("method", "show(String)", True, "метод OverloadController#show был в базе"),
            ("method", "show(long)", True, "метод OverloadController#show был в базе"),
            ("method", "get(String,boolean)", None, "метод OverloadController#get был в базе"),
        ])


class WhatTheMapLooksAt(Case):

    def test_a_path_with_a_blank_or_a_quote_in_the_diff(self):
        # contract 18.9 (A10 of the review of PR #35): git ends the +++ line of a path with a blank with a tab and
        # writes a path with a quote in quotes; at scope=changed the change of such a file was lost
        for folder in ("Release 1", 'q"x', "Миграции"):
            with self.subTest(folder=folder):
                path = f"src/main/resources/db/{folder}/v1.sql"
                self.repo.write(path, "CREATE TABLE a (id BIGINT);\n")
                self.base = self.repo.commit("base")
                self.repo.write(path, "CREATE TABLE a (id BIGINT);\nALTER TABLE a ADD COLUMN c VARCHAR(20);\n")
                self.assertEqual([(t["path"], t["line"], t["trigger"]) for t in self.change("risk-storage")],
                                 [(path, 2, "VARCHAR(20)")])
                r, data = self.repo.map("--all")
                self.assertIn((path, 2, "VARCHAR(20)"),
                              [(t["path"], t["line"], t["trigger"]) for t in triggers(data, "risk-storage")])

    def test_diff_prefixes_work_with_noprefix_and_mnemonic_prefix(self):
        # 5.1.0 review #4861377047: git config diff.noprefix=true and diff.mnemonicPrefix=true must not hide tracked
        # changes from scope=changed
        self.repo.java("Feed", "class Feed {\n    String q() {\n        return \"SELECT 1\";\n    }\n}\n")
        self.base = self.repo.commit("feed base")
        self.repo.java("Feed", """
            class Feed {
                String q() {
                    return "SELECT id FROM events ORDER BY created_at LIMIT 1";
                }
            }
            """)
        self.repo.commit("add order by")
        for noprefix, mnemonic in (("true", "false"), ("false", "true"), ("true", "true")):
            with self.subTest(noprefix=noprefix, mnemonic=mnemonic):
                self.repo.git("config", "diff.noprefix", noprefix)
                self.repo.git("config", "diff.mnemonicPrefix", mnemonic)
                r, data = self.repo.map("--base", self.base)
                self.assertEqual(r.returncode, 0, r.stdout)
                self.assertEqual([(t["line"], t["trigger"]) for t in triggers(data, "risk-order")],
                                 [(5, "LIMIT 1"), (5, "ORDER BY")], r.stdout)

    def test_inter_hunk_context_and_plus_plus_lines_do_not_corrupt_diff(self):
        # 5.1.0 review #4863534411: diff.interHunkContext > 0 must not pull unchanged lines between hunks into
        # scope=changed, and added lines starting with "++ " inside a hunk must not be mistaken for a file header
        self.repo.write("src/main/resources/schema.sql",
                        "-- comment one\n"
                        "CREATE TABLE items (code VARCHAR(20));\n"
                        "-- comment two\n")
        self.repo.java("Counter", "class Counter {\n    int n;\n    Object run() {\n        return null;\n    }\n}\n")
        self.base = self.repo.commit("interhunk base")
        self.repo.write("src/main/resources/schema.sql",
                        "-- comment one edited\n"
                        "CREATE TABLE items (code VARCHAR(20));\n"
                        "-- comment two edited\n")
        self.repo.git("config", "diff.interHunkContext", "5")
        r, data = self.repo.map("--base", self.base)
        self.assertEqual((r.returncode, data["triggers"]), (0, []), r.stdout)
        self.assertIn("risk_map: nothing to check", r.stdout)

        # a line starting with "++ n;" at column 0 produces "+++ n;" inside a unified diff hunk
        self.repo.write("src/main/java/com/example/app/Counter.java",
                        "package com.example.app;\n\nclass Counter {\n    int n;\n    Object run() {\n"
                        "++ n;\n"
                        "        return java.time.Instant.now();\n"
                        "    }\n}\n")
        r2, data2 = self.repo.map("--base", self.base)
        self.assertEqual(r2.returncode, 0, r2.stdout)
        self.assertEqual([(os.path.basename(t["path"]), t["line"], t["trigger"]) for t in triggers(data2, "risk-time")],
                         [("Counter.java", 7, "Instant.now(")], r2.stdout)

    def test_only_the_changed_lines_of_a_changed_file(self):
        self.repo.java("Clocks", """
            class Clocks {
                java.time.Instant now() {
                    return java.time.Instant.now();
                }
            }
            """)
        self.base = self.repo.commit("old trigger")
        self.repo.java("Clocks", """
            class Clocks {
                java.time.Instant now() {
                    return java.time.Instant.now();
                }

                java.time.LocalDate today() {
                    return java.time.LocalDate.now();
                }
            }
            """)
        self.assertEqual([(t["line"], t["trigger"]) for t in self.change("risk-time")], [(9, "LocalDate.now(")])

    def test_uncommitted_and_untracked_lines_count_like_the_gates_scope(self):
        self.repo.java("Clocks", "class Clocks {\n    Object a = java.time.Instant.now();\n}\n")
        self.repo.commit("tracked")
        self.repo.java("Clocks", "class Clocks {\n    Object a = java.time.Instant.now();\n    Object b = java.time.Clock.systemUTC();\n}\n")
        self.repo.java("Fresh", "class Fresh {\n    Object c = java.time.ZoneId.of(\"UTC\");\n}\n")
        r, data = self.repo.map("--base", self.base)
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertEqual([(os.path.basename(t["path"]), t["line"]) for t in triggers(data, "risk-time")],
                         [("Clocks.java", 4), ("Clocks.java", 5), ("Fresh.java", 4)])

    def test_comments_strings_imports_and_tests_are_not_code(self):
        self.repo.java("Quiet", """
            import java.time.Clock;

            class Quiet {
                // new BigDecimal(text) and Instant.now() in a comment
                String text = "Instant.now() and new BigDecimal(";
            }
            """)
        self.repo.write("src/test/java/com/example/app/QuietTest.java", "class QuietTest { Object c = java.time.Instant.now(); }\n")
        self.repo.commit()
        r, data = self.repo.map("--base", self.base)
        self.assertEqual((r.returncode, data["triggers"]), (0, []), r.stdout)
        self.assertIn("risk_map: nothing to check", r.stdout)

    def test_all_maps_every_line_and_the_table_lists_class_place_and_trigger(self):
        self.repo.java("Clocks", "class Clocks {\n    Object a = java.time.Instant.now();\n}\n")
        self.repo.commit()
        r, data = self.repo.map("--all")
        self.assertEqual((r.returncode, data["scope"], data["base"]), (0, "all", None), r.stdout)
        self.assertIn("| `risk-time` | `src/main/java/com/example/app/Clocks.java:4` | Instant.now( |", r.stdout)
        self.assertRegex(r.stdout, r"risk_map: 1 triggers in 1 classes \(all the code\): risk-time\n$")

    def test_the_order_is_deterministic(self):
        for name in ("Zeta", "Alpha", "Mid"):
            self.repo.java(name, f"class {name} {{\n    Object a = java.time.Instant.now();\n"
                                 f"    Object b = new java.math.BigDecimal(System.getProperty(\"n\"));\n}}\n")
        self.repo.commit()
        first = self.repo.map("--base", self.base)
        second = self.repo.map("--base", self.base)
        self.assertEqual(first[0].stdout, second[0].stdout)
        keys = [(CLASSES.index(t["class"]), t["path"], t["line"], t["trigger"]) for t in first[1]["triggers"]]
        self.assertEqual(keys, sorted(keys))
        self.assertEqual([t["class"] for t in first[1]["triggers"]][:3], ["risk-input-cost"] * 3)

    def test_a_module_of_a_monorepo(self):
        core = Repo(os.path.join(self.tmp.name, "mono"), module="core")
        core.write("src/main/java/a/A.java", "package a;\nclass A {\n    Object t = java.time.Instant.now();\n}\n")
        os.makedirs(os.path.join(core.root, "other", "src", "main", "java"))
        kit.write(os.path.join(core.root, "other", "src", "main", "java", "B.java"), "class B { Object t = java.time.Instant.now(); }\n")
        core.commit()
        r, data = core.map("--all", "--module", "core", cwd=core.root)
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertEqual([(t["path"], t["line"]) for t in data["triggers"]], [("src/main/java/a/A.java", 3)])
        self.assertTrue(os.path.isfile(os.path.join(core.root, "core", "build", "gauntlet", "risk-map.json")))

    def test_module_option_is_normalized_and_rejects_outside_paths(self):
        # 5.1.0 review #4861377003: --module ./core must normalize to core before reading files and writing debt
        mono_tmp = tempfile.TemporaryDirectory()
        self.addCleanup(mono_tmp.cleanup)
        core = Repo(mono_tmp.name, module="core")
        kit.write(os.path.join(core.root, "gauntlet", "config", "gauntlet.properties"), "module=core\n")
        core.write("src/main/resources/schema.sql", "CREATE TABLE items (code VARCHAR(16));\n")
        core.commit("schema")
        head = core.git("rev-parse", "HEAD")
        report = os.path.join(core.dir, "build", "gauntlet", "risk", "risk-census.md")
        debt = os.path.join(core.dir, "build", "gauntlet", "risk", "risk-debt.txt")
        for form in ("core", "./core", "core/", "core/.", "./core/"):
            with self.subTest(module=form):
                r, _ = core.map("--all", "--census", "--module", form, "--report", report, cwd=core.root)
                self.assertEqual(r.returncode, 1, r.stdout)
                self.assertIn("risk-storage src/main/resources/schema.sql:1 VARCHAR(16)", r.stdout)
                self.assertTrue(kit.read(debt).startswith(f"# riskCensus scope=all head={head} module=core\n"),
                                kit.read(debt))
                r_map, data = core.map("--all", "--module", form, cwd=core.root)
                self.assertEqual(r_map.returncode, 0, r_map.stdout)
                self.assertEqual(data["module"], "core")
                self.assertEqual([(t["path"], t["line"]) for t in triggers(data, "risk-storage")],
                                 [("src/main/resources/schema.sql", 1)])
        for bad in ("core/../..", "..", "../core", "/core", "\\core", "/", "C:\\core"):
            with self.subTest(bad=bad):
                r, _ = core.map("--all", "--module", bad, cwd=core.root)
                self.assertEqual(r.returncode, 2, r.stdout)
                self.assertIn("a directory inside the repository", r.stdout)

    def test_module_option_resolves_symlinks_and_rejects_external_targets(self):
        # 5.1.0 review #4863534380: symlinked --module outside repo is refused (no writes); internal symlink aligns
        # with the canonical Git module path while <module>/build -> /outside stays refused
        mono_tmp = tempfile.TemporaryDirectory()
        self.addCleanup(mono_tmp.cleanup)
        outside = tempfile.TemporaryDirectory()
        self.addCleanup(outside.cleanup)
        core = Repo(mono_tmp.name, module="packages/core")
        kit.write(os.path.join(core.root, "gauntlet", "config", "gauntlet.properties"), "module=packages/core\n")
        core.write("src/main/resources/schema.sql", "CREATE TABLE items (code VARCHAR(16));\n")
        core.commit("nested core module")

        os.symlink(outside.name, os.path.join(core.root, "ext"))
        r_ext, _ = core.map("--all", "--module", "ext", cwd=core.root)
        self.assertEqual(r_ext.returncode, 2, r_ext.stdout)
        self.assertIn("a directory inside the repository", r_ext.stdout)
        self.assertEqual(os.listdir(outside.name), [])

        os.symlink("packages/core", os.path.join(core.root, "alias"))
        r_real, data_real = core.map("--all", "--module", "packages/core", cwd=core.root)
        r_alias, data_alias = core.map("--all", "--module", "alias", cwd=core.root)
        self.assertEqual(r_real.returncode, 0, r_real.stdout)
        self.assertEqual(r_alias.returncode, 0, r_alias.stdout)
        self.assertEqual(data_alias["module"], "packages/core")
        self.assertEqual([(t["path"], t["line"]) for t in triggers(data_alias, "risk-storage")],
                         [(t["path"], t["line"]) for t in triggers(data_real, "risk-storage")])

        # symlinked build/ inside the canonical module must still be refused by writes_under_build
        out_link = tempfile.TemporaryDirectory()
        self.addCleanup(out_link.cleanup)
        mod_build = os.path.join(core.dir, "build")
        if os.path.exists(mod_build):
            shutil.rmtree(mod_build)
        os.symlink(out_link.name, mod_build)
        r_build, _ = core.map("--all", "--module", "packages/core",
                              "--out", "packages/core/build/gauntlet/risk-map.json", cwd=core.root)
        self.assertEqual(r_build.returncode, 2, r_build.stdout)
        self.assertIn("outside packages/core/build/ of the build", r_build.stdout)
        self.assertEqual(os.listdir(out_link.name), [])


    def test_the_root_of_a_monorepo_maps_no_build_in_any_mode(self):
        # contract 18.6 and 19.5 (A20 of the review of PR #35): from the root of a monorepo the map without --module
        # was empty - "nothing to check" - while the module had a trigger; now every mode exits 2 there, in gauntlet/
        # and in a directory inside a module, and names the command of each build of module=
        mono = Repo(os.path.join(self.tmp.name, "mono"))
        kit.write(os.path.join(mono.root, "gauntlet", "config", "gauntlet.properties"), "module=core, ./api/\n")
        mono.write("core/src/main/resources/schema.sql", "CREATE TABLE a (id BIGINT);\n")
        mono.write("api/src/main/java/a/A.java", "package a;\n\nclass A {\n}\n")
        base = mono.commit("base")
        mono.write("core/src/main/resources/schema.sql", "CREATE TABLE a (id BIGINT);\nALTER TABLE a ADD COLUMN c VARCHAR(20);\n")
        mono.commit("column")
        for where in ("", "gauntlet", "core/src"):
            for args in (("--base", base), ("--all",), ("--metric", "--first", base), ("--baseline",)):
                with self.subTest(where=where, mode=args[0]):
                    r, _ = mono.map(*args, cwd=os.path.join(mono.root, where))
                    self.assertEqual(r.returncode, 2, r.stdout)
                    self.assertIn("risk_map: module=core,api in gauntlet/config/gauntlet.properties: the map of a "
                                  "monorepo is the map of one build", r.stdout)
                    self.assertIn("\n".join(f"  python3 gauntlet/tools/risk_map.py {' '.join(args)} --module {b}"
                                            for b in ("core", "api")), r.stdout)
        out = os.path.join(mono.root, "core", "build", "gauntlet", "risk-map.json")
        self.assertFalse(os.path.exists(out))
        for cwd, args in ((mono.root, ("--module", "core")), (os.path.join(mono.root, "core"), ())):
            r, _ = mono.map("--base", base, *args, cwd=cwd)
            self.assertEqual(r.returncode, 0, r.stdout)
            data = json.loads(kit.read(out))
            self.assertEqual([(t["path"], t["line"], t["trigger"]) for t in triggers(data, "risk-storage")],
                             [("src/main/resources/schema.sql", 2, "VARCHAR(20)")], r.stdout)

    def test_the_suggested_monorepo_command_places_written_paths_under_the_module_build(self):
        # contract 20.3: without --module, repeating --out build/m.json with --module core failed rule 17.1
        # ("outside core/build/"); the suggested commands put --out, --report and --declarations under <module>/build/
        mono_tmp = tempfile.TemporaryDirectory()
        self.addCleanup(mono_tmp.cleanup)
        mono = Repo(os.path.join(mono_tmp.name, "mono-hint"))
        kit.write(os.path.join(mono.root, "gauntlet", "config", "gauntlet.properties"), "module=core, api\n")
        mono.write("core/src/main/resources/schema.sql", "CREATE TABLE a (id BIGINT, note VARCHAR(20));\n")
        mono.write("api/src/main/java/a/A.java", "package a;\nclass A {}\n")
        mono.commit("monorepo")

        def suggested_args(output, module=None):
            suffix = f" --module {module}" if module else ""
            lines = [line.strip() for line in output.splitlines()
                     if line.startswith("  python3 gauntlet/tools/risk_map.py ") and line.endswith(suffix)]
            self.assertEqual(len(lines), 1, output)
            tokens = shlex.split(lines[0])
            self.assertEqual(tokens[:2], ["python3", "gauntlet/tools/risk_map.py"])
            return tokens[2:]

        r, _ = mono.map("--all", "--out", "build/m.json", "--report", "build/r.md", "--declarations", "build/d.txt",
                        cwd=mono.root)
        self.assertEqual(r.returncode, 2, r.stdout)
        self.assertIn("  python3 gauntlet/tools/risk_map.py --all --out core/build/m.json --report core/build/r.md "
                      "--declarations core/build/d.txt --module core", r.stdout)
        self.assertIn("  python3 gauntlet/tools/risk_map.py --all --out api/build/m.json --report api/build/r.md "
                      "--declarations api/build/d.txt --module api", r.stdout)
        ran, _ = mono.map(*suggested_args(r.stdout, "core"), cwd=mono.root)
        self.assertEqual(ran.returncode, 0, ran.stdout)
        self.assertTrue(os.path.isfile(os.path.join(mono.root, "core/build/m.json")))
        self.assertTrue(os.path.isfile(os.path.join(mono.root, "core/build/d.txt")))

        # --opt=value form with --census (writes all three outputs)
        r, _ = mono.map("--census", "--all", "--out=build/c.json", "--report=build/c.md", "--declarations=build/c.txt",
                        cwd=mono.root)
        self.assertEqual(r.returncode, 2, r.stdout)
        self.assertIn("  python3 gauntlet/tools/risk_map.py --census --all --out=api/build/c.json "
                      "--report=api/build/c.md --declarations=api/build/c.txt --module api", r.stdout)
        ran, _ = mono.map(*suggested_args(r.stdout, "api"), cwd=mono.root)
        self.assertEqual(ran.returncode, 0, ran.stdout)
        for rel in ("api/build/c.json", "api/build/c.md", "api/build/c.txt"):
            self.assertTrue(os.path.isfile(os.path.join(mono.root, rel)), rel)

        # paths with spaces, relative ../build/ from a subdir, and a path outside build/ all rewrite into <module>/build/
        for cwd, args, expected in (
            (mono.root, ("--all", "--out", "build/sub dir/m.json"), "core/build/sub dir/m.json"),
            (os.path.join(mono.root, "core", "src"), ("--all", "--out", "../build/sub/m.json"), "core/build/sub/m.json"),
            (mono.root, ("--all", "--out", "outside.json"), "core/build/outside.json"),
            (mono.root, ("--all", "--out", "api/build/m.json"), "core/build/m.json"),
        ):
            with self.subTest(cwd=cwd, args=args):
                r, _ = mono.map(*args, cwd=cwd)
                self.assertEqual(r.returncode, 2, r.stdout)
                ran, _ = mono.map(*suggested_args(r.stdout, "core"), cwd=mono.root)
                self.assertEqual(ran.returncode, 0, ran.stdout)
                self.assertTrue(os.path.isfile(os.path.join(mono.root, expected)), expected)

        # a single build run from gauntlet/ with ../build/m.json suggests build/m.json and executes from root
        self.repo.java("Stamp", "class Stamp {\n    Object now = java.time.Instant.now();\n}\n")
        kit.write(os.path.join(self.repo.root, "gauntlet", "config", "gauntlet.properties"), "baseRef=main\n")
        self.repo.commit()
        r, _ = self.repo.map("--all", "--out", "../build/single.json", cwd=os.path.join(self.repo.root, "gauntlet"))
        self.assertEqual(r.returncode, 2, r.stdout)
        self.assertIn("  python3 gauntlet/tools/risk_map.py --all --out build/single.json", r.stdout)
        ran, _ = self.repo.map(*suggested_args(r.stdout), cwd=self.repo.root)
        self.assertEqual(ran.returncode, 0, ran.stdout)
        self.assertTrue(os.path.isfile(os.path.join(self.repo.root, "build/single.json")))

    def test_a_single_build_maps_from_the_repository_root(self):
        # contract 19.5: without --module the build is the directory the map runs in only at the root of a single
        # build; gauntlet/ or src/ would map a build that is not there
        self.repo.java("Stamp", "class Stamp {\n    Object now = java.time.Instant.now();\n}\n")
        kit.write(os.path.join(self.repo.root, "gauntlet", "config", "gauntlet.properties"), "baseRef=main\n")
        self.repo.commit()
        for where in ("gauntlet", "src"):
            with self.subTest(where):
                r, _ = self.repo.map("--all", cwd=os.path.join(self.repo.root, where))
                self.assertEqual(r.returncode, 2, r.stdout)
                self.assertIn("risk_map: the build is the repository root (module= of gauntlet/config/gauntlet.properties "
                              "is empty): run from it\n  python3 gauntlet/tools/risk_map.py --all", r.stdout)
        r, data = self.repo.map("--all")
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertEqual([(t["path"], t["line"]) for t in triggers(data, "risk-time")],
                         [("src/main/java/com/example/app/Stamp.java", 4)])

    def test_the_project_s_own_trigger_and_a_wrong_one(self):
        kit.write(os.path.join(self.repo.root, "gauntlet", "config", "risks.properties"),
                  "risk.risk-order.trigger=\\\\bnewestFirst\\\\(\n")
        self.repo.java("Feed", "class Feed {\n    Object top(Feed f) {\n        // not f.newestFirst() here\n"
                               "        return f.newestFirst();\n    }\n}\n")
        self.repo.commit()
        r, data = self.repo.map("--base", self.base)
        self.assertEqual([(t["line"], t["trigger"]) for t in triggers(data, "risk-order")],
                         [(6, "risks.properties: \\bnewestFirst\\(")], r.stdout)
        kit.write(os.path.join(self.repo.root, "gauntlet", "config", "risks.properties"), "risk.risk-nope.trigger=x\n")
        r, _ = self.repo.map("--base", self.base)
        self.assertEqual(r.returncode, 2)
        self.assertIn("risk.risk-nope.trigger: no such class", r.stdout)

    def test_a_module_adds_its_own_triggers_to_the_project_s(self):
        core = Repo(os.path.join(self.tmp.name, "mono"), module="core")
        kit.write(os.path.join(core.root, "gauntlet", "config", "risks.properties"), "risk.risk-order.trigger=newestFirst\n")
        kit.write(os.path.join(core.root, "gauntlet", "config", "core", "risks.properties"), "risk.risk-state.trigger=archive\n")
        core.write("src/main/java/a/A.java", "package a;\nclass A {\n    void a(A x) {\n        x.newestFirst().archive();\n"
                                             "    }\n}\n")
        core.commit()
        r, data = core.map("--all", "--module", "core", cwd=core.root)
        self.assertEqual([(t["class"], t["line"]) for t in data["triggers"]], [("risk-order", 4), ("risk-state", 4)],
                         r.stdout)

    def test_an_unknown_base_is_a_usage_error(self):
        r, _ = self.repo.map("--base", "no-such-ref")
        self.assertEqual(r.returncode, 2)
        self.assertIn("base no-such-ref: no such commit", r.stdout)


class ProbeScope(Case):
    """--declarations: what riskProbes probes at scope=changed (contract 14.2): a controller method or a request body
    type whose declaration lines the diff touched, never a sibling in the same file."""

    def write_api(self, order_note="", refund_note=""):
        self.repo.java("ApiViews", f"""
            final class ApiViews {{
                record CreateOrder(String sku{order_note}) {{
                }}

                record CreateRefund(String orderId{refund_note}) {{
                }}
            }}
            """, pkg="com.example.app.web")
        self.repo.java("Api", """
            @org.springframework.web.bind.annotation.RestController
            class Api {
                @org.springframework.web.bind.annotation.PostMapping("/orders")
                String create(@org.springframework.web.bind.annotation.RequestBody ApiViews.CreateOrder body) {
                    return "ok";
                }

                @org.springframework.web.bind.annotation.PostMapping("/refunds")
                String refund(@org.springframework.web.bind.annotation.RequestBody ApiViews.CreateRefund body) {
                    return "ok";
                }

                String helper() {
                    return "x";
                }
            }
            """, pkg="com.example.app.web")

    def scope(self):
        self.repo.commit()
        out = os.path.join(self.repo.dir, "build", "gauntlet", "risk", "declarations.txt")
        r, _ = self.repo.map("--base", self.base, "--declarations", out)
        self.assertEqual(r.returncode, 0, r.stdout)
        return kit.read(out).splitlines()

    def test_a_changed_request_type_and_nothing_of_its_sibling(self):
        self.write_api()
        self.base = self.repo.commit("api")
        self.write_api(refund_note=", String note")
        self.assertEqual(self.scope(), ["type com.example.app.web.ApiViews$CreateRefund"])

    def test_a_new_controller_brings_every_handler_method_and_body_type(self):
        self.write_api()
        self.assertEqual(self.scope(), ["method com.example.app.web.Api#create", "method com.example.app.web.Api#refund",
                                        "type com.example.app.web.ApiViews$CreateOrder",
                                        "type com.example.app.web.ApiViews$CreateRefund"])

    def write_offers(self, offers_body, create_body):
        """@WebApi carries @RestController, @PartnerApi carries @WebApi and the path, @JsonPost carries @RequestMapping -
        all of the build, in another package than the controller, which carries @PartnerApi alone."""
        self.repo.java("WebApi", """
            @java.lang.annotation.Retention(java.lang.annotation.RetentionPolicy.RUNTIME)
            @org.springframework.web.bind.annotation.RestController
            public @interface WebApi {
            }
            """, pkg="com.example.platform")
        self.repo.java("PartnerApi", """
            import java.lang.annotation.Retention;
            import java.lang.annotation.RetentionPolicy;
            import org.springframework.web.bind.annotation.RequestMapping;

            @Retention(RetentionPolicy.RUNTIME)
            @WebApi
            @RequestMapping("/partner/v1")
            public @interface PartnerApi {
            }
            """, pkg="com.example.platform")
        self.repo.java("JsonPost", """
            import java.lang.annotation.Retention;
            import java.lang.annotation.RetentionPolicy;
            import org.springframework.core.annotation.AliasFor;
            import org.springframework.web.bind.annotation.RequestMapping;
            import org.springframework.web.bind.annotation.RequestMethod;

            @Retention(RetentionPolicy.RUNTIME)
            @RequestMapping(method = RequestMethod.POST, consumes = "application/json")
            public @interface JsonPost {
                @AliasFor(annotation = RequestMapping.class, attribute = "path")
                String[] value() default {};
            }
            """, pkg="com.example.platform")
        self.repo.java("OfferController", f"""
            import com.example.platform.JsonPost;
            import com.example.platform.PartnerApi;
            import org.springframework.web.bind.annotation.GetMapping;

            @PartnerApi
            class OfferController {{
                @GetMapping("/offers")
                String offers() {{
                    {offers_body}
                }}

                @JsonPost("/offers")
                String create(String body) {{
                    {create_body}
                }}
            }}
            """, pkg="com.example.app.offers")

    def test_a_controller_of_an_annotation_of_the_build_and_a_composed_mapping(self):
        # contract 19.4: the controller carries no @RestController of its own, only @PartnerApi of another package;
        # its changed methods - one with the composed @JsonPost - are in the probe scope, and risk-contract sees the
        # change of the methods that were in the base
        self.write_offers('return "[]";', "return body;")
        self.base = self.repo.commit("offers")
        self.write_offers('return "[ ]";', "return body.trim();")
        self.assertEqual(self.scope(), ["method com.example.app.offers.OfferController#create",
                                        "method com.example.app.offers.OfferController#offers"])
        r, data = self.repo.map("--base", self.base)
        self.assertEqual([(os.path.basename(t["path"]), t["line"], t["trigger"]) for t in triggers(data, "risk-contract")],
                         [("OfferController.java", 11, "метод OfferController#offers был в базе"),
                          ("OfferController.java", 16, "метод OfferController#create был в базе")], r.stdout)

    def test_all_probes_everything(self):
        self.write_api()
        self.repo.commit()
        out = os.path.join(self.repo.dir, "build", "gauntlet", "risk", "declarations.txt")
        r, _ = self.repo.map("--all", "--declarations", out)
        self.assertEqual((r.returncode, kit.read(out)), (0, "all\n"))


class WritesUnderBuildOnly(Case):
    """Contract 17.1: --out, --report and --declarations write under build/ of the build only, the path as the system
    resolves it, links included - not into the owner's list, the kit's settings or an agent's configuration. Any other
    path exits 2 and the project stays as it was: nothing is written, the map of the build included."""

    def setUp(self):
        super().setUp()
        self.repo.write("gauntlet/config/risk-baseline.txt", "# the owner's list\n")
        self.repo.write(".claude/settings.json", "{}\n")
        self.repo.write("core/README.md", "a module\n")
        self.repo.java("Stamps", "public class Stamps { java.time.Instant now() { return java.time.Instant.now(); } }")
        self.repo.commit()
        os.makedirs(os.path.join(self.repo.dir, "build"))
        os.symlink(os.path.join("..", ".claude"), os.path.join(self.repo.dir, "build", "agent"))

    def project(self):
        """Every file and link of the project, .git aside: what a refused run must leave as it was."""
        found = {}
        for top, dirs, names in os.walk(self.repo.dir):
            dirs[:] = [d for d in dirs if d != ".git"]
            for name in names + [d for d in dirs if os.path.islink(os.path.join(top, d))]:
                path = os.path.join(top, name)
                if os.path.islink(path):
                    found[path] = "-> " + os.readlink(path)
                else:
                    with open(path, "rb") as f:
                        found[path] = f.read()
        return found

    def test_a_path_outside_build_of_the_build_is_refused_and_nothing_is_written(self):
        real = os.path.join(os.path.realpath(self.repo.dir), ".claude", "settings.json")
        for args, refusal in (
                (["--all", "--out", "gauntlet/config/risk-baseline.txt"],
                 "--out gauntlet/config/risk-baseline.txt: outside build/ of the build"),
                (["--census", "--all", "--report", ".claude/settings.json"],
                 "--report .claude/settings.json: outside build/ of the build"),
                (["--base", self.base, "--declarations", "build/agent/settings.json"],
                 f"--declarations build/agent/settings.json, which leads to {real}: outside build/ of the build"),
                (["--module", "core", "--all", "--out", "build/gauntlet/risk-map.json"],
                 "--out build/gauntlet/risk-map.json: outside core/build/ of the build")):
            with self.subTest(args=args):
                before = self.project()
                r, _ = self.repo.map(*args)
                self.assertEqual(r.returncode, 2, r.stdout)
                self.assertIn(f"risk_map: {refusal} - the script writes under build/ only (gauntlet/risks.md, "
                              "\"Ограничения\")", r.stdout)
                self.assertEqual(self.project(), before)

    def test_a_build_directory_that_is_a_link_out_of_the_project_is_refused(self):
        # build/ is meant literally: the real path of the option is checked, not the link of build itself
        elsewhere = tempfile.TemporaryDirectory()
        self.addCleanup(elsewhere.cleanup)
        build = os.path.join(self.repo.dir, "build")
        os.remove(os.path.join(build, "agent"))
        os.rmdir(build)
        os.symlink(elsewhere.name, build)
        r, _ = self.repo.map("--all", "--out", "build/gauntlet/risk-map.json")
        self.assertEqual(r.returncode, 2, r.stdout)
        real = os.path.join(os.path.realpath(elsewhere.name), "gauntlet", "risk-map.json")
        self.assertIn(f"risk_map: --out build/gauntlet/risk-map.json, which leads to {real}: outside build/ of the "
                      "build", r.stdout)
        self.assertEqual(os.listdir(elsewhere.name), [])

    def test_a_path_under_build_of_the_build_is_written(self):
        report = os.path.join("build", "gauntlet", "risk", "risk-census.md")
        r, _ = self.repo.map("--census", "--all", "--report", report)
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertIn("Триггеров классов переписи нет", kit.read(os.path.join(self.repo.dir, report)))


class Speed(Case):

    def test_a_bench_sized_build_maps_in_under_5_seconds(self):
        # gauntlet-bench has 23 main classes; twice that, all of it changed
        for i in range(48):
            self.repo.java(f"Service{i}", SERVICE % "\n".join(f"""
                @org.springframework.transaction.annotation.Transactional
                public java.util.List<Order> step{k}(String id) {{
                    Order order = orders.findById(id).orElseThrow();
                    orders.save(order.at(java.time.Instant.now()));
                    payments.save(new Payment(new java.math.BigDecimal(id).setScale(2)));
                    return orders.findAll().stream().sorted(java.util.Comparator.comparing(Order::at)).toList();
                }}""" for k in range(8)))
        self.repo.commit()
        started = time.monotonic()
        r, data = self.repo.map("--base", self.base)
        elapsed = time.monotonic() - started
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertGreater(len(data["triggers"]), 48 * 8)
        self.assertLess(elapsed, 5.0)


class TheCatalogueAndTheMapAgree(unittest.TestCase):

    def test_the_identifiers_of_risks_md_are_the_classes_of_the_map(self):
        text = kit.read(os.path.join(kit.kit(), "gauntlet", "risks.md"))
        source = kit.read(risk_map_path())
        constants = re.search(r"^CLASSES = \((.*?)\)$", source, re.S | re.M).group(1)
        self.assertEqual(tuple(re.findall(r'"(risk-[a-z-]+)"', constants)),
                         tuple(re.findall(r"(?m)^## (risk-[a-z-]+) — ", text)))


if __name__ == "__main__":
    unittest.main()
