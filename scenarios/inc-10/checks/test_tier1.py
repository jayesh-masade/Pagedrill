"""Tier 1: through the edge proxy, tokens arrive as they are generated."""
from lab import checks

QUESTION = "How long does the free trial last?"


def test_stream_types_out_through_the_edge_proxy():
    checks.mock_faults(stream_chunk_delay_ms=80)
    timing = checks.stream_answer(checks.EDGE_URL, QUESTION)
    assert timing.status == 200 and "14 days" in timing.text
    assert timing.first_token_s <= 0.6, f"first token after {timing.first_token_s:.2f}s"
    spread = timing.arrival_times[-1] - timing.arrival_times[0]
    assert spread >= 0.5, f"all {len(timing.arrival_times)} tokens arrived within {spread:.2f}s of each other"
