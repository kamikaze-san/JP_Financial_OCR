@echo off
rem Build llama.cpp (or ik_llama.cpp) with CUDA for the RTX 4060 only (sm_89), using the toolchain in this folder. No PATH or system changes: everything is set for this session.
rem usage: build_llama.cmd SOURCE_DIR BUILD_DIR [extra cmake args...]
setlocal
set SRC=%~1
set BLD=%~2
shift
shift
call "C:\Program Files (x86)\Microsoft Visual Studio\2022\BuildTools\VC\Auxiliary\Build\vcvars64.bat" >nul
set CUDA_PATH=C:\Users\NewGr\llm\toolchain\cuda
set CUDAToolkit_ROOT=%CUDA_PATH%
set PATH=%CUDA_PATH%\bin;C:\Users\NewGr\llm\toolchain\venv\Scripts;%PATH%
cmake -S "%SRC%" -B "%BLD%" -G Ninja -DCMAKE_BUILD_TYPE=Release -DGGML_CUDA=ON -DCMAKE_CUDA_ARCHITECTURES=89 -DCMAKE_CUDA_COMPILER="%CUDA_PATH%\bin\nvcc.exe" -DGGML_NATIVE=OFF -DGGML_CPU_ALL_VARIANTS=ON -DGGML_BACKEND_DL=ON -DLLAMA_CURL=OFF -DLLAMA_BUILD_TESTS=OFF -DLLAMA_BUILD_EXAMPLES=ON %1 %2 %3 %4 %5 %6
if errorlevel 1 exit /b 1
cmake --build "%BLD%" --target llama-server llama-bench llama-mtmd-cli llama-perplexity llama-imatrix
exit /b %errorlevel%
