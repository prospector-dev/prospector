from __future__ import annotations

from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from prospector.config import ProspectorConfig
from prospector.finder import FileFinder
from prospector.message import Message
from prospector.tools.pydocstyle import PydocstyleTool

from ...utils import patch_execution

VALID_PEP257_SOURCE = '''"""Module summary line."""


class Example:
    """Class summary line."""

    def method(self) -> None:
        """Return summary on first line.

        Additional details after a blank line.
        """
'''

ALT_CONVENTION_SOURCE = '''"""Module summary line."""


class Example:

    """Class summary line with blank line before docstring (D203 style)."""

    def method(self) -> None:
        """
        Return summary on second line (D213 style).

        Additional details after a blank line.
        """
'''


class TestPydocstyleTool(TestCase):
    def _run_on_source(
        self,
        source: str,
        *cli_args: str,
        profile_yaml: str | None = None,
    ) -> list[Message]:
        with TemporaryDirectory() as tmp:
            workdir = Path(tmp)
            module_path = workdir / "sample.py"
            module_path.write_text(source, encoding="utf-8")

            if profile_yaml is not None:
                (workdir / ".prospector.yml").write_text(profile_yaml, encoding="utf-8")

            tool = PydocstyleTool()
            with patch_execution(*cli_args, set_cwd=workdir):
                found_files = FileFinder(module_path)
                config = ProspectorConfig(workdir)
                tool.configure(config, found_files)
                return tool.run(found_files)

    def test_default_config_avoids_mutually_exclusive_rules(self) -> None:
        messages = self._run_on_source(VALID_PEP257_SOURCE, "--doc-warnings")
        assert messages == []

    def test_strictness_none_avoids_mutually_exclusive_rules(self) -> None:
        profile = "strictness: none\npydocstyle:\n  run: true\n"
        messages = self._run_on_source(VALID_PEP257_SOURCE, profile_yaml=profile)
        assert messages == []

    def test_default_config_reports_d211_and_d212_only(self) -> None:
        messages = self._run_on_source(ALT_CONVENTION_SOURCE, "--doc-warnings")
        codes = {message.code for message in messages}
        assert codes == {"D211", "D212"}
        assert "D203" not in codes
        assert "D213" not in codes

    def test_explicit_enable_overrides_default_exclusions(self) -> None:
        profile = "pydocstyle:\n  run: true\n  enable:\n    - D203\n    - D213\n  disable:\n    - D211\n    - D212\n"
        alt_messages = self._run_on_source(ALT_CONVENTION_SOURCE, profile_yaml=profile)
        assert alt_messages == []

        pep257_messages = self._run_on_source(VALID_PEP257_SOURCE, profile_yaml=profile)
        codes = {message.code for message in pep257_messages}
        assert codes == {"D203", "D213"}
