# From a source passage to a delivered answer

[English](#english) · [Русский](#русский)

## English

On 29 November 2026 we added a priority reading lead to SPRUT Search. When an arXiv author abstract reports actual use of named software, `answer_context.first_check` can point to a versioned page and sentence to verify. In the short terminal report the field is `first_check`. Other matching sentences stay available for reading. The lead does not turn the abstract into an automatically confirmed finding.

The working Hermes researcher was given one native MCP operation, `research`. For named-software research questions its role asks it to preserve the original public question, review the returned passage at the source, cite the result and deliver the first sufficient answer. Switching from the terminal launcher to a native tool changed the agent’s available tools. A repeat on the same software version with only the new role gave a good web answer but showed no SPRUT call.

We submitted ordinary public questions to fresh local chats on the working Hermes gateway. No question supplied an article identifier or requested SPRUT by name. Time runs from prompt submission to the first completed answer. A contribution requires a located SPRUT passage, a subsequent check of the primary source and an answer which cites the checked work. The test uses one researcher and a small selection of tasks.

| Question | Delivered in | Where the researcher got the decisive source |
|---|---:|---|
| Hermes Agent, one example | 31.50 s | SPRUT and source check. [Primary source](https://arxiv.org/html/2607.10526v5#S4.SS0.SSS0.Px1.p1) |
| FEniCS in a published implementation | 34.22 s | SPRUT and source check. [Primary source](https://arxiv.org/pdf/1301.3061v2#page=7) |
| NetLogo in an evacuation simulation | 40.26 s | SPRUT and source check. [Primary source](https://arxiv.org/pdf/1303.4695v1#page=3) |
| SUMO in a traffic-signal experiment | 28.22 s | SPRUT and source check. [Primary source](https://arxiv.org/abs/1905.07698v1) |
| Hermes Agent, several studies | 146.25 s | SPRUT and source check. [Primary source](https://arxiv.org/html/2607.10526v5#S3.T2) |
| Mercator HERMES namesake | 97.75 s | Web fallback. [Primary source](https://arxiv.org/pdf/1503.03675#page=3) |

All six chats delivered a checked answer within the 150-second cap. Five of six met the 120-second target. In five positive cases the gateway recorded the chain from a native SPRUT lead to a targeted primary-source check and a citation in the answer. In the namesake control SPRUT returned an empty result. The researcher used the original astronomy paper to distinguish the Mercator spectrograph from the Nous Research agent.

The original broad Hermes question took 146.25 seconds. SPRUT supplied the first located passage in 16.02 seconds. After reading the lead the agent kept searching and answered with ten papers. The 120-second target was missed. The same one-example question used for the two prior role diagnostics took 31.50 seconds in the native test. The earlier web-only answers took 73.73 and 49.65 seconds. Because we changed the role, tool availability and client settings, those runs do not isolate a speed effect.

We narrowed the general research rule for this question and replayed the exact broad prompt once. The researcher again read PASB from SPRUT and delivered in 88.78 seconds. It shared eight papers, even though the role said that two verified examples were sufficient. This run met the time target. The role does not reliably limit answer length, and the two latencies describe individual runs. [PASB, methods](https://arxiv.org/html/2607.10526v5#S4.SS0.SSS0.Px1.p1)

The installed wheel and CI passed 301 tests on Python 3.10 and 3.13. [Gateway receipts and grading](checks/tuco-native-delivery.json) · [CI results](https://github.com/AlekseiUL/sprut-search/actions/runs/46242163027)


### Screening papers against an explicit condition

A related paper can clarify the subject without meeting the reader's inclusion condition. We added three evidence decisions to the agent guide and to the working Tuco role. To include a paper in a review of **author-run experiments**, the source must identify the system and describe the authors' run and its relevant result. Existing SPRUT passages give the agent a place to start this check.

We ran the same six-paper Hermes question once before and once after updating the rule. Both replies covered all six versions with source locations, in 123.50 s and 127.58 s. Both excluded the architectural source-code comparison and confirmed PASB. Under the stricter reading, both met five of six decisions. The ambiguous paper used Hermes to collect a corpus of posts and comments, and reported the corpus size. The explicit screen for measurements of Hermes's performance or observed behavior is assessed separately below. This single pair shows no gain in accuracy or speed. [Architecture methods](https://arxiv.org/html/2604.14228v3#Sx1.SSx1) · [PASB methods](https://arxiv.org/html/2607.10526v5#S4.SS0.SSS0.Px1.p1) · [MoltBook data collection](https://arxiv.org/html/2605.27349v1#S3.SS1)

The source-limited control produced three different decisions in one response. From the author abstracts alone, PASB qualified, the Mercator HERMES spectrograph failed the identity check and ShellBench was unclear. Access to ShellBench's methods and appendix established which version of Hermes was used and what it scored. On another paper, the agent correctly attributed the Memanto result of 503/600 to the authors and the Mem0 result of 424/600 to the prior DolphinBench study. [ShellBench, Appendix A](https://arxiv.org/html/2611.32946v1#A1.T4) · [Memanto, §5](https://arxiv.org/html/2611.28231v1#S5)

In the tightened MoltBook question, Tuco excluded the paper from a list of experiments measuring Hermes itself. All eight post-change chats delivered. The grader found 15 of 15 correct decisions on the unambiguous cases and one scope-dependent decision on the original MoltBook wording. The test covered an explicitly reversed translation direction and a case where the reader supplied only an abstract. This check measures the agent’s rule. It does not measure a new classification capability in the search engine.

[Screening criteria for agents](agents.md#screen-studies-against-a-condition) · [Questions, primary checks and response timings](checks/tuco-screening.json)

## Русский

29 ноября 2026 года SPRUT получил поле `first_check` для ручной сверки первого подходящего фрагмента. В полном отчёте MCP оно лежит в `answer_context`. Поле показывает версию препринта, ссылку и предложение авторской аннотации. По нему можно найти описание применения программы и проверить его в контексте. Остальные фрагменты доступны для чтения.

В рабочем Hermes у Туко появилась отдельная операция `research`. Для вопросов о применении известной программы роль просит сохранить исходный публичный запрос, проверить фрагмент по первоисточнику и отправить достаточный для ответа пример со ссылкой. До подключения отдельного инструмента испытали ту же версию SPRUT только с обновлённой инструкцией. Туко дал ответ через веб. Вызова SPRUT в том чате не было.

Вопросы отправляли в новые локальные чаты на рабочем шлюзе Hermes. В формулировках не подсказывали название статьи, идентификатор или использование SPRUT. Время считали от передачи вопроса до первого завершённого ответа. Чтобы засчитать вклад SPRUT, проверяли связь между найденным фрагментом, чтением первоисточника и ссылкой в ответе. Это небольшая проверка одного исследовательского агента.
| Вопрос | Время до ответа | Откуда пришёл первоисточник |
|---|---:|---|
| Hermes Agent, один пример | 31,50 с | SPRUT и сверка с оригиналом. [Первоисточник](https://arxiv.org/html/2607.10526v5#S4.SS0.SSS0.Px1.p1) |
| Применение FEniCS | 34,22 с | SPRUT и сверка с оригиналом. [Первоисточник](https://arxiv.org/pdf/1301.3061v2#page=7) |
| NetLogo в модели эвакуации | 40,26 с | SPRUT и сверка с оригиналом. [Первоисточник](https://arxiv.org/pdf/1303.4695v1#page=3) |
| SUMO в эксперименте со светофорами | 28,22 с | SPRUT и сверка с оригиналом. [Первоисточник](https://arxiv.org/abs/1905.07698v1) |
| Hermes Agent, несколько работ | 146,25 с | SPRUT и сверка с оригиналом. [Первоисточник](https://arxiv.org/html/2607.10526v5#S3.T2) |
| Одноимённый HERMES на телескопе Mercator | 97,75 с | Веб после пустого поиска. [Первоисточник](https://arxiv.org/pdf/1503.03675#page=3) |

Все шесть чатов завершились проверяемым ответом в пределах 150 секунд. Пять уложились в цель 120 секунд. В пяти положительных случаях журнал зафиксировал передачу фрагмента из SPRUT, обращение к связанному первоисточнику и ссылку на подтверждённую работу в ответе. В контрольном вопросе о Mercator SPRUT вернул пустую выдачу. Туко нашёл оригинальную астрономическую работу через веб и различил спектрограф и программу Nous Research.

Изначальный широкий вопрос про Hermes занял 146,25 секунды. Подходящее предложение пришло из SPRUT через 16,02 секунды, но Туко продолжил искать и собрал десять работ. Цель 120 секунд превышена. На вопрос об одном примере Туко ответил за 31,50 секунды. Две прежние попытки через веб заняли 73,73 и 49,65 секунды. Менялись инструкция, набор инструментов и способ вызова. Эти цифры описывают прогоны и сами по себе не устанавливают причину разницы.

Уточнили инструкцию для быстрых ответов и один раз повторили тот же широкий вопрос. Туко снова начал с PASB из SPRUT и отправил ответ за 88,78 секунды. Он привёл восемь работ, хотя в инструкции сказано, что достаточно двух проверенных примеров. В этот раз цель по времени выполнена. Правило пока не гарантирует объём ответа, а два замера показывают результат отдельных прогонов. [Методы PASB](https://arxiv.org/html/2607.10526v5#S4.SS0.SSS0.Px1.p1)

Установленный wheel прошёл 301 тест. На GitHub прошли проверки на Python 3.10 и 3.13. [Квитанции шлюза и оценки](checks/tuco-native-delivery.json) · [Проверки GitHub](https://github.com/AlekseiUL/sprut-search/actions/runs/46242163027)

### Отбор публикаций по заданному условию

Для подбора **авторских экспериментов** Туко проверяет, какая система участвовала, кто её запускал и какой результат относится к этому запуску. В правилах для агента появились три решения. Найденные SPRUT фрагменты помогают быстро перейти к методам, результатам и таблицам.

Один и тот же вопрос о шести работах про Hermes задали до и после изменения инструкции. Туко сохранил все шесть версий со ссылками на конкретные места в обоих ответах. До правки ответ занял 123,50 с, после — 127,58 с. Туко оба раза исключил архитектурное сравнение по коду и подтвердил PASB. По строгому прочтению условия совпали пять из шести решений в каждом ответе. В спорной работе авторы применяли Hermes для сбора корпуса и сообщили его размер. Условие «измеряли качество или наблюдаемое поведение самого Hermes» проверили отдельно. Эта пара прогонов не показала прироста точности или скорости. [Методы архитектурного сравнения](https://arxiv.org/html/2604.14228v3#Sx1.SSx1) · [Методы PASB](https://arxiv.org/html/2607.10526v5#S4.SS0.SSS0.Px1.p1) · [Сбор данных MoltBook](https://arxiv.org/html/2605.27349v1#S3.SS1)

В отдельном контроле по аннотациям Туко поставил три разных решения. PASB подошёл, спектрограф Mercator HERMES оказался другой системой, а для ShellBench он ответил «неясно». Когда в следующем чате можно было читать методы и приложения ShellBench, Туко подтвердил версию Hermes и измеренный результат. В статье про Memanto он отделил авторский прогон 503 из 600 от заимствованного результата Mem0 424 из 600. [ShellBench, приложение A](https://arxiv.org/html/2611.32946v1#A1.T4) · [Memanto, §5](https://arxiv.org/html/2611.28231v1#S5)

При явном критерии измерения работы самого Hermes Туко исключил MoltBook и объяснил, какие показатели относятся к соцсети. После правки завершились все восемь чатов. Проверяющие подтвердили 15 из 15 однозначных решений. Ещё одно решение по исходному вопросу о MoltBook зависит от смысла слова «результат». Среди контрольных случаев были обратное направление перевода и проверка только по аннотации. Изменение относится к правилам Туко. Движок поиска в этом прогоне не менялся.

[Правило отбора для агентов](agents.md#отбор-работ-по-условию) · [Вопросы, сверка первоисточников и время ответов](checks/tuco-screening.json)
