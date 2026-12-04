import tokenize
from pathlib import Path
from typing import Any

import pytest

from prospector.message import Location, Message
from prospector.postfilter import filter_messages
from prospector.suppression import get_noqa_suppressions
from prospector.tools.base import ToolBase
from prospector.tools.mypy import MypyTool
from prospector.tools.pylint import PylintTool
from prospector.tools.ruff import RuffTool


@pytest.mark.parametrize(  # type: ignore[untyped-decorator]
    ("source", "diagnostic_line"),
    [
        ('banner = "flake8: noqa"\nimport os\n', 2),
        ('text = """\n# flake8: noqa\n"""\nimport os\n', 4),
        ('import os; text = """# noqa\ninside docstring\n"""\n', 1),
        ('import os; text = f"""# noqa\ninside f-string\n"""\n', 1),
    ],
)
def test_quoted_noqa_does_not_hide_diagnostics(tmp_path: Path, source: str, diagnostic_line: int) -> None:
    source_path = tmp_path / "example.py"
    source_path.write_text(source, encoding="utf-8")

    ignore_file, ignore_lines, messages = get_noqa_suppressions(source.splitlines())
    assert not ignore_file
    assert not ignore_lines
    assert not messages

    diagnostic = Message("pyflakes", "F401", Location(source_path, None, None, diagnostic_line, 0), "Unused import")
    assert filter_messages([source_path], [diagnostic]) == [diagnostic]


def test_real_noqa_comments_still_work_after_quoted_noqa() -> None:
    source = [
        'value = "flake8: noqa"',
        'import os; text = "# noqa"  # noqa: F401, E501',
        "import sys  # noqa",
    ]
    ignore_file, ignore_lines, messages = get_noqa_suppressions(source)

    assert not ignore_file
    assert ignore_lines == {3}
    assert {str(code) for code in messages[2]} == {"F401", "E501"}


def test_real_file_noqa_comment_still_works() -> None:
    ignore_file, ignore_lines, _ = get_noqa_suppressions(
        ['value = "flake8: noqa"', "# flake8: noqa", "import os  # noqa"]
    )
    assert ignore_file
    assert ignore_lines == {3}


@pytest.mark.parametrize(  # type: ignore[untyped-decorator]
    ("source", "diagnostic_line"),
    [
        ('import os  # noqa: F401\ntext = """unterminated\n# noqa\nflake8: noqa\n', 1),
        ("if True:\n    import os  # noqa: F401\n  unexpected = 1  # noqa\n", 2),
    ],
)
def test_incomplete_source_keeps_earlier_real_comments(source: str, diagnostic_line: int) -> None:
    ignore_file, ignore_lines, messages = get_noqa_suppressions(source.splitlines(keepends=True))
    assert not ignore_file
    assert not ignore_lines
    assert {str(code) for code in messages[diagnostic_line]} == {"F401"}


def test_tokenizer_syntax_error_keeps_earlier_real_comments(monkeypatch: pytest.MonkeyPatch) -> None:
    def failing_generate_tokens(_readline: Any) -> Any:
        yield tokenize.TokenInfo(tokenize.COMMENT, "# noqa: F401", (1, 10), (1, 22), "import os  # noqa: F401\n")
        raise SyntaxError("invalid syntax")

    monkeypatch.setattr(tokenize, "generate_tokens", failing_generate_tokens)

    ignore_file, ignore_lines, messages = get_noqa_suppressions(["import os  # noqa: F401", "x = 1"])
    assert not ignore_file
    assert not ignore_lines
    assert {str(code) for code in messages[1]} == {"F401"}


@pytest.mark.parametrize(  # type: ignore[untyped-decorator]
    ("source", "tool_name", "tool", "code", "diagnostic_line"),
    [
        ('import os; text = """# noqa: F401\nnot a comment\n"""\n', "ruff", RuffTool(), "F401", 1),
        (
            'import os; text = """# pylint: disable=unused-import\nnot a comment\n"""\n',
            "pylint",
            PylintTool(),
            "unused-import",
            1,
        ),
        (
            'import os; text = """# type: ignore[unused-import]\nnot a comment\n"""\n',
            "mypy",
            MypyTool(),
            "unused-import",
            1,
        ),
        (
            'text = """# pylint: disable-next=unused-import\n"""; import os\n',
            "pylint",
            PylintTool(),
            "unused-import",
            2,
        ),
    ],
)
def test_quoted_tool_ignore_does_not_suppress_blended_diagnostics(
    tmp_path: Path, source: str, tool_name: str, tool: ToolBase, code: str, diagnostic_line: int
) -> None:
    source_path = tmp_path / "example.py"
    source_path.write_text(source, encoding="utf-8")
    diagnostic = Message("pyflakes", "F401", Location(source_path, None, None, diagnostic_line, 0), "Unused import")
    blend_combos = [[(tool_name, code), ("pyflakes", "F401")]]

    assert filter_messages([source_path], [diagnostic], {tool_name: tool}, True, blend_combos) == [diagnostic]


@pytest.mark.parametrize(  # type: ignore[untyped-decorator]
    ("source", "tool_name", "tool", "code", "diagnostic_line"),
    [
        ("import os  # noqa: F401\n", "ruff", RuffTool(), "F401", 1),
        (
            "import os  # pylint: disable=unused-import\n",
            "pylint",
            PylintTool(),
            "unused-import",
            1,
        ),
        (
            "import os  # type: ignore[unused-import]\n",
            "mypy",
            MypyTool(),
            "unused-import",
            1,
        ),
        (
            "x = 1  # pylint: disable-next=unused-import\nimport os\n",
            "pylint",
            PylintTool(),
            "unused-import",
            2,
        ),
    ],
)
def test_actual_tool_comments_still_suppress_blended_diagnostics(
    tmp_path: Path, source: str, tool_name: str, tool: ToolBase, code: str, diagnostic_line: int
) -> None:
    source_path = tmp_path / "example.py"
    source_path.write_text(source, encoding="utf-8")
    diagnostic = Message("pyflakes", "F401", Location(source_path, None, None, diagnostic_line, 0), "Unused import")
    blend_combos = [[(tool_name, code), ("pyflakes", "F401")]]

    assert not filter_messages([source_path], [diagnostic], {tool_name: tool}, True, blend_combos)
