"""Biggato branding for text the external core-plugins bundle shows.

The ``code-puppy-core-plugins`` bundle still says Code Puppy in its messages,
help text, prompts and skills, shows a puppy where Biggato shows a cat (the
status-bar spinner, message prefixes), and some hints name the upstream
``code-puppy`` command and package. Most of that text is a literal inside a
function body, so an import hook rewrites the string constants of bundle
modules as they load. Comments, names and the installed files stay as they
are, and nothing outside the bundle's own source is touched, so the user's
text is never rewritten.

Text that isn't a Python literal gets a small patch after its module loads: the
OAuth callback pages, skill markdown and the completion-notification catalog.
The same seam adds Biggato's extra ChatGPT models (``bundle_codex_models``).
"""

from __future__ import annotations

import ast
import functools
import hashlib
import importlib.abc
import importlib.machinery
import logging
import marshal
import re
import sys
from pathlib import Path
from types import CodeType, ModuleType
from typing import Callable

from code_puppy.atomic_io import atomic_write_bytes
from code_puppy.plugins.bundle_codex_models import (
    add_to_default_models,
    add_to_supplemental_models,
)

logger = logging.getLogger(__name__)

BUNDLE_PACKAGE = "code_puppy_core_plugins"
BIGGATO_REPOSITORY = "https://github.com/marionmd/biggato"

_PHRASE = re.compile(r"code puppy", re.IGNORECASE)
# ``code-puppy`` followed by a flag is a command line, as in
# ``code-puppy --setup`` or ``code-puppy -p``; the bare word is the agent ID.
_COMMAND = re.compile(r"(?<![\w./-])code-puppy(?= -)")
_RESTART = re.compile(r"\bRestart code-puppy\b")
# Biggato isn't on PyPI, so extras come from the documented uv tool install.
_PIP_EXTRA = re.compile(r"pip install 'code-puppy\[([\w,-]+)\]'")
_PIP_EXTRA_REPLACEMENT = (
    rf"uv tool install --reinstall 'biggato[\1] @ git+{BIGGATO_REPOSITORY}'"
)

_DOG_FACE, _CAT_FACE = "\U0001f436", "\U0001f431"
_DOG, _CAT = "\U0001f415", "\U0001f408"  # side views, as in the zoomies spinner
_EMOJI = str.maketrans({_DOG_FACE: _CAT_FACE, _DOG: _CAT})
# The "Purple Puppy" theme is named after its dog, so it keeps it.
_KEEP_EMOJI = frozenset({f"{BUNDLE_PACKAGE}.theme.themes"})

# Whole constants replaced only on an exact match.
_EXACT = {
    "https://github.com/mpfaffenberger/code_puppy": BIGGATO_REPOSITORY,
    "full-speed dog, dust trailing": "full-speed cat, dust trailing",
    f"{_DOG_FACE} Woof! sending prompt: ": f"{_CAT_FACE} Meow! sending prompt: ",
}

# ``"code-puppy"`` arguments that name the program rather than the agent:
# (function name, positional index or keyword name).
_PROGRAM_NAME_ARGS = frozenset(
    {
        ("which", 0),  # shutil.which: the command on PATH
        ("version", 0),  # importlib.metadata.version: the distribution
        ("Implementation", "name"),  # ACP agent info
        ("configure", "service_name"),  # logfire.configure
    }
)

# Matched against lowercased source bytes, so escapes are spelled ``\u0001f436``.
_TRIGGERS = (
    b"code puppy",
    b"code-puppy",
    b"mpfaffenberger/code_puppy",
    _DOG_FACE.encode(),
    _DOG.encode(),
    b"\\u0001f436",
    b"\\u0001f415",
)

_LOCALES_DIR = Path(__file__).with_name("bundle_branding_locales")
_CACHE_SUBDIR = "bundle_branding"


def _mentions_brand(source: bytes) -> bool:
    lowered = source.lower()
    return any(trigger in lowered for trigger in _TRIGGERS)


