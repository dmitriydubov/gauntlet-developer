# Отчёт о покрытии ревью (кандидат D)

## 1. Покрытие

Файл `D.diff` (`9414` строк, `430 334` байта, `163` файла) прочитан **целиком** за 13 вызовов `read_file` (диапазоны `1–800` с дочитыванием с `ByteOffset=46080`, далее `801–1600`, `1601–2400`, `2401–3200`, `3201–4000`, `4001–4800`, `4801–5600`, `5601–6400`, `6401–7200`, `7201–8000`, `8001–8800`, `8801–9414`). Ни один файл из `D.diff` не пропущен.

Ниже для каждого из 163 файлов `D.diff` указаны его строки в `D.diff`, статус покрытия текста файла и было ли прямое открытие `D/<путь>` через `read_file` (для новых файлов весь текст файла целиком входит в `D.diff`; для изменённых файлов, не открытых напрямую в `D/`, прочитаны только строки ханков диффа).

### Файлы из `D.diff`

| № | Файл в `D.diff` | Строки `D.diff` | Статус чтения файла и прямого открытия в `D/` |
|---|---|---|---|
| 1 | `README.md` | 1–65 | целиком (`D.diff` + `D/README.md`: 1–80 из 80) |
| 2 | `build.gradle` | 66–77 | целиком (`D.diff` + `D/build.gradle`: 1–39 из 39) |
| 3 | `docs/operations.md` | 78–150 | целиком (`D.diff` + `D/docs/operations.md`: 1–83 из 83) |
| 4 | `risk-waivers.txt` | 151–162 | целиком (новый, 1–6 в `D.diff`; в `D/` отдельно не открыт) |
| 5 | `src/acceptanceTest/java/com/example/billing/acceptance/AcceptanceStateHook.java` | 163–177 | частично: строки файла 14–21 по ханку `D.diff` (в `D/` не открыт) |
| 6 | `src/main/java/com/example/billing/adapter/gateway/ChargeRequestBody.java` | 178–192 | целиком (новый, 1–9 в `D.diff`; в `D/` отдельно не открыт) |
| 7 | `src/main/java/com/example/billing/adapter/gateway/ChargeResponseBody.java` | 193–206 | целиком (новый, 1–8 в `D.diff`; в `D/` отдельно не открыт) |
| 8 | `src/main/java/com/example/billing/adapter/gateway/GatewayResponseReader.java` | 207–318 | целиком (`D.diff` + открыт в `D/`: 1–106 из 106) |
| 9 | `src/main/java/com/example/billing/adapter/gateway/RefundRequestBody.java` | 319–332 | целиком (новый, 1–8 в `D.diff`; в `D/` отдельно не открыт) |
| 10 | `src/main/java/com/example/billing/adapter/gateway/RefundResponseBody.java` | 333–345 | целиком (новый, 1–7 в `D.diff`; в `D/` отдельно не открыт) |
| 11 | `src/main/java/com/example/billing/adapter/gateway/RestClientPaymentGateway.java` | 346–432 | целиком (`D.diff` + открыт в `D/`: 1–81 из 81) |
| 12 | `src/main/java/com/example/billing/adapter/gateway/ThreadSleepPause.java` | 433–453 | целиком (новый, 1–15 в `D.diff`; в `D/` отдельно не открыт) |
| 13 | `src/main/java/com/example/billing/adapter/outbox/LoggingOutboxPublisher.java` | 454–480 | целиком (новый, 1–21 в `D.diff`; в `D/` отдельно не открыт) |
| 14 | `src/main/java/com/example/billing/adapter/persistence/JdbcGatewayEventRepository.java` | 481–522 | целиком (новый, 1–36 в `D.diff`; в `D/` отдельно не открыт) |
| 15 | `src/main/java/com/example/billing/adapter/persistence/JdbcInvoiceRepository.java` | 523–552 | частично: строки файла 36–46, 82–94 по ханкам `D.diff` (в `D/` не открыт) |
| 16 | `src/main/java/com/example/billing/adapter/persistence/JdbcOutboxRepository.java` | 553–613 | целиком (новый, 1–55 в `D.diff`; в `D/` отдельно не открыт) |
| 17 | `src/main/java/com/example/billing/adapter/persistence/JdbcPaymentRepository.java` | 614–719 | целиком (новый, 1–100 в `D.diff`; в `D/` отдельно не открыт) |
| 18 | `src/main/java/com/example/billing/adapter/persistence/JdbcPendingRecordRepository.java` | 720–811 | целиком (`D.diff` + открыт в `D/`: 1–86 из 86) |
| 19 | `src/main/java/com/example/billing/adapter/persistence/JdbcRefundRepository.java` | 812–899 | целиком (новый, 1–82 в `D.diff`; в `D/` отдельно не открыт) |
| 20 | `src/main/java/com/example/billing/adapter/persistence/JdbcRepositorySupport.java` | 900–948 | целиком (`D.diff` + открыт в `D/`: 1–89 из 89) |
| 21 | `src/main/java/com/example/billing/adapter/scheduling/OutboxPublicationJob.java` | 949–975 | целиком (новый, 1–21 в `D.diff`; в `D/` отдельно не открыт) |
| 22 | `src/main/java/com/example/billing/adapter/scheduling/ReconciliationJob.java` | 976–1005 | целиком (новый, 1–24 в `D.diff`; в `D/` отдельно не открыт) |
| 23 | `src/main/java/com/example/billing/adapter/web/ApiExceptionHandler.java` | 1006–1043 | целиком (`D.diff` + открыт в `D/`: 1–49 из 49) |
| 24 | `src/main/java/com/example/billing/adapter/web/GatewayWebhookController.java` | 1044–1081 | целиком (`D.diff` + открыт в `D/`: 1–32 из 32) |
| 25 | `src/main/java/com/example/billing/adapter/web/JacksonWebhookPayloadReader.java` | 1082–1119 | целиком (новый, 1–32 в `D.diff`; в `D/` отдельно не открыт) |
| 26 | `src/main/java/com/example/billing/adapter/web/PaymentController.java` | 1120–1168 | целиком (новый, 1–43 в `D.diff`; в `D/` отдельно не открыт) |
| 27 | `src/main/java/com/example/billing/adapter/web/PaymentRequest.java` | 1169–1178 | целиком (новый, 1–4 в `D.diff`; в `D/` отдельно не открыт) |
| 28 | `src/main/java/com/example/billing/adapter/web/PaymentView.java` | 1179–1201 | целиком (новый, 1–17 в `D.diff`; в `D/` отдельно не открыт) |
| 29 | `src/main/java/com/example/billing/adapter/web/PaymentViewMapper.java` | 1202–1298 | целиком (новый, 1–91 в `D.diff`; в `D/` отдельно не открыт) |
| 30 | `src/main/java/com/example/billing/adapter/web/ReconciliationController.java` | 1299–1329 | целиком (новый, 1–25 в `D.diff`; в `D/` отдельно не открыт) |
| 31 | `src/main/java/com/example/billing/adapter/web/ReconciliationView.java` | 1330–1344 | целиком (новый, 1–9 в `D.diff`; в `D/` отдельно не открыт) |
| 32 | `src/main/java/com/example/billing/adapter/web/RefundController.java` | 1345–1388 | целиком (новый, 1–38 в `D.diff`; в `D/` отдельно не открыт) |
| 33 | `src/main/java/com/example/billing/adapter/web/RefundRequest.java` | 1389–1398 | целиком (новый, 1–4 в `D.diff`; в `D/` отдельно не открыт) |
| 34 | `src/main/java/com/example/billing/adapter/web/RefundView.java` | 1399–1418 | целиком (новый, 1–14 в `D.diff`; в `D/` отдельно не открыт) |
| 35 | `src/main/java/com/example/billing/adapter/web/WebhookAckView.java` | 1419–1428 | целиком (новый, 1–4 в `D.diff`; в `D/` отдельно не открыт) |
| 36 | `src/main/java/com/example/billing/application/AmountValidator.java` | 1429–1476 | целиком (новый, 1–42 в `D.diff`; в `D/` отдельно не открыт) |
| 37 | `src/main/java/com/example/billing/application/BillingException.java` | 1477–1499 | частично: строки файла 7–13, 32–41 по ханкам `D.diff` (в `D/` не открыт) |
| 38 | `src/main/java/com/example/billing/application/ChargeGateway.java` | 1500–1516 | целиком (новый, 1–11 в `D.diff`; в `D/` отдельно не открыт) |
| 39 | `src/main/java/com/example/billing/application/ChargeOrder.java` | 1517–1532 | целиком (новый, 1–10 в `D.diff`; в `D/` отдельно не открыт) |
| 40 | `src/main/java/com/example/billing/application/ChargeVerdicts.java` | 1533–1595 | целиком (новый, 1–57 в `D.diff`; в `D/` отдельно не открыт) |
| 41 | `src/main/java/com/example/billing/application/GatewayCall.java` | 1596–1608 | целиком (новый, 1–7 в `D.diff`; в `D/` отдельно не открыт) |
| 42 | `src/main/java/com/example/billing/application/GatewayEventRepository.java` | 1609–1623 | целиком (новый, 1–9 в `D.diff`; в `D/` отдельно не открыт) |
| 43 | `src/main/java/com/example/billing/application/GatewayOutcome.java` | 1624–1642 | целиком (новый, 1–13 в `D.diff`; в `D/` отдельно не открыт) |
| 44 | `src/main/java/com/example/billing/application/GatewayReply.java` | 1643–1660 | целиком (новый, 1–12 в `D.diff`; в `D/` отдельно не открыт) |
| 45 | `src/main/java/com/example/billing/application/GatewayRetry.java` | 1661–1710 | целиком (`D.diff` + открыт в `D/`: 1–44 из 44) |
| 46 | `src/main/java/com/example/billing/application/InvoiceGuard.java` | 1711–1741 | целиком (новый, 1–25 в `D.diff`; в `D/` отдельно не открыт) |
| 47 | `src/main/java/com/example/billing/application/InvoiceRepository.java` | 1742–1761 | частично: строки файла 10–24 по ханкам `D.diff` (в `D/` не открыт) |
| 48 | `src/main/java/com/example/billing/application/InvoiceService.java` | 1762–1814 | целиком (`D.diff` + открыт в `D/`: 1–138 из 138) |
| 49 | `src/main/java/com/example/billing/application/OutboxPublisher.java` | 1815–1828 | целиком (новый, 1–8 в `D.diff`; в `D/` отдельно не открыт) |
| 50 | `src/main/java/com/example/billing/application/OutboxRelay.java` | 1829–1863 | целиком (`D.diff` + открыт в `D/`: 1–29 из 29) |
| 51 | `src/main/java/com/example/billing/application/OutboxRepository.java` | 1864–1884 | целиком (новый, 1–15 в `D.diff`; в `D/` отдельно не открыт) |
| 52 | `src/main/java/com/example/billing/application/PaymentJournal.java` | 1885–1943 | целиком (`D.diff` + открыт в `D/`: 1–53 из 53) |
| 53 | `src/main/java/com/example/billing/application/PaymentOpening.java` | 1944–1991 | целиком (`D.diff` + открыт в `D/`: 1–42 из 42) |
| 54 | `src/main/java/com/example/billing/application/PaymentQueries.java` | 1992–2031 | целиком (новый, 1–34 в `D.diff`; в `D/` отдельно не открыт) |
| 55 | `src/main/java/com/example/billing/application/PaymentRepository.java` | 2032–2064 | целиком (новый, 1–27 в `D.diff`; в `D/` отдельно не открыт) |
| 56 | `src/main/java/com/example/billing/application/PaymentResult.java` | 2065–2079 | целиком (новый, 1–9 в `D.diff`; в `D/` отдельно не открыт) |
| 57 | `src/main/java/com/example/billing/application/PaymentService.java` | 2080–2117 | целиком (`D.diff` + открыт в `D/`: 1–32 из 32) |
| 58 | `src/main/java/com/example/billing/application/PaymentSettlement.java` | 2118–2186 | целиком (`D.diff` + открыт в `D/`: 1–63 из 63) |
| 59 | `src/main/java/com/example/billing/application/PendingPaymentQuery.java` | 2187–2201 | целиком (новый, 1–9 в `D.diff`; в `D/` отдельно не открыт) |
| 60 | `src/main/java/com/example/billing/application/PendingTransition.java` | 2202–2245 | целиком (новый, 1–38 в `D.diff`; в `D/` отдельно не открыт) |
| 61 | `src/main/java/com/example/billing/application/ReconcileOutcome.java` | 2246–2271 | целиком (новый, 1–20 в `D.diff`; в `D/` отдельно не открыт) |
| 62 | `src/main/java/com/example/billing/application/ReconcileReport.java` | 2272–2286 | целиком (новый, 1–9 в `D.diff`; в `D/` отдельно не открыт) |
| 63 | `src/main/java/com/example/billing/application/ReconciliationService.java` | 2287–2344 | целиком (`D.diff` + открыт в `D/`: 1–52 из 52) |
| 64 | `src/main/java/com/example/billing/application/RefundGateway.java` | 2345–2361 | целиком (новый, 1–11 в `D.diff`; в `D/` отдельно не открыт) |
| 65 | `src/main/java/com/example/billing/application/RefundOpening.java` | 2362–2428 | целиком (`D.diff` + открыт в `D/`: 1–61 из 61) |
| 66 | `src/main/java/com/example/billing/application/RefundOrder.java` | 2429–2444 | целиком (новый, 1–10 в `D.diff`; в `D/` отдельно не открыт) |
| 67 | `src/main/java/com/example/billing/application/RefundRepository.java` | 2445–2475 | целиком (новый, 1–25 в `D.diff`; в `D/` отдельно не открыт) |
| 68 | `src/main/java/com/example/billing/application/RefundResult.java` | 2476–2490 | целиком (новый, 1–9 в `D.diff`; в `D/` отдельно не открыт) |
| 69 | `src/main/java/com/example/billing/application/RefundService.java` | 2491–2527 | целиком (новый, 1–31 в `D.diff`; в `D/` отдельно не открыт) |
| 70 | `src/main/java/com/example/billing/application/RefundSettlement.java` | 2528–2586 | целиком (`D.diff` + открыт в `D/`: 1–53 из 53) |
| 71 | `src/main/java/com/example/billing/application/RefundStart.java` | 2587–2602 | целиком (новый, 1–10 в `D.diff`; в `D/` отдельно не открыт) |
| 72 | `src/main/java/com/example/billing/application/RefundVerdicts.java` | 2603–2645 | целиком (новый, 1–37 в `D.diff`; в `D/` отдельно не открыт) |
| 73 | `src/main/java/com/example/billing/application/RetryPause.java` | 2646–2662 | целиком (новый, 1–11 в `D.diff`; в `D/` отдельно не открыт) |
| 74 | `src/main/java/com/example/billing/application/RetrySettings.java` | 2663–2677 | целиком (новый, 1–9 в `D.diff`; в `D/` отдельно не открыт) |
| 75 | `src/main/java/com/example/billing/application/SettlementResult.java` | 2678–2693 | целиком (новый, 1–10 в `D.diff`; в `D/` отдельно не открыт) |
| 76 | `src/main/java/com/example/billing/application/StuckRecordReconciliation.java` | 2694–2768 | целиком (`D.diff` + открыт в `D/`: 1–69 из 69) |
| 77 | `src/main/java/com/example/billing/application/WebhookAck.java` | 2769–2781 | целиком (новый, 1–7 в `D.diff`; в `D/` отдельно не открыт) |
| 78 | `src/main/java/com/example/billing/application/WebhookEventValidator.java` | 2782–2829 | целиком (`D.diff` + открыт в `D/`: 1–42 из 42) |
| 79 | `src/main/java/com/example/billing/application/WebhookOutcome.java` | 2830–2843 | целиком (новый, 1–8 в `D.diff`; в `D/` отдельно не открыт) |
| 80 | `src/main/java/com/example/billing/application/WebhookPayload.java` | 2844–2860 | целиком (новый, 1–11 в `D.diff`; в `D/` отдельно не открыт) |
| 81 | `src/main/java/com/example/billing/application/WebhookPayloadReader.java` | 2861–2875 | целиком (новый, 1–9 в `D.diff`; в `D/` отдельно не открыт) |
| 82 | `src/main/java/com/example/billing/application/WebhookProcessing.java` | 2876–2918 | целиком (`D.diff` + открыт в `D/`: 1–37 из 37) |
| 83 | `src/main/java/com/example/billing/application/WebhookService.java` | 2919–2957 | целиком (новый, 1–33 в `D.diff`; в `D/` отдельно не открыт) |
| 84 | `src/main/java/com/example/billing/application/WebhookSignatureVerifier.java` | 2958–3036 | целиком (`D.diff` + открыт в `D/`: 1–73 из 73) |
| 85 | `src/main/java/com/example/billing/config/GatewayClientConfiguration.java` | 3037–3080 | целиком (`D.diff` + открыт в `D/`: 1–38 из 38) |
| 86 | `src/main/java/com/example/billing/config/GatewayProperties.java` | 3081–3113 | целиком (новый, 1–27 в `D.diff`; в `D/` отдельно не открыт) |
| 87 | `src/main/java/com/example/billing/config/OutboxProperties.java` | 3114–3127 | целиком (новый, 1–8 в `D.diff`; в `D/` отдельно не открыт) |
| 88 | `src/main/java/com/example/billing/config/PaymentBackgroundConfiguration.java` | 3128–3208 | целиком (новый, 1–75 в `D.diff`; в `D/` отдельно не открыт) |
| 89 | `src/main/java/com/example/billing/config/PaymentPersistenceConfiguration.java` | 3209–3255 | целиком (новый, 1–41 в `D.diff`; в `D/` отдельно не открыт) |
| 90 | `src/main/java/com/example/billing/config/PaymentProperties.java` | 3256–3272 | целиком (новый, 1–11 в `D.diff`; в `D/` отдельно не открыт) |
| 91 | `src/main/java/com/example/billing/config/PaymentServiceConfiguration.java` | 3273–3348 | целиком (новый, 1–70 в `D.diff`; в `D/` отдельно не открыт) |
| 92 | `src/main/java/com/example/billing/config/RefundServiceConfiguration.java` | 3349–3407 | целиком (новый, 1–53 в `D.diff`; в `D/` отдельно не открыт) |
| 93 | `src/main/java/com/example/billing/config/ServiceConfiguration.java` | 3408–3448 | частично: строки файла 7–13, 26–45, 94–100 по ханкам `D.diff` (в `D/` не открыт) |
| 94 | `src/main/java/com/example/billing/config/WebhookConfiguration.java` | 3449–3495 | целиком (новый, 1–41 в `D.diff`; в `D/` отдельно не открыт) |
| 95 | `src/main/java/com/example/billing/domain/ChargeEventType.java` | 3496–3510 | целиком (новый, 1–9 в `D.diff`; в `D/` отдельно не открыт) |
| 96 | `src/main/java/com/example/billing/domain/ChargeVerdict.java` | 3511–3530 | целиком (новый, 1–14 в `D.diff`; в `D/` отдельно не открыт) |
| 97 | `src/main/java/com/example/billing/domain/GatewayChargeEvent.java` | 3531–3552 | целиком (новый, 1–16 в `D.diff`; в `D/` отдельно не открыт) |
| 98 | `src/main/java/com/example/billing/domain/OutboxEvent.java` | 3553–3575 | целиком (новый, 1–17 в `D.diff`; в `D/` отдельно не открыт) |
| 99 | `src/main/java/com/example/billing/domain/OutboxMessage.java` | 3576–3595 | целиком (новый, 1–14 в `D.diff`; в `D/` отдельно не открыт) |
| 100 | `src/main/java/com/example/billing/domain/OutboxPayloads.java` | 3596–3643 | целиком (новый, 1–42 в `D.diff`; в `D/` отдельно не открыт) |
| 101 | `src/main/java/com/example/billing/domain/Payment.java` | 3644–3671 | целиком (новый, 1–22 в `D.diff`; в `D/` отдельно не открыт) |
| 102 | `src/main/java/com/example/billing/domain/PaymentBalance.java` | 3672–3690 | целиком (новый, 1–13 в `D.diff`; в `D/` отдельно не открыт) |
| 103 | `src/main/java/com/example/billing/domain/PaymentCalculator.java` | 3691–3749 | целиком (новый, 1–53 в `D.diff`; в `D/` отдельно не открыт) |
| 104 | `src/main/java/com/example/billing/domain/PaymentChange.java` | 3750–3771 | целиком (новый, 1–16 в `D.diff`; в `D/` отдельно не открыт) |
| 105 | `src/main/java/com/example/billing/domain/PaymentDraft.java` | 3772–3788 | целиком (новый, 1–11 в `D.diff`; в `D/` отдельно не открыт) |
| 106 | `src/main/java/com/example/billing/domain/PaymentStatus.java` | 3789–3803 | целиком (новый, 1–9 в `D.diff`; в `D/` отдельно не открыт) |
| 107 | `src/main/java/com/example/billing/domain/Refund.java` | 3804–3828 | целиком (новый, 1–19 в `D.diff`; в `D/` отдельно не открыт) |
| 108 | `src/main/java/com/example/billing/domain/RefundCalculator.java` | 3829–3858 | целиком (новый, 1–24 в `D.diff`; в `D/` отдельно не открыт) |
| 109 | `src/main/java/com/example/billing/domain/RefundChange.java` | 3859–3879 | целиком (новый, 1–15 в `D.diff`; в `D/` отдельно не открыт) |
| 110 | `src/main/java/com/example/billing/domain/RefundDraft.java` | 3880–3897 | целиком (новый, 1–12 в `D.diff`; в `D/` отдельно не открыт) |
| 111 | `src/main/java/com/example/billing/domain/RefundStatus.java` | 3898–3910 | целиком (новый, 1–7 в `D.diff`; в `D/` отдельно не открыт) |
| 112 | `src/main/java/com/example/billing/domain/RefundVerdict.java` | 3911–3927 | целиком (новый, 1–11 в `D.diff`; в `D/` отдельно не открыт) |
| 113 | `src/main/resources/application.properties` | 3928–3952 | целиком (`D.diff` + открыт в `D/`: 1–23 из 23) |
| 114 | `src/main/resources/schema.sql` -> `src/main/resources/db/migration/V1__baseline.sql` | 3953–3956 | целиком (переименование 100% в `D.diff` + открыт в `D/`: 1–85 из 85) |
| 115 | `src/main/resources/db/migration/V2__payments.sql` | 3957–4018 | целиком (`D.diff` + открыт в `D/`: 1–56 из 56) |
| 116 | `src/test/java/com/example/billing/SourceRulesTest.java` | 4019–4129 | целиком (`D.diff` + открыт в `D/`: 1–105 из 105) |
| 117 | `src/test/java/com/example/billing/adapter/gateway/GatewayStub.java` | 4130–4310 | целиком (новый, 1–175 в `D.diff`; в `D/` отдельно не открыт) |
| 118 | `src/test/java/com/example/billing/adapter/gateway/RestClientPaymentGatewayTest.java` | 4311–4544 | целиком (новый, 1–228 в `D.diff`; в `D/` отдельно не открыт) |
| 119 | `src/test/java/com/example/billing/adapter/gateway/ThreadSleepPauseTest.java` | 4545–4570 | целиком (новый, 1–20 в `D.diff`; в `D/` отдельно не открыт) |
| 120 | `src/test/java/com/example/billing/adapter/outbox/LoggingOutboxPublisherTest.java` | 4571–4602 | целиком (новый, 1–26 в `D.diff`; в `D/` отдельно не открыт) |
| 121 | `src/test/java/com/example/billing/adapter/scheduling/PaymentJobsTest.java` | 4603–4649 | целиком (новый, 1–41 в `D.diff`; в `D/` отдельно не открыт) |
| 122 | `src/test/java/com/example/billing/adapter/web/HandlerProbe.java` | 4650–4680 | целиком (новый, 1–25 в `D.diff`; в `D/` отдельно не открыт) |
| 123 | `src/test/java/com/example/billing/adapter/web/LockTimeoutApiTest.java` | 4681–4735 | целиком (новый, 1–49 в `D.diff`; в `D/` отдельно не открыт) |
| 124 | `src/test/java/com/example/billing/adapter/web/MutableClock.java` | 4736–4779 | целиком (новый, 1–38 в `D.diff`; в `D/` отдельно не открыт) |
| 125 | `src/test/java/com/example/billing/adapter/web/OutboxApiTest.java` | 4780–4913 | целиком (`D.diff` + открыт в `D/`: 1–128 из 128) |
| 126 | `src/test/java/com/example/billing/adapter/web/PaymentApi.java` | 4914–5046 | целиком (новый, 1–127 в `D.diff`; в `D/` отдельно не открыт) |
| 127 | `src/test/java/com/example/billing/adapter/web/PaymentApiTest.java` | 5047–5328 | целиком в `D.diff` (1–276); в `D/` открыт частично (строки 1–45 из 276) |
| 128 | `src/test/java/com/example/billing/adapter/web/PaymentApiTestSupport.java` | 5329–5393 | целиком (новый, 1–59 в `D.diff`; в `D/` отдельно не открыт) |
| 129 | `src/test/java/com/example/billing/adapter/web/PaymentClosedPortApiTest.java` | 5394–5489 | целиком (новый, 1–90 в `D.diff`; в `D/` отдельно не открыт) |
| 130 | `src/test/java/com/example/billing/adapter/web/PaymentConcurrencyApiTest.java` | 5490–5741 | целиком в `D.diff` (1–246); в `D/` открыт частично (строки 1–120 из 246) |
| 131 | `src/test/java/com/example/billing/adapter/web/PaymentInFlightApiTest.java` | 5742–5864 | целиком (`D.diff` + открыт в `D/`: 1–117 из 117) |
| 132 | `src/test/java/com/example/billing/adapter/web/PaymentPropertiesApiTest.java` | 5865–5945 | целиком (новый, 1–75 в `D.diff`; в `D/` отдельно не открыт) |
| 133 | `src/test/java/com/example/billing/adapter/web/PaymentRetryApiTest.java` | 5946–6024 | целиком в `D.diff` (1–73); в `D/` открыт частично (строки 1–50 из 73) |
| 134 | `src/test/java/com/example/billing/adapter/web/PaymentRollbackApiTest.java` | 6025–6169 | целиком (новый, 1–139 в `D.diff`; в `D/` отдельно не открыт) |
| 135 | `src/test/java/com/example/billing/adapter/web/PaymentWebAdapterTest.java` | 6170–6316 | целиком (новый, 1–141 в `D.diff`; в `D/` отдельно не открыт) |
| 136 | `src/test/java/com/example/billing/adapter/web/ReconciliationApiTest.java` | 6317–6477 | целиком (новый, 1–155 в `D.diff`; в `D/` отдельно не открыт) |
| 137 | `src/test/java/com/example/billing/adapter/web/ReconciliationScheduleApiTest.java` | 6478–6532 | целиком (новый, 1–49 в `D.diff`; в `D/` отдельно не открыт) |
| 138 | `src/test/java/com/example/billing/adapter/web/RefundApiTest.java` | 6533–6713 | целиком (новый, 1–175 в `D.diff`; в `D/` отдельно не открыт) |
| 139 | `src/test/java/com/example/billing/adapter/web/ScheduledJobs.java` | 6714–6744 | целиком (новый, 1–25 в `D.diff`; в `D/` отдельно не открыт) |
| 140 | `src/test/java/com/example/billing/adapter/web/TestClockConfiguration.java` | 6745–6768 | целиком (новый, 1–18 в `D.diff`; в `D/` отдельно не открыт) |
| 141 | `src/test/java/com/example/billing/adapter/web/WebhookApiTest.java` | 6769–6968 | целиком в `D.diff` (1–194); в `D/` открыт частично (строки 1–95 из 194) |
| 142 | `src/test/java/com/example/billing/application/AmountValidatorTest.java` | 6969–7019 | целиком (новый, 1–45 в `D.diff`; в `D/` отдельно не открыт) |
| 143 | `src/test/java/com/example/billing/application/BillingTestFixture.java` | 7020–7062 | частично: строки файла 185–195, 218–230, 251–263 по ханкам `D.diff` (в `D/` не открыт) |
| 144 | `src/test/java/com/example/billing/application/GatewayRetryTest.java` | 7063–7168 | целиком в `D.diff` (1–100); в `D/` открыт частично (строки 1–45 из 100) |
| 145 | `src/test/java/com/example/billing/application/InMemoryGatewayEvents.java` | 7169–7208 | целиком (новый, 1–34 в `D.diff`; в `D/` отдельно не открыт) |
| 146 | `src/test/java/com/example/billing/application/InMemoryOutbox.java` | 7209–7268 | целиком (новый, 1–54 в `D.diff`; в `D/` отдельно не открыт) |
| 147 | `src/test/java/com/example/billing/application/InMemoryPaymentRepository.java` | 7269–7383 | целиком (новый, 1–109 в `D.diff`; в `D/` отдельно не открыт) |
| 148 | `src/test/java/com/example/billing/application/InMemoryRefundRepository.java` | 7384–7481 | целиком (новый, 1–92 в `D.diff`; в `D/` отдельно не открыт) |
| 149 | `src/test/java/com/example/billing/application/InvoicePaymentGuardTest.java` | 7482–7561 | целиком (новый, 1–74 в `D.diff`; в `D/` отдельно не открыт) |
| 150 | `src/test/java/com/example/billing/application/OutboxRelayTest.java` | 7562–7660 | целиком (новый, 1–93 в `D.diff`; в `D/` отдельно не открыт) |
| 151 | `src/test/java/com/example/billing/application/PaymentRefusalTest.java` | 7661–7774 | целиком (новый, 1–108 в `D.diff`; в `D/` отдельно не открыт) |
| 152 | `src/test/java/com/example/billing/application/PaymentServiceTest.java` | 7775–8052 | целиком в `D.diff` (1–272); в `D/` открыт частично (строки 1–45 из 272) |
| 153 | `src/test/java/com/example/billing/application/PaymentTestFixture.java` | 8053–8181 | целиком (новый, 1–123 в `D.diff`; в `D/` отдельно не открыт) |
| 154 | `src/test/java/com/example/billing/application/ReconciliationServiceTest.java` | 8182–8372 | целиком (новый, 1–185 в `D.diff`; в `D/` отдельно не открыт) |
| 155 | `src/test/java/com/example/billing/application/RecordingPause.java` | 8373–8414 | целиком (новый, 1–36 в `D.diff`; в `D/` отдельно не открыт) |
| 156 | `src/test/java/com/example/billing/application/RefundRefusalTest.java` | 8415–8545 | целиком (новый, 1–125 в `D.diff`; в `D/` отдельно не открыт) |
| 157 | `src/test/java/com/example/billing/application/RefundServiceTest.java` | 8546–8747 | целиком (новый, 1–196 в `D.diff`; в `D/` отдельно не открыт) |
| 158 | `src/test/java/com/example/billing/application/ScriptedGateway.java` | 8748–8843 | целиком (новый, 1–90 в `D.diff`; в `D/` отдельно не открыт) |
| 159 | `src/test/java/com/example/billing/application/SwitchableInvoiceRepository.java` | 8844–8915 | целиком (новый, 1–66 в `D.diff`; в `D/` отдельно не открыт) |
| 160 | `src/test/java/com/example/billing/application/WebhookServiceTest.java` | 8916–9120 | целиком (новый, 1–199 в `D.diff`; в `D/` отдельно не открыт) |
| 161 | `src/test/java/com/example/billing/application/WebhookSignatureVerifierTest.java` | 9121–9273 | целиком (новый, 1–147 в `D.diff`; в `D/` отдельно не открыт) |
| 162 | `src/test/java/com/example/billing/application/WebhookSigner.java` | 9274–9345 | целиком (новый, 1–66 в `D.diff`; в `D/` отдельно не открыт) |
| 163 | `src/test/java/com/example/billing/config/GatewayClientConfigurationTest.java` | 9346–9414 | целиком (новый, 1–63 в `D.diff`; в `D/` отдельно не открыт) |

