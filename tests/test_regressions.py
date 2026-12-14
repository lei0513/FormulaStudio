import unittest
import tempfile
from pathlib import Path
from app.converters.core import latex_to_omml,omml_to_latex

class RegressionTests(unittest.TestCase):
    def test_grouped_base_retained(self):
        self.assertEqual(omml_to_latex(latex_to_omml(r'{ab}^{2}')),r'{ab}^{2}')
    def test_function_retained(self):
        self.assertEqual(omml_to_latex(latex_to_omml(r'\sin x')),r'\sin x')