def rebrand_text(text: str, *, emoji: bool = True) -> str:
    """Return *text* with the bundle's Code Puppy wording made Biggato."""
    text = _PIP_EXTRA.sub(_PIP_EXTRA_REPLACEMENT, text)
    text = _COMMAND.sub("biggato", text)
    text = _RESTART.sub("Restart Biggato", text)
    text = _PHRASE.sub("Biggato", text)
    return text.translate(_EMOJI) if emoji else text


def _call_name(func: ast.expr) -> str | None:
    if isinstance(func, ast.Name):
        return func.id
    if isinstance(func, ast.Attribute):
        return func.attr
    return None


def _program_name_constants(tree: ast.AST) -> list[ast.Constant]:
    found = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        name = _call_name(node.func)
        candidates = [
            arg
            for index, arg in enumerate(node.args)
            if (name, index) in _PROGRAM_NAME_ARGS
        ]
        candidates += [
            keyword.value
            for keyword in node.keywords
            if (name, keyword.arg) in _PROGRAM_NAME_ARGS
        ]
        found += [
            arg
            for arg in candidates
            if isinstance(arg, ast.Constant) and arg.value == "code-puppy"
        ]
    return found


def rebrand_tree(tree: ast.AST, module: str = "") -> bool:
    """Rebrand the string constants of parsed *module* in place.

    Only constant values change, so line numbers and tracebacks still match
    the installed file. Returns whether anything changed.
    """
    changed = False
    for node in _program_name_constants(tree):
        node.value = "biggato"
        changed = True
    emoji = module not in _KEEP_EMOJI
    for node in ast.walk(tree):
        if not (isinstance(node, ast.Constant) and isinstance(node.value, str)):
            continue
        new = _EXACT.get(node.value) or rebrand_text(node.value, emoji=emoji)
        if new != node.value:
            node.value = new
            changed = True
    return changed


def _use_core_oauth_pages(module: ModuleType) -> None:
    # The bundle's sign-in flows bind these at import with
    # ``from ..oauth_puppy_html import ...``, which runs right after this.
    from code_puppy.plugins.oauth_puppy_html import (
        oauth_failure_html,
        oauth_success_html,
    )

    module.oauth_success_html = oauth_success_html
    module.oauth_failure_html = oauth_failure_html


def _rebrand_skill_markdown(module: ModuleType) -> None:
    render = module._render_skill_markdown

    @functools.wraps(render)
    def render_branded(entry):
        return rebrand_text(render(entry))

    module._render_skill_markdown = render_branded


def _override_notification_catalog(module: ModuleType) -> None:
    # The notifier registers its own catalogs on import; later dirs win.
    from code_puppy.i18n import add_catalog_dir

    add_catalog_dir(str(_LOCALES_DIR))


_AFTER_IMPORT: dict[str, Callable[[ModuleType], None]] = {
    f"{BUNDLE_PACKAGE}.oauth_puppy_html": _use_core_oauth_pages,
    f"{BUNDLE_PACKAGE}.agent_skills.discovery": _rebrand_skill_markdown,
    f"{BUNDLE_PACKAGE}.completion_notification.notifier": (
        _override_notification_catalog
    ),
    # Not branding: model lists, patched here because it's the bundle's seam.
    f"{BUNDLE_PACKAGE}.chatgpt_oauth.model_catalog": add_to_supplemental_models,
    f"{BUNDLE_PACKAGE}.chatgpt_oauth.utils": add_to_default_models,
}


def _after_import(module: ModuleType) -> None:
    patch = _AFTER_IMPORT.get(module.__name__)
    if patch is None:
        return
    try:
        patch(module)
    except MemoryError:
        raise
    except Exception as exc:  # noqa: BLE001 - branding must never block a plugin
        logger.debug("Bundle module %s not rebranded: %s", module.__name__, exc)


@functools.cache
def _rules_digest() -> bytes:
    # Editing these rules changes the digest, which invalidates cached code.
    return hashlib.sha256(Path(__file__).read_bytes()).digest()


