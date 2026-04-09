$WshShell = New-Object -ComObject WScript.Shell
$Shortcut = $WshShell.CreateShortcut("C:\Users\arthu\DesktopJARVIS.lnk")
$Shortcut.TargetPath = "$PSScriptRoot\launch_jarvis.bat"
$Shortcut.WorkingDirectory = $PSScriptRoot
$Shortcut.IconLocation = "$PSScriptRoot\frontend\public\icon-192.png"
$Shortcut.Description = "JARVIS - Assistente de Voz com IA"
$Shortcut.WindowStyle = 7  # Minimized
$Shortcut.Save()
Write-Host "Atalho criado na area de trabalho!" -ForegroundColor Green
