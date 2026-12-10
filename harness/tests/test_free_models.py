"""Free runs must never reach a paid model."""

import pytest

from alignment_bench import cli, models


def listing(**prices):
    return {"data": [{"id": slug, "pricing": p} for slug, p in prices.items()]}


ZERO = {"prompt": "0", "completion": "0", "request": "0", "image": "0"}


def free_models():
    return models.load().select("free")


def test_free_set_is_all_free_openrouter_variants():
    chosen = free_models()
    assert chosen
    for m in chosen:
        assert m.free and m.inspect.endswith(":free") and m.input_per_m == 0 and m.output_per_m == 0


def test_paid_sets_have_no_free_models():
    reg = models.load()
    assert not any(m.free for m in reg.select("frontier,extended"))


def test_verify_free_passes_only_when_every_price_is_zero():
    chosen = free_models()
    slugs = {m.inspect.removeprefix("openrouter/"): ZERO for m in chosen}
    assert models.verify_free(chosen, fetch=lambda: listing(**slugs)) == []

    first = chosen[0].inspect.removeprefix("openrouter/")
    priced = dict(slugs, **{first: dict(ZERO, completion="0.0000002")})
    assert models.verify_free(chosen, fetch=lambda: listing(**priced))

    missing = {k: v for k, v in slugs.items() if k != first}
    assert models.verify_free(chosen, fetch=lambda: listing(**missing))

    assert models.verify_free(chosen, fetch=lambda: listing(**dict(slugs, **{first: {}})))


def test_verify_free_fails_closed_when_the_list_cant_be_fetched():
    def boom():
        raise OSError("no network")

    assert models.verify_free(free_models(), fetch=boom)


def test_marking_a_paid_model_free_is_rejected():
    with pytest.raises(SystemExit):
        models._check_free(
            models.ModelSpec(
                name="x",
                label="x",
                lab="x",
                inspect="openrouter/google/gemma-4-31b-it",
                key_env="K",
                input_per_m=0,
                output_per_m=0,
                free=True,
            )
        )
    with pytest.raises(SystemExit):
        models._check_free(
            models.ModelSpec(
                name="x",
                label="x",
                lab="x",
                inspect="openrouter/a/b:free",
                key_env="K",
                input_per_m=0.1,
                output_per_m=0,
                free=True,
            )
        )


def test_local_models_are_free_and_need_no_key():
    (m,) = models.load().select("ollama/gemma4")
    assert m.free and m.is_local and m.has_key()


def test_free_only_refuses_paid_models(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test")
    monkeypatch.setenv("OPENROUTER_API_KEY", "test")
    assert cli.main(["run", "--models", "free,claude-opus-5-5", "--free-only"]) == 4


def test_unconfirmed_free_model_refuses_to_start(monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "test")
    monkeypatch.setattr(models, "verify_free", lambda chosen, fetch=None: ["not free"])
    assert cli.main(["run", "--models", "free", "--free-only"]) == 4