def _cache_key(source: bytes, path: str) -> bytes:
    # The path is part of the key because compiled code records it.
    digest = hashlib.sha256(_rules_digest())
    digest.update(f"{sys.flags.optimize}\0{path}\0".encode())
    digest.update(source)
    return digest.digest()


def _cache_path(fullname: str) -> Path:
    from code_puppy.config import CACHE_DIR

    tag = sys.implementation.cache_tag
    return Path(CACHE_DIR) / _CACHE_SUBDIR / f"{fullname}.{tag}.bin"


def _read_cached_code(fullname: str, key: bytes) -> CodeType | bool | None:
    """Return cached code, ``False`` for "nothing to rebrand", or ``None``."""
    try:
        data = _cache_path(fullname).read_bytes()
    except OSError:
        return None
    if data[: len(key)] != key:
        return None
    if len(data) == len(key):
        return False
    try:
        code = marshal.loads(data[len(key) :])
    except (EOFError, TypeError, ValueError):
        return None
    return code if isinstance(code, CodeType) else None


def _write_cached_code(fullname: str, key: bytes, code: CodeType | None) -> None:
    payload = key if code is None else key + marshal.dumps(code)
    try:
        atomic_write_bytes(str(_cache_path(fullname)), payload)
    except OSError as exc:
        logger.debug("Rebranded %s not cached: %s", fullname, exc)


class _BrandingLoader(importlib.machinery.SourceFileLoader):
    """Compile a bundle module from its source with the branding applied.

    Rebranded code is cached under Biggato's cache dir, never ``__pycache__``,
    so the installed bytecode stays the bundle's own.
    """

    def get_code(self, fullname):
        path = self.get_filename(fullname)
        try:
            source = self.get_data(path)
        except OSError:
            return super().get_code(fullname)
        if not _mentions_brand(source):
            return super().get_code(fullname)
        key = _cache_key(source, path)
        cached = _read_cached_code(fullname, key)
        if cached is not None:
            return cached or super().get_code(fullname)
        try:
            tree = ast.parse(source, filename=path)
            changed = rebrand_tree(tree, fullname)
            code = compile(tree, path, "exec", dont_inherit=True) if changed else None
        except MemoryError:
            raise
        except Exception as exc:  # noqa: BLE001 - fall back to the bundle's text
            logger.debug("Bundle module %s not rebranded: %s", fullname, exc)
            return super().get_code(fullname)
        _write_cached_code(fullname, key, code)
        return code or super().get_code(fullname)

    def exec_module(self, module):
        super().exec_module(module)
        _after_import(module)


class _BrandingFinder(importlib.abc.MetaPathFinder):
    """Route bundle modules that need branding through :class:`_BrandingLoader`.

    Every other module keeps the loader it would have had, including a
    subclass installed by an import hook such as beartype's.
    """

    def find_spec(self, fullname, path=None, target=None):
        if fullname != BUNDLE_PACKAGE and not fullname.startswith(f"{BUNDLE_PACKAGE}."):
            return None
        spec = importlib.machinery.PathFinder.find_spec(fullname, path, target)
        loader = getattr(spec, "loader", None)
        if not isinstance(loader, importlib.machinery.SourceFileLoader):
            return None
        if fullname not in _AFTER_IMPORT:
            try:
                source = loader.get_data(loader.path)
            except OSError:
                return None
            if not _mentions_brand(source):
                return None
        spec.loader = _BrandingLoader(loader.name, loader.path)
        return spec


def apply_bundle_branding() -> None:
    """Rebrand the bundle's modules as they import.

    Must run before the bundle's plugins import. Safe to call more than once.
    """
    if any(isinstance(finder, _BrandingFinder) for finder in sys.meta_path):
        return
    sys.meta_path.insert(0, _BrandingFinder())
    for name in _AFTER_IMPORT:
        module = sys.modules.get(name)
        if module is not None:
            _after_import(module)
