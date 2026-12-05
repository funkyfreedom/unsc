"""Generate the static site into dist/ from build/data.json (made by prep.py)."""
import json, os, re, glob, shutil, collections, statistics
from urllib.parse import urlencode
from lib import *
from config import *

D = json.load(open(os.path.join(BUILD, 'data.json')))
R = D['resolutions']; ERAS = D['eras']; DRAFTS = D['drafts']; COUNTRIES = D['countries']
THEMES = dict(D['themes'])
BYN = {r['n']: r for r in R}
P5KEYS = ['RUSSIAN FEDERATION/USSR', 'UNITED STATES', 'UNITED KINGDOM', 'FRANCE', 'CHINA']
P5NAME = {'RUSSIAN FEDERATION/USSR': 'USSR / Russia', 'UNITED STATES': 'United States', 'UNITED KINGDOM': 'United Kingdom', 'FRANCE': 'France', 'CHINA': 'China'}
ERA_LABELS = [f"{e['a']}-{str(e['b'])[2:] if e['b'] < 2000 or e['a'] >= 2000 else e['b']}" for e in ERAS]
ERA_LABELS = ['1946-59', '1960-74', '1975-87', '1988-91', '1992-2000', '2001-10', '2011-21', '2022-26']
pages = []  # (path, html)

def write(path, html_):
    pages.append(path)
    k = [0]
    def lab(m):
        k[0] += 1
        return f'aria-label="Table {k[0]}"'
    html_ = re.sub(r'aria-label="Table"', lab, html_)
    # give every section heading in <main> an id, so any section can be linked to
    used = set(re.findall(r' id="([^"]+)"', html_))
    def hid(m):
        if ' id=' in m.group(2):
            return m.group(0)
        s = re.sub(r'[^a-z0-9]+', '-', re.sub(r'<[^>]+>|&[a-z#0-9]+;', '', m.group(3)).lower().replace("'", '')).strip('-')[:60].strip('-') or 'section'
        t, i = s, 2
        while t in used:
            t, i = f'{s}-{i}', i + 1
        used.add(t)
        return f'<{m.group(1)} id="{t}"{m.group(2)}>{m.group(3)}</{m.group(1)}>'
    a, z = html_.find('<main'), html_.find('</main>')
    if a >= 0 and z > a:
        html_ = html_[:a] + re.sub(r'<(h[23])((?:\s[^>]*)?)>(.*?)</\1>', hid, html_[a:z], flags=re.S) + html_[z:]
    # question boxes may point to the start of an id: complete it to the full id
    ids = re.findall(r' id="([^"]+)"', html_)
    def fullid(m):
        h = m.group(1)
        if h in ids: return m.group(0)
        hit = next((i for i in ids if i.startswith(h)), h)
        return f'href="#{hit}"'
    html_ = re.sub(r'<div class="qbox">.*?</div>', lambda m: re.sub(r'href="#([^"]+)"', fullid, m.group(0)), html_, flags=re.S)
    fp = os.path.join(DIST, path.lstrip('/'), 'index.html') if path.endswith('/') else os.path.join(DIST, path.lstrip('/'))
    os.makedirs(os.path.dirname(fp), exist_ok=True)
    open(fp, 'w').write(html_)

def pct(a, b):
    return round(100 * a / b) if b else 0

def rlink(n):
    r = BYN[n]
    return f'<a href="/resolutions/{n}/">{n} ({r["year"]})</a>'

def era_link(i):
    return f'<a href="/eras/{ERAS[i]["slug"]}/">{e(ERAS[i]["name"])}</a>'

# ------------- statistics -------------
years = sorted({r['year'] for r in R})
Y = {}
for y in years:
    rs = [r for r in R if r['year'] == y]
    known = [r for r in rs if r['unanimous'] is not None]
    Y[y] = dict(y=y, n=len(rs), u=pct(sum(1 for r in known if r['unanimous']), len(known)) if known else None,
                ch7=pct(sum(r['flags']['ch7'] for r in rs), len(rs)),
                vetoed=sum(1 for d in DRAFTS if d['year'] == y and d['outcome'] == 'vetoed'))
FULL_YEARS = [y for y in years if y <= 2025]
LAST_FULL = FULL_YEARS[-1]

def share(rs, fn):
    return pct(sum(1 for r in rs if fn(r)), len(rs))

ES = []
for i, er in enumerate(ERAS):
    rs = [r for r in R if r['era'] == i]
    yrs = [y for y in years if er['a'] <= y <= er['b']]
    vd = [d for d in DRAFTS if er['a'] <= d['year'] <= er['b'] and d['outcome'] == 'vetoed']
    fd = [d for d in DRAFTS if er['a'] <= d['year'] <= er['b'] and d['outcome'] != 'vetoed']
    vetoN = {k: sum(1 for d in vd if d['votes'].get(k) == 'N') for k in P5KEYS}
    absP5 = {k: sum(1 for r in rs if r['member_votes'].get(k) == 'A') for k in P5KEYS}
    reg = collections.Counter(r['region'] for r in rs)
    known = [r for r in rs if r['unanimous'] is not None]
    s = dict(n=len(rs), per_year=round(len(rs) / len(yrs)), years=yrs, unan=pct(sum(1 for r in known if r['unanimous']), len(known)),
             vetoed=len(vd), failed=len(fd), vetoN=vetoN, absP5=absP5, reg={k: pct(v, len(rs)) for k, v in reg.items()},
             words=int(statistics.median(r['words'] for r in rs)),
             flags={k: share(rs, lambda r, k=k: r['flags'][k]) for k in R[0]['flags']},
             themes={k: share(rs, lambda r, k=k: k in r['themes']) for k in THEMES},
             top=sorted(rs, key=lambda r: -len(r['cited_by']))[:8])
    ES.append(s)

# agreement between members on contested votes (Sciences Po: adopted with any non-yes, plus all failed drafts)
allvotes = [dict(year=r['year'], votes=r['member_votes'], adopted=True) for r in R if r['member_votes']] + [dict(year=d['year'], votes=d['votes'], adopted=False) for d in DRAFTS]
def contested(v):
    return (not v['adopted']) or any(x in ('N', 'A') for x in v['votes'].values())
PAIRS = [('UNITED STATES', 'RUSSIAN FEDERATION/USSR', 'US and Russia'), ('FRANCE', 'RUSSIAN FEDERATION/USSR', 'France and Russia'), ('UNITED STATES', 'FRANCE', 'US and France'), ('RUSSIAN FEDERATION/USSR', 'CHINA', 'Russia and China')]
AGREE = {}
for a, b, lab in PAIRS:
    vals = []
    for i, er in enumerate(ERAS):
        cv = [v for v in allvotes if er['a'] <= v['year'] <= er['b'] and contested(v)]
        if lab == 'Russia and China' and er['b'] < 1975:
            vals.append(None); continue
        vals.append(pct(sum(1 for v in cv if v['votes'].get(a) and v['votes'].get(a) == v['votes'].get(b) and v['votes'].get(a) in ('Y', 'N', 'A')), len(cv)))
    AGREE[lab] = vals
CONTESTED_N = sum(1 for v in allvotes if contested(v))

TOTAL_VETOED = sum(1 for d in DRAFTS if d['outcome'] == 'vetoed')
TOTAL_FAILED = sum(1 for d in DRAFTS if d['outcome'] != 'vetoed')
VETO_TOTAL = {k: sum(ES[i]['vetoN'][k] for i in range(len(ERAS))) for k in P5KEYS}
first_us_veto = min(d['year'] for d in DRAFTS if d['outcome'] == 'vetoed' and d['votes'].get('UNITED STATES') == 'N')

def first_hit(pattern):
    for r in R:
        if re.search(pattern, r['text'].lower()):
            return r['n']

AGG = [r for r in R if r['flags']['act_aggression']]
AGG_TARGETS = collections.Counter()
for r in AGG:
    t = r['text'].lower()
    for k, lab in [('south africa', 'South Africa'), ('southern rhodesia', 'Southern Rhodesia'), ('israel', 'Israel'), ('portugal', 'Portugal')]:
        if k in t:
            AGG_TARGETS[lab] += 1
AGG_AFTER_88 = [r for r in AGG if r['year'] > 1988]
BREACH = [r for r in R if r['flags']['breach']]
years_since_1991 = [y for y in FULL_YEARS if y >= 1992]
lowest_since = max([y for y in FULL_YEARS if y < LAST_FULL and Y[y]['n'] <= Y[LAST_FULL]['n']] or [None])

# ------------- assets -------------
shutil.rmtree(DIST, ignore_errors=True)
os.makedirs(os.path.join(DIST, 'assets', 'fonts'))
open(os.path.join(DIST, 'assets', 'site.css'), 'w').write(CSS)
for f in ('inter-latin-wght-normal.woff2', 'inter-latin-ext-wght-normal.woff2'):
    shutil.copy(os.path.join(FONTS_WOFF, f), os.path.join(DIST, 'assets', 'fonts', f))
open(os.path.join(DIST, 'favicon.svg'), 'w').write(LOGO.replace('aria-hidden="true"', 'xmlns="http://www.w3.org/2000/svg"'))
json.dump({str(y): Y[y]['n'] for y in years}, open(os.path.join(DIST, 'assets', 'years.json'), 'w'))
for js in ('search.js', 'lab.js', 'links.js', 'check.js', 'compare.js'):
    shutil.copy(os.path.join(SRC, js), os.path.join(DIST, 'assets', js))

# ------------- shared fragments -------------
def era_table():
    rows = []
    for i, er in enumerate(ERAS):
        s = ES[i]
        rows.append(f'<tr><td><a href="/eras/{er["slug"]}/"><b>{er["a"]} to {er["b"]}</b></a><br>{e(er["name"])}</td><td>{e(OPENED[i])}</td><td class="num">{s["per_year"]}</td><td class="num">{s["unan"]}%</td><td>{ERA_NOTES[i]}</td></tr>')
    return f'<div class="tw" tabindex="0" role="region" aria-label="Table of the eight eras"><table class="eras"><thead><tr><th>Era</th><th>Opened by</th><th class="num">Per year</th><th class="num">Unanimous</th><th>What the documents show</th></tr></thead><tbody>{"".join(rows)}</tbody></table></div>'

OPENED = ['The UN starts work', '17 African states admitted in 1960; Council enlarged to 15 in 1965', 'End of the Portuguese empire, wars in Southern Africa and Lebanon',
          'Iran and Iraq ceasefire (598, 1987), end of the Cold War', 'Break-up of the Soviet Union and Yugoslavia, wars in Somalia and Bosnia, then the Rwanda genocide', 'The 9/11 attacks and the counter-terrorism resolution 1373 (2001)',
          'Libya intervention 2011, Syria vetoes from October 2011', "Russia's invasion of Ukraine"]
s = ES
def vn(i, k):
    return s[i]['vetoN'][k]
peak_y = max(FULL_YEARS, key=lambda y: Y[y]['n'])
ERA_NOTES = [
    f"Palestine, Kashmir, Indonesia, Korea. {s[0]['reg'].get('Institutional',0)}% of resolutions concern admissions, elections or appointments. The USSR casts {vn(0,'RUSSIAN FEDERATION/USSR')} of the {sum(s[0]['vetoN'].values())} vetoes and {s[0]['failed']} drafts fail for lack of votes. Palestine 1948 ({rlink(54)}) is the first \"threat to the peace\" finding, Korea 1950 ({rlink(82)}) the first \"breach of the peace\".",
    f"Africa rises to {s[1]['reg'].get('Africa',0)}% of resolutions. First mandatory sanctions, on Southern Rhodesia ({rlink(232)}). First \"Acting under Chapter VII\" ({rlink(253)}). The UK casts {vn(1,'UNITED KINGDOM')} vetoes; the US casts its first in {first_us_veto}.",
    f"The \"aggression\" era: the word appears in {s[2]['flags']['aggression']}% of resolutions, most of them about South Africa. Apartheid appears in {s[2]['themes']['apartheid']}%. The US becomes the main veto caster ({vn(2,'UNITED STATES')}), with the UK ({vn(2,'UNITED KINGDOM')}) and France ({vn(2,'FRANCE')}).",
    f"Output rises to {s[3]['per_year']} a year as the Cold War ends: ceasefires and peace operations for Iran and Iraq, Afghanistan, Namibia and Central America. Kuwait 1990 ({rlink(660)}) is the last \"breach of the peace\"; {rlink(678)} authorises \"all necessary means\". Only {s[3]['vetoed']} drafts are vetoed.",
    f"Wars inside states take over: Somalia, the former Yugoslavia, Cambodia, Rwanda, Haiti, Angola, Liberia. Output peaks at {Y[peak_y]['n']} resolutions in {peak_y}; \"humanitarian\" appears in {s[4]['themes']['humanitarian']}% of resolutions, against {s[3]['themes']['humanitarian']}% in 1988 to 1991. Rape is condemned for Bosnia ({rlink(798)}), and tribunals are set up for the former Yugoslavia ({rlink(827)}) and Rwanda ({rlink(955)}). Europe {s[4]['reg'].get('Europe',0)}%, Africa {s[4]['reg'].get('Africa',0)}%. In 1999 protection of civilians becomes an agenda item ({rlink(1265)}).",
    f"Peak unity: {s[5]['unan']}% unanimous. Chapter VII in {s[5]['flags']['ch7']}% of resolutions. Terrorism becomes a general threat ({rlink(1373)}). Women in {s[5]['themes']['women']}%, justice and impunity in {s[5]['themes']['justice']}%. Africa {s[5]['reg'].get('Africa',0)}%.",
    f"Longest texts (median {fmt(s[6]['words'])} words). Sanctions in {s[6]['themes']['sanctions']}%, women in {s[6]['themes']['women']}%, civilians in {s[6]['themes']['civilians']}%. Russia ({vn(6,'RUSSIAN FEDERATION/USSR')}) and China ({vn(6,'CHINA')}) lead the vetoes. The US and Russia vote alike on {AGREE['US and Russia'][6]}% of contested votes.",
    f"Output falls to {s[7]['per_year']} a year; {LAST_FULL} has {Y[LAST_FULL]['n']}, the lowest since {lowest_since}. Middle East {s[7]['reg'].get('Middle East',0)}%, the Americas (mostly Haiti) {s[7]['reg'].get('Americas',0)}%. Russia ({vn(7,'RUSSIAN FEDERATION/USSR')}) and the US ({vn(7,'UNITED STATES')}) lead the vetoes. The one adopted Ukraine resolution ({rlink(2774)}) speaks of a \"conflict\", with no finding of aggression or breach.",
]

def timeline(title=None, sub=None, ys=None):
    rows = [Y[y] for y in (ys or FULL_YEARS)]
    return timeline_chart(rows, ERAS, title or 'Output boomed after the Cold War; now both output and unanimity are falling',
                          sub or f'Resolutions adopted per year (bars) and share adopted unanimously (line), 1946 to {LAST_FULL}, by era')

def lang_chart():
    ser = [dict(name='"Decides" (binding wording)', values=[s[i]['flags']['decides'] for i in range(8)], color=GREY),
           dict(name='"Acting under Chapter VII"', values=[s[i]['flags']['ch7'] for i in range(8)], color=GREY, dash='5 3'),
           dict(name='"Threat to the peace"', values=[s[i]['flags']['threat'] for i in range(8)], color=BLUE, width=2.6, bold=True),
           dict(name='"Aggression"', values=[s[i]['flags']['aggression'] for i in range(8)], color=ORANGE, width=2.6, bold=True)]
    pk = max(range(8), key=lambda i: s[i]['flags']['aggression'])
    return era_lines_chart(ERA_LABELS, ser, '"Aggression" faded; "threat to the peace" and binding language became routine',
                           f'Share of resolutions whose text uses each term, by era, all {fmt(len(R))} resolutions',
                           note=f'"Breach of the peace" was found only {len({1950,1982,1987,1990})} times: Korea 1950, Falklands 1982, Iran-Iraq 1987, Kuwait 1990.',
                           peak_note=(pk, s[pk]['flags']['aggression'], 'mostly South Africa', ORANGE))

def veto_chart():
    mem = [dict(name=P5NAME[k], values=[s[i]['vetoN'][k] for i in range(8)]) for k in P5KEYS]
    return small_multiples(mem, ERA_LABELS[:7] + ['2022-25'], 'The veto moved from Moscow to Washington, then back to Moscow and Beijing',
                           f'Vetoed drafts on which each permanent member voted no, by era, 1946 to {LAST_FULL}', accent=RED)

def agree_chart():
    ser = [dict(name='US and France', values=AGREE['US and France'], color=GREY), dict(name='Russia and China', values=AGREE['Russia and China'], color=GREY),
           dict(name='France and Russia', values=AGREE['France and Russia'], color=GREY), dict(name='US and Russia', values=AGREE['US and Russia'], color=BLUE, width=2.6, bold=True)]
    return era_lines_chart(ERA_LABELS[:7] + ['2022-25'], ser, f'On contested votes, the US and Russia now agree {AGREE["US and Russia"][7]}% of the time',
                           'Share of contested votes (any no vote or abstention, or a failed draft) on which both members voted the same way',
                           note="Russia and China shown from 1975: China's seat was held by the Republic of China (Taipei) until 1971.")

REG_CATS = ['Africa', 'Middle East', 'Europe', 'Asia', 'Americas', 'Thematic', 'Institutional', 'Other']
def region_chart():
    rows = [(ERA_LABELS[i], {c: s[i]['reg'].get(c, 0) for c in REG_CATS}) for i in range(8)]
    return stacked_chart(rows, REG_CATS, "Africa went from absent to half of the Council's work",
                         'Share of resolutions by region of the situation in the title, by era (institutional = admissions, elections, appointments)')

def inside_chart():
    ser = [dict(name='Humanitarian', values=[s[i]['themes']['humanitarian'] for i in range(8)], color=GREY, width=2.2),
           dict(name='Human rights', values=[s[i]['themes']['human-rights'] for i in range(8)], color=GREY),
           dict(name='Children', values=[s[i]['themes']['children'] for i in range(8)], color=GREY, dash='5 3'),
           dict(name='Civilians', values=[s[i]['themes']['civilians'] for i in range(8)], color=GREY, dash='2 3'),
           dict(name='Women', values=[s[i]['themes']['women'] for i in range(8)], color=BLUE, width=2.6, bold=True),
           dict(name='Sexual violence', values=[s[i]['themes']['sexual-violence'] for i in range(8)], color=ORANGE, width=2.2, bold=True)]
    return era_lines_chart(ERA_LABELS, ser, 'The 1990s civil wars brought civilians into the texts; standing agendas followed',
                           'Share of resolutions whose text mentions each subject, by era')

def binding_chart():
    ser = [dict(name='"Decides"', values=[s[i]['flags']['decides'] for i in range(8)], color=BLUE, width=2.6, bold=True),
           dict(name='"Acting under Chapter VII"', values=[s[i]['flags']['ch7'] for i in range(8)], color=GREY, width=2.2, dash='5 3'),
           dict(name='"All necessary means/measures"', values=[s[i]['flags']['all_necessary'] for i in range(8)], color=GREY)]
    return era_lines_chart(ERA_LABELS, ser, 'The Council moved from recommending to deciding', 'Share of resolutions using binding or enforcement wording, by era')

