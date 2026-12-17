# SchemaForge

SchemaForge turns unstructured text into validated structured data through any
OpenAI-compatible `/v1/chat/completions` API. The selected scenario is vacancy
extraction. It combines few-shot prompting, guided JSON generation, Pydantic/JSON
Schema validation, deterministic normalization, and an automatic repair loop.
It supports single texts, asynchronous JSONL batches, checkpoints, evaluation metrics,
and JSONL or Parquet output.

No model is trained or bundled. The same application works with Ollama, llama.cpp,
vLLM, or a cloud provider by changing environment variables only.

## Architecture

```mermaid
flowchart LR
    CLI[Typer CLI] --> Service[Batch service]
    Service --> Extractor[Extraction + repair loop]
    Extractor --> HTTP[OpenAI-compatible HTTP client]
    HTTP --> Model[Ollama / llama.cpp / vLLM / cloud]
    Extractor --> Normalize[Regex normalization]
    Normalize --> Validate[JSON Schema validation]
    Validate -->|invalid + feedback, max 3 retries| HTTP
    Validate -->|valid| Writers[JSONL / Parquet writers]
```

The package uses ports and adapters: `Extractor` depends on a small protocol rather
than a provider SDK. This keeps business logic testable and provider-independent.
Pydantic validates configuration, vacancy fields, and input/output records. YAML or
JSON Schema files compile into dynamic Pydantic models, while JSON Schema is passed to
the model for guided decoding. Batch work uses `asyncio.Semaphore`, writes a checkpoint
by record ID, and can resume after a failure. Logs go to stderr as JSON; command results
go to stdout or output files.

## Requirements

