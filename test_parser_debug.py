from text_parser import parse_text_query_ast, tokenize_text_query
import json

queries = [
    "intent:Information Request",
    "intent:\"Information Request\""
]

for q in queries:
    print(f"QUERY: {q}")
    try:
        tokens = tokenize_text_query(q)
        print(f"TOKENS: {tokens}")
        ast = parse_text_query_ast(q)
        print(json.dumps(ast, indent=2))
    except Exception as e:
        print(f"ERROR: {e}")
