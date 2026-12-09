# Анализ кода nv-uefi-unlocker под RTX 3060 Ti (10de:2489)

Клон: `Fork\nv-uefi-unlocker` (main, 2026-10-28), релиз v2.1.0. Цель — понять,
что именно делает код, где он выбирает ассеты для GA104 и нужна ли адаптация.

## 1. Маршрутизация по device ID

`loader/src/main.rs:173-190`:

```rust
let family: &str = match dev {
    0x2200..=0x22ff | 0x2400..=0x25ff => "ga102",
    ...
};
```

`2489` попадает в `0x2400..=0x25ff` → семейство **ga102**. Комментарий рядом
прямо говорит, что блоки «die-family-pure», а GA100 (`20b0/20c2/20f1`) вырезан.
Имена файлов на флешке: `booter_load_ga102.bin`, `gsp_boot_desc_ga102.bin`,
`gsp_boot_ga102.bin`, `fwimage_ga102.bin`, `fwsignature_ga102.bin`,
`v67-ga102-four-plm.bin` — ровно то, что лежит в нашем `usbroot-ga102`.

**Вывод:** для нашей карты ничего добавлять в routing не нужно.

## 2. Состав payload и что он пишет

`loader/src/tx_booter.rs`:

- `V67_SIZE = 0xfa00` (64000 байт) — совпадает с `v67-ga102-four-plm.bin`.
- `booter_patch_v67()` копирует payload в патч-слот подписанного booter'а,
  проверяя длину и границы (`patch_loc + V67_SIZE <= image.len()`).
- Для **ga102** payload делает **одну** firmware-запись `FEAT_OVR_PLM`
  (0x823804); комментарий `tx_booter.rs:807`: «GA102 canonical payload: ONE write
  (FEAT_OVR_PLM). The ga102 patched-word table carries no marker and no
  WPRCFG/FBPA/WPR writes». SS0/SS1 — **хост-запись после открытия PLM**

`tx.rs:1199`:

```rust
tb::write_selector(gpu, "SS0", ss0_at, tb::SS0_UNLOCK)?;  // 0x88888888
tb::write_selector(gpu, "SS1", ss1_at, tb::SS1_UNLOCK)?;  // 0x8
```

Адреса (`tx.rs:33-35`): `FEAT_PLM 0x823804`, `FEAT_SS0 0x82381c`,
`FEAT_SS1 0x823820` — **совпадают** с `gpu-unlock/kernel/gpu_unlock/registers.h`
(`GU_FEAT_PLM_OFFSET`, `GU_FEAT_SS0_OFFSET`, `GU_FEAT_SS1_OFFSET`,
`GU_SS0_UNLOCK 0x88888888`, `GU_SS1_UNLOCK 0x8`). То есть UEFI-порт и
kernel-модуль пишут одно и то же по одним и тем же адресам.

## 3. Проверки, которые могут отказать

| Проверка | Код | Поведение на нашей карте |
| --- | --- | --- |
| BAR0 all-ones | `claim_guards` | D3cold (iGPU-only boot) → отказ; у нас монитор на дискретной, риск low |
| PLM уже открыт | `claim_guards` | `0xffffffff` → EALREADY, пропуск (повторный запуск безопасен) |
| WPR2 hi ≠ 0 | `claim_guards` | EBUSY до FLR; после своего FLR принимается |
| Исполнение payload | `wait_plm` | ждёт переход PLM в `0xffffffff` (на 2489 ~149 мс) |
| Итог | `verify_execution` | для ga102 проверяет только PLM; WPRCFG/FBPA/WPR — информационно |
| FLR | `flr_phase` | SS0/SS1 должны остаться `0x88888888`/`0x8` (AON survival) |

Ни VBIOS, ни подсистема (`1462:c972`), ни размер VRAM (8 ГБ) не проверяются.
`FB_SIZE_MIB` в `sample.rs` только считывается в лог.

## 4. Особенности GA104 против GA102

- Порт использует **ассеты GA102** для всего диапазона `0x24xx`; на 2489 это
  подтверждено实测 (issue #11): full chain, PLM flip, SS0/SS1 read-back.
- `>4GB staging` (`pci.rs:337`) включён только для `tu10x`; GA10x идёт
  legacy PciIo — booter 61 КБ и fwimage 84 МБ проходят.
- FLR восстанавливает BAR'ы (`flr_phase`: `pci_save_state`/`restore`), иначе
  post-FLR чтения дают `0xffffffff`.

## 5. Нужна ли адаптация кода

**Правок логики не требуется.** Карта в диапазоне, ассеты есть, проверки
проходят. Возможные улучшения (не обязательные):

1. `sample.rs`: в cold-state таблицу можно добавить GA104-строки
   (`FEAT_OVR_DISABLE`, `FUSE_VER`) — это только диагностика, на результат не
   влияет.
2. `verify_execution` для ga102 уже принимает «одну запись»; менять нечего.
3. Сборка своего `BOOTX64.EFI` из исходников возможна (Rust + target
   `x86_64-unknown-uefi`), но релизный v2.1.0 — проверенный бинарь; сборка
   нужна только для собственных правок.

## 6. Что это значит для нашей машины

- Комплект `usbroot-ga102` соответствует коду: имена файлов и семейство
  совпадают, V67 нужного размера.
- Анлок даёт только тензорную ветку; Strata decode упирается в DDR3 — выгоды
  нет. Для ComfyUI/обучения — да.
- Риск: warm-entry/D3cold. Грузиться через «Перезагрузку» из Windows, монитор
  на дискретной карте.
- Откат: полное обесточивание; анлок volatile.

## 7. Сверка с gpu-unlock (kernel)

`Fork\gpu-unlock\kernel\gpu_unlock\recipes.c`: рецепт GA104 (`PMC_BOOT_0 0x174`)
и `registers.h` используют те же смещения. Отличие путей:

| | gpu-unlock | nv-uefi-unlocker |
| --- | --- | --- |
| Когда | после загрузки ОС, драйвер-модуль | UEFI DXE, до драйвера |
| Как | ROP в подписанном booter | тот же V67, но через UEFI-приложение |
| FLR | до привязки драйвера | внутри транзакции, с восстановлением BAR |
| Состояние | volatile | volatile |

Оба пути эквивалентны по регистрам; UEFI-порт проще для Windows без
тестового режима подписи драйверов.
