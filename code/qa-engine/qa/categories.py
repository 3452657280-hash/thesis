"""问题类别定义，以及条文到类别的映射规则。

五个类别与开题报告一致：劳动、消费、合同借贷、交通事故、婚姻家庭。
每条条文按"法律名称 + 所在编/章"归入某一类别的检索范围；
民法典中不属于这五类纠纷的部分（总则编大部分、物权编、人格权编、侵权责任编其他章等）
标为 general，不参与分类训练，也不进入任何类别的检索范围，只在法条查询功能中使用。
"""
from dataclasses import dataclass, field

CIVIL = "中华人民共和国民法典"
LABOR_LAWS = ("中华人民共和国劳动法", "中华人民共和国劳动合同法", "中华人民共和国劳动争议调解仲裁法")
CONSUMER_LAW = "中华人民共和国消费者权益保护法"
TRAFFIC_LAW = "中华人民共和国道路交通安全法"


@dataclass(frozen=True)
class Category:
    code: str
    name: str
    desc: str
    advice: tuple = field(default_factory=tuple)
    risk: tuple = field(default_factory=tuple)


CATEGORIES = [
    Category(
        "labor", "劳动", "劳动合同、工资报酬、加班、社会保险、解除劳动关系与经济补偿、劳动仲裁",
        advice=(
            "先整理并保留证据，包括劳动合同、工资流水或工资条、考勤记录、社保缴纳记录以及与单位的聊天记录、通知文件。",
            "可以先与用人单位协商；协商不成的，可以向本单位劳动争议调解委员会或基层调解组织申请调解，也可以向劳动保障行政部门投诉。",
            "不愿调解或调解不成的，可以向劳动争议仲裁委员会申请仲裁，对仲裁裁决不服的再向人民法院起诉。",
        ),
        risk=(
            "劳动争议申请仲裁的时效期间一般为一年，从知道或者应当知道权利被侵害之日起计算，请注意及时主张。",
        ),
    ),
    Category(
        "consumer", "消费", "网购与线下购物、商品质量、虚假宣传、退换货、预付卡、经营者欺诈赔偿",
        advice=(
            "保留购物凭证、订单截图、商品实物照片、宣传页面和与商家的沟通记录。",
            "可以先与经营者协商和解，也可以请求消费者协会或者依法成立的其他调解组织调解。",
            "协商不成的，可以向有关行政部门投诉，根据与经营者达成的仲裁协议申请仲裁，或者向人民法院提起诉讼。",
        ),
        risk=(
            "主张惩罚性赔偿需要证明经营者存在欺诈等情形，证据不足时可能只能获得退货、更换、修理或损失赔偿。",
        ),
    ),
    Category(
        "contract", "合同借贷", "合同订立与效力、违约责任、定金、租赁、借款、保证担保、承揽装修、诉讼时效",
        advice=(
            "整理合同文本、转账记录、借条或收据、聊天记录等能证明双方约定和履行情况的材料。",
            "先书面催告对方履行或协商解决，协商不成的，可以向人民法院起诉，合同约定了仲裁的按约定申请仲裁。",
            "主张违约金、定金或损失赔偿时，注意区分合同约定和法律规定的计算方式。",
        ),
        risk=(
            "向人民法院请求保护民事权利的诉讼时效期间一般为三年，超过时效对方可以提出不履行义务的抗辩。",
        ),
    ),
    Category(
        "traffic", "交通事故", "道路交通事故处理、责任认定、赔偿项目、交强险、肇事逃逸、酒驾",
        advice=(
            "事故发生后应立即停车、保护现场、抢救受伤人员并报警，注意保存事故认定书、病历、费用票据和误工证明。",
            "损害赔偿可以先由双方协商，也可以请求公安机关交通管理部门调解，协商或调解不成的，可以向人民法院起诉。",
            "涉及机动车的，先由承保机动车交通事故责任强制保险的保险公司在责任限额内赔偿，不足部分再按过错分担。",
        ),
        risk=(
            "交通事故认定书是处理赔偿的重要证据，对认定结论有异议的应及时提出；人身损害赔偿的诉讼时效一般为三年。",
        ),
    ),
    Category(
        "family", "婚姻家庭", "结婚离婚、夫妻财产与债务、子女抚养、赡养、家庭暴力、继承与遗嘱",
        advice=(
            "整理结婚证、户口簿、财产登记材料、银行流水和与家庭成员沟通的记录。",
            "可以先协商或请求人民调解委员会调解；协议离婚的到婚姻登记机关办理，协商不成的可以向人民法院起诉。",
            "涉及继承的，先确认是否有遗嘱或遗赠扶养协议，没有的按法定继承顺序处理。",
        ),
        risk=(
            "婚姻家庭纠纷往往涉及证据认定和具体情节，财产分割、抚养权归属等由法院结合实际情况判决，结果可能与条文的一般规定有差别。",
        ),
    ),
]

CATEGORY_BY_CODE = {c.code: c for c in CATEGORIES}
CODES = [c.code for c in CATEGORIES]
NAME_TO_CODE = {c.name: c.code for c in CATEGORIES}


def label_article(law: str, part: str, chapter: str) -> str:
    """按法律名称与所在编、章给条文打类别标签。返回类别 code 或 'general'。"""
    if law in LABOR_LAWS:
        return "labor"
    if law == CONSUMER_LAW:
        return "consumer"
    if law == TRAFFIC_LAW:
        return "traffic"
    if law != CIVIL:
        return "general"
    if "合同" in part:                       # 第三编 合同（通则、典型合同、准合同）
        return "contract"
    if "婚姻家庭" in part or "继承" in part:  # 第五编 婚姻家庭、第六编 继承
        return "family"
    if "侵权责任" in part:
        if "机动车交通事故责任" in chapter or "损害赔偿" in chapter:
            return "traffic"
        if "产品责任" in chapter:
            return "consumer"
        return "general"
    if "总" in part and "诉讼时效" in chapter:  # 总则编 第九章 诉讼时效，借贷纠纷中最常用
        return "contract"
    return "general"


def split_chapter(chapter: str):
    """把业务库 law_article.chapter 字段（"编·分编·章·节"，用"·"连接，缺的层级省略）拆回四个层级。

    返回 (part, subpart, chapter, section)。与 scripts/build_corpus.py 生成该字段的写法互逆，
    保证"管理端重建"与"服务启动时从 articles.json 建模"得到的条文完全相同。
    """
    part = subpart = chap = section = ""
    for p in (chapter or "").split("·"):
        p = p.strip()
        if not p:
            continue
        head = p.split(" ", 1)[0]
        if head.endswith("分编"):
            subpart = p
        elif head.endswith("编") or p == "附则":
            part = p
        elif head.endswith("章"):
            chap = p
        elif head.endswith("节"):
            section = p
    return part, subpart, chap, section


def article_from_row(law: str, article_no: str, num: int, chapter: str, text: str, category: str = None) -> dict:
    """业务库中的一行条文 → 引擎使用的条文记录（字段与 data/corpus/articles.json 一致）。"""
    part, subpart, chap, section = split_chapter(chapter)
    short = law.replace("中华人民共和国", "")
    return {"id": f"{short}-{num}", "law": law, "law_short": short, "article_no": article_no, "num": num,
            "part": part, "subpart": subpart, "chapter": chap, "section": section, "text": text,
            "category": category or label_article(law, part, chap)}