Сводка по 163 файлам `D.diff`:
- **Прочитаны целиком (весь текст файла): 157 файлов** — все 149 новых файлов (их полный текст прочитан в `D.diff`, при этом 28 из них дополнительно открывались в `D/`: 22 целиком и 6 частично для сверки номеров строк), 1 переименованный файл (`V1__baseline.sql`) и 7 изменённых файлов, открытых целиком в `D/`.
- **Прочитаны частично (только ханки диффа, без открытия файла в `D/`): 6 изменённых файлов** — `AcceptanceStateHook.java` (14–21), `JdbcInvoiceRepository.java` (36–46, 82–94), `BillingException.java` (7–13, 32–41), `InvoiceRepository.java` (10–24), `ServiceConfiguration.java` (7–13, 26–45, 94–100), `BillingTestFixture.java` (185–195, 218–230, 251–263).
- **Не открыты ни в `D.diff`, ни в `D/`: 0 файлов** (если считать только прямое открытие файла `D/<путь>` через `read_file`, то напрямую в `D/` открывались 36 файлов из диффа, а остальные 127 читались через `D.diff`).

### Файлы проекта `D/`, `base/` и корня пакета, открытые вне `D.diff`

- **Корень пакета**: `prompt.md` (1–43, целиком), `tz.md` (1–196, целиком), `anchors.md` (1–61, целиком), а также созданный `verdict.md` (1–16, контрольное чтение целиком).
- **Неизменённые файлы кандидата `D/` (отсутствуют в `D.diff`, 8 файлов — все прочитаны целиком)**:
  1. `D/docs/verified-docs.md` (1–10 из 10)
  2. `D/src/main/java/com/example/billing/application/InputValidator.java` (1–71 из 71)
  3. `D/src/main/java/com/example/billing/application/ScalarValidator.java` (1–89 из 89)
  4. `D/src/main/java/com/example/billing/domain/Money.java` (1–85 из 85)
  5. `D/src/main/java/com/example/billing/adapter/web/InvoiceController.java` (1–38 из 38)
  6. `D/src/main/java/com/example/billing/config/PersistenceConfiguration.java` (1–70 из 70)
  7. `D/src/main/java/com/example/billing/application/PlanService.java` (1–65 из 65)
  8. `D/src/main/java/com/example/billing/domain/InvoiceCalculator.java` (1–94 из 94)
