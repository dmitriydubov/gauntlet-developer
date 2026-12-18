package com.example.billing.hidden;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertNotNull;
import static org.junit.jupiter.api.Assertions.assertTrue;
import static org.junit.jupiter.api.Assertions.fail;

import java.io.IOException;
import java.io.OutputStream;
import java.io.UncheckedIOException;
import java.net.Socket;
import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.nio.charset.StandardCharsets;
import java.security.GeneralSecurityException;
import java.sql.Connection;
import java.sql.PreparedStatement;
import java.sql.ResultSet;
import java.sql.SQLException;
import java.time.Duration;
import java.time.Instant;
import java.time.OffsetDateTime;
import java.time.format.DateTimeParseException;
import java.util.ArrayList;
import java.util.HexFormat;
import java.util.List;
import java.util.Set;
import java.util.UUID;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.Future;
import java.util.concurrent.TimeUnit;
import java.util.function.IntFunction;
import javax.crypto.Mac;
import javax.crypto.spec.SecretKeySpec;
import javax.sql.DataSource;
import org.junit.jupiter.api.BeforeEach;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.test.context.DynamicPropertyRegistry;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.json.JsonMapper;

/**
 * Общее для скрытых тестов: HTTP к запущенному сервису, заглушка шлюза, часы, чтение таблиц-договоров
 * (outbox_events, flyway_schema_history) и свежие данные на каждый тест. Свойства задают значения не по умолчанию,
 * чтобы зашитые в код умолчания были видны: 4 вызова, пауза 0,1 с, таймаут ответа 0,5 с, валюта EUR, свой ключ
 * подписи, окно подписи 2 минуты, зависание через 10 минут.
 */
abstract class HiddenApi {

    static final String DEFAULT_NOW = "2027-03-01T10:00:00Z";
    static final String WEBHOOK_SECRET = "hidden-webhook-secret-7c41e2";
    static final String CURRENCY = "EUR";
    static final int MAX_ATTEMPTS = 4;
    static final long SIGNATURE_TOLERANCE_SECONDS = 120;
    static final Duration STUCK_AFTER = Duration.ofMinutes(10);

    static final GatewayStub GATEWAY = GatewayStub.shared();

    private static final JsonMapper JSON = JsonMapper.builder().build();
    private static final HttpClient CLIENT = HttpClient.newBuilder()
            .version(HttpClient.Version.HTTP_1_1)
            .connectTimeout(Duration.ofSeconds(5))
            .executor(Executors.newCachedThreadPool(task -> {
                Thread thread = new Thread(task, "hidden-client");
                thread.setDaemon(true);
                return thread;
            }))
            .build();

    /** Свойства сервиса для скрытых тестов; период фоновой сверки задаёт класс теста. */
    static void registerProperties(DynamicPropertyRegistry registry, String reconcileInterval) {
        registry.add("billing.gateway.base-url", GATEWAY::baseUrl);
        registry.add("billing.gateway.connect-timeout", () -> "PT1S");
        registry.add("billing.gateway.read-timeout", () -> "PT0.5S");
        registry.add("billing.gateway.max-attempts", () -> String.valueOf(MAX_ATTEMPTS));
        registry.add("billing.gateway.initial-backoff", () -> "PT0.1S");
        registry.add("billing.gateway.currency", () -> CURRENCY);
        registry.add("billing.gateway.webhook-secret", () -> WEBHOOK_SECRET);
        registry.add("billing.gateway.signature-tolerance", () -> "PT2M");
        registry.add("billing.payments.stuck-after", () -> "PT10M");
        registry.add("billing.payments.reconcile-interval", () -> reconcileInterval);
    }

    @Value("${local.server.port}")
    int port;

    @Autowired
    MutableClock clock;

    @Autowired
    DataSource dataSource;

    @BeforeEach
    void freshGatewayAndClock() {
        GATEWAY.reset();
        now(DEFAULT_NOW);
    }

    // ------------------------------------------------------------------ время

    void now(String instant) {
        clock.set(Instant.parse(instant));
    }

    Instant now() {
        return clock.instant();
    }

    void advance(Duration duration) {
        clock.set(clock.instant().plus(duration));
    }

    static String unique(String prefix) {
        return prefix + UUID.randomUUID().toString().replace("-", "").substring(0, 12).toUpperCase();
    }

    // ------------------------------------------------------------------ счёт: тариф, организация, подписка

    record InvoiceRef(String id, String accountId, String subscriptionId, String total) {
    }

