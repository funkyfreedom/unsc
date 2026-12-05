"""Merge the sources into one dataset: build/data.json.

Sources (see sources/README.md):
  CR-UNSC corpus: texts and metadata of resolutions 1 to 2815, citation network
  UN machine-readable resolutions (UNxml/SCresolutions): texts and metadata after January 2026
  Sciences Po UNSC votes since 1946: every recorded vote, adopted, vetoed and failed
"""
import csv, json, re, collections, glob, os
import xml.etree.ElementTree as ET

from config import *
os.makedirs(BUILD, exist_ok=True)
csv.field_size_limit(10**9)

ERAS = [
    dict(slug='founding', a=1946, b=1959, name='Founding and early Cold War', short='Founding'),
    dict(slug='decolonisation', a=1960, b=1974, name='Decolonisation', short='Decolonisation'),
    dict(slug='late-cold-war', a=1975, b=1987, name='Late Cold War', short='Late Cold War'),
    dict(slug='thaw', a=1988, b=1991, name='End of the Cold War', short='Thaw'),
    dict(slug='humanitarian-wars', a=1992, b=2000, name='Civil wars and humanitarian crises', short='Civil wars'),
    dict(slug='terror-and-mandates', a=2001, b=2010, name='Terror, robust peacekeeping, thematic agendas', short='Terror & mandates'),
    dict(slug='libya-to-syria', a=2011, b=2021, name='From Libya to Syria', short='Libya to Syria'),
    dict(slug='ukraine', a=2022, b=2026, name='Ukraine and fragmentation', short='Ukraine'),
]
def era_of(y):
    for i, e in enumerate(ERAS):
        if e['a'] <= y <= e['b']:
            return i

TERMS = {
    'threat': r'threat to (international )?(the )?peace',
    'breach': r'(determin\w*|constitutes?|exists?) (that there exists )?a breach of (the |international )?peace',
    'aggression': r'\baggressi(on|ve)\b',
    'act_aggression': r'acts? of (armed )?aggression',
    'ch7': r'(acting|action) under chapter v[il1]{2}\b',
    'decides': r'\bdecides\b',
    'all_necessary': r'all necessary (means|measures)',
}
THEMES = [
    ('women', 'Women, peace and security', r'\bwomen\b|gender'),
    ('children', 'Children and armed conflict', r'children (and|in) armed conflict|child soldier|\bchildren\b'),
    ('civilians', 'Protection of civilians', r'protection of civilians|protect civilians|\bcivilians\b|civilian population'),
    ('sexual-violence', 'Sexual violence', r'sexual violence|sexual and gender-based|gender-based violence|\brape\b'),
    ('terrorism', 'Terrorism', r'terroris'),
    ('sanctions', 'Sanctions and embargoes', r'\bsanctions?\b|arms embargo|asset freeze|travel ban|measures imposed'),
    ('peacekeeping', 'Peacekeeping', r'peace-?keep'),
    ('human-rights', 'Human rights', r'human rights'),
    ('humanitarian', 'Humanitarian access and aid', r'humanitarian'),
    ('justice', 'Justice and impunity', r'impunity|accountab|international criminal court|international tribunal'),
    ('elections', 'Elections', r'\belection'),
    ('wmd', 'Weapons of mass destruction', r'weapons of mass destruction|nuclear|chemical weapons'),
    ('health', 'Health crises', r'\bhiv\b|ebola|covid|pandemic'),
    ('climate', 'Climate change', r'climate change'),
    ('piracy', 'Piracy', r'\bpiracy\b'),
    ('refugees', 'Refugees and displacement', r'refugee|displaced'),
    ('ceasefire', 'Ceasefires', r'cease-?fire'),
    ('self-determination', 'Self-determination and decolonisation', r'self-determination|colonial'),
    ('apartheid', 'Apartheid', r'apartheid'),
]
REGIONS = {
    'Middle East': r'israel|palestin|lebanon|syria|golan|jerusalem|middle east|jordan|egypt|suez|sinai|iraq|kuwait|iran\b|yemen|undof|unifil|gaza|west bank|arab|bahrain|saudi',
    'Africa': r'africa|angola|congo|zaire|rhodesia|namibia|south west africa|mozambique|somali|sudan|rwanda|burundi|liberia|sierra leone|ethiopia|eritrea|libya|mali\b|chad|central african|côte d|cote d|ivory coast|guinea|western sahara|uganda|zambia|botswana|lesotho|seychelles|benin|tunisia|morocco|algeria|mauritania|niger|nigeria|kenya|tanzania|zimbabwe|darfur|great lakes|sahel|lake chad|senegal|gambia|comoros|cameroon|gabon|togo|ghana|madagascar|malawi|djibouti|burkina|cabo verde|cape verde|unamid|minusma|monusco|unmiss|minusca|amisom|atmis',
    'Europe': r'yugoslav|bosnia|croatia|serbia|kosovo|macedonia|albania|cyprus|georgia|abkhaz|ukraine|nagorn|azerbaijan|armenia|moldova|greece|greek|spain|spanish|trieste|berlin|hungary|czechoslovakia|prevlaka|slavonia|sarajevo|srebrenica|corfu|europe',
    'Asia': r'korea|kashmir|india|pakistan|afghanistan|cambodia|kampuchea|east timor|timor|indonesia|viet|laos|myanmar|burma|bangladesh|nepal|sri lanka|philippines|china|taiwan|japan|bhutan|tajik|hyderabad',
    'Americas': r'haiti|panama|nicaragua|el salvador|guatemala|honduras|cuba|dominican|grenada|falkland|malvinas|colombia|venezuela|central america|guyana|belize|costa rica',
}
INST = r'admission|new member|membership|international court of justice|judge|secretary-general|appointment|vacancy|election of|date of the election|rules of procedure|annual report|headquarters|recommendation to the general assembly'
THEMATIC = r'children and armed conflict|women and peace|protection of civilians|terroris|non-proliferation|weapons of mass destruction|small arms|peacekeeping operations|hiv|ebola|covid|piracy|climate|youth|humanitarian personnel|journalists|mine action|conflict prevention|general issues|threats to international peace and security caused by|maintenance of international peace and security|regional organizations|famine|cooperation between the united nations|food insecurity'

