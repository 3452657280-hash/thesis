"""论文插图：结构图/流程图（Pillow 绘制）、数据图（matplotlib）、页面截图裁剪。输出到 work/fig/。
数据图的数值全部取自 qa-engine/eval/results 下的结果文件，不手填。"""
import csv
import json
import math
import os
import sys

from PIL import Image, ImageChops, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "fig")
os.makedirs(OUT, exist_ok=True)
QA = next(q for q in (os.path.join(HERE, "..", "code", "qa-engine"), r"D:\projects\thesis\code\qa-engine")
          if os.path.isdir(q))   # 仓库内相对路径优先
# 界面截图：随源文件一起保存的 shots/ 优先，没有时用截图时的输出目录
SHOT = next((p for p in (os.path.join(HERE, "shots"), r"D:\tools\playwright-mcp\output") if os.path.isdir(p)),
            os.path.join(HERE, "shots"))
REPORT = os.path.join(QA, "eval", "results", "test_report_20261227_210110.json")

SONG = r"C:\Windows\Fonts\simsun.ttc"
HEI = r"C:\Windows\Fonts\simhei.ttf"
TIMES = r"C:\Windows\Fonts\times.ttf"
S = 2          # 超采样倍数：逻辑坐标 × S = 像素
LINE = "#222222"
FILL_A = "#EAF1FB"   # 主框浅蓝
FILL_B = "#FFF4E0"   # 判断/外部系统浅橙
FILL_C = "#F2F2F2"   # 起止/分组浅灰
FILL_D = "#EAF6EF"   # 算法模块浅绿


def font(size, hei=False):
    return ImageFont.truetype(HEI if hei else SONG, int(size * S))


TIMES_BD = r"C:\Windows\Fonts\timesbd.ttf"
LATIN_EXTRA = "·Σα×±≤≥←→∈«»"     # 与西文一起用 Times New Roman 的符号
_FONTS = {}


def fonts(size, hei=False):
    """（中文字体，西文字体）：宋体配 Times New Roman，黑体配 Times New Roman 粗体。"""
    key = (size, hei)
    if key not in _FONTS:
        _FONTS[key] = (font(size, hei), ImageFont.truetype(TIMES_BD if hei else TIMES, int(size * S)))
    return _FONTS[key]


def segments(s):
    """把一行文字拆成 [是否西文, 片段]：西文字母、数字、半角符号、空格和希腊字母等用 Times New Roman，其余用中文字体。"""
    out = []
    for ch in s:
        lat = ch.isascii() or ch in LATIN_EXTRA
        if out and out[-1][0] == lat:
            out[-1][1] += ch
        else:
            out.append([lat, ch])
    return out


def line_w(d, s, size, hei=False):
    """一行文字的宽度（逻辑单位）。"""
    cj, la = fonts(size, hei)
    return sum(d.textlength(t, font=la if lat else cj) for lat, t in segments(s)) / S


def draw_line(d, x, base, s, size, hei=False, fill=LINE):
    """从 (x, base) 起沿基线画一行，中文与西文分别用各自的字体（逻辑坐标）。"""
    cj, la = fonts(size, hei)
    px = x * S
    for lat, t in segments(s):
        f = la if lat else cj
        d.text((px, base * S), t, fill=fill, font=f, anchor="ls")
        px += d.textlength(t, font=f)


def layout(d, x, y, s, size, anchor="la", hei=False):
    """按 PIL 的锚点含义排多行文字（各行居中对齐），返回 [(行左端, 基线, 行文字)] 和外框 (左, 上, 右, 下)。"""
    cj, _ = fonts(size, hei)
    asc, desc = cj.getmetrics()
    asc, desc = asc / S, desc / S
    lines = s.split("\n")
    pitch = (d.textbbox((0, 0), "A", font=cj)[3] + int(size * 0.3 * S)) / S
    ws = [line_w(d, ln, size, hei) for ln in lines]
    wb = max(ws)
    n = len(lines)
    v = anchor[1]
    if v == "a":
        b0 = y + asc
    elif v == "d":
        b0 = y - desc - (n - 1) * pitch
    elif v == "m":
        b0 = y - ((n - 1) * pitch + desc - asc) / 2
    else:
        b0 = y
    h = anchor[0]
    left = x if h == "l" else (x - wb / 2 if h == "m" else x - wb)
    rows = [(left + (wb - w) / 2, b0 + i * pitch, ln) for i, (w, ln) in enumerate(zip(ws, lines))]
    return rows, (left, b0 - asc, left + wb, b0 + (n - 1) * pitch + desc)


def canvas(w, h):
    im = Image.new("RGB", (int(w * S), int(h * S)), "white")
    return im, ImageDraw.Draw(im)


def text(d, x, y, s, size=15, anchor="la", hei=False, fill=LINE):
    rows, _ = layout(d, x, y, s, size, anchor, hei)
    for lx, base, ln in rows:
        draw_line(d, lx, base, ln, size, hei, fill)


def mtext(d, x, y, w, h, s, size=15, hei=False, align="center"):
    """在矩形 (x,y,w,h) 内多行居中写字。"""
    lines = s.split("\n")
    asc = fonts(size, hei)[0].getmetrics()[0] / S
    lh = size * 1.4
    top = y + (h - lh * len(lines)) / 2 + size * 0.2
    for i, ln in enumerate(lines):
        tw = line_w(d, ln, size, hei)
        if align == "center":
            tx = x + (w - tw) / 2
        else:
            tx = x + 10
        draw_line(d, tx, top + i * lh + asc, ln, size, hei)


def box(d, x, y, w, h, s="", size=15, fill="#FFFFFF", bold=False, radius=6, hei=False, align="center", dash=False):
    if dash:
        dashed_rect(d, x, y, w, h)
    else:
        d.rounded_rectangle([x * S, y * S, (x + w) * S, (y + h) * S], radius=radius * S, outline=LINE,
                            width=int((1.6 if bold else 1.1) * S), fill=fill)
    if s:
        mtext(d, x, y, w, h, s, size, hei, align)


def dashed_rect(d, x, y, w, h, step=7):
    for (x1, y1, x2, y2) in ((x, y, x + w, y), (x + w, y, x + w, y + h), (x + w, y + h, x, y + h), (x, y + h, x, y)):
        dline(d, x1, y1, x2, y2, step)


