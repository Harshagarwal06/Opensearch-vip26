import urllib.request
import json
import random

centroids = [[random.random() for _ in range(384)] for _ in range(6)]

payload = json.dumps({
    "key": "tenanta:fs:centroids:v1",
    "value": {"value": centroids}
}).encode('utf-8')

req = urllib.request.Request("http://feature-store:9000/feature", data=payload, headers={'Content-Type': 'application/json'})
try:
    with urllib.request.urlopen(req) as response:
        print("Response:", response.read().decode())
except Exception as e:
    print("Error:", e)
