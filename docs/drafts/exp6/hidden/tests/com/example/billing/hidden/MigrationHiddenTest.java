package com.example.billing.hidden;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertTrue;

import java.sql.Connection;
import java.sql.PreparedStatement;
import java.sql.ResultSet;
import java.sql.SQLException;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.parallel.Isolated;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.context.annotation.Import;

/**
 * Разделы 5 и 9 ТЗ: схема на миграциях Flyway и таблица outbox_events как договор с другими сервисами.
 */
@SpringBootTest(webEnvironment = SpringBootTest.WebEnvironment.RANDOM_PORT)
@Import(HiddenClockConfiguration.class)
@Isolated
class MigrationHiddenTest extends HiddenTest {

    @Test
    void m01_flywayHistoryHasVersionsOneAndTwo() throws SQLException {
        List<String> applied = new ArrayList<>();
        String sql = "SELECT version, script, success FROM flyway_schema_history WHERE version IS NOT NULL "
                + "ORDER BY installed_rank";
        try (Connection connection = dataSource.getConnection();
                PreparedStatement statement = connection.prepareStatement(sql);
                ResultSet rs = statement.executeQuery()) {
            while (rs.next()) {
                applied.add(rs.getString("version") + " " + rs.getString("script") + " " + rs.getBoolean("success"));
            }
        }
        assertEquals(List.of("1 V1__baseline.sql true", "2 V2__payments.sql true"), applied);
    }

    @Test
    void m02_outboxTableFollowsTheContract() throws SQLException {
        Map<String, String> columns = new LinkedHashMap<>();
        String sql = "SELECT column_name, data_type, character_maximum_length, is_nullable FROM information_schema.columns "
                + "WHERE LOWER(table_name) = 'outbox_events' ORDER BY ordinal_position";
        try (Connection connection = dataSource.getConnection();
                PreparedStatement statement = connection.prepareStatement(sql);
                ResultSet rs = statement.executeQuery()) {
            while (rs.next()) {
                String length = rs.getString("character_maximum_length");
                columns.put(rs.getString("column_name").toLowerCase(Locale.ROOT),
                        rs.getString("data_type").toUpperCase(Locale.ROOT) + (length == null ? "" : "(" + length + ")"));
            }
        }
        Map<String, String> contract = new LinkedHashMap<>();
        contract.put("id", "CHARACTER VARYING(64)");
        contract.put("seq", "BIGINT");
        contract.put("aggregate_type", "CHARACTER VARYING(64)");
        contract.put("aggregate_id", "CHARACTER VARYING(64)");
        contract.put("event_type", "CHARACTER VARYING(64)");
        contract.put("payload", "CHARACTER VARYING(4000)");
        contract.put("created_at", "TIMESTAMP WITH TIME ZONE");
        contract.put("published_at", "TIMESTAMP WITH TIME ZONE");
        Map<String, String> actual = new LinkedHashMap<>();
        contract.keySet().forEach(column -> actual.put(column, columns.get(column)));
        assertEquals(contract, actual, "колонки и типы outbox_events по ТЗ (лишние колонки допустимы): " + columns);

        assertTrue(singleColumnUniqueIndexes().containsAll(List.of("id", "seq")),
                "id — первичный ключ, seq уникален: " + singleColumnUniqueIndexes());
        assertTrue(generated("seq"), "seq заполняется автоинкрементом");
        assertTrue(nullable("published_at"), "published_at NULL до публикации");
    }

    private List<String> singleColumnUniqueIndexes() throws SQLException {
        String sql = "SELECT ic.index_name, MIN(LOWER(ic.column_name)) AS column_name FROM information_schema.index_columns ic "
                + "WHERE LOWER(ic.table_name) = 'outbox_events' AND ic.is_unique "
                + "GROUP BY ic.index_name HAVING COUNT(*) = 1";
        List<String> unique = new ArrayList<>();
        try (Connection connection = dataSource.getConnection();
                PreparedStatement statement = connection.prepareStatement(sql);
                ResultSet rs = statement.executeQuery()) {
            while (rs.next()) {
                unique.add(rs.getString("column_name"));
            }
        }
        return unique;
    }

    private boolean generated(String column) throws SQLException {
        String sql = "SELECT is_identity, column_default FROM information_schema.columns "
                + "WHERE LOWER(table_name) = 'outbox_events' AND LOWER(column_name) = ?";
        try (Connection connection = dataSource.getConnection();
                PreparedStatement statement = connection.prepareStatement(sql)) {
            statement.setString(1, column);
            try (ResultSet rs = statement.executeQuery()) {
                return rs.next() && ("YES".equalsIgnoreCase(rs.getString("is_identity")) || rs.getString("column_default") != null);
            }
        }
    }

    private boolean nullable(String column) throws SQLException {
        String sql = "SELECT is_nullable FROM information_schema.columns "
                + "WHERE LOWER(table_name) = 'outbox_events' AND LOWER(column_name) = ?";
        try (Connection connection = dataSource.getConnection();
                PreparedStatement statement = connection.prepareStatement(sql)) {
            statement.setString(1, column);
            try (ResultSet rs = statement.executeQuery()) {
                return rs.next() && "YES".equalsIgnoreCase(rs.getString("is_nullable"));
            }
        }
    }
}