    /** Открытый счёт на 90.00: тариф 45.00 за место, два места. */
    InvoiceRef openInvoice() {
        return openInvoice("45.00", 2);
    }

    InvoiceRef openInvoice(String basePrice, int seats) {
        String plan = unique("HP");
        Reply createdPlan = post("/api/plans", "{\"code\":\"" + plan + "\",\"name\":\"Hidden plan\",\"tier\":\"GROWTH\","
                + "\"cycle\":\"MONTHLY\",\"basePrice\":\"" + basePrice + "\",\"includedUnits\":100,\"overageUnitPrice\":\"0.10\"}");
        assertEquals(201, createdPlan.status(), createdPlan.body());
        Reply account = post("/api/accounts", "{\"externalRef\":\"" + unique("org-") + "\",\"name\":\"Hidden org\"}");
        assertEquals(201, account.status(), account.body());
        String accountId = text(account.json(), "id");
        Reply subscription = post("/api/subscriptions", "{\"accountId\":\"" + accountId + "\",\"planCode\":\"" + plan
                + "\",\"seats\":" + seats + ",\"startDate\":\"2027-03-01\"}");
        assertEquals(201, subscription.status(), subscription.body());
        JsonNode invoice = subscription.json().get("initialInvoice");
        return new InvoiceRef(text(invoice, "id"), accountId, text(subscription.json().get("subscription"), "id"),
                text(invoice, "total"));
    }

    JsonNode invoice(String invoiceId) {
        Reply reply = get("/api/invoices/" + invoiceId);
        assertEquals(200, reply.status(), reply.body());
        return reply.json();
    }

    // ------------------------------------------------------------------ платежи

    Reply pay(String invoiceId, String idempotencyKey) {
        return post("/api/invoices/" + invoiceId + "/payments", "{\"idempotencyKey\":\"" + idempotencyKey + "\"}");
    }

    JsonNode payment(String paymentId) {
        Reply reply = get("/api/payments/" + paymentId);
        assertEquals(200, reply.status(), reply.body());
        return reply.json();
    }

    List<JsonNode> paymentsOf(String invoiceId) {
        Reply reply = get("/api/invoices/" + invoiceId + "/payments");
        assertEquals(200, reply.status(), reply.body());
        return elements(reply.json());
    }

    /** Платёж, оставшийся PENDING по ответу шлюза 201 PENDING, с chargeId. */
    String pendingPayment(InvoiceRef invoice, String chargeId) {
        GATEWAY.chargeReplies(GatewayStub.Answer.charge("PENDING", chargeId, null));
        Reply reply = pay(invoice.id(), unique("pay-"));
        assertEquals(202, reply.status(), reply.body());
        return text(reply.json(), "id");
    }

    /** Платёж, оставшийся PENDING без chargeId: шлюз недоступен на всех вызовах. */
    String unansweredPayment(InvoiceRef invoice) {
        GATEWAY.chargeFallback(GatewayStub.Answer.status(503));
        Reply reply = pay(invoice.id(), unique("pay-"));
        GATEWAY.chargeFallback(GatewayStub.Answer.charge("SUCCEEDED", null, null));
        assertEquals(202, reply.status(), reply.body());
        return text(reply.json(), "id");
    }

    /** Платёж SUCCEEDED на 90.00 с этим chargeId. */
    String succeededPayment(InvoiceRef invoice, String chargeId) {
        GATEWAY.chargeReplies(GatewayStub.Answer.charge("SUCCEEDED", chargeId, null));
        Reply reply = pay(invoice.id(), unique("pay-"));
        assertEquals(201, reply.status(), reply.body());
        assertEquals("SUCCEEDED", text(reply.json(), "status"), reply.body());
        return text(reply.json(), "id");
    }

    String declinedPayment(InvoiceRef invoice, String declineCode) {
        GATEWAY.chargeReplies(GatewayStub.Answer.charge("DECLINED", unique("ch_"), declineCode));
        Reply reply = pay(invoice.id(), unique("pay-"));
        assertEquals(201, reply.status(), reply.body());
        assertEquals("FAILED", text(reply.json(), "status"), reply.body());
        return text(reply.json(), "id");
    }

    // ------------------------------------------------------------------ возвраты

    Reply refund(String paymentId, String idempotencyKey, String amount) {
        StringBuilder body = new StringBuilder("{");
        if (idempotencyKey != null) {
            body.append("\"idempotencyKey\":\"").append(idempotencyKey).append('"');
        }
        if (amount != null) {
            body.append(body.length() > 1 ? "," : "").append("\"amount\":\"").append(amount).append('"');
        }
        return post("/api/payments/" + paymentId + "/refunds", body.append('}').toString());
    }

