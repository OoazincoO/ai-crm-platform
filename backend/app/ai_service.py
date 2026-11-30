"""AI 五功能：真实大模型优先、规则模拟降级。

统一链路：每个功能先算出规则模拟结果作为兜底，再经 _with_llm() 走
llm_client.generate()（OpenAI 兼容协议）尝试真实大模型：
- 模型返回包含全部必需字段的 JSON → 采用模型结果，source 标注 "llm"
- 无 Key / 超时 / 解析失败 / 字段不全 → 用规则结果，source 标注 "rule-mock"
结果由路由层写入 ai_record 留痕。
"""
import json
from datetime import datetime, timedelta

from sqlalchemy.orm import Session

from . import llm_client
from .models import Customer, FollowLog, Opportunity, Order, Product


def _with_llm(rule: dict, prompt: str, required: list) -> dict:
    """双通道合并：优先采用大模型结果，失败时原样返回规则模拟结果。

    这是五个 AI 功能共用的切换点——调用方先算好规则结果 rule（含
    source="rule-mock"），再把拼好的提示词 prompt 交到这里尝试大模型。

    参数：
        rule: 规则模拟算出的完整结果字典，作为兜底，也是合并的底稿。
        prompt: 已拼装好业务数据的提示词文本。
        required: 大模型结果必须齐全的字段名列表，同时用作 schema 提示
            传给 llm_client.generate()，告诉模型要返回哪些字段。

    返回：
        模型返回且 required 字段全部存在、且都不为 None/空字符串时，
        只用模型值覆盖 required 这几个字段（其余字段如 customer_id、
        total_spend 等确定性数据仍用规则结果，避免模型编造数字），
        并把 source 改标为 "llm"；其余任何情况（无 Key、调用异常、
        返回 None、字段缺失或为空）都原样返回 rule，即 source 保持
        "rule-mock"，实现静默降级。
    """
    try:
        # schema 只传字段名（值为空字符串占位），仅用于在提示词里列出必需字段
        llm = llm_client.generate(prompt, {k: "" for k in required})
    except Exception:
        # generate() 内部本已吞掉异常返回 None，这里再兜一层，保证 AI 功能永不因模型侧故障报错
        llm = None
    # 校验门槛：必需字段必须全在且非空，缺一律视为模型结果不可用
    if llm and all(k in llm and llm[k] not in (None, "") for k in required):
        merged = dict(rule)  # 以规则结果为底稿，只覆盖模型负责的字段
        for k in required:
            merged[k] = llm[k]
        merged["source"] = "llm"  # 来源标记在这里打上：采用模型结果 → "llm"
        return merged
    return rule  # 降级路径：返回规则结果，其 source 在各功能函数里已预置为 "rule-mock"


def _orders_of(db: Session, customer_id: int):
    """查某客户的全部订单（不限状态）。

    参数：db 数据库会话；customer_id 客户 ID。
    返回：Order 对象列表，无订单时为空列表。
    """
    return db.query(Order).filter(Order.customer_id == customer_id).all()


def _spend(orders):
    """按“已回款口径”汇总订单金额：只统计状态为已付款/已完成的订单。

    待付款、已取消的订单不计入消费额——画像、潜力评分、周报共用这一口径，
    保证三个功能里的金额数字互相一致。结果保留两位小数。
    """
    return round(sum(o.amount for o in orders if o.status in ("已付款", "已完成")), 2)


def profile(db: Session, customer: Customer) -> dict:
    """AI 功能一：客户画像。

    规则口径：以客户自带标签为基础，补上行业标签；按累计消费定价值等级
    （≥50000 高、≥10000 中、其余低，高消费再追加“高消费”标签）；订单
    ≥3 笔追加“复购型”，从未跟进追加“待跟进”；最后去重排序。
    大模型通道：提示词带上同样的统计数字，请模型重写 tags、value_level、
    basis 三个字段；消费额、订单数等数字字段始终用规则统计值。

    参数：db 数据库会话；customer 目标客户对象。
    返回：含 customer_id、tags、value_level、total_spend、order_count、
        follow_count、basis、source 的字典。
    """
    orders = _orders_of(db, customer.id)
    spend = _spend(orders)
    follows = db.query(FollowLog).filter(FollowLog.customer_id == customer.id).count()
    tags = list(customer.tags_json or [])
    if customer.industry:
        tags.append(customer.industry)
    if spend >= 50000:
        level, tags = "高", tags + ["高消费"]
    elif spend >= 10000:
        level = "中"
    else:
        level = "低"
    if len(orders) >= 3:
        tags.append("复购型")
    if follows == 0:
        tags.append("待跟进")
    rule = {
        "customer_id": customer.id, "customer_name": customer.name,
        "tags": sorted(set(tags)), "value_level": level,
        "total_spend": spend, "order_count": len(orders), "follow_count": follows,
        "basis": f"累计消费 {spend} 元、订单 {len(orders)} 笔、跟进 {follows} 次、客户等级标注为{customer.level}",
        "source": "rule-mock",
    }
    # 提示词拼装：把规则已算出的统计事实写进提示词，让模型基于真实数字生成，而不是凭空编造
    prompt = (f"请为以下客户生成画像。客户：{customer.name}（{customer.company or ''}，行业 {customer.industry or '未知'}，"
              f"等级标注 {customer.level}），累计消费 {spend} 元，订单 {len(orders)} 笔，跟进 {follows} 次。"
              f"请返回 JSON：tags（字符串数组，画像标签）、value_level（高/中/低）、basis（一句话依据）。")
    return _with_llm(rule, prompt, ["tags", "value_level", "basis"])


