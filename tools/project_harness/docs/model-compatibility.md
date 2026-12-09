# Совместимость сторонних GGUF: HauhauCS Uncensored

Проверено 2026-10-28 по заголовку файла
`Qwen3.6-35B-A3B-Uncensored-HauhauCS-Aggressive-Q4_K_M.gguf`
(HuggingFace `HauhauCS/Qwen3.6-35B-A3B-Uncensored-HauhauCS-Aggressive`).

## Что это

- База: `Qwen/Qwen3.6-35B-A3B`, архитектура **`qwen35moe`** — та же, что у
  нашей Unsloth UD-Q4_K_XL.
- Версия «Uncensored / Aggressive»: fine-tune без отказов, заявлено 0/465
  отказов; датасеты и возможности базы не менялись.
- Лицензия Apache 2.0, файлы GGUF + mmproj f16 (899 МБ) для картинок.

## Заголовок GGUF (что важно движку)

| Параметр | Значение |
| --- | --- |
| `general.architecture` | `qwen35moe` |
| Тензоров | 733 |
| MTP-блок (`nextn.*`) | **нет** |
| Токенизатор | Qwen3.6 (тот же) |

## MTP-блок: что показал прогон 30.10.2026 (и чем это кончилось)

Запись от 28.10 («движок грузится без драфтов, ошибки `missing tensor` не будет») была
выводом из кода и оказалась неверной. Проверка `strata-q36 --serve` на этом файле умерла
до чтения весов:

```
strata-q36: missing qwen35moe.nextn_predict_layers
```

Причина — не тензоры, а страж архитектуры: `include/strata/artifact/gguf_reader.hpp:652`
требовал присутствие метаданных `qwen35moe.nextn_predict_layers` у каждого qwen35moe-файла.
Ключ несут только сборки Unsloth с MTP-слоем, поэтому любой сторонний GGUF (HauhauCS,
llmfan46 heretic) отклонялся, и `--mtp 0` не помогал: страж работает раньше.

В нашем форке ключ сделан опциональным (`geometry_from_gguf` уже читает его через `num()`,
который при отсутствии оставляет `n_mtp_layers = 0`), и это закрыто тестом
`tests/core/model_family_test.cpp`:

```
the guard accepts a qwen35moe file with no MTP key                        ok
without the key the geometry is 40 trunk layers and no MTP block          ok
```

Проверка на настоящем файле (`model_family_test --real <gguf>`, читаются только заголовки):

```
architecture guard: ok
family Qwen3.6-35B-A3B: layers 40 (+0 MTP), hidden 2048, attention 16/2 x 256 every 4,
  MoE 256 experts top-8 FF 512 shared 512, vocab 248320
layout: ok (733 tensors checked)
```

То есть после правки движок видит файл целиком: все 733 тензора попадают в таблицу
раскладки, MTP-слоя 0.

## Второй барьер: квант экспертов (замер тот же вечер, 30.10.2026)

Страж — не последняя стена. Пересобранный `strata-q36.exe` на heretic прошёл проверку
заголовков и отказал чуть позже:

```
strata-q36: blk.5.experts are Q4_K/Q4_K, which the native expert kernels do not take
(build with -DSTRATA_Q6K_EXPERTS=ON for Q6_K)
```

Дело в том, какие типы квантов собраны в grouped-ядра экспертов
(`src/kernels/cuda/iq_kernels.cu:844-853`, `STRATA_GU_FMTS` / `STRATA_D_FMTS`). Файл
`Q4_K_M` — динамический: у него down-проекция в 20 слоях из 40 лежит в `Q4_K`, а `Q4_K`
в списке down-типов нет ни при каком флаге (флаг `STRATA_Q6K_EXPERTS`, включённый в
`CMakeLists.txt:106` по умолчанию, добавляет `Q6_K`, поэтому слои 0-4 и 7, 10, 13… прошли,
а blk.5 — нет).

Совет в тексте ошибки («соберите с `-DSTRATA_Q6K_EXPERTS=ON`») в этом случае не помогает:
флаг уже включён. Нужен был бы ядро-путь для down в `Q4_K` — это работа над ядрами, а не
переключатель сборки.

Проверка по заголовку файла, до скачивания и до загрузки в память —
`glm\scripts\gguf_probe.py`:

```
пары квантов экспертов (gate/up, down): [('Q4_K', 'Q4_K'), ('Q4_K', 'Q6_K')]
Strata: отказ на самом раннем слое blk.5 (gate Q4_K / down Q4_K) — таких слоёв 20 из 40
```

