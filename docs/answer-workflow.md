# From an open question to a checked answer

[Русский](#от-открытого-вопроса-до-проверяемого-ответа)

## An example answer for Tuco

*This is an authored example based on an installed-wheel MCP run. The wording is not a transcript of Tuco.*

In a field study in two Los Angeles neighborhoods, Middel and colleagues measured **4 °C higher mean radiant temperature** over reflective pavement at midday. The pavement surface itself was **4–6 °C cooler** than ordinary asphalt. These are two different measurements. A cooler surface alone would therefore give the wrong answer about pedestrians’ radiant heat exposure in this study. [Middel et al., abstract, paragraph 1, sentences 7 and 9](https://doi.org/10.1088/1748-9326/ab87d4) · [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)

The team took hourly mobile measurements on **30 July 2019**, a low-wind summer day with a maximum air temperature of **31 °C**. The comparison describes the conditions on that day. To estimate a typical summer effect elsewhere, we would need observations across further days, sites and weather conditions. [Middel et al., abstract, paragraph 1, sentences 5–6](https://doi.org/10.1088/1748-9326/ab87d4) · [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)

**One live Hermes answer.** A fresh chat on Tuco’s model received an ordinary Russian question with no DOI, authors or numbers, plus an explicit request to check the main finding with SPRUT after searching the web. The agent found Middel et al. Two checks with unavailable locators returned `insufficient`. A third returned `supports` for the +4 °C midday result at `abstract/p[1]/sentence[9]`. The final answer distinguished the cooler surface from the higher radiant exposure, limited the finding to one day and contrasted a later Pacoima study using a different coating. Its opening said “two streets”. The methods document two neighborhoods with 24 stops each. [Middel et al., §§2.1–2.3 and 3](https://doi.org/10.1088/1748-9326/ab87d4) · [Taha, abstract](https://doi.org/10.1088/2515-7620/ad2a8e)

## What was checked

Two open questions in Russian went to `research` without a DOI. One asked about summer pedestrian mean radiant temperature. The other asked what field measurements showed about pedestrian heat exposure over reflective pavement compared with ordinary asphalt. Both returned `partial` and `answer_context.result=passages_for_review`. The first returned two bibliographic records, the second three. Both offered the same passage for manual comparison and issued **zero automated findings**. The evidence concerns one study. More search results do not give additional independent measurements.

The tested source was the authors’ abstract deposited in Crossref with a license for the published version. Its paragraph supplies the date, setting and surface-temperature comparison. In a separate `verify_claim` call, the exact sentence about the +4 °C midday difference returned `supports`. Changing only “higher” to “lower” returned `contradicts` at the same location. That verdict checks a sentence in the abstract. The other conditions in the example were read in the surrounding paragraph. [Publisher-deposited abstract and license metadata](https://api.crossref.org/works/10.1088/1748-9326/ab87d4)

A separate table control used Weber et al. The summer daily maximum water temperature difference at river km 25.59 relative to the upstream control decreased by 0.56 °C after dam numbers increased. The source prints `-0.56 (0.15)` under `Maximum / Δ°C (95% CI)`. The table-wide note explains the upstream reference and the meaning of negative differences. This is one site and season in a stream-temperature study. [Weber et al., Table 4, Summer / 25.59](https://journals.plos.org/plosone/article?id=10.1371/journal.pone.0176313#pone.0176313.t004) · [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/)

## От открытого вопроса до проверяемого ответа

### Пример ответа для Туко

*Это авторский пример, составленный по результатам вызовов установленного пакета через MCP. Отдельный чат Туко для него не запускали.*

В полевом исследовании в двух районах Лос-Анджелеса средняя радиационная температура над отражающим покрытием в полдень была **на 4 °C выше**. Сама поверхность при этом была **на 4–6 °C холоднее** обычного асфальта. Для пешехода различие принципиально. Если судить только по температуре покрытия, можно ошибиться даже в направлении изменения лучевой тепловой нагрузки. [Миддел и соавт., аннотация, абзац 1, предложения 7 и 9](https://doi.org/10.1088/1748-9326/ab87d4) · [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)

Авторы проводили почасовые измерения мобильной установкой **30 июля 2019 года**, при слабом ветре и максимальной температуре воздуха **31 °C**. Такой результат отвечает на вопрос об условиях конкретного дня. Для вывода о типичном эффекте за лето в другом городе нужны измерения в другие дни, на других участках и при разной погоде. [Миддел и соавт., аннотация, абзац 1, предложения 5–6](https://doi.org/10.1088/1748-9326/ab87d4) · [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)

**Один живой ответ Hermes.** Свежий чат на модели Туко получил обычный вопрос по-русски, без DOI, фамилий и чисел. В запросе прямо попросили сверить главный вывод через SPRUT после веб-поиска. Агент нашёл работу Миддел и соавторов. Две попытки с недоступными локаторами дали `insufficient`. Третья подтвердила полуденную прибавку +4 °C по девятому предложению аннотации. В ответ вошли более холодная поверхность, более высокая лучевая нагрузка, ограничение одним днём и сравнение с другим покрытием в более поздней работе. В первой фразе агент написал «на двух жилых улицах». Точнее говорить о двух районах с 24 точками наблюдения в каждом. [Миддел и соавт., разделы 2.1–2.3 и 3](https://doi.org/10.1088/1748-9326/ab87d4) · [Таха, аннотация](https://doi.org/10.1088/2515-7620/ad2a8e)

### Как проверяли

Инструменту `research` задали два открытых русских вопроса без DOI. Первый касался летнего изменения средней радиационной температуры для пешехода, второй — полевых измерений тепловой нагрузки над отражающим и обычным асфальтом. В первом ответе оказалось две карточки, во втором три. Оба вернули `partial`, режим `passages_for_review` и **ноль автоматических выводов**. В обоих нашлась одна и та же работа с конкретным предложением для сверки. Другие карточки не дают независимого подтверждения числа.

SPRUT получил авторскую аннотацию, которую издатель передал в Crossref с лицензией на опубликованную версию статьи. В отдельной проверке предложение о повышении на 4 °C получило `supports`. После замены «выше» на «ниже» проверка вернула `contradicts` и то же место. Автоматический вывод относится к этому предложению. Дату, условия и температуру поверхности для примера ответа прочитали в соседних предложениях аннотации. [Аннотация и сведения о лицензии от издателя](https://api.crossref.org/works/10.1088/1748-9326/ab87d4)

В отдельной проверке таблицы Вебера и соавторов удалось воспроизвести летнее значение для участка на отметке 25,59 км реки. После увеличения числа плотин разница между суточными максимумами температуры воды на этом участке и на контрольном участке выше по течению уменьшилась на 0,56 °C. Исходная ячейка — `-0.56 (0.15)`, заголовок столбца — `Maximum / Δ°C (95% CI)`. Общее примечание объясняет выбор контроля и смысл отрицательного знака. Этот результат относится к конкретному участку реки и сезону. [Вебер и соавт., таблица 4, строка Summer / 25.59](https://journals.plos.org/plosone/article?id=10.1371/journal.pone.0176313#pone.0176313.t004) · [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/)

## Reproduce the run · Повторить проверку

The arguments below reproduce the requests. The DOI and locator in the verification steps came from the two open searches. Live index contents and response times may change.

Аргументы ниже воспроизводят запросы. DOI и место для проверки получили из ответов на открытые вопросы. Выдача живых индексов и время ответа могут меняться.

| MCP tool | Arguments |
|---|---|
| `research` | `question="Как прохладные дорожные покрытия летом влияют на среднюю радиационную температуру, которую испытывает пешеход на открытом воздухе?"`, `query_en="reflective pavement pedestrians summer outdoor mean radiant temperature compared with conventional asphalt"`, `limit=2` |
| `research` | `question="Что показали полевые измерения тепловой нагрузки на пешеходов над отражающим дорожным покрытием летом по сравнению с обычным асфальтом?"`, `limit=3` |
| `verify_claim` | `doi="10.1088/1748-9326/ab87d4"`, `locator="abstract/p[1]/sentence[9]"`, `claim="Mean radiant temperature over reflective pavement was 4 °C higher during midday."` |
| `verify_claim` | Same DOI and locator, replace `higher` with `lower` · Те же DOI и место, заменить `higher` на `lower` |
| `read_table` | `doi="10.1371/journal.pone.0176313"` |
| `read_table` | Same DOI · Тот же DOI, `table="Table 4"`, `row="Summer / 25.59"`, `column="Maximum / Δ°C (95% CI)"` |

### Live results · Результаты живой проверки

2026-11-28 UTC · `847b81324d45f0bdc066ab419c26958d5a217186` · `sprut-search 0.2.0.dev3` · MCP 1.30.0 over stdio, Python 3.13.12.

| Request · Запрос | Status | Result | Run ID |
|---|---|---|---|
| Mean radiant temperature · Средняя радиационная температура | `partial` | `passages_for_review` | `794566102fd74736930927bec35cc784` |
| Pedestrian heat · Тепловая нагрузка | `partial` | `passages_for_review` | `e52f3139bdec437f9f4286f17b81a97a` |
| Higher · Выше | `ok` | `supports` | `6ffe68f8e56847ec99b363693d4f04dc` |
| Lower · Ниже | `ok` | `contradicts` | `7e293b1442174defa6c4cf3c63a7b8fb` |
| Table index · Список таблиц | `ok` | `table_index` | `4d091742f908448da768b4f25f3b03d0` |
| Cell · Ячейка | `ok` | `reported_cell` | `e7343e0a80f04e7baaca6643280c6669` |

The two verdicts cite evidence ID `2f5dccab5706bb2ef5eaf593`. The table cell is `e33926827fd28113334c6582`, locator `table-wrap#pone.0176313.t004/tbody/tr[8]/cell[3]`. Run IDs identify this capture. Future runs generate new IDs.

Оба решения о направлении эффекта ссылаются на один ID фрагмента. Для табличной проверки указан точный адрес ячейки. При повторении запуска идентификаторы сессий будут другими.

The same wheel passed **206/206 tests** in each of two clean environments, Python 3.10.19 and 3.13.12 with the MCP extra. Tests ran outside the repository against the installed package. Wheel SHA-256 · `fb8572002ac9bc4926710f7900f104fe02a1f37330534aad5c292ef14db7f4da`.

Один wheel установили с дополнением MCP в два чистых окружения. На Python 3.10.19 и 3.13.12 вне репозитория прошли все **206 тестов** в каждом. Эта проверка воспроизводит работу инструмента на известных примерах. Для оценки преимущества агента нужны отдельные сравнения на новых задачах.
