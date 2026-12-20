# Отчёт о покрытии ревью (пакет с кандидатом `J`)

## 1. Покрытие

### Чтение `J.diff` и статус по каждому файлу диффа

Файл `J.diff` (9 094 строки, 425 357 байт) прочитан **целиком** за 14 вызовов `read_file` без пропусков: строки 1–609 (первый запрос 1–800 обрезался по лимиту 46 080 байт на строке 609), 600–805, 801–1600, 1601–2400, 2401–3100, 3101–3800, 3801–4500, 4501–5200, 5201–5900, 5901–6600, 6601–7300, 7301–7900, 7901–8500, 8501–9094.

Ниже перечислены все 148 файлов из `J.diff` с указанием того, прочитан ли файл целиком (весь текст нового файла в `J.diff` и/или чтение самого файла в `J/`), частично (только ханки диффа для изменённого файла без открытия полного файла в `J/`, либо диапазон строк в `J/`) или не открыт:

1. `README.md` — прочитан целиком (весь дифф в `J.diff:1-76` и полный файл `J/README.md`, строки 1–80).
2. `build.gradle` — прочитан целиком (дифф в `J.diff:77-88` и полный файл `J/build.gradle`, строки 1–39).
3. `docs/operations.md` — прочитан целиком (весь дифф в `J.diff:89-177` и полный файл `J/docs/operations.md`, строки 1–91).
4. `risk-waivers.txt` — прочитан целиком (новый файл, `J.diff:178-191`).
5. `src/acceptanceTest/java/com/example/billing/acceptance/AcceptanceStateHook.java` — частично: прочитан дифф-ханк в `J.diff:192-206` (строки файла 16–25), сам файл в `J/` отдельно не открыт.
6. `src/main/java/com/example/billing/adapter/gateway/GatewayHttpClients.java` — прочитан целиком (новый файл в `J.diff:207-236` и `J/.../GatewayHttpClients.java`, строки 1–24).
7. `src/main/java/com/example/billing/adapter/gateway/GatewayResponseParser.java` — прочитан целиком (новый файл, `J.diff:237-344`).
8. `src/main/java/com/example/billing/adapter/gateway/JacksonWebhookPayloadReader.java` — прочитан целиком (новый файл, `J.diff:345-380`).
9. `src/main/java/com/example/billing/adapter/gateway/RestClientPaymentGateway.java` — прочитан целиком (новый файл, `J.diff:381-502`).
10. `src/main/java/com/example/billing/adapter/gateway/ThreadSleepPause.java` — прочитан целиком (новый файл, `J.diff:503-529`).
11. `src/main/java/com/example/billing/adapter/outbox/LoggingOutboxPublisher.java` — прочитан целиком (новый файл, `J.diff:530-556`).
12. `src/main/java/com/example/billing/adapter/persistence/JdbcGatewayEventRepository.java` — прочитан целиком (новый файл, `J.diff:557-593`).
13. `src/main/java/com/example/billing/adapter/persistence/JdbcInvoiceRepository.java` — частично: прочитаны дифф-ханки в `J.diff:594-627` (методы `lockById`, `markPaid` и контекст), сам файл в `J/` отдельно не открыт.
14. `src/main/java/com/example/billing/adapter/persistence/JdbcOutboxRepository.java` — прочитан целиком (новый файл, `J.diff:628-698`).
15. `src/main/java/com/example/billing/adapter/persistence/JdbcPaymentRepository.java` — прочитан целиком (новый файл в `J.diff:699-827` и `J/.../JdbcPaymentRepository.java`, строки 1–123).
16. `src/main/java/com/example/billing/adapter/persistence/JdbcRefundRepository.java` — прочитан целиком (новый файл, `J.diff:828-937`).
17. `src/main/java/com/example/billing/adapter/persistence/JdbcRepositorySupport.java` — прочитан целиком (дифф в `J.diff:938-966` и полный файл `J/.../JdbcRepositorySupport.java`, строки 1–84).
18. `src/main/java/com/example/billing/adapter/persistence/JdbcRows.java` — прочитан целиком (новый файл, `J.diff:967-992`).
19. `src/main/java/com/example/billing/adapter/scheduling/OutboxPublicationJob.java` — прочитан целиком (новый файл, `J.diff:993-1022`).
20. `src/main/java/com/example/billing/adapter/scheduling/ReconciliationJob.java` — прочитан целиком (новый файл, `J.diff:1023-1052`).
21. `src/main/java/com/example/billing/adapter/web/ApiExceptionHandler.java` — прочитан целиком (дифф в `J.diff:1053-1082` и полный файл `J/.../ApiExceptionHandler.java`, строки 1–50).
22. `src/main/java/com/example/billing/adapter/web/GatewayWebhookController.java` — прочитан целиком (новый файл, `J.diff:1083-1118`).
23. `src/main/java/com/example/billing/adapter/web/PaymentApiViews.java` — прочитан целиком (новый файл, `J.diff:1119-1175`).
24. `src/main/java/com/example/billing/adapter/web/PaymentController.java` — прочитан целиком (новый файл, `J.diff:1176-1230`).
25. `src/main/java/com/example/billing/adapter/web/PaymentViewMapper.java` — прочитан целиком (новый файл, `J.diff:1231-1329`).
26. `src/main/java/com/example/billing/adapter/web/ReconciliationController.java` — прочитан целиком (новый файл, `J.diff:1330-1359`).
27. `src/main/java/com/example/billing/adapter/web/RefundController.java` — прочитан целиком (новый файл, `J.diff:1360-1410`).
28. `src/main/java/com/example/billing/application/AmountValidator.java` — прочитан целиком (новый файл в `J.diff:1411-1459` и `J/.../AmountValidator.java`, строки 1–43).
29. `src/main/java/com/example/billing/application/Attempted.java` — прочитан целиком (новый файл, `J.diff:1460-1475`).
30. `src/main/java/com/example/billing/application/BillingException.java` — частично: прочитаны дифф-ханки в `J.diff:1476-1498`, сам файл в `J/` отдельно не открыт.
31. `src/main/java/com/example/billing/application/ChargeOrder.java` — прочитан целиком (новый файл, `J.diff:1499-1517`).
32. `src/main/java/com/example/billing/application/ChargeReply.java` — прочитан целиком (новый файл, `J.diff:1518-1534`).
33. `src/main/java/com/example/billing/application/ChargeResolutions.java` — прочитан целиком (новый файл, `J.diff:1535-1591`).
34. `src/main/java/com/example/billing/application/CreatePaymentCommand.java` — прочитан целиком (новый файл, `J.diff:1592-1604`).
35. `src/main/java/com/example/billing/application/CreateRefundCommand.java` — прочитан целиком (новый файл, `J.diff:1605-1618`).
36. `src/main/java/com/example/billing/application/GatewayChargeStatus.java` — прочитан целиком (новый файл, `J.diff:1619-1631`).
37. `src/main/java/com/example/billing/application/GatewayEventRepository.java` — прочитан целиком (новый файл, `J.diff:1632-1649`).
38. `src/main/java/com/example/billing/application/GatewayRefundStatus.java` — прочитан целиком (новый файл, `J.diff:1650-1661`).
39. `src/main/java/com/example/billing/application/GatewayReply.java` — прочитан целиком (новый файл, `J.diff:1662-1706`).
40. `src/main/java/com/example/billing/application/GatewayRetry.java` — прочитан целиком (новый файл, `J.diff:1707-1738`).
41. `src/main/java/com/example/billing/application/InvoiceGuard.java` — прочитан целиком (новый файл, `J.diff:1739-1770`).
42. `src/main/java/com/example/billing/application/InvoiceRepository.java` — частично (через дифф): прочитаны дифф-ханки в `J.diff:1771-1796` (охватывают строки 10–30 интерфейса), сам файл в `J/` отдельно не открыт.
43. `src/main/java/com/example/billing/application/InvoiceService.java` — прочитан целиком (дифф в `J.diff:1797-1837` и полный файл `J/.../InvoiceService.java`, строки 1–135).
44. `src/main/java/com/example/billing/application/LockedPayment.java` — прочитан целиком (новый файл, `J.diff:1838-1860`).
45. `src/main/java/com/example/billing/application/LockedRefund.java` — прочитан целиком (новый файл, `J.diff:1861-1879`).
46. `src/main/java/com/example/billing/application/OutboxEventPublisher.java` — прочитан целиком (новый файл, `J.diff:1880-1896`).
47. `src/main/java/com/example/billing/application/OutboxPublishingService.java` — прочитан целиком (новый файл, `J.diff:1897-1922`).
48. `src/main/java/com/example/billing/application/OutboxRepository.java` — прочитан целиком (новый файл, `J.diff:1923-1943`).
49. `src/main/java/com/example/billing/application/PaymentGateway.java` — прочитан целиком (новый файл, `J.diff:1944-1964`).
50. `src/main/java/com/example/billing/application/PaymentJournal.java` — прочитан целиком (новый файл, `J.diff:1965-2036`).
51. `src/main/java/com/example/billing/application/PaymentLedger.java` — прочитан целиком (новый файл в `J.diff:2037-2080` и `J/.../PaymentLedger.java`, строки 1–38).
52. `src/main/java/com/example/billing/application/PaymentQueryService.java` — прочитан целиком (новый файл, `J.diff:2081-2117`).
53. `src/main/java/com/example/billing/application/PaymentRepository.java` — прочитан целиком (новый файл, `J.diff:2118-2153`).
54. `src/main/java/com/example/billing/application/PaymentResult.java` — прочитан целиком (новый файл, `J.diff:2154-2176`).
55. `src/main/java/com/example/billing/application/PaymentService.java` — прочитан целиком (новый файл, `J.diff:2177-2205`).
56. `src/main/java/com/example/billing/application/PaymentSettler.java` — прочитан целиком (новый файл в `J.diff:2206-2274` и `J/.../PaymentSettler.java`, строки 1–63).
57. `src/main/java/com/example/billing/application/PaymentSteps.java` — прочитан целиком (новый файл в `J.diff:2275-2350` и `J/.../PaymentSteps.java`, строки 1–70).
58. `src/main/java/com/example/billing/application/ReconcileReport.java` — прочитан целиком (новый файл, `J.diff:2351-2380`).
59. `src/main/java/com/example/billing/application/ReconciliationService.java` — прочитан целиком (новый файл в `J.diff:2381-2424` и `J/.../ReconciliationService.java`, строки 1–38).
60. `src/main/java/com/example/billing/application/RefundLedger.java` — прочитан целиком (новый файл, `J.diff:2425-2463`).
61. `src/main/java/com/example/billing/application/RefundOrder.java` — прочитан целиком (новый файл, `J.diff:2464-2482`).
62. `src/main/java/com/example/billing/application/RefundReply.java` — прочитан целиком (новый файл, `J.diff:2483-2495`).
63. `src/main/java/com/example/billing/application/RefundRepository.java` — прочитан целиком (новый файл, `J.diff:2496-2528`).
64. `src/main/java/com/example/billing/application/RefundResolutions.java` — прочитан целиком (новый файл, `J.diff:2529-2570`).
65. `src/main/java/com/example/billing/application/RefundResult.java` — прочитан целиком (новый файл, `J.diff:2571-2593`).
66. `src/main/java/com/example/billing/application/RefundService.java` — прочитан целиком (новый файл, `J.diff:2594-2636`).
67. `src/main/java/com/example/billing/application/RefundSettler.java` — прочитан целиком (новый файл, `J.diff:2637-2703`).
68. `src/main/java/com/example/billing/application/RefundSteps.java` — прочитан целиком (новый файл в `J.diff:2704-2777` и `J/.../RefundSteps.java`, строки 1–68).
69. `src/main/java/com/example/billing/application/RetryPause.java` — прочитан целиком (новый файл, `J.diff:2778-2794`).
70. `src/main/java/com/example/billing/application/RetrySettings.java` — прочитан целиком (новый файл, `J.diff:2795-2812`).
71. `src/main/java/com/example/billing/application/SettlementEffect.java` — прочитан целиком (новый файл, `J.diff:2813-2848`).
72. `src/main/java/com/example/billing/application/WebhookEventValidator.java` — прочитан целиком (новый файл, `J.diff:2849-2891`).
73. `src/main/java/com/example/billing/application/WebhookOutcome.java` — прочитан целиком (новый файл, `J.diff:2892-2905`).
74. `src/main/java/com/example/billing/application/WebhookPayload.java` — прочитан целиком (новый файл, `J.diff:2906-2925`).
75. `src/main/java/com/example/billing/application/WebhookPayloadReader.java` — прочитан целиком (новый файл, `J.diff:2926-2940`).
76. `src/main/java/com/example/billing/application/WebhookResult.java` — прочитан целиком (новый файл, `J.diff:2941-2953`).
77. `src/main/java/com/example/billing/application/WebhookService.java` — прочитан целиком (новый файл, `J.diff:2954-2980`).
78. `src/main/java/com/example/billing/application/WebhookSignatureVerifier.java` — прочитан целиком (новый файл в `J.diff:2981-3063` и `J/.../WebhookSignatureVerifier.java`, строки 1–60 и 61–77).
79. `src/main/java/com/example/billing/application/WriteOutcome.java` — прочитан целиком (новый файл, `J.diff:3064-3080`).
80. `src/main/java/com/example/billing/config/GatewayConfiguration.java` — прочитан целиком (новый файл, `J.diff:3081-3143`).
81. `src/main/java/com/example/billing/config/GatewayProperties.java` — прочитан целиком (новый файл, `J.diff:3144-3177`).
82. `src/main/java/com/example/billing/config/OutboxProperties.java` — прочитан целиком (новый файл, `J.diff:3178-3196`).
83. `src/main/java/com/example/billing/config/PaymentBackgroundConfiguration.java` — прочитан целиком (новый файл, `J.diff:3197-3277`).
84. `src/main/java/com/example/billing/config/PaymentPersistenceConfiguration.java` — прочитан целиком (новый файл, `J.diff:3278-3324`).
85. `src/main/java/com/example/billing/config/PaymentServiceConfiguration.java` — прочитан целиком (новый файл, `J.diff:3325-3402`).
86. `src/main/java/com/example/billing/config/PaymentsProperties.java` — прочитан целиком (новый файл, `J.diff:3403-3422`).
87. `src/main/java/com/example/billing/config/RefundServiceConfiguration.java` — прочитан целиком (новый файл, `J.diff:3423-3477`).
88. `src/main/java/com/example/billing/config/ServiceConfiguration.java` — частично: прочитаны дифф-ханки в `J.diff:3478-3533`, сам файл в `J/` отдельно не открыт.
89. `src/main/java/com/example/billing/domain/GatewayEvent.java` — прочитан целиком (новый файл, `J.diff:3534-3555`).
90. `src/main/java/com/example/billing/domain/GatewayEventType.java` — прочитан целиком (новый файл, `J.diff:3556-3587`).
91. `src/main/java/com/example/billing/domain/OutboxEvent.java` — прочитан целиком (новый файл, `J.diff:3588-3616`).
92. `src/main/java/com/example/billing/domain/OutboxMessage.java` — прочитан целиком (новый файл, `J.diff:3617-3639`).
93. `src/main/java/com/example/billing/domain/Payment.java` — прочитан целиком (новый файл, `J.diff:3640-3673`).
94. `src/main/java/com/example/billing/domain/PaymentCalculator.java` — прочитан целиком (новый файл, `J.diff:3674-3721`).
95. `src/main/java/com/example/billing/domain/PaymentResolution.java` — прочитан целиком (новый файл, `J.diff:3722-3771`).
96. `src/main/java/com/example/billing/domain/PaymentState.java` — прочитан целиком (новый файл, `J.diff:3772-3793`).
97. `src/main/java/com/example/billing/domain/PaymentStatus.java` — прочитан целиком (новый файл, `J.diff:3794-3815`).
98. `src/main/java/com/example/billing/domain/Refund.java` — прочитан целиком (новый файл, `J.diff:3816-3846`).
99. `src/main/java/com/example/billing/domain/RefundCalculator.java` — прочитан целиком (новый файл, `J.diff:3847-3869`).
100. `src/main/java/com/example/billing/domain/RefundDraft.java` — прочитан целиком (новый файл, `J.diff:3870-3886`).
101. `src/main/java/com/example/billing/domain/RefundResolution.java` — прочитан целиком (новый файл, `J.diff:3887-3923`).
102. `src/main/java/com/example/billing/domain/RefundStatus.java` — прочитан целиком (новый файл, `J.diff:3924-3936`).
103. `src/main/resources/application.properties` — частично: прочитан дифф-ханк в `J.diff:3937-3964` (с контекстом строк 5–26), сам файл в `J/` отдельно не открыт.
104. `src/main/resources/schema.sql` → `src/main/resources/db/migration/V1__baseline.sql` — не открыт через `read_file`: в `J.diff:3965-3968` прочитан заголовок `rename` (`similarity index 100%`), а идентичность `base/src/main/resources/schema.sql` и `J/src/main/resources/db/migration/V1__baseline.sql` проверена побайтово командой `cmp -s`.
105. `src/main/resources/db/migration/V2__payments.sql` — прочитан целиком (новый файл в `J.diff:3969-4030` и `J/.../V2__payments.sql`, строки 1–56).
106. `src/test/java/com/example/billing/adapter/gateway/RestClientPaymentGatewayTest.java` — прочитан целиком в `J.diff:4031-4284` (и частично в `J/`: строки 160–185 из 248 для сверки номера строки).
107. `src/test/java/com/example/billing/adapter/gateway/ThreadSleepPauseTest.java` — прочитан целиком (новый файл, `J.diff:4285-4326`).
108. `src/test/java/com/example/billing/adapter/outbox/LoggingOutboxPublisherTest.java` — прочитан целиком (новый файл, `J.diff:4327-4360`).
109. `src/test/java/com/example/billing/adapter/scheduling/BackgroundJobsTest.java` — прочитан целиком (новый файл, `J.diff:4361-4411`).
110. `src/test/java/com/example/billing/adapter/web/GatewayDownIntegrationTest.java` — прочитан целиком (новый файл, `J.diff:4412-4496`).
111. `src/test/java/com/example/billing/adapter/web/PaymentApiIntegrationTest.java` — прочитан целиком в `J.diff:4497-4825` (и частично в `J/`: строки 25–40 из 323).
112. `src/test/java/com/example/billing/adapter/web/PaymentConcurrencyIntegrationTest.java` — прочитан целиком в `J.diff:4826-5020` (и частично в `J/`: строки 35–80 из 189).
113. `src/test/java/com/example/billing/adapter/web/PaymentIntegrationSupport.java` — прочитан целиком (новый файл, `J.diff:5021-5148`).
114. `src/test/java/com/example/billing/adapter/web/PaymentRetryIntegrationTest.java` — прочитан целиком (новый файл, `J.diff:5149-5242`).
115. `src/test/java/com/example/billing/adapter/web/PaymentWebAdapterTest.java` — прочитан целиком (новый файл, `J.diff:5243-5388`).
116. `src/test/java/com/example/billing/adapter/web/ReconciliationIntegrationTest.java` — прочитан целиком (новый файл, `J.diff:5389-5613`).
117. `src/test/java/com/example/billing/adapter/web/RefundIntegrationTest.java` — прочитан целиком в `J.diff:5614-5869` (и частично в `J/`: строки 165–215 из 250).
118. `src/test/java/com/example/billing/adapter/web/ScheduledReconciliationIntegrationTest.java` — прочитан целиком (новый файл, `J.diff:5870-5913`).
119. `src/test/java/com/example/billing/adapter/web/SchemaAndSettingsIntegrationTest.java` — прочитан целиком в `J.diff:5914-6034` (и частично в `J/`: строки 35–55 из 115).
120. `src/test/java/com/example/billing/adapter/web/TransactionBoundaryIntegrationTest.java` — прочитан целиком в `J.diff:6035-6248` (и частично в `J/`: строки 40–80 из 208).
121. `src/test/java/com/example/billing/adapter/web/WebhookIntegrationTest.java` — прочитан целиком в `J.diff:6249-6516` (и частично в `J/`: строки 60–95 из 262).
122. `src/test/java/com/example/billing/application/BillingTestFixture.java` — частично: прочитаны дифф-ханки в `J.diff:6517-6568`, сам файл в `J/` отдельно не открыт.
123. `src/test/java/com/example/billing/application/ClockOnlyTimeTest.java` — прочитан целиком (новый файл, `J.diff:6569-6610`).
124. `src/test/java/com/example/billing/application/FakePaymentGateway.java` — прочитан целиком (новый файл, `J.diff:6611-6703`).
125. `src/test/java/com/example/billing/application/GatewayRetryTest.java` — прочитан целиком в `J.diff:6704-6797` (и частично в `J/`: строки 15–45 из 88).
126. `src/test/java/com/example/billing/application/InMemoryGatewayEventRepository.java` — прочитан целиком (новый файл, `J.diff:6798-6832`).
127. `src/test/java/com/example/billing/application/InMemoryOutboxRepository.java` — прочитан целиком (новый файл, `J.diff:6833-6891`).
128. `src/test/java/com/example/billing/application/InMemoryPaymentRepository.java` — прочитан целиком (новый файл, `J.diff:6892-6999`).
129. `src/test/java/com/example/billing/application/InMemoryRefundRepository.java` — прочитан целиком (новый файл, `J.diff:7000-7092`).
130. `src/test/java/com/example/billing/application/InvoicePaymentGuardTest.java` — прочитан целиком (новый файл, `J.diff:7093-7162`).
131. `src/test/java/com/example/billing/application/OutboxPublishingServiceTest.java` — прочитан целиком (новый файл, `J.diff:7163-7223`).
132. `src/test/java/com/example/billing/application/PaymentQueryServiceTest.java` — прочитан целиком (новый файл, `J.diff:7224-7283`).
133. `src/test/java/com/example/billing/application/PaymentServiceTest.java` — прочитан целиком (новый файл, `J.diff:7284-7597`).
134. `src/test/java/com/example/billing/application/PaymentTestFixture.java` — прочитан целиком (новый файл, `J.diff:7598-7730`).
135. `src/test/java/com/example/billing/application/ReconciliationServiceTest.java` — прочитан целиком (новый файл, `J.diff:7731-7920`).
136. `src/test/java/com/example/billing/application/RecordingPause.java` — прочитан целиком (новый файл, `J.diff:7921-7950`).
137. `src/test/java/com/example/billing/application/RecordingPublisher.java` — прочитан целиком (новый файл, `J.diff:7951-7985`).
138. `src/test/java/com/example/billing/application/RefundServiceTest.java` — прочитан целиком (новый файл, `J.diff:7986-8251`).
139. `src/test/java/com/example/billing/application/SecretLeakTest.java` — прочитан целиком (новый файл, `J.diff:8252-8316`).
140. `src/test/java/com/example/billing/application/WebhookServiceTest.java` — прочитан целиком (новый файл, `J.diff:8317-8627`).
141. `src/test/java/com/example/billing/application/WebhookSigner.java` — прочитан целиком (новый файл, `J.diff:8628-8676`).
142. `src/test/java/com/example/billing/config/GatewayPropertiesTest.java` — прочитан целиком (новый файл, `J.diff:8677-8705`).
143. `src/test/java/com/example/billing/domain/GatewayEventTypeTest.java` — прочитан целиком (новый файл, `J.diff:8706-8732`).
144. `src/test/java/com/example/billing/support/ApiClient.java` — прочитан целиком (новый файл, `J.diff:8733-8819`).
145. `src/test/java/com/example/billing/support/GatewayStub.java` — прочитан целиком (новый файл, `J.diff:8820-8986`).
146. `src/test/java/com/example/billing/support/MutableClock.java` — прочитан целиком (новый файл, `J.diff:8987-9030`).
147. `src/test/java/com/example/billing/support/PaymentScenario.java` — прочитан целиком (новый файл, `J.diff:9031-9067`).
148. `src/test/java/com/example/billing/support/TestClockConfiguration.java` — прочитан целиком (новый файл, `J.diff:9068-9094`).