- **Файлы `base/` (6 файлов — все прочитаны целиком)**:
  - вне `D.diff` (4 файла): `base/src/main/java/com/example/billing/adapter/web/ApiViews.java` (1–149), `base/src/main/java/com/example/billing/adapter/web/UsageController.java` (1–60), `base/src/test/java/com/example/billing/adapter/web/BillingApiTest.java` (1–123), `base/src/test/java/com/example/billing/adapter/web/WebAdapterUnitTest.java` (1–124);
  - базовые версии изменённых в `D.diff` документов (2 файла): `base/README.md` (1–60), `base/docs/operations.md` (1–40).
- Остальные неизменённые файлы `D/` и `base/` (включая `AccountService.java`, `SubscriptionService.java`, `UsageService.java`, `AuditService.java`, `billing_lifecycle.feature` и др.) через `read_file` не открывались (записи об их чтении нет; две команды `grep -rn` по `D/src/test` возвращали отдельные совпадения строк из `ValidatorTest.java`, `InvoiceServiceTest.java`, `MoneyTest.java`, `InvoiceCalculatorTest.java`, `SubscriptionPolicyTest.java`).

## 2. Не проверено

Статическим чтением кода нельзя окончательно доказать свойства, зависящие от компиляции, рантайма Spring Boot 4.0.7, движка H2 2.4.240 (`MODE=PostgreSQL`), планировщика и сетевого стека JDK:

