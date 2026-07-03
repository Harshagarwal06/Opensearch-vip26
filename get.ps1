$resp = Invoke-RestMethod -Uri 'http://localhost:9200/speech_transcripts_nested/_search' -Method Get
$resp.hits.hits[0]._source.chunks | ConvertTo-Json -Depth 5
