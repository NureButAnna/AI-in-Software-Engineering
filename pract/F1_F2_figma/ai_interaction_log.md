# AI Interaction Log: Design Review & Defect Triage for PaperTrail

## 1. Metadata and Session Context

- **Project:** PaperTrail (Desktop Web App for Personal Bureaucratic Case & Document Management)
- **Course / Assignment Module:** Practical Assignment, Steps 13–16 (F1 Generation, Manual Review, Defect Log & F2 Correction)
- **Primary AI Model:** Gemini 3 Flash (Web, Paid Tier)
- **Figma AI Agent:** Figma Agent (Native LLM/Design Agent in Figma Design Desktop)
- **Session Date:** October 21–22, 2026
- **Base Artifacts Evaluated:**
  - `05_Figma_Brief_v1.1.md` (Approved Canonical Design Brief v1.1)
  - `PaperTrail_Screen_Contracts_G3.docx` (Screen Contracts Specification for Release MVP)
  - `02_Screen_Map_v0.2.docx` (Screen Map v0.2)
  - `BEFORE_REVIEW.fig` (Pre-review raw export of F1 Agent canvas)
  - `Defect_Log_PaperTrail.docx` (Initial student defect log)
  - `Change_Report.docx` (Change report returned by Figma Agent)
  - `Link to the chat: ` https://share.gemini.google/8MU83qv6pbxP

## 2. Підсумок діалогу

- Обрано формат Defect Log для п. 14: таблиця з 7 колонок (ID, тип/severity, локація, джерело, фактичний стан, очікуваний стан, виправлення), класи DEF / UX / Q і пріоритети P1–P3; створено шаблон і оновлений журнал `Defect_Log_PaperTrail_Upgraded.docx`.
- Перевірено дизайн Figma Agent за брифом v1.1, Screen Map і Screen Contracts G3; знайдено пропущені дефекти (S-03, S-04, C-06) та пропозиції, що суперечили брифу.
- Вирішено питання кольору помилок: за брифом макет grayscale, тому помилки виділяються обводкою 2 px #333333 і жирним текстом, а червоний колір винесено в нерозв’язані питання.
- Складено запит F2 для Figma Agent і визначено кадри для редагування (S-01–S-09, локальні компоненти). Агент зупинився через посилання на документи, яких не було в його контексті, тому частину правок виконано вручну за п. 16.
- Оформлено Change Report і unresolved list (UNRES-01–UNRES-06) та розділ про ручні виправлення з доказами у `Wireframes_v2.fig`.
- Складено запити для Figma Agent на стан помилки завантаження списку та екрани S-10 (404) і S-11 (500).

# Session 2: Correction after instructor review (Wireframes_v2 → Wireframes_v3)

## 1. Metadata and Session Context

- **Course step:** F2 correction after instructor review; supporting updates for P1 and G6
- **Primary AI Model:** Claude Opus 5.5 (claude.ai, project "PaperTrail")
- **Figma AI Agent:** Figma Agent (Figma Design)
- **Operator:** Бут Анна
- **Session Date:** November 28, 2026
- **Base Artifacts Evaluated:**
  - Instructor review remarks (DEF-01, T-04, AC-08.2, AC-09.4, DEF-02, S-05/S-07 data, M-05, ST-05, T-02/T-05/T-06)
  - `PaperTrail.fig`, `PaperTrail2.fig`, `PaperTrail3.fig` (exports of the working Figma file)
  - `test_record.docx`, `06_Review_Report.docx` (US-08, US-09 rows), repository structure `pract/`

## 2. Підсумок діалогу

- Перевірено експорти макета (`PaperTrail.fig`, `PaperTrail2.fig`, `PaperTrail3.fig`) за зауваженнями викладача; після кожної версії складено перелік виправленого й того, що лишилося.
- Узгоджено рішення для AC-07.2: множинний вибір пов’язаних справ у M-02 зі станами «порожньо», «розкритий список», «дві вибрані справи» і результатом на S-07.
- Складено запит англійською для Figma Agent на решту правок (M-02a/b, S-05a–d, ST-05, контакти установи, MSG-07/08, тексти й дані); чотири дрібні правки переходів автор виконав вручну.
- Перевірено протокол тестів і матрицю G6: пояснено зауваження про підміну вимоги в AC-08.2 і AC-09.4, переглянуто рекомендацію щодо «Замінити файл», бо заміна файлу виходить за межі MVP (T-10).
