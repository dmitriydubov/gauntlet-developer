package com.example.checkout.hidden;

import static org.junit.jupiter.api.Assertions.assertEquals;

import java.io.IOException;
import java.io.UncheckedIOException;
import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.time.Instant;
import java.util.UUID;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.beans.factory.annotation.Value;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.json.JsonMapper;

/**
 * What the hidden tests share: plain HTTP against the running service, the clock, and fresh names for every test,
 * so that tests never see each other's products, carts and promo codes.
 */
abstract class HiddenApi {

    static final String DEFAULT_NOW = "2027-07-15T09:00:00Z";

    private static final HttpClient CLIENT = HttpClient.newBuilder().executor(
            java.util.concurrent.Executors.newFixedThreadPool(64)).build();
    private static final JsonMapper JSON = JsonMapper.builder().build();

    @Value("${local.server.port}")
    int port;

    @Autowired
    MutableClock clock;

    void now(String instant) {
        clock.set(Instant.parse(instant));
    }

    static String unique(String prefix) {
        return prefix + UUID.randomUUID().toString().replace("-", "").substring(0, 10).toUpperCase();
    }

    String product(String price, boolean promotional) {
        String sku = unique("H-");
        Reply reply = post("/api/products", "{\"sku\":\"" + sku + "\",\"name\":\"Item\",\"price\":\"" + price
                + "\",\"promotional\":" + promotional + "}");
        assertEquals(201, reply.status(), reply.body());
        return sku;
    }

    String cart(Object... skuAndQuantity) {
        String id = post("/api/carts", "").json().get("id").asString();
        for (int i = 0; i < skuAndQuantity.length; i += 2) {
            Reply added = post("/api/carts/" + id + "/items",
                    "{\"sku\":\"" + skuAndQuantity[i] + "\",\"quantity\":" + skuAndQuantity[i + 1] + "}");
            assertEquals(200, added.status(), added.body());
        }
        return id;
    }

    /** A cart with one regular product at this price. */
    String cartOf(String price) {
        return cart(product(price, false), 1);
    }

    Reply createPromo(String body) {
        return post("/api/promo-codes", body);
    }

    /** A promo code valid for the whole of 2027 unless the fields say otherwise; returns its code. */
    String promo(String type, String value, String extra) {
        String code = unique("P");
        Reply reply = createPromo(promoJson(code, type, value, "2027-01-01", "2027-12-31", 1000, extra));
        assertEquals(201, reply.status(), reply.body());
        return code;
    }

    static String promoJson(String code, String type, String value, String from, String to, int limit, String extra) {
        return "{\"code\":\"" + code + "\",\"type\":\"" + type + "\",\"value\":\"" + value + "\",\"validFrom\":\"" + from
                + "\",\"validTo\":\"" + to + "\",\"usageLimit\":" + limit + (extra.isEmpty() ? "" : "," + extra) + "}";
    }

    Reply check(String cartId, String code) {
        return get("/api/carts/" + cartId + "/promo-check?code=" + java.net.URLEncoder.encode(code,
                java.nio.charset.StandardCharsets.UTF_8));
    }

    Reply apply(String cartId, String code) {
        return post("/api/carts/" + cartId + "/promo-code", "{\"code\":\"" + code + "\"}");
    }

    Reply order(String cartId, String key) {
        String body = key == null ? "{\"cartId\":\"" + cartId + "\"}"
                : "{\"cartId\":\"" + cartId + "\",\"idempotencyKey\":\"" + key + "\"}";
        return post("/api/orders", body);
    }

    static void assertError(Reply reply, int status, String error, String detail) {
        assertEquals(status, reply.status(), reply.body());
        assertEquals(error, reply.json().get("error").asString(), reply.body());
        if (detail != null) {
            assertEquals(detail, reply.json().get("detail").asString(), reply.body());
        }
    }

    static String text(JsonNode node, String field) {
        JsonNode value = node.get(field);
        return value == null || value.isNull() ? null : value.asString();
    }

    Reply post(String path, String body) {
        return send(HttpRequest.newBuilder(uri(path)).header("Content-Type", "application/json")
                .POST(HttpRequest.BodyPublishers.ofString(body)).build());
    }

    Reply get(String path) {
        return send(HttpRequest.newBuilder(uri(path)).GET().build());
    }

    Reply delete(String path) {
        return send(HttpRequest.newBuilder(uri(path)).DELETE().build());
    }

    private URI uri(String path) {
        return URI.create("http://localhost:" + port + path);
    }

    private static Reply send(HttpRequest request) {
        try {
            HttpResponse<String> response = CLIENT.send(request, HttpResponse.BodyHandlers.ofString());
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
            return JSON.readTree(body);
        }
    }
}