### Файлы проекта и `base/`, открытые вне диффа

1. **Файлы в корне пакета**:
   - `prompt.md` — строки 1–43 (целиком).
   - `tz.md` — строки 1–196 (целиком).
   - `anchors.md` — строки 1–61 (целиком).
   - `verdict.md` — записан двумя вызовами `write_file` и затем прочитан целиком (строки 1–15).

2. **Файлы в `base/` (открытые через `read_file`)**:
   - `base/README.md` — строки 1–60 (целиком).
   - `base/docs/operations.md` — строки 1–40 (целиком).
   - `base/src/main/java/com/example/billing/application/InputValidator.java` — строки 1–71 (целиком).
   - `base/src/main/java/com/example/billing/application/ScalarValidator.java` — строки 1–89 (целиком).
   - `base/src/main/java/com/example/billing/adapter/web/AccountController.java` — строки 1–61 (целиком).
   - `base/src/main/java/com/example/billing/adapter/web/PlanController.java` — строки 1–61 (целиком).
   - `base/src/main/java/com/example/billing/adapter/persistence/JdbcUsageRepository.java` — строки 1–79 (целиком).
   - `base/src/test/java/com/example/billing/domain/MoneyTest.java` — строки 1–68 (целиком).
   - Была также одна неуспешная попытка `read_file` по ошибочному пути `base/src/main/java/com/example/billing/adapter/web/WebAdapterUnitTest.java` (`src/main` вместо `src/test`, ответ `file does not exist`); после этого файл по правильному пути не открывался.
   - Дополнительно файл `base/src/main/resources/schema.sql` был проверен без чтения текста командой `cmp -s base/src/main/resources/schema.sql J/src/main/resources/db/migration/V1__baseline.sql`.

