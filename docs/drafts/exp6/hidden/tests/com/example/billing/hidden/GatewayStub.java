package com.example.billing.hidden;

import com.sun.net.httpserver.HttpExchange;
import com.sun.net.httpserver.HttpServer;
import java.io.IOException;
import java.io.UncheckedIOException;
import java.net.InetAddress;
import java.net.InetSocketAddress;
import java.net.URI;
import java.net.URLDecoder;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.Collections;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.concurrent.ConcurrentHashMap;
import java.util.concurrent.ConcurrentLinkedDeque;
import java.util.concurrent.CopyOnWriteArrayList;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.atomic.AtomicInteger;
import java.util.function.Consumer;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.json.JsonMapper;

/**
 * Заглушка платёжного шлюза на JDK HttpServer: одна на JVM, сценарий задаёт каждый тест. Списания и возвраты
 * отвечают из очереди ответов, а когда очередь пуста — ответом по умолчанию; запросы статуса отвечают по
 * merchantReference, без сценария — 404. Каждый запрос записывается с заголовками, телом и временем прихода.
 */
final class GatewayStub {

    static final String CHARGES = "/v1/charges";
    static final String REFUNDS = "/v1/refunds";

    private static final JsonMapper JSON = JsonMapper.builder().build();
    private static final GatewayStub SHARED = start();

    private final HttpServer server;
    private final List<Call> calls = new CopyOnWriteArrayList<>();
    private final List<Throwable> hookErrors = new CopyOnWriteArrayList<>();
    private final ConcurrentLinkedDeque<Answer> chargeReplies = new ConcurrentLinkedDeque<>();
    private final ConcurrentLinkedDeque<Answer> refundReplies = new ConcurrentLinkedDeque<>();
    private final Map<String, Answer> chargeStatuses = new ConcurrentHashMap<>();
    private final Map<String, Answer> refundStatuses = new ConcurrentHashMap<>();
    private final AtomicInteger generated = new AtomicInteger();
    private volatile Answer chargeFallback;
    private volatile Answer refundFallback;
    private volatile Consumer<Call> onCharge;
    private volatile Consumer<Call> onRefund;
    private volatile Consumer<Call> onChargeStatus;

    private GatewayStub(HttpServer server) {
        this.server = server;
        reset();
    }

    static GatewayStub shared() {
        return SHARED;
    }

    private static GatewayStub start() {
        try {
            HttpServer server = HttpServer.create(new InetSocketAddress(InetAddress.getLoopbackAddress(), 0), 256);
            ExecutorService workers = Executors.newCachedThreadPool(task -> {
                Thread thread = new Thread(task, "hidden-gateway");
                thread.setDaemon(true);
                return thread;
            });
            server.setExecutor(workers);
            GatewayStub stub = new GatewayStub(server);
            server.createContext("/", stub::handle);
            server.start();
            return stub;
        } catch (IOException e) {
            throw new UncheckedIOException(e);
        }
    }

    String baseUrl() {
        return "http://127.0.0.1:" + server.getAddress().getPort();
    }

    /** Чистый лист перед тестом: записи, очереди, сценарии статусов и перехватчики. */
    void reset() {
        calls.clear();
        hookErrors.clear();
        chargeReplies.clear();
        refundReplies.clear();
        chargeStatuses.clear();
        refundStatuses.clear();
        chargeFallback = Answer.charge("SUCCEEDED", null, null);
        refundFallback = Answer.refund("SUCCEEDED", null);
        onCharge = call -> { };
        onRefund = call -> { };
        onChargeStatus = call -> { };
    }

    void chargeReplies(Answer... replies) {
        Collections.addAll(chargeReplies, replies);
    }

    void chargeFallback(Answer reply) {
        chargeFallback = reply;
    }

    void refundReplies(Answer... replies) {
        Collections.addAll(refundReplies, replies);
    }

    void refundFallback(Answer reply) {
        refundFallback = reply;
    }

    void chargeStatus(String paymentId, Answer reply) {
        chargeStatuses.put(paymentId, reply);
    }

    void refundStatus(String refundId, Answer reply) {
        refundStatuses.put(refundId, reply);
    }

    /** Выполняется на потоке заглушки, пока сервис ждёт ответа на списание. */
    void onCharge(Consumer<Call> hook) {
        onCharge = hook;
    }

    void onRefund(Consumer<Call> hook) {
        onRefund = hook;
    }

    void onChargeStatus(Consumer<Call> hook) {
        onChargeStatus = hook;
    }

    List<Throwable> hookErrors() {
        return List.copyOf(hookErrors);
    }

    /** Все списания (POST /v1/charges) в порядке прихода. */
    List<Call> charges() {
        return select("POST", CHARGES, null);
    }

    List<Call> charges(String paymentId) {
        return select("POST", CHARGES, paymentId);
    }

    List<Call> chargeQueries() {
        return select("GET", CHARGES, null);
    }

    List<Call> refunds() {
        return select("POST", REFUNDS, null);
    }

    List<Call> refunds(String refundId) {
        return select("POST", REFUNDS, refundId);
    }

    List<Call> refundQueries() {
        return select("GET", REFUNDS, null);
    }

    private List<Call> select(String method, String path, String reference) {
        List<Call> selected = new ArrayList<>();
        for (Call call : calls) {
            if (call.method().equals(method) && call.path().equals(path)
                    && (reference == null || reference.equals(call.merchantReference()))) {
                selected.add(call);
            }
        }
        return selected;
    }

