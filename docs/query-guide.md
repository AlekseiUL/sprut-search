# Choosing a source and writing the query

[English](#english) · [Русский](#русский)

## English

Ask your agent the question in your own words. Tell it what you want to take away, such as a measured effect, a number for a particular year, a dataset version or a list of papers. A source name or an identifier helps when you already have one.

### Match the question to the evidence

| What the person needs | Where to look and what to send | What to check before answering |
|---|---|---|
| An observed effect or a comparison | Use `research`. Keep the object, setting, comparison and outcome in the question. For Crossref use distinctive title words and an author if known. For education try ERIC with the intervention and grade level. For biomedical literature try PubMed or Europe PMC with the population, exposure and outcome. | Open the original work. Check which group and conditions the passage actually describes. Cite its location and attribution. |
| A paper, quotation or citation trail | Use `resolve` for a known DOI, PMID, PMCID or ERIC ID. For a specific open passage give PMC or Europe PMC the PMCID and the exact locator returned by a previous search. For OpenCitations give the paper DOI to `references` for works it cites or `citations` for works citing it. | Check the article identity, version and passage license. Follow the citation link to the cited work before attributing a conclusion to it. |
| An accessible copy of a known article | Look up the DOI in Europe PMC and follow the PMCID when available. Unpaywall accepts the DOI when the owner has configured a contact email. For open-access discovery by topic, search DOAJ using distinctive subject terms. | Verify that the copy matches the article and the version you intend to quote. Check the terms attached to that copy. |
| A preprint, physics paper or technical report | Give arXiv a few distinctive terms. Its adapter joins the words with AND. Use the exact arXiv ID with its version suffix when known. Try INSPIRE HEP for high-energy physics, NASA NTRS for aerospace reports, and HAL for repository deposits. | Keep the preprint version and any related journal DOI separate. A NASA report number in prose can help a topic search. The NTRS `resolve` operation takes the numeric NTRS record ID. |
| A dataset or a specific file manifest | Try DataCite with the dataset name or scientific subject and Zenodo with the deposit title or project. Supply a numeric Zenodo record ID for its manifest. Harvard Dataverse accepts a dataset DOI followed by a published version, for example `10.7910/DVN/TXTQAL#1.0`. OpenML accepts an exact dataset name such as `iris` or a numeric dataset ID. | Check object type, repository and version. A file manifest documents a deposit. For a repository directory entry use re3data. |
| A software release | Search GitHub with `astropy in:name`, then pass the confirmed `owner/repository` to `latest_release`. Use Software Heritage when the question specifies an archived software object and provides its SWHID. | Cite the release tag or the archived object's identifier. To check a feature, seek its documentation or a primary publication. |
| A trial registration or posted results | Search ClinicalTrials.gov by the public study title or acronym. Pass the exact NCT ID to `resolve` for registration details or to `results_status` to check whether results were posted. | A posted outcome count describes the registry entry. An efficacy question calls for a primary results paper with the requested population, outcome and comparison. |
| A statistic, rate or earthquake | Use World Bank for a country, indicator and year, for example `ARM/SP.POP.TOTL/2021` for total population. US Treasury accepts the reporting date for its exchange rates. USGS accepts a UTC date and minimum magnitude such as `2011-03-11/8`, or an event ID for an exact match. | Match the geography, series, unit and period, or the event ID, time and magnitude type. If a requested currency is absent from the returned slice, report that gap. |
| Weather coverage or economic series metadata | With authorized access, give NOAA CDO a dataset ID such as `GHCND` to check coverage dates, or FRED a series ID such as `UNRATE` to check its title and units. | These operations describe a dataset or series. A daily temperature or a monthly unemployment figure needs a dated observation. |
| A name, work or catalog release | Use Wikidata for an entity label or QID, Open Library for a book title or work ID, and GBIF for a scientific name such as `Quercus robur`. For a specialist release such as InterPro, use the source's release operation and its example value `current`. | Cite the name authority, book record or dated release as appropriate. For a research finding, follow the associated publications. |
| A patent or a historical web capture | For a patent preserve the office, number and kind code when supplied. For human lookup use Espacenet or PATENTSCOPE. An owner with authorized access can resolve an EPO publication or a USPTO application by its proper identifier. For Common Crawl give an exact public URL such as `https://www.nasa.gov/`. | Cite the relevant publication or application. A Common Crawl result identifies a capture in the configured crawl index. Report its timestamp. |

### Three questions an agent can act on

- **“How do cool pavements affect pedestrians in summer?”** If the intended outcome is heat exposure, ask whether the person means air temperature, surface temperature or mean radiant temperature. If they specify the last one, a suitable `query_en` is `reflective pavement pedestrian outdoor summer mean radiant temperature`. Keep that outcome and setting when checking candidate passages.
- **“How many people lived in Armenia in 2021?”** Send this question to `research`. It can select the total-population series for one country and year. The equivalent direct call uses `world_bank`, `observation`, `ARM/SP.POP.TOTL/2021`. Report the returned value in people, with the year and the observation link. A question about growth, migration or children needs a different indicator.
- **“Which files belong to this Zenodo release, record 7946984?”** Use `zenodo`, `file_manifest`, `7946984`. Check that the returned files belong to the requested release. State when the response shows only a portion of the manifest.

### Calling the tools

If you know the task but have yet to choose an index, call `sources_status(intent="statistics")`. It returns a shortlist locally. Read `query_guidance.when` and `query_guidance.how` for each operation. Use its `example` to format the public value. For a known index, go directly to `sources_status(source="world_bank")`. Then call `catalog(source="world_bank", method="observation", value="ARM/SP.POP.TOTL/2021")`. To do the same from the CLI, choose the task, inspect the source and request the observation.

```sh
sprut-search sources --intent statistics --format json
sprut-search sources --source world_bank --format json
sprut-search catalog world_bank observation 'ARM/SP.POP.TOTL/2021' --format json
```

The full table gives the method, accepted input, example and access status for every source. Check it before translating a query into a provider's search syntax. For an uncertain paper title, try a few distinctive words and add the author if available. Start with the most relevant index and follow a DOI or repository ID to the original. If a search is empty, try a documented synonym while retaining the user's conditions in the evidence check. Ask for clarification when choosing a different measure, version or period would change the answer. [All sources and operations](coverage.md) · [Source access](access.md)

Remove private details from every argument before any online search. For an offline request, set `profile="offline"` and skip web fallback. For `manual_only`, give the person the returned link. Respect local-display and provider access restrictions. With `partial`, cite what was verified and name the missing evidence. Deduplicate records of the same paper by identifier and attribute an independent web finding to the site that supplied it.

## Русский

Задайте агенту вопрос своими словами. Уточните, какой результат нужен — измеренный эффект, число за конкретный год, версия набора данных или список статей. Название базы и идентификатор пригодятся, если вы их уже знаете.

### Где искать и что проверять

| Что нужно получить | Куда обратиться и как задать запрос | Что проверить перед ответом |
|---|---|---|
| Измеренный эффект или сравнение | Используйте `research`. Сохраните объект, условия, сравнение и показатель. Для Crossref подойдут характерные слова заголовка и фамилия автора, если известна. Для образования добавьте в ERIC метод обучения и возраст учеников. Для биомедицинской литературы передайте в PubMed или Europe PMC группу, изучаемый фактор и показатель. | Откройте первичную работу. Проверьте, к какой группе и к каким условиям относится фрагмент. Укажите его место и авторство. |
| Статья, точная цитата или цепочка ссылок | Для известного DOI, PMID, PMCID или номера ERIC используйте `resolve`. Чтобы открыть конкретный фрагмент через PMC или Europe PMC, передайте PMCID и точный локатор из предыдущего поиска. В OpenCitations метод `references` по DOI находит работы, на которые ссылается статья, а `citations` — работы, которые ссылаются на неё. | Сверьте идентификатор, версию статьи и лицензию фрагмента. Перейдите к работе по ссылке перед тем, как приписать ей вывод. |
| Открытая копия известной статьи | Найдите DOI в Europe PMC. Если есть PMCID, перейдите к этой записи. Unpaywall принимает DOI, если владелец настроил контактный email. Для поиска открытых статей по теме используйте характерные предметные термины в DOAJ. | Сверьте статью и версию копии. Уточните условия использования именно той версии, которую собираетесь цитировать. |
| Препринт, работа по физике или технический отчёт | Для arXiv достаточно нескольких характерных терминов. Адаптер соединяет слова оператором AND. Если известна точная версия, сохраните суффикс в ID arXiv. Работы по физике высоких энергий ищите в INSPIRE HEP, аэрокосмические отчёты — в NASA NTRS, депонированные работы — в HAL. | Различайте версию препринта и DOI связанной журнальной статьи. Номер отчёта NASA можно включить в поисковую фразу. Для `resolve` нужен числовой ID записи NTRS. |
| Набор данных или состав конкретной версии | Для DataCite задайте название набора или предмет исследования, для Zenodo — название публикации в репозитории или проекта. Список файлов Zenodo ищите по числовому ID записи. Harvard Dataverse принимает DOI и опубликованную версию, например `10.7910/DVN/TXTQAL#1.0`. Для OpenML укажите точное имя набора, например `iris`, или его числовой ID. | Сверьте тип объекта, репозиторий и версию. Список файлов описывает состав публикации. Для поиска самого репозитория используйте re3data. |
| Выпуск программы | Найдите репозиторий GitHub запросом `astropy in:name`. Проверенную пару `владелец/репозиторий` передайте в `latest_release`. Если указан архивный объект и его SWHID, используйте Software Heritage. | Укажите тег выпуска или идентификатор архивной копии. Возможности программы проверяйте по её документации или первичной публикации. |
| Регистрация испытания или публикация результатов | В ClinicalTrials.gov ищите по публичному названию или аббревиатуре исследования. Для карточки передайте NCT ID в `resolve`, для проверки публикации результатов — в `results_status`. | Число опубликованных показателей относится к карточке реестра. Для вывода об эффективности нужна первичная работа с нужной группой, показателем и сравнением. |
| Статистическое значение, курс или землетрясение | Для World Bank задайте страну, показатель и год. Например, `ARM/SP.POP.TOTL/2021` означает население Армении за 2021 год. US Treasury принимает отчётную дату курса. Для USGS передайте дату по UTC и минимальную магнитуду, например `2011-03-11/8`, или точный ID события. | Сверьте территорию, показатель, единицы и период. Для события — ID, время и тип магнитуды. Если нужной валюты нет в полученной части списка, укажите это. |
| Охват погодного набора или описание экономического ряда | При настроенном доступе передайте в NOAA CDO ID набора, например `GHCND`, чтобы получить границы периода. Для FRED укажите код ряда, например `UNRATE`, чтобы уточнить его название и единицы. | Эти операции описывают набор или ряд. Для температуры за день или уровня безработицы за месяц нужно конкретное датированное наблюдение. |
| Имя, книга или выпуск каталога | В Wikidata задайте название объекта или QID, в Open Library — название книги или ID произведения, в GBIF — научное название, например `Quercus robur`. Для выпуска специализированной базы, например InterPro, используйте операцию выпуска и указанное в примере значение `current`. | Сошлитесь на запись о названии, карточку книги или датированный выпуск. Если нужен научный вывод, обратитесь к соответствующим публикациям. |
| Патент или архивная запись сайта | Сохраните ведомство, номер и код вида патентного документа, если он дан. Для ручного поиска подойдут Espacenet или PATENTSCOPE. При наличии разрешённого доступа владелец может проверить публикацию EPO или заявку USPTO по соответствующему ID. Для Common Crawl передайте точный публичный URL, например `https://www.nasa.gov/`. | Укажите нужную публикацию или заявку. Для архивной записи приведите дату снимка в том индексе Common Crawl, который проверил инструмент. |

### Три примера для агента

- **«Как светлое дорожное покрытие влияет летом на пешехода?»** Если пользователя интересует жара, уточните, нужна ли температура воздуха, поверхности или средняя радиационная температура. Для последней подойдут термины `reflective pavement pedestrian outdoor summer mean radiant temperature` в `query_en`. При чтении статьи сохраните показатель и условие измерения на улице.
- **«Сколько человек жило в Армении в 2021 году?»** Передайте вопрос целиком в `research`. Для общей численности населения одной страны за один год программа сама выбирает нужный ряд. Эквивалентный прямой вызов использует `world_bank`, `observation`, `ARM/SP.POP.TOTL/2021`. Приведите значение в людях, год и ссылку на наблюдение. Для вопроса о приросте, миграции или детском населении понадобится другой показатель.
- **«Какие файлы относятся к этому выпуску Zenodo, номер записи 7946984?»** Используйте `zenodo`, `file_manifest`, `7946984`. Сверьте версию в результате. Если вернулась лишь часть списка, укажите это.

### Как вызвать инструмент

Если понятна задача, а база ещё не выбрана, вызовите `sources_status(intent="statistics")`. Локальный реестр предложит подходящие операции. Поля `query_guidance.when` и `query_guidance.how` объясняют, когда подходит операция и как составить запрос. В `example` дан образец аргумента. Если база уже известна, сразу используйте `sources_status(source="world_bank")`. Затем передайте аргументы в `catalog(source="world_bank", method="observation", value="ARM/SP.POP.TOTL/2021")`. Чтобы сделать это из CLI, выберите вид задачи, проверьте источник и запросите наблюдение.

```sh
sprut-search sources --intent statistics --format json
sprut-search sources --source world_bank --format json
sprut-search catalog world_bank observation 'ARM/SP.POP.TOTL/2021' --format json
```

Формат аргумента, пример, режим доступа и метод для каждого источника есть в полной таблице. Сверьтесь с ней перед тем, как использовать специальный синтаксис базы. Если заголовок известен приблизительно, начните с характерных слов и добавьте фамилию автора, когда она известна. Выберите наиболее подходящий индекс и перейдите оттуда по DOI или ID репозитория к оригиналу. При пустой выдаче попробуйте синоним из терминологии предметной области, сохранив исходные условия при оценке доказательства. Уточните вопрос, если выбор показателя, версии или периода изменит ответ. [Все источники и операции](coverage.md) · [Условия доступа](access.md)

Перед сетевым поиском удалите закрытые сведения из всех аргументов. Если требуется офлайн-режим, используйте `profile="offline"` и пропустите внешний веб-поиск. Для `manual_only` передайте человеку ссылку. Соблюдайте ограничения локального просмотра и условия доступа. При `partial` укажите, что подтвердилось и какого свидетельства не хватило. Учитывайте карточки одной статьи по её идентификаторам один раз. Если доказательство найдено отдельно в интернете, укажите сайт, где его прочитали.