def bare(svg):
    m = re.match(r'<svg viewBox="0 0 (\d+) (\d+)"', svg)
    w, h = int(m.group(1)), int(m.group(2))
    svg = re.sub(r'(</title>)<text[^>]*>.*?</text><text[^>]*>.*?</text>', r'\1', svg, count=1)
    return svg.replace(f'viewBox="0 0 {w} {h}"', f'viewBox="0 52 {w} {h-52}"', 1)

MONTHS = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December']
def nice_date(d):
    try:
        y, m, dd = d.split('-'); return f'{int(dd)} {MONTHS[int(m) - 1]} {y}'
    except Exception:
        return d

def fig(svg, cap):
    # title and subtitle as text above the chart, so they wrap on a phone; only the chart scrolls
    m = re.search(r'</title><text[^>]*>(.*?)</text><text[^>]*>(.*?)</text>', svg)
    t, sub = (m.group(1), m.group(2)) if m else ('', '')
    head = f'<p class="ctitle">{t}</p><p class="csub">{sub}</p>' if m else ''
    fid = ('chart-' + re.sub(r'[^a-z0-9]+', '-', re.sub(r'&[a-z#0-9]+;', '', t.lower())).strip('-'))[:50].strip('-') if m else ''
    return f'<figure{f" id=\"{fid}\"" if fid else ""}>{head}<div class="cscroll" tabindex="0" role="region" aria-label="Chart: {t or "chart"}">{bare(svg) if m else svg}</div><figcaption>{cap}</figcaption></figure>'

CAP_VOTES = f'Source: UNSC votes since 1946 database, Sciences Po Atelier de cartographie and GRAM (CC BY 4.0), 1946 to {LAST_FULL}.'
CAP_TEXT = f'Source: full text of all {fmt(len(R))} resolutions (CR-UNSC corpus and UN machine-readable resolutions). Term counts are pattern matches, checked by hand on samples.'
CAP_TITLES = 'Source: resolution titles, classified by the region of the situation they concern.'

# ------------- themes (the six findings) -------------
THEME_PAGES = [
    ('from-advising-to-ordering', 'The Council went from recommending to ordering',
     f'"Decides" appears in {s[0]["flags"]["decides"]}% of resolutions in the founding era and {s[7]["flags"]["decides"]}% since 2022. "Acting under Chapter VII" went from about 1% of resolutions before 1988 to {s[7]["flags"]["ch7"]}%.'),
    ('language-of-threat', 'The vocabulary of war changed',
     f'"Aggression" peaked in 1975 to 1987, mostly about South Africa, then all but disappeared. "Breach of the peace" was found for only four wars, the last in 1990. "Threat to the peace" became the routine trigger: {s[0]["flags"]["threat"]}% of resolutions in the founding era, {s[7]["flags"]["threat"]}% today.'),
    ('the-veto', 'The veto map flipped twice',
     f'The USSR cast most vetoes until 1960, the United States from the 1970s to the 1990s, Russia and China since 2011. {TOTAL_VETOED} drafts have been vetoed since 1946.'),
    ('unity-and-division', 'Unity rose and is now falling',
     f'Unanimous adoption climbed from {s[0]["unan"]}% in the founding years to {s[5]["unan"]}% in 2001 to 2010, then fell to {Y[LAST_FULL]["u"]}% in {LAST_FULL}. On contested votes the US and Russia now agree {AGREE["US and Russia"][7]}% of the time, against {AGREE["US and Russia"][4]}% in the 1990s.'),
    ('wars-inside-states', 'From wars between states to wars inside them',
     f'The civil wars of the 1990s, from Somalia and Bosnia to Rwanda, changed the texts: "humanitarian" went from {s[3]["themes"]["humanitarian"]}% of resolutions in 1988 to 1991 to {s[4]["themes"]["humanitarian"]}% in 1992 to 2000, and rape was first condemned for Bosnia in 1992. From 1999 civilians, children and women became standing agendas: women now appear in {s[6]["themes"]["women"]}% of resolutions and civilians in {s[6]["themes"]["civilians"]}%.'),
    ('where-the-council-looks', 'Africa took over the agenda',
     f'Africa went from {s[0]["reg"].get("Africa",0)}% of resolutions in the founding era to {s[6]["reg"].get("Africa",0)}% in 2011 to 2021.'),
]

THEME_QUESTIONS = {
    'from-advising-to-ordering': [('How often does the Council now "decide" rather than "call upon"?', 'chart-the-council-moved'), ('When did "Acting under Chapter VII" become standard wording?', 'chart-chapter-vii-became'), ('Which resolution used it first?', 'chart-chapter-vii-became')],
    'language-of-threat': [('What do "threat to the peace", "breach of the peace" and "aggression" mean?', 'chart-aggression-faded'), ('Which four wars did the Council call a breach of the peace?', 'breach-of-the-peace-open-invasions-only'), ("Has it ever called Russia's war in Ukraine an act of aggression?", 'aggression-a-cold-war-word')],
    'the-veto': [('What is veto power, and who holds it?', 'what-is-veto-power'), ('Who vetoed most in each era?', 'chart-the-veto-moved'), ('Which drafts did Russia and China veto together?', 'joint-russia-and-china-vetoes')],
    'unity-and-division': [('How often are resolutions adopted unanimously, year by year?', 'chart-unanimity-rose'), ('How often do the US and Russia vote the same way?', 'chart-on-contested-votes'), ('Which permanent members abstain most?', 'abstention-is-the-new-protest')],
    'wars-inside-states': [('When did civil wars and humanitarian crises take over the agenda?', 'chart-the-1990s-civil-wars'), ('When was rape first condemned, and when did sexual violence become an agenda?', 'chart-the-1990s-civil-wars'), ('Why are resolutions now about eight times longer?', 'chart-resolutions-grew')],
    'where-the-council-looks': [('Which regions has the Council focused on, era by era?', 'chart-africa-went'), ('Which 20 countries are most often the subject of a resolution?', 'chart-the-20-countries'), ('Why has Europe almost left the adopted texts?', 'chart-the-20-countries')],
}
TOOL_CAN = {}  # filled in tools_html(), reused on each tool's own page
RESEARCH_CUE = '<p class="meta">See the tools at work: <a href="/research/">nine published reports checked against the record</a>.</p>'  # on tool and About pages, not in the menu

def arrows(items, label):
    """A labelled list with red arrows. items: text, or (text, anchor or URL) to make it a link."""
    lis = ''
    for x in items:
        t, h = (x, None) if isinstance(x, str) else x
        lis += f'<li><a href="{h if h.startswith(("/", "#")) else "#" + h}">{e(t)}</a></li>' if h else f'<li>{e(t)}</li>'
    return f'<p class="qlabel">{label}</p><ul class="arrows">{lis}</ul>'

def qbox(items, label):
    return f'<div class="qbox">{arrows(items, label)}</div>'

def theme_body(slug):
    if slug == 'from-advising-to-ordering':
        firsts = f'The first resolution to state "Acting under Chapter VII" is {rlink(253)}, on Southern Rhodesia. The phrase then stays rare until Iraq\'s invasion of Kuwait: from 1990 it becomes standard wording.'
        yr = [(str(y), Y[y]['ch7']) for y in FULL_YEARS if y >= 1985]
        return (fig(binding_chart(), CAP_TEXT) + f'<p>Before the 1990s most resolutions "call upon" or "request". The Council\'s binding power under Article 25 of the Charter was there, but rarely used. {firsts}</p>'
                + fig(bars_chart(yr, 'Chapter VII became standard wording after 1990', 'Share of resolutions each year that state "Acting under Chapter VII", 1985 onwards', accent_keys=('1990',), unit='%'), CAP_TEXT)
                + '<h2>Rules for every state</h2><p>Since 2001 some resolutions bind all UN members in general terms rather than about one crisis, which lawyers call the Council\'s quasi-legislative role. Three landmarks:</p><ul>'
                + f'<li>{rlink(1373)}: duties on all states to counter terrorist financing and safe havens.</li><li>{rlink(1540)}: all states must stop non-state actors getting weapons of mass destruction.</li><li>{rlink(2178)}: obligations on all states over foreign terrorist fighters.</li></ul>')
    if slug == 'language-of-threat':
        ag = ''.join(f'<li>{rlink(r["n"])} {e(r["topic"])}</li>' for r in AGG)
        br = ''.join(f'<li>{rlink(r["n"])} {e(r["topic"])}</li>' for r in BREACH)
        tg = ', '.join(f'{k} {v}' for k, v in AGG_TARGETS.most_common())
        after = ''.join(f'{rlink(r["n"])}' for r in AGG_AFTER_88)
        return (f'<p>Article 39 of the Charter lets the Council act once it finds a "threat to the peace, breach of the peace, or act of aggression". The three terms have had very different lives in the documents.</p>'
                + fig(lang_chart(), CAP_TEXT)
                + f'<h2>Aggression: a Cold War word</h2><p>{len(AGG)} resolutions speak of an "act of aggression". The states named in them: {tg}. After 1988 the phrase appears only once, in {after}, about hypothetical nuclear attacks. No adopted resolution has found an act of aggression since, including over Kuwait in 1990 and Ukraine since 2022. Resolution {rlink(2774)} speaks of the "Russian Federation-Ukraine conflict".</p><ul class="cols">{ag}</ul>'
                + f'<h2>Breach of the peace: open invasions only</h2><p>The Council has found a breach of the peace in only {len(BREACH)} resolutions, about four wars between states.</p><ul class="plain">{br}</ul>'
                + f'<h2>Threat to the peace: the all-purpose key</h2><p>The first finding is Palestine in 1948 ({rlink(54)}). Since 2001 the Council has also applied it to terrorism ({rlink(1373)}), weapons of mass destruction ({rlink(1540)}) and Ebola ({rlink(2177)}). It now appears in {s[7]["flags"]["threat"]}% of resolutions, because a threat finding is what opens Chapter VII.</p>'
                + '<p><a href="/language/?q=aggression">Track any word yourself in the Language lab</a>.</p>')
    if slug == 'the-veto':
        tot = ' '.join(f'{P5NAME[k]} {VETO_TOTAL[k]},' for k in P5KEYS).rstrip(',')
        rows = ''.join(f'<tr><td class="num">{d["date"]}</td><td>{e(d["symbol"])}</td><td>{e(d["title"][:140])}</td><td>{e(", ".join(d["vetoed_by"]))}</td><td class="num">{d["yes"]}-{d["no"]}-{d["abst"]}</td></tr>' for d in sorted([d for d in DRAFTS if d['outcome'] == 'vetoed'], key=lambda d: d['date'], reverse=True))
        joint = sorted([d for d in DRAFTS if d['outcome'] == 'vetoed' and d['votes'].get('RUSSIAN FEDERATION/USSR') == 'N' and d['votes'].get('CHINA') == 'N' and d['year'] > 1971], key=lambda d: d['date'], reverse=True)
        jrows = ''.join(f'<tr><td class="num">{d["date"]}</td><td>{e(d["symbol"])}</td><td>{e(d["title"][:140])}</td><td class="num">{d["yes"]}-{d["no"]}-{d["abst"]}</td></tr>' for d in joint)
        explain = (f'<h2>What is veto power?</h2><p>Decisions of the Security Council on anything beyond procedure need nine of the fifteen votes, and none of the five permanent members may vote against (Article 27 of the UN Charter). A single no vote from a permanent member therefore blocks a draft, however many members support it. That no vote is the veto. By long practice an abstention by a permanent member does not block adoption.</p>'
                   '<h2>Which countries have veto power?</h2><p>The five permanent members: China, France, Russia (the Soviet Union until December 1991), the United Kingdom and the United States. China\'s seat was held by the Republic of China (Taipei) until October 1971. The ten elected members have no veto.</p>')
        joint_html = f'<h2>Joint Russia and China vetoes</h2><p>{len(joint)} drafts were vetoed by Russia and China voting no together, all since 1972, newest first.</p><div class="tw" tabindex="0" role="region" aria-label="Table"><table><thead><tr><th>Date</th><th>Document</th><th>Subject</th><th class="num">Vote</th></tr></thead><tbody>{jrows}</tbody></table></div>'
        return (explain + fig(veto_chart(), CAP_VOTES + ' A draft vetoed by two members counts for both.') + joint_html
                + f'<p>Totals since 1946, counting each member\'s no votes on vetoed drafts: {tot}. The US cast its first veto in {first_us_veto}.</p>'
                + f'<h2>Every vetoed draft</h2><p class="meta">{TOTAL_VETOED} vetoed drafts, newest first. Votes are yes-no-abstain. <a href="/votes/drafts/">All {len(DRAFTS)} failed and vetoed drafts</a>.</p><div class="tw" tabindex="0" role="region" aria-label="Table"><table><thead><tr><th>Date</th><th>Document</th><th>Subject</th><th>Vetoed by</th><th class="num">Vote</th></tr></thead><tbody>{rows}</tbody></table></div>')
    if slug == 'unity-and-division':
        ab = ''.join(f'<tr><td>{ERA_LABELS[i]}</td>' + ''.join(f'<td class="num">{s[i]["absP5"][k]}</td>' for k in P5KEYS) + '</tr>' for i in range(8))
        return (fig(timeline('Unanimity rose to over 90% after the Cold War and is now falling'), CAP_VOTES)
                + fig(agree_chart(), CAP_VOTES + f' {fmt(CONTESTED_N)} contested votes.')
                + f'<h2>Abstention is the new protest</h2><p>Permanent members rarely veto adopted texts; they abstain. Abstentions by each permanent member on adopted resolutions:</p><div class="tw" tabindex="0" role="region" aria-label="Table"><table><thead><tr><th>Era</th>' + ''.join(f'<th class="num">{P5NAME[k]}</th>' for k in P5KEYS) + f'</tr></thead><tbody>{ab}</tbody></table></div><p><a href="/votes/">See every member\'s voting record</a>.</p>')
    if slug == 'wars-inside-states':
        return (f'<p>Wars inside states were on the agenda long before: the Congo from 1960 ({rlink(143)}) and Cyprus from 1964 ({rlink(186)}). What changed in 1992 is scale. With the Cold War over, civil wars in Somalia, the former Yugoslavia, Cambodia, Rwanda, Haiti, Angola and Liberia became most of the Council\'s work, and their humanitarian side came into the texts: aid convoys, refugees, civilians. {rlink(794)} authorised force to protect relief operations in Somalia. {rlink(798)} condemned the "massive, organized and systematic detention and rape of women" in Bosnia, and the tribunals for the former Yugoslavia ({rlink(827)}) and Rwanda ({rlink(955)}) listed rape as a crime against humanity.</p>'
                + f'<p>From 1999 these concerns became agendas of their own, discussed for every situation: children ({rlink(1261)}) and civilians ({rlink(1265)}) in 1999, women ({rlink(1325)}) in 2000, sexual violence ({rlink(1820)}) in 2008. That is why their language now appears in most resolutions.</p>'
                + fig(inside_chart(), CAP_TEXT)
                + fig(bars_chart([(ERA_LABELS[i], s[i]['words']) for i in range(8)], 'Resolutions grew several times longer', 'Median number of words per resolution, by era', accent_keys=(ERA_LABELS[6],)), CAP_TEXT)
                + f'<p>The growth in length reflects multidimensional mandates: a peace operation resolution now lists tasks on civilians, human rights, elections, sexual violence, children and the rule of law. <a href="/themes/new-agendas/">When each new agenda arrived</a>.</p>')
    if slug == 'where-the-council-looks':
        cc = collections.Counter(c for r in R for c in r['about'])
        top = [(c, v, '') for c, v in cc.most_common(20)]
        return (fig(region_chart(), CAP_TITLES) + fig(hbars_chart(top, 'The 20 countries most often the subject of a resolution', 'Number of resolutions tagged with each country, 1946 to 2026', accent=3), 'Source: country tags of the CR-UNSC corpus (from the UN Digital Library); resolutions after January 2026 not tagged.')
                + '<p>The map of crises moved with history: Asia and Palestine in the founding years, decolonisation and Cyprus in the 1960s, the Middle East and Southern Africa in the late Cold War, the Balkans in the 1990s, then Africa\'s civil wars. Europe has almost left the adopted texts, partly because of the veto: Ukraine appears in the vetoed drafts.</p>')

AGENDAS = [(2018, 2417, 'Starvation of civilians as a method of warfare', r'food insecurity|starvation of civilians'), (2015, 2250, 'Youth, peace and security', r'youth, peace|youth and peace'),
           (2015, 2242, 'Climate change, inside a women and peace resolution', r'climate change'), (2014, 2177, 'Ebola declared a threat to international peace and security', r'\bhiv\b|ebola|covid'),
           (2014, 2178, 'Foreign terrorist fighters, with duties on all states', r'foreign terrorist fighters'), (2008, 1816, 'Piracy off Somalia', r'\bpiracy\b'),
           (2008, 1820, 'Sexual violence as a tactic of war', r'sexual violence'), (2006, 1674, 'Responsibility to protect, citing the 2005 World Summit', r'responsibility to protect'),
           (2004, 1540, 'Weapons of mass destruction and non-state actors', None), (2001, 1373, 'Terrorism as a general threat, with duties on all states', r'terroris'),
           (2000, 1325, 'Women and peace and security', r'women and peace|women, peace'), (2000, 1308, 'HIV/AIDS as a security issue', None),
           (1999, 1265, 'Protection of civilians', r'protection of civilians'), (1999, 1261, 'Children and armed conflict', r'children (and|in) armed conflict|child soldier'),
           (1990, 678, '"All necessary means": authorising force', r'all necessary means'), (1968, 253, 'First "Acting under Chapter VII"', r'(acting|action) under chapter v[il1]{2}\b'),
           (1966, 232, 'First mandatory sanctions (Southern Rhodesia)', None), (1964, 186, '"Peace-keeping" (the Cyprus force)', r'peace-?keep'),
           (1948, 54, 'First "threat to the peace" finding (Palestine)', r'threat to (international )?(the )?peace')]
def agendas_body():
    rows = ''
    for y, n, lab, p in AGENDAS:
        cnt = sum(1 for r in R if re.search(p, r['text'].lower())) if p else ''
        rows += f'<tr><td class="num">{y}</td><td>{rlink(n)}</td><td>{e(lab)}</td><td class="num">{cnt}</td></tr>'
    return ('<p>Almost every theme the Council now treats as routine arrived after 1990, most between 1999 and 2018. Each row is the landmark resolution where the idea is set out as Council business. The last column counts resolutions whose text uses the term.</p>'
            + f'<div class="tw" tabindex="0" role="region" aria-label="Table"><table><thead><tr><th class="num">Year</th><th>Resolution</th><th>What entered the vocabulary</th><th class="num">Resolutions using it</th></tr></thead><tbody>{rows}</tbody></table></div>'
            + '<p>The Council started as a body that refereed wars between states. It is now a body that legislates on how wars are fought inside states, and on threats that are not wars at all.</p>')