def script(db: Session, customer, scene: str, demand: str) -> dict:
    """AI 功能二：跟进话术与邮件模板。

    规则口径：用固定模板把客户名、公司、场景、诉求填进去，生成一段
    电话/微信话术和两封风格不同的邮件（一封邀约沟通、一封方案建议）。
    大模型通道：请模型重写 talk_script 与 email_templates 两个字段。

    参数：db 数据库会话（本函数规则逻辑实际未查库，保留统一签名）；
        customer 客户对象，可为 None（无指定客户时用通用称呼兜底）；
        scene 跟进场景；demand 客户诉求，可为空（默认按“业务升级”写）。
    返回：含 scene、demand、talk_script、email_templates（两封的列表）、
        source 的字典。
    """
    # customer 可为空：称呼退化为“您好”、公司退化为“贵公司”，保证模板不出现 None 字样
    name = customer.name if customer else "您好"
    company = customer.company if customer and customer.company else "贵公司"
    talk = (f"{name}您好，我是负责{company}的客户顾问。了解到您这边关于「{demand or '业务升级'}」的需求，"
            f"想约您用10分钟沟通一下{scene}的方案，我们已经为同类客户做过落地，效果不错，您看本周哪天方便？")
    email_a = f"主题：关于{demand or '合作方案'}的沟通邀请\n\n{name}您好：\n{talk}\n期待回复，谢谢！"
    email_b = (f"主题：{company}专属方案建议\n\n{name}您好：\n针对您提出的「{demand or '相关需求'}」，"
               f"我们整理了一份简要方案，附件为要点说明。如需详细演示，我可随时上门/线上讲解。\n祝商祺！")
    rule = {"scene": scene, "demand": demand, "talk_script": talk,
            "email_templates": [email_a, email_b], "source": "rule-mock"}
    prompt = (f"请为销售跟进生成话术与邮件模板。场景：{scene}；客户：{name}（{company}）；客户诉求：{demand or '业务升级'}。"
              f"请返回 JSON：talk_script（一段电话/微信跟进话术）、email_templates（两封邮件模板组成的字符串数组）。")
    return _with_llm(rule, prompt, ["talk_script", "email_templates"])


