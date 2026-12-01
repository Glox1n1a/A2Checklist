@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    echo Prepare o ambiente conforme o README antes de continuar.
    pause
    exit /b 1
)
".venv\Scripts\python.exe" -X utf8 tools\verify_installer.py
if errorlevel 1 (
    echo O ensaio falhou. Consulte os detalhes e preserve os arquivos de teste.
    pause
    exit /b 1
)
echo Testes isolados de instalacao, atualizacao e recuperacao concluidos.
echo Nenhuma Release ou instalador foi publicado.
pause