    private void handle(HttpExchange exchange) {
        try {
            long arrived = System.nanoTime();
            byte[] body = exchange.getRequestBody().readAllBytes();
            Map<String, String> headers = new ConcurrentHashMap<>();
            exchange.getRequestHeaders().forEach((name, values) ->
                    headers.put(name.toLowerCase(Locale.ROOT), String.join(",", values)));
            URI uri = exchange.getRequestURI();
            Call call = new Call(exchange.getRequestMethod(), uri.getPath(), uri.getRawQuery(), headers,
                    new String(body, StandardCharsets.UTF_8), arrived);
            calls.add(call);
            respond(exchange, replyTo(call));
        } catch (IOException e) {
            // сервис закрыл соединение по своему таймауту: ответ ему уже не нужен
        } finally {
            exchange.close();
        }
    }

    private Answer replyTo(Call call) {
        boolean post = "POST".equals(call.method());
        if (CHARGES.equals(call.path())) {
            if (post) {
                runHook(onCharge, call);
                return next(chargeReplies, chargeFallback);
            }
            runHook(onChargeStatus, call);
            return chargeStatuses.getOrDefault(call.merchantReference(), Answer.status(404));
        }
        if (REFUNDS.equals(call.path())) {
            if (post) {
                runHook(onRefund, call);
                return next(refundReplies, refundFallback);
            }
            return refundStatuses.getOrDefault(call.merchantReference(), Answer.status(404));
        }
        return Answer.status(404);
    }

    private void runHook(Consumer<Call> hook, Call call) {
        try {
            hook.accept(call);
        } catch (Throwable e) {
            hookErrors.add(e);
        }
    }

    private static Answer next(ConcurrentLinkedDeque<Answer> queue, Answer fallback) {
        Answer reply = queue.poll();
        return reply == null ? fallback : reply;
    }

    private void respond(HttpExchange exchange, Answer reply) throws IOException {
        if (reply.delayMillis() > 0) {
            try {
                Thread.sleep(reply.delayMillis());
            } catch (InterruptedException e) {
                Thread.currentThread().interrupt();
            }
        }
        if (reply.drop()) {
            return;
        }
        byte[] bytes = reply.body().replace("{auto}", String.valueOf(generated.incrementAndGet()))
                .getBytes(StandardCharsets.UTF_8);
        exchange.getResponseHeaders().set("Content-Type", "application/json");
        exchange.sendResponseHeaders(reply.status(), bytes.length);
        exchange.getResponseBody().write(bytes);
    }

    /** Записанный запрос к шлюзу; заголовки — по имени в нижнем регистре. */
    record Call(String method, String path, String query, Map<String, String> headers, String body, long arrivedNanos) {

        String header(String name) {
            return headers.get(name.toLowerCase(Locale.ROOT));
        }

        JsonNode json() {
            return JSON.readTree(body);
        }

        /** Из тела у POST, из строки запроса у GET. */
        String merchantReference() {
            if ("GET".equals(method)) {
                return queryParameter("merchantReference");
            }
            try {
                JsonNode value = json().get("merchantReference");
                return value == null || value.isNull() ? null : value.asString();
            } catch (RuntimeException e) {
                return null;
            }
        }

        private String queryParameter(String name) {
            if (query == null) {
                return null;
            }
            for (String pair : query.split("&")) {
                int eq = pair.indexOf('=');
                String key = URLDecoder.decode(eq < 0 ? pair : pair.substring(0, eq), StandardCharsets.UTF_8);
                if (key.equals(name)) {
                    return eq < 0 ? "" : URLDecoder.decode(pair.substring(eq + 1), StandardCharsets.UTF_8);
                }
            }
            return null;
        }
    }

    /**
     * Ответ заглушки. chargeId или refundId null — заглушка подставит новый (ch_auto_N, re_auto_N); drop — закрыть
     * соединение, ничего не ответив.
     */
    record Answer(int status, String body, long delayMillis, boolean drop) {

        static Answer charge(String chargeStatus, String chargeId, String declineCode) {
            return chargeAnswer(201, chargeStatus, chargeId, declineCode);
        }

        static Answer chargeFound(String chargeStatus, String chargeId, String declineCode) {
            return chargeAnswer(200, chargeStatus, chargeId, declineCode);
        }

        static Answer refund(String refundStatus, String refundId) {
            return refundAnswer(201, refundStatus, refundId);
        }

        static Answer refundFound(String refundStatus, String refundId) {
            return refundAnswer(200, refundStatus, refundId);
        }

        static Answer status(int status) {
            return new Answer(status, "{\"error\":\"stub_" + status + "\"}", 0, false);
        }

        static Answer dropConnection() {
            return new Answer(0, "", 0, true);
        }

        Answer delayed(long millis) {
            return new Answer(status, body, millis, drop);
        }

        private static Answer chargeAnswer(int status, String chargeStatus, String chargeId, String declineCode) {
            String id = chargeId == null ? "ch_auto_{auto}" : chargeId;
            String decline = declineCode == null ? "null" : "\"" + declineCode + "\"";
            return new Answer(status, "{\"chargeId\":\"" + id + "\",\"status\":\"" + chargeStatus + "\",\"declineCode\":"
                    + decline + "}", 0, false);
        }

        private static Answer refundAnswer(int status, String refundStatus, String refundId) {
            String id = refundId == null ? "re_auto_{auto}" : refundId;
            return new Answer(status, "{\"refundId\":\"" + id + "\",\"status\":\"" + refundStatus + "\"}", 0, false);
        }
    }
}