# ------------- TOOLS (home) -------------
def tools_html():
    # 1. search preview: real resolutions about Rwanda
    rwall = [r for r in R if 'rwanda' in r['text'].lower() and 1992 <= r['year'] <= 2000 and r['flags']['ch7']]
    rw = [r for r in rwall if 'rwanda' in r['topic'].lower()][:3]
    res = ''.join(f'<div class="pr"><span class="pt">UN Security Council Resolution {r["n"]} ({r["year"]})</span><span class="pd">{e(r["topic"][:90])}</span></div>' for r in rw)
    nrw = len(rwall)
    search_ill = f'''<div class="mock" role="img" aria-label="Preview of Super search: results for Rwanda with filters"><div class="mq"><span>Rwanda</span><span class="mb">Search</span></div><div class="mg"><div class="mf"><span class="fl">Era</span><span class="fc on">1992-2000</span><span class="fc">2001-10</span><span class="fl">Charter wording</span><span class="fc on">Chapter VII</span><span class="fc">Threat to the peace</span><span class="fl">Theme</span><span class="fc">Refugees</span><span class="fc">Justice and impunity</span></div><div class="mr"><span class="mc">{nrw} results</span>{res}</div></div></div>'''
    # 2. language lab preview: share of resolutions per year using "aggression"
    ys = FULL_YEARS
    cnt = {y: sum(1 for r in R if r['year'] == y and re.search(r'\baggression\b', r['text'].lower())) for y in ys}
    sh = {y: 100 * cnt[y] / Y[y]['n'] for y in ys}
    mx = max(sh.values()); pk = max(ys, key=lambda y: sh[y]); bw = 560 / len(ys)
    bars = ''.join(f'<rect x="{i*bw+0.6:.1f}" y="{200-sh[y]/mx*180:.1f}" width="{bw-1.2:.1f}" height="{sh[y]/mx*180:.1f}" fill="{BLUE if y == pk else GREY}"><title>{y}: {cnt[y]} of {Y[y]["n"]} resolutions</title></rect>' for i, y in enumerate(ys))
    lab_ill = f'''<div class="mock"><div class="mq"><span>aggression</span><span class="mb">Show</span></div><svg viewBox="0 0 560 230" role="img" aria-label="Share of resolutions using the word aggression each year, peaking at {round(sh[pk])}% in {pk}">{bars}<text x="{list(ys).index(pk)*bw+bw/2:.1f}" y="{200-180-6:.1f}" font-size="13" font-weight="700" fill="{TEXT}" text-anchor="middle">{round(sh[pk])}% in {pk}</text><text x="0" y="222" font-size="12" fill="{MUTED}">1946</text><text x="560" y="222" font-size="12" fill="{MUTED}" text-anchor="end">{LAST_FULL}</text></svg></div>'''
    # 3. members and votes preview: agreement heat map, pairs x eras
    cells = ''
    cw, ch, lx = 52, 34, 150
    for pi, (lab, vals) in enumerate(AGREE.items()):
        cells += f'<text x="{lx-10}" y="{30+pi*ch+22}" font-size="13" fill="{TEXT}" text-anchor="end">{e(lab)}</text>'
        for i, v in enumerate(vals):
            if v is None:
                cells += f'<rect x="{lx+i*cw}" y="{30+pi*ch}" width="{cw-3}" height="{ch-3}" fill="#f6f6f3"/>'
                continue
            cells += f'<rect x="{lx+i*cw}" y="{30+pi*ch}" width="{cw-3}" height="{ch-3}" fill="{BLUE}" fill-opacity="{0.08+0.92*v/100:.2f}"><title>{e(lab)}, {ERA_LABELS[i]}: {v}%</title></rect><text x="{lx+i*cw+(cw-3)/2}" y="{30+pi*ch+21}" font-size="12" font-weight="600" fill="{"#fff" if v >= 55 else TEXT}" text-anchor="middle">{v}</text>'
    for i, l in enumerate(ERA_LABELS):
        cells += f'<text x="{lx+i*cw+(cw-3)/2}" y="20" font-size="11" fill="{MUTED}" text-anchor="middle">{l[:4]}</text>'
    heat = f'<div class="mock"><svg viewBox="0 0 570 180" role="img" aria-label="Heat map: how often pairs of permanent members voted alike on contested votes, by era">{cells}<text x="{lx}" y="176" font-size="11" fill="{MUTED}">% of contested votes cast alike, by era (start year shown)</text></svg></div>'
    # 4. resolution page preview
    r = BYN[1325]
    t = r['text']; k = t.find('Urges Member States'); quote = t[k:k+150].rsplit(' ', 1)[0] if k >= 0 else ''
    rp = f'''<div class="mock rp" role="img" aria-label="Preview of a resolution page: resolution 1325 (2000)"><span class="rk">S/RES/1325 (2000) · {r["date"]}</span><span class="rh">UN Security Council Resolution 1325 (2000)</span><span class="rl">{e(r["topic"])}</span><span class="rb"><span class="badge grey">Unanimous</span> Yes {r["yes"]} · No {r["no"]} · Abstained {r["abst"]}</span><span class="rc">Cited by {len(r["cited_by"])} later resolutions</span><span class="rt">{e(quote)}…</span></div>'''
    rows = [
        ('/search/', 'Super search', 'Search every word of every resolution', f'The full text of all {fmt(len(R))} resolutions, with filters.',
         [f'Find every Chapter VII resolution on Rwanda from 1992 to 2000 ({nrw} of them)', 'Filter by era, region, theme, Charter wording, vote and country', 'Search an exact phrase in quotes, like "all necessary means"'], search_ill),
        ('/language/', 'Language lab', 'See how the Council\'s words changed', 'Type any word or phrase and get its share of resolutions, year by year since 1946.',
         ['Chart any term, from sovereignty to climate change', 'Spot when new vocabulary arrived, like sexual violence', 'Watch Cold War words like aggression fade'], lab_ill),
        ('/votes/', 'Members and votes', 'Find patterns in who votes with whom', f'The voting record of all {len(COUNTRIES)} countries that have sat on the Council.',
         ['Look up how any member voted, resolution by resolution', f'Compare how often the permanent members vote alike: the US and Russia agreed on {AGREE["US and Russia"][7]}% of contested votes since 2022', f'Browse all {len(DRAFTS)} vetoed and failed drafts'], heat),
        ('/resolutions/', 'All resolutions', 'Read any resolution in full', 'Every resolution since 1946 has its own page, with a link to the official document.',
         ['Read the full text, paragraph by paragraph', 'See how each member voted and which Charter terms it uses', 'Follow the resolutions it cites and the later ones that cite it'], rp),
    ]
    for href, name, head, txt, can, ill in rows:
        TOOL_CAN[href] = can
    out = '<h2>Tools to analyse the resolutions</h2><div class="tools">'
    for i, (href, name, head, txt, can, ill) in enumerate(rows):
        out += f'<div class="tool{" rev" if i % 2 else ""}"><div class="ttext"><span class="tag">{name}</span><h3>{head}</h3><p>{e(txt)}</p>{arrows(can, "What you can do")}<a class="btn" href="{href}">Open {name.lower() if name != "Super search" else "Super search"}</a></div><div class="till">{ill}</div></div>'
    return out + '</div>'

# ------------- HOME -------------
def home():
    stats = f'''<div class="stats"><div><b>{fmt(len(R))}</b><span>resolutions, 1946 to 2026</span></div><div class="red"><b>{TOTAL_VETOED}</b><span>vetoed drafts</span></div><div><b>{len(COUNTRIES)}</b><span>countries that have sat on the Council</span></div><div><b>{fmt(len(allvotes))}</b><span>recorded votes</span></div></div>'''
    finds = ''.join(f'<li><b>{e(t)}.</b> {e(x)} <a class="more" href="/themes/{sl}/">Read more</a></li>' for sl, t, x in THEME_PAGES)
    glance = f'The Council adopted about {s[0]["per_year"]} resolutions a year in its first era and over 60 a year from 1992 to 2010. Output has fallen every year since 2021, to {Y[LAST_FULL]["n"]} in {LAST_FULL}, the lowest since {lowest_since}. The quiet years of the Cold War were divided years: unanimity often sat below half.'
    maxn = max(Y[y]['n'] for y in FULL_YEARS); bw = 560 / len(FULL_YEARS)
    mini = ''.join(f'<rect x="{i*bw+0.6:.1f}" y="{240-Y[y]["n"]/maxn*240:.1f}" width="{bw-1.2:.1f}" height="{Y[y]["n"]/maxn*240:.1f}" fill="{BLUE if y in (peak_y, LAST_FULL) else GREY}"><title>{y}: {Y[y]["n"]} resolutions</title></rect>' for i, y in enumerate(FULL_YEARS))
    charts = [binding_chart(), lang_chart(), veto_chart(), agree_chart(), inside_chart(), region_chart()]
    blocks = '<h2>What stands out</h2><div class="blocks">' + ''.join(
        f'<a class="block" href="/themes/{sl}/"><div class="btext"><span class="no{" o" if i == 1 else ""}">{i+1:02d}</span><b>{e(t)}</b><p>{e(x)}</p>{arrows([q for q, _ in THEME_QUESTIONS[sl]], "Questions answered")}<span class="more">Read the full analysis</span></div><div class="bchart" role="img" aria-label="Chart: {e(t)}">{bare(charts[i])}</div></a>'
        for i, (sl, t, x) in enumerate(THEME_PAGES)) + '</div>'
    tools = tools_html()
    nn = lambda x: int(x) if str(x).isdigit() else -1
    vet = [d for d in DRAFTS if d['outcome'] == 'vetoed']
    lone9 = sum(1 for d in vet if len(d['vetoed_by']) == 1 and nn(d['yes']) >= 9)
    big13 = sum(1 for d in vet if nn(d['yes']) >= 13)
    conflicts = sum(1 for date, who, _ in CONFLICT_CASES for d in vet if d['date'] == date and any(who in x for x in d['vetoed_by']))
    since01 = [r for r in R if r['year'] >= 2001]
    afr01 = round(100 * sum(r['region'] == 'Africa' for r in since01) / len(since01))
    ideas = [(1, 'A veto should need two permanent members', f'{lone9} vetoed drafts had the votes to pass and were blocked by one member alone.'),
             (2, 'No vote on a conflict you are part of', f'At least {conflicts} vetoes concerned a conflict the vetoing member was part of.'),
             (3, 'A veto against 13 or 14 votes goes to the General Assembly', f'{big13} drafts were vetoed even though 13 or more members voted for them.'),
             (4, 'Permanent seats for Africa', f'{afr01}% of resolutions since 2001 are about Africa, which holds no permanent seat.')]
    cards = ''.join(f'<a class="idea" href="/reform/#idea-{k}"><span class="ino">{k}</span><b>{e(t)}</b><span>{e(x)}</span></a>' for k, t, x in ideas)
    reform_band = f'''<section class="reformband" id="reform" aria-labelledby="reform-h"><div class="in"><p class="kicker">Reform</p><h2 id="reform-h">Four ideas to reform the Security Council</h2>
<p class="rlede">Reform has been negotiated for decades without agreement. The votes and vetoes on this site point to four concrete proposals. They would cost the permanent members influence, so none will pass easily. We put them forward to open debate.</p>
<div class="ideas">{cards}</div><p style="margin:22px 0 0"><a class="btn" href="/reform/">Read the four ideas and the evidence</a></p></div></section>'''
    basics = f'''<section class="fullband"><div class="in"><p class="kicker">Start here</p><h2 style="margin-top:4px">New to the Security Council?</h2><p class="muted">The basics in five boxes. <a href="/about/security-council/">Read the full explainer</a>.</p>
<div class="basics">
<a class="basic" href="/about/security-council/"><span class="tag">What it is</span><b>The UN's body for peace and security</b><span>All UN members agree to carry out its decisions (Article 25 of the Charter).</span></a>
<a class="basic" href="/votes/"><span class="tag">Who sits on it</span><b>15 members, 5 permanent</b><span>China, France, Russia, the United Kingdom and the United States, plus ten members elected for two years.</span></a>
<a class="basic" href="/themes/the-veto/"><span class="tag">How it decides</span><b>Nine votes and no veto</b><span>A single no from a permanent member blocks a draft. {TOTAL_VETOED} drafts have been vetoed since 1946.</span></a>
<a class="basic" href="/themes/from-advising-to-ordering/"><span class="tag">What it can do</span><b>Recommend, or order</b><span>Chapter VI to settle disputes; Chapter VII for sanctions, peace operations and the use of force.</span></a>
<a class="basic" href="/resolutions/"><span class="tag">What a resolution is</span><b>{fmt(len(R))} decisions, numbered since 1946</b><span>Browse every resolution with its full text, vote and citations.</span></a>
</div></div></section>'''
    body = f'''<section class="hero"><div><p class="kicker">An independent record</p><h1>80 years of the UN Security Council</h1>
<p class="lede">Understanding the Security Council through its resolutions: patterns in themes, voting and language since 1946, drawn from every resolution, vote and veto. Every figure is counted from the documents.</p>
<form class="search-hero" action="/search/" role="search"><label for="hq" class="sr">Search all resolutions</label><input id="hq" name="q" type="search" placeholder="Search all {fmt(len(R))} resolutions: Rwanda, sanctions, ceasefire"><button>Search</button></form>
<div class="chips"><a class="chip" href="/search/?region=Africa">Resolutions on Africa</a><a class="chip" href="/resolutions/1325/">1325 Women and peace</a><a class="chip" href="/resolutions/678/">678 Kuwait</a><a class="chip" href="/themes/the-veto/">Every veto</a></div></div>
<div class="mini"><p class="meta" style="font-weight:700;color:var(--text);margin-bottom:6px">Resolutions per year, {FULL_YEARS[0]} to {LAST_FULL}</p><svg viewBox="0 0 560 240" role="img" aria-label="Resolutions per year, {FULL_YEARS[0]} to {LAST_FULL}: {Y[peak_y]['n']} in {peak_y}, {Y[LAST_FULL]['n']} in {LAST_FULL}">{mini}</svg><div class="lbl"><span>{FULL_YEARS[0]}</span><b>{Y[peak_y]['n']} in {peak_y}</b><b>{Y[LAST_FULL]['n']} in {LAST_FULL}</b></div><a class="reformcue" href="#reform"><span>New</span> Four ideas for reform <i aria-hidden="true">&darr;</i></a></div></section>
{reform_band}
{stats}
{blocks}
<h2>At a glance</h2>{fig(timeline(), CAP_VOTES)}<p>{glance}</p>
<h2>The eight eras</h2><p>The periods follow political breaks, not decades. Each break shows in the data: a jump in output, a change in unanimity, a new veto caster or new words.</p>{era_table()}
{basics}
{tools}
<h2 id="for-researchers">For researchers</h2>
<p>Nine published reports on the Security Council, from Security Council Report, Crisis Group, Oxfam and others, each checked against the record, with the searches that let you repeat the check.</p>
<p><a class="btn" href="/research/">Open the research guide</a></p>
<h2 id="more-tools">More tools</h2>
<div class="cards">
<a class="card" href="/check/"><b>Claim checker</b><br>Test a figure: count resolutions by region, country, theme and period, and choose what to divide by.</a>
<a class="card" href="/compare/"><b>Compare two resolutions</b><br>See what a mandate renewal kept, changed, added or dropped.</a>
<a class="card" href="/years/{LAST_FULL}/"><b>{LAST_FULL} in review</b><br>The year in numbers, and a page for every year since {years[0]}.</a>
<a class="card" href="/votes/abstentions/"><b>Abstentions and split votes</b><br>Who withheld support, year by year and by member.</a>
<a class="card" href="/votes/"><b>Country records</b><br>How each member voted, who it voted with, and what the Council decided about it.</a>
</div>'''
    ld = {'@context': 'https://schema.org', '@graph': [
        {'@type': 'WebSite', '@id': SITE + '/#website', 'name': NAME, 'url': SITE + '/', 'publisher': {'@id': SITE + '/#org'},
         'potentialAction': {'@type': 'SearchAction', 'target': SITE + '/search/?q={q}', 'query-input': 'required name=q'}},
        {'@type': 'Organization', '@id': SITE + '/#org', 'name': NAME, 'url': SITE + '/', 'logo': {'@type': 'ImageObject', 'url': SITE + '/assets/logo.png', 'width': 512, 'height': 512},
         'founder': {'@type': 'Person', 'name': "Daniel D'Esposito", 'sameAs': 'https://www.linkedin.com/in/ddesposito'}}]}
    write('/', page('/', 'Understanding the UN Security Council through its resolutions', f'80 years of the UN Security Council: patterns in themes, voting and language across {fmt(len(R))} resolutions, every vote and veto, and four ideas for reform.', body, jsonld=ld))

# ------------- ERAS -------------
def eras_pages():
    body = f'<h1>The eight eras of the Security Council</h1><p class="lede">Eighty years of resolutions, split at the political breaks that changed how the Council worked.</p>{fig(timeline(), CAP_VOTES)}{era_table()}'
    write('/eras/', page('/eras/', 'The eight eras of the UN Security Council', 'From the founding years to Ukraine: how output, unity, vetoes and language changed in each era of the UN Security Council.', body, wide=True))
    for i, er in enumerate(ERAS):
        st = s[i]
        yrs = [y for y in st['years'] if y in Y]
        prev = s[i - 1] if i else None
        rose = []
        if prev:
            for k, lab in THEMES.items():
                d = st['themes'][k] - prev['themes'][k]
                if d >= 5:
                    rose.append((d, lab, st['themes'][k], prev['themes'][k]))
            rose.sort(reverse=True)
        rose_html = ''.join(f'<li>{e(lab)}: {b}% to {a}%</li>' for d, lab, a, b in rose[:6]) or '<li>No subject rose by 5 points or more.</li>'
        veto = ', '.join(f'{P5NAME[k]} {st["vetoN"][k]}' for k in P5KEYS if st['vetoN'][k]) or 'none'
        top = ''.join(f'<li>{rlink(r["n"])} {e(r["topic"])} <span class="meta">cited by {len(r["cited_by"])} later resolutions</span></li>' for r in st['top'])
        reg = ''.join(f'<tr><td>{c}</td><td class="num">{st["reg"].get(c,0)}%</td></tr>' for c in REG_CATS)
        lst = ''.join(f'<li>{rlink(r["n"])} {e(r["topic"][:110])}</li>' for r in R if r['era'] == i)
        nav = (f'<p class="meta">{"Previous: " + era_link(i-1) if i else ""}{" &middot; " if 0 < i < 7 else ""}{"Next: " + era_link(i+1) if i < 7 else ""}</p>')
        body = f'''<p class="kicker">Era {i+1} of 8</p><h1>{er["a"]} to {er["b"]}: {e(er["name"])}</h1><p class="lede">Opened by: {e(OPENED[i])}.</p>
<p>{ERA_NOTES[i]}</p>
{qbox([('Which regions and crises did the Council deal with?', 'where-the-council-looked'), ('Which subjects rose in the texts?', 'what-rose-in-the-texts'), ('Who vetoed, and how often?', 'vetoes'), ('Which resolutions of the era are cited most?', 'most-cited-resolutions-of-the-era'), (f'All {st["n"]} resolutions, with their subjects', f'all-{st["n"]}-resolutions')], 'On this page')}
<div class="stats"><div><b>{st["n"]}</b><span>resolutions</span></div><div><b>{st["per_year"]}</b><span>per year</span></div><div><b>{st["unan"]}%</b><span>adopted unanimously</span></div><div><b>{st["vetoed"]}</b><span>vetoed drafts</span></div><div><b>{st["flags"]["ch7"]}%</b><span>under Chapter VII</span></div></div>
{fig(bars_chart([(str(y), Y[y]['n']) for y in yrs], f'Resolutions per year, {er["a"]} to {er["b"]}', 'Resolutions adopted each year', accent_keys=(str(max(yrs, key=lambda y: Y[y]['n'])),)), CAP_VOTES)}
<h2>Where the Council looked</h2><div class="tw" tabindex="0" role="region" aria-label="Table"><table><thead><tr><th>Region of the situation</th><th class="num">Share</th></tr></thead><tbody>{reg}</tbody></table></div>
<h2>What rose in the texts</h2><p>Subjects whose share of resolutions grew by 5 points or more on the previous era.</p><ul>{rose_html}</ul>
<h2>Vetoes</h2><p>{st["vetoed"]} vetoed drafts. No votes by permanent members on them: {veto}. {st["failed"]} further drafts failed for lack of votes.</p>
<h2>Most cited resolutions of the era</h2><ul class="plain">{top}</ul>
<h2>All {st["n"]} resolutions</h2><ul class="cols">{lst}</ul>{nav}'''
        write(f'/eras/{er["slug"]}/', page(f'/eras/{er["slug"]}/', f'{er["a"]} to {er["b"]}: {er["name"]}', f'The UN Security Council in {er["a"]} to {er["b"]}: {st["n"]} resolutions, {st["unan"]}% unanimous, {st["vetoed"]} vetoed drafts, key resolutions and changes in language.',
                                                     body, pagefind=True, filters={'type': 'Analysis'}, crumbs=[('/', 'Home'), ('/eras/', 'Eras'), (None, er['name'])]))

