from django.test import SimpleTestCase
from common.translations import UI_TRANSLATIONS, SMS_TRANSLATIONS, TRANSLATIONS

SAMPLE_CODE = "123456"


class TranslationStructureTests(SimpleTestCase):
    def test_ui_and_sms_sections_disjoint(self):
        for lang in ("en", "fr"):
            ui = set(UI_TRANSLATIONS[lang])
            sms = set(SMS_TRANSLATIONS[lang])
            self.assertFalse(ui & sms, f"overlap in {lang}: {ui & sms}")
            self.assertEqual(set(TRANSLATIONS[lang]), ui | sms)

    def test_en_fr_parity(self):
        en, fr = set(TRANSLATIONS["en"]), set(TRANSLATIONS["fr"])
        self.assertEqual(en - fr, set())
        self.assertEqual(fr - en, set())

    def test_french_ui_keeps_accents(self):
        joined = " ".join(UI_TRANSLATIONS["fr"].values())
        self.assertTrue(any(ch in joined for ch in "àâäéèêëîïôöùûüç"))


class SmsTemplateTests(SimpleTestCase):
    def test_sms_templates_strict_ascii(self):
        for lang, table in SMS_TRANSLATIONS.items():
            for key, text in table.items():
                with self.subTest(lang=lang, key=key):
                    self.assertTrue(all(ord(ch) < 128 for ch in text),
                                    f"non-ASCII in {lang}:{key}: {text!r}")
                    for bad in ("\u2018", "\u2019", "\u201c", "\u201d"):
                        self.assertNotIn(bad, text)

    def test_sms_templates_under_160_after_code(self):
        for lang, table in SMS_TRANSLATIONS.items():
            for key, text in table.items():
                with self.subTest(lang=lang, key=key):
                    rendered = text % {"code": SAMPLE_CODE}
                    self.assertIn(SAMPLE_CODE, rendered)
                    self.assertLessEqual(len(rendered), 160,
                                         f"{lang}:{key} length {len(rendered)} > 160")
