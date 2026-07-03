import redis
import json
import random

centroids = [[random.random() for _ in range(384)] for _ in range(6)]

r = redis.Redis(host='dragonfly', port=6379, decode_responses=True)
r.set('tenanta:fs:centroids:v1', json.dumps({"value": centroids}))
r.set('tenanta:ml:centroids:v1', json.dumps({"value": centroids}))
r.set('tenanta:seg:centroids:v1', json.dumps({"value": centroids}))
print("Successfully seeded Dragonfly with mock centroids.")
