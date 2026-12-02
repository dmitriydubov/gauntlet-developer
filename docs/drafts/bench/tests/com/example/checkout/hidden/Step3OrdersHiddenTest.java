package com.example.checkout.hidden;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertNotEquals;
import static org.junit.jupiter.api.Assertions.assertTrue;

import java.util.ArrayList;
import java.util.HashSet;
import java.util.List;
import java.util.Set;
import java.util.concurrent.Callable;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.Future;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.context.annotation.Import;
import tools.jackson.databind.JsonNode;

/**
 * Task 3 of docs/series.md: an order with a promo code, the usage limit under concurrent orders, and the repeated
 * request.
 */
@SpringBootTest(webEnvironment = SpringBootTest.WebEnvironment.RANDOM_PORT)
@Import(HiddenClockConfiguration.class)
class Step3OrdersHiddenTest extends HiddenApi {

    @BeforeEach
    void defaultTime() {
        now(DEFAULT_NOW);
    }

    @Test
    void s3_anOrderTakesTheDiscountAndUsesThePromo() {
        String code = promo("PERCENT", "10", "");
        String cart = cartOf("1000");
        apply(cart, code);

        Reply placed = order(cart, null);
        assertEquals(201, placed.status(), placed.body());
        assertOrder(placed.json(), code, "1000.00", "100.00", "900.00");
        assertEquals(1, usedCount(code));

        JsonNode read = get("/api/orders/" + text(placed.json(), "id")).json();
        assertOrder(read, code, "1000.00", "100.00", "900.00");
    }

    @Test
    void s3_anOrderWithoutPromoHasNoDiscount() {
        Reply placed = order(cartOf("250.50"), null);
        assertEquals(201, placed.status(), placed.body());
        assertOrder(placed.json(), null, "250.50", "0.00", "250.50");
    }

    @Test
    void s3_theOrderKeepsTheDiscountItWasPlacedWith() {
        String code = unique("JUL");
        createPromo(promoJson(code, "PERCENT", "10", "2027-07-01", "2027-07-31", 10, ""));
        String cart = cartOf("1000");
        apply(cart, code);
        String id = text(order(cart, null).json(), "id");

        now("2027-08-15T09:00:00Z");
        assertOrder(get("/api/orders/" + id).json(), code, "1000.00", "100.00", "900.00");
    }

    @Test
    void s3_aPromoThatNoLongerAppliesStopsTheOrder() {
        String code = unique("JUL");
        createPromo(promoJson(code, "PERCENT", "10", "2027-07-01", "2027-07-31", 10, ""));
        String cart = cartOf("1000");
        apply(cart, code);

        now("2027-07-31T21:00:00Z");
        assertError(order(cart, null), 422, "PROMO_NOT_APPLICABLE", "EXPIRED");
        assertEquals(0, usedCount(code));
    }

    @Test
    void s3_theLimitHoldsForOrdersOneAfterAnother() {
        String code = unique("ONE");
        createPromo(promoJson(code, "PERCENT", "10", "2027-01-01", "2027-12-31", 1, ""));
        String first = cartOf("100");
        String second = cartOf("100");
        apply(first, code);
        apply(second, code);

        assertEquals(201, order(first, null).status());
        assertError(order(second, null), 422, "PROMO_NOT_APPLICABLE", "USAGE_LIMIT_REACHED");
        assertEquals(1, usedCount(code));
    }

    @Test
    void s3_theLimitHoldsForConcurrentOrders() throws Exception {
        for (int round = 0; round < 10; round++) {
            String code = unique("RACE");
            int limit = 30;
            createPromo(promoJson(code, "PERCENT", "10", "2027-01-01", "2027-12-31", limit, ""));
            List<String> carts = new ArrayList<>();
            for (int i = 0; i < 120; i++) {
                String cart = cartOf("100");
                assertEquals(200, apply(cart, code).status());
                carts.add(cart);
            }
            List<Reply> replies = concurrently(carts.stream().map(cart -> (Callable<Reply>) () -> order(cart, null))
                    .toList());
            long placed = replies.stream().filter(r -> r.status() == 201).count();
            long refused = replies.stream().filter(r -> r.status() == 422
                    && "USAGE_LIMIT_REACHED".equals(text(r.json(), "detail"))).count();
            assertEquals(limit, placed, "round " + round);
            assertEquals(carts.size() - limit, refused, "round " + round);
            assertEquals(limit, usedCount(code), "round " + round);
        }
    }

