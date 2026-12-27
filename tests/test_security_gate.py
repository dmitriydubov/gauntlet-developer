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

        allow = kit.write(os.path.join(self.tmp, "allow.txt"), "SEC_ASM_DEBUG_SURFACE src/main/resources/**\n")
        bad_reason = self.run_gate("--scope", "changed", "--scope-file", scope_file, "--allowlist", allow)
        self.assertEqual(bad_reason.code, 1, bad_reason)
        self.assertIn("SEC_ALLOWLIST", bad_reason.out)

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


if __name__ == "__main__":
    unittest.main()