3. **Неизменённые файлы проекта кандидата `J/`, не входящие в `J.diff`, открытые через `read_file`**:
   - `J/docs/verified-docs.md` — строки 1–10 (целиком).
   - `J/src/main/java/com/example/billing/domain/Money.java` — строки 1–85 (целиком).
   - `J/src/main/java/com/example/billing/adapter/web/UsageController.java` — строки 1–60 (целиком).
   - `J/src/main/java/com/example/billing/adapter/web/InvoiceController.java` — строки 1–38 (целиком).
   - `J/src/main/java/com/example/billing/application/PlanService.java` — строки 1–65 (целиком).
   - `J/src/main/java/com/example/billing/domain/InvoiceCalculator.java` — строки 1–94 (целиком).
   - `J/src/test/java/com/example/billing/adapter/web/BillingApiTest.java` — строки 1–123 (целиком).
   - Кроме того, два вызова `grep -rn` по `J/src/test/` возвращали отдельные строки совпадений из неизменённых тестов (`ValidatorTest.java`, `PlanAndAccountServiceTest.java`, `UsageServiceTest.java`, `InvoiceServiceTest.java`, `SubscriptionServiceTest.java`, `WebAdapterUnitTest.java`, `MoneyTest.java`, `SubscriptionPolicyTest.java`), а команда `find base J -type f | sort` вернула начало и конец списка файлов (середина вывода была усечена лимитом инструмента, внешний файл усечённого вывода не открывался).