def dline(d, x1, y1, x2, y2, step=7, width=1.1):
    n = max(1, int(math.hypot(x2 - x1, y2 - y1) / step))
    for i in range(0, n, 2):
        a, b = i / n, min(1, (i + 1) / n)
        d.line([((x1 + (x2 - x1) * a) * S, (y1 + (y2 - y1) * a) * S),
                ((x1 + (x2 - x1) * b) * S, (y1 + (y2 - y1) * b) * S)], fill=LINE, width=int(width * S))


def head(d, xa, ya, xb, yb, L=9):
    ang = math.atan2(yb - ya, xb - xa)
    p = [(xb, yb), (xb - L * math.cos(ang - 0.38), yb - L * math.sin(ang - 0.38)),
         (xb - L * math.cos(ang + 0.38), yb - L * math.sin(ang + 0.38))]
    d.polygon([(a * S, b * S) for a, b in p], fill=LINE)


def arrow(d, x1, y1, x2, y2, label=None, size=14, dash=False, both=False, lpos=None):
    if dash:
        dline(d, x1, y1, x2, y2)
    else:
        d.line([(x1 * S, y1 * S), (x2 * S, y2 * S)], fill=LINE, width=int(1.1 * S))
    head(d, x1, y1, x2, y2)
    if both:
        head(d, x2, y2, x1, y1)
    if label:
        lx, ly = lpos if lpos else ((x1 + x2) / 2, (y1 + y2) / 2 - 4)
        text(d, lx, ly, label, size, anchor="md")


def poly_arrow(d, pts, label=None, size=14, lpos=None, dash=False):
    """折线箭头，箭头画在最后一段。"""
    for (xa, ya), (xb, yb) in zip(pts, pts[1:]):
        if dash:
            dline(d, xa, ya, xb, yb)
        else:
            d.line([(xa * S, ya * S), (xb * S, yb * S)], fill=LINE, width=int(1.1 * S))
    head(d, *pts[-2], *pts[-1])
    if label and lpos:
        text(d, lpos[0], lpos[1], label, size, anchor="mm")


def diamond(d, cx, cy, w, h, s, size=14):
    d.polygon([((cx - w / 2) * S, cy * S), (cx * S, (cy - h / 2) * S), ((cx + w / 2) * S, cy * S),
               (cx * S, (cy + h / 2) * S)], outline=LINE, fill=FILL_B, width=int(1.1 * S))
    mtext(d, cx - w / 2, cy - h / 2, w, h, s, size)


def save(im, name, pad=12):
    """裁掉四周空白（保留 pad 逻辑单位的边距）后保存。"""
    bbox = ImageChops.difference(im, Image.new(im.mode, im.size, "white")).getbbox()
    if bbox:
        p = int(pad * S)
        im = im.crop((max(0, bbox[0] - p), max(0, bbox[1] - p), min(im.width, bbox[2] + p), min(im.height, bbox[3] + p)))
    im.save(os.path.join(OUT, name), dpi=(300, 300))


def tbg(d, x, y, s, size=14, anchor="mm", pad=3):
    """带白底的文字（盖住穿过文字的线），支持多行。"""
    rows, (l, t, r, b) = layout(d, x, y, s, size, anchor)
    d.rectangle([(l - pad) * S, (t - pad) * S, (r + pad) * S, (b + pad) * S], fill="white")
    for lx, base, ln in rows:
        draw_line(d, lx, base, ln, size)


# ---------------------------------------------------------------- 结构图与流程图

def fig_route():
    im, d = canvas(960, 720)
    stages = [
        ("需求分析", ["三类角色业务需求", "问答功能需求", "性能与安全需求"]),
        ("数据准备", ["获取六部法律\n官方文本", "按条切分1706条\n并校验条号", "划分五类\n条文范围", "编写训练问题\n与开发集"]),
        ("算法设计", ["分词与法律词典\n停用词、同义词", "多项式朴素贝叶斯\n问题分类", "类内TF-IDF检索\n枢轴长度归一化", "四段式答复组装"]),
        ("系统实现", ["Vue3前端", "Spring Boot\n业务后端", "FastAPI\n问答服务", "H2/MySQL\n数据库"]),
        ("测试评估", ["功能与性能测试", "分类与检索指标", "消融实验", "与BM25、关键词\n匹配和大模型对照"]),
    ]
    L, R = 170, 860          # 右侧各框的左右边界
    y = 22
    ys = []
    for name, items in stages:
        h = 84
        box(d, 30, y, 120, h, name, 17, FILL_C, True, hei=True)
        n = len(items)
        gap = 14
        w = (R - L - gap * (n - 1)) / n
        for i, it in enumerate(items):
            fill = FILL_D if name == "算法设计" else FILL_A
            box(d, L + i * (w + gap), y + 8, w, h - 16, it, 15, fill)
            if name == "算法设计" and i < n - 1:
                arrow(d, L + i * (w + gap) + w, y + h / 2, L + (i + 1) * (w + gap), y + h / 2)
        ys.append((y, h))
        y += h + 38
    for (y1, h1), (y2, _) in zip(ys, ys[1:]):
        arrow(d, 90, y1 + h1, 90, y2)
    # 开发集调参回路：在算法设计这一行内部迭代（答复组装 → 回到分词），与测试评估无关
    ya, ha = ys[2]
    w4 = (R - L - 14 * 3) / 4
    x1 = L + w4 / 2
    ytop = ya - 7
    poly_arrow(d, [(R, ya + ha / 2), (R + 22, ya + ha / 2), (R + 22, ytop), (x1, ytop), (x1, ya + 8)], dash=True)
    tbg(d, (x1 + R + 22) / 2, ytop, "在开发集上评估，调整参数", 14, "mm")
    save(im, "fig_route.png")


def actor(d, cx, top, name):
    d.ellipse([(cx - 12) * S, top * S, (cx + 12) * S, (top + 24) * S], outline=LINE, width=int(1.4 * S))
    d.line([(cx * S, (top + 24) * S), (cx * S, (top + 62) * S)], fill=LINE, width=int(1.4 * S))
    d.line([((cx - 22) * S, (top + 36) * S), ((cx + 22) * S, (top + 36) * S)], fill=LINE, width=int(1.4 * S))
    d.line([(cx * S, (top + 62) * S), ((cx - 18) * S, (top + 90) * S)], fill=LINE, width=int(1.4 * S))
    d.line([(cx * S, (top + 62) * S), ((cx + 18) * S, (top + 90) * S)], fill=LINE, width=int(1.4 * S))
    text(d, cx, top + 108, name, 16, "mm", hei=True)


