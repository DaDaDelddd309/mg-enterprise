$ErrorActionPreference = "Stop"
$shell = New-Object -ComObject WScript.Shell
$shortcuts = @(
    @{Name="MG Enterprise Dashboard.lnk"; Target="python"; Args="-X utf8 -m mgx dashboard"},
    @{Name="MG Enterprise API.lnk"; Target="python"; Args="-X utf8 -m mgx api"},
    @{Name="MG Enterprise Status.lnk"; Target="python"; Args="-X utf8 -m mgx status"}
)
$desktop = $env:USERPROFILE + "\Desktop"
foreach ($s in $shortcuts) {
    $path = $desktop + "\" + $s.Name
    $lnk = $shell.CreateShortcut($path)
    $lnk.TargetPath = $s.Target
    $lnk.Arguments = $s.Args
    $lnk.WorkingDirectory = "D:\MG_MGX"
    $lnk.IconLocation = "python.exe,0"
    $lnk.Description = "MG Enterprise - " + $s.Name
    $lnk.WindowStyle = 1
    $lnk.Save()
    Write-Output ("Created: " + $path)
}
Write-Output ("DONE. " + $shortcuts.Count + " shortcuts.")