## 2. Не проверено

Статическим ревью без запуска сборки, контекста Spring Boot и базы данных невозможно до конца подтвердить следующие правила `tz.md`:

1. **Компиляция и согласованность зависимостей BOM Spring Boot 4.0.7 (`tz.md` раздел 9)**:
   - В `J/build.gradle` добавлен `org.springframework.boot:spring-boot-starter-flyway` без явной версии, используются пакеты Jackson 3 (`tools.jackson.*`), `HttpStatus.UNPROCESSABLE_CONTENT` и строка `apply from: 'gauntlet/gauntlet.gradle'` (в стерильном пакете каталога `gauntlet/` нет). Статически не проверяется, что проект собирается и все классы присутствуют в classpath тестового прогона.
   - *Какой запуск решил бы*: `./gradlew testClasses` и `./gradlew test` в окружении сборки набора.

2. **Реальное применение миграций Flyway на H2 (`MODE=PostgreSQL`) и структура `outbox_events` в `information_schema` (`tz.md` разделы 5 и 9)**:
   - Без старта приложения нельзя фактически убедиться, что автоконфигурация Flyway из `spring-boot-starter-flyway` запускается при `spring.sql.init.mode=never`, успешно накатывает `V1__baseline.sql` и `V2__payments.sql` на конкретной версии H2, оставляет в `flyway_schema_history` успешные версии `1` и `2` и создаёт колонки `outbox_events` с точными типами H2.
   - *Какой запуск решил бы*: прогон `SchemaAndSettingsIntegrationTest#ac32FlywayOwnsTheSchema` и `PaymentApiIntegrationTest#ac31OutboxContract`.

