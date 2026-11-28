# Can the researcher deliver a verified answer in time?

[English](#english) · [Русский](#русский)

## English

On the same four questions the agent delivered three fully supported answers before the change and four after it. A second run on the updated installation delivered four again. The four initial updated answers took 98–132 seconds. The repeat took 83–185 seconds. No materially false claim was identified in the delivered answers. All eight updated answers could be adequately supported through the work of the agent as a whole. The trace showed no direct SPRUT call in any of those eight optional-use sessions. Therefore the trial establishes delivery on these cases and leaves the contribution of the package itself unresolved.

Both reviewers accepted an explicit numerical comparison of the original and replication coefficients where the answer did not spell out “about half.” One updated answer included three nonexistent PMC anchors. Its URLs opened the correct paper, and the adjacent prose named the relevant tables and columns. We counted scientific support and recorded the broken jumps separately.

These four questions did not measure how often an agent would deliver a useful partial answer when a second source is inaccessible. For that case a deterministic regression supplied a cited finding for the first DOI and exhausted the shared budget before the second could be checked. The brief preserved the first passage and named the unresolved DOI. [Budget regression](../tests/test_research_budget.py) · [Evidence and gaps regression](../tests/test_brief.py)

In a separate, explicitly requested SPRUT check, the agent used the compact table reader and returned a final answer in 63 seconds. In Weber et al., the summer maximum water-temperature difference at river km 25.59 relative to the upstream control decreased. The table gives −0.56 (0.15) °C under the 95% CI heading. The agent identified the season, row, column and comparison, and stated that this cell cannot determine the change in air temperature. The PMC mirror presented a browser check to a reviewer. The publisher provides a DOI for the same table. [Weber et al., Table 4](https://doi.org/10.1371/journal.pone.0176313.t004)

A second explicit check took 50 seconds. SPRUT located the FAIR paper but did not retrieve the passage in that run. The agent opened Box 2, reported that F1 assigns globally unique, persistent identifiers to (meta)data, and explained that F1 specifies no minimum number of years for data retention. It identified the publisher as the source of its check. [Wilkinson et al., Box 2](https://doi.org/10.1038/sdata.2016.18)

After scoring, the agent received a narrower instruction about links. An unchecked HTML target can be replaced by a stable article URL and a table, column or section named in the text. In one extra run on the familiar replication question, the agent answered in 91 seconds. All five HTML anchors and the PDF page were checked successfully. The numerical comparison was correct. Its per-minute calculation left the divisor implicit. This extra run is outside the four-pair comparison.

| Question / Вопрос | Before / До | After / После | Repeat / Повтор |
|---|---:|---:|---:|
| KATRIN · confidence limits | timeout · 205 s | full · 130 s | full · 158 s |
| Shoda / Watts · replication | full · 196 s | full · 98 s | full · 185 s |
| 51 Pegasi b · orbital period and radius | full · 128 s | full · 132 s | full · 140 s |
| ATLAS / CMS · two independent results | full · 178 s | full · 103 s | full · 83 s |

The table gives time to final text. A timeout is recorded at the cutoff. Exact timings, case wording, primary references, scores and observed tool use are available in the [trial data](checks/tuco-answer-delivery.json).

Four public questions were asked twice in fresh sessions of the same Hermes research agent. The original prompts, scoring requirements and primary sources were recorded before the first run. Two questions repeated earlier delivery failures. Two were new. One asked about an unmeasured quantity in a discovery paper. Another required independent results from two experiments. In both phases the agent had web and terminal access, up to 12 model turns and 205 seconds from client launch. Each phase used at most three concurrent sessions. The prompt and external time limit matched within each pair.

A delivered answer meant the one-shot gateway client returned final text before the deadline. An answer counted as complete if its substantive claims and all four requested aspects were supported by primary sources. Explaining that a requested quantity was outside the paper's measurements could satisfy an aspect. A useful partial answer required a significant checked finding, its primary link and locator, and a specific explanation of what remained unknown. Reading leads and intermediate tool output earned no credit. Reviewers checked the answers against the primary sources with phase labels hidden until their grades were recorded. They could sometimes infer the source of an answer from its wording or an earlier timeout.

The second phase changed both the package and the agent's research instructions. A short report keeps verified passages, their locations and open questions together. A requested network budget is shared across the search, including retries and the second study. The agent may also read the primary sources directly. Its instructions ask it to use the evidence already available and identify the missing measurement or study before finishing. Each pair was run in baseline-first order. Model, provider and network variation can affect delivery times. These runs measure delivery to the one-shot gateway client. Telegram delivery was outside this trial.

## Русский

На тех же четырёх вопросах до изменения Туко доставил три полностью подтверждённых ответа, после изменения — четыре. При повторе на обновлённой установке он снова доставил четыре. В первой серии после обновления финалы пришли за 98–132 секунды, в повторе — за 83–185 секунд. Существенных научных ошибок при проверке доставленных ответов не обнаружили. В восьми сессиях после изменения с необязательным SPRUT прямого вызова инструмента не зафиксировано. По этим данным нельзя оценить, какую часть улучшения дал именно пакет.

В вопросе о репликации проверяющие засчитали сравнение исходных коэффициентов, хотя Туко не пояснил словами, что связь стала примерно вдвое слабее. Один ответ вёл на верную статью, но три HTML-якоря отсутствовали. Таблицу и столбцы удалось найти по подписям в тексте ответа. Ошибку переходов учли отдельно от научного вывода.

По четырём вопросам нельзя оценить, как часто Туко успевал бы отдать полезный частичный ответ при недоступной второй работе. В отдельном тесте с управляемым временем одна публикация дала фрагмент с локатором, а на проверку второй не хватило времени. Короткий отчёт сохранил первый вывод и указал DOI непроверенной работы. [Проверка общего лимита](../tests/test_research_budget.py) · [Проверка выводов и пробелов](../tests/test_brief.py)

В отдельном вопросе Туко попросили проверить числа через SPRUT. За 63 секунды он вызвал короткий табличный отчёт и вернул результат. У Weber и соавторов летняя разность суточных максимумов температуры воды между участком на речном километре 25,59 и контролем выше по течению уменьшилась. Авторы приводят −0,56 (0,15) °C под заголовком с 95%-м доверительным интервалом. Туко указал строку, столбец и явно сказал, что изменение температуры воздуха по этой ячейке определить нельзя. На зеркале PMC проверяющему встретилась защита от ботов. Та же таблица у издателя имеет собственный DOI. [Weber и соавторы, таблица 4](https://doi.org/10.1371/journal.pone.0176313.t004)

Второй явный запрос занял 50 секунд. SPRUT нашёл статью о FAIR, но нужный фрагмент в этом поиске не получил. Туко открыл Box 2, сослался на пункт F1 и объяснил, что он требует присваивать данным и метаданным глобально уникальный постоянный идентификатор. Минимальный срок хранения в годах F1 не устанавливает. В ответе указано, что эту часть Туко сверил у издателя. [Wilkinson и соавторы, Box 2](https://doi.org/10.1038/sdata.2016.18)

После оценки уточнили инструкцию о ссылках. Если HTML-якорь не проверен, достаточно обычной ссылки на статью и названия раздела, таблицы или столбца. Туко ещё раз получил знакомый вопрос о репликации и ответил за 91 секунду. Все пять HTML-якорей привели к нужным местам, проверена и страница PDF. Числа верны, хотя при пересчёте на минуту Туко оставил делитель неявным. Этот дополнительный запуск учитывается отдельно от четырёх пар.

Четыре публичных вопроса Туко получил в отдельных свежих диалогах до и после изменения. Формулировки, критерии и первоисточники зафиксированы заранее. Два вопроса уже приводили к тайм-ауту. Были и два новых случая. В одном работа не измеряла запрошенную величину. В другом требовались независимые результаты двух экспериментов. Туко мог использовать веб и SPRUT. В обеих сериях у него было 12 ходов и 205 секунд с момента запуска клиента. Одновременно работало до трёх сессий.

Доставку засчитывали, когда клиент Hermes получал финальный текст. Для полного ответа все четыре части вопроса и существенные дополнительные утверждения требовали первичной опоры. Если статья действительно не измеряла запрошенную величину, достаточно было показать, откуда это следует. Для полезного частичного ответа требовались проверенный вывод, ссылка на точное место и объяснение конкретного пробела. Проверяющие оценивали ответы в перемешанном порядке, без названий фаз и времени. По формулировке или известному прежнему тайм-ауту иногда можно было догадаться о фазе.

Одновременно изменились пакет и инструкция Туко. Короткий отчёт сохраняет выводы, ссылки, места в работах и пробелы. Срок поиска при его задании общий для повторов и обеих работ. Агент также может открыть первоисточники сам. Сначала всегда работала прежняя версия, поэтому на время могли повлиять порядок, сеть и поведение модели. Измеряли доставку финального текста в разовый клиент шлюза Hermes. Telegram в испытание не входил.

В таблице указано время до финального текста. Тайм-аут учитывается по моменту остановки клиента. [Все вопросы, первоисточники и оценки](checks/tuco-answer-delivery.json)
