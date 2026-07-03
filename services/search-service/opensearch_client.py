"""OpenSearch client providing flat and nested speech-transcript search."""
# pylint: disable=too-many-lines,logging-fstring-interpolation,broad-exception-caught,raise-missing-from,line-too-long
import os
import re
import time
import logging
import httpx
# pyrefly: ignore [missing-import]
from opensearchpy import OpenSearch, exceptions
from text_parser import parse_text_query_ast

# Set up logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

OPENSEARCH_HOST = os.getenv("OPENSEARCH_SERVICE_HOST", "opensearch")
OPENSEARCH_PORT = int(os.getenv("OPENSEARCH_SERVICE_PORT", "9200"))
EMBEDDING_SERVICE_URL = os.getenv("EMBEDDING_SERVICE_URL", "http://embedding-service/embed")
EMBEDDING_MODEL_VERSION = os.getenv("EMBEDDING_MODEL_VERSION", "not-set")
EMBEDDING_VECTOR_DIM = int(os.getenv("EMBEDDING_VECTOR_DIM", "384"))
INDEX_SHARDS = int(os.getenv("INDEX_SHARDS", "1"))
INDEX_REPLICAS = int(os.getenv("INDEX_REPLICAS", "0"))
HNSW_EF_CONSTRUCTION = int(os.getenv("HNSW_EF_CONSTRUCTION", "256"))
HNSW_M = int(os.getenv("HNSW_M", "16"))
HNSW_EF_SEARCH = int(os.getenv("HNSW_EF_SEARCH", "100"))  # query-time recall vs latency tradeoff

# Module-level embedding cache — avoids lru_cache on instance method (memory leak via self ref)
_embedding_cache: dict = {}


def _log_startup_config() -> None:
    """Emit a single structured summary of all search-service runtime settings.

    Called once at module load so operators can immediately verify what values
    are active — particularly INDEX_SHARDS / INDEX_REPLICAS which are only
    applied at index *creation* time and are silently ignored on existing indices.
    """
    logger.info(
        "[search-service config] "
        "embedding_model=%s | vector_dim=%d | "
        "index_shards=%d | index_replicas=%d | "
        "hnsw_ef_construction=%d | hnsw_m=%d | hnsw_ef_search=%d",
        EMBEDDING_MODEL_VERSION,
        EMBEDDING_VECTOR_DIM,
        INDEX_SHARDS,
        INDEX_REPLICAS,
        HNSW_EF_CONSTRUCTION,
        HNSW_M,
        HNSW_EF_SEARCH,
    )
    if EMBEDDING_MODEL_VERSION == "not-set":
        logger.warning(
            "EMBEDDING_MODEL_VERSION env var is not set. "
            "Set it to the exact model tag (e.g. sentence-transformers/all-MiniLM-L6-v2) "
            "so dimension mismatches can be traced to a specific model upgrade."
        )
    if INDEX_SHARDS == 1 and INDEX_REPLICAS == 0:
        logger.warning(
            "INDEX_SHARDS=1 INDEX_REPLICAS=0 (development defaults). "
            "For production set INDEX_SHARDS>=3 and INDEX_REPLICAS>=1. "
            "NOTE: these values only apply when the index is first created — "
            "existing indices require a /api/reset to pick up new shard settings."
        )


_log_startup_config()

# We manage two indices side-by-side to showcase flat (legacy Solr) vs nested (speech-accurate OpenSearch)
INDEX_FLAT = "speech_transcripts_flat"
INDEX_NESTED = "speech_transcripts_nested"
INDEX_LEGACY = "speech_transcripts_legacy"

DEFAULT_START_WINDOW_WORDS = 20
DEFAULT_END_WINDOW_WORDS = 20


def _normalize_speaker_token(value: str):
    """Normalise a raw speaker token to 'Agent' or 'Customer', or None."""
    normalized = (value or "").strip().lower()
    if normalized in {"a", "agent"}:
        return "Agent"
    if normalized in {"c", "customer", "other", "caller"}:
        return "Customer"
    return None


def _is_phrase(value: str):
    """Check if a value is a phrase (quoted or multi-word)."""
    stripped = value.strip()
    if stripped.startswith('"') and stripped.endswith('"'):
        return True
    return " " in stripped


def _strip_quotes(value: str) -> str:
    """Remove surrounding quotes from a value if present."""
    stripped = value.strip()
    if stripped.startswith('"') and stripped.endswith('"'):
        return stripped[1:-1]
    return stripped


def _parse_basic_operand(token: str):
    """
    Parses one operand token and returns a normalized descriptor.
    Supported forms:
      term, phrase, +term, -term, A:term, C:term, [START]term, [END]term
      Optional window override: [START:10]term / [END:10]term
    """
    if token is None:
        raise ValueError("Empty token")

    raw = token.strip()
    if not raw:
        raise ValueError("Empty token")

    sign = None
    if raw[0] in {"+", "-"}:
        sign = raw[0]
        raw = raw[1:].strip()
        if not raw:
            raise ValueError("Missing term after +/- operator")

    start_end_match = re.match(r"^\[(START|END)(?::(\d+))?\](.+)$", raw, flags=re.IGNORECASE)
    if start_end_match:
        op_name = start_end_match.group(1).upper()
        win = start_end_match.group(2)
        term_value = (start_end_match.group(3) or "").strip()
        if not term_value:
            raise ValueError(f"Missing term after [{op_name}] operator")
        if _is_phrase(term_value):
            raise ValueError(f"[{op_name}] only supports a single token term")
        return {
            "kind": op_name,
            "value": term_value,
            "window": int(win) if win else (DEFAULT_START_WINDOW_WORDS if op_name == "START" else DEFAULT_END_WINDOW_WORDS),
            "sign": sign,
            "speaker": None,
            "is_phrase": False,
        }

    speaker = None
    speaker_match = re.match(r"^([AC]):(.+)$", raw, flags=re.IGNORECASE)
    if speaker_match:
        speaker = _normalize_speaker_token(speaker_match.group(1))
        raw = (speaker_match.group(2) or "").strip()
        if not raw:
            raise ValueError("Missing term after speaker operator")

    # Metadata field matching (e.g. sentiment:Positive)
    field_match = re.match(r"^(\w+):(.+)$", raw)
    if field_match:
        ui_field = field_match.group(1).lower()
        if ui_field not in ('a', 'c'):
            field_value = (field_match.group(2) or "").strip()
            
            field_mapping = {
                "sentiment": "overall_sentiment",
                "intent": "primary_intent",
                "topic": "primary_topic",
                "frustration": "frustration_level",
                "direction": "direction",
                "compliance": "compliance_flags",
                "agent": "agent_id",
                "customer": "customer_id",
                "call_id": "call_id"
            }
            
            # Map UI aliases to internal field names, or use the field as-is if it's a known metadata field
            target_field = field_mapping.get(ui_field)
            if not target_field:
                # Check for direct matches or snake_case matches (e.g. primary_intent)
                all_metadata_fields = {
                    "agent_id", "customer_id", "call_id", "call_date", "duration_seconds",
                    "direction", "ani", "dnis", "total_agent_talk_time", "total_customer_talk_time",
                    "silence_time", "number_of_holds", "number_of_transfers", "total_hold_time",
                    "overall_sentiment", "primary_intent", "primary_topic", "compliance_flags",
                    "qa_score", "frustration_level"
                }
                if ui_field in all_metadata_fields:
                    target_field = ui_field

            if target_field:
                return {
                    "kind": "FIELD",
                    "field": target_field,
                    "value": _strip_quotes(field_value),
                    "sign": sign,
                    "is_nested_field": False
                }

    is_phrase = _is_phrase(raw)
    # Always strip surrounding quotes from the value before sending to OpenSearch
    clean_value = _strip_quotes(raw)

    return {
        "kind": "TEXT",
        "value": clean_value,
        "window": None,
        "sign": sign,
        "speaker": speaker,
        "is_phrase": is_phrase,
        "is_nested_field": True
    }

