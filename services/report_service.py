from datetime import date
from io import BytesIO
from xml.sax.saxutils import escape

from services.analytics_service import (
    PERIODS, load_frame, resolve_period, slice_df, totals, category_breakdown,
    build_insights, find_unusual, savings_analysis, inr,
)
from services.budget_service import budget_progress, goals_for
from services.forecast_service import forecast
from services.subscription_service import subscriptions_summary


def report_data(user, period="this_month", today=None):
    today = today or date.today()
    if period not in PERIODS:
        period = "this_month"
    df = load_frame(user.id)
    start, end = resolve_period(period, today)
    scoped = slice_df(df, start, end)

    largest = scoped[scoped["type"] == "expense"].sort_values("amount", ascending=False).head(5)
    return {
        "user": user.name,
        "generated": today.isoformat(),
        "period": period,
        "period_label": PERIODS[period],
        "range": {"start": start.isoformat(), "end": end.isoformat()} if start else None,
        "summary": totals(scoped),
        "categories": category_breakdown(scoped),
        "largest": [{"title": r.title, "category": r.category, "amount": float(r.amount),
                     "date": r.date.date().isoformat()} for r in largest.itertuples()],
        "savings": savings_analysis(df, today),
        "budgets": budget_progress(user.id, today.month, today.year),
        "goals": goals_for(user.id, today),
        "subscriptions": subscriptions_summary(user.id, today),
        "forecast": forecast(user.id, today, df),
        "unusual": find_unusual(df, start, end),
        "insights": build_insights(df, today),
    }