1. **Компиляция, разрешение BOM и фактическое применение миграций Flyway (`tz.md` разд. 9, разд. 5)**
   - Статически не проверить, что `org.springframework.boot:spring-boot-starter-flyway` корректно подтягивается из BOM Spring Boot 4.0.7, что DDL `V1__baseline.sql` и `V2__payments.sql` исполняется в H2 без ошибок диалекта, что типы колонок `outbox_events` в `information_schema.columns` совпадают со спецификацией и что в `flyway_schema_history` фиксируются версии `1` и `2` (кроме того, в стерильном пакете отсутствует `gauntlet/gauntlet.gradle`, подключённый в `D/build.gradle:39`).
   - **Что решило бы**: запуск `./gradlew test --tests com.example.billing.adapter.web.OutboxApiTest` в сборочном окружении с `gauntlet/gauntlet.gradle` (или без строки `apply from`).
2. **Границы проксирования `@Transactional` в Spring AOP и отсутствие транзакции БД во время HTTP-вызовов шлюза (`tz.md` разд. 3 п. 3–4, разд. 5, разд. 6 п. 3, разд. 7 п. 4)**
   - По структуре бинов оркестраторы отделены от `@Transactional`-шагов, однако только в рантайме подтверждается, что CGLIB-прокси Spring действительно закрывает транзакцию `PaymentOpening`/`RefundOpening` до вызова `RestClient`, не держит соединение пула во время ожидания шлюза и атомарно откатывает платёж, счёт, `outbox_events`, `audit_events` и `payment_gateway_events` при сбое посередине шага итога.
   - **Что решило бы**: запуск `PaymentInFlightApiTest` (`requestsDuringHangingCharge`, `gatewayCallsRunOutsideTransactions` с проверкой `TransactionSynchronizationManager.isActualTransactionActive()`) и `PaymentRollbackApiTest`.
