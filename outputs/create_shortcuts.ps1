
$shell = New-Object -ComObject WScript.Shell
$shortcuts = @(
    @{
        Name = "MG Enterprise Dashboard.lnk"
        Target = "python"
        Args = "-X utf8 -m mg dashboard"
        Icon = "%SystemRoot%\System32\imageres.dll,1"
    },
    @{
        Name = "MG Enterprise API.lnk"
        Target = "python"
        Args = "-X utf8 -m mg api"
        Icon = "%SystemRoot%\System32\imageres.dll,1"
    },
    @{
        Name = "MG Enterprise Status.lnk"
        Target = "python"
        Args = "-X utf8 -m mg status"
        Icon = "%SystemRoot%\System32\imageres.dll,1"
    }
)

foreach ($s in $shortcuts) {
    $lnk = (New-Object -ComObject WScript.Shell).CreateShortcut(
        (Join-Path $env:USERPROFILE "Desktop\" + $s.Name)
    )
    $lnk.TargetPath = $s.Target
    $lnk.Arguments = $s.Args
    $lnk.WorkingDirectory = "D:\\MG_MGX"
    $lnk.IconLocation = $s.Icon
    $lnk.Description = "MG Enterprise - " + $s.Name
    $lnk.Save()
    Write-Output "Created: " $s.Name
}
