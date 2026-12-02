# Copy these into your PowerShell session before running the host tools.
# Adjust every value to your own machine, then save as env.local.ps1 (gitignored).

$env:WB_PYTHON = 'C:\path\to\python.exe'
$env:WB_COM    = 'COM9'
$env:WB_HDC    = 'C:\path\to\hdc.exe'
$env:WB_TARGET = '192.168.1.103:36689'
$env:WB_OUT    = 'screen.jpeg'
$env:WB_TMP    = "$env:TEMP\_touch_action.py"

# Examples:
#   powershell -File host/shot.ps1 -Out screen.jpeg
#   python host/verify.py "全部备忘"
#   python host/comboctl.py diag
