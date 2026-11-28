# SPRUT Search

[English](#english) · [Русский](#русский)

![An octopus connects Crossref, DataCite, Europe PMC and ERIC to one research report with citations.](docs/assets/sprut-search.webp)

## English

SPRUT Search is a local research tool for people and AI agents. Ask a question in English or Russian. It searches public scientific indexes for papers, datasets and software. When it can match the question to a reusable passage, the report includes the article, the passage locator, a source link and the license. When only bibliographic records are available, you still get a reading list and a description of the gaps.

> What does F1 mean in the FAIR principles? Explain it in one sentence and show me where the authors say it.

For this question SPRUT found Wilkinson et al., Box 2, item F1. The principle calls for a globally unique and persistent identifier for data and metadata. You can follow the link and check the wording yourself. [Primary source](https://europepmc.org/articles/PMC4792175#bx2)

### Install and try it

You need Python 3.10+ and, for live searches, internet access. Start in a local copy of this repository. These macOS/Linux commands install the CLI and its optional agent interface (MCP) in one environment.

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install '.[mcp]'
sprut-search research 'What does F1 mean in the FAIR principles?'
```

On Windows PowerShell, create the environment with `py -3 -m venv .venv`. Use `.\.venv\Scripts\python.exe -m pip install ".[mcp]"` and `.\.venv\Scripts\sprut-search.exe`. For CLI-only use, install with `python -m pip install .` inside the environment. The core uses the Python standard library. The enabled search services require no account, API key or payment. Your agent host may have its own costs.

### Connect an agent

In an installed checkout, Codex or Claude Code can follow the project instructions and call the CLI. For MCP, register the local server on the computer **where the agent runs**. On macOS/Linux, run the matching command from the repository root.

| Client | Setup |
|---|---|
| Codex | `codex mcp add sprut-search -- "$PWD/.venv/bin/sprut-search" mcp --stdio` |
| Claude Code | `claude mcp add --scope local --transport stdio sprut-search -- "$PWD/.venv/bin/sprut-search" mcp --stdio` |
| Hermes Agent | `hermes -p PROFILE mcp add sprut_search --command "$PWD/.venv/bin/sprut-search" --args mcp --stdio` |

For Hermes, replace `PROFILE` with your existing research profile, confirm the tools to enable, then run `hermes -p PROFILE mcp test sprut_search`. You can also [configure the server in YAML](docs/agents.md#hermes-agent). On Windows, use the full path to `.venv\Scripts\sprut-search.exe`. Open a new agent chat and try the FAIR question above. The server exposes `research`, `search`, `resolve`, `read_evidence` and `sources_status`. In one FAIR test, Codex selected SPRUT on its own. In three fresh chats outside the project it used web search each time. To request the evidence workflow explicitly, ask “Use SPRUT’s research tool and check the cited passage.” Tool calls were also verified in Hermes and Claude Code. [Client test details, in Russian](docs/agents.md#проверенные-клиенты)

### What you can ask

| Task | Example | What you get |
|---|---|---|
| Look up a finding | “How do beaver dams affect stream temperature?” | A relevant passage and its location, when available |
| Find papers | “Find studies about peer tutoring in schools” | Titles, years, identifiers, source links and indexes searched |
| Find data or software | “Find datasets about solar energy” | Registry records, object type, DOI and version if supplied |
| Check a reference | `sprut-search resolve ED288854` | An exact match for an ERIC ID, DOI, PMID or PMCID |
| Clarify a question | “Is this technology better?” | A request to specify the subject before searching |

### Search, evidence and privacy

Most article questions go to Crossref and Europe PMC. Education questions can also use ERIC. Data and software searches go to DataCite. OpenML and the USGS Earthquake Catalog are additional links for manual exploration. [Source guide, in Russian](docs/discovery.md)

`search` returns bibliographic records. `research` can inspect up to three works. Each search requests 12–20 candidates. SPRUT ranks titles using the question and the original index positions. For questions about reflective pavements and pedestrian heat, an empty selection can trigger one additional Crossref query using broader terms. The passage still has to support the requested outcome and conditions. Publication-year filters apply to this sample. For specialized Russian questions, agents can supply English terms via `query_en`. Keep the population, outcome, comparison and other constraints when translating a query.

```sh
sprut-search sources
sprut-search search 'Find studies about peer tutoring' --dry-run
sprut-search research 'What does F1 mean in FAIR?' --id PMC4792175 --format json
sprut-search research 'What does F1 mean in FAIR?' --limit 1 --out fair-run
sprut-search resolve 10.7910/DVN/A9LPY7 --library bibliography.sqlite
sprut-search resolve 10.7910/DVN/A9LPY7 --library bibliography.sqlite --profile offline
```

**Private questions.** Before calling SPRUT, turn a question containing names, unpublished measurements or internal IDs into a public scientific question. Pass only that version in every argument. A DOI embedded in `question` can trigger a live lookup even when `query_en` is set. If external search is forbidden, use `--profile offline` with a saved CLI library and skip web search. If removing private details would change the question, ask which terms may be shared.

SPRUT keeps queries and results in memory by default. Live providers receive the search terms or identifier. Your chat host has its own retention policy. With `--library`, SPRUT saves bibliographic metadata to SQLite. Offline topic search covers the 2,000 most recent records, and exact lookups cover the full library. With `--out`, a new directory contains `report.md`, `run.json` (including the question), `sources.csv`, `coverage.json` and `evidence.jsonl`.

| Status | How to use it |
|---|---|
| `ok` | The operation succeeded. For findings, read the cited passage in context and check that it answers the question. |
| `partial` | Use the available records or evidence and report the gap. |
| `empty` | No match was found in the retrieved sample. |
| `needs_clarification` | Ask the user the returned question. |
| `source_error` / `not_called` | All attempted sources failed, or the operation was skipped. Check coverage for the reason. |

SPRUT is most useful for tracing a citation, resolving an identifier, or handing an agent a record of which indexes it searched and which passages it read. Full-text reading is limited to eligible passages in Europe PMC’s JATS XML. Passage matching is heuristic. Check hypotheses against observed results and verify numerical notation in the original article. A dataset DOI alone does not establish file access. `integrity=unknown` means the index supplied no recognized status signal. Systematic reviews and quantitative synthesis need a broader search and expert assessment. [Verification and limitations](docs/verification.md) · [Source policies](docs/sources.md) (both in Russian)

### Author and community

Aleksei Ulianov shares work on personal AI agents through these channels. **AI Операционка** is a separate paid subscription for agent materials.

[YouTube](https://www.youtube.com/@alekseiulianov) · [Sprut AI on Telegram](https://t.me/Sprut_AI) · [Community chat](https://t.me/+eH-qNIDmud8zNDZi) · [AI Операционка](https://t.me/tribute/app?startapp=sJyg) · [ORCID](https://orcid.org/0009-0001-5142-2524)

[Contributing](CONTRIBUTING.md) · [Acknowledgments](ACKNOWLEDGMENTS.md) · [MIT license](LICENSE)

---

## Русский

SPRUT Search — локальный инструмент научного поиска для человека и ИИ-агента. Задайте вопрос на русском или английском. Программа ищет статьи, данные и научное ПО в открытых индексах. Если удалось подобрать разрешённый к использованию фрагмент, отчёт содержит статью, место в тексте, ссылку и лицензию. Если доступны только библиографические записи, вы получите список для чтения и пояснение, чего не хватило для ответа.

> Что означает F1 в принципах FAIR? Объясни в одном предложении и покажи, где это написано.

На этом вопросе SPRUT нашёл статью Wilkinson и соавторов, блок 2, пункт F1. Согласно этому пункту, данным и метаданным присваивают глобально уникальный и постоянный идентификатор. По ссылке можно сверить формулировку. [Первоисточник](https://europepmc.org/articles/PMC4792175#bx2)

### Установка и первый вопрос

Нужен Python 3.10 или новее. Для живого поиска нужен интернет. Начните в локальной копии репозитория. Эти команды для macOS/Linux устанавливают CLI и дополнение для подключения агента (MCP) в одну среду.

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install '.[mcp]'
sprut-search research 'Что означает F1 в принципах FAIR?'
```

В Windows PowerShell создайте среду командой `py -3 -m venv .venv`. Используйте `.\.venv\Scripts\python.exe -m pip install ".[mcp]"` и `.\.venv\Scripts\sprut-search.exe`. Если нужен только CLI, в активной среде достаточно `python -m pip install .`. Ядро работает на стандартной библиотеке Python. Для подключённых поисковых баз не нужны аккаунт, ключ или оплата. У самого агента может быть свой тариф.

### Подключение агента

В установленной рабочей копии Codex или Claude Code может воспользоваться CLI по инструкциям проекта. Для подключения SPRUT к клиенту агента зарегистрируйте локальный сервер MCP на компьютере, **где работает агент**. В macOS/Linux запустите подходящую команду из корня репозитория.

| Клиент | Подключение |
|---|---|
| Codex | `codex mcp add sprut-search -- "$PWD/.venv/bin/sprut-search" mcp --stdio` |
| Claude Code | `claude mcp add --scope local --transport stdio sprut-search -- "$PWD/.venv/bin/sprut-search" mcp --stdio` |
| Hermes Agent | `hermes -p PROFILE mcp add sprut_search --command "$PWD/.venv/bin/sprut-search" --args mcp --stdio` |

В Hermes замените `PROFILE` именем существующего исследовательского профиля, подтвердите выбор инструментов и проверьте подключение командой `hermes -p PROFILE mcp test sprut_search`. Доступна и [настройка через YAML](docs/agents.md#hermes-agent). В Windows используйте полный путь к `.venv\Scripts\sprut-search.exe`. Откройте новый чат и задайте вопрос про FAIR из примера выше. Агенту доступны `research`, `search`, `resolve`, `read_evidence` и `sources_status`. В одном тесте про FAIR модель Codex сама выбрала SPRUT. В трёх новых чатах вне проекта она каждый раз использовала веб-поиск. Чтобы явно запросить проверку фрагмента, напишите «Используй инструмент research у SPRUT и проверь цитату по первоисточнику». В Hermes и Claude Code проверены реальные вызовы инструментов. [Протокол по клиентам](docs/agents.md#проверенные-клиенты)

### Что можно спросить

| Задача | Пример | Что вернётся |
|---|---|---|
| Найти результат исследования | «Как бобровые плотины влияют на температуру ручья?» | Подходящий фрагмент и место в статье, если они доступны |
| Найти публикации | «Найди исследования о взаимном обучении школьников» | Названия, годы, идентификаторы, ссылки и список опрошенных баз |
| Найти данные или ПО | «Найди наборы данных о солнечной энергии» | Карточки, тип объекта, DOI и версия, если она указана |
| Сверить ссылку | `sprut-search resolve ED288854` | Точное совпадение по ERIC ID, DOI, PMID или PMCID |
| Уточнить постановку | «Эта технология лучше?» | Вопрос о предмете исследования перед поиском |

### Поиск, доказательства и приватность

Большинство вопросов о статьях идут в Crossref и Europe PMC, образовательные темы также в ERIC, поиск данных и ПО — в DataCite. Для некоторых тем SPRUT даёт ссылки на OpenML и каталог землетрясений USGS для ручной проверки. [Описание источников](docs/discovery.md)

`search` подбирает карточки. `research` может прочитать фрагменты до трёх работ. Каждый поисковый запрос возвращает до 12–20 кандидатов в зависимости от лимита. SPRUT оценивает заголовки с учётом вопроса и позиции работы в выдаче базы. Если отбор пуст, для вопросов о дорожном покрытии и тепловой нагрузке пешехода возможен ещё один запрос в Crossref с более широкими терминами. Для вывода по-прежнему нужен фрагмент с нужным показателем и условиями. Фильтры года публикации применяются к этой выборке. Для узкой русскоязычной темы агент может передать английские термины через `query_en`. При переводе важно сохранить условия вопроса, в том числе выборку, сравнение и измеряемый результат.

```sh
sprut-search sources
sprut-search search 'Найди исследования о взаимном обучении школьников' --query-en 'peer tutoring in schools' --dry-run
sprut-search research 'Что означает F1 в принципах FAIR?' --id PMC4792175 --format json
sprut-search research 'Что означает F1 в принципах FAIR?' --limit 1 --out fair-run
sprut-search resolve 10.7910/DVN/A9LPY7 --library bibliography.sqlite
sprut-search resolve 10.7910/DVN/A9LPY7 --library bibliography.sqlite --profile offline
```

**Частные вопросы.** До вызова SPRUT переформулируйте вопрос с именами, неопубликованными измерениями или внутренними ID в общедоступных научных терминах. Во всех аргументах передавайте только эту формулировку. DOI из поля `question` может уйти в индекс даже при заполненном `query_en`. При запрете внешнего поиска используйте `--profile offline` с сохранённой библиотекой CLI и пропустите веб-поиск. Если удаление деталей меняет смысл, уточните у человека допустимые термины.

По умолчанию SPRUT хранит вопросы и результаты в памяти. При живом поиске базы получают поисковые слова или идентификатор. У хоста чата свои правила хранения. Через `--library` можно сохранить библиографические сведения в SQLite. Офлайн-поиск по теме просматривает 2000 последних записей, точное разрешение ищет ID по всей библиотеке. Выгрузка `--out` создаёт новую папку с `report.md`, `run.json` (в том числе вопросом), `sources.csv`, `coverage.json` и `evidence.jsonl`.

| Статус | Как читать |
|---|---|
| `ok` | Операция выполнена. Для содержательного вывода откройте указанный фрагмент и проверьте, что он отвечает на вопрос. |
| `partial` | Используйте доступные карточки или доказательства и укажите, что проверить не удалось. |
| `empty` | В просмотренной выборке совпадений нет. |
| `needs_clarification` | Задайте человеку возвращённый вопрос. |
| `source_error` / `not_called` | Все вызванные источники завершились ошибкой или операция пропущена. Причина указана в отчёте о покрытии. |

SPRUT особенно полезен, когда нужно проверить цитату, найти работу по идентификатору или передать агенту отчёт о том, где прошёл поиск и что удалось прочитать. Чтение полного текста ограничено разрешёнными фрагментами Europe PMC JATS XML. Фрагменты подбираются по эвристическим правилам. Сверяйте гипотезы с наблюдаемыми результатами, а запись чисел — с оригиналом. DOI датасета сам по себе не подтверждает доступ к файлам. Флаг `integrity=unknown` означает, что индекс не дал распознанного сигнала о статусе работы. Для систематического обзора и количественных выводов нужны более широкий поиск и экспертная оценка. [Проверки и ограничения](docs/verification.md) · [Условия источников](docs/sources.md)

### Автор и сообщество

Алексей Ульянов рассказывает о персональных ИИ-агентах на своих площадках. **AI Операционка** — отдельная платная подписка с материалами для работы с агентами.

[YouTube](https://www.youtube.com/@alekseiulianov) · [Telegram-канал Sprut AI](https://t.me/Sprut_AI) · [Чат сообщества](https://t.me/+eH-qNIDmud8zNDZi) · [AI Операционка](https://t.me/tribute/app?startapp=sJyg) · [ORCID](https://orcid.org/0009-0001-5142-2524)

[Вклад в проект](CONTRIBUTING.md) · [Происхождение](ACKNOWLEDGMENTS.md) · [Лицензия MIT](LICENSE)
