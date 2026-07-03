$ErrorActionPreference = "Stop"

Write-Host "Restarting intelligence-service to apply volume mount..."
docker-compose up -d intelligence-service

Write-Host "Waiting 10 seconds for service to restart..."
Start-Sleep -Seconds 10

$callId = "test_call_" + ([guid]::NewGuid().ToString().Substring(0,8))

$payload = @"
{
    "call_id": "$callId",
    "agent_id": "Agent_Rob",
    "customer_id": "Unknown",
    "call_date": "2026-07-02",
    "segments": [
        {
            "speaker": "Agent",
            "text": "GOOD MORNING THANK YOU FOR CALLING SUPPORT",
            "start_time": 0.0,
            "end_time": 2.0
        },
        {
            "speaker": "Customer",
            "text": "Hi my system is not working it keeps giving me an error message",
            "start_time": 2.0,
            "end_time": 7.0
        },
        {
            "speaker": "Agent",
            "text": "Alright we will check that for you",
            "start_time": 7.0,
            "end_time": 10.0
        }
    ]
}
"@

Write-Host "Ingesting new test call: $callId"
$response = Invoke-RestMethod -Uri "http://localhost:8010/ingest" -Method Post -Body $payload -ContentType "application/json"
Write-Host "Ingestion response: $($response | ConvertTo-Json)"

Write-Host "Waiting 15 seconds for the pipeline to process..."
Start-Sleep -Seconds 15

Write-Host "Querying OpenSearch for the new call..."
try {
    $osResponse = Invoke-RestMethod -Uri "http://localhost:9200/speech_transcripts_nested/_doc/$callId" -Method Get
    Write-Host "`n--- OpenSearch Document ---"
    $source = $osResponse._source
    Write-Host "Call ID: $($source.call_id)"
    
    if (-not $source.chunks -or $source.chunks.Count -eq 0) {
        Write-Host "WARNING: chunks array is missing or empty!"
    } else {
        Write-Host "SUCCESS: Found $($source.chunks.Count) chunk(s)!"
        foreach ($c in $source.chunks) {
            Write-Host "  Chunk Segment: $($c.segment)"
            $embLen = if ($c.embedding) { $c.embedding.Count } else { 0 }
            Write-Host "  Embedding present: $(if ($embLen -gt 0) { 'True' } else { 'False' }) (Length: $embLen)"
            Write-Host "  Cluster ID: $($c.cluster_id)"
            Write-Host "  Sentiment: $($c.sentiment)"
        }
    }
} catch {
    Write-Host "OpenSearch query failed: $_"
}
