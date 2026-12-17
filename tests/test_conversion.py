import tempfile
import unittest
from pathlib import Path
from app.converters.core import latex_to_omml, omml_to_latex,latex_to_mathml
from app.word_export import export_docx
from docx_helpers import extract_docx
from office_support import requires_office

@requires_office
class ConversionTests(unittest.TestCase):
    def test_fraction_structure_and_roundtrip(self):
        xml = latex_to_omml(r'\frac{a}{b}')
        self.assertIn('<m:f>', xml)
        self.assertEqual(omml_to_latex(xml), r'\frac{a}{b}')
    def test_superscript(self):
        self.assertIn('sSup', latex_to_omml('x^{2}'))
    def test_docx_real_formula(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)/'公式.docx'
            export_docx([r'\frac{a}{b}', 'x^{2}'], p)
            self.assertEqual(len(extract_docx(p)), 2)
            self.assertEqual(extract_docx(p)[0]['latex'], r'\frac{a}{b}')
    def test_empty_rejected(self):
        with self.assertRaises(ValueError): latex_to_omml(' ')
    def test_malformed_or_unsupported_input_rejected_before_export(self):
        for latex in (r'\frac{a}',r'\frac{a}{b',r'\unknown{x}',r'\begin{matrix}x\end{cases}'):
            with self.subTest(latex=latex),self.assertRaises(ValueError):latex_to_mathml(latex)
        self.assertIn('mtext',latex_to_mathml(r'\text{\unknown}'))
