$centroids = "["
for ($i = 0; $i -lt 6; $i++) {
    $centroids += "["
    for ($j = 0; $j -lt 384; $j++) {
        $centroids += "0.5"
        if ($j -ne 383) { $centroids += "," }
    }
    $centroids += "]"
    if ($i -ne 5) { $centroids += "," }
}
$centroids += "]"

$payload = "{ `"key`": `"tenanta:fs:centroids:v1`", `"value`": { `"value`": $centroids } }"
Set-Content -Path "payload.json" -Value $payload
