"""
163 SMTP 邮件发送 — 用于发送验证码。
参考代码风格：EmailMessage + ssl.create_default_context + with 语句。
"""
import ssl
import smtplib
import traceback
import logging
from email.message import EmailMessage

from config import get_settings

logger = logging.getLogger(__name__)
settings = get_settings()


def send_verification_code(to_email: str, code: str) -> bool:
    """发送验证码邮件。成功返回 True，失败返回 False。"""
    subject = "潮汕文化宣传平台 - 验证码"
    body = f"""您的验证码是：{code}

验证码 5 分钟内有效，请勿泄露给他人。

—— 潮汕文化宣传平台
"""
    return _send_email(to_email, subject, body)


def _send_email(to_email: str, subject: str, body: str, html_body: str | None = None) -> bool:
    """底层发送方法。"""
    # 诊断：仅 DEBUG 模式下打印当前 SMTP 配置（密码脱敏）
    if settings.DEBUG:
        logger.debug("[EMAIL] SMTP 配置: server=%s, port=%s, username=%s, password=%s, from=%s",
                     settings.SMTP_SERVER, settings.SMTP_PORT, settings.SMTP_USERNAME,
                     '***' if settings.SMTP_PASSWORD else 'EMPTY!', settings.SMTP_FROM)

    context = ssl.create_default_context()

    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = settings.SMTP_FROM
    msg["To"] = to_email
    msg.set_content(body)
    if html_body:
        msg.add_alternative(html_body, subtype="html")

    try:
        with smtplib.SMTP_SSL(settings.SMTP_SERVER, settings.SMTP_PORT, context=context) as smtp:
            smtp.login(settings.SMTP_USERNAME, settings.SMTP_PASSWORD)
            smtp.send_message(msg)
        if settings.DEBUG:
            logger.debug("[EMAIL] 发送成功 -> %s", to_email)
        return True
    except smtplib.SMTPAuthenticationError as e:
        logger.error("[EMAIL] 163 SMTP 认证失败 — 请确保 SMTP_PASSWORD 使用的是授权码（非登录密码）"
                     "，获取方式：163 邮箱 → 设置 → POP3/SMTP/IMAP → 开启 SMTP → 生成授权码。原始错误: %s", e)
        return False
    except Exception as e:
        logger.error("[EMAIL] 发送失败 -> %s: %s: %s", to_email, type(e).__name__, e)
        return False


