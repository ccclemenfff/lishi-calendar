"""Serialize local events, tasks, and planned work to RFC 5545 iCalendar."""
from datetime import date, datetime, timedelta, timezone
from urllib.parse import quote

SHANGHAI_TZID = "Asia/Shanghai"
CALENDAR_HEADER = (
    "BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Lishi//Calendar//ZH-CN",
    "BEGIN:VTIMEZONE", f"TZID:{SHANGHAI_TZID}", "BEGIN:STANDARD",
    "DTSTART:19700101T000000", "TZOFFSETFROM:+0800", "TZOFFSETTO:+0800",
    "END:STANDARD", "END:VTIMEZONE",
)
CONTROL_CHARS = dict.fromkeys([*range(9), 11, 12, *range(14, 32), 127])


def escape_text(value):
    return (value.translate(CONTROL_CHARS).replace("\\", "\\\\")
            .replace("\r\n", "\n").replace("\r", "\n").replace("\n", "\\n")
            .replace(";", "\\;").replace(",", "\\,"))


def time_line(name, value):
    basic = value.replace("-", "").replace(":", "")
    if len(value) == 10:
        return f"{name};VALUE=DATE:{basic}"
    return f"{name};TZID={SHANGHAI_TZID}:{basic}00"


def event_times(start, end):
    lines = [time_line("DTSTART", start)]
    if not end:
        return lines
    if len(end) == 10:
        # The calendar UI includes the last day. iCalendar's DTEND is exclusive.
        last = date.fromisoformat(end)
        if last == date.max:
            days = (last - date.fromisoformat(start)).days + 1
            return [*lines, f"DURATION:P{days}D"]
        end = (last + timedelta(days=1)).isoformat()
    return [*lines, time_line("DTEND", end)]


def fold_line(line):
    parts, part = [], bytearray()
    for character in line:
        chunk = character.encode("utf-8")
        if len(part) + len(chunk) > 75:
            parts.append(bytes(part))
            part = bytearray(b" ")
        part.extend(chunk)
    parts.append(bytes(part))
    return b"\r\n".join(parts)


def build_calendar(items, calendar_uid, tags=None):
    tags = tags or {}
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    lines = list(CALENDAR_HEADER)
    for item in items:
        uid = f"{calendar_uid}-{item['id']}@lishi.local"
        description = [f"DTSTAMP:{stamp}", f"SEQUENCE:{item['version'] - 1}",
                       "SUMMARY:" + escape_text(item["title"])]
        for field, name in (("location", "LOCATION"), ("notes", "DESCRIPTION")):
            if item[field]:
                description.append(f"{name}:" + escape_text(item[field]))
        if item["link"]:
            description.append("URL:" + quote(item["link"], safe=":/?#[]@!$&'()*+,;=%"))
        categories = [escape_text(tags[tag_id]) for tag_id in item.get("tag_ids", []) if tag_id in tags]
        if categories:
            description.append("CATEGORIES:" + ",".join(categories))

        if item["kind"] == "event":
            lines.extend(["BEGIN:VEVENT", f"UID:{uid}", *description,
                          *event_times(item["start"], item["end"]), "END:VEVENT"])
            continue
        lines.extend(["BEGIN:VTODO", f"UID:{uid}", *description])
        if item.get("completed"):
            lines.append("STATUS:COMPLETED")
        if item["due"]:
            lines.append(time_line("DUE", item["due"]))
        lines.append("END:VTODO")
        if item["planned_start"]:
            plan_uid = f"{calendar_uid}-{item['id']}-plan@lishi.local"
            lines.extend(["BEGIN:VEVENT", f"UID:{plan_uid}", f"RELATED-TO:{uid}", *description,
                          *event_times(item["planned_start"], item["planned_end"]), "END:VEVENT"])
    lines.append("END:VCALENDAR")
    return b"\r\n".join(map(fold_line, lines)) + b"\r\n"
