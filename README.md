# SPRUT Search

[English](#english) · [Русский](#русский)

![An octopus connects Crossref, DataCite, Europe PMC and ERIC to one research report with citations.](docs/assets/sprut-search.webp)

## English

SPRUT Search is a local research tool for people and AI agents. Ask a question in English or Russian. It searches public scientific indexes for papers, datasets and software. When it can match the question to a reusable passage, the report includes the article, the passage locator, a source link and the license. When only bibliographic records are available, you still get a reading list and a description of the gaps.

> What does F1 mean in the FAIR principles? Explain it in one sentence and show me where the authors say it.

For this question SPRUT found Wilkinson et al., Box 2, item F1. The principle calls for a globally unique and persistent identifier for data and metadata. You can follow the link and check the wording yourself. [Primary source](https://europepmc.org/articles/PMC4792175#bx2)

A field study of reflective pavements shows how to get from an open question to a checkable answer. The walkthrough follows the source from discovery to a specific sentence, then tests what happens when the proposed effect is reversed. [Worked research answer and reproducible calls](docs/answer-workflow.md)

In a blinded test on six studies, the web reviewer corrected all six deliberately altered drafts and kept all six accurate ones. The reviewer with optional SPRUT reached the same results using the web alone. Direct SPRUT checks left all twelve source-language claims unresolved. An earlier pilot with mandatory SPRUT had two timeouts in four reviews. [Controlled sign, unit and group changes](docs/controlled-claims.md) · [Earlier pilot](docs/answer-pilot.md)

### Install and try it

You need Python 3.10+ and, for live searches, internet access. Start in a local copy of this repository. These macOS/Linux commands install the CLI and its optional agent interface (MCP) in one environment.

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install '.[mcp]'
sprut-search research 'What does F1 mean in the FAIR principles?'
```

On Windows PowerShell, create the environment with `py -3 -m venv .venv`. Use `.\.venv\Scripts\python.exe -m pip install ".[mcp]"` and `.\.venv\Scripts\sprut-search.exe`. For CLI-only use, install with `python -m pip install .` inside the environment. The core uses the Python standard library. Default searches require no account, API key or payment. Some optional operations require the owner’s free credentials. Your agent host may have its own costs.

### Connect an agent

In an installed checkout, Codex or Claude Code can follow the project instructions and call the CLI. For MCP, register the local server on the computer **where the agent runs**. On macOS/Linux, run the matching command from the repository root.

| Client | Setup |
|---|---|
| Codex | `codex mcp add sprut-search -- "$PWD/.venv/bin/sprut-search" mcp --stdio` |
| Claude Code | `claude mcp add --scope local --transport stdio sprut-search -- "$PWD/.venv/bin/sprut-search" mcp --stdio` |
| Hermes Agent | `hermes -p PROFILE mcp add sprut_search --command "$PWD/.venv/bin/sprut-search" --args mcp --stdio` |

For Hermes, replace `PROFILE` with your research profile, select the tools and run `hermes -p PROFILE mcp test sprut_search`. Start a new chat. Ask the FAIR question above, or ask for a specific public registry record. In three unprompted chats our Hermes research agent chose SPRUT once. A temporary profile preference made it choose SPRUT on a repeated FAIR question. Its article quotation came from a separate web lookup after a full-text timeout. [Client setup and pilot](docs/agents.md)

### What you can ask

| Task | Example | What you get |
|---|---|---|
| Look up a finding | “How do beaver dams affect stream temperature?” | A relevant passage and its location, when available |
| Find papers | “Find studies about peer tutoring in schools” | Titles, years, identifiers, source links and indexes searched |
| Find data or software | “Find datasets about solar energy” | Registry records, object type, DOI and version if supplied |
| Check a reference | `sprut-search resolve ED288854` | An exact match for an ERIC ID, DOI, PMID or PMCID |
| Check a claim from one study | Give the agent one claim and its DOI | `verify_claim` returns a verdict, an explanation and the licensed passage when available |
| Read the number printed in a table | Give the agent the DOI and ask for the summer maximum at a particular site | `read_table` lists labels, then returns a cell with its row, column, units as printed and any table-wide note |
| Clarify a question | “Is this technology better?” | A request to specify the subject before searching |

### Search, evidence and privacy

A checked answer can be precise about what changed. In Weber and colleagues’ study, the difference in summer daily maximum water temperature between the site at river km 25.59 and the upstream control decreased by 0.56 °C after dam numbers increased. Table 4 reports `-0.56 (0.15)` in the column `Maximum / Δ°C (95% CI)`. This result applies to that site, season and comparison. [Weber et al., Table 4, Summer / 25.59](https://journals.plos.org/plosone/article?id=10.1371/journal.pone.0176313#pone.0176313.t004) · [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/)

General article searches use Crossref and Europe PMC. Education can add ERIC, astronomy or preprints can add arXiv, and clinical literature can add PubMed. Dataset searches use DataCite and Zenodo. Software searches use DataCite and GitHub. Records from multiple indexes can describe the same work.

Ask your agent naturally, for example “How many people lived in Armenia in 2021?” or “Was a result posted for trial NCT01206062?” The agent can call `sources_status(intent="statistics")` or `sources_status(intent="trials")` to choose a source and see how to phrase the lookup. For a known source, it can inspect `sources_status(source="world_bank")` directly. [Query guide](docs/query-guide.md#english) · [Source and operation coverage](docs/coverage.md)

`search` returns bibliographic records. `research` can inspect up to three works. The four original indexes receive requests for 12–20 candidates. Specialist catalog calls return up to ten. SPRUT ranks titles using the question and the original index positions. For questions about reflective pavements and pedestrian heat, an empty selection can trigger one additional Crossref query using broader terms. The passage still has to support the requested outcome and conditions. Publication-year filters apply to this sample. For specialized Russian questions, agents can supply English terms via `query_en`. Keep the population, outcome, comparison and other constraints when translating a query.

```sh
sprut-search sources --source world_bank
sprut-search catalog world_bank observation GEO/SP.POP.TOTL/2020
sprut-search catalog usgs search 2011-03-11/8 --limit 1
sprut-search read-table 10.1371/journal.pone.0176313 --table 'Table 4' --row 'Summer / 25.59' --column 'Maximum / Δ°C (95% CI)'
sprut-search verify-claim 10.1038/sdata.2016.18 'F1. (meta)data are assigned a globally unique and persistent identifier'
sprut-search search 'Find studies about peer tutoring' --dry-run
sprut-search research 'What does F1 mean in FAIR?' --id PMC4792175 --format json
sprut-search research 'What does F1 mean in FAIR?' --limit 1 --out fair-run
sprut-search resolve 10.7910/DVN/A9LPY7 --library bibliography.sqlite
sprut-search resolve 10.7910/DVN/A9LPY7 --library bibliography.sqlite --profile offline
```

Use `verify_claim` when the reader asks for verification or a disputed number, direction or quotation could change the answer. Pass one claim in the source language and the paper’s DOI. Keep the population, comparison, units and uncertainty. For `supports` or `contradicts`, cite the passage. After the first `insufficient`, finish from the best primary evidence available and say what remains open. Check again only if you already have a more precise SPRUT locator for this paper or a new primary study with its own DOI. [How agents check findings](docs/agents.md#checking-a-claim)

For numerical tables, start with `read_table(doi)` to discover labels. Table extraction supports JATS text tables with clear headers and unambiguous row labels. Image-only tables, separately credited material and ambiguous footnotes can remain unavailable.

**Private questions.** Before calling SPRUT, turn a question containing names, unpublished measurements or internal IDs into a public scientific question. Pass only that version in every argument. SPRUT pauses on explicit confidentiality markers and email addresses. Other identifying text can pass through. A DOI in a public question can trigger an exact lookup even when `query_en` is set. If external search is forbidden, use `--profile offline` with a saved CLI library and skip web search. If removing private details would change the question, ask which terms may be shared.

SPRUT keeps queries and results in memory by default. Live providers receive the search terms or identifier. Your chat host has its own retention policy. With `--library`, SPRUT saves bibliographic metadata to SQLite. Offline topic search covers the 2,000 most recent records, and exact lookups cover the full library. With `--out`, a new directory contains `report.md`, `run.json` (including the question), `sources.csv`, `coverage.json` and `evidence.jsonl`.

| Status | How to use it |
|---|---|
| `ok` | The operation succeeded. For findings, read the cited passage in context and check that it answers the question. |
| `partial` | Use the available records or evidence and report the gap. |
| `empty` | No match was found in the retrieved sample. |
| `needs_clarification` | Ask the user the returned question. |
| `source_error` / `not_called` | All attempted sources failed, or the operation was skipped. Check coverage for the reason. |

SPRUT is most useful for tracing a citation, resolving an identifier, or handing an agent a record of which indexes it searched and which passages it read. SPRUT reads eligible JATS passages from Europe PMC and PubMed Central. If the article text is unavailable, it can check an author abstract deposited in Crossref when the publisher’s license for the version of record allows reuse. The answer identifies that evidence as an abstract. Passage matching is heuristic. Check hypotheses against observed results and verify numerical notation in the original article. A dataset DOI alone does not establish file access. `integrity=unknown` means the index supplied no recognized status signal. Systematic reviews and quantitative synthesis need a broader search and expert assessment. [Verification and limitations](docs/verification.md) · [Source policies](docs/sources.md) (both in Russian)

### Author and community

Aleksei Ulianov shares work on personal AI agents through these channels. **AI Операционка** is a separate paid subscription for agent materials.

[YouTube](https://www.youtube.com/@alekseiulianov) · [Sprut AI on Telegram](https://t.me/Sprut_AI) · [Community chat](https://t.me/+eH-qNIDmud8zNDZi) · [AI Операционка](https://t.me/tribute/app?startapp=sJyg) · [ORCID](https://orcid.org/0009-0001-5142-2524)

[Contributing](CONTRIBUTING.md) · [Acknowledgments](ACKNOWLEDGMENTS.md) · [MIT license](LICENSE)

---

## Русский

SPRUT Search — локальный инструмент научного поиска для человека и ИИ-агента. Задайте вопрос на русском или английском. Программа ищет статьи, данные и научное ПО в открытых индексах. Если удалось подобрать разрешённый к использованию фрагмент, отчёт содержит статью, место в тексте, ссылку и лицензию. Если доступны только библиографические записи, вы получите список для чтения и пояснение, чего не хватило для ответа.

> Что означает F1 в принципах FAIR? Объясни в одном предложении и покажи, где это написано.

На этом вопросе SPRUT нашёл статью Wilkinson и соавторов, блок 2, пункт F1. Согласно этому пункту, данным и метаданным присваивают глобально уникальный и постоянный идентификатор. По ссылке можно сверить формулировку. [Первоисточник](https://europepmc.org/articles/PMC4792175#bx2)

На примере отражающих покрытий можно проследить весь путь от открытого вопроса до конкретного предложения в научной работе и увидеть, как меняется вердикт при подмене направления эффекта. [Пример ответа и воспроизводимые вызовы](docs/answer-workflow.md#от-открытого-вопроса-до-проверяемого-ответа)

В слепом тесте по шести исследованиям веб-агент исправил все шесть намеренных подмен и сохранил все шесть верных утверждений. Агент с доступным SPRUT получил тот же результат, обратившись только к вебу. При прямой проверке SPRUT оставил все двенадцать тезисов открытыми. В раннем пилоте с обязательным вызовом SPRUT две из четырёх проверок завершились по тайм-ауту. [Проверка подмен знака, единицы и группы](docs/controlled-claims.md) · [Предыдущий пилот](docs/answer-pilot.md)

### Установка и первый вопрос

Нужен Python 3.10 или новее. Для живого поиска нужен интернет. Начните в локальной копии репозитория. Эти команды для macOS/Linux устанавливают CLI и дополнение для подключения агента (MCP) в одну среду.

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install '.[mcp]'
sprut-search research 'Что означает F1 в принципах FAIR?'
```

В Windows PowerShell создайте среду командой `py -3 -m venv .venv`. Используйте `.\.venv\Scripts\python.exe -m pip install ".[mcp]"` и `.\.venv\Scripts\sprut-search.exe`. Если нужен только CLI, в активной среде достаточно `python -m pip install .`. Ядро работает на стандартной библиотеке Python. Поиск по умолчанию доступен без аккаунта, ключа и оплаты. Для отдельных дополнительных операций нужно бесплатное личное подключение. У самого агента может быть свой тариф.

### Подключение агента

В установленной рабочей копии Codex или Claude Code может воспользоваться CLI по инструкциям проекта. Для подключения SPRUT к клиенту агента зарегистрируйте локальный сервер MCP на компьютере, **где работает агент**. В macOS/Linux запустите подходящую команду из корня репозитория.

| Клиент | Подключение |
|---|---|
| Codex | `codex mcp add sprut-search -- "$PWD/.venv/bin/sprut-search" mcp --stdio` |
| Claude Code | `claude mcp add --scope local --transport stdio sprut-search -- "$PWD/.venv/bin/sprut-search" mcp --stdio` |
| Hermes Agent | `hermes -p PROFILE mcp add sprut_search --command "$PWD/.venv/bin/sprut-search" --args mcp --stdio` |

В Hermes замените `PROFILE` именем исследовательского профиля, выберите инструменты и выполните `hermes -p PROFILE mcp test sprut_search`. Откройте новый чат. Задайте вопрос про FAIR или попросите проверить запись реестра. В трёх свободных чатах Туко один раз сам выбрал SPRUT. С одной строкой предпочтения в копии профиля он выбрал его и на повторном вопросе о FAIR. После тайм-аута чтения цитату агент проверил отдельно через веб. [Подключение и протокол пилота](docs/agents.md)

### Что можно спросить

| Задача | Пример | Что вернётся |
|---|---|---|
| Найти результат исследования | «Как бобровые плотины влияют на температуру ручья?» | Подходящий фрагмент и место в статье, если они доступны |
| Найти публикации | «Найди исследования о взаимном обучении школьников» | Названия, годы, идентификаторы, ссылки и список опрошенных баз |
| Найти данные или ПО | «Найди наборы данных о солнечной энергии» | Карточки, тип объекта, DOI и версия, если она указана |
| Сверить ссылку | `sprut-search resolve ED288854` | Точное совпадение по ERIC ID, DOI, PMID или PMCID |
| Проверить тезис одной работы | Передайте агенту одно утверждение и DOI | `verify_claim` вернёт вывод, объяснение и доступный подтверждающий или противоречащий фрагмент |
| Прочитать число в таблице | Дайте DOI и попросите найти летний максимум на нужном участке | `read_table` покажет подписи, затем вернёт значение с заголовками, единицами из статьи и общим примечанием |
| Уточнить постановку | «Эта технология лучше?» | Вопрос о предмете исследования перед поиском |

### Поиск, доказательства и приватность

Вот как выглядит ответ, который можно перепроверить. В исследовании Вебера и соавторов после увеличения числа плотин разница между летними суточными максимумами температуры воды на отметке 25,59 км и на контрольном участке выше по течению уменьшилась на 0,56 °C. В таблице 4 этому соответствует ячейка `-0.56 (0.15)` в столбце `Maximum / Δ°C (95% CI)`. Этот результат относится к указанным участкам, сезону и сравнению. [Вебер и соавт., таблица 4, строка Summer / 25.59](https://journals.plos.org/plosone/article?id=10.1371/journal.pone.0176313#pone.0176313.t004) · [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/)

Обычный поиск статей использует Crossref и Europe PMC. Для образования добавляется ERIC, для астрономии и препринтов — arXiv, для клинической литературы — PubMed. Наборы данных ищутся в DataCite и Zenodo, научное ПО — в DataCite и GitHub. Карточки разных индексов могут описывать одну работу.

Спросите агента своими словами, например «Сколько человек жило в Армении в 2021 году?» или «Опубликовали ли результаты испытания NCT01206062?». Агент может вызвать `sources_status(intent="statistics")` или `sources_status(intent="trials")`, чтобы выбрать источник и увидеть правила запроса. Для известной базы сразу подойдёт `sources_status(source="world_bank")`. [Как задавать запросы](docs/query-guide.md#русский) · [Источники и методы](docs/coverage.md)

`search` подбирает карточки. `research` может прочитать фрагменты до трёх работ. Для четырёх исходных индексов размер запрашиваемой выборки составляет 12–20 карточек, для профильных каталогов — до десяти. SPRUT оценивает заголовки с учётом вопроса и позиции работы в выдаче базы. Если отбор пуст, для вопросов о дорожном покрытии и тепловой нагрузке пешехода возможен ещё один запрос в Crossref с более широкими терминами. Для вывода по-прежнему нужен фрагмент с нужным показателем и условиями. Фильтры года публикации применяются к этой выборке. Для узкой русскоязычной темы агент может передать английские термины через `query_en`. При переводе важно сохранить условия вопроса, в том числе выборку, сравнение и измеряемый результат.

```sh
sprut-search sources --source world_bank
sprut-search catalog world_bank observation GEO/SP.POP.TOTL/2020
sprut-search catalog usgs search 2011-03-11/8 --limit 1
sprut-search read-table 10.1371/journal.pone.0176313 --table 'Table 4' --row 'Summer / 25.59' --column 'Maximum / Δ°C (95% CI)'
sprut-search verify-claim 10.1038/sdata.2016.18 'F1. (meta)data are assigned a globally unique and persistent identifier'
sprut-search search 'Найди исследования о взаимном обучении школьников' --query-en 'peer tutoring in schools' --dry-run
sprut-search research 'Что означает F1 в принципах FAIR?' --id PMC4792175 --format json
sprut-search research 'Что означает F1 в принципах FAIR?' --limit 1 --out fair-run
sprut-search resolve 10.7910/DVN/A9LPY7 --library bibliography.sqlite
sprut-search resolve 10.7910/DVN/A9LPY7 --library bibliography.sqlite --profile offline
```

Используйте `verify_claim`, когда читатель просит проверить тезис или ответ зависит от спорного числа, направления эффекта или цитаты. Передайте один тезис на языке статьи и её DOI. Сохраните группу, сравнение, единицы и погрешность. При `supports` и `contradicts` укажите фрагмент статьи. После первого `insufficient` завершите ответ по лучшим доступным первичным данным и поясните, что осталось неясным. Ещё одна проверка оправдана, если уже найден более точный локатор SPRUT для этой статьи или новая первичная работа со своим DOI. [Как агенту проверять выводы](docs/agents.md#проверка-тезиса)

Чтобы узнать подписи таблиц, начните с `read_table(doi)`. SPRUT читает размеченные текстовые таблицы JATS с однозначными заголовками и строками. Таблицы в виде картинок, заимствованные материалы и неоднозначные сноски могут остаться недоступными.

**Частные вопросы.** До вызова SPRUT переформулируйте вопрос с именами, неопубликованными измерениями или внутренними ID в общедоступных научных терминах. Во всех аргументах передавайте только эту формулировку. SPRUT останавливает сетевой поиск при явной пометке конфиденциальности или адресе электронной почты. Остальные идентифицирующие детали может распознать только человек или агент. DOI в публичном вопросе может уйти в индекс даже при заполненном `query_en`. При запрете внешнего поиска используйте `--profile offline` с сохранённой библиотекой CLI и пропустите веб-поиск. Если удаление деталей меняет смысл, уточните у человека допустимые термины.

По умолчанию SPRUT хранит вопросы и результаты в памяти. При живом поиске базы получают поисковые слова или идентификатор. У хоста чата свои правила хранения. Через `--library` можно сохранить библиографические сведения в SQLite. Офлайн-поиск по теме просматривает 2000 последних записей, точное разрешение ищет ID по всей библиотеке. Выгрузка `--out` создаёт новую папку с `report.md`, `run.json` (в том числе вопросом), `sources.csv`, `coverage.json` и `evidence.jsonl`.

| Статус | Как читать |
|---|---|
| `ok` | Операция выполнена. Для содержательного вывода откройте указанный фрагмент и проверьте, что он отвечает на вопрос. |
| `partial` | Используйте доступные карточки или доказательства и укажите, что проверить не удалось. |
| `empty` | В просмотренной выборке совпадений нет. |
| `needs_clarification` | Задайте человеку возвращённый вопрос. |
| `source_error` / `not_called` | Все вызванные источники завершились ошибкой или операция пропущена. Причина указана в отчёте о покрытии. |

SPRUT особенно полезен, когда нужно проверить цитату, найти работу по идентификатору или передать агенту отчёт о том, где прошёл поиск и что удалось прочитать. SPRUT читает разрешённые фрагменты JATS в Europe PMC и PubMed Central. Если текст статьи недоступен, инструмент может проверить авторскую аннотацию в Crossref при подходящей лицензии издателя на опубликованную версию. В ответе такие данные отмечены как сведения из аннотации. Фрагменты подбираются по эвристическим правилам. Сверяйте гипотезы с наблюдаемыми результатами, а запись чисел — с оригиналом. DOI датасета сам по себе не подтверждает доступ к файлам. Флаг `integrity=unknown` означает, что индекс не дал распознанного сигнала о статусе работы. Для систематического обзора и количественных выводов нужны более широкий поиск и экспертная оценка. [Проверки и ограничения](docs/verification.md) · [Условия источников](docs/sources.md)

### Автор и сообщество

Алексей Ульянов рассказывает о персональных ИИ-агентах на своих площадках. **AI Операционка** — отдельная платная подписка с материалами для работы с агентами.

[YouTube](https://www.youtube.com/@alekseiulianov) · [Telegram-канал Sprut AI](https://t.me/Sprut_AI) · [Чат сообщества](https://t.me/+eH-qNIDmud8zNDZi) · [AI Операционка](https://t.me/tribute/app?startapp=sJyg) · [ORCID](https://orcid.org/0009-0001-5142-2524)

[Вклад в проект](CONTRIBUTING.md) · [Происхождение](ACKNOWLEDGMENTS.md) · [Лицензия MIT](LICENSE)

FRED integration notice: This product uses the FRED® API but is not endorsed or certified by the Federal Reserve Bank of St. Louis.
