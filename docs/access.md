# Личный доступ к источникам / Personal source access

Обычный научный поиск работает без этих настроек. Для выбранной операции задайте переменные в локальном окружении процесса SPRUT Search. Ключи, пароли и токены храните у себя. В запросе агенту достаточно публичного идентификатора. Для всех 11 операций ниже адаптер реализован, а успешный запрос с личным доступом пока ожидает проверки (`implemented_unverified`).

Ordinary research works without these settings. To use a listed operation, set the variables in the local SPRUT Search process environment. Keep credentials private and pass the public identifier in the research request. All 11 operations are implemented and still await a successful live check with an eligible owner's access.

| Источник и операция / Source and operation | Локальные переменные / Local variables | Что сделать и какие права нужны | Setup and permitted use |
|---|---|---|---|
| `unpaywall.resolve` | `SPRUT_UNPAYWALL_EMAIL` | Укажите собственный действующий контактный адрес, который можно передать Unpaywall. По DOI возвращаются статус и ссылка на открытую версию. | Supply a real contact address for Unpaywall. A DOI lookup returns OA status and a landing link. |
| `openalex.search_free_key` | `SPRUT_OPENALEX_KEY`, `SPRUT_OPENALEX_FREE_ACCOUNT=1` | Используйте личный ключ бесплатного аккаунта без предоплаченного остатка. Перед поиском адаптер проверяет дневной бюджет и остаток. Операция `search` остаётся анонимной. | Use a personal free account with no prepaid balance. The adapter checks today's budget and remaining allowance before searching. The ordinary `search` is anonymous. |
| `noaa_cdo.resolve` | `SPRUT_NOAA_CDO_KEY` | Получите личный бесплатный токен NOAA Climate Data Online. По ID набора можно проверить название и период покрытия. | Obtain a free NOAA CDO token to look up a dataset's name and period of coverage. |
| `fred.resolve` | `SPRUT_FRED_KEY` | Получите ключ FRED для разрешённого применения. Сохраняйте атрибуцию и проверяйте условия выбранного ряда. | Obtain a FRED key for the permitted use. Keep the attribution and check the series-specific rights. |
| `data_commons.observation` | `SPRUT_DATA_COMMONS_KEY` | Настройте ключ бесплатного доступа к Data Commons. У наблюдения сохраняйте импортированный источник, единицу и период. | Supply a key authorized for free Data Commons access. Retain the original import source, unit when supplied, and period. |
| `epo_ops.resolve` | `SPRUT_EPO_OPS_ACCESS_TOKEN` | Предоставьте действующий личный токен OPS с бесплатным доступом. Операция показывает библиографию патентной публикации. Истёкший токен обновляет владелец. | Supply a current OPS bearer token under a free entitlement for patent bibliography. Renew the token with EPO when it expires. |
| `uspto.resolve` | `SPRUT_USPTO_API_KEY` | Укажите личный авторизованный ключ USPTO Open Data Portal для чтения карточки патентной заявки. | Supply an authorized USPTO Open Data Portal key to retrieve patent application metadata. |

## Просмотр только в локальном CLI / Local CLI display only

Для следующих четырёх операций значение `1` означает, что владелец проверил своё право на указанное использование. CLI показывает результат при интерактивных вводе и выводе, без перенаправления, библиотеки и экспорта. Для MCP операция возвращает `local_display_only` с нулём сетевых запросов. Встроенный экспорт таких результатов отключён.

For these four operations, set the flag to `1` only if you qualify for the stated use. The CLI requires interactive input and output, with no redirection, library or export. MCP returns `local_display_only` with zero network requests. Built-in export is disabled for these results.

| Источник и операция / Source and operation | Локальные переменные / Local variables | Что сделать и какие права нужны | Setup and permitted use |
|---|---|---|---|
| `kegg.release` | `SPRUT_KEGG_ACADEMIC=1` | Академический пользователь для академической работы. Запрос `current` показывает номер общего выпуска KEGG. | Academic users doing academic work may request the global KEGG release label with `current`. |
| `gtopdb.reference` | `SPRUT_GTOPDB_NONCOMMERCIAL=1`, `SPRUT_GTOPDB_API_KEY` | Нужны зарегистрированный бесплатный некоммерческий доступ и собственный API-ключ. По GtoPdb reference ID доступна библиографическая карточка с атрибуцией. | Registered users eligible for free non-commercial access may use their own key to look up an attributed citation by GtoPdb reference ID. |
| `drugbank.list_releases` | `SPRUT_DRUGBANK_ACADEMIC=1`, `SPRUT_DRUGBANK_EMAIL`, `SPRUT_DRUGBANK_PASSWORD` | Нужен уже одобренный академический аккаунт с правом на этот запрос. Операция запрашивает список версий. При проверке издатель отмечал паузу в академических загрузках. Доступ к списку с действующим аккаунтом пока не подтверждён. | Use an approved academic account that permits this release-list request. At review time the publisher had paused academic downloads. Access to the authenticated list is unverified. |
| `metabolomics_workbench.study_record` | `SPRUT_METABOLOMICS_PERSONAL_NONCOMMERCIAL=1` | Для разрешённого личного некоммерческого использования. По публичному ID исследования возвращаются ID и название с атрибуцией. Передача третьим лицам требует отдельного основания. | For permitted personal, non-commercial use. A public study ID returns its ID and title with attribution. Third-party processing and redistribution require separate rights. |

## Ручной режим / Manual access

При `manual_only` SPRUT возвращает ссылку для человека. При `blocked` он показывает препятствие и условие пересмотра. В обоих случаях к источнику уходит ноль запросов. Например, Espacenet доступен вручную, для автоматической патентной библиографии предусмотрен EPO OPS. У HMDB метаданные лицензированы по CC BY-NC 4.0, при проверке страницы выпусков получен HTTP 403.

For `manual_only`, open the returned link yourself. For `blocked`, consult the stated reason and condition for reconsideration. Both make zero provider requests. Espacenet supports a manual lookup and EPO OPS provides the programmatic bibliographic route. HMDB licenses metadata under CC BY-NC 4.0 and its release-notes page returned HTTP 403 in the automated check.

`SPRUT_NCBI_EMAIL` — отдельный добровольный контакт для библиографических запросов PubMed и PMC через Entrez. Эти операции работают и без адреса. / `SPRUT_NCBI_EMAIL` is an optional contact for PubMed and PMC bibliographic queries through Entrez. These operations also work anonymously.

Официальные условия, примеры идентификаторов и результаты проверок по каждой операции собраны в реестре. / The registry links each operation to its official terms, example input and verification record. [Реестр источников / Source coverage](coverage.md)

## arXiv requests

CLI and MCP processes using the same local user cache on one machine take turns connecting to the arXiv API. Each leaves at least three seconds between connections. If the research time budget expires while waiting, the report identifies the missed request. Deployments spanning several machines or user accounts need to coordinate their combined requests. arXiv makes descriptive metadata, including abstracts, available under CC0. Check the individual manuscript’s license before reusing its text. [arXiv API terms](https://info.arxiv.org/help/api/tou.html)

Процессы CLI и MCP с общим локальным кэшем пользователя обращаются к API arXiv по очереди, с интервалом не менее трёх секунд. При истечении бюджета ожидания из отчёта видно, что запрос не состоялся. Если сервис работает на нескольких компьютерах или под разными учётными записями, их запросы нужно согласовывать отдельно. Для метаданных, включая аннотации, arXiv указывает CC0. Условия использования текста рукописи указаны на странице самой работы. [Условия API arXiv](https://info.arxiv.org/help/api/tou.html)
