from django.utils.translation import get_language
from common.translations import TRANSLATIONS


def t(key, **kwargs):
    lang = (get_language() or "en").split("-")[0]
    s = TRANSLATIONS.get(lang, {}).get(key) or TRANSLATIONS["en"].get(key) or key
    if kwargs:
        try:
            s = s % kwargs
        except Exception:
            pass
    return s


def tr_choice(group, value, default=""):
    key = f"choice.{group}.{value}"
    lang = (get_language() or "en").split("-")[0]
    table = TRANSLATIONS.get(lang, {})
    return table.get(key) or TRANSLATIONS.get("en", {}).get(key) or default or str(value)
