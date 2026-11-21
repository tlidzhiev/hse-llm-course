# HW-06: инференс Qwen3-8B, speculative decoding, нагрузочное тестирование

Результаты и выводы лежат в `REPORT.md`. Здесь описано, как устроены скрипты и как всё воспроизвести.

## Структура

```
Dockerfile, serve.sh, benchmark.sh, load_test.sh, data/   # исходные файлы задания (не менялись)
configs/            # по одному .sh на каждую конфигурацию движка (обёртки над serve.sh)
scripts/
  common.sh         # поднять сервер -> дождаться /health -> снять /metrics -> остановить
  bench_rpm.sh      # benchmark.sh с параметром RPM (для задачи 2)
  run_task1.sh      # задача 1: все конфиги при 120 RPM (benchmark.sh)
  run_task2.sh      # задача 2: свип RPM со спекдеком и без
  run_task3.sh      # задача 3: load_test.sh по сетке RPM (300 с на точку)
  queue.sh          # очередь команд для одной GPU (queues/<name>.txt)
  report.py         # таблицы (report/*.md, *.csv) и графики (report/figures/*.png)
results/            # сырые результаты AIPerf + логи сервера + метрики vLLM
REPORT.md           # отчёт
```

## Как мерили

Перед каждым замером `scripts/common.sh` поднимает сервер заново, так что prefix/KV-кеш и счётчики `/metrics` гарантированно пустые. `benchmark.sh` и `load_test.sh` вдобавок сами вызывают `POST /reset_prefix_cache`; для этого в `serve.sh` включён `VLLM_SERVER_DEV_MODE=1`.

Перед замером идёт прогрев на 40 запросов (он встроен в скрипты AIPerf), после него кеш сбрасывается. Параметры генерации заданы в самом `data/requests.jsonl`: `temperature=0`, `seed=42`, `max_tokens=512`, `enable_thinking=false`.

В задаче 1 каждая конфигурация прогоняется `REPEATS` раз (по умолчанию 2), в таблицу идут среднее и std.

## Запуск

```bash
docker build -t hw06 .
docker run --gpus all --ipc=host -it \
  -v "$PWD":/homework \
  -v ~/.cache/huggingface:/root/.cache/huggingface \
  -e HF_TOKEN \
  hw06 bash

# внутри контейнера
bash scripts/run_task1.sh                                  # все configs/*.sh, ~10-15 мин на прогон
# -> подставить лучшие значения в configs/14_tuned.sh и configs/27_tuned_eagle3.sh
REPEATS=3 bash scripts/run_task1.sh 00_baseline 14_tuned 27_tuned_eagle3

bash scripts/run_task2.sh 14_tuned 27_tuned_eagle3         # RPMS="..." REQUEST_COUNT=... опционально
bash scripts/run_task3.sh 27_tuned_eagle3                  # грубая сетка
RPMS="600 660 720" bash scripts/run_task3.sh 27_tuned_eagle3   # уточнение около порога

# на хосте
pip install matplotlib
python3 scripts/report.py --nospec 14_tuned --spec 27_tuned_eagle3
```

Если директория с результатом уже есть, скрипт пропускает этот замер, поэтому после падения его можно просто перезапустить.

Длинные серии удобно ставить в очередь. Внутри контейнера запускается `bash scripts/queue.sh gpu0`, после чего раннер по одной выполняет команды из `queues/gpu0.txt`. Файл можно дописывать во время работы.

## На что обратить внимание

Конфиги `24`, `25` и `26` берут EAGLE-3 голову из переменной `EAGLE3_MODEL` (по умолчанию `AngelSlim/Qwen3-8B_eagle3`). Другую голову можно подставить так: `EAGLE3_MODEL=<repo> bash scripts/run_task1.sh 25_eagle3_k3`.

Флаг `--async-scheduling` (`12`) и драфт-модель (`22`, `23`) зависят от версии vLLM. Если сервер не поднялся, ошибка будет в `results/.../runN.server.log`, а скрипт перейдёт к следующему конфигу.

`report.py` ищет метрики по имени в экспорте AIPerf. В другой версии AIPerf поля могут называться иначе, поэтому после первого прогона стоит сверить цифры с итоговой таблицей AIPerf в консоли.
