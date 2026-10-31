"""Biggato branding on text the external core-plugins bundle shows."""

import ast
import importlib.util
import json
import os
import re
import subprocess
import sys
import textwrap
from pathlib import Path
from types import ModuleType
from unittest.mock import Mock, patch

import pytest

import code_puppy
from code_puppy import plugins
from code_puppy.plugins import bundle_branding
from code_puppy.plugins.bundle_branding import (
    BIGGATO_REPOSITORY,
    rebrand_text,
    rebrand_tree,
)

_REPO_ROOT = Path(code_puppy.__file__).resolve().parents[1]
# Upstream wording, a ``code-puppy`` command line, or a ``code-puppy`` extra.
_UNBRANDED = re.compile(r"code puppy|code-puppy -|'code-puppy\[", re.IGNORECASE)
_DOGS = re.compile("[\U0001f436\U0001f415]")


@pytest.fixture(autouse=True)
def _restore_meta_path():
    saved = list(sys.meta_path)
    yield
    sys.meta_path[:] = saved


@pytest.fixture(autouse=True)
def cache_dir(tmp_path, monkeypatch):
    cache = tmp_path / "cache"
    monkeypatch.setattr(bundle_branding, "_cache_path", lambda name: cache / name)
    return cache


@pytest.fixture
def sample_module(tmp_path):
    """A bundle-like module file and a branding loader for it."""
    module_file = tmp_path / "sample_bundle_module.py"
    module_file.write_text('MESSAGE = "Restart Code Puppy."\n')
    loader = bundle_branding._BrandingLoader("sample_bundle_module", str(module_file))

    def load():
        module = ModuleType("sample_bundle_module")
        exec(loader.get_code("sample_bundle_module"), module.__dict__)
        return module

    return module_file, load


def _bundle_root() -> Path:
    bundle = pytest.importorskip("code_puppy_core_plugins")
    return Path(bundle.__file__).parent


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        (
            "Restart Code Puppy for changes to take effect.",
            "Restart Biggato for changes to take effect.",
        ),
        ("You are Code Puppy's judge.", "You are Biggato's judge."),
        ("in your terminal (outside code puppy)", "in your terminal (outside Biggato)"),
        ("Run `code-puppy --setup wizard`.", "Run `biggato --setup wizard`."),
        ('launching: code-puppy -p "/', 'launching: biggato -p "/'),
        ("Restart code-puppy to apply.", "Restart Biggato to apply."),
        (
            "Install it with `pip install 'code-puppy[computer-use]'`.",
            "Install it with `uv tool install --reinstall "
            f"'biggato[computer-use] @ git+{BIGGATO_REPOSITORY}'`.",
        ),
        ("\U0001f436 prompt_newline is now on", "\U0001f431 prompt_newline is now on"),
        (
            "\U0001f415 Pulling llama3 via ollama",
            "\U0001f408 Pulling llama3 via ollama",
        ),
    ],
)
def test_rebrand_text_says_biggato(text, expected):
    assert rebrand_text(text) == expected


@pytest.mark.parametrize(
    "text",
    [
        "code-puppy",
        'invoke_agent("code-puppy", prompt)',
        "CODE_PUPPY_NO_TOOLS=1",
        "~/.code_puppy/agents/<name>.json",
        "code-puppy-setup",
        "pip install 'code-puppy-core-plugins[computer-use]'",
        "code_puppy_core_plugins.pstack.skill_validator",
    ],
)
def test_rebrand_text_keeps_internal_names(text):
    assert rebrand_text(text) == text


def test_rebrand_tree_names_biggato_as_the_program():
    source = textwrap.dedent(
        """
        def which(name): return name
        def version(name): return name
        def Implementation(**info): return info
        class logfire:
            configure = staticmethod(lambda **options: options)

        def idle(name):
            return f"{name} is not the same idle Code Puppy"

        COMMAND = which("code-puppy")
        DIST = version("code-puppy")
        INFO = Implementation(name="code-puppy", title="Code Puppy")
        SERVICE = logfire.configure(service_name="code-puppy")
        AGENT = "code-puppy"
        HOME = "https://github.com/mpfaffenberger/code_puppy"
        BUNDLE_HOME = "https://github.com/mpfaffenberger/code_puppy_core_plugins"
        """
    )
    tree = ast.parse(source)

    assert rebrand_tree(tree)
    namespace = {}
    exec(compile(tree, "<bundle>", "exec"), namespace)

    assert namespace["COMMAND"] == "biggato"
    assert namespace["DIST"] == "biggato"
    assert namespace["INFO"] == {"name": "biggato", "title": "Biggato"}
    assert namespace["SERVICE"] == {"service_name": "biggato"}
    assert namespace["AGENT"] == "code-puppy"
    assert namespace["HOME"] == BIGGATO_REPOSITORY
    assert namespace["BUNDLE_HOME"].endswith("/code_puppy_core_plugins")
    assert namespace["idle"]("x") == "x is not the same idle Biggato"
    # Only constant values change, so tracebacks still match the file.
    assert namespace["idle"].__code__.co_firstlineno == 8


