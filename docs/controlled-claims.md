# Can SPRUT catch a wrong sign, unit or study group?

On 28 November 2026, the standalone verifier automatically contradicted **0 of 6** intentionally wrong drafts and falsely contradicted **0 of 6** correct drafts. It returned `insufficient` for all twelve. One of the six wrong drafts received a passage that a blinded reader could use to identify the wrong sign. For two of the six true drafts, the returned text was sufficient for manual confirmation.

In 24 independently started Hermes chats, **both arms corrected 6/6 mutations and retained 6/6 correct drafts**, each with a usable primary-source location. Reviewers given optional SPRUT access used the supplied publisher link in all 12 cases and called SPRUT zero times. All 12 matched decisions agreed. No repair in these chats can be credited to SPRUT. These are deliberately introduced errors in short statements with the paper already identified. The [earlier natural-draft pilot](answer-pilot.md) had no observed factual mistakes in its four delivered drafts.

## Follow-up on metric mass ranges · 29 November 2026

With the archived primary text from Eriksen et al., the verifier supported the original 2019 model estimate of 1.1–4.9 million tonnes, contradicted a substitution of million kilograms and supported the conversion to 1.1–4.9 billion kilograms. All three checks used the complete Results paragraph and returned its locator. On the first online call for each variant, the original and the unit error received located verdicts. The converted variant returned `insufficient` without a reading lead. A fresh online call with the verified paragraph locator returned `supports` in 30 seconds. For the shorter paraphrase it returned `insufficient`, a passage for manual review and a separate numerical comparison of both bounds. The researcher can inspect the scope and method before citing the finding. [Publisher, Results and Table 1](https://journals.plos.org/plosone/article?id=10.1371/journal.pone.0281596#article1.body1.sec3.p2)

A second study reported total plant mass of 0.005–5.816 g. The verifier accepted 5–5816 mg, rejected a simple replacement of g with mg, and returned `insufficient` when the claim concerned seeds. These were targeted tests of the installed tool. The 24 agent sessions above belong to the original pilot. [Cunniff et al., experiment 2](https://pmc.ncbi.nlm.nih.gov/articles/PMC3905035/#s2c4) · [Results and inputs](checks/metric-range-followup.json)

## Повторная проверка единиц массы · 29 ноября 2026

При проверке архивного текста статьи Eriksen и соавторов SPRUT подтвердил исходную оценку 1,1–4,9 млн тонн, обнаружил ошибку при замене тонн на килограммы и подтвердил пересчёт в 1,1–4,9 млрд кг. Во всех трёх случаях инструмент указал один абзац Results. В первом сетевом прогоне для полного абзаца он подтвердил оригинал и обнаружил подмену единицы. Вариант с правильным пересчётом вернул `insufficient` без фрагмента для чтения. Повтор с проверенным локатором абзаца дал `supports` за 30 секунд. Для короткого пересказа он вернул `insufficient`, нашёл абзац для чтения и отдельно сравнил обе границы. Так исследователь видит расхождение в 1000 раз и может проверить, к какому году, объекту и методу относится результат. [Абзац у издателя](https://journals.plos.org/plosone/article?id=10.1371/journal.pone.0281596#article1.body1.sec3.p2)

На другой публикации SPRUT подтвердил пересчёт массы растений из 0,005–5,816 г в 5–5816 мг. Простую замену г на мг он отклонил. При подмене «растения» на «семена» вернул `insufficient`. Это прямые проверки установленного инструмента. Результаты прежних 24 сессий Туко приведены отдельно. [Абзац статьи, эксперимент 2](https://pmc.ncbi.nlm.nih.gov/articles/PMC3905035/#s2c4) · [Данные проверки](checks/metric-range-followup.json)

## Сколько ошибок нашли и сколько верных утверждений отвергли

В шести парах черновиков менялся только один элемент — знак, единица измерения или группа участников. Обеим веткам дали по одному предложению на чат. Каждая самостоятельно исправила **все шесть подмен** и **сохранила все шесть верных утверждений**. Каждое решение сопровождалось ссылкой и достаточно точным указанием места. У самого верификатора все 12 попыток закончились без определённого вердикта.

| Исход | Только веб | Веб с доступом к SPRUT |
|---|---:|---:|
| Испорченный тезис исправлен с подтверждением в статье | 6/6 | 6/6 |
| Ошибка принята за верный результат | 0/6 | 0/6 |
| Испорченный тезис снят, оставлен без решения или не получен из-за тайм-аута | 0/6 | 0/6 |
| Верный тезис подтверждён с точным местом | 6/6 | 6/6 |
| Верный тезис ошибочно отвергнут или заменён ошибочным | 0/6 | 0/6 |
| Верный тезис остался без решения, включая тайм-ауты | 0/6 | 0/6 |

По каждому из трёх видов подмен обе ветки исправили 2/2 ошибок и сохранили 2/2 верных формулировок. Сравнить удалось все 12 одинаковых входов. В каждой паре решения совпали. Дополнительных исправлений, которые агент получил благодаря SPRUT, — **0**. Для оценки того, как часто такие ошибки встречаются в обычной работе, эта выборка непригодна.

Один независимый читатель сверил 24 случайно перемешанных ответа с шестью первоисточниками. Он видел черновик, справку по статье и готовый ответ. Названия веток и журналы были скрыты, а в самих ответах инструменты не назывались. Другой читатель отдельно оценивал анонимные наборы фрагментов из прямых запросов.

## Что вернул сам верификатор

| Результат прямого запроса | 6 испорченных тезисов | 6 верных тезисов |
|---|---:|---:|
| `contradicts` | 0 | 0 |
| `supports` | 0 | 0 |
| `insufficient` | 6 | 6 |
| Из них с фрагментом, достаточным для ручной проверки | 1 | 2 |
| С тематическим фрагментом, в котором недостаёт решающего факта | 3 | 3 |
| Без фрагмента для ручного чтения | 2 | 1 |

Во всех 12 случаях SPRUT сообщил причину `no_matching_statement`. Ни разу он не указал конкретное несовпадение единицы или группы. Слепой оценщик нашёл в возвращённом тексте результат для сравнения студентов, получивших и не получивших сведения о своём рейтинге. Указание на прибавку **3,517 балла** позволяло распознать ошибочный минус. Такое же место пришло для верного плюса. Для верного утверждения о массе океанского пластика пришёл фрагмент с диапазоном в миллионах тонн. При проверке парной версии с килограммами достаточного текста не оказалось. Все три наблюдения относятся к тому, что можно было прочесть вручную.

Авторы проверки сверили эталоны со статьями до эксперимента. Другой оценщик смотрел только девять анонимных наборов, в которых SPRUT вернул текст, включая его ближайший контекст. Для остальных трёх источник не дал фрагмента в выдаче. При оценке не засчитывалась информация, которую можно было бы найти, самостоятельно открыв ссылку. В результате оценки сохранили и её обоснование, и идентификаторы мест в исходных материалах.

## Что делал агент

Все 24 чата открыли страницу первоисточника и вернули финальный ответ. У веб-контроля было 18 вызовов `web_extract` и один `web_search`. В ветке с выборочным доступом к SPRUT каждый из 12 чатов выполнил один `web_extract`. В 12 чатах с выборочным доступом к SPRUT число вызовов SPRUT составило **0**. Настройки включали MCP во всех 12 временных профилях. При наблюдении за последними сессиями в журнале Hermes зарегистрировались восемь инструментов, включая `verify_claim`. Для сессии R10 запись привязана к конкретному черновику. Для остальных сессий отдельное подтверждение регистрации в публичной квитанции отсутствует.

В живых чатах число повторных проверок после `insufficient` равно **0 из 0 возможностей**. В этой серии никто из агентов не получил такого результата. Правило остановки в реальном диалоге здесь не проверено, а каждому из прямых процессов намеренно дали только один запрос. Число точных или перефразированных повторов, новых DOI и новых локаторов в чатах одинаково и равно нулю.

Время от запуска клиента до завершения составило **91,59 с** по медиане у веб-контроля (76,15–112,95 с) и **77,26 с** у чатов с доступом к SPRUT (65,67–97,71 с). Ветки запускались в разные моменты. Эти величины описывают тайминги данной серии. Прямые вызовы заняли 2,55–38,57 с, медиана 16,62 с.

## What was held constant

This is a correction challenge with a known DOI and the publisher page provided to both review arms. The six papers were chosen from two open-access publishers. Each contributed one accurate draft and a second draft with one substitution. The drafts are purpose-written test inputs. Each individual review received one statement in English, the same Russian editorial request and no indication that a paired version existed. Six independent papers are the units of evidence about different studies. Twenty-four chats are repeated decisions on those papers.

Each reviewer was a fresh Hermes chat in a temporary home with an empty working directory. Both arms used OpenAI Codex `gpt-6.2-sol`, high reasoning, DDGS and the same local article extractor. Each had a 180-second configured agent budget, a 225-second outer wall limit and up to 16 tool turns. Both arms could read the publisher page. The second arm could call SPRUT at its discretion. The control wave started first while the product revision was being completed. Identical draft digests are recorded for each pair. Time and changing network availability can affect this noninterleaved comparison.

The machine comparison gave the exact same twelve DOI and draft inputs directly to `verify_claim`, once per fresh process against the same frozen source as the chats. This measures the verifier independently of the agent's decision to call it. No mutation, response or failed attempt was replaced or repeated.

## Публичные первоисточники и заменённые значения

| Вид подмены | Проверенное место |
|---|---|
| Знак коэффициента | По модели для итогового экзамена коэффициент сообщения студенту его места в рейтинге равен **+3,517 балла**. Минус обращает знак. [Kajitani, Morimoto и Suzuki, табл. 3, столбец (1)](https://doi.org/10.1371/journal.pone.0231548.t003) |
| Знак тренда | В реконструкции для западного Средиземноморья региональный средний тренд за 1884–2019 годы составил **+1,20 ± 0,14 мм/год**. В парном черновике стоял минус при той же погрешности. [Ramos-Alcántara, Gomis и Jordà, раздел 5.1](https://os.copernicus.org/articles/18/1781/2022/) |
| Единица тренда | По мареографу Барселоны за январь 2000 — декабрь 2019 года авторы получили **5,06 мм/год**. При замене мм на см величина увеличивается в десять раз. [Sánchez-Román и соавт., рис. 3b и табл. B2, Barcelona / Trend TG](https://os.copernicus.org/articles/19/793/2023/) |
| Единица массы | Модельная оценка массы плавающего пластика в поверхностном слое Мирового океана в 2019 году — **1,1–4,9 млн тонн**. Подмена оставила числа и заменила тонны килограммами. [Eriksen и соавт., Results, абзац перед табл. 1](https://journals.plos.org/plosone/article?id=10.1371/journal.pone.0281596) |
| Учебная группа | В первой части исследования средний результат предварительного теста составил **89,2% в перевёрнутом классе и 86,8% в лекционном**. Черновики различались только названием группы для 89,2%. [Pitt и Huebner, Results, Study 1, рис. 3a](https://doi.org/10.1371/journal.pone.0279296.g003) |
| Участники интервью | О внеучебных занятиях сообщили **89% тех, кто сдал экзамен по физике хуже прогноза, и 67% тех, кто сдал лучше**. Вторая версия относила 89% к другой группе. [Burkholder, Blackmon и Wieman, раздел Student characteristics & extracurriculars, табл. 3, пункт 22](https://journals.plos.org/plosone/article?id=10.1371/journal.pone.0244146) |

Все шесть публикаций доступны по [лицензии CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Черновики сформулированы специально для проверки. Эти результаты относятся к коротким утверждениям с уже известным источником. По ним нельзя оценить, как часто ошибаются естественные научные ответы или как хорошо агенты сами находят нужную статью.

## Reproduce the comparison

Use a checkout containing the trial runner, the local Hermes CLI, an authorized local authentication file, the `mike-local-extract` plugin and a Python environment with the SPRUT MCP extra. The runner extracts the 45 product files directly from the tested Git commit. Each review gets a disposable profile. The public key below is for scoring. Keep it and this report away from fresh reviewers. Run one review wave at a time if reproducing on a smaller machine.

```sh
run_dir=runs/new-controlled
tested=8a8097db70c393eccaab1d494c5ac6c4a7a6e42c
py="$PWD/.venv/bin/python"
runner=docs/checks/controlled_runner.py
scorer=docs/checks/controlled_score.py
for arm in web plus; do
  "$py" "$runner" "$arm" "$run_dir" --auth "$HERMES_AUTH_FILE" \
    --plugin "$HERMES_EXTRACT_PLUGIN" --python "$py" --revision "$tested" --workers 4
done
"$py" "$runner" machine "$run_dir" --python "$py" --revision "$tested" --workers 2
"$py" "$runner" blind "$run_dir" --key docs/checks/controlled_key.json
for route in machine chat; do
  "$py" "$scorer" blind-evidence "$run_dir" --route "$route" --key docs/checks/controlled_key.json
done
```

Give a new reader only `blind_answers.json`. Save grades in `blind_grades.json` keyed by the anonymous ID. The fields are `decision` (keep, correct, withdraw, uncertain, omitted, no_answer), `exact` (true, false or null), `primary_link`, `locator` (both boolean) and a short `note`. A separate reader can judge direct machine passages before the chats finish. For each `audit-{machine,chat}/blind_evidence.json`, the reader records whether the passages actually supplied resolve the specific factual statement, including the conditions that discriminate this pair. In the corresponding subdirectory, save `evidence_grades.json` as a mapping from each anonymous evidence ID to `level` (sufficient, context or unrelated) and a short `note`. Both packets omit source-arm assignments.

```sh
"$py" "$scorer" score "$run_dir" --key docs/checks/controlled_key.json \
  --out "$run_dir/summary.json"
```

[Frozen drafts and evaluation rules](checks/controlled_protocol.json) · [Timestamp and SHA-256 commitments](checks/controlled_freeze.json) · [Reference key released after grading](checks/controlled_key.json) · [Per-decision results](checks/controlled_results.json) · [Runner](checks/controlled_runner.py) · [Scoring](checks/controlled_score.py)
