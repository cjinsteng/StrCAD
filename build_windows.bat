@echo off
chcp 65001 >nul
REM ===================================================================
REM  StrCAD suite (launcher + modules) - build Windows installer
REM  Needs: Python 3.11/3.12, Inno Setup 6 (https://jrsoftware.org/isdl.php)
REM  Usage: build_windows.bat 1.0.0   ->  dist\StrCAD_Setup_1.0.0.exe
REM ===================================================================
setlocal
cd /d "%~dp0"
set VER=%1
if "%VER%"=="" set VER=1.0.0

echo [1/4] pip install
python -m pip install --upgrade pip >nul
python -m pip install ezdxf pillow tkinterdnd2 openpyxl numpy opencv-python-headless rapidocr_onnxruntime python-docx olefile pywin32 pypdfium2 pdfminer.six reportlab "anthropic>=2.25" pyinstaller || goto :err

echo [2/4] PyInstaller
python -m PyInstaller launcher.py --noconfirm --clean --windowed --name StrCAD ^
  --icon strcad_cad_analysis\cad_analysis\assets\icon.ico ^
  --paths strcad_cad_analysis --paths report_design ^
  --add-data "strcad_cad_analysis\cad_analysis\assets;cad_analysis\assets" ^
  --add-data "strcad_cad_analysis\mobile;mobile" ^
  --add-data "strcad_cad_analysis\samples;samples" ^
  --add-data "autotable\templates;autotable\templates" ^
  --add-data "information\data;information\data" ^
  --paths autotable --hidden-import auto_table --hidden-import at_core.app --hidden-import at_core.dxf_read --hidden-import at_core.dxf_write --hidden-import at_core.table_io --hidden-import at_core.image_io --hidden-import at_core.design --hidden-import at_core.viewer --hidden-import at_core.drawing --hidden-import at_core.recognize --hidden-import openpyxl ^
  --hidden-import cad_analysis.app --hidden-import cad_analysis.licensing_ui --hidden-import information --hidden-import information.app --hidden-import information.map_tool --hidden-import information.exposure --hidden-import information.odcloud --hidden-import information.composite --hidden-import information.boringlog --hidden-import design_2d --hidden-import design_2d.section.panel --hidden-import design_2d.plan.panel --hidden-import basic_design --hidden-import basic_design.rc.slab_lite --hidden-import basic_design.rc.slab_table_app --hidden-import basic_design.rc.slab_pro_app --hidden-import basic_design.rc.beam_lite --hidden-import basic_design.rc.beam_pro --hidden-import basic_design.rc.column_lite --hidden-import basic_design.steel --hidden-import basic_design.steel.sections --hidden-import basic_design.steel.section_list --hidden-import basic_design.steel.member_calc --hidden-import basic_design.steel.beam_column ^
  --hidden-import cad_analysis.photo_plan --hidden-import cad_analysis.pdf_plan --hidden-import cad_analysis.collab --hidden-import cad_analysis.report_out --hidden-import cad_analysis.survey_dxf --hidden-import cad_analysis.sheets ^
  --hidden-import report_assistant --hidden-import report_core --hidden-import hwp_reader --hidden-import docx_doc --hidden-import hwp_to_word --hidden-import docx_table --hidden-import docx_pages ^
  --hidden-import olefile --hidden-import win32com.client --hidden-import pythoncom ^
  --collect-all tkinterdnd2 --collect-all ezdxf --collect-all docx --collect-all rapidocr_onnxruntime --collect-all onnxruntime --add-data "inspection_report\web;inspection_report\web" --add-data "team_plan\web;team_plan\web" --hidden-import team_plan --add-data "pc_web\web;pc_web\web" --add-data "safety_report\web;safety_report\web" --collect-submodules safety_report --collect-all lxml --collect-submodules pc_web --collect-submodules inspection_report --hidden-import inspection_report.app --collect-all reportlab --collect-all anthropic --collect-all pypdfium2 --collect-all pypdfium2_raw --collect-all pdfminer ^
  --exclude-module matplotlib --exclude-module PyQt5 --exclude-module PySide6 || goto :err

echo [3/4] self test
dist\StrCAD\StrCAD.exe --selftest "%CD%\selftest.txt"
type selftest.txt
findstr /c:"FAIL" /c:"MISSING" selftest.txt >nul && goto :err

echo [4/4] Inno Setup
set ISCC="%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe"
if not exist %ISCC% set ISCC="%ProgramFiles%\Inno Setup 6\ISCC.exe"
if not exist %ISCC% set ISCC="%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe"
if not exist %ISCC% (echo Inno Setup 6 not found. Install from https://jrsoftware.org/isdl.php & goto :err)
echo #define AppVersion "%VER%"> installer\version.iss
pushd installer
%ISCC% strcad_suite.iss || (popd & goto :err)
popd
echo.
echo DONE: dist\StrCAD_Setup_%VER%.exe
exit /b 0

:err
echo.
echo *** FAILED - see messages above ***
exit /b 1
