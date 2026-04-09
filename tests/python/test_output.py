from orchestrator.output import render_output


def test_render_output_returns_raw_text_when_requested() -> None:
    assert render_output({"slug": "abc"}, raw=True, text_value="abc") == (None, "abc")


def test_render_output_uses_empty_string_for_missing_raw_text() -> None:
    assert render_output({"slug": "abc"}, raw=True) == (None, "")


def test_render_output_returns_pretty_json_when_not_raw() -> None:
    assert render_output({"b": 2, "a": 1}, raw=False) == (
        '{\n  "b": 2,\n  "a": 1\n}',
        None,
    )


def test_render_output_preserves_unicode_when_not_raw() -> None:
    assert render_output({"name": "中文"}, raw=False) == ('{\n  "name": "中文"\n}', None)
