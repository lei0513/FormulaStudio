"""Offline symbol catalog. Labels are fallbacks; MathJax supplies math icons."""
from typing import NamedTuple

class Symbol(NamedTuple):
    label:str
    latex:str
    placeholder:str=''

def entries(pairs):return [Symbol(*p) for p in pairs]
def commands(pairs):return [Symbol(label,'\\'+command+' ') for label,command in pairs]

CATEGORIES={
 '操作符':[
  ('二元运算符',entries([('+','+'),('−','-')])+commands([('×','times'),('÷','div'),('±','pm'),('∓','mp'),('∗','ast'),('·','cdot'),('∘','circ'),('∧','wedge'),('∨','vee'),('⊕','oplus'),('⊖','ominus'),('⊗','otimes'),('⊘','oslash'),('⊙','odot')])+entries([('≤',r'\leq '),('≥',r'\geq '),('=','='),('≠',r'\neq '),('<','<'),('>','>'),('≪',r'\ll '),('≫',r'\gg '),('≡',r'\equiv '),('≈',r'\approx '),('∈',r'\in '),('∋',r'\ni '),('⊂',r'\subset '),('⊃',r'\supset '),('⊆',r'\subseteq '),('⊇',r'\supseteq ')])),
  ('关系运算符',entries([('=','='),('≠',r'\neq '),('<','<'),('>','>')])+commands([('≤','leq'),('≥','geq'),('≪','ll'),('≫','gg'),('≡','equiv'),('≈','approx'),('≅','cong'),('≃','simeq'),('∼','sim'),('∽','backsim'),('≍','asymp'),('≲','lesssim'),('≳','gtrsim'),('≲≈','lessapprox'),('≳≈','gtrapprox'),('≜','triangleq'),('≐','doteq'),('≑','doteqdot'),('∈','in'),('∉','notin'),('∋','ni'),('∌',r'not\ni'),('⊂','subset'),('⊃','supset'),('⊆','subseteq'),('⊇','supseteq'),('⊊','subsetneq'),('⊋','supsetneq'),('⊈','nsubseteq'),('⊉','nsupseteq')]))],
 '箭头':[('箭头符号',commands([('←','leftarrow'),('⇐','Leftarrow'),('→','rightarrow'),('⇒','Rightarrow'),('↔','leftrightarrow'),('⇔','Leftrightarrow'),('↦','mapsto'),('↪','hookrightarrow'),('↑','uparrow'),('⇑','Uparrow'),('↓','downarrow'),('⇓','Downarrow'),('↕','updownarrow'),('⇕','Updownarrow'),('⟵','longleftarrow'),('⟸','Longleftarrow'),('⟶','longrightarrow'),('⟹','Longrightarrow'),('⟷','longleftrightarrow'),('⟺','Longleftrightarrow'),('↼','leftharpoonup'),('↽','leftharpoondown'),('⇀','rightharpoonup'),('⇁','rightharpoondown'),('↿','upharpoonleft'),('↾','upharpoonright'),('⇃','downharpoonleft'),('⇂','downharpoonright'),('⇇','leftleftarrows'),('⇉','rightrightarrows'),('⇆','leftrightarrows'),('⇄','rightleftarrows'),('⇋','leftrightharpoons'),('⇌','rightleftharpoons'),('↶','curvearrowleft'),('↷','curvearrowright'),('↺','circlearrowleft'),('↻','circlearrowright')]))],
 '根号':[('根式',entries([('√x',r'\sqrt{x}','x'),('∛x',r'\sqrt[3]{x}','x'),('∜x',r'\sqrt[4]{x}','x'),('ⁿ√x',r'\sqrt[n]{x}','x')]))],
 '分数与导数':[
  ('分数与微分',entries([('a/b',r'\frac{a}{b}','a'),('∂t',r'\partial t'),('(a)/b',r'\frac{(a)}{b}','a'),('∂(t)',r'\partial(t)'),('d/dt',r'\frac{d}{dt}')])),
  ('导数',entries([('d/dx',r'\frac{d}{dx}'),('dy/dx',r'\frac{dy}{dx}'),('∂f/∂x',r'\frac{\partial f}{\partial x}'),('x′',r"x'"),('ẍ',r'\ddot{x}','x')]))],
 '上下标':[('上下标',entries([('xᵃ',r'x^{a}','a'),('xₐ',r'x_{a}','a'),('xᵇₐ',r'x_{a}^{b}','a'),('ᵇₐx',r'{}_{a}^{b}x','a'),('¹₂x³₄',r'{}_{2}^{1}x_{4}^{3}'),('x¹',r'x^{1}'),('x²',r'x^{2}'),('x³',r'x^{3}'),('x⁺',r'x^{+}'),('x⁻',r'x^{-}'),('x°',r'x^{\circ}'),('x₀',r'x_{0}'),('x₁',r'x_{1}'),('x₂',r'x_{2}'),('x₃',r'x_{3}'),('x₊',r'x_{+}'),('x₋',r'x_{-}'),('xₑ',r'x_{e}'),('xₒ',r'x_{o}'),('xᵧ',r'x_{y}')]))],
 '大型运算符':[('积分、求和等大型运算符',entries([('∑',r'\sum '),('∑ᵇₐ',r'\sum_{a}^{b}','a'),('∑限',r'\sum\limits_{a}^{b}','a'),('∏',r'\prod '),('∏ᵇₐ',r'\prod_{a}^{b}','a'),('∏限',r'\prod\limits_{a}^{b}','a'),('∐',r'\coprod '),('∫',r'\int '),('∫ᵇₐ',r'\int_{a}^{b}','a'),('∫限',r'\int\limits_{a}^{b}','a'),('∬',r'\iint '),('∬ᵇₐ',r'\iint_{a}^{b}','a'),('∬限',r'\iint\limits_{a}^{b}','a'),('∭',r'\iiint '),('∭ᵇₐ',r'\iiint_{a}^{b}','a'),('∭限',r'\iiint\limits_{a}^{b}','a'),('∮',r'\oint '),('∮ᵇₐ',r'\oint_{a}^{b}','a'),('⨀',r'\bigodot '),('⨂',r'\bigotimes '),('⨁',r'\bigoplus '),('⨄',r'\biguplus '),('⋀',r'\bigwedge '),('⋁',r'\bigvee '),('⋂',r'\bigcap '),('⋃',r'\bigcup ')]))],
 '极限与对数':[
  ('极限',entries([('lim',r'\lim_{x\to\infty} '),('sup',r'\sup_{x} '),('inf',r'\inf_{x} '),('max',r'\max_{x} '),('min',r'\min_{x} ')])),
  ('对数',entries([('ln x',r'\ln x'),('log x',r'\log x'),('logₐ b',r'\log_{a} b','a')]))],
 '三角与双曲':[
  ('三角函数',[Symbol(name+' α','\\'+name+r' \alpha') for name in ('sin','cos','tan','cot','sec','csc','arcsin','arccos','arctan')]+[Symbol(name+' α',r'\operatorname{'+name+r'}\alpha') for name in ('arccot','arcsec','arccsc')]),
  ('双曲函数',[Symbol(name+' α',('\\'+name if name in ('sinh','cosh','tanh','coth') else r'\operatorname{'+name+'}')+r'\alpha') for name in ('sinh','cosh','tanh','coth','sech','csch')]+[Symbol(name+'⁻¹',r'\operatorname{'+name+r'}^{-1}\alpha') for name in ('sinh','cosh','tanh','coth','sech','csch')])],
 '希腊字母':[('希腊字母',commands([('α','alpha'),('β','beta'),('γ','gamma'),('δ','delta'),('ϵ','epsilon'),('ε','varepsilon'),('ζ','zeta'),('η','eta'),('θ','theta'),('ϑ','vartheta'),('ι','iota'),('κ','kappa'),('λ','lambda'),('μ','mu'),('ν','nu'),('ξ','xi'),('π','pi'),('ρ','rho'),('σ','sigma'),('τ','tau'),('υ','upsilon'),('ϕ','phi'),('φ','varphi'),('χ','chi'),('ψ','psi'),('ω','omega'),('Σ','Sigma'),('Γ','Gamma'),('Λ','Lambda'),('Ξ','Xi'),('Π','Pi'),('Ψ','Psi'),('Ω','Omega'),('Δ','Delta'),('Θ','Theta'),('Φ','Phi')]))],
 '重音符号':[('重音符号',entries([('á',r'\acute{a}','a'),('ā',r'\bar{a}','a'),('ǎ',r'\check{a}','a'),('â',r'\hat{a}','a'),('ȧ',r'\dot{a}','a'),('ä',r'\ddot{a}','a'),('ă',r'\breve{a}','a'),('ã',r'\tilde{a}','a'),('a⃗',r'\vec{a}','a'),('a̅',r'\overline{a}','a'),('a̲',r'\underline{a}','a'),('a′',r"a'"),('a″',r"a''"),('a*',r'a^{*}'),('a⋆',r'a^{\star}'),('a₀',r'a_{0}'),('widehat',r'\widehat{AAA}'),('widetilde',r'\widetilde{AAA}'),('overbrace',r'\overbrace{AAA}'),('underbrace',r'\underbrace{AAA}')]))],
 '其它符号':[
  ('其它符号',commands([('∞','infty'),('∅','varnothing'),('∇','nabla'),('⊥','perp'),('∠','angle'),('∡','measuredangle'),('∣','mid'),('∤','nmid'),('∥','parallel'),('∦','nparallel'),('∧','land'),('∨','lor'),('∩','cap'),('∪','cup'),('∋','ni'),('∌',r'not\ni'),('∀','forall'),('∃','exists'),('∄','nexists'),('∂','partial'),('■','blacksquare'),('∴','therefore'),('∵','because'),('⋮','vdots'),('ℏ','hbar'),('ℓ','ell'),('♠','spadesuit'),('♣','clubsuit'),('♡','heartsuit'),('♢','diamondsuit')])),
  ('括号',entries([('( )',r'\left(x\right)','x'),('[ ]',r'\left[x\right]','x'),('⟨ ⟩',r'\left\langle x\right\rangle'),('{ }',r'\left\{x\right\}','x'),('| |',r'\left|x\right|','x'),('‖ ‖',r'\left\|x\right\|','x'),('⌊ ⌋',r'\left\lfloor x\right\rfloor'),('⌈ ⌉',r'\left\lceil x\right\rceil')]))]
}

