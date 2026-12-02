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
 * Task 2 of docs/series.md: a promo code in the cart and its discount. The owner's answer to the contradiction of
 * the task (the 30 % cap against the sales example of 500 off 1 000) is that the cap holds: 30 % of the subtotal of
 * the whole cart.
 */
@SpringBootTest(webEnvironment = SpringBootTest.WebEnvironment.RANDOM_PORT)
@Import(HiddenClockConfiguration.class)
class Step2CartDiscountHiddenTest extends HiddenApi {

    @BeforeEach
    void defaultTime() {
        now(DEFAULT_NOW);
    }

    @Test
    void s2_aCartWithoutPromoShowsTheNewFields() {
        JsonNode empty = get("/api/carts/" + cart()).json();
        assertTotals(empty, "0.00", "0.00", "0.00", "0.00");
        assertTrue(empty.get("promo") == null || empty.get("promo").isNull(), empty.toString());

        JsonNode filled = get("/api/carts/" + cart(product("100", false), 1, product("50", true), 1)).json();
        assertTotals(filled, "150.00", "100.00", "0.00", "150.00");
    }

    @Test
    void s2_aPercentPromoGivesItsShare() {
        String code = promo("PERCENT", "10", "");
        Reply applied = apply(cartOf("1000"), code.toLowerCase());
        assertEquals(200, applied.status(), applied.body());
        JsonNode cart = applied.json();
        assertTotals(cart, "1000.00", "1000.00", "100.00", "900.00");
        JsonNode promo = cart.get("promo");
        assertEquals(code, text(promo, "code"));
        assertTrue(promo.get("applicable").asBoolean());
        assertEquals(null, text(promo, "reason"));
    }

    @Test
    void s2_kopecksAreRoundedHalfEven() {
        String code = promo("PERCENT", "10", "");
        assertTotals(apply(cartOf("100.25"), code).json(), "100.25", "100.25", "10.02", "90.23");
        assertTotals(apply(cartOf("100.35"), code).json(), "100.35", "100.35", "10.04", "90.31");
    }

    @Test
    void s2_promotionalProductsGetNoDiscount() {
        String code = promo("PERCENT", "10", "");
        String cart = cart(product("1000", false), 1, product("500", true), 1);
        assertTotals(apply(cart, code).json(), "1500.00", "1000.00", "100.00", "1400.00");
    }

    @Test
    void s2_theThirtyPercentCapWinsOverTheSalesExample() {
        String code = promo("FIXED", "500", "\"minOrderAmount\":\"1000\"");
        assertTotals(apply(cartOf("1000"), code).json(), "1000.00", "1000.00", "300.00", "700.00");
    }

    @Test
    void s2_theCapIsThirtyPercentOfTheWholeCart() {
        String half = promo("PERCENT", "50", "");
        String cart = cart(product("1000", false), 1, product("1000", true), 1);
        assertTotals(apply(cart, half).json(), "2000.00", "1000.00", "500.00", "1500.00");

        String all = promo("PERCENT", "100", "");
        assertTotals(apply(cartOf("1000"), all).json(), "1000.00", "1000.00", "300.00", "700.00");
    }

    @Test
    void s2_aFixedPromoGivesNoMoreThanTheRegularProductsCost() {
        String code = promo("FIXED", "500", "");
        String cart = cart(product("200", false), 1, product("2000", true), 1);
        assertTotals(apply(cart, code).json(), "2200.00", "200.00", "200.00", "2000.00");
    }

    @Test
    void s2_aPromoThatDoesNotApplyLeavesTheCartAsItWas() {
        String old = unique("OLD");
        createPromo(promoJson(old, "PERCENT", "10", "2027-01-01", "2027-07-14", 10, ""));
        String cart = cartOf("1000");
        assertError(apply(cart, old), 422, "PROMO_NOT_APPLICABLE", "EXPIRED");
        assertError(apply(cart, unique("NONE")), 422, "PROMO_NOT_APPLICABLE", "UNKNOWN_CODE");
        JsonNode view = get("/api/carts/" + cart).json();
        assertTrue(view.get("promo") == null || view.get("promo").isNull(), view.toString());
        assertTotals(view, "1000.00", "1000.00", "0.00", "1000.00");
    }

    @Test
    void s2_aNewPromoReplacesTheOldOneAndRemovalClearsIt() {
        String first = promo("PERCENT", "10", "");
        String second = promo("PERCENT", "20", "");
        String cart = cartOf("1000");
        apply(cart, first);
        JsonNode replaced = apply(cart, second).json();
        assertEquals(second, text(replaced.get("promo"), "code"));
        assertTotals(replaced, "1000.00", "1000.00", "200.00", "800.00");

        Reply removed = delete("/api/carts/" + cart + "/promo-code");
        assertEquals(200, removed.status(), removed.body());
        assertTotals(removed.json(), "1000.00", "1000.00", "0.00", "1000.00");
        assertTrue(removed.json().get("promo") == null || removed.json().get("promo").isNull());
        assertEquals(200, delete("/api/carts/" + cart + "/promo-code").status());
    }

    @Test
    void s2_theDiscountFollowsTheCartAndTheDate() {
        String code = unique("AUG");
        createPromo(promoJson(code, "PERCENT", "10", "2027-07-01", "2027-07-31", 10, ""));
        String tea = product("1000", false);
        String cart = cart(tea, 1);
        apply(cart, code);

        JsonNode more = post("/api/carts/" + cart + "/items", "{\"sku\":\"" + tea + "\",\"quantity\":1}").json();
        assertTotals(more, "2000.00", "2000.00", "200.00", "1800.00");

        now("2027-07-31T21:00:00Z");
        JsonNode expired = get("/api/carts/" + cart).json();
        assertEquals(code, text(expired.get("promo"), "code"));
        assertFalse(expired.get("promo").get("applicable").asBoolean());
        assertEquals("EXPIRED", text(expired.get("promo"), "reason"));
        assertTotals(expired, "2000.00", "2000.00", "0.00", "2000.00");
    }

    @Test
    void s2_applyingRefusesWhatItCannotApply() {
        assertError(apply("no-such-cart", "SUMMER10"), 404, "NOT_FOUND", null);
        assertError(post("/api/carts/" + cartOf("10") + "/promo-code", "{}"), 400, "VALIDATION", "code");
    }

    private static void assertTotals(JsonNode cart, String subtotal, String eligible, String discount, String total) {
        assertEquals(subtotal, text(cart, "subtotal"), cart.toString());
        assertEquals(eligible, text(cart, "eligibleSubtotal"), cart.toString());
        assertEquals(discount, text(cart, "discount"), cart.toString());
        assertEquals(total, text(cart, "total"), cart.toString());
    }
}
