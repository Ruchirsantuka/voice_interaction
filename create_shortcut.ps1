$projectDir = $PSScriptRoot
$pythonExe = (Get-Command python -ErrorAction Stop).Source
$scriptPath = "$projectDir\gui.py"
$launchVbs = "$projectDir\launch.vbs"
$shortcutName = "Voice Interaction"
$startMenuPath = "$env:APPDATA\Microsoft\Windows\Start Menu\Programs"

# Generate launch.vbs with correct paths for this machine
@"
Set oShell = CreateObject("WScript.Shell")
oShell.Run """$pythonExe"" ""$scriptPath""", 0, False
"@ | Set-Content -Path $launchVbs -Encoding ASCII

$shell = New-Object -ComObject WScript.Shell
$shortcut = $shell.CreateShortcut("$startMenuPath\$shortcutName.lnk")
$shortcut.TargetPath = "wscript.exe"
$shortcut.Arguments = "`"$launchVbs`""
$shortcut.WorkingDirectory = $projectDir
$shortcut.WindowStyle = 1
$shortcut.Description = "Voice Interaction App"
$shortcut.Save()

Write-Host "Shortcut created: $startMenuPath\$shortcutName.lnk"
