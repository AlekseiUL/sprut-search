# Does SPRUT improve an agent's scientific answers?

On 20 new questions, adding SPRUT produced no higher-scoring final answer in this trial. Each question was asked twice per arm. Both arms used the same Hermes model and had access to web search and page extraction. Tool choice was voluntary.

| Outcome | Web | Web + SPRUT |
|---|---:|---:|
| Correct factual answer with a supporting primary location, reader 1 · reader 2 | 35/36 · 35/36 | 34/36 · 34/36 |
| Appropriate clarification | 4/4 | 4/4 |
| Total points out of 80, reader 1 · reader 2 | 78 · 79 | 77 · 78 |
| False confirmations, reader 1 · reader 2 | 1 · 0 | 1 · 0 |
| Sessions using SPRUT | — | 8/40 |
| Median elapsed time including client startup | 122.3 s | 129.5 s |
| Timeouts | 0 | 0 |

Both readers found 39 tied pairs and one web-only win. In that pair (C14-1), the other agent never called SPRUT and omitted the analyzer restart date. The readers agreed on 78/80 individual answers (97.5%) across their grades and both flags. They differed on both answers in the second repetition of that question (C14-2). One reader treated confusing the analyzer restart with the following day's measurements as a false confirmation. The other gave partial credit for the correctly sourced measurement date. [Analyzer reactivated March 8](https://gml.noaa.gov/publications/annual_meetings/2024/abs.php?refnum=25-240329-A) · [Measurements resumed March 9](https://keelingcurve.ucsd.edu/2023/03/16/mauna-loa-observatory-back-in-action/)

**Contribution from SPRUT.** Eight chats made 11 calls (two `read_table`, two `research`, seven `verify_claim`). None returned a source passage or table locator. All seven claim checks returned `insufficient`. No correction of a baseline error could be attributed to such evidence. For example, the web results for the forest carbon question already contained the paper before both searches for verification returned `licensed_text_unavailable`. The older 2/18 to 14/18 comparison measured identity matching by two catalogs. [Paired grades, reasons, MCP outcomes and source order when available](checks/claim-results.json) · [Original comparison](checks/comparison.json)

## Protocol and reproduction

The 20 Russian prompts and primary-source criteria were frozen before any model run. They include a retraction, corrections, evidence from different populations, unit and denominator traps, and two questions requiring clarification. The graders received randomly lettered pairs and the frozen criteria. A full score requires the correct core with a checkable primary location, or an appropriate clarification. The two repetitions share the same question. Generalization beyond these 20 questions and this Hermes setup requires a broader sample. [Frozen questions and rubric](checks/claim-cases.json)

The test used `gpt-6.2-sol` on `openai-codex`, high reasoning effort, DDGS search and the `mike-local-extract` extractor. Each chat had a fresh home and empty working directory, 16 rounds and a configured 180-second run budget. The 225-second outer guard and measured wall times include preparing the isolated Hermes runtime. The arms overlapped in time, with the web-only batch starting first. A cleanup issue after a saved baseline run was corrected and all seven existing answers were retained.

The tested source tree was frozen once for the whole MCP batch. Its SHA-256 and the question-file digest are recorded in the results. Later safeguards for incorrect causal attribution, compound units, adjacent table cells, and a direct-replication query refinement postdate this run, as does version `0.2.0.dev2`. [Source files at da551f5](https://github.com/AlekseiUL/sprut-search/tree/da551f5583c0e634852b24bb43ed80d5a0429972/src/sprut_search)

Use a POSIX system with Hermes CLI, a local auth file, the same web backends, and a Python environment with SPRUT's MCP extra. Supply each reader only the `blind/` directory and the rubric. Record a dictionary keyed by pair (e.g. `C01-1`), then by `A` and `B`, with fields `score`, `false_confirmation`, `appropriate_clarification` and `reason`.

```sh
python docs/checks/claim_pairs.py both runs/claim-benchmark \
  --auth "$HERMES_AUTH_FILE" --extractor mike-local-extract \
  --plugin "$HERMES_EXTRACT_PLUGIN" --python "$SPRUT_PYTHON"
python docs/checks/claim_pairs.py blind runs/claim-benchmark
python docs/checks/claim_scores.py runs/claim-benchmark grades-reader1.json results.json \
  --second-reader grades-reader2.json
```

## По-русски

В 80 свежих чатах по 20 вопросам обычный веб-агент дал полный ответ с первоисточником в **35 из 36** содержательных заданий, агент с доступом к SPRUT — в **34 из 36**. В каждой группе 4 из четырёх намеренно неполных запросов получили уместное уточнение. Оба оценщика отметили 39 ничьих из 40 пар и один более точный веб-ответ. В этой паре агент с доступом к SPRUT им не воспользовался. Оценщики согласились по 78 из 80 отдельных ответов. Расхождение касалось двух формулировок о датах включения анализатора и начала измерений.

Агент вызвал SPRUT в **8 из 40** доступных ему сессий. Из **11 вызовов** ни один не вернул фрагмент с местом в тексте или таблице. По этой серии ему нельзя приписать исправление ошибки веб-агента. Результат относится к проверенному снимку, этим вопросам и свободному выбору инструмента. Для воспроизведения выше приведены команды, эталоны и результаты двух слепых проверок.
