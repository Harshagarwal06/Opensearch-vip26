import secrets


def generate_trace_id() -> str:
    value = secrets.token_hex(16)
    while value == "0" * 32:
        value = secrets.token_hex(16)
    return value


def generate_span_id() -> str:
    value = secrets.token_hex(8)
    while value == "0" * 16:
        value = secrets.token_hex(8)
    return value
