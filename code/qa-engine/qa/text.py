"""文本预处理：jieba 分词 + 法律术语词典 + 停用词过滤 + 同义词扩展。

问题和条文走同一套流程，保证分类器、检索器看到的词表一致。
"""
import os
import re
from dataclasses import dataclass, field

import jieba

HERE = os.path.dirname(os.path.abspath(__file__))
DICT_DIR = os.path.join(os.path.dirname(HERE), "data", "dict")

# 只保留含汉字、字母或数字的词；纯标点、空白丢弃
_WORD = re.compile(r"[一-龥A-Za-z0-9]")
_NUMERIC = re.compile(r"^[0-9０-９一二三四五六七八九十百千万零〇两.]+$")
# 数量词、时长词："两年""一个月""十万块""十七岁""一台"等，属于案情细节，不参与分类和检索（"二倍""三倍"保留）
_QUANTITY = re.compile(r"^[0-9一二三四五六七八九十百千万零〇两几半好]+"
                       r"(个|只|件|台|辆|家|盘|批|份|部|套|张|名|位|次|周|天|日|月|年|岁|块|元|小时|分钟|公里|斤)+"
                       r"[月年天日岁块元钱]?$")


def _read_lines(path):
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.rstrip("\n")
            if line.strip() and not line.startswith("#"):
                yield line


@dataclass
class Tokenized:
    raw: list = field(default_factory=list)       # jieba 原始切分（去掉标点）
    tokens: list = field(default_factory=list)    # 去停用词后的词
    expanded: list = field(default_factory=list)  # 同义词扩展追加的规范用语
    hits: dict = field(default_factory=dict)      # 口语词 -> 规范用语，用于在答复中说明
    domain: list = field(default_factory=list)    # 命中法律术语词典或同义词表的词（领域判断依据）

    @property
    def terms(self):
        """进入分类和检索的最终词序列 = 去停用词后的词 + 扩展词。"""
        return self.tokens + self.expanded


