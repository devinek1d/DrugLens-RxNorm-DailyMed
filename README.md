# DrugLens: RxNorm × DailyMed + MCP

**Мультиагентный веб-сервис для поиска и объяснимого сравнения официальных лекарственных инструкций США.**

Проект сделан как отдельный вариант предоставленного пользователем учебного проекта ПИМИМ: используется идея раздельных агентов-источников, оркестратора, проверки и веб-панели. Старый проект посвящён публикациям (PubMed + DailyMed), новый — идентификации и сопоставлению конкретных лекарственных продуктов (RxNorm + DailyMed).

## Что умеет

- Ввод одного либо двух лекарственных названий (рекомендуются английские названия рынка США).
- `RxNormAgent`: поиск продуктов и стандартных понятий, поиск ингредиентов по выбранному RxCUI.
- `DailyMedAgent`: поиск SPL-инструкций по RxCUI; при отсутствии результата видимое переключение на менее точный поиск по названию.
- Парсинг XML по официальным кодам LOINC: показания, противопоказания, предупреждения, нежелательные реакции, взаимодействия, дозирование, boxed warnings и типовые предупреждения OTC (безрецептурных лекарств).
- `VerificationAgent`: сравнение **точных RxCUI** действующих веществ, статусов доступности/буквального совпадения разделов инструкций; никаких выдуманных клинических интерпретаций.
- Оригинальные английские выдержки, ссылки на оригинал DailyMed, скачивание машиночитаемого JSON-отчёта.
- Независимые сообщения об ошибках источников, повторные запросы при временных ошибках, кеш Streamlit на 30 мин.

### Быстрый старт

Нужен Python 3.10+.

```bash
python -m venv .venv
# Windows:
.venv\Scripts\activate
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
streamlit run streamlit_app.py
```

Откройте `http://localhost:8501`. Попробуйте `Advil` и `Motrin`. После поиска выберите конкретную дозировку / форму и саму инструкцию SPL.

На Windows можно запустить одной командой из PowerShell: `./run.ps1`. На Linux/macOS: `sh ./run.sh`. Скрипт создаёт виртуальное окружение, устанавливает зависимости и запускает Streamlit.

## MCP-инструменты

В боковом меню Streamlit откройте страницу **MCP инструменты**. Там доступны три независимых транспорта:

