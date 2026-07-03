$centroids = @()
for ($i=0; $i -lt 6; $i++) { 
    $row = @()
    for ($j=0; $j -lt 384; $j++) { 
        $row += (Get-Random -Minimum 0.0 -Maximum 1.0) 
    }
    $centroids += ,$row 
}
$payload = @{ 
    key = 'tenanta:fs:centroids:v1'; 
    value = @{ value = $centroids } 
} | ConvertTo-Json -Depth 10

Invoke-RestMethod -Uri 'http://localhost:9005/feature' -Method Post -Body $payload -ContentType 'application/json'