def ellipse(d, cx, cy, w, h, s, size=14):
    d.ellipse([(cx - w / 2) * S, (cy - h / 2) * S, (cx + w / 2) * S, (cy + h / 2) * S], outline=LINE,
              width=int(1.1 * S), fill="white")
    text(d, cx, cy, s, size, "mm")


def fig_usecase():
    im, d = canvas(1060, 700)
    d.rectangle([175 * S, 20 * S, 885 * S, 680 * S], outline=LINE, width=int(1.4 * S))
    text(d, 530, 42, "基于TF-IDF与朴素贝叶斯的法律咨询系统", 16, "mm", hei=True)
    user = ["注册登录", "智能咨询", "选择类别重新检索", "查看算法分析过程", "管理咨询会话", "收藏与评价答复", "法条查询", "预约律师并转交记录"]
    actor(d, 90, 260, "咨询用户")
    for i, uc in enumerate(user):
        cy = 90 + i * 70
        ellipse(d, 320, cy, 220, 46, uc)
        d.line([(114 * S, 300 * S), ((320 - 110) * S, cy * S)], fill=LINE, width=int(1.1 * S))
    actor(d, 970, 60, "律师")
    # 律师注册后提交资质：与咨询用户共用“注册登录”，连线从律师用例上方通过
    d.line([(946 * S, 96 * S), ((320 + 110) * S, 90 * S)], fill=LINE, width=int(1.1 * S))
    lawyer = ["提交资质认证", "处理预约并回复", "查看转交的咨询记录"]
    for i, uc in enumerate(lawyer):
        cy = 150 + i * 60
        ellipse(d, 750, cy, 210, 44, uc)
        d.line([(946 * S, 96 * S), ((750 + 105) * S, cy * S)], fill=LINE, width=int(1.1 * S))
    actor(d, 970, 430, "管理员")
    admin = ["查看数据看板", "用户管理", "律师资质审核", "法条维护", "算法调试与重建", "查看咨询记录", "公告管理"]
    for i, uc in enumerate(admin):
        cy = 330 + i * 52
        ellipse(d, 750, cy, 210, 42, uc)
        d.line([(946 * S, 466 * S), ((750 + 105) * S, cy * S)], fill=LINE, width=int(1.1 * S))
    # include：智能咨询、算法调试与重建 → 问答算法（放在中间空白列，连线不穿过其他用例）
    ellipse(d, 537, 420, 180, 54, "问答算法\n（分类与检索）", 14)
    arrow(d, 430, 160, 515, 394, dash=True)
    tbg(d, 492, 262, "«include»", 14, "lm")
    arrow(d, 645, 538, 600, 442, dash=True)
    tbg(d, 612, 508, "«include»", 14, "rm")
    save(im, "fig_usecase.png")


def fig_corpus():
    im, d = canvas(860, 860)
    cx = 330
    W = 400
    box(d, cx - 110, 18, 220, 42, "国家法律法规数据库", 15, FILL_B, True)
    steps = [
        ("fetch_laws.py：按法律名称检索，筛选标题一致、\n时效为“有效”的最新版本，下载官方docx", 64),
        ("build_corpus.py：逐段读取正文，识别编、分编、\n章、节、条，跳过目录与修正说明", 64),
        ("把同一条的各款合并为一条记录\n（款与款之间保留换行）", 56),
        ("中文条号转换为数字", 44),
    ]
    y = 80
    arrow(d, cx, 60, cx, y)
    for s, h in steps:
        box(d, cx - W / 2, y, W, h, s, 14, FILL_A)
        y += h
        arrow(d, cx, y, cx, y + 22)
        y += 22
    diamond(d, cx, y + 34, 250, 68, "每部法律条号\n从1起连续、无重复？", 14)
    yd = y + 34
    box(d, 640, yd - 28, 190, 56, "检查解析规则\n（标题、条号写法）", 14)
    arrow(d, cx + 125, yd, 640, yd, "否", 14)
    poly_arrow(d, [(735, yd - 28), (735, 80 + 64 + 22 + 32), (cx + W / 2, 80 + 64 + 22 + 32)])
    y = yd + 34
    arrow(d, cx, y, cx, y + 26)
    text(d, cx + 10, y + 12, "是", 14, "lm")
    y += 26
    box(d, cx - W / 2, y, W, 56, "按“法律名称+所在编、章”规则标注类别\n（五类或通用条文）", 14, FILL_A)
    y += 56
    arrow(d, cx, y, cx, y + 24)
    y += 24
    outs = [("六部法律条文文本\n（按法律分文件）", 70), ("articles.json\n（问答服务建模）", 270), ("data-laws.sql\n（业务库law_article）", 470)]
    d.line([((outs[0][1] + 75) * S, (y + 14) * S), ((outs[-1][1] + 75) * S, (y + 14) * S)], fill=LINE, width=int(1.1 * S))
    d.line([(cx * S, y * S), (cx * S, (y + 14) * S)], fill=LINE, width=int(1.1 * S))
    for s, x in outs:
        arrow(d, x + 75, y + 14, x + 75, y + 36)
        box(d, x, y + 36, 150, 56, s, 14, FILL_C)
    save(im, "fig_corpus.png")