# ------------- THEMES -------------
def theme_pages():
    cards = ''.join(f'<a class="card" href="/themes/{sl}/"><b>{e(t)}</b><span>{e(x)}</span></a>' for sl, t, x in THEME_PAGES)
    cards += '<a class="card" href="/themes/new-agendas/"><b>New agendas and tools</b><span>When each theme now treated as routine first entered the texts.</span></a>'
    write('/themes/', page('/themes/', 'Themes: what 80 years of Security Council resolutions show', 'Six findings from every UN Security Council resolution since 1946: binding power, the language of threat, the veto, unity, wars inside states and Africa.', f'<h1>What the documents show</h1><p class="lede">Six findings, each measured across all {fmt(len(R))} resolutions and every recorded vote.</p><div class="cards">{cards}</div>'))
    SEO_TITLE = {'the-veto': 'UN Security Council veto power: every veto since 1946', 'language-of-threat': 'Threat to the peace, breach, aggression: Security Council language',
                 'unity-and-division': 'How the UN Security Council votes: unanimity and division since 1946', 'where-the-council-looks': 'Which countries the UN Security Council deals with most',
                 'from-advising-to-ordering': 'Chapter VII and binding Security Council resolutions', 'wars-inside-states': 'Civilians, women and children in Security Council resolutions'}
    for sl, t, x in THEME_PAGES:
        body = f'<p class="kicker">Theme</p><h1>{e(t)}</h1><p class="lede">{e(x)}</p>{qbox(THEME_QUESTIONS[sl], "Questions answered on this page")}{theme_body(sl)}'
        SEO_DESC = {'where-the-council-looks': x + ' Which regions and countries the Security Council has dealt with most, era by era, since 1946.'}
        write(f'/themes/{sl}/', page(f'/themes/{sl}/', SEO_TITLE.get(sl, t), SEO_DESC.get(sl, x), body, pagefind=True, filters={'type': 'Analysis'}, crumbs=[('/', 'Home'), ('/themes/', 'Themes'), (None, t)]))
    write('/themes/new-agendas/', page('/themes/new-agendas/', 'New agendas and tools of the Security Council', 'When protection of civilians, women and peace, terrorism, climate change and other agendas first entered UN Security Council resolutions.',
                                        f'<p class="kicker">Theme</p><h1>New agendas and tools</h1>{agendas_body()}', pagefind=True, filters={'type': 'Analysis'}, crumbs=[('/', 'Home'), ('/themes/', 'Themes'), (None, 'New agendas')]))

# ------------- VOTES & COUNTRIES -------------
def ranges(ys):
    out = []
    for y in ys:
        if out and y == out[-1][1] + 1:
            out[-1][1] = y
        else:
            out.append([y, y])
    return ', '.join(f'{a}' if a == b else f'{a} to {b}' for a, b in out)

# ------------- MORE TOOLS: claim checker, compare, abstentions, years in review -------------
MONTHS = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December']
GEO = ['Africa', 'Middle East', 'Europe', 'Asia', 'Americas']
FLAG_LABELS = [('ch7', 'Acting under Chapter VII'), ('threat', 'Threat to the peace'), ('breach', 'Breach of the peace'), ('act_aggression', 'Act of aggression'),
               ('aggression', 'The word "aggression"'), ('decides', 'The word "Decides"'), ('all_necessary', 'All necessary means')]

def mname(key):
    """Display name for a member key of the vote file."""
    return CNAME[key]['name'] if key in CNAME else key.title()

def vote_counts(rs):
    """Abstentions and no votes by member on a set of adopted resolutions."""
    ab, no = collections.Counter(), collections.Counter()
    for r in rs:
        for k, x in r['member_votes'].items():
            if x == 'A': ab[k] += 1
            elif x == 'N': no[k] += 1
    return ab, no

# previous resolution on the same subject, for the compare tool: same title once dates, numbers and the renewal verb are set aside
def _subject_key(topic):
    t = re.sub(r'\b(extension|extending|renewal|renewing|prolongation|further extension)\b', 'renew', topic.lower())
    t = re.sub(r'\b(until|through|to|for a period of|for)\b[^,;]*\d{4}', '', t)
    t = re.sub(r'\d+|\(.*?\)', '', t)
    return re.sub(r'[^a-z]+', ' ', t).strip()[:80]
PREV_SAME = {}
_last = {}
for _r in R:
    _k = _subject_key(_r['topic'])
    if len(_k) > 18 and _r['region'] != 'Institutional':
        if _k in _last: PREV_SAME[_r['n']] = _last[_k]
        _last[_k] = _r['n']

def check_page():
    countries = sorted({c for r in R for c in r['about']})
    cidx = {c: i for i, c in enumerate(countries)}
    regions = sorted({r['region'] for r in R})
    themes = list(THEMES.items())
    rows = []
    for r in R:
        tb = sum(1 << i for i, (k, _) in enumerate(themes) if k in r['themes'])
        fb = sum(1 << i for i, (k, _) in enumerate(FLAG_LABELS) if r['flags'].get(k))
        rows.append([r['n'], r['date'] or f"{r['year']}-01-01", regions.index(r['region']), [cidx[c] for c in r['about']], tb, fb, 1 if r['unanimous'] else (0 if r['unanimous'] is False else -1), r['topic'][:110]])
    json.dump(dict(regions=regions, themes=[l for _, l in themes], flags=[l for _, l in FLAG_LABELS], countries=countries, rows=rows, last=R[-1]['date']),
              open(os.path.join(DIST, 'assets', 'res.json'), 'w'), ensure_ascii=False, separators=(',', ':'))
    opt = lambda xs: ''.join(f'<option>{e(x)}</option>' for x in xs)
    presets = [('Africa\'s share since 2020', '?from=2020-01&to=2026-08&region=Africa&base=nonthematic'),
               ('Chapter VII since 2011', '?from=2011-01&charter=Acting+under+Chapter+VII'),
               ('Not unanimous since 2022', '?from=2022-01&vote=Not+unanimous'),
               ('Women, peace and security in 2025', '?from=2025-01&to=2025-12&theme=' + THEMES['women'].replace(' ', '+').replace(',', '%2C')),
               ('Sudan under sanctions', '?country=Sudan&theme=' + THEMES['sanctions'].replace(' ', '+'))]
    chips = ''.join(f'<a class="chip" href="/check/{h}">{e(t)}</a>' for t, h in presets)
    body = f'''<p class="kicker">Tool</p><h1>Claim checker</h1>
<p class="lede">Test a figure about the Security Council. Pick what to count, the period, and what to divide it by. You get the count, the share and a link you can cite.</p>
{qbox(['Check a share someone quotes, such as "half of all resolutions are about Africa"', 'Change the total it is divided by and see how the share moves', 'Copy a citation, or download the matching resolutions as a table'], 'What you can do')}{RESEARCH_CUE}
<div class="chips">{chips}</div>
<form id="cform" class="cform">
<fieldset><legend>Count resolutions that are</legend>
<label>About the region <select name="region"><option value="">Any region</option>{opt(regions)}</select></label>
<label>About the country <input name="country" list="clist" placeholder="Any country" autocomplete="off"><datalist id="clist">{opt(countries)}</datalist></label>
<label>On the theme <select name="theme"><option value="">Any theme</option>{opt(l for _, l in themes)}</select></label>
<label>With the wording <select name="charter"><option value="">Any wording</option>{opt(l for _, l in FLAG_LABELS)}</select></label>
<label>Adopted <select name="vote"><option value="">By any vote</option><option>Unanimous</option><option>Not unanimous</option></select></label>
</fieldset>
<fieldset><legend>In the period</legend>
<label>From <input name="from" type="month" min="1946-01" max="{R[-1]['date'][:7]}"></label>
<label>To <input name="to" type="month" min="1946-01" max="{R[-1]['date'][:7]}"></label>
</fieldset>
<fieldset><legend>As a share of</legend>
<label class="rad"><input type="radio" name="base" value="all" checked> All resolutions in the period</label>
<label class="rad"><input type="radio" name="base" value="nonthematic"> All but thematic and institutional texts (general subjects, admissions, elections, appointments)</label>
<label class="rad"><input type="radio" name="base" value="situations"> Only resolutions filed under one of the five regions</label>
</fieldset>
<p><button>Count</button> <button type="reset" class="btn light">Clear</button></p>
</form>
<div id="cout" aria-live="polite"></div>
<p class="note">How it counts: regions and subject countries come from each resolution's title and UN subject headings. Themes and wording are matched in the full text. Resolutions adopted to {nice_date(R[-1]['date'])}. <a href="/about/">Method and sources</a>.</p>
<script src="/assets/check.js?v={ASSET_V}" type="module"></script>'''
    write('/check/', page('/check/', 'Claim checker: test a figure about the Security Council', 'Count UN Security Council resolutions by region, country, theme, wording, vote and period, choose the total to divide by, and get a figure you can cite.', body, wide=True))

def compare_page():
    ex = [(a, b) for b, a in sorted(PREV_SAME.items(), reverse=True)][:400]
    pick = []
    for want in ('abyei', 'cyprus', 'democratic republic of the congo', 'afghanistan', 'south sudan', 'libya'):
        hit = next(((a, b) for a, b in ex if want in BYN[b]['topic'].lower() and 'mandate' in BYN[b]['topic'].lower()), None)
        if hit: pick.append(hit)
    chips = ''.join(f'<a class="chip" href="/compare/?a={a}&amp;b={b}">{a} and {b}: {e(BYN[b]["topic"][:46])}</a>' for a, b in pick)
    json.dump({str(k): v for k, v in PREV_SAME.items()}, open(os.path.join(DIST, 'assets', 'prev.json'), 'w'), separators=(',', ':'))
    body = f'''<p class="kicker">Tool</p><h1>Compare two resolutions</h1>
<p class="lede">Put two resolutions side by side and see what was kept, changed, added or dropped. Made for mandate renewals, where the wording moves a little each year.</p>
{qbox(['See which paragraphs a renewal kept, rewrote or left out', 'Spot language that was added or dropped, word by word', 'Share the comparison with one link'], 'What you can do')}{RESEARCH_CUE}
<form id="xform" class="search-hero"><label for="xa" class="sr">Earlier resolution number</label><input id="xa" class="q" inputmode="numeric" placeholder="Earlier resolution, e.g. {pick[0][0] if pick else 2760}"><label for="xb" class="sr">Later resolution number</label><input id="xb" class="q" inputmode="numeric" placeholder="Later resolution, e.g. {pick[0][1] if pick else 2802}"><button>Compare</button></form>
<p class="meta" id="xhint"></p>
<div class="chips">{chips}</div>
<div id="xout" aria-live="polite"></div>
<p class="note">How it works: each text is split into its preambular and operative paragraphs. Paragraphs that match are paired, and the words that differ are marked. Dates and document numbers in a renewal change every time, so expect those. The texts are the UN's own, as published.</p>
<script src="/assets/compare.js?v={ASSET_V}" type="module"></script>'''
    write('/compare/', page('/compare/', 'Compare two Security Council resolutions side by side', 'Compare the text of any two UN Security Council resolutions: what a mandate renewal kept, changed, added or dropped, paragraph by paragraph.', body, wide=True))

def abstentions_page():
    rows = ''
    for y in reversed(FULL_YEARS):
        rs = [r for r in R if r['year'] == y]
        mv = [r for r in rs if r['member_votes']]
        nu = [r for r in rs if r['unanimous'] is False]
        ab, no = vote_counts(mv)
        p5 = ''.join(f'<td class="num">{ab.get(k, 0) or ""}</td>' for k in P5KEYS)
        rows += f'<tr><td><a href="/years/{y}/">{y}</a></td><td class="num">{len(rs)}</td><td class="num">{len(nu)}</td><td class="num">{sum(ab.values())}</td><td class="num">{sum(no.values()) or ""}</td>{p5}</tr>'
    era_tops = ''
    for i, er in enumerate(ERAS):
        ab, _ = vote_counts([r for r in R if r['era'] == i and r['member_votes']])
        top = ', '.join(f'<a href="/votes/{CNAME[k]["slug"]}/">{e(mname(k))}</a> {n}' for k, n in ab.most_common(6) if k in CNAME)
        era_tops += f'<tr><td>{era_link(i)}<br><span class="meta">{er["a"]} to {er["b"]}</span></td><td class="num">{sum(ab.values())}</td><td>{top}</td></tr>'
    since = [r for r in R if r['year'] >= 2022 and r['member_votes']]
    ab22, _ = vote_counts(since)
    elected = [(k, n) for k, n in ab22.most_common() if k not in P5KEYS][:5]
    body = f'''<p class="kicker">Tool</p><h1>Abstentions and split votes</h1>
<p class="lede">Who withheld support, and when. Every abstention and no vote on an adopted resolution since {FULL_YEARS[0]}, by year and by member.</p>
{qbox([('Abstentions year by year, with each permanent member', 'year-by-year'), ('Who abstained most in each era', 'by-era'), ('Download either table', 'year-by-year')], 'What you can do')}{RESEARCH_CUE}
<p>Abstentions by the permanent members since 2022: {", ".join(f"{e(P5NAME[k])} {ab22.get(k, 0)}" for k in P5KEYS)}. Among elected members, the most abstentions came from {", ".join(f"{e(mname(k))} ({n})" for k, n in elected)}.</p>
<h2 id="year-by-year">Year by year</h2>
<p class="meta">Abstentions and no votes on adopted resolutions. The five right-hand columns are abstentions by each permanent member. Open a year for the full list of who abstained on what.</p>
<div class="tw" tabindex="0" role="region" aria-label="Table"><table><thead><tr><th>Year</th><th class="num">Adopted</th><th class="num">Not unanimous</th><th class="num">Abstentions</th><th class="num">No votes</th>{"".join(f'<th class="num">{e(P5NAME[k])}</th>' for k in P5KEYS)}</tr></thead><tbody>{rows}</tbody></table></div>
<h2 id="by-era">Who abstained most, by era</h2>
<div class="tw" tabindex="0" role="region" aria-label="Table"><table><thead><tr><th>Era</th><th class="num">Abstentions</th><th>Most abstentions</th></tr></thead><tbody>{era_tops}</tbody></table></div>
<p class="note">Counted from the member-by-member vote file (Sciences Po), {FULL_YEARS[0]} to {LAST_FULL}. A few adopted resolutions have no row in that file, so a year's abstentions can be one or two short of the official total. Before 1966 the Council had eleven members. <a href="/votes/">Every member's record</a>.</p>'''
    write('/votes/abstentions/', page('/votes/abstentions/', 'Abstentions and split votes on the Security Council since 1946', f'Every abstention and no vote on adopted UN Security Council resolutions since {FULL_YEARS[0]}: year by year, by permanent member and by era.', body, wide=True, pagefind=True, filters={'type': 'Analysis'}, crumbs=[('/', 'Home'), ('/votes/', 'Votes'), (None, 'Abstentions')]))

