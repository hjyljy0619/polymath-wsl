$ws = New-Object -ComObject WScript.Shell
$desktop = [System.Environment]::GetFolderPath('Desktop')
$s = $ws.CreateShortcut("$desktop\Polymath Pro.lnk")
$s.TargetPath = "C:\Polymath\launcher\PolymathPro.bat"
$s.IconLocation = "C:\Windows\System32\shell32.dll,43"
$s.Save()
