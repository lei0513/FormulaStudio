import unittest
from app.converters.core import latex_to_mathml,latex_to_omml,parse,NS,M
from app.math_rtf import math_rtf
from office_support import requires_office

@requires_office
class MatrixFenceTests(unittest.TestCase):
    def test_explicit_fences_enclose_tall_non_matrix_content(self):
        for source in [r'\left(\frac{a}{b}\right)',r'\left.\frac{a}{b}\right|_0^1',r'\left[\sqrt{\frac{x}{y}}\right]']:
            with self.subTest(source=source):
                root=parse(latex_to_omml(source));delimiter=root.find('.//m:d',NS)
                self.assertIsNotNone(delimiter)
                self.assertIsNotNone(delimiter.find('.//m:f',NS))
    def test_matrix_fences_are_structural_inside_longer_equations(self):
        for env,left,right in [('bmatrix','[',']'),('pmatrix','(',')'),('Bmatrix','{','}'),('vmatrix','|','|'),('Vmatrix','‖','‖')]:
            with self.subTest(env=env):
                source=r'a^2+b^2=c^2\begin{'+env+r'}1&2\\3&4\\5&6\end{'+env+'}+z'
                mml=parse(latex_to_mathml(source));ns={'m':'http://www.w3.org/1998/Math/MathML'}
                fence=mml.find('.//m:mfenced',ns)
                self.assertIsNotNone(fence,'Matrix brackets must enclose the table structurally')
                self.assertEqual((fence.get('open'),fence.get('close')),(left,right))
                self.assertEqual(len(fence.findall('m:mtable/m:mtr',ns)),3)
                root=parse(latex_to_omml(source));delimiter=root.find('.//m:d',NS)
                self.assertIsNotNone(delimiter)
                begin=delimiter.find('m:dPr/m:begChr',NS)
                self.assertEqual(begin.get('{'+M+'}val') if begin is not None else '(',left)
                self.assertEqual(len(delimiter.findall('m:e/m:m/m:mr',NS)),3)
                self.assertIn(r'\md ',math_rtf([source],'Cambria Math').decode())

    def test_nested_matrices_and_plain_brackets_keep_content(self):
        source=r'x+\begin{bmatrix}\begin{pmatrix}1&2\\3&4\end{pmatrix}&5\\6&7\end{bmatrix}+y'
        root=parse(latex_to_omml(source))
        self.assertEqual(len(root.findall('.//m:d',NS)),2)
        self.assertTrue(''.join(root.itertext()).startswith('x+'))
        self.assertTrue(''.join(root.itertext()).endswith('+y'))
        plain=parse(latex_to_mathml('x[y]+z'))
        self.assertEqual(len(plain.findall('.//{http://www.w3.org/1998/Math/MathML}mfenced')),0)
