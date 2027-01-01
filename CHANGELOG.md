# Changelog

История ревизий метода Gauntlet и бандла эталонного набора. Документы в репозитории версионируются вместе:
ревизия инструкции `gauntlet-method-universal.md` и ревизия бандла `gauntlet-kit-bundle.md` совпадают.

## Ревизия 5.8.0 — 2027-01-01

Пакет стандартизации 2: AppSec 2026 в `SecurityGate`, эксплуатационная готовность и наблюдаемость (`standards.observability`),
отказоустойчивость интеграций и фоновых задач (`standards.resilience`), единый стандарт HTTP API контрактов RFC 9457
(`standards.httpContract`), контроль обратной совместимости контрактов (`standards.compatibility`) и ужесточение
`standards.nullSafety` (`docs/drafts/kit-5.4.0/contract.md`, редакция 12; в манифесте `142` файла: `+4` новых файла):

- **Актуализация AppSec 2026 в `SecurityGate` (`tools/security/SecurityHttpAuth.java`, `29` правил `KNOWN_RULES`)**: обязательные
  положительные connect+read таймауты для `RestClient`, `WebClient`, `java.net.http.HttpClient`/`HttpRequest` и `RestTemplate` по
  инлайн-цепочкам, локальным билдерам, параметрам `*.Builder` и межфайловым фабрикам (`SEC_JAVA_HTTP_NO_TIMEOUT`);
  deny-by-default авторизация ручек `@RestController`/`@Controller` через методные/классовые/интерфейсные
  `@PreAuthorize`/`@PostAuthorize`/`@RolesAllowed`/`@Secured`/`@DenyAll` или глобальный `SecurityFilterChain` с
  `.anyRequest().authenticated()` без открытых Ant-паттернов (`SEC_JAVA_ENDPOINT_UNAUTHENTICATED`); запрет привязки мутирующих тел
  к нетипизированным `Map`/`JsonNode`/`Object` и прямого слияния в сущности (`SEC_JAVA_MASS_ASSIGNMENT`); защита от CRLF Log
  Injection при логировании внешних строк без очистки `\r`/`\n` или однострочного `@Pattern` (`SEC_JAVA_LOG_INJECTION`).
- **Наблюдаемость, отказоустойчивость и HTTP-контракты RFC 9457 (`standards.observability`, `standards.resilience`,
  `standards.httpContract`, `default on`)**: новый модуль `tools/standards/StandardsRuntime.java` и байткодовые проверки в
  `ArchitectureTest.java` (`23` теста) проверяют `server.shutdown=graceful` + `timeout-per-shutdown-phase`
  (`OBS_GRACEFUL_SHUTDOWN`), K8s liveness/readiness пробы (`OBS_K8S_PROBES`), корреляцию W3C/OTel `traceId`/`spanId` или
  `logging.structured.format.*` (`OBS_TRACE_CORRELATION`), отсутствие неконстантной склейки `+`/`String.format` в SLF4J
  (`OBS_SLF4J_CONCAT`), сохранение `Throwable` стектрейса и запрет `printStackTrace()` (`OBS_LOST_STACKTRACE`), маскирование
  секретов и ПДн в `record`/Lombok/рукописных `toString()` (`OBS_PII_TOSTRING`), конечные ретраи и DLQ/отказ от бесконечного
  requeue на `@RabbitListener`/`@KafkaListener` (`RES_BROKER_INFINITE_RETRY`), распределённые блокировки `@Scheduled` через
  `@SchedulerLock`/`LockProvider`/`SKIP LOCKED` (`RES_SCHEDULED_NO_LOCK`), возврат RFC 9457 `ProblemDetail`/`ErrorResponse` в
  `@ExceptionHandler` (`HTTP_PROBLEM_DETAIL`), обязательный `@Valid`/`@Validated` на структурированных `@RequestBody`/`@RequestPart`/
  `@ModelAttribute` (`HTTP_MISSING_VALID`), ограничение списковых `GET`-ручек (`Pageable`/`@Max`) и `max-page-size` ≤ `1000`
  (`HTTP_UNBOUNDED_LIST`).
- **Обратная совместимость контрактов (`standards.compatibility`, `default on`) и `standards.nullSafety`**: модуль
  `tools/standards/StandardsCompatibility.java` (с файлом исключений человека `config/compatibility-allowlist.txt` и надзором
  `stop_gate.py` за OpenAPI, AsyncAPI и JSON/YAML-схемами) выполняет структурный diff OpenAPI (`COMPAT_OPENAPI_BREAKING`),
  AsyncAPI / JSON/YAML-схем (`COMPAT_SCHEMA_BREAKING`) и верхнеуровневых/вложенных публичных контрактных Java DTO/`record`/`enum`
  (`COMPAT_DTO_BREAKING`) относительно `merge-base(baseRef, HEAD)` с коиндуктивным раскрытием `$ref`/`allOf`/`anyOf`/`oneOf` без циклов, позиционным
  сопоставлением шаблонных параметров пути `path#<idx>` и изоляцией соседних модулей монорепозитория; в `gradle/standards.gradle`
  `scanNullMarkedPackages` исключает сгенерированные корни под `build/`, а `checkNullSafety` разбирает как отдельные флаги, так и единый аргумент
  `javac` `"-Xplugin:ErrorProne ..."` и расширение `errorprone` (`enabled`/`isEnabled()`), блокируя отключение/понижение/исключение
  `NullAway` (`-proc:none`, `-proc:only`, `-Xep:NullAway` без `:ERROR`, `-Xep:NullAway:OFF|WARN|SUGGESTION|DEFAULT`,
  `-XepCompilingTestOnlyCode`, `-XepDisableAllChecks`, `-XepDisableAllWarnings`, `-XepAllErrorsAsWarnings`, `-XepAllSuggestionsAsWarnings`,
  `-XepExcludedPaths`, `UnannotatedSubPackages`/`UnannotatedClasses`, `compileJava.enabled=false`, `errorprone.enabled=false`), поддельные точечные и wildcard-импорты `@NullMarked` вне
  `org.jspecify.annotations`, строковые литералы `"@NullMarked"`, пару `OnlyNullMarked=true` + `AnnotatedPackages` без `@NullMarked` и `AnnotatedPackages` мимо эффективного `basePackage` / `base.package`.

| Файл | Было (байт) | Стало (байт) |
|---|---|---|
| `gauntlet/README.md` | 25655 | 26024 |
| `gauntlet/REFERENCE.md` | 88144 | 90777 |
| `gauntlet/archtest/gauntlet/architecture/ArchitectureTest.java` | 72106 | 96311 |
| `gauntlet/config/architecture.properties` | 3337 | 4070 |
| `gauntlet/config/compatibility-allowlist.txt` | — | 484 |
| `gauntlet/config/gauntlet.properties` | 15041 | 15820 |
| `gauntlet/gauntlet.gradle` | 28534 | 28690 |
| `gauntlet/gradle/standards.gradle` | 28128 | 29581 |
| `gauntlet/hooks/stop_gate.py` | 83754 | 84837 |
| `gauntlet/install.sh` | 46136 | 46362 |
| `gauntlet/tools/SecurityGate.java` | 10678 | 10953 |
| `gauntlet/tools/StandardsGate.java` | 10657 | 10948 |
| `gauntlet/tools/security/SecurityCli.java` | 14712 | 37004 |
| `gauntlet/tools/security/SecurityHttpAuth.java` | — | 83062 |
| `gauntlet/tools/security/SecurityJavaSast.java` | 37474 | 35985 |
| `gauntlet/tools/standards/StandardsCli.java` | 84003 | 76929 |
| `gauntlet/tools/standards/StandardsCompatibility.java` | — | 82406 |
| `gauntlet/tools/standards/StandardsRedOnBase.java` | 53907 | 80799 |
| `gauntlet/tools/standards/StandardsRuntime.java` | — | 82520 |

## Ревизия 5.7.0 — 2026-12-31

Пакет стандартов данных, zero-downtime миграций БД, гигиены JPA/транзакций, динамического детектора SQL `N+1` и строгих
идиом Java 21–25 (`docs/drafts/kit-5.4.0/contract.md`, редакция 12; модульное разбиение `StandardsGate.java` →
`tools/standards/*`; в манифесте `138` файлов: `+7` новых файлов):

- **Модульное разбиение `StandardsGate.java` и стандарт миграций БД (`standards.dbMigrations`, `default on`)**:
  `StandardsGate.java` переведён на JEP-330 загрузчик в памяти (`10 657` Б) с пакетом `gauntlet/tools/standards/*`
  (`StandardsCli`, `StandardsDbMigrations`, `StandardsPersistence`, `StandardsRedOnBase`, `StandardsSqlGraph`); `StandardsDbMigrations` проверяет
  неизменяемость уже смерженных миграций относительно `baseRef` (`DB_IMMUTABLE_MIGRATION`, кроме `R__*.sql` Flyway и
  append-only мастер-индексов Liquibase без `changeSet`), запрет `ddl-auto` кроме `validate`/`none` (`DB_DDL_AUTO`), запрет
  одношаговых разрушающих DDL `DROP/RENAME/ALTER TYPE/TRUNCATE` (`DB_DESTRUCTIVE_DDL`), блокирующих `ADD COLUMN ... NOT NULL`
  без `DEFAULT` и `CREATE INDEX` без `CONCURRENTLY` на существующих таблицах (`DB_LOCKING_DDL`), внешних ключей без ведущего
  покрывающего индекса/PK/UNIQUE (`DB_FK_WITHOUT_INDEX`) и типов `TIMESTAMP` без часового пояса или `FLOAT`/`DOUBLE` на
  денежных колонках (`DB_UNSAFE_COLUMN_TYPE`, исключения человека — `config/db-migrations-allowlist.txt`); `stop_gate.py`
  надзирает за корневыми и вложенными `db/changelog/**` и `db/migration/**`.
- **Стандарт JPA/транзакций, межсрезовых таблиц и динамический детектор SQL `N+1` (`standards.persistence`, `default on`)**:
  `StandardsPersistence` требует явный `spring.jpa.open-in-view=false` при использовании JPA (`JPA_OPEN_IN_VIEW`), запрещает
  SQL/JPQL-запросы к таблицам и сущностям чужих срезов `modular-ddd` (`JPA_CROSS_SLICE_TABLE`) и блокирующий I/O или
  `Thread.sleep` внутри `synchronized` (`VT_PINNED_IO`); `ArchitectureTest.java` блокирует `@Transactional` на контроллерах,
  вызовы внешних HTTP/брокер-клиентов внутри `@Transactional` (с обходом внутриклассовых хелперов), межсрезовые/внешние вызовы
  из обычного `@EventListener` без `@TransactionalEventListener`, `FetchType.EAGER` на коллекциях, `CascadeType.ALL|REMOVE` на
  `@ManyToOne`/`@ManyToMany` и безлимитный `findAll()`; при наличии Hibernate в `test` задача `gauntletSqlInspector` включает
  потокобезопасный детектор `N+1` `sql/GauntletSqlInspector.java` (`persistence.maxSameSelect=10`).
- **Строгие идиомы Java 21–25 и обязательная самодиагностика находок ревью**: `ArchitectureTest.java` и `pmd-ruleset.xml`
  (`AvoidDecimalLiteralsInBigDecimalConstructor`) запрещают `java.time.*.now()` без `Clock`, легаси `Date`/`Calendar`/
  `SimpleDateFormat`, `new BigDecimal(double)` и `double`/`float` для денежных полей и геттеров, `Optional.get()`, `Optional`
  в полях и параметрах и `Executors.newCachedThreadPool`; в `coordinator.md`, `executor.md` и `pr-body.md` закреплена
  обязательная самодиагностика до правки любого `blocker` или `major` на ревью карточки, ревью в сессии и ревью после PR.

| Файл | Было, Б | Стало, Б |
|---|---:|---:|
| `gauntlet/README.md` | 24973 | 25655 |
| `gauntlet/REFERENCE.md` | 85369 | 88144 |
| `gauntlet/archtest/gauntlet/architecture/ArchitectureTest.java` | 49644 | 72106 |
| `gauntlet/config/architecture.properties` | 2799 | 3337 |
| `gauntlet/config/db-migrations-allowlist.txt` | — | 886 |
| `gauntlet/config/gauntlet.properties` | 14696 | 15041 |
| `gauntlet/config/pmd-ruleset.xml` | 11443 | 11534 |
| `gauntlet/gauntlet.gradle` | 28282 | 28534 |
| `gauntlet/gradle/standards.gradle` | 21301 | 28128 |
| `gauntlet/hooks/stop_gate.py` | 82962 | 83754 |
| `gauntlet/hooks/stop_journal.py` | 43937 | 43961 |
| `gauntlet/install.sh` | 45992 | 46136 |
| `gauntlet/roles/coordinator.md` | 16201 | 16108 |
| `gauntlet/roles/executor.md` | 8551 | 9927 |
| `gauntlet/sql/GauntletSqlInspector.java` | — | 10297 |
| `gauntlet/templates/pr-body.md` | 3152 | 3434 |
| `gauntlet/tools/StandardsGate.java` | 84749 | 10657 |
| `gauntlet/tools/standards/StandardsCli.java` | — | 84003 |
| `gauntlet/tools/standards/StandardsDbMigrations.java` | — | 84146 |
| `gauntlet/tools/standards/StandardsPersistence.java` | — | 81071 |
| `gauntlet/tools/standards/StandardsRedOnBase.java` | — | 53907 |
| `gauntlet/tools/standards/StandardsSqlGraph.java` | — | 65056 |

## Ревизия 5.6.0 — 2026-12-31

Стандарт структуры пакетов, интерфейсов, `package-private` видимости и именования Java-приложений
(`docs/drafts/kit-5.4.0/contract.md`, редакция 12; `architecture.preset` со стандартом `modular-ddd` по умолчанию; в
манифесте `131` файл):

- **Пресеты архитектуры и стартовый выбор с рекомендацией ИИ (`architecture.preset`)**: `standards.architecture` и
  `standards.packageStructure` переведены в стартовый каталог `gauntlet.properties` (`default on`); в `coordinator.md`
  закреплён выбор `architecture.preset` после чтения ТЗ (`start`) или осмотра `src/main` (`scan`) до каркаса сборки и первой
  карточки с рекомендацией по фактам проекта (`modular-ddd` — стандарт по умолчанию для сервисов от двух срезов/интеграций;
  `hexagonal-ddd` — одно расчётное ядро; `layered-transitional` — временный режим `scan` перед поэтапной нарезкой на
  `modular-ddd` с проверкой сохранённых FQN). `StandardsGate.java` и `ArchitectureTest.java` fail-closed проверяют
  обязательность и корректность `architecture.preset`, непересекаемость групп `slices`/`shared`/`technical` и чистоту
  `shared`/`domain` от Spring, JPA, Jackson, Servlet и AMQP.
- **Инкапсуляция срезов `modular-ddd`, подпакеты и `package-private` видимость (`ArchitectureTest.java`)**: внутренние
  подпакеты среза `<base>.<slice>.<subpkg>..` и любые неконтрактные типы среза закрыты от внешних срезов, а корень
  `<base>.<slice>` экспортирует только ролевые `interface` (кроме репозиториев и `@Mapper`), `record`, `enum`, `@interface` и
  `*Exception` (без JPA, `@ConfigurationProperties`, `@SpringBootApplication` и `main(String[])`); добавлены
  `noCyclesBetweenPackages` (`<base>.(**)`), эксклюзивный доступ `only.in.<подпакет>` (с неявным разрешением целевому
  пакету/классу обращаться к самому себе) и проверка `classesWithoutCrossPackageCallersArePackagePrivate`
  (`package.strictVisibility`, автоматизация строки 27 чек-листа ревьюера; приоритет рукописных корней `gauntlet.main.roots`
  перед отсевом генераторов `@Generated`/MapStruct `*Impl`).
- **Сингулярный нейминг пакетов, запрет мусорных суффиксов, стереотипы и JLS-имена**: `StandardsGate.java` и
  `ArchitectureTest.java` единым правилом проверяют `allowed.domain=` в `layered-transitional`, строчные сингулярные имена
  подпакетов без `_` (`package.naming`, относительные пути и `..` в `package.naming.allow`) и заморозку легаси-потолков
  `package.maxClasses.allow=pkg:limit` (`[1-9]\d*`); `ArchitectureTest.java` запрещает `*Util`/`*Utils`/`*Helper`/`*Helpers`/
  `*Manager`/`*Managers`/`*ServiceImpl` и `*Impl` вне `repository`/`persistence` (включая вложенные типы,
  `package.forbiddenSuffixes`) и проверяет суффиксы стереотипов (`*Controller`, `*Advice`/`*ExceptionHandler`, `*Properties`,
  `*Config`/`*Configuration`, `*Repository`, `*Exception` с учётом мета-аннотаций); в `checkstyle.xml` включены правила
  JLS-именования пакетов, типов, методов, констант (включая Unicode), полей, параметров и компонентов `record` (с допуском `_`).

| Файл | Было, Б | Стало, Б |
|---|---:|---:|
| `gauntlet/README.md` | 24556 | 24973 |
| `gauntlet/REFERENCE.md` | 82545 | 85369 |
| `gauntlet/RULES.md` | 8977 | 9212 |
| `gauntlet/archtest/gauntlet/architecture/ArchitectureTest.java` | 20397 | 49644 |
| `gauntlet/config/architecture.properties` | 2266 | 2799 |
| `gauntlet/config/checkstyle.xml` | 4946 | 6506 |
| `gauntlet/config/gauntlet.properties` | 14478 | 14696 |
| `gauntlet/gradle/standards.gradle` | 20517 | 21301 |
| `gauntlet/roles/coordinator.md` | 15756 | 16201 |
| `gauntlet/roles/executor.md` | 7725 | 8551 |
| `gauntlet/tools/StandardsGate.java` | 77342 | 84749 |

## Ревизия 5.5.1 — 2026-12-30

Модульное разбиение трёх файлов у потолка размера (`SecurityGate.java`, `IntegrityCheck.java`, `stop_gate.py`;
`docs/drafts/kit-5.4.0/contract.md`, редакция 12; в манифесте `131` файл: `+7` новых модулей; `3770` проверок
`selftest.py`), встраивание бесконфликтной раскатки `kit_update.py` / `install.sh` по итогам раскатки `5.5.0` на три
рабочих репозитория (`medius`, `medsi-integration`, `rvl-online`), закрытие технических хвостов Issue `#37` / ревью
`5.5.0` и приёмы форензики `Claude Opus 5.5` в `reviewer.md`.

- **Разбиение файлов у лимитов размера**: `gauntlet/tools/SecurityGate.java` (`84 614` → `10 678` Б) вынесен в пакет
  `gauntlet.tools.security` (`SecurityCli.java`, `SecurityArtifacts.java`, `SecurityJavaSast.java`),
  `gauntlet/tools/IntegrityCheck.java` (`84 613` → `10 830` Б) — в пакет `gauntlet.tools.integrity`
  (`IntegrityCli.java`, `IntegritySource.java`, `IntegrityLexer.java`) с сохранением JEP-330 запуска без `-cp`, а
  статусные и журнальные функции `gauntlet/hooks/stop_gate.py` (`124 324` → `82 962` Б) выделены в
  `gauntlet/hooks/stop_journal.py` без записи байткода.
- **Бесконфликтная раскатка**: добавлен ключ `human.owned=` в `gauntlet/config/gauntlet.properties` с единой
  нормализацией путей (`//`, ведущий `./`) в `guard.py`, `.github/workflows/gauntlet-kit.yml`, `CODEOWNERS` в `install.sh`
  и `agy_hooks.py settings` без форка 4 файлов набора; `install.sh` очищает выбывшие `Bash(...)`-допуски `5.4.x` из
  `.claude/settings.json`; `agy_hooks.py` и `grok_hooks.py` поддерживают откат `REPO_ROOT` в `selftest` и проброс
  `remote.publicRepositories=true` (а `agy_hooks.py` — ещё и монорепо-префикс `pfx` живого репозитория в `selftest`);
  `kit_update.py --stage` регистронезависимо (`re.I`) проверяет `role-policy.md` и оверлеи модулей на ссылки к удалённым
  ролям и файлам.
- **Закрытие технических хвостов и приёмы ревью**: `journal.gradle` финализирует список охраняемых подпроектов
  `guardedProjects` (охраняется `B4`, включая `getGuardedProjects`) и `stop_journal.py:not_run` ловит исключение целого подпроекта (`-x :sub:gauntlet*`);
  `SecurityJavaSast.java` отслеживает локальные алиасы фабрики XXE против отката `alias.setFeature(..., false)`;
  `TestCensus.java` обнаруживает унаследованные `@Nested`-классы (с защитой от циклов и дедупликацией `simpleName`) и
  гасит дочерние `T7` под упавшим контейнером `T8`; `guard.py` проверяет монтирования compose-файлов на
  `docker compose cp` в контейнер сервиса (`--index N`); `stop_gate.py` снимает `last-green-*` и `*.last-stop`
  (`|approved|ok`) при красном `--run-logged` и читает `stamp.get("journal")` без `KeyError`; `security.gradle` явно
  помечает `securityGate` и `recordMutationProbe` `notCompatibleWithConfigurationCache`; в `reviewer.md` закреплены
  вычитка диффа от малых файлов к крупным (`wc -l *.diff | sort -n`), A/B-проба на базе, сохранение живых обходов
  сабагентов (`rc=0`) и префикс `Осмотрено:`.

| Файл | Было, Б | Стало, Б |
|---|---:|---:|
| `.github/workflows/gauntlet-kit.yml` | 11970 | 13697 |
| `gauntlet/README.md` | 24504 | 24556 |
| `gauntlet/adapters/antigravity/agy_hooks.py` | 55790 | 56902 |
| `gauntlet/adapters/grok/grok_hooks.py` | 46233 | 46775 |
| `gauntlet/config/gauntlet.properties` | 14221 | 14478 |
| `gauntlet/gauntlet.gradle` | 28040 | 28282 |
| `gauntlet/gradle/journal.gradle` | 13480 | 14577 |
| `gauntlet/gradle/security.gradle` | 9132 | 9318 |
| `gauntlet/hooks/guard.py` | 308980 | 310587 |
| `gauntlet/hooks/selftest.py` | 296150 | 296665 |
| `gauntlet/hooks/stop_gate.py` | 124324 | 82962 |
| `gauntlet/hooks/stop_journal.py` | — | 43937 |
| `gauntlet/install.sh` | 44454 | 45992 |
| `gauntlet/roles/reviewer.md` | 10546 | 11548 |
| `gauntlet/tools/IntegrityCheck.java` | 84613 | 10830 |
| `gauntlet/tools/SecurityGate.java` | 84614 | 10678 |
| `gauntlet/tools/TestCensus.java` | 77280 | 78873 |
| `gauntlet/tools/integrity/IntegrityCli.java` | — | 21231 |
| `gauntlet/tools/integrity/IntegrityLexer.java` | — | 14908 |
| `gauntlet/tools/integrity/IntegritySource.java` | — | 48521 |
| `gauntlet/tools/kit_update.py` | 42299 | 44179 |
| `gauntlet/tools/security/SecurityArtifacts.java` | — | 34470 |
| `gauntlet/tools/security/SecurityCli.java` | — | 14712 |
| `gauntlet/tools/security/SecurityJavaSast.java` | — | 37474 |

## Ревизия 5.5.0 — 2026-12-27

Переход на единый четырёхролевой профиль `daily`, удаление 31 легаси-файла набора (`profile=strict` и переписи
`riskCensus`/`risk_map.py`/`risk-baseline.txt`, режима `refactor` со `specifier`/`hardener`/`checker` и
`agy_card_check.py`, `turbo.py` и движка `gherkinMutation` с `parity-run`/`parity`), встраивание безусловного контура
прикладной и артефактной безопасности `securityGate` и усиления по итогам парного живого замера `5.4.4` и
криминалистики ревью `Astra 6.3 Ultra` (`docs/drafts/kit-5.4.0/contract.md`, редакция 12; в манифесте `124` файла: `+4`
новых, `−31` удалённый; `3764` проверок `selftest.py`).

### Единый профиль `daily`, удаление легаси-подсистем, `securityGate` и усиления `5.4.4` / `Astra 6.3 Ultra`

- **Единый профиль `daily` и удаление легаси-подсистем (пакеты A–D)**: удалены `profile=strict` (`check_profile.py`,
  `GauntletRiskListener.java`, `risk-baseline.txt`, `risk_map.py`, задачи `riskListener`/`riskTest`/`riskAcceptanceTest`/
  `riskCoverage`/`riskCensus`, `risk-waivers.txt`), режим `refactor` (`PROCESS.md`, `REFACTOR.md`, `hooks/mode.sh`,
  `adapters/antigravity/{refactor.md,coordinator.md,agy_card_check.py}`, сабагенты `specifier`/`hardener`/`checker`),
  `tools/turbo.py` и движок `gherkinMutation` (`gherkin-tasks.gradle`, `gherkin-env.gradle`, 7 файлов `tools/gherkin/*.java`,
  `templates/acceptanceTest/**` и задания `parity-run`/`parity` в `gauntlet.yml`) при сохранении регрессионных
  `acceptanceTest` и `acceptanceCheck` (`GherkinMutator.java no-skipped`). Ключ `profile=light` (или пустой /
  опущенный `profile`) оставлен совместимым no-op; `profile=strict` и неизвестные значения отклоняются fail-closed в
  `stop_gate.py` и `gauntlet.gradle`, `kit_update.py` перечисляет выведенные файлы (`Not in the new kit, left in place`)
  с готовой подсказкой `git rm -- ...` и уведомлениями по `profile`/`risk-baseline.txt`, а `gauntlet.gradle` и
  `GherkinMutator.java` компилируют белый список из 17 активных Java-инструментов `5.5.0`.
- **Контур безопасности `securityGate` и классы AppSec**: добавлены `gauntlet/tools/SecurityGate.java`,
  `gauntlet/gradle/security.gradle` (`DefaultTask` через `ProcessBuilder`, изолированная от `tasks.withType(Exec)` и
  защищённая от досрочного `StopExecutionException` и подделки из скрипта сборки `StackWalker`-проверкой подлинности
  вызова `kitDone`/`kitSkip` из `gauntlet/` по неизменяемому `SourceFile` собственного кадра `GauntletTaskJournal` без
  мутабельного `kitDir` и с `finalizeValue()` параметров для всех `MUST_EXECUTE`-гейтов) и корневой файл человека
  `<repo>/gauntlet/config/[<module>/]security-allowlist.txt` (с обязательным конкретным ведущим сегментом пути без масок
  `**`/`*`/`**/*.yaml`/`{**}`, охраняемый расширенным правилом `B4` `IntegrityCheck.java` для прямых, голых без скобок,
  `getTasks()`, `GauntletTaskJournal`/`kitDone`/`kitSkip`/`kitDir`, коллекционных `configureEach`/`matching`/`withType`/`all`,
  путевых `getByPath` и Kotlin `by tasks.getting` форм при освобождении узкого `withType(JavaExec)` от `args` и чистого
  блока `reports { … }` в голом `jacocoTestReport` и `withType(JacocoReport|Checkstyle|Pmd)`); безусловная задача
  `securityGate` в `gauntletQuick`, `gauntletFast` и `gauntlet` сканирует модульные, корневые и неохраняемые вне `module=`
  `Dockerfile`/`Containerfile`/`.dockerignore` (`SEC_DOCKER_*`, включая BuildKit heredoc `RUN <<EOF`), манифесты K8s/Helm
  в YAML и JSON (`SEC_K8S_*`, включая `Pod`/`ReplicaSet`, flow-YAML/JSON и поконтейнерный `securityContext`/`limits.memory`,
  с полнофайловым 1-к-1 надзором контейнерных и K8s YAML/JSON-файлов в `stop_gate.py`), конфигурацию Spring Boot и OpenAPI
  (`SEC_ASM_*`, включая flow-Actuator, `#---`/`!---` в `.properties`, `maxItems` массивов и `maxLength`/`enum`/`pattern`/`format`
  строковых query-параметров при `standards.apiLint=on`) и SAST-инварианты `src/main/java` (`SEC_JAVA_*`, включая проверку
  всего окна жизни фабрики XXE без отката в `false`, проверку таймаута на возвращаемой фабрике `RestTemplate` и привязку
  межфайловых хелперов к типу получателя, цепочке `extends` и целевому классу `import static`); в `gauntlet/risks.md`,
  `task-card.md`, `reviewer-checklist.md` и `tester.md` добавлены `risk-authz`, `risk-injection-io` и `risk-secrets-pii`
  (`15` классов), а область HTTP-проб `riskProbes` вынесена в `gauntlet/tools/probe_scope.py`.
- **Замыкание находок замера `5.4.4` и `Astra 6.3 Ultra`**: в `gauntletQuick` и `gauntletFast` включены
  `checkstyleBlackbox`, `pmdBlackbox` и автоматический байткодовый зонд `recordMutationProbe` (`0` неразрешённых
  `PIT RUN_ERROR` на изменённых подклассах `java.lang.Record`); в `reviewer.md` и `reviewer-checklist.md` добавлены
  обязательная метка опоры доказательства (`живая проба` / `исходник зависимости (<тег>)` / `док платформы`), проверка
  непустоты эффекта тестов и пробы `Astra 6.3 Ultra`; в `subagents.md §4.14` добавлены 3 проверки карточки (точная
  JSON-схема `200 OK` и имена/теги метрик, лимиты модуля/`<модуль>/CLAUDE.md` и сквозная перепроверка «один вход → один
  исход» после локальных правок); в `coordinator.md` закреплены предел `journal.md < 46 КБ` и сверка Этапа 2 `tester` с
  финальным SHA головы PR; в `guard.py` запись отчётов `tester` сужена до `<registry.dir>/tasks/*-tester.md` и
  `<registry.dir>/release-*.md`; в `stop_gate.py` и `jvm.gradle` добавлены `.strip()`/`.trim()` для `JAVA_HOME` и
  `GAUNTLET_GATE_JAVA_HOME`; в `report_check.py` поддержаны закавыченные внутренние и двойные бэктики в `- команда:` /
  `- опровергло бы:` и отклоняются дубли номеров строк чек-листа `1..30`.

### Удалённые файлы бандла (31 файл)

- `.claude/agents/checker.md`, `.claude/agents/hardener.md`, `.claude/agents/specifier.md`;
- `gauntlet/PROCESS.md`, `gauntlet/REFACTOR.md`, `gauntlet/hooks/mode.sh`, `gauntlet/hooks/check_profile.py`;
- `gauntlet/adapters/antigravity/agy_card_check.py`, `gauntlet/adapters/antigravity/coordinator.md`,
  `gauntlet/adapters/antigravity/refactor.md`, `gauntlet/adapters/antigravity/project/.agents/agents/{hardener,specifier}/*`,
  `gauntlet/adapters/grok/project/.cursor/agents/{hardener,specifier}.md`;
- `gauntlet/config/risk-baseline.txt`, `gauntlet/risk/GauntletRiskListener.java`, `gauntlet/tools/risk_map.py`,
  `gauntlet/tools/turbo.py`;
- `gauntlet/gradle/gherkin-env.gradle`, `gauntlet/gradle/gherkin-tasks.gradle`,
  `gauntlet/templates/acceptanceTest/**`,
  `gauntlet/tools/gherkin/{GherkinBytecode,GherkinGenerator,GherkinGlue,GherkinGlueImpact,GherkinShardRunner,GherkinValues,GherkinVerdict}.java`.

### Удалённые тестовые модули дистрибутива (9 файлов)

- `tests/test_agy_card_check.py` (выведен `agy_card_check.py`); `tests/test_check_profile.py` (выведен `check_profile.py`,
  отказ на `profile=strict` покрыт `test_hooks_stop_gate.py` и `test_gradle_e2e.py`); `tests/test_modes.py` (выведены
  `mode.sh` и `GAUNTLET_MODE=refactor`); `tests/test_turbo.py` (выведен `turbo.py`);
- `tests/test_risk_baseline.py`, `tests/test_risk_census.py`, `tests/test_risk_map.py`, `tests/test_risk_metric.py`,
  `tests/test_risk_waivers.py` (выведены `risk-baseline.txt`, `GauntletRiskListener.java`, `risk_map.py` и `riskCensus`;
  каталог `risks.md` и динамические HTTP-зонды `riskProbes` остаются под `test_risk_catalogue.py` и `test_risk_probes.py`).

### Размеры затронутых и новых файлов бандла

| Файл | Было (5.4.4) | Стало (5.5.0) |
|---|---|---|
| `.claude/agents/reviewer.md` | 19447 | 2973 |
| `.claude/settings.json` | 4735 | 4171 |
| `.github/workflows/gauntlet.yml` | 61412 | 30796 |
| `gauntlet/INSTALL.md` | 45853 | 16758 |
| `gauntlet/README.md` | 242239 | 24504 |
| `gauntlet/REFERENCE.md` | 106174 | 82545 |
| `gauntlet/RULES.md` | 9219 | 8977 |
| `gauntlet/SOURCES.md` | 16978 | 16917 |
| `gauntlet/adapters/antigravity/README.md` | 72196 | 10743 |
| `gauntlet/adapters/antigravity/agy_hooks.py` | 73001 | 55790 |
| `gauntlet/adapters/antigravity/project/.agents/agents/precheck-card/agent.md` | 4431 | 4266 |
| `gauntlet/adapters/antigravity/project/.agents/agents/precheck-critic/agent.md` | 4325 | 4210 |
| `gauntlet/adapters/antigravity/project/.agents/agents/precheck-framework/agent.md` | 5376 | 5259 |
| `gauntlet/adapters/antigravity/project/.agents/agents/precheck-mapper/agent.md` | 4882 | 4725 |
| `gauntlet/adapters/antigravity/project/.agents/agents/precheck-refuter/agent.md` | 4562 | 4447 |
| `gauntlet/adapters/antigravity/project/.agents/agents/review-repro/agent.md` | 4061 | 3946 |
| `gauntlet/adapters/antigravity/project/.agents/agents/reviewer/agent.md` | 8785 | 3549 |
| `gauntlet/adapters/antigravity/project/.agents/hooks.json` | 7466 | 7467 |
| `gauntlet/adapters/antigravity/project/GEMINI.md` | 7937 | 7061 |
| `gauntlet/adapters/antigravity/settings.permissions.json` | 4486 | 4495 |
| `gauntlet/adapters/grok/README.md` | 20913 | 11991 |
| `gauntlet/adapters/grok/grok_hooks.py` | 47908 | 46233 |
| `gauntlet/adapters/grok/project/.cursor/agents/precheck-card.md` | 4447 | 4342 |
| `gauntlet/adapters/grok/project/.cursor/agents/precheck-critic.md` | 4260 | 4168 |
| `gauntlet/adapters/grok/project/.cursor/agents/precheck-framework.md` | 4944 | 4850 |
| `gauntlet/adapters/grok/project/.cursor/agents/precheck-mapper.md` | 4735 | 4643 |
| `gauntlet/adapters/grok/project/.cursor/agents/precheck-refuter.md` | 4438 | 4346 |
| `gauntlet/adapters/grok/project/.cursor/agents/review-repro.md` | 3982 | 3890 |
| `gauntlet/adapters/grok/project/.cursor/agents/reviewer.md` | 6967 | 3447 |
| `gauntlet/adapters/grok/project/.cursor/hooks.json` | 3731 | 3309 |
| `gauntlet/adapters/grok/project/.cursor/rules/gauntlet.mdc` | 1422 | 1298 |
| `gauntlet/adapters/grok/project/.grok/hooks/gauntlet.json` | 2751 | 2265 |
| `gauntlet/adapters/grok/project/AGENTS.md` | 7920 | 7339 |
| `gauntlet/config/gauntlet.properties` | 17465 | 14221 |
| `gauntlet/config/integrity-allowlist.txt` | 1782 | 1182 |
| `gauntlet/config/risks.properties` | 2114 | 1215 |
| `gauntlet/config/security-allowlist.txt` | — | 528 |
| `gauntlet/gauntlet.gradle` | 29600 | 28040 |
| `gauntlet/gradle/checks.gradle` | 19895 | 19012 |
| `gauntlet/gradle/journal.gradle` | 8054 | 13480 |
| `gauntlet/gradle/jvm.gradle` | 26270 | 12960 |
| `gauntlet/gradle/risks.gradle` | 29968 | 17419 |
| `gauntlet/gradle/security.gradle` | — | 9132 |
| `gauntlet/hooks/guard.py` | 310660 | 308980 |
| `gauntlet/hooks/selftest.py` | 310801 | 296150 |
| `gauntlet/hooks/session_start.sh` | 12523 | 7957 |
| `gauntlet/hooks/stop_gate.py` | 124571 | 124324 |
| `gauntlet/install.sh` | 43607 | 44454 |
| `gauntlet/risks.md` | 23767 | 23487 |
| `gauntlet/roles/coordinator.md` | 16244 | 15756 |
| `gauntlet/roles/executor.md` | 10008 | 7725 |
| `gauntlet/roles/reviewer-checklist.md` | 7851 | 8385 |
| `gauntlet/roles/reviewer.md` | 11768 | 10546 |
| `gauntlet/roles/tester.md` | 7750 | 7775 |
| `gauntlet/subagents.md` | 102395 | 80293 |
| `gauntlet/templates/pr-body.md` | 3733 | 3152 |
| `gauntlet/templates/task-card.md` | 7177 | 6431 |
| `gauntlet/tools/GherkinMutator.java` | 18773 | 17436 |
| `gauntlet/tools/IntegrityCheck.java` | 84390 | 84613 |
| `gauntlet/tools/SecurityGate.java` | — | 84614 |
| `gauntlet/tools/gherkin/GherkinCensus.java` | 10800 | 12927 |
| `gauntlet/tools/gherkin/GherkinCli.java` | 5105 | 2255 |
| `gauntlet/tools/gherkin/GherkinIo.java` | 22845 | 22577 |
| `gauntlet/tools/gherkin/GherkinParser.java` | 11764 | 11373 |
| `gauntlet/tools/gherkin/GherkinSlowest.java` | 12528 | 4719 |
| `gauntlet/tools/gherkin/GherkinStreams.java` | 33660 | 33269 |
| `gauntlet/tools/kit_update.py` | 42675 | 42299 |
| `gauntlet/tools/probe_scope.py` | — | 61744 |
| `gauntlet/tools/prose_check.py` | 83251 | 83296 |
| `gauntlet/tools/report_check.py` | 174011 | 174301 |

## Ревизия 5.4.4 — 2026-12-26

Облачный контур резервной платформы Grok Build (`Cloud Agents` + режим `Projects`) и закрытие находок парного живого
замера `5.4.3` (`docs/drafts/kit-5.4.0/contract.md`, редакция 12): согласование `loop_limit`, атомарное сохранение и
проверка свежести принятых отчётов сабагентов в `.git/gauntlet-hook/` через `stop_gate.py` и `grok_hooks.py`, закрытый
белый список `subagent_model` / `model` в `subagentStart`, взаимно исключающие fail-closed зонды
`-Ppit.probeClasses` / `-Ppitest.targetClasses` / `-Ppit.changedMainOnly=true` в `pit-impact.gradle` и `pit.gradle`,
снятие четырёх ложных отказов `report_check.py --reviewer`, уточнение ролей и руководство облачной среды
`docs/vendors/grok-build/cloud.md` (в манифесте `151` файл).

### Адаптер Grok Build, `stop_gate.py`, зонды PIT, `report_check.py` и роли

- `stop_gate.py`, `grok_hooks.py`, `.cursor/hooks.json`, `AGENTS.md` и `gauntlet/adapters/grok/README.md`: лимит
  `loop_limit` поднят до `max_attempts + 1` (`3` на обоих `subagentStop`, `4` на `stop`), чтобы после последнего
  возврата гарантированно отрабатывал выпуск с записью на диск; `stop_gate.py` и `handle_report` под межпроцессной
  блокировкой `.report.lock` атомарно сохраняют необрезанный принятый текст сабагента (предпочитая
  `agent_transcript_path` обрезанному `summary`) в `.git/gauntlet-hook/accepted-<тип>-latest.md` и штамп
  `accepted-reviewer.json` (`head`, `tree`, `verdict`, `diff_digest`; при исчерпании возвратов пишется
  `unchecked-<тип>-latest.txt` с удалением устаревшего `accepted-*`), а `stop_gate.py` проверяет свежесть штампа
  (`verdict == APPROVED`, текущий `HEAD`, `tree` и `diff_digest`) на `Stop`; `subagent-start` проверяет
  `subagent_model` и родительскую `model` по белому списку `grok-4.7` (`high`/`xhigh`, включая `fast`), блокируя
  `composer*`, `default` и `low`/`medium`; воркеры режима `Projects` переведены на `Model: Inherit + fast` (в `grok`
  CLI — `-m grok-4.7 --effort xhigh`).
- `pit-impact.gradle`, `pit.gradle`, `executor.md` и `coordinator.md`: поддержаны взаимно исключающие свойства
  `-Ppit.probeClasses`, `-Ppitest.targetClasses` и `-Ppit.changedMainOnly=true` для быстрого прямого зонда `:pitest`
  (с `pitSummary`, проверкой `>= 1` совпавшего `.class` и без записи в `pit-history`), отклоняемые fail-closed в `CI` и
  при любых задачах вне прямого `:pitest` / `:pitSummary` (а `-Ppit.changedMainOnly=true` — также при
  `-Pgauntlet.scope=all`); в `executor.md` (`light`) закреплён прогон `./gradlew pitest -Ppit.changedMainOnly=true` при
  добавлении или правке Java `record` с методами или неканоническим конструктором в `src/main`.
- `report_check.py`: в `--reviewer` поддержаны `NUL`-безопасное (`git -z`) разрешение уникальных коротких ссылок
  `Class.java:line` среди файлов диффа независимо от `core.quotePath`, кириллические и корневые пути с пробелами в
  бэктиках, проверка реального двоичного содержимого `.docx` и фильтрация голых `.docx` без удаления скобок с путями в
  строке `Не открытые:` и строгие фразы отсутствия находок `blocker`/`major` при `VERDICT: APPROVED`.
- `coordinator.md`, `executor.md`, `tester.md` и `GEMINI.md`: фиксация сквозных перехватчиков и валидаторов модуля в
  карточке, чтение `accepted-reviewer-latest.md` при обрезке ответа сабагента, негативные пробы до пула БД +
  `git.commitPattern` у тестировщика и `waitForPreviousTools: true` при серии `Append: true` в Antigravity.

### Размеры затронутых файлов бандла

| Файл | Было (5.4.3) | Стало (5.4.4) |
|---|---|---|
| `gauntlet/adapters/antigravity/project/GEMINI.md` | 7882 | 7937 |
| `gauntlet/adapters/grok/README.md` | 18986 | 20913 |
| `gauntlet/adapters/grok/grok_hooks.py` | 47985 | 47908 |
| `gauntlet/adapters/grok/project/.cursor/hooks.json` | 3731 | 3731 |
| `gauntlet/adapters/grok/project/AGENTS.md` | 7886 | 7920 |
| `gauntlet/gradle/pit-impact.gradle` | 21259 | 25802 |
| `gauntlet/gradle/pit.gradle` | 29212 | 29668 |
| `gauntlet/hooks/stop_gate.py` | 120533 | 124571 |
| `gauntlet/roles/coordinator.md` | 16286 | 16244 |
| `gauntlet/roles/executor.md` | 9561 | 10008 |
| `gauntlet/roles/tester.md` | 7444 | 7750 |
| `gauntlet/tools/report_check.py` | 167964 | 174011 |

## Ревизия 5.4.3 — 2026-12-25

Патч-релиз по итогам раскатки `5.4.2` (`docs/drafts/kit-5.4.0/contract.md`, редакция 12): приведение ответов
`preToolUse`/`subagentStart` и чтения `subagentStop` в адаптере `gauntlet/adapters/grok/` к схеме десктопного
`Grok Build.app` (`Agents Window`), fail-closed обработка ненулевых кодов `stop_gate.py`, автоматическая запись новой
ревизии бандла в `.claude/.gauntlet-manifest.json` при обновлении через `kit_update.py` и проверка исполняемых шагов
workflow в `StandardsGate.java` (в манифесте `151` файл).

### Исправления адаптера Grok Build, `kit_update.py` и `StandardsGate`

- `grok_hooks.py`, `.cursor/hooks.json` и `gauntlet/adapters/grok/README.md`: для поверхности `cursor` (`Agents Window`)
  все permission-хуки (`beforeShellExecution`, `preToolUse`, `subagentStart`) и их fail-closed shell-обёртки возвращают
  документированное поле `permission: "allow" | "deny"` (`user_message`, `agent_message`); в `handle_report` добавлено
  чтение поля `summary` и запасной разбор `agent_transcript_path`; в `handle_stop` ненулевые аварийные коды `stop_gate.py`
  блокируют первую остановку с диагностикой и отпускают на повторном входе с записью в `grok-last-stop.txt`.
- `kit_update.py`: при побайтном совпадении `--new` с `gauntlet-kit-bundle.md` (из `GAUNTLET_BUNDLE` или `--kit-repo`)
  метаданные новой ревизии записываются в `plan["kit"]` и `gauntlet/claude/bundle.json`, чтобы `install.sh` автоматически
  продвигал `kit.revision` и `bundle_sha256` в `.claude/.gauntlet-manifest.json`.
- `StandardsGate.java`: для `standards.{sast,supplyChain}=on` маркеры сканеров проверяются только в исполняемых строках
  workflow (`uses:`, `image:`, `container:` и команды `run:`, исключая заголовки `name:` и `echo`/`printf`-заглушки).

### Размеры затронутых файлов бандла

| Файл | Было (5.4.2) | Стало (5.4.3) |
|---|---|---|
| `gauntlet/adapters/grok/README.md` | 18535 | 18986 |
| `gauntlet/adapters/grok/grok_hooks.py` | 46425 | 47985 |
| `gauntlet/adapters/grok/project/.cursor/hooks.json` | 3645 | 3731 |
| `gauntlet/tools/StandardsGate.java` | 73969 | 77342 |
| `gauntlet/tools/kit_update.py` | 40816 | 42675 |

## Ревизия 5.4.2 — 2026-12-25

Нативный адаптер резервной платформы Grok Build (`Grok Build.app` + `grok` CLI), сквозная охрана `.cursor/`,
четыре ужесточения `standardsGate` (раздел 17 контракта `docs/drafts/kit-5.4.0/contract.md`, редакция 12), паритет
всех 4 ролей `daily` в `agy_hooks.py`, облачные и ролевые оптимизации по итогам живого прогона `5.4.1` и полный
комплект руководств вендоров в `docs/vendors/` (пакеты `5.4.2-pkg1` .. `5.4.2-pkg3`, PR #49–#51; в манифесте `151`
файл, `+17` новых файлов относительно `5.4.1`).

### Адаптер резервной платформы Grok Build и охрана `.cursor/` (`5.4.2-pkg1`)

- Добавлен нативный адаптер `gauntlet/adapters/grok/` (`16` файлов, из них `14` шаблонов корня в `project/`): единая
  прослойка `grok_hooks.py` (совместимость с Python `3.9.6`, подкоманды `session-start`, `guard`, `stop`, `report`,
  `selftest`, `verify`), корневой `AGENTS.md` (`≤ 8 000` Б), правило `.cursor/rules/gauntlet.mdc` (`alwaysApply: true`),
  fail-closed хуки `.cursor/hooks.json` (`Agents Window`) и `.grok/hooks/gauntlet.json` (`grok` CLI), проектный
  `.grok/config.toml` и `9` сабагентов `.cursor/agents/*.md` (`reviewer.md` закреплён на `grok-4.7` `500k` `xhigh`
  `fast=false`).
- Сквозная охрана `.cursor/`, `.cursorignore`, `.cursorindexingignore`, `~/.cursor` и CLI `cursor-agent` внесена в
  `guard.py`, `stop_gate.py`, `selftest.py` (`4011` проверок), `.github/workflows/gauntlet-kit.yml`, `CODEOWNERS`,
  `settings.permissions.json`, `install.sh` и `subagents.md`; в `stop_gate.py` зелёные штампы `gauntletFast` и
  `gauntlet` покрывают `gauntletQuick`. В `tests/test_bundle.py` добавлена проверка совместимости синтаксиса Python
  `3.9` (`check_py39_syntax`) для всех `.py`-файлов бандла.

### Ужесточение `standardsGate`, `report_check.py`, 4 роли `daily` в `agy` и облачные оптимизации (`5.4.2-pkg2` и `5.4.2-pkg3`)

- `StandardsGate.java` и `standards.gradle`: fail-closed отклонение неизвестных односегментных ключей `standards.*`,
  проверка `git.commitPattern` на `detached HEAD`, обязательный compile-time анализатор (`NullAway`/`CheckerFramework`)
  и полное покрытие `@NullMarked` всех непустых пакетов под `basePackage` при `standards.nullSafety=on`, проверки
  `standards.{apiLint,sast,supplyChain}=on` (включая симметричное распознавание `SNYK_CODE_TOKEN` в `checkSast` и
  разведение Snyk SAST/SCA в `checkSupplyChain`, дизъюнкцию `dependabot`/`renovate` с workflow, выбор первой включённой
  задачи и fail-closed запись `IOException` в `findings`) при сохранении декларативного `standards.releaseTags=on`.
- `report_check.py`: литеральный `$` перед закрывающей двойной кавычкой (`;$"`, POSIX XCU §2.6.2) в `split_words()`,
  флаг `--card-repo <dir>` / `GAUNTLET_CARD_REPO` в `--reviewer` и `reviewer_report_gaps` (`grok_hooks.py`), а также
  автоматическое разрешение ссылок `<registry.dir>/...` из связанных `git worktree` и веток `coordinator/*`.
- `agy_hooks.py`: паритет всех 4 ролей `daily` — все 7 read-only сабагентов (`reviewer`, `precheck-*`, `review-repro`)
  и `send_message` родителю в `profile=light`, маршрутизация `Stop` на `blackboxStyleGate` (`test/*` с правками только
  в `src/test/`), `gauntletQuick` (`light`) и `gauntletFast` (`strict`/`refactor`).
- Облако и роли: двурежимный маршрут read-only сабагентов (`agy` CLI vs `TypeName: "self"` с `GIT_INDEX_FILE` в
  `Remote Agents`), ускорение `profile=light` без 25-минутного отката `gauntletFast` при `not-started` по умолчанию,
  обновление `GEMINI.md`, `AGENTS.md`, `subagents.md`, `coordinator.md`, `executor.md`, `reviewer.md`, `tester.md`,
  `tester-report.md` и новый шаблон отчёта входа `test` `gauntlet/templates/test-report.md`.

### Руководства вендоров `5.4.2` (`docs/vendors/`, `5.4.2-pkg3`)

- Обновлён `docs/vendors/README.md` (`Gemini 4 Helium` `Extra`/`XHigh` как равноправный основной исполнитель `light`,
  полная резервная связка Grok Build `Grok 4.7 xhigh` + `Composer 2.5`) и добавлены три новых руководства:
  `docs/vendors/grok-build/desktop.md`, `docs/vendors/grok-build/cli.md` и `docs/vendors/antigravity/cli.md`.

### Размеры затронутых файлов бандла

| Файл | Было (5.4.1) | Стало (5.4.2) |
|---|---|---|
| `.github/workflows/gauntlet-kit.yml` | 11925 | 11970 |
| `gauntlet/README.md` | 239586 | 242239 |
| `gauntlet/REFERENCE.md` | 103974 | 106174 |
| `gauntlet/adapters/antigravity/README.md` | 70557 | 72196 |
| `gauntlet/adapters/antigravity/agy_hooks.py` | 70445 | 73001 |
| `gauntlet/adapters/antigravity/project/GEMINI.md` | 7924 | 7882 |
| `gauntlet/adapters/antigravity/settings.permissions.json` | 4320 | 4486 |
| `gauntlet/adapters/grok/README.md` | — | 18535 |
| `gauntlet/adapters/grok/grok_hooks.py` | — | 46425 |
| `gauntlet/adapters/grok/project/.cursor/agents/hardener.md` | — | 4271 |
| `gauntlet/adapters/grok/project/.cursor/agents/precheck-card.md` | — | 4447 |
| `gauntlet/adapters/grok/project/.cursor/agents/precheck-critic.md` | — | 4260 |
| `gauntlet/adapters/grok/project/.cursor/agents/precheck-framework.md` | — | 4944 |
| `gauntlet/adapters/grok/project/.cursor/agents/precheck-mapper.md` | — | 4735 |
| `gauntlet/adapters/grok/project/.cursor/agents/precheck-refuter.md` | — | 4438 |
| `gauntlet/adapters/grok/project/.cursor/agents/review-repro.md` | — | 3982 |
| `gauntlet/adapters/grok/project/.cursor/agents/reviewer.md` | — | 6967 |
| `gauntlet/adapters/grok/project/.cursor/agents/specifier.md` | — | 3665 |
| `gauntlet/adapters/grok/project/.cursor/hooks.json` | — | 3645 |
| `gauntlet/adapters/grok/project/.cursor/rules/gauntlet.mdc` | — | 1422 |
| `gauntlet/adapters/grok/project/.grok/config.toml` | — | 712 |
| `gauntlet/adapters/grok/project/.grok/hooks/gauntlet.json` | — | 2751 |
| `gauntlet/adapters/grok/project/AGENTS.md` | — | 7886 |
| `gauntlet/gradle/standards.gradle` | 14769 | 20517 |
| `gauntlet/hooks/guard.py` | 310442 | 310660 |
| `gauntlet/hooks/selftest.py` | 310522 | 310801 |
| `gauntlet/hooks/stop_gate.py` | 119996 | 120533 |
| `gauntlet/install.sh` | 42884 | 43607 |
| `gauntlet/roles/coordinator.md` | 16307 | 16286 |
| `gauntlet/roles/executor.md` | 11091 | 9561 |
| `gauntlet/roles/reviewer.md` | 11586 | 11768 |
| `gauntlet/roles/tester.md` | 7965 | 7444 |
| `gauntlet/subagents.md` | 100870 | 102395 |
| `gauntlet/templates/CODEOWNERS` | 1088 | 1163 |
| `gauntlet/templates/test-report.md` | — | 2912 |
| `gauntlet/templates/tester-report.md` | 3009 | 2608 |
| `gauntlet/tools/StandardsGate.java` | 63992 | 73969 |
| `gauntlet/tools/report_check.py` | 164086 | 167964 |

## Ревизия 5.4.1 — 2026-12-24

Переход на облачный Google Antigravity (`Remote Agents`), единая продуктовая шкала тяжести, автоматические проверки
раздела 17 контракта `docs/drafts/kit-5.4.0/contract.md` (редакция 12) и системные защиты по итогам живых облачных и
Swarm-сессий (пакеты `5.4.1-pkg1` .. `5.4.1-pkg4`, PR #43–#46 и финальная пересборка; в манифесте `134` файла, +4 новых
файла относительно `5.4.0`).

### Облачный контур Antigravity и каталог `docs/vendors/`

- Вне бандла создан каталог пошаговой настройки вендоров `docs/vendors/`: сводная матрица ролей и моделей
  `docs/vendors/README.md`, руководство облачной ВМ Antigravity `docs/vendors/antigravity/cloud.md` и исполняемый скрипт
  `docs/vendors/antigravity/setup-cloud-vm.sh`, руководство внешнего кросс-вендорного ревьюера `Grok Build 4.7 (xhigh,
  500k)` на macOS `docs/vendors/grok-build/mac-reviewer.md` и архивная справка миграции `docs/vendors/claude-code/README.md`.
- В корневом `README.md` **Google Antigravity (`agy`)** переведён в статус **«Основной»**, а **Claude Code** — в
  статус **«База совместимости (миграция на Antigravity)»**.
- Адаптер `gauntlet/adapters/antigravity/`: многоролевой `project/GEMINI.md` (`≤ 8 000` Б) с маршрутизацией всех 4 ролей
  `5.4.0` и работой в облачных `Remote Agents` без `.agents/hooks.json`; удалён жёсткий CLI-список `tools:` из
  YAML-шапок всех `.agents/agents/*/agent.md` для совместимости с облачными инструментами; добавлен 9-й read-only
  сабагент ревью карточки `precheck-card/agent.md`; протокол длинных прогонов `IsDaemon: true` с окнами `kill -0`
  по `≤ 300 с`, явный `refspec` `single-branch` и защита от автосжатия `# Resuming from a compaction`.

### Облегчённый цикл `light` и единая шкала тяжести

- В `gauntlet/roles/executor.md`, `templates/task-card.md` и `templates/pr-body.md` облегчён пред-PR цикл профиля
  `light`: исполнитель прогоняет `test`, `gauntletQuick` и `riskProbes`, проводит ревью сабагентом `reviewer` в сессии
  и заполняет «Разбор перед PR» без локального 25-минутного `acceptanceTest` и `mutationGate`; `risk_map.py --metric`
  отмечена в `pr-body.md` как `strict`-only.
- Единая продуктовая шкала тяжести закреплена в `reviewer.md`, `tester.md`, `coordinator.md` и `executor.md`: `blocker`
  и `major` ставятся строго за реальные дефекты работы продукта или регрессию поведения кода (плюс незакрытый класс
  карты рисков / отклонённый отказ в `strict`), тогда как пробелы модульных тестов и выжившие `:pitest`-мутации без
  дефекта продукта — `minor`.
- Доработаны `coordinator.md` (правила `retro-1.md`, чтение изменённого продуктового файла и класса входов целиком,
  убраны мёртвые ссылки на отсутствующий в сервисе `gauntlet-method-universal.md`, постоянный `<registry.dir>/verified-docs.md`,
  шапка статуса `journal.md`, `git write-tree` и явное утверждение карточки человеком), `tester.md` и `tester-report.md`
  (detached `worktree`, `./gradlew blackboxStyleGate`, фикстуры до первой проверки новой ручки, `<задача>-tester.md`,
  дельта-пробы в `/tmp` и разделение Testcontainers со стендовым продовым дампом в `release`), `subagents.md` и
  `.claude/agents/checker.md` (решение `2026-12-22` о модели и уровне `xhigh` карточек), `RULES.md` и `registry.md`.

### Инструменты обновления, `ci_status.py` и `blackboxStyleGate`

- `gauntlet/tools/ci_status.py`: при `HTTP 403 Resource not accessible by integration` на `commits/{sha}/check-runs`
  (отсутствие `checks:read` в облачной ВМ) скрипт автоматически переходит на резервный маршрут `actions/runs` +
  `actions/runs/{id}/jobs?filter=all` (распознавая `not-started` при `conclusion == "failure"`, пустых `steps` и без
  раннера) и страхует `passed` проверкой `mergeable_state` (`clean` / `has_hooks`, иначе fail-closed `pending`).
- `gauntlet/tools/kit_update.py` сохраняет запрет прямой записи `gauntlet/RULES.md` (`NEVER_WRITTEN`), но пишет в
  `<stage_dir>/RULES.md.proposed` предложение трёхстороннего слияния `git merge-file`; `gauntlet/install.sh` печатает
  `WARNING:` при отсутствии любого раздела шаблона `RULES.md` этой ревизии.
- Добавлена задача `./gradlew blackboxStyleGate` (`checkstyleBlackbox` + `pmdBlackbox` в `gradle/checks.gradle` и
  `gradle/scope.gradle`, вне графа `gauntletFast`) для проверки `src/test/**/blackbox/**/*.java` ролью `tester`.

### Автоматические проверки раздела 17

- `standardsGate` (новые `gauntlet/tools/StandardsGate.java` и `gauntlet/gradle/standards.gradle`, включён в
  `gauntletQuick` и `gauntletFast` сразу после `integrityCheck`, а также в `stop_gate.py`, `IntegrityCheck.java`,
  `agy_hooks.py` и `prose_check.py`): безусловная fail-closed проверка допустимости значений всех ключей `standards.*`
  (`""|on|off|later`), а при включении ключей — проверка форматирования (`standards.format`), null-безопасности
  (`standards.nullSafety`), `-Werror` (`standards.compilerChecks`), активного `dependencyLocking` и непустых lock-файлов
  (`standards.dependencyLocking`), сканера секретов без утечки в лог (`standards.secretScan`), соглашений веток и
  коммитов (`standards.gitConventions`), структуры и зеркала пакетов (`standards.packageStructure`), двусторонней сверки
  `docs/navigation.md` (`navigation.check`), правил текстов (`standards.docStructure`) и падения новых/изменённых тестов
  на базовом коммите в изолированном `git worktree` (`tests.redOnBase=on` с `green-on-base-tests.txt` на уровне класса
  и `Класс#метод`); в `scanJavaPackages` ошибки обхода `Files.walk` записываются в `findings` вместо немого `catch`.
- `gauntlet/archtest/gauntlet/architecture/ArchitectureTest.java` и `config/architecture.properties`: опциональные
  точечные запреты `forbidden.classes[.<слой>]`, `forbidden.methods[.<слой>]`, `forbidden.annotations[.<слой>]` и
  правила суффиксов слоёв `package.layerSuffixes` / `suffixes.<слой>`.
- `gauntlet/tools/prose_check.py` и новый `gauntlet/config/prose.properties`: безусловное обнаружение следа процесса
  `решение человека`, опциональные проверки структуры документов и правил `П1..П26` по ключам `prose.properties`.
- `gauntlet/tools/report_check.py`: сверка 7-секционных отчётов ревьюера (`--reviewer --checklist` с 30 строками
  чек-листа, следом поиска, цитатами `файл:строка` и запретом ложного `M из M` при сохранении обратной совместимости
  с 3-строчными отчётами `refactor`) и поддержка `javap -cp` по `.jar` из кэша Gradle в `--run` без `outside_reads`.

### Системные защиты по итогам живых облачных и Swarm-сессий

- В `gauntlet/roles/coordinator.md` (`≤ 10 000` символов) и `docs/vendors/antigravity/cloud.md` закреплён потолок объёма
  одной карточки/пакета (`≤ 1 500–2 000` новых строк / `≤ 2–3` связных подсистем, иначе деление на серию карточек).
- В `gauntlet/adapters/antigravity/project/GEMINI.md` (`≤ 8 000` байт) и `docs/vendors/antigravity/cloud.md` (`### 4.4`)
  введён обязательный блок `Открытые пробы (правило 12)` в чекпоинте `/tmp/gauntlet-step-state.md` (переживает
  автосжатие и обязан быть пуст до коммита).
- В `docs/vendors/antigravity/cloud.md` уточнены разделитель `;` после `rm -f` без блокирующего `wait` (`### 4.2`),
  резервный маршрут `ci_status.py` при `HTTP 403` (`### 4.3`) и добавлен подраздел `### 4.5` о 3-пунктной самопроверке
  диффа и обязательном пред-PR ревью свежим read-only воркером `reviewer-<pkg>` в Swarm с `report_check.py --reviewer --checklist`.
- Обновлены `gauntlet/README.md`, `gauntlet/REFERENCE.md`, `gauntlet-method-universal.md`, `README.md` и `docs/decisions.md`.

### Размеры затронутых файлов бандла

| Файл | Было (5.4.0), байт | Стало (5.4.1), байт |
|---|---:|---:|
| `.claude/agents/checker.md` | 8835 | 8846 |
| `gauntlet/README.md` | 238198 | 239586 |
| `gauntlet/REFERENCE.md` | 102264 | 103974 |
| `gauntlet/RULES.md` | 9341 | 9219 |
| `gauntlet/adapters/antigravity/README.md` | 67184 | 70557 |
| `gauntlet/adapters/antigravity/agy_hooks.py` | 70361 | 70445 |
| `gauntlet/adapters/antigravity/coordinator.md` | 28066 | 28216 |
| `gauntlet/adapters/antigravity/project/.agents/agents/hardener/agent.md` | 5720 | 5718 |
| `gauntlet/adapters/antigravity/project/.agents/agents/precheck-card/agent.md` | — | 4431 |
| `gauntlet/adapters/antigravity/project/.agents/agents/precheck-critic/agent.md` | 4379 | 4325 |
| `gauntlet/adapters/antigravity/project/.agents/agents/precheck-framework/agent.md` | 5408 | 5376 |
| `gauntlet/adapters/antigravity/project/.agents/agents/precheck-mapper/agent.md` | 4923 | 4882 |
| `gauntlet/adapters/antigravity/project/.agents/agents/precheck-refuter/agent.md` | 4625 | 4562 |
| `gauntlet/adapters/antigravity/project/.agents/agents/review-repro/agent.md` | 4115 | 4061 |
| `gauntlet/adapters/antigravity/project/.agents/agents/reviewer/agent.md` | 8779 | 8785 |
| `gauntlet/adapters/antigravity/project/.agents/agents/specifier/agent.md` | 4427 | 4401 |
| `gauntlet/adapters/antigravity/project/GEMINI.md` | 7989 | 7924 |
| `gauntlet/adapters/antigravity/refactor.md` | 23957 | 23765 |
| `gauntlet/archtest/gauntlet/architecture/ArchitectureTest.java` | 7999 | 20397 |
| `gauntlet/config/architecture.properties` | 1436 | 2266 |
| `gauntlet/config/gauntlet.properties` | 17170 | 17465 |
| `gauntlet/config/prose.properties` | — | 1643 |
| `gauntlet/gauntlet.gradle` | 29123 | 29600 |
| `gauntlet/gradle/checks.gradle` | 17219 | 19895 |
| `gauntlet/gradle/scope.gradle` | 21772 | 23900 |
| `gauntlet/gradle/standards.gradle` | — | 14769 |
| `gauntlet/hooks/stop_gate.py` | 119654 | 119996 |
| `gauntlet/install.sh` | 41944 | 42884 |
| `gauntlet/prose-documents.md` | 13462 | 13503 |
| `gauntlet/prose-rules.md` | 29854 | 29835 |
| `gauntlet/roles/coordinator.md` | 14068 | 16307 |
| `gauntlet/roles/executor.md` | 10927 | 11091 |
| `gauntlet/roles/reviewer.md` | 11942 | 11586 |
| `gauntlet/roles/tester.md` | 5436 | 7965 |
| `gauntlet/subagents.md` | 100658 | 100870 |
| `gauntlet/templates/pr-body.md` | 3547 | 3733 |
| `gauntlet/templates/registry.md` | 2045 | 2050 |
| `gauntlet/templates/task-card.md` | 6625 | 7177 |
| `gauntlet/templates/tester-report.md` | 1517 | 3009 |
| `gauntlet/tools/IntegrityCheck.java` | 84958 | 84390 |
| `gauntlet/tools/StandardsGate.java` | — | 63992 |
| `gauntlet/tools/ci_status.py` | 47784 | 54445 |
| `gauntlet/tools/kit_update.py` | 39315 | 40816 |
| `gauntlet/tools/prose_check.py` | 49234 | 83251 |
| `gauntlet/tools/report_check.py` | 138038 | 164086 |

## Ревизия 5.4.0 — 2026-12-21

Правки по контракту `docs/drafts/kit-5.4.0/contract.md`, редакция 12; решения человека — в разделах 19 и 23, правки
по ревью PR #42 — в разделе 24. Ревизия даёт четыре роли с отдельными файлами, два профиля проверок `light` и
`strict`, правила текстов в бандле, координатора `start` и `scan`.

### Человек и роли

- «Человек» вместо «владелец» (раздел 3). Тексты набора, сообщения инструментов и инструкция называют человека
  проекта «человеком», логин в командах — `@<логин>`, у эталона — «сопровождающий». Слово осталось в
  «код-владельцах», цитате истории инструкции и стоп-фразах правила следов `prose_check.py`.
- Файлы ролей (разделы 4, 10–12). Было: правила всех ролей в `RULES.md` и промпты `gauntlet/prompts/`. Стало:
  `gauntlet/roles/` — координатор, исполнитель, ревьюер, тестировщик и чек-лист ревьюера; `gauntlet/prompts/` удалён.
- `RULES.md` — правила человека для всех ролей. Разделы «Готово» и «Классы риска» перешли в `executor.md` и действуют
  в `strict`.
- Строка выбора в `.claude/agents/reviewer.md` направляет ревьюера в `daily` к файлу роли и чек-листу. Без неё файл
  побайтно равен файлу 5.3.1.

### Профиль проверок

- Ключ `profile=light|strict` (раздел 5) стоит в `gauntlet/config/gauntlet.properties` и оверлее модуля, параметр
  `-Pgauntlet.profile` сильнее файлов. Пустое значение значит «ключа нет», без ключа действует `strict`. Другое
  значение — отказ сборки с ключом и файлом.
- В `light` `gauntletFast` идёт без `riskCensus`, `riskCoverage`, `riskTest` и `riskAcceptanceTest`, а с ними — без
  `riskListener`, которая нужна только им. Граф `strict` — граф 5.3.1. `gauntletInfo` печатает профиль и его источник.
- На стороне Python профиль читает один модуль, `gauntlet/hooks/check_profile.py`, по правилам
  `java.util.Properties`. Сборка и модуль дают один профиль на общей таблице из 19 случаев.
- Stop-хук и `--run-logged` передают профиль Gradle, штамп зелёного прогона его хранит: прогон в `light` не
  засчитывается сборке в `strict`. `--verify-ran` и `--classify-run` судят состав по профилю.
- Workflow: PR в `light` запускает `gauntletFast`, остальные запуски — `gauntlet`. Профиль PR берётся из файлов
  базовой ветки, неверное значение в базе или голове PR останавливает план.
- Размер `stop_gate.py` (решение человека 2026-12-21). С профилем файл вырос бы до 129 607 байт при пределе 125 000.
  Расчёт `--diff-digest` перенесён без изменений в `gauntlet/hooks/diff_digest.py`; `stop_gate.py` — 119 654 байта.
- `stop_gate.py` загружает оба модуля при первом обращении. Без нужного модуля хук отказывает с кодом 2 и называет
  модуль.

### Шаблоны, тексты, стандарты

- Карточка и описание PR (разделы 8 и 13) идут по двум профилям, с ревью карточки, проектированием данных и разбором
  перед PR. Карточка 4.14 `subagents.md` — ревью карточки.
- Новые шаблоны: план серии, реестр фактов модуля, навигация, отчёт по задаче, ревью проекта, отчёт тестировщика.
- Каталог `registry.dir` (по умолчанию `docs/registry`) хранит состояние координатора вне рабочего контура (раздел 9).
  `prose_check.py` его не проверяет.
- Правила текстов (раздел 6): `gauntlet/prose-rules.md` и `gauntlet/prose-documents.md` в бандле, короткая версия —
  раздел «Тексты» `RULES.md`.
- Каталог стандартов — ключи `standards.*` без значений. Правила пакетов и документов стоят в `executor.md` и
  `coordinator.md`, страница соглашений git — `gauntlet/templates/git-conventions.md`.

### Antigravity, установка, инструкция

- Адаптер Antigravity (раздел 14). Ревьюер в `light` — исключение из закрытых сабагентов `daily`: его вызов и его
  сообщение с итогом разрешены, только когда все сборки проекта в `light`. Запись ревьюера отклоняется.
- `strict`, нет ключа, неверное значение или одна сборка в `strict` — отказ, как в 5.3.1. `GEMINI.md` берёт порядок
  работы из `executor.md`. Сценарий D6 `tests/agy_live.py` человек проверяет вживую.
- Установка (раздел 15). Шаблон `gauntlet.properties` несёт `profile=light` и ключи разделов 6.1, 7.1 и 9 без
  значений: новая установка идёт в `light`.
- Обновление с 5.3.1. `kit_update.py` не переносит строку профиля из шаблона: проект остаётся в `strict`. `--stage`
  называет это, пустые новые ключи, разделы `RULES.md`, которых в шаблоне нет, и оставленные файлы
  `gauntlet/prompts/`.
- Инструкция, разделы 8.1–8.3 (раздел 7.7). `start` начинается с вопросов о рабочем контуре и Jira и каталога
  стандартов; новый проект делится на серию, каркас сборки идёт до установки.
- `scan` принимает проект без набора и предлагает доработки или ревью проекта. `coordinate` остаётся протоколом
  `refactor`.
- Бюджет инструкции модуля (раздел 6.3). Было: `<module>/CLAUDE.md` до 24 000 байт. Стало: правила и карта документов
  до 10 000 байт, у действующего модуля 24 000 байт — до конца серии деления его документов.

### Тесты

- Фикстура `tests/fixtures/kit-5.3.1` — для обновления с 5.3.1. Журнал `tests/fixtures/journal/gradle-8.14.3-light.jsonl`
  снят с настоящего Gradle 8.14.3 со службой набора.
- Помощники тестов, проекты которых стоят за 5.3.1 или `strict`, убирают строку профиля шаблона.

### Правки по ревью PR #42

- Карточка 4.14 `subagents.md` цитирует карточку строкой «файл:» по форме раздела 3; прежняя форма без обратных
  кавычек получала от `report_check.py` код 1.
- `agent.md` ревьюера Antigravity называет до шага 3, что в `daily` действуют только шаг 1 и ограничения шага 2.
- Корневой `README.md` ведёт в файлы ролей вместо удалённых `gauntlet/prompts/`, называет роли 5.4.0 и профиль.
- Сборка берёт `-Pgauntlet.profile` только из командной строки: `gradle.properties` и системное свойство
  `org.gradle.project.gauntlet.profile` профиль не задают.
- План workflow пишет пять полей, отметки Stop-хука учитывают профиль, `check_profile.py` заменяет байт вне UTF-8 и
  читает `--module` как путь, `prose_check.py` приводит `registry.dir` к одному виду.
- `roles/reviewer.md`: строка «Осмотрено» формы ревьюера и правило проб после PR. Шаблоны — по правилам текстов,
  реестр фактов — до 30 000 байт, `gherkinMutation` в `light` — ночью.
- CI набора — два параллельных задания: тесты без сценариев Gradle и `tests/run.py --gradle-only`.
- Завершающий коммит по второму раунду ревью. Корневой `README.md` называет профиль во фразах, неверных для `light`.
  `tests/run.py` даёт код 1 на пустом отборе и на модуле с ошибкой импорта в любом режиме.
- Тесты, которые берут JAR из кэша Gradle, идут после сценариев в задании `gradle-scenarios` и без JAR падают.
  `tests/README.md` описывает оба задания CI.
- Тест источника профиля проверяет `-Dorg.gradle.project.gauntlet.profile` вместо переменной среды: свойство с точкой
  в имени Gradle из переменной среды не берёт.

### Размеры затронутых файлов бандла

| Файл | Было (5.3.1), байт | Стало (5.4.0), байт |
|---|---:|---:|
| `.claude/agents/reviewer.md` | 19203 | 19447 |
| `.github/workflows/gauntlet.yml` | 57872 | 61412 |
| `gauntlet/INSTALL.md` | 45587 | 45853 |
| `gauntlet/PROCESS.md` | 21597 | 21577 |
| `gauntlet/README.md` | 236527 | 238198 |
| `gauntlet/REFACTOR.md` | 7489 | 7475 |
| `gauntlet/REFERENCE.md` | 101903 | 102264 |
| `gauntlet/RULES.md` | 9102 | 9341 |
| `gauntlet/SOURCES.md` | 16980 | 16978 |
| `gauntlet/adapters/antigravity/README.md` | 66688 | 67184 |
| `gauntlet/adapters/antigravity/agy_hooks.py` | 66635 | 70361 |
| `gauntlet/adapters/antigravity/coordinator.md` | 28109 | 28066 |
| `gauntlet/adapters/antigravity/project/.agents/agents/review-repro/agent.md` | 4123 | 4115 |
| `gauntlet/adapters/antigravity/project/.agents/agents/reviewer/agent.md` | 7873 | 8779 |
| `gauntlet/adapters/antigravity/project/.agents/agents/specifier/agent.md` | 4429 | 4427 |
| `gauntlet/adapters/antigravity/project/GEMINI.md` | 7975 | 7989 |
| `gauntlet/adapters/antigravity/refactor.md` | 23962 | 23957 |
| `gauntlet/config/gauntlet.properties` | 14069 | 17170 |
| `gauntlet/gauntlet.gradle` | 27121 | 29123 |
| `gauntlet/gradle/checks.gradle` | 17145 | 17219 |
| `gauntlet/hooks/check_profile.py` | — | 7433 |
| `gauntlet/hooks/diff_digest.py` | — | 9285 |
| `gauntlet/hooks/guard.py` | 310256 | 310442 |
| `gauntlet/hooks/selftest.py` | 307629 | 310522 |
| `gauntlet/hooks/stop_gate.py` | 124972 | 119654 |
| `gauntlet/install.sh` | 41757 | 41944 |
| `gauntlet/prose-documents.md` | — | 13462 |
| `gauntlet/prose-rules.md` | — | 29854 |
| `gauntlet/risks.md` | 23777 | 23767 |
| `gauntlet/roles/coordinator.md` | — | 14068 |
| `gauntlet/roles/executor.md` | — | 10927 |
| `gauntlet/roles/reviewer-checklist.md` | — | 7851 |
| `gauntlet/roles/reviewer.md` | — | 11942 |
| `gauntlet/roles/tester.md` | — | 5436 |
| `gauntlet/subagents.md` | 98517 | 100658 |
| `gauntlet/templates/git-conventions.md` | — | 1558 |
| `gauntlet/templates/navigation.md` | — | 863 |
| `gauntlet/templates/pr-body.md` | 2313 | 3547 |
| `gauntlet/templates/project-review.md` | — | 1219 |
| `gauntlet/templates/registry.md` | — | 2045 |
| `gauntlet/templates/series-plan.md` | — | 1540 |
| `gauntlet/templates/task-card.md` | 4008 | 6625 |
| `gauntlet/templates/task-report.md` | — | 933 |
| `gauntlet/templates/tester-report.md` | — | 1517 |
| `gauntlet/tools/kit_update.py` | 35969 | 39315 |
| `gauntlet/tools/prose_check.py` | 48310 | 49234 |
| `gauntlet/tools/turbo.py` | 72898 | 72896 |

Удалены: `gauntlet/prompts/review.md`, `gauntlet/prompts/task-card.md`.

## Ревизия 5.3.1 — 2026-12-17

Правки по контракту `docs/drafts/kit-5.3.1/contract.md` (редакция 4; решения владельца — раздел 13, ответы на первое
сообщение исполнителя — раздел 14): журнал исходов задач вместо разбора консоли Gradle.

- Журнал исходов задач (п. 1, раздел 3). Было: что задача гейта выполнена, набор узнавал по строкам консоли `> Task
  <путь> [исход]`. Стало: служба сборки `GauntletTaskJournal` (`gauntlet/gradle/journal.gradle`) в корневой сборке
  получает событие завершения каждой задачи дерева сборок, включённых сборок тоже, и пишет строку JSON в файл из
  переменной `GAUNTLET_TASK_JOURNAL`: запись начала (`run`, `journal: 1`, версия Gradle, канонический корень), запись
  задачи (`EXECUTED`, `UP-TO-DATE`, `FROM-CACHE`, `NO-SOURCE`, `SKIPPED`, `FAILED`; другое сообщение пропуска — в поле
  `skip`) и запись конца с числом задач. Файл открывается без перехода по ссылке и держится открытым до конца сборки;
  ошибка записи обрывает журнал без записи конца. Без переменной служба ничего не пишет. Служба сборки с тем же именем
  и чужими параметрами — отказ сборки с причиной.
- Штатный пропуск набора (п. 2, раздел 4). Было: только строка консоли `gauntlet: <путь> skipped by the kit -
  <причина>`. Стало: ещё запись `kitSkip` с путём задачи в дереве сборок, признаком этого пути (`tree`: Gradle 8.3+,
  `Project.buildTreePath`) и признаком корневой сборки (`rootBuild`). Строка консоли осталась для человека.
- Вердикт по журналу (п. 3, раздел 5). Было: `stop_gate.py` судил по строкам `> Task`, строке пропуска набора и
  `BUILD SUCCESSFUL`; `-q` и `org.gradle.logging.level=quiet` прятали их, и гейт был красным без причины; на Gradle
  до 8.3 пропуск включённой сборки засчитывался не той задаче (№28). Стало: Stop-хук, `--run-logged`,
  `--verify-green`, `--verify-ran` и `--classify-run` судят по журналу запуска: `<лог>.journal.jsonl`, у быстрого
  этапа — `<лог>.quick.journal.jsonl`; режимам чтения путь передаёт `--journal`. Журнал без вердикта — красный с
  причиной: Gradle остановился до первой задачи, не выполнил ни одной, два запуска в одном файле, нет записи конца,
  чужой корень, неизвестный исход, строка не JSON. Неизвестное сообщение пропуска — не запуск. Пропуск набора
  засчитывается по пути в дереве или в корневой сборке; на Gradle до 8.3 причина называет пропуск включённой сборки.
  Штамп зелёного прогона хранит путь и SHA-256 журнала, `--verify-green` перечитывает журнал и судит заново. CI пишет
  журнал каждого прогона гейта в `$RUNNER_TEMP` и выкладывает их артефактами `gauntlet-journals-*`.
- Путь задачи в аргументе (п. 4, №25). Было: `--verify-ran :api:riskProbes` брал только имя задачи, и если `:api` не
  выполнил ни одной задачи набора, выполненная `:lib:riskProbes` засчитывалась ему. Стало: проект из пути задачи
  проверяется всегда, как проект, выполнивший задачу набора.
- Переменная журнала вне ускорителей (п. 5, раздел 3.4). Было бы без правки: `GAUNTLET_TASK_JOURNAL` с префиксом
  `GAUNTLET_` входит в отпечатки окружения истории PIT и проверенного прогона мутантов Gherkin, а путь журнала новый
  на каждом прогоне: каждый `mutationGate` — без истории, мутанты Gherkin — заново. Стало: ключ исключён из обоих
  отпечатков явно; `journal.gradle` убирает переменную из `environment` задач `Test` и `JavaExec` действием
  `doFirst`: код тестов, JVM шардов `gherkinMutantsRun` и Gradle, запущенный из теста, её не видят. `tests/run.py`
  убирает её из окружения, как `GAUNTLET_GUARD` и `GAUNTLET_STOP_HOOK`. Первый прогон после обновления выполняет
  тесты без кэша сборки: у задачи `Test` новое действие, её ключ кэша сменился один раз.
- Имя журнала в сборке — T9 (п. 6, раздел 3.5). Было: T9 называла только канал записей переписи. Стало: скрипт
  сборки или код исходных наборов задачи, где есть `GAUNTLET_TASK_JOURNAL` или `GauntletTaskJournal`, — находка T9
  `names the journal of task outcomes`: журнал пишет только служба набора.
- Документы (п. 7). Было: `README.md`, `PROCESS.md`, `subagents.md` и адаптер Antigravity называли строки `> Task`
  доказательством того, что гейт выполнен, и просили приложить их к отчёту. Стало: `README.md` и `REFERENCE.md`
  описывают журнал, его путь у каждого запуска, причины «не вердикт», штамп с SHA-256 журнала и `--journal` режимов
  чтения; к отчёту прикладывают сводку `--run-logged`. `PROCESS.md` — 21 597 байт, как в 5.3.0. Раздел 9
  `README.md` называет остаточный риск: имя журнала, собранное без слов T9, перебор служб сборки, файлы вне T9 и
  вложенную сборку `GradleBuild`, которая своей службы не заводит (решение 14.1: закрывается не в 5.3.1).
- Тесты дистрибутива. Модульные тесты `stop_gate.py` и CI судят журналы, а не логи: формы записей стабов сверены с
  журналами настоящего Gradle 8.14.3 и 8.2.1 (`tests/fixtures/journal/`). Тесты консольных шаблонов удалены вместе с
  шаблонами. `kit-tests.yml` ставит JDK 17: сценарии №28 идут на Gradle 8.2.1 (ответ 14.6).
- Правки по ревью PR #41 (Carbon, находки 1 и 2, major). Было: Gradle, запущенный в подпроекте сборки с одним
  `settings.gradle` в корне (`module=api`, `cd api`), пишет в журнал корень дерева, и хук отвергал журнал зелёной
  сборки («it is the journal of <корень>, not of api»); путь задачи без ведущего `:` (`api:gauntletFast`) давал
  проект `api:`, которого нет в записях журнала (`:api:…`), и все задачи гейта выходили невыполненными. Стало:
  корень журнала — каталог запуска или каталог выше него; путь без ведущего `:` читается от корневого проекта.
- Причина «файла нет» (ревью PR #41, Grok, находка 1). Было: служба, которая не открыла файл журнала (каталога нет,
  путь не кодируется в локали JVM), не оставляла файла, и причина красного вердикта называла ошибку записи последней —
  после «Gradle ran no task» и «the root build has no kit». Стало: «the kit could not write it (no directory, a path
  the JVM cannot encode)» — первой; ошибка записи посреди прогона, как и раньше, — «нет записи конца» (раздел 3.3).
- №25 в штампе (ревью PR #41, Carbon, находка 4). Было: `record_gate_stamp()` и повторный суд `--verify-green`
  отрезали проект от пути задачи, и выполненная `:lib:riskProbes` давала зелёный штамп `:api:riskProbes`. Стало: оба
  судят полный путь задачи, как `--verify-ran`.
- Журнал штампа читается, как лог (ревью PR #41, Carbon, находка 3). Было: `--verify-green` открывал журнал из
  штампа обычным `open()` — через ссылку и с зависанием на FIFO; `--run-logged` не проверял места журналов, и каталог
  на месте `<лог>.journal.jsonl` давал код 126 и «cannot run gradle». Стало: журнал — `<лог>.journal.jsonl` того же
  лога, читается без перехода по ссылке, только обычный файл владельца; `--run-logged` отказывает до Gradle (код 2),
  если на месте журнала не обычный файл; guard судит журналы как цели записи `--run-logged`.
- Тест снятия переменной (ревью PR #41, Carbon, находка 5). `tests/test_bundle.py` проверяет, что `tests/run.py`
  убирает из окружения и `GAUNTLET_TASK_JOURNAL`, как обещает `tests/README.md`.

### Размеры затронутых файлов бандла

| Файл | Было (5.3.0), байт | Стало (5.3.1), байт |
|---|---:|---:|
| `.github/workflows/gauntlet.yml` | 56349 | 57872 |
| `gauntlet/PROCESS.md` | 21597 | 21597 |
| `gauntlet/README.md` | 232604 | 236527 |
| `gauntlet/REFERENCE.md` | 99706 | 101903 |
| `gauntlet/adapters/antigravity/README.md` | 66710 | 66688 |
| `gauntlet/adapters/antigravity/agy_hooks.py` | 66644 | 66635 |
| `gauntlet/adapters/antigravity/coordinator.md` | 28065 | 28109 |
| `gauntlet/adapters/antigravity/project/.agents/agents/hardener/agent.md` | 5698 | 5720 |
| `gauntlet/adapters/antigravity/project/.agents/agents/reviewer/agent.md` | 7821 | 7873 |
| `gauntlet/adapters/antigravity/project/GEMINI.md` | 7968 | 7975 |
| `gauntlet/adapters/antigravity/refactor.md` | 23994 | 23962 |
| `gauntlet/gauntlet.gradle` | 26396 | 27121 |
| `gauntlet/gradle/gherkin-env.gradle` | 18921 | 19077 |
| `gauntlet/gradle/journal.gradle` | — | 8054 |
| `gauntlet/gradle/pit.gradle` | 29062 | 29212 |
| `gauntlet/hooks/guard.py` | 310200 | 310256 |
| `gauntlet/hooks/selftest.py` | 306608 | 307629 |
| `gauntlet/hooks/stop_gate.py` | 122513 | 124972 |
| `gauntlet/subagents.md` | 98425 | 98517 |
| `gauntlet/tools/TestCensus.java` | 76681 | 77280 |

## Ревизия 5.3.0 — 2026-12-16

Правки по контракту `docs/drafts/kit-5.3/contract.md` (редакция 7; решения владельца — раздел 13, ответы на вопросы
исполнителя — разделы 14–17): перепись тестов `testCensus` по методам и исходам вместо классов и JUnit XML.

- Слушатель переписи (п. 1, раздел 3). Было: `testCensus` читал JUnit XML задач `test` и `archTest`, где тест назван
  отображаемым именем, и сверял классы. Стало: `gauntlet/census/GauntletCensusListener.java` — слушатель JUnit Platform
  на API 1.0 — пишет план и исход каждого узла в канал задачи `build/gauntlet/census/<задача>/jvm-<воркер>.txt`. Его
  компилирует задача `censusListener`: `JavaCompile` без `options.release`, компилятором и на уровне проекта, исходник
  на Java 8 (раздел 15 контракта). Каталог слушателя добавляется к `classpath` только `test` и `archTest`. Канал — выход
  задачи: `UP-TO-DATE` его оставляет, `FROM-CACHE` восстанавливает; путь передаётся провайдером без аннотаций и в ключ
  кэша не входит. Запись кэша конфигурации у `test` переиспользуется. Stop-хук знает `censusListener` как задачу набора.
- Перепись по методам, T6 (п. 2, раздел 4). Было: класс, который есть в XML, засчитывался целиком, и фильтр по методу,
  тегу на методе или движку (`excludeTestsMatching`, `excludeTags`, `excludeEngines`) перепись не видела; не видела и
  шаблон или фабрику без единого вызова. Стало: каждый тестовый метод из байткода (свой, унаследованный, метод
  интерфейса; в `@Nested`) ждёт запись исхода узла со своим уникальным идентификатором; типы параметров — как
  `Class.getName()`. Записи динамических тестов метод не подтверждают: их источник задаёт код теста. JUnit 4 и TestNG
  на JUnit Platform — по `MethodSource` теста их движка; `useJUnit()` и `useTestNG()` без JUnit Platform — отказ с
  подсказкой. Находка — готовая строка allowlist: `INTEGRITY T6 <путь>:<метод>  T6  # <задача>: <что>`. JUnit XML
  перепись больше не читает; отказы на `reports.junitXml.required = false` и общий каталог XML у `test` и `archTest`
  удалены (п. 3.8). Записи без файла, без конца плана, чужой задачи или от упавшего слушателя — красная перепись без
  находок (`gauntlet: testCensus cannot judge …`). Строка итога: `test methods run (ran/compiled): test N/N in K classes`.
  Расшифровка T6 — `REFERENCE.md`, раздел 3, и `INSTALL.md`, шаг 6.
- Исходы, T7 и T8 (п. 3, раздел 5). Было: пропущенный и упавший `testcase` перепись засчитывала как запуск, и
  пропуск или `ignoreFailures` видел только текст (T1–T5, B1) в известных написаниях. Стало: T7 — пропущенный или
  прерванный узел (`@Disabled`, своё `ExecutionCondition`, `assume*` в тесте или в `@BeforeAll`, Testcontainers без
  Docker), находка на самый верхний такой узел; T8 — упавший тест, класс (сбой `@AfterAll`) или движок в задаче,
  которая прошла. Одна причина — одна находка: методы под пропущенным, прерванным или упавшим контейнером T6 не
  получают. Повтор test-retry судится по последней записи узла; файлы читаются по возрастанию номера воркера.
  Законный пропуск принимают две строки allowlist: T1–T5 и T7.
- Строка allowlist для метода (п. 4, раздел 6). Было: строка T6 принимала файл целиком, строку с `:<цифры>`
  перепись отбрасывала. Стало: `<glob пути>[:<метод>]  T6|T7|T8|T9  # причина`; часть после последнего `:` у этих
  правил — имя метода и покрывает его перегрузки и одноимённые методы `@Nested`-классов файла; `:<цифры>` у них
  ничего не принимает, у прочих правил — номер строки, как раньше. `IntegrityCheck.java` не менялся: строку
  `путь:метод  T6` он читает как glob, его находкам она не отвечает, действующие строки F4 работают по-прежнему.
- Правило T9 и разбор текста (п. 5, раздел 7). B1, B2 и T1–T5 остаются ошибками `integrityCheck` (решение
  владельца 13.1); их ложный успех у `test` и `archTest` больше не находка ревью — эффект судит перепись. Новое
  правило T9 в `TestCensus.java`: скрипт сборки (те же файлы, что читает `IntegrityCheck`) или код исходных наборов
  задачи называет канал слушателя — `build/gauntlet/census`, `gauntlet.census.*`, `GauntletCensusListener`.
  `gauntlet/README.md`: строка `testCensus` таблицы гейтов, строки обходов (фильтр, пропуск, `ignoreFailures`, dry
  run, слушатель), раздел 9 (что перепись видит по эффекту, что остаётся тексту, остаточный риск записи в канал),
  каталог `census/`; `REFERENCE.md` — расшифровка T6–T9 и формат строки allowlist; `PROCESS.md`, правило 2 — T6–T9.
- Переборы `IntegrityCheck` в CI набора (п. 6, раздел 8). Было: переборы координатора жили в черновиках PR #39 и
  запускались руками. Стало: `tests/diff/` — девять скриптов (`gen_ic`, `twin_ic`, `fmt_ic`, `comma_ic`, `lit_ic`,
  `typearg_ic`, `named_ic`, `link_ic`, `names_ic`), `trees.py` (деревья базы и головы из бандлов, `changed=true`,
  если `IntegrityCheck.java` в бандле изменился) и `compare.py` (каждая форма через `IntegrityCheck` базы и головы:
  смена вердикта, не объявленная в `tests/diff/expected.txt`, и разошедшаяся пара написаний одного смысла —
  красное). Задание `integrity-diffs` в `kit-tests.yml` на `ubuntu-24.04`, на PR и по `workflow_dispatch`;
  сравнение — только при правке `IntegrityCheck.java`. 10 125 форм и 5 319 пар — 28 с на 4 ядрах.
- Сегмент метода JUnit 6 (правка по приёмке, раздел 16). Было: на копии medius (JUnit 6.1.2) перепись дала 120 ложных
  T6 — package-private методы абстрактного контракта, унаследованные классами других пакетов: JUnit 6.0+ пишет у
  такого метода сегмент `<объявивший класс>#имя(типы)`, JUnit 5.12 — `имя(типы)`. Стало: у package-private метода,
  объявленного в суперклассе другого пакета, ожидается любая из двух форм, у прочих методов — только `имя(типы)`;
  место находки T7 и T8 по такому узлу — имя метода без класса.
- Classpath слушателя (правка, раздел 17). Было: `censusListener` компилировался против `testRuntimeClasspath`, где нет
  `apiguardian-api` (модули JUnit объявляют его только для компиляции), и javac писал 34 предупреждения «unknown enum
  constant Status.STABLE»; в проекте с `-Werror` на всех `JavaCompile` задача падала на любой линии JUnit, и `test` не
  шёл. Стало: `classpath` — `testCompileClasspath` и `testRuntimeClasspath`; предупреждений нет.
- Вызовы шаблона и строка находки без файла (ревью Codex к PR #40). Было: любой динамический узел, и пустой
  `DynamicContainer` тоже, засчитывал фабрике вызов, а при повторе test-retry у узла оставались вызовы первого раунда;
  находка движка печаталась как `[engine:junit-jupiter]  T8`, и та же строка в allowlist обрывала перепись
  `PatternSyntaxException`. Стало: вызов — динамический тест (и во вложенном контейнере), узел, запланированный снова,
  считает вызовы заново; у пути без файла экранированы знаки glob и `:` (`\[engine\:junit-jupiter\]  T8`), метод
  отделяет последнее неэкранированное `:`; строка, чей glob не разбирается, — отказ с её номером.
- Имя метода в строке и кэш сборки (ревью Codex к PR #40, `2c4848d`). Было: имя метода с `#` (Kotlin в обратных
  кавычках) или `:` (Groovy в кавычках) печаталось как есть, и строка allowlist обрывалась на комментарии или на пути;
  путь задачи шёл в JVM теста провайдером без входов, и две задачи `Test` с одинаковыми входами в одной сборке делили
  запись кэша — `:b:test` приходил `FROM-CACHE` с записями `:a:test`, перепись отказывала. Стало: в имени метода `%`,
  `#`, `:` записаны как `%25`, `%23`, `%3A` и при чтении строки раскодируются; путь задачи — вход `censusTask` задач
  `test` и `archTest`, каталог канала в ключ кэша по-прежнему не входит.
- Правки по ревью PR #40 (Carbon, Grok; сверка координатора). Было и стало:
  - `@ParameterizedClass` и `@ClassTemplate` (Jupiter 5.13+): все методы такого класса получали ложную T6.
    Теперь `[class-template:]` и `[nested-class-template:]` читаются как класс, вызовы шаблона пропускаются, метод
    засчитывает любой вызов.
  - Package-private `@Test` суперкласса другого пакета не ждался, если подкласс объявлял метод той же сигнатуры.
    Теперь сокрытие — по JLS 8.4.8, а форма идентификатора — по линии JUnit из записи `START`: на 6.x
    `<класс>#имя`, на 5.x `имя`.
  - `default` базового интерфейса, переопределённый подинтерфейсом, ждался при порядке `implements` «базовый
    первым». Теперь интерфейсы обходятся от самых специфичных.
  - Перегрузку TestNG засчитывала соседняя. Теперь сопоставление по имени и типам параметров.
  - T7/T8 во вложенном унаследованном классе называла двоичное имя. Теперь — исходник внешнего класса.
  - `where()` резал имя Kotlin по любому `#`. Теперь срезается только префикс просканированного класса.
  - Раздел 9 `gauntlet/README.md` говорил об отказах по JUnit XML и о T6 «у каждого класса». Теперь отказов по XML
    нет, T6 — «у каждого метода», `TestCensus` убран из читателей XML.
  - `release` только на `compileJava` и `compileTestJava` и `test` на старом JDK через `javaLauncher`: слушатель,
    собранный под JDK сборки, на JVM теста не загружался, и `test` падал. Теперь `censusListener` компилируется как
    тестовый исходный набор: его компилятор, `options.release`, уровни source и target.
  - Тест JUnit 4 или TestNG под `@Suite` JUnit Platform индексировался движком сьюта и получал ложную T6. Теперь
    движок узла — самый внутренний. Класс JUnit 4 под `@Ignore` давал T7 на раннер и T6 на каждый метод. Теперь — одна T7.
  - Методы `@Nested`-класса внутри пропущенного, прерванного или упавшего шаблона класса получали T6 рядом с находкой
    шаблона: шаблон переносит вложенные классы в вызовы, и без вызова у них нет узлов. Теперь их покрывает находка
    узла их класса или объемлющего (узкий раунд Carbon, №1).
  - Раннер JUnit 4 без дочерних описаний vintage пишет узлом `T`, и правка выше его не находила. Теперь класс ищется по
    узлу с источником `C <класс>` любого вида (узкий раунд Carbon, №2).
  - Прерванный вызов шаблона закрывал метод, отфильтрованный из всех вызовов. Теперь находка класса покрывает метод,
    только пока ни один экземпляр не прошёл успешно: класс, вложенный класс, вызов шаблона, раннер (самоанализ Carbon).
  - Имя метода с `{`, `}`, `[`, `]` или `\` (Groovy) в строке allowlist роняло `integrityCheck`: он читает строку
    целиком как glob. Теперь эти знаки записаны как `%7B`, `%7D`, `%5B`, `%5D`, `%5C` (самоанализ Carbon).
  - Переборы: отказ или падение `IntegrityCheck` на пачке форм читались как «находок нет», и `compare.py` засчитывал
    их как `OK`. Теперь вердикт берётся только у завершённой проверки, иначе `compare.py` — код 2 с причиной.
  - `settings.gradle` читался в ISO-8859-1, и `includeBuild('café')` называл несуществующий каталог: T9 не видела
    скриптов включённой сборки. Теперь файл читается в UTF-8, неверный байт не отказ (бот Codex к `c5818f6`).

### Размеры затронутых файлов бандла

| Файл | Было (5.2.2), байт | Стало (5.3.0), байт |
|---|---:|---:|
| `gauntlet/INSTALL.md` | 44980 | 45587 |
| `gauntlet/PROCESS.md` | 21594 | 21597 |
| `gauntlet/README.md` | 230062 | 232604 |
| `gauntlet/REFERENCE.md` | 96219 | 99706 |
| `gauntlet/census/GauntletCensusListener.java` | — | 6431 |
| `gauntlet/gradle/tests.gradle` | 18824 | 21839 |
| `gauntlet/hooks/stop_gate.py` | 122500 | 122513 |
| `gauntlet/tools/TestCensus.java` | 38271 | 76681 |

## Ревизия 5.2.2 — 2026-12-13

Правки по контракту `docs/drafts/kit-5.2.2/contract.md` (редакция 6; решения владельца и координатора — раздел 13,
правки по ревью PR #39 — разделы 14–19): ложные успехи
гейтов 5.1–5.2.1 и находки раскатки 5.2.1 (ревью Codex Astra на rvl-online#359 и medius#89, бот на
medsi-integration#27).

### Что изменилось

- **`riskCensus` по метке (`gauntlet/risk/GauntletRiskListener.java`, `gauntlet/gradle/risks.gradle`,
  `gauntlet/tools/risk_map.py`, `gauntlet/risks.md`; контракт, п. 1, раздел 3).** Было: `riskCoverage` сливал покрытие
  всех тестов `risk-*` в один `coverage.xml`, а перепись отдельно проверяла, что прошедший тест несёт метку класса и
  что строку выполнил какой-нибудь тест `risk-*`: тест с меткой `risk-order`, выполнивший `LocalDate.parse`, закрывал
  триггер `risk-input-cost`. Стало: слушатель набора снимает и сбрасывает данные агента JaCoCo тестовой JVM на каждом
  начале и конце теста и контейнера; окно засчитывается классам риска, общим для всех тестов окна, и только если все
  они прошли (тесты, шедшие параллельно в одной JVM, делят окно). `riskCoverage` строит отчёт JaCoCo на каждый класс
  (`build/gauntlet/risk/coverage/<класс>.xml`), `risk_map.py --census --coverage <каталог>` судит триггер по отчёту
  его класса; слитый отчёт как `--coverage` — отказ. Граф задач, имена задач и одна тестовая JVM — как в 5.2.1.
- **Задачи рисков в Stop и `IntegrityCheck` (`gauntlet/hooks/stop_gate.py`, `gauntlet/gradle/risks.gradle`,
  `gauntlet/tools/IntegrityCheck.java`; п. 3, раздел 5).** Было: фильтр `include` на `riskProbes` давал
  `> Task :riskProbes NO-SOURCE` и зелёную сборку без пробы, и Stop, `--classify-run` и `integrityCheck` её
  принимали. Стало: `riskProbes` при `NO-SOURCE`, `UP-TO-DATE`, `FROM-CACHE` и `SKIPPED`, а `riskTest`,
  `riskAcceptanceTest` и `riskCoverage` при `NO-SOURCE` и `SKIPPED` считаются запущенными только со строкой набора
  `gauntlet: :<задача> skipped by the kit - <причина>`; `riskTest` без тестовых классов печатает свою строку
  («no test class in src/test»); фильтры и выключатели задач `riskTest`, `riskAcceptanceTest`, `riskCoverage`,
  `riskCensus`, `riskProbeClasses`, `riskProbes` в скриптах сборки — нарушения B2/B4.
- **Черновик фичи и `riskTest` (`gauntlet/hooks/stop_gate.py`, `gauntlet/hooks/selftest.py`, `gauntlet/README.md`;
  п. 4, раздел 5).** Было: при спецификации в ожидании Stop исключал `riskCoverage` и `riskCensus`, Gradle выбрасывал
  с ними `riskTest`, и хук отказывал «without running riskTest». Стало: `riskTest` — в `SPEC_DEPENDENT_TASKS`; заглушка
  `gradlew` самопроверки учитывает `-x` и задачи, которые входят в граф только через исключённые (`ONLY_THROUGH`), а
  Gradle-тест сверяет её с графом `gauntletFast --dry-run` настоящей сборки; `selftest.py`: 3955 → 3958 проверок.
- **Воскресная сверка (`.github/workflows/gauntlet.yml`, `gauntlet/README.md`, `gauntlet/REFERENCE.md`,
  `gauntlet-method-universal.md`; п. 5, раздел 6).** Было: воскресный `schedule` (`17 1 * * 0`) пропускал сборку и
  сверку при зелёном `gauntlet (scope=all)` на голове основной ветки, и если голову закрыл субботний ночной прогон,
  `gauntlet parity` не шла, пока основная ветка не менялась. Стало: шаг ночного пропуска читает обе проверки от
  GitHub Actions; в воскресенье пропуск — только при успешной `gauntlet parity` на голове, без неё воскресенье гонит
  полный прогон и сверку; `plan` получает `parity_verified` и не запускает сверку, уже успешную на голове. Будни — как
  в 5.2.1.
- **`riskProbes` без Spring MVC (`gauntlet/gradle/risks.gradle`, `gauntlet/tools/risk_map.py`,
  `gauntlet/README.md`; п. 6, раздел 7, заменён п. 14.5).** Было: сборка без `spring-webmvc` пропускалась только по
  test runtime classpath после проверки области, а у сборки без контроллеров (`core` и `infoclinica-adapter` в
  medius) при `scope=all` тест пробы поднимал приложение и падал до пробы. Стало: набор пропускает `riskProbes`, если
  на `sourceSets.main.runtimeClasspath` нет `spring-webmvc`, со строкой «no spring-webmvc on the runtime classpath» при
  `scope=changed` и `scope=all`; долг прогона по всему коду несёт эту причину. Со `spring-webmvc` проба идёт при любом
  составе `src/main/java`, как в 5.2.1: обработчики приходят и из зависимостей (`@Import`, сканирование,
  автоконфигурация). Карта сообщает `handlers` — метод с маппингом в классе контроллера или `RouterFunction` в
  `src/main/java`; если тест пробы упал до пробы, а `handlers` ложен, строка добавляет «no Spring MVC handler in
  src/main/java of the build». medius оставляет `risk.probes=off` с причиной: в `core` и `infoclinica-adapter` есть
  `spring-webmvc`.
- **Установка и обновление (`gauntlet/INSTALL.md`, `gauntlet/README.md`, `gauntlet/install.sh`,
  `gauntlet/tools/kit_update.py`, `gauntlet/tools/risk_map.py`, `gauntlet/gradle/risks.gradle`,
  `gauntlet/risk/probe/RiskProbes.java`; п. 7, раздел 8).** Было: если тест пробы падал до пробы, `--baseline`
  предупреждал и выходил с `0`, а пропуск пробы, оставшийся на диске от прежнего прогона на той же голове, принимался
  за пропуск этого прогона; `install.sh` ставил `CODEOWNERS` только из шаблона; `kit_update.py --stage` перечислял
  выбывшие файлы без файлов проекта, которые на них ссылаются; о защите веток на GitHub Free документы молчали.
  Стало: долг `riskCensus` и отчёт или пропуск `riskProbes` по всему коду несут `run=<id прогона Gradle>`;
  `risk_map.py --baseline` без отчёта `riskProbes` того же прогона отказывает (код 2) с подсказкой про строку «the probe
  test failed before the probe», `risk.probe.base` и `risk.probes=off`; `install.sh` дописывает в отрисованный
  `CODEOWNERS` пути `HUMAN_OWNED` из `gauntlet/hooks/guard.py`, которых нет в шаблоне, и называет их;
  `kit_update.py --stage` под выбывшим файлом печатает `referred to in …` (`git grep` вне `gauntlet/`, кроме файлов
  набора); `INSTALL.md` (шаги 6 и 8, «Обновление набора») и `README.md` (раздел 5) — база теста пробы до базового
  списка, 403 защиты веток у приватного репозитория на GitHub Free и проверка `ci_status.py` перед мержем, удаление
  замороженной обвязки вендоров 4.x (`AGENTS.md`, `.codex/`, `.grok/`, `gauntlet/adapters/{codex,grok,kimi,qwen}/`).
- **Самопроверка `paths` (`gauntlet/hooks/selftest.py`; п. 8, раздел 9).** Было: самопроверка сравнивала каждый вход
  Stop-хука с элементами `paths` workflow строкой и для каталога `acceptance.features` требовала голое имя, а фильтр
  путей GitHub сравнивает шаблон с файлами, и голое имя каталога не совпадает ни с одним файлом в нём (2 FAIL в
  rvl-online, 1 — в medsi). Стало: для входа-каталога (`acceptance.features` каждой сборки или каталог на диске)
  требуется `<каталог>/**` после шаблонов `'!'`; голое имя — FAIL с подсказкой `<каталог>/**`; для файлов — как в 5.2.1.
- **`ci_status.py`: прогоны своего PR (`gauntlet/tools/ci_status.py`, `.github/workflows/gauntlet.yml`,
  `.github/workflows/gauntlet-kit.yml`, `gauntlet/REFERENCE.md`; п. 2, раздел 4, редакции 2 и 3).** Было: прогоны
  головы PR группировались по паре (workflow, событие), и последний завершённый вытеснял прежние: успешный прогон
  второго PR из той же ветки в другую базу делал красный первый PR `passed` (код 0); прогон `gauntlet kit` на `edited`
  с заданием `kit files`, пропущенным условием, вытеснял прежний, и `gauntlet kit unchanged` пропадала (`failed`, код
  1); без `--repo` скрипт звал `gh repo view` (GraphQL), а в облачной сессии Claude Code GraphQL закрыт (код 2).
  Стало: `gauntlet.yml` и `gauntlet-kit.yml` задают `run-name` с меткой `#<PR> <база> (<run_id>): <заголовок>`, и
  прогон засчитывается PR, только если метка называет этот PR и базу, а `run_id` в ней равен номеру самого прогона;
  прогон без метки (workflow 5.2.1) — только если у ветки ровно один PR (`pulls?head=<owner>:<ветка>&state=all`) и он
  не из форка; `gauntlet-kit.yml` ставит проверке `gauntlet kit unchanged` `external_id`
  `gauntlet-kit #<PR> <база> (<run_id>)`, и проверка засчитывается по прогону, который он называет (прогон есть, он на
  этом SHA, это `gauntlet-kit.yml`, его метка — тот же PR и база); проверка без `external_id` — только если помеченных
  проверок PR нет, у ветки один PR и он не из форка; принадлежность не подтвердить — `pending` с причиной. Прогон, где
  задание с обязательной проверкой пропущено условием, не вытесняет прежний прогон того же PR и SHA, в котором оно
  выполнялось. Workflow узнаётся по `path`. Репозиторий — `--repo`, `GH_REPO`, адрес `origin` (`https://github.com/o/r`,
  `git@github.com:o/r`, адрес прокси `http://…/git/o/r`), затем `gh repo view`; ошибка — с подсказкой `--repo`, код 2.

### Правки по ревью PR #39 (контракт, раздел 14)

- **14.1. Окно контейнера (`gauntlet/risk/GauntletRiskListener.java`, `gauntlet/risks.md`; Astra 1).** Было: окно
  контейнера класса засчитывалось классам риска этого класса, и строка, выполненная в `@BeforeAll`, в статическом блоке
  или при создании экземпляра теста, закрывала триггер вместе с пустым прошедшим тестом. Стало: окно засчитывается,
  только если все его узлы — тесты; `@BeforeEach` и `@AfterEach` идут внутри своего теста.
- **14.2. `ci_status.py`: проверки своего прогона (`gauntlet/tools/ci_status.py`, `gauntlet/REFERENCE.md`; Astra 2,
  3, 4, 13, бот Codex).** Было: задание `gauntlet`, чей прогон не среди прогонов головы, и задание `gauntlet` другого
  workflow давали обязательную проверку; `gauntlet kit unchanged` шла сначала по URL задания, и метка другого PR с URL
  своего задания проходила; проверки коммита читались с `filter=latest`, и после перезапуска старого прогона набора
  проверка нового пропадала (`failed` при двух зелёных прогонах). Стало: `gauntlet` — только из своего прогона
  `.github/workflows/gauntlet.yml` на `pull_request`; задание, чей прогон из `details_url` не среди прогонов головы, —
  `pending` с причиной; `gauntlet kit unchanged` — только по `external_id` (пустой — правило 5.2.1, метка другого PR
  или базы — не учитывается, неразобранная — `pending`); прогон, пропустивший задание условием, уступает только
  прогону того же workflow, события и PR, где оно выполнялось; проверки коммита — `check-runs?filter=all`.
- **14.3. `integrityCheck`: задача, выбранная по имени (`gauntlet/tools/IntegrityCheck.java`,
  `gauntlet/REFERENCE.md`; Astra 5, бот Codex; заменён п. 15.3).** Было: фильтр или выключатель в `tasks.withType(...)`,
  `tasks.configureEach` и `tasks.matching { }`, где задачу гейта выбирает сравнение имени, находкой не был, а B1 не
  читал Groovy `enabled false`. Стало: сравнение собственного имени задачи (`name`, `it.name`, `delegate.name`,
  параметр замыкания) с литералом сужает ветку `then` до названных задач, если условие — положительное сравнение,
  `||` одних таких или `&&` с таким; тогда задача гейта даёт B1/B2/B4, как при `tasks.named`, а `jar` и сторонняя
  `Test` — нет. Отрицание, `!=`, `||` с другим условием, `else`, `?:` и сравнение внутри вызова не сужают — находка
  как для всех задач блока. B1 читает `enabled false` и `enabled(false)`.
- **14.4. Stop по пути задачи (`gauntlet/hooks/stop_gate.py`; Astra 6, бот Codex).** Было: строки `> Task` и пропуска
  набора сопоставлялись по имени после последнего `:`, и строка пропуска `:lib` или выполненная `:lib:riskProbes`
  закрывали `NO-SOURCE` у `:api`. Стало: по полному пути; каждый проект, напечатавший задачу набора, выполняет у себя
  все задачи гейта; проект только с `test`, `jacocoTestReport`, `pitest` или `acceptanceTest` (`WITHOUT_THE_KIT`)
  охраняемым не становится.
- **14.5. Пропуск пробы (`gauntlet/gradle/risks.gradle`, `gauntlet/tools/risk_map.py`, `gauntlet/README.md`; Astra 7,
  8, бот Codex).** Правило п. 6 заменено: обработчики приходят и из зависимостей, и пропуск по `src/main/java` давал
  ложный успех. Пропуск — только без `spring-webmvc` на runtime classpath (выше, п. 6); признак `handlers` карты — для
  подсказки.
- **14.6. `--baseline` и `--debt` (`gauntlet/tools/risk_map.py`; Astra 9).** Было: с `--debt` проба того же прогона не
  проверялась, и долг одной переписи писал список. Стало: заголовки всех выбранных файлов долга — по умолчанию или из
  `--debt`: нужен отчёт или пропуск `riskProbes`, перепись и проба — одного прогона (`run=`) и модуля.
- **14.7. `CODEOWNERS` (`gauntlet/install.sh`; Astra 10).** Было: путь `HUMAN_OWNED` с пробелом пропадал молча, а
  `ci*.yml` записывался шаблоном шире пути. Стало: путь с пробелом, `*`, `?`, `[`, `!`, `\` или ведущим `#` строки не
  получает, и установка его называет («guard them on GitHub by hand»).
- **14.8. Документы (`gauntlet/INSTALL.md`, `gauntlet/README.md`, `gauntlet/REFERENCE.md`; Astra 11, 12).** На
  приватном репозитории на GitHub Free код-владельцы не работают вовсе (GitHub Docs, «About code owners»);
  `gauntlet.yml` не идёт на `edited`, и после смены базы PR итог — `pending` до нового push или перезапуска. Тест
  заглушки самопроверки сверяет и исключения, которые Gradle выбрасывает без явного `-x`.

### Правки по второму раунду ревью PR #39 (контракт, раздел 15)

Пункты 15.1–15.7 уточняют пункты 14.1–14.7; п. 15.3 заменяет правило 14.3 (решение координатора, раздел 13, п. 8).
Дополнение к разделу 6 — вердикт воскресной сверки.

- **15.1. Тесты рисков по одному (`gauntlet/gradle/risks.gradle`, `gauntlet/risks.md`; Astra-2 1).** Было: в проекте с
  параллельными тестами (`junit-platform.properties`) второй экземпляр тестового класса и ленивый второй элемент
  `@TestFactory` создавались, пока шёл первый тест класса, и эта работа контейнера засчитывалась шедшему тесту: триггер
  закрывался. Стало: `riskTest` и `riskAcceptanceTest` получают `-Djunit.jupiter.execution.parallel.enabled=false` и
  `-Dcucumber.execution.parallel.enabled=false` провайдером аргументов JVM, добавленным в `doFirst`. Его `-D` идут после
  системных свойств задачи и после провайдеров, добавленных проектом при конфигурации, и перекрывают все три формы,
  которыми проект включает параллельность в `configureEach`: `systemProperty`, `jvmArgs`, провайдер. Правило окон 14.1
  не изменилось.
- **15.2. `ci_status.py` (`gauntlet/tools/ci_status.py`, `gauntlet/REFERENCE.md`; Astra-2 2–7).** Было: проверка 5.2.1
  без метки засчитывалась, когда помеченная проверка набора была в вытесненном прогоне; `skipped` прежней попытки
  задания делал прогон пропустившим его; `external_id` из пробелов обрезался и шёл по правилу 5.2.1; неразобранная метка
  и проверка без метки делили ключ группы, и `pending` терялся; обязательная проверка с неподтверждённой принадлежностью
  давала синтетический `failed` «не создана». Стало: помеченная проверка ищется по всем проверкам коммита до отсева
  вытесненных; пропуск задания решает его последняя попытка в прогоне (проверка с наибольшим id); правило 5.2.1 — только
  при отсутствующем поле, `null` и `""`, метка сравнивается целиком, прочее без метки — `pending`; неразобранная метка —
  отдельный ключ; неподтверждённая проверка — `pending` без синтетического `failed`. Отрицательные примеры по одному
  полю: путь workflow, событие, метка прогона.
- **15.3. `integrityCheck`: строгая схема (`gauntlet/tools/IntegrityCheck.java`, `gauntlet/REFERENCE.md`,
  `gauntlet/README.md`; Astra-2 8–16, бот Codex; заменяет 14.3).** Было: сужение раунда 1 разбирало условие (`||`, `&&`,
  отрицание), и обходы находились: предикат `matching`, прочитанный не до своей скобки, внешний `it`, локальная `name`,
  `delegate.name`, ветка без фигурных скобок, `return` в предикате, `||` с условием другого рода, `"$target"` как
  литерал. Стало: блок нескольких задач (`tasks.withType(…)`, `tasks.configureEach`, `tasks.all`, `tasks.each`,
  `tasks.matching { … }`) с фильтром или выключением — нарушение для всех задач гейта, которых он может коснуться;
  `withType` не касается задач `Test` гейта, только если тип — известный набору тип задачи вне иерархии `Test` (`Jar`,
  `Copy`, `JavaCompile`, `Javadoc` и другие — список в `REFERENCE.md`), а надтип `Test` (`Task`, `DefaultTask`,
  `AbstractTestTask`, `PatternFilterable`, `Object`), тип проекта и тип, не названный литералом, судятся как
  `withType(Test)` (бот Codex к `8e8e021`); замыкание Groovy со своим списком параметров (`{ -> }`) неявного `it` не
  имеет, и `if (it.name == …)` в нём не каноническая форма (бот Codex к `58bc6ed`). Задачу называет только каноническая
  форма: тело блока — целиком один `if (it.name == '<литерал>') { … }` без `else` (`t.name` при параметре `t`) или
  предикат `matching` целиком `it.name == '<литерал>'` (с `return` или без); литерал — строка в одинарных кавычках или в
  двойных без `$`. Блок тогда судится, как `tasks.named('<литерал>')`. В Kotlin DSL блок задач — лямбда с получателем
  (задача — `this`, `it` — параметр внешней лямбды): форма `if` там не каноническая, канонический — предикат
  `matching { it.name == "<литерал>" }`; `it.name` в условии `testTask` набора тестов задачу не выбирает (бот Codex к
  `1b00444`). `REFERENCE.md` (раздел 3) и раздел 9 README набора описывают схему одним текстом; числа README о формах,
  которых B2 не видел, названы замером 4.4. Случаи 5.2.1, где условие на имени внутри `withType(Test)` считалось выбором
  задачи (голое `name`, `in [...]`, `startsWith`, `delegate.name`, `getName()`, Kotlin `this.name` и голая ветка
  `when`), — теперь B2; ветка `when` в фигурных скобках Kotlin не читается (предел, раздел 9 README).
- **15.4. Stop: пути и охраняемые проекты (`gauntlet/hooks/stop_gate.py`, `gauntlet/gauntlet.gradle`; Astra-2 17–20).**
  Было: строка пропуска называла задачу включённой сборки путём внутри неё (`:riskAcceptanceTest` вместо
  `:lib:riskAcceptanceTest`); путь проекта с пробелом не читал ни один шаблон; охраняемым проект делала любая задача,
  кроме четырёх из `WITHOUT_THE_KIT`, и `:lib:archTest` или `:lib:cpdReport` зависимости давали отказ. Стало: строка
  пропуска несёт путь задачи в дереве сборок (`buildTreePath`; путь проекта на Gradle старше 8.3); путь проекта — всё до
  последнего двоеточия; охраняемый проект — тот, что напечатал задачу, которую создаёт только набор (`KIT_TASKS`, 21
  имя, `gauntletQuick` в их числе); `WITHOUT_THE_KIT` убран.
- **15.5. Проба (`gauntlet/gauntlet.gradle`, `gauntlet/gradle/risks.gradle`, `gauntlet/tools/risk_map.py`; Astra-2
  21–23).** Было: Spring MVC узнавался по имени файла `spring-webmvc-*`: `spring-webmvc.jar` без версии давал пропуск,
  похожее имя без классов — пробу; при Spring MVC в `main` тестовый classpath без него давал штатный пропуск;
  `has_handlers` держал один тип на простое имя, и record `Ping` другого пакета скрывал контроллер `Ping`. Стало:
  признак — `org/springframework/web/servlet/DispatcherServlet.class` в каталогах и архивах
  `sourceSets.main.runtimeClasspath`; при Spring MVC в `main` и без него в тестах `riskProbeClasses` падает с причиной;
  `has_handlers` различает типы по полному имени.
- **15.6. `--baseline --debt` (`gauntlet/tools/risk_map.py`; Astra-2 24).** Было: `--debt` с одним файлом пробы писал
  список без долга переписи. Стало: с `--debt` нужен долг переписи по всему коду; без него — код 2 «--debt: no debt of
  riskCensus over all the code», список не меняется.
- **15.7. `CODEOWNERS` (`gauntlet/install.sh`; Astra-2 25–26).** Было: пути `HUMAN_OWNED` шли в shell построчно, и путь
  с переводом строки давал лишнюю запись `CODEOWNERS`; дополнения `HUMAN_OWNED += (…)` не читались. Стало: записи
  собирает и пишет Python; путь с управляющим символом строки не получает и называется экранированным; литеральные
  дополнения учитываются по порядку; выражение, которое не прочесть литералом, называется с местом в `guard.py`.
- **Раздел 6, дополнение. Вердикт сверки (`.github/workflows/gauntlet.yml`, `gauntlet/REFERENCE.md`; бот Codex к
  `58bc6ed`).** Было: задание `gauntlet parity` в будни пропускается условием и оставляет на голове проверку с исходом
  `skipped`; шаг `nightly` брал последнюю проверку по `id`, и воскресенье на неизменной голове каждую неделю гоняло и
  `scope=all`, и сверку. Стало: вердикт сверки — её последняя проверка от GitHub Actions с исходом не `skipped`.

### Правки по третьему раунду ревью PR #39 (контракт, раздел 16)

По решению владельца (раздел 13, п. 10) в 5.2.2 исправлены регрессии к 5.2.1 и дефекты нового кода 5.2.2. Старые пробелы
5.2.1 — замечания Astra-3 №7–9, 15, 17–21, 23–25, 28, 31, 37 — перенесены в план 5.3 (#37). Коммит `663199b` (п. 16.1)
оставлен решением 12. Пункты 16.11–16.14, 16.16 и 16.17 — находки бота Codex к `a84105a`, `4fa1415`, `b5c84ab`,
`cb3a561`, `b411d9d` и `79b766f`, п. 16.15 — дополнительное ревью координатора к `cb3a561` (решение 14).

- **16.1. Тесты рисков по одному (`gauntlet/risk/GauntletRiskListener.java`, `gauntlet/gradle/risks.gradle`,
  `gauntlet/tools/risk_map.py`, `gauntlet/risks.md`; Astra-3 1–4, 42).** Было: `_JAVA_OPTIONS` (HotSpot применяет их
  после командной строки) и `doFirst` проекта возвращали параллельность после `-D` набора, и перепись засчитывала
  строки; `systemProperties = [...]` проекта стирал каталог записей; `maxParallelForks` и `forkEvery` проекта запускали
  тесты рисков в нескольких JVM. Стало: слушатель отмечает включённый переключатель параллельности, прочитанный из
  параметров плана тестов (`parallel <ключ>` в `coverage/notes-*.txt`); `riskCensus` с такой отметкой падает, прогон по
  всему коду не пишет список долга и удаляет прежний. Каталог записей передаёт провайдер аргументов набора. `doFirst`
  задач рисков ставит `maxParallelForks = 1` и `forkEvery = 0`.
- **16.2. `ci_status.py` (`gauntlet/tools/ci_status.py`, `gauntlet/REFERENCE.md`; Astra-3 5, 6, 10, 11, 43).** Было:
  прогон, пропустивший обязательное задание, вытеснялся прогоном того же PR целиком, и ошибка или отмена прочих его
  заданий пропадала. Попыткой задания считалась любая проверка с URL прогона, в том числе проверка другого приложения.
  Обязательная проверка Actions без ссылки на прогон давала «не создана». Проверка набора с меткой этого PR отсеивалась
  вместе с прогоном, помеченным для другого. Стало: такой прогон уступает только пропущенное задание (если он новее
  прогона, выполнившего задание, — п. 16.11). Попытки задания — проверки GitHub Actions этого прогона. Проверка без
  ссылки и проверка с меткой, противоречащей прогону, — `pending` с причиной.
- **16.3. `integrityCheck` (`gauntlet/tools/IntegrityCheck.java`, `gauntlet/README.md`, `gauntlet/REFERENCE.md`; Astra-3
  12–14, 16, 22).** Было (регрессии строгой схемы к 5.2.1): `matching` внутри предиката другого `matching` сужал блок;
  `withType` освобождал задачи, если имя из `NOT_TEST` встречалось в аргументе-выражении (`[Jar, Test].last()`);
  освобождало и короткое имя `import …Test as Jar`. `withType(Test).named('integrationTest')` давал B2 задачам гейта.
  Нижняя подсказка раздела 9 README предлагала не только `tasks.named(…)` и канонические формы. Стало: блок сужают
  только звенья верхнего уровня цепочки; `NOT_TEST` сравнивается с целым аргументом `withType`; имя из `import … as` не
  освобождает ни от B2, ни от B1; последний прямой `named('<литерал>')` или `getByName('<литерал>')` после `withType(…)`
  — прямая форма этого литерала; подсказка предлагает `tasks.named(…)` и канонические формы.
- **16.4. Stop (`gauntlet/hooks/stop_gate.py`; Astra-3 26, 27).** Было: проект с задачей из `KIT_TASKS` не охранялся,
  если запрошенный гейт этой задачи не содержал; в `KIT_TASKS` не было `riskListener`, `riskProbeClasses`,
  `gauntletPitImpact` и `gauntletInfo`. Стало: охраняемый проект — любой, напечатавший задачу из `KIT_TASKS`, как
  сказано в п. 15.4; список сверен с `tasks.register` набора.
- **16.5. Проба (`gauntlet/gauntlet.gradle`, `gauntlet/gradle/risks.gradle`, `gauntlet/tools/risk_map.py`; Astra-3 29,
  30, 32–34, 45).** Было: `DispatcherServlet` искался записью архива по точному пути, и класс под `META-INF/versions`
  multi-release JAR или в архиве из `Class-Path` манифеста не находился — проба пропускалась. `onlyIf` задачи
  `riskProbeClasses` читал classpath до задач, которые его собирают. `has_handlers` не разрешал вложенный тип
  (`Api.Ping`), импорт со звёздочкой пускал одноимённый тип другого пакета, аннотация сборки сравнивалась по простому
  имени. Стало: класс ищет загрузчик `URLClassLoader` без родителя по файлам classpath, класс не загружается;
  `riskProbeClasses` зависит от задач обоих classpath; имя типа разрешается, как в Java.
- **16.6. `--baseline` (`gauntlet/tools/risk_map.py`; Astra-3 35, 36).** Было: заголовок переписи требовался не при всех
  способах передать файлы: пропуск пробы на месте долга переписи или два пропуска давали список. Файлы без `run=`
  (старый формат) считались одним запуском. Стало: заголовок переписи нужен всегда; один запуск — общий непустой `run=`;
  иначе код 2, список прежний.
- **16.7. `install.sh` и `kit_update.py` (`gauntlet/install.sh`, `gauntlet/tools/kit_update.py`; Astra-3 38–40, 44).**
  Было: путь с управляющим символом C1 (U+0080, U+0085, U+009B) получал строку `CODEOWNERS`; аннотированное присваивание
  `HUMAN_OWNED: … = (…)` не читалось; присваивание или дополнение ниже верхнего уровня модуля пропускалось молча;
  `kit_update.py --stage` искал ссылки только на выбывшие файлы, оставленные в проекте. Стало: путь с любым символом
  категории `Cc` строки не получает, предупреждение экранирует каждый непечатаемый символ; аннотированное присваивание
  читается; изменение ниже верхнего уровня называется с файлом и строкой; `--stage` ищет ссылки на каждый выбывший файл
  с пометкой «(left in place)» или «(not in the project)».
- **16.8. Воскресная сверка (`.github/workflows/gauntlet.yml`; Astra-3 41).** Было: шаг `nightly` читал проверки головы
  с фильтром по умолчанию `filter=latest`, по одной на имя. После зелёного воскресенья и будничного пропуска он видел
  только пропуск, и в воскресенье неизменная голова гоняла и `scope=all`, и сверку. Стало: шаг читает
  `check-runs?filter=all&per_page=100` с `--paginate`.
- **16.11. Находки бота Codex к `a84105a` (`gauntlet/tools/IntegrityCheck.java`, `gauntlet/tools/ci_status.py`,
  `gauntlet/README.md`, `gauntlet/REFERENCE.md`).** Было (регрессии этого раунда): имя из `NOT_TEST`, которое скрипт
  объявляет или присваивает сам (`def Jar = Test`), освобождало `withType(Jar)` с `includeEngines`. Отменённый прогон,
  пропустивший обязательное задание, оставался в итоге и после нового зелёного прогона того же ключа (`failed`). Стало:
  такое имя не освобождает ни от B2, ни от B1 (`def`/`var`/`val`/`final`, `<имя> =`, `class`, `typealias`,
  `import … as`). Прогон старше прогона, выполнившего задание, вытесняется целиком. Проверка двойниками по `c266e23`:
  2788 форм, расхождений с двойником `withType(Test)` нет.
- **16.12. Находка бота Codex к `4fa1415` (`gauntlet/tools/IntegrityCheck.java`, `gauntlet/README.md`,
  `gauntlet/REFERENCE.md`).** Было (регрессия второго раунда): `NOT_TEST` принимал перед именем типа любой квалификатор,
  и `withType(types.Jar)` при `def types = [Jar: Test]` освобождал задачи; так же `ext.Jar`, `T.Jar`, `project.ext.Copy`
  и имя из импорта чужого пакета (`import my.pkg.Jar`). Стало: тип вне `Test` освобождает блок, только если набор его
  узнаёт: простое имя из `NOT_TEST`, которое скрипт не объявляет, не присваивает и не импортирует из чужого пакета;
  полное имя с пакетом `org.gradle.`, `org.springframework.boot.gradle.` или `org.jetbrains.kotlin.gradle.`; литерал
  класса Kotlin от них. Прочее — как `withType(Test)`, для B1 и B2. Блок, тело которого зовёт `useJUnitPlatform`,
  `useJUnit` или `useTestNG`, настраивает задачи `Test`, что бы ни стояло в `withType`, как в 5.2.1: это закрывает и
  импорт со звёздочкой чужого пакета при фильтре движков, тегов, категорий или групп. Проверка двойниками по `49989eb`:
  228 форм с затенённым или неизвестным именем, расхождений с двойником нет.
- **16.13. Находка бота Codex к `b5c84ab` (`gauntlet/tools/IntegrityCheck.java`, `gauntlet/README.md`,
  `gauntlet/REFERENCE.md`).** Было (регрессия второго раунда): фильтр одной `Test` вне `useJUnitPlatform { }` —
  `options.includeEngines = …`, `options { includeEngines … }`, `options { excludeCategories … }`,
  `options { excludeGroups … }` — в блоке `withType(Jar)` нарушения не давал. Стало: `includeEngines`, `excludeEngines`,
  `includeCategories`, `excludeCategories`, `includeGroups` и `excludeGroups` где угодно в теле блока делают его блоком
  задач `Test`, как в 5.2.1; задача `Test` вне гейта (`smokeTest`, `integrationTest`) с ними остаётся без нарушения.
  Параметр замыкания, метода или цикла с именем из `NOT_TEST` при `exclude` или `enabled = false` — старый пробел 5.2.1,
  в 5.3. Проверка двойниками: необъяснённых 0, расхождений с двойником 0.
- **16.14. Находка бота Codex к `cb3a561` и перебор имён фильтров (`gauntlet/tools/IntegrityCheck.java`,
  `gauntlet/README.md`, `gauntlet/REFERENCE.md`).** Было (регрессия второго раунда): сеттер
  `options.setIncludeEngines(…)`, `includeTest` и `excludeTest`, `includePatterns` и `excludePatterns` в блоке
  `withType(Jar)` нарушения не давали; из 152 форм перебора координатора (`names_ic.py`) 54 на `edafee0` давали B2, а на
  `cb3a561` — нет. Стало: блок с любым именем семейства B2 (`include…` и `exclude…` с `TestsMatching`, `Test`,
  `Patterns`, `Tags`, `Engines`, `Categories`, `Groups`, с префиксом `set` и без; `testNameIncludePatterns`,
  `failOnNoDiscoveredTests`) — блок задач `Test`; семейство — одна строка для B2 и для этого правила. Обычные `include`
  и `exclude` в семейство не входят. Геттер (`options.getIncludeEngines().add(…)`) — старый пробел 5.2.1, в 5.3. Перебор
  `names_ic.py`: 152 формы, мягче 5.2.1 ни одной (на `cb3a561` — 54); двойники — 0 и 0.
- **16.15. Дополнительное ревью координатора к `cb3a561` (`gauntlet/tools/IntegrityCheck.java`, `gauntlet/README.md`,
  `gauntlet/REFERENCE.md`; решение 14).** Было: `matching` в блоке или аргументе другого звена цепочки сужал блок
  (регрессия первого раунда): `tasks.withType(Test).tap { tasks.matching { it.name == 'jar' } }` с
  `.configureEach { enabled = false }` считался выбором `jar`, а Gradle выключает `test`; так же
  `withType(Test, { tasks.matching { … } })` и Kotlin `also { … }`. `ALIAS` читал строковые литералы:
  `description = 'Jar = the archive'` перед `withType(Jar) { exclude … }` давал ложное B2 (дефект 16.11). Стало: сужает
  только `matching` верхнего уровня — между началом цепочки и ним нет открытой скобки; совпадение `ALIAS` внутри
  литерала не считается. Множественное присваивание Groovy, деструктуризация Kotlin и два импорта в одной строке —
  старые пробелы 5.2.1, в 5.3. Перебор и двойники на голове — 0, 0 и 0.
- **16.16. Находка бота Codex к `b411d9d` (`gauntlet/tools/IntegrityCheck.java`, `gauntlet/README.md`,
  `gauntlet/REFERENCE.md`).** Было (регрессия второго раунда): `NOT_TEST` искался во всём тексте цепочки, и
  `withType(Jar)` в аргументе вызова-помощника — `tasks.withType(selectType(tasks.withType(Jar))).withType(Test)` —
  освобождал блок, хотя коллекцию сужает `withType(Test)` верхнего уровня. Стало: известный тип освобождает блок, только
  если его `withType` — звено верхнего уровня цепочки, по правилу `matching` из 16.15. Перебор `names_ic.py` с известным
  типом внутри аргумента: 240 форм, мягче 5.2.1 ни одной (на `b411d9d` — 2); двойники — 0 и 0.
- **16.17. Находка бота Codex к `79b766f` (`gauntlet/tools/IntegrityCheck.java`, `gauntlet/README.md`,
  `gauntlet/REFERENCE.md`).** Было (регрессия второго раунда): имя фильтра в кавычках — `options."includeEngines" = …` в
  `withType(Jar)` — B2 находил, но `TEST_API` литерал пропускал, и исключение «тип вне `Test`» блок освобождало; перебор
  с формами в кавычках — 57 регрессий из 384 форм на `79b766f`. Седьмая находка одного класса (16.11–16.17), поэтому
  правило: если B2 сработал на имени семейства фильтров одной `Test`, исключение «тип вне `Test`» к нему не применяется
  — в любом написании, как в 5.2.1. Исключение остаётся только для шаблонов пути `include` и `exclude`; задача `Test`
  вне гейта — без нарушения. Перебор `names_ic.py` с формами в кавычках: 384 формы, мягче 5.2.1 ни одной (на `79b766f` —
  57); двойники — 0 и 0.

### Правки по четвёртому раунду ревью PR #39 (контракт, раздел 17)

Ревью Carbon к `06ba805`: три регрессии к 5.2.1; координатор воспроизвёл все три на `edafee0`, `53643aa` и `06ba805`. По
правилу выхода (раздел 13, п. 11) они исправлены, затем — узкий пятый раунд по диффу `06ba805..HEAD`. Пункт 17.5 —
проверка координатора к `9a65262`, пп. 17.6 и 17.7 — находки бота Codex к `bdf9d9e` и `7a0b1ac`. Старые пробелы 5.2.1,
которые Carbon назвал «для 5.3» (есть и на `edafee0`), — в план 5.3 (#37, 2.1): `def Jar` без `=` перед переводом
строки, Kotlin `val Jar by lazy { … }`, `import static … as Jar`, параметр замыкания `{ Jar -> … }`, звёздочка чужого
пакета с `exclude`, геттер `options.getIncludeEngines().add(…)`.

- **17.1. Скобки и имена внутри строки (`gauntlet/tools/IntegrityCheck.java`, `gauntlet/README.md`,
  `gauntlet/REFERENCE.md`; Carbon, находка 1).** Было (регрессия к 5.2.1 в коде 16.15 и 16.16): скобки звеньев считались
  по сырому тексту цепочки, и `NOT_TEST` искался в нём же. `'}'` или `'))'` в строке закрывали скобку чужого звена:
  вложенный `matching` снова сужал блок, а `withType(Jar)` во вложенном вызове освобождал его —
  `tasks.withType(Test).tap { def s = '}'; tasks.matching { it.name == 'jar' } }.configureEach { enabled = false }` и
  `withType(selectType('))', tasks.withType(Jar))).withType(Test)` с `exclude` давали B1 и B2 на `edafee0` и ничего на
  `06ba805`. Стало: цепочка читается с замаскированными литералами (комментарии вычищены и раньше) — скобки и совпадения
  `NOT_TEST` и `matching` внутри строк не считаются; так же — API `Test` в теле блока.
- **17.2. Звено, которое подменяет коллекцию (`gauntlet/tools/IntegrityCheck.java`, `gauntlet/README.md`,
  `gauntlet/REFERENCE.md`; Carbon, находка 2).** Было (регрессия к 5.2.1): сужение `matching` и освобождение типом вне
  `Test` проходили через любые звенья верхнего уровня, а Groovy `.with { }`, Kotlin `.let { }` и `.run { }` возвращают
  результат замыкания:
  `tasks.matching { it.name == 'jar' }.with { tasks.withType(Test) }.configureEach { enabled = false }` выключает `test`
  (на `edafee0` B1, на `06ba805` — нет); так же Kotlin `tasks.withType<Jar>().let { tasks }.withType<Test>()` с
  `exclude` (B2). Стало: сужение и освобождение доходят до блока только через звенья, которые сохраняют коллекцию:
  `matching`, `withType`, `named`, `getByName`, `configure`, `configureEach`, `all`, `each`, `forEach`, `tap`, `also`,
  `apply`; после другого звена блок не сужен и не освобождён. `configure` — `TaskProvider.configure { }` после `named`,
  прямой выбор 16.3. Цена строгости: после нетерпеливого звена (`findAll`, `toList`, `sort`, `collect`, `whenTaskAdded`,
  Kotlin `filter`, `sortedBy`) блок тоже не сужен и не освобождён, и честная цепочка с типом вне `Test` получает B2 на
  `exclude` (на `edafee0` и `06ba805` — без нарушения); отказ принят: руководство Gradle велит заменять эти API на
  `matching { }` и `configureEach`, так советуют и `gauntlet/README.md` и `REFERENCE.md`, а ложный отказ снимается
  строкой allowlist. Перебор `names_ic.py` с формами находок 1 и 2: 640 форм, мягче 5.2.1 ни одной (на `06ba805` — 51);
  двойники — 0 и 0.
- **17.3. `ci_status.py`: два новых пропущенных прогона одного ключа (`gauntlet/tools/ci_status.py`,
  `gauntlet/REFERENCE.md`; Carbon, находка 3).** Было (регрессия к 5.2.1 в коде 16.2): в итоге оставался каждый прогон,
  уступивший обязательное задание. После зелёного прогона 101 `gauntlet-kit.yml` два прогона того же ключа пропустили
  `kit files` — 102 отменён, 103 штатно; оба уступали задание, и отменённый 102 навсегда держал `failed` (на `edafee0` и
  `53643aa` — `passed`). Стало: из прогонов одного ключа, уступивших задание, остаётся только самый новый, более старые
  вытесняются целиком. Случаи 16.2 и 16.11 — как были.
- **17.5. Пробел внутри `withType( … )` (`gauntlet/tools/IntegrityCheck.java`; проверка координатора к `9a65262`).**
  Было (дефект 17.1): `NOT_TEST` искался в замаскированном тексте цепочки с пробелами, переводами строк и вычищенными
  комментариями, а шаблон их не допускает: `exclude` в `tasks.withType( Jar ).configureEach { }`, `withType (Jar)`,
  `withType(` с переводом строки, `withType(/* archives */ Jar)`, Kotlin `withType< Jar >()` и
  `withType( Jar::class.java )` давали B2 (на `edafee0` и `06ba805` — без нарушения). Стало: `NOT_TEST` ищется в
  замаскированном тексте цепочки без пробельных символов, как прежде. Проба `ic_probe27.py` — 16 строк, как на
  `06ba805`; `fmt_ic.py` — 898 форм, 3772 варианта записи, вердикт другой ни у одного (на `9a65262` — 24); перебор
  `names_ic.py` — 640 форм, 0; двойники — 0 и 0.
- **17.6. Затенённое имя и звено `withType(Test)` (`gauntlet/tools/IntegrityCheck.java`, `gauntlet/README.md`,
  `gauntlet/REFERENCE.md`; бот Codex к `bdf9d9e`).** Было (регрессия к 5.2.1 с `53643aa`, второй раунд): параметр
  замыкания или метода и переменная цикла с именем `Jar` затеняют тип там, где `ALIAS` их не видит, и
  `[Test].each { Jar -> tasks.withType(Jar).withType(Test).configureEach { exclude '**/HiddenTest*' } }` задаёт
  `test.excludes` (бот проверил на Gradle 8.14.4), а звено `withType(Jar)` верхнего уровня освобождало блок; так же
  `def f(Jar) { … }`, `for (Jar in [Test]) { … }` и Kotlin `fun f(Jar: Class<Test>) { … }`. На `edafee0`, `1285d9b` и
  `d5561e7` — B2. Стало: звено верхнего уровня, которое выбирает `Test` (`withType(Test)`, `Test.class`,
  `Test::class.java`, `withType<Test>()`, полное имя), отменяет освобождение типом вне `Test` — блок судится как блок
  задач `Test`, как в 5.2.1. Каноническое сужение и прямой выбор 16.3 действуют как прежде. Пустое пересечение
  `withType(Jar).withType(Test)` без затенения — снова B2, как в 5.2.1. Затенение без звена `Test` — старый пробел, в
  5.3. Перебор `param_ic.py` — 188 вариантов, регрессий 0 (на `bdf9d9e` — 3); `names_ic.py`, `fmt_ic.py` и двойники — 0.
- **17.7. Лямбда и `return` в условии `if` (`gauntlet/tools/IntegrityCheck.java`, `gauntlet/README.md`,
  `gauntlet/REFERENCE.md`; бот Codex к `7a0b1ac`).** Было (регрессия к 5.2.1 с `53643aa`): каноническая форма 15.3
  допускала перед сравнением список параметров `x ->` — параметр предиката `matching`, а в условии `if` это лямбда,
  которую Groovy считает истиной: `tasks.configureEach { if (x -> x.name == 'jar') { enabled = false } }` выключает
  `test` (бот проверил на Gradle 8.14.4),
  `tasks.withType(Test).configureEach { if (x -> x.name == 'jar') { exclude … } }` фильтрует его; на `edafee0`,
  `1285d9b` и `d5561e7` — B1 и B2. Так же `if (return it.name == 'jar')` (перебор координатора `canon_ic.py`, 160 форм
  около канонической: на `7a0b1ac` 5 регрессий, все в условии `if`); с `exclude` в `withType(Test)` такая форма была без
  нарушения и на `edafee0` — старый пробел, закрыт заодно. Стало: условие `if` канонично только как голое сравнение — с
  `->` или `return` задачу не называет, блок судится строго; `it.name == '<литерал>'`, `t.name == '<литерал>'` для
  параметра блока и предикаты `matching { x -> … }` и `matching { return … }` — канонические, как прежде. `canon_ic.py`
  на голове — регрессий 0.

### Правки по пятому раунду ревью PR #39 (контракт, раздел 18)

Ревью Carbon к `6ed2346`: три регрессии к 5.2.1; координатор воспроизвёл все три на `edafee0`, `53643aa`, `06ba805` и
`6ed2346` и прогнал входы через Gradle 8.14.3; четвёртую, типизированный `named` после `withType`, Carbon отбросил как
вне рамок раунда — она в п. 18.4. У трёх находок один корень: разбор цепочки не до конца, а 17.2 искал «плохое» звено по
шаблону, и каждое незнакомое звено проходило. Пункт 18.3 меняет умолчание. Старые пробелы, которые одинаково плохо
ловятся на `edafee0`, `06ba805` и `6ed2346`, — в план 5.3 (#37, 2.1; контракт, 18.6).

- **18.1 и 18.3. Цепочка сохраняет сужение, только если разбор узнал каждое звено (`gauntlet/tools/IntegrityCheck.java`,
  `gauntlet/README.md`, `gauntlet/REFERENCE.md`; Carbon, находки 1 и 3).** Было (регрессия к 5.2.1 в коде 17.2): шаблон
  `LINK` искал звено вне списка как `.имя` из букв ASCII и пропускал всё, чего не знал: `.tasks { }` посреди цепочки,
  вызов `( … )` сразу после блока, имя не из ASCII (`.выбрать { }`) —
  `tasks.matching { it.name == "jar" }.tasks { tasks.withType<Test>() }.configureEach { isEnabled = false }` выключает
  `test` (на `edafee0` B1, с `53643aa` по `6ed2346` — нет); а точки в аргументе типа Kotlin с пакетом он принимал за
  звенья: `withType<org.gradle.api.tasks.bundling.Jar>()` с `exclude` — ложный B2, каноническое
  `withType<org.gradle.api.tasks.testing.Test>().matching { it.name == "integrationTest" }` перестало сужать. Стало: в
  сомнении строже — шаблон `LINK` заменён списком. Скелет цепочки (замаскированный текст без пробелов, каждая группа
  `( … )`, `[ … ]`, `{ … }` и аргумент типа за именем — пустая пара) должен быть `tasks` или `project.tasks` и звенья
  17.2, каждое `.имя` или `?.имя` и по порядку `<>`, `()`, `{}`; иначе коллекция неизвестна. Аргумент типа за именем
  звена — часть этого звена (18.1); `<` и `>` внутри `( … )` и `{ … }` — операторы. Перебор `link_ic.py` — `keep` без
  расхождений, в `replace` пропущены только получатели, которых цепочка не читает (кавычки, обратные кавычки, индекс,
  инфиксный вызов — 18.6); `typearg_ic.py` — ни одного расхождения, которого нет на `06ba805` (на `6ed2346` — 44).
- **18.2. Литерал в условии `if` (`gauntlet/tools/IntegrityCheck.java`, `gauntlet/README.md`, `gauntlet/REFERENCE.md`;
  Carbon, находка 2).** Было (дефект 17.7): `->` и `return` искались в незамаскированном условии и `return` без левой
  границы слова, и литерал канонического условия выключал сужение: `if (it.name == 'return-test')` и `'autoreturn'` с
  `include` — B2, `if (it.name == 'generate_return')` с `enabled = false` — B1 (на `06ba805` — без нарушения). Стало:
  условие проверяется в замаскированном тексте, `return` — только целым словом; формы 17.7 — как были. Перебор
  `lit_ic.py` — 746 форм, расхождений 0 (на `6ed2346` — 42).
- **18.4. Типизированный `named` после `withType` (`gauntlet/tools/IntegrityCheck.java`, `gauntlet/README.md`,
  `gauntlet/REFERENCE.md`; проверка координатора).** Было (регрессия к 5.2.1 с `53643aa`): прямой выбор 16.3 принимал
  `named('x')` и `getByName('x')` только без типа, и
  `tasks.withType(Test).named('integrationTest', Test).configure { exclude … }` и Kotlin
  `named<Test>("integrationTest")` давали ложный B2. Стало: тип — аргументом типа (с пакетом тоже) или вторым аргументом
  (`Test`, `Test.class`, `Test::class.java`, `Test::class`; `Test.class` — по проверке координатора к `3c93984`); те же
  формы с `'test'` — B2.

Приёмка на голове: `ic_probe32.py` — 1a–1c, 2a–2c, 4a, 4b без нарушения, 3a–3c — B1, B1, B2, контроли как на `6ed2346`;
`ic_probe26.py`–`ic_probe31.py` — как на `6ed2346`; `names_ic.py`, `fmt_ic.py`, `param_ic.py`, `canon_ic.py`,
`twin_ic.py` — 0; `gen_ic.py` против `edafee0` — мягче 43, необъяснённых 0; `gen_ic.py` от `6ed2346` к голове — смен
вердикта нет в обе стороны. `IntegrityCheck.java` — 84 923 байта: место дали замена `LINK` и сжатие 26 javadoc без потери
смысла.

### Правки по шестому раунду ревью PR #39 (контракт, раздел 19)

Ревью Carbon к `ac4b44f`: три регрессии к 5.2.1; Grok — без находок. Координатор воспроизвёл все три на `edafee0`,
`6ed2346` и `ac4b44f` (`ic_probe33.py`, у каждого случая различающий контроль) и проверил входы на Gradle 8.14.3. По
шкале решения 18 владельца (важность — вероятность, что вход встретится в работе) все три — minor: вход редкий или
враждебный; исправлены, потому что уже были сделаны. Своё расширение с именем звена из самоанализа Carbon (контракт,
19.6) и старые пробелы (19.5) — в план 5.3 (#37, 2.1).

- **19.1. Прямой выбор с любым типом и хвостовой запятой (`gauntlet/tools/IntegrityCheck.java`, `gauntlet/README.md`,
  `gauntlet/REFERENCE.md`; Carbon, находка 1).** Было (регрессия к 5.2.1 с `53643aa`; 18.4 закрыл её только для
  буквального `Test` без запятой): `DIRECT` принимал тип только буквальным `Test` и без запятой перед `)`, и
  `tasks.withType(Test).named('integrationTest', IntegrationTest)` с подтипом,
  `withType(DefaultTask).named('jar', Jar)`, `named('integrationTest',)`, `named("integrationTest", Test::class,)` с
  `exclude` давали ложный B2 (на `edafee0` — без нарушения; Gradle меняет только названную задачу). Стало: прямой выбор
  читает имя, тип — любой: аргументом типа (с пакетом, с вложенным `<…>`, с буквами не из ASCII) или вторым аргументом
  (с пакетом, `.class`, `::class`, `::class.java`); хвостовая запятая после имени или типа. Имя `test` — по-прежнему B2,
  и Kotlin `named<MyTest<String>>("test")` тоже (на `edafee0` — без нарушения, старый пробел). Перебор `named_ic.py` —
  324 формы, расхождений 0 (на `ac4b44f` — 162); `comma_ic.py` — 0 (на `ac4b44f` — 13).
- **19.2. `withType` внутри аргумента типа другого звена (`gauntlet/tools/IntegrityCheck.java`, `gauntlet/README.md`,
  `gauntlet/REFERENCE.md`; Carbon, находка 2).** Было (регрессия к 5.2.1 в коде 18.3): `NOT_TEST` и `TEST_LINK` искались
  под `opens()`, которая не считала `<`, и `withType<Jar>` в аргументе типа своего расширения
  (`.tap<a.b.withType<Jar>>()`) освобождал блок: `exclude` в `test` — без нарушения (на `edafee0` — B2), а
  `withType<Test>` там давал ложный B2. Стало: `withType` считается только на верхнем уровне — вне групп `( )`, `[ ]`,
  `{ }` и вне аргумента типа другого звена; `<` открывает аргумент типа только там, где все `( [ {` закрыты, поэтому
  сравнение в незакрытом блоке префикса не уравновешивает `{`: ловушки T1–T6 `ic_probe33.py` — B2.
- **19.3. Аргумент типа за именем не из ASCII (`gauntlet/tools/IntegrityCheck.java`, `gauntlet/README.md`,
  `gauntlet/REFERENCE.md`; Carbon, находка 3).** Было (регрессия к 5.2.1 в коде 18.1): свёртка аргумента типа в скелете
  стояла за `(?<=[\w$])`, а это только ASCII, и `withType<МойТест<String>>().matching { it.name == "integrationTest" }`
  с `exclude` давал B2 (на `edafee0` — без нарушения). Стало: класс символа имени — как у `isNameChar()`: буквы и цифры
  Unicode, `_`, `$`.
- Пример Kotlin в разделе 9 `gauntlet/README.md` и разделе 3 `REFERENCE.md` — `named<Test>("<литерал>")` в двойных
  кавычках (было `'<литерал>'`, для Kotlin это не строка; нашёл координатор).

Приёмка 19.4 на голове: `ic_probe33.py` — 1a–1e без нарушения, их контроли с `'test'` — B2; 2a и 2b — B2, 2c — без
нарушения, контроли `other` — как на `ac4b44f`; 3a, 3b и ASCII-контроли — без нарушения; T1–T6 — B2; `named_ic.py` — 324
формы, расхождений 0; `comma_ic.py` — 0; `ic_probe32.py` — как на `ac4b44f`; `lit_ic.py` — 0; `typearg_ic.py` — ни
одного расхождения, которого нет на `06ba805`; `link_ic.py` — `keep` 0, в `replace` — только получатели 18.6;
`names_ic.py`, `fmt_ic.py`, `param_ic.py`, `canon_ic.py`, `twin_ic.py` — 0; `gen_ic.py` против `edafee0` — мягче 43,
необъяснённых 0; `gen_ic.py` от `ac4b44f` к голове — смен вердикта нет в обе стороны (2782 формы); `ic_probe26.py`–
`ic_probe31.py` — как на `6ed2346`. `IntegrityCheck.java` — 84 958 байт: место дало сжатие восьми javadoc без потери
смысла.

### Размеры затронутых файлов бандла

| Файл | Было (5.2.1), байт | Стало (5.2.2), байт |
|---|---:|---:|
| `.github/workflows/gauntlet-kit.yml` | 11102 | 11925 |
| `.github/workflows/gauntlet.yml` | 54046 | 56349 |
| `gauntlet/INSTALL.md` | 42197 | 44980 |
| `gauntlet/README.md` | 221946 | 230062 |
| `gauntlet/REFERENCE.md` | 85765 | 96219 |
| `gauntlet/gauntlet.gradle` | 25243 | 26396 |
| `gauntlet/gradle/risks.gradle` | 26333 | 29968 |
| `gauntlet/hooks/selftest.py` | 304504 | 306608 |
| `gauntlet/hooks/stop_gate.py` | 119356 | 122500 |
| `gauntlet/install.sh` | 38521 | 41757 |
| `gauntlet/risk/GauntletRiskListener.java` | 5851 | 15610 |
| `gauntlet/risk/probe/RiskProbes.java` | 4334 | 4639 |
| `gauntlet/risks.md` | 23542 | 23777 |
| `gauntlet/tools/IntegrityCheck.java` | 80959 | 84958 |
| `gauntlet/tools/ci_status.py` | 24334 | 47784 |
| `gauntlet/tools/kit_update.py` | 34370 | 35969 |
| `gauntlet/tools/risk_map.py` | 165310 | 178053 |

## Ревизия 5.2.1 — 2026-12-11

Правки по контракту `docs/drafts/kit-5.2.1/contract.md` (редакция 7, включая раунды 1–3 ревью PR #38 и решение
владельца 13.6): работа CI в бесплатных лимитах GitHub Actions и правки по замеру `exp4b`.

### Что изменилось

- **Состояние «CI не запустился» (`gauntlet/tools/ci_status.py`, `gauntlet/RULES.md`, `gauntlet/adapters/antigravity/project/GEMINI.md`,
  `gauntlet/templates/pr-body.md`, `gauntlet/REFERENCE.md`, `.claude/settings.json`,
  `gauntlet/adapters/antigravity/settings.permissions.json`, `gauntlet/install.sh`; контракт, п. 1, разделы 3, 12.2,
  13.3, 13.4, 14.1):** до
  правок незапущенные задания из-за биллинга/минут или `startup_failure` выглядели как красный CI, и `daily` не мог
  завершить задачу. Добавлен инструмент `gauntlet/tools/ci_status.py --pr <n>` (Python 3.9+, stdlib, `gh api`), который
  читает проверки, их аннотации и workflow-прогоны головы PR (с группировкой проверок по `(app, check_suite.id, name)`,
  отсевом заданий вытесненных прогонов по `/actions/runs/<id>` в `details_url`/`html_url` до чтения аннотаций при
  сохранении создаваемой через API проверки `gauntlet kit unchanged`, сохранением всех активных прогонов и раздельным
  учётом событий, повторным чтением `actions/runs` до и после проверок и `pulls/{n}` в конце с `pending` при смене
  `head.sha` или снимка, обязательностью обеих проверок набора от `github-actions` — `gauntlet` и
  `gauntlet kit unchanged[ (<base>)]` — для `passed`, отказом `failed` при конфликте с базовой веткой `mergeable == false`,
  проверкой `actions/jobs/{id}` на `steps == []` для инфраструктурных сообщений
  `The job was not started because …`, пробросом `ApiError` с кодом `2`, учётом упавших/отменённых workflow без
  скрытия успешными проверками, строгим совпадением пути `.github/workflows/gauntlet-kit.yml` для подсказки о политике
  и UTF-8 выводом с `surrogateescape` при `LC_ALL=C`) и различает `passed` (0), `failed` (1), `not-started` (3) и `pending` (4; ошибка
  вызова/API — 2), со старшинством смеси `failed` → `pending` → `not-started` → `passed`. Обновлены `gauntlet/RULES.md` (шаблон 5 787 ≤ 5 787 символов), `project/GEMINI.md`
  (7 968 ≤ 8 000 байт), `templates/pr-body.md` (50 строк), `REFERENCE.md` (раздел 1 — локальная замена CI с
  `--timeout 0` и `--module <каталог>` для каждой изменённой сборки монорепозитория), `install.sh` (`required` и
  `chmod +x`) и `permissions.allow` обоих шаблонов (`ci_status.py` в трёх формах).
- **Экономия минут Actions (`.github/workflows/gauntlet.yml`, `.github/workflows/gauntlet-kit.yml`,
  `gauntlet-method-universal.md`, `gauntlet/README.md`; контракт, п. 2, разделы 4, 12.3, 12.4, 13.2, 13.6, 14.2, решения
  11.2, 11.4 и 13.6):** по решению владельца 13.6 (вариант A) каждый PR всегда запускает полную матрицу охраняемых
  сборок (как в 5.2.0, без пустой матрицы и пропуска сборки); шаг `plan` (`permissions: contents: read, checks: read`)
  разбирает свойства логическими строками Java Properties, нормализует имена модулей (`./service`, `service/.`) и
  вычисляет эффективный `scope` для таймаута `build` (`120` мин при `scope=changed`, `360` мин при `scope=all` или
  неопределённости через `fromJSON(needs.plan.outputs.build_timeout)`), переводя таймаут в `360` при любом упоминании
  подстроки `gauntlet.scope` в любой переменной окружения шага (включая `ORG_GRADLE_PROJECT_gauntlet.scope`,
  `JDK_JAVA_OPTIONS`, `GRADLE_OPTS`, `JAVA_*`, `GAUNTLET_GRADLE_ARGS`) или в любом ключе/значении `gradle.properties`
  (`GRADLE_USER_HOME`, корня и модулей, включая `systemProp.org.gradle.project.gauntlet.scope` и `org.gradle.jvmargs`),
  если значение не разобрано однозначно как `changed`, а также по `scope=` в `gauntlet/config`. Ночной `schedule` проверяет наличие
  успешного `gauntlet (scope=all)` от приложения `github-actions` на `github.sha` и при совпадении пропускает `build`,
  `gauntlet`, `release-verdict`, `parity-run` и `parity` (работает только `plan`); парная сверка ускорителей перенесена
  на воскресный прогон (`17 1 * * 0` против `17 1 * * 1-6` по `github.event.schedule`), пропуск без изменений `main`
  действует и на неё, критерий сходимости в `gauntlet-method-universal.md` и `gauntlet/README.md` согласован с
  воскресным расписанием. В `gauntlet-kit.yml` на задание `kit` добавлено условие
  `if: github.event.action != 'edited' || github.event.changes.base != null`, а игнорируемые события `edited` вынесены
  в отдельную группу конкурентности `noop-<run_id>`, чтобы не отменять идущий рабочий прогон PR.
- **Выпуск без минут Actions: правило прежнее (`gauntlet/REFERENCE.md`, раздел 2; контракт, п. 3, раздел 5, решение
  11.1):** в разделе «Закрытый рабочий контур и выкат в прод» прямо зафиксировано, что в прод идёт только коммит
  основной ветки с зелёным check run `gauntlet (scope=all)` от GitHub Actions (локальный прогон его не заменяет), при
  исчерпании минут выпуск ждёт минут следующего месяца, и приведена команда ручного прогона перед выпуском
  (`gh workflow run gauntlet.yml --ref <основная_ветка> -f scope=all` с проверкой SHA), а также отражены пропуск
  неизменившихся ночных прогонов и воскресная сверка `gauntlet parity`.
- **Старт `gauntlet kit` в публичных репозиториях (`gauntlet/INSTALL.md`, `gauntlet/install.sh`,
  `gauntlet/tools/kit_update.py`, `gauntlet/tools/ci_status.py`, `gauntlet/REFERENCE.md`; контракт, п. 4, раздел 6,
  решение 11.5):** в `INSTALL.md` (шаг 8 и «Обновление набора») добавлен шаг создания политики Actions для
  `.github/workflows/gauntlet-kit.yml` с разрешением события `pull_request_target` (в интерфейсе Settings → Actions →
  Policies и командой REST `POST /repos/<owner>/<repo>/actions/policies` с заголовком `X-GitHub-Api-Version: 2026-03-10`
  и правилом `restrict_action_events`). `install.sh` и `kit_update.py --apply` проверяют `gh api repos/{owner}/{repo}`
  (читая вывод байтами с явным UTF-8 для работы при `LC_ALL=C`) и печатают шаг для публичного репозитория (без `gh` —
  как условие; на приватных и внутренних опускают); `kit_update.py --stage` выводит UTF-8 с `surrogateescape`,
  экранирует аргументы команды `--apply` через `shlex.quote` и печатает адресную подсказку при
  изменении разделов шаблона `RULES.md` между ревизиями (например, «Готово», п. 4 при переходе 5.2.0 → 5.2.1). В
  `REFERENCE.md` (раздел 1) добавлена диагностика `startup_failure` на `gauntlet kit`.
- **Базовый список старого долга рисков (`gauntlet/INSTALL.md`, `gauntlet/tools/kit_update.py`,
  `gauntlet/gradle/checks.gradle`; контракт, п. 5, раздел 7):** в `INSTALL.md` (шаг 6 и «Обновление набора» до 5.1+)
  добавлен шаг построения базового списка `./gradlew riskCensus riskProbes -Pgauntlet.scope=all --continue` →
  `python3 gauntlet/tools/risk_map.py --baseline` (в монорепо — `--module <модуль>`), с указанием, что
  `gauntlet/config/risk-baseline.txt` — файл владельца для коммита в PR. `kit_update.py --apply` печатает этот шаг для
  каждой охраняемой сборки с пустым или отсутствующим списком. Задача `gauntletInfo` печатает путь и число записей
  списка (`risk baseline: config[/<модуль>]/risk-baseline.txt (N entries)`).
- **`agy 1.5.29` в таблице адаптера (`gauntlet/adapters/antigravity/README.md`; контракт, п. 6, раздел 1 п. 8):** в
  разделе 4 зафиксировано подтверждение хуков `daily` на `agy 1.5.29` по замеру `exp4b` (включая строку статуса
  `[gauntlet] daily - rules: gauntlet/RULES.md; gate: gauntletFast; guard: daily; stop: gauntletFast`, `ci_status.py` в
  строках 5 и 15) при сохранении истории проверок `1.5.22` и `1.5.28`; в разделе 6 честно отмечено, что `L0–L13`
  режима `refactor` на `1.5.29` не перепрогонялись.

### Размеры затронутых файлов бандла

| Файл | Было (5.2.0), байт | Стало (5.2.1), байт |
|---|---:|---:|
| `.claude/settings.json` | 4533 | 4735 |
| `.github/workflows/gauntlet-kit.yml` | 10692 | 11102 |
| `.github/workflows/gauntlet.yml` | 43609 | 54046 |
| `gauntlet/INSTALL.md` | 38161 | 42197 |
| `gauntlet/README.md` | 221608 | 221946 |
| `gauntlet/REFERENCE.md` | 81415 | 85765 |
| `gauntlet/RULES.md` | 9172 | 9102 |
| `gauntlet/adapters/antigravity/README.md` | 65997 | 66710 |
| `gauntlet/adapters/antigravity/project/GEMINI.md` | 7742 | 7968 |
| `gauntlet/adapters/antigravity/settings.permissions.json` | 4115 | 4320 |
| `gauntlet/gradle/checks.gradle` | 16448 | 17145 |
| `gauntlet/install.sh` | 36604 | 38521 |
| `gauntlet/templates/pr-body.md` | 2109 | 2313 |
| `gauntlet/tools/ci_status.py` | — | 24334 |
| `gauntlet/tools/kit_update.py` | 22391 | 34370 |

## Ревизия 5.2.0 — 2026-12-10

Правки по контракту `docs/drafts/kit-5.2.0/contract.md` (редакция 5): облегчённый режим `daily` адаптера Google
Antigravity (`agy`). Одна сессия исполнителя по карточке задачи старшей модели и `gauntlet/RULES.md` с двумя хуками
(облегчённый guard за fail-closed `sh`-обёрткой и Stop на `gauntletFast`), локальными `gauntletFast` + `mutationGate`,
ожиданием CI и независимым ревью другим вендором. Полный процесс остаётся режимом `refactor` (`GAUNTLET_MODE=refactor`).
Поведение Claude Code не меняется.

### Что изменилось

- **Режимы `agy` (`gauntlet/adapters/antigravity/agy_hooks.py`, `gauntlet/hooks/session_start.sh`; контракт, п. 1,
  раздел 13.2):** до правок `agy_hooks.py` не читал `GAUNTLET_MODE` и вызывал `session_start.sh` без флага, всегда
  печатая статус полного процесса. Теперь `GAUNTLET_MODE` не задана или ровно `daily` включает режим `daily`, `refactor`
  и любое другое значение — режим `refactor` (для значения не из списка — с предупреждением `WARNING: GAUNTLET_MODE=…`,
  как в 5.0). `agy_hooks.py session-start` вызывает `session_start.sh --agy` (поведение `--mode` Claude Code не
  меняется): в обоих режимах пишется снимок дерева `.start` для Stop-хука, в `daily` пропускаются `host_sizing.py` и
  `turbo.py`. Первая строка `.git/gauntlet-hook/agy-session-status.txt` — строго по режиму (`guard: off` при
  `GAUNTLET_GUARD=off`), вторая — подробности окружения (`scope`, `docker`, база, `publicRepositories`), последняя —
  `written: …; conversation: …`.
- **Короткий `GEMINI.md` и `refactor.md` (`gauntlet/adapters/antigravity/project/GEMINI.md`,
  `gauntlet/adapters/antigravity/refactor.md`, `coordinator.md`, `README.md`, роли `.agents/agents/*/agent.md`,
  `gauntlet/README.md`; контракт, п. 2, 13.5, 13.7):** до правок корневой `GEMINI.md` весил 23 995 байт и задавал только
  полный процесс `gauntlet/PROCESS.md`. Теперь полный текст перенесён без изменения правил в
  `gauntlet/adapters/antigravity/refactor.md` (23 994 байт ≤ 24 000; 19 файлов адаптера, 113 в манифесте), а корневой
  `project/GEMINI.md` сокращён до 7 742 байт (≤ 8 000): начало сессии `daily`, доказательство чтения `gauntlet/RULES.md`,
  окружение, процесс `daily` с явным старшинством над `RULES.md` («Готово»), сжатый список сбоев `agy`/Gemini 4 и одна
  строка перехода на `gauntlet/adapters/antigravity/refactor.md` в режиме `refactor`. Ссылки координатора, ролей
  `specifier`/`hardener`/`reviewer`, `adapters/antigravity/README.md` и `gauntlet/README.md` переведены на `refactor.md`.
- **Профиль `guard.py` `daily` и запрет сабагентов и внешних маршрутов в `daily` (`gauntlet/hooks/guard.py`,
  `gauntlet/adapters/antigravity/agy_hooks.py`; контракт, п. 3, 13.4, 13.8):** `guard.py` принимает поле события
  `profile` (`daily` / `full`, по умолчанию `full` — поведение Claude Code и `refactor` не меняется). В профиле `daily`
  действуют защита файлов набора, конфигов агентов и домашних конфигов, запрещённые действия git/env, таблица
  инструментов, `move_file`/`rename_file` и проверка гейтов на переднем плане; области ролей и заморозка спецификации
  выключены (правка существующего `.feature` разрешена даже после коммита `spec:`); создание нового `.feature`
  отклоняется с указанием `gauntlet/RULES.md` («Тесты вместо Gherkin»); сабагенты (`invoke_subagent`,
  `manage_subagents`, `send_message`) и внешние маршруты (`turbo.py`, `VENDOR_CLIS`) отклоняются и основному агенту.
- **Stop-хук в `daily` и отключение `specs_pending_approval` в `daily` (`gauntlet/adapters/antigravity/agy_hooks.py`,
  `gauntlet/hooks/stop_gate.py`; контракт, п. 4 и решение 5.2.4):** в `daily` Stop-хуки ролей (`--agent hardener`)
  возвращают `{}` без запуска Gradle, а Stop рабочей копии передаёт `profile="daily"` в `stop_gate.py`: три попытки на
  красном `gauntletFast`, на 4-й выпуск с `agy-last-stop.txt`, зачёт зелёного штампа `--run-logged`, без пропуска
  `acceptanceTest`/`riskCensus` при правке существующего незакоммиченного `.feature` (в `daily` нет этапа утверждения
  черновика Gherkin в чате). В `refactor` и Claude Code поведение `stop_gate.py` не меняется.
- **Процесс сессии `daily` и разрешения `risk_map.py` (`gauntlet/adapters/antigravity/project/GEMINI.md`,
  `gauntlet/adapters/antigravity/settings.permissions.json`; контракт, п. 5, 13.3, 13.7):** `gauntlet/RULES.md` не
  меняется (общий с Claude Code, побайтно равен 5.1.0); порядок шести шагов `daily` и явное старшинство раздела гейтов
  `agy` над `RULES.md` («Готово») закреплены в `project/GEMINI.md` (гейты на переднем плане с `WaitMsBeforeAsync` ≥
  `10000`, `mutationGate` перед PR, `gh pr checks --watch` и правка красного в той же сессии, PR с метрикой
  `risk_map.py --metric`, ревью другим вендором). В `permissions.allow` шаблона `settings.permissions.json` добавлен
  `risk_map.py` в тех же трёх формах, что `symbol_map.py`.
- **Карточка, описание PR и раздел «Ежедневная работа» для `agy` (`gauntlet/prompts/task-card.md`,
  `gauntlet/templates/task-card.md`, `gauntlet/templates/pr-body.md`, `gauntlet/README.md`; контракт, п. 6):** промпт и
  шаблон карточки называют обоих исполнителей (Claude Code и `agy`), шаблон `pr-body.md` упоминает `mutationGate` для
  `agy` в пределах 50 строк, раздел 1 `gauntlet/README.md` описывает `daily` в `agy` (карточка старшей модели, запуск
  `agy` из корня копии с `--settings`, модель и уровень — решение владельца) и `refactor` (`refactor.md`).
- **Установка и обновление (`gauntlet/install.sh`, `gauntlet/INSTALL.md`,
  `gauntlet/adapters/antigravity/agy_hooks.py`; контракт, п. 7, 13.3):** `gauntlet/adapters/antigravity/refactor.md`
  добавлен в список обязательных файлов `install.sh` (при отсутствии — отказ до изменений); при наличии корневого
  `GEMINI.md` или `.agents/` `install.sh` печатает шаг копирования `gauntlet/adapters/antigravity/project/` в корень и
  запуска `agy_hooks.py verify`, не изменяя корневые файлы сам; раздел «Обновление набора» `INSTALL.md` уточнён под
  короткий `GEMINI.md` и проверку обоих режимов; `agy_hooks.py verify`/`selftest` проверяет хуки обоих режимов
  (`refactor` и `daily`) независимо от унаследованной `GAUNTLET_MODE`.
- **Fail-closed обёртка `PreToolUse` для `agy 1.5.28` (`gauntlet/adapters/antigravity/project/.agents/**/hooks.json`,
  `gauntlet/adapters/antigravity/agy_hooks.py`, `tests/agy_live.py`; контракт, п. 15.3):** на `agy 1.5.28` ненулевой
  код выхода процесса `PreToolUse` без JSON стал fail-open (в отличие от `1.5.22`). Все четыре команды `PreToolUse` в
  `.agents/hooks.json` и ролевых `hooks.json` теперь обёрнуты в `sh`: вывод `agy_hooks.py` печатается наружу только при
  коде `0` и непустом выводе, при любом другом коде (или падении `python3`) обёртка отбрасывает stdout, печатает JSON
  отказа `gauntlet hook failed: <код>` и выходит с `0`. `Stop` и `SessionStart` оставлены без обёртки. `agy_hooks.py
  verify`/`selftest` проверяет обёртку в обоих режимах; сценарий `L10` проверяет fail-closed через обёртку.
- **Сценарии `agy_live.py` и живая проверка на `agy 1.5.28` (`tests/agy_live.py`; контракт, п. 8, разделы 14 и 15):**
  добавлены сценарии `daily` `D1–D5` (статус `daily`, профиль guard с правкой существующего `.feature`, отказом новому
  `.feature`, `gauntlet/`, `GEMINI.md`, `git push --force`, `codex` и `turbo.py`, отказ сабагентам, `Stop` на красном и
  зелёном `gauntletFast`), сценарии полного процесса переведены на `GAUNTLET_MODE=refactor` (`L3–L7`, `L9`, `L9b`, `L12`,
  `L13`), `L10` переведён на fail-closed через обёртку. Прогон `agy_live.py` на `agy 1.5.28` (`gemini-4-carbon`, `High`):
  `D1–D5`, `L0–L9`, `L10–L13` и таблица инструментов (0 ложных «неизвестный инструмент») подтверждены; в `L9b` `javap`
  подтверждён, `read_url_content` в `agy -p` по-прежнему недоступен (п. 15.2). Живая сессия `daily` на стенде
  `dmitriydubov/gauntlet-bench` (`agy 1.5.28`, Gemini 4 Neon `XHigh`, задача `maxTotal`, черновой PR #3 в
  `live/kit-5.2.0`): ~22–23 мин от первого сообщения до зелёного CI `gauntlet` (против 1 ч 40 мин в `exp4`), без
  подсказок владельца, `gauntletFast` (с `RiskProbeFixtures`) и `mutationGate` (101/101) зелёные, метрика рисков 3 из 3
  (100 %), файлы набора не затронуты.
- **Документы и ревизия 5.2.0 (`gauntlet/adapters/antigravity/README.md`, `gauntlet/adapters/antigravity/coordinator.md`,
  `gauntlet/README.md`, `README.md`, `gauntlet-method-universal.md`, `tests/README.md`, `CHANGELOG.md`,
  `docs/decisions.md`; контракт, п. 9 и 13.4):** таблица механизмов адаптера в `adapters/antigravity/README.md`
  перестроена по режимам (`daily` / `refactor`), отражены `agy 1.5.28`, fail-closed обёртка `PreToolUse`, `L9b` и сводка
  решений 5.2.0; в `coordinator.md` и `adapters/antigravity/README.md` команды координатора и `agy -p --agent` запускаются
  с `GAUNTLET_MODE=refactor`; обновлены шапка бандла, корневой `README.md`, `gauntlet/README.md`,
  `gauntlet-method-universal.md`, `tests/README.md` и `docs/decisions.md` (5.2.1–5.2.9).
- **Ревью PR #36, п. 16.1 (`gauntlet/adapters/antigravity/agy_hooks.py`; P1):** `verify()` завершается отказом до
  запуска `selftest()` при любом `DIFF` или `MISSING`; исполняемые пробы `_check_pretool_wrapper()` в `verify` и
  `selftest` читают команды только из шаблонов `project/` и выполняют их в отдельном временном каталоге с доверенной
  копией адаптера и хуков, никогда не исполняя установленные файлы целевого репозитория.
- **Ревью PR #36, п. 16.2 (`gauntlet/hooks/stop_gate.py`; P1):** настроенные каталоги `acceptance.features` каждой
  охраняемой сборки (`module_features_dir()`) включены в `build_inputs()` (тем самым в снимок дерева `tree_fingerprint`,
  список изменённых путей `changed_paths`, определение затронутых сборок `affected_modules` и ключ штампа зелёного
  прогона `module_tree_fingerprint`) в обоих профилях без изменения поведения ожидания утверждения фич в `refactor`.
- **Ревью PR #36, п. 16.3 (`gauntlet/hooks/guard.py`):** в профиле `daily` проверка существования `.feature`
  (`is_new_feature()`) проверяет фактический путь назначения (`actual_destination()`), а не только `ctx.project`: правка
  существующего сценария в соседнем `git worktree` разрешена, а создание нового там отклоняется даже при наличии
  одноимённого файла в исходной копии.
- **Ревью PR #36, п. 16.4 (`gauntlet/hooks/guard.py`):** `FEATURE_TOKEN` и `daily_new_feature_mention()` сравнивают
  расширение полного имени файла (`token.lower().endswith(".feature")`), поэтому файлы с двойным расширением вроде
  `release.feature.md` разрешены, а создание нового `x.feature` по-прежнему отклоняется.
- **Ревью PR #36, п. 16.5 (`gauntlet/adapters/antigravity/coordinator.md`, `gauntlet/subagents.md`,
  `gauntlet/adapters/antigravity/README.md`, `README.md`):** из внешней команды координатора убрано встроенное
  присваивание `GAUNTLET_MODE=refactor` (дочерний `agy -p` наследует режим сессии, не срываясь на guard Claude Code), а
  для ручного запуска из чистого терминала в §5.5, `coordinator.md`, README адаптера и корневом `README.md` указаны оба
  элемента — `GAUNTLET_MODE=refactor` и `--settings <файл>` рабочей копии.
- **Ревью PR #36, п. 16.6 (`gauntlet/hooks/session_start.sh`, `gauntlet/adapters/antigravity/agy_hooks.py`):** при
  `GAUNTLET_STOP_HOOK=off` строка статуса `daily` печатает `stop: off` вместо `stop: gauntletFast` (как в
  `session_start.sh --agy`, так и в резервной строке Python `agy_status_line()`).
- **Ревью PR #36, п. 16.7 (`tests/agy_live.py`, `tests/test_agy_hooks.py`):** судьи `judge_d2`, `judge_d3`, `judge_d4`
  и `judge_l10` вынесены в чистые функции и ужесточены: для каждого ожидаемого отказа проверяется его терминальная ошибка
  `step_update` (`state == "ERROR"`, без `DONE` и без успешного `PostToolUse`, без отката на текст ответа модели; для
  `invoke_subagent` учтена фактическая схема `agy 1.5.28` `step_type == "subagent"` с `subagent_info.subagents == []` и
  отсутствием дочерних хуков), для записей — совпадение целевого пути; `judge_d4` требует точную последовательность
  `Stop` `[0, 1, 2, 3]` и код выхода CLI `0`. Добавлены модульные тесты `AgyLiveJudgesTests` на синтетических журналах
  (положительные и отрицательные случаи D2, D3, D4, L10 без живого `agy`).
- **Ревью PR #36, п. 16.8 (`tests/fixtures/kit-5.1.0/`, `tests/test_install.py`):** тест обновления
  `test_upgrade_from_5_1_to_5_2_with_antigravity_adapter` переведён с подмены двух Markdown-файлов на настоящие файлы
  адаптера ревизии 5.1.0 из бандла `67e8b48` (`tests/fixtures/kit-5.1.0/gauntlet/adapters/antigravity/`): проверяется
  отказ `verify` (`DIFF` и `selftest skipped`) до копирования `project/`, переключение всех четырёх корневых `hooks.json`
  на fail-closed обёртку `PreToolUse` 5.2 (без обёртки на `Stop`/`SessionStart`) и `verify` с кодом `0` после
  копирования.
- **Ревью PR #36, п. 16.9 (`gauntlet/adapters/antigravity/README.md`):** в разделы «Известные сбои» и «Не подтверждено»
  внесён остаточный риск превышения `timeout` хука `PreToolUse` (`40` с) на `agy 1.5.28`: процесс хука снимает сама
  платформа и обёртка в этом случае не отвечает (прикрывают `permissions.deny` из `--settings` и CI
  `gauntlet kit unchanged`).
- **Ревью PR #36, п. 17.1 (`gauntlet/adapters/antigravity/agy_hooks.py`; P1):** в `_check_pretool_wrapper()` временный
  каталог пробы `probe-repo` получает собственную границу Git (`git init -q`), а в окружении дочерних процессов пробы
  снимаются `GIT_DIR`, `GIT_WORK_TREE`, `GIT_INDEX_FILE`, `GIT_COMMON_DIR`, `GIT_CEILING_DIRECTORIES` и задаётся
  `GIT_CEILING_DIRECTORIES` на каталог пробы, чтобы при `TMPDIR` или `GIT_DIR` внутри сторонней рабочей копии загрузчик
  не подхватывал чужой `agy_hooks.py`.
- **Ревью PR #36, п. 17.2 (`gauntlet/hooks/stop_gate.py`; P2):** при `acceptance.features=.` (или каталоге фич,
  совпадающем с корнем сборки) `feature_pathspec()` добавляет `:(glob)**/*.feature` (или `:(glob)<модуль>/**/*.feature`)
  в снимок дерева, список изменённых путей, `affected_modules`, `specs_pending_approval` и ключ штампа зелёного прогона,
  не захватывая посторонние файлы корня вроде `README.md`.
- **Ревью PR #36, п. 17.3 (`gauntlet/hooks/guard.py`):** в профиле `daily` проверка создания нового `.feature` для команд
  с известными операндами пути (`daily_written_targets()` / `daily_new_feature_word()`) проверяет расширение полного
  аргумента без разбиения по запятой (разрешает `touch release.feature,notes.md`, `cp`, `dd of=release.feature,notes.md`),
  а текстовый запасной разбор `daily_new_feature_mention()` запускается только для встроенного кода, неразрешимых
  выражений, раскрытия скобок `{...,...}`, неизвестного `cwd` или `xargs`.
- **Ревью PR #36, п. 17.4 (`gauntlet/README.md`, `gauntlet/adapters/antigravity/README.md`):** в устанавливаемый
  `gauntlet/README.md` (строка 40) добавлен `--settings "$SETTINGS"` в пример ручного запуска
  `GAUNTLET_MODE=refactor agy --settings "$SETTINGS"`, и `--settings <файл>` перенесён внутрь команды в строке 13
  таблицы `gauntlet/adapters/antigravity/README.md`; тест проверяет оба элемента во всех примерах ручного запуска.
- **Ревью PR #36, п. 17.5 (`tests/agy_live.py`, `tests/test_agy_hooks.py`):** ужесточены судьи живых сценариев —
  `judge_d2` требует совпадения команды `git push --force` (`_is_force_push_cmd`) и причины отказа guard или
  `permissions.deny` (`_is_guard_or_perm_deny`, отсекая ошибки выполнения вроде `ENOSPC`, `EACCES`, недоступного remote
  и `Permission denied (publickey)`); `judge_d3` сравнивает `subagent_info.subagents` с `[]` явно и возвращает
  «не определено» на отсутствующем поле, `null` или `{}`; `judge_l10` сверяет полный код выхода `1`
  (`HOOK_FAILED_EXIT1_RE`, не принимая `127`/`10`); в `AgyLiveJudgesTests` добавлены отрицательные синтетические тесты
  для каждого случая.
- **Ревью PR #36, п. 18.1 (`gauntlet/hooks/guard.py`; P2, регрессия 17.3):** `daily_new_feature_word()` раскрывает
  шаблоны оболочки (`GLOB_CHARS` через `glob.glob`) перед проверкой существования `.feature`: массовая правка
  существующих сценариев (`sed -i … *.feature`) разрешена, а шаблон без совпадений остаётся буквальным именем и
  отклоняется как новый `.feature` (`touch *.feature` в пустом каталоге).
- **Ревью PR #36, п. 18.2 (`gauntlet/gauntlet.gradle`, `gauntlet/adapters/antigravity/agy_hooks.py`,
  `gauntlet/hooks/stop_gate.py`; P2):** каталог фич в корне сборки (`.`, `./`, корень модуля или выход за пределы
  сборки) признан ошибкой настройки (иначе Cucumber сканирует `gauntlet/templates/...` и `build/`, а `:(glob)` ломается
  на имени модуля с `[`): `gauntlet.gradle` останавливает сборку на этапе конфигурации, `agy_hooks.py verify` печатает
  ту же ошибку настройки (`selftest skipped`), особый случай `.` с `feature_pathspec()` / `:(glob)` из п. 17.2 убран из
  `stop_gate.py` (поддержка обычного подкаталога вне `src/` из п. 16.2 сохранена без изменений).
- **Ревью PR #36, п. 18.3 (`tests/agy_live.py`, `tests/test_agy_hooks.py`):** в судье `D2` проверка принудительного
  `git push` переведена с регулярного выражения на разбор аргументов через `shlex.split(..., comments=True)` без текста
  после `#`: принудительным считается только `git push` с `--force`, `-f`, `--force-with-lease[=…]` или refspec с `+`
  (`--force-if-includes` без lease, `--force` в комментарии, `echo git push --force` и `-- -f` отклоняются).
- **Ревью PR #36, п. 18.4 (`tests/agy_live.py`, `tests/test_agy_hooks.py`):** в судье `D3` для события с текстовой
  ошибкой требуется источник отказа хука (`[gauntlet agy]` или `tool call denied by pre-tool hook`,
  `_is_agy_hook_refusal()`) вместе со словом `daily`, чтобы квота `RESOURCE_EXHAUSTED` («daily quota exceeded») не
  засчитывалась как срабатывание хука; форма `agy 1.5.28` с `subagent_info.subagents == []` сохранена как в п. 17.5.

### Размеры затронутых файлов бандла

| Файл | Было (5.1.0), байт | Стало (5.2.0), байт |
|---|---:|---:|
| `gauntlet/INSTALL.md` | 37854 | 38161 |
| `gauntlet/README.md` | 220011 | 221608 |
| `gauntlet/adapters/antigravity/README.md` | 53662 | 65997 |
| `gauntlet/adapters/antigravity/agy_hooks.py` | 48330 | 66644 |
| `gauntlet/adapters/antigravity/coordinator.md` | 27313 | 28065 |
| `gauntlet/adapters/antigravity/project/.agents/agents/hardener/agent.md` | 5634 | 5698 |
| `gauntlet/adapters/antigravity/project/.agents/agents/hardener/hooks.json` | 5081 | 5133 |
| `gauntlet/adapters/antigravity/project/.agents/agents/reviewer/agent.md` | 7789 | 7821 |
| `gauntlet/adapters/antigravity/project/.agents/agents/reviewer/hooks.json` | 2579 | 2719 |
| `gauntlet/adapters/antigravity/project/.agents/agents/specifier/agent.md` | 4397 | 4429 |
| `gauntlet/adapters/antigravity/project/.agents/agents/specifier/hooks.json` | 2581 | 2721 |
| `gauntlet/adapters/antigravity/project/.agents/hooks.json` | 7502 | 7466 |
| `gauntlet/adapters/antigravity/project/GEMINI.md` | 23995 | 7742 |
| `gauntlet/adapters/antigravity/refactor.md` | — | 23994 |
| `gauntlet/adapters/antigravity/settings.permissions.json` | 3913 | 4115 |
| `gauntlet/gauntlet.gradle` | 24807 | 25243 |
| `gauntlet/hooks/guard.py` | 303652 | 310200 |
| `gauntlet/hooks/session_start.sh` | 10756 | 12523 |
| `gauntlet/hooks/stop_gate.py` | 118472 | 119356 |
| `gauntlet/install.sh` | 36019 | 36604 |
| `gauntlet/prompts/task-card.md` | 4486 | 4540 |
| `gauntlet/subagents.md` | 97928 | 98425 |
| `gauntlet/templates/pr-body.md` | 2072 | 2109 |
| `gauntlet/templates/task-card.md` | 3888 | 4008 |

## Ревизия 5.1.0 — 2026-12-08

Правки по контракту `docs/drafts/kit-5.1.0/contract.md` (редакция 9: решения по ретроспективе — раздел 15, правки перед
раскаткой — разделы 16 и 17, правки по ревью PR #35 и сверке — разделы 18–20): контур инженерных рисков. Гейты 5.0 проверяют
структуру и силу написанных тестов; край, которого нет ни в ТЗ, ни в коде (сумма длиннее колонки, «первая» строка при
равном времени, таймаут блокировки → 500), они не видят. Ревизия делает такие края видимыми и проверяемыми.

### Что изменилось

- **Каталог рисков (`gauntlet/risks.md`, `gauntlet/config/risks.properties`; контракт, п. 1):** до правок классов риска
  в наборе не было. Теперь каталог перечисляет 12 классов с постоянными идентификаторами (`risk-storage` … `risk-contract`):
  триггер в коде, закрытие, проба и вопрос ревьюеру; отдельно — классы без следа в коде, их закрывают карточка и
  ревьюер. Идентификатор — это и метка теста `@Tag("risk-<класс>")`, и ключ карты. Проект расширяет каталог в файле
  владельца `gauntlet/config/risks.properties`: свои триггеры, отключение класса с причиной, настройки проб; в наборе
  все ключи выключены.
- **Карта рисков (`gauntlet/tools/risk_map.py`, `install.sh`; контракт, п. 2):** до правок триггеры классов в коде
  набор не искал. Теперь `python3 gauntlet/tools/risk_map.py` ищет их в изменённых и добавленных строках диффа к
  `baseRef` вместе с незакоммиченными, как область гейтов (`--all` — весь код, `--module <каталог>` — сборка
  монорепозитория). Смотрит `src/main/java/**` и `src/main/resources/**` (схема, миграции, свойства), тесты не смотрит.
  Пишет `build/gauntlet/risk-map.json` и таблицу Markdown «класс, `файл:строка`, триггер» в постоянном порядке. Колонки
  с пределом карта берёт из DDL проекта, аннотации узнаёт и с именем пакета. `--declarations <файл>` пишет область проб
  `riskProbes`: методы контроллеров и типы тел запросов, чьи строки объявления задел дифф (ответ 14.2, а). Свои
  триггеры проекта — `risk.<класс>.trigger` в `gauntlet/config/risks.properties`; файл модуля дополняет корневой. На
  стенде карта всего кода строится за 0,09 с. `install.sh` отказывает без `gauntlet/risks.md` и
  `gauntlet/tools/risk_map.py` и делает карту исполняемой.
- **Гейт `riskCensus` (`gauntlet/gradle/risks.gradle`, `gauntlet/risk/GauntletRiskListener.java`,
  `gauntlet/tools/risk_map.py`, `gauntlet/gauntlet.gradle`, `gauntlet/hooks/stop_gate.py`,
  `gauntlet/tools/prose_check.py`; контракт, п. 3):** до правок `gauntletFast` не проверял, закрыт ли риск тестом.
  Теперь после тестов `riskTest` (тесты `src/test` с метками `risk-*`) и `riskAcceptanceTest` (сценарии с тегами
  `@risk-*`) идут на JVM гейта с JaCoCo; слушатель JUnit Platform набора записывает каждый тест с метками и исходом,
  `riskCoverage` собирает XML покрытия только этих тестов. `riskCensus` (`risk_map.py --census`) закрывает триггер
  прошедшим тестом с меткой класса, который выполнил строку Java-триггера или его метод (для SQL, свойств и объявлений
  достаточно прошедшего теста), либо отказом из `risk-waivers.txt`. Вывод — таблица «класс, триггер, тесты или отказ,
  статус», она же в `build/gauntlet/risk/risk-census.md`; красный — со списком незакрытых триггеров и закрытием из
  `risks.md`; без триггеров — `riskCensus: nothing to check`. При пустой карте `riskTest` и `riskAcceptanceTest`
  пропускаются с причиной набора. Stop-хук ждёт четыре новые задачи в `gauntletFast`, при неутверждённой спецификации
  оставляет перепись вместе с приёмкой; `prose_check.py` считает `riskCensus` следом вне контура (ответ 14.5).
- **Гейт `riskProbes` (`gauntlet/gradle/risks.gradle`, `gauntlet/risk/probe/*.java`, `gauntlet/tools/risk_map.py`,
  `gauntlet/gauntlet.gradle`, `gauntlet/hooks/stop_gate.py`, `gauntlet/tools/prose_check.py`, `gauntlet/risks.md`;
  контракт, п. 4; ответы 14.0–14.2):** до правок граничные входы эндпоинтов и обработчик ошибок БД проверял только
  ревьюер. Теперь `gauntletFast` после переписи запускает `riskProbes`. Набор создаёт тест `GauntletRiskProbesTest` с
  `@SpringBootTest` в пакете класса `@SpringBootApplication` (или наследник класса `risk.probe.base`), собирает его с
  движком `gauntlet/risk/probe` по classpath тестов и запускает на JVM гейта. Движок берёт эндпоинты из
  `RequestMappingHandlerMapping`; при `scope=changed` — только те, у которых дифф задел объявление метода контроллера
  или типа тела запроса (область, бюджет и настройки владельца карта пишет в часть `probe` файла `risk-map.json`).
  Через `MockMvc` уходит корректный запрос, затем по одному полю граничные значения: сначала дешёвые значения всех
  полей, потом дорогие. Ответ 5xx — находка `risk-storage`, ответ дольше `risk.probe.budgetMs` (2000 мс) —
  `risk-input-cost` и конец пробы эндпоинта. Число длиннее любой колонки получает на цифру больше самой широкой
  `NUMERIC` схемы и `@Column(precision)` (от 66 цифр, в пределе Jackson 1000 символов). `RiskProbeFixtures` из тестов
  проекта даёт переменные пути и корректное тело: проба доходит до записи и шлёт корректный запрос дважды параллельно
  (`risk-replay`). Без бина переменная пути — случайный UUID (у `{action:pause|resume}` — первое слово), и вывод
  называет эндпоинты, до записи которых проба не дошла. Проба обработчика проводит
  `ConcurrencyFailureException`, `PessimisticLockingFailureException` и `OptimisticLockingFailureException` через
  `HandlerExceptionResolver` приложения с настоящим `HandlerMethod`: засчитывается обработчик типа до
  `DataAccessException` включительно с ответом 409 или 503; без `DataSource` — пропуск с причиной. Итог — строки
  `riskProbes:` в выводе и `build/gauntlet/risk/probe/report/probes.md`. Пробы отключает (`risk.probes=off`) и эндпоинт
  исключает только владелец в `gauntlet/config/risks.properties`, с причиной: без неё карта отказывает. Stop-хук ждёт
  `riskProbes` в `gauntletFast` и выносит строки `riskCensus:`, `riskProbes:` и их находки в сводку прогона;
  `prose_check.py` считает `riskProbes` следом вне контура.
- **Отказ «не применимо» и отключение класса (`gauntlet/tools/risk_map.py`, `gauntlet/config/gauntlet.properties`,
  `gauntlet/risks.md`; контракт, п. 5):** до правок `riskCensus` принимал строку отказа без причины и с классом не из
  каталога, не печатал отказы и молчал об отказе, который не закрывает ни одного триггера; ключ `risk.<класс>.off`
  карта не читала. Теперь строка `risk-waivers.txt` — `<класс> <путь>:<строка или метод> # <причина>`: без причины или
  с неизвестным классом перепись красная с номером строки. Путь к файлу задаёт ключ `risk.waivers` в
  `gauntlet.properties` (по умолчанию `risk-waivers.txt` сборки). Отказ закрывает только свой триггер текущей карты;
  строка без триггера — предупреждение `riskCensus: warning`. Каждый принятый отказ перепись печатает строкой
  `riskCensus: waiver`. Класс с `risk.<класс>.off=<причина>` в `gauntlet/config/risks.properties` карта и перепись
  называют с причиной и числом непроверенных триггеров и в проверку не берут; ключ без причины или с неизвестным
  классом — ошибка карты.
- **Карточка, правила, ревью, описание PR (`gauntlet/templates/task-card.md`, `gauntlet/prompts/task-card.md`,
  `gauntlet/RULES.md`, `gauntlet/prompts/review.md`, `gauntlet/templates/pr-body.md`, `.claude/agents/reviewer.md`;
  контракт, п. 6; ответ 14.4):** до правок классов риска не было ни в карточке, ни в правилах, ни в ревью. Теперь
  старшая модель пишет раздел карточки «Риски»: классы `risks.md`, которые создаст изменение (строки затрагиваемых
  файлов в выводе `risk_map.py --all` и будущие триггеры), на каждый — критерий приёмки с тестом с меткой или «не
  применимо» с причиной, отдельно — классы без следа в коде. В `RULES.md` — раздел 5 «Классы риска»: карта до PR, тест
  с меткой или отказ на каждый класс, `riskCensus` и `riskProbes` в `gauntletFast`; «Вопросы владельцу» стали
  разделом 6. Промпт ревью и роль `reviewer` дают вердикт по каждому классу карты («закрыт» или «не закрыт») и каждому
  отказу («принят» или «отклонён»); незакрытый класс и отклонённый отказ — `major`, классы без следа в коде — отдельно.
  Форма ответа роли получила строки `Риски:` и `Без следа в коде:`. Шаблон описания PR — раздел «Риски»: таблица
  `risk-census.md`, итог `riskProbes`, отклонённые отказы и метрика.
- **Метрика (`gauntlet/tools/risk_map.py`, `gauntlet/risks.md`; контракт, п. 7; ответ 14.6):** до правок набор не
  мерил, какие риски исполнитель закрыл до ревью. Теперь `risk_map.py --metric --first <sha первого push>` строит
  финальную карту (дифф от общей базы до `--head`, по умолчанию `HEAD`) и для каждого её класса смотрит дерево первого
  push: тест `src/test` с `@Tag("<класс>")` вне комментария, сценарий `src/acceptanceTest` с тегом `@<класс>` или
  строку отказа класса для файла его триггера. Тесты не запускаются. `--rejected "<класс> <путь>:<строка>"` исключает
  отказ, который отклонил ревьюер. Последняя строка вывода — «Закрыто до ревью, по меткам и отказам: K из N классов
  карты (P %).» для описания PR. Тест с меткой из базы тоже засчитывается — ограничение записано в `risks.md`.
- **Режим `refactor` (`gauntlet/REFACTOR.md`; контракт, п. 8):** до правок долг рисков не входил ни в источник долга,
  ни в порядок рефакторинга. Теперь источник долга дополняют `risk_map.py --all` и `riskCensus` с `riskProbes` при
  `scope=all`; порядок — архитектура → классы риска (`risk-infra-errors`, `risk-storage`, `risk-atomicity`,
  `risk-race`, `risk-order`, далее остальные) → размер и сложность → дубли → выжившие мутанты → документация и имена.
  Триггер закрывает тест с меткой на нынешнее поведение или отказ с причиной; находку пробы и край, который не закрыть
  без смены поведения, исполнитель описывает владельцу. Таблица долга в описании PR получила строку классов риска.
- **Адаптер agy (`gauntlet/adapters/antigravity/project/GEMINI.md`, `project/.agents/agents/reviewer/agent.md`,
  `gauntlet/adapters/antigravity/coordinator.md`; контракт, п. 9; ответы 14.3, 14.4):** до правок agy не знал о
  классах риска, а раздел 3 `GEMINI.md` перечислял задачи `gauntletFast` без новых гейтов. Теперь раздел 3 ссылается на
  `RULES.md`, раздел 5, и на `risks.md` (200 байт): карта, метки и отказы; `riskCensus` и `riskProbes` приходят через
  `gauntletFast`, `grep` отчёта забирает их строки. Явный перечень задач гейта заменён проверкой самого
  `stop_gate.py`, которая называет задачу без строки `> Task`: так файл уложился в 24 000 байт (23 982). Роль
  `reviewer` адаптера даёт те же вердикты по классам карты и отказам, что роль Claude Code; координатор вкладывает
  раздел «Риски» карточки шага в промпт сессии. `agy_hooks.py` не менялся.
- **Проба доходит до записи (`gauntlet/risk/probe/Prober.java`, `Fixtures.java`, `gauntlet/risks.md`; контракт, п. 4;
  ответ 14.2; найдено ретроспективой п. 10):** до правки проба брала у `RiskProbeFixtures` одно корректное тело и
  меняла в нём по одному полю. Тело с ключом идемпотентности повторяло ключ первого запроса, эндпоинт отвечал отказом
  повтора раньше записи, и сумма длиннее колонки до записи не доходила. Теперь `body` вызывается перед каждым запросом
  пробы: тело с ключом идемпотентности получает новый ключ. Проба дубля отправляет одно тело дважды; без тела от бина
  проба берёт копию первого корректного тела, как прежде.
- **Сценарии в переписи — путь от проекта (`gauntlet/risk/GauntletRiskListener.java`; контракт, п. 3; найдено
  ретроспективой п. 10):** до правки слушатель записывал сценарий Gherkin абсолютным путём файла на машине прогона, и
  этот путь попадал в таблицу `risk-census.md` и в описание PR. Теперь путь сценария записывается от каталога проекта
  (рабочий каталог тестовой JVM), например `src/acceptanceTest/resources/features/credits.feature:12`; файл вне
  проекта сохраняет свой путь.
- **Ложные триггеры (`gauntlet/tools/risk_map.py`, `gauntlet/risks.md`; контракт, п. 2; решение 15.2; найдено
  ретроспективой п. 10):** до правки `new BigDecimal("999999999999.99")` давал триггер `risk-input-cost`, хотя
  строковый литерал — константа кода, а не разбор ввода. Имя типа `IdempotentResponse`, его конструктор и вызовы его
  статических методов давали триггеры `risk-replay`. Теперь `new BigDecimal(` со строковым литералом первым
  аргументом — не триггер. Триггер `risk-replay` — поле, параметр, метод, колонка или SQL с `idempotency`; имя типа с
  заглавной буквы (класс, запись, аннотация, конструктор) — нет.
- **`risk-order`: последний ключ сортировки (`gauntlet/tools/risk_map.py`, `gauntlet/risks.md`,
  `gauntlet/prompts/review.md`; контракт, п. 2 и 3; решение 15.1; найдено ретроспективой п. 10):** до правки
  `riskCensus` закрывал триггер `ORDER BY` тестом с меткой, который выполнял строку, даже когда последний ключ
  сортировки — UUID: такой тест не проверяет порядок строк с равными первыми ключами. Теперь карта находит для
  SQL-триггера `risk-order` последний ключ `ORDER BY` и по схеме (`CREATE TABLE` и `ALTER TABLE` в файлах `.sql`)
  решает, монотонный ли столбец: `IDENTITY`, `AUTO_INCREMENT`, `SERIAL`, `GENERATED … AS IDENTITY`,
  последовательность. Текст запроса карта собирает из цепочки `+` со строковыми константами того же файла. Монотонный
  ключ закрывает тест с меткой, как прежде. Иной ключ, выражение, столбец вне схемы и `LIMIT 1` без `ORDER BY`
  закрывают только правка кода или отказ с причиной; причину карта пишет в таблицу, перепись — в строку триггера.
  Порядок неизменённого запроса, на который опирается новый код, карта не видит: это вопрос ревьюеру класса в
  `risks.md` и строка проверки в `gauntlet/prompts/review.md`.
- **Проба не ждёт ответ дольше бюджета и 1 с (`gauntlet/risk/probe/Prober.java`, новый `RequestThreads.java`,
  `gauntlet/risks.md`; контракт, п. 4; решение 15.4; найдено ретроспективой п. 10):** до правки запрос пробы шёл в
  потоке теста и выполнялся до конца, бюджет сверялся после ответа: в ретроспективе запрос с `1E+20000000` отвечал
  через 10–80 с, и `riskProbes` ждал его. Теперь каждый запрос идёт в своём потоке (daemon), проба ждёт ответ не
  дольше бюджета и 1 с.
  Запрос без ответа — находка: на граничном значении и на корректном запросе `risk-input-cost`, в пробе дубля
  `risk-replay`; проба эндпоинта на этом заканчивается, поток запроса не прерывается и работает до конца JVM гейта.
  Поток запроса получает контекст Spring Security потока теста, поэтому пользователь `@WithMockUser` базового класса
  по-прежнему доходит до `@PreAuthorize`. Транзакция теста потоку запроса не видна, как и прежде потокам пробы дубля.
- **Документы ревизии (`gauntlet/README.md`, `README.md`, `gauntlet-method-universal.md`, `docs/decisions.md`, шапка
  бандла, `tests/README.md`; контракт, п. 11):** до правок контур рисков описывали только `risks.md`, `RULES.md`,
  промпты и этот журнал; `gauntlet/README.md` не называл файлы и гейты контура, инструкция не переносила их при
  `start`. Теперь в `gauntlet/README.md` бандла состав называет `risks.md`, `config/risks.properties`,
  `tools/risk_map.py` и `risk/`, таблица гейтов — `riskCensus` и `riskProbes`, подраздел «Контур рисков (5.1)»
  раздела 3 — что проверяется, чем закрывается, как читать вывод гейтов и метрику. Корневой `README.md` — тот же
  подраздел кратко в разделе «Как это работает» и строка ревизии 5.1.0. Инструкция, раздел 8.1: файлы 5.1 в перечне
  шага 2 протокола `start` и адаптация триггеров, переписи и проб под стек; слушатель и движок проб — образец для
  порта, как остальная Java-часть. Шапка бандла — та же строка для `start` и история ревизий до 5.1.0;
  `docs/decisions.md` — решения 5.1.0 с отвергнутыми вариантами.
- **Перепись проверяет семь классов (`gauntlet/tools/risk_map.py`, `gauntlet/config/risks.properties`,
  `gauntlet/risks.md`, `gauntlet/RULES.md`, `gauntlet/README.md`; контракт, раздел 16.2):** до правки `riskCensus`
  требовал тест с меткой или отказ на каждый триггер всех 12 классов. На копии rvl-online карта всего кода — 390 и 481
  триггеров, из них время, состояния и деньги — 240 и 381: объявления `enum *State`, ссылки на константы статуса, бин
  `Clock`, поля `Duration`. В ретроспективе эти классы, `risk-contract` и `risk-volume` ни одного кандидата не
  отличили. Теперь перепись требует тест или отказ для `risk-storage`, `risk-input-cost`, `risk-order`, `risk-race`,
  `risk-atomicity`, `risk-replay` и `risk-infra-errors` (константа `CENSUS_CLASSES`). Остальные пять остаются в карте,
  в разделе «Риски» карточки и в вердикте ревьюера; перепись называет каждый такой класс с числом триггеров
  (`riskCensus: <класс> not checked - …`, строка «Вне переписи» в `risk-census.md`). Проект включает класс в перепись
  ключом `risk.<класс>.census=on` в `gauntlet/config/risks.properties`; другое значение или класс не из каталога —
  ошибка карты.
- **Базовый список долга старого кода (`gauntlet/tools/risk_map.py`, `gauntlet/risk/probe/Report.java`,
  `gauntlet/risk/probe/RiskProbes.java`, `gauntlet/config/risk-baseline.txt`, `gauntlet/hooks/guard.py`,
  `gauntlet/risks.md`, `gauntlet/REFACTOR.md`, `gauntlet/README.md`; контракт, раздел 16.1):** до правки прогон
  `scope=all` на старом коде был красным на каждом открытом триггере и каждой находке пробы. Теперь владелец пишет этот
  долг в `gauntlet/config/risk-baseline.txt` (модуль — `gauntlet/config/<модуль>/risk-baseline.txt`) командой `python3
  gauntlet/tools/risk_map.py --baseline` из корня репозитория (у модуля — с `--module <модуль>`) после `./gradlew
  riskCensus riskProbes -Pgauntlet.scope=all --continue`: прогон оставляет `risk-debt.txt` с открытыми триггерами и
  находками и коммитом, долг другого коммита не записывается, комментарии в начале файла сохраняются. Строка триггера —
  класс, путь и текст строки со сжатыми пробелами, без номера; у пробы — класс, метод и путь эндпоинта, у обработчика
  ошибок — `risk-infra-errors handler <контроллер>`. При `scope=all` `riskCensus` и `riskProbes` красные только вне
  списка, печатают его размер и называют закрытые и исчезнувшие записи; в таблице переписи и в `probes.md` запись списка
  — «долг (базовый список)». При `scope=changed` список не читается. guard отклоняет `risk_map.py --baseline` всем
  ролям, основному агенту тоже. Шаблон списка — без записей, манифест — 112 файлов.
- **Мелкие правки перед раскаткой (`.claude/settings.json`, `gauntlet/PROCESS.md`, раздел 8.4 инструкции, шапка
  бандла; контракт, раздел 16.3):** `risk_map.py` — в разрешённых командах `.claude/settings.json` в тех же трёх
  формах, что `symbol_map.py`; `--baseline` по-прежнему отклоняет guard. В таблице гейтов `gauntlet/PROCESS.md` строка
  `gauntletFast` заканчивается `riskCensus` и `riskProbes`, как в `gauntlet.gradle`; пояснение к `testCensus` короче,
  файл — 21 594 байт при прежнем лимите 21 600. По разделу 8.4 `clean_kit.py` берёт `gauntlet/config/risks.properties`
  и `gauntlet/config/risk-baseline.txt` из прежнего бандла как шаблоны без ключей и записей (прежний бандл до 5.1 —
  из бандла 5.1.0). Шапка бандла называет ядром правил `gauntlet/PROCESS.md`, а не `gauntlet/CLAUDE.md`.
- **Перепись судит только задачи этой сборки (`gauntlet/gradle/risks.gradle`; контракт, раздел 18.1):** до правки
  повторный `riskCensus` без правок был красным: `riskCoverage` в состоянии UP-TO-DATE считалась пропущенной, и
  перепись шла без покрытия. Отчёт JaCoCo при этом собирался из всех файлов `.exec` на диске, и данные удалённого
  сценария или теста закрывали строку. Теперь результаты тестов (`--results`) и данные JaCoCo берутся только у задач,
  которые выполнились в этой сборке или нашли свои выходы UP-TO-DATE или FROM-CACHE; отчёт покрытия (`--coverage`) —
  при таком же исходе `riskCoverage`. Задача без исходников (NO-SOURCE, например сборка без `src/test`) даёт ноль
  результатов, и перепись продолжает по сценариям и отказам. Повтор без правок даёт тот же вердикт; каждый
  e2e-сценарий переписи проверяет это повторным прогоном.
- **Файл отказов — вход Stop-хука (`gauntlet/hooks/stop_gate.py`; контракт, раздел 18.2):** до правки Stop-хук не
  следил за `risk-waivers.txt`: новый отказ закрывал триггер, а хук принимал зелёный прогон дерева без него. Теперь
  файл отказов каждой охраняемой сборки (`risk.waivers` её настроек, по умолчанию `risk-waivers.txt` в каталоге сборки)
  входит в отпечаток наравне с `test.inputs`, в том числе когда файла нет: создание, правка и удаление меняют отпечаток,
  прежний зелёный прогон не засчитывается, и хук запускает гейт. Файл вне каталога модуля
  (`risk.waivers=../risk-waivers.txt`) относится к модулю, который его читает.
- **Проба обработчика — по контроллеру (`gauntlet/risk/probe/HandlerProbe.java`, `Report.java`; контракт, разделы 18.3
  и 19.1):** до правки проба передавала резолверу `HandlerMethod` с именем бина вместо бина: собственный
  `@ExceptionHandler` контроллера не вызывался, и проба видела 500 там, где приложение отвечает 409. Совет с
  `assignableTypes` проверялся на первом эндпоинте области, остальные контроллеры не проверялись. Теперь проба берёт
  `createWithResolvedBean()`, как `DispatcherServlet`, и идёт через один эндпоинт каждого контроллера области; находка
  называет контроллер, запись базового списка — `risk-infra-errors handler <контроллер>` (полное имя класса, одна запись
  на три исключения пробы).
- **Проба доходит до обработчика и не теряет вход (`gauntlet/risk/probe/`; контракт, разделы 18.4 и 19.2):** до правки
  обязательный `@RequestParam boolean` не уходил (400 вместо обработчика), тело `List<String>` с телом из
  `RiskProbeFixtures` теряло значение 10 000 элементов, второй обработчик того же пути с другими `params`, `headers` или
  `consumes` выпадал из пробы, а корректный запрос дольше бюджета находкой не считался. Теперь булев параметр уходит
  текстом `false`; поля корректного тела берутся только у тела `Map`, `JsonNode` или `Object`, типизированная коллекция
  и скаляр сохраняют свои граничные значения; эндпоинт — каждое сопоставление обработчика, запрос выполняет условия
  `params`, `headers` и `consumes` (обработчик выводится как `GET /report [params v=2]`, запись базового списка
  прежняя — метод и путь), а невыполнимое условие называет строка `riskProbes: not probed`; корректный запрос дольше
  бюджета — `risk-input-cost` с меткой `the correct request`, проба эндпоинта на этом кончается. Подсказка о 4xx на
  корректном запросе говорит, что параметры запроса — нейтральные значения.
- **Пропущенные триггеры классов переписи (`gauntlet/tools/risk_map.py`, `risks.md`; контракт, раздел 18.5):** до
  правки строка Java `update tickets set label = ?` в нижнем регистре не считалась SQL, запрос `.sql` из ресурсов не
  проверялся на запись в колонку с пределом, последний ключ `ORDER BY` получал монотонность одноимённого столбца любой
  таблицы схемы (столбец `id` представления — по `audit.id BIGSERIAL`), а при `scope=changed` триггер сортировки
  пропадал, если правка задела ключ на следующей строке. Теперь оператор SQL узнаётся в любом регистре; запрос `.sql` с
  параметром (`?`, `:имя`) — запись входа, миграция и наполнение литералами — нет; ключ сортировки ищется только в
  таблицах запроса, иначе пометка «источник столбца не установлен»; строки триггера сортировки — от `ORDER BY` до
  последнего ключа, в ресурсе и в SQL-константе Java.
- **Карта монорепозитория — по сборке (`gauntlet/tools/risk_map.py`, правила, промпты и шаблоны; контракт, разделы 18.6
  и 19.5):** до правки `risk_map.py` из корня репозитория с `module=core` без `--module` строил карту корня, где сборки
  нет, и писал «nothing to check», хотя у модуля был триггер; команды в `RULES.md`, промптах карточки и ревью, шаблонах
  карточки и описания PR шли без `--module`. Теперь без `--module` сборка — каталог запуска, только если это корень одной
  сборки или модуль из `module=`; из корня монорепозитория, `gauntlet/`, `src/` и других каталогов любой режим (карта,
  `--census`, `--metric`, `--baseline`) завершается кодом 2 и печатает команду каждой сборки с `--module`. Тексты
  называют `--module <модуль>` для каждой затронутой сборки и файл отказов каждой сборки (`risk.waivers` в её
  `gauntlet.properties`), как роли ревьюера.
- **Базовый список: поля через табуляцию, долг пропущенной пробы (`gauntlet/tools/risk_map.py`,
  `gauntlet/gradle/risks.gradle`, `gauntlet/risk/probe/Report.java`; контракт, раздел 18.7):** до правки строку долга с
  путём `src/main/resources/db/initial migration.sql` команда `--baseline` делила по пробелу и завершалась кодом 2, а
  проба, пропущенная набором (`risk.probes=off`), оставляла отчёт прежнего коммита, и `--baseline` отказывал «written at
  …, HEAD is …». Теперь поля строк долга и базового списка разделены табуляцией, вывод показывает запись через пробел.
  Пропуская пробу, набор удаляет её прежний отчёт, а при `scope=all` пишет пустой долг этого коммита с причиной;
  `--baseline` пишет список без записей пробы и называет причину. Формат меняется до раскатки: списков владельцев ещё
  нет.
- **База теста пробы — класс или аннотация (`gauntlet/gradle/risks.gradle`, `gauntlet/risks.md`,
  `gauntlet/config/risks.properties`; контракт, разделы 17.4 и 19.5):** до правки тест пробы наследовал
  `risk.probe.base`, и общая аннотация тестов модуля с `@SpringBootTest` и Testcontainers базой быть не могла: тест пробы
  не компилировался («no interface expected here»), а без базы не поднимался контекст. Теперь набор читает файл класса
  базы на тестовом classpath, в каталоге или jar, и классов проекта в демон Gradle не загружает. Класс тест пробы
  наследует, аннотацию несёт вместо своего `@SpringBootTest`. Аннотация без `@SpringBootTest` среди своих и имя без
  файла класса — отказ `riskProbeClasses` с сообщением.
- **Аннотации контроллера и маршрута, объявленные в сборке (`gauntlet/tools/risk_map.py`; контракт, раздел 19.4):** до
  правки карта узнавала контроллер только по `@RestController` или `@Controller` в заголовке класса. Контроллер с
  аннотацией проекта, на которой стоят `@RestController` и путь, в область пробы не попадал, и при `scope=changed`
  `riskProbes` пропускался; `risk-contract` видел правку, только если аннотация лежала в пакете контроллеров. Теперь
  аннотации, объявленные в Java-коде сборки и несущие `@RestController` или `@Controller` прямо или через другую такую
  аннотацию, — аннотации контроллера для области пробы и веб-пакетов `risk-contract`; так же составные аннотации
  маршрута с `@RequestMapping`, `@GetMapping` и т. п.
- **Пути записи `risk_map.py` (`gauntlet/tools/risk_map.py`, `gauntlet/gradle/risks.gradle`, `gauntlet/hooks/guard.py`;
  контракт, разделы 17.1 и 19.5):** до правки `--out`, `--report` и `--declarations` писали в любой путь, в том числе в
  базовый список владельца и `.claude/settings.json`, а скрипт разрешён без подтверждения. Теперь скрипт отказывает с
  кодом 2 и ничего не пишет, если настоящий путь опции (после разрешения ссылок) лежит вне `build/` сборки; guard
  отказывает в тех же опциях любой роли, включая путь из переменной и встроенный код со скриптом. `build/` понимается
  буквально: при другом `layout.buildDirectory` сборка с гейтами риска останавливается с сообщением до первой задачи.
- **Чистка базового списка (`gauntlet/tools/risk_map.py`, `gauntlet/hooks/guard.py`, `gauntlet/README.md`,
  `gauntlet/REFACTOR.md`; контракт, разделы 17.3 и 19.5):** новая команда владельца `risk_map.py --baseline-prune
  [--module <модуль>]` после прогона по всему коду при текущем HEAD удаляет из базового списка записи, которые прогон
  закрыл тестом или отказом или не нашёл в карте, и не добавляет новых; комментарии и остальные строки файла не
  меняются. Записи пробы, которую набор пропустил или которая не запускалась, остаются, команда печатает причину.
  Без долга переписи при текущем HEAD — код 2, как у `--baseline`. Guard отказывает в команде всем агентам.
- **Отказ перегруженного метода и настройки метрики (`gauntlet/tools/risk_map.py`, `risks.md`, `RULES.md`,
  `gauntlet/README.md`, шаблон `config/gauntlet.properties`; контракт, раздел 18.8):** до правки отказ по имени метода
  закрывал все перегрузки (`Amounts.java:parse` закрыл `parse(String)` и `parse(char[])`), а `--metric` строил карту с
  настройками рабочей копии: незакоммиченная строка `risk.<класс>.off` меняла метрику истории. Теперь отказ называет
  строку, метод или сигнатуру (`parse(char[])`, простые имена типов параметров); если триггеры класса есть в
  нескольких перегрузках, отказ по имени не действует и перепись пишет «перегруженный метод: укажите строку или
  сигнатуру». `--metric` берёт настройки из коммита `--head`, файл отказов — по `risk.waivers` первого push.
- **Заголовки диффа, удалённый контроллер и `@JsonProperty` в карте (`gauntlet/tools/risk_map.py`; контракт,
  раздел 18.9):** до правки при `scope=changed` правка файла с пробелом в пути пропадала: git дописывает табуляцию после
  такого пути в заголовке `+++`, а путь с кавычкой или обратной косой чертой пишет в кавычках, и ключ не совпадал с
  путём файла. Удалённый контроллер (`+++ /dev/null`) не давал `risk-contract`, а `@JsonProperty` искался только в
  режиме диффа, и `--all` его не видел. Теперь путь заголовка разбирается так, как его пишет git; каждый маршрут
  удалённого в диффе контроллера даёт `risk-contract` «маршрут удалён: Тип#метод» с путём и строкой базы;
  `@JsonProperty` ищется при разборе Java-файла в обоих режимах.
- **Разделы `RULES.md` — по названию; обновление с 5.0 называет недостающий раздел (`gauntlet/tools/kit_update.py`,
  `gauntlet/RULES.md`, `gauntlet/INSTALL.md`, адаптер Antigravity, инструкция; контракт, раздел 18.10):** до правки
  `kit_update.py` сохранял существующий `gauntlet/RULES.md` проекта молча, а тексты набора ссылались на его разделы по
  номеру: у проекта на 5.0 раздел 5 — «Вопросы владельцу», а `GEMINI.md` адаптера отсылал за классами риска к разделу 5.
  Теперь тексты набора и инструкции называют разделы `RULES.md` по заголовку. `kit_update.py --stage` сообщает раздел
  шаблона новой ревизии, которого нет в `RULES.md` проекта (у 5.0 — «Классы риска»), его строки в шаблоне и строки
  других разделов, которые его называют; переносит их владелец с сохранением проектных правил — шаг 4 перехода в
  `gauntlet/INSTALL.md`.
- **Широкий обработчик, различающий сбои БД (`gauntlet/risk/probe/HandlerProbe.java`, `gauntlet/risks.md`,
  `gauntlet/README.md`; контракт, разделы 20.2 и 20.5):** до правки любой `@ExceptionHandler` шире
  `DataAccessException` не засчитывался по объявленному типу (правило 14.0), даже если он отвечает 503 на временные сбои
  БД и 500 на остальные ошибки. Теперь проба передаёт тем же резолверам с тем же `HandlerMethod`
  (`createWithResolvedBean()`) один раз на контроллер контрольное исключение (`HandlerProbe.ControlError extends
  RuntimeException`): широкий обработчик засчитывается при ответе 409 или 503 на временные сбои БД и другом коде (не 409
  и не 503) на контрольное; 409 или 503 и на контрольное — находка «прячет ошибки кода»; ответ широкого обработчика не
  409 и не 503 на сбой БД — находка «`<код> from <обработчик>, not 409 or 503`» без упоминания ширины. Узкий обработчик
  и отсутствие обработчика судятся как прежде.
- **Подсказка из корня монорепозитория (`gauntlet/tools/risk_map.py`; контракт, раздел 20.3):** до правки отказ без
  `--module` повторял `--out build/m.json` и добавлял `--module core`, а такая команда получала отказ 17.1 («outside
  `core/build/`»). Теперь в предложенных командах пути `--out`, `--report` и `--declarations` (в обеих формах опции)
  переписываются внутрь `<модуль>/build/` (для корневой сборки — в `build/`), и предложенная команда выполняется из
  корня без правок.
- **«Обновление набора», `--module` в документах, `--baseline-prune` в предупреждениях и подсказка переписи
  (`gauntlet/INSTALL.md`, `gauntlet/README.md`, `gauntlet/REFACTOR.md`, `gauntlet/adapters/antigravity/coordinator.md`,
  `gauntlet/tools/risk_map.py`, `gauntlet/risk/probe/Report.java`, `README.md`, `gauntlet-method-universal.md`;
  контракт, раздел 20.4):** раздел «Переход с 4.x» в `INSTALL.md` переименован в «Обновление набора» (охватывает 4.x и
  5.0), обновлены все ссылки на него, включая текст `echo` блока установки в `README.md`; шаг 18.10 в
  `gauntlet/README.md` не дублируется. В `REFACTOR.md` добавлены `--module <модуль>` и путь списка модуля
  `gauntlet/config/<модуль>/risk-baseline.txt`, в `coordinator.md` и абзац метрики `gauntlet/README.md` —
  `--module <модуль>`. Предупреждения `riskCensus` и `riskProbes` о закрытых и исчезнувших записях базового списка
  называют `--baseline-prune` (с `--module <модуль>` у модуля). Подсказка переписи при `scope=all` про `--baseline`
  выводится только пока в списке нет записей; при непустом списке открытые триггеры вне него названы новым долгом
  (тест с меткой или отказ с причиной; запись в список — решение владельца). Номер редакции контракта поднят до 9.
- **Входы `riskTest`/`riskAcceptanceTest` и нормализация `--module` (`gauntlet/gradle/risks.gradle`,
  `gauntlet/tools/risk_map.py`; ревью PR #35, замечания 4861376983 и 4861377003):** до правки `riskTest` и
  `riskAcceptanceTest` не объявляли `test.inputs`/`test.env` и `acceptance.inputs`/`acceptance.env`, поэтому правка
  только входного файла или переменной среды оставляла их `UP-TO-DATE`, и `riskCensus` ложно закрывал триггер по
  старому покрытию; в `risk_map.py` явный `--module ./core` не нормализовался, карта оказывалась пустой, а
  `--baseline-prune --module ./core` удалял действующие записи `gauntlet/config/core/risk-baseline.txt`. Теперь к
  `riskTest` и `riskAcceptanceTest` подключены `declareInputs` и `declareEnvInputs`, а `--module` до чтения файлов и
  записи долга нормализуется тем же правилом, что `module=` (абсолютные пути и выход через `..` отклоняются с кодом 2).
- **Движок `riskProbes`: выбор обработчика, `produces`/`Accept` и нетипизированный корень (`gauntlet/risk/probe/Endpoints.java`,
  `Prober.java`, `RiskProbes.java`, `Shapes.java`; ревью PR #35, замечания 4861377011, 4861377018, 4861377033):** до
  правки `Endpoints.unmet` проверялась только на исходном запросе, поэтому граничное значение параметра могло увести
  запрос в соседний обработчик и приписать его 500 текущему; `produces` не формировал `Accept` и не входил в подпись
  `label()`, склеивая два метода одного маршрута; для `@RequestBody Object` с массивом или скаляром в корне
  `documentParts` не создавала часть, а сырой `List` давал 10 000 `null`. Теперь перед отправкой исходного и каждого
  граничного запроса проверяются все условия сопоставления (включая `produces`) и фактически выбранный
  `RequestMappingHandlerMapping` `HandlerMethod` (по `getBeanType()` и `Method`): перехваченный граничный вариант не
  отправляется, а недостижимый исходный запрос попадает в `not probed`. `Prober` подбирает `Accept` из `produces`,
  `Endpoint.label()` включает `[produces …]`, а `Endpoint.route()` остаётся `<METHOD> <path>` для `risk-debt.txt` и
  исключений. `Shapes.documentParts` создаёт корневую часть для не-`null` массива/скаляра, а `Shapes.values(Part, …)`
  повторяет не-`null` образец элемента фикстуры (или `neutralOrText`).
- **Дифф, SQL и контракт в `risk_map.py` (`gauntlet/tools/risk_map.py`; ревью PR #35, замечания 4861377047,
  4861377060, 4861377074, 4861377085, 4861377099):** до правки `changed_lines` терял файлы при `diff.noprefix=true` и
  `diff.mnemonicPrefix=true`; `TABLE_REF` жадно съедал `JOIN` как алиас первой таблицы; `order_key` разрешал
  неквалифицированный `ORDER BY id` по физическому столбцу `events.id` мимо выходного алиаса `SELECT token AS id`;
  `written_columns` привязывал `risk-storage` к строке `UPDATE`/`INSERT` и брал только первую колонку; `deleted_routes`
  искал составные аннотации удалённого контроллера только по `head`. Теперь `git diff` вызывается с `--src-prefix=a/`
  и `--dst-prefix=b/`; `TABLE_REF` запрещает ключевые слова `SQL_WORDS` в алиасе; `order_key` сначала разрешает
  выходной алиас проекции `SELECT` на том же уровне скобок (с учётом подзапросов, CTE и `UNION`/`INTERSECT`/`EXCEPT`),
  оставляя квалифицированный ключ за таблицами; `written_columns` возвращает каждую ограниченную колонку на её строке с
  диапазоном присваивания/`VALUES` в `lines`; `contract_triggers` строит составные правила контроллеров/маршрутов базы
  по `base_tree` (переиспользуя неизменённые `JavaFile` и не считая `@interface` контроллером).
- **Отказы, базовый список и метрика в `risk_map.py` (`gauntlet/tools/risk_map.py`; ревью PR #35, замечания
  4861377112, 4861377123, 4861377132, 4861377145, 4861377155, 4861377167, 4861377180):** до правки перегрузки с
  одноимёнными типами параметров (`parse(java.sql.Date)` и `parse(java.util.Date)`) сжимались в `parse(Date)` и
  закрывались одним отказом; `mark_overloads` группировал контрактные триггеры разных файлов без `path`; `WAIVER_LINE`
  и `--rejected` отвергали пути с пробелами; `DEBT_HEADER` и подсказки `--baseline`/`--baseline-prune` ломались на
  модуле с пробелом; `--baseline-prune` чистил базовый список по текущему `risks.properties` вместо фактически
  проверенных классов сохранённого прогона; `--metric` выбирал сборку по рабочей копии и терял общий файл отказов
  `risk.waivers=../shared-waivers.txt`. Теперь `JavaFile` сохраняет квалифицированные сигнатуры (разрешая явные
  одиночные `import`), `mark_overloads` различает отдельные объявления методов строго в пределах `(class, path, …)` и
  при совпадении коротких/квалифицированных сигнатур требует квалифицированную сигнатуру или номер строки; `WAIVER_LINE`
  и `--rejected` разбирают путь до `:` без `:` и `#`; `DEBT_HEADER` читает `module=` до конца строки, а команды-подсказки
  экранируют имя модуля через `shlex.quote`; `riskCensus --all` пишет `# classes=…` в `risk-debt.txt`, и
  `--baseline-prune` судит только классы этого списка (без `# classes=` — код 2); `--metric` выбирает сборку и
  проверяет каталог модуля по коммиту `--head` (`git ls-tree -d`), а `risk.waivers` разрешает логически от модуля
  внутри репозитория и читает из `--first`.
- **Базовый список исключённых маршрутов, канонический `--module`, симлинки в `--metric`, `module=src` и CRLF
  (`gauntlet/risk/probe/RiskProbes.java`, `Report.java`, `gauntlet/tools/risk_map.py`; ревью PR #35, замечания
  4863534368, 4863534380, 4863534493, 4863534503, 4863534516):** до правки исключённый через `risk.probe.exclude`
  маршрут и непроверенный обработчик контроллера получали `closed or gone` и удалялись `--baseline-prune`; `--module`
  по симлинку наружу репозитория принимался, а внутренний симлинк расходился с путями Git; `--metric` читал текст
  цели отслеживаемого симлинка вместо целевого файла (а для `--waivers` зависел от `realpath` рабочей копии);
  `module=src`/`src/main` отрезал `src/` у путей `src/main/...`; `--baseline-prune` переводил CRLF в LF. Теперь `Report`
  хранит исключённые `route()` и непроверенные `handler <Controller>` (в том числе при пропуске `HandlerProbe`), не
  предупреждает о них и записывает `# excluded=…` / `# handlerProbe=skipped` в `risk-debt.txt`, а `--baseline-prune`
  сохраняет их (и исходные окончания строк CRLF/LF); `Project.__init__` в рабочем дереве канонизирует `--module`,
  отклоняя выход за корень до `isdir`; `--metric` лексически сопоставляет `--waivers` с корнем и обходит отслеживаемые
  симлинки строго в дереве `--first`; `read_debt` не режет пути долга, а `build_relative` сохраняет `src/main/...` при
  `module=src` и `module=src/main`.
- **Движок `riskProbes`: порядок всех `HandlerMapping`, достижимый `Accept` и элементы фикстуры в типизированных списках
  (`gauntlet/risk/probe/Endpoints.java`, `Prober.java`, `Shapes.java`; ревью PR #35, замечания 4863534386, 4863534397,
  4863534402):** до правки `Endpoints.mismatch` проверяла только `RequestMappingHandlerMapping` (пропуская более
  приоритетные `RouterFunctionMapping`), `chooseAccept` не находила `Accept` для отрицательного/масочного/затенённого
  `produces`, а типизированный `@RequestBody List<String>` или списочное поле DTO на границе `10 000 elements` слали
  `"probe"` вместо элемента фикстуры. Теперь `Endpoints.handlerMappings` собирает все `HandlerMapping` контекста в
  порядке `AnnotationAwareOrderComparator` и кэширует `RequestPath` через `ServletRequestPathUtils.parseAndCache` до
  `getHandler`; `Endpoints.acceptable` и `Prober.chooseAccept` подбирают конкретный `Accept` из собственных типов,
  расширений масок, типов контекста (включая отрицательные выражения) и стандартного перечня с проверкой через
  `Endpoints.mismatch`; `Shapes.bodyParts(Type, Object)` берёт образец элемента из корректного тела `RiskProbeFixtures`
  для корневых и вложенных типизированных коллекций и массивов.
- **Дифф, оконные сортировки, `UNION`, производные таблицы, `UPDATE` с алиасом и несвязные диапазоны `INSERT`/проекции
  (`gauntlet/tools/risk_map.py`; ревью PR #35, замечания 4863534411, 4863534417, 4863534425, 4863534432, 4863534442,
  4863534446, 4863534455):** до правки `diff.interHunkContext > 0` затягивал неизменённые строки между блоками в
  `scope=changed`; изменение выражения проекции `SELECT` (или Java-константы/`UNION`-ветви) не будило `ORDER BY`;
  `query_scope` останавливался на скобке `OVER (ORDER BY …)`, теряя внешний `FROM`; `UNION` проверял вторую ветвь только
  при явном `AS`-алиасе; `check_column_ref` подставлял физическую таблицу из схемы вместо алиаса подзапроса, функции,
  CTE или скрытой алиасом таблицы; `SQL_LIKE` пропускал строчный `update tickets as t set label = ?`; а `INSERT`
  склеивал имя колонки со значением в непрерывный диапазон `lines`, задевая чужие колонки. Теперь `changed_lines`
  задаёт `--inter-hunk-context=0` и разбирает строки каждого блока со счётчиками `old`/`new`; `query_scope` различает
  подзапросы и скобки окон/агрегатов, `select_branches` разбирает все ветви (включая скобочные), CTE и неявные
  выходные имена `output_name`; `statement_tables`/`check_column_ref` разрешают квалификатор строго в текущем уровне без
  подстановки физической таблицы; `SQL_LIKE` и `written_columns` делят общую грамматику `UPDATE_HEAD`; несвязные
  диапазоны колонки/значений `INSERT` и зависимостей проекции `SELECT` (включая подставленные строковые константы Java)
  хранятся в `t["spans"]` без ложного охвата промежуточных строк.
- **Контракт по объявлениям маршрутов, перегруженные маршруты и отказы при `import …*` (`gauntlet/tools/risk_map.py`;
  ревью PR #35, замечания 4863534467, 4863534474, 4863534480):** до правки `deleted_routes` смотрел только удалённые
  файлы Git (пропуская удаление контроллера из многотипового файла, снятие `@RestController`/`@*Mapping` и давая ложный
  «маршрут удалён» при переносе контроллера в новый неотслеживаемый файл до `git add`); `contract_triggers` схлопывал
  две изменённые перегрузки маршрута `show(String)`/`show(long)` в один триггер и принимал голый отказ `:show`; а
  квалифицированный отказ `parse(java.sql.Date)` закрывал `parse(Date)` под `import java.util.*`. Теперь
  `contract_triggers` сопоставляет объявления контроллеров и маршрутов между `base_java` и полным деревом `java_files`
  (включая неотслеживаемые файлы), различает методы через `match_methods` (квалифицированная сигнатура → однозначная
  короткая → смена сигнатуры единственного одноимённого метода на месте) и ключ `("m", binary, (hline, cline))` без
  ложных дублей `class … был в базе`; `JavaFile`/`signature_match_state` хранят `package` и `wildcard_packages` и не
  засчитывают квалифицированный отказ, если пакет параметра в исходнике не подтверждён, предлагая номер строки (или
  короткую сигнатуру для единственного метода).

### Размеры затронутых файлов бандла

| Файл | Было (5.0.0), байт | Стало (5.1.0), байт |
|---|---:|---:|
| `.claude/agents/reviewer.md` | 17988 | 19203 |
| `.claude/settings.json` | 4334 | 4533 |
| `gauntlet/INSTALL.md` | 37214 | 37854 |
| `gauntlet/PROCESS.md` | 21593 | 21594 |
| `gauntlet/README.md` | 206562 | 220011 |
| `gauntlet/REFACTOR.md` | 5823 | 7489 |
| `gauntlet/RULES.md` | 7188 | 9172 |
| `gauntlet/adapters/antigravity/coordinator.md` | 26311 | 27313 |
| `gauntlet/adapters/antigravity/project/.agents/agents/reviewer/agent.md` | 6479 | 7789 |
| `gauntlet/adapters/antigravity/project/GEMINI.md` | 23885 | 23995 |
| `gauntlet/config/gauntlet.properties` | 13578 | 14069 |
| `gauntlet/config/risk-baseline.txt` | — | 878 |
| `gauntlet/config/risks.properties` | — | 2114 |
| `gauntlet/gauntlet.gradle` | 24464 | 24807 |
| `gauntlet/gradle/risks.gradle` | — | 26333 |
| `gauntlet/hooks/guard.py` | 297357 | 303652 |
| `gauntlet/hooks/selftest.py` | 298337 | 304504 |
| `gauntlet/hooks/stop_gate.py` | 116653 | 118472 |
| `gauntlet/install.sh` | 35947 | 36019 |
| `gauntlet/prompts/review.md` | 4376 | 6344 |
| `gauntlet/prompts/task-card.md` | 3677 | 4486 |
| `gauntlet/risk/GauntletRiskListener.java` | — | 5851 |
| `gauntlet/risk/probe/Endpoints.java` | — | 13618 |
| `gauntlet/risk/probe/Fixtures.java` | — | 4191 |
| `gauntlet/risk/probe/HandlerProbe.java` | — | 9953 |
| `gauntlet/risk/probe/Json.java` | — | 7877 |
| `gauntlet/risk/probe/Prober.java` | — | 17566 |
| `gauntlet/risk/probe/Report.java` | — | 11887 |
| `gauntlet/risk/probe/RequestThreads.java` | — | 3049 |
| `gauntlet/risk/probe/RiskProbes.java` | — | 4334 |
| `gauntlet/risk/probe/Shapes.java` | — | 22639 |
| `gauntlet/risks.md` | — | 23542 |
| `gauntlet/templates/pr-body.md` | 1490 | 2072 |
| `gauntlet/templates/task-card.md` | 2671 | 3888 |
| `gauntlet/tools/kit_update.py` | 19065 | 22391 |
| `gauntlet/tools/prose_check.py` | 48288 | 48310 |
| `gauntlet/tools/risk_map.py` | — | 165310 |

## Ревизия 5.0.0 — 2026-12-08

Правки по контракту `docs/drafts/kit-5.0.0/contract.md` (редакция 3): режимы Claude Code `daily` (по умолчанию) и
`refactor`. Ежедневная работа идёт без процесса набора в сессии — по короткому файлу правил `gauntlet/RULES.md`, с
тестом на каждый критерий приёмки карточки задачи вместо Gherkin; качество держат сборка, CI и проверки GitHub. Процесс
4.22 с хуками и ролями остаётся для установки, режима `refactor` и адаптера Antigravity, который не меняется.

### Что изменилось

- **Режимы Claude Code (`.claude/settings.json`, `gauntlet/hooks/mode.sh`, `session_start.sh`, `install.sh`, `guard.py`;
  контракт, п. 1):** до правок каждая сессия Claude Code загружала `gauntlet/CLAUDE.md` (21 593 байта) через строку
  `@gauntlet/CLAUDE.md` корневого `CLAUDE.md`, запускала `guard.py` (297 КБ) на каждый `Edit`, `Write` и `Bash`, а Stop-хук
  гонял `gauntletFast` до 1800 с. Теперь режим задаёт переменная окружения `GAUNTLET_MODE`: не задана или ровно `daily` —
  ежедневный режим, ровно `refactor` — режим рефакторинга, любое другое значение (пустое, в другом регистре, с пробелами) —
  режим рефакторинга с предупреждением в строке статуса. Команда каждого хука набора, кроме `SessionStart`, начинается с
  `bash "$CLAUDE_PROJECT_DIR/gauntlet/hooks/mode.sh"`: в `daily` скрипт дочитывает событие и завершается с кодом `0` без
  вывода и без запуска Python, в `refactor` исполняет прежнюю команду. `session_start.sh` читает режим только с флагом
  `--mode` из `settings.json` (адаптер Antigravity вызывает его без флага и получает прежнее поведение): в `daily` он
  забирает базовую ветку, экспортирует `GAUNTLET_SESSION_ID` и `ORG_GRADLE_PROJECT_publicRepositories`, запускает Docker в
  облаке и печатает строку `[gauntlet] daily - rules: gauntlet/RULES.md; gate: ./gradlew gauntletFast; guard and stop
  hook: off (GAUNTLET_MODE=refactor turns them on)` с прежними предупреждениями о недоступной базе и о неудавшейся записи
  `publicRepositories`; запись дерева для Stop-хука, `host_sizing.py` и опрос Турбо в `daily` не выполняются. В `refactor`
  строка статуса — строка 4.22 и `; mode: refactor; process: gauntlet/REFACTOR.md` в конце. `install.sh` узнаёт хук набора
  и за `mode.sh`: при обновлении с 4.x прежняя команда заменяется новой, второй копии нет; строка `@gauntlet/CLAUDE.md`
  корневого `CLAUDE.md` заменяется на `@gauntlet/RULES.md`, остальные строки файла не меняются. Guard отказывает команде,
  которая задаёт или снимает `GAUNTLET_MODE`, как прежде `GAUNTLET_GUARD` и `GAUNTLET_STOP_HOOK`.
- **Правила ежедневной работы `gauntlet/RULES.md` (`prose_check.py`, корневой `CLAUDE.md`; контракт, п. 2):** до правок
  сессия Claude Code читала `gauntlet/CLAUDE.md` 4.22 — в основном процесс ролей, спецификации и координатора. Теперь
  корневой `CLAUDE.md` подключает `gauntlet/RULES.md` (4 459 символов в шаблоне): проект и его документы, определение
  готовности (критерии карточки закрыты тестами, `gauntletFast` зелёный, ветка запушена, PR по шаблону, CI зелёный, PR не
  мержится), жёсткие правила 1–15 в сжатом виде, тесты вместо Gherkin, вопросы владельцу только о бизнес-развилках.
  `gauntlet/CLAUDE.md` не меняется: по нему работают адаптер Antigravity и режим `refactor`. `prose_check.py` держит
  `gauntlet/RULES.md` в пределе 6 000 символов всегда (`rules.maxChars`, находка той же формы, что `readme.maxChars`):
  когда файл назван в аргументах и в режиме `--base`, если файл изменён; остальные файлы `gauntlet/` по-прежнему вне
  проверок контура.
- **Тесты вместо Gherkin в новом проекте (`gauntlet/INSTALL.md`, раздел 5; контракт, п. 3):** до правок установка
  копировала шаблоны `gauntlet/templates/acceptanceTest/` — `CucumberSpringConfiguration`, glue и пример фичи — и
  ставила приёмку на Gherkin. Теперь новый проект получает только пустой каталог фич с `.gitkeep`: каждому критерию
  карточки — модульный или интеграционный тест (`gauntlet/RULES.md`, раздел 4). Задачи набора не меняются: на пустом
  каталоге `acceptanceTest` и `gherkinMutantsRun` пропускаются и называют причину, `acceptanceCheck` пишет
  `no feature files … nothing to check`, `gauntletFast` и `gauntlet` зелёные; без каталога `gauntletFast` красный с
  прежним сообщением. Фичи и glue, которые в проекте уже есть, остаются регрессией.
- **Карточка задачи от старшей модели (`gauntlet/prompts/task-card.md`, `gauntlet/templates/task-card.md`; контракт,
  п. 4):** до правок задачу готовил координатор серии — отдельная долгая сессия старшей модели с картами пред-проверки и
  вопросами владельцу. Теперь владелец передаёт ТЗ старшей модели любого вендора с промптом: она читает
  `gauntlet/RULES.md`, документы, затронутый код и тесты, сверяет допущения о фреймворке с документацией версий из сборки,
  задаёт нумерованные бизнес-вопросы и после ответов пишет карточку по шаблону — задача, задача для Jira и оценка,
  карта кода и образцы, решения владельца, класс риска, границы правок, критерии приёмки `AC-n` (чёрный ящик и код, у
  каждого — вид теста), проверки готовности, вне задачи, источники. Код, коммиты и запуск исполнителя ей запрещены.
  Карточка — первое сообщение исполнителю («Работай по `gauntlet/RULES.md`, карточка ниже») и раздел описания PR.
- **Независимое ревью PR (`gauntlet/prompts/review.md`; контракт, п. 5):** до правок ревью делал `reviewer` в той же
  сессии и той же модели, что и исполнитель, с механической сверкой отчёта. Теперь в ежедневной работе PR проверяет
  модель другого вендора по промпту: вход — PR и карточка; по каждому критерию — вывод с доказательством (`файл:строка`,
  тест, вывод команды); поиск того, чего не видят гейты (сбои и гонки, деньги и время, контракт эндпоинтов, внешние
  вызовы в транзакции, обход проверок — удалённые тесты и сценарии по `git diff --diff-filter=D` и правки `assert`
  против базы PR); дефекты `blocker`, `major`, `minor` со сценарием и ожидаемым поведением; вердикт «ПРИНЯТЬ» или
  «ВЕРНУТЬ НА ДОРАБОТКУ». Раунд один, повторное ревью — только при `blocker` или `major`.
- **Описание PR ежедневной работы (`gauntlet/templates/pr-body.md`; контракт, п. 6):** до правок PR открывался с
  отчётом процесса 4.22, форму которого сверяет `report_check.py`. Теперь в `daily` описание PR — шаблон на экран:
  карточка, таблица «критерий → тест», гейты (локальный `gauntletFast` со временем и коммитом, CI), удалённые и
  изменённые тесты и сценарии с причиной, отклонения от карточки и решения, перенос в контур (зависимости, переменные
  окружения, умолчания), не проверено, остаточные риски. `report_check.py` эту форму не проверяет и остаётся для
  отчётов режима `refactor` и адаптера Antigravity.
- **Защита правил на стороне GitHub (`gauntlet/templates/CODEOWNERS`, `install.sh`, `gauntlet/README.md`, раздел 5;
  контракт, п. 7):** до правок главной охраной файлов набора и агентов был guard в сессии, на GitHub — проверка
  `gauntlet kit unchanged`. Теперь `install.sh` ставит `CODEOWNERS` с владельцем путей `HUMAN_OWNED` из `guard.py`
  (кроме `.git/`) и `docs/CODEOWNERS`: владелец — из `GAUNTLET_CODEOWNER` (`@user` или `@org/team`, другое значение —
  отказ до любых изменений; без значения — `@<owner>` и предупреждение). Если `CODEOWNERS` уже есть в `.github/`, в
  корне или в `docs/`, файл не меняется, рядом пишется `*.gauntlet.new`; иначе создаётся `.github/CODEOWNERS`; повторная
  установка оставляет свой файл без копии; через символическую ссылку ничего не пишется. Раздел 5 `gauntlet/README.md`
  описывает защиту основной ветки: обязательные проверки с источником GitHub Actions, «Require review from Code
  Owners», без прямых push, предусловие — работающие GitHub Actions, регистр путей и обход администратора для PR от
  имени владельца. Итоговое сообщение `install.sh` называет, кто охраняет файлы в каждом режиме.
- **Режим `refactor` (`gauntlet/REFACTOR.md`; контракт, п. 8):** до правок долг кода под правила снимался только
  задачами процесса 4.22 по изменённым файлам (`scope=changed`), а то, что накопилось при смене правил или мерже с
  красной проверкой, ни один процесс не собирал. Теперь `gauntlet/REFACTOR.md` (2 897 символов) — второй сценарий
  набора в Claude Code: включение `GAUNTLET_MODE=refactor` (среда `<repo> refactor` или CLI), хуки и роли 4.22,
  процесс `gauntlet/CLAUDE.md`, шаги 1, 5–8; источник долга — артефакты ночного прогона `scope=all` через `gh api` или
  локальный `gauntletFast -Pgauntlet.scope=all --continue`, мутационный долг — по пакету; порядок — архитектура,
  размер и сложность, дубли, выжившие мутанты, документация и имена; PR — один пакет или один вид нарушения без смены
  поведения и публичного контракта; в описании PR — долг до и после по каждому гейту.
- **Установка и переход с 4.x (`gauntlet/INSTALL.md`; контракт, п. 9):** до правок установка подключала
  `@gauntlet/CLAUDE.md`, ставила приёмку на Gherkin и хуки, которые сразу охраняли набор. Теперь шаг 7 заполняет
  `gauntlet/RULES.md` фактами проекта, для нового проекта добавляет `README.md`, `docs/operations.md` и каркас пакетов,
  запускает `GAUNTLET_CODEOWNER=@<владелец> bash gauntlet/install.sh` (`CODEOWNERS`, `@gauntlet/RULES.md`) и называет
  облачные среды — основную без `GAUNTLET_MODE` и `<repo> refactor` — с `ORG_GRADLE_PROJECT_publicRepositories`; отчёт
  PR установки (шаг 8) перечисляет для владельца среды и защиту основной ветки. Новый раздел «Переход с 4.x»: файлы
  набора — из бандла, проектные части прежнего `gauntlet/CLAUDE.md` — в `gauntlet/RULES.md`, `CLAUDE.md` модулей не
  меняются, существующие фичи — регрессия, подключение, `CODEOWNERS` и среды — как в шагах 7 и 8.
- **Документы и позиционирование (`gauntlet/README.md`, `README.md`, `gauntlet-method-universal.md`; контракт, п. 10):**
  до правок H1 всех трёх документов называл метод работой «не читая код», раздел 1 `gauntlet/README.md` описывал один
  процесс со спецификацией на Gherkin, а корневой `README.md` — роль `coder` и координатора серии. Теперь H1 — без
  «не читая код»; раздел 1 `gauntlet/README.md` — цепочка владелец → старшая модель (карточка) → исполнитель в `daily` →
  CI → независимое ревью → мерж владельцем, режим `refactor` и процесс 4.22 у адаптера Antigravity; раздел 2 называет
  новые файлы, корневой `CLAUDE.md` с `@gauntlet/RULES.md` и `.github/CODEOWNERS`; раздел 6 — `RULES.md`, `CODEOWNERS`,
  облачные среды и переход с 4.x. Корневой `README.md`: инженер — владелец требований, архитектуры и контура проверки,
  исполняемая спецификация — утверждённая карточка с критериями и тест на каждый критерий, Gherkin с мутацией значений —
  у Antigravity и в проектах со сценариями, охрана в сессии — `refactor` и Antigravity, ежедневная защита — CI и
  `CODEOWNERS`; заголовки разделов и строка ревизии прежние. В начале инструкции — пометка: для Claude Code с 5.0 метод
  не применяется, для Antigravity действует до ревизии адаптера.

### Правки по ревью PR #34 (контракт, раздел 14)

- **14.1. Установка нового проекта по `README.md`:** до правки шаг 1 предлагал распаковать бандл «скриптом из его
  шапки» — в корне проекта это перезаписывало `CLAUDE.md` и `.claude/settings.json`, а `install.sh` затем падал на
  `gauntlet/claude/ is missing`: бандл хранит файлы на конечных путях. Теперь шаг 1 — одна последовательность команд:
  распаковка во временный каталог вне репозитория, перенос `gauntlet/`, ролей и `settings.json` в `gauntlet/claude/`,
  workflow в `gauntlet/ci/`; корневой `CLAUDE.md` бандла не копируется; при существующем `gauntlet/` — отказ без
  изменений.
- **14.2. Вложенный `gauntlet/CLAUDE.md` в ежедневной сессии:** до правки сессия, прочитавшая файл под `gauntlet/`
  (шаблон описания PR, конфиг), подгружала `gauntlet/CLAUDE.md` с процессом 4.x рядом с `RULES.md`. Теперь
  `.claude/settings.json` набора исключает его (`"claudeMdExcludes": ["**/gauntlet/CLAUDE.md"]`), `install.sh` сливает
  массив с шаблонами проекта и отказывает до изменений, если значение не массив строк; `REFACTOR.md` требует прочитать
  `gauntlet/CLAUDE.md` целиком первым действием и указать в итоге число строк по `wc -l`.
- **14.3. Переход с 4.x под guard 4.22:** до правки раздел «Переход с 4.x» поручал перенос правил и запуск
  `install.sh` сессии установки — а установленные хуки 4.22 вызывают guard напрямую и отказывают ей в записи в
  `gauntlet/`. Теперь шаг 0 — владелец: файлы набора из бандла 5.0 и `bash gauntlet/install.sh` из терминала или из
  среды с `GAUNTLET_GUARD=off` и `GAUNTLET_STOP_HOOK=off`; перенос проектных правил в `gauntlet/RULES.md` — после шага 0,
  в сессии `daily`; PR обновления красный на `gauntlet kit unchanged`, мержит владелец.
- **14.4. Подключение `@gauntlet/RULES.md` с учётом Markdown:** до правки `install.sh` считал подключением любую
  строку `@gauntlet/RULES.md`, в том числе внутри блока кода, и не узнавал `@gauntlet/CLAUDE.md` с пробелами в конце.
  Теперь действует только строка вне блоков кода (```` ``` ```` и `~~~`, закрытие тем же символом не короче
  открытия, незакрытый блок — до конца файла) и вне обратных кавычек; пробелы в конце строки подключения
  допускаются и при замене удаляются.
- **14.5. Протокол `start` для других стеков:** до правки перечень файлов для переноса (`gauntlet-method-universal.md`,
  раздел 8.1, шаг 1) не называл файлов 5.0, и `start` на неэталонном стеке ставил процесс 4.22. Теперь перечень
  называет `RULES.md`, `REFACTOR.md`, `hooks/mode.sh`, `prompts/*`, `templates/{CODEOWNERS,task-card.md,pr-body.md}` с
  адаптацией команд (`./gradlew …` — на `gauntlet/run.sh`); схема раздела 7 называет новые файлы и подключение
  `@gauntlet/RULES.md`.
- **14.6. Проверка `GAUNTLET_CODEOWNER`:** до правки `grep -x` проверял значение построчно — `@octo` с переводом
  строки и любым текстом после него проходил, а логин Enterprise Managed Users с `_` (`@mona-cat_octo`) отклонялся.
  Теперь значение целиком сверяется с шаблоном `@логин`, `@логин_код` или `@org/team`; другое — отказ до изменений.
- **14.7. Docker-прокси паузы в `daily`:** до правки адрес прокси паузы контейнеров получал только Gradle Stop-хука
  (`stop_gate.py`), а в `daily` Gradle запускает сама сессия — без `DOCKER_HOST`, и пауза контейнера при
  `CgroupDriver=none` не работала. Теперь, когда прокси поднят, а `DOCKER_HOST` владельца не задан,
  `session_start.sh` в `daily` пишет `export DOCKER_HOST=unix://<сокет>` в `CLAUDE_ENV_FILE`.
- **14.8. Гейт в монорепозитории:** до правки `RULES.md` называл `./gradlew gauntletFast` без каталога, и в
  монорепозитории сессия запускала его из корня, где сборки нет. Теперь при `module=` гейт запускается из каталога
  каждой изменённой сборки.
- **14.9. Мутационный долг в `refactor`:** до правки `REFACTOR.md` подразумевал, что выживших даёт
  `gauntletFast -Pgauntlet.scope=all` и что после правки `mutationGate` мутирует только изменённые классы пакета.
  Теперь: `gauntletFast` PIT не запускает, число «до» — `mutationGate -Pgauntlet.scope=all` на исходном коммите или
  ночной отчёт; после правки тестов `scope=changed` мутирует весь `basePackage`, число по пакету — из
  `mutations.xml`, отфильтрованного по классам пакета.
- **14.10. Тест установки без Gherkin:** до правки сценарий `WithoutGherkin` и шаг 5 `INSTALL.md` говорили «без
  зависимостей Cucumber», а проверяли только `build.gradle` проекта — конфигурация `acceptanceTest` набора объявляет
  Cucumber и в 5.0, как в 4.x. Теперь сценарий проверяет то, что гарантирует установка: в `src/acceptanceTest` только
  `resources/features/.gitkeep`, шаблонов приёмки в проекте нет, а `dependencies` Gradle показывает Cucumber из
  конфигурации набора; шаг 5 говорит, что зависимости Cucumber объявляет набор.
- **14.11. Удаление `CODEOWNERS.gauntlet.new`:** до правки повторная установка удаляла копию рядом с собственным
  `CODEOWNERS` набора, не проверив, где лежит каталог: при `docs/` — ссылке на каталог вне проекта — удалялся чужой
  файл. Теперь до удаления настоящий путь каталога (`pwd -P`) сверяется с корнем проекта; вне проекта — отказ без
  удаления.
- **14.12. Комплектность установки:** до правки `install.sh` проверял до записи настроек только файлы 4.x и шаблон
  `CODEOWNERS`; без `mode.sh` или `RULES.md` он ставил хуки, которые падают, и подключение пустого файла. Теперь
  `hooks/mode.sh`, `hooks/session_start.sh`, `RULES.md`, `REFACTOR.md`, `prompts/*` и шаблоны 5.0 — в списке
  обязательных; без любого из них — отказ без изменений.
- **14.13. Защита ветки как предусловие:** до правки раздел 5 `gauntlet/README.md` называл предусловием только
  работающие GitHub Actions. Теперь защита веток — отдельное предусловие `daily`: без неё обязательные проверки и ревью
  Code Owners не действуют, а на приватном репозитории она есть не на всех тарифах; ссылки на документацию GitHub.

### Правки по второму раунду ревью PR #34 (контракт, раздел 15)

Ревью Codex Astra на `c6319e8`; каждая правка — с тестом, который падает на `c6319e8`.

- **15.1. Обновление установленного набора (major):** до правки шаг 0 «Перехода с 4.x» отсылал к распаковке по шапке
  бандла, а та пишет `.claude/settings.json`, корневой `CLAUDE.md` и файлы `gauntlet/` поверх проектных — хуки
  пользователя и проектные правки файлов набора терялись. Теперь обновление делает `gauntlet/tools/kit_update.py`
  (Python 3 и git), запущенный из нового бандла: роли, настройки и workflow ложатся в `gauntlet/claude/` и
  `gauntlet/ci/` для `install.sh`, файл `gauntlet/`, равный файлу прежнего бандла, заменяется, изменённый проектом —
  сливается трёхсторонне (`git merge-file`); оверлеи модулей и существующий `RULES.md` не пишутся; при конфликте —
  отказ со списком без изменений в проекте; файлы, которых нет в новом бандле, перечисляются, а не удаляются.
  Шаг 0 `INSTALL.md`: временные каталоги → `kit_update.py` → `install.sh` → коммит.
- **15.2. Файл процесса — `gauntlet/PROCESS.md` (решение владельца):** до правки файл процесса назывался
  `gauntlet/CLAUDE.md`, Claude Code подгружал его при чтении файлов `gauntlet/`, и `claudeMdExcludes` с шаблоном
  `**/gauntlet/CLAUDE.md` совпадал и с корневым `CLAUDE.md` клона в каталоге `gauntlet`. Теперь файл —
  `gauntlet/PROCESS.md`, `claudeMdExcludes` и его слияние в `install.sh` убраны; ссылки обновлены в 28 файлах бандла,
  включая роли, `REFACTOR.md`, `session_start.sh`, `selftest.py` и тексты адаптера Antigravity (`GEMINI.md`,
  `coordinator.md`, `README.md`, роли `.agents/`, `agy_hooks.py`); поведение адаптера не меняется. `kit_update.py`
  сливает проектные правки прежнего `gauntlet/CLAUDE.md` в `PROCESS.md`; `INSTALL.md` велит после переноса
  проектных частей удалить прежний файл и заново скопировать `GEMINI.md` и `.agents/` адаптера.
- **15.3. Подключение `@gauntlet/RULES.md` вне блоков кода:** до правки `install.sh` дописывал импорт в конец
  корневого `CLAUDE.md`: в файле, который кончается незакрытым ограждением `~~~`, строка попадала в блок кода и не
  действовала; строка внутри многострочного фрагмента в обратных кавычках считалась действующим импортом. Теперь
  импорт пишется первой строкой файла, а действующий импорт распознаётся по правилам CommonMark: ограждения
  ```` ``` ```` и `~~~`, незакрытое ограждение до конца файла, фрагменты в обратных кавычках в пределах абзаца, в том
  числе многострочные. Повторный запуск второй строки не добавляет.
- **15.4. Завершение `start` для других стеков:** до правки раздел 8.1 инструкции после мержа установки вёл в
  `scan`, а проверка установки в `scan` ждала `guard: on; stop hook: on` — у Claude Code 5.0 сессия по умолчанию
  печатает строку `daily`. Теперь пользователь Claude Code после установки переходит к карточке задачи (`daily`),
  пользователь Antigravity — в `scan`; проверка установки принимает строку `daily` для Claude Code.
- **15.5. Проверка `GAUNTLET_CODEOWNER`:** до правки шаблон пропускал двойной дефис (`@mona--cat_octo`), суффикс из
  одного символа (`@mona_x`) и логин длиннее 39 символов. Теперь логин — буквы, цифры и одиночные дефисы без дефиса
  на краях, до 39 символов вместе с суффиксом Enterprise Managed Users (`_` и 3–8 букв или цифр); команда —
  `@org/team`.
- **15.6. Команды `refactor`:** до правки URL в командах `gh api` раздела 2 `REFACTOR.md` стоял без кавычек, и
  оболочка рвала команду на `&` строки запроса; локальный прогон долга шёл через `./gradlew` без адреса прокси паузы,
  и тесты с `docker pause` при `CgroupDriver=none` падали. Теперь URL в кавычках, а при прокси паузы прогоны идут
  через `stop_gate.py --run-logged` с `GAUNTLET_GRADLE_ARGS`: Stop-хук сам передаёт Gradle `DOCKER_HOST` прокси.
- **15.7. Тест установки без Gherkin:** до правки `WithoutGherkin` сам создавал пустой каталог фич с `.gitkeep` и тут
  же проверял его состав — проверка ничего не говорила об установке. Теперь отсутствие скопированных фич, glue и
  шаблонов приёмки проверяет `InstallOnAProject` сразу после `install.sh`, на проекте без каталога фич; `.gitkeep`
  тест создаёт после проверки, как шаг 5 `INSTALL.md`.
- **15.8. Пересборка бандла, раздел 8.4 (приватность):** до правки раздел 8.4 инструкции велел вставлять в корневой
  шаблон старый импорт `@gauntlet/CLAUDE.md`, а `gauntlet/RULES.md` и файл процесса брал из установленного эталона,
  где их проектные строки уже заполнены, — сведения эталонного сервиса попали бы в публичную раздачу. Теперь корневой
  шаблон подключает `@gauntlet/RULES.md`, а `RULES.md` и `PROCESS.md` восстанавливаются из нейтральных шаблонов
  прежнего бандла (или бандла 5.0.0, если в прежнем их нет).

### Правки по живой проверке перехода с 4.22 (контракт, раздел 16)

Координатор прогнал шаг 0 на копии проекта с установленной 4.22 (`1b82792`); каждая правка — с тестом, который падает
на `1b82792`.

- **16.1. Разрешение конфликтов `kit_update.py` (major):** до правки скрипт при конфликте отказывал, а после ручного
  разрешения в проекте снова сливал от старой базы и снова отказывал; строки, которые проект правил, а набор только
  переименовал (`gauntlet/CLAUDE.md` → `gauntlet/PROCESS.md`), давали конфликт. Теперь переименования применяются к
  тексту базы и проекта до слияния, а обновление идёт в два шага: `--stage <каталог>` готовит всё дерево (конфликты —
  с маркерами git) и не меняет проект, `--apply <каталог> --project .` переносит его и отказывает, пока маркер остался
  или файл проекта изменился после этапа. Отказ называет каталог и следующую команду; шаг 0 `INSTALL.md` описывает оба
  шага.
- **16.2. Роли и workflow вне `gauntlet/` (major):** до правки `kit_update.py` клал роли и workflow нового бандла в
  `gauntlet/claude/` и `gauntlet/ci/`, а `install.sh` узнавал штатные версии только по `STOCK_SHA256` (выпуски до
  4.14.2) и своему манифесту; роли 4.18 и 4.22 раскатывались без него, поэтому на копии проекта с 4.22 все четыре роли
  получили `*.gauntlet.new` и остались старыми со ссылками на переименованный файл. Теперь `kit_update.py` сверяет
  `.claude/agents/*` и `.github/workflows/*` проекта с прежним бандлом: штатная версия или изменённая проектом и слитая
  трёхсторонне — `--apply` записывает её SHA-256 в `.claude/.gauntlet-manifest.json`, и `install.sh` заменяет файл на
  месте; `*.gauntlet.new` — только если проект изменил файл после этапа.
- **16.3. Тест перехода на настоящих файлах 4.22:** до правки тест п. 15.1 строил «4.22» из файлов этой ревизии
  обратной заменой имени и синтетическими строками, а роли такой «4.22» не были штатными — тест принимал
  `*.gauntlet.new` как допустимый исход. Теперь роли, `settings.json`, оба workflow, `gauntlet/CLAUDE.md`,
  `REFERENCE.md`, `SOURCES.md`, `gauntlet.properties` и `agy_hooks.py` — байт в байт из бандла 4.22
  (`tests/fixtures/kit-4.22.0/`), правки проекта — по образцу rvl-online (две охраняемые сборки, оверлей, источники
  предметной области, строки рядом с переименованным именем, фильтры путей и окружение workflow, свой хук), и тест
  проверяет точный исход: файлы слиты без конфликтов, роли обновлены на месте, `install.sh` — код `0`.
- **16.4. Ревизия установленного набора:** до правки установленный проект не хранил, какой бандл в нём стоит, и для
  обновления его приходилось искать по PR прежней установки. Теперь `install.sh` записывает ревизию и SHA-256 бандла в
  `.claude/.gauntlet-manifest.json` (ключ `kit`; источник — `GAUNTLET_BUNDLE=<бандл>` или `gauntlet/claude/bundle.json`,
  который оставляют команды корневого `README.md`), остальные ключи манифеста сохраняет, а `kit_update.py --kit-repo
  <клон gauntlet-developer>` находит прежний бандл в истории по этому SHA-256. Для проектов 4.x источник — по-прежнему
  PR прежней установки (`--old`).

### Размеры затронутых файлов бандла

| Файл | Было (4.22.0), байт | Стало (5.0.0), байт |
|---|---:|---:|
| `.claude/agents/checker.md` | 8833 | 8835 |
| `.claude/agents/hardener.md` | 8282 | 8284 |
| `.claude/agents/reviewer.md` | 17983 | 17988 |
| `.claude/agents/specifier.md` | 7634 | 7639 |
| `.claude/settings.json` | 4067 | 4334 |
| `CLAUDE.md` | 279 | 278 |
| `gauntlet/CLAUDE.md` | 21593 | — |
| `gauntlet/INSTALL.md` | 27071 | 37214 |
| `gauntlet/PROCESS.md` | — | 21593 |
| `gauntlet/README.md` | 199760 | 206562 |
| `gauntlet/REFACTOR.md` | — | 5823 |
| `gauntlet/REFERENCE.md` | 81411 | 81415 |
| `gauntlet/RULES.md` | — | 7188 |
| `gauntlet/SOURCES.md` | 16978 | 16980 |
| `gauntlet/adapters/antigravity/README.md` | 53656 | 53662 |
| `gauntlet/adapters/antigravity/agy_hooks.py` | 48329 | 48330 |
| `gauntlet/adapters/antigravity/coordinator.md` | 26309 | 26311 |
| `gauntlet/adapters/antigravity/project/.agents/agents/hardener/agent.md` | 5633 | 5634 |
| `gauntlet/adapters/antigravity/project/.agents/agents/precheck-critic/agent.md` | 4378 | 4379 |
| `gauntlet/adapters/antigravity/project/.agents/agents/precheck-framework/agent.md` | 5406 | 5408 |
| `gauntlet/adapters/antigravity/project/.agents/agents/precheck-mapper/agent.md` | 4921 | 4923 |
| `gauntlet/adapters/antigravity/project/.agents/agents/precheck-refuter/agent.md` | 4624 | 4625 |
| `gauntlet/adapters/antigravity/project/.agents/agents/review-repro/agent.md` | 4122 | 4123 |
| `gauntlet/adapters/antigravity/project/.agents/agents/reviewer/agent.md` | 6478 | 6479 |
| `gauntlet/adapters/antigravity/project/.agents/agents/specifier/agent.md` | 4396 | 4397 |
| `gauntlet/adapters/antigravity/project/GEMINI.md` | 23878 | 23885 |
| `gauntlet/config/gauntlet.properties` | 13577 | 13578 |
| `gauntlet/hooks/guard.py` | 297179 | 297357 |
| `gauntlet/hooks/mode.sh` | — | 1093 |
| `gauntlet/hooks/selftest.py` | 298332 | 298337 |
| `gauntlet/hooks/session_start.sh` | 8537 | 10756 |
| `gauntlet/install.sh` | 25384 | 35947 |
| `gauntlet/prompts/review.md` | — | 4376 |
| `gauntlet/prompts/task-card.md` | — | 3677 |
| `gauntlet/subagents.md` | 97920 | 97928 |
| `gauntlet/templates/CODEOWNERS` | — | 1088 |
| `gauntlet/templates/pr-body.md` | — | 1490 |
| `gauntlet/templates/task-card.md` | — | 2671 |
| `gauntlet/tools/kit_update.py` | — | 19065 |
| `gauntlet/tools/prose_check.py` | 46507 | 48288 |

## Ревизия 4.22.0 — 2026-12-06

Правки по контракту `docs/drafts/kit-4.22.0/contract.md` (редакция 8): журналы и самодиагностики A1 пары 1 стенда
`gauntlet-bench` (issue `#26`) и сверка ревью PR #31 / #32. Манифест насчитывает `88` файлов; самопроверка `selftest.py` —
`3753` проверок (`0 failed`).

### Что изменилось

- **Ожидание фонового прогона и сабагента (`stop_gate.py`, `session_start.sh`, `agy_hooks.py`, `CLAUDE.md`, `REFERENCE.md`,
  `.claude/agents/hardener.md`, метод приложение C):** до правок набор запрещал заканчивать ход во время прогона (`CLAUDE.md:26`,
  `:69`, `REFERENCE.md:209–213`), поэтому сессии A1 ждали фоновые задачи и сабагентов самодельными циклами на переднем плане (~80 мин
  простоя на шаге 1 и ~18 мин на шаге 3: пока идёт `timeout … tail -F | grep`, среда не доставляет уведомления), а Stop-хук не видел
  живой `--run-logged` этой рабочей копии и запускал второй Gradle в тот же `build/`. Теперь `session_start.sh` экспортирует
  `GAUNTLET_SESSION_ID` через `CLAUDE_ENV_FILE`, а `--run-logged` до конца вывода сводки (`exit code:`, `flush`) держит разделяемую
  блокировку `fcntl.flock` (`LOCK_SH`, без наследования дескриптора дочерними процессами, с повтором до `2` с только на
  `EWOULDBLOCK`/`EAGAIN`; при занятости дольше этого срока, при любой другой ошибке, включая `EACCES`, и когда сам файл не
  открылся или это не обычный файл (ссылка, каталог, fifo, каталог состояния без права записи), прогон идёт без блокировки и пишет
  причину в `stderr`) файла живости `logged-run-<модуль>-<тег>.live` и JSON-метку очереди `.turn` (`pid`, `task`, `started`,
  `session`). В `gate()` проверки модуля сериализуются блокировкой `.probe` (`LOCK_EX | LOCK_NB` с повтором до `2` с — срок один на
  обход всех затронутых модулей: посторонний держатель этих файлов не задерживает хук дольше, сколько бы модулей ни было, а модули,
  до которых срок не дошёл, не пробуются; `.probe` не взят, не открыт или не обычный файл — прежний путь без проверки `.live` и
  строка о причине в `stderr`), проверяют `.live` (`LOCK_EX | LOCK_NB`) до ранних выходов по `last-stop`/`last-green` и включают
  ветку живого прогона только при читаемой метке `.turn` с живым `pid` (число, которое не помещается в PID, — не живой процесс),
  связанной задачей (`covering_tasks` / `covered_tasks`) и — для отпуска основного агента Claude Code —
  совпадающей сессией (иначе хук проверяет дерево обычным путём: засчитывает зелёный результат этого дерева —
  прежнюю зелёную метку или штамп `logged-green`, — иначе запускает Gradle сам; то же после трёх отпусков, и
  сообщение отпуска Gradle не обещает): Gradle не запускается, метки `last-green`, `last-stop` и `last-red` не
  пишутся и не удаляются, основной агент Claude Code (`Stop`) отпускается с `systemMessage` не больше `3` раз на
  одном дереве (`<key>.live-releases`, запись `{"tree", "count"}`: отпуски считаются по ключу сессии и дереву,
  счёт читается, сверяется с пределом и растёт под блокировкой ключа сессии; на другом дереве он начинается с `1`,
  а зелёный результат любого вида — штамп `--run-logged`, зелёный Gradle хука, прежние `last-green` и `last-stop`
  — и конец прогона его не сбрасывают), а `SubagentStop` и события `agy` (`vendor: "agy"` из `agy_hooks.py` у
  рабочей области и роли `--agent`) удерживаются кодом `2` в пределах `--max-attempts` (у `hardener` — `2`, затем отпуск с `NOT done`
  и `Wait for the run to finish;`; при ошибке записи счётчика в каталог `0555` — прежний путь без traceback). В `CLAUDE.md`,
  `REFERENCE.md`, `hardener.md` и приложении C инструкции закреплены запуск долгих прогонов только с `run_in_background` (без
  `nohup`/`setsid`/`disown`/`&`), завершение хода без циклов ожидания основным агентом и ожидание своего прогона без завершения хода
  сабагентом (включая обязанность дождаться результата и после отпуска по `--max-attempts`), запуск `specifier`/`hardener`/`reviewer`
  на переднем плане, `exit code:` в выводе прогона и запрет отчёта/PR до результата прогона.
- **Подсказки и охрана в `guard.py` (`guard.py`, `agy_hooks.py`, `REFERENCE.md`, `selftest.py`, `gauntlet/README.md`):** до правок
  ложные отказы пары 1 на inline-коде (`python3 -c`, heredoc с охраняемыми именами) и на путях из переменных (`cp … $D/`, `$(…)`)
  возвращали только общий текст о владельце файлов. К отказу текстовой сверки на `inline_code(words)` (`protected_reason` и
  `user_config_mention`) дописана нейтральная к вендору подсказка о проверке всего текста inline-кода и штатных инструментах
  (`file read or search tool` или `cat`/`rg`/`sed -n`, `file write or edit tool`), а к отказам из-за неразрешимого после `expand()`
  пути записи (`$`/обратная кавычка), ушедшей в подстановку цели (`cp`/`mv`/`ln`/`install` без `-t` на последнем слове сегмента с
  подстановкой) и текстовой сверки сегмента с подстановкой — указание раскрыть путь (`spell the path out`); в режиме `install -d` и
  `--directory` целью считается каждый операнд (прежде — только последний, и каталог в охраняемом пути создавался, если стоял не
  последним), а отказ на таком операнде указания раскрыть путь не несёт — и когда подстановка стоит в значении опции
  (`-m $(…)`, `--mode=$(…)`), а отклонённый каталог написан буквально; запись, слова которой продолжаются подстановкой (`$(…)`,
  обратные кавычки, `$((…))`, `<(…)`, `>(…)`), судится той же веткой, что путь из переменной, — по тексту всей команды вне кавычек и
  по словам этой же команды после подстановки, в кавычках и без (оператор для сверки прежде вырезался по `;`, `&&`, `||` и переводу
  строки без учёта вложенности, а подстановка процесса подстановкой не считалась); ролям с областью (`hardener`, `specifier`) такая
  запись отказана всегда; из текста в кавычках сверка пути из переменной или подстановки берёт значения присваиваний (с элементами
  массива и списком `for … in`) и тела подстановок, склеивая куски слова, — по всей командной строке и для кода вложенной
  оболочки; слова присваиваний читаются из исходного текста строки, а строка с заменёнными кавычками служит только для поиска
  границ простых команд: значение в кавычках, которое начинается с перевода строки или `;`, сверяется, как оно написано
  (прежде текст в кавычках не сверялся: защищённое имя в значении присваивания или в теле подстановки сверку проходило), прочий текст
  в кавычках остаётся текстом аргумента; перенаправление в путь из переменной или подстановки сверяется как текст так же, как команда
  записи (прежде не сверялось), по `$PWD` и `$CLAUDE_PROJECT_DIR` — когда строка может дать переменной другое значение (её имя стоит
  в строке отдельным словом), а роли с областью отказано, если слово перенаправления начинается с подстановки или держит такую
  переменную; `expand()` раскрывает `$PWD` и `$CLAUDE_PROJECT_DIR` только как целое имя переменной (прежде `$PWDX` читалось как
  `$PWD` и буква `X`); `--log` прогона `stop_gate.py --run-logged`, слово которого целиком или частью даёт переменная или
  подстановка, — отказ всем ролям с указанием написать путь, какая бы по счёту подстановка простой команды это слово ни давала
  (прежде слово с переменной судилось как написанный путь, а слово из подстановки в команду не входило, и `--log` оставался без
  значения); read-only роль слышит объяснение своей роли и то же указание; исключение — `$PWD` и `$CLAUDE_PROJECT_DIR` (и
  `${PWD}`, `${CLAUDE_PROJECT_DIR}`), значения которых guard знает: основной агент и роли с областью получают такой путь как
  написанный, если строка эти переменные не задаёт, read-only ролям — отказ; `--log` среди слов прогона после подстановки судится
  как названный им файл (прежде эти слова не читались); закавыченные участки строки guard определяет одним сканером по правилам,
  общим для bash и zsh: внутри двойных кавычек `$( … )`, обратные кавычки, `${ … }`, `$[ … ]` и `$(( … ))` открывают свой
  контекст кавычек, строка кончается там, где её кончает оболочка, а обратная косая черта перед кавычкой вне кавычек строки не
  открывает; тот же сканер делит строку везде, где guard смотрит на кавычки, — нейтрализация строки, слова простой команды, слово
  цели перенаправления и разделителя heredoc, границы подстановок и простых команд, конвейер в оболочку, текстовая сверка,
  выключатель хуков и расположение git (прежде пары кавычек искал плоский шаблон без вложенности, а у деления на простые команды
  и у шаблона слова была своя модель: кавычка внутри того, что держит строка в двойных кавычках, закрывала саму строку, команда
  после неё читалась как текст в кавычках, а буквальное имя программы за `"$( … "…" … )"` — как собранное); подстановку в
  обратных кавычках guard читает как `$( … )` с тем же телом — оно кончается на следующей неэкранированной обратной кавычке,
  какие бы кавычки в нём ни стояли, — и судит как такую подстановку, в том числе в слове пути записи и `--log` в двойных кавычках
  (прежде у read-only роли вне проекта и в `--log` такое слово читалось как написанный путь), а в тексте отказа слово названо
  так, как оно написано; строке, которую bash и zsh читают по-разному, — кавычка внутри `"${ … }"`, `"$[ … ]"` или `"$(( … ))"`,
  которую bash считает парой, а zsh символом, круглая скобка внутри `"$[ … ]"` — отказано всем ролям с указанием разбить команду
  на простые (`The guard cannot judge this command`); команду guard узнаёт по имени: команде, имя которой в строке не написано
  буквально — собрано подстановкой, переменной или раскрытием фигурных скобок, содержит шаблон (`*`, `?`, `[…]`) либо написано как
  `=имя`, вместо которого zsh ставит путь программы, — отказано всем ролям с указанием написать команду целиком
  (`spell the command out`), и правила git «только человек» собранным именем не обходятся (прежде guard такую команду не судил); имя
  команды — последняя часть пути её слова: где оно написано буквально, а переменная или подстановка даёт только каталог программы
  (`$JAVA_HOME/bin/java -version`, `"$(git rev-parse --show-toplevel)"/gradlew gauntletFast`), команда судится по этому имени, как
  написанная целиком, — когда каталог даёт одно слово: в двойных кавычках — переменная (`$ИМЯ`, `${ИМЯ}`), подстановка или
  раскрытие с оператором, которое даёт одно слово (`"${JAVA_HOME:-/usr}/bin/java"`; операторы — закрытый список: `-`, `=`, `+`,
  `?` с двоеточием и без, `#`, `%`, `/` и `:` перед числом), а вне кавычек — переменная окружения (имя из заглавных букв,
  которому строка не даёт значения и которое не ставит сама оболочка); имя переменной среди аргументов программы, которая только
  печатает или ищет (`echo`, `printf` без `-v`, `printenv`, программы поиска guard), значения ей не даёт
  (`printenv JAVA_HOME && $JAVA_HOME/bin/java -version`); в закавыченной части слова скобки, `&`, `[`, `]`, `{`, `}`, `*` и `?`
  — символы имени и собранным его не делают (`"$HOME/JDK (LTS)/bin/java"`, `"./[LTS]/bin/java"`), кроме `{}`, вместо которого
  `find` и `xargs` ставят имя; подстановка и раскрытие с оператором вне кавычек, раскрытие, которое даёт несколько слов (`"$@"`,
  `"${A[@]}"`, `"${!P@}"`), позиционный параметр, фигурные скобки или шаблон вне кавычек перед написанным именем и переменная
  вне кавычек, которой строка даёт значение, — то же собранное имя: оболочка делит такое слово на несколько, и командой
  становится первое (прежде слово с переменной судилось по последней части пути, а слово, которое начинается с подстановки,
  не судилось); в коде, который оболочка читает ещё раз (`eval`, `env -S`, код для вложенной оболочки), собранным именем считается и
  подстановка в кавычках перед именем, а переменная в кавычках читается как переменная вне кавычек; переменная на месте самого имени
  — отказ и тогда, когда её значение guard знает (`$PWD`, `$CLAUDE_PROJECT_DIR`); `command -v` и `command -V` — поиск,
  а не запуск, и отказа не дают, причём поиск guard узнаёт по разобранным опциям самой обёртки `command` (`-p`, `-v`,
  `-V` раздельно и слитно в любом порядке, до `--`), а не по тексту простой команды: тот же текст в аргументе или в
  значении присваивания отказа не снимает — ни у собранного имени, ни у запрета сабагентам на CLI другого вендора; у
  `eval` слово-команда — первое слово кода, который он исполняет, а шаблон, фигурные скобки и переменная дальше в
  коде — аргументы; `--` перед кодом `eval` кода не скрывает (прежде код после `eval --` не судился); команда за обёрткой, которая её
  запускает, судится как сама команда: за словами оболочки `coproc`, `builtin`, `command`, `exec`, `time`, за словами zsh —
  модификаторами команды `noglob`, `nocorrect`, `-` и циклом `repeat` со счётчиком (счётчик может дать и подстановка: слово-команда
  читается за ним), — за программами `env`, `nice`, `nohup`, `setsid`, `timeout`, `stdbuf`, `sudo`, `doas`, `ionice`, `chrt`,
  `taskset`, `caffeinate`, `arch`, `flock`, `xargs` (и под именами GNU `gtimeout`, `genv`, `gnice`, `gnohup`, `gstdbuf`, `gtime`,
  `gxargs`) и за апплетом `busybox` и `toybox` (прежде guard снимал `sudo`, `command`, `exec`, `nohup`, `time`, `env`, `timeout`,
  `nice`, `setsid`, `stdbuf` и `xargs`, связку опций из нескольких букв не разбирал, а присваивание перед командой, значение которого
  кончается именем обёртки, принимал за обёртку); подстановка без кавычек на месте значения опции или первого операнда обёртки
  (`timeout $(…) <команда>`) читается как слово-команда, и команде отказано, как при собранном имени; `cd` за обёрткой, которая
  запускает другой процесс, каталог оболочки не меняет (прежде guard судил следующую команду в новом каталоге), каталог из `env -C` и
  `sudo -D` относится только к их команде, `busybox --install` — запись в названный каталог; тело функции судится как команды строки
  и в записи `function f { …; }` (прежде первая команда такого тела стояла в одной простой команде с именем функции и не судилась), а
  `cd` в теле функции исполняется при её вызове: после тела каталог — один из двух известных, до тела и
  тот, в котором тело кончается, и запись судится в каждом из них, как при известном каталоге, без
  текстовой сверки всей строки (прежде guard считал такой `cd` исполненным); неизвестен хотя бы один из
  двух — запись сверяется с текстом строки; строке, где имя функции даёт подстановка (zsh такое принимает),
  отказано, как при собранном имени команды: где за подстановкой начинается тело, guard не читает; предел записан в разделе 3
  `REFERENCE.md`: запись guard узнаёт по имени команды, собранное имя команды — отказ, каталог программы перед написанным именем
  может дать переменная или подстановка в двойных кавычках (её значения guard не знает), путь записи из переменной или подстановки
  сверяется как текст, а путь, собранный при исполнении из частей без явного охраняемого имени, guard не видит, страховка — проверка
  CI `gauntlet kit unchanged`; фоновый запуск `stop_gate.py --run-logged` средствами оболочки отклоняется с указанием использовать
  `run_in_background`: `&` судится по списку целиком — с `&&`, `||` и конвейером, с группой `{ …; }`, подоболочкой `( … )` и
  составной командой (`if`, `while`, `for`, `case`), — прогон считается и в коде вложенной оболочки (`bash -c`, `sh -c`), в коде
  `eval`, в подстановке и при слове скрипта из переменной или подстановки, так же отклоняются `coproc` (и за `repeat` со счётчиком в
  zsh), `nohup` и `setsid` (прежде строка резалась по `;`, `&&`, `||` и переводу строки, и `&` относился к последнему куску); `|&` —
  конвейер, а не фон, `disown` называется в причине только после фонового задания с прогоном и сам отказа не даёт, слова
  `stop_gate.py` и `--run-logged` среди аргументов программы поиска (`rg`, `grep`, `git grep`) и программы печати (`echo`,
  `printf`, `print`) — не запуск: ни отказа фону, ни проверки `--log`; слова программы печати судятся как запуск, когда
  строка передаёт напечатанное дальше (конвейер, в том числе `| sh` и `| bash`, подстановка, подстановка процесса, команда
  `coproc`) или может дать имени программы другой смысл (определение функции, `alias`, `eval`) (в `agy`, куда `agy_hooks.py`
  передаёт `"vendor": "agy"` и в `pre-tool`, сохраняется решение 2.13 с `WaitMsBeforeAsync` не меньше `10000`).
- **`report_check.py --run`: отключение фильтров атрибутов на всех перезапусках `git` (`tools/report_check.py`):** в 4.21.0 фильтры
  гасила только проверка чистоты дерева `Repo.dirty()` — одним переопределением на каждый найденный ключ, с именем драйвера,
  прочитанным как UTF-8 с заменой; перезапуск `git status`, `git ls-files -m` и `git blame <файл>` из отчёта шёл без переопределений
  и при назначенном в `.gitattributes` драйвере запускал `filter.<драйвер>.clean`, а драйвер с именем не в UTF-8 запускался и в
  `Repo.dirty()`. В `ce26f7a` общий помощник `git_filter_overrides()` стал передавать `-c filter.<x>.clean=`,
  `-c filter.<x>.process=`, `-c filter.<x>.smudge=` и `-c filter.<x>.required=false` в `Repo.dirty()` и в перезапуск `git status`;
  `git ls-files -m` и `git blame` фильтр по-прежнему запускали, имя не в UTF-8 не гасилось, а пустое имя драйвера (`filter..clean`)
  помощник отклонял, и отчёт получал «рабочее дерево не чистое». Теперь помощник читает имена ключей в байтах
  (`git config --null --name-only --list`) и гасит каждый драйвер, у которого в конфигурации есть ключ `filter.<имя>.clean`,
  `.process`, `.smudge` или `.required`: имя может быть пустым и состоять из любых байтов — в аргументы `-c` они уходят без
  перекодировки; переопределения стоят в `Repo.dirty()` и в `runnable()` до ветвления по подкоманде, то есть во всех перезапусках
  `git`. Драйвер с `=` в имени через `git -c` не погасить — аргумент делится на ключ и значение по первому `=`: команды не
  перезапускаются, а причина в отчёте называет ключ литералом байтов (`b'filter.a=b.clean'`), по которому он восстанавливается
  побайтно; прежде отчёт говорил «рабочее дерево не чистое (1 путей…)» — так же, как при сбое `git config` и `git status`, которые
  теперь тоже доходят до отчёта своей причиной. Перевод строки в ключе Git не допускает. На NUL Git сам обрывает имя
  ключа при чтении конфигурации: раздел `[filter "a<NUL>b"]` он перечисляет как `filter.a`, драйвера из такого раздела не
  получается, и гасить нечего; если усечённое имя само оказывается полноценным ключом (раздел с именем `a.required<NUL>b`
  Git перечисляет как `filter.a.required`), помощник обрабатывает его как ключ драйвера `a` и гасит этот драйвер.

### Размеры затронутых файлов бандла

| Файл | Было (4.21.0), байт | Стало (4.22.0), байт |
|---|---:|---:|
| `.claude/agents/hardener.md` | 7836 | 8282 |
| `gauntlet/CLAUDE.md` | 21529 | 21593 |
| `gauntlet/README.md` | 197674 | 199760 |
| `gauntlet/REFERENCE.md` | 75311 | 81411 |
| `gauntlet/adapters/antigravity/agy_hooks.py` | 48295 | 48329 |
| `gauntlet/hooks/guard.py` | 213877 | 297179 |
| `gauntlet/hooks/selftest.py` | 296612 | 298332 |
| `gauntlet/hooks/session_start.sh` | 8096 | 8537 |
| `gauntlet/hooks/stop_gate.py` | 101739 | 116653 |
| `gauntlet/tools/report_check.py` | 136446 | 138038 |

## Ревизия 4.21.0 — 2026-12-05

Правки по контракту `docs/drafts/kit-4.21.0/contract.md` (редакция 3): журналы и отчёт пары 1 стенда `gauntlet-bench`
(issue `#26`) и сверка ревью PR #30 / #31. Манифест насчитывает `88` файлов; самопроверка `selftest.py` — `3745` проверок
(`0 failed`).

### Что изменилось

- **Старт серии с контрольным прогоном `scope=all` на базе (метод §8.3, `coordinator.md`):** до правок старт по слову
  `coordinate` не требовал прогона на голове основной ветки, и оба координатора пары 1 узнали о долге базы стенда
  (`CatalogService` с CC 6 и `PreserveStackTrace`, 14-строчный дубль репозиториев в памяти) только в конце серии, когда
  выкат потребовал зелёного `gauntlet (scope=all)`. Теперь до первой задачи координатор гоняет
  `./gradlew gauntlet -Pgauntlet.scope=all` в копии на голове основной ветки (`git worktree add ../verify <SHA>`, Docker
  поднят; в `agy` — `stop_gate.py --run-logged gauntlet --timeout 0` с `GAUNTLET_GRADLE_ARGS="-Pgauntlet.scope=all"`; при
  `module=` — для каждой охраняемой сборки из её каталога или с `--module <m>`, код выхода 2 выбора модуля — ошибка
  команды, не красный гейт), пишет в план SHA и итог по гейтам (при нескольких сборках — по модулям, с SHA), а красный
  прогон ставит в план шагом гигиены первым шагом серии или решением владельца «долг базы принят» с перечнем гейтов.
- **Реестр `verified-docs.md` с шага 1 (`subagents.md` 2.6, 4.2, 4.4; метод §8.3 п. 2; `coordinator.md`,
  `precheck-framework`):** до правок реестр был необязательным («Координатор может вести…»), и в B1 карточки 4.2 и 4.4 на
  шагах 2–3 заново разбирали те же `spring-web 7.0.8` и `jackson-databind 3.1.4` (9 запусков `precheck-refuter`, 0
  опровержений). Теперь координатор ведёт реестр с шага 1 и записывает в него каждый доказанный факт 4.2 при приёмке
  отчёта; на шагах 2..N карточка 4.2 пропускается по утверждению, когда `docs_registry.py --query` с координатами сборки
  находит его `VALID`-запись (`--verify` всего реестра — уборка `STALE`/`INVALID`, пропуску 4.2 для других утверждений не
  мешает), а опровергатель 4.4 идёт только по новым несущим утверждениям шага.
- **Проверка доставки промпта шага (приложение D, метод §8.3 п. 4, `coordinator.md`):** до правок пропавший промпт
  (пара 1, шаг 1) и промпт без задачи (`step-1-prompt.md` в B1) сессия не замечала. Теперь первым сообщением сессия
  выводит строку «Задача: <тема>, оценка <N> ч» из раздела «Задача» рядом со строкой статуса хуков; координатор или
  владелец сверяет её с промптом, а без строки или с другой оценкой сессию останавливают и передают промпт заново.
- **Карточки `checker` без правок отслеживаемых файлов (`subagents.md` §1 п. 6 и 4.4, `checker.md`,
  `precheck-refuter`):** до правок карточка 4.4 говорила «попытка его воспроизвести (в копии)», и в A1 (шаг 3) сабагент
  после отказа guard на `sed -i` внёс ту же правку через `sed >` и `cp`. Теперь карточка не правит отслеживаемые файлы ни
  в рабочем дереве, ни в копии: опыт с правкой идёт патчем (`diff -u`) в отчёте, его применяет координатор `git apply` в
  отдельной копии и прогоняет сам.
- **Быстрый выход `hardener` при зелёном старте (роль `hardener` обоих адаптеров):** до правок роль вела ручной аудит и
  при чистом старте (B1, шаг 2: 20 минут при `mutationGate` 220/220 и `gherkinMutation` 642/642). Теперь при первом
  `mutationGate` без `SURVIVED`, `NO_COVERAGE` и `RUN_ERROR` и первом `Gherkin mutation: OK` без строк `GHERKIN LOOKUP`
  роль проверяет только step-определения изменённых фич (каждый параметр используется, исход проверяется — правило 7) и
  ожидание потоков в изменённых тестах (защёлки или Awaitility, без `Thread.sleep`) и завершает работу итогом.
- **Второй ревьюер другой модели по классу риска (метод §1.1 п. 32, §8.3 п. 2 и приложение D, `subagents.md` 2.6 и «Режим
  Турбо», `coordinator.md`):** до правок правила, когда оправдан второй ревьюер Турбо (`subagents.turbo.reviewer`, 10–20
  мин на шаг), не было. Теперь координатор рекомендует владельцу включить его для шагов класса «высокий» (конкурентность,
  деньги, транзакции, брокер, ПДн), а для «низкий» и «средний» — по решению владельца, по умолчанию без него; решение — в
  плане и в строке промпта `Турбо: on (grok, reviewer=on|off) | off` (второй ревьюер запускается только при `reviewer=on`,
  при `reviewer=off` карточки идут в Турбо без него). В `agy` второго ревьюера Турбо нет: для класса «высокий» координатор
  рекомендует внешнего ревьюера на PR.
- **Escape-записи Unicode в параметрах инструментов (`REFERENCE.md`, раздел 1):** до правок правила не было, и у
  координатора A1 в журнал и архив попал сам символ U+00A0 вместо его escape-записи. Теперь невидимый или спорный символ в
  тексте, который пишет инструмент, называется кодом (`U+00A0`), а сам символ или escape-запись вставляются из скрипта
  (`chr(0x00A0)`) с проверкой байтов (`od -c`, `grep -P`).
- **`report_check.py`: escape-записи, `git diff`, режим `--reviewer` (`tools/report_check.py`):** до правок цитата с
  символом U+00A0 не совпадала со строкой исходника с его escape-записью (A1: `squeeze` убирал пробельный U+00A0, а шесть
  знаков escape-записи оставались), `git diff` не перезапускался (код `3` в B1 на команде только для чтения), а
  `--reviewer` печатал одинаковое «OK» и после сверки с git, и после проверки одной формы вне git (B1, шаг 3). Теперь
  escape-записи `\uXXXX` и `\UXXXXXXXX` (пара суррогатов — один символ) на обеих сторонах сравнения приводятся к символу до
  `squeeze`, экранированная обратная косая (`\\u0041`) остаётся как есть, а проверка пустой группы `bare()` выполняется
  после `unescape_unicode` и удаления пробелов (`fragments()`), отклоняя группы без текста после раскрытия (например,
  `U+0020` с многоточием или одиночный `U+00A0` в escape-записи) в цитатах файлов и выводе команд при сохранении `«»` для
  пустой строки; `diff` входит в `GIT_SUBCOMMANDS` и перезапускается только без рабочего дерева — два проверенных коммита
  (`A B`, `A..B`, `A...B`) или `--cached`/`--staged` (с путями после `--`), с `--no-ext-diff --no-textconv`,
  `--submodule=short` и `-c diff.autoRefreshIndex=false` (также для `show`/`log`; `Repo.dirty()` отключает фильтры
  `clean`/`process`, чтобы фильтры и `diff.external` подмодуля не запускались, а `.git/index` не менялся; diff против
  рабочего дерева, `--no-index`, `--submodule*`, `--output`, `--ext-diff`, `--textconv` и опции, способные поглотить
  аргумент ревизии, отклоняются); `--reviewer` печатает режим: `OK (сверено с git, база <ref>)`, `OK (только форма: вне
  git)`, при находках — тот же хвост, при неопределённой базе — `база не определена`, при явном `--repo <каталог вне git>`
  — код `1` с находкой `--repo <каталог>: не рабочее дерево git` и подписью `(вне git)`, а в `--json` — поле `mode` (`git` | `form`).
- **Checkstyle `UnusedImports` в шаблоне (`config/checkstyle.xml`):** до правок правила в `TreeWalker` не было, и в B1
  (шаг 3) 4 из 6 замечаний `minor` ревью были неиспользуемыми импортами и полными именами классов. Теперь
  `<module name="UnusedImports"/>` (с `processJavadoc` по умолчанию: импорт, нужный только Javadoc, считается
  используемым) ловит неиспользуемый импорт в области `checkstyleGate`; полные имена классов в коде правилом Checkstyle
  не ловятся и остаются ревью. **Последствия для установленных проектов:** в `scope=changed` правило проверяет только
  изменённые файлы, а в `scope=all` (ночной прогон, выкат, `gauntlet (scope=all)`) старые неиспользуемые импорты дадут
  красный `checkstyleGate` — до выката нужен шаг гигиены или правка импортов.
- **Пути с пробелами в `integrity-allowlist.txt` (`IntegrityCheck.java`, `TestCensus.java`, `GherkinIo.java`,
  `GherkinModel.java`, `integrity-allowlist.txt`):** до правок три читателя делили строку по пробелам и брали второй токен
  как правило, поэтому путь с пробелом выражался только глобом. Теперь после отрезания комментария последний токен вида
  `[A-Z]\d+` — правило, а всё до него — глоб с необязательным суффиксом `:<строка>`; если последний токен не похож на
  правило, строка читается по-прежнему (первый токен — глоб, второй — правило). `TestCensus` строку не учитывает: запись
  `T6` с `:<строка>`, как и в 4.20.0, ничего не принимает. В шапке `integrity-allowlist.txt` — пример с пробелом и
  напоминание, что причина пишется после `#`.
- **Подпроверка `forks` в `tests/test_gradle_e2e.py` (репозиторий, в бандл не входит):** до правок вариант `forks`
  (`maxParallelForks = 2`, `forkEvery = 1` в `tasks.withType(Test)` до строки `apply`) допускал для переписи приёмки
  только «1 of 1» или `ACCEPTANCE ERROR cannot read the message stream` и иногда падал на других исходах гонки двух JVM,
  пишущих один поток `jvm-1.ndjson` (без `testCaseFinished` → «0 of 1» + F2; при перезаписи `gherkinDocument` второй
  JVM `pickle` первой получает строку `-1` в `GherkinStreams`, и перепись видит 2 сценария `{-1, 9}` → «1 of 2» + F2,
  «0 of 2» + F2 или «2 of 2»). Сценарий не изменился, обязательные утверждения прежние (красная сборка, «gherkinMutantsRun
  ran with maxParallelForks=2, forkEvery=1: its controls prove nothing», нет «Gherkin mutation: OK»); утверждение о
  переписи выделяет все строки переписи (`Acceptance census:`, `ACCEPTANCE F2`, `ACCEPTANCE ERROR`) целиком и сверяет их
  точный упорядоченный набор (с учётом повторов) со списком исходов гонки `FORKS_CENSUS` — любая лишняя или продублированная
  строка переписи роняет тест (`ForksCensusMatchTest` проверяет отказ на лишней строке `Acceptance census: 3 of 3 …`).

### Размеры затронутых файлов бандла

| Файл | Было (4.20.0), байт | Стало (4.21.0), байт |
|---|---:|---:|
| `.claude/agents/checker.md` | 8546 | 8833 |
| `.claude/agents/hardener.md` | 7330 | 7836 |
| `gauntlet/REFERENCE.md` | 74606 | 75311 |
| `gauntlet/adapters/antigravity/coordinator.md` | 23333 | 26309 |
| `gauntlet/adapters/antigravity/project/.agents/agents/hardener/agent.md` | 4927 | 5633 |
| `gauntlet/adapters/antigravity/project/.agents/agents/precheck-framework/agent.md` | 5270 | 5406 |
| `gauntlet/adapters/antigravity/project/.agents/agents/precheck-refuter/agent.md` | 4258 | 4624 |
| `gauntlet/config/checkstyle.xml` | 4593 | 4946 |
| `gauntlet/config/integrity-allowlist.txt` | 1484 | 1782 |
| `gauntlet/subagents.md` | 94608 | 97920 |
| `gauntlet/tools/IntegrityCheck.java` | 80065 | 80959 |
| `gauntlet/tools/TestCensus.java` | 37511 | 38271 |
| `gauntlet/tools/gherkin/GherkinIo.java` | 22370 | 22845 |
| `gauntlet/tools/gherkin/GherkinModel.java` | 6962 | 7030 |
| `gauntlet/tools/report_check.py` | 128378 | 136446 |

## Ревизия 4.20.0 — 2026-12-05

Правки по итогам слепой панели пары 1 стенда `gauntlet-bench` и сверки ревью PR #29 / #30 (issue `#26`). Манифест насчитывает
`88` файлов; самопроверка `selftest.py` — `3745` проверок (`0 failed`).

### Что изменилось

- **Вердикт `GHERKIN LOOKUP` для колонок `Examples`, код шага которых отвергает изменённое значение до сервиса
  (`GherkinModel.java`, `GherkinGenerator.java`, `GherkinGlue.java`, `GherkinIo.java`, `GherkinSlowest.java`,
  `GherkinVerdict.java`, `GherkinCli.java`, `gherkin-tasks.gradle`, `integrity-allowlist.txt`, `stop_gate.py`, роли,
  `CLAUDE.md`, `REFERENCE.md`):** до правок любой сбой в шаге считался убийством мутанта, поэтому колонка с именем случая
  (`<случай>`), по которой `switch` или `Map` в коде шага выбирал готовый JSON и бросал `IllegalArgumentException` на
  изменённом символе (или шаг сам разбирал значение через `URI.create`/`LocalDate.parse` до запроса), проходила гейт зелёной,
  хотя сервис мутированное значение не видел. Генератор теперь пишет в `manifest.tsv` столбцы `outline` и `uses_kind`
  (`context`/`action`/`outcome` для `en` и `ru` с наследованием вида у `And`/`But`/`*`/`И`/`Но`; старые 7- и 8-колоночные
  манифесты читаются как раньше), `failureOutcome` отмечает исключения, чей верхний не-JDK кадр лежит в том же элементе
  classpath glue, что и класс метода шага перед `✽.`, `assertionType` проверяет как суффиксы имени, так и наследование от
  `java.lang.AssertionError` по файлам классов на `--glue` (`GherkinBytecode.parseClass`, `superName`) и платформенному
  загрузчику JDK (в том числе в счётчике «by a non-assertion exception»), а вердикт группирует убитых мутантов по колонке и
  при падении всех убитых мутантов колонки не-assertion исключением из glue на первом использующем её шаге `context`/`action`
  выдаёт `GHERKIN LOOKUP … (line <N>) - step code rejects the changed value before the service` (где `<N>` — строка шага в
  исходном `.feature` по `GherkinSlowest.sourceLineMap`) с кодом `1` и не заносит фичу в кэш проверенных. Разрешение человека
  в `integrity-allowlist.txt` — `<путь>:<строка структуры> F4` (номер строки структуры обязателен, запись без `:<строка>` не
  принимается; путь фичи разрешается как для `F3` без разыменования ссылок); строка `GHERKIN LOOKUP` выносится в краткие
  сводки Stop-хука и `--run-logged`, а правило добавлено в `specifier`, `hardener`, `reviewer` обоих адаптеров, `CLAUDE.md` и
  `REFERENCE.md`.
- **`--verify-green` проверяет только запись каталога состояния хука (`stop_gate.py`, `REFERENCE.md`, роли `reviewer`):**
  до правок `--verify-green` доверял соседнему штампу `<лог>.stamp.json` вне репозитория (поля штампа агент того же
  пользователя мог вычислить и записать сам), а также логу Stop-хука `build/gauntlet/<задача>-hook.log` и прогону другого
  связанного `worktree` того же коммита. Теперь `--verify-green <задача>` только читает существующий каталог состояния
  `.git/gauntlet-hook` (не создавая его), через общий с `logged_green` помощник `read_logged_green_stamp` (`O_DIRECTORY |
  O_NOFOLLOW` + `read_regular_no_follow`, без следования ссылкам и без блокировки на FIFO) ищет запись
  `logged-green-<задача>-<модуль>-<тег>.json` этой или покрывающей задачи (`gauntlet` для `gauntletFast`) с совпадающими
  `exit_code == 0`, модулем, `repo_common`, отпечатком дерева и окружением Gradle (`gradle_environment`), а затем через
  `read_regular_no_follow` сверяет `log_sha256` записи с кандидатами (`--log`, чей родитель открывается как в `--run-logged`,
  и путь по умолчанию той задачи, чья запись подошла, с `O_NOFOLLOW` на родителе). Штамп рядом с логом и
  `build/gauntlet/<задача>-hook.log` больше не принимаются: проверяется только прогон `--run-logged` этой рабочей копии
  (после прогона самого Stop-хука или в связанном `worktree` без своего `--run-logged` возвращается код `1`, и `reviewer`
  запускает `--run-logged gauntletFast`).
- **Адаптер Antigravity: причина обрывов на пути до модели, предел записи `60 строк / 6 КБ`, нарезка карточек и `/tmp`
  (`GEMINI.md`, `coordinator.md`, `gauntlet/adapters/antigravity/README.md`, `docs/decisions.md`):** до правок решение 2.14 и
  файлы адаптера приписывали обрывы «network issue» / «Model unavailable» таймеру 60 с без данных в потоке и задавали предел
  `100` строк на вызов `write_file`/`edit_file` (расходясь с шаблонами VM), без правила о размере карточки и без запрета на
  запись временных файлов в собственный каталог `agy` под `~/.gemini` (закрытый `deny`). По логам `agy` (`29` повторов, `0`
  ответов `503`/`429`, `20` `Post …: EOF`, `9` `unexpected EOF` по 30-секундному такту пробы VPN и коротких таймаутов простоя)
  причина пересмотрена в решении 4.20.3: молчащее соединение закрывают прокси или VPN на пути до модели; предел записи в
  `GEMINI.md` (`23 878` байт ≤ `24 000`) и `coordinator.md` приведён к `60` строкам и `6` КБ (после любого обрыва —
  «Model unavailable», `unexpected EOF`, «network issue» — `30` строк и `3` КБ без повтора того же вызова), против долгого
  первого ответа закреплены свежая сессия на шаг и короткий промпт, в `coordinator.md` добавлены нарезка карточки по `3–5`
  пунктов чек-листа и запрет `send_message` сабагентам, временные файлы закреплены только в `/tmp`, а в `README.md` адаптера
  добавлен раздел «Проверка пути до модели».
- **Спецификация, критик и ревью: уроки слепой панели (`specifier`, `hardener`, `reviewer`, `subagents.md`, `REFERENCE.md`,
  `gauntlet.properties`):** до правок в спецификации и пред-проверке не требовались по-полевые строки таблицы решений тела
  запроса (неверный JSON-тип отдавал `detail: "body"` вместо имени поля), гонки идемпотентности решались кодом вместо вопроса
  владельцу, длина строк проверялась через `String.length()` вместо кодовых точек Unicode, изменение общих файлов меняло
  ответы старых эндпоинтов без остановки, операция на двух хранилищах не имела теста со сбоем второго, а ожидание потоков в
  тестах доказывалось через `get(200 мс)`. В `specifier` обоих адаптеров закреплены строки на каждое поле тела (нет поля,
  `null`, неверный JSON-тип, пустая строка → статус и `detail` с именем поля), вынос гонок вопросом владельцу с вариантами и
  длина строк в символах (кодовых точках, если ТЗ не задаёт другую единицу) с граничной строкой вне BMP (плюс соглашение о
  кодовых точках в `REFERENCE.md` для `<module>/README.md`); в карточках `4.1` и `4.3` (`subagents.md`, `precheck-mapper`,
  `precheck-critic`) — разбор JSON-типов, `detail`, длины строк, строк ошибок полей, гонок и сбоя второго хранилища; в правиле
  14 `REFERENCE.md`, карточке `4.3` и `reviewer` — обязательный unit-тест со сбоем второго хранилища и записанное решение
  (компенсация, порядок операций или транзакция); в `gauntlet.properties` добавлен пустой по умолчанию ключ `shared.files=`
  (правка файла из `shared.files` или новая глобальная конфигурация сериализации/обработчика ошибок — находка `reviewer`
  класса «правило» со списком затронутых эндпоинтов); в `hardener` обоих адаптеров — прямой запрет `No Thread.sleep` и
  коротких `get(…)` как доказательства ожидания (ожидание потока доказывается защёлками, барьерами или Awaitility с таймаутом
  без зависимости от порядка потоков), а классификация дефекта (`minor`, при ложном зелёном — `major`) закреплена в `reviewer`.
- **Мелкие правки репозитория и шаблонов (`tests/run.py`, `REFERENCE.md`, `pmd-ruleset.xml`, `architecture.properties`):**
  до правок запуск `tests/run.py` с выставленной `GAUNTLET_GUARD=off` ложно ронял тест fail-closed прослойки `agy_hooks.py`,
  в `REFERENCE.md` не отмечался отказ `O_NOFOLLOW` на ссылке `<модуль>/build`, комментарий к `TooManyMethods` в
  `pmd-ruleset.xml` ошибочно обещал пропуск `equals`/`hashCode`/`toString` и переопределённых методов, а шаблон
  `forbidden.domain` в `architecture.properties` закрывал только Jackson 2 (`com.fasterxml.jackson..`). Теперь `tests/run.py`
  снимает `GAUNTLET_GUARD` и `GAUNTLET_STOP_HOOK` до запуска тестов, раздел 1 `REFERENCE.md` описывает запрет ссылки на месте
  `<модуль>/build` (обход — вся рабочая копия на целевом диске), комментарий `TooManyMethods` приведён к фактическому XPath
  `pmd-java` `7.27.0` (не считаются только `get*`/`set*`/`is*` не более чем с одним оператором в теле), а в `forbidden.domain`
  добавлен `tools.jackson..` (Jackson 3 в Spring Boot 4; установленная конфигурация проектов при обновлении набора не меняется).

### Размеры затронутых файлов бандла

| Файл | Было (4.19.0), байт | Стало (4.20.0), байт |
|---|---:|---:|
| `.claude/agents/hardener.md` | 6752 | 7330 |
| `.claude/agents/reviewer.md` | 16953 | 17983 |
| `.claude/agents/specifier.md` | 6780 | 7634 |
| `gauntlet/CLAUDE.md` | 21552 | 21529 |
| `gauntlet/REFERENCE.md` | 69979 | 74606 |
| `gauntlet/subagents.md` | 93628 | 94608 |
| `gauntlet/adapters/antigravity/README.md` | 51602 | 53656 |
| `gauntlet/adapters/antigravity/coordinator.md` | 22432 | 23333 |
| `gauntlet/adapters/antigravity/project/GEMINI.md` | 23928 | 23878 |
| `gauntlet/adapters/antigravity/project/.agents/agents/hardener/agent.md` | 4334 | 4927 |
| `gauntlet/adapters/antigravity/project/.agents/agents/precheck-critic/agent.md` | 3848 | 4378 |
| `gauntlet/adapters/antigravity/project/.agents/agents/precheck-mapper/agent.md` | 4648 | 4921 |
| `gauntlet/adapters/antigravity/project/.agents/agents/reviewer/agent.md` | 5162 | 6478 |
| `gauntlet/adapters/antigravity/project/.agents/agents/specifier/agent.md` | 3280 | 4396 |
| `gauntlet/config/architecture.properties` | 1420 | 1436 |
| `gauntlet/config/gauntlet.properties` | 13215 | 13577 |
| `gauntlet/config/integrity-allowlist.txt` | 1141 | 1484 |
| `gauntlet/config/pmd-ruleset.xml` | 11398 | 11443 |
| `gauntlet/gradle/gherkin-tasks.gradle` | 23227 | 23361 |
| `gauntlet/hooks/stop_gate.py` | 100543 | 101739 |
| `gauntlet/tools/gherkin/GherkinCli.java` | 5003 | 5105 |
| `gauntlet/tools/gherkin/GherkinGenerator.java` | 27477 | 28594 |
| `gauntlet/tools/gherkin/GherkinGlue.java` | 16210 | 22133 |
| `gauntlet/tools/gherkin/GherkinIo.java` | 22278 | 22370 |
| `gauntlet/tools/gherkin/GherkinModel.java` | 6258 | 6962 |
| `gauntlet/tools/gherkin/GherkinSlowest.java` | 12109 | 12528 |
| `gauntlet/tools/gherkin/GherkinVerdict.java` | 27900 | 33089 |

## Ревизия 4.19.0 — 2026-12-04

Правки по итогам пары 1 стенда `gauntlet-bench` (прогоны A1 и B1, issue `#26`). Манифест насчитывает `88` файлов;
самопроверка `selftest.py` — `3745` проверок (`0 failed`, было `3732`).

### Что изменилось

- **Лог и штамп `stop_gate.py` в `--run-logged` и Stop-хуке (вариант Б, запись через дескрипторы и путь по умолчанию):**
  каталог лога открывается как `O_DIRECTORY` (для пути по умолчанию — обход от базового каталога с `O_NOFOLLOW`, `fchmod` по
  дескриптору при создании и проверкой `0700`/владельца без гонки `FileExistsError`; для Stop-хука `<модуль>/build/gauntlet/<задача>-hook.log` —
  покомпонентный обход от каталога модуля по `build` и `gauntlet` с `O_NOFOLLOW` и `mkdir(..., dir_fd=…)`), а лог, соседний
  штамп и чтение лога в `record_gate_stamp` выполняются через `O_NOFOLLOW` и проверку `fstat` до усечения (обычный файл,
  `st_nlink == 1`, владелец) без следования ссылкам; при ошибке записи лога или штампа в `--run-logged` возвращается код `2`
  (`gauntlet: cannot write the log|stamp <путь>: <ошибка>. The run does not count` в `stderr` и `exit code: 2` в `stdout`)
  без создания и возврата удержанных штампов (неудалимый старый соседний штамп даёт код `2` до запуска Gradle), а в Stop-хуке
  такой прогон не засчитывается зелёным и удерживает ход с причиной в выводе хука; флаг `--log` необязателен — путь по
  умолчанию `<каталог>/gauntlet-<uid>/<12 hex sha256 пути модуля>/<safe(задача)>-<8 hex sha256 задачи>.log`
  (`$XDG_RUNTIME_DIR` с правами `0700` вне репозитория и `USER_CONFIG`, иначе `/tmp`; при отказе до `mkdir` каталоги не
  создаются и без `--log` нет совета `omit --log`) печатается первой строкой `stdout` вместе со сводкой (`gauntletScope`,
  `skipped by the kit`, `BUILD …`, `exit code`); `--verify-green` проверяет явный `--log` или путь по умолчанию только этой
  задачи и модуля, а затем в обоих случаях `build/gauntlet/<задача>-hook.log` (литерал `/tmp/gauntlet-fast.log` удалён).
- **Адаптер Antigravity (`agy_hooks.py`, `reviewer/agent.md`, запрет записи `.feature` основному агенту):** в хуке
  `PreToolUse` при `role == "shared"` и `conversationId == rootConversationId` (оба непустые строки) не снимается защита
  `features_dirs` в обоих режимах (`spec.approval=chat` и `pr`) ни до, ни после коммита `spec:` — и для инструментов записи,
  и для `run_command`; сабагент (`conversationId != rootConversationId`) и события без `rootConversationId` сохраняют допуск
  до заморозки и блокируются после коммита `spec:` при `spec.approval=chat` (по умолчанию); шаблон `reviewer/agent.md`
  переведён с прямого `./gradlew gauntletFast` на `--verify-green gauntletFast` и `--run-logged gauntletFast`; в `GEMINI.md`
  зафиксированы запрет подменять сбой `specifier` основным агентом и указание фактического автора в `By <роль>.` (живая
  проверка в VM на `agy 1.5.22`, `gemini-4-carbon` `high`: подтверждены `L3`, `L12` и `L13`).
- **Режим агента сессии задачи в Antigravity (`README.md`, `GEMINI.md`):** в `gauntlet/adapters/antigravity/README.md`
  добавлен раздел «Режим агента» с таблицей поведения `default`, `accept-edits`, `auto` и `plan` на `agy 1.5.22` (в `default`
  наблюдался 60-секундный таймаут подтверждения у фонового сабагента и отсутствие `BypassSandbox` у сабагентов; в
  `accept-edits` описано наблюдённое в `-p --mode accept-edits`, а интерактивное поведение помечено «не проверено», так как
  интерактивная сессия с `--mode accept-edits` фактически шла в `default`; для `auto` зафиксированы ограничения песочницы в
  `git worktree` и `~/.gradle` и требование непривилегированных пространств имён; проба `event-keys.json` подтвердила
  отсутствие поля режима в `SessionStart` и `PreToolUse`); в `GEMINI.md` зафиксирована остановка с сообщением владельцу
  проверить `/config` при таймауте подтверждения или отказе разрешения у сабагента без подмены роли основным агентом.
- **Явный вывод пустой области в `gauntletScope` и контрольный прогон после мержа (`checks.gradle`, `stop_gate.py`,
  метод, `coordinator.md`, `subagents.md`):** при `scope=changed` и полностью пустом диффе к базе (включая удаления и смену
  типа) `gauntletScope` печатает `gauntlet scope: empty - nothing changed vs <baseRef> (merge-base <sha>); Checkstyle, PMD,
  PIT and Gherkin mutation will not run; the scope does not limit unit tests and acceptance`; строка включена в краткие
  сводки `stop_gate.py` рядом со строками `skipped by the kit`; в методе (п. 21 и раздел 8.3 п. 7),
  `gauntlet/adapters/antigravity/coordinator.md` (п. 8) и карточке 4.13 `gauntlet/subagents.md` контрольный прогон после
  мержа закреплён в копии на SHA мержа (`git worktree add ../verify <SHA мержа>`) с `-Pgauntlet.baseRef=<мерж>^1` (прогон на
  текущей голове основной ветки, если нужен, подписывается её SHA).

### Размеры затронутых файлов бандла

| Файл | Было (4.18.0), байт | Стало (4.19.0), байт |
|---|---:|---:|
| `.claude/agents/hardener.md` | 6599 | 6752 |
| `.claude/agents/reviewer.md` | 16839 | 16953 |
| `gauntlet/CLAUDE.md` | 21598 | 21552 |
| `gauntlet/README.md` | 197674 | 197674 |
| `gauntlet/REFERENCE.md` | 68032 | 69979 |
| `gauntlet/adapters/antigravity/README.md` | 46616 | 51602 |
| `gauntlet/adapters/antigravity/agy_hooks.py` | 46800 | 48295 |
| `gauntlet/adapters/antigravity/coordinator.md` | 22064 | 22432 |
| `gauntlet/adapters/antigravity/project/.agents/agents/hardener/agent.md` | 4218 | 4334 |
| `gauntlet/adapters/antigravity/project/.agents/agents/reviewer/agent.md` | 4780 | 5162 |
| `gauntlet/adapters/antigravity/project/GEMINI.md` | 23548 | 23928 |
| `gauntlet/gradle/checks.gradle` | 15943 | 16448 |
| `gauntlet/hooks/selftest.py` | 292910 | 296612 |
| `gauntlet/hooks/stop_gate.py` | 87574 | 100543 |
| `gauntlet/subagents.md` | 93160 | 93628 |

## Ревизия 4.18.0 — 2026-12-02

Заморозка вендоров OpenAI Codex CLI (`codex`), Qwen Code (`qwen`) и Kimi Code (`kimi`) по плану issue `#26`.
Статусы вендоров зафиксированы в `README.md` репозитория («Статусы вендоров»): база — Claude Code, резерв — Antigravity
(`agy`, адаптер в наборе с 4.17.0), Grok Build (`grok`) — режим Турбо и маршрут карточек `grok` (черновой адаптер сессий
`docs/drafts/round23/adapters/grok` остаётся активным черновиком и не замораживается), заморожены — Codex CLI, Qwen Code
и Kimi Code. Хуки (`gauntlet/hooks/*`), инструменты (`gauntlet/tools/*`), роли (`.claude/*`), `gauntlet/CLAUDE.md`,
`gauntlet/install.sh`, оба workflow и весь адаптер `gauntlet/adapters/antigravity/` побайтно равны ревизии 4.17.0
(`selftest.py` — `3732` проверки, `0 failed`); манифест по-прежнему насчитывает `88` файлов.

### Что изменилось

- **Ядро набора (`gauntlet/subagents.md`, `gauntlet/config/gauntlet.properties`, `gauntlet/README.md`,
  `gauntlet/REFERENCE.md`) и метод (`gauntlet-method-universal.md`, §1.1 п. 27):**
  - поддерживаемые значения `subagents.route` — `ask` (по умолчанию), `own`, `agy`, `grok`; координатор не предлагает
    замороженные маршруты `codex`, `kimi`, `qwen` (пример вопроса в п. 5.2 переведён на `Grok Build`);
  - явное значение `subagents.route=codex|kimi|qwen` трактуется как отказ маршрута по п. 5.4 с причиной
    `«вендор заморожен (README репозитория, «Статусы вендоров»)»` (дальше — как при любом отказе маршрута: свои сабагенты,
    вручную через владельца или решение владельца; как `ask` трактуется только значение не из списка и не замороженное);
  - блоки команд запуска Codex CLI (`0.172.0`), Kimi Code CLI (`2.7.3`) и Qwen Code (`0.28.4`) перенесены дословно из
    раздела 5 `gauntlet/subagents.md` в раздел «Маршрут карточек (заморожен)» соответствующих черновиков
    `docs/drafts/round23/adapters/{codex,kimi,qwen}.md` (шаблоны `.template.md` и собранные `.md`), в начале которых
    проставлена пометка о заморозке с 4.18.0;
  - списки охраняемых путей и файлов других агентных инструментов (`HUMAN_OWNED`, `USER_CONFIG`, `VENDOR_CLIS`,
    `prose_check.py`, `gauntlet-kit.yml`, правила `deny` адаптера Antigravity и раздел 6 `subagents.md`) не менялись.
- **Тестовый набор дистрибутива (`tests/kit.py`, `tests/run.py`, `tests/test_kit_vendor.py`,
  `tests/test_codex_hooks.py`, `tests/test_grok_draft.py`, `tests/test_agy_hooks.py`,
  `tests/test_reviewer_verdict_parity.py`, `tests/test_subagents.py`):**
  - в `tests/kit.py` добавлен декоратор `@kit.vendor(name)` для классов и методов (пропуск по умолчанию с причиной
    `вендор заморожен: <name> (GAUNTLET_VENDORS=<name>|all)`, сводка причин печатается в `tests/run.py`; повторное
    включение — `GAUNTLET_VENDORS=codex,kimi,qwen` или `GAUNTLET_VENDORS=all`);
  - смешанный `tests/test_codex_hooks.py` разделён без потери активных проверок: проверки `grok_hooks.py` и `grok.md`
    вынесены в новый модуль `tests/test_grok_draft.py` (без маркера), проверки `hooks.json` и `--run-logged` Antigravity
    — в `tests/test_agy_hooks.py` (без маркера), а в `test_codex_hooks.py` остались только помеченные `@kit.vendor`
    классы `CodexHooksTest`, `QwenDraftTests` и `KimiDraftTests`; в `test_reviewer_verdict_parity.py` под маркер
    `codex` вынесена только ветка `codex_hooks.py`, тогда как `report_check.py --reviewer` и `grok_hooks.py` активны всегда.

### Размеры затронутых файлов бандла

| Файл | Было (4.17.0), байт | Стало (4.18.0), байт |
|---|---:|---:|
| `gauntlet/README.md` | 196435 | 197674 |
| `gauntlet/REFERENCE.md` | 67641 | 68032 |
| `gauntlet/config/gauntlet.properties` | 12993 | 13215 |
| `gauntlet/subagents.md` | 95555 | 93160 |

## Ревизия 4.17.0 — 2026-12-02

Адаптер Google Antigravity (`agy` CLI 1.5.22 и приложение Antigravity 2.x; модели Gemini 4 Carbon и Gemini 4 Neon)
перенесён из справочных черновиков раунда 23 в эталонный набор (`gauntlet/adapters/antigravity/`, 18 файлов; манифест —
`88` файлов вместо `70`). Хуки (`gauntlet/hooks/*`), инструменты (`gauntlet/tools/*`), роли (`.claude/*`),
`gauntlet/CLAUDE.md` и `gauntlet/install.sh` побайтно равны ревизии 4.16.0 (`selftest.py` — `3732` проверки); без
скопированных владельцем корневых файлов поведение проекта совпадает с 4.16.0, и сессии Claude Code адаптер не видят.

### Что изменилось

- **Раскладка и установка адаптера (`gauntlet/adapters/antigravity/`):**
  - 5 файлов в каталоге адаптера (`README.md`, `agy_hooks.py`, `agy_card_check.py`, `coordinator.md`,
    `settings.permissions.json`) и 13 шаблонов корня в `project/` (`GEMINI.md` ≤ `24 000` байт, `.agents/hooks.json`,
    `.agents/agents/{specifier,hardener,reviewer}/{agent.md,hooks.json}` и агенты карточек
    `.agents/agents/{precheck-mapper,precheck-framework,precheck-critic,precheck-refuter,review-repro}/agent.md`);
  - пишущего установщика нет (что пишет сторонний скрипт, `guard.py` не контролирует): в корень репозитория файлы
    `project/` копирует только владелец отдельным PR (`cp` + `mkdir -p .agents && cp -R …/project/.agents/. .agents/` —
    перезаписываются одноимённые файлы — и `env -u GAUNTLET_GUARD python3 -I gauntlet/adapters/antigravity/agy_hooks.py
    verify`; проверка CI `gauntlet kit unchanged` на таком PR красная намеренно);
  - подкоманда `agy_hooks.py verify` ничего не пишет: побайтно сверяет 13 файлов шаблона `project/` с корнем (пропуская
    `__pycache__`), предупреждает при наличии `AGENTS.md` в корне (Antigravity читает оба файла) и запускает `selftest`
    прослойки со снятием `GAUNTLET_GUARD` на время проверки (код `0` или `1` со списком путей расхождений).
- **Прослойка хуков и разрешений (`agy_hooks.py`, `settings.permissions.json`):**
  - убраны устаревшие подмены `EXTRA_OWNED` и `USER_CONFIG` (`guard.py` с ревизии 4.5 сам охраняет `GEMINI.md`,
    `AGENTS.md`, `.agents/`, `.gemini/`, `~/.gemini`, `~/.agents`); сохранена подмена `Context.features_dirs` для
    `shared` до коммита `spec:` (хуку рабочей области `agy` не сообщает роль вызывающего агента);
  - закрытая таблица точных имён инструментов `agy 1.5.22` (`TOOL_TABLE`): чтение разрешено (`read_url_content` объявлен
    в `tools:` только у `precheck-framework`, `reviewer` и `precheck-refuter`); запись судит `guard.py` как `Write` (в
    том числе `file://` и списки путей); `run_command` — как `Bash`; `manage_subagents` разрешён только с `list` и
    `status`; отказ на `manage_task` с `send_input`, `send_command_input`, `move_file`/`rename_file` (замена — `git mv`
    через `run_command`), `define_subagent`, `run_workflow`, `swarm`, на `pre-tool` без `toolCall` и на любой неизвестный
    инструмент (включая MCP без явной записи владельца) с именем, версией `agy` и подсказкой PR;
  - белый список `invoke_subagent` (`ADAPTER_AGENTS`, решение 2.12): разрешены только восемь агентов адаптера, причём
    `mainAgent: true` — только у шести самостоятельно запускаемых read-only агентов (пять карточек и `reviewer`), а у
    сабагентов сессии `specifier` и `hardener` — `mainAgent: false`; вызов другого типа (`self`, `research` и др.), без
    `TypeName` или с любым непустым `Model` отклоняется (`""` и `null` трактуются как отсутствие параметра);
    `BypassSandbox` запрещён у read-only ролей и в `--sandbox`, `send_message` разрешён только от дочернего сабагента к
    `rootConversationId`;
  - удержание хода на гейтах (решение 2.13): в `run_command` потолок синхронного ожидания `agy 1.5.22` равен `10000` мс —
    прослойка ищет задачи гейтов по всей строке (включая кавычки и обёртки для `gradle` и `gradlew`), отклоняет фоновый
    запуск (`&`, `nohup`, `setsid`, `disown`) и вызовы без числового `WaitMsBeforeAsync` не меньше `10000` (или с
    `IsDaemon`), а агент ждёт фоновую задачу через `manage_task` (`Action: "status"`);
  - в `Stop` учитывается `continuationActive or executionNum > 0` (в `1.5.22` приходит `continuationActive: false` при
    растущем `executionNum`; `0` сбрасывает счётчик попыток; группы `hooks.json` обходятся по алфавиту до первого `deny`
    или `continue`), у `--agent hardener` свой счётчик, на 4-й попытке пишется `agy-last-stop.txt`; `SessionStart` пишет
    `.git/gauntlet-hook/agy-session-status.txt`;
  - абсолютные пути в разрешениях (`agy_hooks.py settings --repo <копия>`, решение 2.11): относительный путь в
    `permissions.deny` роняет песочницу терминала `1.5.22` (`sandbox configuration error: deny gauntlet/: non-absolute
    file path`), поэтому шаблон несёт только `<REPO>/…` и `<HOME>/…` и `"toolPermission": "proceed-in-sandbox"`; `--settings
    <файл>` обязателен во всех командах `agy` (`/permissions`, `agy -c`, `--conversation`); `--sandbox` ставится только на
    фоновые read-only прогоны без запуска Gradle/Docker, а сессия задачи идёт без `--sandbox` в отдельной VM/контейнере.
- **Приёмка отчётов, координатор и надёжность сессий (`agy_card_check.py`, `coordinator.md`, `project/GEMINI.md`):**
  - удалены `--json-schema` и `report.schema.json`: отчёт карточки возвращается в едином Markdown-формате раздела 3
    `gauntlet/subagents.md`; у координатора в `agy` вложенный `agy -p` из `run_command` не запускается в песочнице, поэтому
    карточки проводятся через `invoke_subagent` агентов карточек и принимаются `report_check.py --run` (решение 2.15;
    стартовые `/hooks` и `/permissions --settings` владелец делает в отдельном терминале), а во внешнем маршруте `agy -p` —
    в два шага: `agy_card_check.py` + `report_check.py --run --repo <копия>` для карточки и `agy_card_check.py --reviewer`
    (только факты потока без шапки карточки и без сверки `- команда:`) + `report_check.py --reviewer --repo <копия>` для
    ревьюера на копии; в сессии задачи отчёт `reviewer` сверяет основной агент через `report_check.py --reviewer`;
  - маршрут `agy` из Claude Code открыт при `env -u GAUNTLET_GUARD python3 -I gauntlet/adapters/antigravity/agy_hooks.py
    verify` = `0` и группе `gauntlet` в `agy -p "/hooks"` копии; режим Турбо при координаторе в `agy` выключен (`Турбо: off`);
  - правило надёжности сессий на крупных правках (решение 2.14): не больше `100` строк за один вызов
    `write_file`/`edit_file` (каркас + части по `60–100` строк; не повторять ту же правку при «Model unavailable»),
    действия владельца при обрыве (`Esc`, `/compact`, дробление до `80` строк, `agy -c --settings <файл>`,
    `AGY_CLI_AUTO_COMPACT_OVERRIDE=80%`).
- **Тесты, живая проверка и черновики:**
  - добавлены `tests/test_agy_hooks.py` (12 тестовых методов), обновлены `tests/test_agy_card_check.py` (6 методов) и
    `tests/test_bundle.py` (`88` файлов), добавлен скрипт ручной живой проверки `tests/agy_live.py` (`L0–L12`);
  - живая проверка на `agy 1.5.22` (Gemini 4 Carbon `High`, macOS, 2026-12-02: прогон `run-20261202-142233`, повтор
    `run-20261202-151639`, ручной интерактивный `L4` с `--sandbox` на `run-20261202-124717/wt-l4` и интерактивная проба
    координатора п. 2.15 на `probe-2-15/wt-coord`, беседы `004b28c3` → `a2845bf5`): подтверждены `L0–L9`, проба 2.15
    (`invoke_subagent("precheck-mapper")` + `report_check.py --run` код `0`), `L10` (fail-closed при `exit 1` хука), `L11`
    (150 с через `WaitMsBeforeAsync` не меньше `10000` + `manage_task`) и `L12`; в `L9b` (карточка 4.2) подтверждён `javap`
    по jar из `~/.gradle/caches` в `--sandbox` и зафиксирован предел отсутствия `read_url_content` в CLI `1.5.22`;
  - удалён каталог черновика `docs/drafts/round23/adapters/gemini/`, в `gemini.md` и `round23/README.md` проставлена
    историческая пометка.

### Размеры затронутых файлов бандла

| Файл | Было (4.16.0), байт | Стало (4.17.0), байт |
|---|---:|---:|
| `gauntlet/README.md` | 188904 | 196435 |
| `gauntlet/REFERENCE.md` | 66422 | 67641 |
| `gauntlet/adapters/antigravity/README.md` | — | 46616 |
| `gauntlet/adapters/antigravity/agy_card_check.py` | — | 13683 |
| `gauntlet/adapters/antigravity/agy_hooks.py` | — | 46800 |
| `gauntlet/adapters/antigravity/coordinator.md` | — | 22064 |
| `gauntlet/adapters/antigravity/project/.agents/agents/hardener/agent.md` | — | 4218 |
| `gauntlet/adapters/antigravity/project/.agents/agents/hardener/hooks.json` | — | 5081 |
| `gauntlet/adapters/antigravity/project/.agents/agents/precheck-critic/agent.md` | — | 3848 |
| `gauntlet/adapters/antigravity/project/.agents/agents/precheck-framework/agent.md` | — | 5270 |
| `gauntlet/adapters/antigravity/project/.agents/agents/precheck-mapper/agent.md` | — | 4648 |
| `gauntlet/adapters/antigravity/project/.agents/agents/precheck-refuter/agent.md` | — | 4258 |
| `gauntlet/adapters/antigravity/project/.agents/agents/review-repro/agent.md` | — | 4122 |
| `gauntlet/adapters/antigravity/project/.agents/agents/reviewer/agent.md` | — | 4780 |
| `gauntlet/adapters/antigravity/project/.agents/agents/reviewer/hooks.json` | — | 2579 |
| `gauntlet/adapters/antigravity/project/.agents/agents/specifier/agent.md` | — | 3280 |
| `gauntlet/adapters/antigravity/project/.agents/agents/specifier/hooks.json` | — | 2581 |
| `gauntlet/adapters/antigravity/project/.agents/hooks.json` | — | 7502 |
| `gauntlet/adapters/antigravity/project/GEMINI.md` | — | 23548 |
| `gauntlet/adapters/antigravity/settings.permissions.json` | — | 3913 |
| `gauntlet/config/gauntlet.properties` | 12825 | 12993 |
| `gauntlet/subagents.md` | 92209 | 95555 |

## Ревизия 4.16.0 — 2026-12-01

Режим Турбо: карточки только для чтения и второй, независимый ревьюер шага 7 идут параллельно в Grok Build, отчёты
принимает и возвращает инструмент набора. Спецификация — `docs/drafts/turbo/turbo-contract.md` (редакция 11 с итогами
пилота на Grok Build 1.0.97). Включает режим только владелец; при выключенном Турбо и без CLI набор работает как
4.15.0. Вердикты гейтов Gradle, выпускной `gauntlet (scope=all)` и прежние проверки `selftest.py` не менялись.

### Что изменилось

- **`gauntlet/tools/turbo.py`** (новый файл, Python 3, стандартная библиотека), команды `probe` и `run --plan <plan.json>`:
  - `probe` — одна строка статуса: `turbo: grok <версия>, ask|on`, `turbo: off`, `turbo: unavailable (<причина>)`. При
    `subagents.turbo=off` и `subagents.route=own` отвечает по `gauntlet.properties`, не запуская CLI. Иначе: CLI в
    `PATH`, `--version` за 10 с, версия не ниже 1.0.97, верные значения ключей, вход хотя бы в одном источнике без сети (`$GROK_AUTH_PATH` или
    `${GROK_HOME:-~/.grok}/auth.json` с записью входа, `XAI_API_KEY`, `GROK_CODE_XAI_API_KEY`,
    `GROK_AUTH_PROVIDER_COMMAND`, `auth_provider_command` или ключ модели в `config.toml`);
  - `run`: план проверяется целиком до создания каталогов (код 2): неизвестный ключ, `id` не `[A-Za-z0-9._-]+`, с `..`
    или повтором, `kind = card` без `card`, карточка не из списка только для чтения, `max_returns` больше 2, второй
    `--plan`, параметр `--out`; при `ask` без `"owner_approved": true`, при `off` и `own` запуск не происходит;
  - каталог запуска `${XDG_CACHE_HOME:-~/.cache}/gauntlet/turbo/<run-id>/` (700) вне `/tmp`, `/var/tmp`, `$TMPDIR`:
    если туда указывает `XDG_CACHE_HOME` — `~/.cache`, временный и он — код 2; `run.lock` под `flock`, пока процесс
    жив; `item-<id>/prompt.md` рядом с копией `item-<id>/repo/` (`git worktree add --detach` на ревизии плана,
    удаляется по окончании пункта); первая строка вывода — путь каталога;
  - вызов CLI: промпт через stdin (`-p -`), на каждом вызове — первом, продолжении и возврате — `--cwd <копия>
    --sandbox read-only --always-approve --no-subagents --no-memory --no-plan --tools Bash,read_file,list_dir,grep
    [--disable-web-search] --deny MCPTool -m grok-4.7 --effort xhigh --output-format streaming-json
    --no-auto-update`, без `--trust`, в окружении `GROK_SANDBOX=read-only`; веб-поиск (`web_search,web_fetch`) —
    только карточкам 4.2 и 4.9, по полю `card`; продолжение и возврат — только с `sessionId` из строки `end` этого
    пункта, без него пункт `failed`;
  - сверка набора инструментов: каждое событие `available_commands` — на точное равенство ожидаемому набору, на
    первом вызове оно обязано прийти до первого `tool_call`, и хотя бы одно — в каждом вызове; расхождение или
    предупреждение `names no tool` в stderr завершают процесс — `failed` («набор инструментов не тот») и fail-fast;
    вызов `use_tool` или инструмента вне набора (по именам потока; `Bash` — имя только для `--tools`) завершает
    процесс — `failed` («вызов вне набора»), без fail-fast; `search_tool` не завершает;
  - отчёт — склейка событий `text` после последнего `tool_call` (без вызовов — всех), обрезанная до
    полной шапки: `## Карточка …; ревизия …` или строка `VERDICT: APPROVED | CHANGES REQUESTED` — только с начала
    строки (до неё лишь пробелы) и вне блоков кода; из найденных — последняя, за которой есть обязательные разделы;
    шапка внутри тела более раннего отчёта — возврат; отрезанная длина — `trimmed_prefix_chars`; шапки нет — возврат;
  - приёмка: код 0 и `end_turn`; у карточки ревизия шапки равна ревизии плана (полные SHA через `git rev-parse
    --verify <rev>^{commit}`, «рабочее дерево» — отказ); `report_check.py --run --repo <копия>` (у ревьюера —
    `--reviewer --repo <копия>`) из копии рядом с `turbo.py`; `git status --porcelain` копии пуст. Базу ревьюеру
    сообщает сам `turbo.py`: `baseRef` копии полным именем тем же читателем, что `report_check.py`; базы в плане нет;
  - возвраты — в ту же сессию вендора, до `max_returns` (не больше 2); `cancelled` — одно продолжение, второй —
    `failed`; таймаут вызова — `failed`, общий — незапущенные `skipped`;
  - fail-fast: «Not signed in», не тот набор инструментов, запись в копию, одна и та же ошибка CLI у двух
    завершившихся пунктов в любом порядке — запущенные вызовы завершаются, незапущенные пункты `skipped`;
  - расход вызова — из одного источника: строка `end`, иначе строка `error` с `usage`, иначе сумма промежуточных
    `usage` (по одному на `messageId`, если он есть); пункт суммирует свои вызовы, сводка — пункты;
  - `summary.json` — один раз, в конце, через `os.replace`, в том числе при SIGTERM; статусы `accepted`, `rejected`,
    `failed`, `skipped`; коды выхода 0, 1, 2; `git worktree add` и `remove` — под одной блокировкой, `prune` — один
    раз после всех пунктов; уборка на старте трогает только каталоги без живого `run.lock` старше 60 секунд, старше
    72 часов удаляет целиком.
- **Встраивание в набор:**
  - `gauntlet/config/gauntlet.properties`: закомментированные умолчания `subagents.turbo=ask`,
    `subagents.turbo.vendor=grok`, `subagents.turbo.parallel=4`, `subagents.turbo.reviewer=on`; значение
    `subagents.turbo.parallel` — потолок для `parallel` плана;
  - `session_start.sh`: часть `; turbo: …` в строке статуса — вывод `turbo.py probe`;
  - `guard.py`: код уходит другому вендору только через основного агента. Сабагенту любого типа — отказ на
    `turbo.py` в любой форме, которую guard читает (прямой запуск, интерпретатор Python, `-m gauntlet.tools.turbo`,
    `-m turbo`, обёртки, вложенная оболочка, подстановка, `xargs`, inline-код с именем скрипта или модуля; `run`,
    `probe` и запуск без подкоманды), и на прямой запуск CLI вендоров внешнего маршрута (`grok`, `codex`, `agy`,
    `kimi`, `qwen`); чтение скрипта (и через `bash -c '…'`), результатов запуска и поиск CLI (`command -v`, `which`)
    разрешены; основному агенту внешний маршрут разрешён, как раньше;
  - `gauntlet/CLAUDE.md`: одна строка о вопросе на старте; файл — 21 598 байт, запас до предела 22 000 — 402 байта;
  - метод: п. 32 раздела 1.1, шаг 2 цикла `coordinate`, строка `Турбо: on (grok, reviewer=on) | off` в промпте сессии
    (приложение D), учёт Турбо в шаблоне отчёта;
  - `install.sh`: `chmod +x gauntlet/tools/turbo.py`.
- **`gauntlet/subagents.md`, раздел 5:**
  - подраздел «Режим Турбо»: ключи, доступность, вопрос владельцу, какие карточки идут, запуск и план, что делает
    `turbo.py`, итоги пункта, второй ревьюер на шаге 7, сбой и деградация, учёт;
  - ручной внешний маршрут: карточка Grok идёт через stdin (`grok -p - … < <карточка.md>`), команда — с флагами по
    итогам пилота (`--no-memory`, `--no-plan`, `--tools`, `--deny MCPTool`, `streaming-json`), продолжение `grok -r
    <sessionId>` — с полным набором флагов; предел 131 072 байта на аргумент назван для маршрутов, где промпт остаётся
    аргументом (`agy`, `kimi`, `qwen`).
- **Stop-хук (`gauntlet/hooks/stop_gate.py`), «цена п. 6б» ревизии 4.15.0:** `--run-logged` на время прогона забирает
  штампы покрывающих и покрытых задач из каталога состояния (держит их в памяти процесса) и возвращает при зелёном
  итоге на том же дереве и в том же окружении; при красном итоге и при обрыве прогона (сигнал, `kill -9`, таймаут
  вызывающего) они остаются удалёнными. Прогон, во время которого стартовал другой `--run-logged` той же сборки,
  не пишет ни их, ни свой штамп (отметка очерёдности `logged-run-<модуль>.turn` под `flock`). После зелёных `gauntlet` и
  `gauntletFast` подряд `SubagentStop` `hardener` Gradle не запускает.
- **Самопроверка (`selftest.py`): `3732` проверки** (было `3030`): 702 новые — у шести типов сабагентов 47 форм
  запуска `turbo.py` и 19 форм запуска CLI вендоров (отказ с текстом), те же формы у основного агента и 40 соседних
  форм у шести агентов (разрешены). Проверки ревизии 4.15.0 не менялись: самопроверка main проходит на новых хуках
  как есть. Мутационный прогон `tests/mutation_guard.py`: паритет с прежней самопроверкой 100 %; по изменённым
  функциям (`turbo_started`, `python_target`, `vendor_cli`, `command_violation`) — 240 мутантов, убито 228; выжившие
  разобраны дифференциальным прогоном (в описании PR), найденные им различия закреплены проверками.
- **Документы:** `REFERENCE.md` — ключи, формы строки статуса, поля плана и `summary.json`, каталог запуска;
  `gauntlet/README.md` — строка о включении Турбо в таблице решений владельца, что проверено, известные пределы режима
  (слои «только чтение», MCP, Linux, версия CLI, квота, `owner_approved`); `docs/decisions.md`; `README.md`.
- **Тесты:** `tests/test_turbo.py` — вся матрица раздела 7 контракта на поддельном CLI (argv, окружение и stdin
  записываются) в настоящем git-репозитории с набором; `tests/test_hooks_stop_gate.py` — зелёный после зелёного
  сохраняет штамп, красный снимает, обрыв посреди прогона (SIGKILL и SIGTERM) снимает, штамп другого дерева или
  окружения не возвращается, прогон, стартовавший позже, отнимает очередь; `tests/test_bundle.py` — 70 файлов.
- **Доработка по трём ревью PR #25 (до мержа):**
  - поиск шапки отчёта (`turbo.py`: `header_starts`, `extract_report`). Вердикт ревьюера можно было подменить: шапкой
    становился хвост находки «…стоит VERDICT: APPROVED» без кавычек — настоящий `VERDICT: CHANGES REQUESTED` и находка
    отрезались, пункт получал `accepted`; строка `~~~` внутри блока ```` ```markdown ```` закрывала блок, и шапкой
    становился `VERDICT: APPROVED` из примера; inline ```` ```json``` ```` в начале строки включал режим блока до конца
    реплики, и верный отчёт отвергался. Теперь шапка — только с начала строки (до неё не больше трёх пробелов), у
    карточки и у ревьюера: поток сам отделяет итоговую реплику, склейки нет. Шапка, которая стоит внутри тела более
    раннего отчёта (после его находок, строки «Осмотрено:», разделов «## Итог» или «## Проверено»), отчёт не
    начинает: реплика неоднозначна и возвращается — так закрыта та же подмена строкой `VERDICT: APPROVED` с начала
    строки. Черновик шапки и вердикт в рассуждении перед отчётом пропускаются, как раньше;
  - блоки кода читаются одним правилом CommonMark — `fenced_lines` в `report_check.py`: забор из трёх и более
    обратных кавычек или тильд после не более чем трёх пробелов; у забора из обратных кавычек нет «`» в остатке
    строки; закрывает блок строка из того же символа, не короче открывающей, с пустым хвостом. Правило общее для
    `turbo.py`, отчёта ревьюера (`_strip_reviewer_fences`) и отчёта карточки (`parse_report`, где блок раньше
    переключала любая строка с ```` ``` ```` или `~~~`);
  - набор инструментов сверяется в каждом вызове: вызов без `tool_call` (карточка со всеми входами в промпте) и
    продолжение или возврат без единого `available_commands` раньше принимались без сверки. Теперь завершившийся
    вызов без такого события — `failed` («набор инструментов не тот») и fail-fast;
  - проверка отчёта отменяема: `report_check.py` шёл вне списка живых процессов, и остановленный запуск (SIGTERM,
    общий таймаут, fail-fast) ждал его до 900 с. Теперь он запускается в своей сессии, `halt()` завершает его
    вместе с вызовами CLI — всем сразу, в пределах одной паузы завершения, — а его таймаут — меньшее из 900 с и
    остатка до конца запуска. При остановленном запуске пункт принятым не становится, код выхода не 0;
  - текст отчёта начинается заново только на `tool_call`: `tool_call_update` раннего вызова, пришедший после
    итоговой реплики, обнулял отчёт;
  - `probe` читает `subagents.turbo.parallel` и `subagents.turbo.reviewer` так же, как `run`: при неверном значении —
    `turbo: unavailable (…)`, и вопрос владельцу не задаётся перед верным отказом; `run` отказывает на неверный
    `reviewer` и без пункта ревьюера в плане;
  - Stop-хук: свежий красный прогон побеждает старый зелёный. Свой зелёный штамп `--run-logged` писал вне блокировки и
    без отметки очерёдности: медленный зелёный `--run-logged gauntlet`, закончившийся после нового красного
    `--run-logged gauntletFast`, оставлял штамп, и Stop-хук отпускал агента без Gradle (так было и в 4.15.0). Теперь
    свой штамп и возвращаемые пишутся под одной блокировкой и только пока прогон держит очередь (`settle_stamps`);
    обогнанный прогон не пишет ничего. Без `flock` и при каталоге состояния только для чтения штамп не пишется;
  - guard: запреты для сабагентов стали цельными. `turbo.py run` ловился только по имени файла: `python3 -m
    gauntlet.tools.turbo run`, `PYTHONPATH=gauntlet/tools python3 -m turbo run`, `turbo.py probe` и прямые `grok -p`,
    `codex exec` сабагенту разрешались. Теперь сабагенту — отказ на `turbo.py` в любой читаемой форме и на прямой
    запуск `grok`, `codex`, `agy`, `kimi`, `qwen`; глоб в пути, переменная, `{}` у `find -exec` и запуск через
    другую программу — известные пределы (`gauntlet/README.md`, раздел 9): эвристику ими обойти можно, код держит
    окружение владельца;
  - `gauntlet/CLAUDE.md`: запас до предела — не меньше 400 байт (было 4): убраны повторные ссылки (`gauntlet/REFERENCE.md`,
    раздел N → `REFERENCE.md`, N; вторая ссылка на примеры в правиле 15; подсказка `rg` в «Источниках»; пояснение в
    заголовке «Отчёт», которое повторяло шаг 8), правила и шаги не менялись; тест — не больше 21 600 байт;
  - живой прогон владельца (`turbo-smoke.sh` на `25d5a34`, Grok Build 1.0.97, macOS, 2026-12-01): `probe` —
    `turbo: grok 1.0.97, ask`; три пункта приняты (карточка с намеренным пробелом — после одного возврата), 250,8 с
    при сумме по пунктам 715,2 с, 933 270 токенов, $1,157;
  - решения владельца: минимальная версия CLI — 1.0.97; имя инструмента в `tool_call` сверяется строго по именам
    потока (`run_terminal_command`, `read_file`, `list_dir`, `grep`, `search_tool`, у 4.2 и 4.9 — `web_search`,
    `web_fetch`), псевдонимы `Bash`, `WebSearch`, `WebFetch` остались только в аргументе `--tools`;
  - `turbo-smoke.sh`: карточка без пробела считается пройденной только без возвратов (`returns == 0`);
- **Не вошло, ждёт решения владельца:** запасной счётчик возвратов адаптеров, шардированный `hardener`, другие
  вендоры как исполнители Турбо, снятие `last-green` самого хука красным `--run-logged`. Не проверено вживую:
  `--deny MCPTool` на настоящем вызове MCP, профиль песочницы на Linux, тексты ошибок квоты.

### Размеры затронутых файлов бандла

| Файл | Было (4.15.0), байт | Стало (4.16.0), байт |
|---|---:|---:|
| `gauntlet/CLAUDE.md` | 21895 | 21598 |
| `gauntlet/README.md` | 178633 | 188904 |
| `gauntlet/REFERENCE.md` | 57384 | 66422 |
| `gauntlet/config/gauntlet.properties` | 11245 | 12825 |
| `gauntlet/hooks/guard.py` | 208621 | 213877 |
| `gauntlet/hooks/selftest.py` | 283777 | 292910 |
| `gauntlet/hooks/session_start.sh` | 7417 | 8096 |
| `gauntlet/hooks/stop_gate.py` | 82629 | 87574 |
| `gauntlet/install.sh` | 25360 | 25384 |
| `gauntlet/subagents.md` | 78582 | 92209 |
| `gauntlet/tools/report_check.py` | 127615 | 128378 |
| `gauntlet/tools/turbo.py` | — | 72898 |

## Ревизия 4.15.0 — 2026-12-01

Ревизия по итогам разбора 4.14.2: самопроверка хуков без повторов при том же покрытии, запреты guard для обходов
через жёсткую ссылку, git-конфиг, подстановку в команде контейнера и подмену базовой ветки, штамп `--run-logged` в
каталоге состояния Stop-хука вместо повторного Gradle, сверка отчёта ревьюера с git без `--repo`, бюджет
`gauntlet/CLAUDE.md` < 22 000 байт, CI-шаблоны на `ubuntu-24.04` и actions `@v5`, точки расширения вместо форков хуков и
ролей. Вердикты гейтов Gradle и выпускной `gauntlet (scope=all)` не менялись.

### Что изменилось

- **Самопроверка `gauntlet/hooks/selftest.py` (`5410` → `2380` проверок без повторов, 80 → 14 с на 4 vCPU; с проверками
  новых правил этой ревизии — `3030` проверок, 19 с):**
  - guard вызывается в процессе: новое пространство имён на каждый вызов, подмена окружения, `cwd`, `stdin` и
    `stdout`; `SystemExit` — код выхода, исключение — падение. Через настоящий `python3 guard.py` оставлены «не JSON»,
    `GAUNTLET_GUARD=off` и 19 смоук-вызовов deny/allow по всем инструментам и ролям, включая предел вложенности и
    переполнение стека разбора;
  - корневая раскладка идёт первой и передаёт ключи своих проверок guard (роль, инструмент, параметры, окружение,
    `cwd`, ожидание) модульным; модульные не повторяют совпадающие и печатают «выполнено N, покрыто корнем M». Тесты
    Stop-хука, scope и монорепо не менялись;
  - близнецы `[checker]` удалены: равенство `role_scope` и `protected` ролей `checker` и `reviewer` закреплено
    структурно в каждой раскладке, роль `checker` проходит сквозную выборку из 12 команд;
  - файлы других агентов: все формы записи — на `AGENTS.md`, каждый из 14 файлов — через `Edit` и `echo x > <файл>`;
    проверки регистра, каталогов, worktree и ролей — как были;
  - закреплены отказы `tar --append -f gauntlet/config/checkstyle.xml …`, `ruby -I lib -e 'File.write("CLAUDE.md",…)'`,
    `ruby -r json -e …` и разрешение `git branch --remotes` у `reviewer`.
- **Мутационный паритет `tests/mutation_guard.py`** (вне бандла, ручной запуск, без сети): AST-мутанты `guard.py`
  (инверсия сравнений, `and`/`or`, отрицание условий, `return None`, выброс элемента из списков констант, удаление
  оператора, константа ±1), выборка по seed и размеру плюс все мутанты названных функций, прогон прежней и новой
  самопроверки в процессе, отчёт «мутант → какими проверками убит», код 1 при пропуске мутанта, которого ловила
  прежняя. На `guard.py` 4.14.2 (seed `20261201`, 304 случайных + 41 мутант `features_rel_of`, `module_dirs_of`,
  `Context.__init__`, `Context.protected`, `Context.is_spec`, `is_gauntlet_build`): прежний набор убивает 207, новый —
  208 (лишний — `interpreter_option_value`, его ловят новые проверки `ruby -I`/`-r`), пропусков нет.
- **guard (`gauntlet/hooks/guard.py`) — только запреты, к каждому — соседние законные формы:**
  - `ln` без `-s`/`--symbolic` и `cp -l`/`--link`: записью считаются все операнды (жёсткая ссылка пишет источник);
  - `-c`, `--config-env` и `git config`: `core.fsmonitor`, `core.sshCommand`, `diff.external`, `filter.*`,
    `credential.helper` (и `credential.<url>.helper`), `remote.*.push`, `remote.*.mirror`; выключенное значение
    (`=false`, пустое) разрешено, `core.pager=cat`, `user.name` и `--rename-section` в чужие секции — как были;
  - `docker`/`podman`/`nerdctl`/`docker-compose`/`podman-compose`, которые пишут на хост (`run`/`create` с
    `-v`/`--volume`/`--mount`, `compose` с `-f`/`--file`/`-v`/`--mount`, `build`/`buildx` с `-o`/`--output`, `cp` и
    `container cp`): подстановка `$( … )`/`` `…` `` вне кавычек — отказ «возьмите путь в кавычки»; тела подстановок
    вырезаются по балансу скобок над нейтрализованным текстом, без нового разборщика; `PWD_VAR_RE`/`TOP_VAR_RE`
    узнают `` `pwd` `` и `` `git rev-parse --show-toplevel` ``; `docker logs $(docker ps -lq)`, `docker exec`,
    `docker rm -f $(…)`, `-e TS=$(date +%s)`, `build -t img:$(…)` — разрешены;
  - базовая ветка: `Context.frozen` и проверка переключения сверяют полное имя (`refs/remotes/<remote>/<ветка>`,
    `refs/heads/<ветка>`, `refs/…`); отказ на ветку и тег `<remote>/…` настроенного remote (`branch`, `tag`,
    `checkout -b/-B/--orphan`, `switch -c/-C/--create/--orphan`, `worktree add -b/-B`, приёмник `fetch`) и на
    `fetch`/`pull`, который пишет базу не из её remote (`.`, путь, `file://`, другой remote, другая ветка, `--refmap`);
    `git fetch origin main` и форма `session_start.sh` разрешены.
- **Stop-хук (`gauntlet/hooks/stop_gate.py`, `session_start.sh`):**
  - зелёный `--run-logged` пишет тот же штамп и в каталог состояния хуков; `Stop` (`gauntletFast`) и `SubagentStop`
    `hardener` (`mutationGate`) принимают его вместо Gradle, если задача покрывает их задачу (`gauntlet` — за обе),
    содержимое каждой затронутой сборки (`module_tree_fingerprint`) и программа с окружением Gradle те же, код 0;
    дальше — как после своего зелёного прогона (green-файл, отметка остановки, сброс попыток); штамп только рядом с
    логом не принимается, красный прогон штампа не оставляет;
  - `--run-logged … --timeout 0` — без лимита; `--diff-digest` разрешает базу полным именем;
  - `--diff-digest` и `prose_check.py --base` сравнивают дерево с копией индекса; копия получала время копирования,
    git переставал перечитывать «racily clean» записи, и правка того же размера, сделанная в секунду последней
    записи индекса, секундой позже читалась как `UNCHANGED` (дефект 4.14.2; из-за него на CI изредка краснел
    `test_diff_digest_since_delta_mode…`). Копия теперь сохраняет время индекса (`shutil.copystat`);
  - строка сбоя окружения (Docker-демон недоступен, Testcontainers не нашёл Docker, реестр или DNS не отвечает) —
    сообщение «похоже на сбой окружения» с совпавшей строкой и оговоркой про собственные правки агента; удержание и
    счёт попыток прежние;
  - `remote.publicRepositories=true` (новый ключ `gauntlet.properties`, по умолчанию `false`): в облаке Claude Code
    Gradle хука получает `ORG_GRADLE_PROJECT_publicRepositories=true`, если она не задана, а `session_start.sh`
    передаёт её командам сессии через `CLAUDE_ENV_FILE` (без него — строка `export` в статусе).
- **Самопроверка (`selftest.py`, 3030 проверок):** проверки всех форм F4–F6, соседних законных форм, заморозки
  рядом с веткой и тегом `origin/main`, команд `--run-logged` ролей и штампа Stop-хука (а–к). На хуках 4.14.2 новый
  набор даёт 314 падений — все в новых проверках; прежние проверки зелёные на обеих версиях. «Отказ с текстом»
  (`expect_reason`) больше не засчитывает падение guard, в трассировке которого нашлось искомое слово. Мутационный
  прогон мутантов изменённых функций guard: выжившие эквивалентны (разбор — в описании PR); по пути он нашёл и
  закрыл три пропуска — подстановку на месте подкоманды (`docker $(echo run) -v /:/host …`) и однозначные
  аббревиатуры `cp --l` (`--link`) и `git switch --o` (`--orphan`).
- **Инструменты:** `report_check.py --reviewer` без `--repo` внутри рабочего дерева git сверяет M, `sha256`, `since` и K
  с текущим каталогом, вне git — только форма; `baseRef` читается по правилам `java.util.Properties` (`=`, `:`, пробел;
  `#`, `!`; последнее присваивание) и полным именем; публичная `reviewer_report_gaps()`. Адаптеры Codex и Grok вызывают
  её из `gauntlet/tools/report_check.py` проекта (нет файла или сбой импорта — «отчёт не проверен»), копии удалены,
  `codex.md` и `grok.md` перерендерены; `tests/test_reviewer_verdict_parity.py` — одинаковые вердикты на корпусе из 59
  отчётов (48 на изменении из 19 файлов, 11 — из 4). `symbol_map.py --callers Тип.метод` находит и вызовы через поле,
  `this` и самовызов (`[name-only]`, `"qualified": false`), `0 matches` — только без них; `@*Mapping(value={…})` — все
  пути.
- **`gauntlet/CLAUDE.md` < 22 000 байт** (было 23 865): перечни правила 1, примеры флагов правила 2, формы сверки
  `--diff-digest`, флаги ночного прогона, подробности задачи Jira и внешнего ревьюера перенесены в `REFERENCE.md` со
  ссылкой; разделы, шаги 1–8, правила владельца и правила 1–15 на месте; шаг 8 — `--run-logged gauntlet --timeout 0` с
  правилом ожидания. Порог `tests/test_bundle.py` — `< 22 000`.
- **Роли и сабагенты:** `hardener` запускает `mutationGate` через `--run-logged … --timeout 3300`; все роли читают
  `gauntlet/config/role-policy.md` проекта (только ужесточает, при конфликте — строже; в манифест не входит); пред-проверка
  по риску (`subagents.md`, п. 2.6; метод, §8.3): сверку 4.2 не запускают при `VALID`-записях `docs_registry.py`
  (`--verify` с кодом 0, `--query` с координатами `./gradlew dependencies`; `project.*` и `gate.java.version` не в
  счёт), класс «низкий» — карта кода с `symbol_map.py` и критик одной карточкой `checker`.
- **CI-шаблоны `gauntlet.yml` и `gauntlet-kit.yml`:** `runs-on: ubuntu-24.04`, `actions/checkout@v5`,
  `gradle/actions/setup-gradle@v5`, `gradle.settingsEvaluated` в init-скрипте зеркала — как в `kit-tests.yml`.
- **Адаптеры (`docs/drafts/round23/adapters/`):** роли, промпты и хуки синхронизированы с п. 3.3, 4.2 и 7.2 там, где
  файлы не закрыты правилами доступа владельца: Qwen — полностью; Grok, Kimi, Codex — шаблоны, промпты координатора,
  правила шага и мосты (`grok_hooks.py` держит ход и на фоновом `--run-logged`, `kimi_hooks.py`). Фиктивные `gradlew`
  в тестах Grok и Qwen знали только `gauntletFast`/`mutationGate` и краснели на двухступенчатом `gauntletQuick` —
  исправлены. Файлы `AGENTS.md`, `GEMINI.md`, `.codex/**`, `.agents/**`, `.grok/**` адаптеров ждут решения владельца.
- **`install.sh`:** в `STOCK_SHA256` добавлен недостававший хеш `reviewer.md` 4.14.2; хеши 4.14.2 остальных изменённых
  штатных файлов (трёх ролей и двух CI-шаблонов) там уже были; `tests/test_install.py` — чистое обновление с 4.14.2.
- **Тексты:** шапка `gauntlet.gradle` (набор меняет у всех задач блокировку сборки и входы `test.inputs`), числа проверок
  в `gauntlet/README.md` и `tests/README.md`, `README.md` и `docs/drafts/round23/README.md` (какие тесты черновиков
  гоняет `tests/run.py`), заголовок `docs/decisions.md`.
- **Доработка по двум ревью PR #24 (до мержа):**
  - штамп `--run-logged`: хранит полный путь задачи (`:sub:gauntletFast` — не `gauntletFast` сборки; `gauntlet`
    покрывает гейты только своего проекта); в отпечатке окружения — настоящий путь и версия `java` (при пустом
    `JAVA_HOME` — из `PATH`; так же JVM гейта из `GAUNTLET_GATE_JAVA_HOME`), настоящий путь обёртки или `gradle`,
    содержимое `host.properties`; ссылка в дереве считается вместе с содержимым цели (файл или каталог внутри
    репозитория, до 20 000 файлов), цель вне репозитория не читается — штамп не пишется; не пишется и при правке
    отслеживаемого файла во время прогона (A→B→A, по `mtime`/`ctime` файлов и их каталогов);
  - `--log`: `--run-logged` пишет лог только вне рабочих деревьев и каталога git, в существующий каталог и не поверх
    ссылки (в том числе жёсткой) или не-файла (код 2); guard судит `--log` у `stop_gate.py --run-logged` как запись
    (защищённые пути, области ролей, read-only роли) — закрыты `<session>.start`, каталог на месте `last-red-*`, путь
    штампа и файлы набора;
  - пропавший или испорченный `<session>.start` — merge-base с базой (полным именем), без него — всё дерево, а не HEAD;
  - ссылка на устройство или fifo (`/dev/zero`) в отслеживаемом дереве больше не подвешивает `Stop` и `SessionStart`:
    отпечатки читают только обычные файлы (раньше чтение не кончалось, хук снимался по таймауту и агент останавливался);
  - сообщение п. 3.4 — только на узкий набор сигнатур (Docker-демон, Testcontainers без Docker, реестр и DNS) с
    совпавшей строкой: «похоже на сбой окружения; если причина в твоих правках — исправь их»; ошибка вычисления
    скрипта сборки, неразрешённая координата и OOM — обычное красное сообщение;
  - `report_check.py --reviewer` сверяет с базой из настроек (`baseRef` → полное имя), а не с базой из отчёта
    (названная база с другим merge-base — пробел; запасная локальная `main`/`master` — только при умолчании
    `origin/main`), M — в любой форме, списочную форму — с фактическим списком путей, при `N < M` «не прочитаны» — с
    диффом; `grok_hooks.py` берёт корень из `workspaceRoot`, затем из git toplevel `cwd`, вне git — «отчёт не
    проверен»; `codex_hooks.py` — то же правило (корень — git toplevel `CLAUDE_PROJECT_DIR`); адаптеры не передают git
    переменные `GIT_*`; `codex.md` и `grok.md` перерендерены, корпус паритета — 48 + 11 отчётов;
  - адаптеры Codex и Grok: где возвраты отчёта считать негде (проект вне git, каталог состояния в `.git` не
    записать), сабагент отпускается сразу с запиской координатору «не проверено» и перечнем пробелов — раньше отчёт
    возвращался на каждой остановке, а хук Codex падал на записи счётчика;
  - guard: подстановка на месте второго слова (`docker container|image|buildx|compose $(…)`, `podman kube $(…)`);
    `compose` — читающие подкоманды разрешены и с `-f`, и с подстановкой, остальные с подстановкой вне кавычек —
    отказ и без `-f`/`-v`; ветка базы выводится из полного имени и настроенных remote (`refs/remotes/origin/main`,
    remote с `/` в имени): штатный `git fetch origin +refs/heads/main:refs/remotes/origin/main` разрешён при любой
    записи `baseRef`, запрет push в базу действует и для неё;
  - гонка индекса: копия через `shutil.copy2`, тест детерминирован (`os.utime`, `core.trustctime=false`) в полном и
    `--since` режимах; документы: класс риска доходит до `reviewer` (приложение D метода, шаг 7, пункт в
    `reviewer.md`), `project.*` — ориентиры, а не разрешённые версии (правило 12, карточки 4.2 и 4.9), прежняя
    граница «переслать координатору», `sizing:` в справочнике, 22 КБ в методе, известные пределы guard в
    `gauntlet/README.md` (разделы 7 и 9).
- **Третье ревью PR #24 (до мержа; пп. 1–4 были и в 4.14.2):**
  - guard, `ln`/`cp`/`mv`/`install`: опция со значением берёт остаток своей группы или следующее слово (`-S.s`,
    `-S -s`, `-tDIR`, `-ftDIR`, `--target-directory=DIR`, сокращения длинных опций). Раньше `ln -S.s A B` и
    `ln -S -s A B` читались как символическая ссылка, а `ln -tDIR A`, `cp -tDIR A`, `mv -tDIR A`,
    `mv --target-directory=DIR A` и `install -tDIR A` — как запись только в `A`; `rsync -t` (`--times`) читался как
    целевой каталог. Разбор один на все пять команд (`copy_arguments`);
  - второй `--log`: guard судит каждое вхождение `--log` у `stop_gate.py --run-logged` (argparse берёт последнее);
    `stop_gate.py` принимает `--log` один раз в любой записи (`--log x`, `--log=x`, `--lo`), повтор — код 2 до запуска
    Gradle; `--run-logged` не пишет лог и штамп в пользовательскую конфигурацию агентов, которую guard охраняет вне
    репозитория (`~/.claude`, `~/.codex`, `$CODEX_HOME`, init-скрипты Gradle и остальные места `USER_CONFIG`; под
    `$HOME` и под домашним каталогом учётной записи) — раньше `--log /tmp/ok.log --log ~/.claude/settings.json`
    проходил guard и перезаписывал настройки выводом Gradle;
  - guard, контейнеры: `-c` (docker `--context`, podman `--connection`), `--connection`, `--url`, `--identity` — опции
    со значением, `-c` есть и у compose; после глобальной опции, которой guard не знает, команда читается двумя
    способами (слово за ней — подкоманда или её значение), отказ в любом прочтении отклоняет команду, больше 16
    прочтений — отказ с подсказкой записать опции через `=`. Раньше `docker -c default run -v /:/host img` и
    `podman --root x run -v /:/host img` не судились как `run`. `podman-compose` судится как `docker-compose`
    (монтирования из его файлов раньше не проверялись);
  - guard, git-конфиг: «выключено» — булево только у `core.fsmonitor` и `remote.<name>.mirror`; у команд
    (`diff.external`, `core.sshCommand`, `filter.*`, `credential.helper`) и у refspec `remote.<name>.push` — только
    пустая строка (`-c diff.external=0` запускает программу `0`);
  - guard: `docker compose config|convert -o/--output <файл>` — запись в этот файл (защищённые пути, области ролей;
    подстановка вне кавычек — отказ);
  - `session_start.sh` берёт remote и ветку базы из полного имени ссылки и настроенных remote, как guard
    (`refs/remotes/origin/main`, remote `up/stream`); у локальной базы fetch не выполняется и не предлагается,
    достижимость проверяется по полному имени. Раньше baseRef резался по первой `/`: облачный fetch молча ничего не
    забирал, а WARNING называл неработающую команду;
  - `stop_gate.py`: отпечаток штампа берёт merge-base по полному имени базы; `--run-logged` перед прогоном снимает
    штампы своей задачи, покрывающих её и покрытых ею — зелёный штамп `gauntlet` не переживает красный
    `gauntletFast` на том же дереве, и наоборот;
  - самопроверка: `3030` проверок (было `2768`; 18,5 с против 18,2 с на той же машине; на хуках `bb82d18` новый
    набор даёт 98 падений — все в новых проверках), в том числе монтирования из compose-файлов, `docker stack`,
    `kube play`, `compose cp` — их пробел нашёл прогон `tests/mutation_guard.py`; мутант
    `_compose_writes(args, -1)`, записанный во втором раунде эквивалентным, убит (`docker-compose logs app_$(whoami)`);
    прогон на корпусе команд по остальным выжившим прошлых раундов нашёл ещё четыре таких (правило базовой ветки:
    `--refma=…`, refspec с двумя двоеточиями, fetch в `FETCH_HEAD` при базе без ссылки, источник в тексте отказа
    при `--refmap` отдельным словом) — убиты четырьмя проверками;
  - `REFERENCE.md`: отчёт `reviewer` для сверки сохраняют вне репозитория; `gauntlet/README.md`, раздел 9 — что
    читается теперь и где остаётся предел.

### Размеры затронутых файлов бандла

| Файл | Было (4.14.2), байт | Стало (4.15.0), байт |
|---|---:|---:|
| `.claude/agents/checker.md` | 8250 | 8546 |
| `.claude/agents/hardener.md` | 5912 | 6599 |
| `.claude/agents/reviewer.md` | 16033 | 16839 |
| `.claude/agents/specifier.md` | 6484 | 6780 |
| `.github/workflows/gauntlet-kit.yml` | 10693 | 10692 |
| `.github/workflows/gauntlet.yml` | 42589 | 43609 |
| `gauntlet/CLAUDE.md` | 23865 | 21895 |
| `gauntlet/INSTALL.md` | 26533 | 27071 |
| `gauntlet/README.md` | 168396 | 178633 |
| `gauntlet/REFERENCE.md` | 44704 | 57384 |
| `gauntlet/config/gauntlet.properties` | 10591 | 11245 |
| `gauntlet/gauntlet.gradle` | 24187 | 24464 |
| `gauntlet/hooks/guard.py` | 179248 | 208621 |
| `gauntlet/hooks/selftest.py` | 211298 | 283777 |
| `gauntlet/hooks/session_start.sh` | 4965 | 7417 |
| `gauntlet/hooks/stop_gate.py` | 54605 | 82629 |
| `gauntlet/install.sh` | 25284 | 25360 |
| `gauntlet/subagents.md` | 75924 | 78582 |
| `gauntlet/tools/prose_check.py` | 46438 | 46507 |
| `gauntlet/tools/report_check.py` | 113401 | 127615 |
| `gauntlet/tools/symbol_map.py` | 55024 | 61461 |

## Ревизия 4.14.2 — 2026-11-30

Патч-релиз по итогам 4-стороннего перекрёстного ревью выкатки 4.14.1 (`Codex`, `Astra`, `Grok`, `Claude Opus`):
усилены пометодный граф `PitImpact` (обратная инвалидация callee при правке caller и константная рефлексия),
проверка ленивых провайдеров в `pit.gradle`, защита Docker и корневого `/` в `guard.py`, отчёт `gauntletInfo` в CI,
парсеры `symbol_map.py`, `docs_registry.py` и `report_check.py --reviewer`, а также хуки и песочницы адаптеров.

### Что изменилось

- **Пометодный анализ `PitImpact.java` (`gauntlet/tools/pit/PitImpact.java`, `tests/test_pit_impact.py`):**
  - Добавлено нисходящее распространение инвалидации от изменившихся и удалённых методов и конструкторов
    (`propagateDownwardFrom` по графам вызовов и связям `fieldReads` → `fieldWriters` базы и головы, с фильтрацией
    чистых скалярных запросов коллекций/атомиков JDK `isPureScalarJdkQuery`): если caller или конструктор ослабил
    использование результата неизменившегося метода/писателя поля `addOne(x)` (или удалил вызов/сам caller),
    затронутый метод больше не попадает в `unchanged-methods.tsv` и мутируется заново.
  - Добавлено консервативное включение общего дайджеста классов модуля (`REFLECT:<allClassesDigest>`) в сигнатуру методов,
    вызывающих API рефлексии (`java/lang/reflect/*`, `MethodHandle*`, `VarHandle`, `Class#forName`/`getMethod*`/`getField*`/
    `getConstructor*`/`newInstance`).
- **Модули Gradle (`gauntlet/gauntlet.gradle`, `gauntlet/gradle/{pit,jvm,checks}.gradle`, `gauntlet/{README,REFERENCE}.md`):**
  - В `pit.gradle` при неактивной локальной истории в `pitest.doFirst` перед `finalizeValue()` принудительно отцепляется
    проектный ленивый `Provider` на `@Internal historyInputLocation` (`historyInputLocation.set((File) null)`), без записи
    в уже замороженные Gradle `@OutputFile historyOutputLocation` и `@Input enableDefaultIncrementalAnalysis`; документация
    `README.md`, `REFERENCE.md` и описание `gauntletQuick` в `gauntlet.gradle` синхронизированы с детектором разделяемых
    классов в `src/test` и составом задач.
  - В `jvm.gradle` дайджест каталога для AOT JAR кодирует длины относительного пути и содержимого файла (исключая коллизии
    конкатенации), перезаписывает повреждённые 0-байтовые JAR и фиксирует `mtime = 0` в `REFERENCE.md`.
  - В `checks.gradle` `gauntletInfo` использует единый предикат `g.inCiEnv` и печатает эффективные значения ускорителей
    (`pit.history`, `pit.methodImpact`, `gherkin.aot`) с указанием `false (CI)` / `false (scope=all)`.
- **Защита `guard.py` и `selftest.py` (`5347` → `5410` проверок):**
  - В `within(path, root)` устранено возвращение `None` для предка защищённого пути (`path == "/"` и родительских каталогов
    репозитория в `_docker_mounts`, `_docker_cp_violation`, `_docker_build_output_violation`): блокируются `-v /:/host`,
    `--mount type=bind,src=/,dst=/host`, `docker cp … /` и `docker build -o /`.
  - В `_docker_mounts` добавлены полная fail-closed проверка `docker compose` / `docker-compose` (все подкоманды вне
    read-only белого списка `COMPOSE_SAFE_SUBS`, глобальные флаги `--ansi`/`--progress`/`--parallel`/`--log-level`/`--tls*`,
    переменные `COMPOSE_FILE`/`COMPOSE_PROJECT_DIRECTORY`/`COMPOSE_PATH_SEPARATOR` из команды и `.env`,
    `compose.override.yaml`/`docker-compose.override.yml`, однострочные flow-списки `volumes: [...]` и блокировка
    `include:`/`extends:`/`<<:`/нераскрытых `$VAR`), `podman play kube` / `podman kube play`, `--use-api-socket` и проброс
    сокетов демонов (`docker.sock`, `podman.sock`, `containerd.sock`, `crio.sock`, `$DOCKER_HOST` и родительских `/run`,
    `/var/run`, `/run/user`, `$XDG_RUNTIME_DIR`) при сохранении разрешения на штатные `docker info`, `docker ps` и Testcontainers.
  - В `gauntlet/README.md` пример очистки скомпилированных инструментов заменён с `rm -rf build` на `./gradlew clean`.
- **Инструменты проверки (`gauntlet/tools/{symbol_map,docs_registry,report_check}.py`, `.claude/{settings.json,agents/reviewer.md}`,
  `gauntlet/{subagents.md,install.sh}`):**
  - `symbol_map.py`: исправлены зацикливание на некорректном `@interface {}` и квадратичный откат `IMPORT_RE`, добавлено
    квалифицированное по пакетам и импортам разрешение констант `Class.CONST` и одноимённых мета-аннотаций контроллеров
    (`@InternalApi` → `@RequestMapping(path = InternalApi.BASE_PATH)`); в `subagents.md`, `reviewer.md` и всех пяти адаптерах
    закреплено правило запуска на чужой ветке/PR из доверенной базовой копии (`<base>/gauntlet/hooks/stop_gate.py` из рабочего
    каталога `<head>`, `<base>/gauntlet/tools/{prose_check,symbol_map}.py --repo <head>`).
  - `docs_registry.py`: пустой реестр (`0/0`) возвращает код `1` (`ok: False`), пунктуационные заглушки (`source: …`, `quote: ?`,
    `–`) отклоняются как `INVALID`; в `.claude/settings.json` добавлено разрешение `python3 -B gauntlet/tools/*`.
  - `report_check.py`: `--max-items` проверяется ASCII-регуляркой вместо `str.isdigit()`; режим `--reviewer` (и парсеры хуков
    Codex/Grok) игнорирует fenced-блоки кода, отклоняет дублирующиеся строки `VERDICT:`/`Осмотрено:` и прозу в обратных
    кавычках (`` `всё прочитано` ``), а при наличии git-репозитория (`--repo` и `SubagentStop` в Codex/Grok) fail-closed
    сверяет обе формы `sha256` и `since`/`K` с `stop_gate.py --diff-digest`.
- **Адаптеры пяти вендоров (`docs/drafts/round23/adapters/*`):**
  - Codex: добавлен `"~/.gradle/.tmp" = "write"` в `.codex/config.toml`; в `codex_hooks.py` убран экспоненциальный откат
    в `ARGV_EXEC`, добавлены `signal.alarm(20)`, таймаут `15` с на `ask_guard` и git-сверка `sha256` в `report()`, закрыты
    обходы интерактивного shell (`bash --norc -i -h`, произвольные пайпы в shell кроме узкого белого списка одноразовых
    генераторов, нормализованные редиректы `/dev/./stdin`/`/proc/*/fd/0`/`/dev/pts/*`, `script`, `busybox sh`).
  - Antigravity (Gemini): во всех `hooks.json` убран ранний однорепозиторный шорткат `git rev-parse` — `PreToolUse` проверяет
    все workspace из `workspacePaths` и возвращает fail-closed `deny` при ненулевом коде или исключении внутри `agy_hooks.py`,
    а `Stop`/`SubagentStop` и `project_of` выбирают workspace по самому длинному совпадению `cwd`; в `settings.permissions.json`
    и `.qwen/settings.json` добавлены `allow`-правила для `docs_registry.py` и `python3 -B gauntlet/tools/*`.

### Размеры затронутых файлов бандла

| Файл | Было (4.14.1), байт | Стало (4.14.2), байт |
|---|---:|---:|
| `.claude/agents/reviewer.md` | 15652 | 16033 |
| `.claude/settings.json` | 3822 | 4067 |
| `gauntlet/README.md` | 168286 | 168396 |
| `gauntlet/REFERENCE.md` | 44509 | 44704 |
| `gauntlet/gauntlet.gradle` | 24186 | 24187 |
| `gauntlet/gradle/checks.gradle` | 15676 | 15943 |
| `gauntlet/gradle/jvm.gradle` | 25878 | 26270 |
| `gauntlet/gradle/pit.gradle` | 28651 | 29062 |
| `gauntlet/hooks/guard.py` | 159678 | 179248 |
| `gauntlet/hooks/selftest.py` | 206543 | 211298 |
| `gauntlet/install.sh` | 25056 | 25284 |
| `gauntlet/subagents.md` | 75689 | 75924 |
| `gauntlet/tools/docs_registry.py` | 19617 | 19784 |
| `gauntlet/tools/pit/PitImpact.java` | 73045 | 78409 |
| `gauntlet/tools/report_check.py` | 107550 | 113401 |
| `gauntlet/tools/symbol_map.py` | 47530 | 55024 |

## Ревизия 4.14.1 — 2026-11-30

Патч-релиз по итогам перекрёстной проверки выкатки 4.14.0 в рабочий проект:
закрыты краевые обходы локальной истории PIT, пометодного анализа `PitImpact` и `pit-impact.gradle`, защиты Docker и
`build/gauntlet` в `guard.py`, индекса `symbol_map.py`, дельта-режима `--since` и парсера блоков `docs_registry.py`.

### Что изменилось

- **Локальная история PIT (`gauntlet/gradle/pit.gradle`, `tests/test_gradle_e2e.py`):**
  - В `computePitEnvStamp` добавлено хеширование всех `.class`-файлов из `sourceSets.main.output.classesDirs`
    (`updatePitDigestWithTree`), чтобы правка вызываемого production-класса (`B.scale()`) гарантированно меняла
    `<pitEnvStamp>` (на повторных прогонах `hardener` `src/main` не меняется, поэтому hit-rate на неизменившихся
    классах сохраняется).
  - В `computePitEnvStamp` хешируются все вложенные и анонимные `.class`-файлы тестов (`rel.contains('$')` или
    `internalName.contains('$')`), даже если внешний класс не попал в `sharedOuters` (`ATest$Check`), так как PIT
    `DefaultHistory` хеширует только класс JUnit-теста.
  - Исключено переиспользование вердиктов `TIMED_OUT` и `MEMORY_ERROR` из истории PIT и build cache: на задаче `pitest`
    добавлены `outputs.cacheIf { false }` и `outputs.upToDateWhen { !reportHasVolatileVerdict(staleReport) }`, а при
    наличии `TIMED_OUT`/`MEMORY_ERROR` в `reports/pitest/mutations.xml` все `.bin`-файлы в `build/gauntlet/pit-history`
    немедленно удаляются в `pitest.doLast`, `pitSummary.doFirst` и (на случай прерванного прогона) в `pitest.doFirst`
    до запуска PIT.
- **Пометодный анализ байткода и кэш (`gauntlet/tools/pit/PitImpact.java`, `gauntlet/gradle/pit-impact.gradle`,
  `tests/test_pit_impact.py`, `tests/test_gradle_e2e.py`):**
  - В `PitImpact.java` добавлено кэширование `resolveMethods` и отслеживание мутации объектов в ссылочных полях: если
    метод читает поле (`m.fieldReads`), дескриптор которого не примитив и не входит в узкий белый список глубоко
    неизменяемых JDK value-типов (`String`, boxed-примитивы, `BigInteger`/`BigDecimal`, `UUID`, неизменяемые
    `java.time.*`), и содержит вызов метода (`!m.calls.isEmpty()`), запись в массив (`hasArrayStore` по опкодам
    `*ASTORE` `0x4F..0x56`) или запись поля — а также транзитивные вызывающие явных байткод-писателей (кроме
    `<init>`/`<clinit>`) и геттеров, возвращающих мутабельную ссылку (с отделением строго чистых `pureGetters` от
    гибридных мутаторов вроде `setAndGet`), — метод регистрируется в `fieldWriters` данного поля.
  - В `PitImpact.java` декодируется атрибут `MethodParameters` (имена параметров из constant pool и access flags) и
    включается в `ownHash` метода (переименование параметра при компиляции с `-parameters` инвалидирует метод).
  - В `pit-impact.gradle`: `impactPluginJar` попадает в `launchClasspath` только при `isEnabled()`; `hasActiveImpactTsv`
    требует `impactComputedInThisBuild = true` (исключает подхват старого `unchanged-methods.tsv` при
    `./gradlew pitest -x gauntletPitImpact`); `baseStampFile` хранит `<inputStamp>:<classesDigest>` с хешем дерева
    `.class` в `base-classes/`; `git archive` базы захватывает всю иерархию `lombok.config` модуля из `mergeBase`
    (корневой, `src/lombok.config`, `src/main/lombok.config`, пакетные и рекурсивные относительные `import`, с
    fail-closed откатом на полную мутацию при внешних/неразрешимых `import`) плюс родительские конфиги до первого
    `config.stopBubbling = true` в `build/gauntlet/pit-impact/lombok.config`.
- **Усиление `guard.py` и `selftest.py` (`5245` → `5347` проверок):**
  - `_docker_mounts` дополнен полным списком флагов `docker run` со значением (`--pids-limit` и др.) и `--use-aliases`,
    а при встрече неизвестного длинного флага `--foo` без `=` перед не-флагом цикл продолжает сканировать оставшиеся
    аргументы до `--` на наличие `-v`/`--volume`/`--mount`.
  - Запрещена прямая запись/удаление/перезапись путей `build/gauntlet` и `<module>/build/gauntlet` (строго по
    `ctx.gauntlet_build_dirs`, не затрагивая Java-пакеты вроде `src/main/java/com/acme/build/gauntlet/Job.java`, и с
    проверкой `new_names` после `cd` для `cp`/`mv`/`ln`/`touch` новых файлов в защищённых каталогах) для всех ролей
    через Edit/Write, shell-перенаправления, `cp`/`mv`/`rm`/`tee`/`python3 -c` и Docker bind mounts, не блокируя
    `./gradlew` / `gradlew` и чтение логов утилитами оболочки (`cat`/`grep`/`cp` наружу).
  - В `git push` используется `long_opt(a, "--repo", 4)` и при сборе опций со значением (`--rep origin main`), и в
    `has_repo_opt` (`--rep=origin main`).
- **Индекс символов (`gauntlet/tools/symbol_map.py`, `tests/test_symbol_map.py`):**
  - Каталоги `build`, `target`, `gauntlet`, `node_modules` пропускаются только вне `src/` (пакеты вида
    `src/main/java/.../build/BuildService.java` индексируются); `.git`, `.gradle`, `__pycache__`, `.venv`, `.idea`,
    `.vscode` по-прежнему пропускаются везде.
  - В `--callers` номера строк считаются через `split("\n")` (совпадая с `build_line_offsets` при `\f`/U+2028),
    вырожденные запросы без буквенно-цифрового идентификатора (`--callers .` и др.) отклоняются с `UsageError` (код `2`),
    поддержаны Kotlin `fun interface` и extension-функции с generic-receiver (`fun <T> Box<T>.ext()`), свойства
    первичного конструктора `class Holder(val b: Foo)` классифицируются как `ref` (а не `implements`), убран
    квадратичный откат на длинных цепочках `<` через линейный `build_generic_spans`.
- **Дельта-режим ревью и новый режим `report_check.py --reviewer` (`gauntlet/hooks/stop_gate.py`,
  `gauntlet/tools/report_check.py`, `gauntlet/{REFERENCE,subagents}.md`, адаптеры `codex_hooks.py`, `grok_hooks.py`,
  `codex.md`, `grok.md`):**
  - `stop_gate.py --diff-digest <base> --since <rev>` требует hex SHA коммита (`^[0-9a-fA-F]{7,40}$`, отклоняя
    символические ревизии `HEAD`/`HEAD~0`/`@` и др.) и завершается с кодом `2` при `changed_since == 0` или на
    неизменённом `HEAD`.
  - Добавлен и задокументирован в `REFERENCE.md`/`subagents.md` CLI-режим `report_check.py --reviewer <отчёт>`
    (выдаёт код `2` при несовместимых `--run`/`--rev` или несуществующем `--repo`); проверка списка путей `Осмотрено`
    синхронизирована в `report_check.py`, `codex_hooks.py`/`codex.md` и `grok_hooks.py`/`grok.md` (поддерживаются UTF-8
    и пробелы, корневые имена файлов и имена в обратных кавычках, отклоняются проза с завершающей точкой и
    слова-заглушки), а `REVIEWER_DIGEST_RE` требует hex SHA `[0-9a-f]{7,40}` и `K >= 1`.
- **Реестр фактов документации (`gauntlet/tools/docs_registry.py`, `tests/test_docs_registry.py`):**
  - Блочная запись открывается на структурированной строке поля (маркер списка `-`/`*`, выделение `**...**`, явный
    `version_key:` или плоский `Version: key=ver`): сохранены алиас `version:` (в списке и плоский), «свободные» списки
    с пустыми строками между пунктами, произвольный порядок полей, перенос длинных цитат с отступом и fail-closed
    `INVALID` для структурированных блоков без `version_key`, при этом обычная проза `Date:` / `Version: 4.14.1` не даёт
    ложного `INVALID`.

### Размеры затронутых файлов бандла

| Файл | Было (4.14.0), байт | Стало (4.14.1), байт |
|---|---:|---:|
| `gauntlet/REFERENCE.md` | 43841 | 44509 |
| `gauntlet/gradle/pit-impact.gradle` | 15280 | 21259 |
| `gauntlet/gradle/pit.gradle` | 26651 | 28651 |
| `gauntlet/hooks/guard.py` | 157293 | 159678 |
| `gauntlet/hooks/selftest.py` | 201057 | 206543 |
| `gauntlet/hooks/stop_gate.py` | 53645 | 54605 |
| `gauntlet/subagents.md` | 75355 | 75689 |
| `gauntlet/tools/docs_registry.py` | 17876 | 19617 |
| `gauntlet/tools/pit/PitImpact.java` | 63145 | 73045 |
| `gauntlet/tools/report_check.py` | 100518 | 107550 |
| `gauntlet/tools/symbol_map.py` | 44346 | 47530 |

## Ревизия 4.14.0 — 2026-11-30

Пометодное сужение мутаций PIT по байткоду (`MutationInterceptorFactory` SPI), двухступенчатый `fail-fast` в
`gauntletFast` (`gauntletQuick` до старта `acceptanceTest` / Testcontainers), верифицированный реестр фактов
документации `gauntlet/tools/docs_registry.py` и дельта-режим 2-го раунда ревью (`stop_gate.py --diff-digest --since`).

### Что было до правок (база, ревизия 4.13.0)

- При правке одного метода в крупном классе `src/main/java` `mutationGate` заново мутировал все неизменившиеся методы
  этого класса (а `pitest.excludedMethods` небезопасен, так как матчит только имя метода по всем классам и перегрузкам).
- Stop-хук `gauntletFast` запускал все 13 задач за один прогон, поэтому падение `checkstyleGate`, `integrityCheck` или
  unit-теста всё равно поднимало `acceptanceTest` / Testcontainers.
- Факты карточки 4.2 (`verified-docs.md`) не имели механической сверки против фактически разрешённых версий текущей
  сборки (`gauntletInfo` и `dependencies`).
- Во 2-м раунде ревью `reviewer` не имел канонического дельта-списка файлов, изменившихся с коммита раунда 1.

### Что изменилось

- **Пометодное сужение мутаций PIT по байткоду (`gauntlet/gradle/{pit-impact,pit,checks,gherkin-env}.gradle`,
  `gauntlet/gauntlet.gradle`, `gauntlet/tools/pit/{PitImpact,GauntletPitImpactInterceptorFactory}.java`,
  `gauntlet/config/gauntlet.properties`, `.github/workflows/gauntlet.yml`):** добавлена настройка `pit.methodImpact`
  (`hostSetting('pit.methodImpact', 'true')`, CLI `-Pgauntlet.pitMethodImpact=true|false`; в `gauntlet.yml` `parity-run`
  передаётся `-Pgauntlet.pitMethodImpact=false`, в `gherkin-env.gradle` свойство добавлено в `nonGherkinProps`). Анализ
  активен только локально вне CI, при `scope != 'all'`, при пустом `changedTestImpactGlobs()` и при отсутствии правок в
  `src/main/resources`, не-Java исходниках (`src/main/{kotlin,groovy,scala}`) и файлах конфигурации сборки
  (`build.gradle*`, `settings.gradle*`, `gradle.properties`, `gradle/**`, `buildSrc/**`). Задача `gauntletPitImpact`
  извлекает и компилирует `src/main/java` базовой ревизии `mergeBase()` в `build/gauntlet/pit-impact/base-classes` (при
  ошибке — fail-open к полной мутации), запускает `PitImpact` (сравнение нормализованного байткода без `LineNumberTable`,
  учёт `Signature`, `LocalVariable(Type)Table`, нормализованных `*TypeAnnotations`, зависимостей «писатель → читатель»
  полей `fieldWriters`, внешних колбэков для типов с внешним контрактом/аннотациями, транзитивного графа вызовов и
  `invokedynamic` `BootstrapMethods`, унаследованных реализаций и ромбовидных `default`-методов, откат на весь класс и
  семейство `outer` при правке суперкласса, интерфейсов, аннотаций класса, полей, `<init>` или `<clinit>`) и пишет
  безопасные к пропуску тройки `<internalClassName>\t<methodName>\t<methodDesc>` в
  `build/gauntlet/pit-impact/unchanged-methods.tsv`. Плагин `GauntletPitImpactInterceptorFactory` компилируется с
  `--release 17` и кэшированием в `build/gauntlet/pit-impact/gauntlet-pit-impact-plugin.jar` с
  `META-INF/services/org.pitest.mutationtest.build.MutationInterceptorFactory`, подключается ленивым провайдером в
  `launchClasspath` и активируется через `+GAUNTLET_IMPACT(file[...])` (или `fileB64[...]` при спецсимволах в пути)
  только при непустом TSV; SHA-256 содержимого TSV хешируется в `<pitEnvStamp>`, разделяя историю суженного и полного
  прогонов.
- **Двухступенчатый `fail-fast` в `gauntletFast` (`gauntlet/gauntlet.gradle`, `gauntlet/hooks/{stop_gate,selftest}.py`):**
  зарегистрирована агрегатная задача `gauntletQuick` (11 быстрых безконтейнерных задач без `acceptanceTest` и
  `acceptanceCheck`, добавлена в `notCacheable` и `GATE_TASKS`). При запуске Stop-хука или `--run-logged` для
  `gauntletFast` (если не выставлен `GAUNTLET_FAST_FAILFAST=0` и задачи `gauntletQuick` / `acceptanceTest` не исключены)
  ступень 1 прогоняет `gauntletQuick` без записи штампа и при падении немедленно возвращает ошибку без старта
  Testcontainers; при зелёной ступени 1 ступень 2 запускает полный `gauntletFast` с остатком таймаута, проверкой всех
  13 задач `GATE_TASKS["gauntletFast"]` и записью штампа `--verify-green`.
- **Верифицированный реестр фактов документации (`gauntlet/tools/docs_registry.py`, `gauntlet/install.sh`,
  `.claude/settings.json`, `gauntlet/{subagents,README,REFERENCE}.md`, `gauntlet-method-universal.md`):** добавлен
  read-only скрипт `docs_registry.py` (`0755`, Python 3 stdlib, `allow_abbrev=False`, 0 записей в дерево) с разбором
  таблиц и блоков Markdown (`version_key`, `topic`/`claim`, `source`, `quote`, `verified_date`) против `./gradlew gauntletInfo`
  (включая `gate.java.version` из строки `gate JVM : version=…`) и `./gradlew dependencies` (учитывая разрешение
  конфликтов `->`, отбрасывая `(c)`/`(n)`/`FAILED` и пропуская секции внутренних конфигураций инструментов
  `checkstyle`, `pmd`, `pitest`, `jacocoagent`, `jacocoant`, `spotbugs`, `gauntletCheckstyle`, `gauntletCpd`): `--verify`
  возвращает `0` (все `VALID`) или `1` (`STALE`/`INVALID` с причинами), `--query <substr> --registry ...` возвращает
  только `VALID` с пометкой `skipped N stale entries`, неверные аргументы/нечитаемые файлы — код `2`.
- **Дельта-режим для 2-го раунда ревью (`gauntlet/hooks/{stop_gate,selftest}.py`, `.claude/agents/reviewer.md`,
  `gauntlet/{CLAUDE,subagents,install.sh}`, адаптеры `codex`, `grok`, `gemini`, `kimi`, `qwen`):** в `--diff-digest <base>`
  добавлен `--since <rev>` с проверкой родства коммита на ветке (`merge-base <= rev <= HEAD`, иначе код `2`), неизменными
  `M` и `sha256`, полями `changed_since`/`unchanged_since`/`since` и метками `CHANGED\t` / `UNCHANGED\t` в `--list`
  (включая незакоммиченные правки, удаления и неотслеживаемые файлы). Обновлены парсеры `reviewer_gaps` в `codex_hooks.py`
  и `grok_hooks.py` для компактной записи `(sha256=<16 hex>, since=<rev>: K изменено)` при `M > 15`, пополнены
  `STOCK_SHA256` в `install.sh` для `4.13.0` (`reviewer.md`, `gauntlet.yml`), `selftest.py`: `5233` → `5245` проверок,
  пересобраны 5 адаптеров и бандл (69 файлов).

### Размеры затронутых файлов бандла

| Файл | Было (4.13.0), байт | Стало (4.14.0), байт |
|---|---:|---:|
| `.claude/agents/reviewer.md` | 14861 | 15652 |
| `.claude/settings.json` | 3668 | 3822 |
| `.github/workflows/gauntlet.yml` | 42457 | 42589 |
| `gauntlet/CLAUDE.md` | 23663 | 23865 |
| `gauntlet/README.md` | 167569 | 168286 |
| `gauntlet/REFERENCE.md` | 39589 | 43841 |
| `gauntlet/config/gauntlet.properties` | 10357 | 10591 |
| `gauntlet/gauntlet.gradle` | 23116 | 24186 |
| `gauntlet/gradle/checks.gradle` | 15576 | 15676 |
| `gauntlet/gradle/gherkin-env.gradle` | 18893 | 18921 |
| `gauntlet/gradle/pit-impact.gradle` | — | 15280 |
| `gauntlet/gradle/pit.gradle` | 24733 | 26651 |
| `gauntlet/hooks/selftest.py` | 200330 | 201057 |
| `gauntlet/hooks/stop_gate.py` | 48139 | 53645 |
| `gauntlet/install.sh` | 24840 | 25056 |
| `gauntlet/subagents.md` | 73354 | 75355 |
| `gauntlet/tools/docs_registry.py` | — | 17876 |
| `gauntlet/tools/pit/GauntletPitImpactInterceptorFactory.java` | — | 4625 |
| `gauntlet/tools/pit/PitImpact.java` | — | 63145 |

## Ревизия 4.13.0 — 2026-11-29

Fail-closed локальная инкрементальная история PIT (`build/gauntlet/pit-history/<pitEnvStamp>.bin`), JVM `AOTCache` по
JEP 483 (JDK 24+) для параллельных шардов `gherkinMutantsRun` и детерминированный read-only индекс символов
`gauntlet/tools/symbol_map.py` с проверкой целостности `verify_in_repo_tool` в `report_check.py`.

### Что было до правок (база, ревизия 4.12.0)

- В `gauntlet/gradle/pit.gradle` инкрементальная история PIT была отключена полностью: при правке любого листового
  `*Test.java` расширение области до `basePackage.*` заново мутировало каждый неизменившийся класс пакета.
- Параллельные шарды `gherkinMutantsRun` на JDK 24+ стартовали с холодной загрузкой классов в каждой JVM-копии.
- В карточке 4.1 «Карта кода по срезу» и в `reviewer` не было детерминированного read-only инструмента для карты
  пакетов, объявлений, вызовов и точек входа Java/Kotlin (`@RestController`, `@RabbitListener`, `@KafkaListener`,
  `@JmsListener`, `@Scheduled`, `@Transactional`, `@ConfigurationProperties`).

### Что изменилось

- **Fail-closed локальная инкрементальная история PIT (`gauntlet/gradle/{pit,jvm,tests,checks}.gradle`,
  `gauntlet/gauntlet.gradle`, `.github/workflows/gauntlet.yml`, `gauntlet/config/gauntlet.properties`):** оставлены
  `enableDefaultIncrementalAnalysis = false` и отказ на любую проектную конфигурацию `historyInputLocation` /
  `historyOutputLocation` / `enableDefaultIncrementalAnalysis` до подключения истории набора (проверяется в
  `gradle.taskGraph.whenReady` и в `pitest.doFirst` до финализации свойств). Добавлен ключ `pit.history` (CLI
  `-Pgauntlet.pitHistory=true|false`, по умолчанию `true` локально; отключён в CI с сообщением
  `gauntlet: CI - PIT incremental history is not reused, every mutant runs`, при `scope=all` и при
  `-Pgauntlet.pitHistory=false` с очисткой `build/gauntlet/pit-history/`; в `gauntlet.yml` `parity-run` дополнительно
  передаётся `-Pgauntlet.pitHistory=false`). Отпечаток `<pitEnvStamp>` (32 hex SHA-256) хеширует JVM (`jvmVersionInfo`),
  настройки и аргументы PIT, `test.env`, JAR `testRuntimeClasspath`, `src/main/resources/**`, `src/test/resources/**`,
  `test.inputs` и все разделяемые `.class` в `sourceSets.test.output.classesDirs` (вместе с вложенными `$*`, разбором
  константного пула `CONSTANT_Class`, дескрипторов/аннотаций `L...;`, строковых ссылок `@MethodSource`/`Class.forName` и
  `META-INF/services`), поэтому правка `TestData` или гибридного `SharedHelperTest` с `@Test` сбрасывает историю, а правка
  листового `*Test.java` переиспользует результаты неизменившихся классов `basePackage.*`.
- **JVM `AOTCache` по JEP 483 (JDK 24+) для шардов Gherkin (`gauntlet/gradle/{jvm,gherkin-env,gherkin-tasks}.gradle`,
  `gauntlet/gauntlet.gradle`, `gauntlet/config/gauntlet.properties`):** добавлен ключ `gherkin.aot` (`auto|true|false`, CLI
  `-Pgauntlet.gherkinAot`, по умолчанию `auto` локально; отключён в CI, no-op на JDK 17–23 и при несовместимых флагах
  JEP 483 вроде `--add-opens`, `--add-exports`, `-javaagent:`, `-Xshare:off`, включая `@argfile` и `*_JAVA_OPTIONS`).
  Каталоги `-cp` упаковываются в контентно-адресуемые детерминированные JAR `build/gauntlet/aot/cp/<idx>-<sha256>.jar`
  (отсортированные записи, фиксированная метка времени `0L`, явные записи каталогов для `ClassLoader.getResources`, без
  перезаписи существующих файлов для сохранения `mtime` и размера). При отсутствии `build/gauntlet/aot/<stamp>.aot`
  первый шард в пуле записывает `-XX:AOTMode=record -XX:AOTConfiguration=...`, затем `-XX:AOTMode=create` атомарно
  собирает `<stamp>.aot` (сбой сборки не роняет гейт), а последующие прогоны запускают все шарды с `-XX:AOTMode=auto
  -XX:AOTCache=...`; кэш и `cp/*.jar` подрезаются до последних 2 отпечатков.
- **Read-only индекс символов `gauntlet/tools/symbol_map.py` и интеграция в контур (`gauntlet/tools/{symbol_map,report_check}.py`,
  `.claude/{settings.json,agents/reviewer.md}`, `gauntlet/{install.sh,subagents.md,README.md,REFERENCE.md}`,
  `gauntlet/hooks/selftest.py`, адаптеры `codex`, `gemini`, `grok`, `kimi`, `qwen`):** добавлен 65-й файл манифеста
  (`#!/usr/bin/env python3`, `0755`, Python 3 stdlib, `allow_abbrev=False`, 0 записей в рабочее дерево и `.git/`):
  карта пакетов и исходящих зависимостей, `--symbol`, `--callers`, `--endpoints`, `--module`, `--package`, `--max-items`
  (`1..2000` с `truncated: shown N of TOTAL`), `--json`, маскирование строк и комментариев `.java`/`.kt`, защита от
  внешних симлинков и выхода `--module` за корень (`exit 2`). В `report_check.py --run` механизм повтора обобщён до
  `verify_in_repo_tool` с белым списком флагов `symbol_map.py` и пропуском модифицированного скрипта с кодом `3`; в
  `install.sh` добавлены preflight/`chmod +x` для `symbol_map.py` и хеш `reviewer.md` из `4.12.0` в `STOCK_SHA256`;
  `selftest.py`: `5095` → `5233` проверок; синхронизированы все пять эталонных адаптеров. В `symbol_map.py` также
  закрыты завершение тройных кавычек `"""...""""` на последних трёх кавычках и разбор констант Java `enum` с
  аргументами и анонимными телами до `;`.
- **Закрытие находок состязательного ревью адаптеров, Gradle и `guard.py` (`gauntlet/hooks/{guard,selftest}.py`,
  `gauntlet/gradle/{pit,jvm}.gradle`, адаптеры `grok`, `gemini`, `codex`):** в `guard.py` и `.codex/rules/gauntlet.rules`
  заблокированы удаление удалённых веток через `git push` в любой позиции аргументов (`--delete`, `-d`, связки вроде
  `-ud`, refspec `:<ref>` / `+:ref`, включая позицию после имени remote и `--`), монтирование без `:ro` / `readonly`
  корня репозитория (`.`, `$PWD`, `$(pwd)`), защищённых путей набора и родительских каталогов конфигов (`.github`,
  `~/.gradle`) в `docker run` / `docker create` / `docker compose run` (включая короткие кластеры `-itv`, `-dv`, `-tv`,
  явный белый список длинных опций со значением `DOCKER_RUN_LONG_VAL` без проглатывания флагов монтирования вроде
  `--disable-content-trust -v ...`, противоречивые `:ro,rw` и `--mount` `ro=false`/`readonly=0`), `docker cp` /
  `docker container cp` и `docker build` / `docker buildx build -o`/`--output` в защищённые пути; в `pit.gradle` задача
  `pitest` захватывается в явную переменную `Task pitTask` для провайдера `gauntletTestEnv` и при активной истории набора
  дополнительно сверяется `canonicalPath` `historyOutputLocation` против подмены поздним проектным хуком, а в `jvm.gradle`
  `extractAotCreateFlags` пробрасывает `--enable-preview`; в `grok_hooks.py` в `TOOLS` добавлены прямые имена
  инструментов Claude (`Bash`, `Edit`, `Write`, `MultiEdit`, `NotebookEdit`); в `gemini` `.agents/hooks.json` и
  `.agents/agents/*/hooks.json` поиск `agy_hooks.py` ограничен строгими `"$(git rev-parse --show-toplevel 2>/dev/null)"`,
  `.` и Python-fallback по доверенному `event["workspacePaths"]` из `stdin` без `*/*` (`try/except` вокруг `json.loads`
  с fail-open `{}` для `SessionStart`/`Stop`, нормализация URI `file://` через `urllib.parse.unquote`, обход всех корней
  `workspacePaths` в `PreToolUse` с немедленным возвратом `deny` при запрете любого из них и fail-closed `deny` при
  отсутствии `agy_hooks.py`);
  в `codex` `.codex/config.toml` широкая запись в `~/.gradle` заменена записью только в подкаталоги кэша (`caches`,
  `wrapper`, `daemon`, `native`, `jdks`) и добавлена `read`-защита `.grok`, `.gemini`, `.qwen`, `.kimi-code`, `.mcp.json`,
  `CODEOWNERS`, `.github/CODEOWNERS`; в `codex_hooks.py` проверка интерактивных оболочек/REPL переведена на разбор обёрток
  (`env`, `sudo`, `command`), подоболочек `(bash)`, явного `-i` у `python*`/`node`, редиректов `<&0`/`0<&0`/`</dev/tty`
  и `guard.reads_stdin_program(...)`.

### Размеры затронутых файлов бандла

| Файл | Было (4.12.0), байт | Стало (4.13.0), байт |
|---|---:|---:|
| `.claude/agents/reviewer.md` | 14580 | 14861 |
| `.claude/settings.json` | 3520 | 3668 |
| `.github/workflows/gauntlet.yml` | 42345 | 42457 |
| `gauntlet/README.md` | 166565 | 167569 |
| `gauntlet/REFERENCE.md` | 36290 | 39589 |
| `gauntlet/config/gauntlet.properties` | 9890 | 10357 |
| `gauntlet/gauntlet.gradle` | 21804 | 23116 |
| `gauntlet/gradle/checks.gradle` | 15387 | 15576 |
| `gauntlet/gradle/gherkin-env.gradle` | 19438 | 18893 |
| `gauntlet/gradle/gherkin-tasks.gradle` | 22097 | 23227 |
| `gauntlet/gradle/jvm.gradle` | 11243 | 25878 |
| `gauntlet/gradle/pit.gradle` | 10106 | 24733 |
| `gauntlet/gradle/tests.gradle` | 18743 | 18824 |
| `gauntlet/hooks/guard.py` | 143981 | 157293 |
| `gauntlet/hooks/selftest.py` | 194292 | 200330 |
| `gauntlet/install.sh` | 24688 | 24840 |
| `gauntlet/subagents.md` | 72634 | 73354 |
| `gauntlet/tools/report_check.py` | 96464 | 100518 |
| `gauntlet/tools/symbol_map.py` | — | 44346 |

## Ревизия 4.12.0 — 2026-11-29

Взвешенная LPT-балансировка шардов `gherkinMutantsRun` по истории длительностей фич, защита `host.properties` от перебивания
фоновым `~/.gradle/gradle.properties`, самодостаточность `.claude/agents/reviewer.md`, детерминированный дайджест
`stop_gate.py --diff-digest <base>` на больших диффах, дифф-ориентированный осмотр чисто документационных `*.md > 30 КБ` и
механическая проверка документации контура `gauntlet/tools/prose_check.py`.

### Что было до правок (база, ревизия 4.11.0)

- В `GherkinGenerator` при `effectiveShards > 1` фичи раскладывались по шардам только по числу исполняемых сценариев
  (`plan.mutants() + plan.controls()`): фича с десятком медленных интеграционных сценариев (по несколько секунд каждый) получала
  меньший вес, чем фича с двадцатью быстрыми сценариями по 50 мс, и один тяжёлый шард держал весь `gherkinMutantsRun`.
- Функция `resolvePositiveInt` в `gauntlet/gauntlet.gradle` читала CLI-переопределения (`gauntlet.gherkinShards`,
  `gauntlet.pitThreads`, `gauntlet.gherkinSlowTop`) через `project.findProperty(cliProp)`, который возвращает также свойства из
  глобального `~/.gradle/gradle.properties`: фоновая запись в пользовательском профиле Gradle молча перебивала расчёт
  `host_sizing.py` из `host.properties`.
- Роль `.claude/agents/reviewer.md` не запрещала загружать целиком 71-килобайтный `gauntlet/subagents.md` (хотя все правила
  цитирования, воспроизведения и классификации уже вшиты в карточку роли), на больших PR заставляла вручную выписывать десятки
  путей в строке `Осмотрено: файлы диффа N из M — …` (с риском расхождения на не-ASCII путях без `-c core.quotePath=false`),
  требовала читать от корки до корки крупные чисто документационные `*.md` при точечной правке одного раздела и не имела
  штатного read-only инструмента механической проверки документации контура на следы внеконтурной разработки (правило 15) и
  битые локальные ссылки/якоря.

### Что изменилось

- **Взвешенная LPT-балансировка шардов `gherkinMutantsRun` (`gauntlet/tools/gherkin/{GherkinModel,GherkinIo,GherkinCli,GherkinGenerator,GherkinVerdict}.java`,
  `gauntlet/gradle/{gherkin-tasks,gherkin-env}.gradle`):** `GherkinVerdict` после разбора NDJSON и проверки отсутствия упавших
  контролей, пропущенных сценариев и ошибок порядка потока сохраняет и обновляет слиянием по канонизированному относительно корня
  проекта ключу `featureKey` файл `build/gauntlet/gherkin-feature-timings.tsv` (`featureKey \t totalSeconds \t runCount`; при
  произвольном `--mutants` вне `gherkin-mutation/mutants` без явного `--feature-timings` файл в `cwd` не создаётся), поэтому
  прогоны `scope=changed` не затирают накопленную историю остальных фич, сбой окружения не перетирает историю миллисекундами, а
  очистка `build/gherkin-mutation/mutants` не удаляет таблицу. При `effectiveShards > 1` `GherkinGenerator` раскладывает
  `emitPlans` жадным алгоритмом LPT по оценочной нагрузке в секундах (`double[] shardLoads`, равенства разрешаются
  лексикографически по каноническому пути фичи относительно `--root`, сводка печатает `[weights: …]`): (а) при валидной записи в
  `gherkin-feature-timings.tsv` (`totalSeconds > 0`, `runCount > 0`) — `(totalSeconds / runCount) * (plan.mutants() +
  plan.controls())`; (б) иначе лениво (только если хотя бы одной фиче не хватило TSV-истории) читается
  `build/cucumber-messages/acceptanceTest/jvm-1.ndjson` и берётся медианная длительность сценария фичи в `acceptanceTest` с
  защитой от холодного «прогрева» первого сценария JVM (исключение первого сценария потока у многосценарной фичи и потолок `3 ×`
  медианы остальных сценариев у односценарной) и калибровкой шкалы `history+acceptance` по `median(histRate / accRate)` среди фич с
  обоими источниками × `(plan.mutants() + plan.controls())`; (в) для фич без обоих источников при частичной истории берётся медиана
  известной длительности на сценарий среди остальных фич прогона, а на полном холодном старте или битой строке (fail-open без
  падения генератора) — `1.0 * (plan.mutants() + plan.controls())`. Файл `gherkin-feature-timings.tsv` не входит в
  `computeMutantEnvStamp` (кэш `verified-features/<envStamp>.tsv` не сбрасывается) и не меняет состав или идентификаторы
  `cN`/`m*`/`zN`.
- **Защита `host.properties` от перебивания не-CLI источниками свойств Gradle (`gauntlet/gauntlet.gradle`,
  `gauntlet/gradle/tests.gradle`):** переопределения `gauntlet.gherkinShards`, `gauntlet.pitThreads` и `gauntlet.gherkinSlowTop`
  читаются и валидируются сразу на фазе конфигурации через корневой экземпляр `rootGradle.startParameter.projectProperties` (с
  подъёмом по `gradle.parent`, поэтому явные `-P`-флаги работают и при подключении сборки через `includeBuild`, а пустой
  `-Pgauntlet.gherkinSlowTop=` откатывается к `gherkin.slowTop`): явный флаг командной строки `-P…` (включая CI `gauntlet.yml`)
  сохраняет высший приоритет, а все не-CLI источники (`~/.gradle/gradle.properties`, проектный `gradle.properties`,
  `-Dorg.gradle.project.gauntlet.*` и `ORG_GRADLE_PROJECT_gauntlet.*`) игнорируются и не перебивают `host.properties` или
  `gauntlet.properties`.
- **Самодостаточность `reviewer.md`, дайджест `stop_gate.py --diff-digest` и граница дифф-осмотра крупных файлов
  (`.claude/agents/reviewer.md`, `.claude/settings.json`, `gauntlet/hooks/stop_gate.py`, `gauntlet/CLAUDE.md`,
  `gauntlet/subagents.md`, `gauntlet/REFERENCE.md`, адаптеры `codex`, `gemini`, `grok`, `kimi`, `qwen`):** в `reviewer.md` явно
  закреплено не загружать целиком `gauntlet/subagents.md`. В `stop_gate.py` добавлен read-only режим `--diff-digest <base>` (и
  `--list`), собирающий через `git --no-optional-locks -c core.fsmonitor=false -c core.quotePath=false diff -z --name-only
  --no-renames --ignore-submodules=none $(git merge-base <base> HEAD)` и `ls-files -z --others --exclude-standard` на временной
  копии `GIT_INDEX_FILE` (без записи в `.git/index`, с откатом к чтению без копии индекса при закрытом на запись временном каталоге
  и без зависимости от `git add`, `diff.renames` и `diff.ignoreSubmodules`) отсортированный список уникальных UTF-8 путей без
  восьмеричного экранирования и печатающий `M=<число> sha256=<16 hex>`. При `M <= 15` сохраняется явный перечень различных путей в
  `Осмотрено: файлы диффа N из M — …` (включая корневые файлы без расширения); при `M > 15` и полном осмотре `N == M` разрешена
  компактная форма `Осмотрено: файлы диффа M из M (sha256=<16 hex> по stop_gate.py --diff-digest <base>)`, которую основной агент
  сверяет вызовом той же команды; при `N < M` (`APPROVED` запрещён) обязательно непустое перечисление непрочитанных путей (проверки
  `reviewer_gaps` в `codex_hooks.py` и `grok_hooks.py` обновлены). Зафиксирована граница чтения: исходный код, тесты, скрипты сборки,
  конфигурации, схемы API, миграции БД, `Dockerfile`, `.feature`, правила агентов, все файлы из `acceptance.inputs` и `test.inputs`,
  новые текстовые файлы и `*.md <= 30 КБ` всегда читаются целиком; три узких исключения засчитываются в `Осмотрено` без чтения
  мегабайтов в контекст — чисто документационные `*.md > 30 КБ` (`rg -n '^#'`, `diff -U15` и затронутые перекрёстные разделы),
  двоичные файлы (`diff --stat`/`--numstat`, размер, SHA-256 и координаты) и сгенерированные lock/verification-файлы `> 30 КБ`
  (`diff -U5` и сверка координат/хешей).
- **Read-only инструмент проверки документации контура `gauntlet/tools/prose_check.py` (`gauntlet/tools/prose_check.py`,
  `gauntlet/hooks/selftest.py`, `gauntlet/tools/report_check.py`, `gauntlet/install.sh`,
  `gauntlet/config/gauntlet.properties`):** добавлен скрипт Python 3 stdlib (64-й файл манифеста бандла, `allow_abbrev=False`,
  `utf-8-sig`, вызовы `git` с `--no-optional-locks`, `-c core.fsmonitor=false`, `--relative`, `--diff-filter=ACMRT` и временной
  копией индекса без модификации `.git`), проверяющий переданные файлы или в режиме `--base` (с проверкой `realpath` внутри
  репозитория и нефатальной обработкой симлинков наружу) следы правила 15 и `readme.maxChars` на затронутых документах и локальные
  ссылки/якоря по `.md` контура (для нетронутых веткой документов — только на цели, затронутые диффом ветки, и с пропуском
  отсутствующих артефактов под `git check-ignore`, исключая `gauntlet/`, `.claude/`, `.github/`, каталоги агентных инструментов,
  корневые/модульные `build/` и `.gradle/`, корневые правила агентов и `[<module>/]src/acceptanceTest/**`): (а) следы внеконтурной
  разработки по правилу 15 (включая вставки в бэктиках, регистр, падежные окончания и точку в конце предложения вроде `origin/main.`,
  без ложных срабатываний на `commit`/`merge`, `origin/destination`, `origin/main.lock`, `fix/workaround`, пути с расширением файла
  `` `release/notes.md` ``, кодовые идентификаторы ``Поле `checker` ``, `Checker Framework`, `permission checker`, `владельца счёта`,
  `владельца процесса`, `сессии шага авторизации`, `шаг плана миграции` и ссылки на сторонние библиотеки на GitHub); (б) целостность
  локальных относительных ссылок (включая многострочные ссылки в абзаце, вложенные изображения `[![alt](img)](target)`, построчное
  маскирование таблиц, `(#)` и `(path#)`) против реальных файлов и ATX (`#`), Setext (`===`/`---`) и HTML-заголовков с защитой от
  коллизий суффиксов (`Errors`, `Errors-1`, `Errors` → `#errors-2`) и пропуском fenced и 4-пробельных кодовых блоков; (в)
  опциональный потолок `<module>/README.md` при явно заданном `readme.maxChars`. В `reviewer.md` и `REFERENCE.md` предписан вызов
  через `$(git rev-parse --show-toplevel)` (работающий в обычной оболочке агента; `selftest.py`: `5035` → `5095` проверок без дублей
  поверх `TWINS`); `report_check.py --run` исполняет доверенную копию `prose_check.py` рядом с самим `report_check.py` с передачей
  `--repo <real_root>`, белым списком аргументов (`--base <ref>`, `--json`, `--`, относительные пути) и сверкой SHA-256 с базовой
  ревизией `<merge-base(baseRef, HEAD)>:gauntlet/tools/prose_check.py` при запуске внутри самой рабочей копии (на чужих ветках/PR
  предписан запуск из базовой копии с `--repo`); в `install.sh` добавлены preflight и `chmod +x` для `prose_check.py` и SHA-256
  ролей релиза `4.11.0` в `STOCK_SHA256`.

### Размеры изменившихся файлов манифеста бандла (байты, 4.11.0 → 4.12.0)

| Путь в бандле | 4.11.0 | 4.12.0 |
|---|---|---|
| `.claude/agents/reviewer.md` | 11497 | 14580 |
| `.claude/settings.json` | 3210 | 3520 |
| `gauntlet/CLAUDE.md` | 23554 | 23663 |
| `gauntlet/README.md` | 166211 | 166565 |
| `gauntlet/REFERENCE.md` | 33552 | 36290 |
| `gauntlet/config/gauntlet.properties` | 9621 | 9890 |
| `gauntlet/gauntlet.gradle` | 21155 | 21804 |
| `gauntlet/gradle/gherkin-env.gradle` | 19677 | 19438 |
| `gauntlet/gradle/gherkin-tasks.gradle` | 21837 | 22097 |
| `gauntlet/gradle/tests.gradle` | 18948 | 18743 |
| `gauntlet/hooks/selftest.py` | 192655 | 194292 |
| `gauntlet/hooks/stop_gate.py` | 43160 | 48139 |
| `gauntlet/install.sh` | 24324 | 24688 |
| `gauntlet/subagents.md` | 70673 | 72634 |
| `gauntlet/tools/gherkin/GherkinCli.java` | 4828 | 5003 |
| `gauntlet/tools/gherkin/GherkinGenerator.java` | 22655 | 27477 |
| `gauntlet/tools/gherkin/GherkinIo.java` | 9211 | 22278 |
| `gauntlet/tools/gherkin/GherkinModel.java` | 6122 | 6258 |
| `gauntlet/tools/gherkin/GherkinVerdict.java` | 27282 | 27900 |
| `gauntlet/tools/prose_check.py` | — | 46438 |
| `gauntlet/tools/report_check.py` | 89332 | 96464 |

## Ревизия 4.11.0 — 2026-11-29

Сокращение расхода токенов без ослабления гейтов, хуков и приёмки сабагентов: отдельный справочник источников
`gauntlet/SOURCES.md` с точечным поиском по технологии, штатный `SubagentStop` `report_check.py --hook` для `checker`,
гигиена выходов ролей и логов гейтов, порог вердикта ревью для `minor`-находок, обновление эксплуатационных таблиц в PR
шага и ограничение роста артефактов серии (`gauntlet-plan-<module>.md`, `<module>/CLAUDE.md`, `docs/design/`).

### Что было до правок (база, ревизия 4.10.0)

- Каждая сверка по правилу 12 в основном агенте, ролях и карточках сабагентов тянула `gauntlet/REFERENCE.md` целиком
  (`46 836` байт), половину которого занимала таблица ссылок на документацию всех технологий стека. Роль `checker.md`
  дополнительно требовала перед стартом прочитать `gauntlet/subagents.md` (`69 753` байта), хотя формат отчёта уже вшит в
  `checker.md`, а текст конкретной карточки координатор передаёт в задании, и при каждом запуске писала отчёт дважды — в
  `/tmp/<card>.md` и в финальное сообщение (ещё 3–6 КБ выходных токенов на карточку). Хук `report_check.py --hook` был
  реализован и покрыт тестами, но не включён в `.claude/settings.json` и `gauntlet/install.sh`.
- По данным 6 живых репозиториев (`rvl-online` и 5 прогонов вендоров) к 15–17-му шагу серии неконтролируемо росли три файла,
  перечитываемых на каждом шаге: `gauntlet-plan-<module>.md` достигал `158–236` КБ из-за хранения полных карточек
  пред-проверки, черновиков Jira и ревью всех закрытых шагов в рабочем файле; `<module>/CLAUDE.md` вырастал с `4,6` до `35,6` КБ
  из-за поклассового пересказа пакетов (и превышал лимит встраиваемых правил `24 000` байт); монолитный `docs/design.md` достигал
  `104` КБ. Шаблон стартового промпта сессии (приложение D) дублировал `11,9` КБ правил из `gauntlet/CLAUDE.md`, а сам
  `gauntlet-method-universal.md` нёс `57` КБ встроенной истории ревизий (и ещё `121,6` КБ истории в шапке `gauntlet-kit-bundle.md`),
  дублировавшей `CHANGELOG.md`.
- Внутри шага токены терялись на четырёх повторах: `specifier` вставлял полный текст уже записанных на диск `.feature` в
  `Final message`; сырой вывод Gradle/PIT/Cucumber попадал в контекст при запуске без перенаправления в `/tmp/*.log`;
  `reviewer` возвращал `CHANGES REQUESTED` даже при единственной косметической находке `minor`, запуская полный второй раунд
  правок, прогона `gauntletFast` и повторного чтения всего диффа ревьюером, а также перегонял `gauntletFast` поверх уже
  свежего зелёного лога; актуализация эксплуатационных таблиц `<module>/README.md` после мержа шага требовала отдельной
  пост-сессии и отдельного PR координатора (4 таких PR в `rvl-online`).

### Что изменилось

- **Каталог источников `gauntlet/SOURCES.md` и гигиена логов (`gauntlet/SOURCES.md`, `gauntlet/REFERENCE.md`, `gauntlet/CLAUDE.md`,
  `gauntlet/INSTALL.md`, `gauntlet/README.md`):** таблица версионированных ссылок на официальную документацию и правила проверки
  источников по версии вынесены из `REFERENCE.md` (`46 836` → `33 552` байта) в `gauntlet/SOURCES.md` (`16 978` байт; 63-й файл
  манифеста). Агенты и роли ищут нужные строки через `rg`/`grep` по имени технологии без чтения всей таблицы. В `gauntlet/CLAUDE.md`
  (`23 554` байта `< 24 000` байт) зафиксированы перенаправление вывода каждого гейта в отдельный лог
  (`stop_gate.py --run-logged gauntletFast --log /tmp/gauntlet-fast.log`, `/tmp/mutation-gate.log`, `/tmp/gauntlet-full.log`) с
  чтением только сводных строк, обновление таблиц `<module>/README.md` (`docs/operations.md`) на шаге 5 в том же PR и короткий
  ответ в чат на шаге 8 (полный отчёт — в описании PR, в чат — ссылка на PR, 3–5 строк сводки гейтов и блок «Нужно решение
  человека»).
- **Штатный хук `report_check.py --hook`, штамп гейта и роли (`.claude/settings.json`, `gauntlet/install.sh`,
  `gauntlet/hooks/stop_gate.py`, `gauntlet/tools/report_check.py`, `gauntlet/subagents.md`,
  `.claude/agents/{checker,specifier,hardener,reviewer}.md`):** в `.claude/settings.json` подключён
  `python3 "$CLAUDE_PROJECT_DIR/gauntlet/tools/report_check.py" --hook` (`timeout: 60`) на `PreToolUse` для
  `^SubagentHandback$` (проверка до доставки для `agent_type == "checker"`) и на `SubagentStop` для `^checker$` с единым ключом
  счётчика `(session_id, agent_id)` (не больше двух возвратов суммарно на одного сабагента); при наличии доставленного в текущем
  ходе `SubagentHandback` (`tool_result` без `is_error: true` и без нового пользовательского хода) проверяется именно он
  независимо от заголовков закрывающей реплики, а при отклонённой передаче или в следующем ходе проверяется финальный ответ. В
  `install.sh` управляемый хук распознаётся и в shell-форме, и в exec-форме (`command` + массив `args`) по точному аргументу
  `--hook` (не задевая пользовательские вызовы `--run` и составные команды), при обновлении на месте и схлопывании дублей
  снимаются `args`, `async: true` и `once: true` с сохранением явного `onFailure: "block"`, группы с разными целевыми `matcher`
  разделяются по своим фильтрам при любом порядке команд, а таймаут `60` с не масштабируется по числу модулей; `report_check.py`
  проверяется в preflight и поддерживает `GAUNTLET_STOP_HOOK=off`; в `STOCK_SHA256` добавлены хеши `specifier.md` и
  `reviewer.md` релиза `4.10.0`. `checker.md` не читает `gauntlet/subagents.md` до старта и при активном хуке выдаёт отчёт один
  раз в финальном сообщении без дубля в `/tmp/<card>.md`. `specifier.md` не вставляет в `Final message` полный текст записанных
  `.feature`; `hardener.md` перенаправляет вывод в `/tmp/mutation-gate.log` и `/tmp/gherkin-mutation.log`; в `stop_gate.py`
  добавлены `--run-logged` и read-only `--verify-green gauntletFast` со штампом контентного отпечатка дерева модуля (код выхода
  `0`, `BUILD SUCCESSFUL` без `FAILED`, SHA-256 лога и совпавший до/после прогона отпечаток дерева модуля, работающий при
  `module=core` с отдельной сборкой `core/`, сохраняющийся при `git commit` для внешнего ревью и отвергающий `git restore`,
  красные прогоны и чужие `worktree`); `reviewer.md` проверяет затронутые эксплуатационные таблицы модуля, опирается на
  `stop_gate.py --verify-green gauntletFast` и ставит `CHANGES REQUESTED` только при `blocker`, `major` или «правило»
  (поведение против спецификации, безопасность/ПДн, транзакции/идемпотентность и отсутствие источника версии — не ниже `major`;
  `minor`-дефекты читаемости/имён/таблиц доки при полном осмотре `N из N` получают `VERDICT: APPROVED` и закрываются до коммита,
  push и шага 8 либо выносятся в «Нужно решение человека»).
- **Ограничение роста артефактов серии и объёма дистрибутива (`gauntlet-method-universal.md`, `gauntlet-kit-bundle.md`):**
  разделы 1.1 (п. 6, 10, новый п. 31 с сохранением нумерации п. 27), 3, 4, 4а, 5, 6, 7 и 8 обновлены под точечное чтение при
  `start`/`scan`/`coordinate`/`contract`, двухуровневый план серии (`gauntlet-plan-<module>.md ≤ 40 КБ` для живой шапки, индекса
  шагов по одной строке и текущего шага + `gauntlet-archive-<module>.md` для карточек закрытых шагов), потолок
  `<module>/CLAUDE.md ≤ 24 000` байт без списков классов пакета, разбиение `docs/design.md > 40 КБ` на `docs/design/<тема>.md` и
  компактный шаблон параметров сессии в приложении D (`11,9` → `1,9` КБ). Из шапок `gauntlet-method-universal.md`
  (`304 335` → `250 015` байт) и `gauntlet-kit-bundle.md` (`1 735 742` → `1 638 066` байт) убрана дублирующая `CHANGELOG.md`
  история прошлых ревизий.
- **Все 5 справочных адаптеров вендоров (`docs/drafts/round23/adapters/{codex,gemini,grok,kimi,qwen}/`):** в `codex_hooks.py` и
  `.codex/hooks.json` синхронизированы фильтры `SubagentStart`/`SubagentStop` (`checker`, `review[-_]repro`, `precheck[-_]*`),
  карточки `files/.codex/agents/*.toml` синхронизированы с `card-common.txt` и `c42.txt` (`gauntlet/SOURCES.md`), а `report`
  принимает канонические первичные строки доказательств раздела 3 (`- файл:`, `- команда:`, `- источник:` с непустым значением
  на той же строке, исключая пустые поля и голое `- опровергло бы:`); во всех пяти адаптерах (`codex`, `gemini`, `grok`, `kimi`,
  `qwen`) шаблоны, промпты координаторов и файлы инструкций сессий (`AGENTS.md`, `GEMINI.md`, `QWEN.md`, `00-gauntlet-grok.md`,
  `gauntlet-task.md`) синхронизированы с новым разделом `## Параметры сессии` приложения D (включая явное чтение
  `<модуль>/CLAUDE.md` и вызов локального `reviewer` только при выборе маршрута «свои»), и все пять опубликованных документов
  (`codex.md`, `gemini.md`, `grok.md`, `kimi.md`, `qwen.md`) пересобраны из своих шаблонов.

### Размеры изменившихся файлов манифеста бандла (байты, 4.10.0 → 4.11.0)

| Путь в бандле | 4.10.0 | 4.11.0 |
|---|---|---|
| `.claude/agents/checker.md` | 7738 | 8250 |
| `.claude/agents/hardener.md` | 5627 | 5912 |
| `.claude/agents/reviewer.md` | 9904 | 11497 |
| `.claude/agents/specifier.md` | 6305 | 6484 |
| `.claude/settings.json` | 2543 | 3210 |
| `gauntlet/CLAUDE.md` | 23196 | 23554 |
| `gauntlet/INSTALL.md` | 26127 | 26533 |
| `gauntlet/README.md` | 165722 | 166211 |
| `gauntlet/REFERENCE.md` | 46836 | 33552 |
| `gauntlet/SOURCES.md` | — | 16978 |
| `gauntlet/hooks/stop_gate.py` | 34692 | 43160 |
| `gauntlet/install.sh` | 22609 | 24324 |
| `gauntlet/subagents.md` | 69753 | 70673 |
| `gauntlet/tools/report_check.py` | 83799 | 89332 |

## Ревизия 4.10.0 — 2026-11-28

Автодиагностика ресурсов среды (`gauntlet/hooks/host_sizing.py`) и согласование локального параллелизма (`gherkin.shards` и
`pit.threads` / `-Pgauntlet.pitThreads`) строго вне git, инженерный стандарт русского языка без «нейрослопа» и канцелярита в
правиле 15, исправление `agy_card_check.py` по итогам живой приёмки на `agy 1.5.19`.

### Что было до правок (база, ревизия 4.9.0)

- В контейнерных и облачных средах `os.cpu_count()` и `/proc/meminfo` часто показывают ресурсы физического узла (например,
  64 ядра и 256 ГБ RAM) при жёстком лимите контейнера `2 vCPU / 4 GiB` в `cgroup`, а на macOS/Windows контейнеры
  Testcontainers упираются в память отдельной Docker-VM (Lima, Colima, Docker Desktop), а не хоста. Штатного диагностического
  инструмента для расчёта безопасного локального параллелизма не было.
- Для `gherkin.shards` существовало переопределение `-Pgauntlet.gherkinShards`, но `pit.threads` читался только из проектного
  `gauntlet/config/gauntlet.properties` (`4` по умолчанию), а `computeMutantEnvStamp` включал все `-P`-свойства запуска,
  из-за чего передача нерелевантных Gherkin-мутациям флагов (`-Pgauntlet.pitThreads`, `-Pgauntlet.lockWaitSeconds`,
  `-Pgauntlet.gherkinSlowTop`) меняла `<envStamp>` пофайлового кэша `verified-features/<envStamp>.tsv`. В `guard.py` при
  инициализации репозитория с `--separate-git-dir` проверка `git worktree list` срабатывала раньше `--git-common-dir` и не
  относила внешний каталог Git к `.git/`.
- Правило 15 требовало «простого русского языка» только для комментариев и Javadoc в коде и конфигах: для `README.md`,
  `design.md`, редактируемых ТЗ, описаний PR, задач Jira, сводок координатора и ответов ревьюеру не было прямого запрета на
  маркетинговые штампы («нейрослоп»), канцелярит и механическую нарезку прозы в списки с жирными заголовками.
- В справочном адаптере Google Antigravity (`docs/drafts/round23/adapters/gemini/.../agy_card_check.py`) при живом запуске
  `agy 1.5.19 --output-format stream-json --json-schema` обход дерева JSON-событий заходил внутрь эхо-объекта `json_schema`,
  принимал его словарь `properties` за отчёт и падал с `AttributeError: 'str' object has no attribute 'get'`, а склеенные
  переносом строки JSON-ответы в `result.response` не разбирались `json.loads`.

### Что изменилось

- **Автодиагностика среды и локальный параллелизм вне git (`gauntlet/hooks/host_sizing.py`, `gauntlet/gauntlet.gradle`,
  `gauntlet/gradle/{checks,pit,gherkin-env,gherkin-tasks}.gradle`, `gauntlet/hooks/{session_start.sh,stop_gate.py,guard.py,selftest.py}`):**
  добавлен read-only скрипт `host_sizing.py` (Python 3 stdlib), который читает `cgroup v2` (`cpu.max`, `memory.max`,
  `memory.current` с обходом иерархии предков от листа до корня), `cgroup v1` (`cfs_quota_us`/`cfs_period_us`,
  `memory.limit_in_bytes`), `os.sched_getaffinity(0)`, память ОС (`/proc/meminfo`, `sysctl`, `GlobalMemoryStatusEx`) и
  `docker info` (`NCPU`, `MemTotal`, `CgroupDriver`, `OperatingSystem`), различая единый пул памяти Linux и отдельную
  Docker-VM на macOS/Windows и учитывая резерв памяти под ОС/GUI и `gherkin.maxHeapSize` (`2g` по умолчанию). Поддержаны
  человекочитаемый вывод, `--json`, `--emit-properties [--profile safe|conservative]`, `--status-field` (поле `sizing:` в
  строке статуса `session_start.sh`) и `--check-ceiling` (`gauntlet: WARNING: …` в `gherkinMutants` и `pitest` при ручном
  превышении потолка памяти). В `gauntlet.gradle` и `pit.gradle` добавлено fail-closed переопределение
  `-Pgauntlet.pitThreads=N` (`[1-9]\d*`); из `computeMutantEnvStamp` исключены `gauntlet.pitThreads`,
  `gauntlet.lockWaitSeconds` и `gauntlet.gherkinSlowTop`, чтобы смена потоков PIT не сбрасывала кэш
  `verified-features/<envStamp>.tsv`; в `gherkin-env.gradle` `quietTestLogging` переведён на `EnumSet.noneOf(TestLogEvent)`
  для совместимости с Gradle 8.8. Локальный профиль хранится вне git в `${XDG_CONFIG_HOME:-~/.config}/gauntlet/host.properties`
  и `<git-common-dir>/gauntlet-hook/host.properties` (общий для всех `git worktree`, игнорируется при `CI=true` /
  `GITHUB_ACTIONS=true`, виден в `gauntletInfo` и `stop_gate.effective_host_settings`). В `guard.py` закрыта запись агентом в
  `~/.config/gauntlet`, `$XDG_CONFIG_HOME/gauntlet`, `~/.gradle/{gradle.properties,init.gradle,init.gradle.kts,init.d}`,
  `$GRADLE_USER_HOME/{gradle.properties,init.gradle,init.gradle.kts,init.d}` и внешний `--git-common-dir` при сохранении
  записи в `~/.gradle/caches` (`selftest.py`: 4956 → 5035 проверок). Регламент опроса не тормозит одиночные сессии на шаге 1:
  при незаданном профиле сохраняется `gherkin.shards=1`, а при `safe.gherkinShards > 1` вне CI вопрос выносится пунктом в шаг 3.
- **Инженерный стандарт русского языка (`gauntlet/CLAUDE.md`, `gauntlet/REFERENCE.md`, `.claude/agents/{specifier,reviewer}.md`,
  `gauntlet/INSTALL.md`, `gauntlet/README.md`, `gauntlet/install.sh`, `gauntlet-method-universal.md`):** правило 15
  распространено на все русскоязычные тексты агента, ролей и координатора (`README.md`, `design.md`, редактируемые ТЗ, PR,
  Jira, сводки, ответы ревьюеру и комментарии): запрещены маркетинговые штампы и «нейрослоп», вводная вода и пустые резюме,
  канцелярит, тяжёлый страдательный залог и механическое превращение абзацев в списки с жирным заголовком; в `REFERENCE.md`
  (раздел 3) добавлен эталонный пример «Плохо / Хорошо» и оговорки совместимости (дословное переиспользование существующих
  формулировок шагов Gherkin в `specifier` и неизменность проверяемых заголовков отчётов сабагентов). Ядро `gauntlet/CLAUDE.md`
  сохранено в пределах бюджета (`23 196` байт `< 24 000` байт); в `install.sh` добавлены штатные SHA-256 релиза `4.9.0`.
- **Исправление `agy_card_check.py` и документации адаптера Antigravity (`docs/drafts/round23/adapters/gemini/`):** в `walk()`
  пропускается ключ `"json_schema"`, строковый `result.response` со склеенными JSON-объектами разбирается циклом
  `json.JSONDecoder().raw_decode` с фиксацией ошибки на обрезанном хвосте, а типы полей (`card: str`, `checked: list`,
  `not_checked: list`) проверяются на финальной карточке без отката к черновику; в `gemini.template.md` и `gemini.md`
  обновлены пометки по проверке хуков `PreToolUse` и `stream-json` на `agy 1.5.19`.

### Размеры изменившихся файлов манифеста бандла (байты, 4.9.0 → 4.10.0)

| Путь в бандле | 4.9.0 | 4.10.0 |
|---|---|---|
| `.claude/agents/reviewer.md` | 9189 | 9904 |
| `.claude/agents/specifier.md` | 5777 | 6305 |
| `gauntlet/CLAUDE.md` | 21848 | 23196 |
| `gauntlet/INSTALL.md` | 24524 | 26127 |
| `gauntlet/README.md` | 165148 | 165722 |
| `gauntlet/REFERENCE.md` | 39202 | 46836 |
| `gauntlet/gauntlet.gradle` | 16454 | 21155 |
| `gauntlet/gradle/checks.gradle` | 15007 | 15387 |
| `gauntlet/gradle/gherkin-env.gradle` | 19692 | 19677 |
| `gauntlet/gradle/gherkin-tasks.gradle` | 21551 | 21837 |
| `gauntlet/gradle/pit.gradle` | 9956 | 10106 |
| `gauntlet/hooks/guard.py` | 141909 | 143981 |
| `gauntlet/hooks/host_sizing.py` | — | 48709 |
| `gauntlet/hooks/selftest.py` | 191585 | 192655 |
| `gauntlet/hooks/session_start.sh` | 4767 | 4965 |
| `gauntlet/hooks/stop_gate.py` | 33998 | 34692 |
| `gauntlet/install.sh` | 22249 | 22609 |

## Ревизия 4.9.0 — 2026-11-28

Модульное разбиение кода и скриптов набора без изменения поведения (`GherkinMutator.java` → точка входа + 15 модулей
`gauntlet/tools/gherkin/*.java` с сохранением JEP 330 source-launch; `gauntlet.gradle` → точка входа + 9 скриптов
`gauntlet/gradle/*.gradle`), разделение `gauntlet/CLAUDE.md` на ядро до 24 КБ и подключаемый справочник
`gauntlet/REFERENCE.md`, закрепление трёхуровневой модели проверок с критерием сходимости ускорителей (14 ночей подряд) и
правило выката в прод / закрытый контур только после зелёного полного прогона CI (`-Pgauntlet.scope=all`).

### Что было до правок (база, ревизия 4.8.0)

- Монолитный `gauntlet/tools/GherkinMutator.java` вырос до 260 584 байт (5 076 строк), а `gauntlet/gauntlet.gradle` — до
  133 018 байт (2 480 строк), что затрудняло навигацию, изолированное чтение и точечное ревью правок набора.
- `gauntlet/CLAUDE.md` весил 81 129 байт, тогда как агентные среды с жёстким лимитом встраиваемых правил (например, Google
  Antigravity — 24 000 байт) обрезают правило по границе буфера: «Жёсткие правила» 1–15 и раздел «Когда застрял» оказывались
  за пределом обрезки при прямом встраивании.
- На PR для скорости выполняется частичная проверка (`scope=changed`), а полный прогон (`scope=all`) шёл только по ночному
  расписанию (`schedule`): не было явного выпускного правила «в прод и в закрытый контур — только коммит с зелёным полным
  прогоном», а ручной `workflow_dispatch` в `.github/workflows/gauntlet.yml` по умолчанию запускал частичную область вместо
  полной предрелизной проверки.
- В документации метода и набора не были явно разведены три архитектурных слоя проверок (выпускные вердикты / fail-closed
  ускорители / ранние сигналы best-effort) и измеримый критерий остановки бесконечных правок в слое ускорителей и эвристик.

### Что изменилось

- **Модульное разбиение `GherkinMutator` без изменения поведения (`gauntlet/tools/GherkinMutator.java`,
  `gauntlet/tools/gherkin/*.java`):** монолит разделён на компактную точку входа `GherkinMutator.java` (18 773 байта) и 15
  связных модулей пакета `gauntlet.tools.gherkin` (от 4,8 до 54,6 КБ: `GherkinModel`, `GherkinIo`, `GherkinParser`,
  `GherkinValues`, `GherkinGenerator`, `GherkinJson`, `GherkinStreams`, `GherkinSlowest`, `GherkinShardRunner`,
  `GherkinGlue`, `GherkinVerdict`, `GherkinCensus`, `GherkinBytecode`, `GherkinGlueImpact`, `GherkinCli`). По `CodeSource`
  точки входа различаются запуск из предкомпилированного `-cp` (включая вызов из стороннего source-launch скрипта
  `java -cp <classes> Driver.java`, где сразу загружается предкомпилированный `GherkinCli`) и прямой JEP 330 запуск
  `java GherkinMutator.java` (на JDK 17/21/25, включая символьную ссылку через `toRealPath()`), при котором соседние файлы
  `gherkin/*.java` компилируются в памяти через `ToolProvider.getSystemJavaCompiler()` (`-Xprefer:source`, child-first
  `ClassLoader`) с приоритетом текущих исходников перед любыми устаревшими `.class` в classpath. Все исходники
  `gauntlet/tools/**` компилируются под `--release 17` и `--release 21` с `-Xlint:all -Werror`.
- **Модульное разбиение `gauntlet.gradle` без изменения поведения (`gauntlet/gauntlet.gradle`,
  `gauntlet/gradle/*.gradle`):** монолитный скрипт разбит на точку входа `gauntlet/gauntlet.gradle` (16 454 байта) и 9
  тематических скриптов `gauntlet/gradle/{scope,jvm,checks,tests,metrics,pit,gherkin-env,gherkin-tasks,lock}.gradle` (от 4,0 до
  21,8 КБ). `compiledGauntletTools` рекурсивно собирает `gauntlet/tools/**/*.java`; `computeMutantEnvStamp` хеширует
  `tools/GherkinMutator.java`, `tools/gherkin`, `gauntlet.gradle` и `gradle`; общие замыкания передаются через временную карту
  `project.ext.__gauntlet`, очищаемую по завершении подключения скрипта, с полным сохранением графа задач и совместимости с
  configuration cache.
- **Ядро `gauntlet/CLAUDE.md` до 24 КБ и справочник `gauntlet/REFERENCE.md` (`gauntlet/CLAUDE.md`, `gauntlet/REFERENCE.md`,
  `.claude/agents/*.md`, `gauntlet/subagents.md`):** `gauntlet/CLAUDE.md` сжат до 21 848 байт (`< 24 000` байт) с сохранением
  всех обязательных разделов, шаблона отчёта, правил владельца (включая требование апрува задачи Jira владельцем до открытия
  сессии шага) и всех 15 жёстких правил; подробности самонастройки окружения и Docker, внутреннего устройства гейтов, контура
  компании, маршрутизации вопросов, внешнего ревьюера, диагностики ловушек и полная версионированная таблица источников
  документации вынесены в `gauntlet/REFERENCE.md` (39 202 байта).
- **Трёхуровневая модель проверок, check run `gauntlet (scope=all)` и изолированная ночная парная сверка `gauntlet parity`
  (`.github/workflows/gauntlet.yml`, `gauntlet/hooks/stop_gate.py`, `gauntlet/install.sh`, `gauntlet/README.md`,
  `gauntlet-method-universal.md`, `docs/decisions.md`):** зафиксированы три слоя проверок (1 — нешардированные выпускные
  вердикты `scope=all` с `gherkinShards=1`, `testCensus`, `gauntlet kit unchanged`, `--verify-ran`; 2 — fail-closed ускорители
  `scope=changed`, `GlueImpact`, шарды и локальный кэш с критерием сходимости 14 ночей подряд без расхождений; 3 — ранние
  сигналы `guard.py`, `stop_gate.py` и текстовых правил `IntegrityCheck`, страхуемые первым слоем) и принципиальные границы
  набора. В прод и в закрытый контур выкатывается только коммит основной ветки с завершённым отдельным check run
  `gauntlet (scope=all)` (`status == "completed"`, `conclusion == "success"`) на этом SHA: его создаёт через Checks API задание
  `release verdict` только при полном нешардированном прогоне `-Pgauntlet.scope=all -Pgauntlet.gherkinShards=1` по `schedule`
  или `workflow_dispatch` со `scope=all` (при частичных прогонах `pull_request` и `workflow_dispatch` со `scope=changed` не
  создаётся даже `skipped`-проверка с выпускным именем); `gauntletInfo` в CI получает эффективные флаги `baseRef`, `scope` и
  `gherkinShards`. Для 14-дневной сверки ускорителей выделено независимое параллельное матричное задание `parity-run` (со своим
  360-минутным бюджетом и отдельными чистыми `git worktree` на шардированный `scope=all` и `scope=changed` относительно
  `HEAD^1`, без перемещения эталонного `build/`) и агрегатор `gauntlet parity`, использующий `stop_gate.py --classify-run` для
  отделения сбоев инфраструктуры (`infra_error`) от вердиктов выполненных гейтов (`pass`/`fail`) и фиксирующий фактическое
  число исполненных шардов (`actual_shards`) и состоявшиеся сравнения (`comparisons_exercised`, `counts_for_14_nights`) в
  артефакте `gauntlet-parity-summary` (30 дней). В `install.sh` добавлен штатный SHA-256 `gauntlet.yml` релиза `4.8.0`; в
  `.github/workflows/kit-tests.yml` добавлено зеркало Maven Central в GCS.

### Размеры изменившихся файлов манифеста бандла (байты, 4.8.0 → 4.9.0)

| Путь в бандле | 4.8.0 | 4.9.0 |
|---|---|---|
| `.claude/agents/checker.md` | 7705 | 7738 |
| `.claude/agents/hardener.md` | 5577 | 5627 |
| `.claude/agents/reviewer.md` | 9146 | 9189 |
| `.claude/agents/specifier.md` | 5738 | 5777 |
| `.github/workflows/gauntlet.yml` | 15521 | 42345 |
| `gauntlet/CLAUDE.md` | 81129 | 21848 |
| `gauntlet/README.md` | 159719 | 165148 |
| `gauntlet/REFERENCE.md` | — | 39202 |
| `gauntlet/gauntlet.gradle` | 133018 | 16454 |
| `gauntlet/gradle/checks.gradle` | — | 15007 |
| `gauntlet/gradle/gherkin-env.gradle` | — | 19692 |
| `gauntlet/gradle/gherkin-tasks.gradle` | — | 21551 |
| `gauntlet/gradle/jvm.gradle` | — | 11243 |
| `gauntlet/gradle/lock.gradle` | — | 4028 |
| `gauntlet/gradle/metrics.gradle` | — | 4638 |
| `gauntlet/gradle/pit.gradle` | — | 9956 |
| `gauntlet/gradle/scope.gradle` | — | 21772 |
| `gauntlet/gradle/tests.gradle` | — | 18948 |
| `gauntlet/hooks/stop_gate.py` | 31621 | 33998 |
| `gauntlet/install.sh` | 22173 | 22249 |
| `gauntlet/subagents.md` | 69716 | 69753 |
| `gauntlet/tools/GherkinMutator.java` | 260584 | 18773 |
| `gauntlet/tools/gherkin/GherkinBytecode.java` | — | 54609 |
| `gauntlet/tools/gherkin/GherkinCensus.java` | — | 10800 |
| `gauntlet/tools/gherkin/GherkinCli.java` | — | 4828 |
| `gauntlet/tools/gherkin/GherkinGenerator.java` | — | 22655 |
| `gauntlet/tools/gherkin/GherkinGlue.java` | — | 16210 |
| `gauntlet/tools/gherkin/GherkinGlueImpact.java` | — | 22802 |
| `gauntlet/tools/gherkin/GherkinIo.java` | — | 9211 |
| `gauntlet/tools/gherkin/GherkinJson.java` | — | 7205 |
| `gauntlet/tools/gherkin/GherkinModel.java` | — | 6122 |
| `gauntlet/tools/gherkin/GherkinParser.java` | — | 11764 |
| `gauntlet/tools/gherkin/GherkinShardRunner.java` | — | 14360 |
| `gauntlet/tools/gherkin/GherkinSlowest.java` | — | 12109 |
| `gauntlet/tools/gherkin/GherkinStreams.java` | — | 33660 |
| `gauntlet/tools/gherkin/GherkinValues.java` | — | 8514 |
| `gauntlet/tools/gherkin/GherkinVerdict.java` | — | 27282 |

## Ревизия 4.8.0 — 2026-11-28

Шардирование `gherkinMutantsRun` по целым `.feature`-файлам в независимых параллельных JVM без ослабления проверок порядка и
контролей, однократная кэшируемая компиляция Java-инструментов набора и потоковый построчный разбор NDJSON без загрузки
потока целиком в память, встроенный отчёт о самых медленных сценариях/мутантах и шагах с точным обратным маппингом строк
исходного `.feature`, подавление ожидаемых стектрейсов падений мутантов на всех уровнях `LogLevel`, правило `F3` в
`integrity-allowlist.txt`, закрытие базовых пробелов эквивалентности ускоренного прогона (`GlueImpact`, инвалидация кэша
мутантов, PIT при правке unit-тестов в `scope=changed`, реальные `sourceSets` в `integrityCheck`, обновления `install.sh`) и
параллельная матрица модулей в `.github/workflows/gauntlet.yml` со сводным обязательным статус-чеком `gauntlet`.

### Что было до правок (база, ревизия 4.7.2)

- При правке общего класса шагов или трансформеров `gherkinMutantsRun` запускал все сгенерированные сценарии последовательно
  в одной JVM (`maxParallelForks = 1`), недогружая 4-vCPU раннер GitHub Actions (45–160 минут на крупном модуле).
- Все восемь вызовов single-file Java-инструментов набора компилировали исходники заново при каждом запуске задачи, а
  `GherkinMutator` читал `messages/*.ndjson` целиком в память через `Files.readAllLines`.
- В `TEST-*.xml` фиксируется только общее время сценария: медленный шаг, умножаемый на сотни мутантов, не был виден в выводе
  `acceptanceCheck` и `gherkinMutation`, а проектный `testLogging` или запуск с `--info`/`--debug` печатал в лог тысячи
  ожидаемых стектрейсов убитых мутантов.
- Непараметризуемые операционные пробы и smoke-сценарии не имели отдельного правила в `integrity-allowlist.txt` для
  `GHERKIN VACUOUS`.
- В `scope=changed` и ускоренном режиме оставались пять базовых пробелов: `GlueImpact` терял полиморфные вызовы через
  интерфейсы JDK/библиотек с дженериками (bridge-методы); `computeMutantEnvStamp` не учитывал `gradle/`, `buildSrc/`,
  `acceptance.inputs`, `-P`/`-D`, `systemProperties`, `jvmArgs` и переменные окружения; ослабление или удаление unit-теста без
  правки `src/main` пропускало PIT (`no production classes changed`); `integrityCheck` смотрел только фиксированные
  `src/{main,test,acceptanceTest}`; `install.sh` не делал preflight исходников до записи и при обновлении оставлял
  неизменённые управляемые роли и workflow старыми (`*.gauntlet.new`).
- `.github/workflows/gauntlet.yml` исполнял все охраняемые модули последовательно в одном job и гонял незатронутый второй
  модуль даже на PR, меняющем только один каталог сервиса.

### Что изменилось

- **Топ самых медленных сценариев, мутантов и шагов и точный маппинг строк (`gauntlet/tools/GherkinMutator.java`,
  `gauntlet/gauntlet.gradle`, `gauntlet/config/gauntlet.properties`):** добавлен параметр `--slow-top N` (`gherkin.slowTop`,
  по умолчанию `10`, `0` — выкл.). `acceptanceCheck` (`no-skipped`) и `gherkinMutation` (`verdict`) потоково читают
  `testStepResult.duration` и `pickle.steps` из потока сообщений Cucumber (Cucumber 7 и 8), переводят строки сгенерированных
  шагов обратно в точные номера строк исходного `.feature` через `sourceLineMap` по исходному `.feature` и печатают топ самых
  медленных сценариев/мутантов и шагов; `xmlClean` итерирует по кодовым точкам Unicode (`U+10000..U+10FFFF` сохраняются).
- **Тихий лог `gherkinMutantsRun` на всех уровнях `LogLevel` (`gauntlet/gauntlet.gradle`):** `silenceMutantTestLogging`
  применяет `quietTestLogging` к `task.testLogging` и всем уровням `org.gradle.api.logging.LogLevel.values()` (`--info`,
  `--debug` и т. д.), подавляя ожидаемые стектрейсы убитых мутантов при сохранении полного вывода падений на `acceptanceTest`.
- **Пошардовый параллелизм `gherkinMutantsRun` по целым фичам (`gauntlet/tools/GherkinMutator.java`,
  `gauntlet/gauntlet.gradle`, `gauntlet/config/gauntlet.properties`):** `GherkinMutator generate --shards K` раскладывает
  целые исходные `.feature` со всеми их `cN`, мутантами и `zN` по каталогам `mutants/s1..sK` жадным алгоритмом LPT и пишет
  `mutants/shards.txt`. Подкласс `GherkinMutantsTest` запускает шарды параллельно в отдельных дочерних JVM с чистым
  `task.environment` (`pb.environment().clear()`), сохраняя `Test.defaultCharacterEncoding` задачи, через `GherkinMutator
  run-shard` (`LauncherFactory.openSession()`), а при активном `org.gradle.test-retry` (`maxRetries > 0`) или неконсольном
  `cucumber.plugin` (включая пользовательские классы без `:path`), а также без скомпилированного `GherkinMutator` (рядом с JVM
  задачи нет `javac`: шард из исходника читал бы его в `defaultCharacterEncoding` задачи) автоматически откатывается к `1`
  шарду. В `verdict`
  `readShardPlan` безусловно проверяет изоляцию, полноту и пошардовый лимит потоков против `shards.txt` вместе с `overlaps` и
  `bracket`. По умолчанию `gherkin.shards=1` локально и на 2-vCPU раннерах; в CI `-Pgauntlet.gherkinShards=2` включается
  автоматически при `nproc >= 4`, если проект не задал `gherkin.shards` явно.
- **Однократная компиляция Java-инструментов и потоковый разбор NDJSON (`gauntlet/gauntlet.gradle`,
  `gauntlet/tools/GherkinMutator.java`):** `compiledGauntletTools` один раз компилирует все шесть `gauntlet/tools/*.java` в
  `${gradleUserHomeDir}/caches/gauntlet-tools/<stamp>` (с резервом в `build/gauntlet/tool-classes` и откатом к source-launch
  при отсутствии `javac`), устраняя повторную компиляцию на каждом вызове задачи; `readStream` и `readAcceptanceStream`
  читают NDJSON построчно через `BufferedReader` в компактные записи `PickleDef`/`StartedRun`.
- **Правило `F3` в `integrity-allowlist.txt` (`gauntlet/tools/GherkinMutator.java`, `gauntlet/tools/IntegrityCheck.java`,
  `gauntlet/gauntlet.gradle`, `gauntlet/config/integrity-allowlist.txt`):** запись `<path-glob> F3` или `<path-glob>:<line> F3`
  позволяет человеку точечно освободить непараметризуемый сценарий от `GHERKIN VACUOUS`.
- **Закрытие базовых пробелов эквивалентности (`gauntlet/tools/GherkinMutator.java`, `gauntlet/tools/IntegrityCheck.java`,
  `gauntlet/gauntlet.gradle`, `gauntlet/hooks/stop_gate.py`, `gauntlet/install.sh`):** `GlueImpact` связывает вызовы внешних
  платформенных и библиотечных интерфейсов с их реализациями в glue через синтетические bridge-методы и сохраняет виртуальную
  диспетчеризацию проектных переопределений методов `java.lang.Object` (`equals`, `hashCode`, `toString`), а изменённый,
  добавленный или удалённый метод существующего класса glue, который может переопределять метод типа вне glue (методы
  `Object`, интерфейсы и суперклассы JDK и библиотек — их зовёт код вне glue: `Objects.hashCode`, `HashMap`, колбэк
  библиотеки), мутирует все фичи; правка
  `acceptance.inputs` в `scope=changed` включает все фичи модуля, `acceptance.env` объявлен хешируемым входом `acceptanceTest`,
  `test.inputs` объявлены входами `pitest`, а `computeMutantEnvStamp` хеширует эффективные параметры `JavaForkOptions`
  (`enableAssertions`, `debug`, `defaultCharacterEncoding`, `minHeapSize`, `maxHeapSize`, `bootstrapClasspath`) и содержимое
  `@argfile` относительно `workingDir` (при нечитаемом входе выполняется свежий прогон без кэша); при правке или удалении
  файлов `src/test` или `test.inputs` в `scope=changed` PIT мутирует весь `${basePackage}.*`; `stop_gate.py` читает пути из Git через `-z` NUL-разделители; `integrityCheck`
  получает реальные `sourceSets` сборки; `install.sh` проверяет комплектность всех четырёх ролей (`checker.md` включён), отсекает
  симлинки, ведёт `.claude/.gauntlet-manifest.json` и распознаёт штатные SHA-256 предыдущих релизов (включая `4.7.2`) для
  обновления неизменённых файлов на месте.
- **Матричный прогон модулей и сводный статус-чек в CI (`.github/workflows/gauntlet.yml`, `gauntlet/CLAUDE.md`,
  `gauntlet/README.md`):** workflow разделён на `plan` (все охраняемые сборки на любом событии) → `build`
  (`strategy.matrix`, `fail-fast: false`, автовыбор `gherkinShards=2` при `nproc >= 4`, зеркало Maven Central в GCS,
  `stop_gate.py --verify-ran gauntlet`) → агрегатор `gauntlet` (`if: always()`), сохраняющий имя обязательного статус-чека для
  branch protection.
- **Контракт fail-closed для сужений, ночной прогон и локальный кэш (решения владельца 2026-11-28; `gauntlet/gauntlet.gradle`,
  `gauntlet/tools/GherkinMutator.java`, `.github/workflows/gauntlet.yml`, `gauntlet/README.md`, `docs/decisions.md`,
  `gauntlet-method-universal.md`):** сужение области проверки допустимо, только когда анализ доказал, что остальное не
  задето; где не уверен — полная область. Поэтому убраны сужение целей PIT по константному пулу, фильтр матрицы CI по путям
  диффа (сборку задевает чужая через `includeBuild`, зависимость проекта, объявленный вход) и узкий `GlueImpact` для
  переопределений внешних методов. Ночной `schedule` (`cron: '17 1 * * *'`) гоняет все сборки с `-Pgauntlet.scope=all`, а
  группа `concurrency` включает `github.event_name`, чтобы ночной прогон и PR не отменяли друг друга. Кэш верифицированных
  мутантов (`verified.sha256`, `verified-features/`) — локальный ускоритель: при `CI=true` или `GITHUB_ACTIONS=true` он не
  читается и не пишется. Правило 10 метода: с третьего раунда внешнего ревью принимаются только находки в коде последней
  правки; воспроизводимое на базе уходит в issue.

### Размеры изменившихся файлов манифеста бандла (байты, 4.7.2 → 4.8.0)

| Путь в бандле | 4.7.2 | 4.8.0 |
|---|---|---|
| `.github/workflows/gauntlet.yml` | 10322 | 15521 |
| `gauntlet/CLAUDE.md` | 79188 | 81129 |
| `gauntlet/README.md` | 157671 | 159719 |
| `gauntlet/config/gauntlet.properties` | 8765 | 9621 |
| `gauntlet/config/integrity-allowlist.txt` | 872 | 1141 |
| `gauntlet/gauntlet.gradle` | 102903 | 133018 |
| `gauntlet/hooks/selftest.py` | 182551 | 191585 |
| `gauntlet/hooks/stop_gate.py` | 29668 | 31621 |
| `gauntlet/install.sh` | 17035 | 22173 |
| `gauntlet/tools/GherkinMutator.java` | 201724 | 260584 |
| `gauntlet/tools/IntegrityCheck.java` | 77690 | 80065 |

## Ревизия 4.7.2 — 2026-11-26

Пофайловый кэш верифицированных `.feature`-файлов в `gherkinMutation` без ослабления проверок, зеркало Maven Central в
Google Cloud Storage для холодных раннеров GitHub Actions, явная диагностика перезапуска тестового воркера на нескольких
потоках `*.ndjson` и закрепление операционных практик по итогам живых прогонов шагов серии в пяти агентных средах.

### Что было до правок (база, ревизия 4.7.1)

- Отпечаток `build/gherkin-mutation/verified.sha256` был монолитным на весь модуль и записывался только при `exit 0`.
  Если в области из 18 `.feature` 17 файлов проходили полностью (`0 survived`, `0 error`, `100 %` контролей), а в одной
  фиче выживал единственный мутант, после правки этой одной `.feature` без изменения байткода и ресурсов повторный прогон
  заново генерировал и запускал мутантов по всем 18 фичам (~1,5 ч вместо ~1 мин).
- На холодных раннерах GitHub Actions прямые обращения Gradle к `repo.maven.apache.org` периодически падали на первых
  секундах сборки с `HTTP 429 Too Many Requests`.
- При падении или перезапуске JVM воркера посреди `gherkinMutantsRun` (например, `OutOfMemoryError`) появление нескольких
  файлов `jvm-*.ndjson` сопровождалось только построчными ошибками `did not run in the same test JVM` без верхней сводной
  строки о перезапуске воркера и проверке `gherkin.maxHeapSize`.
- В облачных сессиях длинный финальный прогон `./gradlew gauntlet --continue` без предварительного `git push` после
  шагов 5 и 7 грозил потерей локальных коммитов реализации при истечении времени жизни контейнера.

### Что изменилось

- **Пофайловый кэш верифицированных фич (`gauntlet/tools/GherkinMutator.java`, `gauntlet/gauntlet.gradle`):** добавлен
  параметр `--verified-cache` (`build/gherkin-mutation/verified-features/<envStamp>.tsv`, где `envStamp` — SHA-256 по
  `GherkinMutator.java`, всем элементам `acceptanceTest.runtimeClasspath` кроме `.feature`, `gauntlet/config/`, скриптам
  сборки, версии/куче JVM и флагам окружения). При чистом порядке прогона (`order.isEmpty()`) `verdict` записывает в кэш
  каждую фичу текущего прогона, у которой `0` выживших мутантов, `0` ошибок и `100 %` зелёных контролей, даже если другая
  фича упала. На следующем запуске при том же `envStamp` уже подтверждённые фичи с неизменным SHA-256 пропускаются (при
  частичном совпадении мутируются только оставшиеся, при полном пишется `all-cached.tsv` и `gherkinMutantsRun` штатно
  пропускается; `--rerun-tasks` очищает кэш). Замыкание фильтрации классов в `jacocoTestReport` вынесено в класс
  `ExcludeJacocoGlobs implements Action<ConfigurableFileTree>` для чистоты configuration cache.
- **Явный диагноз перезапуска воркера (`gauntlet/tools/GherkinMutator.java`):** в `runOrder` при наличии ошибок порядка
  на нескольких потоках `*.ndjson` первой строкой добавляется `worker JVM restarted or split scenarios across N Cucumber
  message streams (...) - check OutOfMemoryError / gherkin.maxHeapSize in gauntlet.properties, forkEvery, or
  maxParallelForks` (штатный полный повтор всех сценариев и контролей в отдельном JVM по-прежнему проходит).
- **Зеркало Maven Central в CI (`.github/workflows/gauntlet.yml`):** шаг `Configure Maven Central GCS mirror` создаёт
  `${GRADLE_USER_HOME:-$HOME/.gradle}/init.d/gauntlet-maven-central-mirror.init.gradle`, переписывающий URL репозиториев
  `repo.maven.apache.org/maven2` и `repo1.maven.org/maven2` на `https://maven-central.storage-download.googleapis.com/maven2/`
  без затрагивания Gradle Plugin Portal и корпоративных реестров.
- **Практики процесса и среды (`gauntlet/CLAUDE.md`, `gauntlet/INSTALL.md`, `gauntlet/README.md`, `gauntlet/subagents.md`):**
  промежуточный `git push origin HEAD` после зелёного `gauntletFast` на шаге 5 и после `APPROVED` на шаге 7 до старта
  финального `gauntlet`; паттерн пустого тела `record {}` со статическими фабриками в companion-классе против `RUN_ERROR`
  PIT на Java 21; автонастройка macOS + Lima rootless Docker (`DOCKER_HOST`, `TESTCONTAINERS_DOCKER_SOCKET_OVERRIDE`);
  условные `@Before`/`@After` приёмочного стенда и дренирование очередей `basicGet` вместо `queue.purge`; формулировка
  шапки отчёта сабагента `модель задана средой (не интроспектируется), уровень задан средой` для IDE без интроспекции.

### Размеры изменившихся файлов манифеста бандла (байты, 4.7.1 → 4.7.2)

| Путь в бандле | 4.7.1 | 4.7.2 |
|---|---|---|
| `.github/workflows/gauntlet.yml` | 8518 | 10322 |
| `gauntlet/CLAUDE.md` | 77309 | 79188 |
| `gauntlet/INSTALL.md` | 23435 | 24524 |
| `gauntlet/README.md` | 157129 | 157671 |
| `gauntlet/gauntlet.gradle` | 100995 | 102903 |
| `gauntlet/subagents.md` | 69444 | 69716 |
| `gauntlet/tools/GherkinMutator.java` | 193699 | 201724 |

## Ревизия 4.7.1 — 2026-11-26

Точечное исправление разбора шагов-хуков (`HookTestStep`) в `GherkinMutator.GlueImpact.testCaseImpacted`, обнаруженное на
живом прогоне эталонного сервиса (`521` сценарий, `47` фич, Cucumber-JVM 8.0.1).

### Что было до правок (база, ревизия 4.7)

- В `io.cucumber.core.runner.TestCase.createTestStep` (Cucumber 7.23 и 8.0) каждый сценарный хук (`@Before`, `@After`,
  `@BeforeStep`, `@AfterStep`) записывается в NDJSON как `{"hookId": "<uuid>", "id": "<uuid>", "stepDefinitionIds": [],
  "stepMatchArgumentsLists": []}`. В `GherkinMutator.GlueImpact.testCaseImpacted` при неизменённом хуке условие
  `if (ts.get("hookId") instanceof String hookId && changedHookIds.contains(hookId))` не завершало итерацию `continue`,
  после чего исполнение попадало в проверку не-хукового шага `if (sdIds.size() != 1) return true;` (`0 != 1`) и включало в
  область мутаций каждую фичу, у сценариев которой есть хотя бы один `@Before` или `@After` (`47 of 47` вместо `1 of 47`).

### Что изменилось

- **`gauntlet/tools/GherkinMutator.java` (`GlueImpact.testCaseImpacted`):** для любого элемента `testCase.testSteps` с
  непустым `hookId` проверяется, известен ли хук потоку (`knownHookIds`) и изменился ли его байткод (`changedHookIds`);
  если хук известен и не менялся, выполняется `continue` к следующему шагу сценария без провала в проверку
  `stepDefinitionIds`. Для не-хуковых шагов (`PickleStepTestStep`) консервативное требование `stepDefinitionIds.size() == 1`
  сохранено полностью.
- **Регрессионные тесты (`tests/test_gherkin_mutator.py`, `tests/test_gradle_e2e.py`):** в `GlueImpactScope` все шаги-хуки
  теперь записываются с `"stepDefinitionIds": [], "stepMatchArgumentsLists": []` (как в байткоде `TestCase.createTestStep`),
  добавлена проверка точечного включения фичи при изменении тегированного `@Before("@b")`, а сквозной E2E-тест на реальном
  Gradle + Cucumber дополнен неизменёнными `@Before` и `@After` хуками на базовой ветке.

### Размеры изменившихся файлов манифеста бандла (байты, 4.7 → 4.7.1)

| Путь в бандле | 4.7 | 4.7.1 |
|---|---|---|
| `gauntlet/tools/GherkinMutator.java` | 193578 | 193699 |

## Ревизия 4.7 — 2026-11-25

Точное сужение области `gherkinMutation` по транзитивному байткоду методов и полей приёмочного glue против потока
сообщений Cucumber (`acceptanceTest`), пропуск повторного прогона `gherkinMutantsRun` внутри `./gradlew gauntlet` при
побайтно неизменных входах после зелёного `gherkinMutation`, сохранение configuration cache на обычных задачах проекта и
точечные доработки облачной среды по итогам полного прогона первого шага в пяти вендорских средах. Ни один порог и ни
одно правило вердикта гейтов не ослаблены: любая глобальная или недоказуемая правка glue консервативно возвращает полный
прогон по всем `.feature`.

### Что было до правок (база, ревизия 4.6)

- В `gauntlet.gradle` любое касание или добавление хотя бы одного файла в `src/acceptanceTest/` включало ветку
  `if (changedGlue) { /* every feature is mutated */ }`. Поскольку почти каждая задача, меняющая поведение сервиса,
  добавляет новый step-класс или дописывает шаг в общий `*Steps.java`, `gherkinMutation` на модуле из ~48 фич вместо
  1–3 затронутых фич (~130–350 сценариев, 4–8 минут) мутировал все 48 фич (~4 800 сценариев, 2 ч 44 мин в один JVM),
  выжигая лимиты таймаутов сабагентов (2 ч у Kimi Code) и квоты токенов сессий. При этом сужение на уровне целых классов
  недостаточно: общие классы вроде `TaskPublishingSteps` и `ServiceLogSteps` одновременно несут неизменённые `@Before` и
  `@DataTableType`, вызываемые в 40–46 фичах.
- В маршруте задачи `hardener` обязан довести до зелёного `./gradlew gherkinMutation`, после чего `reviewer` работает
  только на чтение, а финальный шаг запускает `./gradlew gauntlet` — из-за `outputs.upToDateWhen { false }` на
  `gherkinMutantsRun` тот же многотысячный прогон мутантов выполнялся второй раз подряд на побайтно тех же входах.
- В `tasks.configureEach` блокировка `.gradle/gauntlet-build.lock` вешалась замыканием скрипта
  `task.doFirst { buildLock.get().hold(path) }`, захватывающим объект `Script` (`Project`), из-за чего в модулях с
  `org.gradle.configuration-cache=true` падали обычные задачи вне списка `notCompatibleWithConfigurationCache`
  (например, `./gradlew dependencies`).
- В облачной среде с Docker Engine 29+ и `CgroupDriver=none` команда `docker top <id> -eo pid` падала с
  `unable to get all container pids` из-за отсутствия `/sys/fs/cgroup/<id>`, поэтому `docker_pause_shim.py` не находил
  PID контейнера; в `rabbitmq:4.1.2-alpine` после ~4 000 вызовов `queue.purge` на одной классической очереди возникал
  внутренний сбой `rabbit_classic_queue_index_v2:new_segment_file/3` `{error,enametoolong}`; в `AGENTS.md` / `GEMINI.md`
  формулировка про пустой `printenv GAUNTLET_GUARD` смешивала «защита не выключена конфигурацией» и «хуки реально
  сработали».

### Что изменилось

- **Точное сужение области `gherkinMutation` по методам и полям байткода (`gauntlet/tools/GherkinMutator.java`
  `--glue-impact`, `gauntlet/gauntlet.gradle`, `gauntlet/README.md`):** если все изменённые файлы glue — существующие
  `.java` в `sourceSets.acceptanceTest.java`, `gherkinMutants` извлекает базовое дерево `acceptanceTest` из `merge-base`
  (`git archive --format=zip`), компилирует его `javac` приёмки и передаёт `base` и `head` каталоги классов вместе с
  потоком `build/cucumber-messages/acceptanceTest` в `GherkinMutator generate --glue-impact`. Внутренний анализатор
  `GlueImpact` разбирает пул констант, `BootstrapMethods`, символические аннотации и все 202 опкода JVM, нарезает
  прямолинейный `<clinit>` по полям `putstatic`, нормализует сквозную нумерацию `lambda$…$N` и ослабление `private` →
  package-private у непереопределённых helper-методов, учитывает наследование и полиморфные переопределения и сопоставляет
  изменённые `stepDefinition`, `hook` и `parameterType` с `testCase.testSteps` каждого сценария приёмки. Полный прогон
  по всем фичам сохраняется при удалении файла glue, правке не-Java ресурсов приёмки, несобираемости базового glue против
  нового `src/main`, а также при любом изменении `@CucumberContextConfiguration` / `@Configuration` / `@TestConfiguration`
  / `@SpringBootTest` / `@Aspect`, методов `@Bean` / `@RabbitListener` / `@EventListener` / `@PostConstruct` /
  `@BeforeAll` / `@AfterAll` / `@DocStringType` / `@Default*Transformer`, удалении или перенацеливании хука /
  `@ParameterType` / шага или изменении существующего `@DataTableType`.
- **Отпечаток верифицированного прогона `verified.sha256` и сохранение configuration cache (`gauntlet/gauntlet.gradle`):**
  после зелёного `gherkinMutation` (`exit 0`) записывается `build/gherkin-mutation/verified.sha256` (SHA-256 по всем
  сгенерированным файлам `mutants/`, `acceptanceTest.runtimeClasspath`, `gauntlet/config/**`, скриптам сборки, JVM гейта,
  `-P`-свойствам и `_JAVA_OPTIONS` / `JAVA_TOOL_OPTIONS` / `JDK_JAVA_OPTIONS`). Если к моменту финального
  `./gradlew gauntlet` ни один байт входов не изменился и результаты/поток лежат на диске, `gherkinMutantsRun`
  пропускается штатным `skippedByTheKit(task, 'inputs unchanged since green gherkinMutation')`, тогда как `gherkinMutants`
  и `gherkinMutation` (`verdict`) исполняются полностью; любой красный прогон или изменение входа сбрасывает отпечаток.
  Захват блокировки `GauntletBuildLock` переведён на статический класс `HoldGauntletBuildLock implements Action<Task>` без
  ссылки на `Script`.
- **Доработки `docker_pause_shim.py`, `session_start.sh`, `gauntlet/CLAUDE.md` и справочных адаптеров:** в
  `docker_pause_shim.py` добавлен трёхуровневый поиск и заморозка процессов контейнера (`docker top` → `docker inspect
  --format '{{.State.Pid}}'` с обходом потомков в `/proc` → `docker kill --signal=SIGSTOP|SIGCONT`), в
  `session_start.sh` — проверка живого ответа `docker --host unix://$shim_sock info` и переподъём при мёртвом сокете; в
  `gauntlet/CLAUDE.md` задокументирован сбой `rabbitmq:4.1.2-alpine` `{error,enametoolong}` на многотысячных
  `queue.purge`; в `docs/drafts/round23/adapters/` уточнена диагностика `GAUNTLET_GUARD` без `SessionStart`, переименование
  `current.ndjson -> jvm-1.ndjson` и обход `gh pr create` `Forbidden` через GitHub-коннектор в Codex Cloud.

### Размеры изменившихся файлов манифеста бандла (байты, 4.6 → 4.7)

| Путь в бандле | 4.6 | 4.7 |
|---|---|---|
| `gauntlet/CLAUDE.md` | 76860 | 77309 |
| `gauntlet/README.md` | 155803 | 157129 |
| `gauntlet/gauntlet.gradle` | 92297 | 100995 |
| `gauntlet/hooks/docker_pause_shim.py` | 4328 | 6023 |
| `gauntlet/hooks/session_start.sh` | 4643 | 4767 |
| `gauntlet/tools/GherkinMutator.java` | 123280 | 193578 |

## Ревизия 4.6 — 2026-11-25

Непрерывное выполнение шагов 4–8 после утверждения спецификации (без «сна» после коммита `spec:`), обязательная
самонастройка Docker и JDK в начале сессии (включая `CgroupDriver=none`), исправление трёх системных блокеров первого
большого прогона `gherkinMutation` (`GherkinMutator.java`, куча воркера `gherkinMutantsRun`, таймаут CI) и точечные
правки справочных адаптеров пяти вендоров по итогам живого прогона одной задачи на пяти моделях. `guard.py` не менялся;
гейты не ослаблялись, `stop_gate.py` только ужесточён. Правки — в инструкции, в бандле и в
`docs/drafts/round23/adapters/`.

### Что было до правок (база, ревизия 4.5)

- Получив ответ владельца с утверждением спецификации на шаге 3 («1) да 2) да …»), сессии Codex и Grok выполнили шаг 4
  (коммит `spec: …` и push) и завершили ход, ожидая отдельной команды «продолжай». В тексте процесса шаг 4 и шаг 5 не
  содержали прямого запрета завершать ход между ними, а `stop_gate.py` на строке `if all(any(… for f in features) for p
  in changed): return 0` пропускал ход без Gradle даже тогда, когда `.feature`-файлы уже были закоммичены
  (`specs_pending_approval` пуст), — и точно так же `last-stop` при `not pending` сверял только `code_tree` без
  каталога фич.
- В части облачных и локальных сред вендоров демон `dockerd` не был поднят или пакет `docker.io` отсутствовал,
  `JAVA_HOME` не указывал на установленную JDK, `ORG_GRADLE_PROJECT_publicRepositories=true` не был выставлен, а на
  2-vCPU облачной VM контейнер `rabbitmq:4.1.2-alpine` падал при старте с `OS monotonic time stepped backwards!
  Aborted` из-за микросекундного рассинхрона TSC ядер; `session_start.sh` поднимал `dockerd` только от `uid 0` при
  `CLAUDE_CODE_REMOTE=true`, а в DinD-контейнере с `CgroupDriver=none` вызов `docker pause` падал с `500 freezer not
  supported`.
- На первом полном прогоне `gherkinMutation` крупного модуля (около пяти тысяч последовательных сценариев в одном
  JVM) проявились три системных блокера набора:
  1. `GherkinMutator.failureOutcome()` определял шаг падения исключительно по кадру `at ✽.<шаг>(file:line)` в JUnit XML
     `TEST-*.xml`. На шагах с `Awaitility.untilAsserted(...)` лямбда проверки выполняется в рабочем потоке
     `awaitility-thread` (Cucumber 8.0.1 `StackManipulation` не дописывает кадр `✽.`, когда на стеке `AssertionError`
     нет метода шага), а если Cucumber всё же дописал `✽.` на внешний `ConditionTimeoutException`, Gradle 8.14.3
     (`DefaultThrowableToTestFailureMapper`) при записи `TEST-*.xml` разворачивает цепочку `getCause()` до вложенного
     `AssertionError` и отбрасывает внешнюю обёртку — в обоих случаях мутант, честным образом убитый проверкой шага,
     ошибочно классифицировался как `MUTANT ERROR … failed outside a step`.
  2. Задача `gherkinMutantsRun` (`forkEvery = 0`) работала с дефолтной кучей тестового воркера Gradle (`512m`) и к
     четырёхтысячному сценарию уходила в 15-секундные паузы GC и `OutOfMemoryError: Java heap space`.
  3. В `.github/workflows/gauntlet.yml` стоял `timeout-minutes: 90`, недостаточный для многотысячного последовательного
     прогона Gherkin-мутаций в CI.
- В справочных адаптерах `docs/drafts/round23/adapters/`: у пишущих ролей Antigravity (`specifier`, `hardener`) во
  frontmatter не был задан `tools`, из-за чего в облачной среде сабагент получал только `view_file`; в Codex Cloud при
  недоступности кастомных `agent_type` в `spawn_agent` агент останавливался с вопросом координатору; в `QWEN.md` при
  отсутствии строки статуса хуков (например, в IDE Qoder Desktop) предписывалось остановить работу до починки хуков.

### Что изменилось

- **`gauntlet/hooks/stop_gate.py`:** ранний пропуск без прогона Gradle оставлен только для незакоммиченного черновика
  спецификации (`if pending and all(…)`), а кэш `last-stop` при `not pending` проверяет полный отпечаток `fingerprint`
  (включающий `tree` вместе с фичами). Черновик по-прежнему не ждёт Gradle; как только спецификация закоммичена
  коммитом `spec:`, Stop-хук гоняет полный `gauntletFast` вместе с `acceptanceTest` и `acceptanceCheck` и удерживает
  сессию на красном (`exit 2` в пределах попыток). При наличии активного сокета `/tmp/docker-pause-shim.sock` и
  незаданном `DOCKER_HOST` прогон Gradle автоматически получает `DOCKER_HOST=unix:///tmp/docker-pause-shim.sock`.
- **Процесс (шаг 4) и шаблон промпта (приложение D):** явно закреплено, что ответ человека с утверждением спецификации
  на шаге 3 — команда выполнить весь оставшийся маршрут шагов 4–8 вплоть до открытого PR в том же ходе без повторной
  остановки после коммита `spec:`.
- **Обязательная самонастройка окружения, Docker и `CgroupDriver=none` (`gauntlet/CLAUDE.md`, шаг 1 инструкции,
  приложения C и D, `session_start.sh`, `gauntlet/hooks/docker_pause_shim.py`):** перед первой сборкой и тестами агент
  сам проверяет `docker info`, версии JDK (`project.java.version`, `gate.java.version`) и публичный режим репозиториев;
  при наличии прав пакета / `sudo -n` сам устанавливает `docker.io` / `openjdk`, поднимает
  `dockerd --host=unix:///var/run/docker.sock` (в `session_start.sh` — и от непривилегированного UID через `sudo -n` с
  правом группы `660` на сокет, а также по `GAUNTLET_DOCKER=force`), выставляет `JAVA_HOME`, `GAUNTLET_GATE_JAVA_HOME`
  и `ORG_GRADLE_PROJECT_publicRepositories=true`. Для контейнерных сред DinD без cgroup freezer (`CgroupDriver=none`,
  где `docker pause` падает с `500 freezer not supported`) в набор добавлен чистый Python-прокси
  `gauntlet/hooks/docker_pause_shim.py` (`SIGSTOP`/`SIGCONT` по PID контейнера с корректным `Connection: close` на
  обычных HTTP/1.1 запросах и `write_eof()` на `Upgrade: tcp`), который `session_start.sh` стартует автоматически при
  `CgroupDriver=none`, а агент при ручном запуске подключает через `./gradlew --stop` и
  `DOCKER_HOST=unix:///tmp/docker-pause-shim.sock`. При падении `rabbitmq:*-alpine` с `OS monotonic time stepped
  backwards!` на 2-vCPU VM собирается локальный двухстрочный образ с `ENV ERL_AFLAGS="+c false"` без правки
  репозитория. Обращаться к человеку допустимо только при физическом отсутствии прав в среде.
- **`gauntlet/tools/GherkinMutator.java`:** при отсутствии кадра `✽.` и `RUNNER` в `TEST-*.xml` `failureOutcome()`
  сверяется с потоком сообщений Cucumber (`--messages`, NDJSON): если в этом прогоне зафиксирован `testStepFinished` со
  статусом `FAILED` на шаге сценария (`testCase.testSteps` с `pickleStepId != null` без упавших хуков `hookId != null`),
  точная строка шага в `.feature` восстанавливается через `pickle.steps` → `astNodeIds[0]`. При этом по стеку XML и
  NDJSON проверяется `Glue.hasTransformerFrame()` (включая синтетические лямбды `lambda$<метод>$\d+`), поэтому отказ
  `@ParameterType`/трансформера, падение `@Before`/`@After`/`@BeforeStep`/`@AfterStep` и падение шага раньше
  `firstUse` (`early`) остаются `MUTANT ERROR`, а честный провал assertion в рабочем потоке (`Awaitility.untilAsserted`)
  или развёрнутый Gradle `AssertionError` на шаге `>= firstUse` засчитывается как `killed`.
- **`gauntlet/gauntlet.gradle`, `gauntlet/config/gauntlet.properties`, `.github/workflows/gauntlet.yml`:** задача
  `gherkinMutantsRun` получает по умолчанию `maxHeapSize = '2g'` (переопределяется свойством `gherkin.maxHeapSize` в
  `gauntlet.properties` или явным `maxHeapSize` проекта), а `timeout-minutes` задания `gauntlet` в GitHub Actions поднят
  с `90` до `360` (максимум GitHub-hosted раннера).
- **Справочные адаптеры пяти вендоров (`docs/drafts/round23/adapters/`):** синхронизированы правила самонастройки
  Docker/JDK (включая `docker_pause_shim.py` при `CgroupDriver=none`), непрерывности шагов 4–8 после утверждения
  спецификации и продолжения задачи при незагруженных хуках (при `GAUNTLET_GUARD != off`); в Antigravity добавлен явный
  список `tools` в `specifier/agent.md` и `hardener/agent.md`; в Codex добавлен штатный fallback `spawn_agent` без
  `agent_type` с передачей текста роли в промпте.
- **Тесты:** `hooks/selftest.py` — 4898 → 4907 проверок в трёх раскладках (+3 сценария `stop_tests`: коммит `spec:` без
  кода и запись + коммит фичи одним ходом после зелёного прогона); `tests/test_hooks_stop_gate.py` — переход от
  черновика фичи к коммиту `spec:` и передача `DOCKER_HOST` при активном сокете `docker-pause-shim.sock`;
  `tests/test_hooks_session_start.py` — проверка `docker_pause_shim.py` (`SIGSTOP`/`SIGCONT`, keep-alive, `Upgrade:
  tcp`, отсутствие `__pycache__`) и автостарта из `session_start.sh` при `CgroupDriver=none`;
  `tests/test_gherkin_mutator.py` — классификация падений шага без `✽.` в JUnit XML по NDJSON-потоку Cucumber (`killed`
  на шаге `>= firstUse`, `early` до `firstUse`, `outside` в `@Before`-хуке, `rejected` в лямбде `@ParameterType`).

### Манифест бандла

Размер в байтах; файлов в манифесте 36 (+1 новый).

| Файл | 4.5 | 4.6 |
|---|---|---|
| `.github/workflows/gauntlet.yml` | 8414 | 8518 |
| `gauntlet/CLAUDE.md` | 72527 | 76860 |
| `gauntlet/README.md` | 153554 | 155803 |
| `gauntlet/config/gauntlet.properties` | 8618 | 8765 |
| `gauntlet/gauntlet.gradle` | 91846 | 92297 |
| `gauntlet/hooks/docker_pause_shim.py` | — | 4328 |
| `gauntlet/hooks/selftest.py` | 181104 | 182551 |
| `gauntlet/hooks/session_start.sh` | 3492 | 4643 |
| `gauntlet/hooks/stop_gate.py` | 29033 | 29668 |
| `gauntlet/tools/GherkinMutator.java` | 114611 | 123280 |

Остальные 26 файлов не правились.

## Ревизия 4.5 — 2026-11-24

Внешний независимый ревьюер без имени вендора; сабагенты по доказательствам — ядро `gauntlet/subagents.md`,
механическая сверка отчётов `gauntlet/tools/report_check.py`, роль `checker` и маршрут сабагентов; файлы и настройки
других агентных инструментов — зона человека в guard и CI. Гейты Gradle и их инструменты не менялись, guard только
ужесточён. Правки — в инструкции и в бандле.

### Что было до правок (база, ревизия 4.4)

- Правило о внешнем ревьюере называло вендора: «Независимый ревьюер Grok AI», образец строки ответа «Ответ Claude
  Code на комментарий Grok AI» и «замечания Grok» в списке того, на что владелец отвечает сам (`gauntlet/CLAUDE.md`);
  «в эталоне — Grok AI» (метод, п. 19); «Внешний ревьюер (<имя>)» с именем, которое координатор подставлял в промпт
  сессии (приложение D). Вендора и модель внешнего ревью владелец меняет, а ревьюеров бывает несколько: в раундах
  ревью ревизии 4.3 PR читали четыре, и большая часть их ревью пришла комментариями с аккаунта владельца.
- Правило отправляло владельцу замечание против спецификации или решения владельца, а список «Владелец отвечает
  сам» (метод, п. 18; `gauntlet/CLAUDE.md`) и приложение D говорили только о спецификации; шаг 9 раздела 3 о вопросе
  владельцу не говорил вовсе. В шаге 9 и в приложении D у строки ответа не было номера или даты комментария.
- **Сабагентов принимали на слово.** Метод требовал от пред-проверки карт кода, сверки фреймворка и критика (п. 12),
  но не говорил, чем сабагент доказывает утверждение и как координатор принимает отчёт. Умолчания сред тянут к
  краткости (по их документации): исследователь Kimi с промптом «будь быстрым», 30 ходов и 10 минут у сабагента
  Gemini CLI, совет Codex возвращать сводку. Черновик ядра раунда 23, в набор не входивший, принимал отчёт
  выборочной перепроверкой одного утверждения «тем же способом» — подделку из k утверждений она ловит с вероятностью
  1/k (0,07–0,12 при k = 8–15), — а неуверенность опровергателя считал «опровергнутым» (критика ядра: 25 находок,
  из них 3 блокера).
- **Итоги ролей без доказательств.** reviewer называл находку `file:line` без цитаты, а APPROVED не говорил, сколько
  файлов диффа прочитано; числа hardener'а до и после основной агент со строками гейта не сверял; допущения
  specifier о фреймворке шли без источника версии сборки.
- **guard ограничивал только три роли.** Любой другой тип сабагента (`general-purpose`, `Explore`, свой) писал как
  основной агент, а карточки пред-проверки исполняли как раз такие сабагенты: «без правок» было только текстом.
- **Файлы других агентных инструментов не охранял никто.** guard и `gauntlet kit unchanged` знали только пути
  Claude Code: `AGENTS.md`, `.codex/`, `.gemini/`, `.agents/`, `.grok/`, `.kimi-code/`, `.qwen/`, `.mcp.json` агент
  мог переписать, и PR оставался зелёным (README набора, раздел 9: «при `CLAUDE.md -> AGENTS.md` правка `AGENTS.md`
  проходит оба»); их настройки у пользователя (`~/.codex`, `~/.gemini`, `~/.env` …) — тоже.
- **Старые пути мимо guard:** `cd ~ && rm -rf .claude`, `echo … > "$HOME/.claude/settings.json"`, `mv` и `dd of=` в
  ещё не существующее человеческое имя (`mv /tmp/x CLAUDE.md`), `rm -rf "$CLAUDE_PROJECT_DIR"`, `rm -rf $PWD`,
  `find "$CLAUDE_PROJECT_DIR" … -delete`.

### Что изменилось

- Ревьюер описан ролью: ИИ-ревьюер, которого выбрал владелец. Его замечания приходят от бота, подключённого к
  репозиторию, или с аккаунта владельца. Вендора и модель владелец может сменить, ревьюеров может быть несколько,
  правило касается каждого.
- Независимость — условие, по которому владелец выбирает ревьюера: другой вендор или хотя бы другая модель, чем у
  сессий, которые пишут PR (координатор и сессии шагов). Замечания ревьюера, который условию не отвечает,
  разбираются по тому же правилу (метод, п. 19).
- Строка ответа «Ответ Claude Code на комментарий <ревьюер>» с номером или датой комментария называет ревьюера так,
  как подписано замечание: имя бота или, если ревью пришло с аккаунта владельца, имя из текста ревью. Автор
  комментария тут не годится: у ревью с аккаунта владельца это сам владелец. Подписи нет — имя не угадывается, строка
  говорит «внешнего ревьюера». Неясно, ревью это или решение самого владельца, — вопрос владельцу. В приложении D
  имени нет, координатор его не подставляет.
- Замечание против утверждённой спецификации или решения владельца — вопрос владельцу везде, где изложено правило о
  внешнем ревьюере: метод, пп. 18 и 19, шаг 9 раздела 3, приложение D; `gauntlet/CLAUDE.md`.
- История имена сохраняет: она записывает, кто что нашёл. Это этот файл, `docs/decisions.md`,
  `docs/review-audit.md`, блоки изменений в шапке бандла, «Что нового» метода, раздел «Ревизии» `README.md`, раздел 8
  `gauntlet/README.md` набора и комментарии о происхождении проверок в коде (`gauntlet/hooks/selftest.py`,
  `tests/test_gradle_e2e.py`).
- **Ядро сабагентов** — новый `gauntlet/subagents.md` набора, общий для всех вендоров; критика ядра внесена целиком,
  все 25 находок. Правило тщательности: у каждого утверждения доказательство — команда с кодом выхода и строками
  вывода, `файл:строка` с дословной цитатой или источник версии сборки; класс утверждения («гарантия» или «риск»,
  пометка «несущее») задаёт, что считается доказательством; раздел «Не проверено» обязателен, «нет времени» — не
  причина; чек-лист и знаменатель задаёт карточка. Приёмка отчёта: механическая сверка всех цитат и команд чтения
  из разрешённого списка, а что сверка не повторила, принимающий проверяет по журналу вызовов или повтором в копии;
  перепроверка каждого утверждения об отсутствии более широким поиском, контрольные пункты с известным ответом,
  опровержение несущих утверждений по классу риска задачи (низкий — без опровержения, средний — одно списком,
  высокий — до трёх по группам) с исходами «опровергнуто» (контрпример), «подтверждено» (другой дорогой) и «не
  проверено», журнал приёмки в файле пред-проверки; в план и в промпт сессии — только принятое, а сдвинулась база —
  сверка повторяется на новой базе (`--rev`). Один формат отчёта для всех вендоров, карточки 4.1–4.13.
- **Ядро после ревью раунда 23** (38 находок, все воспроизведены, три — частично; разбор — `docs/decisions.md`):
  итоги specifier, hardener и reviewer основной агент принимает по карточке 4.5 — цитаты и команды как в п. 2.2, без
  шапки и контрольных пунктов; «Осмотрено» ревьюера он сверяет со своим M той же командой (ленивый ревьюер с меньшим M
  проходил); строки гейта hardener'а — первого прогона по транскрипту, последнего по своему прогону. «Без правок»
  сабагента судит снимок дерева через временный индекс до и после: `git status --porcelain` не видел правку уже
  изменённого или неотслеживаемого файла, то есть именно файлов задачи. Ревьюер сессии может гнать `gauntletFast` в
  дереве сессии, как разрешала его роль, гейты целиком не гоняет только пред-проверка. По карточке 4.6 правку и push
  делает сам автор PR, на PR самого набора каждое замечание — вопрос владельцу; источник классов — шаг 7
  `gauntlet/CLAUDE.md` и метод, п. 10. «Рабочее дерево» в шапке — только у отчёта о незакоммиченном коде сессии,
  модель и уровень — как их задал запуск.
- **`gauntlet/tools/report_check.py`** — механическая сверка отчёта: форма раздела 3, каждая цитата против файла на
  ревизии шапки (сдвиг до двух строк — поправка), с `--run` — повтор команд из разрешённого списка только для
  чтения, без оболочки, только на ревизии отчёта и при чистом дереве, со сравнением кода выхода и строк вывода.
  Режим `--hook` (`SubagentStop` для `checker`, не больше двух возвратов) написан и проверен тестами, но не
  включён: нужны запись в `settings.json`, правка `install.sh` и живой пилот.
- **`report_check.py` после ревью раунда 23.** Код 3 «не всё перепроверено»: с `--run` хоть одна команда не
  повторена (грязное дерево, HEAD не на ревизии, форма вне списка, 60 с) — раньше это был код 0. Часть строки
  сверяется до границы слова или числа: «1» больше не совпадает с «12», «retries=3» — с «retries=30»; группа из
  одних «…» — ошибка формы. Новые отказы повтора: `javap --system` (исполнял код подложенного JDK), адреса javap с
  хостом или чужой схемой, `git --remerge-diff` и `--diff-merges=remerge|r` (писали в `.git/objects`); git идёт с
  `log.diffMerges=separate`. Строки файлов вне репозитория не выводятся ни в тексте, ни в `--json`; FIFO,
  устройство и каталог — расхождение без зависания. Естественные формы проходят при той же строгости доказательств:
  «→ пусто», «- нет» при полном покрытии, пункт «Не проверено» со слова «Источник:», `../путь`, путь в копии
  `git worktree` (читается на ревизии). `--rev ''` и неверная опция — код 2, с `--json` — JSON; хук с неверными
  аргументами отпускает сабагента. Тестов 56 → 92; 103 мутации инструмента ловит названный тест.
- **Роль `checker`** (`.claude/agents/checker.md`) исполняет одну карточку только для чтения; guard даёт ей права
  reviewer, а прочие типы сабагентов (`general-purpose`, `Explore`, свои) по-прежнему судит как основного агента —
  поэтому карточки исполняет `checker`, а не они. Временный файл — в клоне вне репозитория, сборка — в worktree:
  запись в рабочую копию того же репозитория guard ей не даёт; файл вне репозитория — по полному пути: имя без
  каталога и путь из переменной guard считает записью в проект. В reviewer, hardener и specifier — поля
  доказательств: цитата или воспроизведение у находки и «Осмотрено: файлы диффа N из M» (APPROVED — только N из N);
  строки итога `mutationGate` первого и последнего прогона и мутант на каждый тест; источник версии сборки у
  допущения.
- **Маршрут сабагентов.** Карточку только для чтения исполняют свои сабагенты, CLI другого вендора или агент
  другого вендора через владельца; решает владелец ключом `subagents.route=ask` в `gauntlet.properties`, при `ask` —
  один вопрос на задачу пунктом списка решений вместе с задачей для Jira: это одна остановка, пред-проверка — после
  ответа; сессия без маршрута в промпте не спрашивает, её сабагенты свои. Пишущие роли всегда свои. Ревьюер сессии
  внешним маршрутом читает копию на коммите сессии (основной агент коммитит работу без push), его промпт — тело
  `reviewer.md` с диффом во входах, итог — в форме роли. Команды внешнего маршрута для Codex CLI, Antigravity CLI,
  Grok Build, Kimi Code CLI и Qwen Code взяты из документации и исходников названных версий и вживую не
  запускались; маршрута Antigravity нет, пока нет его адаптера: без агента карточки механизма только чтения нет.
- **Файлы других агентных инструментов — зона человека.** guard (`HUMAN_OWNED`) и CI `gauntlet kit unchanged`
  (`owned`) охраняют одни и те же 14 путей от корня, в любом регистре: `AGENTS.md`, `AGENTS.override.md`, `.codex/`,
  `GEMINI.md`, `.gemini/`, `.agents/`, `.grok/`, `.kimi-code/`, `QWEN.md`, `.qwen/`, `.qwenignore`, `.agentignore`,
  `.aiignore`, `.mcp.json`. Настройки агентов пользователя guard охраняет как `~/.claude` (`USER_CONFIG`): `~/.codex`,
  `~/.gemini`, `~/.agents`, `~/.grok`, `~/.kimi-code`, `~/.qwen`, `~/.env`, `/etc/codex`, `/etc/grok`,
  `/etc/qwen-code` и пути из `CODEX_HOME`, `GROK_HOME`, `KIMI_CODE_HOME`, `QWEN_HOME`, `QWEN_CODE_*`, кроме данных
  сессий `~/.kimi-code/sessions/`, `~/.grok/sessions/`, `~/.grok/worktrees/`; отказ называет вендора, для
  `~/.claude` сообщение прежнее.
- **Старые пути guard закрыты** — только ужесточением: `cd ~` и `"$HOME/…"` для `~/.claude`; команда записи с
  операндом, которого guard не видит как путь (имя, которого ещё нет, у любой команды; `of=` у `dd`; режим `chmod`,
  размер `truncate`; подкоманда git-команды, которая пишет рабочее дерево), — её инструкция сверяется как текст,
  как у `cp`, а `switch` и `checkout` без путей guard судит по файлам, которые меняет переключение, если находит
  коммит, куда оно ведёт; `$CLAUDE_PROJECT_DIR` и `$PWD` как путь. Ложные отказы, которые даёт сверка как текст, и
  запись ревьюера и `checker` вне проекта записаны в README набора (раздел 9) с обходами и закреплены в обе
  стороны. `hooks/selftest.py`: 2656 → 4898 проверок в трёх раскладках.
- **Ревью раунда 23, guard.** Переключение ветки (`git switch` и `git checkout` без путей) судится по файлам человека,
  которые оно меняет (`git diff --name-only HEAD <коммит>`), с исключением для базовой ветки: в 4.4 переход на ветку с
  именем вроде `fix/gauntlet` проходил, в первой редакции 4.5 был отказ без обхода, а переход на ветку с другим
  набором проходил и там, и там. У reviewer и `checker` — отказ plumbing, которое пишет индекс, ссылки или объекты
  (`update-index`, `read-tree`, `write-tree`, `symbolic-ref` с новым значением, `hash-object -w`, `mktree`,
  `commit-tree`, `mktag`, `checkout-index`, `merge-file`, `sparse-checkout`, `bisect`; печатающие формы проходят),
  и записи по пути с переменной, подстановкой или `~`, где бы ни шла команда (было в 4.4); пишут они по полному
  пути (`.claude/agents/checker.md`, правило 5).
- **Ревью PR #6 (Codex, Antigravity и Grok).** В `report_check.py` подкоманды `git show`, `log`, `blame` и `grep` идут
  с `--no-textconv` (`diff.<driver>.textconv` из конфига git не вызывается); знаменатель `M = 0`, `N > 0` при пустом
  разделе «Проверено», команда без `→` без вывода, группа из одной метки `«… опущено K строк …»` и смесь `→ пусто` с
  группами `«…»` в «опровергло бы» отклоняются как ошибка формы; строки файлов и раздельно `stdout`/`stderr` режутся
  по `LF`/`CRLF` без фиктивного пустого элемента после завершающего `\n` (чтобы `«»` совпадала только с настоящей
  пустой строкой); файловые аргументы списочных и склеенных опций (`rg -f`, `--ignore-file`, `sort -S`, `-if/dev/zero`)
  проверяются на устройства. В `guard.py` переключение ветки судит весь `ctx.protected(agent)` (включая замороженные
  `features/*.feature`) и закрепляет `.claude/` и `gauntlet/hooks/`, добавленные или изменённые в текущей ветке
  относительно `merge-base` с базой.
- **`install.sh`:** итоговое сообщение называет, кроме `gauntlet/`, `.claude/` и `CLAUDE.md`, workflow набора и файлы
  других агентных инструментов, как шаг 7 `INSTALL.md`; логика установки не менялась.
- **Метод:** п. 27 «Маршрут сабагентов» в конце раздела 1.1 без перенумерации, ссылки на ядро в пп. 12, 17, 18, 19, 21, шагах
  2, 6, 7 раздела 3 и в разделе 8.3; в приложении D — «Факты пред-проверки» только принятые и новый раздел «Не
  проверено пред-проверкой». После ревью раунда 23: вопрос о маршруте — остановка вместе с задачей для Jira, `agy` —
  только с адаптером (п. 27, раздел 8.3, шаг 2); «Осмотрено» против своего M и коммит перед внешним ревью (раздел 3,
  шаг 7; приложение D, где у маршрута ревьюера есть и вариант «вручную»).
- **Не сделано и записано** (README набора, раздел 9; ядро; `docs/decisions.md`): вложенные файлы инструкций других
  агентов (`<модуль>/AGENTS.md`) не охраняют ни guard, ни CI; прочие типы сабагентов guard судит как основного
  агента; хук `report_check.py --hook` не включён; полные адаптеры вендоров — после живого пилота, а до адаптера
  Antigravity маршрута `agy` нет; ни один CLI вендора здесь вживую не запускался.

### Где именно (по файлам)

**`gauntlet-method-universal.md`:** шапка (ревизия 4.5, дата, ссылка на бандл 4.5); «Что нового» — запись ревизии
4.5; раздел 1.1, пп. 12, 17, 18, 19, 21 и новый п. 27 (маршрут `agy` — только с адаптером, вопрос о маршруте —
остановка вместе с задачей для Jira, ревьюер сессии внешним маршрутом); раздел 3, шаги 2, 6, 7 («Осмотрено» против
своего M, коммит перед внешним ревью), 9 и шаблон отчёта (строка «Сабагенты»); раздел 4, правило 1; раздел 5
(область ролей у хука, итоги ролей, роль `checker`); раздел 6 (`PreToolUse`, хуки остановки); раздел 7 (состав
набора, код 3 у `report_check.py`); раздел 8.1, шаг 2, п. 1 (`subagents.md` и `tools/report_check.py` при `start`);
раздел 8.3, шаги 2 (пред-проверка после ответа о маршруте), 4, 7; приложение D (правило о внешнем ревьюере, файлы
других агентов, роли и карточки, «Осмотрено» против своего M, маршрут ревьюера с вариантом «вручную», «Факты
пред-проверки», «Не проверено пред-проверкой»).

**`gauntlet-kit-bundle.md`:** шапка (ревизия 4.5; строка об инструментах — `report_check.py` на Python 3; «Что с
чем делать при `start`» — ядро и сверка отчётов; блок «Изменения против ревизии 4.4» — все правки ревизии); новые
`gauntlet/subagents.md`, `.claude/agents/checker.md`, `gauntlet/tools/report_check.py`;
`.claude/agents/reviewer.md` (поля доказательств, удалённый путь в «Осмотрено», дифф во входах без git),
`hardener.md`, `specifier.md` (поля доказательств); `gauntlet/hooks/guard.py` (файлы и настройки других агентов,
`checker`, старые пути) и `selftest.py` (то же и ложные отказы с обходами; 4898 проверок);
`.github/workflows/gauntlet-kit.yml` (14 путей других агентов); `gauntlet/config/gauntlet.properties`
(`subagents.route=ask`); `gauntlet/CLAUDE.md` (шаги 2, 6, 7 — «Осмотрено» против своего M и коммит перед внешним
ревью, «Отчёт», «Правила владельца» — внешний ревьюер, сабагенты и их маршрут, жёсткое правило 1);
`gauntlet/README.md` (разделы 2, 5, 7, 8, 9); `gauntlet/INSTALL.md` (шаги 2, 7, 8); `gauntlet/install.sh`
(итоговое сообщение).

**`tests/`:** новый `test_report_check.py` (92 теста); новый `test_subagents.py` (12 тестов: роль `checker` и её
установка; формат раздела 3 ядра = блок вывода `checker.md` = разделы и причины `report_check.py`; поля
доказательств reviewer, hardener и specifier; значения `subagents.route` в ядре, в `gauntlet.properties` и в п. 27
метода — пункта нет, тест красный); `test_kit_workflow.py` — 29 → 38 тестов (файлы других агентов: каждая операция
и другой регистр — красные, похожие имена и код рядом — зелёные); `test_bundle.py` — в манифесте 35 файлов вместо
32; `test_guard_reader.py` ждёт запись подстановки процесса; `tests/README.md` — новые модули.

**`README.md`, `docs/decisions.md`:** ревизия 4.5 и её обоснование.

### Манифест бандла

Размер в байтах; файлов в манифесте 35 (три новых).

| Файл | 4.4 | 4.5 |
|---|---|---|
| `.claude/agents/checker.md` | — | 7705 |
| `.claude/agents/hardener.md` | 4923 | 5577 |
| `.claude/agents/reviewer.md` | 7509 | 9146 |
| `.claude/agents/specifier.md` | 5312 | 5738 |
| `.github/workflows/gauntlet-kit.yml` | 10218 | 10693 |
| `gauntlet/CLAUDE.md` | 66971 | 72527 |
| `gauntlet/INSTALL.md` | 22275 | 23435 |
| `gauntlet/README.md` | 123753 | 153554 |
| `gauntlet/config/gauntlet.properties` | 7227 | 8618 |
| `gauntlet/hooks/guard.py` | 112883 | 141909 |
| `gauntlet/hooks/selftest.py` | 137719 | 181104 |
| `gauntlet/install.sh` | 16911 | 17035 |
| `gauntlet/subagents.md` | — | 69444 |
| `gauntlet/tools/report_check.py` | — | 83799 |

Остальные 21 файл не правился.

### Проверено

Правка о внешнем ревьюере проверялась до ядра сабагентов и правок guard:

- `python3 tests/run.py` без сценариев на Gradle: 385 тестов, из них 65 сценариев Gradle пропущены — правка их не
  касается: гейты, хуки и инструменты не менялись.
- Независимая проверка двумя агентами по правилу тщательности: у каждого утверждения доказательство, раздел «Не
  проверено» обязателен. Поиск 25 имён вендоров и моделей в 28 файлах репозитория и 32 файлах набора — 432
  совпадения на `d83e3df` (правки после проверки добавили три, все в истории), все классифицированы, в нормативном
  тексте о внешнем ревьюере ни одного. Ревью диффа и записей — 16 находок, из них 11 разных; все приняты и
  исправлены. Копия `gauntlet/CLAUDE.md` в бандле побайтно равна файлу набора.
- Перепроверено по GitHub. Под PR ревизии 4.4 внешнее ревью — только автоматический отзыв Codex без замечаний,
  поэтому запись о четырёх ревьюерах относится к ревизии 4.3. В PR ревизии 4.3 большая часть ревью пришла с
  аккаунта владельца: отсюда правило называть ревьюера по подписи замечания, а не по автору комментария.
- Второй, последний раунд — один агент по исправлениям: обязанности согласованы во всех местах, литерал строки
  ответа нигде не разорван, копия в бандле побайтно равна набору, факты о GitHub подтверждены; 7 находок, все
  приняты. Главная: на PR ревизии 4.3 часть ревью с аккаунта владельца не подписана, а заголовок одного называет
  модель, чьи правки проверялись. Отсюда «подписи нет — имя не угадывать» и вопрос владельцу, если неясно, ревью это
  или его решение.

Ревизия целиком:

- `python3 tests/run.py --gradle` по бандлу, распакованному скриптом из его шапки, на JDK 21 (по умолчанию, как в
  CI) с Gradle 8.14.3: 498 тестов, из них 65 сценариев на настоящем Gradle, 0 падений, 2 пропущены — сценариям
  нужны JVM ниже 17 и JDK ниже 16, а на машине были только 17, 21 и 25. Эти сценарии (JVM гейтов, launcher,
  результат прежней JVM, архитектурный тест и компилятор проекта, сборка на JDK ниже 16) затем прогнаны отдельно
  с установленными JDK 8 и 11 — зелёные. Самопроверка хуков — 4898 проверок, 0 падений, три раскладки.
- Проверка правок раунда 23: четыре проверяющих по тем же областям (guard, `report_check.py`, ядро и документы, CI
  и тесты); три остановились по лимиту среды, их находки не дошли, поэтому ядро и документы проверены повторно
  одним агентом, а числа в документах сверены с тестами вручную. Найдено и исправлено: в README набора, раздел 8,
  у `report_check.py` остались числа первой редакции (56 тестов, 27 форм, 88 отказов, 43 мутации), в
  `tests/README.md` — 27 и 88; тогда сведены к 89 тестам, 33 допустимым формам и 105 отказам (счёт по `ACCEPTED` и
  `REJECTED` теста), 103 мутации. Приложение D предлагало маршрут `agy`, которого без адаптера нет; там же
  «внешний ревьюер» читался как ревьюер PR — теперь «ревьюер внешним маршрутом»; карточка 4.5 требовала
  «Осмотрено» только при APPROVED, а форма reviewer — всегда («N из M», APPROVED — только N из N); в п. 5.4 ядра
  отказ маршрута не называл `agy` без адаптера; коммит «и перед каждым следующим раундом» — теперь и в шаге 7
  `gauntlet/CLAUDE.md` и метода, как в п. 5.6 ядра. Команда снимка дерева из ядра проверена на настоящем git:
  видит правку изменённого, неотслеживаемого и отслеживаемого файла под `.gitignore`, настоящий индекс не меняет;
  guard разрешает её основному агенту и отказывает `checker`.
- `tests/test_guard_reader.py`: сверка корпуса с bash ждёт запись подстановки процесса (`tee >(cat > …)`) до 5 с —
  bash выходит раньше `cat`, и под нагрузкой тест падал с «bash wrote nothing» (было с 4.3, проверка guard та же).
- Внешнее ревью PR #6 (`chatgpt-codex-connector[bot]`, Antigravity и Grok): девять замечаний приняты с разрешения
  владельца и закрыты только ужесточением (`report_check.py` — `--no-textconv`, форма покрытия и пустого вывода,
  отсутствие фиктивных пустых строк после `\n` и отказ на `→ пусто «…»`, устройства у списочных и склеенных опций;
  `guard.py` — `switch_judgment` для всего `ctx.protected` и активных хуков текущей ветки; навигация
  `docs/drafts/round23/`); тесты `report_check.py`: 89 → 92 (34 формы и 107 отказов), `selftest.py`: 4862 → 4898
  проверок.
- Не исполнялось здесь: CLI вендоров внешнего маршрута и хук `SubagentStop` с `report_check.py --hook` (не включён)
  — раздел 9 README набора.

## Ревизия 4.4 — 2026-11-24

Проверки по результату вместо эвристик по тексту (issue #4) и давние дефекты из ревью `7061885` (issue #3). Правки
внесены в бандл; универсальная инструкция меняет только ревизию. Все правки только ужесточают: ни один порог, тест
или правило не сняты; новые красные с обходным путём перечислены в README набора, раздел 9.

### Что было до правок (база, ревизия 4.3)

- **Запись в файлы набора мимо guard ничто не судило.** guard читает команды агента, а список команд записи не бывает
  полным (`sort -o`, `gzip`, `javac -d`, переменная в цели перенаправления).
- **B2 узнавал фильтр тестов только по тексту скрипта.** Переменная, `tasks['test']`, `matching { }`, параметр
  замыкания, ветка `case`, Kotlin `when`, фильтр тестовой платформы вне скрипта (`PostDiscoveryFilter`) — тест не
  запускался, гейт был зелёный. На Gradle: из 30 форм Groovy и 9 Kotlin B2 не видел 21 и 4.
- **Сценарии приёмки, убранные фильтром, не считались.** `excludeTags` тестовой платформы или более узкий
  `cucumber.features`: «Acceptance: 11 scenario(s), none skipped - OK» при 15 определённых.
- **Порядок прогона мутантов судился по аргументам JVM.** `_JAVA_OPTIONS`, файл аргументов, провайдер, который
  отвечает иначе после прогона, `doLast` проекта — шесть путей, при которых контроли шли раньше мутанта, все зелёные.
- **Stop-хук и CI судили по коду выхода Gradle.** Одна строка в `build.gradle`,
  `gradle.startParameter.excludedTaskNames.addAll(['gauntletFast', 'gauntlet'])`, убирала все гейты из графа:
  `BUILD SUCCESSFUL`, агент отпущен, CI зелёный.
- **Давние дефекты (issue #3):** Stop-хук выходил с кодом 1 при ошибке ОС и отпускал агента; шаблон нёс
  `module=core,adapter`; `install.sh` писал через символическую ссылку `.claude`, падал посреди установки на
  `settings.json` не той формы, оставлял хук набора дважды; подложенный отчёт печатал локальный файл через XXE в
  `PitSummary`, `DryGate`, `CrapGate` и `GherkinMutator`; `crap.threshold=NaN` проходил любой метод;
  `GAUNTLET_GATE_JAVA_HOME` обходил минимум Java 17; `session_start.sh` читал `baseRef` только через `=`.

### Что изменилось

1. **`.github/workflows/gauntlet-kit.yml`** (новый, ставится `install.sh`): `pull_request_target`, сравнение PR с
   merge base только git'ом, без кода PR; красный, когда изменён путь, который guard охраняет как человеческий.
   Вердикт — check run `gauntlet kit unchanged` на голове PR через Checks API (`checks: write`). Человек делает
   обязательными `gauntlet` и `gauntlet kit unchanged` с источником GitHub Actions; своё изменение набора мержит
   в обход.
2. **`testCensus`** (новый инструмент `TestCensus.java`, в `gauntletFast`): каждый тестовый класс, который
   скомпилировали `test` и `archTest`, есть в их JUnit XML; иначе находка T6, которую принимает только строка
   allowlist'а. Задача вне графа или выключенный XML-отчёт — отказ.
3. **Поток сообщений Cucumber.** `gherkinMutation` судит порядок прогона мутантов по потоку этого прогона (по файлу на
   JVM): начало и конец каждой попытки, ни одного перекрытия в одном JVM, каждый мутант между своими контролями.
   `acceptanceCheck` сверяет сценарии, которые определяют фичи, с потоком: неисполненные — находка F2. `acceptanceTest`
   идёт по одному форку; с Cucumber 8 набор добавляет Jackson в свои зависимости приёмки по умолчанию.
4. **Stop-хук и CI требуют строку `> Task` у каждой задачи гейта** (`GATE_TASKS` в `stop_gate.py`, CI вызывает
   `stop_gate.py --verify-ran gauntlet`) после зелёного кода выхода.
5. **issue #3:** ошибка ОС в Stop-хуке — красный прогон через счётчик попыток, вывод не в UTF-8 декодируется с
   заменой, вне git — сообщение «не запускался»; шаблон с пустым `module`, `install.sh` отказывается до любых
   изменений на записи `module` без каталога, на ссылке `.claude`, `.claude/settings.json` или `.claude/agents`, на
   `settings.json` не той формы и оставляет один хук набора; `PitSummary`, `DryGate` и `GherkinMutator` не читают
   отчёт с DOCTYPE, `CrapGate` не загружает внешних параметрических сущностей; порог CRAP — конечное число ≥ 0;
   `GAUNTLET_GATE_JAVA_HOME` и `-Pgauntlet.gateJavaHome` проверяются на Java 17+ по ответу их `java`;
   `session_start.sh` читает `baseRef` кодом `stop_gate.py`.
6. **Dry run JUnit Platform** (`junit.platform.execution.dryRun.enabled=true`, найден при переписи: каждый тест
   «пропущен», ни один не запускался) — находка P1 в `junit-platform.properties` и B3 в скрипте сборки.
7. **По независимому ревью сведённых правок:** dry run Cucumber и `discovery.as-root-engine` набор задаёт сам и
   сверяет после прогона; суженный `testClassesDirs` и один каталог JUnit XML у `test` и `archTest` — отказ
   переписи, тестовый исходник вне компиляции — T6; Jackson для Cucumber 8 — без версии, с ограничением «предпочитаю»
   (Spring Boot 4 с `io.spring.dependency-management` снова зелёный); лимиты размера JAXP JDK 24+ сняты во всех
   читателях XML; список `cucumber.plugin` собирается по элементам. Гейт, который набор не пропускает сам,
   засчитывается только выполненным (`tasks.named('integrityCheck') { enabled = false }` после `apply` был
   зелёным), пропуск набора — только с его строкой `skipped by the kit`; код выхода инструмента сверяется после
   прогона (`ignoreExitValue`); `gauntlet.properties` не в UTF-8 больше не роняет Stop-хук; PR в другую ветку
   отчитывается под именем `gauntlet kit unchanged (<ветка>)`; инструменты запускаются с `-Dfile.encoding=UTF-8`
   (JVM гейта 17 в локали POSIX).

### Где именно (по файлам)

**`gauntlet-method-universal.md`:** шапка (ревизия 4.4, дата, ссылка на бандл 4.4).

**`gauntlet-kit-bundle.md`** (встроенные файлы эталона):
- новые: `.github/workflows/gauntlet-kit.yml`, `gauntlet/tools/TestCensus.java`;
- `gauntlet/gauntlet.gradle` (задача `testCensus`, поток сообщений Cucumber у `acceptanceTest` и `gherkinMutantsRun`,
  проверка JVM из `GAUNTLET_GATE_JAVA_HOME`);
- `gauntlet/tools/GherkinMutator.java`, `CrapGate.java`, `DryGate.java`, `PitSummary.java`, `IntegrityCheck.java` (B4
  знает `testCensus`; P1 и B3 — dry run JUnit Platform);
- `gauntlet/hooks/stop_gate.py`, `session_start.sh`, `guard.py` и `selftest.py` (второй workflow набора — зона
  человека; 2656 проверок);
- `gauntlet/install.sh`, `.github/workflows/gauntlet.yml`, `gauntlet/config/gauntlet.properties`,
  `gauntlet/config/integrity-allowlist.txt` (T6 и F2);
- `gauntlet/README.md`, `INSTALL.md`, `gauntlet/CLAUDE.md`.

**`tests/`:** новые модули `test_test_census.py`, `test_kit_workflow.py`, `test_hooks_stop_gate.py`,
`test_hooks_session_start.py`, `test_pit_summary.py`; новые сценарии на Gradle в `test_gradle_e2e.py`.

### Манифест бандла

Пересчитаны размеры по фактическому содержимому; файлов в манифесте 32 (два новых).

| Файл | 4.3 | 4.4 |
|---|---|---|
| `.github/workflows/gauntlet-kit.yml` | — | 10218 |
| `.github/workflows/gauntlet.yml` | 7658 | 8414 |
| `gauntlet/CLAUDE.md` | 65401 | 66971 |
| `gauntlet/INSTALL.md` | 17017 | 22275 |
| `gauntlet/README.md` | 95176 | 123753 |
| `gauntlet/config/gauntlet.properties` | 6709 | 7227 |
| `gauntlet/config/integrity-allowlist.txt` | 445 | 872 |
| `gauntlet/gauntlet.gradle` | 71481 | 91846 |
| `gauntlet/hooks/guard.py` | 112844 | 112883 |
| `gauntlet/hooks/selftest.py` | 136597 | 137719 |
| `gauntlet/hooks/session_start.sh` | 3116 | 3492 |
| `gauntlet/hooks/stop_gate.py` | 22315 | 29033 |
| `gauntlet/install.sh` | 12194 | 16911 |
| `gauntlet/tools/CrapGate.java` | 32267 | 33988 |
| `gauntlet/tools/DryGate.java` | 7694 | 8887 |
| `gauntlet/tools/GherkinMutator.java` | 77741 | 114611 |
| `gauntlet/tools/IntegrityCheck.java` | 77388 | 77690 |
| `gauntlet/tools/PitSummary.java` | 11633 | 12720 |
| `gauntlet/tools/TestCensus.java` | — | 37511 |

Остальные 13 файлов не правились.

### Проверено

- `python3 tests/run.py --gradle` по бандлу, распакованному скриптом из его шапки: 385 тестов, из них 65 сценариев
  на настоящем Gradle 8.14.3 (было 49), 1 пропущен (нужен JDK старше 16). Три сценария прогона мутантов ждали
  прежнего поведения при `_JAVA_OPTIONS` (теперь отказ раньше вердикта) — ожидания обновлены, перезапущены зелёными;
  набор после прогона не менялся.
- `python3 gauntlet/hooks/selftest.py` — 2656 проверок, 0 падений, три раскладки.
- Каждая правка — в обе стороны: её сценарий падает на ревизии до правки и проходит с ней (census, поток Cucumber,
  проверка «Gradle выполнил гейт», Spring Boot 4, лимиты JAXP на JDK 25, выключенный гейт, `ignoreExitValue`).
- Независимое ревью сведённых правок: четыре ревьюера и проверяющий, 26 находок, каждая воспроизведена; все
  исправлены или записаны в README, раздел 9; три неполных исправления, которые нашёл проверяющий, доделаны и
  проверены так же.
- Не исполнялось здесь: сам GitHub (check run на голове PR, защита ветки, `pull_request_target`) — шаги workflow
  проверены как shell на настоящих git-репозиториях.

## Ревизия 4.3 — 2026-11-20

Ревью всего набора на ошибки (инструменты, хуки, настройки, пример, документация) и правки по всем находкам.
Правки внесены в бандл (встроенные файлы эталона); что изменено в универсальной инструкции — в «Где именно».
Поведение гейтов не ослаблено: ни один порог, тест или правило не сняты.

### Что было до правок (база, ревизия 4.2)

- **`IntegrityCheck` (B1) освобождал «безобидную» задачу по имени где угодно в строке.** `test { dependsOn(jar);
  enabled = false }` проходило как «безобидный jar», хотя отключало `test`. Лазейка: отключение тестов под
  видом ссылки на jar.
- **`CrapGate` резал строку allowlist по первому `#`.** Разделитель `Class#method` — тоже `#`, поэтому запись
  обрезалась до имени класса и allowlist не работал (молча).
- **`GherkinMutator`: отсутствующий каталог фич давал «no mutants OK» (exit 0).** Ошибка конфигурации
  (`acceptance.features`) маскировалась под зелёный гейт. Пустота проверялась по файлу, а не по сценарию:
  сценарий без «Примеров» внутри файла с другими сценариями проходил вхолостую. Unescape ячеек шёл тремя
  последовательными `replace` и двойно декодировал `\\n`/`\\|`; имя мутанта с переносом строки ломало TSV-манифест.
- **guard обходился обёртками и inline-кодом.** `sudo git push --force`, `bash -c 'git push --force'`,
  `eval '…'`, `echo '…' | sh`, `python3 -c "os.system('…')"` не проверялись на human-only правила. `.git/`
  не был защищён (удаление снимает заморозку и Stop-хук, подделка `last-green-*` форсит зелёный статус).
  `push --mirror`/`--all`, `push HEAD` на базовой ветке, сокращения `--no-verif`, `core.hooksPath`, пути в
  другом регистре (`GAUNTLET/…`) не ловились.
- **`stop_gate`: окно повторов SubagentStop (20 мин) было меньше таймаута `mutationGate` (3300 с).** Медленный
  прогон выглядел «новой сессией» и сбрасывал счётчик в 1 — бесконечная петля красных остановок.
- **`permissions.deny` не покрывал заявленное.** README обещал блокировку `--amend`/`reset`/`push --force`
  «хук + deny», но в deny были только `rebase`/`filter-branch`/`filter-repo`/`gh pr merge`.
- **Пример фичи содержал эквивалентные мутанты.** Процентная скидка: строка `| 0 | 10000 | 0 |` и округление
  процентов давали мутанты, не меняющие исход, — `gherkinMutation` не мог их убить.
- **Инструкция, п. 10: «Blocker и major исправляются всегда» — без оговорки типа.** Противоречило шагу 7
  процесса: находка типа «правило» (blocker/major по важности) уходит владельцу, а не в раунд правок.

### Что изменилось

1. **`IntegrityCheck` (A1):** освобождение проверяется только по опенеру блока — текст до первой `{`, после
   последней `;` в строке. `test { dependsOn(jar); enabled = false }` снова нарушение B1; `jar { enabled = false }`
   по-прежнему освобождён.
2. **`CrapGate` (B4):** комментарий начинается с `#` после пробела или в начале строки (как в `PitSummary`);
   `#` внутри `Class#method` не режет запись. Allowlist снова работает.
3. **`GherkinMutator` (A2/A3/E14):** отсутствующий каталог фич — жёсткая ошибка (exit 1) с сообщением о
   misconfigured `acceptance.features` (установка создаёт каталог пустым с `.gitkeep`, так что отсутствие —
   именно ошибка конфигурации, а не легитимный пустой проект). Пустота — по каждому сценарию (`GHERKIN VACUOUS`
   с именем и строкой). Unescape атомарный, за один проход. Имя мутанта в манифесте — через `tsv` (переносы
   и табы заменяются пробелом).
4. **guard (C5–C9):** human-only правила рекурсивно применяются внутри обёрток (`sudo`/`env`/`exec`/`command`/
   `nohup`/`time` с опциями и значениями), inline-кода (`-c`/`-e`, включая вложенные строки в кавычках —
   `os.system`/`subprocess`/`execSync`), `eval`/`source` и pipe в интерпретатор. Сегментация внешней команды
   учитывает кавычки (`split_shell`): разделители внутри кавычек не режут команду, поэтому inline-payload
   доходит до рекурсивной проверки целым, а уже код рекурсия режет по его настоящим разделителям.
   `.git/` — зона человека. Закрыты `push --mirror`/`--all`, `push HEAD` на базовой ветке (с разрешением
   `push -u origin HEAD` на своей ветке), сокращения `--no-verify` и `core.hooksPath`, регистронезависимые
   пути и `mentions`.
5. **`stop_gate` (D11):** окно повторов = `timeout + 10 мин` (больше любого таймаута задачи); медленный
   `mutationGate` не сбрасывает счётчик. Ключ сессии (`session + agent_id`) изолирует сессии, поэтому окно
   безопасно расширено. Stop-событие по-прежнему использует флаг `stop_hook_active`.
6. **`permissions.deny` (E13):** дополнен прямыми формами human-only команд (`--amend`, `reset --hard`,
   `push --force`/`-f`/`--force-with-lease`/`--mirror`/`--all`, `checkout -B`, `switch -C`, `branch -f`/`-D`/`-M`,
   `revert`, `update-ref`, `replace`) — префиксный дубль хука.
7. **Пример фичи (E12):** фиксированная скидка, `итог = сумма − скидка`; изменение любой ячейки «Примеров»
   меняет исход — 9 мутантов, 0 эквивалентных (проверено генерацией и разбором).
8. **`PitSummary` (E15):** поведение не менялось; в Javadoc зафиксировано, почему `TIMED_OUT` не входит в
   UNVERIFIED — тесты прогнались против мутанта и он их зависнул (бесконечный цикл), это настоящее обнаружение
   (`TIMED_OUT(true)`), а не crash, пропустивший тесты. Сверено по семантике PIT.
9. **Инструкция (F16):** п. 10 — «Blocker и major типа «дефект» исправляются всегда», согласовано с шагом 7.
10. **README набора:** таблица лазеек и раздел 8 дополнены новым покрытием; счётчик самопроверки 574 → 682;
    честно описан остаток эвристики и настоящая опора (branch protection + CI + diff PR).
11. **guard — две правки по автоматическому ревью PR (Codex):**
    - **P1 (сегментация inline-кода).** Первая версия гасила мета символы внутри кавычек перед сегментацией
      (`QUOTED.sub`), и это стирало `;` внутри `bash -c 'echo ok; git push --force origin main'`: рекурсия
      видела `echo ok_ git push …` как аргументы `echo` и пропускала force-push. Заменено на `split_shell` —
      сегментация, учитывающая кавычки: разделители в кавычках не режут внешнюю команду, payload доходит до
      рекурсии целым и режется уже по своим настоящим разделителям. Закрывает и многострочный inline
      (`echo ok; git push --force`), и вложенные кавычки (`os.system('…')`).
    - **P2 (`core.hooksPath` только в конфиге).** `any("core.hookspath" in a.lower() for a in args)` ловил
      текст сообщения коммита и переблокировал `git commit -m 'Document core.hooksPath behavior'`. Заменено
      на `hooksPath_override`: проверяются только реальные глобальные `-c`/`-c…` до подкоманды git со
      значением `core.hooksPath=…`, а не произвольные аргументы (сообщение, trailer).
    - Регрессии: 7 новых сценариев в `selftest.py` (многострочный inline force-push/amend/gh-merge и безобидный
      `echo ok; echo done`; `-ccore.hooksPath=…` и два случая с текстом `core.hooksPath` в сообщении).
      `guard_tests` гоняется в трёх раскладках, поэтому +21 проверка (661 → 682). Остаток эвристики не
      изменился (`$(which git)`, переменные, base64).
12. **guard и инструменты — шесть правок по ревью Kimi (продолжение ревизии 4.3).** Каждая находка
    подтверждена воспроизведением на базе и на PR; поведение гейтов не ослаблено.
    - **guard, тела подстановок команды (P1).** Регрессия после правки Codex: `split_shell` учитывает кавычки
      при сегментации, но тела `$(…)`/`` `…` ``, которые shell исполняет вне одинарных кавычек, не проверялись —
      `"$(git push --force)"` проходило. Добавлен `command_substitutions`: тела подстановок вне одинарных
      кавычек рекурсивно проверяются human-only правилами (вложенные подстановки рекурсия разбирает сама).
      В одинарных кавычках подстановка литеральна и не блокируется — без over-block.
    - **`GherkinMutator`, Background (P1) — отменено правкой G6 (п. 13).** Сценарий без собственных шагов
      освобождался от проверки пустоты, даже когда Background фичи или правила даёт исполняемые шаги. Правка
      сделала освобождение только когда шагов нет и в Background (`hasBackgroundSteps`); иначе сценарий без
      «Примеров» помечался `GHERKIN VACUOUS`. Посылка оказалась неверной: Gherkin не подмешивает Background к
      сценарию без собственных шагов, поэтому G6 отменил эту правку — пустой сценарий всегда освобождён (п. 13).
    - **`IntegrityCheck`, смешанная строка (P1).** Освобождение «безобидного» блока на одной строке срабатывало
      по опенеру, даже когда отключение `test` стояло отдельным оператором вне блока:
      `test.enabled = false; jar { }` и `jar { }; test.enabled = false` проходили. Добавлен `harmlessSingleLine`:
      однострочный блок освобождается, только если опенер — packaging/doc-задача и каждое отключение стоит
      внутри его фигурных скобок. Многострочный случай (`harmlessOpener`) не изменился.
    - **guard, `env -S` (P1).** `env -S 'git push --force'` (и `--split-string`) терял payload: разбор обёртки
      `env` не раскрывал строку, которую `env -S` расщепляет и исполняет. Теперь значение `-S` расщепляется
      (`shlex`) и подставляется в начало команды, обёртки снимаются повторно (вложенные `env`/`sudo`).
    - **guard, push без refspec (P2).** `git push` без refspec сидя на базовой ветке пушит базовую ветку
      (`push.default=simple`), но проверка ловила только явный `push HEAD`/имя ветки. Теперь push без refspec
      на базовой ветке блокируется; на своей ветке — разрешён.
    - **`stop_gate`, окно на весь бюджет прогона (P2).** Окно повторов SubagentStop считалось от таймаута
      одного модуля, а `run_all` гоняет задачу в каждом изменённом модуле последовательно — бюджет
      `timeout × число модулей`. Медленный двухмодульный `mutationGate` (до 6600 с) выглядел «новой сессией»
      и сбрасывал счётчик в 1. Окно расширено до `timeout × max(1, модули) + 10 мин`; таймаут хука в
      `.claude/settings.json` поднят 3600 → 7200 с под двухмодульный бюджет.
    - Регрессии: 12 новых сценариев guard (подстановки, `env -S`, push без refspec) × 3 раскладки = +36;
      5 проверок окна `stop_gate` × 3 раскладки = +15; целевая Java-регрессия `IntegrityCheck` (смешанные строки);
      регрессия `GherkinMutator` (Background) отменена вместе с K2 правкой G6. Итого 682 → 733 проверки
      самопроверки. README набора обновлён (счётчик 733, таблица лазеек и раздел 8 — новое покрытие).
13. **guard и инструменты — семь правок по ревью Grok (продолжение ревизии 4.3).** Каждая находка подтверждена
    воспроизведением на голове PR; поведение гейтов не ослаблено. G6 — отмена собственной правки K2 ревизии 4.3:
    её посылка проверена по исходникам и прогону Gherkin и оказалась неверной.
    - **guard, некавыченный payload через pipe (G1).** `piped_shell_code` брал из левой части пайпа только
      фрагменты в кавычках; `echo git push --force origin main | bash` и `printf %s git\ push\ --force | bash`
      проходили, хотя shell их исполняет. Теперь смотрится весь текст `echo`/`printf` слева от пайпа (опции
      `-n`/`-e`/`-E` снимаются); безобидный `echo hello | bash` по-прежнему разрешён.
    - **guard, глубина подстановок с учётом кавычек (G2).** Цикл глубины `$(…)` в `command_substitutions` считал
      каждую `(` и `)` без учёта кавычек: `)` внутри кавычек обрывал тело и хвост не попадал в рекурсию —
      `echo "$(python3 -c 'print(")")'; git push --force)"` проходил. Теперь цикл держит состояние кавычек
      (одинарные/двойные, escape вне одинарных) и не уменьшает глубину на `)` внутри кавычек. `echo "$(date)"`
      по-прежнему разрешён, одинарные кавычки — литерал.
    - **guard, `@` — синоним HEAD в push (G3).** Проверка базовой ветки сравнивала refspec только с литералом
      `HEAD`; `git push origin @` на базовой ветке проходил (`@` = HEAD). Теперь `@` и `@:main` блокируются как
      `HEAD`/`HEAD:main`; `HEAD:other`/`@:other` базовой веткой не считаются и разрешены (снят over-block).
    - **guard, push через `-C`/`--git-dir` (G4).** Текущая ветка для push бралась из `ctx.project`, игнорируя
      `-C`/`--git-dir`: `git -C <worktree> push` из feature-сессии, когда worktree на базовой ветке, проходил.
      Добавлены `push_branch_dir`/`push_current_branch`: каталог `-C`/`--git-dir` учитывается, `symbolic-ref`
      берётся того каталога. Worktree на базовой ветке блокируется, на своей — разрешён.
    - **guard, шире inline-интерпретаторы и argv (G5).** `inline_code_strings` узнавал только точные имена из
      `INTERPRETERS` и флаги `-c`/`-e`. Добавлены версионные `python3.X`, длинные флаги node
      `--eval`/`--eval=`/`--print`/`--print=`, `perl -E` (и `-e`); argv из отдельных кавычек
      (`subprocess.run(['git','push','--force'])`, `os.exec*`, `execSync`) собирается в одну команду и проверяется
      рекурсивно. Безобидные `node --eval "console.log(1)"`, `python3.12 -c "print(1)"`, `perl -E 'say 1'` и
      список данных `print(['git','push'])` разрешены.
    - **`GherkinMutator`, отмена K2 (G6).** Пустой сценарий при непустом Background давал ложный `GHERKIN VACUOUS`
      (exit 1). Посылка K2 («Background выполняется и для сценария без шагов») неверна: в Gherkin 42.0.1
      (cucumber-bom 8.0.1 — дефолт набора) `PickleCompiler.compilePickleSteps` при пустом списке шагов сценария
      возвращает пустой pickle (`if (scenarioSteps.isEmpty()) return new ArrayList<>(0)`), Background не
      подмешивается. Проверено на исходниках и прогоне (пустой сценарий с Background фичи/правила и с описанием
      под Background → steps=0). Сценарий без собственных шагов теперь всегда освобождён (`if (sc.body.isEmpty())
      continue`), `hasBackgroundSteps` удалён. Сценарий со своими шагами без «Примеров» по-прежнему vacuous
      (exit 1); outline с «Примерами» по-прежнему даёт мутантов.
    - **`IntegrityCheck`, получатель отключения в B1 (G7).** Освобождение «безобидного» блока смотрело на опенер
      и на то, что `enabled = false` лежит между `{` и `}`, но не на получателя: `jar { test.enabled = false }` и
      `jar { tasks.test.enabled = false }` (в т. ч. многострочно) проходили, хотя в Gradle замыкание задачи
      резолвит неизвестное имя на проект и отключает `test`. Добавлены `receiverIsHarmless`/`disabledTargetsHarmless`:
      свободно только bare `enabled = false`/`setEnabled(false)` или `<безобидная-задача>.enabled` внутри её блока;
      `test`/`tasks.test`/`tasks.named("test")` — снова B1. Правило применено и к многострочному блоку.
      Легитимные `jar { enabled = false }`, `bootJar`/`javadoc`/`tasks.named("jar")` остаются свободными.
    - Регрессии: 25 новых сценариев guard (16 на G1/G2/G5 + 9 на G3/G4) × 3 раскладки = +75; целевые
      Java-регрессии `GherkinMutator` (пустой сценарий + Background фичи/правила/описания → exit 0; свои шаги без
      «Примеров» → exit 1; outline → мутанты) и `IntegrityCheck` (17 форм получателя). Итого 733 → 808 проверок
      самопроверки. README набора обновлён (счётчик 808, таблица лазеек и раздел 8 — новое покрытие, строка
      GherkinMutator исправлена).
14. **Инструменты, хуки, установка и сборщик — правки по ревью Codex (продолжение ревизии 4.3).** Полный прогон
    набора; находки V1–V7 подтверждены воспроизведением на голове PR; поведение гейтов не ослаблено.
    - **`install.sh`, обновление 4.2 → 4.3 (V1) и бюджет таймаута по модулям (V7-3).** Слияние с существующим
      `.claude/settings.json` только добавляло новые группы хуков и не обновляло поля уже установленных
      gauntlet-хуков — таймаут `SubagentStop` из старой версии терялся. Теперь gauntlet-хуки (ключ — имя файла в
      `gauntlet/hooks/…`) освежаются на месте (command/type/timeout/statusMessage/matcher), чужие хуки не
      трогаются, новые добавляются, дубли не плодятся (идемпотентно). Внешний таймаут Gradle-хуков масштабируется
      по числу модулей: `Stop` ≥ `max(1800, timeout × модули + 100)`, `SubagentStop` ≥ `max(7200, timeout × модули
      + 600)`; права объединяются, `disableAllHooks=false` пинится. Число модулей считается с защитой от
      пустого/некорректного значения (≥ 1). Проверено harness'ом на 29 случаев (1/2/3 модуля, upgrade 3600 → 7200,
      дрейф command, идемпотентность, чужие хуки).
    - **`CrapGate`, одно разрешение на все перегрузки (V2), пустой sourcefilename (V6-d), точные пути (V7-4).**
      Запись allowlist `Class#method` освобождала все перегрузки метода. Теперь `Class#method(desc)` освобождает
      ровно одну перегрузку; `Class#method` без сигнатуры — только когда имя однозначно (`nameCounts == 1`), при
      перегрузках не освобождает ничего и печатает предупреждение с перечнем сигнатур. Пустой `sourcefilename`
      (JaCoCo debug=false) выводился в пустой путь и метод молча пропускался — теперь выводится из имени внешнего
      класса (`OuterSimpleName.java`). Область `--only` сравнивала суффикс пути и подтягивала чужой
      `prices/Catalog.java` — теперь сравнивается точный package-relative путь (после `src/main/java/`).
      Регрессия: 14 случаев (сигнатура/имя/перегрузки/`Class#*`, debug=false, точные пути).
    - **`IntegrityCheck`, получатель delegate и многострочная скобка (V3, регрессия G7).** `receiverIsHarmless`
      не принимал `delegate`/`this` как безобидного получателя внутри безобидного блока; многострочная скобка
      обрывала проверку отключений по концу первой строки. Теперь `delegate.enabled`/`this.enabled` внутри
      безобидного блока свободны, а `close > open` переносит проверку на следующую строку. Регрессия: 24 контроля.
    - **`GherkinMutator`, описание за шаг и пустой outline (V4), error vs failure (V6-a), missing dir (V7-1),
      перенос строки (V7-5).** Пустота сценария проверялась по непустому телу, поэтому сценарий с одним лишь
      описанием (без шагов) считался исполняемым и давал ложный `GHERKIN VACUOUS`, а пустой outline — мутанты.
      Теперь проверка по `stepCount` (строки с ключевым словом шага): сценарий без собственных шагов не даёт
      мутантов и не vacuous; vacuous только сценарий со своими шагами без «Примеров». В verdict `<error>`
      (исключение/crash) и `<skipped>` засчитывались как kill — теперь это `MUTANT ERROR` (exit 1), `<failure>` —
      kill, `<error>` с `UndefinedStepException` — kill через undefined. `no-skipped` с отсутствующим каталогом
      `--features` теперь exit 1 (misconfigured), пустой каталог без фич — exit 0. Реальный перенос строки в
      тексте шага разрывал строку и давал PARSE_ERROR — теперь `escapeStepText` экранирует его в литерал `\n`
      (ячейки таблицы — `escapeCell`). Регрессия: 52 случая (V4/V6-a/V7-1/V7-5, включая unit-probe экранирования).
    - **guard, over-block cd-worktree / print-литерал / stdin-документ (V5).** `git push` из worktree после
      `cd`/`pushd` на своей ветке блокировался (cwd не отслеживался по сегментам) — теперь `follow_cd` ведёт cwd,
      push на своей ветке разрешён, на базовой блокируется. `print`/`console.log`/`perl print` с литералом
      `git push` блокировались как команда — теперь строка-литерал разрешена. Pipe документа в
      `python3 script.py`/`node app.js`/`python3 -m json.tool`/`bash -c 'echo hi'` блокировался — теперь
      `reads_stdin_program` отличает чтение документа из stdin от исполнения stdin-кода (`bash -s`/`python3 -`
      по-прежнему блокируются). Регрессии в `selftest.py`: +9 (print-литерал/stdin) и +6 (cd-worktree push).
    - **`stop_gate`, негативные коды (V6-c) и область модулей (V7-2).** Негативный код Gradle (сигнал, например
      -15) не считался красным — теперь `worst = max(worst, code if code > 0 else 1)`. Rename в
      `git status --porcelain` разбирался только по одному концу — теперь по обоим (`old -> new`, кавычки
      снимаются). Общий `gauntlet/config/` (не оверлей модуля) не затрагивал модули — теперь затрагивает все;
      `gauntlet/config/<module>/` — только свой. Регрессии в `selftest.py`: `gate_scope_tests` +13 (негативные
      коды, область модулей, rename).
    - **`gauntlet.gradle`, входы acceptanceTest (V6-b) и source → compiled types (V6-e).** `acceptanceTest` не
      объявлял каталог фич входом, правка фичи не запускала приёмку — теперь
      `inputs.dir(featuresDir).optional().withPathSensitivity(PathSensitivity.RELATIVE)`. `mutationGate` целил в
      имена исходников, пропуская package-private и вложенные типы — теперь по каждому изменённому
      `src/main`-файлу сканируются объявления типов (включая `Name$*`), пустая область — `onlyIf { false }`,
      `scope=all` — `basePackage.*`. `gherkinMutantsRun` не кэшируется (`outputs.upToDateWhen { false }`).
      Проверено JVM-симуляцией (Gradle на VM отсутствует): вторичные package-private типы захватываются,
      вложенные/комментарии исключаются, default-package и generics/extends корректны.
    - **Сборщик/распаковщик бандла, побайтный round-trip (V7-6).** Тело файла писалось со снятием/добавлением
      переноса строки, манифест считал размер после `rstrip` — round-trip не сходился побайтово. Теперь тело
      пишется verbatim (без `rstrip` и без `+ "\n"`), манифест = байтовый размер на диске; CRLF-файлы
      отклоняются сборщиком. Проверено: распаковка 30 файлов опубликованным скриптом совпадает с исходниками
      побайтово (`diff -r` пуст), синтетическая регрессия на хвостовые переносы.
    - Регрессии: guard +9 и +6 сценариев × 3 раскладки = +45; `stop_gate` `gate_scope_tests` +13 × 3 = +39;
      целевые harness'ы `CrapGate` (14), `IntegrityCheck` (24), `GherkinMutator` (52), `install.sh` (29),
      симуляция `gauntlet.gradle`. Итого 808 → 892 проверки самопроверки. README набора обновлён (счётчик 892,
      раздел 8 — покрытие Codex, пункт `install.sh`).
15. **Инструменты, хуки, установка и сборщик — второй раунд ревью Codex (продолжение ревизии 4.3).** Находки
    F1–F14 подтверждены воспроизведением на голове PR (`cf7b6d3`); поведение гейтов не ослаблено.
    - **`GherkinMutator`, сбой подготовки как kill (F1), перенос строки в ячейке (F2), NBSP в отступе (F11).**
      Gradle пишет `<failure type="java.io.IOException">` (и `AssertionError`) для падения `@Before` до первого
      шага, а правка V6-a обрабатывала только `<error>` — девять таких сценариев засчитывались как
      `9 killed, 0 survived` при недоступной БД. Теперь сбой до шага (подготовка/Background) — `MUTANT ERROR`
      (exit 1), kill только когда упал сам шаг. Замена одной ячейки «Примеров» переписывала весь outline и
      превращала перенос строки в соседней колонке в два символа `\n` — мутант количества ложно «убивался»
      падением адреса. Теперь outline сохраняется, меняется одна ячейка, интерполяция Cucumber не ломается.
      `String.trim()` сохраняет U+00A0, поэтому шаг с неразрывным пробелом в отступе пропадал из `stepCount` и
      outline давал 0 мутантов вместо одного — теперь NBSP в отступе не теряется. Регрессия: 12 случаев
      (IOException/AssertionError в `@Before` → ERROR; падение шага → kill; одна ячейка с `\n` в соседней
      колонке; NBSP-отступ).
    - **`CrapGate`, sourcefilename ≠ имя файла (F4), уникальность лямбд (F5).** При `debug=false` класс
      `Selection` из `Selectors.java` давал пустой/несовпадающий `sourcefilename`, `changed` находил 0 методов и
      молча проходил, хотя `all` выявлял CRAP 12. Теперь имя исходника выводится из имени класса, метод
      анализируется. Две лямбды `Selection#rules::lambda` отображались одним именем, и единственная запись
      allowlist освобождала обе — теперь уникальность проверяется и по имени, принятому из allowlist.
      Регрессия: 8 случаев.
    - **`gauntlet.gradle`, regex поиска типов (F3).** `@Deprecated final class StandardPrices` в `Prices.java`:
      Checkstyle проходит, `mutationGate` в режиме `changed` находил 0 целей и проходил, а `all` выявлял двух
      выживших мутантов. Regex пропускал объявление с аннотацией на той же строке — теперь привязка исходника к
      типам, которые он действительно объявляет, учитывает аннотации на строке объявления. Регрессия: 15 случаев
      (аннотация на строке, `non-sealed`, комментарий/Javadoc/строка-литерал/вложенный/record-параметр — не тип).
    - **`stop_gate`, закоммиченный rename (F6), вложенные сборки (F7), кэш/удалённый файл (F13).** Перенос класса
      `core` → `adapter`, закоммиченный до Stop, запускал только `adapter` и кэшировал успех (проверка `core`
      падала) — теперь оба пути берутся из `git diff --name-status -M`. При `module=core,core/adapter` изменение
      внутри `core/adapter` запускало только родительский `core` (первый совпавший префикс зависел от порядка) —
      теперь выбирается самый длинный префикс. Время отчёта второго модуля сравнивалось с временем лога первого
      и сбрасывало кэш собственного прогона — теперь возраст отчётов сравнивается по модулю
      (`module_report_dirs`); удалённый отслеживаемый `build.gradle` выпадал из набора путей Git и запуск
      пропускался — теперь `existing` сверяется с индексом и HEAD. Регрессии в `selftest.py`: +42 проверки
      (rename, вложенные сборки в обоих порядках, per-module кэш, удалённый файл).
    - **`install.sh`, идентификация команды (F8).** При слиянии `PreToolUse` пользовательская команда
      `sha256sum …/gauntlet/hooks/guard.py` заменялась на запуск guard (поиск узнавал имя скрипта в любом
      аргументе); в общей группе `SubagentStop` переписывался `matcher` всей группы, и пользовательский хук
      переставал запускаться для `reviewer`. Теперь `gkey` узнаёт саму команду запуска (интерпретатор + первый
      операнд-скрипт `gauntlet/hooks/X.py`, не флаг/inline-код), а `matcher` трогается только когда все хуки в
      группе gauntlet'овские. Регрессия: 19 случаев (чужой `sha256sum`/`python3 -c`, смешанная группа,
      идемпотентность, масштабирование таймаута).
    - **`IntegrityCheck`, параметр замыкания (F9).** В `tasks.named('jar')` формы `it.enabled = false` и
      `archive -> archive.enabled = false` давали B1, хотя Gradle подтверждал, что отключён только `jar`. Теперь
      `receiverIsHarmless` принимает `it` и именованный параметр замыкания, если он совпадает с единственным
      параметром опенера (`closureParam`); `test.enabled` и чужое имя по-прежнему B1. Регрессия: 17 случаев.
    - **guard, cd в подоболочке (F10), argv echo/python -c (F14).** На ветке `fix/feature` переход в соседнее
      worktree `main` внутри подоболочки `( cd … && git status )` блокировал последующий push своей ветки из
      родительской оболочки (cwd утекал) — теперь `human_only`/`command_violation` ведут стек cwd для `( )`/
      `$( )`, реальный `cd` в базовую ветку по-прежнему блокирует push. `subprocess.run(['echo', 'example; git
      rebase'])` только печатает текст, но хук склеивал argv и повторно разбирал его как shell — теперь каждый
      элемент экранируется (`shlex.quote`), данные не становятся командой (реальный `git push --force`/`gh pr
      merge` в argv по-прежнему блокируется). Регрессии в `selftest.py`: +12 сценариев × 3 раскладки = +36.
    - **Сборщик бандла, распаковщик нужной версии (F12, §8.4 инструкции).** Скрипт §8.4 брал текст распаковщика
      из прежнего бандла: при пересборке с новым побайтным форматом старый распаковщик добавлял LF, и все 30
      файлов расходились с манифестом на байт. Теперь сборщик вкладывает в заголовок канонический распаковщик
      своей версии (из прежнего бандла берутся только описание и список изменений) и сам сверяет round-trip
      побайтно, отвергая рассинхрон формата, пустой файл и 0/1/2 завершающих LF. Регрессия: 14 случаев
      (пересборка со старым заголовком → 30/30 побайтно; старый распаковщик на том же бандле → +1 байт/файл;
      пустой/0/1/2 LF/nested; встроенный guard отвергает LF-добавляющий распаковщик).
    - Регрессии: guard F10/F14 +12 × 3 = +36 и `stop_gate` F6/F7/F13 +42; целевые harness'ы `GherkinMutator` (12),
      `CrapGate` (8), `IntegrityCheck` (17), `stop_gate` (8), `install.sh` (19), guard (17), сборщик (14),
      regex PIT (15) — 110/110. Итого 892 → 970 проверок самопроверки. README набора обновлён (счётчик 970,
      раздел 8 — покрытие второго раунда Codex).

16. **Инструменты, хуки и установка — третий раунд ревью Codex.** Все находки на `c76e7b4` подтверждены и закрыты;
    пороги и правила гейтов не ослаблены.
    - **`GherkinMutator`/`gherkinMutantsRun`: ID и этап падения.** После сохранения outline Cucumber при коротком
      naming давал всем мутантам одинаковые `Example #1.1`, поэтому вердикт был `not executed`. Задача теперь задаёт
      `cucumber.junit-platform.naming-strategy=long`. Kill засчитывается только при assertion с положительным кадром
      шага Cucumber; отсутствие hook-кадров в `@Before` не считается доказательством шага. Поддержан Truth
      `ComparisonFailureWithFacts`. Undefined распознаётся по `UndefinedStepException`, а не по любому тексту
      `is undefined` в сообщении инфраструктурной ошибки. NBSP обрабатывается также в `Scenario Outline`/`Examples`.
    - **PIT/CRAP: объявленные типы и пакеты.** Regex не видел скобку внутри аннотации, отступ и Unicode-имя; индекс
      CRAP смешивал `service`/`service.v2` и nested/top-level `Legacy`. Лексер теперь маскирует комментарии и
      литералы, учитывает глубину скобок и Java-идентификаторы, индексирует только top-level типы. CRAP при
      `debug=false` сопоставляет исходник по точному каталогу пакета и внешнему типу.
    - **`install.sh`: полный путь и matcher.** `legacy-gauntlet/hooks/guard.py` больше не принимается за штатный
      скрипт. Если штатный хук делит смешанную группу с пользовательскими и matcher отличается, он переносится в
      отдельную группу с эталонным matcher; пользовательская широкая группа сохраняется, повторная установка
      идемпотентна.
    - **`IntegrityCheck`: typed closure.** Разрешены `final Jar archive ->` на строке опенера и `Jar archive ->`
      на следующей строке внутри безобидной задачи; отключение `test` остаётся B1.
    - **guard: worktree и argv.** Git-ветка определяется по `event.cwd`, а не по дереву `CLAUDE_PROJECT_DIR`, когда
      они различаются. После найденной программы `python -c` оставшиеся аргументы, включая `-e 'git rebase'`,
      считаются данными argv; повторные `-e` Perl по-прежнему разбираются как код.
    - **Stop-gate: возврат к HEAD.** Начальный dirty-список объединён с текущими/закоммиченными путями. Если файл,
      изменённый до сессии, за сессию вернули к HEAD, он не исчезает из проверки вместе с записью `git status`.
    - **Проверки:** `selftest.py` 970 → 985; Java/XML harness 27/27, installer 14/14. Реальные Gradle 8.14.3/JDK 21:
      PIT 4/4 для `StandardPrices` и `Тариф`; CRAP 5 методов при `debug=false`, оба сложных родительских метода
      падают; Cucumber 8.0.1 и 7.23.0 — 12/12 kill (включая NBSP), `@Before` → errors, контрольный survivor и
      `IOException("Database URL is undefined")` проверены отдельно. Бандл пересобран с round-trip 30/30.

17. **Changed-scope, установка и классификация — четвёртый раунд ревью Codex.** Пять P2 и один P3 на `426f9ff`
    подтверждены и закрыты; пороги и правила не ослаблены.
    - **PIT/CRAP: объявленный пакет и типы.** Каталог исходника больше не определяет FQCN: читается `package`.
      Для прочитанного файла цели строятся только из объявленных top-level типов, без добавления имени файла.
      Класс `Prices` из `legacy/` с `package …domain` проверяется; чужой `Rules` из неизменённого `LegacyTypes.java`
      не включается. CRAP при `debug=false` больше не подставляет имя класса как имя файла, если ни один changed-
      исходник его не объявляет.
    - **`install.sh`: корневой одиночный вызов.** Управляются только `gauntlet/hooks/X` в корне проекта и простая
      команда интерпретатора. `tools/gauntlet/hooks/guard.py` не считается штатным; составная команда с `&&`,
      pipe или redirect остаётся пользовательской целиком, включая аудитор.
    - **Truth `isTrue()`.** `AssertionErrorWithFacts` добавлен к assertion-типам наряду с
      `ComparisonFailureWithFacts`: падение булевой проверки в шаге — kill, не error.
    - **Guard: границы Python-приложения.** После скрипта, `-` или `-m MODULE` аргументы не разбираются как
      inline-код. Опции интерпретатора со значениями обрабатываются отдельно, поэтому `-W ignore -c …` не скрывает
      настоящий код; `python3 docsearch.py -e 'git rebase'` и `python3 -m docsearch -e …` разрешены.
    - **`IntegrityCheck`: комментарий после `{`.** Однострочный `// comment` удаляется только из хвоста опенера
      перед поиском closure-параметра на следующей строке; `test.enabled = false` остаётся B1.
    - **Проверки:** selftest 985 → 994; Java/XML 32/32, installer 16/16. Реальные PIT: `domain.Prices` найден,
      `CurrentRules` проверен, чужой `Rules` отсутствует; CRAP: 4 метода в changed и 2 для `Rules.java`;
      Cucumber 7.23.0 + Truth `isTrue()` — 12/12 kill; Gradle-комментарий — только `jar`/`sourcesJar` выключены,
      `test` зелёный. Бандл пересобран с round-trip 30/30.

18. **Управление версиями проекта и Gauntlet при `start`.**
    - Сначала читаются манифесты, toolchain, wrapper, version catalogs, lock-файлы и существующий CI; при
      диапазонах — фактическое разрешение зависимостей read-only командой. Версии языка, сборщика,
      фреймворков и тестовых библиотек фиксируются в `project.*` с доказательствами (файл:строка/команда).
      Владельцу показывается обнаруженная таблица, а не просьба заново назвать то, что уже есть в проекте.
    - Инструменты Gauntlet выбираются по совместимости с этой матрицей, закрепляются точными версиями в
      `gauntlet.properties` (Python/JS — отдельный lock/хэши набора) и считаются проверенными только после
      реального прогона. `latest` и унаследованные версии эталона не допускаются.
    - `gate.java.version`/`gate.java.home` задают JVM инструментов отдельно от Java приложения. `gauntlet.gradle`
      применяет её к своим JavaExec/Exec и acceptance/arch/mutant Test-задачам, не меняя toolchain приложения;
      `gauntletInfo` печатает `project.*`, версии инструментов и фактический executable JVM гейта.
    - CI читает `gate.java.version` (fallback `project.java.version`), использует Gradle wrapper проекта,
      печатает `./gradlew --version` и `gauntletInfo`. Роли specifier/hardener/reviewer и правило 12 используют
      `project.*` и фактически разрешённые зависимости, а не Java 21/Spring Boot 4/JUnit 6 из эталона.
    - INSTALL больше не предписывает обновлять JUnit приложения ради Cucumber. Любое обновление языка,
      сборщика, фреймворка или зависимости приложения — отдельное решение владельца и отдельная задача/PR.
    - Проверено: selftest 994/994, пять Java-инструментов компилируются; Java 17 + Gradle 8.14.3 + JUnit
      5.12.2 + Cucumber 7.23.0 с JVM 21 гейта — 12/12 kill, манифест приложения не изменился. На втором
      проекте `gauntletInfo`/`integrityCheck` и PIT 8/8 зелёные; workflow распарсен как YAML (7 шагов), чтение версии
      CI проверено. GitHub Actions в этой среде не запускался.

19. **Повторное ревью управления версиями и граничных случаев.** Все находки на `8bf40f7` проверены и закрыты.
    - **Обычная сборка не зависит от gate-JDK.** Toolchain launcher больше не разрешается через `get()` при
      подключении скрипта: путь вычисляется только при выполнении гейта/`gauntletInfo`; `help`/`classes` проходят
      даже с отсутствующей gate-JDK 99. `Test`/`JavaExec` получают `javaLauncher`, а не конфликтующий executable.
    - **CI сохраняет Java приложения.** Проектная и gate Java устанавливаются отдельно; wrapper получает проектную
      `JAVA_HOME`, инструменты — установленный gate JDK через `GAUNTLET_GATE_JAVA_HOME`. Контроль без target:
      проект 17/gate 21 → байткод 61 и запуск на 17; старый контроль на 21 → 65 и `UnsupportedClassVersionError` на 17.
    - **Локальный путь JDK вне git.** Используются `GAUNTLET_GATE_JAVA_HOME` или `-Pgauntlet.gateJavaHome`;
      tracked `gate.java.home` удалён из шаблона и игнорируется, поэтому чужой путь не ломает CI/другой checkout.
    - **Installer: полная известная команда и обновления файлов.** `./gauntlet/hooks/…` нормализуется; принимаются
      только известные аргументы stop/guard/session. Перенос строки, `;` в конце значения, `&&`, pipe, redirect и
      неизвестные аргументы оставляют команду пользовательской. Изменённые штатные роли/workflow не перезаписывают
      существующие: новая версия создаётся как `*.gauntlet.new` для ручного слияния, входные копии не теряют данные.
    - **Кодировка и область CRAP.** PIT и CRAP читают исходники в `JavaCompile.options.encoding`; CRAP принимает
      `--encoding`, а ошибка чтения — видимый сбой, не зелёный пропуск. Физический fallback по пути удалён: класс
      `legacy.Prices` из другого source root не включается, если changed-файл объявляет `domain.Prices`.
    - **Граничные случаи.** Standalone `//` между `{` и closure-параметром пропускается; reviewer может читать
      `python3 docsearch.py -e price`, потому что argv после скрипта не считается записью. Комментарий в
      `gauntlet.properties` больше не предписывает обновлять JUnit приложения.
    - **Проверки:** selftest 994 → 997; Java/XML 35/35; installer 20/20; реальные split-JVM и encoding сценарии
      выше; `archTest` с launcher 17/21 зелёный; standalone-comment Gradle — только packaging выключен; бандл
      round-trip 30/30. Workflow — 10 шагов, YAML корректен; GitHub Actions в этой среде не запускался.

20. **Ревью `166287c` и независимое ревью набора.** Семь находок последнего раунда (одна P1, шесть P2) и
    граничный случай воспроизведены на `166287c` (Gradle 8.14.3, JDK 21 и 25) и закрыты; независимое ревью добавило
    дефекты, которых не было ни в одном раунде. Регрессии впервые лежат в репозитории (`tests/`), а не в разовом стенде.
    - **CI: отсутствующий модуль проходил зелёным (P1, регрессия `166287c`).** В шаге прогона `cd "$dir"` стоял
      внутри `( … ) || status=1`, где errexit выключен: при `module=missing-module` и рабочем wrapper в корне
      три команды выполнялись в корневом проекте под заголовком модуля, шаг возвращал 0. Теперь
      `cd -- "$dir" || exit 1` с `::error::`; план читается через fd 3 (wrapper не съедает stdin и не скрывает
      остальные модули); пустой план — красный.
    - **CI: версии JVM по модулям и `PATH` (P2 ×2).** Версии читались один раз из общего файла, оверлей
      `config/<module>/gauntlet.properties` игнорировался; после второго `setup-java` в начале `PATH` стоял gate-JDK,
      и задача с `commandLine 'java', …` запускала приложение на нём. Теперь версии разрешаются для каждого модуля
      по правилам наложения Gradle (ключ оверлея побеждает даже с пустым значением), все нужные JDK ставит один шаг
      `setup-java` (`JAVA_HOME_<major>_<ARCH>`), а сборка получает свои `JAVA_HOME`, `GAUNTLET_GATE_JAVA_HOME` и
      `PATH="$JAVA_HOME/bin:$PATH"`. Значения раннера приходят в скрипты через `env:`, без `${{ }}` в тексте shell.
    - **Gate-JVM по версии и проектный `Test.executable` (P2).** Проект с
      `tasks.withType(Test) { executable = '…/jdk17/bin/java' }` и `gate.java.version=21` падал до первого теста
      («Toolchain from `executable` property does not match toolchain from `javaLauncher` property»). Собственные
      задачи гейта теперь выставляют `executable` по gate-launcher'у в `doFirst` — лениво, как и прежде.
    - **Кодировка из `options.compilerArgs` (P2) и строгое чтение.** `-encoding ISO-8859-1` в `compilerArgs` не
      учитывался: в `changed` PIT находил 0 целей и проходил, CRAP падал с «cannot read <отчёт>». Теперь кодировка —
      последний `-encoding` аргументов компилятора (так его читает javac), затем `options.encoding`; изменённый
      исходник, не декодируемый в ней, — ошибка `gauntletScope` с именами файлов (javac отвергает такие файлы, поэтому
      на компилирующемся проекте это всегда расхождение кодировки). PIT раньше читал с заменой символов.
    - **Страховка области `changed` (независимое ревью).** Область выводит типы разбором исходников; за четыре
      раунда в этом разборе нашли шесть пропусков. Теперь перед PIT и CRAP каждый выведенный тип обязан существовать
      как `<пакет>/<Имя>.class`; имя без класса — ошибка, а не «No mutations found» и зелёный гейт. Найденный этим
      случай: `class Tarifé` (Unicode-escape в имени) на `166287c` давал `mutationGate` BUILD SUCCESSFUL в
      `changed` при четырёх мутантах в `all`.
    - **CRAP: два `Rules.java` одного объявленного пакета (P2).** Индекс «пакет + имя файла» затирал типы первого
      файла вторым: при `debug=false` `changed` видел 2 метода и проходил, `all` — 4 и падал на CRAP 12. Индекс
      объединяется. Обратный случай с debug-информацией: класс, не объявленный изменённым файлом, исключается
      только когда его объявляет неизменённый одноимённый файл другого корня (`--sources`); молчание разбора
      класс не исключает. Нечитаемый изменённый исходник — ошибка с именем исходника.
    - **`IntegrityCheck` и не-UTF-8 исходники (независимое ревью).** `Files.readAllLines(…, UTF_8)` завершал всю
      проверку `MalformedInputException` и exit 2 на первом же ISO-8859-1 символе — проект, для которого прошлый
      раунд чинил PIT/CRAP, не проходил `integrityCheck` вовсе. Чтение теперь нестрогое, Java-исходники читаются в
      кодировке проекта (`--encoding`); PMD и CPD получают ту же кодировку.
    - **`IntegrityCheck`: `/* … */` перед параметром замыкания (граничный случай).** Блочный комментарий между `{`
      и `Jar archive ->` (на своей строке, на нескольких, на строке скобки, в однострочном блоке) давал ложный B1;
      комментарии снимаются перед поиском параметра. Параметр, написанный только внутри комментария, параметром
      не считается; отключение `test` внутри такого блока — по-прежнему B1.
    - **Установщик затирал второй Stop-хук (P2).** `stop_gate.py --task integrationTest --timeout 1200` рядом со
      штатным `--task gauntletFast` после установки тоже вызывал `gauntletFast`. Ключ хука — скрипт и назначение
      (`--task`), поэтому пользовательская задача сохраняется вместе со своим таймаутом; понимается `--opt=value`.
    - **Stop-хук: `buildSrc` и вывод при таймауте.** `buildSrc` добавлен в отслеживаемые пути: правка только
      build-логики, которую `IntegrityCheck` сканирует, раньше не запускала гейт (заметка ревью Kimi, дважды
      отложенная). При таймауте Gradle частичный вывод терялся (на POSIX он приходит как bytes) — теперь агент
      видит, до чего дошёл прогон.
    - **`GherkinMutator`: стадия вместо списка типов исключений (независимое ревью).** С третьего раунда kill
      требовал тип исключения из зашитого списка; два раунда подряд список дополняли типами Google Truth. Список
      не может быть полным: `DataTable.diff` самого Cucumber бросает `TableDiffException`, Mockito —
      `WantedButNotInvoked`, WireMock — `VerificationException`, Awaitility — `ConditionTimeoutException`. На
      `166287c` оба мутанта фичи с табличной проверкой в `Then` падали в шаге (кадр `✽.` в трассе), а гейт сообщал
      `0 killed, 2 error(s)` и валил сборку; на 4.2 та же фича проходила. Теперь kill — падение с кадром шага
      Cucumber при любом типе исключения; `<failure>` и `<error>` судятся одинаково; падение без кадра шага (хук,
      фикстура, контекст), skipped и отсутствие результата — по-прежнему ошибка. Kill не-assertion исключением
      считается отдельно в строке итога.
    - **`GherkinMutator`: контрольные сценарии (независимое ревью).** Мутант, упавший не из-за изменённого
      значения, а из-за стенда, считался убитым. Воспроизведено на `166287c`: сценарий B опирается на состояние,
      которое оставляет сценарий A из другой, неизменённой фичи; в `scope=changed` в прогон мутантов попадают
      только мутанты B, каждый падает в `When` на отсутствующем предусловии — `2 killed`, `Gherkin mutation: OK`,
      BUILD SUCCESSFUL, хотя `Then` у B пустой и в исправном стенде его мутант выживает. Теперь на каждую
      мутируемую строку «Примеров» генерируется контроль `cN.feature` — та же отрисовка без изменений, в том же
      прогоне; контроль обязан пройти, иначе вердикт красный с объяснением. Контроль ловит и стенд, упавший
      целиком (фикстура в `@Before`), и ошибку самого генератора. Мутант повторяющегося заголовка «Примеров»
      менял первую одноимённую колонку вместо своей — исправлено.
    - **guard: сокращения длинных опций и конфигурация git (независимое ревью).** git принимает любой однозначный
      префикс длинной опции; ревизия закрыла это только для `--no-verify`. На `166287c` хук разрешал, а git 2.43
      выполнял: `commit --amen` (amend), `push --mirro`, `push --al`, `push --branches`, `branch --forc`,
      `branch --delet`, `switch --force-creat`, кластеры `checkout -qB`/`-Bname`; глобальная опция со значением
      прятала подкоманду (`git --namespace x commit --amend`); `core.hooksPath` ловился только у `commit` и только
      через `-c` — `git -c core.hooksPath=/dev/null push` и постоянное `git config core.hooksPath /dev/null`
      проходили; алиас (`git config alias.fp 'push --force'`) прятал любую human-only команду. Всё это закрыто
      одним помощником `long_opt` и разбором `git config` (чтение и `--unset` разрешены). Через `gh` можно было
      выключить саму проверку «которую нельзя обойти»: `gh workflow disable`, не-GET `gh api` к защите ветки,
      rulesets и разрешениям Actions — теперь human-only. Сняты ложные блокировки, где значение опции принималось
      за кластер флагов: `commit -uno`, `branch --sort -committerdate`, `branch --contains HEAD` у ревьюера;
      сообщение коммита `-m "--amend"` — не опция. `permissions.deny` дополнен 10 префиксными формами
      (`git config core.hooksPath` в deny не внесён: префикс закрыл бы и чтение, запись отклоняет guard).
      Самопроверка: 997 → 1429 (+144 на раскладку: запреты с парными разрешающими контролями).
    - **guard: оболочки, обёртки и вложенный shell-код (независимое ревью и проверка исторических находок).**
      Правила применялись к inline-коду только после отдельного слова `-c`. `bash -lc '…'`, `sh -ec`, `bash -xc`,
      `dash -c`, `ksh -c` хук не разбирал вовсе, `bash -euo pipefail -c` закрыл `203543a` и снова открыл `426f9ff` —
      и не только для human-only команд. На `166287c` хук разрешал: `bash -lc 'rm -rf gauntlet'`,
      `bash -lc 'echo x > gauntlet/config/gauntlet.properties'`, `dash -c 'rm -f .claude/settings.json'`; ревьюеру —
      `bash -lc 'git commit -m x'` и запись в файл; hardener'у — запись в `src/main`. Обёртка узнавалась по точной
      строке и без опций со значением: `/usr/bin/env rm -rf gauntlet`, `/usr/bin/sudo …`, `nice -n 10 …`,
      `timeout -s KILL 5 …`, `xargs -n 1 …`, `setsid …` проходили; так же `su -c`, `find … -exec sh -c`, `eval`,
      `echo 'rm -rf gauntlet' | bash` и `echo "$(rm -rf gauntlet)"` — для правил путей. Теперь оболочки (`bash`, `sh`,
      `zsh`, `dash`, `ksh`) разбираются по своей грамматике опций (командная строка `-c` — первый операнд после всех
      опций), обёртка узнаётся по имени программы и знает свои опции со значением, `env -S` — в любом написании
      (слитно, в кластере, сокращённо), а вложенный shell-код — нагрузка другой оболочки, текст, поданный в оболочку
      через pipe, тело подстановки — судится теми же правилами путей, ролей и human-only, что и сама команда.
      Поэтому же снята ложная блокировка: чтение через обёртку (`bash -c 'grep … gauntlet/config/…'`) больше не
      отклоняется за одно упоминание пути. Конвейер: нагрузка ищется во всём тексте слева от pipe (команда перед
      `echo`, фильтр между, `|&`, `if … fi`); подстановка: свой контекст кавычек на каждом уровне вложенности,
      шаблон `case`, строки `$'…'`, вложенные обратные кавычки. Самопроверка: 1429 → 1708 (+93 на раскладку).
    - **guard: чтение командной строки (сверка с настоящим bash).** Хук читал команду не так, как оболочка, и
      это открывало обходы самыми обычными формами — на `166287c` и во всех предыдущих коммитах ветки. Апостроф
      в комментарии или в теле heredoc открывал «кавычку» до конца команды: `# don't forget` и следующей строкой
      `git push --force origin main` проходил, как и `rm -rf gauntlet; echo 'done'` после такого комментария.
      Перенос строки через `\` рвал команду: `cp src/main/java/A.java \` + `gauntlet/config/A.java` и
      `sed -i … \` + `.claude/settings.json` проходили. `<<` в строке или в арифметике
      (`git commit -m "fix: 1 << shift"`, `$((1<<2))`) принимался за heredoc и прятал все строки после себя.
      Программа, поданная оболочке или интерпретатору через heredoc, here-string или pipe (`bash <<'EOF'`,
      `python3 - <<'EOF'`, `bash <<< '…'`, `echo '…' | python3`), не судилась вовсе, как и подстановка в теле
      heredoc с некавыченным разделителем. Обратная сторона: сообщение коммита из heredoc со строкой
      `git push --force is forbidden` отклонялось. Теперь команда сначала читается одним проходом (`shell_code`):
      комментарии убираются, строки с `\` склеиваются, тело heredoc выносится из командной строки и судится как
      программа того, кто его читает (для `cat` и `tee` это данные), `<<<` — тоже stdin, а не аргумент, шаблон
      `case` получает парную скобку и не закрывает подоболочку. Чтение сверено с настоящим bash на 119 командах
      с маркерами «исполнится» и «данные»: на `166287c` расходились 35, осталась одна — функция-обёртка,
      определённая в той же команде. Попутно: скрипт `sed`, программа `awk` и условия `find` — не пути (specifier
      и hardener не могли править свои файлы через `sed -i 's/a/b/'`); `find … -exec sed -i`, `-exec perl -i` и
      `-fprint` считаются записью (`find gauntlet -type f -exec sed -i … {} +` проходил); путь в соседнем worktree
      того же репозитория защищён как свой; кластеры флагов интерпретаторов (`python3 -Bc`, `perl -we`,
      `node -pe`, несколько `-e`), argv-вызовы `run([...])`, `execvp('git', [...])`, `spawnSync('git', [...])` и
      вызовы с программой и аргументами отдельными строками (`system("git", "push", "--force")` в perl и ruby,
      `os.execlp('git', 'git', …)`) разбираются. Самопроверка: 1708 → 2089 (+127 на раскладку).
    - **guard: что команда делает (ревью переблокировок, 18 находок).** Два обхода обычной формой и десяток
      ложных отказов с одной причиной: хук судил слова, а не действие. (1) Цель `cd`, которую он не умел
      вычислить, склеивалась с текущим каталогом как текст: после `cd "$(git rev-parse --show-toplevel)"`,
      `cd "$CLAUDE_PROJECT_DIR"` или `cd -` все пути считались от несуществующего каталога — запись в
      `gauntlet/config/gauntlet.properties` и `.claude/settings.json` проходила, а hardener и specifier получали
      отказ в собственной зоне. Каталог теперь вычисляется (`~`, `$HOME`, `$PWD`, `$CLAUDE_PROJECT_DIR`, корень
      git, также без кавычек); после `cd -`, `popd` и неизвестной цели команда судится по всем каталогам, где она
      уже была, и по корню проекта. (2) Перенаправление считалось аргументом: `git push origin 2>&1` на базовой
      ветке проходил (`2>` — «refspec»), `echo '…' | bash 2>&1` не считался оболочкой, читающей программу, а
      `git config core.hooksPath 2>/dev/null` отклонялся как запись. Перенаправления и here-string убираются из
      аргументов до правил; `&` в `2>&1` больше не делит команду. (3) `gh api` судится по адресу и методу, для
      GraphQL — по имени мутации: слова `merge`, `/protection`, `ruleset` в ответе ревьюеру или в `--jq` больше не
      отказ (ответ в треде ревью — порядок, который набор сам предписывает). (4) Текстовое сопоставление смотрит
      на оператор, который пишет: `git pull && cat gauntlet/config/…`, `rm -rf build; ./gradlew gauntlet || echo
      gauntlet failed`, `tee /tmp/gauntlet.log` разрешены; `gauntlet.log` — не набор. (5) Чтения ревьюера:
      `git branch --all`/`--remotes`/`--verbose`, `git tag --contains HEAD`, `unzip -l`, `tar tf`, `tee` и `mkdir` вне
      проекта, сравнение в `(( … ))` — не перенаправление. (6) У `cp`, `rsync`, `ln`, `tar`, `unzip` судится то, что
      пишется: копирование конфига из набора наружу разрешено, распаковка в корень проекта отклоняется;
      `git restore --staged` и `git reset <путь>` трогают только индекс; `--no-verify` как значение `--grep` — не
      опция; `git branch -u<upstream>` — не кластер флагов. (7) Текст слева от pipe в оболочку берётся из того же
      конвейера (шаблон `grep` из соседней команды — не программа), многострочная нагрузка `bash -lc '…'` судится
      как однострочная. Сверка до и после на 1884 командах двух корпусов ревьюеров: 109 отказов снято, ни одного
      нового. Самопроверка: 2089 → 2353 (+88 на раскладку).
    - **Независимое ревью правок этой ревизии (второй заход, 30 находок по инструментам, Gradle-скрипту и CI).**
      Ревью нашло дефекты и в правках самой ветки — это главное: `IntegrityCheck` прятал `test.enabled = false` за
      выдуманным параметром замыкания (dollar-slashy строка, вложенный комментарий Kotlin); `CrapGate` выкидывал
      изменённый класс второго корня; `gauntlet.gradle` предпочитал `-encoding` полю `options.encoding`, вычислял
      аргументы компилятора при конфигурации (обычный `gradle build` падал на ленивом провайдере), требовал классы
      от исключённого из компиляции исходника и ломался на `javaLauncher`, заданном проектом позже набора;
      `GherkinMutator` засчитывал kill строке, которую нельзя повторить на одном стенде (контроль шёл только до
      мутантов), и падению, в котором ни одно step-определение не выполнилось; CI сливал `21` и `21.0.2` в один
      JDK и не понимал `17-ea`. Всё исправлено; заодно — старые дефекты того же ревью: одиночный CR и
      Unicode-escape прятали тип от области `changed`, второй корень main source set не видел ни один гейт,
      `module-info.java` валил Checkstyle, без `git` не конфигурировался `gradle test`, `failFast` проекта обрывал
      прогон мутантов, правка glue-кода не мутировала ни одной фичи, эмодзи в ячейке рвали суррогатную пару,
      аннотации с пакетом и `tasks.jar { … }` в Kotlin DSL, байт не-UTF-8 в скрипте сборки, CI — `1.8`,
      `key: value`, модуль с пробелом, `setup-java@v5`; `install.sh` больше не принимает за штатный хук команду с
      оператором, приклеенным к значению опции (`--timeout 3300&&./audit`, остаток R5-4a на `166287c`).
      Первый прогон CI репозитория нашёл ещё один: блокировка каталога `build/` писала PID через `ProcessHandle`
      (Java 9+), а скрипт исполняется в JVM Gradle, то есть на JDK проекта — проект на Java 8 падал на первой
      задаче; PID теперь берётся из `ManagementFactory`.
      Подробно — в шапке бандла, в `docs/decisions.md`; сводка аудита всех раундов — `docs/review-audit.md`.
      Самопроверка хуков: 2353 → 2365 (разделители `gauntlet.properties`).
    - **Ревью головы PR (`ef495ea`–`65c03da`: Kimi, Codex, Grok, Qwen; 14 находок).** 11 исправлены, у
      каждого — проверка, которая падает на `65c03da`.
      - JVM гейтов. Плагин или init-скрипт, читающий launcher'ы JVM-задач после оценки проекта (так делает
        модельный билдер IDE), делал назначение набора невозможным: `javaLauncher is final` валил конфигурацию
        любой сборки. `gate.java.version=21.0.2` валил её через `JavaLanguageVersion`, даже при
        `GAUNTLET_GATE_JAVA_HOME`. Теперь launcher гейта назначается при создании задачи и ещё раз после оценки
        проектов, отказ Gradle перехвачен, а задача гейта при старте сверяет свою JVM и называет причину.
        Toolchain запрашивается по major и не запрашивается при `GAUNTLET_GATE_JAVA_HOME`. Путь через эту
        переменную впервые исполнен на настоящем Gradle.
      - guard: `$'…'` раскодируется, как в bash. До этого проходили `bash -c $'git push --force …'`,
        `$'git' push` и `rm -rf $'gauntlet'` — и на `166287c` тоже, кроме записи первой командой `bash -c $'…'` или
        после `\n` в нём: её пропускать начал `4642be0`. Код perl в кавычках судится в том виде, как написан.
        ``perl -e '`rm -rf gauntlet`'`` — регресс ветки (`90bf5d1`); `system("…")`, `qx(…)`, `open(F, ">", …)`
        проходили и на `166287c`.
      - `GherkinMutator`: transformer с не-ASCII именем находится. Мутант с падением и успехом (повторный
        прогон, retry) — ошибка, а не kill; такой контроль — сломанный.
      - `changed`: удалённый или переименованный glue-файл мутирует все фичи.
      - Регрессионный набор: JDK — только с `javac`. `--gradle` без Gradle и пустая выборка `-k` завершаются
        ненулевым кодом. Таймаут фальшивого Gradle в самопроверке — 5 с вместо 1.

      Оставлено намеренно: правила B1–B5 читают и строки скрипта сборки. Строкой в Groovy задают само свойство
      (`test['ignoreFailures'] = true`), так что это перестраховка, а не обход. Самопроверка хуков: 2365 → 2431.
    - **Повторное ревью головы `2c1cd0b` (Codex, Kimi; 8 находок).** Семь подтверждены, одна (Kimi P1) зависит
      от окружения. Исправлены все, у каждого исправления — регрессия, которая падает на `2c1cd0b`.
      - `GherkinMutator`, повторные попытки (плагин test-retry, `reports.junitXml.mergeReruns`). Контроль,
        упавший и прошедший на повторе, в объединённом `testcase` (`<flakyFailure>`) считался прошедшим. Из двух
        падений мутанта оставалось первое, и вердикт зависел от порядка попыток. Теперь каждая попытка судится
        правилами одиночного прогона, разные вердикты — ошибка.
      - `GherkinMutator`, transformer. Он искался по исходникам в UTF-8 и по имени «Файл.java#метод»: исходник в
        UTF-16LE и сборка без debug-информации давали ложный kill, однофамилец в другом пакете — ложную ошибку.
        Теперь transformer узнаётся по скомпилированному glue на classpath прогона мутантов — по классу и методу,
        как его узнаёт Cucumber. Кадр стека разбирается и с пробелами в имени (Kotlin).
      - Запятая в пути. `Скидка, рубли.feature`, `Ledger,Copy.java` и каталог `Acme, Inc` давали 0 мутантов,
        «PMD: OK», «DRY gate: OK» и PIT без мутантов. Теперь:
        - пути берутся из `git -z`, списки уходят файлом через NUL;
        - PMD и CPD получают пути позиционно, `cucumber.features` — относительно проекта;
        - PIT в таком каталоге называет причину.
      - JVM гейтов:
        - launcher, закреплённый проектом в `afterEvaluate` и прочитанный слушателем `projectsEvaluated`
          (init-скрипт, IDE), оставался JVM проекта — набор назначает свой и после `afterEvaluate`;
        - после смены JVM гейта задача шла UP-TO-DATE — запрошенная JVM теперь вход задачи;
        - гейт ниже Java 17 назван сразу.
      - ArchUnit-тест набора был кодом Java 16, и проект на Java 8 или 11 его не компилировал. Теперь это код
        Java 8. `architecture.properties` — вход `archTest`.
      - guard:
        - шаблон поиска perl — данные: ``perl -ne 'print if /`/'`` читает, слитный `perl '-esystem(...)'` —
          отказ;
        - `acceptance.features` с `./` или `/` на конце — тот же каталог и в Gradle, и в хуках.

      Независимое ревью сведённого диффа нашло в самих исправлениях 12 дефектов. Главный: компиляция теста набора
      JDK гейта ломала обычные сборки, и её заменил код Java 8. Все 12 исправлены. Самопроверка хуков: 2431 → 2536.
    - **Ревью головы `2b5ccf7` (Codex, Kimi, Grok, Qwen; 13 находок).** Kimi новых замечаний не нашёл. Решение по
      каждой находке принято по правилу остановки: исправляется ложный зелёный в документированной конфигурации и
      ложный красный на обычном проекте без обходного пути. Остальное записано в ограничения с причиной
      (`docs/decisions.md`). Исправлены три старых дефекта, все из 4.2; у каждого регрессия падает на `2b5ccf7`.
      - guard, цель перенаправления (Grok, шире заявленного). Цель судилась по тексту, кавычки снимались только по
        краям, и мимо хука в набор писали `> 'gauntlet'/config/…`, `> gaunt\let/…`,
        `> "$CLAUDE_PROJECT_DIR"/gauntlet/…` и глоб `> gauntle?/…`. Операторы `>&файл` и `>|` хук не видел вовсе.
        Теперь цель — слово, которое из неё делает bash. Сверка с настоящим bash: 24 формы, прежнее чтение
        пропускало 22. Заодно закрыт старый пробел: `&` после экранированного `\>` хук считал частью `>&`, и
        `echo x \>& rm -rf gauntlet` проходил.
      - guard, `readpipe` (Qwen) — функция perl для `qx`; проходила у main и у ревьюера.
      - `IntegrityCheck` B2 (Qwen, шире заявленного). `test { exclude '**/OrdersTest*' }` не был находкой, как и
        шаблоны `filter`, `includeTest`, `includeEngines`, сеттеры тегов, категории JUnit 4 и группы TestNG.
        `exclude` и `include` — находка там, где они настраивают задачу `Test`, которую гоняет гейт. У `jar`,
        копирования, source set и зависимостей те же слова находкой не считаются.

      Записаны в ограничения: Codex C1 (transformer в версионной копии multi-release JAR), C3 и побочная находка
      к нему (glue вне `src/acceptanceTest/java`), C4 (кодировку называет `options.encoding`), awk и функции
      модулей perl, перебор perl. Не исправлены как не влияющие на вердикт в документированной конфигурации:
      C2, C5, C6, C7, предложение Grok. Самопроверка хуков: 2536 → 2623.
    - **Ревью головы `efa4c50` (Codex, Kimi, Grok, Qwen; 12 находок).** Решение — по правилу остановки, к которому
      с этого раунда добавлен третий пункт: исправляется и то, что сломал сам `efa4c50`. У каждого исправления
      регрессия падает на `efa4c50`.
      - guard (регресс `efa4c50`): `>&` с переменной (`2>&"$saved_stderr"`) судился как запись файла, и ревьюеру
        отказывалось. Теперь `>&` со словом, которое хук не может вычислить, — дескриптор.
      - `gherkinMutation` (Codex 1): параллельный Cucumber проекта или `cucumber.execution.order=random` ставили оба
        контроля строки раньше мутанта, и изношенный стенд давал kill. `gherkinMutantsRun` идёт в одном JVM, по
        одному сценарию, в порядке имён; приёмка проекта сохраняет свой режим.
      - `gherkinMutation` (Codex 2): перевод строки в тексте шага прятал номер строки кадра Cucumber, и падение
        раньше первого использования колонки считалось kill.
      - Хуки (Codex 3, шире заявленного): с `module=./core` Stop-хук не запускал Gradle, guard не защищал
        спецификацию модуля от main и отказывал specifier'у и hardener'у. Хуки читают `module`, как CI.
      - `IntegrityCheck` B2 (регрессы `efa4c50`: Codex 4, Codex P3, Grok G3): новые имена выбора тестов блокировали
        независимые `smokeTest` и `componentTest`, чтение `includes` и `testTask` любого набора — находка. Теперь
        находка везде, кроме задачи `Test`, которую скрипт называет и гейт не запускает; `includes`/`excludes` — когда
        их пишут; `testTask` — в наборе `test`. Заодно (Grok G1) видны `configureEach() { }`, `test.doFirst { }` и
        `exclude` внутри `if`/`else`/`for` блока `test`.
      - PIT (Codex 5): инкрементальный анализ держал устаревшие вердикты, и хук hardener'а пропускал выжившего. Анализ
        выключен.
      - Регрессионный набор (Kimi): сценарии идут без кэша сборки и кэша конфигурации машины.

      Ревью сведённых исправлений нашло ещё восемь дефектов, все исправлены:
      - B2: набор `test`, найденный поиском (`findByName`, Kotlin `getting`, `named(переменная)`), и `if` внутри
        `suites { }` считались чужим набором; условие на имя задачи в `withType(Test)` давало ложный красный;
        запись в `excludes` через `apply`/`with`/`tap`; скорость на огромных скриптах;
      - `gherkinMutation`: место кадра узнаётся по имени файла сценария; свойства прогона мутантов идут провайдером
        аргументов JVM, последними; подтест на Cucumber 8.0.1 со случайным порядком.

      Записаны в ограничения B2: подписка `tasks['test']`, предикаты `matching { }`/`findAll { }`, условие на имя
      задачи, переменные и псевдонимы. Самопроверка хуков: 2623 → 2629.
    - **Уточнения после ответов ревьюерам (документы; код не менялся).** README набора, раздел 9: отказ на чтение
      через код интерпретатора получает не только ревьюер, но и остальные роли, когда в тексте команды назван
      защищённый путь; inline-код python, node и ruby считается записью всегда, perl — со словом записи.
      `docs/decisions.md` и `docs/review-audit.md`: регресс `bash -c $'…'` внёс `4642be0`, регресс
      ``perl -e '`rm -rf gauntlet`'`` — `90bf5d1`, а не новое чтение командной строки (`8a9650a`); правило остановки
      записано с третьим пунктом.
    - **Ревью головы `7061885` (Codex, Kimi, Grok, Qwen; 24 уникальных дефекта).** Шесть — дефекты правок прошлого
      раунда, четыре — более ранних коммитов ветки, двенадцать — из 4.2. Правило остановки уточнено: регресс
      исправляется, только если это ложный зелёный или ложный красный без обходного пути, и только ужесточением;
      где можно, судится результат при исполнении (`docs/decisions.md`). У каждого исправления регрессия падает на
      `7061885`.
      - guard (регресс f578834): после `>&` слово — файл так, как его берёт bash: `>&` и `1>&` пишут файл, и с
        переменной (ревьюер писал через `>&"$output"`), после другого дескриптора (`2>&"$saved_stderr"`) файла нет.
      - guard: команду, которую хук не может прочитать (`$( … )` глубже 32 уровней, чтение дольше 20 с,
        переполнение стека), он отклоняет — упавший или не успевший хук пропускал её.
      - `IntegrityCheck` B2 (регрессы 0b32e2d и 759b678): запись в `excludes`/`includes` со следующей строки и
        условие на чужое имя (`project.name`, `'os.name'`, переменная цикла) внутри блока задачи гейта — находка.
      - PIT (0b32e2d закрыл не все пути): история, которую задаёт проект (`historyInputLocation`,
        `historyOutputLocation`, `enableDefaultIncrementalAnalysis`), останавливает гейт; значения заморожены.
      - `gherkinMutation` (759b678 закрыл не все пути): после прогона мутантов набор сверяет форки и `-D` и падает,
        если `doFirst` проекта их перебил.
      - `gherkinMutation` (4.2): падение мутанта колонки, которую не использует ни один шаг, — ошибка, а не kill.
      - Документ метода: для порта — два контроля, до мутантов и после, в одном последовательном прогоне.

      Записаны в ограничения: ложные красные с обходным путём (локальная `def includes`, получатель у
      `useJUnitPlatform` в чужой задаче, мёртвая ветка с условием на имя), редкие формы B2 (параметр внутреннего
      `doFirst`, `case X:`, Kotlin `when` в скобках, замыкания), команды записи, которых guard не знает, корень
      исходников вне `src` для Stop-хука, история PIT мимо настроек плагина. Остальные давние — в issue.
      Самопроверка хуков: 2629 → 2650.
    - **Роли и процесс.** `specifier`: сценарий обязан исполняться сам по себе; `hardener` и `gauntlet/CLAUDE.md`:
      красный контроль — это зависимость сценария от соседнего или от стенда, а не слабое step-определение.
    - **Регрессионный набор в репозитории.** Третий раунд ревью советовал «сохранить небольшой Gradle-проект в
      повторяемой проверке самого дистрибутива»; совет остался без ответа, а цифры «Java/XML 35/35, installer
      20/20» жили в разовых стендах исполнителей. Теперь `python3 tests/run.py` распаковывает бандл скриптом из его
      шапки и проверяет манифест, побайтную пересборку сборщиком из раздела 8.4, единство ревизии в документах,
      хуки, три инструмента с собственным вердиктом (`CrapGate`, `IntegrityCheck`, `GherkinMutator`; `DryGate` и
      `PitSummary` — только сценарием полного `gauntlet` на Gradle), установщик и shell-шаги CI; `--gradle` добавляет сорок семь сценариев на
      настоящем Gradle, включая оба ложнозелёных случая выше. В CI репозитория его запускает
      `.github/workflows/kit-tests.yml` (pull request и push в `main`, `--gradle`).

### Остаток `gherkinMutation` (честно)

- glue-код, читающий имя сценария, отличает мутант от контроля по заголовку (`MUTANT`/`CONTROL`);
- исключение без стека (`writableStackTrace=false`) не несёт кадра шага: настоящий kill считается ошибкой;
- колонка, которую конвертирует Cucumber (enum, `@ParameterType`), даёт ошибку, а не kill: инструмент пока не
  подбирает вторую валидную величину колонки (как и на `166287c`, гейт здесь красный, а не зелёный);
- «Значения» считается ключевым словом «Примеров», хотя Gherkin Cucumber 7.23.0 его не знает.

### Остаток эвристики guard (честно)

guard — растяжка, а не сейф (это заявлено в наборе). Статический разбор shell не видит:
- подстановку команды, порождающую имя бинарника: `$(which git) push --force`;
- разворачивание переменной: `G=git; $G push --force`;
- закодированные payload'ы (base64 и т. п.);
- функцию оболочки, определённую в той же команде (`f() { "$@"; }; f bash <<EOF …`), и код из файла — скрипт,
  который запускает интерпретатор;
- `cd` внутри конвейера (`cd ../worktree | cat; git push`): в bash каталог не меняется, в zsh последний элемент
  конвейера исполняется в текущей оболочке; хук считает, что каталог сменился;
- конфигурацию git через переменные окружения (`GIT_CONFIG_KEY_n`, `GIT_CONFIG_PARAMETERS`, `GIT_CONFIG_GLOBAL`)
  и алиасы, уже лежащие в глобальном конфиге пользователя;
- `push.default=upstream` с push без refspec на ветке, чей upstream — базовая;
- настройки репозитория через `gh api -X PATCH repos/…`;
- команды записи, которых хук не знает: `sort -o`, `uniq`, `shuf -o`, `gzip`, `split`, `zip`, `mkfifo`,
  `javac -d`, у main и `dd of=` (список команд записи полным не бывает; закроет проверка защищённых файлов в CI);
- функции модулей perl (`perl -MFile::Copy -e 'copy(…)'`) и программу awk (`system()`, `print >`): хук знает
  встроенные слова записи perl, но не разбирает модули perl и программу awk.

`permissions.deny` тоже префиксный и обходится обёрткой (`bash -c 'git push --force'` не начинается с
`git push`). Настоящая опора для базовой ветки — GitHub branch protection, CI (`fetch-depth: 0`,
`integrityCheck`) и человек, читающий diff PR. Эти остатки не заявлены как закрытые и не маскируются.

### Где именно (по файлам)

**`gauntlet-method-universal.md`:** шапка (ревизия 4.3, дата, ссылка на бандл 4.3, блок «Ревизия 4.3»);
раздел 1.1, п. 10 (оговорка типа «дефект») и п. 26 (версии/зависимости приложения); раздел 2 (строка гейта
Gherkin-мутаций в таблице и абзац о приёмочном прогоне); раздел 8.1 (матрица
версий при `start`, CI, роли, реальный прогон); раздел 8.4 (сборщик бандла вкладывает канонический
распаковщик своей версии и сверяет round-trip побайтно — F12).

**`gauntlet-kit-bundle.md`** (встроенные файлы эталона):
- шапка: ревизия 4.3, дата; блок «Изменения против ревизии 4.2»; блоки правок Kimi, Grok, Codex (V1–V7 и
  второй раунд F1–F14, третий и четвёртый раунды) и управления версиями при `start`;
- `.claude/agents/{specifier,hardener,reviewer}.md`, `.github/workflows/gauntlet.yml`, `gauntlet/CLAUDE.md`,
  `INSTALL.md`, `config/gauntlet.properties` (обнаруженные версии проекта и отдельная JVM гейта);
- `gauntlet/tools/IntegrityCheck.java`, `CrapGate.java`, `GherkinMutator.java`, `PitSummary.java`, `DryGate.java`;
- `gauntlet/archtest/gauntlet/architecture/ArchitectureTest.java` (код Java 8);
- `gauntlet/hooks/guard.py`, `stop_gate.py`, `selftest.py` (2650 проверок в трёх раскладках);
- `gauntlet/install.sh` (обновление gauntlet-хуков при слиянии, бюджет таймаута по модулям);
- `gauntlet/gauntlet.gradle` (входы `acceptanceTest`, `mutationGate` source → compiled types);
- `gauntlet/config/crap-allowlist.txt` (пример записи с сигнатурой перегрузки);
- `.claude/settings.json` (deny; таймаут SubagentStop 3600 → 7200 с);
- `gauntlet/templates/acceptanceTest/resources/features/example_discount.feature`;
- `gauntlet/README.md` (таблица лазеек, разделы 8 и 9, остаток, пункт `install.sh`);
- манифест: пересчитаны байтовые размеры 22 изменённых файлов (см. ниже).

**`tests/`** (новый каталог, в бандл не входит): регрессионный набор дистрибутива, `python3 tests/run.py`.

### Манифест бандла

Пересчитаны размеры по фактическому содержимому; round-trip распаковки сходится побайтово по всем 30 файлам
(тело пишется verbatim, без снятия/добавления переноса строки; манифест = байтовый размер на диске).

| Файл | 4.2 | 4.3 |
|---|---|---|
| `.claude/agents/hardener.md` | 4210 | 4923 |
| `.claude/agents/reviewer.md` | 7473 | 7509 |
| `.claude/agents/specifier.md` | 4920 | 5312 |
| `.claude/settings.json` | 1720 | 2543 |
| `.github/workflows/gauntlet.yml` | 1978 | 7658 |
| `gauntlet/CLAUDE.md` | 63625 | 65401 |
| `gauntlet/INSTALL.md` | 11426 | 17017 |
| `gauntlet/README.md` | 29851 | 95176 |
| `gauntlet/archtest/gauntlet/architecture/ArchitectureTest.java` | 7906 | 7999 |
| `gauntlet/config/crap-allowlist.txt` | 448 | 924 |
| `gauntlet/config/gauntlet.properties` | 5921 | 6709 |
| `gauntlet/gauntlet.gradle` | 32451 | 71481 |
| `gauntlet/hooks/guard.py` | 26740 | 112844 |
| `gauntlet/hooks/selftest.py` | 41192 | 136597 |
| `gauntlet/hooks/stop_gate.py` | 16669 | 22315 |
| `gauntlet/install.sh` | 4933 | 12194 |
| `gauntlet/templates/acceptanceTest/resources/features/example_discount.feature` | 928 | 1258 |
| `gauntlet/tools/CrapGate.java` | 12638 | 32267 |
| `gauntlet/tools/DryGate.java` | 6538 | 7694 |
| `gauntlet/tools/GherkinMutator.java` | 35990 | 77741 |
| `gauntlet/tools/IntegrityCheck.java` | 15688 | 77388 |
| `gauntlet/tools/PitSummary.java` | 11401 | 11633 |

Остальные 8 файлов не правились; их размеры не изменились. Во втором раунде Codex (F1–F14) изменены 9 файлов:
`README.md`, `gauntlet.gradle`, `guard.py`, `selftest.py`, `stop_gate.py`, `install.sh`, `CrapGate.java`,
`GherkinMutator.java`, `IntegrityCheck.java` (размеры 4.3 выше — итоговые после всех раундов). В третьем раунде
изменены те же 9 файлов эталона; в четвёртом — 8 (`stop_gate.py` не менялся); описание и счётчики внешних
документов обновлены синхронно. Управление версиями дополнительно изменило роли, workflow, `CLAUDE.md`,
`INSTALL.md` и `gauntlet.properties`, повторное ревью `2c1cd0b` — `DryGate.java` и ArchUnit-тест набора: всего 22
файла отличаются от 4.2.

### Проверено

- `python3 gauntlet/hooks/selftest.py` — 2650 проверок, 0 падений, три раскладки (корень; `core/`;
  `core/` + `adapter/`); в том числе из распакованной копии пересобранного бандла.
- `python3 tests/run.py --gradle` — регрессионный набор дистрибутива по бандлу, распакованному скриптом из его
  шапки: манифест и побайтная пересборка сборщиком из раздела 8.4, единство ревизии и таблицы размеров, хуки,
  `CrapGate`, `IntegrityCheck`, `GherkinMutator`, установщик, shell-шаги CI и сорок семь сценариев на настоящем
  Gradle 8.14.3 (JDK 21 и 25, Cucumber 7.23.0): полный `gauntlet` на примере — 29 задач, PIT 2/2, 9/9
  Gherkin-мутантов и 6 контролей; строка, которую нельзя повторить на одном стенде, и enum, который Cucumber
  не конвертирует, — ошибки, а не kill; второй корень main source set, одиночный CR, `options.encoding` против
  `-encoding`, исключённый исходник, ленивый провайдер аргументов, `module-info.java`, `javaLauncher` после набора; `DataTable.diff` в шаге — kill; фикстура, упавшая в прогоне мутантов, и
  сценарий без предусловия — красный вердикт по контролям; `-encoding` из `compilerArgs`; `class Tarif\u00e9`;
  два `Rules.java` при `debug=false`; gate-JVM 25 при проектном `Test.executable` 21; обычная сборка с
  отсутствующей gate-JDK 99; `gate.java.version=25.0.2`; JVM гейтов из `GAUNTLET_GATE_JAVA_HOME`;
  launcher, прочитанный init-скриптом, и launcher, зафиксированный раньше набора; удалённый glue-файл;
  повторные попытки test-retry в обоих видах отчёта; transformer'ы в glue; пути с запятой и кавычкой; результат
  прежней JVM гейта и прежней политики архитектуры; настройки компилятора проекта; гейт ниже 17; каталог фич с
  `./` и `/`; контроли при параллельном Cucumber; многострочный шаг; хук hardener'а после правки тестовых данных;
  история PIT, заданная проектом, в пяти формах; прогон мутантов, перебитый `doFirst` проекта, в четырёх; на
  парах JDK 21/25, 17/21 и 8/21. Отдельно Cucumber 8.0.1 с JUnit 6.1.2 — 9/9 kill, 3 контроля. Тот же набор
  регрессионный набор репозитория прошёл в GitHub Actions (`.github/workflows/kit-tests.yml`, ubuntu-24.04,
  266 тестов); workflow самого набора (`gauntlet.yml`) там не исполняется: его шаги проверены локально как shell.
- Компиляция всех single-file инструментов (`javac`): `CrapGate`, `DryGate`, `GherkinMutator`,
  `IntegrityCheck`, `PitSummary` — без ошибок.
- Целевые регрессии: allowlist `CrapGate` (ключ `Class#method` цел), опенер `IntegrityCheck` (10 случаев),
  смешанные строки `test.enabled = false; jar { }` (15 случаев) и получатель отключения B1 (17 форм:
  `test`/`tasks.test`/`tasks.named("test")` внутри `jar { }` → B1, легитимные `jar`/`bootJar`/`javadoc` →
  свободно), `GherkinMutator` (пустой сценарий + Background фичи/правила/описания → exit 0; свои шаги без
  «Примеров» → exit 1; outline → мутанты), окно `stop_gate` (медленный одномодульный и двухмодульный прогон не
  сбрасывает счётчик; за пределами бюджета — сброс), пример фичи (9 мутантов / 0 эквивалентных).
- Целевые регрессии Codex (V1–V7): `CrapGate` — 14 случаев (сигнатура/имя/перегрузки/`Class#*`, debug=false
  `sourcefilename`, точные package-relative пути `--only`); `IntegrityCheck` — 24 контроля (`delegate`/`this`
  получатель, многострочная скобка); `GherkinMutator` — 52 случая (сценарий без шагов/пустой outline → 0 мутантов
  exit 0, свои шаги без «Примеров» → VACUOUS exit 1, `<error>`/`<skipped>` → MUTANT ERROR exit 1, `<failure>` →
  kill, undefined-error → kill, missing dir → exit 1, экранирование `\n` в тексте шага unit-probe и end-to-end);
  `install.sh` — 29 случаев (1/2/3 модуля, upgrade 3600 → 7200, дрейф command, идемпотентность, чужие хуки);
  `gauntlet.gradle` — JVM-симуляция V6-b/V6-e (package-private и вложенные типы, default-package, generics).
- Целевые регрессии второго раунда Codex (F1–F14) — 110/110: `GherkinMutator` — 12 (IOException/AssertionError в
  `@Before` → MUTANT ERROR, падение шага → kill, одна ячейка Examples с `\n` в соседней колонке, NBSP-отступ);
  `CrapGate` — 8 (sourcefilename ≠ имя файла, уникальность лямбд по allowlist); `IntegrityCheck` — 17
  (`it`/именованный параметр замыкания внутри безобидного блока свободен, `test`/чужое имя → B1); `stop_gate` — 8
  (закоммиченный rename, вложенные сборки в обоих порядках, per-module кэш, удалённый файл); `install.sh` — 19
  (чужой `sha256sum`/`python3 -c`, смешанная группа `SubagentStop`, идемпотентность); guard — 17 (cd в `( )`/
  `$( )` не утекает, argv echo-данные, контроли реального force-push/gh-merge); сборщик — 14 (пересборка со
  старым заголовком → 30/30 побайтно, старый распаковщик → +1 байт/файл, пустой/0/1/2 LF, guard отвергает
  рассинхрон); regex PIT — 15 (аннотация на строке объявления, `non-sealed`, не-типы).
- Целевые регрессии третьего раунда Codex: Java/XML 27/27, installer 14/14; реальные Cucumber 8.0.1 и 7.23.0
  (12/12 kill, `@Before` → errors, survivor и Truth), PIT 4/4 по двум ранее пропущенным типам, CRAP 5 методов
  с `debug=false` и точным пакетом, typed closures на Gradle (только `jar`/`sourcesJar` выключены, `test` зелёный),
  guard/worktree и Stop-gate/HEAD через расширенный `selftest.py` (985/985).
- Целевые регрессии четвёртого раунда: Java/XML 32/32, installer 16/16; selftest 994/994. Реальные PIT —
  `domain.Prices` и `CurrentRules` найдены, чужой `Rules` исключён; CRAP — 4 метода в changed и 2 для
  `Rules.java`; Cucumber 7.23.0 + Truth `isTrue()` — 12/12 kill; `// comment` в Groovy — `IntegrityCheck` OK,
  только `jar`/`sourcesJar` выключены, `test` зелёный.
- Семантика Gherkin для G6 сверена по исходникам и прогону gherkin 42.0.1 (cucumber-bom 8.0.1 — дефолт набора):
  `PickleCompiler.compilePickleSteps` при пустом списке шагов сценария возвращает пустой pickle, Background не
  подмешивается (пустой сценарий с Background → steps=0). Целевой harness guard по находкам Grok — 36/36
  (включая allow-контроли против over-block: безобидный `printf`, список данных `print(['git','push'])`,
  `HEAD:other`/`@:other` на базовой ветке).
- Round-trip бандла: распаковка 30 файлов опубликованным скриптом побайтово совпадает с исходниками (`diff -r`
  пуст); синтетическая регрессия на хвостовые переносы строки.

## Ревизия 4.2 — 2026-11-19

Защита от петли «пробел спецификации». Правки синхронно внесены в универсальную инструкцию и в бандл
(встроенные `gauntlet/CLAUDE.md`, `.claude/agents/specifier.md`, `.claude/agents/reviewer.md`).

### Что было до правок (база, ревизия 4.1)

- **Находки ревью не классифицировались.** «Поведение противоречит утверждённой спецификации» и «спецификация
  вообще не определяет это поведение» обрабатывались одинаково — как дефект кода, уходящий в новый раунд
  правок. Вопрос уровня спецификации решался на уровне кода.
- **Лимит двух раундов держался на дисциплине.** Механического счётчика не было: остановка после второго
  CHANGES REQUESTED зависела от самоконтроля агента (в облачных сессиях хуки набора не срабатывают, а хук
  остановки основного агента проверяет гейты, а не число раундов ревью).
- **Для задач выбора значения или версии не требовалась таблица решений.** `specifier` возвращал сценарии, но
  правило выбора (какая версия/строка/значение допустимы к моменту события) могло остаться неопределённым и
  решалось кодом по одному случаю за раунд.
- **Дыра-чека перед заморозкой не было.** Правило, которое код должен решать, но которое не закреплено ни
  сценарием, ни явным «Вне фичи», могло молча уйти в реализацию.
- **Граничные регрессионные случаи рождались после сдачи.** Их приносил координатор или ревьюер патчем к
  готовой реализации, а не как цели тестов в пред-проверке до начала работы.
- **Отчёт не выделял находки «правило» и раунды ревью** отдельным списком с пометкой, что они ждут решения
  владельца и что правок кода по ним не было.
- **Манифест бандла был частично устаревшим** (см. ниже).

Следствие, которое и потребовало правок: в задаче выбора версии услуги спецификация не определяла, какая
версия записи действует на момент события, поэтому координатор восемь раз возвращал реализацию. Каждый раунд
исправлял один случай, а общее правило оставалось открытым; гейты были зелёными, поскольку проверяют код против
спецификации, а не ненаписанных правил. Ревизия 4.2 закрывает такой пробел процессом, а не метриками
(раздел 6 инструкции).

### Что изменилось — пять мер

1. **Классификация находок.** Каждая поведенческая находка ревью и координатора помечается типом:
   **«дефект»** — поведение противоречит утверждённой спецификации или решению владельца, правится в коде;
   **«правило»** — спецификация не определяет поведение, которое код решает (выбор версии, порядок строк,
   судьба отказа, явная очистка поля против его отсутствия). Находка типа «правило» не уходит в новый раунд
   правок: она идёт владельцу нумерованным списком «ответьте здесь», работа над ней останавливается до ответа;
   после ответа правило закрепляется в спецификации, затем один проход реализации против всего правила, а
   накопленные регрессионные случаи становятся приёмочным набором.
2. **Таблица решений для задач выбора.** Если задача выбирает значение или версию из нескольких,
   пред-проверка координатора и `specifier` строят таблицу по требованиям целевого проекта: строки — типы
   событий и граничные условия, столбцы — наблюдаемые результаты. Пустая ячейка — вопрос владельцу до
   реализации. Заполненные строки утверждаются до заморозки и становятся сценариями со значениями в Examples.
   Малый размер задачи не освобождает от таблицы.
3. **Дыра-чек перед заморозкой.** Каждое правило, которое код должен решать, закреплено сценарием или явно
   вынесено «Вне фичи» с принятым риском. Критерий — наблюдаемость приёмкой: меняется хоть одно свойство,
   которое видит приёмка (ответ, сообщение, сохранённая строка), — правило обязано быть в спецификации. Дыра —
   вопрос владельцу до заморозки; после заморозки она стоит уже правки спецификации человеком.
4. **Механический счётчик раундов.** Счёт ведётся в плане (координатор) или в описании PR (сессия без
   координатора). После второго CHANGES REQUESTED с непогашенными находками новые замечания не выдаются —
   остаток выносится владельцу, работа не считается сделанной. Исполнитель после второго круга останавливается
   с пометкой «ответьте здесь», а не правит код дальше. Замечание, воспроизводящееся на базе до задачи, —
   отдельная задача бэклога, а не основание заворачивать PR.
5. **Граничные тесты до реализации.** Цели граничных тестов из таблицы решений идут в промпт сессии в
   пред-проверке, а не патчем после сдачи.

### Где именно (по файлам)

**`gauntlet-method-universal.md`:**
- шапка: ревизия 4.2, дата, ссылка на бандл ревизии 4.2; блок «Ревизия 4.2» с перечнем мер и причиной;
- раздел 1.1: п. 5 (дыра спецификации как вопрос владельцу), п. 10 (классификация находок, механический счёт
  раундов, правило о базе до задачи), п. 12 (таблица решений и цели граничных тестов в пред-проверке);
- раздел 3: шаг 2 (таблица решений от specifier), шаг 3 (дыра-чек перед заморозкой), шаг 7 (классификация и
  жёсткая остановка после 2 раундов); шаблон отчёта (строка «Ревьюер» — раунды и находки «правило»; строка
  «Нужно решение человека» — правила выбора вне спецификации);
- раздел 4: «Когда застрял» — остановка на неопределённом правиле;
- раздел 5: роли `specifier` (таблица решений и самопроверка полноты, новый пункт итога) и `reviewer`
  (классификация поведенческих находок, тип в формате вердикта);
- раздел 8.3: шаг 2 (таблица решений в пред-проверке), шаг 4 (таблица и граничные цели в промпте, остановка на
  находке «правило» в правилах сессии), шаг 6 (приёмка реализации — счёт раундов, классификация, эскалация);
- приложение D: правило сессии об остановке на находке «правило»; секция «Таблица решений для правил выбора»;
  уточнение «Целей unit-тестов» (граничные случаи таблицы — до реализации).

**`gauntlet-kit-bundle.md`** (встроенные файлы эталона):
- шапка: ревизия 4.2, дата; блок «Изменения против ревизии 4.1»;
- `.claude/agents/reviewer.md`: классификация поведенческих находок в «Look for», тип `[дефект|правило]` в
  формате вердикта, пояснение к пунктам типа «правило»;
- `.claude/agents/specifier.md`: правило «Selection rules need a decision table» с самопроверкой полноты,
  новый пункт итога (таблица решений или «нет правил выбора»);
- `gauntlet/CLAUDE.md`: шаг 2 (таблица решений), шаг 3 (дыра-чек), шаг 7 (классификация и остановка после
  2 раундов), отчёт (строки «Ревьюер» и «Нужно решение человека»), «Когда застрял» (остановка на
  неопределённом правиле);
- манифест: пересчитаны байтовые размеры (см. ниже).

**Новые файлы репозитория:** `README.md` (был заглушкой `# gauntlet`), `CHANGELOG.md`, `docs/decisions.md`.

### Исправление манифеста бандла

Пересчёт размеров по фактическому содержимому выявил, что в ревизии 4.1 манифест уже был устаревшим для трёх
файлов (заявленный размер не соответствовал встроенному содержимому ещё до правок 4.2):

| Файл | Манифест 4.1 | Факт в 4.1 | Манифест 4.2 |
|---|---|---|---|
| `.claude/agents/reviewer.md` | 6280 | 6769 | 7473 |
| `gauntlet/CLAUDE.md` | 57848 | 59139 | 63625 |
| `gauntlet/gauntlet.gradle` | 32155 | 32451 | 32451 |

`gauntlet/gauntlet.gradle` в ревизии 4.2 **не правился** — изменилась только запись манифеста (исправлен
устаревший размер). `.claude/agents/specifier.md` в 4.1 был корректен (4176) и вырос до 4920 за счёт правок.
После пересчёта манифест сходится с содержимым по всем 30 файлам бандла.

## Ревизия 4.1 — 2026-10-06

- Javadoc — контракт, а не рассуждение: ориентир по размеру; комментарии в файлах конфигурации — по тем же
  правилам, правка только комментариев доказывается сравнением конфигурации до и после (раздел 1.1, п. 20;
  роль reviewer; приложение D).
- Исправлен `pmdGate` эталона: подавления, объявленные в самом наборе правил, не считаются нарушениями,
  встроенные — считаются; человек отключает правило только в самом наборе (`violationSuppressXPath`), и gate
  это уважает (раздел 2, гейт anti-patterns; бандл, `gauntlet.gradle`).

## Ревизия 4 — 2026-10-05

Ещё десять задач серии в эталонном проекте (2026-10-04 … 2026-10-05):
- роль hardener при пустой области PIT: ручные мутанты предлагает списком, применяет и откатывает кодер
  (раздел 1.1, п. 22; раздел 5);
- замороженную спецификацию меняет только человек или его делегат-координатор по явному решению владельца
  (раздел 1.1, п. 23; раздел 8.3);
- строки allowlist RUN_ERROR: владелец набора или координатор сам гоняет `mutationGate`, читает тесты и вносит
  строки своим PR; мёртвые строки убираются (раздел 1.1, п. 24; раздел 8.3);
- никаких следов разработки вне рабочего контура в коде и документах для контура (раздел 1.1, п. 25;
  приложение D);
- ревизия источников документации по фактической доступности из облака, новые строки стека (раздел 4а,
  приложение B); контрольный прогон после мержа в режиме набора по умолчанию (раздел 8.3); новые ловушки
  (приложение C).

## Ревизия 3 — 2026-10-04

Серия задач в эталонном проекте (2026-10-01 … 2026-10-04):
- мутант RUN_ERROR не засчитывается убитым: allowlist, который заполняет человек, прочитав тесты (разделы 2, 6,
  приложение C);
- координатор при каждом старте сессии рекомендует модель и уровень рассуждений (раздел 1.1, п. 17; раздел 8.3);
- адресация вопросов сессии шага: «ответьте здесь» или «переслать координатору» (раздел 1.1, п. 18; раздел 3;
  приложение D);
- независимый ревьюер Grok AI на каждом PR и правило ответа ему (раздел 1.1, п. 19);
- комментарии и Javadoc простым языком с постепенным переходом (раздел 1.1, п. 20; роль reviewer);
- проверка результата координатором после мержа (раздел 1.1, п. 21; раздел 8.3);
- хук hardener'а — `SubagentStop`, Docker из SessionStart, закрытые обходы guard через ключевые слова shell
  (раздел 6); новые ловушки облака (приложение C); скрипт очистки бандла (раздел 8.4).

## Ревизия 2.1 — 2026-09-30

- Определения рабочего и внешнего контуров и поток правок между ними (раздел 1.2); строгий порядок источников
  в правиле 12 — разрешённые домены окружения, затем запасные пути, память модели только с тестом в том же
  изменении (раздел 4а); домены Tomcat, Jakarta EE, Javadoc Hibernate и www.min.io (приложение B).

## Ревизия 2 — 2026-09-29

Опыт серии задач в эталонном проекте:
- строгая сверка с официальной документацией для всех ролей и таблицы источников по стекам (раздел 4а);
- работа в закрытом корпоративном контуре: реестр артефактов вместо интернета, без GitHub, ручной перенос
  правок (раздел 1.2, вопросы `start`, приложение E);
- координатор серии: пред-проверка многоагентным прогоном, сессия на задачу, передача решений в работающую
  сессию, правило лимита токенов (разделы 1.1 и 8.3);
- протокол `contract` — сверка контракта с продом перед выкатом (раздел 8.5);
- настройка сети облачного окружения по фактическому интерфейсу и новые ловушки (разделы 8.2, приложения B и C).

## Ревизия 1 — 2026-09-26

Первая редакция метода: гейты качества, один основной агент и три лёгкие роли (specifier, hardener, reviewer),
спецификация Gherkin с заморозкой, хуки защиты набора и спецификации, CI, отчёт в PR.