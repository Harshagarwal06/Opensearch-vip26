import requests
import numpy as np
import json

# Define representative phrases for each of the 6 clusters in order:
# 0: Technical Issue, 1: Billing Inquiry, 2: Product Question, 
# 3: Cancellation, 4: Feedback, 5: Escalation
cluster_texts = [
    [
        "My system is not working it keeps giving me an error message",
        "The software keeps crashing and I can't log in",
        "I am getting a weird bug on the screen",
        "Technical support needed my app is broken"
    ],
    [
        "I have a question about my recent invoice",
        "Why was I charged twice this month?",
        "Can you help me understand these billing fees?",
        "I need to update my credit card for payment"
    ],
    [
        "How does this new feature work?",
        "What are the specifications for this product?",
        "Can I integrate this with my other tools?",
        "Is there a manual or guide for this software?"
    ],
    [
        "I want to cancel my subscription",
        "Please close my account permanently",
        "How do I stop the service from renewing?",
        "Cancel my plan I don't need it anymore"
    ],
    [
        "I really love the new design, great job",
        "Your service is a bit slow but otherwise okay",
        "I want to leave some feedback about my experience",
        "The user interface could be improved a lot"
    ],
    [
        "This is unacceptable I want to speak to a manager",
        "I am extremely frustrated and need this escalated",
        "Get me a supervisor on the line right now",
        "I have been waiting for weeks, escalate my ticket"
    ]
]

# URL of the ML service embedding endpoint
EMBED_URL = "http://realtime-ml-service:8005/embed/batch"
FEATURE_STORE_URL = "http://feature-store:9000/feature"

centroids = []

print("Generating embeddings for each cluster...")
for i, texts in enumerate(cluster_texts):
    try:
        response = requests.post(EMBED_URL, json={"texts": texts})
        response.raise_for_status()
        
        # ML service returns either a list of vectors directly or {"embeddings": ...}
        data = response.json()
        if isinstance(data, list):
            embeddings = data
        elif "vectors" in data:
            embeddings = data["vectors"]
        else:
            embeddings = data.get("embeddings", [])
            
        if not embeddings:
            raise Exception("No embeddings returned.")
            
        # Calculate the mean vector for this cluster (the centroid)
        centroid = np.mean(embeddings, axis=0)
        centroids.append(centroid.tolist())
        print(f"Generated centroid for Cluster {i}")
        
    except Exception as e:
        print(f"Failed to process cluster {i}: {e}")
        exit(1)

# Push the real centroids to the Feature Store cache
print("\nPushing centroids to the Feature Store...")
payload = {
    "key": "tenanta:seg:centroids:v1",
    "value": {
        "value": centroids
    }
}

try:
    res = requests.post(FEATURE_STORE_URL, json=payload)
    res.raise_for_status()
    print("Successfully pushed real centroids to Dragonfly cache!")
except Exception as e:
    print(f"Failed to push to feature store: {e}")