- Python 3.11–3.13 and [uv](https://docs.astral.sh/uv/), or Docker 24+
- An OpenAI-compatible model endpoint
- Up to 24 GB RAM; no GPU is required with a 4-bit Qwen2.5 model

## One-command demonstration

Start the recommended local model once:

```bash
ollama run qwen2.5:1.5b
```

Then install and demonstrate the main use case:

```bash
make install && make demo
```

Environment defaults already target Ollama at `http://localhost:11434/v1`. Override
them for any other compatible server:

```bash
export OPENAI_BASE_URL=https://provider.example/v1
export OPENAI_API_KEY=secret
export OPENAI_MODEL=Qwen/Qwen2.5-3B-Instruct
```

## CLI usage

Extract one vacancy:

```bash
uv run schemaforge extract \
  "Ищем Python-разработчика в ООО Альфа. Зарплата 180000–240000 RUB." \
  --schema schemas/vacancy.yaml
```

Run an asynchronous batch with a checkpoint:

```bash
uv run schemaforge extract run \
  --schema vacancy \
  --in examples/vacancies.jsonl \
  --out data/vacancies.parquet \
  --format parquet \
  --concurrency 4 \
  --checkpoint data/vacancies.checkpoint.jsonl
```

Evaluate predictions against the checked-in gold sample:

```bash
uv run schemaforge extract eval \
  --schema vacancy \
  --in examples/vacancies.jsonl \
  --gold examples/vacancies_gold.jsonl
```

Download vacancy cards when the HeadHunter API is accessible:

```bash
uv run schemaforge hh "Python разработчик" --out data/hh.jsonl --pages 1
uv run schemaforge extract run --schema vacancy --in data/hh.jsonl --out data/hh.parquet --format parquet
```

The evaluator reports precision and recall for every schema field, validity before
and after retries, mean attempts and total elapsed time. Use `--out report.json` to
save the JSON report and see the experiment below for mode comparison.

For optional public benchmark datasets, install the Hugging Face client and use the
included fetch script:

```bash
uv pip install datasets
uv run python scripts/fetch_hf_datasets.py --name conll2003 --out data/conll2003.jsonl
```

Generate a deterministic 500-record benchmark for the asynchronous pipeline:

```bash
uv run python scripts/generate_benchmark.py --count 500
uv run schemaforge extract run --schema vacancy \
  --in data/vacancies_500.jsonl --out data/vacancies_500.parquet \
  --format parquet --concurrency 4 --checkpoint data/vacancies_500.checkpoint.jsonl
```

For the first project stage, generate 20 records for a manual review:

```bash
uv run python scripts/generate_benchmark.py --count 20 --out data/vacancies_20.jsonl
```

The CLI supports four model-output modes:

1. `--mode free` asks for JSON in the prompt without a response-format constraint.
2. `--mode json` uses OpenAI-compatible JSON mode.
3. `--mode schema` uses guided JSON Schema decoding and is the default.
4. `--mode grammar` sends `LLAMA_CPP_GRAMMAR` to a llama.cpp-compatible server.

Print a generated Pydantic JSON Schema:

```bash
uv run schemaforge schema vacancy
```

Input lines require a non-empty `text` field and may contain an `id`. Failed records
contain `ok=false` and an error, while processing continues. Use `schemaforge health`
to test API connectivity. Run `schemaforge --help` for all options.

## Эксперимент на 50 вакансиях hh.ru

Источник — [архивная выгрузка объявлений hh.ru](https://github.com/dm-berkut/Excel/tree/3c2210bca920ebec0e75ea1e95afc24c0fef4ca3).
При прямом запросе API HeadHunter вернул HTTP 403. В эксперименте использован
публичный снимок, а не текущие результаты поиска. Скрипт выбирает 50 уникальных
ID из снимка по фиксированному хешу. На вход подаются текст карточки и первые
350 символов описания. Эталонная разметка строится из отдельных исходных колонок
без вызова LLM. Поэтому эксперимент проверяет извлечение из коротких карточек с
подписями полей. Разметка не проходила полную ручную проверку.

Записи сопоставляются по ID. Пропущенные и дублирующиеся ID считаются ошибкой
набора. Precision для поля — доля совпадений среди заполненных предсказаний.
Recall — доля совпадений среди заполненных эталонов. Для текста игнорируются
регистр, различия в пробелах и совместимые формы Unicode. Список навыков
сравнивается целиком как множество. Пустые списки и `null` считаются отсутствием
значения. Для навыков частичное пересечение не засчитывается. JSON `null` в
отчёте о метриках означает нулевой знаменатель.

Доля валидных ответов с первой попытки считается до повторов, после обычной
нормализации и проверки по схеме и Pydantic. Финальная доля учитывает повторы.
Неудачные записи входят в знаменатель и снижают recall заполненных полей.
Время — полное время пакетной обработки, включая повторы. Precision и recall
в таблице рассчитаны по финальным результатам. Например, ответ после повтора
может улучшить recall, но не долю валидных первых ответов.

### Результаты

<!-- hh50-results-start -->
| Режим | Валидны с первой попытки | Валидны после повторов | Среднее число попыток | Время, с |
|---|---:|---:|---:|---:|
| [free](benchmarks/hh50-free.json) | 66% | 66% | 1,68 | 369,136 |
| [json](benchmarks/hh50-json.json) | 64% | 66% | 1,70 | 498,124 |
| [schema](benchmarks/hh50-schema.json) | 100% | 100% | 1,00 | 375,490 |
| [grammar](benchmarks/hh50-grammar.json) | 60% | 66% | 1,74 | 885,200 |

Precision / recall по полям. «Эталонов» — число записей, где поле заполнено.

| Поле | Эталонов | free | json | schema | grammar |
|---|---:|---:|---:|---:|---:|
| `title` | 50 | 90,9% / 60% | 90,9% / 60% | 86% / 86% | 87,9% / 58% |
| `company` | 50 | 97% / 64% | 97% / 64% | 94% / 94% | 90,9% / 60% |
| `salary_min` | 12 | 100% / 16,7% | 0% / 0% | 66,7% / 100% | 100% / 16,7% |
| `salary_max` | 15 | 0% / 0% | 100% / 6,7% | 87,5% / 93,3% | 100% / 13,3% |
| `currency` | 18 | 40% / 11,1% | 100% / 5,6% | 81,8% / 100% | 22,2% / 11,1% |
| `employment_type` | 30 | 100% / 70% | 100% / 66,7% | 85,7% / 100% | 100% / 66,7% |
| `published_at` | 50 | 100% / 64% | 100% / 66% | 100% / 100% | 100% / 66% |
| `skills` | 29 | 73,7% / 48,3% | 65% / 44,8% | 78,1% / 86,2% | 12,1% / 13,8% |
<!-- hh50-results-end -->

При одинаковой итоговой валидности `free` и `json` дали разную долю
валидных первых ответов. Один ответ в режиме `json` прошёл проверку после
повтора. В режиме `schema` все 50 ответов прошли проверку сразу, при этом
из 18 заполненных нижних границ зарплаты с эталоном совпали 12. В режиме
`grammar` повторы исправили три записи, но итоговая валидность осталась 66%.
Допустимые коды валют эта грамматика не ограничивает. По списку навыков
целиком с эталоном совпали 4 записи в `grammar` и 25 в `schema`.

### Как повторить

Сохраните [CSV нужной версии](https://raw.githubusercontent.com/dm-berkut/Excel/3c2210bca920ebec0e75ea1e95afc24c0fef4ca3/_HH__202606301155.csv)
в `data/hh-source.csv`. SHA-256 исходного файла —
`0969290c81164fe0cd5ed3ff48b2519b4bf8bd923474d0d82be9bb612e15b60f`.
Скрипт ниже создаёт локальные входные данные и эталон. SHA-256 входных данных —
`18dc1ae75013e2011fc06ab5d47772d00c9fdde6972b853a6104f6517228fa7e`,
SHA-256 разметки —
`7c8277b168d62c320919372bb1e006a4161428918965c7f2e7ef9a22c6b42f34`.
В репозитории хранятся агрегированные отчёты.

Для всех режимов использован один сервер llama.cpp (сборка 11669, `620d2225c`),
одна модель Qwen2.5-1.5B-Instruct (GGUF Q4_K_M), Apple M5 на CPU и контекст 4096.
Модель была загружена заранее. Запуски шли последовательно, по одному запросу
одновременно, при температуре 0 и с двумя разрешёнными повторами на запись.
В таблице приведено время одного прогона каждого режима. Для GBNF отдельно
ограничен вывод до 512 токенов: в предварительном запуске модель могла
генерировать незавершённый ответ до таймаута. GBNF также ограничивает список
24 навыками длиной до 64 символов каждый. Отличия в ограничениях нужно
учитывать при сравнении времени. Для повторения укажите путь к GGUF-файлу
и запустите сервер в отдельном терминале:

```bash
llama-server --model /path/to/qwen2.5-1.5b-instruct-q4_k_m.gguf --alias qwen2.5:1.5b \
  --host 127.0.0.1 --port 18080 --device none -ngl 0 -fit off -c 4096 -np 1 --no-webui
```

```bash
uv run python scripts/prepare_hh_benchmark.py data/hh-source.csv data/hh50
export OPENAI_BASE_URL=http://127.0.0.1:18080/v1
export OPENAI_MODEL=qwen2.5:1.5b
export LLM_MAX_RETRIES=2
export LLM_TIMEOUT_SECONDS=60
export LLAMA_CPP_GRAMMAR="$(cat schemas/vacancy.gbnf)"
for mode in free json schema; do
  uv run schemaforge extract eval --schema vacancy --mode "$mode" --concurrency 1 \
    --in data/hh50/hh50.jsonl --gold data/hh50/hh50.gold.jsonl \
    --out "data/hh50/$mode.json"
done
```

Для прогона `grammar` перезапустите сервер с дополнительным флагом `-n 512`,
прогрейте модель коротким запросом и выполните:

```bash
uv run schemaforge extract eval --schema vacancy --mode grammar --concurrency 1 \
  --in data/hh50/hh50.jsonl --gold data/hh50/hh50.gold.jsonl \
  --out data/hh50/grammar.json
```

## Development

```bash
uv sync --all-extras
uv run pytest -m "not slow"
uv run ruff format --check . && uv run ruff check .
uv run mypy src
uv run pre-commit install
```

Unit tests mock HTTP/model responses and enforce at least 70% branch-aware coverage.
The real-model integration test is opt-in:

```bash
RUN_SLOW_TESTS=1 uv run pytest -m slow
```

Build and run the container:

```bash
docker build -t schemaforge:local .
docker run --rm --add-host=host.docker.internal:host-gateway \
  schemaforge:local health
```

For mounted batch files, use Compose:

```bash
mkdir -p data
docker compose run --rm schemaforge batch /app/examples/vacancies.jsonl \
  /app/data/vacancies.parquet --schema /app/schemas/vacancy.yaml --format parquet
```

## Configuration

| Variable | Default | Purpose |
|---|---|---|
| `OPENAI_BASE_URL` | `http://localhost:11434/v1` | Compatible API root |
| `OPENAI_API_KEY` | `ollama` | Bearer token |
| `OPENAI_MODEL` | `qwen2.5:1.5b` | Provider model identifier |
| `LLAMA_CPP_GRAMMAR` | unset | Optional GBNF grammar for `--mode grammar` |
| `LLM_TIMEOUT_SECONDS` | `60` | HTTP timeout |
| `LLM_MAX_RETRIES` | `2` | Repair attempts after the first call, maximum `3` |
| `LOG_LEVEL` | `INFO` | Structured log level |

## Known limitations

- Structured-output dialects differ slightly. Ollama, recent llama.cpp/vLLM, and
  OpenAI-style providers accept `response_format`; an older server may need upgrading.
- JSON Schema `format` values are hints unless a format checker is configured.
- Parquet requires reasonably consistent field types across a batch. Very heterogeneous
  schemas should use JSONL output.
- Extraction quality depends on the selected model. Qwen2.5-1.5B is fast for demos;
  Qwen2.5-3B is generally more accurate while remaining CPU-friendly in 4-bit form.
- Batch requests are bounded by `--concurrency`; a local CPU server should usually use
  a small value such as 2–4.
- Precision and recall are field-level metrics over the supplied gold JSONL file, not
  a replacement for a larger manually reviewed evaluation set.


