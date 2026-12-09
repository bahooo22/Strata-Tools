# Тулчейн для сборки Strata на этом ПК: что понадобилось и где грабли

Дата: 2026-10-28. Цель: собрать `strata` и `strata-q36` под sm_86 без установки чего-либо на C:.

## Что уже есть

| Компонент | Где | Статус |
|---|---|---|
| Visual Studio Professional 2026 18.10 | `F:\Program Files\Microsoft Visual Studio\18\Professional` | был установлен, MSVC 14.51.36231 (cl.exe, link.exe) |
| vcvars64.bat | `...\VC\Auxiliary\Build\vcvars64.bat` | есть |
| Windows Kits | `C:\Program Files (x86)\Windows Kits` → junction на `F:\WinKits` | перенесён, оригинал как `.bak-20261028` |
| CUDA 13.3 (redist-архивы) | `F:\CUDA\cuda-13.3` | nvcc 13.3.33, cudart, cublas; **неполные заголовки** |
| CMake 4.4.4 и ninja | `E:\...\Strata\.venv\Scripts` | установлены через pip |
| llama.cpp (pinned `3cf03257`) | `E:\...\Strata\third_party\llama.cpp` | скачан вручную (39.5 МБ zip) |
| Модель Qwen3.6 UD-Q4_K_XL | `G:\Strata\models\qwen36-UD-Q4_K_XL` | качается aria2c |

## Грабли, которые уже стоили времени

1. **`cl.exe` есть, а `rc.exe` и `mt.exe` — нет.** CMake падает на тесте компилятора:
   `RC Pass 1: command "rc ..." failed ... no such file or directory`, `CMAKE_MT-NOTFOUND`.
   Причина: Windows SDK не установлен. VS Installer CLI (`modify --add ...Windows11SDK.26100`)
   завершился с кодом 1 и ничего не поставил («No eligible source products found…»).
   Решение: отдельный `winsdksetup.exe` (10.0.26100.9457) в тихом режиме; он ставит в
   `C:\Program Files (x86)\Windows Kits\10`, то есть через junction на F:.

2. **Redist-архивы CUDA 13 неполные для компиляции.** В `cuda_cudart-...zip` лежит только
   `include/host_config.h` — это обёртка, которая сама делает `#include "crt/host_config.h"`,
   а настоящего `include/crt/host_config.h` нет ни в `cuda_cudart`, ни в `cuda_nvcc`
   (в манифесте `redistrib_13.3.0.json` и `13.4.3.json` компонента с `crt/host_config` нет).
   Симптом: `fatal error C1083: crt/host_config.h: No such file`; после копирования обёртки
   в `crt/` — `fatal error C1014: слишком много включаемых файлов` (рекурсия).
   Решение: полный установщик `cuda_13.3.0_windows.exe` (2.5 ГБ) с `-installpath` на F:.

3. **CMake из venv не видит ninja**, если `Scripts` нет в PATH: `CMAKE_MAKE_PROGRAM is not set`.
   Решение: `set PATH=...\.venv\Scripts;%PATH%` перед вызовом cmake.

4. **`cmake //c` из Git Bash ломает кавычки** для vcvars: надёжнее вынести всё в `.bat` и
   запускать `cmd //c file.bat`.

5. **Как добыли настоящий `crt/host_config.h` (11 644 байта).** Ни один windows-архив CUDA 13
   его не содержит: и `cuda_nvcc`, и `cuda_cudart` кладут только обёртку 3 445 байт, которая
   сама делает `#include "crt/host_config.h"`. В полном установщике `cuda_13.3.0_windows.exe`
   файл лежит в компоненте `cuda_crt`:
   `cuda_crt\crt\include\crt\host_config.h`. Достаётся без установки:
   `7zr.exe l cuda_13.3.0_windows.exe | grep cuda_crt`, затем
   `7zr.exe x cuda_13.3.0_windows.exe "cuda_crt/crt/include/crt/*" -o<куда> -y`
   (прямые слэши обязательны, с обратными 7zr молча извлекает не то).
   После копирования в `include/crt/` nvcc перестал ругаться на CUDA и перешёл к следующей
   ошибке — `corecrt.h`, то есть к Windows SDK.

6. **Из установщика пришлось достать три компонента, а не один.** После `cuda_crt` nvcc упал на
   `%CICC_PATH%\cicc` — в архиве nvcc нет `nvvm`; `cicc.exe` лежит в `libnvvm\nvvm\nvvm\bin\`.
   Затем CMake упал на `CUDA::cudart includes non-existent path F:/CUDA/cuda-13.3/include/cccl` —
   Thrust/CUB приходят из `cccl\cccl\include\cccl\`. Итог: `cuda_crt`, `libnvvm`, `cccl` —
   все извлекаются `7zr x cuda_13.3.0_windows.exe "<путь>/*" -o<куда> -y` с прямыми слэшами.
   После этого конфигурация CMake проходит: `Configuring done`, `Generating done`, компиляция идёт.

7. **Windows SDK: только ISO надёжен.** Веб-установщик `winsdksetup.exe` завершился без
   установки (вероятная причина — системный прокси Psiphon 127.0.0.1:21173, через который
   Microsoft-установщик не смог качать). VS Installer CLI отказал. Рабочий путь: скачать ISO
   (`go.microsoft.com/fwlink/?linkid=2382418`, 1.2 ГБ) через aria2c **напрямую**, смонтировать
   (`Mount-DiskImage`) и запустить `WinSDKSetup.exe /q /features + /ceip off /norestart` с образа.
   Ставится в `C:\Program Files (x86)\Windows Kits\10`, то есть через junction на F:.

## Проверка готовности (после установки)

```bat
call "F:\Program Files\Microsoft Visual Studio\18\Professional\VC\Auxiliary\Build\vcvars64.bat"
set "CUDA_PATH=F:\CUDA\cuda-13.3"
set "PATH=F:\CUDA\cuda-13.3\bin;E:\...\Strata\.venv\Scripts;%PATH%"
nvcc --version && cmake --version
```

Сборка:
```bat
cmake -S . -B build -G Ninja -DCMAKE_BUILD_TYPE=Release -DSTRATA_ENABLE_CUDA=ON ^
  -DCMAKE_CUDA_ARCHITECTURES=86 -DCMAKE_CUDA_COMPILER=F:\CUDA\cuda-13.3\bin\nvcc.exe ^
  -DSTRATA_BUILD_TESTS=OFF
cmake --build build --target strata strata-q36 -j 4
```

## Проверка GPU-совместимости

RTX 3060 Ti — sm_86; CUDA 13 поддерживает sm_80 и новее (Pascal sm_60 и Volta sm_70 выкинуты),
драйвер 617.42 новее требуемого для CUDA 13.x. Подтверждено запуском `nvcc -arch=sm_86`
(ошибка была только на заголовках, не на архитектуре).
