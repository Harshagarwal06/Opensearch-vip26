import requests
import json

with open("payload.json", "r") as f:
    data = json.load(f)

data["key"] = "tenanta:seg:centroids:v1"

print("Sending payload...")
try:
    response = requests.post("http://feature-store:9000/feature", json=data)
    print("Response status:", response.status_code)
    print("Response text:", response.text)
except Exception as e:
    print("Exception:", e)