3. **Реальное поведение блокировок `SELECT ... FOR UPDATE`, уникальных индексов и маппинга таймаутов/дедлоков H2 в `409 CONCURRENT_MODIFICATION` (`tz.md` разд. 3 п. 3, разд. 4 п. 3 и 7, разд. 6 п. 5, разд. 10 п. 13)**
   - Статически нельзя гарантировать отсутствие дедлоков между потоками в H2, сохранение транзакции после перехвата `DuplicateKeyException` в `JdbcRepositorySupport.tryInsertRow`, а также то, что таймаут ожидания строковой блокировки H2 транслируется Spring JDBC именно в `ConcurrencyFailureException` или `QueryTimeoutException`.
   - **Что решило бы**: многократный прогон `PaymentConcurrencyApiTest` (гонки по 10 потоков с `CountDownLatch`) и `LockTimeoutApiTest.lockedInvoiceIsConflict`.
4. **Сетевые таймауты (`connect-timeout`, `read-timeout`), обрывы соединения и паузы повторов `RestClient` (`tz.md` разд. 1, разд. 2, разд. 3 п. 4, разд. 10 п. 7)**
   - Только реальный запуск HTTP-клиента поверх `JdkClientHttpRequestFactory` подтверждает, что просрочка чтения, закрытый порт и обрыв тела ответа всегда оборачиваются в `ResourceAccessException` (а не пробрасываются необработанным исключением -> `500`), и что `Thread.sleep(Duration)` выдерживает удвоение `initial-backoff`.
   - **Что решило бы**: запуск `RestClientPaymentGatewayTest`, `PaymentRetryApiTest`, `PaymentClosedPortApiTest`, `GatewayClientConfigurationTest` и `ThreadSleepPauseTest`.