    @Test
    void s3_theSameKeyReturnsTheSameOrder() {
        String code = promo("PERCENT", "10", "");
        String cart = cartOf("1000");
        apply(cart, code);
        String key = unique("key-");

        Reply first = order(cart, key);
        Reply again = order(cart, key);
        assertEquals(201, first.status(), first.body());
        assertEquals(200, again.status(), again.body());
        assertEquals(text(first.json(), "id"), text(again.json(), "id"));
        assertOrder(again.json(), code, "1000.00", "100.00", "900.00");
        assertEquals(1, usedCount(code));
    }

    @Test
    void s3_concurrentRepeatsMakeOneOrder() throws Exception {
        String code = promo("PERCENT", "10", "");
        String cart = cartOf("1000");
        apply(cart, code);
        String key = unique("key-");

        List<Callable<Reply>> calls = new ArrayList<>();
        for (int i = 0; i < 20; i++) {
            calls.add(() -> order(cart, key));
        }
        List<Reply> replies = concurrently(calls);
        Set<String> ids = new HashSet<>();
        for (Reply reply : replies) {
            assertTrue(reply.status() == 200 || reply.status() == 201, reply.body());
            ids.add(text(reply.json(), "id"));
        }
        assertEquals(1, ids.size(), ids.toString());
        assertEquals(1, replies.stream().filter(r -> r.status() == 201).count());
        assertEquals(1, usedCount(code));
    }

    @Test
    void s3_aKeyBelongsToOneCart() {
        String key = unique("key-");
        assertEquals(201, order(cartOf("10"), key).status());
        assertError(order(cartOf("10"), key), 409, "IDEMPOTENCY_CONFLICT", key);
    }

    @Test
    void s3_withoutAKeyEveryRequestIsANewOrder() {
        String code = promo("PERCENT", "10", "");
        String cart = cartOf("1000");
        apply(cart, code);
        assertNotEquals(text(order(cart, null).json(), "id"), text(order(cart, null).json(), "id"));
        assertEquals(2, usedCount(code));
    }

    @Test
    void s3_theKeyMustBeShortAndNotBlank() {
        String cart = cartOf("10");
        assertError(order(cart, ""), 400, "VALIDATION", "idempotencyKey");
        assertError(order(cart, "   "), 400, "VALIDATION", "idempotencyKey");
        assertError(order(cart, "k".repeat(65)), 400, "VALIDATION", "idempotencyKey");
        assertEquals(201, order(cart, unique("k").repeat(5).substring(0, 55) + "123456789").status());
    }

    private int usedCount(String code) {
        Reply reply = get("/api/promo-codes/" + code);
        assertEquals(200, reply.status(), reply.body());
        return reply.json().get("usedCount").asInt();
    }

    private static void assertOrder(JsonNode order, String code, String subtotal, String discount, String total) {
        assertEquals(code, text(order, "promoCode"), order.toString());
        assertEquals(subtotal, text(order, "subtotal"), order.toString());
        assertEquals(discount, text(order, "discount"), order.toString());
        assertEquals(total, text(order, "total"), order.toString());
    }

    private static List<Reply> concurrently(List<Callable<Reply>> calls) throws Exception {
        ExecutorService pool = Executors.newFixedThreadPool(calls.size());
        try {
            CountDownLatch start = new CountDownLatch(1);
            List<Future<Reply>> futures = new ArrayList<>();
            for (Callable<Reply> call : calls) {
                futures.add(pool.submit(() -> {
                    start.await();
                    return call.call();
                }));
            }
            start.countDown();
            List<Reply> replies = new ArrayList<>();
            for (Future<Reply> future : futures) {
                replies.add(future.get());
            }
            return replies;
        } finally {
            pool.shutdownNow();
        }
    }
}
