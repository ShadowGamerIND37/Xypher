"""Coverage for complete and size-safe guild feature rendering."""

from __future__ import annotations

from utils.server_info import format_guild_features, split_text_for_displays


def test_guild_feature_summary_includes_all_51_features_and_total():
    features = [f"FEATURE_{index:02d}" for index in range(1, 52)]

    rendered = format_guild_features(features, "✓")

    assert "Server Features (51)" in rendered
    assert "✓>: Feature 01" in rendered
    assert "✓>: Feature 51" in rendered
    assert sum(line.startswith("✓>:") for line in rendered.splitlines()) == 51


def test_text_display_chunks_preserve_all_text_and_obey_component_limit():
    text = "\n".join(f"Feature {index}: " + "x" * 27 for index in range(1, 52))

    chunks = split_text_for_displays(text, limit=350)

    assert len(chunks) > 1
    assert "".join(chunks) == text
    assert all(len(chunk) <= 350 for chunk in chunks)


def test_long_unbroken_line_is_split_without_losing_characters():
    text = "x" * 105

    chunks = split_text_for_displays(text, limit=20)

    assert [len(chunk) for chunk in chunks] == [20, 20, 20, 20, 20, 5]
    assert "".join(chunks) == text