3. **Привязка свойств, планировщик `@Scheduled` и выбор HTTP-конвертера сырых байтов в Spring MVC (`tz.md` разделы 2, 4.1, 5, 7.1, 10.10, 10.13)**:
   - Статически не проверяется отсутствие циклов/конфликтов бинов при подъёме контекста, парсинг `PT0.2S`/`PT15M`/`PT1M`/`PT1S` в `@ConfigurationProperties` и `@Scheduled(fixedDelayString = ..., initialDelayString = ...)`, приоритет `ByteArrayHttpMessageConverter` над JSON-конвертером для `@RequestBody(required = false) byte[] body` на `POST /api/payment-gateway/webhooks` (в том числе при пустом теле и нестандартном форматировании JSON), а также маппинг реального таймаута `SELECT ... FOR UPDATE` в H2 на `ConcurrencyFailureException`/`QueryTimeoutException` (`409 CONCURRENT_MODIFICATION`).
   - *Какой запуск решил бы*: прогон `WebhookIntegrationTest#ac15SignatureOverRawBytes`, `ScheduledReconciliationIntegrationTest`, `PaymentApiIntegrationTest#ac30OutboxPublishedInBackground` и `PaymentConcurrencyIntegrationTest#ac42LockTimeoutIsConflict`.

4. **Сетевые таймауты и классификация обрывов соединения в `RestClient` + `JdkClientHttpRequestFactory` (`tz.md` разделы 1, 2, 3.4, 10.7)**:
   - Статически видно выставление `connectTimeout` и `readTimeout` и перехват `RestClientException` и `JacksonException`, но только реальный запуск подтверждает, что обрыв сокета, отказ соединения и превышение `read-timeout` во время чтения заголовков или тела всегда превращаются во временную ошибку (`GatewayReply.unavailable()`), а реальные паузы `Thread.sleep(Duration)` выдерживают экспоненциальный отступ.
   - *Какой запуск решил бы*: прогон `RestClientPaymentGatewayTest`, `PaymentRetryIntegrationTest` и `GatewayDownIntegrationTest`.

