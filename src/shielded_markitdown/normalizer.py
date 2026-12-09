import re
import unicodedata

_INVISIBLE_CHARACTERS = re.compile(
    "[\u200b-\u200f\u202a-\u202e\ufeff\U000e0000-\U000e007f]"
)


def normalize_markdown(text: str) -> str:
    normalized = unicodedata.normalize("NFKC", text)
    return _INVISIBLE_CHARACTERS.sub("", normalized)
