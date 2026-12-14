"""Update the uptime counter and the contributions graph in dark_mode.svg and light_mode.svg.

Standard library only: no API tokens, no third-party packages.
The graph reads GitHub's public contributions page, the same one visitors see.
Run by GitHub Actions once a day (see .github/workflows/build.yaml).
"""
import calendar
import datetime
import re
import sys
import urllib.request
import xml.etree.ElementTree as ET
from html.parser import HTMLParser
from xml.sax.saxutils import escape

START_DATE = datetime.date(2009, 1, 19)   # uptime starts here
USER_NAME = 'rishabhnjadhav'
SVG_FILES = ('dark_mode.svg', 'light_mode.svg')
UPTIME_WIDTH = 49   # dots + value width that keeps the Uptime line 60 characters wide

CONTRIB_URL = 'https://github.com/users/%s/contributions'
CONTRIB_Y = 370     # y of the first (Sunday) row; the other six rows follow every 20px
WEEKS = 53          # columns in the graph (one character each)
LEVEL_CHARS = '.+*#@'                       # contribution level 0..4
CONTRIB_BLOCK = re.compile(r'<!-- contrib:start -->.*?<!-- contrib:end -->', re.S)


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


class _CellParser(HTMLParser):
    """Collects {date: level} from the <td data-date data-level> cells of the contributions page"""
    def __init__(self):
        super().__init__()
        self.cells = {}

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == 'td' and 'data-date' in attrs and 'data-level' in attrs:
            self.cells[datetime.date.fromisoformat(attrs['data-date'])] = int(attrs['data-level'])


def parse_contributions(html):
    parser = _CellParser()
    parser.feed(html)
    if not parser.cells:
        raise RuntimeError('no contribution cells found in the page')
    return parser.cells


def fetch_contributions(user):
    """
    Returns {date: level 0-4} for the last year, from the public contributions page (no token)
    """
    request = urllib.request.Request(CONTRIB_URL % user, headers={'User-Agent': 'Mozilla/5.0 (profile-readme-updater)'})
    with urllib.request.urlopen(request, timeout=30) as response:
        return parse_contributions(response.read().decode('utf-8'))


def build_weeks(cells):
    """
    Returns WEEKS columns of (sunday, [level or None for Sunday..Saturday]) ending with the latest week in cells
    """
    last = max(cells)
    last_sunday = last - datetime.timedelta(days=(last.weekday() + 1) % 7)
    weeks = []
    for i in range(WEEKS):
        sunday = last_sunday - datetime.timedelta(weeks=WEEKS - 1 - i)
        weeks.append((sunday, [cells.get(sunday + datetime.timedelta(days=d)) for d in range(7)]))
    return weeks


def _runs(chars_and_classes):
    """Merges neighbouring characters with the same class into one <tspan>"""
    out, run, current = [], '', None
    for char, cls in chars_and_classes:
        if cls != current and run:
            out.append('<tspan class="%s">%s</tspan>' % (current, escape(run)))
            run = ''
        current = cls
        run += char
    if run:
        out.append('<tspan class="%s">%s</tspan>' % (current, escape(run)))
    return ''.join(out)


def render_contributions(weeks, y):
    """
    Returns the seven day rows (Sunday..Saturday) as <tspan> lines, 60 characters wide like the rest of the panel
    """
    lines = []
    for day in range(7):
        cells = []
        for _, levels in weeks:
            level = levels[day]
            cells.append((' ', 'cc') if level is None else (LEVEL_CHARS[level], 'cc' if level == 0 else 'l%d' % level))
        lines.append('<tspan x="390" y="%d" class="cc">. </tspan><tspan class="cc">     </tspan>%s'
                     % (y + 20 * day, _runs(cells)))
    return '<!-- contrib:start -->\n' + '\n'.join(lines) + '\n<!-- contrib:end -->'


def svg_overwrite(filename, age_text, contrib_block=None):
    """
    Updates the uptime (and the contributions graph, when given) in an SVG file; returns True if it changed
    """
    with open(filename, 'r', encoding='utf-8', newline='') as f:
        old = f.read()
    new = set_tspan_text(old, 'age_data', age_text)
    new = set_tspan_text(new, 'age_data_dots', justify_dots(age_text, UPTIME_WIDTH))
    if contrib_block is not None:
        new, count = CONTRIB_BLOCK.subn(lambda m: contrib_block, new)
        if count != 1:
            raise RuntimeError('expected exactly one contributions block, found %d' % count)
    ET.fromstring(new.encode('utf-8'))   # never write an invalid SVG
    if new == old:
        return False
    with open(filename, 'w', encoding='utf-8', newline='') as f:
        f.write(new)
    return True


def main(today=None, files=SVG_FILES, cells=None):
    today = today or datetime.datetime.now(datetime.timezone.utc).date()
    age_text = daily_readme(START_DATE, today)
    contrib_block = None
    try:
        cells = cells if cells is not None else fetch_contributions(USER_NAME)
        contrib_block = render_contributions(build_weeks(cells), CONTRIB_Y)
    except Exception as error:   # keep the uptime update even if GitHub is unreachable
        print('Warning: contributions graph not updated:', error, file=sys.stderr)
    for filename in files:
        svg_overwrite(filename, age_text, contrib_block)
    print('Uptime:', age_text)
    return age_text


if __name__ == '__main__':
    main(datetime.date.fromisoformat(sys.argv[1]) if len(sys.argv) > 1 else None)
