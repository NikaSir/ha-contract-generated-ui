# Регламент выпуска интеграций NikaS через HACS / Marketplace — проект v1.1

Дата проекта: 21.12.2026. Статус: исторический миграционный реестр; канонический NIKAS_HACS_PUBLICATION_CONTRACT v1.1 утверждён 21.12.2026 (PR #207). Актуальная итоговая проверка — в разделе 9; этот файл не заменяет канонический контракт.

## 1. Область применения
Все 18 собственных интеграций NikaSir, установленных в Home Assistant NikaS. Для ha-contract-generated-ui различать разработку и публикацию исходников контрактов в main и поставку установленного HA-компонента. Не изменять версионирование истории и существующие теги. Сохраняются NIKAS_CI_GATE, SEMANTIC_RELEASE_GATE, UI-контракт и правило отдельной приёмки стабильной версии.

## 2. Правила выпуска
- main — разработка и история принятых изменений, не канал установки. В HA распространяются опубликованные GitHub Releases. Голые теги не являются релизами.
- Единственный источник версии — custom_components/<domain>/manifest.json. Тег релиза совпадает с версией manifest (включая betaNNN). Не преобразовывать старые теги.
- Бета: MAJOR.MINOR.PATCH-betaNNN, GitHub prerelease=true; stable только после согласованной эксплуатационной приёмки, а не лишь зелёного CI.
- Release указывает на проверенный неизменяемый commit. Слияние PR, зелёный CI, публикация, доступность в HACS, установка и загрузка в HA — отдельные состояния. Не переназначать существующие теги и не удалять релизы для устранения ложного обновления.
- При изменениях только документации, тестов, CI или dev-зависимостей не повышать runtime-версию и не публиковать новый релиз. При изменении поставляемых файлов (включая UI/иконки) считать поставку изменённой; назначать новую версию с прослеживаемым changelog.
- Перед публикацией проверять точный SHA, CI и зависимые проверки; хранить информацию о составе комплекта. Закреплять тестовые зависимости либо проверенные constraints, не отключать CI для прохождения.
- По умолчанию достаточно исходного архива GitHub. Документировать исключения для zip_release/имени файла и требуемых сборочных артефактов. Не публиковать приватные конфигурации, телеметрию, токены.
- Автоматическая публикация идемпотентна: существующая версия → no-op; конфликт тега, манифеста или состава → fail closed. Разрешение contents:write только у публикационного задания, обычный CI read-only. Публикация новых beta/stable должна соблюдать утверждённые границы согласования.

## 3. Настройка Marketplace
- Для испытательных интеграций включать учёт предрелизов по конкретному репозиторию только после проверки, что доступная beta не старее установленной сборки. Не включать глобальное автообновление.
- hide_default_branch=true добавлять через PR в hacs.json после подтверждения наличия корректного release-канала и включать в следующий публикуемый комплект. Не скрывать main до появления подходящего релиза.
- В HA 2026.12.3 переключение beta выполняется штатным Marketplace: команда marketplace/repository/beta с repository (ID) и show_beta=true. Результат проверки: beta=true в данных репозитория и версия тега в latest_version. Не редактировать .storage.
- Обновлять сведения repo в Marketplace и проверять список releases, installed_version/latest_version, состояние update-сущности, skipped_version, доступность обновления. Команда skip не считается устранением причины.
- Если установлен SHA, разрешена однократная нормализация поставки только после доказательства идентичности runtime-файлов выбранного релиза и установленного коммита. Если версии одинаковы, но файлы различаются, не переустанавливать более старый пакет: сначала оформить новый релиз.
- Перезагрузку HA согласовывать с окнами обслуживания и наблюдений. Метаданные Marketplace не доказывают загрузку runtime после перезапуска.

## 4. Приёмка и критерии
1. Сверить ID репозитория, установленный SHA/тег, manifest, diff, релизы и статус CI.
2. Сформировать корректный versioned release; проверить фактический target SHA.
3. Refresh Marketplace, затем проверка релизов. При необходимости нормализовать запись установленной версии.
4. installed_version = latest_version, state=off без skipped_version — если функционального обновления нет. При реальном новом выпуске state=on и обе версии читаемые.
5. Следующий коммит только тестов/документации не должен создать новый HACS update. Проверить на реальном HA после refresh.
6. hide_default_branch=true подтверждать на доступном релизе, а не только на main.
7. Проверить эксплуатационную версию и UI после согласованного перезапуска; отсутствие новых ошибок и regression checks. Сохранить rollback ref. При сбое остановиться перед расширением.

## 5. Миграционный реестр на 21.12.2026
| Группа | Репозиторий | Исходное состояние / целевое действие |
|---|---|---|
| Пилот | ha-hikvision-next | 1.1.9, b2c35ef, опубликован и HACS off. PR #28: ограничение main и фиксация test-only habluetooth 9.0.0. CI 50863746610 и HACS 50863746744 пройдены, PR merged 3ddf8b23. После refresh 1.1.9=1.1.9, update off, hide_default_branch пока false до следующего релиза. |
| Пилот | ha-nikas-dyson | 0.1.7, b4c753a, опубликован и HACS off. PR #21 merged, 76437798; refresh подтверждает state off после нового commit, hide_default_branch пока false до следующего релиза. |
| Предрелиз | ha-water-treatment | 0.2.0-beta013, учёт beta включён, HACS off без установки. |
| Предрелиз | ha-nikas-notifications | 0.1.0-beta004 → beta005, beta включена; не устанавливать до согласованной приёмки LIDER/Stark. |
| Версия существует | ha-starline-telemetry | Установлен 04e3d93, beta010 tag f5b2613; различаются иконки поставки. Не откатывать, нужен новый кандидат с новой версией. |
| Версия устарела | ha-water-accounting | Установлен b706f86 beta006, последний релиз beta001. Публиковать только проверенный beta006 или следующий утверждённый кандидат. |
| Нет GitHub Release | ha-contract-generated-ui | 0.42.4, 9d05e54, CI success; отделить release HA-компонента от main-only политики инструментария. |
| Нормализован | ha-nikas-rooms | 0.1.19, a48263a, CI success; релиз опубликован, target проверен, HACS нормализован, update off. |
| Нет GitHub Release | ha-zont | 0.12.0-beta021, 6dd6f44, CI success; beta, приёмка отопления, без перезапуска вне окна. |
| Нормализован | ha-nikas-house | 0.1.5-beta014, 55864a4, CI success; prerelease опубликован, target проверен, HACS нормализован, update off. |
| Нет GitHub Release | ha-vless-gateway | 1.0.0-beta003, 2195a32, CI success; beta. |
| Нет GitHub Release | ha-nikas-access | 1.0.0-beta003, ac2cab9, CI success; beta. |
| Уже версионные | ha-lider-voltage-control, ha-stark-solarpower, ha-s8-omni, ha-keenetic-hero-4g, ha-nikas-climate, ha-ho-sc-8w | Сохранить существующий канал и принятую версию; проверять hide_default_branch при очередном плановом релизе; не создавать искусственные релизы. |

## 6. Порядок утверждения
Дождаться всех CI пилота и подтвердить state=off при последующем изменении main. Затем малыми группами переводить остальной парк, не сбрасывая текущие наблюдения и не заменяя стабильные версии неподтверждёнными beta. После приёмки обновить канонический NIKAS_HACS_PUBLICATION_CONTRACT, machine contract с SHA256, BETA_RELEASE_ADOPTION и связанные RELEASES, не оставляя конфликтующих норм. Отдельно фиксировать список непринятых или отложенных миграций.

**Состояние пилота:** обе update-сущности подтверждённо off после слияния новых служебных коммитов и Marketplace refresh. Runtime-перезапуск не выполнялся из-за активных наблюдений. В двух дополнительных репозиториях (Rooms/House) нормализация подтверждена через HACS. Финальная приёмка hide_default_branch требует следующего согласованного релиза; не создавать его только ради метаданных.

## 7. Штатный механизм публикации (проверка начата 21.12.2026)

Предлагаемый общий механизм — отдельный workflow `publish-hacs-release.yml` и явный запрос `.nikas-release-request.json`: `version`, `source_sha` (полный SHA из истории main), `prerelease` (логическое значение). Наличие запроса не заменяет согласование выпуска. Запрос создаётся в проверяемом PR, а публикация запускается после завершения успешного CI основной ветки. Для нескольких обязательных workflow проверять результаты всех на одном SHA. Не публиковать по одному успешному тесту при другой незавершённой или неуспешной проверке. Проверять, что запрошенный SHA является предком проверенного main и что поставляемые файлы и hacs.json идентичны; для сборочных комплектов проверять дополнительно входы и артефакты сборки. При новом manifest без явного запроса релиз не выпускать. Не изменять существующий тег даже при несовпадении SHA. Предрелиз не является stable. При повторном запросе проверять tag target, признак prerelease и отсутствие draft. История запросов и PR обеспечивает прослеживаемость. После публикации обязательна независимая проверка API, затем HACS; runtime-приёмка отдельно.

| Репозиторий | Ход работ |
|---|---|
| ha-nikas-access | PR #28 объединён (5d327643); CI PR 50866979028 success. Проверка главной ветки 50867643857 запущена; публикация и HACS ещё не подтверждены. |
| ha-zont | PR #76, CI PR 50867276944 success; ждёт приёмки механизма Access. |
| ha-vless-gateway | PR #30, CI PR 50867277682; ждёт приёмки механизма Access. |
| ha-water-accounting | PR #26: обе обязательные CI должны пройти на одном SHA; ждёт приёмки Access. |
| ha-starline-telemetry | PR #77, кандидат 0.7.0-beta011 (2087b58), CI 50866638521 success; новая версия необходима из-за отличия реально поставляемых иконок. Не переустанавливать beta010. |
| ha-contract-generated-ui | HACS-доставка установленного компонента 0.42.4 требует устранения противоречия main-only политики инструментария; выпуск не подтверждён. |

До успешной проверки публикационного механизма не объединять зависимые PR. После доказанной публикации Access сначала проверить HACS (без перезапуска), затем постепенно расширять. На время текущих наблюдений NikaS не перезапускать HA и не устанавливать функционально изменённые комплекты.

## 8. Результат пилота автоматизированной публикации

- Access: main CI 50867643857 success; publication 50867948740 success; tag 1.0.0-beta003 указывает на ac2cab96076901ef67c37b5633720cb2d015b0cc. Marketplace beta=true, installed=latest=1.0.0-beta003, update off, skip=null. Перезапуск не выполнялся.
- Water Accounting: PR #26 merged 7d41f985; оба main CI 50868170633 и 50868170652 success; publication workflows 50868314837 и 50868343890 success. Tag 0.3.0-beta006 → b706f86b6951da9f0b1bb2b915195784acda008f. HACS installed=latest=0.3.0-beta006, off, skip=null.
- ZONT: PR #76 merged c79ede64; pending main CI 50868182105. Проверить выпуск 0.12.0-beta021 и HACS.
- VLESS: CI PR #30 выявил несовместимость тестовой зависимости habluetooth с pytest HA. Закреплена 9.0.0 только для тестов Python 3.14; повторный CI 50867969615 success. PR merged 9c3079c8; main CI 50868658698. Проверить выпуск 1.0.0-beta003 и HACS.
- StarLine: PR #77 merged 59d7e103; PR #78 merged 5a6eae57, main CI 50868667576 success; publication 50868814419 success; tag 0.7.0-beta011 → 59d7e10326bc930c1cd7fa44a1bcce12007f4a24. HACS beta=true, hide_default_branch=true, update on (04e3d93 → beta011), skip=null. Не применять функционально отличный комплект до согласованной приёмки.
- Центральный регламент: канонический текст v1.1, SHA256 машиночитаемого контракта, BETA_RELEASE_ADOPTION и RELEASES синхронизированы в PR #207; CI 50868614336 success на ebd75a88. Для завершения миграции подготовлен явный запрос публикации уже установленного (не новая stable-промоция) 0.42.4 на 9d05e54fde1f525cb3733b97b147b98deaa6128d. Слияние PR #207 — утверждение регламента и запуск публикации; до утверждения не объединять. После слияния обязательно проверить CI, Release, target и HACS; toolkit source продолжает публиковаться через main.

## 9. Утверждение и итоговая контрольная проверка — 22.12.2026

**Статус:** миграция каналов публикации 18/18 завершена 21.12.2026. Канонический контракт v1.1 утверждён владельцем и объединён в PR #207 на `fd32bbbc5852c28d9a1e0d62babd9d76f21de8fe`. Предшествующие разделы 1–8 сохранены как исторический ход работ; актуальные результаты ниже. Штатный механизм всех репозиториев и эксплуатационная приёмка остаются отдельными этапами.

- Канонический текст и `.nikas-ui-standard.json` в актуальном main: SHA256 фактически пересчитан и совпадает с заявленным `4b5c4d10bc371b45d0016304b1ce40111babde721be3010d8c925acf15cf61e6`, версия 1.1, status=required.
- CGUI: main CI [50869981749](https://github.com/NikaSir/ha-contract-generated-ui/actions/runs/50869981749) и publication [50870245368](https://github.com/NikaSir/ha-contract-generated-ui/actions/runs/50870245368) success. Release 0.42.4 → `9d05e54fde1f525cb3733b97b147b98deaa6128d`, HACS installed=latest=0.42.4, off, skip=null. Поставка существующей версии, не новая stable-промоция.
- ZONT: main CI [50868182105](https://github.com/NikaSir/ha-zont/actions/runs/50868182105) и publication [50869512670](https://github.com/NikaSir/ha-zont/actions/runs/50869512670) success. Release 0.12.0-beta021 → `6dd6f447e44c32a9c6c89c2d523bda874f2b4491`, HACS installed=latest, off, skip=null.
- Access и Water Accounting: все main CI и publication runs, приведённые в разделе 8, повторно подтверждены success. Теги указывают на прежние установленные SHA, версии совпадают, off, skip=null.
- VLESS: main CI [50868658698](https://github.com/NikaSir/ha-vless-gateway/actions/runs/50868658698) и publication [50869165070](https://github.com/NikaSir/ha-vless-gateway/actions/runs/50869165070) success; 1.0.0-beta003 → `2195a32a13b85316bf726bb4cf296663f0f24f19`, HACS installed=latest, off, skip=null.
- StarLine: main CI [50868667576](https://github.com/NikaSir/ha-starline-telemetry/actions/runs/50868667576), publication [50868814419](https://github.com/NikaSir/ha-starline-telemetry/actions/runs/50868814419) success; 0.7.0-beta011 → `59d7e10326bc930c1cd7fa44a1bcce12007f4a24` (не переустанавливать beta010). Новый комплект ожидает установки.
- Notifications 0.1.0-beta005 (CI [50656598720](https://github.com/NikaSir/ha-nikas-notifications/actions/runs/50656598720)), Keenetic 1.0.0-beta077 (CI [50874878791](https://github.com/NikaSir/ha-keenetic-hero-4g/actions/runs/50874878791), [50874878862](https://github.com/NikaSir/ha-keenetic-hero-4g/actions/runs/50874878862)), S8 OMNI 1.0.9-beta008 (CI [51029454658](https://github.com/NikaSir/ha-s8-omni/actions/runs/51029454658), [51030092720](https://github.com/NikaSir/ha-s8-omni/actions/runs/51030092720)) — точные теги и main CI подтверждены. Keenetic и S8 OMNI ещё показывают прежние версии в Marketplace; refresh/установка не выполнялись.

### Снимок 18 интеграций (GitHub и Marketplace, 22.12.2026 около 19:30 МСК)

Значение HACS latest — именно наблюдаемое в Marketplace, не подмена свежим GitHub tag. Во всех 18 release не draft, tag совпадает с manifest, тип prerelease соответствует суффиксу. Для всех 18 update-сущностей `skipped_version=null`, `in_progress=false`. Все 18 config entries имеют `state=loaded`, что не подтверждает загруженную версию после установки. Девять репозиториев имеют pending-restart. Дополнительно сведения config entry/manifest в HA подтверждают прежние версии четырёх кандидатов: StarLine 0.7.0-beta010, Notifications 0.1.0-beta004, Keenetic 1.0.0-beta076, S8 OMNI 1.0.9-beta007. Это сведения HA о manifest, а не независимая проверка запущенного UI или кода новой версии; RCI-приёмка beta077 не проводилась.

| Репозиторий | Последний опубликованный Release / SHA | HACS installed / latest | State / status | hide_default_branch на теге | Workflow публикации main |
|---|---|---|---|---|---|
| ha-lider-voltage-control | [0.8.12-beta014](https://github.com/NikaSir/ha-lider-voltage-control/releases/tag/0.8.12-beta014) / `df7af69` | `0.8.12-beta014` / `0.8.12-beta014` | off / installed | нет | нет |
| ha-s8-omni | [1.0.9-beta008](https://github.com/NikaSir/ha-s8-omni/releases/tag/1.0.9-beta008) / `6770eca` | `1.0.9-beta007` / `1.0.9-beta007` | off / installed | нет | нет |
| ha-contract-generated-ui | [0.42.4](https://github.com/NikaSir/ha-contract-generated-ui/releases/tag/0.42.4) / `9d05e54` | `0.42.4` / `0.42.4` | off / pending-restart | нет | v1.1 |
| ha-nikas-rooms | [0.1.19](https://github.com/NikaSir/ha-nikas-rooms/releases/tag/0.1.19) / `a48263a` | `0.1.19` / `0.1.19` | off / pending-restart | нет | нет |
| ha-stark-solarpower | [1.9.11-beta013](https://github.com/NikaSir/ha-stark-solarpower/releases/tag/1.9.11-beta013) / `dc747f9` | `1.9.11-beta013` / `1.9.11-beta013` | off / installed | нет | нет |
| ha-nikas-dyson | [0.1.7](https://github.com/NikaSir/ha-nikas-dyson/releases/tag/0.1.7) / `b4c753a` | `0.1.7` / `0.1.7` | off / pending-restart | нет | нет |
| ha-water-treatment | [0.2.0-beta013](https://github.com/NikaSir/ha-water-treatment/releases/tag/0.2.0-beta013) / `00abd24` | `0.2.0-beta013` / `0.2.0-beta013` | off / installed | нет | legacy |
| ha-starline-telemetry | [0.7.0-beta011](https://github.com/NikaSir/ha-starline-telemetry/releases/tag/0.7.0-beta011) / `59d7e10` | `04e3d93` / `0.7.0-beta011` | on / pending-upgrade | да | v1.1 |
| ha-zont | [0.12.0-beta021](https://github.com/NikaSir/ha-zont/releases/tag/0.12.0-beta021) / `6dd6f44` | `0.12.0-beta021` / `0.12.0-beta021` | off / pending-restart | нет | v1.1 |
| ha-nikas-notifications | [0.1.0-beta005](https://github.com/NikaSir/ha-nikas-notifications/releases/tag/0.1.0-beta005) / `efcfb9b` | `0.1.0-beta004` / `0.1.0-beta005` | on / pending-upgrade | нет | нет |
| ha-nikas-house | [0.1.5-beta014](https://github.com/NikaSir/ha-nikas-house/releases/tag/0.1.5-beta014) / `55864a4` | `0.1.5-beta014` / `0.1.5-beta014` | off / pending-restart | нет | нет |
| ha-keenetic-hero-4g | [1.0.0-beta077](https://github.com/NikaSir/ha-keenetic-hero-4g/releases/tag/1.0.0-beta077) / `3a61794` | `1.0.0-beta076` / `1.0.0-beta076` | off / installed | нет | нет |
| ha-hikvision-next | [1.1.9](https://github.com/NikaSir/ha-hikvision-next/releases/tag/1.1.9) / `b2c35ef` | `1.1.9` / `1.1.9` | off / pending-restart | нет | нет |
| ha-nikas-climate | [0.1.59-beta004](https://github.com/NikaSir/ha-nikas-climate/releases/tag/0.1.59-beta004) / `33e8f7a` | `0.1.59-beta004` / `0.1.59-beta004` | off / installed | нет | нет |
| ha-vless-gateway | [1.0.0-beta003](https://github.com/NikaSir/ha-vless-gateway/releases/tag/1.0.0-beta003) / `2195a32` | `1.0.0-beta003` / `1.0.0-beta003` | off / pending-restart | нет | v1.1 |
| ha-ho-sc-8w | [1.1.2-beta006](https://github.com/NikaSir/ha-ho-sc-8w/releases/tag/1.1.2-beta006) / `67c1783` | `1.1.2-beta006` / `1.1.2-beta006` | off / installed | нет | legacy |
| ha-nikas-access | [1.0.0-beta003](https://github.com/NikaSir/ha-nikas-access/releases/tag/1.0.0-beta003) / `ac2cab9` | `1.0.0-beta003` / `1.0.0-beta003` | off / pending-restart | нет | v1.1 |
| ha-water-accounting | [0.3.0-beta006](https://github.com/NikaSir/ha-water-accounting/releases/tag/0.3.0-beta006) / `b706f86` | `0.3.0-beta006` / `0.3.0-beta006` | off / pending-restart | нет | v1.1 |

### Отклонения и дальнейшая работа

1. Четыре действительных обновления, из них StarLine и Notifications уже видны в HACS, Keenetic и S8 OMNI опубликованы, но ещё не видны из-за неактуального среза Marketplace. Вечернее согласованное окно остановлено на предварительной проверке критических контуров из-за неполной телеметрии ИБП; установка и перезапуск не выполнены, поэтому эксплуатационная приёмка всех 18 и проверка RCI Keenetic не подтверждены. Не трактовать отсутствие update как подтверждение работы новой runtime-версии.
2. Отсутствие ложного обновления от служебных коммитов подтверждено сравнением tag→main и state=off на 8 репозиториях: Hikvision, Dyson (hacs.json / test-only), CGUI, ZONT, VLESS, Access, Water Accounting, HO-SC-8W. StarLine имеет реальный новый комплект, а не служебный update. На LIDER (main beta015), Climate (main beta005), Stark (main beta014) есть изменения поставки, пока без соответствующего Release; не публиковать автоматически. Stark latest beta013 указывает на release-ветку, история разошлась с main (ahead 2 / behind 2); перед следующим выпуском согласовать исходный SHA и происхождение в main, не перепривязывать legacy tag.
3. `hide_default_branch=true` на опубликованном теге только StarLine (1/18). Hikvision и Dyson уже имеют true на main, но не на поставленных тегах. Во всех остальных 15 параметр отсутствует как на теге, так и на main. Включать в следующие согласованные версии, не создавать искусственных релизов. 
4. Активный workflow создания Release есть у 8/18: 6 используют явный запрос/CI (CGUI, StarLine, ZONT, VLESS, Access, Water Accounting); 2 legacy — Water Treatment (релиз от manifest push и preflight, без явного SHA-запроса и проверки всех main CI) и HO-SC-8W (stable-only, пропускает beta и contents:write на workflow). Привести к v1.1 при следующих согласованных выпусках.
5. Без workflow создания Release — 10: LIDER, S8 OMNI (release-tag-contract только проверяет тег), Rooms, Stark, Dyson, Notifications, House, Keenetic (release-tag.yml явно запрещает автотеги/релизы — устаревшая политика), Hikvision, Climate. Не считать валидацию тега публикацией. Нужен PR на явную публикацию в рамках очередного планового выпуска с учётом всех обязательных CI. 
6. Существующие rollback-теги/релизы сохранены без перепривязки; текущая установленная версия и предыдущая принятая точка должны быть проверены перед будущей установкой. В настоящей контрольной проверке HA не изменялся, релизы/теги не создавались и не удалялись.

**Итог:** версионные GitHub Releases 18/18; опубликованные версии проверены 18/18; false update от проверенных служебных коммитов не обнаружен; полная эксплуатационная приёмка — ожидает безопасного окна обслуживания. Регламент v1.1 действует; внедрение публикационной автоматизации и `hide_default_branch` продолжается без искусственных версий.
