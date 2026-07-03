import re

from observability.ids import generate_trace_id, generate_span_id


def test_generate_trace_id_is_32_lower_hex_and_non_zero():
    trace_id = generate_trace_id()
    assert re.fullmatch(r"[0-9a-f]{32}", trace_id)
    assert trace_id != "0" * 32


def test_generate_span_id_is_16_lower_hex_and_non_zero():
    span_id = generate_span_id()
    assert re.fullmatch(r"[0-9a-f]{16}", span_id)
    assert span_id != "0" * 16


def test_generated_ids_are_unique_enough_for_unit_scope():
    trace_ids = {generate_trace_id() for _ in range(100)}
    span_ids = {generate_span_id() for _ in range(100)}
    assert len(trace_ids) == 100
    assert len(span_ids) == 100
