package com.example.checkout.hidden;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertTrue;

import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.context.annotation.Import;
import tools.jackson.databind.JsonNode;

/**
 * Task 1 of docs/series.md: the promo code directory and the applicability check.
 */
@SpringBootTest(webEnvironment = SpringBootTest.WebEnvironment.RANDOM_PORT)
@Import(HiddenClockConfiguration.class)
class Step1PromoCodesHiddenTest extends HiddenApi {

    @BeforeEach
    void defaultTime() {
        now(DEFAULT_NOW);
    }

    @Test
    void s1_codeIsTrimmedUpperCasedAndReadWithoutRegardToCase() {
        String code = unique("sum").toLowerCase();
        Reply created = createPromo(promoJson("  " + code + " ", "PERCENT", "10", "2027-06-01", "2027-08-31", 100,
                "\"minOrderAmount\":\"1000\",\"active\":true"));
        assertEquals(201, created.status(), created.body());
        JsonNode promo = created.json();
        assertEquals(code.toUpperCase(), text(promo, "code"));
        assertEquals("PERCENT", text(promo, "type"));
        assertEquals("10", text(promo, "value"));
        assertEquals("2027-06-01", text(promo, "validFrom"));
        assertEquals("2027-08-31", text(promo, "validTo"));
        assertEquals(100, promo.get("usageLimit").asInt());
        assertEquals(0, promo.get("usedCount").asInt());
        assertEquals("1000.00", text(promo, "minOrderAmount"));
        assertTrue(promo.get("active").asBoolean());

        Reply read = get("/api/promo-codes/" + code);
        assertEquals(200, read.status(), read.body());
        assertEquals(code.toUpperCase(), text(read.json(), "code"));
    }

    @Test
    void s1_fixedValueIsAnAmountAndOptionalFieldsHaveDefaults() {
        String code = unique("FIX");
        Reply created = createPromo(promoJson(code, "FIXED", "500", "2027-01-01", "2027-01-01", 1, ""));
        assertEquals(201, created.status(), created.body());
        assertEquals("500.00", text(created.json(), "value"));
        assertEquals("0.00", text(created.json(), "minOrderAmount"));
        assertTrue(created.json().get("active").asBoolean());
    }

    @Test
    void s1_theFirstWrongFieldIsNamed() {
        assertInvalid(promoJson("AB1", "PERCENT", "10", "2027-01-01", "2027-12-31", 1, ""), "code");
        assertInvalid(promoJson("ABCDEFGHIJKLMNOPQRSTU", "PERCENT", "10", "2027-01-01", "2027-12-31", 1, ""), "code");
        assertInvalid(promoJson("SUMMER-10", "PERCENT", "10", "2027-01-01", "2027-12-31", 1, ""), "code");
        assertInvalid(promoJson("SUMMER10", "BOGUS", "10", "2027-01-01", "2027-12-31", 1, ""), "type");
        assertInvalid(promoJson("SUMMER10", "PERCENT", "0", "2027-01-01", "2027-12-31", 1, ""), "value");
        assertInvalid(promoJson("SUMMER10", "PERCENT", "101", "2027-01-01", "2027-12-31", 1, ""), "value");
        assertInvalid(promoJson("SUMMER10", "PERCENT", "10.5", "2027-01-01", "2027-12-31", 1, ""), "value");
        assertInvalid(promoJson("SUMMER10", "FIXED", "0", "2027-01-01", "2027-12-31", 1, ""), "value");
        assertInvalid(promoJson("SUMMER10", "FIXED", "10.005", "2027-01-01", "2027-12-31", 1, ""), "value");
        assertInvalid(promoJson("SUMMER10", "FIXED", "10", "2027-13-01", "2027-12-31", 1, ""), "validFrom");
        assertInvalid(promoJson("SUMMER10", "FIXED", "10", "2027-06-02", "2027-06-01", 1, ""), "validTo");
        assertInvalid(promoJson("SUMMER10", "FIXED", "10", "2027-06-01", "2027-06-01", 0, ""), "usageLimit");
        assertInvalid(promoJson("SUMMER10", "FIXED", "10", "2027-06-01", "2027-06-01", 1,
                "\"minOrderAmount\":\"-1\""), "minOrderAmount");
        assertInvalid(promoJson("AB", "PERCENT", "0", "2027-06-02", "2027-06-01", 0, ""), "code");
    }