def region_of(topic, text):
    t = (topic or '').lower()
    if re.search(INST, t):
        return 'Institutional'
    for k, p in REGIONS.items():
        if re.search(p, t):
            return k
    if re.search(THEMATIC, t):
        return 'Thematic'
    x = (text or '')[:1500].lower()
    for k, p in REGIONS.items():
        if re.search(p, x):
            return k
    return 'Other'

def slugify(s):
    s = s.lower().replace("’", "'")
    s = re.sub(r"[^a-z0-9]+", '-', s)
    return s.strip('-')

# ---------- load ----------
meta = {int(m['res_no']): m for m in csv.DictReader(open(CR_META(), encoding='utf-8'))}

# full texts: CR-UNSC for 1 to 2815, UN XML (English) for later resolutions
texts = {}
for f in glob.glob(os.path.join(CR_TEXT_DIR(), 'S_RES_*_EN*.txt')):
    texts[int(re.search(r'S_RES_(\d+)_', os.path.basename(f)).group(1))] = re.sub(r'\s+', ' ', open(f, errors='ignore').read())
def xml_text(path):
    try:
        root = ET.parse(path).getroot()
    except Exception:
        return ''
    return re.sub(r'\s+', ' ', ' '.join(' '.join(el.itertext()) for el in root.iter() if el.tag.split('}')[-1] in ('p', 'heading', 'num')))
for f in glob.glob(os.path.join(UN_XML, '**', '*.xml'), recursive=True):
    if ('/English/' in f or '/Pre-2020/' in f) and '/PRST/' not in f and 'Not adopted' not in f:
        m = re.search(r'S_RES_(\d+)', os.path.basename(f))
        if m and int(m.group(1)) not in texts:
            t = xml_text(f)
            if t:
                texts[int(m.group(1))] = t

ux = {}
for f in glob.glob(os.path.join(UN_XML, 'data_extract', '*.json')):
    raw = open(f).read().strip()
    try:
        items = json.loads(raw)
    except Exception:
        items = [json.loads(l) for l in raw.splitlines() if l.strip()]
    for j in items:
        m = re.search(r'S/RES/(\d+)', j['symbol'])
        if m:
            ux[int(m.group(1))] = j

# Sciences Po votes
sp_rows = list(csv.DictReader(open(SCIENCES_PO_CSV(), encoding='utf-8')))
META_COLS = ['Vote in the DB', 'UN classification', 'Vote outcome', 'Vote outcome typology-Observable', 'Resolution number', 'Date', 'Official full title', 'Title-Observable', 'Yes', 'No', 'Abstentions', 'Non-Voting', 'Total', '(of which veto)']
SP_COUNTRIES = [c for c in sp_rows[0].keys() if c not in META_COLS and c.strip()]
P5 = {'CHINA': 'China', 'FRANCE': 'France', 'RUSSIAN FEDERATION/USSR': 'Russia (USSR until 1991)', 'UNITED KINGDOM': 'United Kingdom', 'UNITED STATES': 'United States'}

