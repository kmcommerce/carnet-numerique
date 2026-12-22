from django import template
from django.utils.translation import get_language
from common.translations import TRANSLATIONS

register = template.Library()


@register.simple_tag
def tr(key, default=""):
    lang = (get_language() or "en").split("-")[0]
    table = TRANSLATIONS.get(lang, {})
    return table.get(key) or TRANSLATIONS.get("en", {}).get(key) or default or key


@register.simple_tag
def tr_choice(group, value, default=""):
    from common.i18n import tr_choice as _tr_choice
    return _tr_choice(group, value, default=default)
