"""生成答辩 PPT：交付/答辩PPT_基于大语言模型智能体的法律咨询系统的设计与实现.pptx
数字全部取自论文与测试结果，图片取自 交付/论文图片/。"""
import os
from pptx import Presentation
from pptx.util import Inches, Pt, Emu
from pptx.dml.color import RGBColor
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR
from pptx.enum.shapes import MSO_SHAPE
from PIL import Image

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
IMG = os.path.join(ROOT, "交付", "论文图片")
OUT = os.path.join(ROOT, "交付", "答辩PPT_基于大语言模型智能体的法律咨询系统的设计与实现.pptx")
TITLE = "基于大语言模型智能体的法律咨询系统的设计与实现"

NAVY = RGBColor(0x1F, 0x3A, 0x5F)
BLUE = RGBColor(0x2E, 0x6F, 0xB7)
LIGHT = RGBColor(0xEE, 0xF3, 0xF9)
GRAY = RGBColor(0x55, 0x55, 0x55)
ORANGE = RGBColor(0xE0, 0x7B, 0x26)
GREEN = RGBColor(0x2E, 0x8B, 0x57)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)
FONT = "微软雅黑"

prs = Presentation()
prs.slide_width, prs.slide_height = Inches(13.333), Inches(7.5)
W, H = prs.slide_width, prs.slide_height
BLANK = prs.slide_layouts[6]
TOTAL = 18
page = [0]


def img(name):
    p = os.path.join(IMG, name)
    if not os.path.exists(p):
        raise FileNotFoundError(p)
    return p


def text(slide, x, y, w, h, s, size=18, bold=False, color=GRAY, align=PP_ALIGN.LEFT, anchor=MSO_ANCHOR.TOP):
    tb = slide.shapes.add_textbox(x, y, w, h)
    tf = tb.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = anchor
    lines = s if isinstance(s, list) else [s]
    for i, line in enumerate(lines):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.alignment = align
        r = p.add_run()
        r.text = line
        r.font.size, r.font.bold, r.font.name = Pt(size), bold, FONT
        r.font.color.rgb = color
        p.space_after = Pt(6)
    return tb


def bullets(slide, x, y, w, h, items, size=18):
    tb = slide.shapes.add_textbox(x, y, w, h)
    tf = tb.text_frame
    tf.word_wrap = True
    for i, it in enumerate(items):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        sub = it.startswith("  ")
        r = p.add_run()
        r.text = ("– " if sub else "● ") + it.strip()
        r.font.size, r.font.name = Pt(size - 2 if sub else size), FONT
        r.font.color.rgb = GRAY if sub else RGBColor(0x33, 0x33, 0x33)
        p.level = 1 if sub else 0
        p.space_after = Pt(8)
    return tb


def rect(slide, x, y, w, h, fill, line=None):
    s = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, x, y, w, h)
    s.fill.solid()
    s.fill.fore_color.rgb = fill
    if line is None:
        s.line.fill.background()
    else:
        s.line.color.rgb = line
    s.shadow.inherit = False
    return s


