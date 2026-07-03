import time
import sys

print("Importing...", flush=True)
from opensearch_client import OpenSearchSpeechClient, OPENSEARCH_HOST, OPENSEARCH_PORT

def test():
    print(f"Instantiating client to {OPENSEARCH_HOST}:{OPENSEARCH_PORT}...", flush=True)
    t0 = time.time()
    
    # We will subclass it to override connect so we can see what it does
    class TracedClient(OpenSearchSpeechClient):
        def connect(self):
            print("  -> connect() called", flush=True)
            super().connect()
            print("  -> connect() finished", flush=True)
            
        def initialize_indices(self):
            print("  -> initialize_indices() called", flush=True)
            super().initialize_indices()
            print("  -> initialize_indices() finished", flush=True)
            
    client = TracedClient()
    t1 = time.time()
    print(f"Instantiation took {t1-t0:.2f}s.", flush=True)

if __name__ == "__main__":
    test()
