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