def fig_nb():
    im, d = canvas(1000, 690)
    # 训练（左）
    box(d, 20, 15, 440, 660, "", 15, "#FBFCFE", False, 8, dash=True)
    text(d, 240, 36, "训练（建模时执行）", 16, "mm", hei=True)
    box(d, 40, 60, 190, 64, "五类条文\n分层过采样到每类538条", 14, FILL_A)
    box(d, 250, 60, 190, 64, "编写的口语问题200条\n每条重复4次", 14, FILL_A)
    arrow(d, 135, 124, 210, 150)
    arrow(d, 345, 124, 270, 150)
    box(d, 90, 150, 300, 48, "训练样本：每类698条，五类均衡", 14, FILL_A)
    arrow(d, 240, 198, 240, 222)
    box(d, 90, 222, 300, 48, "预处理：分词、去停用词、同义词扩展", 14, FILL_A)
    arrow(d, 240, 270, 240, 294)
    box(d, 90, 294, 300, 48, "统计各类样本数与各词在各类中的词频", 14, FILL_A)
    arrow(d, 240, 342, 240, 366)
    box(d, 70, 366, 340, 64, "先验概率P(c)：按各类样本比例\n条件概率P(w|c)：拉普拉斯平滑（α = 1）", 14, FILL_D)
    arrow(d, 240, 430, 240, 454)
    box(d, 90, 454, 300, 64, "模型参数：log P(c)、log P(w|c)\n词表V（3699个词）", 14, FILL_D, True)
    # 预测（右）
    X = 540                  # 右栏左边界
    C = X + 220              # 右栏中线
    box(d, X, 15, 440, 660, "", 15, "#FBFCFE", False, 8, dash=True)
    text(d, C, 36, "预测（每次提问执行）", 16, "mm", hei=True)
    box(d, C - 140, 60, 280, 48, "用户问题", 14, FILL_C, True, 20)
    arrow(d, C, 108, C, 132)
    box(d, C - 160, 132, 320, 48, "预处理得到词序列", 14, FILL_A)
    arrow(d, C, 180, C, 204)
    box(d, C - 160, 204, 320, 48, "去掉不在词表V中的词", 14, FILL_A)
    arrow(d, C, 252, C, 276)
    box(d, C - 160, 276, 320, 64, "对每个类别计算对数得分\nscore(c) = log P(c) + Σ tf·log P(w|c)", 14, FILL_D)
    arrow(d, C, 340, C, 364)
    box(d, C - 160, 364, 320, 48, "softmax归一化得到五类后验概率", 14, FILL_D)
    arrow(d, C, 412, C, 436)
    diamond(d, C, 474, 230, 72, "最大后验\n不低于0.6？", 14)
    arrow(d, C, 510, C, 540)
    text(d, C + 10, 525, "是", 14, "lm")
    box(d, C - 140, 540, 280, 44, "输出预测类别", 14, FILL_C, True, 20)
    poly_arrow(d, [(C + 115, 474), (C + 190, 474), (C + 190, 612), (C + 150, 612)])
    text(d, C + 150, 461, "否", 14, "mm")
    box(d, C - 150, 590, 300, 44, "输出预测类别，并给出第2、3名候选", 14, FILL_C, True, 20)
    # 参数传递：训练得到的参数供预测使用
    gx = (460 + X) / 2
    poly_arrow(d, [(390, 486), (gx, 486), (gx, 308), (C - 160, 308)], dash=True)
    tbg(d, gx, 400, "加\n载\n参\n数", 14, "mm")
    save(im, "fig_nb.png")


def fig_qa_flow():
    im, d = canvas(900, 1020)
    cx = 360
    W = 380
    L = cx - W / 2            # 主列左边缘 170
    R = cx + W / 2            # 主列右边缘 550
    box(d, cx - 70, 12, 140, 38, "开始", 16, FILL_C, True, 19)
    arrow(d, cx, 50, cx, 70)
    box(d, L, 70, W, 40, "输入问题（1～500字）", 16, FILL_A)
    arrow(d, cx, 110, cx, 130)
    box(d, L, 130, W, 56, "预处理：分词（法律词典）、去停用词、\n搜索引擎模式子词、同义词扩展", 16, FILL_A)
    arrow(d, cx, 186, cx, 208)
    diamond(d, cx, 242, 280, 68, "用户指定了类别？", 16)
    # 指定类别：跳过领域判断与分类，直接进入该类检索（左侧支路）
    poly_arrow(d, [(cx - 140, 242), (88, 242), (88, 380)])
    text(d, cx - 146, 236, "是", 16, "rd")
    box(d, 18, 380, 140, 104, "采用用户\n指定的类别；\n后验概率照常\n计算，只作展示", 15, FILL_A)
    poly_arrow(d, [(88, 484), (88, 600), (L, 600)])
    arrow(d, cx, 276, cx, 292)
    text(d, cx + 10, 287, "否", 16, "lm")
    diamond(d, cx, 336, 350, 88, "含领域词，且有词在条文库\n或分类器词表中？", 16)
    box(d, 640, 312, 190, 48, "答复：超出解答范围", 16, FILL_C)
    arrow(d, cx + 175, 336, 640, 336, "否", 16)
    arrow(d, cx, 380, cx, 396)
    text(d, cx + 10, 385, "是", 16, "lm")
    box(d, L, 396, W, 56, "多项式朴素贝叶斯：计算五类后验概率，\n取最大者为问题类别", 16, FILL_D)
    arrow(d, cx, 452, cx, 474)
    diamond(d, cx, 508, 260, 68, "最大后验低于0.6？", 16)
    box(d, 640, 484, 190, 48, "标记低置信度\n记录第2、3名类别", 16, FILL_A)
    arrow(d, cx + 130, 508, 640, 508, "是", 16)
    arrow(d, cx, 542, cx, 572)
    text(d, cx - 10, 553, "否", 16, "rm")
    poly_arrow(d, [(735, 532), (735, 560), (cx + 2, 560)])
    box(d, L, 572, W, 56, "在该类条文范围内计算TF-IDF得分\n（枢轴长度归一化），取前5条", 16, FILL_D)
    arrow(d, cx, 628, cx, 650)
    diamond(d, cx, 686, 280, 72, "最高得分\n不低于阈值0.15？", 16)
    box(d, 640, 662, 190, 48, "答复：依据不足\n不引用条文", 16, FILL_C)
    arrow(d, cx + 140, 686, 640, 686, "否", 16)
    arrow(d, cx, 722, cx, 744)
    text(d, cx + 10, 733, "是", 16, "lm")
    box(d, L, 744, W, 56, "保留得分不低于0.15的条文，\n按法律分组、组内按得分排序", 16, FILL_A)
    arrow(d, cx, 800, cx, 822)
    box(d, L, 822, W, 56, "组装四段式答复：问题分析、法律依据、\n处理建议、风险提示（附免责声明）", 16, FILL_A)
    arrow(d, cx, 878, cx, 900)
    box(d, L, 900, W, 40, "返回结构化结果与各阶段耗时", 16, FILL_A)
    arrow(d, cx, 940, cx, 962)
    box(d, cx - 70, 962, 140, 38, "结束", 16, FILL_C, True, 19)
    # 两个提前结束的分支汇到“返回结构化结果”
    d.line([(830 * S, 336 * S), (874 * S, 336 * S)], fill=LINE, width=int(1.1 * S))
    d.line([(830 * S, 686 * S), (874 * S, 686 * S)], fill=LINE, width=int(1.1 * S))
    poly_arrow(d, [(874, 336), (874, 920), (R, 920)])
    save(im, "fig_qa_flow.png")


