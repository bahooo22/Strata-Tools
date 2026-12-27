@echo off
rem q4_lite-сборка цели strata для G4-меры по записям q4.* (ветка W25, 25.12.2026).
rem Guard геометрии читает компилированную геометрию, а не метаданные носителя:
rem flash_next (2560x640) его не проходит, q4_lite (2048x512) проходит, поэтому
rem для native-пака D:/Strata/packs/qwen4-abiray-iq4 нужен именно этот профиль.
rem
rem ВАЖНО по среде: вызов vcvarsall.bat с подавлением вывода (">nul") в VS 18.11 не
rem выставляет INCLUDE, и cl падает на fatal error C1083: cstddef. Среда подхватывается
rem либо без перенаправления (как ниже), либо через vcvars64.bat.
call "F:\Program Files\Microsoft Visual Studio\18\Professional\VC\Auxiliary\Build\vcvarsall.bat" x64
set PATH=F:\CUDA\cuda-13.3\bin;F:\CUDA\cuda-13.3\bin\x64;%PATH%
set TMP=F:\tmp\nvcc-tmp
set TEMP=F:\tmp\nvcc-tmp
mkdir F:\tmp\nvcc-tmp 2>nul
rem CUDA в PATH и CMAKE_CUDA_COMPILER должны указывать в один и тот же тулкит:
rem иначе nvcc падает на "cicc died with status 0xC0000142".
cmake -S C:\Projects\Strata-3060Ti\tmp\wt-w25-1225\engine -B F:\tmp\build-q4lite2 -G Ninja ^
 -DCMAKE_BUILD_TYPE=Release -DCMAKE_CUDA_ARCHITECTURES=86 ^
 -DCMAKE_CUDA_COMPILER=F:\CUDA\cuda-13.3\bin\nvcc.exe ^
 -DSTRATA_ENABLE_CUDA=ON -DSTRATA_GEOMETRY=q4_lite -DSTRATA_NATIVE_EXPERTS=ON ^
 -DSTRATA_Q4S=ON -DSTRATA_Q6K_EXPERTS=ON -DSTRATA_OWN_CPU_QUANT=ON -DSTRATA_BUILD_TESTS=OFF
if errorlevel 1 ( echo CONFIGURE_FAILED & exit /b 1 )
cmake --build F:\tmp\build-q4lite2 --target strata -j 3
echo BUILD_RC=%ERRORLEVEL%