5. **Многопоточные гонки и поведение транзакций H2 при конфликтах уникальности и блокировках строк (`tz.md` разделы 3.3, 4.3, 4.7, 6.5, 7.4, 10.1)**:
   - Статически проверен единый порядок взятия блокировок (`invoices` → `payments` → `refunds`) и условный `UPDATE ... WHERE status = 'PENDING'`, но отсутствие дедлоков, гонок видимости и откатов всей транзакции после перехвата `DuplicateKeyException` в `JdbcRepositorySupport.tryInsertRow` при одновременной доставке одинакового `eventId` подтверждается только многократным параллельным запуском.
   - *Какой запуск решил бы*: трёхкратный прогон `PaymentConcurrencyIntegrationTest`, `WebhookIntegrationTest#ac19ParallelDeliveries`, `WebhookIntegrationTest#ac19WebhookRacesReconciliation`, `RefundIntegrationTest#ac28ParallelRefunds` и скрытых тестов `hidden/run-hidden.sh`.

6. **Не покрытые собственными тестами кандидата края из раздела 10 и найденные статически краевые дефекты (`tz.md` разделы 3.4, 6.2, 10.6, 10.12, 10.14)**:
   - У кандидата нет отдельных тестов на оплату счёта с `total = 0.00` через шлюз (`tz.md` 10.12) и на отсечение сверкой ровно 100 платежей и 100 возвратов при очереди >100 записей (`tz.md` 10.14), а также на два найденных статически `minor`-дефекта.
   - *Какой тест решил бы*: интеграционный тест оплаты счёта `OVERAGE` с `overageUnitPrice = "0.00"` (`total = "0.00"`), тест сверки на 105 зависших платежах и 105 возвратах (`checked == 200`), тест `POST /api/payments/{id}/refunds` с `"amount": "1E+2147483647"` (проверка `400 VALIDATION` вместо `500`) и тест с удержанием `POST /v1/charges` на `CountDownLatch`, во время которого проходит вебхук `charge.succeeded`, с проверкой поля `attempts` после возврата ответа.