def fig_arch():
    im, d = canvas(1000, 600)
    layers = [
        ("表现层", "Vue3 + Element Plus + Vue Router + Pinia + ECharts + markdown-it\n咨询用户端 / 律师端 / 管理端页面"),
        ("接口层", "Spring MVC RESTful接口（JSON）\nSpring Security + JWT 认证与角色鉴权"),
        ("业务层", "用户、智能咨询、律师预约、条文、统计与后台管理服务\nQaEngineClient：调用问答服务"),
        ("数据层", "MyBatis-Plus 数据访问\nH2（开发测试，MySQL兼容模式） / MySQL（可切换配置）"),
    ]
    y = 30
    for name, desc in layers:
        box(d, 30, y, 100, 96, name, 17, FILL_C, True, hei=True)
        box(d, 140, y, 470, 96, desc, 14, FILL_A)
        y += 130
    for i in range(3):
        arrow(d, 375, 126 + i * 130, 375, 160 + i * 130, both=True)
    text(d, 395, 143, "HTTP/JSON（Axios，携带JWT）", 14, "lm")
    # 问答服务
    QX = 712
    box(d, QX, 160, 260, 400, "", 15, "#FBFDFB", True)
    text(d, QX + 130, 184, "问答服务（FastAPI）", 16, "mm", hei=True)
    parts = ["文本预处理\njieba + 法律词典 + 同义词", "多项式朴素贝叶斯分类器", "类内TF-IDF索引（五类）", "四段式答复组装", "大模型润色（可选，默认关闭）"]
    yy = 204
    for i, p in enumerate(parts):
        h = 52 if "\n" in p else 40
        box(d, QX + 20, yy, 220, h, p, 14, FILL_D if i < 4 else "#FFFFFF", dash=(i == 4))
        yy += h + 11
    box(d, QX + 20, yy + 4, 220, 52, "条文库articles.json\n词典、训练问题", 14, FILL_C)
    arrow(d, 610, 338, QX, 338, both=True)
    text(d, (610 + QX) / 2, 326, "HTTP/JSON", 14, "md")
    text(d, (610 + QX) / 2, 352, "服务令牌\n（可选）", 14, "ma")
    save(im, "fig_arch.png")


def fig_modules():
    im, d = canvas(1000, 470)
    box(d, 300, 20, 400, 50, "基于TF-IDF与朴素贝叶斯的法律咨询系统", 16, FILL_A, True, hei=True)
    groups = [
        ("咨询用户端", ["注册登录", "智能咨询", "算法过程", "会话管理", "收藏评价", "法条查询", "律师预约", "个人中心"]),
        ("律师端", ["资质认证", "预约处理", "转交记录", "个人信息"]),
        ("管理端", ["数据看板", "用户管理", "律师审核", "法条管理", "算法管理", "咨询记录", "公告管理"]),
    ]
    xs = [40, 400, 640]
    d.line([(500 * S, 70 * S), (500 * S, 100 * S)], fill=LINE, width=int(1.1 * S))
    centers = []
    for (g, items), x0 in zip(groups, xs):
        n = len(items)
        cx = x0 + (n - 1) * 42 / 2 + 16
        centers.append(cx)
        box(d, cx - 60, 130, 120, 40, g, 15, FILL_C, True, hei=True)
        d.line([(cx * S, 170 * S), (cx * S, 195 * S)], fill=LINE, width=int(1.1 * S))
        d.line([((x0 + 16) * S, 195 * S), ((x0 + (n - 1) * 42 + 16) * S, 195 * S)], fill=LINE, width=int(1.1 * S))
        for i, it in enumerate(items):
            x = x0 + i * 42
            d.line([((x + 16) * S, 195 * S), ((x + 16) * S, 215 * S)], fill=LINE, width=int(1.1 * S))
            fill = FILL_D if it in ("智能咨询", "算法过程", "算法管理", "法条管理") else "white"
            d.rectangle([(x + 2) * S, 215 * S, (x + 30) * S, 330 * S], outline=LINE, width=int(1.1 * S), fill=fill)
            ft = font(14)
            for j, ch in enumerate(it):
                tw = d.textlength(ch, font=ft) / S
                d.text(((x + 16 - tw / 2) * S, (226 + j * 24) * S), ch, fill=LINE, font=ft)
    d.line([(centers[0] * S, 100 * S), (centers[-1] * S, 100 * S)], fill=LINE, width=int(1.1 * S))
    for cx in centers:
        d.line([(cx * S, 100 * S), (cx * S, 130 * S)], fill=LINE, width=int(1.1 * S))
    d.rectangle([300 * S, 356 * S, 320 * S, 372 * S], outline=LINE, width=int(1.1 * S), fill=FILL_D)
    text(d, 328, 364, "调用或维护问答算法模块的功能", 14, "lm")
    save(im, "fig_modules.png")


