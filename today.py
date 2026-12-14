"""Update the uptime (age) counter in dark_mode.svg and light_mode.svg.

Standard library only: no API tokens, no third-party packages.
Run by GitHub Actions once a day (see .github/workflows/build.yaml).
"""
import calendar
import datetime
import re
import sys
import xml.etree.ElementTree as ET
from xml.sax.saxutils import escape

START_DATE = datetime.date(2009, 1, 19)   # uptime starts here
SVG_FILES = ('dark_mode.svg', 'light_mode.svg')
UPTIME_WIDTH = 49   # dots + value width that keeps the Uptime line 60 characters wide


def add_months(date, months):
    """
    Returns date shifted by a number of months, clamping the day to the
    length of the target month (e.g. 31 Jan + 1 month == 28/29 Feb)
    """
    year, month = divmod(date.year * 12 + date.month - 1 + months, 12)
    month += 1
    return datetime.date(year, month, min(date.day, calendar.monthrange(year, month)[1]))


def uptime(start, today):
    """
    Returns (years, months, days) elapsed between start and today,
    respecting real month lengths and leap years
    """
    if today < start:
        raise ValueError('today is before the start date')
    months = (today.year - start.year) * 12 + today.month - start.month
    if add_months(start, months) > today:
        months -= 1
    days = (today - add_months(start, months)).days
    return months // 12, months % 12, days


def format_plural(unit):
    """
    Returns 's' unless unit == 1
    e.g. 'day' + format_plural(1) == 'day', 'day' + format_plural(5) == 'days'
    """
    return 's' if unit != 1 else ''


def daily_readme(start, today):
    """
    Returns the length of time since the start date
    e.g. 'XX years, XX months, XX days'
    """
    years, months, days = uptime(start, today)
    return '{} {}, {} {}, {} {}{}'.format(
        years, 'year' + format_plural(years),
        months, 'month' + format_plural(months),
        days, 'day' + format_plural(days),
        ' 🎂' if (months == 0 and days == 0) else '')


def justify_dots(new_text, length):
    """
    Returns the dot leader that pads new_text so the terminal line keeps its width
    """
    just_len = max(0, length - len(new_text))
    if just_len <= 2:
        return {0: '', 1: ' ', 2: '. '}[just_len]
    return ' ' + '.' * just_len + ' '


def set_tspan_text(svg, element_id, new_text):
    """
    Replaces the text of the <tspan> with the given id, leaving the rest of the SVG untouched
    """
    pattern = re.compile(r'(<tspan\b[^>]*\bid="%s"[^>]*>)[^<]*(</tspan>)' % re.escape(element_id))
    svg, count = pattern.subn(lambda m: m.group(1) + escape(new_text) + m.group(2), svg)
    if count != 1:
        raise RuntimeError('expected exactly one element with id="%s", found %d' % (element_id, count))
    return svg


def svg_overwrite(filename, age_text):
    """
    Updates the uptime in an SVG file; returns True if the file changed
    """
    with open(filename, 'r', encoding='utf-8', newline='') as f:
        old = f.read()
    new = set_tspan_text(old, 'age_data', age_text)
    new = set_tspan_text(new, 'age_data_dots', justify_dots(age_text, UPTIME_WIDTH))
    ET.fromstring(new.encode('utf-8'))   # never write an invalid SVG
    if new == old:
        return False
    with open(filename, 'w', encoding='utf-8', newline='') as f:
        f.write(new)
    return True


def main(today=None, files=SVG_FILES):
    today = today or datetime.datetime.now(datetime.timezone.utc).date()
    age_text = daily_readme(START_DATE, today)
    for filename in files:
        svg_overwrite(filename, age_text)
    print('Uptime:', age_text)
    return age_text


if __name__ == '__main__':
    main(datetime.date.fromisoformat(sys.argv[1]) if len(sys.argv) > 1 else None)
