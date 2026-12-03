param(
    [Parameter(Mandatory=$true)][string]$BaseUrl,
    [switch]$ObserveMotionAndStale
)
$ErrorActionPreference = 'Stop'
if (-not $env:FR5_GATEWAY_TOKEN) { throw 'Set FR5_GATEWAY_TOKEN.' }
$bearer = "Bearer $env:FR5_GATEWAY_TOKEN"
$headers = @{ Authorization = $bearer }
$base = $BaseUrl.TrimEnd('/')
try {
    Invoke-WebRequest -UseBasicParsing -Uri "$base/api/v1/health" -TimeoutSec 5 | Out-Null
    throw 'Unauthenticated REST request succeeded.'
} catch {
    if (-not $_.Exception.Response -or [int]$_.Exception.Response.StatusCode -ne 401) { throw }
}
$health = Invoke-RestMethod -Uri "$base/api/v1/health" -Headers $headers -TimeoutSec 5
$caps = Invoke-RestMethod -Uri "$base/api/v1/capabilities" -Headers $headers -TimeoutSec 5
$state = Invoke-RestMethod -Uri "$base/api/v1/robot/state" -Headers $headers -TimeoutSec 5
if ($health.status -ne 'ok' -or $health.version -ne '0.1' -or
    -not $caps.telemetry -or $caps.planning -or $caps.execution) { throw 'Invalid health or capabilities.' }
if ($state.hardware_mode -ne 'fake' -or $state.schema_version -ne '0.1' -or
    ($state.joint_names -join ',') -ne 'j1,j2,j3,j4,j5,j6' -or
    $state.joint_positions_rad.Count -ne 6 -or $state.stale -or -not $state.connected) {
    throw 'REST did not return fresh GenericSystem telemetry.'
}

$endpoint = [Uri]($base.Replace('http://', 'ws://').Replace('https://', 'wss://') + '/ws/v1/telemetry')
$unauthorized = New-Object System.Net.WebSockets.ClientWebSocket
$denialTimeout = New-Object System.Threading.CancellationTokenSource 5000
try {
    $unauthorized.ConnectAsync($endpoint, $denialTimeout.Token).GetAwaiter().GetResult() | Out-Null
    throw 'Unauthenticated WebSocket connected.'
} catch {
    if ($_.Exception.Message -eq 'Unauthenticated WebSocket connected.' -or $denialTimeout.IsCancellationRequested) { throw }
} finally {
    $unauthorized.Dispose()
    $denialTimeout.Dispose()
}

$socket = New-Object System.Net.WebSockets.ClientWebSocket
$socket.Options.SetRequestHeader('Authorization', $bearer)
$cancel = New-Object System.Threading.CancellationTokenSource 20000
try {
    $socket.ConnectAsync($endpoint, $cancel.Token).GetAwaiter().GetResult() | Out-Null
    $buffer = New-Object byte[] 4096
    $segment = [ArraySegment[byte]]::new($buffer)
    $clock = [Diagnostics.Stopwatch]::StartNew()
    $frames = 0
    $moved = $false
    $previousStale = $null
    $stableStale = $false
    while ($clock.Elapsed.TotalSeconds -lt 15) {
        $message = $socket.ReceiveAsync($segment, $cancel.Token).GetAwaiter().GetResult()
        if (-not $message.EndOfMessage -or $message.MessageType -ne 'Text') {
            throw 'Unexpected WebSocket message.'
        }
        $frame = [Text.Encoding]::UTF8.GetString($buffer, 0, $message.Count) | ConvertFrom-Json
        if ($frame.session_id -ne $state.session_id) { throw 'Session changed during the test.' }
        $frames++
        if ([Math]::Abs($frame.joint_positions_rad[0] - $state.joint_positions_rad[0]) -gt 0.1) { $moved = $true }
        if ($frame.stale -and -not $frame.connected) {
            if ($previousStale -and $frame.sequence -eq $previousStale.sequence -and
                $frame.timestamp -eq $previousStale.timestamp -and $moved) {
                $stableStale = $true
                Write-Output 'Motion reflected in WS; stale frames preserve source timestamp and sequence.'
                break
            }
            $previousStale = $frame
        }
        if (-not $ObserveMotionAndStale -and $clock.Elapsed.TotalSeconds -ge 1.5) { break }
    }
    if ($ObserveMotionAndStale -and (-not $moved -or -not $stableStale)) {
        throw 'Movement or stale transition was not observed.'
    }
    $rate = $frames / $clock.Elapsed.TotalSeconds
    if ($rate -lt 7 -or $rate -gt 13) { throw "Unexpected WebSocket rate: $rate Hz" }
    Write-Output ('Windows REST and WS verified, {0:F1} Hz over {1} frames.' -f $rate,$frames)
} finally {
    $socket.Dispose()
    $cancel.Dispose()
}
