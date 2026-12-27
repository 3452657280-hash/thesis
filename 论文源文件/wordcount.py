"""近似 Word 的“字数”：每个汉字和全角标点算 1，连续的拉丁字母/数字（可含 . - ' / +）算 1 个词。
用法：python wordcount.py 文件 [起始标记 结束标记]"""
import re, sys, io
s = io.open(sys.argv[1], encoding="utf-8").read()
if len(sys.argv) >= 4:
    a = s.index(sys.argv[2]) + len(sys.argv[2]); b = s.index(sys.argv[3], a); s = s[a:b]
s = re.sub(r"^#.*$", "", s, flags=re.M)          # 标题行不计
s = re.sub(r"\[@\w+\]", "", s)                     # 引用标记
cjk = len(re.findall(r"[一-鿿]", s))
punct = len(re.findall(r"[　-〿＀-￯‘-”…—·]", s))
latin = len(re.findall(r"[A-Za-z0-9]+(?:[.\-'/+][A-Za-z0-9]+)*", s))
nospace = len(re.sub(r"\s", "", s)); withspace = len(s.strip())
print("汉字", cjk, " 全角标点", punct, " 非中文词", latin, " Word字数约", cjk + punct + latin, " 字符(不计空格)", nospace, " 字符(计空格)", withspace)
