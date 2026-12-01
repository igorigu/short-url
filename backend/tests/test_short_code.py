import pytest

from app.short_code import BASE62, ShortCodeGenerationError, generate, generate_unique


@pytest.mark.parametrize("length", [1, 5, 8, 12])
def test_generate_has_length_and_base62_chars(length):
    code = generate(length)
    assert len(code) == length
    assert set(code) <= set(BASE62)


def test_generate_unique_returns_first_free_code():
    calls = []

    def exists(code):
        calls.append(code)
        return False

    code = generate_unique(exists, 8, 3)
    assert len(code) == 8
    assert calls == [code]


def test_generate_unique_succeeds_on_last_attempt():
    answers = iter([True, True, False])
    code = generate_unique(lambda _: next(answers), 8, 3)
    assert len(code) == 8


def test_generate_unique_raises_after_max_retries():
    calls = []

    def exists(code):
        calls.append(code)
        return True

    with pytest.raises(ShortCodeGenerationError):
        generate_unique(exists, 8, 3)
    assert len(calls) == 3
