"""中文数字与阿拉伯数字互转（只覆盖法条条号用到的范围：1～9999）。"""

DIGITS = {"零": 0, "〇": 0, "一": 1, "二": 2, "两": 2, "三": 3, "四": 4,
          "五": 5, "六": 6, "七": 7, "八": 8, "九": 9}
UNITS = {"十": 10, "百": 100, "千": 1000}
CN = "零一二三四五六七八九"


def cn2int(s: str) -> int:
    """"一千零六十三" -> 1063，"十" -> 10，"二十一" -> 21。"""
    total, num = 0, 0
    for ch in s:
        if ch in DIGITS:
            num = DIGITS[ch]
        elif ch in UNITS:
            total += (num or 1) * UNITS[ch]
            num = 0
        else:
            raise ValueError(f"不是中文数字: {s}")
    return total + num


def int2cn(n: int) -> str:
    """1063 -> "一千零六十三"，10 -> "十"，21 -> "二十一"（与法条写法一致）。"""
    if not 0 < n < 10000:
        raise ValueError(f"超出范围: {n}")
    parts = []
    units = [(1000, "千"), (100, "百"), (10, "十"), (1, "")]
    zero = False
    started = False
    for value, unit in units:
        d = n // value % 10
        if d == 0:
            if started:
                zero = True
            continue
        if zero:
            parts.append("零")
            zero = False
        if not (value == 10 and d == 1 and not started):
            parts.append(CN[d])
        parts.append(unit)
        started = True
    return "".join(parts)


def article_label(n: int) -> str:
    return f"第{int2cn(n)}条"