def send_trip_email(to_email: str, trip_data: dict, map_image_base64: str | None = None) -> bool:
    """发送行程方案邮件（含可选地图截图）。

    trip_data 结构：
      { "plans": [ ... ], "origin": "广州" }
      每个 plan 包含: plan_id, title/theme, summary, days[{day, title, activities}],
      estimated_cost, tips, transport, hotels
    """
    plan = trip_data.get("plans", [{}])[0] if trip_data.get("plans") else {}
    origin = trip_data.get("origin", "未知")
    title = plan.get("title") or plan.get("theme") or "潮汕行程方案"
    days = plan.get("days", [])
    summary = plan.get("summary", "")
    cost = plan.get("estimated_cost")
    tips = plan.get("tips", [])
    transport = plan.get("transport")
    hotels = plan.get("hotels", [])

    # ── 构建 HTML 邮件 ──
    map_section = ""
    if map_image_base64:
        map_section = f"""
        <div style="margin:16px 0; border-radius:10px; overflow:hidden; box-shadow:0 2px 12px rgba(0,0,0,0.08);">
          <img src="data:image/png;base64,{map_image_base64}" alt="行程路线地图" style="width:100%; max-width:600px; display:block;" />
        </div>"""
    else:
        map_section = """
        <div style="margin:16px 0; padding:24px; background:#FFF3E0; border-radius:10px; text-align:center; color:#E65100; font-size:14px;">
          🗺️ 地图信息请在平台内查看
        </div>"""

    # 每日行程
    days_html = ""
    for day in days:
        day_num = day.get("day", "?")
        day_title = day.get("title", "")
        activities = day.get("activities", []) or day.get("spots", [])
        acts_html = ""
        for act in activities:
            time = act.get("time", "")
            name = act.get("name", "")
            act_type = act.get("type", "")
            desc = act.get("description", "") or act.get("tip", "")
            cost_str = f' <span style="color:#c4565d;">{act.get("cost", "")}</span>' if act.get("cost") else ""
            duration = act.get("duration", "")
            acts_html += f"""
            <tr>
              <td style="padding:6px 10px; color:#999; white-space:nowrap; vertical-align:top;">{time}</td>
              <td style="padding:6px 10px; vertical-align:top;"><strong>{name}</strong>{cost_str}<br><span style="font-size:12px; color:#888;">{desc}</span></td>
              <td style="padding:6px 10px; color:#999; font-size:12px; white-space:nowrap; vertical-align:top;">{duration or act_type}</td>
            </tr>"""
        days_html += f"""
        <div style="margin:16px 0; background:#fafafa; border-radius:10px; padding:16px;">
          <h3 style="margin:0 0 10px; color:#c4565d; font-size:16px;">📅 Day {day_num} · {day_title}</h3>
          <table style="width:100%; border-collapse:collapse; font-size:14px;">{acts_html}</table>
        </div>"""

    # 费用明细
    cost_html = ""
    if cost:
        rows = []
        if cost.get("transport"): rows.append(("交通", cost["transport"]))
        if cost.get("hotel"): rows.append(("住宿", cost["hotel"]))
        if cost.get("food"): rows.append(("餐饮", cost["food"]))
        if cost.get("tickets"): rows.append(("门票", cost["tickets"]))
        cost_rows = "".join(
            f'<tr><td style="padding:6px 12px;">{label}</td><td style="padding:6px 12px; text-align:right; font-weight:600;">¥{val}</td></tr>'
            for label, val in rows
        )
        total = cost.get("total", "")
        total_row = f'<tr style="border-top:2px solid #c4565d;"><td style="padding:8px 12px; font-weight:700;">合计</td><td style="padding:8px 12px; text-align:right; font-weight:700; color:#c4565d;">¥{total}</td></tr>' if total else ""
        cost_html = f"""
        <div style="margin:16px 0; background:#fafafa; border-radius:10px; padding:16px;">
          <h3 style="margin:0 0 10px; color:#c4565d; font-size:16px;">💰 预估费用（每人）</h3>
          <table style="width:100%; max-width:300px; border-collapse:collapse; font-size:14px;">{cost_rows}{total_row}</table>
        </div>"""

    # 交通
    transport_html = ""
    if transport:
        to_info = transport.get("to")
        ret_info = transport.get("return")
        parts = []
        if to_info:
            parts.append(f'<span style="font-weight:600;">去程</span> {to_info.get("route","")} · {to_info.get("duration","")} · ¥{to_info.get("cost","")}/人')
        if ret_info:
            parts.append(f'<span style="font-weight:600;">返程</span> {ret_info.get("route","")} · {ret_info.get("duration","")} · ¥{ret_info.get("cost","")}/人')
        if parts:
            transport_html = f"""
            <div style="margin:16px 0; background:#fafafa; border-radius:10px; padding:16px;">
              <h3 style="margin:0 0 10px; color:#c4565d; font-size:16px;">🚗 交通方案</h3>
              <p style="margin:4px 0; font-size:14px;">{'<br>'.join(parts)}</p>
            </div>"""

    # 酒店
    hotels_html = ""
    if hotels:
        h_items = "".join(
            f'<div style="padding:8px 12px; margin:4px 0; background:#fff; border-radius:6px; border-left:3px solid #c4565d;"><strong>{h.get("name","")}</strong> {"⭐"*h.get("stars",0)} · ¥{h.get("price","")}/晚<br><span style="font-size:12px; color:#888;">{h.get("reason","")}</span></div>'
            for h in hotels[:3]
        )
        hotels_html = f"""
        <div style="margin:16px 0; background:#fafafa; border-radius:10px; padding:16px;">
          <h3 style="margin:0 0 10px; color:#c4565d; font-size:16px;">🏨 推荐住宿</h3>
          {h_items}
        </div>"""

    # 贴士
    tips_html = ""
    if tips:
        tip_items = "".join(f'<li style="margin-bottom:4px;">{t}</li>' for t in tips)
        tips_html = f"""
        <div style="margin:16px 0; background:#fafafa; border-radius:10px; padding:16px;">
          <h3 style="margin:0 0 10px; color:#c4565d; font-size:16px;">📝 出行贴士</h3>
          <ul style="margin:0; padding-left:18px; font-size:14px; color:#555;">{tip_items}</ul>
        </div>"""

    html = f"""
    <div style="max-width:620px; margin:0 auto; font-family:'PingFang SC','Microsoft YaHei','Helvetica Neue',sans-serif; color:#333; line-height:1.6;">
      <!-- 头部 -->
      <div style="background:linear-gradient(135deg, #c4565d 0%, #d4783b 100%); color:#fff; padding:28px 24px; border-radius:14px 14px 0 0; text-align:center;">
        <div style="font-size:24px; margin-bottom:4px;">🗺️</div>
        <h1 style="margin:0; font-size:20px; font-weight:700;">潮汕文化宣传平台</h1>
        <p style="margin:6px 0 0; font-size:15px; opacity:0.9;">您的专属行程方案</p>
      </div>

      <!-- 主体 -->
      <div style="background:#fff; padding:20px 24px; border:1px solid #eee; border-top:none; border-radius:0 0 14px 14px;">

        <!-- 概览 -->
        <div style="margin-bottom:12px;">
          <h2 style="margin:0; font-size:18px; color:#333;">{title}</h2>
          <p style="margin:4px 0 0; color:#888; font-size:13px;">出发地：{origin} · {len(days)}天行程</p>
          {f'<p style="margin:4px 0 0; color:#666; font-size:14px;">{summary}</p>' if summary else ''}
        </div>

        {map_section}
        {transport_html}
        {hotels_html}
        {days_html}
        {cost_html}
        {tips_html}

        <!-- 底部 -->
        <div style="margin-top:24px; padding-top:16px; border-top:1px solid #eee; text-align:center; color:#bbb; font-size:12px;">
          —— 潮汕文化宣传平台 · AI 智能行程规划 ——
        </div>
      </div>
    </div>"""

    subject = f"🗺️ 潮汕行程方案 · {title}"
    body = f"您的潮汕行程方案「{title}」已生成。请使用支持 HTML 的邮件客户端查看完整内容。\n\n—— 潮汕文化宣传平台"
    return _send_email(to_email, subject, body, html_body=html)
