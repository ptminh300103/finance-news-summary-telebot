
from html import escape


DIRECTION_SYMBOLS = {
    "up": "↑",
    "down": "↓",
    "mixed": "↔",
    "unclear": "?",
}


# ----- bound displayed text while retaining valid telegram html -----
def limited_text(value, limit):
    text = str(value or "")
    if len(text) <= limit:
        return text
    return text[:limit - 1].rstrip() + "…"


# ----- format observed market movements -----
def format_observed(reactions):
    if not reactions:
        return [
            "• No independently confirmed market "
            "movements available."
        ]

    lines = []

    for item in reactions:
        symbol = DIRECTION_SYMBOLS.get(
            item["direction"], "?"
        )

        label = escape(limited_text(item["asset_class"], 30))
        asset = escape(limited_text(item["asset"], 60))
        movement = escape(limited_text(item["movement"], 40))
        observed_at = escape(limited_text(item["observed_at"], 25))

        lines.append(
            f"• <b>{label}</b>: {asset} {symbol} "
            f"{movement} ({observed_at})"
        )

    return lines


# ----- format conditional cross-asset implications -----
def format_outlook(outlook):
    if not outlook:
        return [
            "• No sufficiently supported "
            "directional outlook."
        ]

    lines = []

    for item in outlook:
        label = escape(limited_text(item["asset_class"], 30))
        asset = escape(limited_text(item["asset"], 60))
        reason = escape(limited_text(item["reason"], 180))
        direction = (
            "↔ Mixed"
            if item["direction"] in {"mixed", "unclear"}
            else DIRECTION_SYMBOLS.get(item["direction"], "↔")
        )

        lines.append(
            f"• <b>{label} — {asset} {direction}</b>\n"
            f"  {reason}"
        )

    return lines


# ----- format one event with past and future analysis -----
def format_event(event, index):
    lines = [
        f"<b>{index}. {escape(limited_text(event['headline'], 180))}</b>",
        f"<b>News:</b> {escape(limited_text(event['news'], 300))}",
    ]

    if event.get("expectations"):
        lines.append(
            "<b>Driver:</b> "
            + escape(limited_text(event["expectations"], 150))
        )

    lines.extend([
        "",
        "<b>Market reaction so far</b>",
    ])

    lines.extend(
        format_observed(
            event.get("observed_reactions", [])
        )
    )

    lines.extend([
        "",
        "<b>Cross-Asset Outlook</b>",
    ])

    lines.extend(
        format_outlook(
            event.get("outlook", [])
        )
    )

    if event.get("uncertainty"):
        lines.append(
            "\n<i>Note: "
            + escape(limited_text(event["uncertainty"], 150))
            + "</i>"
        )

    # ----- attach original and research sources -----
    for source in event.get("sources", [])[:2]:
        url = source.get("url", "")

        if not url.startswith(("http://", "https://")):
            continue

        publisher = escape(
            limited_text(source.get("source") or "Article", 30)
        )

        source_line = (
            f'<a href="{escape(url, quote=True)}">'
            f"Source: {publisher}</a>"
        )
        if len("\n".join(lines + [source_line])) <= 4096:
            lines.append(source_line)

    return "\n".join(lines)


# ----- format complete telegram market briefing -----
def format_briefing(events, region_label, period):
    if not events:
        return [
            f"No qualifying developments found "
            f"for {escape(region_label)}."
        ]

    heading = (
        f"📊 <b>PTM Markets — "
        f"{escape(region_label)}</b>\n"
        f"Period: Last {period} day(s)\n\n"
        "<b>TOP DEVELOPMENTS</b>\n"
    )

    heading += "\n".join(
        f"{index}. {escape(limited_text(event['headline'], 180))}"
        for index, event in enumerate(events, 1)
    )

    messages = [heading]

    for index, event in enumerate(events, 1):
        messages.append(
            format_event(event, index)
        )

    return messages
