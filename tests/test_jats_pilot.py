"""Authored fixtures for preserving notation and verifying an article-level license."""
import unittest

from sprut_search.source_http import SourceError
from sprut_search.source_jats import parse_passages


BY = "https://creativecommons.org/licenses/by/4.0/"
ZERO = "https://creativecommons.org/publicdomain/zero/1.0/"
NC = "https://creativecommons.org/licenses/by-nc/4.0/"


def link(url=BY, label="Creative Commons Attribution License"):
    return f'<ext-link ext-link-type="uri" xlink:href="{url}">{label}</ext-link>'


def parse(body="<p>The sample contained fifty markers.</p>", grant=None):
    if grant is None:
        grant = f'<license xlink:href="{BY}"/>'
    xml = f"""<article xmlns:xlink="http://www.w3.org/1999/xlink">
    <front><article-meta><article-id pub-id-type="pmcid">PMC10042</article-id>
    <title-group><article-title>Laboratory fixtures</article-title></title-group>
    <permissions><copyright-holder>Fixture authors</copyright-holder>{grant}</permissions>
    </article-meta></front><body><sec id="observations"><title>Results</title>
    {body}</sec></body></article>"""
    return parse_passages(xml.encode(), "PMC10042")


class PilotPassageTests(unittest.TestCase):
    def test_preserves_numerical_exponents_units_and_indices(self):
        body = ("<p>The factor was 10<sup>3</sup> and the flux 21 m<sup>−2</sup>. "
                "The compound was H<sub>2</sub>O and the variable x<sub>i</sub>.</p>")
        evidence, = parse(body)
        self.assertEqual(evidence["text"], "The factor was 10^(3) and the flux 21 m^(−2). "
                         "The compound was H_(2)O and the variable x_(i).")
        self.assertEqual(evidence["locator"], "sec#observations/p[1]")
        self.assertEqual(evidence["license"], "CC BY 4.0")

    def test_do_not_absorb_adjacent_digits_or_xrefs(self):
        body = ('<p>We recorded 10<sup>3</sup>5 and 20<sup><xref rid="r1">7</xref></sup>'
                ' units.<break/>Another plot gave 42<xref rid="r2">8</xref>.</p>')
        self.assertEqual(parse(body)[0]["text"], "We recorded 10^(3)5 and 20[ref: 7] units. "
                         "Another plot gave 42[ref: 8].")

    def test_skip_ambiguous_expressions_without_losing_the_next_locator(self):
        body = ('<p>An ambiguous factor is 10<sup>3<xref>2</xref></sup>.</p>'
                '<p>The formula is <inline-formula>10/0</inline-formula>.</p>'
                '<p>The number was <strike>400</strike> corrected to 4.</p>'
                '<p>The unambiguous measurement was fifteen units.</p>')
        evidence, = parse(body)
        self.assertEqual(evidence["locator"], "sec#observations/p[4]")

    def test_embedded_article_grant_and_attribution(self):
        grant = ("<license><license-p>This is an open access article distributed under the terms of the "
                 + link(BY.replace("https:", "http:")) + ".</license-p></license>")
        body = ("<p>The trial authors counted twelve sites.</p><fig><caption><p>FIGURE</p></caption></fig>"
                "<sec><permissions/><p>RESTRICTED_SECTION</p></sec>")
        evidence, = parse(body, grant)
        self.assertEqual((evidence["license"], evidence["license_url"]), ("CC BY 4.0", BY))
        self.assertIn("Fixture authors", evidence["attribution"])
        self.assertNotIn("FIGURE", repr(evidence))
        cc0 = "<license><license-p>This work is licensed under " + link(ZERO, "CC0 1.0") + ".</license-p></license>"
        self.assertEqual(parse(grant=cc0)[0]["license"], "CC0 1.0")

    def test_reject_restricted_ambiguous_or_irrelevant_grants(self):
        cases = [
            link(NC, "CC BY-NC 4.0"), link(BY, "CC BY-NC 4.0"),
            link(BY, "CC BY 3.0"), link(ZERO, "CC BY 4.0"),
            link("https://example.org/grant"), link(BY) + link(NC),
            "An example of a license we do not grant is " + link(BY),
            "This article is licensed under " + link(BY) + " only for teaching.",
            "Figure 3 is licensed under " + link(BY),
        ]
        for body in cases:
            with self.subTest(body=body), self.assertRaisesRegex(SourceError, "rights_unknown"):
                parse(grant="<license><license-p>" + body + "</license-p></license>")
        for grant in (f'<license xlink:href="{BY}"><license-p>' + link(NC) + '</license-p></license>',
                      f'<license license-type="CC BY-NC" xlink:href="{BY}"/>',
                      '<license><license-p specific-use="text-mining">' + link() + '</license-p></license>',
                      '<license><license-p>' + link() + '</license-p></license>'
                      '<license><license-p>' + link(ZERO, "CC0") + '</license-p></license>'):
            with self.subTest(grant=grant), self.assertRaisesRegex(SourceError, "rights_unknown"):
                parse(grant=grant)

    def test_explicit_grant_can_include_separate_metadata_repository(self):
        grant = (f'<license xlink:href="{BY}"><license-p>The article license is '
                 + link() + '. Metadata associated with this report is available at '
                 + link("https://example.org/data", "the data repository") + '.</license-p></license>')
        self.assertEqual(parse(grant=grant)[0]["license"], "CC BY 4.0")

    def test_explicit_parent_and_matching_href_cannot_override_conflicting_label(self):
        def grant(label):
            return f'<license href="{BY}"><license-p>{link(BY, label)}</license-p></license>'
        for label in ("CC BY-NC", "CC BY 3.0", "CC0 1.0", BY.replace("4.0", "3.0"),
                      "Creative Commons Attribution-NonCommercial 4.0 International License"):
            with self.subTest(label=label), self.assertRaisesRegex(SourceError, "rights_unknown"):
                parse(grant=grant(label))
        for label in ("CC BY", "CC BY 4.0", "here", BY, "Creative Commons License",
                      "Creative Commons Attribution 4.0 International License (CC BY 4.0)"):
            with self.subTest(label=label):
                self.assertEqual(parse(grant=grant(label))[0]["license_url"], BY)
