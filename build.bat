@echo off
REM Build lokal di Windows. Butuh: Python 3.10+ dan Inno Setup 6 (jrsoftware.org/isdl.php)
pip install -r requirements.txt || exit /b 1
pyinstaller --noconsole --noconfirm --name AILokal ^
  --add-data "default_config.json;." --add-data "theme.json;." --add-data "assets;assets" ^
  --icon assets\hoshicorn_logo.ico ^
  --collect-all ddgs --collect-all primp ^
  --hidden-import pyttsx3.drivers.sapi5 ^
  gui.py || exit /b 1
"%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe" installer.iss || exit /b 1
echo.
echo Selesai! Installer ada di: output\AILokal-Setup.exe
