import os
import json
import logging
import time
from opensearchpy import OpenSearch, exceptions

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

OPENSEARCH_HOST = os.getenv("OPENSEARCH_HOST", "localhost")
_os_port_env = os.getenv("OPENSEARCH_PORT", "9200")
if isinstance(_os_port_env, str) and _os_port_env.startswith("tcp://"):
    OPENSEARCH_PORT = int(_os_port_env.split(":")[-1])
else:
    OPENSEARCH_PORT = int(_os_port_env)
INDEX_NAME = "speech_transcripts_nested"

class OpenSearchIndexer:
    def __init__(self):
        self.client = None
        self.connect()

    def connect(self):
        retries = int(os.getenv("OPENSEARCH_CONNECT_RETRIES", "10"))
        delay = 4
        for i in range(max(1, retries)):
            try:
                logger.info(f"Connecting to OpenSearch at {OPENSEARCH_HOST}:{OPENSEARCH_PORT} (Attempt {i+1}/{retries})...")
                self.client = OpenSearch(
                    hosts=[{"host": OPENSEARCH_HOST, "port": OPENSEARCH_PORT}],
                    http_compress=True,
                    use_ssl=False,
                    verify_certs=False,
                    ssl_assert_hostname=False,
                    ssl_show_warn=False,
                )
                info = self.client.info()
                logger.info(f"Successfully connected to OpenSearch cluster: {info['cluster_name']}")
                self.initialize_index()
                return
            except Exception as e:
                logger.warning(f"Failed to connect: {e}. Retrying...")
                if i < retries - 1:
                    time.sleep(delay)
        
        if retries <= 1:
            logger.error("Could not connect to OpenSearch. Ingestion will be unavailable.")
            return
        raise RuntimeError("Could not connect to OpenSearch.")

    def initialize_index(self):
        mapping_file = os.path.join(os.path.dirname(__file__), 'mapping.json')
        with open(mapping_file, 'r') as f:
            mapping = json.load(f)

        if not self.client.indices.exists(index=INDEX_NAME):
            try:
                self.client.indices.create(index=INDEX_NAME, body=mapping)
                logger.info(f"Successfully created index '{INDEX_NAME}'")
            except exceptions.RequestError as e:
                logger.error(f"Error creating index: {e}")
                raise
        else:
            logger.info(f"Index '{INDEX_NAME}' already exists.")

    def index_document(self, doc_id: str, transformed_doc: dict, clean_doc: dict = None, allow_overwrite: bool = False):
        if not self.client.indices.exists(index=INDEX_NAME):
            self.initialize_index()

        # Strict Duplicate Check: Ensure ID doesn't exist in any of the primary indices
        indices_to_check = [INDEX_NAME, "speech_transcripts_flat", "speech_transcripts_nested"]
        if not allow_overwrite:
            for idx in indices_to_check:
                if self.client.indices.exists(index=idx) and self.client.exists(index=idx, id=doc_id):
                    raise ValueError(f"Duplicate entry: Call ID '{doc_id}' already exists in index '{idx}'.")

        try:
            # 1. Index transformed document in legacy index
            res = self.client.index(
                index=INDEX_NAME,
                body=transformed_doc,
                id=doc_id,
                refresh=True
            )
            
            # 2. Index clean document in flat and nested indices so it displays in comparative search UI
            if clean_doc:
                try:
                    self.client.index(
                        index="speech_transcripts_flat",
                        body=clean_doc,
                        id=doc_id,
                        refresh=True
                    )
                    self.client.index(
                        index="speech_transcripts_nested",
                        body=clean_doc,
                        id=doc_id,
                        refresh=True
                    )
                    logger.info(f"Successfully indexed clean doc {doc_id} in flat and nested indices.")
                except Exception as ex:
                    logger.error(f"Failed to index clean doc in comparison indices: {ex}")
                    
            return res
        except Exception as e:
            logger.error(f"Failed to index doc {doc_id}: {e}")
            raise