class Preprocessor:
    def __init__(self, dict_dir=DICT_DIR, use_legal_dict=True, use_synonyms=True, use_stopwords=True,
                 search_mode=False, lowfreq_split=0, subword_min_freq=0):
        self.use_legal_dict = use_legal_dict
        self.use_synonyms = use_synonyms
        self.use_stopwords = use_stopwords
        # 搜索引擎模式：三字及以上的词再补充其中出现在词典里的二字、三字子词（"拖欠工资"→"拖欠""工资"）
        self.search_mode = search_mode
        # 子词的最低词频：词典里的低频子串多是跨词碎片（"机动车"里的"动车"、"交通事故"里的"通事"），不作为子词
        self.subword_min_freq = subword_min_freq
        # 低频短语拆分：jieba 自带词典里词频低于该值、又不是法律术语的短语（如"被车撞"），
        # 逐字检查其中的单字触发词并做同义词扩展；0 表示关闭
        self.lowfreq_split = lowfreq_split
        # 每个实例用独立的分词器，消融实验里"不加载法律词典"的版本不会被污染
        self.tk = jieba.Tokenizer()
        self.tk.initialize()
        self.legal_terms = []
        if use_legal_dict:
            for line in _read_lines(os.path.join(dict_dir, "legal_terms.txt")):
                parts = line.split()
                word, freq = parts[0], int(parts[1]) if len(parts) > 1 else 2000
                self.tk.add_word(word, freq=freq)
                self.legal_terms.append(word)
        self.stopwords = set(_read_lines(os.path.join(dict_dir, "stopwords.txt"))) if use_stopwords else set()
        # 领域词：法律术语词典 + 同义词表左边的口语词。不论消融开关如何都加载，用于判断问题是否与法律相关
        self.domain_words = {line.split()[0] for line in _read_lines(os.path.join(dict_dir, "legal_terms.txt"))}
        self.domain_words |= {line.split("\t", 1)[0].strip() for line in _read_lines(os.path.join(dict_dir, "synonyms.txt"))}
        self.synonyms = {}
        if use_synonyms:
            for line in _read_lines(os.path.join(dict_dir, "synonyms.txt")):
                left, right = line.split("\t", 1)
                self.synonyms[left.strip()] = right.split()
            # 同义词表左边的口语词也加入分词词典，保证"退一赔三""顺风车"这类说法能整体切出来
            for word in self.synonyms:
                if len(word) > 1:
                    self.tk.add_word(word, freq=2000)

    def cut(self, text: str) -> list:
        # 关闭 HMM 新词发现：口语里"车出""撞了人""修再"这类跨词组合会被 HMM 误认成新词，
        # 关闭后未登录的字串按单字切开，单字只用于触发同义词扩展
        return [w.strip() for w in self.tk.lcut(text, HMM=False) if w.strip() and _WORD.search(w)]

    def _keep(self, w):
        """停用词、纯数字、数量词不进入词序列；数量词若是同义词表里的口语说法（如"好几年"）则保留。"""
        if w in self.stopwords or _NUMERIC.match(w):
            return False
        if _QUANTITY.match(w) and w not in self.synonyms:
            return False
        return len(w) > 1 or w in self.synonyms

    def subwords(self, w):
        """搜索引擎模式的子词：词长大于 2 时取词典中存在的二字子串，大于 3 时再取三字子串。"""
        out = []
        for n in (2, 3):
            if len(w) > n:
                for i in range(len(w) - n + 1):
                    g = w[i:i + n]
                    f = self.tk.FREQ.get(g, 0)
                    if f and f >= self.subword_min_freq:
                        out.append(g)
        return out

    def _lowfreq_keys(self, w):
        """低频短语里的单字触发词：只对不在法律词典和同义词表中、且在 jieba 词典里词频很低的短语生效。"""
        if not self.lowfreq_split or len(w) < 2 or w in self.domain_words:
            return []
        if self.tk.FREQ.get(w, 0) >= self.lowfreq_split:
            return []
        return [ch for ch in w if len(self.synonyms.get(ch, ())) > 0]

    def process(self, text: str, query: bool = True) -> Tokenized:
        """query=True 处理用户问题；建索引时传 False（条文是书面语，不做低频短语拆分）。"""
        raw = self.cut(text)
        tokens = []
        for w in raw:
            if not self._keep(w):
                continue
            tokens.append(w)
            if self.search_mode:
                tokens.extend(g for g in self.subwords(w) if self._keep(g) and len(g) > 1)
        expanded, hits, split_keys = [], {}, []
        if self.use_synonyms:
            present = set(tokens)
            for w in list(tokens):
                keys = [w] if w in self.synonyms else (self._lowfreq_keys(w) if query else [])
                for k in keys:
                    if k != w:
                        split_keys.append(k)
                    # 扩展词去重：已经出现在问题里或已经扩展过的词不再重复追加，避免权重被放大
                    add = [x for x in self.synonyms[k] if x not in present]
                    present.update(add)
                    if add:
                        expanded.extend(add)
                        hits[w if k == w else f"{w}({k})"] = add
        domain = [w for w in tokens if w in self.domain_words]
        # 低频短语里拆出的触发字（"被车撞"里的"车""撞"）本身就是同义词表左边的口语说法，同样计入领域词，
        # 否则"我被车撞了怎么办"这类问题会因为没有完整的领域词而被误判为非法律问题
        domain += [k for k in dict.fromkeys(split_keys) if k in self.domain_words and k not in domain]
        # 单字词（"撞""签""买"）只用来触发同义词扩展，本身不进入词序列
        tokens = [w for w in tokens if len(w) > 1]
        return Tokenized(raw=raw, tokens=tokens, expanded=expanded, hits=hits, domain=domain)

    def terms(self, text: str, query: bool = True) -> list:
        return self.process(text, query).terms