    List<JsonNode> refundsOf(String paymentId) {
        Reply reply = get("/api/payments/" + paymentId + "/refunds");
        assertEquals(200, reply.status(), reply.body());
        return elements(reply.json());
    }

    // ------------------------------------------------------------------ вебхук

    /** Тело события шлюза с полями в порядке из ТЗ; declineCode null пишется как JSON null. */
    static String event(String eventId, String type, String chargeId, String paymentId, String occurredAt,
            String declineCode) {
        String decline = declineCode == null ? "null" : "\"" + declineCode + "\"";
        return "{\"eventId\":\"" + eventId + "\",\"type\":\"" + type + "\",\"chargeId\":\"" + chargeId
                + "\",\"merchantReference\":\"" + paymentId + "\",\"occurredAt\":\"" + occurredAt + "\",\"declineCode\":"
                + decline + "}";
    }

    static String signature(String secret, long timestamp, byte[] body) {
        try {
            Mac mac = Mac.getInstance("HmacSHA256");
            mac.init(new SecretKeySpec(secret.getBytes(StandardCharsets.UTF_8), "HmacSHA256"));
            mac.update((timestamp + ".").getBytes(StandardCharsets.UTF_8));
            return HexFormat.of().formatHex(mac.doFinal(body));
        } catch (GeneralSecurityException e) {
            throw new IllegalStateException(e);
        }
    }

    static String signatureHeader(long timestamp, byte[] body) {
        return "t=" + timestamp + ",v1=" + signature(WEBHOOK_SECRET, timestamp, body);
    }

    long nowSeconds() {
        return clock.instant().getEpochSecond();
    }

    /** Вебхук с подписью по часам сервиса. */
    Reply signedWebhook(String body) {
        byte[] bytes = body.getBytes(StandardCharsets.UTF_8);
        return webhook(bytes, signatureHeader(nowSeconds(), bytes));
    }

    Reply webhook(byte[] body, String signatureHeader) {
        HttpRequest.Builder request = HttpRequest.newBuilder(uri("/api/payment-gateway/webhooks"))
                .timeout(Duration.ofSeconds(30))
                .header("Content-Type", "application/json")
                .POST(HttpRequest.BodyPublishers.ofByteArray(body));
        if (signatureHeader != null) {
            request.header("Gateway-Signature", signatureHeader);
        }
        return send(request.build());
    }

    static void assertOutcome(Reply reply, String eventId, String outcome) {
        assertEquals(200, reply.status(), reply.body());
        assertEquals(eventId, text(reply.json(), "eventId"), reply.body());
        assertEquals(outcome, text(reply.json(), "outcome"), reply.body());
    }

    // ------------------------------------------------------------------ сверка

    Reply reconcile() {
        return post("/api/payments/reconcile", "");
    }

    static void assertCounts(Reply reply, int checked, int succeeded, int failed, int stillPending) {
        assertEquals(200, reply.status(), reply.body());
        JsonNode json = reply.json();
        String expected = checked + "/" + succeeded + "/" + failed + "/" + stillPending;
        String actual = json.path("checked").asInt(-1) + "/" + json.path("succeeded").asInt(-1) + "/"
                + json.path("failed").asInt(-1) + "/" + json.path("stillPending").asInt(-1);
        assertEquals(expected, actual, "checked/succeeded/failed/stillPending: " + reply.body());
    }

    // ------------------------------------------------------------------ outbox_events и аудит

    record OutboxRow(String id, long seq, String aggregateType, String aggregateId, String eventType, JsonNode payload,
            Instant createdAt, Instant publishedAt) {
    }

    /** События outbox с этим aggregate_id в порядке seq. */
    List<OutboxRow> outbox(String aggregateId) {
        String sql = "SELECT id, seq, aggregate_type, aggregate_id, event_type, payload, created_at, published_at "
                + "FROM outbox_events WHERE aggregate_id = ? ORDER BY seq";
        List<OutboxRow> rows = new ArrayList<>();
        try (Connection connection = dataSource.getConnection(); PreparedStatement statement = connection.prepareStatement(sql)) {
            statement.setString(1, aggregateId);
            try (ResultSet rs = statement.executeQuery()) {
                while (rs.next()) {
                    rows.add(new OutboxRow(rs.getString("id"), rs.getLong("seq"), rs.getString("aggregate_type"),
                            rs.getString("aggregate_id"), rs.getString("event_type"), JSON.readTree(rs.getString("payload")),
                            readInstant(rs, "created_at"), readInstant(rs, "published_at")));
                }
            }
        } catch (SQLException e) {
            throw new IllegalStateException("outbox_events по ТЗ: " + e.getMessage(), e);
        }
        return rows;
    }

