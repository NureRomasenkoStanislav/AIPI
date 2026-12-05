# Паспорт мультиагентної системи (MAS Card)

## 1. Загальні відомості
* **Назва системи:** `incident-postmortem-team` (Аналіз журналу інциденту та генерація Postmortem-звіту)
* **Варіант завдання:** Варіант 12 — *Аналіз журналу інциденту*
* **Фреймворк і версія:** Google ADK `2.16.0` (`google.adk.workflow.Workflow`, `LlmAgent`, `FunctionNode`, `JoinNode`)
* **Базова LLM-модель:** `gemini-2.5-flash` (через `GEMINI_API_KEY`)

## 2. Призначення та межі застосування
* **Призначення:** Автоматизований розбір сирих технічних логів виробничих інцидентів, паралельне відновлення хронології та аналіз першопричини (метод «5 чому»), синтез структурованого Postmortem-звіту з планом запобіжних заходів (Action Items) та обов'язкова верифікація якості.
* **Коли застосовувати:** Коли потрібно швидко перетворити розрізнений журнал подій (з таймстемпами, сервісами та повідомленнями про помилки) у стандартизований інженерний документ із відповідальними та строками.
* **Коли НЕ застосовувати:** Для коротких повідомлень без часових міток (відхиляються на вході вузлом `validate_input` без викликів LLM), а також для виконання автоматичних змін у продакшн-інфраструктурі (система працює лише в режимі аналізу тексту без зовнішніх інструментів запису).

## 3. Агенти і вузли
| Вузол | Тип | Роль / функція | Вхідні дані / стан | Вихідна схема | Ключ стану |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `validate_input` | `FunctionNode` | Детермінована перевірка вхідного журналу (мін. 40 символів, ≥ 2 таймстемпи) | Повідомлення користувача | `str` (`valid` / `invalid`) | `input_valid`, `incident_log`, `error_message` |
| `timeline_builder` | `LlmAgent` | Виділення 2–12 ключових подій та впорядкування хронології | `{incident_log}` | `TimelineOutput` | `timeline_data` |
| `root_cause_analyst` | `LlmAgent` | Аналіз першопричини за методом «5 чому», тригери та зачеплені сервіси | `{incident_log}` | `RootCauseOutput` | `root_cause_data` |
| `join_analysis` | `JoinNode` | Бар'єр синхронізації паралельних гілок `timeline_builder` і `root_cause_analyst` | Обидві гілки | — | — |
| `postmortem_writer` | `LlmAgent` | Формування повного Postmortem-документа та Action Items із відповідальними | `{incident_log}`, `{timeline_data}`, `{root_cause_data}`, `{review_feedback}` | `PostmortemDraft` | `postmortem_draft` |
| `verify_postmortem` | `FunctionNode` | Детермінована перевірка: хронологія впорядкована за часом; кожна дія має `owner` | `postmortem_draft` | `str` (`ok` / `invalid_format` / `force_finish`) | `format_valid`, `review_feedback` |
| `reviewer` | `LlmAgent` | Критичне рецензування повноти, узгодженості та реалістичності заходів | `{incident_log}`, `{postmortem_draft}` | `ReviewVerdict` | `review_verdict` |
| `decide_revision` | `FunctionNode` | Контроль циклу доопрацювання з жорстким лімітом `MAX_REVISIONS = 2` | `review_verdict`, `revision_count` | `str` (`revise` / `finish`) | `revision_count`, `decision` |
| `build_final_report` | `FunctionNode` | Детермінована збірка фінального Markdown-звіту зі стану сесії | Весь стан сесії | `str` | `final_report` |

## 4. Граф виконання
```text
START -> validate_input
  ├─ [invalid] -> build_final_report
  └─ [valid]   -> (timeline_builder || root_cause_analyst)  [max_concurrency=2]
                     -> join_analysis (JoinNode)
                     -> postmortem_writer
                     -> verify_postmortem
                          ├─ [invalid_format, iter < 2] -> postmortem_writer
                          ├─ [force_finish]             -> build_final_report
                          └─ [ok] -> reviewer
                                       -> decide_revision
                                            ├─ [revise, iter < 2] -> postmortem_writer
                                            └─ [finish] -> build_final_report