def year_pages():
    first_seen = {}
    for r in R:
        for c in r['about']:
            first_seen.setdefault(c, r['year'])
    idx = ''
    for y in years:
        rs = [r for r in R if r['year'] == y]
        partial = y > LAST_FULL
        n = len(rs)
        known = [r for r in rs if r['unanimous'] is not None]
        un = sum(1 for r in known if r['unanimous'])
        nu = [r for r in rs if r['unanimous'] is False]
        ds = sorted((d for d in DRAFTS if d['year'] == y), key=lambda d: d['date'])
        vet = [d for d in ds if d['outcome'] == 'vetoed']; failed = [d for d in ds if d['outcome'] != 'vetoed']
        ab, no = vote_counts([r for r in rs if r['member_votes']])
        reg = collections.Counter(r['region'] for r in rs)
        subj = collections.Counter(c for r in rs for c in r['about'])
        th = collections.Counter(t for r in rs for t in r['themes'])
        ch7 = sum(1 for r in rs if r['flags']['ch7'])
        words = sorted(r['words'] for r in rs)
        longest = max(rs, key=lambda r: r['words'])
        cited = [r for r in sorted(rs, key=lambda r: -len(r['cited_by'])) if r['cited_by']][:5]
        new = sorted(c for c, fy in first_seen.items() if fy == y)
        prev = Y.get(y - 1)
        # sentences
        lede = f'The Security Council adopted {n} resolution{"s" if n != 1 else ""} in {y}' + (f' up to {nice_date(rs[-1]["date"])}' if partial else '')
        if prev and not partial:
            d = n - prev['n']
            lede += f', {abs(d)} {"more" if d > 0 else "fewer"} than in {y - 1}' if d else f', the same as in {y - 1}'
        lede += '.'
        if known:
            lede += f' {un} of {len(known)} were unanimous ({pct(un, len(known))}%).'
        lede += f' {len(vet)} draft{"s were" if len(vet) != 1 else " was"} vetoed.' if vet else ' No draft was vetoed.'
        stats = f'''<div class="stats"><div><b>{n}</b><span>resolutions adopted</span></div><div><b>{pct(un, len(known)) if known else "n/a"}{"%" if known else ""}</b><span>adopted unanimously</span></div><div class="red"><b>{len(vet)}</b><span>vetoed drafts</span></div><div><b>{pct(ch7, n)}%</b><span>acting under Chapter VII</span></div></div>'''
        def rline(r, extra=''):
            return f'<li>{rlink(r["n"])} {e(r["topic"][:110])}{extra}</li>'
        def split_note(r):
            mv = r['member_votes']
            if not mv:
                return f' <span class="badge grey">{e(r["yes"])} yes, {e(r["no"])} no, {e(r["abst"])} abstained</span>'
            parts = []
            a = [mname(k) for k, x in mv.items() if x == 'A']; nn = [mname(k) for k, x in mv.items() if x == 'N']
            if nn: parts.append('no: ' + ', '.join(nn))
            if a: parts.append('abstained: ' + ', '.join(a))
            return f' <span class="meta">({e("; ".join(parts))})</span>' if parts else ''
        sec = ''
        if nu:
            sec += f'<h2 id="split-votes">Split votes</h2><p>{len(nu)} of the {n} resolutions were adopted without the support of every member.</p><ul class="plain">{"".join(rline(r, split_note(r)) for r in nu)}</ul>'
        if ab or no:
            al = ', '.join(f'<a href="/votes/{CNAME[k]["slug"]}/">{e(mname(k))}</a> {c}' for k, c in ab.most_common() if k in CNAME)
            nl = ', '.join(f'<a href="/votes/{CNAME[k]["slug"]}/">{e(mname(k))}</a> {c}' for k, c in no.most_common() if k in CNAME)
            sec += f'<h2 id="who-abstained">Who abstained</h2><p>{sum(ab.values())} abstention{"s" if sum(ab.values()) != 1 else ""} on adopted resolutions: {al}.' + (f' No votes: {nl}.' if nl else '') + ' <a href="/votes/abstentions/">Every year compared</a>.</p>' if ab else f'<h2 id="who-abstained">No votes</h2><p>{nl}.</p>'
        if ds:
            dl = ''.join(f'<li>{nice_date(d["date"])}: {e(d["title"][:110])} <span class="meta">({e(" ".join(d["symbol"].split()))}, {e(d["yes"])}-{e(d["no"])}-{e(d["abst"])})</span> <span class="badge {"orange" if d["outcome"] == "vetoed" else "grey"}">{"Vetoed by " + e(", ".join(x.replace(" (USSR until 1991)", "") for x in d["vetoed_by"])) if d["outcome"] == "vetoed" else "Not enough votes"}</span></li>' for d in ds)
            sec += f'<h2 id="drafts-not-adopted">Drafts that were not adopted</h2><p>{len(vet)} vetoed and {len(failed)} short of the votes needed. Each vote is counted, so a draft voted on in parts, or an amendment, appears more than once.</p><ul class="plain">{dl}</ul>'
        regl = ', '.join(f'{e(k)} {c} ({pct(c, n)}%)' for k, c in reg.most_common())
        subl = ', '.join(f'<a href="{e("/search/?" + urlencode({"country": k}))}">{e(k)}</a> {c}' for k, c in subj.most_common(10))
        sec += f'<h2 id="where-the-council-looked">Where the Council looked</h2><p>By region: {regl}.</p>' + (f'<p>Countries most often the subject: {subl}.</p>' if subj else '')
        if new:
            sec += f'<p>First resolutions about: {e(", ".join(new))}.</p>'
        if th:
            thl = ', '.join(f'{e(THEMES[k])} {pct(c, n)}%' for k, c in th.most_common(8))
            sec += f'<h2 id="themes-and-wording">Themes and wording</h2><p>Share of the year\'s resolutions that mention each theme: {thl}.</p>'
        else:
            sec += '<h2 id="themes-and-wording">Wording</h2>'
        fl = ', '.join(f'{e(l[0].lower() + l[1:])} {pct(sum(1 for r in rs if r["flags"].get(k)), n)}%' for k, l in FLAG_LABELS if sum(1 for r in rs if r['flags'].get(k)))
        sec += (f'<p>Charter wording: {fl}.</p>' if fl else '') + f'<p>The median resolution ran to {fmt(words[len(words) // 2])} words. The longest was {rlink(longest["n"])}, at {fmt(longest["words"])} words: {e(longest["topic"][:100])}.</p>'
        if cited:
            sec += f'<h2 id="most-cited-since">Most cited since</h2><ul class="plain">{"".join(rline(r, f" <span class=meta>cited by {len(r["cited_by"])} later resolutions</span>") for r in cited)}</ul>'
        nav = ' &middot; '.join(x for x in [f'<a href="/years/{y - 1}/">{y - 1}</a>' if y - 1 in Y else '', f'<a href="/years/{y + 1}/">{y + 1}</a>' if y + 1 in Y else '', f'<a href="/resolutions/year/{y}/">All {n} resolutions of {y}</a>', f'<a href="/eras/{ERAS[rs[0]["era"]]["slug"]}/">{e(ERAS[rs[0]["era"]]["name"])}</a>', '<a href="/years/">All years</a>'] if x)
        body = f'''<p class="kicker">Year in review</p><h1>The Security Council in {y}</h1>
<p class="lede">{lede}</p>{'<p class="note">The year is not over: figures run to the latest resolution on file, and member-by-member votes arrive later.</p>' if partial else ''}
{stats}<p class="meta">{nav}</p>{sec}
<p class="note">Counted from the documents when the site is built. Votes: Sciences Po UNSC votes database. Texts: CR-UNSC corpus and UN machine-readable resolutions. <a href="/about/">Method and sources</a>.</p>'''
        write(f'/years/{y}/', page(f'/years/{y}/', f'The UN Security Council in {y}: the year in numbers', f'The Security Council in {y}: {n} resolutions, {pct(un, len(known)) if known else 0}% unanimous, {len(vet)} vetoed drafts, who abstained, where it looked and what it said.',
                                   body, pagefind=True, filters={'type': 'Analysis'}, crumbs=[('/', 'Home'), ('/years/', 'Years'), (None, str(y))]))
        idx += f'<tr><td><a href="/years/{y}/">{y}</a></td><td class="num">{n}</td><td class="num">{str(pct(un, len(known))) + "%" if known else ""}</td><td class="num">{len(nu)}</td><td class="num">{len(vet) or ""}</td><td class="num">{pct(ch7, n)}%</td><td>{e(reg.most_common(1)[0][0])}</td></tr>'
    idx_rows = ''.join(reversed(re.findall(r'<tr>.*?</tr>', idx)))
    body = f'''<p class="kicker">Tool</p><h1>The Security Council year by year</h1>
<p class="lede">One page for each year since {years[0]}: output, unanimity, split votes, vetoes, who abstained, where the Council looked and the words it used.</p>
{qbox([(f'The year in numbers for {LAST_FULL}', f'/years/{LAST_FULL}/'), ('Compare any two years in one table', '#all-years'), ('Download the table', '#all-years')], 'What you can do')}{RESEARCH_CUE}
<h2 id="all-years">All years</h2>
<div class="tw" tabindex="0" role="region" aria-label="Table"><table><thead><tr><th>Year</th><th class="num">Resolutions</th><th class="num">Unanimous</th><th class="num">Split votes</th><th class="num">Vetoed drafts</th><th class="num">Chapter VII</th><th>Top region</th></tr></thead><tbody>{idx_rows}</tbody></table></div>'''
    write('/years/', page('/years/', 'The UN Security Council year by year, 1946 to today', f'A page of figures for every year of the UN Security Council since {years[0]}: resolutions, unanimity, split votes, vetoes and Chapter VII.', body, wide=True, crumbs=[('/', 'Home'), (None, 'Years')]))

MEMBER_ABOUT = {'Egypt / United Arab Republic': 'Egypt', 'Turkey': 'Türkiye', 'United Republic of Tanzania': 'Tanzania', 'Syrian Arab Republic': 'Syria', 'Guinea-bissau': 'Guinea-Bissau',
                'Czech Republic': 'Czechia', 'Cape Verde': 'Cabo Verde', 'Zaire': 'Democratic Republic of the Congo', 'Sri Lanka/ceylan': 'Sri Lanka', 'Iran (islamic Republic Of)': 'Iran'}

def record_brief(c):
    """Country record: how the member voted, and what the Council decided about it."""
    key = c['key']
    mine = [r for r in R if key in r['member_votes']]
    if not mine:
        return ''
    cnt = collections.Counter(r['member_votes'][key] for r in mine)
    era_ab = [(ERA_LABELS[i], sum(1 for r in mine if r['era'] == i and r['member_votes'][key] == 'A')) for i in range(len(ERAS))]
    era_ab = ', '.join(f'{l}: {n}' for l, n in era_ab if n)
    cv = [v for v in allvotes if contested(v) and v['votes'].get(key) in ('Y', 'N', 'A')]
    pairs = []
    for k in P5KEYS:
        if k == key: continue
        both = [v for v in cv if v['votes'].get(k) in ('Y', 'N', 'A')]
        if len(both) >= 10:
            pairs.append((pct(sum(1 for v in both if v['votes'][k] == v['votes'][key]), len(both)), P5NAME[k], len(both)))
    pairs.sort(reverse=True)
    out = f'<h2 id="record-in-brief">The record in brief</h2><ul>'
    out += f'<li><b>Votes on adopted resolutions:</b> {fmt(len(mine))} recorded. {fmt(cnt.get("Y", 0))} yes ({pct(cnt.get("Y", 0), len(mine))}%), {cnt.get("A", 0)} abstentions, {cnt.get("N", 0)} no{", " + str(cnt.get("NV", 0)) + " not voting" if cnt.get("NV") else ""}.</li>'
    if era_ab:
        out += f'<li><b>Abstentions by era:</b> {era_ab}.</li>'
    if c['p5']:
        vd = sorted((d for d in DRAFTS if d['outcome'] == 'vetoed' and d['votes'].get(key) == 'N'), key=lambda d: d['date'])
        if vd:
            out += f'<li><b>Vetoes:</b> {len(vd)}, the first on {nice_date(vd[0]["date"])} and the latest on {nice_date(vd[-1]["date"])} ({e(vd[-1]["title"][:80])}).</li>'
    if pairs:
        out += f'<li><b>Voting alike on contested votes:</b> {", ".join(f"{e(nm)} {p}%" for p, nm, _ in pairs)}. <span class="meta">Share of contested votes, cast while both sat on the Council, where the two voted the same way.</span></li>'
    nm = MEMBER_ABOUT.get(c['name'], c['name'])
    ab = [r for r in R if nm in r['about']]
    if ab:
        th = collections.Counter(t for r in ab for t in r['themes']).most_common(4)
        be = ', '.join(f'{ERA_LABELS[i]}: {n}' for i, n in sorted(collections.Counter(r['era'] for r in ab).items()))
        out += f'<li><b>As a subject:</b> {len(ab)} resolution{"s" if len(ab) != 1 else ""} about {e(nm)}, from {ab[0]["year"]} to {ab[-1]["year"]}. Acting under Chapter VII: {sum(1 for r in ab if r["flags"]["ch7"])}. Mentioning sanctions: {sum(1 for r in ab if "sanctions" in r["themes"])}. By era: {be}.' + (f' Most frequent themes: {", ".join(e(THEMES[t]) for t, _ in th)}.' if th else '') + '</li>'
    else:
        out += f'<li><b>As a subject:</b> no resolution names {e(nm)} in its title.</li>'
    out += '</ul><p class="meta">Related: <a href="/votes/abstentions/">abstentions year by year</a> &middot; <a href="/check/">claim checker</a> &middot; <a href="/data/votes.csv" download>all votes (CSV)</a></p>'
    return out


def about_html(c):
    nm = MEMBER_ABOUT.get(c['name'], c['name'])
    rs = [r for r in R if nm in r['about']]
    if not rs:
        return ''
    lst = ''.join(f'<li>{rlink(r["n"])} {e(r["topic"][:110])}</li>' for r in rs)
    return f'<h2>Resolutions about {e(nm)}</h2><p>{len(rs)} resolution{"s name" if len(rs) != 1 else " names"} {e(nm)} in the title or the UN subject headings.</p><details><summary>Show all {len(rs)}</summary><ul class="cols">{lst}</ul></details>'

def votes_pages():
    rows = ''
    for c in sorted(COUNTRIES, key=lambda c: c['name']):
        k = c['counts']
        abst = k.get('adopted|A', 0); no = k.get('adopted|N', 0) + k.get('lack of maj.|N', 0); veto = k.get('vetoed|N', 0) if c['p5'] else 0
        rows += f'<tr><td><a href="/votes/{c["slug"]}/">{e(c["name"])}</a>{" (permanent)" if c["p5"] else ""}</td><td class="num">{len(c["years"])}</td><td class="num">{abst}</td><td class="num">{no}</td><td class="num">{veto if c["p5"] else ""}</td></tr>'
    curnames = [CNAME_ANY(c) for c in D['current_members']]
    p5 = [x for x in curnames if x[1]]; e10 = [x for x in curnames if not x[1]]
    li = lambda xs: ', '.join(f'<a href="/votes/{s}/">{e(nm)}</a>' if s else e(nm) for nm, _, s in xs)
    body = f'''<h1>UN Security Council members and votes</h1><p class="lede">How each of the {len(COUNTRIES)} countries that have sat on the Council voted, from {FULL_YEARS[0]} to {LAST_FULL}.</p>{qbox(TOOL_CAN['/votes/'], 'What you can do')}{RESEARCH_CUE}
<h2>Members in 2026</h2><p>The Council has fifteen members. <b>Permanent members</b> (with veto power): {li(p5)}. <b>Elected members</b>, chosen by the General Assembly for two-year terms: {li(e10)}. <span class="meta">Members voting on {D["current_as_of"]}.</span></p>
{fig(agree_chart(), CAP_VOTES)}<p><a href="/themes/the-veto/">Every veto</a> &middot; <a href="/votes/drafts/">All failed and vetoed drafts</a> &middot; <a href="/votes/abstentions/">Abstentions and split votes</a> &middot; <a href="/themes/unity-and-division/">Unity and division</a></p>
<h2>All members</h2><p class="meta">Years with at least one recorded vote. Abstentions on adopted resolutions; no votes on adopted and failed drafts; vetoes are no votes by a permanent member on a vetoed draft.</p>
<div class="tw" tabindex="0" role="region" aria-label="Table"><table><thead><tr><th>Country</th><th class="num">Years</th><th class="num">Abstentions</th><th class="num">No votes</th><th class="num">Vetoes</th></tr></thead><tbody>{rows}</tbody></table></div>'''
    write('/votes/', page('/votes/', 'UN Security Council members and how they voted since 1946', f'Voting records of all {len(COUNTRIES)} countries that have sat on the UN Security Council: abstentions, no votes and vetoes since 1946.', body, wide=True))
    # drafts
    dr = ''.join(f'<tr><td class="num">{d["date"]}</td><td>{e(d["symbol"])}</td><td>{e(d["title"][:150])}</td><td>{"Vetoed by " + e(", ".join(d["vetoed_by"])) if d["outcome"] == "vetoed" else "Not enough votes"}</td><td class="num">{d["yes"]}-{d["no"]}-{d["abst"]}</td></tr>' for d in sorted(DRAFTS, key=lambda d: d['date'], reverse=True))
    write('/votes/drafts/', page('/votes/drafts/', 'Every failed and vetoed Security Council draft since 1946', f'All {len(DRAFTS)} UN Security Council drafts that were vetoed ({TOTAL_VETOED}) or failed for lack of votes ({TOTAL_FAILED}) since 1946.',
                                 f'<h1>Failed and vetoed drafts</h1><p class="lede">{len(DRAFTS)} drafts put to the vote and not adopted since 1946: {TOTAL_VETOED} vetoed, {TOTAL_FAILED} without enough votes.</p>{RESEARCH_CUE}<div class="tw" tabindex="0" role="region" aria-label="Table"><table><thead><tr><th>Date</th><th>Document</th><th>Subject</th><th>Outcome</th><th class="num">Vote</th></tr></thead><tbody>{dr}</tbody></table></div>', wide=True, crumbs=[('/', 'Home'), ('/votes/', 'Votes'), (None, 'Drafts')]))
    for c in COUNTRIES:
        key = c['key']
        notyes = [(r, r['member_votes'][key]) for r in R if r['member_votes'].get(key) in ('A', 'N', 'NV')]
        dvotes = [(d, d['votes'][key]) for d in DRAFTS if key in d['votes']]
        k = c['counts']
        yes = k.get('adopted|Y', 0)
        li = ''.join(f'<li>{rlink(r["n"])} {e(r["topic"][:100])} <span class="badge grey">{ {"A": "abstained", "N": "voted no", "NV": "did not vote"}[v] }</span></li>' for r, v in notyes)
        dl = ''.join(f'<li>{d["date"]} {e(d["symbol"])} {e(d["title"][:90])} <span class="badge {"orange" if d["outcome"] == "vetoed" and v == "N" and c["p5"] else "grey"}">{ {"Y": "yes", "N": "no", "A": "abstained", "NV": "did not vote", "?": "unknown"}.get(v, v) }</span></li>' for d, v in sorted(dvotes, key=lambda t: t[0]['date'], reverse=True))
        body = f'''<h1>{e(c["name"])} on the Security Council</h1><p class="lede">{"Permanent member. " if c["p5"] else ""}Years with recorded votes: {ranges(c["years"])}.</p>
<div class="stats"><div><b>{len(c["years"])}</b><span>years with votes</span></div><div><b>{yes}</b><span>yes votes on adopted resolutions</span></div><div><b>{k.get("adopted|A",0)}</b><span>abstentions on adopted resolutions</span></div><div><b>{sum(1 for d,v in dvotes if v=="N")}</b><span>no votes on failed or vetoed drafts</span></div></div>
{record_brief(c)}{about_html(c)}<h2>Adopted resolutions where {e(c["name"])} did not vote yes</h2>{"<ul class=plain>" + li + "</ul>" if li else "<p>None: every recorded vote on an adopted resolution was yes.</p>"}
<h2>Votes on failed and vetoed drafts</h2>{"<ul class=plain>" + dl + "</ul>" if dl else "<p>None recorded.</p>"}'''
        write(f'/votes/{c["slug"]}/', page(f'/votes/{c["slug"]}/', f'{c["name"]}: UN Security Council voting record', f'How {c["name"]} voted on the UN Security Council: years served, abstentions, no votes{" and vetoes" if c["p5"] else ""}, resolution by resolution.',
                                           body, pagefind=True, filters={'type': 'Country'}, crumbs=[('/', 'Home'), ('/votes/', 'Votes'), (None, c['name'])]))

# ------------- RESOLUTIONS -------------
CR_DIR = CR_TEXT_DIR()
CR_FILES = {int(re.search(r'S_RES_(\d+)_', os.path.basename(f)).group(1)): f for f in glob.glob(CR_DIR + '/*.txt')}
def paragraphs(n, flat):
    f = CR_FILES.get(n)
    if f:
        raw = open(f, errors='ignore').read()
        raw = re.sub(r'(\w)-\n(\w)', r'\1\2', raw)
        paras = [re.sub(r'\s+', ' ', p).strip() for p in re.split(r'\n\s*\n', raw)]
    else:
        paras = [flat]
    out = []
    for p in paras:
        out += [x.strip() for x in re.split(r'(?<=[;:.,])\s+(?=\d{1,2}\.\s+[A-Z])', p) if x.strip()]
    return out

