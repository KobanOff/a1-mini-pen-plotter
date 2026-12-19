@echo off
chcp 65001 >nul
setlocal enabledelayedexpansion

echo ============================================================================
echo   A1 Mini Pen Plotter - Автоматическая сборка и проверка для Windows
echo ============================================================================

cd /d "%~dp0"

:: Шаг 1: Создание или активация виртуального окружения
echo.
echo [1/5] Проверка виртуального окружения Python (.venv)...
if not exist ".venv\Scripts\python.exe" (
    echo Создание виртуального окружения...
    python -m venv .venv --system-site-packages
    if errorlevel 1 (
        echo ОШИБКА: Не удалось создать виртуальное окружение.
        exit /b 1
    )
)
call ".venv\Scripts\activate.bat"

:: Шаг 2: Установка зависимостей
echo.
echo [2/5] Установка и проверка зависимостей...
".venv\Scripts\python.exe" -m pip install -r requirements.txt --quiet
if errorlevel 1 (
    echo ОШИБКА: Не удалось установить зависимости из requirements.txt.
    exit /b 1
)

:: Генерация иконок и стандартных профилей
".venv\Scripts\python.exe" scripts\generate_assets.py
if errorlevel 1 (
    echo ОШИБКА: Сбой генерации ресурсов.
    exit /b 1
)

:: Шаг 3: Запуск автоматических тестов
echo.
echo [3/5] Запуск автоматических тестов pytest...
".venv\Scripts\python.exe" -m pytest -v
if errorlevel 1 (
    echo ОШИБКА: Автоматические тесты не пройдены! Сборка прервана.
    exit /b 1
)

:: Шаг 4: Сборка автономного исполняемого файла Windows через PyInstaller
echo.
echo [4/5] Сборка автономного exe-файла Windows через PyInstaller...
".venv\Scripts\python.exe" -m PyInstaller --noconfirm --clean A1_Mini_Pen_Plotter.spec
if errorlevel 1 (
    echo ОШИБКА: Сборка PyInstaller завершилась с ошибкой.
    exit /b 1
)

:: Копирование портативной папки profiles\ в dist\A1 Mini Pen Plotter\ (ресурсы и примеры вшиты в _internal\)
if not exist "dist\A1 Mini Pen Plotter\profiles" mkdir "dist\A1 Mini Pen Plotter\profiles"
xcopy /Y /E /Q "profiles\*" "dist\A1 Mini Pen Plotter\profiles\" >nul

:: Шаг 5: Проверка структуры сборки и тестового запуска .exe
echo.
echo [5/5] Проверка выходных файлов дистрибутива...
if not exist "dist\A1 Mini Pen Plotter\A1 Mini Pen Plotter.exe" (
    echo ОШИБКА: Исполняемый файл "dist\A1 Mini Pen Plotter\A1 Mini Pen Plotter.exe" не найден!
    exit /b 1
)
if not exist "dist\A1 Mini Pen Plotter\_internal" (
    echo ОШИБКА: Папка "dist\A1 Mini Pen Plotter\_internal" не найдена!
    exit /b 1
)
if not exist "dist\A1 Mini Pen Plotter\_internal\app\resources\icon.ico" (
    echo ОШИБКА: Встроенные ресурсы внутри "_internal\app\resources" неполные!
    exit /b 1
)

:: Контрольный запуск скомпилированного .exe с созданием проверочного скриншота вне папки dist\
"dist\A1 Mini Pen Plotter\A1 Mini Pen Plotter.exe" --screenshot "build\exe_verified.png"
if not exist "build\exe_verified.png" (
    echo ОШИБКА: Проверочный запуск скомпилированного exe не создал контрольный скриншот!
    exit /b 1
)

echo.
echo ============================================================================
echo   СБОРКА УСПЕШНО ЗАВЕРШЕНА!
echo   Готовый файл: dist\A1 Mini Pen Plotter\A1 Mini Pen Plotter.exe
echo ============================================================================
exit /b 0
