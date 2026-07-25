$files = Get-ChildItem -Recurse 'D:\Kindle Modding stuff\Custom Renderer thing\KindleFB-Stream' -File
foreach ($f in $files) {
    $bytes = [System.IO.File]::ReadAllBytes($f.FullName)
    $text = [System.Text.Encoding]::UTF8.GetString($bytes)
    $text = $text.Replace("`r`n", "`n")
    $text = $text.Replace("`r", "`n")
    $utf8NoBom = New-Object System.Text.UTF8Encoding($false)
    [System.IO.File]::WriteAllText($f.FullName, $text, $utf8NoBom)
    Write-Host "Converted: $($f.Name)"
}