GA_NOTE = {181: '<p class="note">Looking for General Assembly resolution 181 (1947) on the partition of Palestine? This is Security Council resolution 181 (1963). General Assembly resolutions are on the <a href="https://digitallibrary.un.org">UN Digital Library</a>.</p>',
           194: '<p class="note">Looking for General Assembly resolution 194 (1948) on Palestine refugees and the right of return? This is Security Council resolution 194 (1964). General Assembly resolutions are on the <a href="https://digitallibrary.un.org">UN Digital Library</a>.</p>'}
def CNAME_ANY(raw):
    key = {'RUSSIAN FEDERATION': 'RUSSIAN FEDERATION/USSR'}.get(raw, raw)
    for c in COUNTRIES:
        if c['key'] == key:
            return (c['name'], c['p5'], c['slug'])
    nm = ' '.join(w.capitalize() if w not in ('OF', 'THE', 'AND') else w.lower() for w in raw.split())
    return (nm, raw in ('CHINA', 'FRANCE', 'RUSSIAN FEDERATION', 'UNITED KINGDOM', 'UNITED STATES'), None)
VOTE_WORD = {'Y': 'Yes', 'N': 'No', 'A': 'Abstained', 'NV': 'Did not vote', '?': 'Unknown'}
CNAME = {c['key']: c for c in COUNTRIES}
def resolution_pages():
    for r in R:
        n = r['n']
        badges = ''
        if r['flags']['ch7']: badges += '<span class="badge">Chapter VII</span>'
        if r['flags']['threat']: badges += '<span class="badge">Threat to the peace</span>'
        if r['flags']['breach']: badges += '<span class="badge orange">Breach of the peace</span>'
        if r['flags']['act_aggression']: badges += '<span class="badge orange">Act of aggression</span>'
        badges += '<span class="badge grey">Unanimous</span>' if r['unanimous'] else ('<span class="badge grey">Not unanimous</span>' if r['unanimous'] is False else '')
        chips = ''.join(f'<a class="chip" href="/search/?theme={e(THEMES[t])}">{e(THEMES[t])}</a>' for t in r['themes'])
        mv = ''
        if r['member_votes']:
            cells = sorted(r['member_votes'].items(), key=lambda kv: (kv[1] == 'Y', CNAME.get(kv[0], {'name': kv[0]})['name']))
            mv = '<details><summary>How each member voted</summary><ul class="cols">' + ''.join(f'<li>{"<b>" if v != "Y" else ""}<a href="/votes/{CNAME[k]["slug"]}/">{e(CNAME[k]["name"])}</a>: {VOTE_WORD.get(v, v)}{"</b>" if v != "Y" else ""}</li>' for k, v in cells if k in CNAME) + '</ul></details>'
        cites = ', '.join(rlink(x) for x in r['cites'] if x in BYN)
        cited = ', '.join(rlink(x) for x in r['cited_by'][:60] if x in BYN)
        more = f' and {len(r["cited_by"]) - 60} more' if len(r['cited_by']) > 60 else ''
        text = ''.join(f'<p id="p{i}">{e(p)}</p>' for i, p in enumerate(paragraphs(n, r['text']), 1))
        ga = GA_NOTE.get(n, '')
        prev_n, next_n = (n - 1 if n > 1 else None), (n + 1 if n < len(R) else None)
        vote = f'<div class="vote"><span>Yes <b>{e(r["yes"])}</b></span><span>No <b>{e(r["no"])}</b></span><span>Abstained <b>{e(r["abst"])}</b></span>' + (f'<span>Did not vote <b>{e(r["nonvote"])}</b></span>' if r['nonvote'] not in ('', '0', '00', '000') else '') + '</div>'
        place = f' &middot; {e(", ".join(r["about"]))}' if r['about'] else ''
        body = f'''<p class="kicker" data-pagefind-ignore>{e(r["sym"])} &middot; {e(r["date"])}</p>
<h1 data-pagefind-meta="title">UN Security Council Resolution {n} ({r["year"]})</h1><p class="lede" data-pagefind-meta="topic">{e(r["topic"])}</p>
<div data-pagefind-ignore>{ga}<p class="meta">{era_link(r["era"])} &middot; {e(r["region"])}{place}</p>
<div>{badges}</div>{vote}{mv}
<div class="chips">{chips}</div>
<p class="meta"><a href="{e(r["url_en"])}">Official document (PDF)</a>{" &middot; Draft " + e(r["draft"]) if r["draft"] else ""}{" &middot; Meeting record " + e(r["meeting"]) if r["meeting"] else ""}</p>
{"<h2>Cites</h2><p>" + cites + "</p>" if cites else ""}{"<h2>Cited by later resolutions</h2><p>" + cited + more + "</p>" if cited else ""}</div>
<div class="text">{text}</div>
<p class="meta" data-pagefind-ignore>{"<a href=/resolutions/%d/>Previous: %d</a>" % (prev_n, prev_n) if prev_n else ""}{" &middot; " if prev_n and next_n else ""}{"<a href=/resolutions/%d/>Next: %d</a>" % (next_n, next_n) if next_n else ""} &middot; <a href="/resolutions/year/{r["year"]}/">All resolutions of {r["year"]}</a> &middot; <a href="/years/{r["year"]}/">{r["year"]} in review</a>{f' &middot; <a href="/compare/?a={PREV_SAME[n]}&amp;b={n}">Compare with {PREV_SAME[n]}, the previous one on this subject</a>' if n in PREV_SAME else ''}</p>'''
        filters = {'type': 'Resolution', 'era': ERA_LABELS[r['era']] + ' ' + ERAS[r['era']]['short'], 'year': str(r['year']), 'region': r['region'],
                   'vote': 'Unanimous' if r['unanimous'] else ('Not unanimous' if r['unanimous'] is False else 'Unknown'),
                   'theme': [THEMES[t] for t in r['themes']]}
        fnd = []
        if r['flags']['ch7']: fnd.append('Chapter VII')
        if r['flags']['threat']: fnd.append('Threat to the peace')
        if r['flags']['breach']: fnd.append('Breach of the peace')
        if r['flags']['act_aggression']: fnd.append('Act of aggression')
        if fnd: filters['charter'] = fnd
        if r['about']: filters['country'] = r['about']
        title = f'UN Security Council Resolution {n} ({r["year"]}): full text and vote'
        desc = f'{r["topic"].rstrip(".")}. UN Security Council resolution {n}, adopted {nice_date(r["date"])}: full text, how each member voted and what it cites.'
        ld = {'@context': 'https://schema.org', '@type': 'Legislation', 'name': f'Security Council resolution {n} ({r["year"]})', 'legislationIdentifier': r['sym'], 'datePublished': r['date'],
              'about': r['topic'], 'legislationPassedBy': {'@type': 'Organization', 'name': 'United Nations Security Council'}, 'url': SITE + f'/resolutions/{n}/', 'sameAs': r['url_en']}
        write(f'/resolutions/{n}/', page(f'/resolutions/{n}/', title[:110], desc[:300], body, jsonld=ld, pagefind=True, filters=filters, crumbs=[('/', 'Home'), ('/resolutions/', 'Resolutions'), (f'/resolutions/year/{r["year"]}/', str(r['year'])), (None, str(n))]))
    # year pages and index
    yl = ''
    for y in years:
        rs = [r for r in R if r['year'] == y]
        lst = ''.join(f'<li>{rlink(r["n"])} {e(r["topic"])}</li>' for r in rs)
        write(f'/resolutions/year/{y}/', page(f'/resolutions/year/{y}/', f'UN Security Council resolutions of {y}', f'All {len(rs)} UN Security Council resolutions adopted in {y}, in order of adoption, each with its subject, full text and how the members voted.',
                                         f'<h1>Resolutions of {y}</h1><p class="lede">{len(rs)} resolutions{f", {Y[y][chr(117)]}% unanimous" if Y[y]["u"] is not None else ""}. {era_link(rs[0]["era"])}.</p><ul class="plain">{lst}</ul>', crumbs=[('/', 'Home'), ('/resolutions/', 'Resolutions'), (None, str(y))]))
        yl += f'<a href="/resolutions/year/{y}/">{y}</a> <span class="meta">{len(rs)}</span> '
    write('/resolutions/', page('/resolutions/', 'All UN Security Council resolutions since 1946', f'Browse all {fmt(len(R))} UN Security Council resolutions from 1946 to 2026 by year, each with its full text, how the members voted and the resolutions it cites.',
                                f'<h1>All resolutions</h1><p class="lede">{fmt(len(R))} resolutions, from resolution 1 on 25 January 1946 to resolution {len(R)} in {years[-1]}. Pick a year, or <a href="/search/">search the full text</a>.</p>{qbox(TOOL_CAN['/resolutions/'], 'What you can do')}{RESEARCH_CUE}<div class="yearnav">{yl}</div>'))

# ------------- REFORM IDEAS (draft) -------------
CONFLICT_CASES = [  # vetoed drafts on a situation the vetoing member was directly involved in (hand-checked)
    ('1956-10-30', 'United Kingdom', 'Suez: the British and French attack on Egypt'),
    ('1956-11-04', 'Russia', 'Hungary: the Soviet intervention'),
    ('1968-08-22', 'Russia', 'Czechoslovakia: the Warsaw Pact invasion'),
    ('1976-02-06', 'France', 'Comoros: French presence in Mayotte'),
    ('1982-04-02', 'United States', 'Nicaragua: US support for the Contras'),
    ('1982-06-04', 'United Kingdom', 'Falklands (Malvinas) war'),
    ('1983-10-27', 'United States', 'Grenada: the US invasion'),
    ('1984-04-04', 'United States', 'Nicaragua: mining of harbours'),
    ('1985-05-10', 'United States', 'Nicaragua: US trade embargo and support for the Contras'),
    ('1986-04-21', 'United States', 'Libya: US air strikes'),
    ('1986-07-31', 'United States', 'Nicaragua: compliance with the World Court judgment'),
    ('1986-10-28', 'United States', 'Nicaragua: compliance with the World Court judgment'),
    ('1989-12-23', 'United States', 'Panama: the US invasion'),
    ('1990-01-17', 'United States', 'Nicaragua: US troops at the ambassador\'s residence in Panama'),
    ('2009-06-15', 'Russia', 'Georgia: extension of the UN observer mission after the 2008 war'),
    ('2014-03-15', 'Russia', 'Ukraine: the Crimea referendum'),
    ('2015-07-29', 'Russia', 'Ukraine: a tribunal for the downing of flight MH17'),
    ('2022-02-25', 'Russia', 'Ukraine: the full-scale invasion'),
    ('2022-09-30', 'Russia', 'Ukraine: annexation of four regions'),
    ('2025-02-24', 'Russia', 'Ukraine: amendments on the war'),
]

def reform_page():
    n = lambda x: int(x) if str(x).isdigit() else -1
    v = [d for d in DRAFTS if d['outcome'] == 'vetoed']
    lone = [d for d in v if len(d['vetoed_by']) == 1]
    lone9 = [d for d in lone if n(d['yes']) >= 9]
    s11 = [d for d in v if d['year'] >= 2011]
    s11_lone = [d for d in s11 if len(d['vetoed_by']) == 1]
    by_lone = collections.Counter(d['vetoed_by'][0] for d in lone)
    s11_who = collections.Counter('/'.join(d['vetoed_by']) for d in s11)
    china_with_russia = sum(1 for d in s11 if 'China' in d['vetoed_by'] and len(d['vetoed_by']) > 1)
    big = [d for d in v if n(d['yes']) >= 13]
    big14 = [d for d in v if n(d['yes']) == 14]
    big_s11 = [d for d in big if d['year'] >= 2011]
    us_me = sum(1 for d in big if d['vetoed_by'] == ['United States'] and re.search('palestin|middle east|occupied arab|israel|jerusalem|gaza|lebanon|syria', d['title'].lower()))
    big_who = collections.Counter(' and '.join(x.replace(' (USSR until 1991)', '') for x in d['vetoed_by']) for d in big)
    eras_rows = []
    for i, er in enumerate(ERAS):
        ds = [d for d in v if er['a'] <= d['year'] <= er['b']]
        eras_rows.append((ERA_LABELS[i], {'Alone': sum(1 for d in ds if len(d['vetoed_by']) == 1), 'Together': sum(1 for d in ds if len(d['vetoed_by']) > 1)}))
    lone_chart = stacked_chart(eras_rows, ['Alone', 'Together'], 'Most vetoes are cast by one permanent member alone', 'Share of vetoed drafts in each era, by how many permanent members voted no')
    # conflict of interest table
    rows, cases = '', 0
    for date, who, what in CONFLICT_CASES:
        ds = [d for d in v if d['date'] == date and any(who in x for x in d['vetoed_by'])]
        for d in ds:
            cases += 1
            sym = ' '.join(d['symbol'].split())
            rows += f'<tr><td>{date}</td><td>{e(what)}</td><td>{e(", ".join(x.replace(" (USSR until 1991)", "") for x in d["vetoed_by"]))}</td><td class="num">{d["yes"]}</td><td><a href="https://docs.un.org/{e(sym)}">{e(sym)}</a></td></tr>'
    rhod = sum(1 for d in v if 'rhodesia' in d['title'].lower() and any('United Kingdom' in x for x in d['vetoed_by']))
    # Africa
    afr = [(ERA_LABELS[i], s[i]['reg'].get('Africa', 0)) for i in range(8)]
    afr_chart = bars_chart(afr, 'Africa: about half of the Council\'s work, no permanent seat', 'Share of resolutions about situations in Africa, by era', accent_keys=(ERA_LABELS[6], ERA_LABELS[7]), unit='%')
    since01 = [r for r in R if r['year'] >= 2001]
    afr01 = round(100 * sum(r['region'] == 'Africa' for r in since01) / len(since01))
    cc = collections.Counter(c for r in R for c in r['about']).most_common(12)
    AFR = {'Sudan', 'Congo', 'Somalia', 'Rwanda', 'South Africa', 'Liberia', 'Sierra Leone', 'Angola', 'Côte d\'Ivoire', 'Burundi', 'Central African Republic', 'Mali', 'Libya', 'South Sudan', 'Ethiopia', 'Eritrea', 'Western Sahara', 'Democratic Republic of the Congo', 'Guinea-Bissau', 'Mozambique', 'Namibia', 'Chad'}
    afr_top = [c for c, _ in cc if c in AFR]

    body = f"""<p class="kicker">Debate</p><h1>Four ideas for Security Council reform, from the record</h1>
<p class="lede">Member states have negotiated Security Council reform since 2009 without agreeing on a text. These four proposals come from the votes and vetoes on this site. They are meant to open debate, and each is backed by the numbers below.</p>
<div class="note"><b>Why these ideas are hard.</b> Any change to the UN Charter must be ratified by two thirds of member states, including all five permanent members (Article 108). Each idea here would take power from at least one of them, so none is likely to be adopted soon. We put them forward anyway: the record makes a case for them, and a debate needs concrete options to argue about.</div>
{qbox([('A veto should need two permanent members', 'idea-1'), ('No vote on a conflict you are part of', 'idea-2'), ('A veto against 13 or 14 votes goes to the General Assembly for action', 'idea-3'), ('Permanent seats for Africa', 'idea-4')], 'The four ideas')}

<h2>Where the debate stands</h2>
<p>Reform has been negotiated in the General Assembly\'s <a href="https://www.un.org/en/ga/screform/">intergovernmental negotiations</a> since 2009. The main positions:</p>
<ul>
<li><b>The G4</b> (Brazil, Germany, India and Japan) want new permanent and elected seats.</li>
<li><b>The African Union</b> tabled its African Model in 2026: at least two permanent seats for Africa, with the veto for as long as it exists, and five elected seats.</li>
<li><b>Uniting for Consensus</b> (Italy, Pakistan and others) want more elected seats only, and better working methods.</li>
<li><b>Limits on the veto</b> without changing the Charter: France and Mexico ask the five to refrain from the veto in mass atrocities, and the ACT group\'s code of conduct asks the same of all members. Since 2022 the General Assembly <a href="https://docs.un.org/A/RES/76/262">debates every veto</a> (resolution 76/262).</li>
<li><b>The Pact for the Future</b> (2024) commits states to an enlarged Council and to <a href="https://www.un.org/en/summit-of-the-future/pact-for-the-future">fully implementing Article 27(3)</a>, under which a party to a dispute abstains.</li>
</ul>

<h2 id="idea-1">1. A veto should need two permanent members</h2>
<p><b>The idea.</b> A draft with nine votes in favour is adopted unless at least two permanent members vote against it. One great power alone could no longer stop the Council. Two together still could.</p>
<p><b>What the record shows.</b> {len(lone)} of the {len(v)} vetoed drafts since 1946 were blocked by one permanent member alone, and {len(lone9)} of those had the nine votes needed to pass. Since 2011, {len(s11_lone)} of {len(s11)} vetoes were cast alone: Russia {s11_who.get('Russia (USSR until 1991)', 0)} times and the United States {s11_who.get('United States', 0)} times. China\'s {china_with_russia} vetoes in that period were all cast together with Russia, so they would still block a draft.</p>
{fig(lone_chart, CAP_VOTES)}
<p><b>Who would lose influence.</b> Every permanent member, most of all the two that veto alone most often: Russia (the USSR until 1991) with {by_lone.get('Russia (USSR until 1991)', 0)} lone vetoes and the United States with {by_lone.get('United States', 0)}. It would also change the stakes of enlargement: if a veto needs two permanent members, giving the veto to new permanent members, as the African Model asks, matters less to the others.</p>

<h2 id="idea-2">2. No vote on a conflict you are part of</h2>
<p><b>The idea.</b> A Council member whose own forces or territory are directly involved in a situation does not vote on it, and so cannot veto it. Article 27(3) already says a party to a dispute abstains, but only on peaceful settlement under Chapter VI, and no procedure decides who is a party. A simple fix: the Council decides party status by a procedural vote, which under Article 27(2) needs nine votes and cannot be vetoed.</p>
<p><b>What the record shows.</b> At least {cases} vetoed drafts concerned a situation in which the vetoing member was directly involved. The list below is our own judgement; we left out the {rhod} British vetoes on Southern Rhodesia, which Britain governed, and other borderline cases.</p>
<div class="tw" tabindex="0" role="region" aria-label="Vetoes cast on a situation the vetoing member was involved in"><table><thead><tr><th>Date</th><th>Situation</th><th>Vetoed by</th><th class="num">Votes in favour</th><th>Draft</th></tr></thead><tbody>{rows}</tbody></table></div>
<p><b>Who would lose influence.</b> All four permanent members that appear in the list, today mostly Russia over Ukraine. It is also the idea with the strongest legal footing: the principle is already in the Charter.</p>

<h2 id="idea-3">3. A veto against 13 or 14 votes goes to the General Assembly for action</h2>
<p><b>The idea.</b> When a draft is vetoed even though 13 or 14 of the 15 members voted for it, the question goes automatically to an emergency special session of the General Assembly. The Assembly can then recommend measures under the <a href="https://docs.un.org/A/RES/377(V)">Uniting for Peace</a> procedure of 1950, instead of only debating, as the 2022 veto initiative provides. Its recommendations are not binding, but they carry the weight of the whole membership.</p>
<p><b>What the record shows.</b> {len(big)} vetoed drafts had 13 or more votes in favour, and {len(big14)} had 14: the vetoing member stood alone against everyone else. {len(big_s11)} of them came after 2011.</p>
<p><b>Who would lose influence.</b> This idea bites the United States hardest: it cast {big_who.get('United States', 0)} of the {len(big)} vetoes against 13 or more votes, {us_me} of them on the Middle East, mostly about Israel and Palestine. Russia cast {big_who.get('Russia', 0)}, Russia and China together {big_who.get('Russia and China', 0) + big_who.get('China and Russia', 0)}, and China alone {big_who.get('China', 0)}.</p>

<h2 id="idea-4">4. Permanent seats for Africa</h2>
<p><b>The idea.</b> Africa should hold permanent seats, chosen by the African Union, as the Ezulwini Consensus and the 2026 African Model ask.</p>
<p><b>What the record shows.</b> Since 2001, {afr01}% of all resolutions have been about situations in Africa. {len(afr_top)} of the 12 countries most often the subject of a resolution are African ({", ".join(afr_top)}). Yet Africa holds 3 of the 15 seats, all elected for two years, and none of the permanent ones.</p>
{fig(afr_chart, 'Source: resolution titles, classified by the region of the situation they concern.')}
<p><b>Who would lose influence.</b> The current permanent members would share their status, and the veto question remains open. Combined with idea 1, it becomes easier: new permanent members could hold a veto that only counts together with another.</p>

<h2>How we counted</h2>
<p>Vetoes and vote counts come from the <a href="https://github.com/AtelierCartographie/bd-unsc">UNSC votes since 1946 database</a> (Sciences Po Atelier de cartographie and GRAM), 1946 to 2025. A veto counts as cast alone when one permanent member is the only one to vote no. The list of vetoes on a member\'s own conflict is our judgement from the draft titles and the history, and others could draw the line differently. Regions come from resolution titles. <a href="/votes/drafts/">See every vetoed and failed draft</a>.</p>"""
    write('/reform/', page('/reform/', 'Four ideas for UN Security Council reform, from the record', f'A veto needing two permanent members, no vote on your own conflict, vetoes against 13 or 14 votes sent to the General Assembly, and African permanent seats.', body, pagefind=True, filters={'type': 'Analysis'}, crumbs=[('/', 'Home'), (None, 'Reform ideas')]))

