@echo off
setlocal enabledelayedexpansion

set REPO=D:\Linux_Work\ACA_Mozart
set OUTFILE=D:\Linux_Work\SCAFFOLD\electrical_examples_thai_findstr.txt
echo Searching with findstr for Thai electrical patterns...
echo. > "%OUTFILE%"
echo ========================================================== >> "%OUTFILE%"
echo ACA_Mozart Thai Electrical Design Patterns - findstr Search >> "%OUTFILE%"
echo ========================================================== >> "%OUTFILE%"
echo Repo: %REPO% >> "%OUTFILE%"
echo. >> "%OUTFILE%"

set MATCH_COUNT=0
set FILE_COUNT=0

REM --- Directories to search (most relevant first) ---
set DIRS="%REPO%\Doc" "%REPO%\Copilot-Mozart" "%REPO%\rag_knowledge" "%REPO%\mcp_core_v2" "%REPO%\MCP-tool+Auto lisp GEN" "%REPO%\tests" "%REPO%\.github"

REM --- Thai patterns for findstr ---
set PATTERN1=à¸­à¸­à¸à¹à¸à¸à¸£à¸°à¸à¸à¹à¸à¸à¹à¸²
REM "ออกแบบระบบไฟฟ้า"

for %%d in (%DIRS%) do (
    if exist %%d (
        echo Searching: %%d
        for /r %%d %%f in (*.md *.txt *.py *.json *.yaml *.yml *.ts *.tsx *.js) do (
            set "matched="
            REM Search: ออกแบบระบบไฟฟ้า
            findstr /I /M /C:"à¸­à¸­à¸à¹à¸à¸à¸£à¸°à¸à¸à¹à¸à¸à¹à¸²" "%%f" >nul 2>&1
            if !errorlevel! equ 0 set matched=1
            
            REM Search: ระบบไฟฟ้าบ้าน
            if not defined matched (
                findstr /I /M /C:"à¸£à¸°à¸à¸à¹à¸à¸à¹à¸²à¸à¹à¸²à¸" "%%f" >nul 2>&1
                if !errorlevel! equ 0 set matched=1
            )
            
            REM Search: ระบบไฟฟ้า
            if not defined matched (
                findstr /I /M /C:"à¸£à¸°à¸à¸à¹à¸à¸à¹à¸²" "%%f" >nul 2>&1
                if !errorlevel! equ 0 set matched=1
            )
            
            REM Search: บ้านพักอาศัย
            if not defined matched (
                findstr /I /M /C:"à¸à¹à¸²à¸à¸à¸±à¸à¸­à¸²à¸¨à¸±à¸¢" "%%f" >nul 2>&1
                if !errorlevel! equ 0 set matched=1
            )
            
            REM Search: ออกแบบไฟ
            if not defined matched (
                findstr /I /M /C:"à¸­à¸­à¸à¹à¸à¸à¹à¸" "%%f" >nul 2>&1
                if !errorlevel! equ 0 set matched=1
            )
            
            REM Search: electrical design
            if not defined matched (
                findstr /I /M /C:"electrical" "%%f" >nul 2>&1
                if !errorlevel! equ 0 (
                    findstr /I /M /C:"design" "%%f" >nul 2>&1
                    if !errorlevel! equ 0 set matched=1
                )
            )
            
            if defined matched (
                set /a FILE_COUNT+=1
                set /a MATCH_COUNT_TEMP=0
                for /f "delims=" %%g in ('findstr /I /N "à¸£à¸°à¸à¸à¹à¸à¸à¹à¸² à¸­à¸­à¸à¹à¸à¸à¹à¸ à¸à¹à¸²à¸à¸à¸±à¸à¸­à¸²à¸¨à¸±à¸¢ electrical" "%%f"') do (
                    set /a MATCH_COUNT_TEMP+=1
                )
                set /a MATCH_COUNT+=!MATCH_COUNT_TEMP!
            )
        )
    )
)

echo. >> "%OUTFILE%"
echo Files with matches: %FILE_COUNT% >> "%OUTFILE%"
echo Total matches: %MATCH_COUNT% >> "%OUTFILE%"
echo. >> "%OUTFILE%"
echo ========================================================== >> "%OUTFILE%"
echo. >> "%OUTFILE%"

REM --- Now print detailed matches ---
for %%d in (%DIRS%) do (
    if exist %%d (
        echo Processing details: %%d
        for /r %%d %%f in (*.md *.txt *.py *.json *.yaml *.yml *.ts *.tsx *.js) do (
            findstr /I /M /C:"à¸£à¸°à¸à¸à¹à¸à¸à¹à¸²" "%%f" >nul 2>&1
            if !errorlevel! equ 0 (
                echo. >> "%OUTFILE%"
                echo ===== FILE: %%f ===== >> "%OUTFILE%"
                findstr /I /N /C:"à¸£à¸°à¸à¸à¹à¸à¸à¹à¸²" "%%f" >> "%OUTFILE%"
            )
        )
    )
)

echo. >> "%OUTFILE%"
echo ========================================================== >> "%OUTFILE%"
echo Search complete. Files: %FILE_COUNT% Matches: %MATCH_COUNT% >> "%OUTFILE%"
echo Results written to %OUTFILE%
type "%OUTFILE%"