def potential(db: Session, customer: Customer) -> dict:
    """AI 功能三：客户潜力评分（0–100）。

    规则口径：四项加权——累计消费（每 2000 元 1 分，上限 40）、订单笔数
    （每笔 8 分，上限 25）、距上次跟进天数（≤30 天 20 分、≤90 天 10 分、
    更久 0 分；从未跟进按 999 天处理）、在途商机数（每个 8 分，上限 15，
    已成交/已流失的不算在途）；总分封顶 100，≥70 判为高潜力，并按分数段
    给出跟进建议。
    大模型通道：模型只需给 potential_score 与 suggestion；采用后还会做
    二次校验——分数强制转 int 并夹到 0–100，is_high_potential 一律按
    “分数 ≥70”在本地重算（不信模型给的布尔值）；转换失败则整体回退规则结果。

    参数：db 数据库会话；customer 目标客户对象。
    返回：含 customer_id、potential_score、is_high_potential、
        days_since_last_follow、open_opportunities、suggestion、source 的字典。
    """
    orders = _orders_of(db, customer.id)
    spend = _spend(orders)
    last_follow = (db.query(FollowLog).filter(FollowLog.customer_id == customer.id)
                   .order_by(FollowLog.id.desc()).first())
    days_since = (datetime.now() - last_follow.follow_time).days if last_follow else 999
    open_opps = (db.query(Opportunity)
                 .filter(Opportunity.customer_id == customer.id,
                         Opportunity.stage.notin_(["成交", "流失"])).count())
    score = 0
    score += min(40, int(spend / 2000))          # 消费金额最多 40 分
    score += min(25, len(orders) * 8)            # 订单频次最多 25 分
    score += 20 if days_since <= 30 else (10 if days_since <= 90 else 0)  # 近期活跃
    score += min(15, open_opps * 8)              # 在途商机
    score = min(100, score)
    advice = ("优先跟进：本周内安排一次深度沟通并给出方案报价" if score >= 70
              else "保持节奏：两周内做一次需求回访" if score >= 40
              else "低优先级：纳入月度触达名单，先培育需求")
    rule = {"customer_id": customer.id, "customer_name": customer.name,
            "potential_score": score, "is_high_potential": score >= 70,
            "days_since_last_follow": days_since, "open_opportunities": open_opps,
            "suggestion": advice, "source": "rule-mock"}
    prompt = (f"请评估客户转化潜力并打分（0-100）。客户：{customer.name}，累计消费 {spend} 元，订单 {len(orders)} 笔，"
              f"距上次跟进 {days_since} 天，在途商机 {open_opps} 个。"
              f"请返回 JSON：potential_score（0-100 整数）、is_high_potential（布尔，70 分以上为 true）、suggestion（一句跟进建议）。")
    out = _with_llm(rule, prompt, ["potential_score", "suggestion"])
    if out.get("source") == "llm":
        # 模型给的分数不可直接信：可能是字符串或越界值，本地强制归一化
        try:
            out["potential_score"] = max(0, min(100, int(out["potential_score"])))
            # 高潜力标记按归一化后的分数本地重算，保证分数与标记永远自洽
            out["is_high_potential"] = out["potential_score"] >= 70
        except Exception:
            return rule  # 分数连 int 都转不了 → 模型结果不可信，整体回退规则结果
    return out


def weekly_report(db: Session, user) -> dict:
    """AI 功能四：销售个人周报。

    规则口径：统计当前用户最近 7 天的跟进次数、名下新建/推进的商机
    （含其中已成交数）和订单，按已回款口径汇总销售额，套模板生成
    已完成/进展/问题/下周计划四段；本周无新商机时，“问题”一段会换成
    提醒加大新客户触达的版本。
    大模型通道：请模型重写 completed、progress、problems、next_plan
    四个文本字段，统计数字仍来自规则查询。

    参数：db 数据库会话；user 当前登录用户对象（按其 id 圈定统计范围）。
    返回：含 user_id、real_name、period（起止日期）、四段文本、source 的字典。
    """
    since = datetime.now() - timedelta(days=7)  # 统计窗口：最近 7 天
    follows = (db.query(FollowLog)
               .filter(FollowLog.user_id == user.id, FollowLog.created_at >= since).count())
    new_opps = (db.query(Opportunity)
                .filter(Opportunity.owner_id == user.id, Opportunity.created_at >= since).all())
    orders = (db.query(Order)
              .filter(Order.owner_id == user.id, Order.created_at >= since).all())
    won = sum(1 for o in new_opps if o.stage == "成交")
    amount = _spend(orders)
    rule = {
        "user_id": user.id, "real_name": user.real_name,
        "period": f"{since.date()} ~ {datetime.now().date()}",
        "completed": f"本周跟进客户 {follows} 次，新建/推进商机 {len(new_opps)} 个，成交 {won} 个",
        "progress": f"本周订单 {len(orders)} 笔，已回款口径销售额 {amount} 元",
        "problems": "部分商机停留阶段较久，需经理协助推进报价环节" if new_opps else "本周商机新增不足，需加大新客户触达",
        "next_plan": "跟进高潜力客户、推进方案报价阶段商机、完成待回款订单催收",
        "source": "rule-mock",
    }
    prompt = (f"请为销售「{user.real_name}」生成结构化周报。本周数据：跟进客户 {follows} 次，商机 {len(new_opps)} 个（成交 {won} 个），"
              f"订单 {len(orders)} 笔，已回款口径销售额 {amount} 元。"
              f"请返回 JSON：completed（已完成工作）、progress（业务进展）、problems（存在的问题）、next_plan（下周计划），每项一到两句话。")
    return _with_llm(rule, prompt, ["completed", "progress", "problems", "next_plan"])


