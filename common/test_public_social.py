"""Public social links are local HTML only, isolated from healthcare portals."""
from html.parser import HTMLParser

from django.contrib.auth.models import AnonymousUser
from django.template.loader import render_to_string
from django.test import RequestFactory, TestCase, override_settings
from django.urls import reverse


FACEBOOK = "https://www.facebook.com/profile.php?id=61597753061818"
INSTAGRAM = "https://www.instagram.com/carnetnumerique.cm/"
SOCIAL_URLS = {FACEBOOK, INSTAGRAM}


class SocialMarkup(HTMLParser):
    def __init__(self, html):
        super().__init__()
        self.links = []
        self.third_party_resources = []
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "a" and attrs.get("href") in SOCIAL_URLS:
            self.links.append(attrs)
        # The public integration must never create tracking/embedded resources.
        for attr in ("src", "href"):
            value = attrs.get(attr, "")
            if tag != "a" and any(host in value.lower() for host in
                                  ("facebook.com", "facebook.net", "instagram.com")):
                self.third_party_resources.append(value)


@override_settings(SECURE_SSL_REDIRECT=False, SECURE_HSTS_SECONDS=0)
class PublicSocialTests(TestCase):
    def assert_public_social(self, response):
        self.assertEqual(response.status_code, 200)
        html = response.content.decode()
        markup = SocialMarkup(html)
        self.assertEqual({a["href"] for a in markup.links}, SOCIAL_URLS)
        self.assertEqual(len(markup.links), 2)
        for link in markup.links:
            self.assertEqual(link["target"], "_blank")
            self.assertEqual(set(link["rel"].split()), {"noopener", "noreferrer"})
            self.assertEqual(link["referrerpolicy"], "no-referrer")
            self.assertTrue(link["aria-label"])
        self.assertEqual(markup.third_party_resources, [])
        self.assertNotIn("fbq(", html)
        self.assertNotIn("connect.facebook.net", html)

    def test_language_chooser_shows_bilingual_links_without_selecting_language(self):
        response = self.client.get(reverse("language_select"))
        self.assert_public_social(response)
        self.assertContains(response, "Follow us")
        self.assertContains(response, "Suivez-nous")

    def test_public_information_pages_localize_links(self):
        for language, label in (("en", "Follow us"), ("fr", "Suivez-nous")):
            self.client.cookies["django_language"] = language
            for name in ("landing", "about", "contact"):
                with self.subTest(language=language, page=name):
                    response = self.client.get(reverse(name))
                    self.assert_public_social(response)
                    self.assertContains(response, label)
                    if name == "contact":
                        text = ("Never share patient records" if language == "en"
                                else "N’y partagez jamais de dossiers patients")
                        self.assertContains(response, text)

    def test_login_and_protected_base_layouts_do_not_render_social_links(self):
        self.client.cookies["django_language"] = "en"
        for name in ("owner_login", "staff_personnel", "admin_portal:login"):
            with self.subTest(page=name):
                response = self.client.get(reverse(name))
                self.assertEqual(response.status_code, 200)
                self.assertEqual(SocialMarkup(response.content.decode()).links, [])
        request = RequestFactory().get("/private/")
        request.user = AnonymousUser()
        for template in ("base.html", "portal_base.html", "patient_portal/base.html",
                         "admin_portal/base.html"):
            with self.subTest(template=template):
                html = render_to_string(template, request=request)
                self.assertEqual(SocialMarkup(html).links, [])
                self.assertEqual(SocialMarkup(html).third_party_resources, [])