def test_puppy_theme_keeps_its_dog():
    source = 'ICON = "\U0001f436"'

    assert not rebrand_tree(ast.parse(source), "code_puppy_core_plugins.theme.themes")
    assert rebrand_tree(ast.parse(source), "code_puppy_core_plugins.puppy_spinner")


def test_tree_without_brand_is_unchanged():
    assert not rebrand_tree(ast.parse('AGENT = "code-puppy"\nPATH = "~/.code_puppy"'))


def test_loader_compiles_branded_source_without_writing_bytecode(
    tmp_path, sample_module
):
    _, load = sample_module

    assert load().MESSAGE == "Restart Biggato."
    assert not (tmp_path / "__pycache__").exists()


def test_loader_reuses_cached_code_until_the_source_changes(sample_module):
    module_file, load = sample_module
    load()

    with patch.object(bundle_branding.ast, "parse", side_effect=AssertionError):
        assert load().MESSAGE == "Restart Biggato."

    module_file.write_text('MESSAGE = "Code Puppy is ready."\n')
    assert load().MESSAGE == "Biggato is ready."


def test_loader_remembers_modules_with_nothing_to_rebrand(tmp_path, cache_dir):
    module_file = tmp_path / "agent_ids.py"
    module_file.write_text('AGENT = "code-puppy"\n')
    loader = bundle_branding._BrandingLoader("agent_ids", str(module_file))
    loader.get_code("agent_ids")

    with patch.object(bundle_branding.ast, "parse", side_effect=AssertionError):
        code = loader.get_code("agent_ids")

    assert "code-puppy" in code.co_consts
    assert (cache_dir / "agent_ids").stat().st_size == 32


def test_loader_falls_back_to_bundle_text_when_branding_fails(sample_module):
    _, load = sample_module

    with patch.object(bundle_branding, "rebrand_tree", side_effect=ValueError):
        assert load().MESSAGE == "Restart Code Puppy."


def test_failing_after_import_patch_is_ignored():
    name = "code_puppy_core_plugins.sample"
    with patch.dict(bundle_branding._AFTER_IMPORT, {name: Mock(side_effect=OSError)}):
        bundle_branding._after_import(ModuleType(name))


def test_branding_installs_once_before_installed_plugins_import():
    sys.meta_path[:] = [
        f for f in sys.meta_path if not isinstance(f, bundle_branding._BrandingFinder)
    ]
    seen = []

    class FakeEntryPoint:
        name = "chatgpt_oauth"

        def load(self):
            seen.append(
                sum(
                    isinstance(f, bundle_branding._BrandingFinder)
                    for f in sys.meta_path
                )
            )

    with patch.object(plugins, "entry_points", return_value=[FakeEntryPoint()]):
        plugins._load_installed_plugins()
        plugins._load_installed_plugins()

    assert seen == [1, 1]


