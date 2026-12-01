import secrets
import string
from collections.abc import Callable

BASE62 = string.digits + string.ascii_uppercase + string.ascii_lowercase


class ShortCodeGenerationError(RuntimeError):
    pass


def generate(length: int) -> str:
    return "".join(secrets.choice(BASE62) for _ in range(length))


def generate_unique(exists: Callable[[str], bool], length: int, max_retries: int) -> str:
    for _ in range(max_retries):
        code = generate(length)
        if not exists(code):
            return code
    raise ShortCodeGenerationError("Failed to generate a unique code")