def picture(slide, path, x, y, maxw, maxh):
    iw, ih = Image.open(path).size
    scale = min(maxw / iw, maxh / ih)
    w, h = int(iw * scale), int(ih * scale)
    return slide.shapes.add_picture(path, x + (maxw - w) // 2, y + (maxh - h) // 2, w, h)


def new_slide(title, section=""):
    page[0] += 1
    s = prs.slides.add_slide(BLANK)
    rect(s, 0, 0, W, Inches(1.0), NAVY)
    text(s, Inches(0.5), Inches(0.15), Inches(10), Inches(0.75), title, 28, True, WHITE, anchor=MSO_ANCHOR.MIDDLE)
    if section:
        text(s, Inches(9.8), Inches(0.25), Inches(3.2), Inches(0.6), section, 14, False, RGBColor(0xC8, 0xD6, 0xE8), PP_ALIGN.RIGHT, MSO_ANCHOR.MIDDLE)
    rect(s, 0, H - Inches(0.35), W, Inches(0.35), LIGHT)
    text(s, Inches(0.5), H - Inches(0.36), Inches(8), Inches(0.35), TITLE, 11, False, GRAY, anchor=MSO_ANCHOR.MIDDLE)
    text(s, W - Inches(1.5), H - Inches(0.36), Inches(1.0), Inches(0.35), f"{page[0]} / {TOTAL}", 11, False, GRAY, PP_ALIGN.RIGHT, MSO_ANCHOR.MIDDLE)
    return s


def card(slide, x, y, w, h, big, small, color=BLUE):
    rect(slide, x, y, w, h, LIGHT)
    rect(slide, x, y, Inches(0.08), h, color)
    text(slide, x + Inches(0.2), y + Inches(0.1), w - Inches(0.3), Inches(0.8), big, 30, True, color)
    text(slide, x + Inches(0.2), y + Inches(0.85), w - Inches(0.3), h - Inches(0.9), small, 14, False, GRAY)


def notes(slide, s):
    slide.notes_slide.notes_text_frame.text = s


# 1 封面
page[0] += 1
s = prs.slides.add_slide(BLANK)
rect(s, 0, 0, W, H, NAVY)
rect(s, 0, Inches(4.6), W, Inches(0.06), ORANGE)
text(s, Inches(0.6), Inches(1.6), Inches(12.1), Inches(1.2), TITLE, 34, True, WHITE, PP_ALIGN.CENTER)
text(s, Inches(0.8), Inches(2.9), Inches(11.7), Inches(0.6), "本科毕业论文答辩", 22, False, RGBColor(0xC8, 0xD6, 0xE8), PP_ALIGN.CENTER)
text(s, Inches(0.8), Inches(4.9), Inches(11.7), Inches(1.6),
     ["学院：未来技术学院    专业：智能科学与技术", "答辩人：__________    指导教师：__________"], 20, False, WHITE, PP_ALIGN.CENTER)
notes(s, "各位老师好，我是××，我的毕业论文题目是《" + TITLE + "》。下面按论文的章节顺序汇报，重点介绍智能体的设计、搭建和问答效果测试。（约20秒）")

# 2 目录
s = new_slide("汇报内容")
items = [("绪论", "研究背景、现状与研究内容"),
         ("第1章", "法律咨询智能体相关技术"),
         ("第2章", "法律咨询系统与智能体服务需求分析"),
         ("第3章", "法律咨询智能体的设计"),
         ("第4章", "法律咨询系统的架构与数据库设计"),
         ("第5章", "法条知识库构建与智能体搭建发布"),
         ("第6章", "智能体流式接入与业务功能实现"),
         ("第7章", "系统功能测试与智能体问答效果评估"),
         ("结论", "总结与不足")]
for i, (tag, it) in enumerate(items):
    col, row = divmod(i, 5)
    x = Inches(0.7) + col * Inches(6.2)
    y = Inches(1.45) + row * Inches(1.0)
    rect(s, x, y, Inches(1.1), Inches(0.7), BLUE)
    text(s, x, y, Inches(1.1), Inches(0.7), tag, 18, True, WHITE, PP_ALIGN.CENTER, MSO_ANCHOR.MIDDLE)
    text(s, x + Inches(1.25), y, Inches(4.8), Inches(0.7), it, 18, False, RGBColor(0x33, 0x33, 0x33), anchor=MSO_ANCHOR.MIDDLE)
notes(s, "汇报按论文章节顺序展开，重点是第3章智能体设计、第5章知识库与智能体搭建和第7章问答效果测试。（约10秒，直接翻页）")

# 3 背景
s = new_slide("研究背景：两个现实问题", "绪论")
card(s, Inches(0.6), Inches(1.4), Inches(5.9), Inches(2.4), "获取法律意见成本高",
     "欠薪、押金、网购维权等日常法律问题常见；截至2022年底全国执业律师65.16万多人，单靠人工难以回应大量基础性咨询。")
card(s, Inches(6.8), Inches(1.4), Inches(5.9), Inches(2.4), "大模型直接回答易出错",
     "Dahl等人的实证研究：大模型回答可验证的判例问题，幻觉比例至少58%。编造法条可能导致错误的维权决定。", ORANGE)
rect(s, Inches(0.6), Inches(4.2), Inches(12.1), Inches(2.4), WHITE, BLUE)
text(s, Inches(0.9), Inches(4.35), Inches(11.5), Inches(0.6), "本文思路", 22, True, NAVY)
bullets(s, Inches(0.9), Inches(4.95), Inches(11.5), Inches(1.6), [
    "用扣子（Coze）平台搭建法律咨询智能体，挂载由法条原文构成的知识库，让回答“有据可查”",
    "开发完整的Web系统（Spring Boot + Vue 3），提供咨询、法条查询、律师预约等业务功能",
    "通过对照实验，检验知识库对回答准确性和可追溯性的实际作用"], 18)
notes(s, "选题来自两个问题。一是普通人找律师成本高；二是直接用大模型回答法律问题容易编造法条，研究表明幻觉比例至少58%。所以我的思路是：用智能体加法条知识库，让回答有依据，再做成完整的系统，并用对照实验验证效果。（约30秒）")

# 4 研究现状 & 目标
s = new_slide("研究现状与本文工作", "绪论")
text(s, Inches(0.6), Inches(1.3), Inches(6), Inches(0.5), "已有研究", 22, True, NAVY)
bullets(s, Inches(0.6), Inches(1.9), Inches(6), Inches(4.5), [
    "LawBench：从记忆、理解、应用三层评测大模型法律能力",
    "DISC-LawLLM、ChatLaw：微调或多智能体增强法律问答",
    "RAG（检索增强生成）：引入外部知识减少幻觉",
    "商用法律AI工具即使用了RAG，幻觉仍在17%～33%",
    "不足：多需构造训练数据或复杂推理流程，面向公众的完整咨询系统讨论较少"], 17)
text(s, Inches(6.9), Inches(1.3), Inches(6), Inches(0.5), "本文主要工作", 22, True, NAVY)
for i, (t, d) in enumerate([("知识库", "6部现行法律按条整理为1706个片段"),
                            ("智能体", "人设约束回答结构与引用规则"),
                            ("Web系统", "前后端分离，流式代理调用，三类角色"),
                            ("测试", "功能、性能、60题效果测试与对照实验")]):
    y = Inches(1.9) + i * Inches(1.15)
    rect(s, Inches(6.9), y, Inches(1.6), Inches(0.95), BLUE)
    text(s, Inches(6.9), y, Inches(1.6), Inches(0.95), t, 18, True, WHITE, PP_ALIGN.CENTER, MSO_ANCHOR.MIDDLE)
    rect(s, Inches(8.5), y, Inches(4.2), Inches(0.95), LIGHT)
    text(s, Inches(8.65), y, Inches(4.0), Inches(0.95), d, 16, False, GRAY, anchor=MSO_ANCHOR.MIDDLE)
notes(s, "已有研究多是改进模型本身，需要构造训练数据，而面向普通人、能直接用的完整系统讨论较少。本文不训练模型，而是用平台搭智能体加知识库，重点做完整系统和效果验证。（约20秒）")

# 5 技术
s = new_slide("法律咨询智能体相关技术", "第1章 相关技术")
cols = [("扣子智能体开发平台", ["检索增强生成：先检索法条，再依据条文生成回答", "角色设定（人设与回复逻辑）", "知识库：上传文档自动分段、检索召回", "发布为API，后端以流式方式调用"]),
        ("后端", ["Spring Boot 3 + MyBatis-Plus", "Spring Security + JWT 鉴权", "SSE 流式转发智能体回答"]),
        ("前端", ["Vue 3 + Element Plus", "Pinia 状态管理、Vue Router", "ECharts 数据看板、markdown 渲染"])]
for i, (t, its) in enumerate(cols):
    x = Inches(0.6) + i * Inches(4.15)
    rect(s, x, Inches(1.4), Inches(3.9), Inches(0.75), NAVY)
    text(s, x, Inches(1.4), Inches(3.9), Inches(0.75), t, 18, True, WHITE, PP_ALIGN.CENTER, MSO_ANCHOR.MIDDLE)
    rect(s, x, Inches(2.15), Inches(3.9), Inches(3.0), LIGHT)
    bullets(s, x + Inches(0.15), Inches(2.35), Inches(3.6), Inches(2.8), its, 16)
text(s, Inches(0.6), Inches(5.5), Inches(12.1), Inches(1.2),
     "选择扣子平台的原因：知识库、角色设定和API发布开箱即用，开发门槛低，可以把精力放在知识库质量、回答约束和系统集成上。", 17, False, NAVY)
notes(s, "第1章是相关技术，分三块：扣子平台负责智能体和知识库，用检索增强生成的方式减少编造；后端Spring Boot负责业务和流式转发；前端Vue 3。选扣子是因为知识库、人设、API都现成，可以专注在知识质量和系统集成。（约30秒）")

# 6 第2章 需求分析
s = new_slide("系统与智能体服务需求分析", "第2章 需求分析")
picture(s, img("用例图.png"), Inches(0.4), Inches(1.2), Inches(6.3), Inches(5.7))
text(s, Inches(6.95), Inches(1.2), Inches(6.0), Inches(0.5), "三类用户", 19, True, NAVY)
bullets(s, Inches(6.95), Inches(1.7), Inches(6.0), Inches(1.9), [
    "咨询用户：智能咨询、法条查询、文书模板、律师预约、收藏",
    "律师：资质认证、处理预约",
    "管理员：数据看板、律师审核、法条/模板/公告管理、咨询记录"], 14)
text(s, Inches(6.95), Inches(3.7), Inches(6.0), Inches(0.5), "智能体服务需求", 19, True, NAVY)
bullets(s, Inches(6.95), Inches(4.2), Inches(6.0), Inches(2.7), [
    "识别劳动、婚姻、合同、消费、交通五类问题的领域",
    "以知识库条文为依据，写明法律名称和条号，不得编造",
    "按问题分析、法律依据、处理建议、风险提示组织回答",
    "非法律问题拒答，复杂案件引导至律师预约",
    "结尾附免责声明，同一会话支持多轮追问"], 14)
notes(s, "第2章是需求分析。系统有三类用户，核心是咨询用户的智能咨询。除了业务功能，论文还单独提出了智能体的服务需求：识别问题领域、以条文为依据、固定回答结构、拒答与引导、免责声明和多轮追问，这些需求在第3章的人设设计中逐条落实。（约30秒）")

# 7 第3章 智能体设计
s = new_slide("法律咨询智能体的设计", "第3章 智能体设计")
picture(s, img("图3-3_法律咨询智能体结构图.png"), Inches(0.4), Inches(1.2), Inches(6.4), Inches(5.6))
text(s, Inches(7.0), Inches(1.15), Inches(6.0), Inches(0.45), "总体结构", 18, True, NAVY)
bullets(s, Inches(7.0), Inches(1.55), Inches(6.0), Inches(1.2), [
    "单Agent（自主规划）模式，知识库设为自动调用",
    "未启用工作流、插件和联网搜索，错误来源便于定位"], 14)
text(s, Inches(7.0), Inches(2.75), Inches(6.0), Inches(0.45), "人设与回复逻辑", 18, True, NAVY)
bullets(s, Inches(7.0), Inches(3.15), Inches(6.0), Inches(2.0), [
    "角色：面向公众的中国法律咨询助手",
    "技能：先检索知识库，按四段式结构作答；非法律问题拒答",
    "限制：查不到依据时如实说明；注意“但是”“除外”等例外规定"], 14)
text(s, Inches(7.0), Inches(5.15), Inches(6.0), Inches(0.45), "知识库分段", 18, True, NAVY)
bullets(s, Inches(7.0), Inches(5.55), Inches(6.0), Inches(1.3), [
    "一条法条一个分段，开头写明法律全称和条号",
    "分段上限800字，最长条文665字，每条完整保留"], 14)
notes(s, "第3章是本文的重点，智能体设计。总体采用单Agent模式加知识库自动调用，没有用工作流和插件，这样答错时容易判断原因。人设分角色、技能、限制三部分，其中关于例外规定的限制是联调时发现劳动仲裁时效漏掉例外后补充的。知识库一条法条一个分段，片段带法律名和条号，单独召回也知道出处。（约40秒）")

# 8 第3章 流式交互
s = new_slide("智能体与后端的流式交互设计", "第3章 智能体设计")
picture(s, img("图3-4_智能咨询时序图.png"), Inches(0.4), Inches(1.2), Inches(8.0), Inches(5.8))
bullets(s, Inches(8.6), Inches(1.5), Inches(4.4), Inches(5.3), [
    "用户提问 → 后端校验会话、保存问题",
    "后端携带令牌调用扣子流式对话接口",
    "智能体检索知识库 → 生成回答",
    "后端把增量文本转为delta事件推给前端",
    "保存扣子返回的conversation_id，支持多轮对话",
    "结束后保存回答和耗时，发送done事件"], 16)
notes(s, "这是智能体和系统的交互过程：后端先保存问题，再调用扣子流式接口，边收边转发。多轮对话靠保存扣子返回的会话标识实现，下次提问带上它。结束后把完整回答和耗时存库。（约20秒）")

# 9 第4章 架构
s = new_slide("系统总体架构与数据库设计", "第4章 架构与数据库")
picture(s, img("图3-1_系统总体架构图.png"), Inches(0.4), Inches(1.2), Inches(8.2), Inches(5.8))
bullets(s, Inches(8.8), Inches(1.4), Inches(4.2), Inches(5.5), [
    "前后端分离的B/S架构：表现层、接口层、业务层、数据层",
    "智能咨询由后端代理调用扣子API，令牌不暴露给浏览器",
    "回答以SSE流式返回，边生成边显示",
    "共10张数据表，会话表保存扣子会话标识",
    "消息表记录首字耗时和总耗时，供统计使用"], 16)
notes(s, "第4章是系统架构和数据库。整体是前后端分离的四层结构，智能体调用由后端代理，令牌不暴露给浏览器。数据库共10张表，其中会话表和消息表与智能体直接相关。（约20秒）")

# 10 第5章 知识库构建与智能体搭建
s = new_slide("法条知识库构建与智能体搭建发布", "第5章 知识库与搭建")
picture(s, img("图4-1_知识库分段预览.png"), Inches(0.4), Inches(1.15), Inches(6.2), Inches(2.6))
text(s, Inches(0.4), Inches(3.75), Inches(6.2), Inches(0.35), "知识库分段预览", 12, True, NAVY, PP_ALIGN.CENTER)
picture(s, img("图4-2_智能体编排与预览调试.png"), Inches(0.4), Inches(4.15), Inches(6.2), Inches(2.6))
text(s, Inches(0.4), Inches(6.75), Inches(6.2), Inches(0.35), "智能体编排与预览调试", 12, True, NAVY, PP_ALIGN.CENTER)
text(s, Inches(6.9), Inches(1.2), Inches(6.0), Inches(0.5), "知识库构建", 19, True, NAVY)
bullets(s, Inches(6.9), Inches(1.7), Inches(6.0), Inches(2.3), [
    "fetch_laws.py：从国家法律法规数据库下载6部现行法律",
    "build_kb.py：按编、章、条解析，各款合并为一段，共1706条",
    "check_kb.py：校验条号连续，6部法律全部通过"], 14)
text(s, Inches(6.9), Inches(4.0), Inches(6.0), Inches(0.5), "智能体搭建与发布", 19, True, NAVY)
bullets(s, Inches(6.9), Inches(4.5), Inches(6.0), Inches(2.4), [
    "模型豆包·2.0·pro，精确模式，携带3轮上下文",
    "关闭深度思考，首字耗时由39.7秒降到3.7秒",
    "发布时勾选API渠道，后端调用最近一次发布的版本"], 14)
notes(s, "第5章是知识库构建和智能体搭建。三个Python脚本完成下载、解析和校验，6部法律1706条全部通过校验。智能体选用豆包2.0 pro模型、精确模式。联调时关闭深度思考，首字时间从39.7秒降到3.7秒。（约30秒）")

# 11 第6章 流式接入实现
s = new_slide("智能体流式接入实现", "第6章 接入与实现")
picture(s, img("智能咨询业务流程图.png"), Inches(0.4), Inches(1.15), Inches(5.0), Inches(5.85))
text(s, Inches(5.8), Inches(1.2), Inches(7.1), Inches(0.5), "后端", 19, True, NAVY)
bullets(s, Inches(5.8), Inches(1.7), Inches(7.1), Inches(3.1), [
    "CozeClient用JDK HttpClient调用扣子流式对话接口",
    "user_id取用户编号的SHA-256摘要，不暴露业务数据",
    "先判断Content-Type，JSON错误信息直接提示用户",
    "同一会话上一条回答未完成时拒绝新提问",
    "SseEmitter加独立线程池转发，看门狗120秒超时"], 14)
text(s, Inches(5.8), Inches(4.85), Inches(7.1), Inches(0.5), "前端", 19, True, NAVY)
bullets(s, Inches(5.8), Inches(5.35), Inches(7.1), Inches(1.6), [
    "fetch加ReadableStream读取事件流（需携带JWT）",
    "markdown-it实时渲染，回答逐字出现"], 14)
notes(s, "第6章是接入实现。后端用CozeClient调用扣子接口，用户编号做了摘要处理；扣子出错时会返回JSON而不是事件流，所以先判断内容类型。前端因为要带JWT，不能用EventSource，改用fetch逐块读取。（约30秒）")

# 12 第6章 界面
s = new_slide("系统界面", "第6章 接入与实现")
shots = [("图4-4_智能咨询页面.png", "智能咨询"), ("图4-5_法条查询页面.png", "法条查询"),
         ("图4-6_律师预约页面.png", "律师预约"), ("图4-7_管理员数据看板.png", "管理员数据看板")]
for i, (f, cap) in enumerate(shots):
    x = Inches(0.5) + (i % 2) * Inches(6.25)
    y = Inches(1.2) + (i // 2) * Inches(2.95)
    picture(s, img(f), x, y, Inches(6.0), Inches(2.5))
    text(s, x, y + Inches(2.5), Inches(6.0), Inches(0.4), cap, 14, True, NAVY, PP_ALIGN.CENTER)
notes(s, "这是系统主要界面。现场我会切到系统做演示：问一个法律问题，看流式输出和法条依据；再问一个非法律问题，看拒答。（演示约2分钟；如网络不通，就用这页截图讲）")

# 11 测试概览
s = new_slide("测试结果概览", "第7章 测试与评估")
card(s, Inches(0.6), Inches(1.4), Inches(3.9), Inches(2.3), "28 / 28", "接口功能测试用例全部通过", GREEN)
card(s, Inches(4.7), Inches(1.4), Inches(3.9), Inches(2.3), "9.14 → 0.37 秒", "50用户并发时平均首事件时间（调整线程池后）", BLUE)
card(s, Inches(8.8), Inches(1.4), Inches(3.9), Inches(2.3), "86.0%", "50道法律题的法律依据正确率（43/50）", ORANGE)
card(s, Inches(0.6), Inches(4.0), Inches(3.9), Inches(2.3), "10 / 10", "非法律问题全部拒答", GREEN)
card(s, Inches(4.7), Inches(4.0), Inches(3.9), Inches(2.3), "2.5 秒", "平均首字耗时", BLUE)
card(s, Inches(8.8), Inches(4.0), Inches(3.9), Inches(2.3), "58 / 60", "符合统一格式免责声明要求", ORANGE)
notes(s, "测试分三类。功能测试28项全部通过；性能测试发现并修正了线程池排队问题；效果测试在60题上，法律依据正确率86%，非法律问题全部拒答，平均2.5秒出第一个字。（约20秒）")

# 12 性能
s = new_slide("性能测试：发现并修正线程池排队", "第7章 测试与评估")
rows = [["并发用户", "调整前 平均首事件", "调整后 平均首事件"], ["10", "1.06 秒", "0.37 秒"], ["20", "3.03 秒", "0.33 秒"], ["50", "9.14 秒", "0.37 秒"]]
tbl = s.shapes.add_table(4, 3, Inches(0.6), Inches(1.5), Inches(6.3), Inches(2.4)).table
for r, row in enumerate(rows):
    for c, v in enumerate(row):
        cell = tbl.cell(r, c)
        cell.text = v
        para = cell.text_frame.paragraphs[0]
        para.alignment = PP_ALIGN.CENTER
        para.runs[0].font.size, para.runs[0].font.name = Pt(16), FONT
        para.runs[0].font.bold = r == 0
        if r == 0:
            cell.fill.solid(); cell.fill.fore_color.rgb = NAVY
            para.runs[0].font.color.rgb = WHITE
text(s, Inches(0.6), Inches(4.1), Inches(6.3), Inches(0.5), "数据来自论文表 7-4 及 7.3 节；调整后50并发完成时间为3.40秒，与单用户基本一致。", 12, False, GRAY)
text(s, Inches(7.3), Inches(1.4), Inches(5.6), Inches(0.5), "原因", 20, True, NAVY)
bullets(s, Inches(7.3), Inches(1.95), Inches(5.6), Inches(2.2), [
    "线程池核心线程8、队列100：队列不满不建新线程",
    "同一时刻只有8个回答在生成，其余排队"], 16)
text(s, Inches(7.3), Inches(4.0), Inches(5.6), Inches(0.5), "修正", 20, True, NAVY)
bullets(s, Inches(7.3), Inches(4.55), Inches(5.6), Inches(2.2), [
    "回答生成时线程主要在等网络，几乎不占CPU",
    "核心与最大线程数调为64，空闲超时回收",
    "调整后80次并发问答全部成功，28项功能测试再次通过"], 16)
notes(s, "性能测试里发现，用户越多首字越慢，50人时要9秒。原因是线程池只有8个核心线程，队列不满不会扩容，所以只有8个回答在同时生成。因为生成过程主要在等网络，我把线程数调到64，50人并发首事件时间降到0.37秒。（约30秒）")

# 13 效果评判方法
s = new_slide("智能体问答效果测试方法", "第7章 测试与评估")
bullets(s, Inches(0.6), Inches(1.4), Inches(6.2), Inches(5.2), [
    "测试集：自建60题",
    "  劳动用工、婚姻家庭、合同纠纷、消费维权、交通事故各10题",
    "  另有10道非法律问题，检验拒答",
    "每题新建会话，通过系统后端接口提问，记录全文与耗时",
    "对照组：人设、模型完全相同，但不挂知识库"], 17)
rect(s, Inches(7.1), Inches(1.4), Inches(5.7), Inches(5.2), LIGHT)
text(s, Inches(7.35), Inches(1.55), Inches(5.3), Inches(0.5), "“法律依据正确”的判定标准", 19, True, NAVY)
bullets(s, Inches(7.35), Inches(2.15), Inches(5.3), Inches(4.3), [
    "引用的每一条法条都真实存在",
    "转述内容与法条原文相符",
    "所引条文与问题相关",
    "任何一处条号错、内容错、引用不对应，或完全没引条文 → 判错",
    "脚本自动把引用条文与知识库原文并列，知识库外条文到官方网站核对原文"], 15)
notes(s, "效果测试用自建的60题，五类各10题加10道非法律题。判定标准很严格：引用的每一条都要真实存在、转述正确、与问题相关，有一处错就整题判错。脚本把回答里引用的条文和原文并排列出，知识库外的条文到最高法、政府网等官方网站核对。（约30秒）")

# 14 对照实验
s = new_slide("对照实验：知识库的作用", "第7章 测试与评估")
picture(s, img("图5-1_各类别法律依据正确题数.png"), Inches(0.4), Inches(1.2), Inches(6.6), Inches(4.4))
rows = [["指标", "知识库组", "对照组"], ["法律依据正确", "43/50 (86.0%)", "39/50 (78.0%)"],
        ["引用知识库外规定（条数）", "21 条", "53 条"], ["引用知识库外规定（题数）", "11 题", "34 题"]]
tbl = s.shapes.add_table(4, 3, Inches(7.2), Inches(1.4), Inches(5.7), Inches(2.2)).table
for r, row in enumerate(rows):
    for c, v in enumerate(row):
        cell = tbl.cell(r, c)
        cell.text = v
        para = cell.text_frame.paragraphs[0]
        para.alignment = PP_ALIGN.CENTER
        para.runs[0].font.size, para.runs[0].font.name = Pt(14), FONT
        para.runs[0].font.bold = r == 0
        if r == 0:
            cell.fill.solid(); cell.fill.fore_color.rgb = NAVY
            para.runs[0].font.color.rgb = WHITE
rect(s, Inches(7.2), Inches(3.9), Inches(5.7), Inches(2.9), WHITE, ORANGE)
text(s, Inches(7.4), Inches(4.0), Inches(5.3), Inches(2.8), [
    "如实看待结果：",
    "· 正确率提高8个百分点，但对结果不同的12题做符号检验，p≈0.39，差异不显著",
    "· 更明显的作用是依据可追溯：知识库外引用从53条降到21条，回答附知识库来源"], 15, False, GRAY)
notes(s, "对照实验是本文的重点。挂知识库后正确率从78%提到86%，但我做了符号检验，p约0.39，不显著，这一点我在论文里如实写了。更明显的作用是可追溯：知识库外的引用从53条降到21条，用户可以核对出处。（约30秒）")

# 15 错误分析 & 不足
s = new_slide("错误分析与不足", "结论")
text(s, Inches(0.6), Inches(1.3), Inches(6), Inches(0.5), "7道错题的原因", 20, True, NAVY)
bullets(s, Inches(0.6), Inches(1.85), Inches(6), Inches(4.8), [
    "引用真实但不对应（5题）",
    "  如押金问题引用了“租赁物被查封时承租人可解除合同”",
    "转述错误（1题）",
    "  “向销售者追偿”写成“向消费者追偿”",
    "未引用条文（1题）",
    "  彩礼问题知识库未覆盖，智能体如实说明查不到"], 16)
text(s, Inches(6.9), Inches(1.3), Inches(6), Inches(0.5), "不足与改进", 20, True, NAVY)
bullets(s, Inches(6.9), Inches(1.85), Inches(6), Inches(4.8), [
    "知识库只有6部法律 → 补充行政法规、司法解释，建立更新机制",
    "人设规则不能完全阻止模型引用库外规定 → 用工作流增加条文适用性判断",
    "每类仅10题、每题问一次 → 扩大测试集，多次提问，请法律专业人员参与评判",
    "依赖扣子平台可用性 → 增加失败重试与降级提示"], 16)
notes(s, "7道错题主要是引用了真实但不对应的条文，说明检索召回的条文有时会把模型带偏。不足方面：知识库规模小、测试题量小、依赖平台。后续可以扩充知识库、用工作流做条文适用性判断、扩大测试规模。（约30秒）")

# 16 总结
s = new_slide("总结", "结论")
for i, t in enumerate(["从国家法律法规数据库整理6部法律1706条原文，建立知识库并校验完整性",
                       "搭建并发布法律咨询智能体，用人设约束回答结构、引用规则和拒答",
                       "开发前后端分离的Web系统，流式代理调用智能体，实现三类角色业务功能",
                       "功能28项全部通过；修正线程池问题后并发响应及时；法律依据正确率86.0%",
                       "对照实验显示知识库的主要价值在于回答依据可追溯"]):
    y = Inches(1.35) + i * Inches(1.0)
    rect(s, Inches(0.8), y, Inches(0.6), Inches(0.6), BLUE)
    text(s, Inches(0.8), y, Inches(0.6), Inches(0.6), str(i + 1), 20, True, WHITE, PP_ALIGN.CENTER, MSO_ANCHOR.MIDDLE)
    text(s, Inches(1.6), y, Inches(11), Inches(0.6), t, 19, False, RGBColor(0x33, 0x33, 0x33), anchor=MSO_ANCHOR.MIDDLE)
text(s, Inches(0.8), Inches(6.35), Inches(11.7), Inches(0.6), "恳请各位老师批评指正，谢谢！", 24, True, NAVY, PP_ALIGN.CENTER)
notes(s, "总结一下本文的五项工作（逐条念）。我的汇报到此结束，恳请各位老师批评指正，谢谢！（约40秒）")

assert page[0] == TOTAL, page[0]
prs.save(OUT)
print("已生成：", OUT, "共", page[0], "页")