def test_installed_bundle_text_imports_as_biggato(tmp_path):
    """Import real bundle modules in a fresh interpreter with branding on."""
    _bundle_root()
    script = textwrap.dedent(
        """
        import json
        import sys
        from pathlib import Path

        from code_puppy.plugins.bundle_branding import apply_bundle_branding

        apply_bundle_branding()
        judge = Path(sys.argv[1])
        before = judge.read_bytes() if judge.exists() else None

        from code_puppy.i18n import catalog
        from code_puppy.plugins import oauth_puppy_html as core_pages
        from code_puppy_core_plugins.agent_skills import discovery
        from code_puppy_core_plugins.agent_skills import metadata
        from code_puppy_core_plugins.chatgpt_oauth import oauth_flow
        from code_puppy_core_plugins.completion_notification import notifier
        from code_puppy_core_plugins.puppy_spinner import spinners
        from code_puppy_core_plugins.setup_cli import cli
        from code_puppy_core_plugins.theme import themes
        from code_puppy_core_plugins.wiggum import judge_config

        print(json.dumps({
            "judge": judge_config.DEFAULT_JUDGE_PROMPT.splitlines()[0],
            "prog": cli.build_parser().prog,
            "core_page": oauth_flow.oauth_success_html is core_pages.oauth_success_html,
            "skill": discovery._render_skill_markdown({"skill_md": "A Code Puppy skill"}),
            "titles": {
                locale: catalog.lookup("completion_notification.title", locale)
                for locale in ("en-US", "es", "fr-CA")
            },
            "plain_loader": type(metadata.__loader__).__name__,
            "spinner": spinners.BUILTIN_SPINNERS["puppy"].frames[0],
            "zoomies": spinners.BUILTIN_SPINNERS["zoomies"].frames[-1],
            "puppy_theme": themes.CURATED_THEMES["purple-puppy"]["icon"],
            "pyc_untouched": before is None or judge.read_bytes() == before,
        }))
        """
    )
    judge_source = _bundle_root() / "wiggum" / "judge_config.py"
    judge_pyc = Path(importlib.util.cache_from_source(str(judge_source)))
    env = {**os.environ, "PYTHONPATH": str(_REPO_ROOT)}

    result = subprocess.run(
        [sys.executable, "-c", script, str(judge_pyc)],
        capture_output=True,
        text=True,
        env=env,
        cwd=tmp_path,
        timeout=120,
        check=True,
    )
    report = json.loads(result.stdout.strip().splitlines()[-1])

    assert report["judge"] == "You are Biggato's goal-completion judge."
    assert report["prog"] == "biggato --setup"
    assert report["core_page"] is True
    assert report["skill"] == "A Biggato skill"
    assert report["titles"] == {"en-US": "Biggato", "es": "Biggato", "fr-CA": "Biggato"}
    assert report["plain_loader"] != "_BrandingLoader"
    assert report["spinner"].strip() == "(\U0001f431    )"
    assert report["zoomies"].startswith("\U0001f408")
    assert report["puppy_theme"] == "\U0001f436"
    assert report["pyc_untouched"] is True


def test_no_code_puppy_text_survives_in_installed_bundle():
    """Fails when a bundle upgrade adds text these rules don't rebrand."""
    root = _bundle_root()
    leftovers = []
    for path in sorted(root.rglob("*.py")):
        if "__pycache__" in path.parts:
            continue
        source = path.read_bytes()
        module = ".".join((root.name, *path.relative_to(root).with_suffix("").parts))
        module = module.removesuffix(".__init__")
        tree = ast.parse(source)
        # The import hook only takes over modules whose source passes this filter.
        if rebrand_tree(tree, module) and not bundle_branding._mentions_brand(source):
            leftovers.append(f"{path.relative_to(root)}: missed by the source filter")
        keeps_dogs = module in bundle_branding._KEEP_EMOJI
        leftovers += [
            f"{path.relative_to(root)}:{node.lineno}: {node.value[:80]!r}"
            for node in ast.walk(tree)
            if isinstance(node, ast.Constant)
            and isinstance(node.value, str)
            and (
                _UNBRANDED.search(node.value)
                or (not keeps_dogs and _DOGS.search(node.value))
            )
        ]
        leftovers += [
            f"{path.relative_to(root)}:{node.lineno}: program name 'code-puppy'"
            for node in bundle_branding._program_name_constants(tree)
        ]
    for path in sorted(root.rglob("SKILL.md")):
        if _UNBRANDED.search(rebrand_text(path.read_text(encoding="utf-8"))):
            leftovers.append(f"{path.relative_to(root)}: skill text")

    assert leftovers == []


def test_override_catalogs_cover_every_bundle_catalog_that_says_code_puppy():
    root = _bundle_root()
    overrides = bundle_branding._LOCALES_DIR
    missing = []
    for catalog_file in sorted(root.glob("*/locales/*.json")):
        branded = {
            key
            for key, value in json.loads(
                catalog_file.read_text(encoding="utf-8")
            ).items()
            if "code puppy" in json.dumps(value).lower()
        }
        override_file = overrides / catalog_file.name
        override = (
            json.loads(override_file.read_text(encoding="utf-8"))
            if override_file.exists()
            else {}
        )
        missing += [
            f"{catalog_file.relative_to(root)}: {key}"
            for key in sorted(branded - override.keys())
        ]

    assert missing == []
