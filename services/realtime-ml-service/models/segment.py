class Segment:
    def __init__(self, data):
        self.call_id = data.get('call_id')
        self.text = data.get('segment') or data.get('text')
        self.start = data.get('start')
        self.end = data.get('end')
        self.window_ids = data.get('window_ids', [])
        self.embedding = None
        self.sentiment = None
        self.sentiment_confidence = None
        self.cluster_id = None
        self.cluster_score = None

    def to_dict(self):
        return {
            'call_id': self.call_id,
            'text': self.text,
            'start': self.start,
            'end': self.end,
            'window_ids': self.window_ids,
            'embedding': self.embedding,
            'sentiment': self.sentiment,
            'sentiment_confidence': self.sentiment_confidence,
            'cluster_id': self.cluster_id,
            'cluster_score': self.cluster_score,
        }