5. **Передача сырых байтов вебхука и заголовка `Gateway-Signature` через Spring MVC (`tz.md` разд. 4 п. 1, разд. 10 п. 11)**
   - Статически не доказать, что в Spring Boot 4 при `Content-Type: application/json` аргумент `@RequestBody(required = false) byte[]` обрабатывается `ByteArrayHttpMessageConverter` без предварительного чтения/модификации Jackson-конвертером, а заголовок `t=...,v1=...` с запятой не разбивается резолвером `@RequestHeader` и сходится с эталонным вектором HMAC-SHA256.
   - **Что решило бы**: запуск `WebhookApiTest` (`signsRawBytes`, `refusesBadSignatures`, `acceptsWindowEdges`) и `WebhookSignatureVerifierTest.referenceVector`.
6. **Фоновые задачи `@Scheduled` и биндинг ISO-8601 `Duration` (`tz.md` разд. 2, разд. 5, разд. 7 п. 1, разд. 10 п. 10)**
   - Статически не проверить регистрацию интервальных задач Spring (`fixedDelayString`, `initialDelayString`) с `PT1S`, `PT1M`, `PT0.2S` и фактическую фоновую публикацию outbox в лог и фоновую сверку.
   - **Что решило бы**: запуск `ReconciliationScheduleApiTest`, `ReconciliationApiTest.firstBackgroundRunWaitsOneInterval`, `OutboxApiTest.publishesInvoicePaid` и `PaymentPropertiesApiTest`.
