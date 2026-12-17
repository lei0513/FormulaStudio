import tempfile
import unittest
from pathlib import Path
from docx import Document
from app.converters.core import latex_to_omml, omml_to_latex
from office_support import requires_office

@requires_office
class AdvancedTests(unittest.TestCase):
    def test_matrix_and_integral(self):
        self.assertIn('matrix',omml_to_latex(latex_to_omml(r'\begin{matrix}a&b\\c&d\end{matrix}')))
        self.assertIn(r'\int',omml_to_latex(latex_to_omml(r'\int_0^1 x dx')))
    def test_accent_preserved(self):
        self.assertIn(r'\vec',omml_to_latex(latex_to_omml(r'\vec{x}')))