sp_by_res = {}
drafts = []
for x in sp_rows:
    votes = {c: x[c].strip() for c in SP_COUNTRIES if x[c].strip() not in ('', '-')}
    rec = dict(date=x['Date'], year=int(x['Date'][:4]), outcome=x['Vote outcome'], kind=x['Vote outcome typology-Observable'],
               symbol=x['UN classification'], title=x['Official full title'], yes=x['Yes'], no=x['No'], abst=x['Abstentions'],
               nonvote=x['Non-Voting'], votes=votes)
    if x['Vote outcome'] == 'adopted':
        m = re.search(r'S/RES/(\d+)', x['UN classification'])
        if m:
            sp_by_res[int(m.group(1))] = rec
    else:
        rec['vetoed_by'] = [P5[c] for c in P5 if votes.get(c) == 'N'] if x['Vote outcome'] == 'vetoed' else []
        drafts.append(rec)

# citations
cites = collections.defaultdict(set)
g = ET.parse(CR_GRAPHML()).getroot()
ns = {'g': 'http://graphml.graphdrawing.org/xmlns'}
keys = {k.get('id'): k.get('attr.name') for k in g.findall('g:key', ns)}
node_sym = {}
for nd in g.iter('{http://graphml.graphdrawing.org/xmlns}node'):
    d = {keys.get(e.get('key')): e.text for e in nd.findall('g:data', ns)}
    sym = d.get('symbol') or d.get('name') or ''
    node_sym[nd.get('id')] = sym
for ed in g.iter('{http://graphml.graphdrawing.org/xmlns}edge'):
    s, t = node_sym.get(ed.get('source'), ''), node_sym.get(ed.get('target'), '')
    ms, mt = re.search(r'S/RES/(\d+)', s), re.search(r'S/RES/(\d+)', t)
    if ms and mt and ms.group(1) != mt.group(1):
        cites[int(ms.group(1))].add(int(mt.group(1)))
cited_by = collections.defaultdict(set)
for a, bs in cites.items():
    for b in bs:
        cited_by[b].add(a)

# ---------- assemble ----------
out = []
N = max(set(meta) | set(ux))
missing = [n for n in range(1, N + 1) if n not in texts]
if missing:
    raise SystemExit(f'No text for resolutions {missing[:10]}')
