"""تفقيط المبالغ بالعربي — تحويل الرقم لكلمات (جنيه مصري / دولار) مع القروش."""
from __future__ import annotations

_ONES = ["", "واحد", "اثنان", "ثلاثة", "أربعة", "خمسة", "ستة", "سبعة", "ثمانية", "تسعة", "عشرة",
         "أحد عشر", "اثنا عشر", "ثلاثة عشر", "أربعة عشر", "خمسة عشر", "ستة عشر", "سبعة عشر", "ثمانية عشر", "تسعة عشر"]
_TENS = ["", "", "عشرون", "ثلاثون", "أربعون", "خمسون", "ستون", "سبعون", "ثمانون", "تسعون"]
_HUND = ["", "مائة", "مئتان", "ثلاثمائة", "أربعمائة", "خمسمائة", "ستمائة", "سبعمائة", "ثمانمائة", "تسعمائة"]
_SCALE = [("", "", ""), ("ألف", "ألفان", "آلاف"), ("مليون", "مليونان", "ملايين"),
          ("مليار", "ملياران", "مليارات"), ("تريليون", "تريليونان", "تريليونات")]


def _three(n: int) -> str:
    """تفقيط رقم من 0 لـ 999."""
    out = []
    h, r = divmod(n, 100)
    if h:
        out.append(_HUND[h])
    if r:
        if r < 20:
            out.append(_ONES[r])
        else:
            t, o = divmod(r, 10)
            out.append((_ONES[o] + " و" + _TENS[t]) if o else _TENS[t])
    return " و".join(out)


def _group(n: int, scale_idx: int) -> str:
    """اسم المجموعة (ألف/مليون…) حسب العدد."""
    word = _three(n)
    one, two, many = _SCALE[scale_idx]
    if scale_idx == 0:
        return word
    if n == 1:
        return one
    if n == 2:
        return two
    if 3 <= n <= 10:
        return word + " " + many
    return word + " " + one


def _int_to_words(num: int) -> str:
    if num == 0:
        return "صفر"
    groups = []
    i = 0
    while num > 0:
        num, rem = divmod(num, 1000)
        if rem:
            groups.append((rem, i))
        i += 1
    parts = [_group(rem, idx) for rem, idx in reversed(groups)]
    return " و".join(p for p in parts if p)


def tafqeet(amount, currency: str = "EGP") -> str:
    """ترجع المبلغ بالكلمات بالعربي. currency: EGP جنيه / USD دولار."""
    try:
        amount = round(float(amount), 2)
    except (TypeError, ValueError):
        return ""
    neg = amount < 0
    amount = abs(amount)
    pounds = int(amount)
    cents = int(round((amount - pounds) * 100))
    if cents == 100:
        pounds += 1
        cents = 0
    if currency == "USD":
        maj, maj1, maj2, minor = "دولاراً", "دولار", "دولاران", "سنتاً"
    else:
        maj, maj1, maj2, minor = "جنيهاً", "جنيه", "جنيهان", "قرشاً"

    def unit(n, one, two, word):
        if n == 1:
            return one
        if n == 2:
            return two
        return word

    out = []
    if pounds:
        out.append(_int_to_words(pounds) + " " + unit(pounds, maj1, maj2, maj))
    if cents:
        c = _int_to_words(cents) + " " + unit(cents, minor.replace("اً", ""), minor.replace("اً", "ان"), minor)
        out.append(c)
    if not out:
        out.append("صفر " + maj1)
    text = " و".join(out)
    return ("سالب " if neg else "") + "فقط " + text + " لا غير"