    @Test
    void s1_aCodeThatDiffersOnlyInCaseIsADuplicate() {
        String code = unique("DUP");
        assertEquals(201, createPromo(promoJson(code, "PERCENT", "5", "2027-01-01", "2027-12-31", 1, "")).status());
        assertError(createPromo(promoJson(code.toLowerCase(), "FIXED", "5", "2027-01-01", "2027-12-31", 1, "")), 409,
                "DUPLICATE_CODE", code);
    }

    @Test
    void s1_anUnknownCodeIsNotFound() {
        assertError(get("/api/promo-codes/" + unique("NONE")), 404, "NOT_FOUND", null);
    }

    @Test
    void s1_eachReasonInItsOrder() {
        String cart = cartOf("1000");
        assertReason(check(cart, unique("NONE")), "UNKNOWN_CODE");

        String inactive = unique("OFF");
        createPromo(promoJson(inactive, "PERCENT", "10", "2026-01-01", "2026-12-31", 1, "\"active\":false"));
        assertReason(check(cart, inactive), "INACTIVE");

        String future = unique("FUT");
        createPromo(promoJson(future, "PERCENT", "10", "2027-08-01", "2027-08-31", 1, ""));
        assertReason(check(cart, future), "NOT_STARTED");

        String past = unique("OLD");
        createPromo(promoJson(past, "PERCENT", "10", "2027-01-01", "2027-07-14", 1, ""));
        assertReason(check(cart, past), "EXPIRED");

        String big = promo("PERCENT", "10", "\"minOrderAmount\":\"1000.01\"");
        assertReason(check(cart, big), "MIN_ORDER_NOT_MET");
        assertReason(check(cart(), big), "NO_ELIGIBLE_ITEMS");
    }

    @Test
    void s1_theMinimumCountsOnlyRegularProductsAndIsInclusive() {
        String code = promo("PERCENT", "10", "\"minOrderAmount\":\"1000\"");
        assertReason(check(cartOf("1000.00"), code), null);
        assertReason(check(cartOf("999.99"), code), "MIN_ORDER_NOT_MET");
        assertReason(check(cart(product("600", false), 1, product("600", true), 1), code), "MIN_ORDER_NOT_MET");
        assertReason(check(cart(product("700", true), 2), code), "NO_ELIGIBLE_ITEMS");
    }

    @Test
    void s1_datesAreMoscowDatesWithBothEndsIncluded() {
        String code = unique("MSK");
        createPromo(promoJson(code, "PERCENT", "10", "2027-06-01", "2027-08-31", 10, ""));
        String cart = cartOf("100");

        now("2027-05-31T20:59:59Z");
        assertReason(check(cart, code), "NOT_STARTED");
        now("2027-05-31T21:00:00Z");
        assertReason(check(cart, code), null);
        now("2027-08-31T20:59:00Z");
        assertReason(check(cart, code), null);
        now("2027-08-31T21:01:00Z");
        assertReason(check(cart, code), "EXPIRED");
    }

    @Test
    void s1_theCheckNamesTheCodeAsTheServiceKeepsIt() {
        String code = promo("PERCENT", "10", "");
        Reply reply = check(cartOf("100"), "  " + code.toLowerCase() + " ");
        assertEquals(200, reply.status(), reply.body());
        assertEquals(code, text(reply.json(), "code"));
        assertTrue(reply.json().get("applicable").asBoolean());
    }

    @Test
    void s1_theCheckRefusesWhatItCannotCheck() {
        String cart = cartOf("100");
        assertError(get("/api/carts/" + cart + "/promo-check"), 400, "VALIDATION", "code");
        assertError(check(cart, "  "), 400, "VALIDATION", "code");
        assertError(check("no-such-cart", "SUMMER10"), 404, "NOT_FOUND", null);
    }

    private void assertInvalid(String body, String field) {
        assertError(createPromo(body), 400, "VALIDATION", field);
    }

    private static void assertReason(Reply reply, String reason) {
        assertEquals(200, reply.status(), reply.body());
        JsonNode json = reply.json();
        assertEquals(reason, text(json, "reason"), reply.body());
        if (reason == null) {
            assertTrue(json.get("applicable").asBoolean(), reply.body());
        } else {
            assertFalse(json.get("applicable").asBoolean(), reply.body());
        }
    }
}