def recommend(db: Session, customer: Customer, top_n: int = 3) -> dict:
    """AI 功能五：商品推荐。

    规则口径（审计#22 混排）：未购商品按价格降序、已购商品按价格降序
    分成两组；top_n≥2 且客户有已购商品时，留最后 1 个名额给价格最高
    的已购商品做续费/升级推荐，其余名额给未购商品（未购不足时由已购
    补齐），保证老客户最现实的续费场景能进 TopN；top_n=1 或无已购
    商品时沿用未购优先。逐个生成推荐理由（已购→续费/升级，行业与
    商品分类匹配→行业匹配，其余→按等级与消费记录推荐）。
    大模型通道：提示词附上完整在售目录（ID:名称(分类,价格)），请模型从
    目录里挑；采用后做严格校验（见下方行内注释），任一项不合格就整体
    回退规则结果，严防模型编造不存在的商品或篡改价格。

    参数：db 数据库会话；customer 目标客户对象；top_n 推荐条数上限，默认 3。
    返回：含 customer_id、recommendations（每项含 product_id、name、
        price、reason）、source 的字典。
    """
    bought = {o.product_id for o in _orders_of(db, customer.id)}  # 客户已购商品 ID 集合，供分组与理由生成
    products = db.query(Product).filter(Product.status == 1).all()

    def _reason(p):
        # 推荐理由三分支：已购→续费/升级；行业与分类匹配→行业匹配；其余→按等级与消费记录
        if p.id in bought:
            return f"已购买过{p.name}，可考虑续费/升级"
        if customer.industry and p.category and customer.industry in (p.category or ""):
            return f"与客户所属行业「{customer.industry}」匹配"
        return f"结合客户「{customer.level}」等级与消费记录推荐"

    # 未购/已购分组，各自按价格降序（审计#22）
    unpurchased = sorted((p for p in products if p.id not in bought), key=lambda p: -p.price)
    purchased = sorted((p for p in products if p.id in bought), key=lambda p: -p.price)
    if top_n >= 2 and purchased:
        # 混排：前 top_n-1 个名额给未购，最后 1 个名额固定留给已购续费/升级；
        # 未购不足 top_n-1 时缺口由已购按价格顺序补齐，总数仍为 top_n
        chosen = unpurchased[:top_n - 1]
        rest = purchased[:]
        while len(chosen) < top_n and rest:
            chosen.append(rest.pop(0))
    else:
        chosen = (unpurchased + purchased)[:top_n]
    items = [{"product_id": p.id, "name": p.name, "price": p.price, "reason": _reason(p)}
             for p in chosen]
    rule = {"customer_id": customer.id, "recommendations": items, "source": "rule-mock"}
    # 把在售目录拼进提示词并写明每个商品的真实 ID，模型只能从目录里选，选完还要过下方的在库校验
    catalog = "；".join(f"{p.id}:{p.name}({p.category or ''},{p.price}元)" for p in products)
    prompt = (f"请为客户推荐商品。客户：{customer.name}（行业 {customer.industry or '未知'}，等级 {customer.level}），"
              f"已购商品ID {sorted(bought) or '无'}。在售商品目录：{catalog}。"
              f"请返回 JSON：recommendations（数组，最多 {top_n} 项，每项含 product_id、name、price、reason 推荐理由）。")
    out = _with_llm(rule, prompt, ["recommendations"])
    if out.get("source") == "llm":
        # 推荐是五个功能里校验最严的：模型可能编造不存在的商品，必须逐项验真
        recs = out.get("recommendations")
        valid_ids = {p.id for p in products}  # 当前全部在售商品 ID 集合
        # 不是非空列表、或任一项不是字典、或任一 product_id 不在库 → 整体回退规则结果
        if not isinstance(recs, list) or not recs or any(
                not isinstance(r, dict) or r.get("product_id") not in valid_ids for r in recs):
            return rule
        by_id = {p.id: p for p in products}
        # 名称与价格一律以数据库为准回填（不信模型给的值，防篡改价格），只采纳模型选的 ID 与推荐理由，并截断到 top_n
        out["recommendations"] = [
            {"product_id": r["product_id"], "name": by_id[r["product_id"]].name,
             "price": by_id[r["product_id"]].price, "reason": str(r.get("reason", ""))}
            for r in recs[:top_n]
        ]
    return out


def dump(obj) -> str:
    """把 AI 结果字典序列化为 JSON 字符串（供路由层写入 ai_record 留痕）。

    ensure_ascii=False 保证中文以原文存储、不转义成 \\uXXXX。
    """
    return json.dumps(obj, ensure_ascii=False)
