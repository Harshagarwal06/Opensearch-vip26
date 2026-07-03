"""Generate real semantic centroids using the embedding model and store in Dragonfly."""
import json
import redis
import numpy as np
from sentence_transformers import SentenceTransformer

model = SentenceTransformer('all-MiniLM-L6-v2')

# Representative sentences for each cluster category
# These are "ideal center" phrases for each topic
# Using multiple sentences per cluster and averaging for a more robust centroid
cluster_phrases = [
    # 0: technical issue
    [
        'My computer crashed and the software is broken it keeps showing error messages and wont start',
        'The internet is not working my router keeps disconnecting and the connection drops every few minutes',
        'My device is frozen the screen is not responding and the system wont turn on',
        'The application keeps crashing with an error and nothing is loading properly',
    ],
    # 1: billing issue
    [
        'I was charged twice on my credit card and I need a refund for the incorrect billing amount',
        'My invoice shows charges that I did not authorize and I want my money back',
        'You overcharged me for my subscription and I need a credit applied to my account',
        'There is a payment error on my bill and I was double billed for the same service',
    ],
    # 2: account
    [
        'I need to reset my password and update my email address on my account profile settings',
        'I am locked out of my account and cannot log in with my username',
        'I want to change my account details and update my personal information',
        'My login credentials are not working and I need to recover my account access',
    ],
    # 3: information request
    [
        'Can you explain how your service works and what is the return policy for products',
        'I have a question about your pricing plans and what features are included',
        'Where can I find information about your warranty coverage and terms',
        'How do I use this feature and what are the steps to get started',
    ],
    # 4: service_request
    [
        'I need to schedule a technician to come repair my equipment and check the ticket status',
        'Can you dispatch someone to fix my installation and follow up on my open service request',
        'I would like to book an appointment for maintenance and check when the technician arrives',
        'Please send a repair person to my location and update the status of my service ticket',
    ],
    # 5: escalation
    [
        'This is unacceptable I want to speak to a manager immediately I am going to escalate this complaint',
        'I demand to talk to your supervisor right now this is the worst service I have ever received',
        'Let me speak to someone higher up this is completely unacceptable and I want to file a formal complaint',
        'I am extremely angry and frustrated get me a manager or I will take legal action',
    ],
]

# Generate embeddings and average per cluster for robust centroids
centroids = []
for phrases in cluster_phrases:
    vecs = model.encode(phrases)
    centroid = np.mean(vecs, axis=0)
    # Normalize
    centroid = centroid / np.linalg.norm(centroid)
    centroids.append(centroid.tolist())
print(f'Generated {len(centroids)} centroids of dim {len(centroids[0])}')

# Write to Dragonfly
r = redis.Redis(host='dragonfly', port=6379)
centroids_json = json.dumps(centroids)

keys = [
    'tenanta:seg:centroids:v1',
    'tenanta:ml:centroids:v1',
    'tenanta:fs:centroids:v1',
]
for key in keys:
    r.set(key, centroids_json, ex=86400)
    print(f'SET {key} OK')

# Store labels
labels = {
    '0': 'technical issue',
    '1': 'billing issue',
    '2': 'account',
    '3': 'information request',
    '4': 'service_request',
    '5': 'escalation',
}
r.hset('tenanta:cluster:labels', mapping=labels)
print('Labels stored.')

# Verify with test sentences
test_sentences = [
    'My internet is not working and my router keeps disconnecting',
    'I want a refund for the double charge on my bill',
    'I forgot my password and cannot log into my account',
    'What are your business hours and how do I find the nearest store',
    'Can you send a repair person to fix my broken equipment',
    'I am extremely frustrated and demand to speak with your supervisor now',
]

centroids_arr = np.array(centroids)
print('\nVerification:')
for test in test_sentences:
    test_vec = model.encode(test)
    sims = np.dot(centroids_arr, test_vec) / (np.linalg.norm(centroids_arr, axis=1) * np.linalg.norm(test_vec))
    best_id = int(np.argmax(sims))
    best_score = float(np.max(sims))
    print(f'  "{test[:60]}..." -> Cluster {best_id} ({labels[str(best_id)]}) score={best_score:.4f}')