# ------------- SEARCH, LAB, ABOUT -------------
def misc_pages():
    global LATEST
    LATEST = ''.join(f'<div class="r"><a href="/resolutions/{r["n"]}/">UN Security Council Resolution {r["n"]} ({r["year"]})</a> <span class="muted">{e(r["topic"])}</span><p>Adopted {r["date"]}{", unanimously" if r["unanimous"] else ""}.</p></div>' for r in sorted(R, key=lambda r: -r['n'])[:20])
    write('/search/', page('/search/', 'Search all Security Council resolutions', f'Search the full text of all {fmt(len(R))} UN Security Council resolutions since 1946, and filter by era, region, theme, Charter wording, vote and country.',
                           f'''<h1>Super search</h1><p class="lede">Search the full text of every resolution. Narrow by era, region, theme, Charter wording and vote.</p>
<form class="search-hero" id="sform" role="search"><label for="q" class="sr">Search</label><input id="q" class="q" type="search" placeholder="Words or a phrase in quotes" autocomplete="off"><button>Search</button></form>
{qbox(TOOL_CAN['/search/'], 'What you can do')}{RESEARCH_CUE}<div class="sgrid"><aside class="facets" id="facets" aria-label="Filters"></aside><div><div class="count" id="count" aria-live="polite"></div><div id="latest"><h2 style="margin-top:0;font-size:22px">Latest resolutions</h2><div class="results">{LATEST}</div><p><a href="/resolutions/">All resolutions by year</a></p></div><div class="results" id="results"></div><p><button class="btn light" id="more" hidden>More results</button></p></div></div>
<script src="/assets/search.js?v={ASSET_V}" type="module"></script>''', wide=True, index=True))
    presets = ['aggression', 'breach of the peace', 'threat to the peace', 'Chapter VII', 'sovereignty', 'self-determination', 'terrorism', 'climate change', 'sexual violence', 'apartheid', 'humanitarian', 'all necessary means']
    chips = ''.join(f'<button type="button" class="chip" data-q="{e(p)}">{e(p)}</button>' for p in presets)
    write('/language/', page('/language/', 'Language lab: how the Security Council\'s words changed', 'Type any word or phrase and see how often UN Security Council resolutions used it, year by year since 1946.',
                             f'''<h1>Language lab</h1><p class="lede">Type a word or a phrase and see the share of resolutions using it each year since 1946.</p>
<form class="search-hero" id="lform"><label for="lq" class="sr">Word or phrase</label><input id="lq" class="q" type="search" placeholder="e.g. aggression" autocomplete="off"><button>Show</button></form>
{qbox(TOOL_CAN['/language/'], 'What you can do')}{RESEARCH_CUE}<div class="chips">{chips}</div>
<figure id="lchart" aria-live="polite"></figure><div id="llist"></div>
<p class="note">How it works: the lab counts resolutions whose text matches the word (and related forms, so "sanction" also finds "sanctions"). Put a phrase in quotes for an exact match. Shares are of all resolutions adopted that year.</p>
<script src="/assets/lab.js?v={ASSET_V}" type="module"></script>'''))
    about = f'''<p class="kicker">About</p><h1>About Security Council Record</h1>
<p class="lede">Security Council Record is an independent, non-commercial overlay on the public documentation of the UN Security Council. It's free to use and free to reuse. It is not affiliated with or endorsed by the United Nations.</p>
<h2>Who's behind it</h2>
<p>I'm <a href="https://www.linkedin.com/in/ddesposito">Daniel D'Esposito</a>, a social entrepreneur based near Geneva. I've worked with human rights documentation for years (I led HURIDOCS) and earlier as an ICRC delegate. I made this site with Claude, Anthropic's AI, in November 2026.</p>
<h2>Why we made it</h2>
<p>The Security Council's documents are public, but they're filed one by one, by year and by country. That makes it hard to step back and see what eighty years of decisions add up to.</p>
<p>So we started with questions. How has the Council's work changed across time? Which themes came and went, and when? How did its language move, from "aggression" to "threat to the peace", from "calls upon" to "decides"? How do the great powers manage security together, and when do they split? Who votes with whom, and how has that changed since the Cold War?</p>
<p>Answering those by hand would take a research team months. We used AI to read and count every resolution and every recorded vote, then checked the results against the documents.</p>
<h2>Using it for research</h2>
<p>The <a href="/research/">research guide</a> takes nine published reports on the Security Council and tests their figures against the record, with the exact searches used. It's the quickest way to see what the tools can do.</p>
<h2>How it was made</h2>
<ol>
<li><b>Gathering the documents.</b> We collected the full text of all {fmt(len(R))} resolutions from 1946 to {years[-1]} and every recorded vote since 1946, including {TOTAL_VETOED} vetoed drafts, from the open sources listed below.</li>
<li><b>Cleaning and joining them.</b> Each resolution was matched by number across the sources. Old scanned texts were taken from the hand-corrected CR-UNSC corpus; votes from the Sciences Po database; resolutions adopted after January 2026 from the UN's own machine-readable files.</li>
<li><b>Counting.</b> Claude wrote the code that counts words and phrases in every text, tags themes and regions, and computes votes, vetoes, abstentions and how often members vote alike.</li>
<li><b>Finding the eras.</b> We split the eighty years at political breaks, then checked each break against the data: a jump in output, a shift in unanimity, a new veto caster or new words.</li>
<li><b>Checking.</b> A separate script recounts every figure on the site from the raw files and compares it with what the pages say. It also cross-checks our Chapter VII counts against the flags published with the CR-UNSC corpus. Where a source had a gap (one resolution missing from the vote file), we used the UN's data and say so.</li>
<li><b>Building the site.</b> Every page is generated from the data, so a number in the text can't drift from the number in the chart. Search runs in your browser with <a href="https://pagefind.app">Pagefind</a>. Pages are checked for accessibility on desktop and phone.</li>
</ol>
<p>Claude did the reading, counting, coding and first drafts. I chose the questions, reviewed the findings and made the editorial calls. The resolution texts on this site are the UN's own words, reproduced as published. No resolution has been summarised or rewritten by AI.</p>
<h2>Sources and credits</h2><ul>
<li><a href="https://doi.org/10.5281/zenodo.7319780">Corpus of Resolutions: UN Security Council (CR-UNSC)</a>, Seán Fobbe, Lorenzo Gasbarri and Niccolò Ridi, version 2026-08-19, CC0. Texts, metadata and citation network of resolutions 1 to 2815, derived from the UN Digital Library.</li>
<li><a href="https://github.com/AtelierCartographie/bd-unsc">UNSC votes since 1946 database</a>, Benoît Martin, Sciences Po Atelier de cartographie and GRAM (Groupe de recherche sur l'action multilatérale), 2026, CC BY 4.0. Every recorded vote, including vetoed and failed drafts, 1946 to {LAST_FULL}.</li>
<li><a href="https://github.com/UNxml/SCresolutions">Machine-readable Security Council resolutions</a> (AKN4UN XML), United Nations. Texts and metadata of resolutions adopted after January 2026. The United Nations is the source of this information.</li>
<li>Cross-checks: <a href="https://github.com/intreleng-research/unsc-dataset">The UN Security Council Dataset</a> (PCRC 2022) and the <a href="https://github.com/ToastyTraining/UnitedNations">UN Resolutions dataset</a> (ToastyTraining).</li>
<li>Official documents: the <a href="https://main.un.org/securitycouncil/en">Security Council website</a>, the <a href="https://digitallibrary.un.org">UN Digital Library</a> and the <a href="https://www.un.org/securitycouncil/content/repertoire">Repertoire of the Practice of the Security Council</a>.</li></ul>
<h2>Method</h2>
<p><b>Terms</b> such as "threat to the peace", "act of aggression" or "Acting under Chapter VII" are counted with text patterns that allow for scanning errors, and checked by hand on samples. A count means the phrase appears in the text, which isn't always a formal finding. "Breach of the peace" is counted only where the Council determines or states that a breach exists.</p>
<p><b>Themes</b> (women, children, civilians and others) mark resolutions whose text mentions the subject. <b>Regions</b> come from the resolution title: the region of the situation it concerns. Admissions, elections and appointments are "institutional"; general subjects are "thematic".</p>
<p><b>Votes:</b> unanimous means every member present voted yes. A contested vote has at least one no vote or abstention, or is a draft that failed. Vetoes are counted as no votes by permanent members on vetoed drafts, so a draft vetoed by two members counts for both. China's seat was held by the Republic of China until October 1971; the Soviet seat passed to the Russian Federation in December 1991.</p>
<h2 id="download-the-data">Download the data</h2>
<p>Every table behind the site is a plain CSV file you can open in Excel, Google Sheets or any analysis tool. Each column is explained in the <a href="https://github.com/funkyfreedom/unsc/blob/main/data/README.md">data dictionary</a>.</p>
<ul>
<li><a href="/data/resolutions.csv" download>resolutions.csv</a>: all {fmt(len(R))} resolutions, one row each, with date, subject, region, vote counts, Charter terms and themes</li>
<li><a href="/data/votes.csv" download>votes.csv</a>: every member's vote on every recorded draft since 1946, one row per member per vote</li>
<li><a href="/data/drafts.csv" download>drafts.csv</a>: the {fmt(len(DRAFTS))} drafts that were vetoed or failed, and who vetoed them</li>
<li><a href="/data/citations.csv" download>citations.csv</a>: which resolution cites which</li>
<li><a href="/data/eras.csv" download>eras.csv</a> and <a href="/data/countries.csv" download>countries.csv</a>: the era and country figures shown on the site</li>
</ul>
<h2>Open source</h2>
<p>The code that builds this site is public on <a href="https://github.com/funkyfreedom/unsc">GitHub</a>. Anyone can download the same sources, rebuild every page and run the check script that recounts each figure. If you find a mistake, <a href="https://github.com/funkyfreedom/unsc/issues">open an issue</a> or write to daniel.desposito@gmail.com.</p>
<h2>Reuse it</h2>
<p>The analysis, charts, text and data tables are free to reuse under <a href="https://creativecommons.org/licenses/by/4.0/">Creative Commons Attribution 4.0</a>, and the code under the <a href="https://github.com/funkyfreedom/unsc/blob/main/LICENSE">MIT licence</a>. Just quote us: <i>Security Council Record (securitycouncilrecord.org), Daniel D'Esposito, 2026</i>. The underlying sources keep their own open licences; please credit them too.</p>'''
    expl = f'''<p class="kicker">Explainer</p><h1>What is the UN Security Council?</h1>
<p class="lede">The Security Council is the organ of the United Nations with primary responsibility for international peace and security. Under Article 25 of the UN Charter, all member states agree to carry out its decisions.</p>
<h2>Members</h2><p>Fifteen members: five permanent (China, France, Russia, the United Kingdom and the United States) and ten elected by the General Assembly for two-year terms. The Council had eleven members until the Charter amendment of 1965 enlarged it. The presidency rotates every month. <a href="/votes/">Current members and voting records</a>.</p>
<h2>How it decides</h2><p>A resolution needs nine votes in favour and no veto from a permanent member. <a href="/themes/the-veto/">What veto power is, and every veto since 1946</a>.</p>
<h2>What it can do</h2><p>Under Chapter VI of the Charter the Council recommends ways to settle disputes peacefully. Under Chapter VII, once it determines a "threat to the peace, breach of the peace, or act of aggression" (Article 39), it can impose binding measures: sanctions, arms embargoes, peace operations, tribunals, and the use of force by member states. <a href="/themes/language-of-threat/">How the Council used those three words</a> and <a href="/themes/from-advising-to-ordering/">how Chapter VII became routine</a>.</p>
<h2>In numbers</h2><div class="stats"><div><b>{fmt(len(R))}</b><span>resolutions adopted, 1946 to 2026</span></div><div class="red"><b>{TOTAL_VETOED}</b><span>drafts vetoed</span></div><div><b>{Y[LAST_FULL]["n"]}</b><span>resolutions in {LAST_FULL}</span></div><div><b>{Y[LAST_FULL]["u"]}%</b><span>adopted unanimously in {LAST_FULL}</span></div></div>
<p>Official information: the <a href="https://main.un.org/securitycouncil/en">Security Council website</a>.</p>
{RESEARCH_CUE}'''
    write('/about/security-council/', page('/about/security-council/', 'What is the UN Security Council? Members, veto and powers', 'What the UN Security Council is: its 15 members, the five permanent members and veto power, how it decides, and what Chapter VII allows.', expl, crumbs=[('/', 'Home'), ('/about/', 'About'), (None, 'What is the Security Council?')]))
    write('/about/', page('/about/', 'About Security Council Record: who made it, why and how', 'Who made Security Council Record, the questions behind it, how it was built with Claude, its sources and how to reuse it.', about))
    open(os.path.join(DIST, '404.html'), 'w').write(page('/404', 'Page not found', 'Page not found.', '<h1>Page not found</h1><p>Try the <a href="/search/">search</a> or the <a href="/resolutions/">list of resolutions</a>.</p>', index=False))

