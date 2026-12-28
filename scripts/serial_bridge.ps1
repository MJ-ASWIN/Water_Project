param([string]$Port='COM4')
$serial=[System.IO.Ports.SerialPort]::new($Port,115200,'None',8,'One')
$serial.NewLine="`n"; $serial.ReadTimeout=150; $serial.WriteTimeout=500
function Reply([string]$type,[string]$message){[Console]::WriteLine((@{type=$type;message=$message}|ConvertTo-Json -Compress))}
try {
  $serial.Open()
  Start-Sleep -Milliseconds 2200
  $null=$serial.ReadExisting()
  Reply 'open' "Opened $Port at 115200"
  while ($null -ne ($line=[Console]::ReadLine())) {
    if ($line -eq 'QUIT') {break}
    if ($line -notin @('LOW','MEDIUM','HIGH','UNKNOWN')) {Reply 'error' 'Invalid bridge command';continue}
    $null=$serial.ReadExisting()
    $serial.WriteLine($line)
    $deadline=(Get-Date).AddMilliseconds(1100)
    $response=''
    while ((Get-Date) -lt $deadline) {
      try {
        $candidate=$serial.ReadLine().Trim()
        if ($candidate -eq "ACK:$line") {$response=$candidate;break}
        if ($candidate -match '^ERR:') {$response=$candidate;break}
      } catch [System.TimeoutException] {}
    }
    if ($response -eq "ACK:$line") {Reply 'ack' $response}
    else {Reply 'error' "No matching ACK:$line ($response)"}
  }
} catch {Reply 'error' $_.Exception.Message}
finally {
  if($serial.IsOpen){try{$serial.WriteLine('UNKNOWN')}catch{};$serial.Close()}
  $serial.Dispose()
}

