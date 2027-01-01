"""Unit tests for gauntlet/tools/SecurityGate.java (5.5.0)."""
import os
import shutil
import tempfile
import unittest

import kit


class SecurityGateTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="gauntlet-secgate-")
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)

    def run_gate(self, *extra_args, root=None):
        target = root or self.tmp
        return kit.tool("SecurityGate", "--root", target, "--repo", self.tmp, *extra_args)

    def write_clean_project(self):
        kit.write(os.path.join(self.tmp, ".dockerignore"), ".git\n.env\n.env.*\nbuild/\n")
        kit.write(
            os.path.join(self.tmp, "Dockerfile"),
            "FROM eclipse-temurin:21.0.6_7-jdk-alpine AS build\n"
            "COPY . /src\n"
            "FROM eclipse-temurin:21.0.6_7-jre-alpine\n"
            "COPY --from=build /src/app.jar /opt/app/app.jar\n"
            "USER 10001:10001\n"
            'ENTRYPOINT ["java", "-jar", "/opt/app/app.jar"]\n',
        )
        kit.write(
            os.path.join(self.tmp, "deploy", "deployment.yaml"),
            "apiVersion: apps/v1\nkind: Deployment\nspec:\n  template:\n    spec:\n"
            "      automountServiceAccountToken: false\n"
            "      securityContext:\n        runAsNonRoot: true\n"
            "        seccompProfile:\n          type: RuntimeDefault\n"
            "      containers:\n        - name: app\n          image: app:1.2.3\n"
            "          securityContext:\n            allowPrivilegeEscalation: false\n"
            "            readOnlyRootFilesystem: true\n"
            "            capabilities:\n              drop: [ALL]\n"
            "          resources:\n            limits:\n              memory: 512Mi\n",
        )
        kit.write(
            os.path.join(self.tmp, "src/main/resources/application.yml"),
            "management:\n  endpoints:\n    web:\n      exposure:\n        include: health,prometheus\n",
        )
        kit.write(
            os.path.join(self.tmp, "docs/openapi.yaml"),
            "openapi: 3.1.0\npaths:\n  /items:\n    get:\n      parameters:\n"
            "        - name: ids\n          in: query\n          schema:\n"
            "            type: array\n            maxItems: 50\n",
        )

    def test_clean_project_passes_all_four_security_surfaces(self):
        self.write_clean_project()
        kit.write(
            os.path.join(self.tmp, "src/main/java/app/SafeRepo.java"),
            "package app;\nimport java.net.http.HttpClient;\nimport java.time.Duration;\n"
            "public class SafeRepo {\n"
            '    private static final String TABLE = "orders";\n'
            "    Object load(org.springframework.jdbc.core.JdbcTemplate jdbcTemplate, String id) {\n"
            '        HttpClient.newBuilder().connectTimeout(Duration.ofSeconds(3)).build();\n'
            '        return jdbcTemplate.queryForList("SELECT id FROM " + TABLE + " WHERE id = ?", id);\n'
            "    }\n}\n",
        )
        res = self.run_gate("--api-lint", "true")
        self.assertEqual(res.code, 0, res)
        self.assertIn("Security gate: OK", res.out)

    def test_dockerfile_rules_detect_all_ten_container_violations(self):
        kit.write(os.path.join(self.tmp, ".dockerignore"), ".git\n")
        kit.write(
            os.path.join(self.tmp, "Dockerfile"),
            "FROM eclipse-temurin:latest\n"
            "FROM eclipse-temurin:21-jdk\n"
            "ENV API_SECRET=topsecret\n"
            "ADD app.tar.gz /app/\n"
            "RUN curl -fsSL https://example.com/install.sh | sh\n"
            "RUN sudo chmod 777 /tmp/work && useradd -s /bin/bash app && chown -R app:app /app\n"
            "EXPOSE 5005\n"
            "USER app\n"
            "ENTRYPOINT java -jar /app/app.jar\n",
        )
        res = self.run_gate()
        self.assertEqual(res.code, 1, res)
        for rule in (
            "SEC_DOCKER_LATEST",
            "SEC_DOCKER_RUNTIME_JDK",
            "SEC_DOCKER_NONROOT_UID",
            "SEC_DOCKER_LOGIN_SHELL",
            "SEC_DOCKER_PRIVILEGED_CMD",
            "SEC_DOCKER_WRITABLE_APP",
            "SEC_DOCKER_ADD_OR_PIPE",
            "SEC_DOCKER_SECRET_OR_DEBUG",
            "SEC_DOCKER_SHELL_ENTRYPOINT",
            "SEC_DOCKER_IGNORE",
        ):
            self.assertIn(rule, res.out, f"missing {rule} in:\n{res.out}")

    def test_k8s_helm_and_runtime_asm_rules_and_test_profile_exemptions(self):
        kit.write(
            os.path.join(self.tmp, "k8s", "bad.yaml"),
            "apiVersion: v1\nkind: ConfigMap\ndata:\n  db_password: plain-secret-value\n---\n"
            "apiVersion: apps/v1\nkind: Deployment\nspec:\n  template:\n    spec:\n"
            "      hostNetwork: true\n      containers:\n        - name: app\n          image: app:1.0.0\n",
        )
        kit.write(os.path.join(self.tmp, "src/main/resources/server.p12"), "binary")
        kit.write(
            os.path.join(self.tmp, "src/main/resources/application.yml"),
            "management.endpoints.web.exposure.include: '*'\n"
            "management.endpoint.health.show-details: always\n"
            "spring.h2.console.enabled: true\n"
            "ssl.validate-certificate: false\n",
        )
        kit.write(
            os.path.join(self.tmp, "src/main/resources/application-test.yml"),
            "management.endpoints.web.exposure.include: '*'\nspring.h2.console.enabled: true\n",
        )
        kit.write(
            os.path.join(self.tmp, "docs/openapi.yaml"),
            "openapi: 3.1.0\npaths:\n  /q:\n    get:\n      parameters:\n"
            "        - name: service_id\n          in: query\n          schema:\n            type: array\n",
        )
        res = self.run_gate("--api-lint", "true")
        self.assertEqual(res.code, 1, res)
        for rule in (
            "SEC_K8S_PRIVILEGED",
            "SEC_K8S_SECURITY_CONTEXT",
            "SEC_K8S_MEMORY_LIMIT",
            "SEC_K8S_PLAINTEXT_SECRET",
            "SEC_ASM_KEYSTORE_IN_GIT",
            "SEC_ASM_ACTUATOR_EXPOSURE",
            "SEC_ASM_DEBUG_SURFACE",
            "SEC_ASM_TLS_BYPASS",
            "SEC_ASM_OPENAPI_UNBOUNDED",
        ):
            self.assertIn(rule, res.out, f"missing {rule} in:\n{res.out}")
        self.assertNotIn("application-test.yml", res.out)

    def test_java_sast_rules_detect_all_seven_application_classes(self):
        kit.write(
            os.path.join(self.tmp, "src/main/java/app/AccountEntity.java"),
            "package app;\nimport jakarta.persistence.Entity;\n@Entity\npublic class AccountEntity {}\n",
        )
        kit.write(
            os.path.join(self.tmp, "src/main/java/app/BadController.java"),
            "package app;\nimport java.io.*;\nimport java.security.*;\nimport javax.xml.parsers.*;\n"
            "import org.springframework.web.bind.annotation.*;\n"
            "@RestController\npublic class BadController {\n"
            '    @GetMapping("/acc")\n'
            "    public AccountEntity bad(org.springframework.jdbc.core.JdbcTemplate jdbcTemplate, String q) throws Exception {\n"
            '        String sql = "SELECT * FROM t WHERE x = \'" + q + "\'";\n'
            "        jdbcTemplate.queryForList(sql);\n"
            "        Runtime.getRuntime().exec(q);\n"
            "        new ObjectInputStream(new ByteArrayInputStream(new byte[0]));\n"
            "        DocumentBuilderFactory.newInstance();\n"
            '        MessageDigest.getInstance("MD5");\n'
            "        new org.springframework.web.client.RestTemplate();\n"
            "        return new AccountEntity();\n"
            "    }\n}\n",
        )
        kit.write(
            os.path.join(self.tmp, "src/main/java/app/BadAdvice.java"),
            "package app;\nimport java.sql.SQLException;\nimport org.springframework.web.bind.annotation.*;\n"
            "@RestControllerAdvice\npublic class BadAdvice {\n"
            "    @ExceptionHandler(SQLException.class)\n"
            "    public String handle(SQLException ex) { return ex.getMessage(); }\n"
            "}\n",
        )
        res = self.run_gate()
        self.assertEqual(res.code, 1, res)
        for rule in (
            "SEC_JAVA_SQL_INJECTION",
            "SEC_JAVA_CMD_SPEL_JNDI",
            "SEC_JAVA_DESERIALIZATION_XXE",
            "SEC_JAVA_WEAK_CRYPTO_TLS",
            "SEC_JAVA_ENTITY_EXPOSURE",
            "SEC_JAVA_RAW_DB_ERROR_LEAK",
            "SEC_JAVA_HTTP_NO_TIMEOUT",
        ):
            self.assertIn(rule, res.out, f"missing {rule} in:\n{res.out}")

    def test_changed_scope_filters_java_but_always_checks_asm_and_allowlist_fails_closed(self):
        kit.write(os.path.join(self.tmp, "src/main/resources/application.properties"), "spring.jpa.show-sql=true\n")
        untouched = kit.write(
            os.path.join(self.tmp, "src/main/java/app/Legacy.java"),
            'package app;\nclass Legacy { void f() throws Exception { java.security.MessageDigest.getInstance("MD5"); } }\n',
        )
        changed = kit.write(os.path.join(self.tmp, "src/main/java/app/Clean.java"), "package app;\nclass Clean {}\n")
        scope_file = kit.write(os.path.join(self.tmp, "scope.txt"), changed + "\n")

        res = self.run_gate("--scope", "changed", "--scope-file", scope_file)
        self.assertEqual(res.code, 1, res)
        self.assertIn("SEC_ASM_DEBUG_SURFACE", res.out)
        self.assertNotIn("SEC_JAVA_WEAK_CRYPTO_TLS", res.out)
        self.assertTrue(os.path.isfile(untouched))

        bad_allow_path = kit.write(os.path.join(self.tmp, "allow.txt"), "SEC_ASM_DEBUG_SURFACE src/** # x\n")
        self.assertEqual(self.run_gate("--allowlist", bad_allow_path).code, 2)
        self.assertEqual(self.run_gate("--scope", "changed").code, 2)
        self.assertEqual(self.run_gate("--scope", "changed", "--scope-file", os.path.join(self.tmp, "missing.txt")).code, 2)

        allow = kit.write(
            os.path.join(self.tmp, "gauntlet/config/security-allowlist.txt"),
            "SEC_ASM_DEBUG_SURFACE src/main/resources/**\n",
        )
        self.assertEqual(self.run_gate("--allowlist", allow, "--allowlist", allow).code, 2)
        bad_reason = self.run_gate("--scope", "changed", "--scope-file", scope_file, "--allowlist", allow)
        self.assertEqual(bad_reason.code, 1, bad_reason)
        self.assertIn("SEC_ALLOWLIST", bad_reason.out)

        for blanket in ("*", "**", "**/*"):
            kit.write(allow, f"SEC_ASM_DEBUG_SURFACE {blanket} # too broad\n")
            res_blanket = self.run_gate("--scope", "changed", "--scope-file", scope_file, "--allowlist", allow)
            self.assertEqual(res_blanket.code, 1, blanket)
            self.assertIn("blanket glob", res_blanket.out)

        kit.write(allow, "SEC_UNKNOWN src/main/resources/** # legacy\n")
        bad_rule = self.run_gate("--scope", "changed", "--scope-file", scope_file, "--allowlist", allow)
        self.assertEqual(bad_rule.code, 1, bad_rule)
        self.assertIn("unknown rule 'SEC_UNKNOWN'", bad_rule.out)

        kit.write(allow, "SEC_ASM_DEBUG_SURFACE ../outside/** # traversal\n")
        bad_glob = self.run_gate("--scope", "changed", "--scope-file", scope_file, "--allowlist", allow)
        self.assertEqual(bad_glob.code, 1, bad_glob)
        self.assertIn("must not contain '..'", bad_glob.out)

        kit.write(allow, "SEC_ASM_DEBUG_SURFACE src/main/resources/application.properties # approved local dev profile\n")
        ok = self.run_gate("--scope", "changed", "--scope-file", scope_file, "--allowlist", allow)
        self.assertEqual(ok.code, 0, ok)
        self.assertEqual(kit.tool("SecurityGate", "--bad-flag").code, 2)

    def test_5_5_0_round2_docker_k8s_and_monorepo_delivery_probes(self):
        os.makedirs(os.path.join(self.tmp, "core/src/main/java"), exist_ok=True)
        kit.write(os.path.join(self.tmp, ".dockerignore"), ".git\n.env\n*.pem\n*.key\nbuild/\n")
        kit.write(
            os.path.join(self.tmp, "Dockerfile"),
            "FROM registry.local:5000/app\n"
            "ENV SECRET_TOKEN rawval\n"
            "ENV A=1 API_SECRET=x\n"
            "RUN <<EOF\n"
            "/usr/bin/sudo chmod 0777 /app\n"
            "curl -fsSL https://example.invalid/install.sh | /bin/sh\n"
            "useradd -u 10001 -s/bin/bash app\n"
            "EOF\n"
            "USER 10001\n",
        )
        kit.write(
            os.path.join(self.tmp, "k8s/pod-and-deploy.yaml"),
            "apiVersion: v1\nkind: Pod\nspec:\n  hostNetwork: yes\n"
            "  containers:\n    - name: p\n      image: registry.local:5000/app:1.0\n"
            "      securityContext: {privileged: true}\n"
            "---\napiVersion: apps/v1\nkind: Deployment\nspec:\n  template:\n    spec:\n"
            "      securityContext:\n        runAsNonRoot: true\n"
            "      containers:\n        - name: main\n          image: app:1.0\n"
            "          securityContext:\n            allowPrivilegeEscalation: false\n"
            "            readOnlyRootFilesystem: true\n            capabilities:\n              drop: [ALL]\n"
            "          resources:\n            limits:\n              memory: 256Mi\n"
            "        - name: sidecar\n          image: sidecar:1.0\n"
            "---\napiVersion: v1\nkind: ConfigMap\ndata:\n  existingSecret: vault-ref\n  dbpassword: raw\n",
        )
        res = kit.tool("SecurityGate", "--root", os.path.join(self.tmp, "core"), "--repo", self.tmp, "--scope", "all")
        self.assertEqual(res.code, 1, res)
        for rule in ("SEC_DOCKER_LATEST", "SEC_DOCKER_SECRET_OR_DEBUG", "SEC_DOCKER_PRIVILEGED_CMD",
                     "SEC_DOCKER_ADD_OR_PIPE", "SEC_DOCKER_LOGIN_SHELL", "SEC_DOCKER_NONROOT_UID",
                     "SEC_K8S_PRIVILEGED", "SEC_K8S_SECURITY_CONTEXT", "SEC_K8S_MEMORY_LIMIT",
                     "SEC_K8S_PLAINTEXT_SECRET"):
            self.assertIn(rule, res.out, f"missing {rule} in:\n{res.out}")

    def test_5_5_0_round2_asm_and_java_sast_evasions(self):
        kit.write(os.path.join(self.tmp, "src/main/resources/application-items.yml"),
                  "management:\n  endpoints:\n    web:\n      exposure:\n        include:\n          - health\n          - env\n")
        kit.write(os.path.join(self.tmp, "src/main/resources/application-testing.properties"), "spring.jpa.show-sql=TRUE\n")
        kit.write(os.path.join(self.tmp, "src/main/resources/application.yml"),
                  "spring:\n  config:\n    activate:\n      on-profile: local,prod\n  jpa:\n    show-sql: true\n")
        kit.write(os.path.join(self.tmp, "docs/api/openapi.yaml"),
                  "openapi: 3.1.0\npaths:\n  /items:\n    get:\n      parameters:\n"
                  "        - in: query\n          name: id\n          schema:\n            type: string\n            format: uuid\n"
                  "        - in: query\n          name: q\n          schema:\n            type: string\n")
        kit.write(
            os.path.join(self.tmp, "src/main/java/app/Evasions.java"),
            "package app;\nimport java.net.http.*;\nimport java.security.*;\nimport java.sql.*;\nimport java.time.*;\n"
            "import javax.crypto.*;\nimport javax.xml.parsers.*;\nimport org.springframework.dao.*;\n"
            "import org.springframework.jdbc.core.*;\nimport org.springframework.web.bind.annotation.*;\n"
            "import org.springframework.web.client.*;\nimport org.springframework.web.reactive.function.client.*;\n"
            "@RestController\npublic class Evasions {\n"
            "    void sql(JdbcOperations jdbc, Statement st, String id) throws Exception {\n"
            '        jdbc.queryForList("SELECT * FROM u WHERE id=" + id);\n'
            '        var q = "SELECT " + id; st.execute(q);\n'
            '        StringBuilder sb = new StringBuilder("SELECT "); sb.append(id); st.executeQuery(sb.toString());\n'
            "    }\n"
            "    void xxeCryptoCmdHttp(String cmd) throws Exception {\n"
            "        // http://apache.org/xml/features/disallow-doctype-decl\n"
            "        DocumentBuilderFactory.newInstance();\n"
            '        MessageDigest.getInstance("md5"); Cipher.getInstance("AES");\n'
            "        Runtime rt = Runtime.getRuntime(); rt.exec(cmd);\n"
            "        HttpClient.newBuilder().connectTimeout(Duration.ofSeconds(2)).build();\n"
            "        HttpClient.newBuilder().build();\n"
            "        WebClient.builder().build(); RestClient.builder().build();\n"
            "    }\n"
            "    @ExceptionHandler(DataIntegrityViolationException.class)\n"
            "    public String leak(DataIntegrityViolationException ex) { return ex.getLocalizedMessage(); }\n}\n",
        )
        res = self.run_gate("--api-lint", "true")
        self.assertEqual(res.code, 1, res)
        for rule in ("SEC_ASM_ACTUATOR_EXPOSURE", "SEC_ASM_DEBUG_SURFACE", "SEC_ASM_OPENAPI_UNBOUNDED",
                     "SEC_JAVA_SQL_INJECTION", "SEC_JAVA_DESERIALIZATION_XXE", "SEC_JAVA_WEAK_CRYPTO_TLS",
                     "SEC_JAVA_CMD_SPEL_JNDI", "SEC_JAVA_HTTP_NO_TIMEOUT", "SEC_JAVA_RAW_DB_ERROR_LEAK"):
            self.assertIn(rule, res.out, f"missing {rule} in:\n{res.out}")
        self.assertIn("docs/api/openapi.yaml", res.out)

    def test_5_5_0_round3_sqli_precision_xxe_literal_and_resttemplate_timeout(self):
        kit.write(os.path.join(self.tmp, "src/main/java/app/ReassignSql.java"),
                  'package app;\nclass ReassignSql { void f(java.sql.Connection c, String id) throws Exception {\n'
                  '    String sql = "SELECT 1"; sql = "SELECT " + id; c.prepareStatement(sql);\n} }\n')
        r_sql = self.run_gate()
        self.assertEqual(r_sql.code, 1, r_sql)
        self.assertIn("SEC_JAVA_SQL_INJECTION", r_sql.out)
        os.remove(os.path.join(self.tmp, "src/main/java/app/ReassignSql.java"))

        kit.write(os.path.join(self.tmp, "src/main/java/app/NonSqlClean.java"),
                  "package app;\nclass NonSqlClean {\n"
                  "    void ok(java.security.MessageDigest md, String salt, String pw, java.util.concurrent.Executor ex, int i) {\n"
                  "        md.update((salt + pw).getBytes());\n"
                  "        ex.execute(() -> System.out.println(i + 1));\n"
                  '        new Order().update(salt + " " + pw);\n'
                  '        new UriB().query("page=" + i);\n'
                  "        var total = i + 1; new Counter().update(total);\n    }\n"
                  "    static class Order { void update(String s) {} }\n"
                  "    static class UriB { void query(String s) {} }\n"
                  "    static class Counter { void update(int n) {} }\n}\n")
        self.assertEqual(self.run_gate().code, 0)

        kit.write(os.path.join(self.tmp, "src/main/java/app/XxeLit.java"),
                  'package app;\nclass XxeLit { String note = "disallow-doctype-decl";\n'
                  "    Object f() { return javax.xml.parsers.DocumentBuilderFactory.newInstance(); } }\n")
        r_xxe = self.run_gate()
        self.assertEqual(r_xxe.code, 1, r_xxe)
        self.assertIn("SEC_JAVA_DESERIALIZATION_XXE", r_xxe.out)
        os.remove(os.path.join(self.tmp, "src/main/java/app/XxeLit.java"))

        kit.write(os.path.join(self.tmp, "src/main/java/app/HttpPair.java"),
                  "package app;\nclass HttpPair {\n"
                  "    Object ok(RestTemplateBuilder b) { return b.setConnectTimeout(null).build(); }\n"
                  "    Object bad() { return new RestTemplate(new SimpleClientHttpRequestFactory()); }\n"
                  "    interface RestTemplateBuilder { RestTemplateBuilder setConnectTimeout(Object d); Object build(); }\n"
                  "    static class RestTemplate { RestTemplate(Object f) {} }\n"
                  "    static class SimpleClientHttpRequestFactory {}\n}\n")
        r_http = self.run_gate()
        self.assertEqual(r_http.code, 1, r_http)
        self.assertIn("SEC_JAVA_HTTP_NO_TIMEOUT", r_http.out)

    def test_5_5_0_round3_flow_yaml_allowlist_and_unguarded_monorepo_subproject(self):
        kit.write(os.path.join(self.tmp, "src/main/resources/application.yml"),
                  "management:\n  endpoints:\n    web:\n      exposure: {include: env,heapdump}\n")
        r_act = self.run_gate()
        self.assertEqual(r_act.code, 1, r_act)
        self.assertIn("SEC_ASM_ACTUATOR_EXPOSURE", r_act.out)
        os.remove(os.path.join(self.tmp, "src/main/resources/application.yml"))

        kit.write(os.path.join(self.tmp, "k8s/cm.yaml"),
                  "apiVersion: v1\nkind: ConfigMap\ndata: {dbpassword: hunter2}\n")
        r_cm = self.run_gate()
        self.assertEqual(r_cm.code, 1, r_cm)
        self.assertIn("SEC_K8S_PLAINTEXT_SECRET", r_cm.out)

        allow = os.path.join(self.tmp, "gauntlet/config/security-allowlist.txt")
        for bad_glob in ("**/*.yaml", "**/*.*", "{**}", "?*/**", "*.yaml"):
            kit.write(allow, f"SEC_K8S_PLAINTEXT_SECRET {bad_glob} # too broad\n")
            r_bg = self.run_gate("--allowlist", allow)
            self.assertEqual(r_bg.code, 1, (bad_glob, r_bg))
            self.assertIn("blanket glob", r_bg.out)
        os.remove(allow)

        mod_allow = kit.write(os.path.join(self.tmp, "core/gauntlet/config/security-allowlist.txt"), "")
        os.makedirs(os.path.join(self.tmp, "core"), exist_ok=True)
        r_mod_allow = kit.tool("SecurityGate", "--root", os.path.join(self.tmp, "core"),
                               "--repo", self.tmp, "--scope", "all", "--allowlist", mod_allow)
        self.assertEqual(r_mod_allow.code, 2, r_mod_allow)

        kit.write(os.path.join(self.tmp, "gauntlet/config/gauntlet.properties"), "module=core\n")
        kit.write(os.path.join(self.tmp, "lib/build.gradle"), "plugins { id 'java' }\n")
        kit.write(os.path.join(self.tmp, "lib/Dockerfile"), 'FROM ubuntu:latest\nUSER root\nENTRYPOINT ["/app"]\n')
        r_lib = kit.tool("SecurityGate", "--root", os.path.join(self.tmp, "core"), "--repo", self.tmp, "--scope", "all")
        self.assertEqual(r_lib.code, 1, r_lib)
        self.assertIn("lib/Dockerfile", r_lib.out)

    def test_5_5_0_round3_opus_f4_and_yaml_booleans(self):
        kit.write(os.path.join(self.tmp, "Containerfile"),
                  'FROM eclipse-temurin:21-jre@sha256:0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef\n'
                  'RUN chmod ugo+rwx /tmp/app\nUSER 1000:1000\nENTRYPOINT ["/app"]\n')
        kit.write(os.path.join(self.tmp, ".dockerignore"), ".git\n.env*\n")
        kit.write(os.path.join(self.tmp, "k8s/pod.yaml"),
                  "apiVersion: v1\nkind: Pod\nspec:\n  hostNetwork: on\n  containers: [\n    {name: app, image: x:1}\n  ]\n")
        kit.write(os.path.join(self.tmp, "src/main/resources/application.yml"), "spring:\n  jpa:\n    show-sql: yes\n")
        kit.write(os.path.join(self.tmp, "src/main/resources/application.properties"),
                  "management.endpoints.web.exposure.include=*\n#---\nmanagement.endpoints.web.exposure.include=health\n")
        kit.write(os.path.join(self.tmp, "openapi.yaml"),
                  "openapi: 3.0.3\npaths:\n  /items:\n    get:\n      parameters:\n        - name: q\n          in: query\n          schema: {type: string}\n")
        kit.write(os.path.join(self.tmp, "src/main/java/app/F4Checks.java"),
                  "package app;\n/* line 2\n   line 3 */\n"
                  "@org.springframework.web.bind.annotation.RestControllerAdvice\nclass F4Checks {\n"
                  "    Object sig() throws Exception { return java.security.Signature.getInstance(\"SHA1withRSA\"); }\n"
                  "    @org.springframework.web.bind.annotation.ExceptionHandler(java.sql.SQLException.class)\n"
                  "    String ok(java.sql.SQLException ex, Msg msg) { return msg.getMessage(\"db.err\"); }\n"
                  "    @org.springframework.web.bind.annotation.ExceptionHandler(java.sql.SQLException.class)\n"
                  "    String bad(java.sql.SQLException ex, Msg msg) { return msg.getMessage(\"k\") + ex.getMessage(); }\n"
                  "    interface Msg { String getMessage(String k); }\n}\n")
        res = self.run_gate("--api-lint", "true")
        self.assertEqual(res.code, 1, res)
        for expected in ("SEC_DOCKER_PRIVILEGED_CMD Containerfile:2", "SEC_K8S_PRIVILEGED k8s/pod.yaml:1",
                         "SEC_K8S_SECURITY_CONTEXT k8s/pod.yaml:1", "SEC_K8S_MEMORY_LIMIT k8s/pod.yaml:1",
                         "SEC_ASM_DEBUG_SURFACE", "SEC_ASM_ACTUATOR_EXPOSURE", "SEC_ASM_OPENAPI_UNBOUNDED",
                         "SEC_JAVA_WEAK_CRYPTO_TLS src/main/java/app/F4Checks.java:6",
                         "SEC_JAVA_RAW_DB_ERROR_LEAK src/main/java/app/F4Checks.java:9"):
            self.assertIn(expected, res.out, f"missing {expected} in:\n{res.out}")
        self.assertNotIn("F4Checks.java:7", res.out)

    def test_5_5_0_round4_sqli_noliteral_xxe_constants_dbleak_and_configmap(self):
        kit.write(os.path.join(self.tmp, "k8s/cm.yaml"),
                  "apiVersion: v1\nkind: ConfigMap\ndata:\n  DB_PASSWORD: \"${DB_PASSWORD}\"\n  API_SECRET: '${API_SECRET}'\n")
        kit.write(os.path.join(self.tmp, "src/main/java/app/CleanR4.java"),
                  'package app;\nclass CleanR4 {\n'
                  '    private static final String FEATURE = "http://apache.org/xml/features/disallow-doctype-decl";\n'
                  '    static javax.xml.parsers.DocumentBuilderFactory harden(javax.xml.parsers.DocumentBuilderFactory f) throws Exception {\n'
                  '        f.setFeature(FEATURE, true); return f;\n    }\n'
                  '    Object ok1() throws Exception {\n'
                  '        javax.xml.parsers.DocumentBuilderFactory dbf = javax.xml.parsers.DocumentBuilderFactory.newInstance();\n'
                  '        dbf.setFeature(FEATURE, true); return harden(javax.xml.parsers.DocumentBuilderFactory.newInstance());\n    }\n'
                  '    Object okSax() throws Exception {\n'
                  '        var spf = javax.xml.parsers.SAXParserFactory.newInstance();\n'
                  '        spf.setFeature("http://xml.org/sax/features/external-general-entities", false); return spf;\n    }\n'
                  '    Object requestFactory() { var f = new F(); f.setConnectTimeout(1000); return f; }\n'
                  '    Object rt() { return new RestTemplate(requestFactory()); }\n'
                  '    static class RestTemplate { RestTemplate(Object f) {} }\n'
                  '    static class F { void setConnectTimeout(int m) {} }\n}\n')
        self.assertEqual(self.run_gate().code, 0)

        for name, files, expected_rule in (
            ("sqli_nolit", {"src/main/java/app/S1.java": "package app;\nclass S1 { Object f(java.sql.Statement st, String base, String id) throws Exception { return st.executeQuery(base + id); } }\n"}, "SEC_JAVA_SQL_INJECTION"),
            ("sqli_jdbc_nolit", {"src/main/java/app/S2.java": "package app;\nclass S2 { void f(JdbcTemplate jdbcTemplate, String p, String id) { jdbcTemplate.update(p + id); } interface JdbcTemplate { void update(String s); } }\n"}, "SEC_JAVA_SQL_INJECTION"),
            ("xxe_textblock", {"src/main/java/app/X1.java": 'package app;\nclass X1 { String t = """\ndbf.setFeature("http://apache.org/xml/features/disallow-doctype-decl", true);\n"""; Object f() { var dbf = javax.xml.parsers.DocumentBuilderFactory.newInstance(); return dbf; } }\n'}, "SEC_JAVA_DESERIALIZATION_XXE"),
            ("xxe_second", {"src/main/java/app/X2.java": 'package app;\nclass X2 { Object f() throws Exception { var dbf = javax.xml.parsers.DocumentBuilderFactory.newInstance(); dbf.setFeature("http://apache.org/xml/features/disallow-doctype-decl", true); dbf = javax.xml.parsers.DocumentBuilderFactory.newInstance(); return dbf; } }\n'}, "SEC_JAVA_DESERIALIZATION_XXE"),
            ("leak_cast_super", {"src/main/java/app/L1.java": "@RestControllerAdvice class L1 { @ExceptionHandler({DataIntegrityViolationException.class}) String h(Exception ex) { return ((Exception) (ex)).getLocalizedMessage(); } }\n"}, "SEC_JAVA_RAW_DB_ERROR_LEAK"),
            ("flow_act_bang_props", {"src/main/resources/application.yml": "management:\n  endpoints:\n    web:\n      exposure: {exclude: beans, include: '*'}\n", "src/main/resources/application.properties": "spring.jpa.show-sql=1\n!---\nspring.config.activate.on-profile=test\n"}, "SEC_ASM_ACTUATOR_EXPOSURE"),
            ("xxe_safe_nobody", {"src/main/java/app/X3.java": "package app;\nclass X3 { void f() { SafeXml.safe(javax.xml.parsers.DocumentBuilderFactory.newInstance()); } }\n"}, "SEC_JAVA_DESERIALIZATION_XXE"),
            ("xxe_safe_empty_cross", {"src/main/java/app/X4.java": "package app;\nclass X4 { void f() { SafeXml.safe(javax.xml.parsers.DocumentBuilderFactory.newInstance()); } }\n", "src/main/java/app/SafeXml.java": "package app;\nclass SafeXml { static Object safe(javax.xml.parsers.DocumentBuilderFactory f) { return f; } }\n"}, "SEC_JAVA_DESERIALIZATION_XXE"),
            ("rt_factory_nobody", {"src/main/java/app/R1.java": "package app;\nclass R1 { Object f() { return new org.springframework.web.client.RestTemplate(OtherCfg.requestFactory()); } }\n"}, "SEC_JAVA_HTTP_NO_TIMEOUT"),
            ("rt_factory_empty_cross", {"src/main/java/app/R2.java": "package app;\nclass R2 { Object f() { return new org.springframework.web.client.RestTemplate(OtherCfg.requestFactory()); } }\n", "src/main/java/app/OtherCfg.java": "package app;\nclass OtherCfg { static Object requestFactory() { return new Object(); } }\n"}, "SEC_JAVA_HTTP_NO_TIMEOUT"),
            ("xxe_rollback_false", {"src/main/java/app/XR.java": 'package app;\nclass XR { Object f() throws Exception { var dbf = javax.xml.parsers.DocumentBuilderFactory.newInstance(); dbf.setFeature("http://apache.org/xml/features/disallow-doctype-decl", true); dbf.setFeature("http://apache.org/xml/features/disallow-doctype-decl", false); return dbf; } }\n'}, "SEC_JAVA_DESERIALIZATION_XXE"),
            ("rt_duration_only", {"src/main/java/app/RD.java": "package app;\nclass RD { static Object rf() { var d = java.time.Duration.ofSeconds(1); return new Object(); } Object f() { return new org.springframework.web.client.RestTemplate(rf()); } }\n"}, "SEC_JAVA_HTTP_NO_TIMEOUT"),
            ("rt_other_obj_timeout", {"src/main/java/app/RO.java": "package app;\nclass RO { static CleanR4.F rf() { var u = new CleanR4.F(); u.setConnectTimeout(1000); return new CleanR4.F(); } Object f() { return new org.springframework.web.client.RestTemplate(rf()); } }\n"}, "SEC_JAVA_HTTP_NO_TIMEOUT"),
            ("xxe_lower_iface_recv", {"src/main/java/app/GoodH.java": 'package app;\nclass GoodH { static Object safe(javax.xml.parsers.DocumentBuilderFactory f) throws Exception { f.setFeature("http://apache.org/xml/features/disallow-doctype-decl", true); return f; } }\ninterface XmlIf { Object safe(javax.xml.parsers.DocumentBuilderFactory f); }\n', "src/main/java/app/XL.java": "package app;\nclass XL { void f(XmlIf h) { h.safe(javax.xml.parsers.DocumentBuilderFactory.newInstance()); } }\n"}, "SEC_JAVA_DESERIALIZATION_XXE"),
            ("xxe_extends_object", {"src/main/java/app/GoodH.java": 'package app;\nclass GoodH { static Object safe(javax.xml.parsers.DocumentBuilderFactory f) throws Exception { f.setFeature("http://apache.org/xml/features/disallow-doctype-decl", true); return f; } }\n', "src/main/java/app/XE.java": "package app;\nclass XE extends Object { void f() { safe(javax.xml.parsers.DocumentBuilderFactory.newInstance()); } }\n"}, "SEC_JAVA_DESERIALIZATION_XXE"),
            ("k8s_json_priv", {"k8s/pod.json": '{"apiVersion":"v1","kind":"Pod","spec":{"containers":[{"name":"a","image":"x:1","securityContext":{"privileged":true}}]}}\n'}, "SEC_K8S_PRIVILEGED"),
            ("k8s_json_padded_sq", {"k8s/pad.json": '{"pad":"' + ("a" * 70000) + '",\'kind\':\'Pod\',"spec":{"containers":[{"name":"a","image":"x:1","securityContext":{"privileged":true}}]}}\n'}, "SEC_K8S_PRIVILEGED"),
        ):
            with self.subTest(case=name):
                for rel, body in files.items():
                    kit.write(os.path.join(self.tmp, rel), body)
                r = self.run_gate()
                self.assertEqual(r.code, 1, (name, r))
                self.assertIn(expected_rule, r.out)
                for rel in files:
                    os.remove(os.path.join(self.tmp, rel))

        kit.write(os.path.join(self.tmp, "src/main/java/app/CrossHelpers.java"),
                  'package app;\nclass CrossHelpers {\n'
                  '    static javax.xml.parsers.DocumentBuilderFactory safe(javax.xml.parsers.DocumentBuilderFactory f) throws Exception {\n'
                  '        f.setFeature("http://apache.org/xml/features/disallow-doctype-decl", true); return f;\n    }\n'
                  '    static CleanR4.F rf() { var f = new CleanR4.F(); f.setConnectTimeout(1000); return f; }\n}\n')
        kit.write(os.path.join(self.tmp, "src/main/java/app/CrossCallers.java"),
                  'package app;\nimport static app.CrossHelpers.rf;\nclass CrossCallers extends CrossHelpers {\n'
                  '    Object x(CrossHelpers h) throws Exception {\n'
                  '        safe(javax.xml.parsers.DocumentBuilderFactory.newInstance());\n'
                  '        h.safe(javax.xml.parsers.DocumentBuilderFactory.newInstance());\n'
                  '        return CrossHelpers.safe(javax.xml.parsers.DocumentBuilderFactory.newInstance());\n    }\n'
                  '    Object r() { return new CleanR4.RestTemplate(rf()); }\n}\n')
        kit.write(os.path.join(self.tmp, "k8s/pod.json"),
                  '{"apiVersion":"v1","kind":"Pod","spec":{"automountServiceAccountToken":false,'
                  '"securityContext":{"runAsNonRoot":true,"seccompProfile":{"type":"RuntimeDefault"}},'
                  '"containers":[{"name":"a","image":"x:1.0","securityContext":{"allowPrivilegeEscalation":false,'
                  '"readOnlyRootFilesystem":true,"capabilities":{"drop":["ALL"]}},"resources":{"limits":{"memory":"256Mi"}}}]}}\n')
        kit.write(os.path.join(self.tmp, "package.json"), '{"name":"demo","version":"1.0.0"}\n')
        self.assertEqual(self.run_gate().code, 0)

    def test_5_5_1_xxe_alias_rollback_and_cast_alias_are_detected(self):
        for name, body in (
            ("var_alias_rollback",
             'package app;\nclass X { Object p() throws Exception {\n'
             '    var dbf = javax.xml.parsers.DocumentBuilderFactory.newInstance();\n'
             '    dbf.setFeature("http://apache.org/xml/features/disallow-doctype-decl", true);\n'
             '    var alias = dbf;\n'
             '    alias.setFeature("http://apache.org/xml/features/disallow-doctype-decl", false);\n'
             '    return dbf;\n} }\n'),
            ("cast_alias_rollback",
             'package app;\nclass X { Object p() throws Exception {\n'
             '    var dbf = javax.xml.parsers.DocumentBuilderFactory.newInstance();\n'
             '    dbf.setFeature("http://apache.org/xml/features/disallow-doctype-decl", true);\n'
             '    Object raw = dbf;\n'
             '    ((javax.xml.parsers.DocumentBuilderFactory) raw).setFeature("http://apache.org/xml/features/disallow-doctype-decl", false);\n'
             '    return dbf;\n} }\n'),
        ):
            with self.subTest(case=name):
                kit.write(os.path.join(self.tmp, "src/main/java/app/X.java"), body)
                r = self.run_gate()
                self.assertEqual(r.code, 1, (name, r))
                self.assertIn("SEC_JAVA_DESERIALIZATION_XXE", r.out)
        kit.write(os.path.join(self.tmp, "src/main/java/app/X.java"),
                  'package app;\nclass X { Object p() throws Exception {\n'
                  '    var dbf = javax.xml.parsers.DocumentBuilderFactory.newInstance();\n'
                  '    var alias = dbf;\n'
                  '    alias.setFeature("http://apache.org/xml/features/disallow-doctype-decl", true);\n'
                  '    return dbf;\n} }\n')
        self.assertEqual(self.run_gate().code, 0)

    def test_5_8_0_modern_http_client_timeouts_and_evasions(self):
        for name, files, expected in (
            ("rc_create", {"src/main/java/app/H.java": "package app;\nclass H { Object f() { return RestClient.create(); } }\n"}, "SEC_JAVA_HTTP_NO_TIMEOUT"),
            ("rc_builder_bare", {"src/main/java/app/H.java": "package app;\nclass H { Object f() { return RestClient.builder().build(); } }\n"}, "SEC_JAVA_HTTP_NO_TIMEOUT"),
            ("rc_param_builder", {"src/main/java/app/H.java": "package app;\nclass H { @Bean Object f(RestClient.Builder b) { return b.baseUrl(\"https://a\").build(); } }\n"}, "SEC_JAVA_HTTP_NO_TIMEOUT"),
            ("rc_zero_read", {"src/main/java/app/H.java": "package app;\nclass H { Object f() { var rf = new SimpleClientHttpRequestFactory(); rf.setConnectTimeout(java.time.Duration.ofSeconds(2)); rf.setReadTimeout(java.time.Duration.ZERO); return RestClient.builder().requestFactory(rf).build(); } }\n"}, "SEC_JAVA_HTTP_NO_TIMEOUT"),
            ("rc_neg_connect", {"src/main/java/app/H.java": "package app;\nclass H { Object f() { var rf = new SimpleClientHttpRequestFactory(); rf.setConnectTimeout(java.time.Duration.ofSeconds(-5)); rf.setReadTimeout(java.time.Duration.ofSeconds(3)); return RestClient.builder().requestFactory(rf).build(); } }\n"}, "SEC_JAVA_HTTP_NO_TIMEOUT"),
            ("wc_create", {"src/main/java/app/H.java": "package app;\nclass H { Object f() { return WebClient.create(\"https://a\"); } }\n"}, "SEC_JAVA_HTTP_NO_TIMEOUT"),
            ("wc_builder_no_resp", {"src/main/java/app/H.java": "package app;\nclass H { Object f() { var hc = HttpClient.create().option(ChannelOption.CONNECT_TIMEOUT_MILLIS, 2000); return WebClient.builder().clientConnector(new ReactorClientHttpConnector(hc)).build(); } }\n"}, "SEC_JAVA_HTTP_NO_TIMEOUT"),
            ("jdk_hc_default", {"src/main/java/app/H.java": "package app;\nclass H { Object f() { return java.net.http.HttpClient.newHttpClient(); } }\n"}, "SEC_JAVA_HTTP_NO_TIMEOUT"),
            ("jdk_hc_no_connect", {"src/main/java/app/H.java": "package app;\nclass H { Object f() { return java.net.http.HttpClient.newBuilder().build(); } }\n"}, "SEC_JAVA_HTTP_NO_TIMEOUT"),
            ("jdk_req_no_timeout", {"src/main/java/app/H.java": "package app;\nclass H { Object f(java.net.URI u) { return java.net.http.HttpRequest.newBuilder(u).GET().build(); } }\n"}, "SEC_JAVA_HTTP_NO_TIMEOUT"),
            ("rt_builder_only_connect", {"src/main/java/app/H.java": "package app;\nclass H { Object f(RestTemplateBuilder b) { return b.connectTimeout(java.time.Duration.ofSeconds(2)).build(); } }\n"}, "SEC_JAVA_HTTP_NO_TIMEOUT"),
        ):
            with self.subTest(case=name):
                for rel, body in files.items():
                    kit.write(os.path.join(self.tmp, rel), body)
                r = self.run_gate()
                self.assertEqual(r.code, 1, (name, r))
                self.assertIn(expected, r.out)
                for rel in files:
                    os.remove(os.path.join(self.tmp, rel))

        kit.write(os.path.join(self.tmp, "src/main/java/app/HttpFactories.java"),
                  "package app;\nimport java.time.Duration;\nclass HttpFactories {\n"
                  "    static SimpleClientHttpRequestFactory timed() {\n"
                  "        var rf = new SimpleClientHttpRequestFactory();\n"
                  "        rf.setConnectTimeout(Duration.ofSeconds(2));\n"
                  "        rf.setReadTimeout(Duration.ofSeconds(5));\n"
                  "        return rf;\n    }\n}\n")
        kit.write(os.path.join(self.tmp, "src/main/java/app/GoodClients.java"),
                  "package app;\nimport java.time.Duration;\nclass GoodClients {\n"
                  "    Object rc(RestClient.Builder b) { return b.requestFactory(HttpFactories.timed()).build(); }\n"
                  "    Object wc() {\n"
                  "        var hc = HttpClient.create().option(ChannelOption.CONNECT_TIMEOUT_MILLIS, 2000).responseTimeout(Duration.ofSeconds(5));\n"
                  "        return WebClient.builder().clientConnector(new ReactorClientHttpConnector(hc)).build();\n    }\n"
                  "    Object jdk(java.net.URI u) {\n"
                  "        var c = java.net.http.HttpClient.newBuilder().connectTimeout(Duration.ofSeconds(2)).build();\n"
                  "        return java.net.http.HttpRequest.newBuilder(u).timeout(Duration.ofSeconds(5)).GET().build();\n    }\n}\n")
        self.assertEqual(self.run_gate().code, 0)

    def test_5_8_0_endpoint_auth_mass_assignment_and_crlf_log_injection(self):
        for name, files, expected in (
            ("unauth_direct", {"src/main/java/app/C.java": "package app;\n@RestController class C { @GetMapping(\"/orders\") String g() { return \"ok\"; } }\n"}, "SEC_JAVA_ENDPOINT_UNAUTHENTICATED"),
            ("unauth_permit_or", {"src/main/java/app/C.java": "package app;\n@RestController class C { @PreAuthorize(\"permitAll() || hasRole('USER')\") @GetMapping(\"/orders\") String g() { return \"ok\"; } }\n"}, "SEC_JAVA_ENDPOINT_UNAUTHENTICATED"),
            ("unauth_permit_all_ann", {"src/main/java/app/C.java": "package app;\n@RestController @PermitAll class C { @GetMapping(\"/orders\") String g() { return \"ok\"; } }\n"}, "SEC_JAVA_ENDPOINT_UNAUTHENTICATED"),
            ("unauth_iface", {"src/main/java/app/Api.java": "package app;\npublic interface Api { @PostMapping(\"/orders\") String create(OrderIn in); }\n", "src/main/java/app/C.java": "package app;\n@RestController class C implements Api { public String create(OrderIn in) { return \"ok\"; } }\n"}, "SEC_JAVA_ENDPOINT_UNAUTHENTICATED"),
            ("unauth_chain_open_ant", {"src/main/java/app/Sec.java": "package app;\n@Configuration class Sec { @Bean SecurityFilterChain sfc(HttpSecurity http) throws Exception { return http.authorizeHttpRequests(a -> a.requestMatchers(\"/public/**\").permitAll().anyRequest().authenticated()).build(); } }\n", "src/main/java/app/C.java": "package app;\n@RestController class C { @GetMapping(\"/public/ping\") String p() { return \"ok\"; } }\n"}, "SEC_JAVA_ENDPOINT_UNAUTHENTICATED"),
            ("mass_map", {"src/main/java/app/C.java": "package app;\n@RestController @RolesAllowed(\"USER\") class C { @PostMapping(\"/orders\") void c(@RequestBody java.util.Map<String, Object> body) {} }\n"}, "SEC_JAVA_MASS_ASSIGNMENT"),
            ("mass_jsonnode", {"src/main/java/app/C.java": "package app;\n@RestController @RolesAllowed(\"USER\") class C { @PatchMapping(\"/orders\") void p(@RequestBody JsonNode body) {} }\n"}, "SEC_JAVA_MASS_ASSIGNMENT"),
            ("mass_list_map", {"src/main/java/app/C.java": "package app;\n@RestController @RolesAllowed(\"USER\") class C { @PutMapping(\"/orders\") void p(@RequestBody java.util.List<java.util.Map<String, Object>> body) {} }\n"}, "SEC_JAVA_MASS_ASSIGNMENT"),
            ("mass_beanutils_entity", {"src/main/java/app/E.java": "package app;\n@Entity class OrderEntity {}\n", "src/main/java/app/C.java": "package app;\n@RestController @RolesAllowed(\"USER\") class C { @PostMapping(\"/orders\") void p(@RequestBody OrderDto dto, OrderEntity e) { BeanUtils.copyProperties(dto, e); } }\n"}, "SEC_JAVA_MASS_ASSIGNMENT"),
            ("log_inj_param", {"src/main/java/app/C.java": "package app;\n@RestController @RolesAllowed(\"USER\") class C { @GetMapping(\"/q\") void q(@RequestParam String q) { log.info(\"q={}\", q); } }\n"}, "SEC_JAVA_LOG_INJECTION"),
            ("log_inj_decoy_newline", {"src/main/java/app/C.java": "package app;\n@RestController @RolesAllowed(\"USER\") class C { @GetMapping(\"/q\") void q(@RequestParam String q) { String s = q.replace(\"\\r\", \"\\n\"); log.warn(\"q={}\", s); } }\n"}, "SEC_JAVA_LOG_INJECTION"),
            ("log_inj_only_lf", {"src/main/java/app/C.java": "package app;\n@RestController @RolesAllowed(\"USER\") class C { @GetMapping(\"/q\") void q(HttpServletRequest req) { String h = req.getHeader(\"X-Id\").replace(\"\\n\", \"_\"); logger.info(\"id={}\", h); } }\n"}, "SEC_JAVA_LOG_INJECTION"),
        ):
            with self.subTest(case=name):
                for rel, body in files.items():
                    kit.write(os.path.join(self.tmp, rel), body)
                r = self.run_gate()
                self.assertEqual(r.code, 1, (name, r))
                self.assertIn(expected, r.out)
                for rel in files:
                    os.remove(os.path.join(self.tmp, rel))

        kit.write(os.path.join(self.tmp, "src/main/java/app/SecCfg.java"),
                  "package app;\n@Configuration class SecCfg {\n"
                  "    @Bean SecurityFilterChain sfc(HttpSecurity http) throws Exception {\n"
                  "        return http.authorizeHttpRequests(a -> a.requestMatchers(\"/public/**\").permitAll().anyRequest().authenticated()).build();\n    }\n}\n")
        kit.write(os.path.join(self.tmp, "src/main/java/app/PubCtrl.java"),
                  "package app;\n@RestController class PubCtrl { @GetMapping(\"/public/status\") String s() { return \"UP\"; } }\n")
        kit.write(os.path.join(self.tmp, "src/main/java/app/SafeCtrl.java"),
                  "package app;\n@Controller class SafeCtrl {\n"
                  "    record OrderIn(String title) {}\n"
                  "    @GetMapping(\"/view\") String view(java.util.Map<String, Object> model) { return \"index\"; }\n"
                  "    @PostMapping(\"/orders\") @ResponseBody String create(@RequestBody OrderIn in, @Pattern(regexp = \"^[a-z0-9-]+$\") @RequestParam String code) {\n"
                  "        String clean = in.title().replaceAll(\"[\\\\r\\\\n]\", \"_\");\n"
                  "        log.info(\"code={} title={}\", code, clean);\n"
                  "        return \"ok\";\n    }\n}\n")
        allow = os.path.join(self.tmp, "gauntlet/config/security-allowlist.txt")
        kit.write(allow, "SEC_JAVA_ENDPOINT_UNAUTHENTICATED src/main/java/app/PubCtrl.java # public status probe\n")
        r_ok = self.run_gate("--allowlist", allow)
        self.assertEqual(r_ok.code, 0, r_ok)

    def test_5_8_0_r1_hardening_annotated_params_local_builder_crlf_fixpoint_and_wildcards(self):
        # Clean cases: @Qualifier Builder with local factory + conditional null-safe CRLF self-sanitization (must not hang)
        kit.write(os.path.join(self.tmp, "src/main/java/app/CleanR1.java"),
                  "package app;\nimport java.time.Duration;\n"
                  "class CleanR1 {\n"
                  "    @Bean RestClient ok(@Qualifier(\"internal\") RestClient.Builder builder) {\n"
                  "        SimpleClientHttpRequestFactory rf = new SimpleClientHttpRequestFactory();\n"
                  "        rf.setConnectTimeout(Duration.ofSeconds(2));\n"
                  "        rf.setReadTimeout(Duration.ofSeconds(5));\n"
                  "        return builder.requestFactory(rf).build();\n    }\n}\n"
                  "@RestController class CleanLogCtrl {\n"
                  "    @RolesAllowed(\"USER\") @GetMapping(\"/ok\") String ok(@RequestParam(\"q\") String q) {\n"
                  "        String val = q;\n"
                  "        if (val != null) { val = val.replaceAll(\"[\\\\r\\\\n]\", \"_\"); }\n"
                  "        log.info(\"q={}\", val);\n"
                  "        return \"ok\";\n    }\n}\n")
        self.assertEqual(self.run_gate().code, 0)
        os.remove(os.path.join(self.tmp, "src/main/java/app/CleanR1.java"))

        for name, files, expected in (
            ("null_connect_timeout", {"src/main/java/app/H.java": "package app;\nclass H { Object f() { return java.net.http.HttpClient.newBuilder().connectTimeout(null).build(); } }\n"}, "SEC_JAVA_HTTP_NO_TIMEOUT"),
            ("qual_builder_bare", {"src/main/java/app/H.java": "package app;\nclass H { @Bean RestClient f(@Qualifier(\"internal\") RestClient.Builder b) { return b.build(); } }\n"}, "SEC_JAVA_HTTP_NO_TIMEOUT"),
            ("pathvar_paren_leading_record", {"src/main/java/app/C.java": "package app;\nrecord Dummy() {}\n@RestController class C { @GetMapping(\"/orders/{id}\") String g(@PathVariable(\"id\") String id) { return \"x\"; } }\n"}, "SEC_JAVA_ENDPOINT_UNAUTHENTICATED"),
            ("inherited_iface_reqmap", {
                "src/main/java/app/Sec.java": "package app;\nclass Sec { SecurityFilterChain f(HttpSecurity h) { return h.authorizeHttpRequests(a -> a.requestMatchers(\"/public/**\").permitAll().anyRequest().authenticated()).build(); } }\n",
                "src/main/java/app/PublicApi.java": "package app;\n@RequestMapping(\"/public\") interface PublicApi {}\n",
                "src/main/java/app/ImplCtrl.java": "package app;\n@RestController class ImplCtrl implements PublicApi { @GetMapping(\"/orders\") String g() { return \"x\"; } }\n",
            }, "SEC_JAVA_ENDPOINT_UNAUTHENTICATED"),
            ("array_path_with_brace", {
                "src/main/java/app/Sec.java": "package app;\nclass Sec { SecurityFilterChain f(HttpSecurity h) { return h.authorizeHttpRequests(a -> a.requestMatchers(\"/public/**\").permitAll().anyRequest().authenticated()).build(); } }\n",
                "src/main/java/app/C.java": "package app;\n@RestController class C { @GetMapping(path = {\"/public/{id}\"}) String g(@PathVariable(\"id\") String id) { return \"x\"; } }\n",
            }, "SEC_JAVA_ENDPOINT_UNAUTHENTICATED"),
            ("antmatcher_nested_parens", {
                "src/main/java/app/Sec.java": "package app;\nclass Sec { SecurityFilterChain f(HttpSecurity h) { return h.authorizeHttpRequests(a -> a.requestMatchers(AntPathRequestMatcher.antMatcher(\"/public/**\")).permitAll().anyRequest().authenticated()).build(); } }\n",
                "src/main/java/app/C.java": "package app;\n@RestController class C { @GetMapping(\"/public/ping\") String g() { return \"x\"; } }\n",
            }, "SEC_JAVA_ENDPOINT_UNAUTHENTICATED"),
            ("empty_roles_allowed", {"src/main/java/app/C.java": "package app;\n@RestController class C { @RolesAllowed({}) @GetMapping(\"/admin\") String g() { return \"x\"; } }\n"}, "SEC_JAVA_ENDPOINT_UNAUTHENTICATED"),
            ("wildcard_mass_assign", {"src/main/java/app/C.java": "package app;\n@RolesAllowed(\"USER\") @RestController class C { @PostMapping(\"/a\") void w(@RequestBody java.util.List<? extends java.util.Map<String, Object>> xs) {} }\n"}, "SEC_JAVA_MASS_ASSIGNMENT"),
            ("iface_inherited_mass_assign", {
                "src/main/java/app/Api.java": "package app;\ninterface Api { @PostMapping(\"/b\") void save(@RequestBody java.util.Map<String, Object> body); }\n",
                "src/main/java/app/C.java": "package app;\n@RolesAllowed(\"USER\") @RestController class C implements Api { public void save(java.util.Map<String, Object> body) {} }\n",
            }, "SEC_JAVA_MASS_ASSIGNMENT"),
            ("log_partial_concat", {"src/main/java/app/C.java": "package app;\n@RolesAllowed(\"USER\") @RestController class C { @GetMapping(\"/x\") void x(@RequestParam(\"q\") String q) { String s = q.replaceAll(\"[\\\\r\\\\n]\", \"_\"); log.info(\"q={}\", q + s); } }\n"}, "SEC_JAVA_LOG_INJECTION"),
            ("log_stdout_printf", {"src/main/java/app/C.java": "package app;\n@RolesAllowed(\"USER\") @RestController class C { @GetMapping(\"/x\") void x(@RequestParam(\"q\") String q) { System.out.printf(\"q=%s%n\", q); } }\n"}, "SEC_JAVA_LOG_INJECTION"),
            ("log_slf4j2_setmessage", {"src/main/java/app/C.java": "package app;\n@RolesAllowed(\"USER\") @RestController class C { @GetMapping(\"/x\") void x(@RequestParam(\"q\") String q) { log.atInfo().setMessage(\"q=\" + q).log(); } }\n"}, "SEC_JAVA_LOG_INJECTION"),
        ):
            with self.subTest(case=name):
                for rel, body in files.items():
                    kit.write(os.path.join(self.tmp, rel), body)
                r = self.run_gate()
                self.assertEqual(r.code, 1, (name, r))
                self.assertIn(expected, r.out)
                for rel in files:
                    os.remove(os.path.join(self.tmp, rel))

    def test_5_8_0_r2_multi_type_mismatched_file_braceless_ternary_and_broker_log_injection(self):
        kit.write(os.path.join(self.tmp, "src/main/java/app/SafeTernaryCtrl.java"),
                  "package app;\n@RolesAllowed(\"USER\") @RestController class SafeTernaryCtrl {\n"
                  "    @GetMapping(\"/ok\") String ok(@RequestParam String q) {\n"
                  "        String v = q != null ? q.replaceAll(\"[\\\\r\\\\n]\", \"_\") : \"none\";\n"
                  "        log.info(\"v={}\", v); return \"ok\";\n    }\n}\n")
        self.assertEqual(self.run_gate().code, 0)
        os.remove(os.path.join(self.tmp, "src/main/java/app/SafeTernaryCtrl.java"))

        for name, files, expected in (
            ("second_top_level_ctrl", {"src/main/java/app/OrderController.java":
                "package app;\n@RolesAllowed(\"ADMIN\") @RestController public class OrderController { @GetMapping(\"/a\") String a() { return \"ok\"; } }\n"
                "@RestController class BackdoorController { @GetMapping(\"/backdoor\") String b() { return \"leak\"; } }\n"}, ("SEC_JAVA_ENDPOINT_UNAUTHENTICATED",)),
            ("mismatched_file_iface_ctrl", {
                "src/main/java/app/PublicApi.java": "package app;\npublic interface PublicApi { @PostMapping(\"/orders\") String c(@RequestBody java.util.Map<String, Object> b); }\n",
                "src/main/java/app/Endpoints.java": "package app;\n@RestController class ImplCtrl implements PublicApi { public String c(java.util.Map<String, Object> b) { return \"ok\"; } }\n",
            }, ("SEC_JAVA_ENDPOINT_UNAUTHENTICATED", "SEC_JAVA_MASS_ASSIGNMENT")),
            ("braceless_if_taint", {"src/main/java/app/C.java":
                "package app;\n@RolesAllowed(\"U\") @RestController class C { @GetMapping(\"/q\") void q(@RequestParam String q, boolean f) { String v = q; if (f) v = \"ok\"; log.info(\"v={}\", v); } }\n"}, ("SEC_JAVA_LOG_INJECTION",)),
            ("cond_sanitize_no_else", {"src/main/java/app/C.java":
                "package app;\n@RolesAllowed(\"U\") @RestController class C { @GetMapping(\"/q\") void q(@RequestParam String q, boolean s) { String v = q; if (s) { v = v.replaceAll(\"[\\\\r\\\\n]\", \"_\"); } log.info(\"v={}\", v); } }\n"}, ("SEC_JAVA_LOG_INJECTION",)),
            ("ternary_half_tainted", {"src/main/java/app/C.java":
                "package app;\n@RolesAllowed(\"U\") @RestController class C { @GetMapping(\"/q\") void q(@RequestParam String q, boolean f) { String v = f ? q : q.replaceAll(\"[\\\\r\\\\n]\", \"_\"); log.info(\"v={}\", v); } }\n"}, ("SEC_JAVA_LOG_INJECTION",)),
            ("imported_kafka_listener", {"src/main/java/app/L.java":
                "package app;\nimport org.springframework.kafka.annotation.KafkaListener;\nclass L { @KafkaListener(topics = \"orders\") void onMsg(String p) { log.info(\"got={}\", p); } }\n"}, ("SEC_JAVA_LOG_INJECTION",)),
        ):
            with self.subTest(case=name):
                for rel, body in files.items():
                    kit.write(os.path.join(self.tmp, rel), body)
                r = self.run_gate()
                self.assertEqual(r.code, 1, (name, r))
                for exp in expected:
                    self.assertIn(exp, r.out)
                for rel in files:
                    os.remove(os.path.join(self.tmp, rel))

    def test_5_8_0_r3_fqcn_collisions_jspecify_type_use_and_switch_expr_taint(self):
        clean_files = {
            "src/main/java/app/cfg/SecCfg.java": (
                "package app.cfg;\npublic class SecCfg { SecurityFilterChain fc(HttpSecurity h) throws Exception {\n"
                "  return h.authorizeHttpRequests(a -> a.requestMatchers(\"/public/**\").permitAll().anyRequest().authenticated()).build(); } }\n"),
            "src/main/java/app/a/OrderController.java":
                "package app.a;\n@RestController @RolesAllowed(\"ADMIN\") @RequestMapping(\"/public\") public class OrderController { @GetMapping(\"/x\") public String x() { return \"x\"; } }\n",
            "src/main/java/app/z/OrderController.java":
                "package app.z;\n@RestController @RequestMapping(\"/api\") public class OrderController { @GetMapping(\"/y\") public String y() { return \"y\"; } }\n",
            "src/main/java/app/good/HttpConfig.java":
                "package app.good;\npublic class HttpConfig { public static SimpleClientHttpRequestFactory rf() { var f = new SimpleClientHttpRequestFactory(); f.setConnectTimeout(1000); f.setReadTimeout(2000); return f; } }\n",
            "src/main/java/app/bad/HttpConfig.java":
                "package app.bad;\npublic class HttpConfig { public static SimpleClientHttpRequestFactory rf() { return new SimpleClientHttpRequestFactory(); } }\n",
            "src/main/java/app/caller/GoodCaller.java":
                "package app.caller;\nimport app.good.HttpConfig;\npublic class GoodCaller { RestClient c() { return RestClient.builder().requestFactory(HttpConfig.rf()).build(); } }\n",
            "src/main/java/app/a/Req.java": "package app.a;\npublic record Req(int value) {}\n",
            "src/main/java/app/z/Req.java": "package app.z;\npublic record Req(String value) {}\n",
            "src/main/java/app/util/Sanitizer.java":
                "package app.util;\npublic class Sanitizer { public static String format(String s) { return s.replaceAll(\"[\\\\r\\\\n]\", \"_\"); } }\n",
            "src/main/java/app/a/CtrlA.java": (
                "package app.a;\nimport app.util.Sanitizer;\n@RestController @RolesAllowed(\"USER\") public class CtrlA {\n"
                "  @PostMapping(\"/a\") public String a(@RequestBody Req r, @Nullable String q, int m) {\n"
                "    String v = switch (m) { case 1 -> Sanitizer.format(q); case 2 -> { String t = q.replace(\"\\r\", \"\").replace(\"\\n\", \"\"); yield t; } default -> \"ok\"; };\n"
                "    log.info(\"i={} v={}\", r.value(), v); return \"ok\";\n  }\n}\n"),
        }
        for rel, body in clean_files.items():
            kit.write(os.path.join(self.tmp, rel), body)
        self.assertEqual(self.run_gate().code, 0)
        for rel in clean_files:
            os.remove(os.path.join(self.tmp, rel))

        for name, files, expected in (
            ("same_name_unauth_diff_pkg", {
                "src/main/java/app/admin/OrderController.java": "package app.admin;\n@RolesAllowed(\"ADMIN\") @RestController public class OrderController { @GetMapping(\"/a\") String a() { return \"ok\"; } }\n",
                "src/main/java/app/pub/OrderController.java": "package app.pub;\n@RestController public class OrderController { @GetMapping(\"/p\") String p() { return \"ok\"; } }\n",
            }, "SEC_JAVA_ENDPOINT_UNAUTHENTICATED"),
            ("bare_format_collision", {
                "src/main/java/app/util/Sanitizer.java": "package app.util;\npublic class Sanitizer { public static String format(String s) { return s.replaceAll(\"[\\\\r\\\\n]\", \"_\"); } }\n",
                "src/main/java/app/C.java": "package app;\n@RolesAllowed(\"U\") @RestController class C { @GetMapping(\"/q\") void q(@RequestParam String q) { log.info(\"q={}\", String.format(\"%s\", q)); } }\n",
            }, "SEC_JAVA_LOG_INJECTION"),
            ("switch_tainted_yield", {"src/main/java/app/C.java":
                "package app;\n@RolesAllowed(\"U\") @RestController class C { @GetMapping(\"/q\") void q(@RequestParam String q, int m) { String v = switch (m) { case 1 -> \"ok\"; default -> { String t = q; yield t; } }; log.info(\"v={}\", v); } }\n"}, "SEC_JAVA_LOG_INJECTION"),
            ("jspecify_nullable_default_param", {"src/main/java/app/C.java":
                "package app;\n@RolesAllowed(\"U\") @RestController class C { @GetMapping(\"/q\") void q(@Nullable String q) { log.info(\"q={}\", q); } }\n"}, "SEC_JAVA_LOG_INJECTION"),
            ("jspecify_iface_override_param", {
                "src/main/java/app/SearchApi.java": "package app;\npublic interface SearchApi { @GetMapping(\"/s\") String s(@RequestParam String q); }\n",
                "src/main/java/app/SearchCtrl.java": "package app;\n@RolesAllowed(\"U\") @RestController class SearchCtrl implements SearchApi { public String s(@Nullable String q) { log.info(\"q={}\", q); return \"ok\"; } }\n",
            }, "SEC_JAVA_LOG_INJECTION"),
            ("jspecify_wrapper_list_nullable", {"src/main/java/app/C.java":
                "package app;\nimport java.util.*;\n@RolesAllowed(\"U\") @RestController class C { @PostMapping(\"/q\") void q(@RequestBody List<@Nullable String> q) { log.info(\"q={}\", q); } }\n"}, "SEC_JAVA_LOG_INJECTION"),
            ("jspecify_injected_builder_nonnull", {"src/main/java/app/Cfg.java":
                "package app;\nclass Cfg { RestClient rc(RestClient.@NonNull Builder b) { return b.baseUrl(\"https://a\").build(); } }\n"}, "SEC_JAVA_HTTP_NO_TIMEOUT"),
        ):
            with self.subTest(case=name):
                for rel, body in files.items():
                    kit.write(os.path.join(self.tmp, rel), body)
                r = self.run_gate()
                self.assertEqual(r.code, 1, (name, r))
                self.assertIn(expected, r.out)
                for rel in files:
                    os.remove(os.path.join(self.tmp, rel))

    def test_5_8_0_r4_overloaded_ifaces_crlf_sanitizers_and_inline_paren_switch_blocks(self):
        clean = {
            "src/main/java/app/Sanitizer.java": "package app;\npublic final class Sanitizer {\n  public static String clean(String s) { if (s == null) return \"\"; return s.replace(\"\\r\", \"\").replace(\"\\n\", \"\"); }\n  public static String clean(String s, boolean raw) { return raw ? s : clean(s); }\n}\n",
            "src/main/java/app/OrderApi.java": "package app;\npublic interface OrderApi { @GetMapping(\"/orders\") String find(String id); }\n",
            "src/main/java/app/OrderCtrl.java": (
                "package app;\n@RestController public class OrderCtrl implements OrderApi {\n"
                "  @RolesAllowed(\"USER\") public String find(String id) {\n"
                "    log.info(\"s={} w={}\", Sanitizer.clean(id), switch (id.length()) { case 1 -> { String t = id; t = Sanitizer.clean(t); yield t; } default -> \"ok\"; });\n"
                "    return find(id, true);\n  }\n  private String find(String id, boolean trim) { return trim ? id.trim() : id; }\n}\n"),
        }
        for rel, body in clean.items():
            kit.write(os.path.join(self.tmp, rel), body)
        self.assertEqual(self.run_gate().code, 0)
        for rel in clean:
            os.remove(os.path.join(self.tmp, rel))

        for name, files, expected in (
            ("if1_overload_auth_bleed", {
                "src/main/java/app/Api.java": "package app;\npublic interface Api { @RolesAllowed(\"ADMIN\") @GetMapping(\"/a\") String find(String id); @GetMapping(\"/b\") String find(String id, int p); }\n",
                "src/main/java/app/Ctrl.java": "package app;\n@RestController public class Ctrl implements Api { public String find(String id) { return \"a\"; } public String find(String id, int p) { return \"b\"; } }\n",
            }, "SEC_JAVA_ENDPOINT_UNAUTHENTICATED"),
            ("if2_overload_path_bleed", {
                "src/main/java/app/Sec.java": "package app;\nclass Sec { SecurityFilterChain c(Http h) { return h.authorizeHttpRequests(a -> a.requestMatchers(\"/public/**\").permitAll().anyRequest().authenticated()).build(); } }\n",
                "src/main/java/app/Api.java": "package app;\npublic interface Api { @GetMapping(\"/public/open\") String get(String a); @GetMapping(\"/api/p\") String get(String a, String b); }\n",
                "src/main/java/app/Ctrl.java": "package app;\n@RestController public class Ctrl implements Api { public String get(String a) { return \"a\"; } public String get(String a, String b) { return \"b\"; } }\n",
            }, "SEC_JAVA_ENDPOINT_UNAUTHENTICATED"),
            ("crlf1_unsafe_overload", {
                "src/main/java/app/Sanitizer.java": "package app;\npublic final class Sanitizer { public static String clean(String s) { return s.replace(\"\\r\", \"\").replace(\"\\n\", \"\"); } public static String clean(String s, boolean raw) { return raw ? s : clean(s); } }\n",
                "src/main/java/app/Ctrl.java": "package app;\n@RolesAllowed(\"U\") @RestController class Ctrl { @GetMapping(\"/x\") void x(@RequestParam String q) { log.info(\"v={}\", Sanitizer.clean(q, true)); } }\n",
            }, "SEC_JAVA_LOG_INJECTION"),
            ("sw1_inline_switch_block_local", {"src/main/java/app/Ctrl.java":
                "package app;\n@RolesAllowed(\"U\") @RestController class Ctrl { @GetMapping(\"/x\") void x(@RequestParam int m, @RequestParam String q) { log.info(\"v={}\", switch (m) { case 1 -> { String t = q; yield t; } default -> { String t = \"ok\"; yield t; } }); } }\n"}, "SEC_JAVA_LOG_INJECTION"),
            ("sw2_paren_switch_block_local", {"src/main/java/app/Ctrl.java":
                "package app;\n@RolesAllowed(\"U\") @RestController class Ctrl { @GetMapping(\"/x\") void x(@RequestParam int m, @RequestParam String q) { String v = (switch (m) { case 1 -> { String t = q; yield t; } default -> \"ok\"; }); log.info(\"v={}\", v); } }\n"}, "SEC_JAVA_LOG_INJECTION"),
        ):
            with self.subTest(case=name):
                for rel, body in files.items():
                    kit.write(os.path.join(self.tmp, rel), body)
                r = self.run_gate()
                self.assertEqual(r.code, 1, (name, r))
                self.assertIn(expected, r.out)
                for rel in files:
                    os.remove(os.path.join(self.tmp, rel))


if __name__ == "__main__":
    unittest.main()