def fig_er():
    im, d = canvas(980, 580)
    W, H = 168, 58
    E = {
        "user": (400, 26, "用户\nsys_user"),
        "lawyer": (760, 26, "律师资质\nlawyer_profile"),
        "session": (60, 200, "咨询会话\nconsult_session"),
        "appoint": (760, 200, "律师预约\nappointment"),
        "message": (400, 300, "问答消息\nconsult_message"),
        "feedback": (60, 460, "答复评分\nfeedback"),
        "favorite": (400, 460, "收藏\nfavorite"),
        "article": (760, 460, "法律条文\nlaw_article"),
    }

    def center(k):
        x, y, _ = E[k]
        return x + W / 2, y + H / 2

    def edge(cx, cy, tx, ty):
        dx, dy = tx - cx, ty - cy
        t = min((W / 2) / abs(dx) if dx else 1e9, (H / 2) / abs(dy) if dy else 1e9)
        return cx + dx * t, cy + dy * t

    links = [("user", "lawyer", "1", "1", "认证", False), ("user", "session", "1", "N", "拥有", False),
             ("session", "message", "1", "N", "包含", False), ("lawyer", "appoint", "1", "N", "受理", False),
             ("user", "appoint", "1", "N", "发起", False), ("session", "appoint", "1", "N", "转交", False),
             ("message", "feedback", "1", "N", "评分", False), ("message", "favorite", "1", "N", "收藏", False),
             ("message", "article", "N", "M", "引用", True)]
    geo = []
    for a, b, la, lb, mid, dash in links:
        c1, c2 = center(a), center(b)
        p1, p2 = edge(*c1, *c2), edge(*c2, *c1)
        if dash:
            dline(d, *p1, *p2)
        else:
            d.line([(p1[0] * S, p1[1] * S), (p2[0] * S, p2[1] * S)], fill=LINE, width=int(1.1 * S))
        geo.append((p1, p2, la, lb, mid))
    for k, (x, y, t) in E.items():
        box(d, x, y, W, H, t, 14, FILL_A if k != "article" else FILL_D, True, 2)
    for p1, p2, la, lb, mid in geo:
        mx, my = (p1[0] + p2[0]) / 2, (p1[1] + p2[1]) / 2
        d.polygon([((mx - 32) * S, my * S), (mx * S, (my - 17) * S), ((mx + 32) * S, my * S), (mx * S, (my + 17) * S)],
                  fill="white", outline=LINE)
        text(d, mx, my, mid, 14, "mm")
        for p, q, lab in ((p1, p2, la), (p2, p1, lb)):
            lx, ly = p[0] + (q[0] - p[0]) * 0.16, p[1] + (q[1] - p[1]) * 0.16
            # 沿连线法向偏开 12 像素：取朝上的一侧（竖线取右侧），斜线上的标号也不会压在线上
            ux, uy = q[0] - p[0], q[1] - p[1]
            ln = math.hypot(ux, uy) or 1
            nx, ny = -uy / ln, ux / ln
            if ny > 1e-6 or (abs(ny) <= 1e-6 and nx < 0):
                nx, ny = -nx, -ny
            text(d, lx + nx * 12, ly + ny * 12, lab, 14, "mm")
    text(d, 490, 552, "注：评分、收藏同时关联用户；“引用”为逻辑关联（消息的citations字段记录条文编号）；公告表notice为独立实体，图中从略",
         14, "mm")
    save(im, "fig_er.png")


def fig_seq():
    im, d = canvas(1000, 820)
    names = ["用户", "前端页面", "业务后端", "问答服务", "数据库"]
    xs = [60, 230, 500, 760, 930]
    mid_bq = (xs[2] + xs[3]) / 2        # 业务后端→数据库的标签放在业务后端与问答服务之间
    msgs = [
        (0, 1, "输入问题并发送", False, None),
        (1, 2, "POST /api/consult/sessions/{id}/ask\n（携带JWT）", False, None),
        (2, 2, "鉴权，校验会话\n归属与问题长度", False, None),
        (2, 3, "POST /qa/ask\n（配置令牌时附带X-Service-Token）", False, None),
        (3, 3, "预处理、分类、\n检索、组装答复", False, None),
        (3, 2, "结构化结果：状态、类别、\n条文、答复、各阶段耗时", True, None),
        (2, 4, "同一事务保存提问与答复\n（分类结果、引用条文、耗时）", False, mid_bq),
        (2, 1, "返回答复与完整结果", True, None),
        (1, 0, "渲染四段式答复\n与算法分析过程", True, None),
    ]
    # 先算纵向位置，再画生命线、消息和标签（标签带白底，盖住穿过的生命线）
    plan = []
    y = 66
    for a, b, label, back, lx in msgs:
        n = label.count("\n") + 1
        if a == b:
            top = y + 24
            plan.append((a, b, label, back, lx, top))
            y = top + 28 + max(0, (n * 19 - 28) / 2)
        else:
            y += 20 + n * 20
            plan.append((a, b, label, back, lx, y))
    y_end = y + 28
    for n_, x in zip(names, xs):
        box(d, x - 60, 18, 120, 40, n_, 15, FILL_A, True, hei=True)
        yy = 58
        while yy < y_end:
            d.line([(x * S, yy * S), (x * S, min(yy + 6, y_end) * S)], fill=LINE, width=int(1 * S))
            yy += 12
    for a, b, label, back, lx, yy in plan:
        if a == b:
            x = xs[a]
            d.line([(x * S, yy * S), ((x + 40) * S, yy * S), ((x + 40) * S, (yy + 28) * S)], fill=LINE, width=int(1.1 * S))
            arrow(d, x + 40, yy + 28, x + 2, yy + 28)
            tbg(d, x + 50, yy + 14, label, 15, "lm")
        else:
            arrow(d, xs[a], yy, xs[b], yy, dash=back)
            tbg(d, lx if lx else (xs[a] + xs[b]) / 2, yy - 6, label, 15, "md")
    text(d, 500, y_end + 26, "问答服务不可用时，业务后端返回“问答服务暂不可用”（503），本次提问不保存", 15, "mm")
    save(im, "fig_seq.png")


# ---------------------------------------------------------------- 数据图

def mpl():
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    plt.rcParams.update({
        "font.family": ["Times New Roman", "SimSun"],
        "font.size": 9,
        "axes.unicode_minus": False,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "axes.edgecolor": "#555555",
        "axes.linewidth": 0.8,
        "xtick.color": "#333333",
        "ytick.color": "#333333",
        "axes.grid": True,
        "grid.color": "#e5e5e5",
        "grid.linewidth": 0.6,
        "axes.axisbelow": True,
        "legend.frameon": False,
        "hatch.linewidth": 0.6,
        "hatch.color": "#ffffff",
        # 图中的变量（如斜率 s）用 Times New Roman 斜体，与正文公式一致
        "mathtext.fontset": "custom",
        "mathtext.rm": "Times New Roman",
        "mathtext.it": "Times New Roman:italic",
        "mathtext.bf": "Times New Roman:bold",
    })
    return plt


BLUE3 = ["#84b9f3", "#257de0", "#0f4a96"]       # 有序（Top-1/Top-3/Top-5）单色阶
CAT3 = ["#257de0", "#f47230", "#00b894"]         # 类别色（已用 dataviz 校验脚本检查）
CM = 1 / 2.54


def report():
    with open(REPORT, encoding="utf-8") as f:
        return json.load(f)


def bar_labels(ax, bars, fmt="{:.3f}", size=6.5):
    for b in bars:
        h = b.get_height()
        ax.text(b.get_x() + b.get_width() / 2, h + 0.012, fmt.format(h), ha="center", va="bottom", fontsize=size,
                color="#222222")


