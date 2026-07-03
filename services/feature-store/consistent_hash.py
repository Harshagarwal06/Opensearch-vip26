
import hashlib

class ConsistentHashRing:
    def __init__(self, nodes):
        self.nodes = nodes

    def get_node(self, key: str):
        h = int(hashlib.md5(key.encode()).hexdigest(), 16)
        return self.nodes[h % len(self.nodes)]