def tokenize_logic_expression(expression):
    """Tokenise a filter logic expression into (kind, value) tuples."""
    token_specification = [
        ('PAREN_OPEN',  r'\('),
        ('PAREN_CLOSE', r'\)'),
        ('AND',         r'&|&&|\band\b'),
        ('OR',          r'\||\|\||\bor\b'),
        ('NOT',         r'!|\bnot\b'),
        ('LABEL',       r'[a-zA-Z_][a-zA-Z0-9_]*'),
        ('WS',          r'\s+'),
        ('MISMATCH',    r'.'),
    ]
    tok_regex = '|'.join(f'(?P<{name}>{pattern})' for name, pattern in token_specification)
    tokens = []
    for mo in re.finditer(tok_regex, expression, flags=re.IGNORECASE):
        kind = mo.lastgroup
        value = mo.group()
        if kind == 'WS':
            continue
        if kind == 'MISMATCH':
            raise ValueError(f'Unexpected character {value!r} in logic expression')
        tokens.append((kind, value))
    return tokens

# Parser for logic expressions (NOT > AND > OR precedence)
class ExpressionParser:
    """Recursive-descent parser for filter logic expressions (NOT > AND > OR)."""

    def __init__(self, tokens, filter_map):
        """Initialise with *tokens* list and a *filter_map* label dict."""
        self.tokens = tokens
        self.filter_map = filter_map
        self.pos = 0

    def peek(self):
        """Return the current token without consuming it, or None at end of input."""
        if self.pos < len(self.tokens):
            return self.tokens[self.pos]
        return None

    def match(self, kind):
        """Consume and return the current token if it matches *kind*, else return None."""
        t = self.peek()
        if t and t[0] == kind:
            self.pos += 1
            return t
        return None

    def parse(self):
        """Parse the full token stream and return the AST root node."""
        res = self.parse_or()
        if self.pos < len(self.tokens):
            raise ValueError(f"Unexpected token {self.tokens[self.pos][1]!r} at end of logic expression")
        return res

    def parse_or(self):
        """Parse an OR-level expression."""
        node = self.parse_and()
        while True:
            op = self.match('OR')
            if not op:
                break
            right = self.parse_and()
            node = {'type': 'OR', 'left': node, 'right': right}
        return node

    def parse_and(self):
        """Parse an AND-level expression."""
        node = self.parse_primary()
        while True:
            op = self.match('AND')
            if not op:
                break
            right = self.parse_primary()
            node = {'type': 'AND', 'left': node, 'right': right}
        return node

    def parse_primary(self):
        """Parse a NOT expression, parenthesised sub-expression, or label token."""
        if self.match('NOT'):
            node = self.parse_primary()
            return {'type': 'NOT', 'operand': node}
        if self.match('PAREN_OPEN'):
            node = self.parse_or()
            if not self.match('PAREN_CLOSE'):
                raise ValueError("Unmatched open parenthesis")
            return node
        token = self.match('LABEL')
        if token:
            label = token[1]
            if label not in self.filter_map:
                raise ValueError(f"Filter label {label!r} not defined in active filters list")
            return {'type': 'LABEL', 'value': label}

        t = self.peek()
        val = t[1] if t else "EOF"
        raise ValueError(f"Expected expression, found {val!r}")

# Evaluates the AST to build OpenSearch query clauses recursively
def evaluate_ast(node, filter_map, query_builder_fn):
    """Recursively evaluate an AST node into an OpenSearch query clause."""
    if node['type'] == 'LABEL':
        flt = filter_map[node['value']]
        return query_builder_fn(flt)
    if node['type'] == 'NOT':
        operand_query = evaluate_ast(node['operand'], filter_map, query_builder_fn)
        return {"bool": {"must_not": [operand_query]}}
    if node['type'] == 'AND':
        left_query = evaluate_ast(node['left'], filter_map, query_builder_fn)
        right_query = evaluate_ast(node['right'], filter_map, query_builder_fn)
        return {"bool": {"must": [left_query, right_query]}}
    if node['type'] == 'OR':
        left_query = evaluate_ast(node['left'], filter_map, query_builder_fn)
        right_query = evaluate_ast(node['right'], filter_map, query_builder_fn)
        return {"bool": {"should": [left_query, right_query], "minimum_should_match": 1}}
    return None

# Compiles a single filter constraint to OpenSearch query DSL
def build_single_filter_clause(flt: dict, is_nested_index: bool):
    """Compile a single filter constraint dict to an OpenSearch query clause."""
    field = flt.get("field")
    operator = flt.get("operator")
    value = flt.get("value")

    # Map UI field name to actual OpenSearch field name
    field_mapping = {
        "agent_ids": "agent_id",
        "contact_ids": "call_id",
        "date": "call_date",
        "duration": "duration_seconds",
        "direction": "direction",
        "ani": "ani",
        "dnis": "dnis",
        "total_agent_talk_time": "total_agent_talk_time",
        "total_customer_talk_time": "total_customer_talk_time",
        "silence_time": "silence_time",
        "segment_gap": "segments.gap_before",
        "number_of_holds": "number_of_holds",
        "number_of_transfers": "number_of_transfers",
        "total_hold_time": "total_hold_time",
        "sentiment": "overall_sentiment",
        "intent": "primary_intent",
        "topic": "primary_topic",
        "frustration": "frustration_level",
        "qa_score": "qa_score",
        "compliance": "compliance_flags"
    }

    os_field = field_mapping.get(field, field)

    # Determine if it's a numeric field
    numeric_fields = {
        "duration_seconds", "total_agent_talk_time", "total_customer_talk_time",
        "silence_time", "segments.gap_before", "number_of_holds", "number_of_transfers",
        "total_hold_time", "qa_score"
    }

    # Cast value appropriately
    if os_field in numeric_fields:
        try:
            val_cast = float(value) if "." in value or os_field == "segments.gap_before" else int(value)
        except ValueError:
            val_cast = value
    else:
        val_cast = value

    # Construct term or range query
    clause = None
    if operator == "=" or operator == "==" or operator == "IN":
        if isinstance(val_cast, str) and "," in val_cast:
            vals = [v.strip() for v in val_cast.split(",") if v.strip()]
            clause = {"terms": {os_field: vals}}
        elif isinstance(val_cast, list):
            clause = {"terms": {os_field: val_cast}}
        else:
            if isinstance(val_cast, str) and os_field not in numeric_fields:
                clause = {"term": {os_field: {"value": val_cast, "case_insensitive": True}}}
            else:
                clause = {"term": {os_field: val_cast}}
    elif operator == "!=" or operator == "NOT IN":
        if isinstance(val_cast, str) and "," in val_cast:
            vals = [v.strip() for v in val_cast.split(",") if v.strip()]
            clause = {"bool": {"must_not": [{"terms": {os_field: vals}}]}}
        elif isinstance(val_cast, list):
            clause = {"bool": {"must_not": [{"terms": {os_field: val_cast}}]}}
        else:
            if isinstance(val_cast, str) and os_field not in numeric_fields:
                clause = {"bool": {"must_not": [{"term": {os_field: {"value": val_cast, "case_insensitive": True}}}]}}
            else:
                clause = {"bool": {"must_not": [{"term": {os_field: val_cast}}]}}
    elif operator == ">=":
        clause = {"range": {os_field: {"gte": val_cast}}}
    elif operator == "<=":
        clause = {"range": {os_field: {"lte": val_cast}}}
    elif operator == ">":
        clause = {"range": {os_field: {"gt": val_cast}}}
    elif operator == "<":
        clause = {"range": {os_field: {"lt": val_cast}}}
    elif operator == "CONTAINS":
        clause = {"match_phrase": {os_field: str(val_cast)}}
    elif operator == "NOT CONTAINS":
        clause = {"bool": {"must_not": [{"match_phrase": {os_field: str(val_cast)}}]}}
    else:
        if isinstance(val_cast, str) and "," in val_cast:
            vals = [v.strip() for v in val_cast.split(",") if v.strip()]
            clause = {"terms": {os_field: vals}}
        elif isinstance(val_cast, list):
            clause = {"terms": {os_field: val_cast}}
        else:
            clause = {"term": {os_field: val_cast}}

    # Handle nested fields for INDEX_NESTED
    if is_nested_index and os_field.startswith("segments."):
        clause = {
            "nested": {
                "path": "segments",
                "query": clause
            }
        }

    return clause