# ---- subject countries ----
# CR-UNSC's iso_name lists every country named anywhere in a text, so it also tags members that only voted,
# sponsored or sent troops. A country is the *subject* of a resolution when it is named in the title, or,
# when the title names none, in the UN Digital Library subject headings.
SUBJECT_ALIASES = {
    'Congo, The Democratic Republic of the': ['democratic republic of the congo', 'zaire', 'congo question', 'the congo', 'monuc', 'monusco'],
    'Congo': ['republic of the congo', 'congo (capital brazzaville)', 'brazzaville'],
    'Iran, Islamic Republic of': ['iran'],
    "Korea, Democratic People's Republic of": ["democratic people's republic of korea", 'north korea'],
    'Korea, Republic of': ['republic of korea', 'south korea', 'korean question'],
    'Moldova, Republic of': ['moldova'], 'Palestine, State of': ['palestine', 'palestinian', 'occupied arab territories', 'gaza', 'west bank'],
    'Russian Federation': ['russian federation', 'russia', 'ussr', 'soviet union', 'union of soviet socialist republics'],
    'Syrian Arab Republic': ['syrian arab republic', 'syria', 'disengagement observer force', 'undof'],
    'Tanzania, United Republic of': ['tanzania', 'tanganyika', 'zanzibar'],
    'Venezuela, Bolivarian Republic of': ['venezuela'], 'Micronesia, Federated States of': ['micronesia'],
    'Viet Nam': ['viet nam', 'viet-nam', 'vietnam'], "Côte d'Ivoire": ["côte d'ivoire", "cote d'ivoire", 'ivory coast'],
    "Lao People's Democratic Republic": ['lao', 'laos'], 'Libya': ['libya', 'libyan arab jamahiriya'], 'Myanmar': ['myanmar', 'burma'],
    'Timor-Leste': ['timor-leste', 'east timor'], 'Namibia': ['namibia', 'south west africa'], 'Zimbabwe': ['zimbabwe', 'southern rhodesia', 'rhodesia'],
    'Bosnia and Herzegovina': ['bosnia'], 'North Macedonia': ['macedonia'], 'Serbia': ['serbia', 'kosovo', 'federal republic of yugoslavia'],
    'Eswatini': ['eswatini', 'swaziland'], 'Cabo Verde': ['cabo verde', 'cape verde'], 'Türkiye': ['türkiye', 'turkey'], 'Czechia': ['czechia', 'czech republic'],
    'Israel': ['israel', 'disengagement observer force', 'undof', 'un emergency force', 'unef'], 'Egypt': ['egypt', 'un emergency force', 'unef', 'suez'],
    'Sudan': ['sudan', 'darfur', 'abyei'], 'Lebanon': ['lebanon', 'unifil'], 'Cyprus': ['cyprus', 'unficyp'],
}
SUBJECT_DISPLAY = {
    'Congo, The Democratic Republic of the': 'Democratic Republic of the Congo', 'Iran, Islamic Republic of': 'Iran',
    "Korea, Democratic People's Republic of": "Democratic People's Republic of Korea", 'Korea, Republic of': 'Republic of Korea',
    'Moldova, Republic of': 'Moldova', 'Palestine, State of': 'Palestine', 'Russian Federation': 'Russia / USSR', 'Syrian Arab Republic': 'Syria',
    'Tanzania, United Republic of': 'Tanzania', 'Venezuela, Bolivarian Republic of': 'Venezuela', 'Micronesia, Federated States of': 'Micronesia',
    "Lao People's Democratic Republic": 'Laos',
}
# a longer name that contains a shorter country name is blanked out before the shorter one is tested
SUBJECT_CONTAINS = {'Sudan': ['south sudan'], 'Guinea': ['guinea-bissau', 'guinea (bissau)', 'equatorial guinea', 'papua new guinea'], 'Niger': ['nigeria'],
                    'Dominica': ['dominican republic'], 'Ireland': ['northern ireland'], 'Congo': ['democratic republic of the congo'],
                    'Korea, Republic of': ["democratic people's republic of korea"], 'Congo, The Democratic Republic of the': ['congo (capital brazzaville)'],
                    'Georgia': [], 'Jordan': [], 'Chad': [], 'Mali': ['somalia'], 'Oman': ['romania'], 'India': ['indian ocean']}

def _subject_in(hay, names):
    out = []
    for name in names:
        h = hay
        for longer in SUBJECT_CONTAINS.get(name, []):
            h = h.replace(longer, ' ')
        if any(re.search(r'(?<![a-z])' + re.escape(p) + r'(?![a-z])', h) for p in SUBJECT_ALIASES.get(name, [name.lower()])):
            out.append(SUBJECT_DISPLAY.get(name, name))
    return out

def subject_countries(topic, subjects, names):
    norm = lambda x: re.sub(r'\s+', ' ', x.lower())
    return _subject_in(norm(topic), names) or _subject_in(norm(' | '.join(subjects)), names)

SUBJECT_NAMES = sorted({c.strip() for m in meta.values() for c in (m['iso_name'] or '').split('|') if c.strip() and c.strip() != 'NA'} | set(SUBJECT_ALIASES))

