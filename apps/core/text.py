"""Matn yordamchilari."""


def search_term(q) -> str:
    """Odam qidiruvi uchun so'rov: bo'shliqlar va boshidagi `@` olib tashlanadi (loginni `@ali` ko'rinishida yozish odat)."""
    return (q or '').strip().lstrip('@').strip()
