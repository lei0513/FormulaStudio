import unittest
from app.converters.core import latex_to_mathml,latex_to_omml,parse,NS
from app.math_rtf import math_rtf
from office_support import requires_office

SOURCE=r"f'(x)=\lim_{\Delta x\to0}\frac{f(x+\Delta x)-f(x)}{\Delta x}"
MML={'m':'http://www.w3.org/1998/Math/MathML'}

@requires_office
class LimitLayoutTests(unittest.TestCase):
    def test_display_sum_limits_match_editor_and_honor_explicit_side_limits(self):
        from app.converters.core import M
        for source,location in [(r'\sum_{i=1}^n i','undOvr'),(r'\prod_{i=1}^n i','undOvr'),(r'\sum\nolimits_{i=1}^n i','subSup'),(r'\textstyle\sum_{i=1}^n i','subSup')]:
            with self.subTest(source=source):
                node=parse(latex_to_omml(source)).find('.//m:naryPr/m:limLoc',NS)
                self.assertEqual(node.get('{'+M+'}val'),location)
    def test_ocr_starred_operator_keeps_under_limit(self):
        source=r'\operatorname*{lim}_{n\rightarrow\infty}P\left(\frac{X_n-\mu}{\sigma/\sqrt{n}}\leq z\right)=\Phi(z)'
        root=parse(latex_to_mathml(source));under=root.find('.//m:munder',MML)
        self.assertIsNotNone(under)
        self.assertEqual(under[0].text,'lim')
        self.assertEqual(''.join(under[1].itertext()),'n→∞')
        root=parse(latex_to_omml(source));limit=root.find('.//m:limLow',NS)
        self.assertIsNotNone(limit)
        self.assertEqual(''.join(limit.find('m:lim',NS).itertext()),'n→∞')
        self.assertIn(r'\mlimLow ',math_rtf([source],'Cambria Math').decode())
        for value in [r'\operatorname{lim}_{n\to\infty}',r'\operatorname*{lim}\nolimits_{n\to\infty}']:
            self.assertIsNone(parse(latex_to_omml(value)).find('.//m:limLow',NS))
    def test_default_limit_is_below_and_upright(self):
        root=parse(latex_to_mathml(SOURCE));under=root.find('.//m:munder',MML)
        self.assertIsNotNone(under,'lim condition must use an under-limit, not a subscript')
        self.assertEqual(under[0].text,'lim')
        self.assertEqual(under[0].get('mathvariant'),'normal')
        self.assertEqual(under[0].get('movablelimits'),'false')
        root=parse(latex_to_omml(SOURCE));limit=root.find('.//m:limLow',NS)
        self.assertIsNotNone(limit)
        self.assertEqual(''.join(limit.find('m:lim',NS).itertext()),'Δx→0')
        self.assertIsNotNone(limit.find('m:e/m:r/m:rPr/m:sty',NS))
        self.assertIn(r'\mlimLow ',math_rtf([SOURCE],'Cambria Math').decode())

    def test_explicit_placement_and_ordinary_subscripts_are_preserved(self):
        for source,expected in [(r'\lim\limits_{x\to0}f(x)','limLow'),(r'\lim\nolimits_{x\to0}f(x)','sSub'),('x_i+y_j','sSub')]:
            with self.subTest(source=source):
                root=parse(latex_to_omml(source))
                self.assertIsNotNone(root.find('.//m:'+expected,NS))
                if expected=='sSub':self.assertIsNone(root.find('.//m:limLow',NS))