def build_pdf(d):
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle

    rs = lambda v: inr(v).replace("₹", "Rs ")          # the standard PDF fonts have no rupee sign
    ss = getSampleStyleSheet()
    body = ParagraphStyle("b", parent=ss["BodyText"], fontSize=9.5, leading=13)
    small = ParagraphStyle("s", parent=body, fontSize=8, textColor=colors.grey)
    h1 = ParagraphStyle("h1", parent=ss["Title"], fontSize=21, alignment=0, spaceAfter=2)
    h2 = ParagraphStyle("h2", parent=ss["Heading2"], fontSize=12.5, spaceBefore=14, spaceAfter=6)
    cell = ParagraphStyle("c", parent=body, fontSize=8.5, leading=11)
    P = lambda t, st=body: Paragraph(escape(str(t)), st)

    def table(header, rows, widths, right=()):
        data = [header] + [[P(c, cell) if isinstance(c, str) and i not in right else c
                            for i, c in enumerate(r)] for r in rows]
        t = Table(data, colWidths=[w * mm for w in widths], repeatRows=1)
        style = [("FONTSIZE", (0, 0), (-1, -1), 8.5),
                 ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#eef0f6")),
                 ("LINEBELOW", (0, 0), (-1, -1), 0.25, colors.HexColor("#d5d9e6")),
                 ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                 ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 4)]
        style += [("ALIGN", (c, 0), (c, -1), "RIGHT") for c in right]
        t.setStyle(TableStyle(style))
        return t

    s = d["summary"]
    story = [P("FinSight report", h1),
             P(f"{d['period_label']}" + (f" ({d['range']['start']} to {d['range']['end']})" if d["range"] else "")
               + f"  ·  prepared for {d['user']}  ·  {d['generated']}", small)]

    story += [P("Summary", h2), table(
        ["Income", "Expenses", "Savings", "Savings rate", "Transactions"],
        [[rs(s["income"]), rs(s["expense"]), rs(s["savings"]),
          f"{s['savings_rate']}%" if s["savings_rate"] is not None else "n/a", str(s["count"])]],
        [34, 34, 34, 34, 34], right=(0, 1, 2, 3, 4))]

    sv = d["savings"]
    story += [P("Income, expenses and savings by month", h2), table(
        ["Month", "Income", "Expenses", "Savings", "Rate"],
        [[r["label"] + (" (so far)" if r["partial"] else ""), rs(r["income"]), rs(r["expense"]), rs(r["savings"]),
          f"{r['rate']}%" if r["rate"] is not None else "n/a"] for r in sv["rows"]],
        [44, 32, 32, 32, 30], right=(1, 2, 3, 4))]
    for line in sv["statements"]:
        story.append(P(line, body))

    if d["categories"]:
        story += [P("Spending by category", h2), table(
            ["Category", "Amount", "Share"],
            [[c["category"], rs(c["amount"]), f"{c['percent']}%"] for c in d["categories"]],
            [90, 40, 30], right=(1, 2))]
    if d["largest"]:
        story += [P("Largest expenses", h2), table(
            ["Date", "Description", "Category", "Amount"],
            [[x["date"], x["title"], x["category"], rs(x["amount"])] for x in d["largest"]],
            [26, 70, 40, 30], right=(3,))]

    b = d["budgets"]
    story.append(P("Budgets (this month)", h2))
    story.append(table(["Category", "Budget", "Spent", "Used"],
                       [[i["category"], rs(i["amount"]), rs(i["spent"]), f"{round(i['percent'])}%"] for i in b["items"]],
                       [60, 40, 40, 30], right=(1, 2, 3)) if b["items"] else P("No budgets set for this month.", body))
    for a in b["alerts"]:
        story.append(P("Alert: " + a["message"], body))

    story.append(P("Financial goals", h2))
    story.append(table(["Goal", "Target", "Saved", "Progress", "Status"],
                       [[g["name"], rs(g["target"]), rs(g["current"]), f"{round(g['percent'])}%", g["status"]] for g in d["goals"]],
                       [50, 32, 32, 26, 30], right=(1, 2, 3)) if d["goals"] else P("No goals set.", body))

    subs = d["subscriptions"]
    story.append(P("Subscriptions", h2))
    if subs["items"]:
        story.append(table(["Name", "Billing", "Amount", "Per month", "Status"],
                           [[i["name"], i["billing_cycle"].capitalize(), rs(i["amount"]), rs(i["monthly"]), i["status"].capitalize()]
                            for i in subs["items"]], [50, 28, 32, 32, 28], right=(2, 3)))
        story.append(P(f"Active subscriptions cost about {rs(subs['monthly_total'])} per month ({rs(subs['yearly_total'])} per year).", body))
    else:
        story.append(P("No subscriptions recorded.", body))

    fc = d["forecast"]
    story.append(P("Expense forecast", h2))
    if fc["ready"]:
        story += [P(f"Estimated expenses for {fc['next_label']}: {rs(fc['estimate'])} "
                    f"(likely between {rs(fc['low'])} and {rs(fc['high'])}).", body),
                  P(fc["explain"], small), P(fc["disclaimer"], small)]
    else:
        story.append(P(fc["message"], body))

    story.append(P("Unusual spending", h2))
    if d["unusual"]:
        for u in d["unusual"]:
            story.append(P(f"{u['date']}: {u['title']} ({rs(u['amount'])}) is significantly higher than your typical "
                           f"{u['category']} transactions (about {rs(u['typical'])}). This is unusual, not necessarily wrong.", body))
    else:
        story.append(P("Nothing unusual was found in this period.", body))

    if d["insights"]:
        story.append(P("Insights", h2))
        story += [P("• " + t, body) for t in d["insights"]]

    story += [Spacer(1, 12), P("Generated by FinSight. This report is descriptive information based on the data you entered. "
                               "It is not financial advice.", small)]

    def footer(canvas, doc):
        canvas.setFont("Helvetica", 8)
        canvas.setFillColor(colors.grey)
        canvas.drawString(20 * mm, 10 * mm, "FinSight personal finance report")
        canvas.drawRightString(190 * mm, 10 * mm, f"Page {doc.page}")

    buf = BytesIO()
    SimpleDocTemplate(buf, pagesize=A4, leftMargin=20 * mm, rightMargin=20 * mm, topMargin=18 * mm,
                      bottomMargin=18 * mm, title="FinSight report").build(story, onFirstPage=footer, onLaterPages=footer)
    return buf.getvalue()