class OpenSearchSpeechClient:
    """Client wrapping OpenSearch for flat and nested speech-transcript operations."""

    def __init__(self):
        self.client = None
        self._has_chunks: bool = False
        self.connect()

    def connect(self):
        """Connects to OpenSearch with robust retry logic for container orchestration."""
        retries = 10
        delay = 4
        for i in range(retries):
            try:
                logger.info("Connecting to OpenSearch at %s:%s (Attempt %d/%d)...", OPENSEARCH_HOST, OPENSEARCH_PORT, i+1, retries)
                self.client = OpenSearch(
                    hosts=[{"host": OPENSEARCH_HOST, "port": OPENSEARCH_PORT}],
                    http_compress=True,
                    use_ssl=False,
                    verify_certs=False,
                    ssl_assert_hostname=False,
                    ssl_show_warn=False,
                )
                # Test connection
                info = self.client.info()
                logger.info("Successfully connected to OpenSearch cluster: %s (v%s)", info['cluster_name'], info['version']['number'])
                self.initialize_indices()
                return
            except Exception as e:  # pylint: disable=broad-exception-caught
                logger.warning("Failed to connect to OpenSearch: %s. Retrying in %d seconds...", e, delay)
                time.sleep(delay)
        raise RuntimeError("Could not connect to OpenSearch after multiple retries. Please ensure the OpenSearch container is healthy.")

    def initialize_indices(self):
        """Creates both flat and nested indices with correct mappings to show search parity."""
        # 1. FLAT INDEX MAPPING (Simulating legacy Solr behavior)
        mapping_flat = {
            "settings": {
                "index.knn": True,
                "number_of_shards": INDEX_SHARDS,
                "number_of_replicas": INDEX_REPLICAS,
                "analysis": {
                    "analyzer": {
                        "lowercase_analyzer": {
                            "type": "custom",
                            "tokenizer": "standard",
                            "filter": ["lowercase"]
                        }
                    }
                }
            },
            "mappings": {
                "properties": {
                    "call_id": {"type": "keyword"},
                    "agent_id": {"type": "keyword"},
                    "customer_id": {"type": "keyword"},
                    "call_date": {"type": "date"},
                    "duration_seconds": {"type": "integer"},
                    "direction": {"type": "keyword"},
                    "ani": {"type": "keyword"},
                    "dnis": {"type": "keyword"},
                    "total_agent_talk_time": {"type": "integer"},
                    "total_customer_talk_time": {"type": "integer"},
                    "silence_time": {"type": "integer"},
                    "number_of_holds": {"type": "integer"},
                    "number_of_transfers": {"type": "integer"},
                    "total_hold_time": {"type": "integer"},
                    "overall_sentiment": {"type": "keyword"},
                    "primary_intent": {"type": "keyword"},
                    "primary_topic": {"type": "keyword"},
                    "compliance_flags": {"type": "keyword"},
                    "qa_score": {"type": "float"},
                    "frustration_level": {"type": "keyword"},
                    "segments": {
                        "type": "nested",  # CRITICAL: Solves the speech search false positive issue
                        "properties": {
                            "speaker": {"type": "keyword"},
                            "start_time": {"type": "float"},
                            "end_time": {"type": "float"},
                            "text": {"type": "text", "analyzer": "lowercase_analyzer", "fielddata": True},
                            "text_reversed_order": {"type": "text", "analyzer": "lowercase_analyzer"}
                        }
                    },
                }
            }
        }

        # 2. NESTED INDEX MAPPING (Providing capability parity and accuracy)
        mapping_nested = {
            "settings": {
                "index.knn": True,
                "index.knn.algo_param.ef_search": HNSW_EF_SEARCH,
                "number_of_shards": INDEX_SHARDS,
                "number_of_replicas": INDEX_REPLICAS,
                "analysis": {
                    "analyzer": {
                        "lowercase_analyzer": {
                            "type": "custom",
                            "tokenizer": "standard",
                            "filter": ["lowercase"]
                        }
                    }
                }
            },
            "mappings": {
                "properties": {
                    "call_id": {"type": "keyword"},
                    "agent_id": {"type": "keyword"},
                    "customer_id": {"type": "keyword"},
                    "call_date": {"type": "date"},
                    "duration_seconds": {"type": "integer"},
                    "direction": {"type": "keyword"},
                    "ani": {"type": "keyword"},
                    "dnis": {"type": "keyword"},
                    "total_agent_talk_time": {"type": "integer"},
                    "total_customer_talk_time": {"type": "integer"},
                    "silence_time": {"type": "integer"},
                    "number_of_holds": {"type": "integer"},
                    "number_of_transfers": {"type": "integer"},
                    "total_hold_time": {"type": "integer"},
                    "overall_sentiment": {"type": "keyword"},
                    "primary_intent": {"type": "keyword"},
                    "primary_topic": {"type": "keyword"},
                    "compliance_flags": {"type": "keyword"},
                    "qa_score": {"type": "float"},
                    "frustration_level": {"type": "keyword"},
                    "segments": {
                        "type": "nested",  # CRITICAL: Solves the speech search false positive issue
                        "properties": {
                            "speaker": {"type": "keyword"},
                            "start_time": {"type": "float"},
                            "end_time": {"type": "float"},
                            "text": {"type": "text", "analyzer": "lowercase_analyzer", "fielddata": True},
                            "text_reversed_order": {"type": "text", "analyzer": "lowercase_analyzer"}
                        }
                    },
                    "chunks": {
                        "type": "nested",
                        "properties": {
                            "speaker": { "type": "keyword" },
                            "start_time": { "type": "float" },
                            "end_time": { "type": "float" },
                            "text": { "type": "text", "analyzer": "standard" },
                            "embedding": {
                                "type": "knn_vector",
                                "dimension": EMBEDDING_VECTOR_DIM,
                                "method": {
                                    "name": "hnsw",
                                    "engine": "faiss",
                                    "space_type": "l2",
                                    "parameters": {
                                        "ef_construction": HNSW_EF_CONSTRUCTION,
                                        "m": HNSW_M,
                                    },
                                }
                            }
                        }
                    }
                }
            }
        }

        # Create Flat
        if not self.client.indices.exists(index=INDEX_FLAT):
            try:
                self.client.indices.create(index=INDEX_FLAT, body=mapping_flat)
                logger.info(
                    "Successfully created flat index '%s' (shards=%d, replicas=%d).",
                    INDEX_FLAT, INDEX_SHARDS, INDEX_REPLICAS,
                )
            except exceptions.RequestError as e:
                logger.error(f"Error creating flat index: {e}")
                raise
        else:
            logger.info(
                "Flat index '%s' already exists — shard/replica settings from INDEX_SHARDS/INDEX_REPLICAS are NOT applied to existing indices.",
                INDEX_FLAT,
            )

        # Create Nested
        if not self.client.indices.exists(index=INDEX_NESTED):
            try:
                self.client.indices.create(index=INDEX_NESTED, body=mapping_nested)
                logger.info(
                    "Successfully created nested index '%s' (shards=%d, replicas=%d, vector_dim=%d).",
                    INDEX_NESTED, INDEX_SHARDS, INDEX_REPLICAS, EMBEDDING_VECTOR_DIM,
                )
            except exceptions.RequestError as e:
                logger.error(f"Error creating nested index: {e}")
                raise
        else:
            logger.info(
                "Nested index '%s' already exists — shard/replica settings from INDEX_SHARDS/INDEX_REPLICAS are NOT applied to existing indices.",
                INDEX_NESTED,
            )

    import functools

    def _get_query_embedding(self, text_query: str):
        if not text_query:
            return None
        if text_query in _embedding_cache:
            return _embedding_cache[text_query]
        try:
            resp = httpx.post(EMBEDDING_SERVICE_URL, json={"text": text_query, "tenant": "default"}, timeout=5.0)
            resp.raise_for_status()
            vector = resp.json().get("vector")
            if vector is not None and len(vector) != EMBEDDING_VECTOR_DIM:
                logger.error(
                    f"Embedding dimension mismatch: expected {EMBEDDING_VECTOR_DIM}, "
                    f"got {len(vector)} (model version: {EMBEDDING_MODEL_VERSION}). "
                    "Skipping semantic arm to prevent index corruption."
                )
                return None
            if vector is not None:
                # Bounded LRU: evict oldest entry when cache exceeds 1000 items
                if len(_embedding_cache) >= 1000:
                    _embedding_cache.pop(next(iter(_embedding_cache)))
                _embedding_cache[text_query] = vector
            return vector
        except Exception as e:
            logger.warning(f"Failed to get query embedding: {e}")
            return None

    def check_health(self):
        """Checks the connection and health of OpenSearch cluster."""
        try:
            cluster_health = self.client.cluster.health()
            doc_count = 0
            if self.client.indices.exists(index=INDEX_NESTED):
                stats = self.client.indices.stats(index=INDEX_NESTED)
                doc_count = stats["_all"]["primaries"]["docs"]["count"]
            return {
                "status": "healthy",
                "cluster_name": cluster_health["cluster_name"],
                "cluster_status": cluster_health["status"],
                "number_of_nodes": cluster_health["number_of_nodes"],
                "active_primary_shards": cluster_health["active_primary_shards"],
                "document_count": doc_count
            }
        except Exception as e:
            return {
                "status": "unhealthy",
                "error": str(e)
            }

    def ingest_call(self, call_document: dict):
        """Ingests a speech transcript call document into BOTH indices."""
        call_id = call_document.get("call_id")
        if not call_id:
            raise ValueError("Call ID is missing in document")

        # Pre-compute reversed token order for [END] span_first queries
        for seg in call_document.get("segments", []):
            text = seg.get("text") or ""
            seg["text_reversed_order"] = " ".join(reversed(text.lower().split()))

        # Check if call_id already exists in nested index
        if self.client.exists(index=INDEX_NESTED, id=call_id):
            raise ValueError(f"Duplicate entry: Call ID '{call_id}' already exists in index.")

        try:
            # Ingest into flat
            res_flat = self.client.index(
                index=INDEX_FLAT,
                body=call_document,
                id=call_id,
            )
            # Ingest into nested
            res_nested = self.client.index(
                index=INDEX_NESTED,
                body=call_document,
                id=call_id,
            )
            return {"flat": res_flat, "nested": res_nested}
        except Exception as e:  # pylint: disable=broad-exception-caught
            logger.error("Failed to ingest call %s: %s", call_id, e)
            raise

    def _build_root_filters(self, req: dict):
        """Build root-level must clauses from the request dict."""
        must = []
        if req.get("agent_ids"):
            must.append({"terms": {"agent_id": req["agent_ids"]}})
        if req.get("contact_ids"):
            must.append({"terms": {"call_id": req["contact_ids"]}})
        if req.get("direction"):
            must.append({"term": {"direction": req["direction"]}})
        if req.get("ani"):
            must.append({"term": {"ani": req["ani"]}})
        if req.get("dnis"):
            must.append({"term": {"dnis": req["dnis"]}})

        def add_range(field, min_val, max_val):
            if min_val is not None or max_val is not None:
                r = {}
                if min_val is not None:
                    r["gte"] = min_val
                if max_val is not None:
                    r["lte"] = max_val
                must.append({"range": {field: r}})

        add_range("call_date", req.get("date_from"), req.get("date_to"))
        add_range("duration_seconds", req.get("duration_min"), req.get("duration_max"))
        add_range("total_agent_talk_time", req.get("total_agent_talk_time_min"), req.get("total_agent_talk_time_max"))
        add_range("total_customer_talk_time", req.get("total_customer_talk_time_min"), req.get("total_customer_talk_time_max"))
        add_range("silence_time", req.get("silence_time_min"), req.get("silence_time_max"))
        add_range("number_of_holds", req.get("holds_min"), req.get("holds_max"))
        add_range("number_of_transfers", req.get("transfers_min"), req.get("transfers_max"))
        add_range("total_hold_time", req.get("hold_time_min"), req.get("hold_time_max"))

        # Root level enrichment filters
        if req.get("overall_sentiment"):
            must.append({"term": {"overall_sentiment": req["overall_sentiment"]}})
        if req.get("primary_intent"):
            must.append({"term": {"primary_intent": req["primary_intent"]}})
        if req.get("primary_topic"):
            must.append({"term": {"primary_topic": req["primary_topic"]}})
        if req.get("frustration_level"):
            must.append({"term": {"frustration_level": req["frustration_level"]}})
        if req.get("qa_score_min") is not None or req.get("qa_score_max") is not None:
            add_range("qa_score", req.get("qa_score_min"), req.get("qa_score_max"))
        if req.get("compliance_flags"):
            must.append({"terms": {"compliance_flags": req["compliance_flags"]}})

        return must

    def _text_term_clause(self, field_text: str, value: str, boost: float = None):
        """Return a match query clause for a term with optional boost."""
        if value == "*":
            return {"match_all": {}}
        body = {"query": value}
        if boost is not None:
            body["boost"] = boost
        return {"match": {field_text: body}}

    def _text_phrase_clause(self, field_text: str, phrase: str):
        """Return a match_phrase query clause."""
        if phrase == "*":
            return {"match_all": {}}
        return {"match_phrase": {field_text: phrase}}

    def _near_clause(self, field_text: str, left: str, right: str, slop: int = 3):
        """Return a span_near query requiring *left* and *right* within *slop* tokens."""
        return {
            "span_near": {
                "clauses": [
                    {"span_term": {field_text: left.lower()}},
                    {"span_term": {field_text: right.lower()}},
                ],
                "slop": slop,
                "in_order": False,
            }
        }

    def _start_clause(self, field_text: str, term: str, window: int):
        """Return a span_first query matching *term* within the first *window* tokens."""
        # span_first is accurate for single-value fields.
        # For nested segments, each nested doc has one text field value → span_first works.
        # For the flat index (called directly from standard_search), segments.text is a
        # multi-value array, so span_first spans across ALL segment texts concatenated by
        # the index.  We still use span_first here; it approximates "near the start" of
        # the first segment.  Acceptable POC-level accuracy.
        return {
            "span_first": {
                "match": {"span_term": {field_text: term.lower()}},
                "end": max(1, int(window)),
            }
        }

    def _end_clause(self, field_text: str, term: str, window: int):
        """Match *term* within the last *window* tokens of a segment.

        At ingest time each segment stores 'text_reversed_order' — its tokens in
        reversed order.  span_first on that sub-field with end=*window* is
        equivalent to span_last on the original text, giving accurate [END]
        semantics.  A plain match fallback covers legacy documents that were
        ingested before this field existed.
        """
        parent = ".".join(field_text.split(".")[:-1])           # e.g. "segments"
        reversed_field = f"{parent}.text_reversed_order"        # "segments.text_reversed_order"
        return {
            "bool": {
                "should": [
                    {
                        "span_first": {
                            "match": {"span_term": {reversed_field: term.lower()}},
                            "end": max(1, int(window)),
                            "boost": 4.0,
                        }
                    },
                    {"match": {field_text: {"query": term, "boost": 1.0}}},
                ],
                "minimum_should_match": 1,
            }
        }

    def _speaker_text_clause(self, field_speaker: str, field_text: str, speaker: str, value: str, is_phrase: bool):
        """Return a bool query combining a speaker term and text match clause."""
        txt_clause = self._text_phrase_clause(field_text, value) if is_phrase else self._text_term_clause(field_text, value)
        # Normalize speaker (e.g. A -> Agent, C -> Customer)
        norm_speaker = _normalize_speaker_token(speaker) or speaker
        return {
            "bool": {
                "must": [
                    {"term": {field_speaker: norm_speaker}},
                    txt_clause,
                ]
            }
        }

    def _compile_operand(self, op: dict, field_text: str, field_speaker: str) -> dict:
        kind = op["kind"]
        value = op["value"]

        if kind == "START":
            return self._start_clause(field_text, value, op["window"])
        if kind == "END":
            return self._end_clause(field_text, value, op["window"])
        
        if kind == "FIELD":
            # Context-aware field filtering (sentiment:, topic:, etc.)
            # Use case_insensitive: true to handle user typing (e.g. sentiment:positive)
            field_name = op["field"]
            return {"term": {field_name: {"value": value, "case_insensitive": True}}}

        if op.get("speaker"):
            # Speaker-prefixed text search (A:term, C:term)
            return self._speaker_text_clause(
                field_speaker=field_speaker,
                field_text=field_text,
                speaker=op["speaker"],
                value=value,
                is_phrase=op.get("is_phrase", False),
            )

        if op.get("is_phrase"):
            return self._text_phrase_clause(field_text, value)
        
        # Standard term search
        return self._text_term_clause(field_text, value, boost=2.0 if op.get("sign") == "+" else None)

    def _compile_text_ast(self, node: dict, field_text: str, field_speaker: str, is_nested: bool = False, segment_filter: list = None) -> dict:
        ctype = node["type"]

        if ctype == "AND":
            left_clause = self._compile_text_ast(node["left"], field_text, field_speaker, is_nested, segment_filter)
            right_clause = self._compile_text_ast(node["right"], field_text, field_speaker, is_nested, segment_filter)
            return {"bool": {"must": [left_clause, right_clause]}}

        if ctype == "OR":
            left_clause = self._compile_text_ast(node["left"], field_text, field_speaker, is_nested, segment_filter)
            right_clause = self._compile_text_ast(node["right"], field_text, field_speaker, is_nested, segment_filter)
            return {"bool": {"should": [left_clause, right_clause], "minimum_should_match": 1}}

        if ctype == "NOT":
            operand_clause = self._compile_text_ast(node["operand"], field_text, field_speaker, is_nested, segment_filter)
            return {"bool": {"must": [{"match_all": {}}], "must_not": [operand_clause]}}

        if ctype == "NEAR":
            left_op = _parse_basic_operand(node["left"]["value"])
            right_op = _parse_basic_operand(node["right"]["value"])
            if left_op["kind"] != "TEXT" or right_op["kind"] != "TEXT":
                raise ValueError("NEAR only supports text operands")
            if left_op["is_phrase"] or right_op["is_phrase"]:
                raise ValueError("NEAR only supports single-token terms")
            if left_op["sign"] or right_op["sign"]:
                raise ValueError("NEAR does not support +/- modifiers")
            if left_op["speaker"] or right_op["speaker"]:
                raise ValueError("NEAR does not support A:/C: speaker prefixes")
            compiled = self._near_clause(field_text, left_op["value"], right_op["value"], 3)
            if is_nested:
                return self._wrap_nested_segment_clause(compiled, segment_filter, add_inner_hits=True)
            return compiled

        if ctype == "NOTIN":
            left_op = _parse_basic_operand(node["left"]["value"])
            right_op = _parse_basic_operand(node["right"]["value"])
            if left_op["kind"] != "TEXT" or right_op["kind"] != "TEXT":
                raise ValueError("NOTIN only supports text operands")
            if left_op["is_phrase"]:
                raise ValueError("NOTIN left operand must be a single term")
            if not right_op["is_phrase"]:
                raise ValueError("NOTIN right operand must be a phrase")
            if left_op["sign"] or right_op["sign"] or left_op["speaker"] or right_op["speaker"]:
                raise ValueError("NOTIN does not support +/- or speaker prefixes")
            compiled = {
                "bool": {
                    "must": [self._text_term_clause(field_text, left_op["value"])],
                    "must_not": [self._text_phrase_clause(field_text, right_op["value"])]
                }
            }
            if is_nested:
                return self._wrap_nested_segment_clause(compiled, segment_filter, add_inner_hits=True)
            return compiled

        if ctype == "OPERAND":
            op = _parse_basic_operand(node["value"])
            compiled = self._compile_operand(op, field_text, field_speaker)
            
            # Decide whether to wrap in 'nested' based on whether the operand targets segments
            should_wrap = is_nested and op.get("is_nested_field", True)
            
            if op.get("sign") == "-":
                if should_wrap:
                    wrapped = self._wrap_nested_segment_clause(compiled, segment_filter, add_inner_hits=False)
                    match_all_nested = self._wrap_nested_segment_clause({"match_all": {}}, segment_filter, add_inner_hits=False)
                    return {"bool": {"must": [match_all_nested], "must_not": [wrapped]}}
                return {"bool": {"must": [{"match_all": {}}], "must_not": [compiled]}}
            
            if should_wrap:
                return self._wrap_nested_segment_clause(compiled, segment_filter, add_inner_hits=True)
            return compiled

    def _extract_all_text_clauses(self, node: dict, field_text: str, field_speaker: str) -> list:
        clauses = []
        ctype = node["type"]
        if ctype in ["AND", "OR"]:
            clauses.extend(self._extract_all_text_clauses(node["left"], field_text, field_speaker))
            clauses.extend(self._extract_all_text_clauses(node["right"], field_text, field_speaker))
        elif ctype == "NEAR":
            left_op = _parse_basic_operand(node["left"]["value"])
            right_op = _parse_basic_operand(node["right"]["value"])
            clauses.append(self._compile_operand(left_op, field_text, field_speaker))
            clauses.append(self._compile_operand(right_op, field_text, field_speaker))
        elif ctype == "NOT":
            # NOT queries exclude documents — no terms to highlight
            pass
        elif ctype == "NOTIN":
            # NOTIN: "good NOTIN 'good afternoon'" means highlight "good" only when
            # it is NOT part of "good afternoon". OpenSearch highlighting cannot do this
            # context-aware distinction, so we skip NOTIN from highlighting entirely
            # to avoid incorrectly highlighting "good" inside "good afternoon".
            pass
        elif ctype == "OPERAND":
            op = _parse_basic_operand(node["value"])
            # Only highlight fields that actually exist within segments (transcript text)
            if op.get("sign") != "-" and op.get("is_nested_field", True):
                clauses.append(self._compile_operand(op, field_text, field_speaker))
        return clauses

    def _build_segment_query_from_text(self, text_query: str, req_speaker: str, field_text: str, field_speaker: str, is_nested: bool = False):
        if text_query:
            cleaned = text_query
            cleaned = re.sub(r'\b(AND|OR|NOT|NEAR|NOTIN)\s*$', '', cleaned, flags=re.IGNORECASE).strip()
            cleaned = re.sub(r'[-+!]\s*$', '', cleaned).strip()

            open_p = cleaned.count('(')
            close_p = cleaned.count(')')
            if open_p > close_p:
                cleaned += ')' * (open_p - close_p)
            elif close_p > open_p:
                cleaned = '(' * (close_p - open_p) + cleaned
            
            if cleaned == "*":
                text_query = ""
            else:
                text_query = cleaned

        segment_must = []
        segment_filter = []

        normalized_req_speaker = _normalize_speaker_token(req_speaker) or req_speaker
        if normalized_req_speaker:
            segment_filter.append({"term": {field_speaker: normalized_req_speaker}})

        # Detect whether the query contains any operators
        has_operators = False
        if text_query:
            # Match explicit operators. Use (?<!\w) for +/- to avoid matching hyphens inside words.
            # Updated to include \w+: for context-aware fields (sentiment:, topic:, etc.)
            op_pattern = r'(&&|&|\bAND\b|\|\||\||\bOR\b|\bNEAR\b|\bNOTIN\b|\bNOT\b|(?<!\w)[+\-!]|\(|\)|\[START[^\]]*\]|\[END[^\]]*\]|[AC]:|\w+:)'
            if re.search(op_pattern, text_query, flags=re.IGNORECASE):
                has_operators = True

        ast = None
        if text_query and has_operators:
            # Only use the parser for queries with explicit operators
            try:
                ast = parse_text_query_ast(text_query)
            except Exception as e:
                logger.warning(f"AST parsing failed: {e}. Falling back to basic operand.")
                clean_val = text_query.replace('"', '').strip()
                if clean_val:
                    ast = {"type": "OPERAND", "value": clean_val}

            if ast:
                compiled_query = self._compile_text_ast(ast, field_text, field_speaker, is_nested, segment_filter)
                segment_must.append(compiled_query)

        elif text_query and not has_operators:
            # Plain text (no operators): treat the ENTIRE input as a phrase match
            # so "the service is frustrating" matches that exact phrase, NOT individual words
            phrase_clause = {"match_phrase": {field_text: text_query}}
            if is_nested:
                segment_must.append(self._wrap_nested_segment_clause(phrase_clause, segment_filter, add_inner_hits=True))
            else:
                segment_must.append(phrase_clause)

        if not segment_must:
            if is_nested and segment_filter:
                segment_must.append(self._wrap_nested_segment_clause({"match_all": {}}, segment_filter))
            else:
                segment_must = [{"match_all": {}}]

        return {"must": segment_must, "filter": segment_filter if not is_nested else [], "ast": ast}

    def _wrap_nested_segment_clause(self, clause: dict, segment_filter: list, _name: str = "segments", add_inner_hits: bool = False):
        nested_bool = {"must": [clause]}
        if segment_filter:
            nested_bool["filter"] = segment_filter

        nested_body = {
            "path": "segments",
            "query": {"bool": nested_bool},
        }

        if add_inner_hits:
            nested_body["inner_hits"] = {
                "name": f"segments_{id(clause)}",
                "highlight": {
                    "fields": {
                        "segments.text": {
                            "pre_tags": ["<mark class='highlight'>"],
                            "post_tags": ["</mark>"],
                            "number_of_fragments": 0
                        }
                    }
                }
            }

        return {"nested": nested_body}

    def _build_highlight_nested_clause(self, must_clauses: list, segment_filter: list) -> dict:
        """Build a single nested clause whose highlight covers ALL must-term clauses at once."""
        if not must_clauses:
            return None
        # Use should so every term contributes highlighted fragments
        inner_bool = {"should": must_clauses, "minimum_should_match": 1}
        if segment_filter:
            inner_bool["filter"] = segment_filter
        return {
            "nested": {
                "path": "segments",
                "query": {"bool": inner_bool},
                "inner_hits": {
                    "highlight": {
                        "fields": {
                            "segments.text": {
                                "pre_tags": ["<mark class='highlight'>"],
                                "post_tags": ["</mark>"],
                                "number_of_fragments": 0
                            }
                        }
                    }
                }
            }
        }

    def _rrf_merge(self, hits_a: list, hits_b: list, k: int = 60) -> list:
        """Merge two ranked hit lists using Reciprocal Rank Fusion.

        RRF score = Σ 1/(k + rank_i) across all lists.  k=60 is the standard
        constant from the original RRF paper (Cormack et al., 2009).  Inner hits
        from both arms are merged so BM25 highlights and kNN semantic_chunks are
        both available on the unified result set.
        """
        scores: dict = {}
        all_hits: dict = {}

        for rank, hit in enumerate(hits_a, start=1):
            doc_id = hit["_id"]
            scores[doc_id] = scores.get(doc_id, 0.0) + 1.0 / (k + rank)
            all_hits[doc_id] = hit

        for rank, hit in enumerate(hits_b, start=1):
            doc_id = hit["_id"]
            scores[doc_id] = scores.get(doc_id, 0.0) + 1.0 / (k + rank)
            if doc_id not in all_hits:
                all_hits[doc_id] = hit
            else:
                # Merge inner_hits from kNN arm (semantic_chunks) into BM25 hit
                for ih_name, ih_data in hit.get("inner_hits", {}).items():
                    all_hits[doc_id].setdefault("inner_hits", {})[ih_name] = ih_data

        return sorted(
            [
                {
                    "_id": did,
                    "_score": rrf_score,
                    "_source": all_hits[did].get("_source", {}),
                    "inner_hits": all_hits[did].get("inner_hits", {}),
                }
                for did, rrf_score in scores.items()
            ],
            key=lambda x: x["_score"],
            reverse=True,
        )

    def standard_search(self, req: dict):
        """
        Executes a standard (flattened) query on the flat index.
        This demonstrates the 'false positive' issue.
        """
        # Parse logic filters if provided
        filter_query = None
        filters_list = req.get("filters")
        expression = req.get("expression")

        if filters_list and expression:
            try:
                # Convert list of filters (dict or pydantic objects) to dict maps
                filter_dicts = []
                for f in filters_list:
                    if hasattr(f, "dict"):
                        filter_dicts.append(f.dict())
                    elif isinstance(f, dict):
                        filter_dicts.append(f)
                    else:
                        filter_dicts.append({
                            "label": getattr(f, "label", ""),
                            "field": getattr(f, "field", ""),
                            "operator": getattr(f, "operator", ""),
                            "value": getattr(f, "value", "")
                        })
                filter_map = {f["label"]: f for f in filter_dicts if f.get("label")}
                tokens = tokenize_logic_expression(expression)
                parser = ExpressionParser(tokens, filter_map)
                ast = parser.parse()
                filter_query = evaluate_ast(
                    ast,
                    filter_map,
                    lambda flt: build_single_filter_clause(flt, is_nested_index=False)
                )
            except Exception as e:  # pylint: disable=broad-exception-caught
                logger.error("Error parsing filter expression in standard_search: %s", e)
                raise ValueError(f"Invalid filter logic expression: {e}") from e

        must_clauses = []
        speaker = req.get("speaker")
        text_query = req.get("text_query")
        if text_query:
            cleaned = text_query.strip()
            if cleaned == "*":
                text_query = ""

        if text_query or speaker:
            try:
                seg_bool = self._build_segment_query_from_text(
                    text_query=text_query,
                    req_speaker=speaker,
                    field_text="segments.text",
                    field_speaker="segments.speaker",
                )
                # Split span queries from non-span queries so they don't mix
                # inside the same bool.must (causes compile error in OpenSearch).
                span_must = []
                regular_must = []
                regular_must_not = seg_bool.get("must_not", [])
                regular_should = seg_bool.get("should", [])
                regular_filter = seg_bool.get("filter", [])

                for c in seg_bool.get("must", []):
                    if "span_first" in c or "span_near" in c or "span_term" in c:
                        span_must.append(c)
                    else:
                        regular_must.append(c)

                # Span queries must be in their own bool clause
                for c in span_must:
                    must_clauses.append(c)

                # Non-span queries in one combined bool
                flat_bool = {}
                if regular_must:
                    flat_bool["must"] = regular_must
                if regular_must_not:
                    flat_bool["must_not"] = regular_must_not
                if regular_should:
                    flat_bool["should"] = regular_should
                if regular_filter:
                    flat_bool["filter"] = regular_filter

                if flat_bool:
                    must_clauses.append({"bool": flat_bool})

            except ValueError as e:
                raise e
            except Exception as e:
                logger.warning(f"Falling back to query_string due to invalid text operators: {e}")
                fallback_must = []
                if speaker:
                    fallback_must.append({"term": {"segments.speaker": speaker}})
                if text_query:
                    fallback_must.append({"query_string": {"query": text_query, "default_field": "segments.text"}})
                if fallback_must:
                    must_clauses.append({"bool": {"must": fallback_must}})

        if filter_query:
            must_clauses.append(filter_query)
        else:
            # Fallback to legacy flat filters
            legacy_clauses = self._build_root_filters(req)
            must_clauses.extend(legacy_clauses)
            if req.get("segment_gap_min") is not None or req.get("segment_gap_max") is not None:
                r = {}
                if req.get("segment_gap_min") is not None:
                    r["gte"] = req["segment_gap_min"]
                if req.get("segment_gap_max") is not None:
                    r["lte"] = req["segment_gap_max"]
                must_clauses.append({"range": {"segments.gap_before": r}})

        # Check for operators
        has_operators = False
        if text_query:
            op_pattern = r'(&&|&|\bAND\b|\|\||\||\bOR\b|\bNEAR\b|\bNOTIN\b|\bNOT\b|(?<!\w)[+\-!]|\(|\)|\[START[^\]]*\]|\[END[^\]]*\]|[AC]:|\w+:)'
            if re.search(op_pattern, text_query, flags=re.IGNORECASE):
                has_operators = True

        bool_query = {
            "must": must_clauses if must_clauses else [{"match_all": {}}]
        }

        final_query = {"bool": bool_query}
        if text_query and not has_operators:
            vector = self._get_query_embedding(text_query)
            if vector:
                # Cache the mapping check to avoid blocking network calls on every search
                if not hasattr(self, "_has_chunks"):
                    try:
                        flat_mapping = self.client.indices.get_mapping(index=INDEX_FLAT)
                        self._has_chunks = "chunks" in flat_mapping.get(INDEX_FLAT, {}).get("mappings", {}).get("properties", {})
                    except Exception:
                        self._has_chunks = False
                has_chunks = self._has_chunks

                if has_chunks:
                    knn_nested_query = {
                        "nested": {
                            "path": "chunks",
                            "query": {
                                "knn": {"chunks.embedding": {"vector": vector, "k": 50}}
                            },
                            "inner_hits": {
                                "name": "semantic_chunks",
                                "size": 3
                            }
                        }
                    }
                    final_query = {
                        "bool": {
                            "should": [
                                knn_nested_query,
                                {"bool": {**bool_query, "boost": 3.0}}
                            ],
                            "minimum_should_match": 1
                        }
                    }

        page_size = req.get("page_size") or req.get("size", 100)
        page = req.get("page", 1) or 1
        query = {
            "size": page_size,
            "from": (page - 1) * page_size,
            "track_total_hits": True,
            "query": final_query,
        }
        if req.get("search_after"):
            query.pop("from")
            query["search_after"] = req["search_after"]
            query["sort"] = [{"_score": "desc"}, {"call_id": "asc"}]

        try:
            res = self.client.search(index=INDEX_FLAT, body=query)
            return query, res
        except Exception as e:
            logger.error("Standard search failed: %s", e)
            raise

    def nested_search(self, req: dict):
        """
        Executes a speech-accurate nested query on the nested index.
        """
        # Parse logic filters if provided
        filter_query = None
        filters_list = req.get("filters")
        expression = req.get("expression")

        if filters_list and expression:
            try:
                # Convert list of filters to dict maps
                filter_dicts = []
                for f in filters_list:
                    if hasattr(f, "dict"):
                        filter_dicts.append(f.dict())
                    elif isinstance(f, dict):
                        filter_dicts.append(f)
                    else:
                        filter_dicts.append({
                            "label": getattr(f, "label", ""),
                            "field": getattr(f, "field", ""),
                            "operator": getattr(f, "operator", ""),
                            "value": getattr(f, "value", "")
                        })
                filter_map = {f["label"]: f for f in filter_dicts if f.get("label")}
                tokens = tokenize_logic_expression(expression)
                parser = ExpressionParser(tokens, filter_map)
                ast = parser.parse()
                filter_query = evaluate_ast(
                    ast,
                    filter_map,
                    lambda flt: build_single_filter_clause(flt, is_nested_index=True)
                )
            except Exception as e:  # pylint: disable=broad-exception-caught
                logger.error("Error parsing filter expression in nested_search: %s", e)
                raise ValueError(f"Invalid filter logic expression: {e}")

        must_clauses = []
        must_not_clauses = []
        should_clauses = []
        speaker = req.get("speaker")
        text_query = req.get("text_query")
        if text_query:
            cleaned = text_query.strip()
            if cleaned == "*":
                text_query = ""

        if text_query or speaker:
            try:
                segment_bool = self._build_segment_query_from_text(
                    text_query=text_query,
                    req_speaker=speaker,
                    field_text="segments.text",
                    field_speaker="segments.speaker",
                    is_nested=True
                )

                text_must = segment_bool.get("must", [])
                ast = segment_bool.get("ast")

                if text_must:
                    must_clauses.extend(text_must)

                if ast:
                    hl_must = self._extract_all_text_clauses(ast, "segments.text", "segments.speaker")
                    if hl_must:
                        hl_clause = self._build_highlight_nested_clause(hl_must, segment_bool.get("filter", []))
                        if hl_clause:
                            hl_clause["nested"]["inner_hits"]["name"] = "highlight_all"
                            should_clauses.append(hl_clause)

            except ValueError as e:
                raise e
            except Exception as e:
                logger.warning(f"Falling back to nested query_string due to invalid text operators: {e}")
                fallback_must = []
                if speaker:
                    fallback_must.append({"term": {"segments.speaker": speaker}})
                if text_query:
                    fallback_must.append({"query_string": {"query": text_query, "default_field": "segments.text"}})
                if fallback_must:
                    must_clauses.append({
                        "nested": {
                            "path": "segments",
                            "query": {"bool": {"must": fallback_must}},
                            "inner_hits": {
                                "highlight": {
                                    "fields": {
                                        "segments.text": {
                                            "pre_tags": ["<mark class='highlight'>"],
                                            "post_tags": ["</mark>"]
                                        }
                                    }
                                }
                            }
                        }
                    })

        # Build filter clauses separately so they can be enforced across all search types
        filter_clauses = []
        if filter_query:
            filter_clauses.append(filter_query)
        else:
            # Fallback to legacy flat filters
            legacy_clauses = self._build_root_filters(req)
            filter_clauses.extend(legacy_clauses)
            if req.get("segment_gap_min") is not None or req.get("segment_gap_max") is not None:
                r = {}
                if req.get("segment_gap_min") is not None:
                    r["gte"] = req["segment_gap_min"]
                if req.get("segment_gap_max") is not None:
                    r["lte"] = req["segment_gap_max"]
                filter_clauses.append({
                    "nested": {
                        "path": "segments",
                        "query": {
                            "range": {"segments.gap_before": r}
                        }
                    }
                })

        # Base text boolean query (exact text + highlights)
        text_bool_query = {
            "must": must_clauses if must_clauses else [{"match_all": {}}]
        }
        if must_not_clauses:
            text_bool_query["must_not"] = must_not_clauses
        if should_clauses:
            text_bool_query["should"] = should_clauses
            text_bool_query["minimum_should_match"] = 1

        # Check for operators
        has_operators = False
        if text_query:
            op_pattern = r'(&&|&|\bAND\b|\|\||\||\bOR\b|\bNEAR\b|\bNOTIN\b|\bNOT\b|(?<!\w)[+\-!]|\(|\)|\[START[^\]]*\]|\[END[^\]]*\]|[AC]:|\w+:)'
            if re.search(op_pattern, text_query, flags=re.IGNORECASE):
                has_operators = True

        # Determine text vs semantic matching — RRF for plain-text, BM25 for operator queries
        page_size = req.get("page_size") or req.get("size", 100)
        page = req.get("page", 1) or 1

        def _paged(q_body: dict) -> dict:
            q = {
                "size": page_size,
                "from": (page - 1) * page_size,
                "track_total_hits": True,
                "query": q_body,
            }
            if req.get("search_after"):
                q.pop("from")
                q["search_after"] = req["search_after"]
                q["sort"] = [{"_score": "desc"}, {"call_id": "asc"}]
            return q

        core_matching_query = {"bool": text_bool_query}
        rrf_mode = False
        knn_nested_query = None
        if text_query and not has_operators:
            vector = self._get_query_embedding(text_query)
            if vector:
                rrf_mode = True
                knn_query_content = {"vector": vector, "k": 50}
                if speaker:
                    normalized_req_speaker = _normalize_speaker_token(speaker) or speaker
                    if normalized_req_speaker:
                        knn_query_content["filter"] = {"term": {"chunks.speaker": normalized_req_speaker}}

                knn_nested_query = {
                    "nested": {
                        "path": "chunks",
                        "query": {"knn": {"chunks.embedding": knn_query_content}},
                        "inner_hits": {"name": "semantic_chunks", "size": 3},
                    }
                }

        if rrf_mode:
            # RRF: execute BM25 and kNN as independent queries, merge with 1/(k+rank)
            bm25_q = _paged({"bool": {"must": [core_matching_query] + filter_clauses}})
            knn_q  = _paged({"bool": {"must": [knn_nested_query] + filter_clauses}})
            try:
                bm25_res = self.client.search(index=INDEX_NESTED, body=bm25_q)
                knn_res  = self.client.search(index=INDEX_NESTED, body=knn_q)
                merged = self._rrf_merge(
                    bm25_res.get("hits", {}).get("hits", []),
                    knn_res.get("hits", {}).get("hits", []),
                )
                total = max(
                    bm25_res.get("hits", {}).get("total", {}).get("value", 0),
                    knn_res.get("hits", {}).get("total", {}).get("value", 0),
                )
                return knn_q, {"hits": {"total": {"value": total, "relation": "gte"}, "hits": merged}}
            except Exception as e:
                logger.error("RRF nested search failed: %s", e)
                raise
        else:
            # Operator query or embedding unavailable — single BM25 query
            final_query = {"bool": {"must": [core_matching_query] + filter_clauses}}
            query = _paged(final_query)
            try:
                res = self.client.search(index=INDEX_NESTED, body=query)
                return query, res
            except Exception as e:
                logger.error("Nested search failed: %s", e)
                raise

    def get_all_documents(self):
        """Retrieves all ingested calls from the nested index."""
        query = {
            "size": 100,
            "query": {
                "match_all": {}
            }
        }
        try:
            res = self.client.search(index=INDEX_NESTED, body=query)
            return res
        except Exception as e:
            logger.error(f"Failed to fetch all documents: {e}")
            raise

    def reset_index(self):
        """Resets all speech transcript indices and re-creates clean UI indices."""
        try:
            # Delete every speech transcript index to avoid stale duplicate IDs
            # across legacy/UI variants from prior runs.
            wildcard = "speech_transcripts*"
            if self.client.indices.exists(index=wildcard):
                self.client.indices.delete(index=wildcard)
                logger.info(f"Deleted indices matching '{wildcard}'.")

            self.initialize_indices()
            return {"status": "success", "message": "Indices reset completed.", "deleted_pattern": wildcard}
        except Exception as e:
            logger.error(f"Resetting indices failed: {e}")
            raise

    def autocomplete(self, prefix: str):
        """Returns context-aware term suggestions with interaction percentages."""
        if not prefix:
            return []

        try:
            total_docs = self.client.count(index=INDEX_NESTED)["count"]
            if total_docs == 0:
                logger.warning("Autocomplete: No documents in index.")
                return []

            # 1. Detect Context & Prefix
            target_field = "segments.text"
            is_nested = True
            filter_clause = None
            term_prefix = prefix
            ui_field = None
            speaker_match = None

            # Speaker context: A: or C:
            speaker_match = re.match(r"^([AC]):(.*)$", prefix, re.I)
            if speaker_match:
                speaker = "Agent" if speaker_match.group(1).upper() == "A" else "Customer"
                term_prefix = speaker_match.group(2)
                filter_clause = {"term": {"segments.speaker": speaker}}
            # Positional context: [START] or [END]
            elif re.match(r"^\[(START|END)(?::\d+)?\](.*)$", prefix, re.I):
                pos_match = re.match(r"^\[(START|END)(?::\d+)?\](.*)$", prefix, re.I)
                term_prefix = pos_match.group(2)
                # General term search for positional context
                target_field = "segments.text"
                is_nested = True
            # Field context: sentiment: topic: etc.
            else:
                field_match = re.match(r"^([\w-]+):(.*)$", prefix, re.I)
                if field_match:
                    ui_field = field_match.group(1).lower()
                    term_prefix = field_match.group(2)
                    field_mapping = {
                        "sentiment": "overall_sentiment",
                        "intent": "primary_intent",
                        "topic": "primary_topic",
                        "frustration": "frustration_level",
                        "direction": "direction",
                        "compliance": "compliance_flags",
                        "agent": "agent_id",
                        "customer": "customer_id",
                        "call_id": "call_id"
                    }
                    if ui_field in field_mapping:
                        target_field = field_mapping[ui_field]
                        is_nested = False
                    else:
                        # Unknown field prefix, treat as general text with speaker/start formatting
                        term_prefix = prefix
                        target_field = "segments.text"
                        is_nested = True
                else:
                    # General word autocomplete
                    term_prefix = prefix
                    target_field = "segments.text"
                    is_nested = True

            # Threshold for triggering suggestions
            # (term_prefix might be empty if user just typed the prefix part, which is fine)
            if not term_prefix and ui_field is None and not speaker_match:
                return []

            # 2. Build Aggregation Query
            # Normalize agg_include: use prefix if provided, else match all
            agg_include = f"{re.escape(term_prefix.lower())}.*" if term_prefix else ".*"
            if not is_nested:
                # Use character classes for case-insensitive regex for categorical fields
                if term_prefix:
                    ci_prefix = "".join([f"[{c.upper()}{c.lower()}]" if c.isalpha() else re.escape(c) for c in term_prefix])
                    agg_include = f"{ci_prefix}.*"
                else:
                    agg_include = ".*"

            if is_nested:
                # Complex nested aggregation with optional filter
                inner_aggs = {
                    "suggestions": {
                        "terms": {
                            "field": target_field,
                            "include": agg_include,
                            "size": 10
                        },
                        "aggs": {
                            "parent_calls": {
                                "reverse_nested": {}
                            }
                        }
                    }
                }
                
                if filter_clause:
                    aggs_body = {
                        "nested": {"path": "segments"},
                        "aggs": {
                            "filtered_context": {
                                "filter": filter_clause,
                                "aggs": inner_aggs
                            }
                        }
                    }
                else:
                    aggs_body = {
                        "nested": {"path": "segments"},
                        "aggs": inner_aggs
                    }
                aggs = {"nested_segments": aggs_body}
            else:
                # Simple root-level aggregation for metadata
                aggs = {
                    "suggestions": {
                        "terms": {
                            "field": target_field,
                            "include": agg_include,
                            "size": 10
                        }
                    }
                }

            query = {"size": 0, "aggs": aggs}
            res = self.client.search(index=INDEX_NESTED, body=query)

            # 3. Parse Results
            results = []
            if is_nested:
                if filter_clause:
                    buckets = res["aggregations"]["nested_segments"]["filtered_context"]["suggestions"]["buckets"]
                else:
                    buckets = res["aggregations"]["nested_segments"]["suggestions"]["buckets"]
                
                for b in buckets:
                    term = b["key"]
                    # Get unique call count using reverse_nested
                    parent_doc_count = b["parent_calls"]["doc_count"]
                    pct = int((parent_doc_count / total_docs) * 100) if total_docs > 0 else 0
                    results.append({"term": term, "percentage": min(pct, 100)})
            else:
                buckets = res["aggregations"]["suggestions"]["buckets"]
                for b in buckets:
                    term = b["key"]
                    doc_count = b["doc_count"]
                    pct = int((doc_count / total_docs) * 100) if total_docs > 0 else 0
                    results.append({"term": term, "percentage": min(pct, 100)})

            return results
        except Exception as e:
            logger.error(f"Autocomplete failed for prefix '{prefix}': {e}")
            return []
