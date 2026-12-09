# Что влезает в 32 ГБ RAM + 8 ГБ VRAM (проверено по размерам файлов)

Правило Strata: эксперты шарда 1 держатся в RAM, остальное — на GPU; нужно
RAM ≈ эксперты + ~10 ГБ на систему. Для low-RAM режима эксперты читаются
с SSD (медленно, допустимо для Coder и Gyro).

| Модель | Файлы | Эксперты (шард 1) | Нужно RAM | Влезает |
| --- | ---: | ---: | ---: | --- |
| **Qwen3.8-Flash-Next abliterated IQ3_S** (SC117) | 55.1 + 28.8 = 83.9 ГБ | **55.1 ГБ** | ~62 ГБ | **НЕТ** |
| Qwen3.8-Flash-Next abliterated IQ3_XXS | 47.3 + 28.8 = 76.1 ГБ | 47.3 ГБ | ~60 ГБ | НЕТ |
| Qwen3.8-Flash-Next abliterated IQ2_XS | 39.7 + 28.8 = 68.5 ГБ | 39.7 ГБ | ~48 ГБ | НЕТ |
| Qwen3.8-Flash-Next abliterated Q2_0 | 38.0 + 28.8 = 66.8 ГБ | 38.0 ГБ | ~48 ГБ | НЕТ |
| Qwen3.8-Flash-Next **Coder** abliterated IQ1_M (Abiray) | 29.9 + 28.8 = 58.7 ГБ | 29.9 ГБ | ~32 ГБ | **ДА**, low-RAM |
| **Qwen3.6-35B-A3B abliterated Q4_K** (Huihui, MTP) | 21.7 ГБ | ~18 ГБ | ~32 ГБ | **ДА** |
| Qwen3.6-35B-A3B abliterated IQ4_XS (mradermacher) | 18.9 ГБ | ~16 ГБ | ~28 ГБ | ДА |
| Qwen3.6-35B-A3B UD-Q4_K_XL (наша) | 22.85 ГБ | 18.75 ГиБ | 32 ГБ | ДА (проверено) |

## Вывод

Abliterated **Flash-Next IQ3_S не помещается**: 55.1 ГБ экспертов при 32 ГБ RAM.
Минимум для Flash-Next на этой машине — Coder IQ1_M (29.9 ГБ, low-RAM) или
Gyro-S (27.6 ГБ VRAM+RAM). Если нужна именно abliterated-модель — брать
**Qwen3.6-35B-A3B abliterated** (Huihui, Q4_K 21.7 ГБ): та же архитектура
`qwen35moe` с MTP-блоком, что и наша рабочая модель, и она влезает.

Ссылки:
- https://huggingface.co/SC117/Qwen3.8-Flash-Next-GSQ-RCO-abliterated-GGUF
- https://huggingface.co/Abiray/Qwen3.8-Flash-Next-Orca-Abliterated-GSQ-RCO-Coder-GGUF
- https://huggingface.co/huihui-ai/Huihui-Qwen3.6-35B-A3B-abliterated-MTP-GGUF
- https://huggingface.co/mradermacher/Huihui-Qwen3.6-35B-A3B-abliterated-GGUF
