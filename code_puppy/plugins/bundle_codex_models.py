"""ChatGPT sign-in models Biggato adds to the external core-plugins bundle.

The bundle's ``chatgpt_oauth`` plugin registers the models OpenAI's Codex
``/models`` catalog returns, plus its own short list of extras
(``SUPPLEMENTAL_CODEX_MODELS``). The catalog hides models newer than the Codex
version the plugin reports, so newly released models would never appear and
signing in again would drop any added by hand. Biggato adds them to the
bundle's extras as its modules load (see ``bundle_branding._AFTER_IMPORT``).
Listing a model is not an entitlement check: OpenAI still decides whether an
account can use it.
"""

from __future__ import annotations

from types import ModuleType
from typing import Iterable

# Newest first. Each was checked against a ChatGPT sign-in before it was added;
# drop one once the bundle's own extras or the live catalog carry it.
EXTRA_CODEX_MODELS = ("gpt-6.3-astra", "gpt-6.2-astra", "gpt-6.2-sol")


def with_extra_models(names: Iterable[str]) -> list[str]:
    """Return *names* followed by the extras they don't already include."""
    names = list(names)
    return names + [name for name in EXTRA_CODEX_MODELS if name not in names]


def add_to_supplemental_models(module: ModuleType) -> None:
    # ``supplement_model_catalog`` reads this at sign-in, so it registers the
    # extras alongside the live catalog; ``utils`` also copies it at import.
    module.SUPPLEMENTAL_CODEX_MODELS = tuple(
        with_extra_models(module.SUPPLEMENTAL_CODEX_MODELS)
    )


def add_to_default_models(module: ModuleType) -> None:
    # The list registered when the live catalog can't be reached.
    module.DEFAULT_CODEX_MODELS = with_extra_models(module.DEFAULT_CODEX_MODELS)
