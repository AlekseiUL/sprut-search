# SPRUT Search

[English](#english) · [Русский](#русский)

![A silver octopus at the center of a branching network labeled Crossref, PubMed, Zenodo, World Bank, USGS and Software Heritage.](docs/assets/sprut-search.webp)

## English

**SPRUT Search helps you trace a scientific answer back to its source.** Ask a question in English or Russian from the command line or through an AI agent. Find papers and datasets, check a software release, or look up a statistic for a particular place and year. When SPRUT finds a relevant passage it can share, you get the authors, a link, the location in the paper and the license. If it finds only a citation, the report tells you what still needs checking.

> **What does F1 mean in the FAIR principles?** Wilkinson and colleagues say that data and metadata receive a globally unique, persistent identifier. SPRUT located the statement in **Box 2, item F1**. [Read Box 2](https://pmc.ncbi.nlm.nih.gov/articles/PMC4792175/#bx2) · [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)

### What you can look up

| Your question | Where SPRUT looks | What you can check |
|---|---|---|
| What did a study find? | Crossref, Europe PMC, PubMed Central | A passage in the paper or in a licensed abstract, with its location. For an eligible text table, you can request a specific row and column. |
| Which papers studied peer tutoring? | ERIC and publication indexes | Titles, authors, identifiers and links to the original works. |
| Which files belong to this dataset? Which software version was released? | Zenodo, DataCite, GitHub | The file manifest for a deposit, the version recorded for a dataset, or a software release tag, depending on the source. |
| How many people lived in Armenia in 2021? | World Bank | The observation for the country, indicator and year, with units and a source link. |
| Were results posted for trial NCT01206062? | ClinicalTrials.gov | The posting status and count of listed outcome measures. To assess a treatment effect, follow up in the primary study. |

The catalog lists **97 sources and 133 operations**. In live checks recorded on 28 November 2026, **110 operations across 76 sources** returned a record with default access. Of the remaining operations, 13 have an adapter awaiting a successful live check, 8 require a manual visit and 2 are blocked. A question uses selected sources. For some specialist databases the available lookup is a release label or an index update date. [Full catalog with examples and check results](docs/coverage.md) · [Query guide](docs/query-guide.md#english)

### Install and try it

You need Git and Python 3.10 or later for the commands below. Default online searches work without an account or API key. Run these commands on macOS or Linux.

```sh
git clone https://github.com/AlekseiUL/sprut-search.git
cd sprut-search
python3 -m venv .venv
. .venv/bin/activate
python -m pip install '.[mcp]'
sprut-search research 'What does F1 mean in the FAIR principles?'
```

On Windows, clone the repository and open PowerShell in its directory. Run `py -3 -m venv .venv`, then `.\.venv\Scripts\python.exe -m pip install ".[mcp]"`. Use `.\.venv\Scripts\sprut-search.exe` to run the examples. For the CLI alone, install `.` in place of `.[mcp]`. The CLI uses the Python standard library.

```sh
sprut-search search 'Find studies about peer tutoring'
sprut-search resolve 10.1038/sdata.2016.18
sprut-search sources --intent statistics
sprut-search catalog world_bank observation ARM/SP.POP.TOTL/2021
sprut-search check-quantity '14 μcd/m²' '0.014 mcd/m²'
```

When preparing a numerical answer, keep the source’s unit alongside its value. The local `check-quantity` command compares the value in the source with the value in your draft, including a change of prefix. Keep the passage and its link for the scientific interpretation.

For a range, compare each endpoint with its unit and multiplier. For example, `sprut-search check-quantity '1.1 million tonnes' '1.1 billion kilograms'` checks the lower endpoint. Repeat with the upper endpoint.

### Use it with an agent

SPRUT runs as a local Model Context Protocol (MCP) server. On the computer where the agent runs, use the matching command from the repository root (macOS/Linux).

| Agent | Setup |
|---|---|
| Codex | `codex mcp add sprut-search -- "$PWD/.venv/bin/sprut-search" mcp --stdio` |
| Claude Code | `claude mcp add --scope local --transport stdio sprut-search -- "$PWD/.venv/bin/sprut-search" mcp --stdio` |
| Hermes Agent | `hermes -p PROFILE mcp add sprut_search --command "$PWD/.venv/bin/sprut-search" --args mcp --stdio` |

In Hermes, replace `PROFILE` with the profile name, select the tools and run `hermes -p PROFILE mcp test sprut_search`. Start a new chat and try the FAIR question above. For a one-shot client, `sprut-search-call help catalog` shows the installed tool’s arguments and a runnable example. Agents can use `sources_status` to see which source fits a question and `catalog` to request its record. [Client setup and tested workflows](docs/agents.md)

### How to read a result

For a time-limited answer, an agent can request a concise report with `sprut-search-call --brief research`. Cite each finding at its location in the primary source. If a requested result is missing, say which one and why. [One-shot example](docs/agents.md#one-shot-use-from-a-terminal) · [Timed tests with a Hermes researcher](docs/tuco-answer-delivery.md) · [Comparing two papers when one source is slow](docs/research-quality-pilot.md) · [Finding studies that ran a particular framework](docs/framework-discovery-pilot.md) · [From a SPRUT passage to a delivered Hermes answer](docs/tuco-native-delivery.md)

- **Research findings.** `research` can examine up to three works from a ranked sample. Inspect the cited passage for the group, comparison and outcome. `partial` identifies missing evidence or a source failure. `empty` refers to the retrieved sample. The report distinguishes article text from a publisher-deposited abstract. A systematic review needs a broader search and an assessment of study quality. [Worked example on reflective pavements](docs/answer-workflow.md) · [Search and verification limits](docs/verification.md) · [Paired tests of source-backed answers](docs/source-coverage-pilot.md)
- **Claim and table checks.** Give `verify_claim` one claim in the paper’s language and its DOI. Read the cited passage for `supports` or `contradicts`. With `insufficient`, the claim remains open. Use `read_table` to list table labels and then request a cell with its row, column and notes. In a blinded test on six studies, the automatic verifier returned `insufficient` for all six accurate and all six deliberately altered drafts. Agents given optional SPRUT access corrected all six altered drafts and kept all six accurate ones using the web alone. [Blinded comparison](docs/controlled-claims.md) · [Natural-draft pilot](docs/answer-pilot.md) · [Claim-check benchmark](docs/claim-benchmark.md)
- **Privacy and offline use.** Online sources receive the search terms or identifier. Use public wording in every argument and keep personal details, unpublished data and credentials out of queries. Save bibliographic metadata with `--library bibliography.sqlite`, then use the same library with `--profile offline` for local lookups. With `--out NEW_DIRECTORY`, the exported report includes your question. Your agent host may also keep chat history. [Source policies](docs/sources.md) · [Optional access settings](docs/access.md)

### Author and community

Aleksei Ulianov shares his work on personal AI agents on YouTube and Telegram. **AI Операционка** is a separate paid subscription. [YouTube](https://www.youtube.com/@alekseiulianov) · [Sprut AI on Telegram](https://t.me/Sprut_AI) · [Community chat](https://t.me/+eH-qNIDmud8zNDZi) · [AI Операционка](https://t.me/tribute/app?startapp=sJyg) · [ORCID](https://orcid.org/0009-0001-5142-2524)

[Contributing](CONTRIBUTING.md) · [Acknowledgments](ACKNOWLEDGMENTS.md) · [Code license (MIT)](LICENSE) · [Country-name data license](src/sprut_search/data/LICENSE-UNICODE.txt)

---

## Русский

**SPRUT Search помогает найти научный ответ и проверить его по первоисточнику.** Задайте вопрос на русском или английском в командной строке или в чате с ИИ-агентом. Можно найти статьи и наборы данных, уточнить версию программы или узнать статистику для конкретной страны и года. Если SPRUT находит подходящий фрагмент с разрешением на использование, в отчёте будут авторы, ссылка, место в статье и лицензия. Если нашлась только карточка работы, отчёт покажет, что ещё предстоит проверить.

> **Что означает F1 в принципах FAIR?** Уилкинсон и соавторы пишут, что данным и метаданным присваивают глобально уникальный и постоянный идентификатор. SPRUT нашёл это требование во **вставке 2, пункте F1**. [Открыть вставку в статье](https://pmc.ncbi.nlm.nih.gov/articles/PMC4792175/#bx2) · [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)

### Что можно спросить

| Вопрос | Где искать | Что можно проверить |
|---|---|---|
| Что показало исследование? | Crossref, Europe PMC, PubMed Central | Фрагмент статьи или аннотации с указанием места и лицензии. В доступной текстовой таблице можно запросить конкретную строку и столбец. |
| Какие работы посвящены взаимному обучению школьников? | ERIC и библиографические индексы | Названия, авторов, идентификаторы и ссылки на работы. |
| Какие файлы вошли в набор данных? Какая версия программы вышла? | Zenodo, DataCite, GitHub | Список файлов публикации, указанную версию набора или тег релиза программы — в зависимости от источника. |
| Сколько человек жило в Армении в 2021 году? | Всемирный банк | Значение показателя для страны и года, единицы и ссылку на запись. |
| Опубликованы ли результаты испытания NCT01206062? | ClinicalTrials.gov | Статус публикации результатов и число перечисленных показателей. Для вывода об эффекте лечения нужна первичная работа. |

В каталоге **97 источников и 133 операции**. При проверках 28 ноября 2026 года **110 операций в 76 источниках** вернули реальную запись со стандартным доступом. Ещё 13 операций реализованы и ожидают успешной проверки, для 8 нужен ручной поиск, 2 заблокированы. Для каждого вопроса SPRUT выбирает подходящие источники. У некоторых профильных баз можно запросить только сведения о выпуске или дате обновления индекса. [Полный каталог с примерами и результатами проверок](docs/coverage.md) · [Как задать запрос](docs/query-guide.md#русский)

### Установка и первый вопрос

Для команд ниже нужны Git и Python 3.10 или новее. Обычный онлайн-поиск работает без аккаунта и API-ключа. В macOS и Linux выполните команды ниже.

```sh
git clone https://github.com/AlekseiUL/sprut-search.git
cd sprut-search
python3 -m venv .venv
. .venv/bin/activate
python -m pip install '.[mcp]'
sprut-search research 'Что означает F1 в принципах FAIR?'
```

В Windows склонируйте репозиторий и откройте PowerShell в его папке. Выполните `py -3 -m venv .venv`, затем `.\.venv\Scripts\python.exe -m pip install ".[mcp]"`. Для запуска примеров используйте `.\.venv\Scripts\sprut-search.exe`. Если нужна только командная строка, при установке укажите `.` вместо `.[mcp]`. Для неё достаточно стандартной библиотеки Python.

```sh
sprut-search search 'Найди исследования о взаимном обучении школьников' --query-en 'peer tutoring in schools'
sprut-search resolve 10.1038/sdata.2016.18
sprut-search sources --intent statistics
sprut-search catalog world_bank observation ARM/SP.POP.TOTL/2021
sprut-search check-quantity '14 μcd/m²' '0.014 mcd/m²'
```

Сохраняйте единицу из первоисточника рядом с числом. Локальная команда `check-quantity` сравнивает значение в источнике со значением в черновике, в том числе при смене приставки. Для научного вывода приложите фрагмент статьи и ссылку.

Проверяйте обе границы диапазона вместе с единицами и множителями. Например, команда `sprut-search check-quantity '1,1 млн тонн' '1,1 млрд кг'` проверяет нижнюю границу. Затем сравните верхнюю.

### Как подключить агента

SPRUT работает как локальный сервер MCP. На компьютере, где запущен агент, откройте папку репозитория и выполните команду для своего клиента (macOS/Linux).

| Агент | Команда |
|---|---|
| Codex | `codex mcp add sprut-search -- "$PWD/.venv/bin/sprut-search" mcp --stdio` |
| Claude Code | `claude mcp add --scope local --transport stdio sprut-search -- "$PWD/.venv/bin/sprut-search" mcp --stdio` |
| Hermes Agent | `hermes -p PROFILE mcp add sprut_search --command "$PWD/.venv/bin/sprut-search" --args mcp --stdio` |

В Hermes подставьте имя профиля вместо `PROFILE`, выберите инструменты и выполните `hermes -p PROFILE mcp test sprut_search`. В новом чате задайте вопрос про FAIR из примера выше. В разовом клиенте `sprut-search-call help catalog` покажет аргументы установленной операции и готовый пример вызова. Через `sources_status` агент может узнать, какая база подходит для запроса, а через `catalog` — получить запись из этой базы. [Подключение и проверка клиентов](docs/agents.md)

### Как читать результат

Когда время на ответ ограничено, агент может запросить короткий отчёт через `sprut-search-call --brief research`. Каждый вывод сопровождайте ссылкой на место в первоисточнике. Если один из результатов установить не удалось, укажите, какой именно и почему. [Пример разового вызова](docs/agents.md#one-shot-use-from-a-terminal) · [Испытания доставки ответа Туко](docs/tuco-answer-delivery.md#русский) · [Проверка двух работ при задержке источника](docs/research-quality-pilot.md#русский) · [Поиск исследований по применённому фреймворку](docs/framework-discovery-pilot.md#русский) · [Как Туко доставляет ответ из фрагмента SPRUT](docs/tuco-native-delivery.md#русский)

- **Вывод исследования.** Команда `research` может проверить до трёх работ из поисковой выдачи. Откройте указанный фрагмент и сверьте группу, сравнение и показатель. При статусе `partial` в отчёте видно, каких данных не хватило или какой источник не ответил. Статус `empty` относится к просмотренной выборке. У фрагмента указано, взят ли он из текста статьи или из аннотации издателя. Для систематического обзора нужны более широкий поиск и оценка качества исследований. [Пример с отражающим дорожным покрытием](docs/answer-workflow.md#от-открытого-вопроса-до-проверяемого-ответа) · [Проверки и ограничения](docs/verification.md) · [Парные испытания ответов со ссылками](docs/source-coverage-pilot.md#русский)
- **Проверка тезиса или числа.** Передайте в `verify_claim` один тезис на языке работы и её DOI. При `supports` и `contradicts` можно прочитать фрагмент с обоснованием, при `insufficient` вопрос остаётся открытым. Через `read_table` можно получить подписи таблицы, затем запросить ячейку со строкой, столбцом и примечаниями. В слепой проверке по шести исследованиям инструмент вернул `insufficient` для всех шести верных и всех шести намеренно искажённых тезисов. Агенты с доступом к SPRUT исправили все шесть подмен и сохранили все шесть верных тезисов с помощью одного лишь веб-поиска. [Слепая проверка](docs/controlled-claims.md) · [Проверка черновиков агента](docs/answer-pilot.md) · [Сравнение способов проверки тезисов](docs/claim-benchmark.md)
- **Приватность и офлайн-поиск.** При сетевом поиске базы получают поисковые слова или идентификатор. Во всех аргументах используйте общедоступную формулировку без персональных данных, неопубликованных измерений и учётных данных. Чтобы искать офлайн, сохраните библиографические записи через `--library bibliography.sqlite`, затем укажите ту же библиотеку и `--profile offline`. При экспорте через `--out НОВАЯ_ПАПКА` в отчёт попадает и ваш вопрос. Клиент агента может отдельно хранить историю чата. [Условия источников](docs/sources.md) · [Настройки дополнительного доступа](docs/access.md)

### Автор и сообщество

Алексей Ульянов рассказывает о персональных ИИ-агентах на YouTube и в Telegram. **AI Операционка** — отдельная платная подписка. [YouTube](https://www.youtube.com/@alekseiulianov) · [Telegram-канал Sprut AI](https://t.me/Sprut_AI) · [Чат сообщества](https://t.me/+eH-qNIDmud8zNDZi) · [AI Операционка](https://t.me/tribute/app?startapp=sJyg) · [ORCID](https://orcid.org/0009-0001-5142-2524)

[Вклад в проект](CONTRIBUTING.md) · [Благодарности](ACKNOWLEDGMENTS.md) · [Лицензия кода (MIT)](LICENSE) · [Лицензия данных о названиях стран](src/sprut_search/data/LICENSE-UNICODE.txt)

This product uses the FRED® API but is not endorsed or certified by the Federal Reserve Bank of St. Louis.