Зонд воспроизвёл отказ движка слой в слой и на HauhauCS, и на heretic.

### Что отсюда следует для выбора файла

| Файл | Размер | Strata q36 | llama.cpp |
| --- | ---: | --- | --- |
| HauhauCS Q4_K_M (есть на D:) | 19.71 ГиБ | нет — down `Q4_K` | да, 32k с q8 KV |
| heretic Q4_K_M (есть на D:) | 19.78 ГиБ | нет — то же | да |
| Unsloth UD-Q4_K_XL (удалён с D:) | 21.28 ГиБ | да (замерено 28-29.10) | да |
| HauhauCS IQ4_XS | 17.4 ГиБ | подходит по типам (i-кванты в обоих списках) — не проверялось, файла нет | да |

Правило простое: Страта берёт файл, у которого `gate/up` и `down` всех слоёв попадают в
списки ядер (i-кванты, `Q4_K`/`Q5_K` в gate, `Q5_K`/`Q6_K`/`IQ4_XS`/`IQ4_NL` в down).
`Q4_K_M`-сборки сторонних авторов в это правило обычно не попадают.

### Как проверить квант до скачивания 19 ГБ

Типы экспертов лежат в заголовке GGUF, а он в начале файла. Хватает первых 50 МиБ, которые
отдаются Range-запросом за секунды:

```python
req = urllib.request.Request(url, headers={"User-Agent": "…", "Range": "bytes=0-52428799"})
open(r"E:\tmp\файл-head.gguf", "wb").write(urllib.request.urlopen(req, timeout=60).read())
```

Дальше `gguf_probe.py` по этому срезу работает как по настоящему файлу (он и читает только
заголовок). Так было проверено `HauhauCS …-IQ4_XS.gguf` перед тем, как его качать:

```
пары квантов экспертов (gate/up, down): [('IQ4_XS', 'IQ4_XS')]
Strata (сборка с Q6K_EXPERTS=ON): берёт все 40 слоёв
экспертных тензоров: 320, вес 16.08 GiB
```

Из того же среза вынимается и токенизатор (`tools\strata_tokenizer.py --gguf <срез>`), так что
к моменту окончания скачивания готово всё: `D:\Strata\packs\qwen36-iq4xs\tokenizer` и
`config/strata-hauhaucs-iq4xs.json` с порогом 18 ГиБ — он считает от реальных 16.08 ГиБ
экспертного пула, а не от 18.31 ГиБ, как у `Q4_K_M`.

## Кванты и влезает ли в 32 ГБ RAM / 8 ГБ VRAM

| Файл | Размер | Оценка |
| --- | ---: | --- |
| IQ2_M | 11.7 ГБ | влезает с запасом, качество ниже |
| IQ3_M | 15.4 ГБ | влезает |
| IQ4_XS | 18.7 ГБ | влезает, близко к нашей UD-Q4_K_XL |
| **Q4_K_M** | **21.2 ГБ** | **влезает, рекомендуемый баланс** |
| Q4_K_P | 23.4 ГБ | влезает, запас меньше |
| Q5_K_P | 28.0 ГБ | впритык/не влезает (эксперты ~24 ГиБ) |
| Q6_K_P и выше | 31-44 ГБ | не влезает |

Доля экспертов в файле — около 82 % (у нашей UD-Q4_K_XL 22.85 ГБ → 18.75 ГиБ
экспертов). Для Q4_K_M это ~17.4 ГиБ — как раз наш рабочий режим.

## Как запустить

```bat
cd /d E:\eXample\Documents\Source\Github\Strata-3060Ti\engine\build
set PATH=F:\CUDA\cuda-13.3\bin;%PATH%
strata-q36.exe --model D:\Strata\models\hauhau\Qwen3.6-35B-A3B-Uncensored-HauhauCS-Aggressive-Q4_K_M.gguf ^
  --max-context 2048 --chunk 128 --no-graph --batch 1 --mtp 0 ^
  --bench-pp 128 --bench-tg 16
```

`setup.py` для этого файла не подойдёт: он ищет имена из своего манифеста.
Прямой запуск `strata-q36` — надёжный путь.

Ожидаемая скорость — как у нашей модели (тот же размер и архитектура):
~15-18 tok/s decode, первый ответ медленнее (подгрузка в RAM).