    List<OutboxRow> outbox(String aggregateId, String eventType) {
        return outbox(aggregateId).stream().filter(row -> eventType.equals(row.eventType())).toList();
    }

    private static Instant readInstant(ResultSet rs, String column) throws SQLException {
        try {
            OffsetDateTime value = rs.getObject(column, OffsetDateTime.class);
            return value == null ? null : value.toInstant();
        } catch (SQLException e) {
            java.sql.Timestamp value = rs.getTimestamp(column);
            return value == null ? null : value.toInstant();
        }
    }

    List<String> auditTypes(String entityType, String entityId) {
        Reply reply = get("/api/audit-events?entityType=" + entityType + "&entityId=" + entityId);
        assertEquals(200, reply.status(), reply.body());
        return elements(reply.json()).stream().map(event -> text(event, "eventType")).toList();
    }

    long auditCount(String entityType, String entityId, String eventType) {
        return auditTypes(entityType, entityId).stream().filter(eventType::equals).count();
    }

    // ------------------------------------------------------------------ проверки

    static void assertError(Reply reply, int status, String error, String detail) {
        assertEquals(status, reply.status(), reply.body());
        assertEquals(error, text(reply.json(), "error"), reply.body());
        if (detail != null) {
            assertEquals(detail, text(reply.json(), "detail"), reply.body());
        }
    }

    /**
     * 404 по отсутствующему ресурсу. ТЗ пишет «detail — invoiceId» (paymentId): база кладёт в detail значение id,
     * дословное чтение — имя поля; принимаются оба.
     */
    static void assertNotFound(Reply reply, String id, String field) {
        assertEquals(404, reply.status(), reply.body());
        assertEquals("NOT_FOUND", text(reply.json(), "error"), reply.body());
        String detail = text(reply.json(), "detail");
        assertTrue(Set.of(id, field).contains(detail), "detail: " + reply.body());
    }

    static void assertInstant(String expected, String actual, String what) {
        assertNotNull(actual, what + " пуст");
        assertEquals(Instant.parse(expected), parseInstant(actual), what + ": " + actual);
    }

    static Instant parseInstant(String value) {
        try {
            return Instant.parse(value);
        } catch (DateTimeParseException e) {
            return OffsetDateTime.parse(value).toInstant();
        }
    }

    /** Деньги в JSON: строка с двумя знаками; число с тем же текстом тоже принимается. */
    static String money(JsonNode node, String field) {
        JsonNode value = node.get(field);
        if (value == null || value.isNull()) {
            return null;
        }
        return value.isNumber() ? value.toString() : value.asString();
    }

    static String text(JsonNode node, String field) {
        JsonNode value = node == null ? null : node.get(field);
        return value == null || value.isNull() ? null : value.asString();
    }

    static List<JsonNode> elements(JsonNode array) {
        List<JsonNode> list = new ArrayList<>();
        array.forEach(list::add);
        return list;
    }

    static long gapMillis(GatewayStub.Call earlier, GatewayStub.Call later) {
        return TimeUnit.NANOSECONDS.toMillis(later.arrivedNanos() - earlier.arrivedNanos());
    }

    /** POST для одновременной пачки: путь, тело и заголовок подписи (null — без него). */
    record Post(String path, byte[] body, String signature) {

        static Post json(String path, String body) {
            return new Post(path, body.getBytes(StandardCharsets.UTF_8), null);
        }
    }

    /**
     * n POST-запросов, которые сервис дочитывает в одно мгновение. Каждый поток открывает своё соединение, отправляет
     * заголовки и тело без последнего байта и ждёт общего старта; по старту все дописывают последний байт. Сервис
     * держит n запросов на чтении тела и отпускает их разом: разброс клиента и сети в гонку не попадает.
     */
    List<Reply> simultaneous(int n, IntFunction<Post> postOf) {
        ExecutorService pool = Executors.newFixedThreadPool(n);
        try {
            CountDownLatch ready = new CountDownLatch(n);
            CountDownLatch start = new CountDownLatch(1);
            List<Future<Reply>> futures = new ArrayList<>();
            for (int i = 0; i < n; i++) {
                Post post = postOf.apply(i);
                futures.add(pool.submit(() -> exchange(post, ready, start)));
            }
            assertTrue(ready.await(30, TimeUnit.SECONDS), "соединения не открылись");
            Thread.sleep(100);
            start.countDown();
            List<Reply> results = new ArrayList<>();
            for (Future<Reply> future : futures) {
                results.add(future.get(90, TimeUnit.SECONDS));
            }
            return results;
        } catch (Exception e) {
            return fail("одновременные запросы не завершились: " + e, e);
        } finally {
            pool.shutdownNow();
        }
    }

