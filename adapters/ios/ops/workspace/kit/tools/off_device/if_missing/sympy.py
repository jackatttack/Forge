"""A small part of sympy, used off the phone only when sympy is missing.

Role: check · Part of: tools/off_device · Pure

Exact fractions of polynomials in x and pi, and nothing else: no roots, no
solve, no factorising. simplify, factor and the rest hand back the same value.
A test that needs more stops, and run_tests.py lists it as PHONE ONLY. A test
that passes with this has still to pass on the phone with the real library.
"""
import math, re
from fractions import Fraction as F
from decimal import Decimal, getcontext
getcontext().prec=60
PI=Decimal("3.14159265358979323846264338327950288419716939937510582097494459")
def clean(p): return {k:v for k,v in p.items() if v}
def mul(a,b):
    r={}
    for (i,j),u in a.items():
        for (k,l),v in b.items(): r[i+k,j+l]=r.get((i+k,j+l),0)+u*v
    return clean(r)
def add(a,b,s=1):
    r=dict(a)
    for k,v in b.items(): r[k]=r.get(k,0)+s*v
    return clean(r)
def lead(p): return max(p)
def divide(n,d):
    q={};n=dict(n);c=0
    while n:
        a,b=lead(n),lead(d);c+=1
        if c>20: return None
        k=(a[0]-b[0],a[1]-b[1])
        if k[0]<0: return None
        t={k:n[a]/d[b]};q=add(q,t);n=add(n,mul(t,d),-1)
        if n and lead(n)>=a: return None
    return q
class Basic:
    def __init__(s,n,d=None):
        if not isinstance(n,dict):raise NotImplementedError("needs the real sympy: Basic from "+type(n).__name__)
        d=d or {(0,0):F(1)}
        if len(d)==1:
            (k,v),=d.items();n={(a-k[0],b-k[1]):u/v for (a,b),u in n.items()};d={(0,0):F(1)}
        elif n:
            q=divide(n,d)
            if q is not None:n,d=q,{(0,0):F(1)}
        s.n,s.d=clean(n),d
    def __add__(s,o):o=sympify(o);return Basic(add(mul(s.n,o.d),mul(o.n,s.d)),mul(s.d,o.d)) if s.d!=o.d else Basic(add(s.n,o.n),s.d)
    __radd__=__add__
    def __neg__(s):return Basic({k:-v for k,v in s.n.items()},s.d)
    def __sub__(s,o):return s+(-sympify(o))
    def __rsub__(s,o):return sympify(o)-s
    def __mul__(s,o):o=sympify(o);return Basic(mul(s.n,o.n),mul(s.d,o.d))
    __rmul__=__mul__
    def __truediv__(s,o):o=sympify(o);return Basic(mul(s.n,o.d),mul(s.d,o.n))
    def __rtruediv__(s,o):return sympify(o)/s
    def __eq__(s,o):
        try:return not (s-o).n
        except Exception:return False
    def __hash__(s):return hash(str(s))
    def val(s):
        f=lambda p:sum(Decimal(v.numerator)/Decimal(v.denominator)*PI**k[1] for k,v in p.items()) if all(k[0]==0 for k in p) else 1/0
        return f(s.n)/f(s.d) if s.n else Decimal(0)
    def __gt__(s,o):return (s-o).val()>0
    def __lt__(s,o):return (s-o).val()<0
    def __ge__(s,o):return (s-o).val()>=0
    def __le__(s,o):return (s-o).val()<=0
    def __float__(s):return float(s.val())
    def __int__(s):return int(s.val())
    def subs(s,x,v):
        def f(p):
            r=sympify(0)
            for (i,j),c in p.items():
                t=Basic({(0,j):c})
                for _ in range(i):t=t*v
                r=r+t
            return r
        return f(s.n)/f(s.d)
    def coeff(s,x):return Basic({(0,j):c for (i,j),c in s.n.items() if i==1},s.d)
    def has(s,w):return False if w is Float else any(k[1] for k in list(s.n)+list(s.d))
    @property
    def free_symbols(s):return {X_} if any(k[0] for k in s.n) else set()
    @property
    def is_Rational(s):return all(k==(0,0) for k in list(s.n)+list(s.d))
    is_rational=is_Rational
    @property
    def is_Integer(s):return s.is_Rational and (not s.n or s.n[0,0].denominator==1)
    is_integer=is_Integer
    is_real=is_finite=is_number=True
    @property
    def is_positive(s):return s.val()>0
    @property
    def p(s):return s.n.get((0,0),F(0)).numerator
    @property
    def q(s):return s.n.get((0,0),F(0)).denominator
    def _p(s,p):
        if not p:return "0"
        o=[]
        for (i,j),c in sorted(p.items(),key=lambda t:(-t[0][0],-t[0][1])):
            a=abs(c);top=[];bot=[]
            if j>0:top+=["pi"]*j
            if j<0:bot+=["pi"]*-j
            if i:top+=["x"]*i
            if a.numerator!=1 or not top:top.insert(0,str(a.numerator))
            if a.denominator!=1:bot.insert(0,str(a.denominator))
            t="*".join(top)+("/"+bot[0] if len(bot)==1 else "/("+"*".join(bot)+")" if bot else "")
            o.append(("-" if c<0 else "+",t))
        r=("-" if o[0][0]=="-" else "")+o[0][1]
        return r+"".join(" %s %s"%t for t in o[1:])
    def __str__(s):
        if s.d=={(0,0):1}:return s._p(s.n)
        n=s._p(s.n);return ("(%s)"%n if len(s.n)>1 else n)+"/(%s)"%s._p(s.d)
    __repr__=__str__
class Float(Basic):pass
class Symbol(Basic):
    def __init__(s,*a,**k):super().__init__({(1,0):F(1)})
def Rational(a,b=1):
    return Basic({(0,0):F(str(a) if isinstance(a,str) else a if not isinstance(a,Basic) else F(a.p,a.q))/b})
Integer=Rational
pi=Basic({(0,1):F(1)});X_=Symbol()
Expr=Basic
def sympify(v,**k):
    if k:raise NotImplementedError("needs the real sympy: sympify with "+", ".join(k))
    if isinstance(v,Basic):return v
    if isinstance(v,str):return sympify(eval(re.sub(r"\b(\d+)\b",r"Rational(\1)",v),{"Rational":Rational,"pi":pi,"x":X_}))
    return Basic({(0,0):F(v)})
S=sympify
simplify=cancel=expand=together=factor=lambda v:sympify(v)
def N(v,n=15):return sympify(v).val()


def __getattr__(name):
    if name.startswith("__"):
        raise AttributeError(name)
    raise NotImplementedError("needs the real sympy: " + name)