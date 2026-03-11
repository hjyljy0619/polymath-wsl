$j = Get-Content 'C:\Users\hjylj\.lmstudio\.internal\internal-engine-index.json' -Raw | ConvertFrom-Json
foreach ($e in $j.json) {
  $name = $e.manifest.name
  $ver = $e.manifest.version
  $gpu = $e.hardwareSurveyResult.gpuSurveyResult.result.code
  $lib = $e.libPaths.engineLibPath
  Write-Output "$name`t$ver`t$gpu`t$lib"
}