TEMPLATE_GROUPS={
 '常用公式':[('常用公式',entries([
  ('一元二次方程求根',r'x=\frac{-b\pm\sqrt{b^2-4ac}}{2a}'),
  ('勾股定理',r'a^2+b^2=c^2'),
  ('导数定义',r'\lim_{\Delta x\to0}\frac{f(x+\Delta x)-f(x)}{\Delta x}'),
  ('定积分',r'\int_a^b f(x)\,dx'),
  ('二重积分',r'\iint_D f(x,y)\,dx\,dy'),
  ('泰勒级数',r'f(x)=\sum_{n=0}^{\infty}\frac{f^{(n)}(a)}{n!}(x-a)^n'),
  ('欧拉公式',r'e^{ix}=\cos x+i\sin x'),
  ('行列式展开',r'\det(A)=\sum_{\sigma\in S_n}\operatorname{sgn}(\sigma)\prod_{i=1}^n a_{i,\sigma_i}'),
  ('矩阵乘法',r'(AB)_{ij}=\sum_{k=1}^n A_{ik}B_{kj}'),
  ('复利公式',r'A=P\left(1+\frac{r}{n}\right)^{nt}'),
  ('傅里叶级数',r'f(x)=\frac{a_0}{2}+\sum_{n=1}^{\infty}\left[a_n\cos\left(\frac{2\pi nx}{P}\right)+b_n\sin\left(\frac{2\pi nx}{P}\right)\right]'),
  ('拉普拉斯变换',r'\mathcal{L}\{f(t)\}=F(s)=\int_0^{\infty}f(t)e^{-st}\,dt'),
  ('泊松分布',r'P(X=k)=\frac{\lambda^k e^{-\lambda}}{k!}'),
  ('正态分布密度',r'f(x\mid\mu,\sigma^2)=\frac{1}{\sqrt{2\pi\sigma^2}}e^{-\frac{(x-\mu)^2}{2\sigma^2}}'),
  ('高斯定律',r'\nabla\cdot\mathbf{E}=\frac{\rho}{\varepsilon_0}'),
  ('热传导方程',r'\frac{\partial u}{\partial t}-\alpha\nabla^2u=0'),
  ('薛定谔方程',r'i\hbar\frac{\partial}{\partial t}\Psi(\mathbf{r},t)=\hat{H}\Psi(\mathbf{r},t)')]))],
 '矩阵':[('稀疏矩阵',entries([
  ('圆括号稀疏矩阵',r'\begin{pmatrix}{\square}&\cdots&{\square}\\\vdots&\ddots&\vdots\\{\square}&\cdots&{\square}\end{pmatrix}',r'\square'),
  ('方括号稀疏矩阵',r'\begin{bmatrix}{\square}&\cdots&{\square}\\\vdots&\ddots&\vdots\\{\square}&\cdots&{\square}\end{bmatrix}',r'\square')
 ])),('矩阵与定界符',entries([
  ('无括号矩阵',r'\begin{matrix}a&b&c\\e&f&g\\i&j&k\end{matrix}'),
  ('方括号矩阵',r'\begin{bmatrix}a&b&c\\e&f&g\\i&j&k\end{bmatrix}'),
  ('圆括号矩阵',r'\begin{pmatrix}a&b&c\\e&f&g\\i&j&k\end{pmatrix}'),
  ('行列式',r'\begin{vmatrix}a&b&c\\d&e&f\\g&h&i\end{vmatrix}'),
  ('双竖线矩阵',r'\begin{Vmatrix}a&b&c\\d&e&f\\g&h&i\end{Vmatrix}'),
  ('花括号矩阵',r'\begin{Bmatrix}a&b&c\\e&f&g\\i&j&k\end{Bmatrix}'),
  ('左花括号矩阵',r'\left\{\begin{matrix}a&b&c\\e&f&g\\i&j&k\end{matrix}\right.'),
  ('右花括号矩阵',r'\left.\begin{matrix}a&b&c\\e&f&g\\i&j&k\end{matrix}\right\}'),
  ('三段函数',r'f(x)=\begin{cases}-x&\text{if }x<0\\0&\text{if }x=0\\x&\text{if }x>0\end{cases}')
 ])),('其它矩阵与方程组',entries([
  ('2×2 矩阵',r'\begin{pmatrix}a&b\\c&d\end{pmatrix}'),
  ('二元方程组',r'\begin{cases}ax+by=c\\dx+ey=f\end{cases}'),
  ('对齐公式',r'\begin{aligned}a&=b+c\\d&=e+f\end{aligned}')]))],
 '初中':[('初中',entries([
  ('圆面积',r'A=\pi r^2'),('圆周长',r'C=2\pi r'),
  ('长方形面积',r'A=lw'),('三角形面积',r'A=\frac{1}{2}bh'),
  ('勾股定理',r'a^2+b^2=c^2'),('求根公式',r'x=\frac{-b\pm\sqrt{b^2-4ac}}{2a}'),
  ('平均数',r'\bar{x}=\frac{\sum x_i}{n}'),
  ('古典概率',r'P(A)=\frac{\text{事件A的结果数量}}{\text{所有可能结果的数量}}'),
  ('正方体体积',r'V=a^3'),('长方体体积',r'V=lwh')]))],
 '高中':[('高中',entries([
  ('求根公式',r'x=\frac{-b\pm\sqrt{b^2-4ac}}{2a}'),
  ('对数换底',r'\log_a b=\frac{\log_c b}{\log_c a}'),
  ('点到直线距离',r'd=\frac{|Ax_1+By_1+C|}{\sqrt{A^2+B^2}}'),
  ('圆的标准方程',r'(x-h)^2+(y-k)^2=r^2'),
  ('椭圆方程',r'\frac{x^2}{a^2}+\frac{y^2}{b^2}=1'),
  ('正弦定理',r'\frac{a}{\sin A}=\frac{b}{\sin B}=\frac{c}{\sin C}'),
  ('余弦定理',r'c^2=a^2+b^2-2ab\cos C'),
  ('正弦和差',r'\sin(A\pm B)=\sin A\cos B\pm\cos A\sin B'),
  ('余弦和差',r'\cos(A\pm B)=\cos A\cos B\mp\sin A\sin B'),
  ('导数定义',r'\lim_{\Delta x\to0}\frac{f(x+\Delta x)-f(x)}{\Delta x}'),
  ('幂函数导数',r'\frac{d}{dx}x^n=nx^{n-1}'),
  ('条件概率',r'P(A\mid B)=\frac{P(A\cap B)}{P(B)}'),
  ('二项分布',r'P(X=k)=\binom{n}{k}p^k(1-p)^{n-k}'),
  ('数学期望',r'E(X)=\sum x_iP(x_i)')]))],
 '高等数学':[('高等数学',entries([
  ('函数极限',r'\lim_{x\to a}f(x)=L'),
  ('导数定义',r"f'(x)=\lim_{\Delta x\to0}\frac{f(x+\Delta x)-f(x)}{\Delta x}"),
  ('幂函数导数',r'\frac{d}{dx}x^n=nx^{n-1}'),('不定积分',r'\int f(x)\,dx'),
  ('定积分',r'\int_a^b f(x)\,dx'),
  ('洛必达法则',r"\lim_{x\to c}\frac{f(x)}{g(x)}=\lim_{x\to c}\frac{f'(x)}{g'(x)}"),
  ('泰勒展开',r"f(x)=f(a)+f'(a)(x-a)+\frac{f''(a)}{2!}(x-a)^2+\cdots"),
  ('矩阵乘法',r'(AB)_{ij}=\sum_{k=1}^n A_{ik}B_{kj}'),
  ('行列式展开',r'\det(A)=\sum_{\sigma\in S_n}\operatorname{sgn}(\sigma)\prod_{i=1}^n a_{i,\sigma_i}'),
  ('特征值方程',r'A\mathbf{v}=\lambda\mathbf{v}'),
  ('矩阵转置',r'(A^T)_{ij}=A_{ji}'),('矩阵求逆',r'AA^{-1}=A^{-1}A=I'),
  ('一阶线性微分方程',r"y'+p(x)y=q(x),\quad y=e^{-\int p(x)\,dx}\left(\int q(x)e^{\int p(x)\,dx}\,dx+C\right)"),
  ('二阶常系数齐次方程',r"ay''+by'+cy=0,\quad r=\frac{-b\pm\sqrt{b^2-4ac}}{2a}"),
  ('二阶线性微分方程',r"y''+p(x)y'+q(x)y=g(x)"),
  ('欧拉数值方法',r'y_{n+1}=y_n+hf(t_n,y_n)'),
  ('数学期望',r'E(X)=\sum x_iP(x_i)'),('方差',r'\operatorname{Var}(X)=E[(X-E[X])^2]'),
  ('正态分布密度',r'f(x\mid\mu,\sigma^2)=\frac{1}{\sqrt{2\pi\sigma^2}}e^{-\frac{(x-\mu)^2}{2\sigma^2}}'),
  ('标准正态密度',r'\phi(z)=\frac{1}{\sqrt{2\pi}}e^{-\frac{z^2}{2}}'),
  ('中心极限定理',r'\lim_{n\to\infty}P\left(\frac{\bar{X}_n-\mu}{\sigma/\sqrt{n}}\leq z\right)=\Phi(z)'),
  ('柯西—黎曼方程',r'\frac{\partial u}{\partial x}=\frac{\partial v}{\partial y},\quad\frac{\partial u}{\partial y}=-\frac{\partial v}{\partial x}'),
  ('复数极坐标形式',r'z=r(\cos\theta+i\sin\theta)=re^{i\theta}')]))]
}

