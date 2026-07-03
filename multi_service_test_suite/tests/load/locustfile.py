from locust import HttpUser, task, between

class EnterpriseUser(HttpUser):
    wait_time = between(0.2, 1.0)

    @task(2)
    def gateway_routes(self):
        self.client.get('/gateway/routes')

    @task(3)
    def sync_segmentation(self):
        self.client.post('/segmentation/segment', json={'features': [25, 50000, 3]})

    @task(2)
    def realtime_prediction(self):
        self.client.post('/realtime-ml/predict', json={'entity_id': 'user-123', 'features': [25, 50000, 3]})

    @task(1)
    def llm_generate(self):
        self.client.post('/llm/generate', json={'prompt': 'Summarize risk.', 'context': {'segment_id': 1}})