for n in range(1, N + 1):
    m = meta.get(n)
    j = ux.get(n)
    sp = sp_by_res.get(n)
    text = texts[n]
    if m:
        topic = m['topic'] if m['topic'] not in ('', 'NA') else ''
        date = m['date']
        country = m['iso_name'] if m['iso_name'] not in ('', 'NA') else ''
        subjects = [s for s in (m['subjects'] or '').split('|') if s and s != 'NA']
        url_en = m['url_res_en'] if m['url_res_en'] != 'NA' else ''
        draft = m['draft'] if m['draft'] != 'NA' else ''
        meeting = m['meeting_record'] if m['meeting_record'] != 'NA' else ''
        y, no, ab, nv = m['vote_yes'], m['vote_no'], m['vote_abstention'], m['vote_nonvote']
    else:
        title = (j or {}).get('resolution_title', '') or f'Resolution {n}'
        mm = re.search(r'\[(.*)\]?', title)
        topic = (mm.group(1).rstrip(']') if mm else title)
        date = ''
        try:
            from datetime import datetime
            date = datetime.strptime(re.sub(r'\s+', ' ', (j or {}).get('adoption_date', '')).strip(), '%d %B %Y').strftime('%Y-%m-%d')
        except Exception:
            pass
        country = ''
        subjects = [s[0] for s in (j or {}).get('subjects', [])]
        url_en = ''
        draft = (j or {}).get('draft_resolution', '')
        meeting = (j or {}).get('outcome_letter', '')
        jj = j or {}
        if jj.get('MS_in_favour'):
            y, no, ab = str(len(jj['MS_in_favour'])), str(len(jj.get('MS_against') or [])), str(len(jj.get('MS_abstaining') or []))
            present = len(jj['MS_in_favour']) + len(jj.get('MS_against') or []) + len(jj.get('MS_abstaining') or [])
            nv = str(15 - present) if present <= 15 else ''
        else:
            y, no, ab, nv = '', '', '', ''
    topic = re.sub(r'\s+', ' ', topic).strip()
    if topic.lower().startswith('on '):
        topic = topic[3:]
    topic = topic[:1].upper() + topic[1:] if topic else f'Resolution {n}'
    year = int(date[:4]) if date else int(re.search(r'\((\d{4})\)', (j or {}).get('symbol', '(0)')).group(1))
    if sp:
        unanimous = 'unanimity' in sp['kind']
        y, no, ab, nv = sp['yes'], sp['no'], sp['abst'], sp['nonvote']
        member_votes = sp['votes']
    else:
        def num(v):
            try:
                return int(v)
            except Exception:
                return None
        unanimous = (num(y) == 15) if num(y) is not None else None
        member_votes = {}
    low = re.sub(r'\s+', ' ', text.lower())
    flags = {k: bool(re.search(p, low)) for k, p in TERMS.items()}
    themes = [slug for slug, _, p in THEMES if re.search(p, low)]
    sym = f'S/RES/{n} ({year})'
    out.append(dict(
        n=n, sym=sym, year=year, date=date, era=era_of(year), topic=topic, region=region_of(topic, text),
        country=country.split('|')[0] if country else '', countries=[c.strip() for c in country.split('|') if c.strip()] if country else [], about=subject_countries(topic, subjects, SUBJECT_NAMES), subjects=subjects[:12], yes=y, no=no, abst=ab, nonvote=nv, unanimous=unanimous,
        member_votes=member_votes, flags=flags, themes=themes, words=len(low.split()), text=text,
        url_en=url_en or f'https://undocs.org/en/S/RES/{n}({year})', draft=draft, meeting=meeting,
        cites=sorted(cites.get(n, [])), cited_by=sorted(cited_by.get(n, []))))

# country seats from Sciences Po
NAME_FIX = {'RUSSIAN FEDERATION/USSR': 'Russia / USSR', 'EGYPT / UNITED ARAB REPUBLIC': 'Egypt / United Arab Republic', 'KOREA': 'Republic of Korea', 'BOSNIA': 'Bosnia and Herzegovina', 'LIBYAN ARAB JAMAHIRIYA': 'Libya', "CÔTE D'IVOIRE": "Côte d'Ivoire", 'GERMANY, FEDERAL REPUBLIC OF': 'Germany, Federal Republic of', 'UNITED STATES': 'United States', 'UNITED KINGDOM': 'United Kingdom'}
def pretty(c):
    if c in NAME_FIX:
        return NAME_FIX[c]
    small = {'and', 'of', 'the'}
    return ' '.join(w.capitalize() if w.lower() not in small or i == 0 else w.lower() for i, w in enumerate(c.split()))
countries = []
for c in SP_COUNTRIES:
    years = sorted({int(x['Date'][:4]) for x in sp_rows if x[c].strip() not in ('', '-')})
    if not years:
        continue
    cnt = collections.Counter()
    for x in sp_rows:
        v = x[c].strip()
        if v in ('', '-'):
            continue
        cnt[(x['Vote outcome'], v)] += 1
    countries.append(dict(key=c, name=pretty(c), slug=slugify(pretty(c)), p5=c in P5, years=years, counts={f'{a}|{b}': k for (a, b), k in cnt.items()}))

latest = max(ux, key=int)
cur = sorted(set(ux[latest]['MS_in_favour'] + (ux[latest].get('MS_against') or []) + (ux[latest].get('MS_abstaining') or [])))
json.dump(dict(current_members=cur, current_as_of=f"resolution {latest}", eras=ERAS, themes=[(s, l) for s, l, _ in THEMES], resolutions=out, drafts=drafts, countries=countries, p5=P5),
          open(os.path.join(BUILD, 'data.json'), 'w'))
print(len(out), 'resolutions;', len(drafts), 'failed or vetoed drafts;', len(countries), 'countries;', sum(len(v) for v in cites.values()), 'citation links')
print(collections.Counter(r['region'] for r in out))