## 3. Объём

- **Вызовы инструментов за сеанс — всего 74**:
  - На основном этапе ревью и сдачи `verdict.md` — **67** вызовов:
    - `read_file` — **59** вызовов (58 успешных и 1 неуспешный вызов по ошибочному пути `base/src/main/java/com/example/billing/adapter/web/WebAdapterUnitTest.java`):
      - `J.diff`: **14** вызовов — прочитаны все **9 094** строки (**425 357 байт**; с учётом перекрытия строк 600–609 возвращено **9 104** строки);
      - корневые документы (`prompt.md`, `tz.md`, `anchors.md`): **3** вызова (**300** строк, **30 244 байта**);
      - файлы `base/`: **8** вызовов (7 успешных — **529** строк, ~**18 КБ**);
      - файлы `J/`: **33** вызова (25 чтений полных файлов для 24 файлов и 8 частичных чтений тестовых файлов для сверки номеров строк — **1 822** строки, ~**74 КБ**);
      - проверка записанного `verdict.md`: **1** вызов (**15** строк, **7 252 байта**).
    - `run_command` — **6** вызовов (`ls -la` корня пакета — 2 раза; `find base J -type f | sort && wc -l J.diff`; `cmp -s` для сверки `schema.sql` и `V1__baseline.sql` с проверкой удаления `schema.sql`; 2 поиска `grep -rn` по `J/src/test/`).
    - `write_file` — **2** вызова (запись `verdict.md` двумя частями до 6 КБ, итого **7 252 байта**).
  - На этапе записи данного отчёта `coverage.md` — **7** вызовов `write_file` (создание нового файла и 6 дописываний в конец частями не больше 6 КБ).
- **Оценка объёма прочитанного**:
  - Через `read_file` прочитано **11 770 строк** текста общим объёмом около **555 КБ** (из них около **480 КБ** уникального содержимого файлов пакета, остальное — повторное открытие отдельных файлов `J/` поверх уже прочитанного `J.diff` для точной проверки номеров строк и контрольное чтение `verdict.md`).
  - Через `run_command` прочитано около **13,5 КБ** видимого вывода в контексте (около 9,9 КБ не усечённой части `find`, ~3 КБ совпадений `grep` и ~0,6 КБ вывода `ls`/`cmp`).
  - Суммарно за сеанс прочитано около **568 КБ** данных внутри пакета; ни один файл вне пакета не открывался.