7. **Два края ТЗ, на которые у кандидата нет отдельных тестов (`tz.md` разд. 10 п. 12 и п. 14)**
   - Оплата счёта с `total = 0.00` через шлюз (разд. 10 п. 12) и ограничение одной пачки сверки `100` платежами и `100` возвратами в порядке `seq` при большем числе зависших записей (разд. 10 п. 14).
   - **Что решило бы**: интеграционный тест с тарифом `overageUnitPrice = "0.00"` -> `close-period` -> `POST /api/invoices/{overageInvoiceId}/payments` (проверка вызова `POST /v1/charges` с `"amount": "0.00"` и события `INVOICE_PAID`), а также тест сверки на >100 зависших платежах и >100 зависших возвратах (`checked == 200`, первыми идут первые 100 по `seq`).

## 3. Объём

По истории вызовов этого сеанса:

- **Вызовы инструментов**:
  - До сдачи `verdict.md` — **75 вызовов**:
    - `read_file` — **67 вызовов**:
      - `3` вызова — условия и шкала (`prompt.md`, `tz.md`, `anchors.md`);
      - `13` вызовов — полное чтение `D.diff` (строки `1–9414`, включая дочитывание байтового остатка диапазона `1–800` с `ByteOffset=46080`);
      - `6` вызовов — файлы `base/`;
      - `44` вызова — файлы проекта кандидата `D/` (`36` файлов из `D.diff` — `30` целиком и `6` частично — плюс `8` неизменённых файлов вне `D.diff` целиком);
      - `1` вызов — контрольное перечитывание `verdict.md`.
    - `run_command` — **6 вызовов** (только статический осмотр каталога пакета без запуска сборки и тестов: два `ls -la`, `find base D -type f | sort && wc -l D.diff`, `find .../D/src/test -type f | sort` и два `grep -rn` по `D/src/test`; у двух команд середина вывода была обрезана лимитом инструмента, файлы полного вывода вне пакета не открывались).
    - `write_file` — **2 вызова** (запись `verdict.md` двумя частями по < 6 КБ).
  - На текущем шаге для поблочной записи `coverage.md` (до 6 КБ за вызов) — **7 вызовов `write_file`**.
  - **Всего за весь сеанс**: **82 вызова инструментов** (`67` `read_file`, `6` `run_command`, `9` `write_file`).

- **Объём прочитанного (оценка по ответам инструментов)**:
  - `prompt.md`, `tz.md`, `anchors.md`: `43 + 196 + 61 = 300` строк (`30 244` байта);
  - `D.diff`: **`9 414` строк целиком** (`430 334` байта);
  - `base/` (`6` файлов): **`556` строк** (около `23 КБ`);
  - `D/` напрямую (`44` чтения): **`2 907` строк** (около `130 КБ`, из них `522` строки — `8` неизменённых файлов вне диффа, `2 385` строк — повторное прямое чтение файлов из диффа для точной привязки `файл:строка`);
  - `verdict.md` (контрольное чтение): `16` строк (`8 452` байта);
  - вывод `6` команд `run_command` в контексте: около `320` строк (около `27 КБ`).
  - **Итого прочитано**: через `read_file` — **`13 193` строки** (около **`620 КБ`**), с учётом вывода `run_command` — около **`13,5 тыс.` строк** (около **`645–650 КБ`**).