# ------------- RESEARCH GUIDE -------------
def research_page():
    """Published reports on the Council, each checked against the data, with the searches that reproduce the check."""
    from urllib.parse import urlencode
    era_f = lambda i: f"{ERA_LABELS[i]} {ERAS[i]['short']}"
    sq = lambda **kw: '/search/?' + urlencode([(k, x) for k, v in kw.items() for x in (v if isinstance(v, list) else [v])])
    who = lambda k: {'RUSSIAN FEDERATION/USSR': 'Russia'}.get(k) or P5NAME.get(k) or k.title()
    vetoed = [d for d in DRAFTS if d['outcome'] == 'vetoed']
    nveto = lambda ds: sum(len(d['vetoed_by']) for d in ds)
    by = lambda ds, name: sum(1 for d in ds if any(name in x for x in d['vetoed_by']))
    shots_src = os.path.join(SRC, 'shots')
    if os.path.isdir(shots_src):
        shutil.copytree(shots_src, os.path.join(DIST, 'assets', 'research'), dirs_exist_ok=True)
    def shot(name, href, alt, cap):
        if not os.path.exists(os.path.join(shots_src, name + '.png')):
            return ''
        return f'<a class="kr-shot" href="{href}"><img src="/assets/research/{name}.png" width="440" height="275" loading="lazy" alt="{e(alt)}"><span>{e(cap)}</span></a>'

    # 1. output and unanimity
    dec = [r for r in R if 2014 <= r['year'] <= 2023]
    dec_u = sum(1 for r in dec if r['unanimous'])
    falls = [Y[y]['n'] for y in range(LAST_FULL - 4, LAST_FULL + 1)]
    r25 = [r for r in R if r['year'] == LAST_FULL]
    u25 = sum(1 for r in r25 if r['unanimous'])
    # 2. abstentions in 2024
    r24 = [r for r in R if r['year'] == 2024]
    nu24 = [r for r in r24 if r['unanimous'] is False]
    nu24v = [r for r in nu24 if r['member_votes']]
    ab = collections.Counter(k for r in nu24v for k, x in r['member_votes'].items() if x == 'A')
    ab_list = ', '.join(f'{who(k)} {n}' for k, n in ab.most_common())
    missing = ', '.join(str(r['n']) for r in nu24 if not r['member_votes'])
    # 3. vetoes
    v24 = [d for d in vetoed if d['year'] == 2024]; v25 = [d for d in vetoed if d['year'] == 2025]; v23 = [d for d in vetoed if d['year'] == 2023]
    # drafts on Syria carry the agenda title "Middle East"; one Russian veto under that title (26 February 2018) was on Yemen
    syria = [d for d in vetoed if d['year'] >= 2011 and 'middle east' in d['title'].lower() and 'palestin' not in d['title'].lower() and by([d], 'Russia') and d['date'] != '2018-02-26']
    syria_cn = by(syria, 'China')
    # 4. Africa
    per = [r for r in R if '2020-01-01' <= r['date'] <= '2026-08-31']
    per_afr = sum(1 for r in per if r['region'] == 'Africa')
    per_nt = [r for r in per if r['region'] not in ('Thematic', 'Institutional')]
    r23 = [r for r in R if r['year'] == 2023]; afr23 = sum(1 for r in r23 if r['region'] == 'Africa')
    two = [r for r in R if 2003 <= r['year'] <= 2022]; two_afr = sum(1 for r in two if r['region'] == 'Africa')
    # 5. vetoes since 1989, to the date of Oxfam's count
    ox = [d for d in vetoed if '1989-01-01' <= d['date'] <= '2024-07-20']
    ox_ru_us = by(ox, 'Russia') + by(ox, 'United States')
    ox_fr = sorted((d for d in ox if by([d], 'France')), key=lambda d: d['date'])
    # 6. women, peace and security
    wy = {y: pct(sum(1 for r in R if r['year'] == y and 'women' in r['themes']), Y[y]['n']) for y in years}
    w_low = max(y for y in FULL_YEARS if y < LAST_FULL and wy[y] <= wy[LAST_FULL])
    # 7. resolution 2774
    r2774 = BYN[2774]
    ab2774 = [who(k) for k, x in r2774['member_votes'].items() if x == 'A']
    ab2774 = ', '.join(ab2774[:-1]) + ' and ' + ab2774[-1]
    # 8. agreement
    ag = AGREE
    afr_members_24 = sum(n for k, n in ab.items() if k in ('ALGERIA', 'MOZAMBIQUE', 'SIERRA LEONE'))

    def report(rid, publisher, title, url, when, verdict, vclass, says, helps, tools, sh=''):
        tl = ''.join(f'<li><a href="{h}">{e(t)}</a></li>' for t, h in tools)
        return f'''<section class="kr" id="{rid}">
<p class="kicker">{e(publisher)} &middot; {e(when)}</p>
<h2><a href="{url}">{e(title)}</a></h2>
<p class="kr-v {vclass}">{e(verdict)}</p>
<div class="kr-cols">
<div class="kr-says"><p class="kr-lbl" role="heading" aria-level="3">What the report says</p><ul>{''.join(f'<li>{x}</li>' for x in says)}</ul><p class="meta"><a href="{url}">Read the report</a></p></div>
<div class="kr-helps"><p class="kr-lbl" role="heading" aria-level="3">What this site shows</p>{sh}<ul>{''.join(f'<li>{x}</li>' for x in helps)}</ul><p class="qlabel">Check it yourself</p><ul class="arrows">{tl}</ul></div>
</div></section>'''

    scr = 'Security Council Report'
    reports = [
        report('output-and-unanimity', scr, 'In Hindsight: The Security Council in 2025 and the Year Ahead',
               'https://www.securitycouncilreport.org/monthly-forecast/2026-01/in-hindsight-the-security-council-in-2025-and-the-year-ahead.php', 'January 2026',
               'Matches our count', 'ok',
               ['The Council adopted 44 resolutions in 2025, the fifth yearly fall in a row and the lowest total since 1991.',
                '61.4% of them had the support of all 15 members.',
                'From 2014 to 2023, 494 of 589 resolutions (83.9%) were adopted unanimously.'],
               [f'<b>{Y[LAST_FULL]["n"]} resolutions in {LAST_FULL}</b>, after {", ".join(str(x) for x in falls[:-1])} in the four years before. The lowest since {lowest_since}.',
                f'<b>{u25} of {len(r25)} unanimous</b> in {LAST_FULL}, which is {100 * u25 / len(r25):.1f}%.',
                f'<b>{dec_u} of {len(dec)} unanimous</b> from 2014 to 2023. The same two numbers, counted independently.'],
               [(f'{LAST_FULL} in review: the year in numbers', f'/years/{LAST_FULL}/'),
                ('Unanimity year by year since 1946', '/themes/unity-and-division/#chart-unanimity-rose-to-over-90-after-the-cold-war'),
                ('Every resolution since 2022 that was not unanimous', sq(vote='Not unanimous', era=era_f(7)))],
               shot('unanimity', '/themes/unity-and-division/', 'Chart of the share of resolutions adopted unanimously each year', 'Unanimity by year')),
        report('abstentions', scr, 'In Hindsight: The Security Council in 2024 and Looking Ahead to 2025',
               'https://www.securitycouncilreport.org/monthly-forecast/2025-01/in-hindsight-the-security-council-in-2024-and-looking-ahead-to-2025.php', 'January 2025',
               'Matches, with one gap in a source file', 'ok',
               ['65.2% of the resolutions adopted in 2024 were unanimous.',
                'The 16 that were not drew 34 abstentions.',
                'Russia abstained 14 times, China six, Algeria and Mozambique four each, and Sierra Leone, Guyana and the United States twice each.'],
               [f'<b>{len(r24) - len(nu24)} of {len(r24)} unanimous</b> in 2024, which is {100 * (len(r24) - len(nu24)) / len(r24):.1f}%, and <b>{len(nu24)} not unanimous</b>.',
                f'Member-by-member votes are on file for {len(nu24v)} of those {len(nu24)}: <b>{sum(ab.values())} abstentions</b> ({ab_list}).',
                f'The vote file we use has no row for resolution {missing}, adopted with one abstention. That one row accounts for the difference.'],
               [('Who abstained in 2024, resolution by resolution', '/years/2024/#split-votes'),
                ('Abstentions year by year since 1946', '/votes/abstentions/'),
                ('Voting record of any member, for example Algeria', '/votes/algeria/'),
                ('Download every vote since 1946 (CSV)', '/data/votes.csv')],
               shot('votes', '/votes/', 'Chart of how often pairs of permanent members vote alike', 'Members and votes')),
        report('vetoes', scr, 'The Veto: research report',
               'https://www.securitycouncilreport.org/atf/cf/%7B65BFCF9B-6D27-4E9C-8CD3-CF6E4FF96FF9%7D/Veto_report_2026_F.pdf', 'March 2026',
               'Matches on every year tested; totals differ by definition', 'part',
               ['2024 saw seven vetoed drafts and eight vetoes (Russia four, the United States three, China one), the most since 1986. 2025 saw four.',
                'On Syria, 18 drafts have been vetoed since 2011. Russia cast all 18 and China joined in 10.',
                'In all: 320 vetoes on 264 drafts and amendments from 1946 to 2025.'],
               [f'<b>2024: {len(v24)} vetoed drafts, {nveto(v24)} vetoes</b> (Russia {by(v24, "Russia")}, United States {by(v24, "United States")}, China {by(v24, "China")}). <b>2025: {len(v25)}</b>.',
                f'<b>Syria: {len(syria)} vetoed drafts</b> since 2011, all by Russia, <b>{syria_cn} with China</b>.',
                f'Our total is <b>{nveto(vetoed)} vetoes on {TOTAL_VETOED} vetoed votes</b>. We count each vote, so a draft voted on paragraph by paragraph, or an amendment, appears more than once. On that count 2023 also had {len(v23)}, two of them amendments.'],
               [('Every veto since 1946, by member and era', '/themes/the-veto/'),
                ('All vetoed and failed drafts, with the vote on each', '/votes/drafts/'),
                ('Download the drafts table (CSV)', '/data/drafts.csv')],
               shot('veto', '/themes/the-veto/', 'Chart of vetoes cast by each permanent member in each era', 'Vetoes by member and era')),
        report('africa-share', 'Institute for Security Studies, PSC Report', 'Could better PSC-A3 coordination culminate in a more coherent African position?',
               'https://issafrica.org/pscreport/psc-insights/could-better-psc-a3-coordination-culminate-in-a-more-coherent-african-position', 'November 2026',
               'Same count of African resolutions, different total', 'part',
               ['Between January 2020 and August 2026, 151 of 234 non-thematic resolutions (64.5%) focused on Africa.',
                'Other reports give other shares: Security Council Report puts African issues at 51% of Council decisions in 2023, and Oxfam at 81% of the resolutions on the 23 crises it studied.'],
               [f'<b>{per_afr} resolutions on Africa</b> in the same period, close to the 151 in the report.',
                f'Out of <b>{len(per)} resolutions in all</b>, that is {pct(per_afr, len(per))}%. Leaving out thematic and institutional texts gives {len(per_nt)}, and {pct(per_afr, len(per_nt))}%.',
                f'In 2023 alone: {afr23} of {len(r23)} resolutions, {pct(afr23, len(r23))}%.',
                'The counts of African resolutions agree. The shares differ because each report divides by a different total, so a share is only useful with its total stated.'],
               [('Run this count in the claim checker, and change the total', '/check/?from=2020-01&to=2026-08&region=Africa&base=nonthematic'),
                ('Resolutions on Africa since 2022', sq(region='Africa', era=era_f(7))),
                ('Regions of the Council\'s work, era by era', '/themes/where-the-council-looks/'),
                ('Download all resolutions with their region (CSV)', '/data/resolutions.csv')],
               shot('regions', '/themes/where-the-council-looks/', 'Chart of the share of resolutions by region in each era', 'Regions by era')),
        report('vetoes-since-1989', 'Oxfam', 'Vetoing Humanity',
               'https://policy-practice.oxfam.org/resources/vetoing-humanity-how-a-few-powerful-nations-hijacked-global-peace-and-why-refor-621621/', 'September 2024',
               'Close match; one detail differs', 'part',
               ['88 vetoes have been cast since 1989. Russia and the United States cast 75% of them, and China the rest.',
                'France and the United Kingdom have not used the veto in that period.'],
               [f'<b>{nveto(ox)} vetoes on {len(ox)} drafts</b> from January 1989 to July 2024, when the report took its count.',
                f'<b>Russia and the United States cast {ox_ru_us} of them, {pct(ox_ru_us, nveto(ox))}%</b>. China cast {by(ox, "China")}.',
                f'France and the United Kingdom each cast {len(ox_fr)} in 1989, on {" and ".join("Libya" if "libya" in d["title"].lower() else "Panama" for d in ox_fr)}, together with the United States. They have cast none since, so the statement holds from 1990.'],
               [('The last French vetoes', '/votes/france/#votes-on-failed-and-vetoed-drafts'),
                ('The last British vetoes', '/votes/united-kingdom/#votes-on-failed-and-vetoed-drafts'),
                ('How the veto moved between the powers', '/themes/the-veto/')]),
        report('women-peace-security', 'NGO Working Group on Women, Peace and Security, cited by Security Council Report', 'Women, Peace and Security: October 2026 Monthly Forecast',
               'https://www.securitycouncilreport.org/monthly-forecast/2026-10/women-peace-and-security-22.php', 'October 2026',
               'Same direction, different measure', 'part',
               ['Only 46% of Council decisions adopted in 2025 contained language on women, peace and security, the lowest share since 2009.',
                'Several recent mandate renewals narrowed or dropped that language.'],
               [f'<b>{wy[LAST_FULL]}% of {LAST_FULL} resolutions</b> mention women or gender, down from {wy[2018]}% in 2018. On our measure that is the lowest since {w_low}.',
                f'{years[-1]} to date: {wy[years[-1]]}%.' if years[-1] != LAST_FULL else '',
                'We count resolutions only. "Decisions" also include presidential statements, which this site does not hold yet, and the Working Group reads for substance where we match words.'],
               [('Chart the word "women" in the Language lab', '/language/?q=women'),
                ('Resolutions since 2022 on women, peace and security', sq(theme=THEMES['women'], era=era_f(7))),
                ('How civilians, children and women entered the texts', '/themes/wars-inside-states/')],
               shot('language', '/language/?q=women', 'Language lab chart of the share of resolutions using the word women each year', 'Language lab: "women"')),
        report('article-27-3', 'EJIL: Talk!, Akira Kato', 'Abstaining from Abstention: UNSC Resolution 2774 (2025) and Obligatory Abstention under Article 27(3) of the UN Charter',
               'https://www.ejiltalk.org/abstaining-from-abstention-unsc-resolution-2774-2025-and-obligatory-abstention-under-article-273-of-the-un-charter/', '2025',
               'The votes are on the record', 'ok',
               ['Resolution 2774 on the war in Ukraine was adopted under Chapter VI, so the Charter\'s rule that a party to a dispute abstains applied.',
                'On that reading, Russia should have abstained.'],
               [f'<b>Resolution 2774 passed {r2774["yes"]} to {r2774["no"]} with {r2774["abst"]} abstentions.</b> Russia voted yes. {ab2774} abstained.',
                'Its text speaks of a "conflict" and makes no finding of a threat to the peace, a breach or aggression.',
                'Our reform page lists the vetoes that permanent members cast on conflicts they were part of.'],
               [('Resolution 2774: text and how each member voted', '/resolutions/2774/'),
                ('Vetoes on a member\'s own conflict', '/reform/#idea-2'),
                ('What the Council has called aggression, and when', '/themes/language-of-threat/')],
               shot('res2774', '/resolutions/2774/', 'Resolution 2774 page showing the vote of each member', 'Resolution 2774: the vote')),
        report('great-power-splits', 'International Crisis Group, Richard Gowan', 'Three Troubling Trends at the UN Security Council',
               'https://www.crisisgroup.org/sites/default/files/un-three-troubling-trends_0.pdf', 'November 2019',
               'Borne out by the votes since', 'ok',
               ['Tension between Western members and China was rising.',
                'American and European strategies in the Council were moving apart.',
                'African members were increasingly at odds with the rest of the Council over African crises.'],
               [f'On contested votes, <b>the United States and France voted alike {ag["US and France"][6]}% of the time in 2011 to 2021 and {ag["US and France"][7]}% since 2022</b>.',
                f'The United States and Russia: {ag["US and Russia"][6]}%, then {ag["US and Russia"][7]}%. Russia and China: {ag["Russia and China"][6]}% in both periods, so they are less of a bloc than often assumed.',
                f'In 2024 the three African members cast {afr_members_24} of the {sum(ab.values())} recorded abstentions.'],
               [('Who votes with whom, era by era', '/themes/unity-and-division/#chart-on-contested-votes-the-us-and-russia-now-agr'),
                ('China\'s voting record', '/votes/china/'),
                ('All members and their records', '/votes/')]),
        report('penholders', 'University of Pretoria and Nordic Africa Institute, Adekeye Adebajo and Angela Muvumba Sellström', 'Fifteen Diplomats on a Powder Keg: Africa and the United Nations Security Council',
               'https://www.up.ac.za/media/shared/529/2025%20Images/Security%20Architecture%20Project/nai-cas-policy-brief-1.zp264588.pdf', 'November 2022',
               'First figure matches; the second is not in our data yet', 'gap',
               ['Half of the Council\'s resolutions over the previous two decades related to Africa.',
                'Only 6.5% of those had an African member as sole penholder, the member that drafts the text.'],
               [f'<b>{two_afr} of {fmt(len(two))} resolutions from 2003 to 2022 concern Africa, {pct(two_afr, len(two))}%.</b>',
                'We hold no record of who drafted each resolution, so we cannot test the penholder figure. It is on our list of data to add.'],
               [('Resolutions on Africa, all eras', sq(region='Africa')),
                ('Africa\'s share of the agenda since 1946', '/themes/where-the-council-looks/#chart-africa-went-from-absent-to-half-of-the-counc'),
                ('The case for African permanent seats', '/reform/#idea-4')]),
    ]
    reports = [x.replace('<li></li>', '') for x in reports]
    toc = [('Output and unanimity in 2025', 'output-and-unanimity'), ('Who abstained in 2024', 'abstentions'), ('Vetoes, year by year', 'vetoes'), ('Africa\'s share of the agenda', 'africa-share'),
           ('Vetoes since 1989', 'vetoes-since-1989'), ('Women, peace and security language', 'women-peace-security'), ('Article 27(3) and resolution 2774', 'article-27-3'),
           ('Great power splits', 'great-power-splits'), ('Who drafts the Africa resolutions', 'penholders')]
    body = f'''<p class="kicker">Research guide</p><h1>Check Security Council research against the record</h1>
<p class="lede">Nine published reports from think tanks, NGOs and scholars. For each one: what it says, what the documents show, and the searches that let you check it yourself.</p>
<div class="note"><b>Why this page.</b> Most writing on the Security Council rests on a few counts: resolutions, votes, vetoes, words. This site holds all {fmt(len(R))} resolutions, {fmt(CONTESTED_N)} contested votes and {TOTAL_VETOED} vetoed votes, so any such count can be tested in minutes. Most figures below match. Where they differ, the cause is a difference in definition, and we say which.</div>
{qbox(toc, 'The reports')}
<h2 id="how-to-check">How to check a figure in four steps</h2>
<ol>
<li><b>Find what is being counted.</b> Resolutions or all decisions? Vetoes or vetoed drafts? A calendar year or a longer period?</li>
<li><b>Open the tool that holds it.</b> The <a href="/check/">claim checker</a> for counts and shares, <a href="/search/">Super search</a> for sets of resolutions, the <a href="/language/">Language lab</a> for words, <a href="/votes/">Members and votes</a> and the <a href="/votes/abstentions/">abstention tables</a> for who voted how, <a href="/years/">years in review</a> for one year at a glance, <a href="/compare/">compare</a> for two texts side by side, and <a href="/votes/drafts/">vetoed and failed drafts</a> for what never passed.</li>
<li><b>Set the same period and filters.</b> Era, region, theme, Charter wording, vote and country can be combined.</li>
<li><b>Compare, then cite.</b> Every search has its own address, so you can paste it into a footnote. For anything larger, <a href="/about/#download-the-data">download the tables</a>.</li>
</ol>
{''.join(reports)}
<h2 id="limits">What this site cannot check yet</h2>
<ul>
<li><b>Presidential statements and press statements.</b> We hold resolutions only.</li>
<li><b>Penholders and sponsors.</b> We do not record who drafted or sponsored a text.</li>
<li><b>What was said in the chamber.</b> Meeting records are not included.</li>
<li><b>Vetoes that were threatened and never cast.</b> A draft withdrawn before a vote leaves no trace in the voting record.</li>
</ul>
<h2 id="suggest-a-report">Suggest a report</h2>
<p>If you have published research on the Security Council, or rely on a figure you would like tested, write to <a href="mailto:daniel.desposito@gmail.com?subject=Report%20to%20check%20on%20Security%20Council%20Record">daniel.desposito@gmail.com</a>. We will run the count and add it here, whether it matches or not.</p>
<p class="meta">Summaries are ours and kept short: please read each report in full at its source. Figures on the right are counted from the data when the site is built. <a href="/about/">Method and sources</a>.</p>'''
    write('/research/', page('/research/', 'Check Security Council research against the record', f'{len(reports)} published reports on the UN Security Council, each tested against every resolution, vote and veto since 1946, with the searches to check them yourself.',
                             body, wide=True, pagefind=True, filters={'type': 'Analysis'}, crumbs=[('/', 'Home'), (None, 'Research guide')]))

home(); eras_pages(); theme_pages(); votes_pages(); resolution_pages(); misc_pages(); reform_page(); research_page()
check_page(); compare_page(); abstentions_page(); year_pages()

# sitemap, robots
sm = ''.join(f'<url><loc>{SITE}{p}</loc></url>' for p in pages)
open(os.path.join(DIST, 'sitemap.xml'), 'w').write(f'<?xml version="1.0" encoding="UTF-8"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{sm}</urlset>')
INDEXNOW_KEY = '77cc696b3e787935e0e540fe71d099ce'  # IndexNow key file at the site root (Bing, Yandex and others)
open(os.path.join(DIST, f'{INDEXNOW_KEY}.txt'), 'w').write(INDEXNOW_KEY)
open(os.path.join(DIST, 'robots.txt'), 'w').write(f'User-agent: *\nAllow: /\nSitemap: {SITE}/sitemap.xml\n')
open(os.path.join(DIST, '_headers'), 'w').write('/assets/*\n  Cache-Control: public, max-age=604800\n/pagefind/*\n  Cache-Control: public, max-age=86400\n')
json.dump(dict(opened=OPENED, era_labels=ERA_LABELS, eras=ES and [{k: v for k, v in x.items() if k != 'top'} for x in ES], years=Y, agree=AGREE, veto_total=VETO_TOTAL, agg_targets=AGG_TARGETS, breach=[r['n'] for r in BREACH]), open(os.path.join(BUILD, 'stats.json'), 'w'), default=str, indent=1)
print(len(pages), 'pages')