def fig_methods():
    plt = mpl()
    rep = report()["methods"]
    order = [("nb_tfidf", "本文方法\n朴素贝叶斯\n+类内TF-IDF"), ("nb_bm25", "朴素贝叶斯\n+类内BM25"), ("bm25_all", "全库BM25"),
             ("tfidf_all", "全库TF-IDF"), ("keyword_all", "全库关键词匹配")]
    metrics = [("top1", "Top-1命中率"), ("top3", "Top-3命中率"), ("top5", "Top-5命中率"), ("mrr", "MRR")]
    colors = BLUE3 + ["#f47230"]
    fig, ax = plt.subplots(figsize=(14.5 * CM, 7.6 * CM), dpi=300)
    n = len(metrics)
    w = 0.19
    for j, (m, lab) in enumerate(metrics):
        xs = [i + (j - (n - 1) / 2) * (w + 0.012) for i in range(len(order))]
        vals = [rep[k][m] for k, _ in order]
        bars = ax.bar(xs, vals, w, color=colors[j], label=lab, edgecolor="white", linewidth=0.6,
                      hatch=("////" if m == "mrr" else None))
        # 数值竖排写在柱顶：横排时相邻柱的标签会重叠，只能用 5.6pt 的小字
        for bb in bars:
            hh = bb.get_height()
            ax.text(bb.get_x() + bb.get_width() / 2, hh + 0.012, f"{hh:.3f}", ha="center", va="bottom",
                    rotation=90, fontsize=6.5, color="#222222")
    ax.set_xticks(range(len(order)))
    ax.set_xticklabels([l for _, l in order], fontsize=8)
    ax.set_ylim(0, 1.05)
    ax.set_ylabel("指标值")
    ax.legend(ncol=4, loc="upper right", fontsize=8, bbox_to_anchor=(1.0, 1.10))
    fig.tight_layout()
    fig.savefig(os.path.join(OUT, "fig_methods.png"))
    plt.close(fig)


def fig_perclass():
    plt = mpl()
    rep = report()["methods"]
    cats = [("labor", "劳动"), ("consumer", "消费"), ("contract", "合同借贷"), ("traffic", "交通事故"), ("family", "婚姻家庭")]
    series = [("nb_tfidf", "本文方法"), ("tfidf_all", "全库TF-IDF"), ("bm25_all", "全库BM25")]
    hatches = [None, "////", "\\\\\\\\"]
    fig, ax = plt.subplots(figsize=(14.5 * CM, 6.6 * CM), dpi=300)
    w = 0.25
    for j, (k, lab) in enumerate(series):
        xs = [i + (j - 1) * (w + 0.015) for i in range(len(cats))]
        vals = [rep[k]["top3_by_cat"][c] for c, _ in cats]
        bars = ax.bar(xs, vals, w, color=CAT3[j], label=lab, edgecolor="white", linewidth=0.6, hatch=hatches[j])
        bar_labels(ax, bars, "{:.3f}", 6.2)
    ax.set_xticks(range(len(cats)))
    ax.set_xticklabels([l for _, l in cats])
    ax.set_ylim(0, 1.05)
    ax.set_ylabel("Top-3命中率（每类8题）")
    ax.legend(ncol=3, loc="upper center", bbox_to_anchor=(0.5, 1.13), fontsize=8)
    fig.tight_layout()
    fig.savefig(os.path.join(OUT, "fig_perclass.png"))
    plt.close(fig)


def fig_ablation():
    plt = mpl()
    ab = report()["ablation"]
    order = ["完整方法", "不加载法律术语词典", "不做同义词扩展", "不用搜索引擎模式子词", "不做低频短语拆分",
             "分类器每类只抽120条条文（v2做法）", "不先分类（全库TF-IDF）"]
    labels = ["完整方法", "不加载法律术语词典", "不做同义词扩展", "不用搜索引擎模式子词", "不做低频短语拆分",
              "上一版本的抽样方式", "不先分类\n（全库TF-IDF）"]
    metrics = [("top1", "Top-1"), ("top3", "Top-3"), ("top5", "Top-5")]
    fig, ax = plt.subplots(figsize=(14.5 * CM, 8.6 * CM), dpi=300)
    h = 0.25
    ys = list(range(len(order)))[::-1]
    for j, (m, lab) in enumerate(metrics):
        yy = [y + (1 - j) * (h + 0.01) for y in ys]
        vals = [ab[k][m] for k in order]
        bars = ax.barh(yy, vals, h, color=BLUE3[j], label=lab + "命中率", edgecolor="white", linewidth=0.5)
        for b, v in zip(bars, vals):
            ax.text(v + 0.008, b.get_y() + b.get_height() / 2, f"{v:.3f}", va="center", fontsize=6.2)
    ax.set_yticks(ys)
    ax.set_yticklabels(labels, fontsize=8)
    ax.set_xlim(0, 0.95)
    ax.set_xlabel("命中率（测试集40题）")
    ax.grid(axis="y", visible=False)
    ax.legend(ncol=3, loc="lower center", bbox_to_anchor=(0.45, 1.0), fontsize=8)
    fig.tight_layout()
    fig.savefig(os.path.join(OUT, "fig_ablation.png"))
    plt.close(fig)


def parse_pivot():
    path = os.path.join(QA, "eval", "results", "dev_pivot_table.txt")
    rows = []
    for ln in open(path, encoding="utf-8"):
        parts = ln.split()
        if len(parts) == 4 and (parts[0] == "None" or parts[0].replace(".", "").isdigit()):
            vals = [tuple(float(v) for v in p.split("/")) for p in parts[1:]]
            rows.append((parts[0], vals))
    return rows


def fig_pivot():
    plt = mpl()
    rows = parse_pivot()
    base = [r for r in rows if r[0] == "None"][0][1]
    pts = [(float(s), v) for s, v in rows if s != "None"]
    names = ["dev（67题）", "dev2（40题，叙述型）", "dev3（30题，口语型）"]
    markers = ["o", "s", "^"]
    fig, ax = plt.subplots(figsize=(14.5 * CM, 6.8 * CM), dpi=300)
    for j in range(3):
        xs = [p[0] for p in pts]
        ys = [p[1][j][2] for p in pts]
        ax.plot(xs, ys, color=CAT3[j], marker=markers[j], markersize=4.5, linewidth=1.6, label=names[j] + " MRR")
        ax.axhline(base[j][2], color=CAT3[j], linestyle="--", linewidth=0.8)
        ax.text(0.712, base[j][2], f"标准余弦 {base[j][2]:.3f}", fontsize=6.5, va="center", color="#333333",
                bbox=dict(facecolor="white", edgecolor="none", pad=0.8))
    ax.axvline(0.3, color="#666666", linestyle=":", linewidth=0.9)
    ax.text(0.305, 0.86, "本文取值 $s=0.3$", fontsize=7.5, color="#333333", fontfamily="SimSun")   # 含公式的文字不会回退字体，中文部分指定宋体
    ax.set_xlabel("枢轴长度归一化斜率 $s$", fontfamily="SimSun")
    ax.set_ylabel("MRR")
    ax.set_xticks([p[0] for p in pts])
    ax.set_xlim(0.07, 0.85)
    ax.set_ylim(0.45, 0.88)
    ax.legend(loc="lower left", fontsize=7.5, ncol=3, bbox_to_anchor=(0, 1.0))
    fig.tight_layout()
    fig.savefig(os.path.join(OUT, "fig_pivot.png"))
    plt.close(fig)


