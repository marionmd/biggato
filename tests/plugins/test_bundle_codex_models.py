"""Biggato's extra ChatGPT sign-in models in the external core-plugins bundle."""

from types import SimpleNamespace

from code_puppy.plugins.bundle_codex_models import (
    EXTRA_CODEX_MODELS,
    add_to_default_models,
    add_to_supplemental_models,
    with_extra_models,
)


def test_extras_follow_the_bundle_list_without_duplicates():
    assert with_extra_models(["gpt-6-sol", "gpt-6.2-sol"]) == [
        "gpt-6-sol",
        "gpt-6.2-sol",
        "gpt-6.3-astra",
        "gpt-6.2-astra",
    ]


def test_patches_are_idempotent():
    module = SimpleNamespace(
        SUPPLEMENTAL_CODEX_MODELS=("gpt-6-sol",), DEFAULT_CODEX_MODELS=["gpt-6-sol"]
    )
    for _ in range(2):
        add_to_supplemental_models(module)
        add_to_default_models(module)

    assert module.SUPPLEMENTAL_CODEX_MODELS == ("gpt-6-sol", *EXTRA_CODEX_MODELS)
    assert module.DEFAULT_CODEX_MODELS == ["gpt-6-sol", *EXTRA_CODEX_MODELS]


def test_installed_bundle_lists_the_extras():
    # conftest installs the bundle hook at import, as startup does.
    from code_puppy_core_plugins.chatgpt_oauth import model_catalog, utils

    for name in EXTRA_CODEX_MODELS:
        assert name in model_catalog.SUPPLEMENTAL_CODEX_MODELS
        assert name in utils.DEFAULT_CODEX_MODELS


def test_sign_in_registers_the_extras_next_to_the_live_catalog():
    from code_puppy_core_plugins.chatgpt_oauth.model_catalog import (
        CodexModelInfo,
        supplement_model_catalog,
    )

    live = [
        CodexModelInfo(name="gpt-6-astra", context_length=250_000),
        CodexModelInfo(name="gpt-6.2-sol", context_length=240_000),
    ]
    entries = supplement_model_catalog(live)
    models = {entry.name: entry for entry in entries}

    assert set(EXTRA_CODEX_MODELS) <= set(models)
    assert len(entries) == len(models), "no model is listed twice"
    # A model the live catalog already lists keeps its metadata.
    assert models["gpt-6.2-sol"].context_length == 240_000
