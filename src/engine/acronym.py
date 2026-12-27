"""Reverse-acronym parser and strict sequential alignment."""
from __future__ import annotations
import re
from .models import AttackParse

_VALID_MESSAGE = re.compile(r"^\s*(.*?)\s*=\s*(.*?)\s*$", re.DOTALL)


def normalize_target(value: str) -> str:
    return "".join(ch.upper() for ch in value if ch.isalnum())


def _words(value: str) -> list[str]:
    return re.findall(r"[^\W_]+", value, flags=re.UNICODE)


def validate_expansion(shorthand: str, expansion: str) -> AttackParse:
    target = normalize_target(shorthand)
    words = _words(expansion)
    normalized_words = [normalize_target(word) for word in words]
    if not target:
        return AttackParse(shorthand, expansion, target, "", False, 0, 0, error="Empty shorthand.")
    if not words:
        return AttackParse(shorthand, expansion, target, "", False, 0, len(target), error="Empty expansion.")

    pos = 0
    alignment: list[tuple[str, str]] = []
    for original, word in zip(words, normalized_words, strict=True):
        if not word:
            return AttackParse(shorthand, expansion, target, "".join(normalized_words),
                               False, pos, len(target), alignment, "Expansion contains an empty word.")
        # Digits are literal: a digit in the shorthand must be consumed by the
        # corresponding digit at the beginning of an expansion word.
        consumed = 0
        while consumed < len(word) and pos < len(target) and word[consumed] == target[pos]:
            consumed += 1
            pos += 1
        if consumed == 0:
            return AttackParse(shorthand, expansion, target, "".join(normalized_words),
                               False, pos, len(target), alignment,
                               f"{original!r} does not begin with the next required character.")
        alignment.append((original, target[pos-consumed:pos]))

    valid = pos == len(target)
    return AttackParse(shorthand, expansion, target, "".join(normalized_words),
                       valid, pos, len(target), alignment,
                       None if valid else f"Expansion consumed {pos}/{len(target)} characters.")


def parse_attack(content: str) -> AttackParse | None:
    match = _VALID_MESSAGE.match(content)
    if not match:
        return None
    return validate_expansion(match.group(1), match.group(2))
