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
