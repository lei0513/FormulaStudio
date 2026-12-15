import unittest
from app.converters.core import latex_to_mathml,latex_to_omml,parse,NS
from office_support import requires_office

@requires_office
class EditorSlotTests(unittest.TestCase):
    def test_empty_slots_export_as_visible_squares_without_losing_structure(self):
        source=r'\begin{pmatrix}\placeholder{}&\placeholder{}\\\placeholder{}&a\end{pmatrix}'
        root=parse(latex_to_mathml(source));ns={'m':'http://www.w3.org/1998/Math/MathML'}
        self.assertEqual(len(root.findall('.//m:mtable/m:mtr',ns)),2)
        self.assertEqual(''.join(root.itertext()).count('◻'),3)
        root=parse(latex_to_omml(source))
        self.assertEqual(len(root.findall('.//m:m/m:mr',NS)),2)
        self.assertEqual(''.join(root.itertext()).count('◻'),3)
        self.assertIn('a',''.join(root.itertext()))

    def test_slots_in_fractions_and_limits_are_visible(self):
        for source in [r'\frac{\placeholder{}}{2}',r'\int_{\placeholder{}}^b',r'x^{\placeholder{}}']:
            with self.subTest(source=source):
                self.assertIn('◻',''.join(parse(latex_to_omml(source)).itertext()))