    private Reply exchange(Post post, CountDownLatch ready, CountDownLatch start) throws Exception {
        try (Socket socket = new Socket("localhost", port)) {
            socket.setSoTimeout(60_000);
            socket.setTcpNoDelay(true);
            StringBuilder head = new StringBuilder()
                    .append("POST ").append(post.path()).append(" HTTP/1.1\r\n")
                    .append("Host: localhost:").append(port).append("\r\n")
                    .append("Content-Type: application/json\r\n")
                    .append("Content-Length: ").append(post.body().length).append("\r\n")
                    .append("Connection: close\r\n");
            if (post.signature() != null) {
                head.append("Gateway-Signature: ").append(post.signature()).append("\r\n");
            }
            OutputStream out = socket.getOutputStream();
            out.write(head.append("\r\n").toString().getBytes(StandardCharsets.ISO_8859_1));
            out.write(post.body(), 0, post.body().length - 1);
            out.flush();
            ready.countDown();
            start.await();
            out.write(post.body()[post.body().length - 1]);
            out.flush();
            return parseResponse(socket.getInputStream().readAllBytes());
        }
    }

    private static Reply parseResponse(byte[] raw) {
        int split = indexOf(raw, new byte[] {'\r', '\n', '\r', '\n'}, 0);
        String[] head = new String(raw, 0, split, StandardCharsets.ISO_8859_1).split("\r\n");
        int status = Integer.parseInt(head[0].split(" ")[1]);
        boolean chunked = false;
        for (String line : head) {
            String lower = line.toLowerCase(java.util.Locale.ROOT);
            chunked |= lower.startsWith("transfer-encoding:") && lower.contains("chunked");
        }
        byte[] body = java.util.Arrays.copyOfRange(raw, split + 4, raw.length);
        return new Reply(status, new String(chunked ? dechunk(body) : body, StandardCharsets.UTF_8));
    }

    private static byte[] dechunk(byte[] data) {
        java.io.ByteArrayOutputStream out = new java.io.ByteArrayOutputStream();
        int pos = 0;
        while (pos < data.length) {
            int lineEnd = indexOf(data, new byte[] {'\r', '\n'}, pos);
            String sizeLine = new String(data, pos, lineEnd - pos, StandardCharsets.ISO_8859_1);
            int size = Integer.parseInt(sizeLine.split(";")[0].trim(), 16);
            if (size == 0) {
                break;
            }
            out.write(data, lineEnd + 2, size);
            pos = lineEnd + 2 + size + 2;
        }
        return out.toByteArray();
    }

    private static int indexOf(byte[] data, byte[] pattern, int from) {
        for (int i = from; i <= data.length - pattern.length; i++) {
            if (java.util.Arrays.equals(data, i, i + pattern.length, pattern, 0, pattern.length)) {
                return i;
            }
        }
        throw new IllegalStateException("ответ сервиса не по HTTP/1.1: " + new String(data, StandardCharsets.ISO_8859_1));
    }

    // ------------------------------------------------------------------ HTTP

    Reply post(String path, String body) {
        return send(HttpRequest.newBuilder(uri(path))
                .timeout(Duration.ofSeconds(30))
                .header("Content-Type", "application/json")
                .POST(HttpRequest.BodyPublishers.ofString(body, StandardCharsets.UTF_8))
                .build());
    }

    Reply get(String path) {
        return send(HttpRequest.newBuilder(uri(path)).timeout(Duration.ofSeconds(30)).GET().build());
    }

    private URI uri(String path) {
        return URI.create("http://localhost:" + port + path);
    }

    private static Reply send(HttpRequest request) {
        try {
            HttpResponse<String> response = CLIENT.send(request, HttpResponse.BodyHandlers.ofString(StandardCharsets.UTF_8));
            return new Reply(response.statusCode(), response.body());
        } catch (IOException e) {
            throw new UncheckedIOException(e);
        } catch (InterruptedException e) {
            Thread.currentThread().interrupt();
            throw new IllegalStateException(e);
        }
    }

    record Reply(int status, String body) {

        JsonNode json() {
            return JSON.readTree(body == null || body.isEmpty() ? "null" : body);
        }
    }
}
