"""Tests for India Pincode MCP prompt functions.

Prompts are pure string builders — no DB access, no I/O. They interpolate
arguments into step-by-step instructions for a downstream LLM. Each test
verifies:
- callable / sync
- required arguments appear
- defaults apply when args are omitted
- custom arguments override defaults
"""

import inspect

import pytest


PINCODE_PROMPTS = [
    "lookup_pincode_prompt",
    "find_post_offices_prompt",
    "state_overview_prompt",
    "pincode_validation_prompt",
    "nearby_analysis_prompt",
]


# ════════════════════════════════════════════════════════════════
# Decorator sanity
# ════════════════════════════════════════════════════════════════


def test_pincode_prompts_are_callable():
    from mcp_servers import india_pincode_directory_mcp as server
    for name in PINCODE_PROMPTS:
        assert callable(getattr(server, name)), f"{name} not callable"


def test_pincode_prompts_are_sync():
    """Prompts are pure string builders — must not be coroutines."""
    from mcp_servers import india_pincode_directory_mcp as server
    for name in PINCODE_PROMPTS:
        assert not inspect.iscoroutinefunction(getattr(server, name)), (
            f"{name} should be sync"
        )


# ════════════════════════════════════════════════════════════════
# lookup_pincode_prompt
# ════════════════════════════════════════════════════════════════


def test_lookup_pincode_prompt_interpolates_pincode():
    from mcp_servers import india_pincode_directory_mcp as server
    text = server.lookup_pincode_prompt("504273")
    assert "504273" in text
    assert "PIN code 504273" in text


def test_lookup_pincode_prompt_hints_resource_and_tool():
    from mcp_servers import india_pincode_directory_mcp as server
    text = server.lookup_pincode_prompt("504273")
    assert "pincode://pincode/504273" in text   # resource URI referenced
    assert "search_pincode_directory" in text  # tool referenced


# ════════════════════════════════════════════════════════════════
# find_post_offices_prompt
# ════════════════════════════════════════════════════════════════


def test_find_post_offices_prompt_no_state():
    from mcp_servers import india_pincode_directory_mcp as server
    text = server.find_post_offices_prompt("Thane")
    assert "Thane" in text
    assert "search_pincode_directory" in text
    # No state clause when state="" (default)
    assert " in state " not in text


def test_find_post_offices_prompt_with_state():
    from mcp_servers import india_pincode_directory_mcp as server
    text = server.find_post_offices_prompt("Thane", "MAHARASHTRA")
    assert "Thane" in text
    assert "MAHARASHTRA" in text
    assert " in state MAHARASHTRA" in text


def test_find_post_offices_prompt_includes_query_arg():
    from mcp_servers import india_pincode_directory_mcp as server
    text = server.find_post_offices_prompt("Adilabad")
    # The prompt suggests the tool call with the district as query
    assert "query='Adilabad'" in text


# ════════════════════════════════════════════════════════════════
# state_overview_prompt
# ════════════════════════════════════════════════════════════════


def test_state_overview_prompt_interpolates_state():
    from mcp_servers import india_pincode_directory_mcp as server
    text = server.state_overview_prompt("TELANGANA")
    assert "TELANGANA" in text
    assert "pincode://state/TELANGANA" in text


def test_state_overview_prompt_mentions_districts():
    from mcp_servers import india_pincode_directory_mcp as server
    text = server.state_overview_prompt("MAHARASHTRA")
    assert "district" in text.lower()
    assert "MAHARASHTRA" in text


# ════════════════════════════════════════════════════════════════
# pincode_validation_prompt
# ════════════════════════════════════════════════════════════════


def test_pincode_validation_prompt_interpolates_codes():
    from mcp_servers import india_pincode_directory_mcp as server
    codes = "504273,504001,400601"
    text = server.pincode_validation_prompt(codes)
    assert codes in text
    for c in ("504273", "504001", "400601"):
        assert c in text


def test_pincode_validation_prompt_mentions_tool_and_output_shape():
    from mcp_servers import india_pincode_directory_mcp as server
    text = server.pincode_validation_prompt("504273")
    assert "search_pincode_directory" in text
    assert "not found" in text.lower()   # status column value
    assert "table" in text.lower()       # asks for a compact table


# ════════════════════════════════════════════════════════════════
# nearby_analysis_prompt
# ════════════════════════════════════════════════════════════════


def test_nearby_analysis_prompt_default_radius():
    from mcp_servers import india_pincode_directory_mcp as server
    text = server.nearby_analysis_prompt("504273")
    assert "504273" in text
    assert "50 km" in text                       # default radius_note
    assert "pincode://pincode/504273" in text    # resource hinted


def test_nearby_analysis_prompt_custom_radius():
    from mcp_servers import india_pincode_directory_mcp as server
    text = server.nearby_analysis_prompt("400601", "100 km")
    assert "400601" in text
    assert "100 km" in text
    # Default must not leak when overridden
    assert "50 km" not in text


def test_nearby_analysis_prompt_has_no_hallucination_guard():
    from mcp_servers import india_pincode_directory_mcp as server
    text = server.nearby_analysis_prompt("504273")
    assert "Do not invent coordinates" in text


# ════════════════════════════════════════════════════════════════
# Cross-cutting: every prompt is multi-step markdown
# ════════════════════════════════════════════════════════════════


def test_all_pincode_prompts_return_multi_step_text():
    from mcp_servers import india_pincode_directory_mcp as server
    texts = [
        server.lookup_pincode_prompt("504273"),
        server.find_post_offices_prompt("Thane"),
        server.state_overview_prompt("TELANGANA"),
        server.pincode_validation_prompt("504273"),
        server.nearby_analysis_prompt("504273"),
    ]
    for text in texts:
        assert isinstance(text, str)
        assert len(text) > 100                  # multi-step instructions
        # Numbered step or bulleted step
        assert ("1." in text) or ("\n-" in text)