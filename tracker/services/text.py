"""Text helpers for accent-insensitive search (pure Python, no Django)."""
import re
import unicodedata


def strip_accents(text: str) -> str:
    """'Ức gà' -> 'uc ga': lower-case, remove Vietnamese diacritics, map đ to d."""
    text = (text or '').lower().replace('đ', 'd')
    decomposed = unicodedata.normalize('NFD', text)
    return ''.join(c for c in decomposed if unicodedata.category(c) != 'Mn')


def _tokens(text: str) -> list:
    return [t for t in re.split(r'[^a-z0-9]+', strip_accents(text)) if t]


def search_key(*parts: str) -> str:
    """Searchable string for a food: accent-free words separated by single spaces,
    with a space at both ends (so ' com ' can match a whole word)."""
    return ' ' + ' '.join(_tokens(' '.join(p for p in parts if p))) + ' '


def search_words(query: str) -> list:
    """Split a user query into accent-free words; every word must match."""
    return _tokens(query)


def needle(word: str) -> str:
    """Substring to look for in a search key. Words of 3 letters or fewer must match
    a whole word ('com' = cơm, not 'commercially'); longer words match a word prefix."""
    return f' {word} ' if len(word) <= 3 else f' {word}'
