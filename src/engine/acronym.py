"""Reverse-acronym parser with unique sequential word-prefix alignment."""
from __future__ import annotations

import re
from .models import AttackParse

_VALID_MESSAGE = re.compile(r"^\s*(.*?)\s*=\s*(.*?)\s*$", re.DOTALL)


def normalize_target(value: str) -> str:
    """Keep Unicode letters and digits; discard whitespace and punctuation."""
    return "".join(ch.upper() for ch in value if ch.isalnum())


def _words(value: str) -> list[str]:
    return re.findall(r"[^\W_]+", value, flags=re.UNICODE)


def _leading_uppercase_run(word: str) -> int:
    count = 0
    for char in word:
        if char.isalpha() and char.isupper():
            count += 1
        else:
            break
    return count


def validate_expansion(shorthand: str, expansion: str) -> AttackParse:
    target = normalize_target(shorthand)
    words = _words(expansion)
    normalized = [normalize_target(word) for word in words]
    if not target:
        return AttackParse(shorthand, expansion, target, "", False, 0, 0,
                           error="Empty shorthand.")
    if not words or any(not word for word in normalized):
        return AttackParse(shorthand, expansion, target, "".join(normalized), False,
                           0, len(target), error="Expansion must contain words.")

    # Consecutive leading capitals explicitly mark multi-letter consumption:
    # EXistential consumes EX; ordinary Titlecase words consume one initial.
    # This mode is only activated when every word is title-initialized and at
    # least one word has a multi-character uppercase prefix.
    runs = [_leading_uppercase_run(word) for word in words]
    title_marked = (
        all(run >= 1 for run in runs)
        and any(run > 1 for run in runs)
        and not all(word.isupper() for word in words)
    )
    if title_marked:
        pos = 0
        alignment: list[tuple[str, str]] = []
        for original, word, count in zip(words, normalized, runs, strict=True):
            chunk = word[:count]
            if target[pos:pos + count] != chunk:
                return AttackParse(shorthand, expansion, target, "".join(normalized),
                                   False, pos, len(target), alignment,
                                   f"{original!r} does not match the next {count} required character(s).")
            alignment.append((original, target[pos:pos + count]))
            pos += count
        valid = pos == len(target)
        return AttackParse(shorthand, expansion, target, "".join(normalized), valid,
                           pos, len(target), alignment,
                           None if valid else f"Expansion consumed {pos}/{len(target)} characters.")

    # Otherwise find every possible segmentation. Each word consumes a
    # non-empty prefix, and those prefixes concatenate to the target.
    solutions: list[list[tuple[str, str]]] = []

    def search(index: int, pos: int, path: list[tuple[str, str]]) -> None:
        if len(solutions) > 1:
            return
        if index == len(normalized):
            if pos == len(target):
                solutions.append(path.copy())
            return
        word = normalized[index]
        max_take = min(len(word), len(target) - pos)
        take = 0
        while take < max_take and word[take] == target[pos + take]:
            take += 1
            search(index + 1, pos + take,
                   path + [(words[index], target[pos:pos + take])])

    search(0, 0, [])
    if len(solutions) == 1:
        alignment = solutions[0]
        return AttackParse(shorthand, expansion, target, "".join(normalized), True,
                           len(target), len(target), alignment)
    if len(solutions) > 1:
        return AttackParse(shorthand, expansion, target, "".join(normalized), False,
                           len(target), len(target), error="Ambiguous alignment; capitalize the consumed prefix of each word.")
    return AttackParse(shorthand, expansion, target, "".join(normalized), False,
                       0, len(target), error="Words cannot consume the shorthand in order.")


def parse_attack(content: str) -> AttackParse | None:
    match = _VALID_MESSAGE.match(content)
    if not match:
        return None
    return validate_expansion(match.group(1), match.group(2))
