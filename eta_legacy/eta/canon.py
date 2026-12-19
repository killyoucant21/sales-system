import json
from .util import num

def _val(v):
    return v if isinstance(v, str) else num(v) if not isinstance(v, bool) else str(v).lower()

def dumps(o):
    """JSON بنفس تنسيق الأرقام اللي بيتوقّع عليه (من غير E ولا أصفار زايدة)"""
    if isinstance(o, dict): return "{" + ",".join(json.dumps(k, ensure_ascii=False) + ":" + dumps(v) for k, v in o.items()) + "}"
    if isinstance(o, list): return "[" + ",".join(dumps(x) for x in o) + "]"
    if isinstance(o, str): return json.dumps(o, ensure_ascii=False)
    return num(o)

def _ser(n, name):
    if isinstance(n, dict): return "".join(f'"{k.upper()}"' + _ser(v, k) for k, v in n.items())
    if isinstance(n, list): return "".join(f'"{name.upper()}"' + _ser(x, name) for x in n)
    return '"' + _val(n) + '"'

def canonical(doc):
    """طريقة المصلحة: أسماء الحقول بحروف كبيرة، القيم بين تنصيص، واسم المصفوفة بيتكرر قبل كل عنصر"""
    return "".join(f'"{k.upper()}"' + _ser(v, k) for k, v in doc.items() if k != "signatures")