def parse_threshold():
    path = os.path.join(QA, "eval", "results", "dev_tables_v3.txt")
    rows = []
    started = False
    for ln in open(path, encoding="utf-8"):
        if ln.startswith("阈值"):
            started = True
            continue
        if started:
            parts = ln.split()
            if len(parts) == 4:
                rows.append(tuple(float(p) for p in parts))
            elif rows:
                break
    return rows


def fig_threshold():
    plt = mpl()
    rows = parse_threshold()
    xs = [r[0] for r in rows]
    fig, ax = plt.subplots(figsize=(14.5 * CM, 6.4 * CM), dpi=300)
    ax.plot(xs, [r[1] for r in rows], color=CAT3[0], marker="o", markersize=4.5, linewidth=1.6, label="条号引用正确率")
    ax.plot(xs, [r[2] for r in rows], color=CAT3[1], marker="s", markersize=4.5, linewidth=1.6, linestyle="--",
            label="引用精确率")
    for x, r in zip(xs, rows):
        ax.text(x, r[2] - 0.06, f"{r[3]:.2f}条", fontsize=6.3, ha="center", color="#444444",
                bbox=dict(facecolor="white", edgecolor="none", pad=0.5))
    ax.axvline(0.15, color="#666666", linestyle=":", linewidth=0.9)
    ax.text(0.153, 0.62, "本文取值 0.15", fontsize=7.5, color="#333333")
    ax.set_xlabel("相似度阈值（开发集dev，67题；橙线下方数字为平均引用条数）")
    ax.set_ylabel("比例")
    ax.set_xticks(xs)
    ax.set_xticklabels([f"{x:.2f}" for x in xs])
    ax.set_ylim(0, 1.05)
    ax.legend(loc="center right", fontsize=8)
    fig.tight_layout()
    fig.savefig(os.path.join(OUT, "fig_threshold.png"))
    plt.close(fig)


# ---------------------------------------------------------------- 截图

def crop(src, box_, name):
    im = Image.open(os.path.join(SHOT, src)).convert("RGB")
    c = im.crop(box_)
    c.save(os.path.join(OUT, name), dpi=(300, 300))
    return c


def border(im, color=(200, 200, 200)):
    d = ImageDraw.Draw(im)
    d.rectangle([0, 0, im.width - 1, im.height - 1], outline=color, width=2)
    return im


def shots():
    crops = {
        "fig_ui_consult.png": ("lw-02-consult-answer.png", (0, 0, 1440, 900)),
        "fig_ui_algo.png": ("lw-03-consult-algo-panel.png", (282, 120, 1420, 757)),
        # 低置信度：截到处理建议为止，不留半截“风险提示”标题
        "fig_ui_lowconf.png": ("lw-04-consult-lowconf.png", (282, 80, 1420, 742)),
        # 法条查询：去掉表格下方的大片空白
        "fig_ui_laws.png": ("lw-07-laws.png", (0, 0, 1440, 470)),
        # 预约对话框：只截对话框本身，不带遮罩下的页面碎片
        "fig_ui_appoint.png": ("lw-08-appoint-dialog.png", (460, 136, 980, 510)),
        "fig_ui_lawyer.png": ("lw-18-lawyer-consult-drawer.png", (0, 0, 1440, 900)),
        "fig_ui_dashboard.png": ("lw-10-dashboard.png", (0, 0, 1440, 900)),
        # 法条管理：截到卡片下边，去掉下方空白
        "fig_ui_lawmanage.png": ("lw-11-law-manage.png", (0, 0, 1440, 766)),
        # 两张算法管理页截图等高，下边都截在两行文字之间，不留半行字
        "fig_ui_qadebug.png": ("lw-12-qa-debug.png", (220, 60, 1440, 872)),
        "fig_ui_qaeval.png": ("lw-14-qa-eval.png", (220, 66, 1440, 878)),
    }
    for name, (src, b) in crops.items():
        border(crop(src, b, name)).save(os.path.join(OUT, name), dpi=(300, 300))
    # 依据不足 + 非法律问题：上下拼接，各带 (a)(b) 标注
    a = Image.open(os.path.join(SHOT, "lw-05-consult-insufficient.png")).convert("RGB").crop((282, 130, 1420, 720))
    b = Image.open(os.path.join(SHOT, "lw-06-consult-rejected.png")).convert("RGB").crop((282, 130, 1420, 445))
    pad = 46
    W = max(a.width, b.width)
    out = Image.new("RGB", (W, a.height + b.height + pad * 2 + 10), "white")
    out.paste(border(a), (0, 0))
    out.paste(border(b), (0, a.height + pad + 5))
    d = ImageDraw.Draw(out)
    ft = ImageFont.truetype(SONG, 26)
    fl = ImageFont.truetype(TIMES, 26)

    def subcap(y, tag, name):
        # 分图题：编号 (a) 用 Times New Roman，名称用宋体，整体居中
        w1, w2 = d.textlength(tag + " ", font=fl), d.textlength(name, font=ft)
        x0 = (W - w1 - w2) / 2
        d.text((x0, y), tag + " ", fill="black", font=fl, anchor="lm")
        d.text((x0 + w1, y), name, fill="black", font=ft, anchor="lm")

    subcap(a.height + pad / 2 + 2, "(a)", "依据不足")
    subcap(a.height + pad + 5 + b.height + pad / 2 + 2, "(b)", "非法律问题")
    out.save(os.path.join(OUT, "fig_ui_special.png"), dpi=(300, 300))


if __name__ == "__main__":
    which = set(sys.argv[1:])
    funcs = {k: v for k, v in globals().items() if k.startswith("fig_") and callable(v)}
    funcs["shots"] = shots
    for k, fn in funcs.items():
        if not which or k in which:
            fn()
            print("ok", k)