| Источник | Транспорт | Инструменты |
| --- | --- | --- |
| `mcp_lab.stdio_server` | дочерний Python-процесс, stdin/stdout | ИМТ, шкала Глазго, клиренс Cockcroft–Gault, каталог методик |
| `mcp_lab.http_server` | отдельный локальный процесс на `127.0.0.1:8000/mcp` | ИМТ, Глазго, Cockcroft–Gault, CHA₂DS₂-VASc, кальций с поправкой на альбумин |
| [openFDA MCP в Glama](https://glama.ai/mcp/connectors/io.github.cyanheads/openfda-mcp-server) | публичный Streamable HTTP, `https://openfda.caseyjhand.com/mcp` | поиск инструкций, нежелательных явлений, отзывов, регистрации и другие инструменты FDA |

Сетевой сервер запускается веб-приложением отдельным процессом при первом обращении. Для ручного запуска: `python -m mcp_lab.http_server`. Используется Streamable HTTP, поддерживаемый заданием как вариант сетевого транспорта. У сервера один MCP-эндпоинт `/mcp`; устаревшие `/sse` и `/messages` не нужны.

Клиент выполняет настоящий MCP-обмен: `initialize` → `tools/list` → `tools/call`, закрывает сессию и сохраняет фактические JSON-RPC пакеты в инспекторе. Формы строятся из `inputSchema` инструментов. Входные значения приводятся к нужным типам; пустые числовые поля получают демонстрационные значения, а выход за границы отображается предупреждением. Для внешнего сервера установлен таймаут 15 секунд, повторная попытка при сетевом сбое и кэш Streamlit на 15 минут.

Примеры для защиты: `calculate_bmi` (70 кг, 170 см), `network_gcs` (4, 5, 6) и `openfda_get_drug_label` (`openfda.brand_name:Advil`, `limit=1`, `sections=warnings`). После вызова раскройте **Инспектор JSON-RPC**. У Advil есть разные составы и формы выпуска; сверяйте выбранную запись и её действующие вещества.

Файл `.cursor/mcp.json` содержит конфигурации всех трёх серверов. Для запуска stdio-сервера из Cursor рабочей директорией должен быть корень проекта, а команда `python` должна указывать на окружение с установленным пакетом `mcp`.

Расчёты предназначены для учебной демонстрации. У openFDA и DailyMed могут различаться версии инструкций; отсутствие сообщения о взаимодействии не означает доказанную безопасность сочетания препаратов.

### Публикация

1. Загрузите **содержимое этой папки**, без старого проекта и без `.venv`, в GitHub-репозиторий.
2. Откройте [Streamlit Community Cloud](https://share.streamlit.io/).
3. Выберите репозиторий, ветку и точку входа `streamlit_app.py`. Зависимости будут установлены из `requirements.txt`.
4. Запустите приложение. API RxNorm/DailyMed публичны; платный LLM и токены для обычного поиска **не нужны**.

Если нужен повышенный лимит RxNav, опциональный `UMLS_API_KEY` можно задать через переменные окружения (не коммитить ключ в репозиторий).

### Структура

```text
streamlit_app.py           — интерфейс
requirements.txt           — зависимости
.streamlit/config.toml     — тема
  druglens/client.py       — API-клиент с retry, timeout
  druglens/rxnorm_agent.py — поиск RXCUI, форм и ингредиентов
  druglens/dailymed_agent.py — поиск SPL, XML / LOINC
  druglens/coordinator.py  — оркестрация и проверка
  tests/                   — офлайн-тесты с имитацией ответов API
  ДОКЛАД.md                — тезисы для защиты
```

## Архитектура

```mermaid
flowchart TD
    UI[Streamlit] --> C[Оркестратор]
    C --> A[RxNormAgent]
    C --> B[DailyMedAgent]
    A --> R[(RxNorm API)]
    B --> D[(DailyMed API)]
    A --> C
    B --> C
    C --> P[Парсер SPL XML]
    P --> V[VerificationAgent]
    A --> V
    V --> O[Сравнение и JSON отчёт]
    O --> UI
```

Агенты поиска независимы и могут выполняться параллельно. Это **не имитация врачебного консилиума**: отдельные роли имеют явные вызовы, выходные данные и правила проверки. Отсутствие результата API и отсутствие данных в конкретном SPL показываются явно.

## Источники и контракты

- [RxNorm getDrugs](https://lhncbc.nlm.nih.gov/RxNav/APIs/api-RxNorm.getDrugs.html): `GET https://rxnav.nlm.nih.gov/REST/drugs.json?name=...`
- [RxNorm getRelatedByType](https://lhncbc.nlm.nih.gov/RxNav/APIs/api-RxNorm.getRelatedByType.html): `GET /REST/rxcui/{rxcui}/related.json?tty=IN+PIN+MIN`
- [DailyMed v2 SPL search](https://dailymed.nlm.nih.gov/dailymed/webservices-help/v2/spls_api.cfm): `GET /dailymed/services/v2/spls.json?rxcui=...` либо `?drug_name=...`
- [DailyMed SPL XML](https://dailymed.nlm.nih.gov/dailymed/app-support-web-services.cfm): `GET /dailymed/services/v2/spls/{SETID}.xml`
- [FDA SPL LOINC section references](https://www.fda.gov/drugs/fdas-labeling-resources-human-prescription-drugs/selection-appropriate-spl-codes-human-prescription-drug-labeling)

## Ограничения и честная проверка

- Если несколько продуктов относятся к одному действующему веществу, это **не делает их взаимозаменяемыми**: важны дозировка, путь введения, форма, производитель и показания.
- DailyMed содержит **маркировку, представленную компаниями**; её содержимое не обязательно проверено FDA и может отличаться от последней FDA-approved инструкции. DailyMed описывает главным образом **продукты американского рынка**. Названия из России могут не найтись.
- При поиске по названию приложение честно пишет «по названию», а не заявляет о точном RxCUI-сопоставлении.
- Разные или отсутствующие текстовые разделы не означают сравнительную эффективность или безопасность: это **только сопоставление документации**.
- API обновляются, поэтому разработчик должен периодически перепроверять контракты и корректность классификаций.

### Тесты

```bash
python -m unittest discover -s tests -v
python -m compileall -q streamlit_app.py druglens
```

Тесты выполняются без интернета. **В текущей рабочей среде прямые сетевые обращения к rxnav.nlm.nih.gov и dailymed.nlm.nih.gov недоступны**, поэтому live end-to-end тест необходимо выполнить на устройстве или облачном хостинге с доступом к официальным API.

## Атрибуция NLM

This product uses publicly available data from the U.S. National Library of Medicine (NLM), National Institutes of Health, Department of Health and Human Services; NLM is not responsible for the product and does not endorse or recommend this or any other product.