EXTRA_GROUPS={
 '分数与导数':[('常用分数与导数',entries([
  ('a/b',r'\frac{#?}{#?}'),('1/2',r'\frac{1}{2}'),('dy/dx',r'\frac{dy}{dx}'),
  ('∂f/∂x',r'\frac{\partial f}{\partial x}'),('(a+b)/c',r'\frac{a+b}{c}')
 ]))],
 '根号':[('可填写根式',entries([
  ('√x',r'\sqrt{#?}'),('∛x',r'\sqrt[3]{#?}'),('∜x',r'\sqrt[4]{#?}'),
  ('ⁿ√x',r'\sqrt[#?]{#?}'),('√(a²+b²)',r'\sqrt{a^2+b^2}')
 ]))],
 '上下标':[
  ('上标与幂',entries([
   ('xᵃ',r'#@^{#?}'),('x²',r'x^{2}'),('x³',r'x^{3}'),('xⁿ',r'x^{n}'),
   ('eˣ',r'e^{x}'),('xᵃ⁺ᵇ',r'x^{a+b}')
  ])),
  ('下标与数列',entries([
   ('xₐ',r'#@_{#?}'),('x₀',r'x_{0}'),('x₁',r'x_{1}'),('xₙ',r'x_{n}'),
   ('aᵢ',r'a_{i}'),('xᵢ₊₁',r'x_{i+1}')
  ]))],
 '大型运算符':[
  ('积分',entries([
   ('∫ₐᵇ',r'\int_{#?}^{#?}#?\,dx'),('∫f(x)dx',r'\int f(x)\,dx'),
   ('∫ₐᵇf(x)dx',r'\int_{a}^{b}f(x)\,dx'),('∬D',r'\iint_{D}f(x,y)\,dx\,dy'),
   ('∭V',r'\iiint_{V}f(x,y,z)\,dx\,dy\,dz'),('∮C',r'\oint_{C}f(x)\,dx')
  ])),
  ('求和与连乘',entries([
   ('∑ᵇₐ',r'\sum_{#?}^{#?}#?'),('∑ⁿᵢ₌₁ i',r'\sum_{i=1}^{n}i'),
   ('∑ⁿᵢ₌₁ aᵢ',r'\sum_{i=1}^{n}a_i'),('∏ᵇₐ',r'\prod_{#?}^{#?}#?'),
   ('∏ⁿᵢ₌₁ aᵢ',r'\prod_{i=1}^{n}a_i'),('∑∞ₙ₌₀ xⁿ',r'\sum_{n=0}^{\infty}x^n')
  ]))],
 '其它符号':[('可填写括号',entries([
  ('( )',r'\left(#?\right)'),('[x]',r'\left[x\right]'),('{x}',r'\left\{x\right\}'),
  ('|x|',r'\left|x\right|'),('‖x‖',r'\left\|x\right\|'),
  ('⌊x⌋',r'\left\lfloor x\right\rfloor'),('⌈x⌉',r'\left\lceil x\right\rceil'),
  ('⟨x⟩',r'\left\langle x\right\rangle')
 ]))],
 '矩阵':[('常用矩阵与分段函数',entries([
  ('2×2 空矩阵',r'\begin{pmatrix}#?&#?\\#?&#?\end{pmatrix}'),
  ('2×2 圆括号矩阵',r'\begin{pmatrix}a&b\\c&d\end{pmatrix}'),
  ('2×2 方括号矩阵',r'\begin{bmatrix}a&b\\c&d\end{bmatrix}'),
  ('2×2 行列式',r'\begin{vmatrix}a&b\\c&d\end{vmatrix}'),
  ('3×3 矩阵',r'\begin{pmatrix}a&b&c\\d&e&f\\g&h&i\end{pmatrix}'),
  ('分段函数',r'f(x)=\begin{cases}-x&\text{if }x<0\\0&\text{if }x=0\\x&\text{if }x>0\end{cases}')
 ]))]
}
