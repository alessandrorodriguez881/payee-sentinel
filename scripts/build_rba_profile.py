"""Round 10: build data/rba_login_profile.json from the RBA dataset (Zenodo record 6782156, CC BY 4.0).

One streaming pass over rba-dataset.csv inside the downloaded zip (standard library only, about 12 minutes):
    python -I scripts/build_rba_profile.py <rba-dataset.zip> data/rba_login_profile.json [row limit]
The output keeps counts and per-takeover flags only: no user ids, IP addresses, user agents or times.
"""
import sys, zipfile, csv, io, json, time, datetime
from array import array
from collections import Counter

zpath, outpath = sys.argv[1], sys.argv[2]
LIMIT = int(sys.argv[3]) if len(sys.argv) > 3 else 0
t0 = time.time()
def log(*a):
    print(f"[{time.time()-t0:7.0f}s]", *a, file=sys.stderr, flush=True)

_dc = {}
EPOCH = datetime.date(2020, 1, 1).toordinal()
def parse_ts(s):
    d = s[:10]
    o = _dc.get(d)
    if o is None:
        o = datetime.date(int(d[:4]), int(d[5:7]), int(d[8:10])).toordinal() - EPOCH
        _dc[d] = o
    return o * 86400 + int(s[11:13]) * 3600 + int(s[14:16]) * 60 + int(s[17:19])

_name = {}
def nm(s):
    r = _name.get(s)
    if r is None:
        p = s.rsplit(' ', 1)
        r = p[0] if len(p) == 2 and p[1][:1].isdigit() else s
        _name[s] = r
    return r

FIELDS = ['logins', 'new_combo', 'new_country', 'both', 'new_country_known_combo',
          'new_combo_any', 'new_country_any', 'both_any', 'new_country_known_combo_any']
NF = len(FIELDS)
uidmap = {}
cnt = array('I'); nsucc = array('I'); lastts = array('I'); lastsucc = array('I')
A = [array('I') for _ in range(NF)]      # legitimate logins, all
S = [array('I') for _ in range(NF)]      # legitimate logins, successful only
fail = array('I'); lasth = array('I'); fh = array('I'); h3 = array('I'); bursts = array('I')
per_user = [cnt, nsucc, lastts, lastsucc, fail, lasth, fh, h3, bursts] + A + S
devid = {}; ctyid = {}
hist_s = set(); hist_a = set()
failall = {}    # user -> times of their failed logins (any kind) in the last hour
failleg = {}    # user -> the same, legitimate ones after the first 10 only (bursts)
ato = []
ato_nohist = 0; ato_only_failed = 0
misc = Counter()
prev_ts = 0

def trim(l, ts):
    i = 0
    while i < len(l) and ts - l[i] > 3600: i += 1
    if i: del l[:i]

zf = zipfile.ZipFile(zpath)
with zf.open('rba-dataset.csv') as raw:
    rd = csv.reader(io.TextIOWrapper(raw, encoding='utf-8', errors='replace', newline=''))
    header = next(rd)
    n = 0
    for row in rd:
        n += 1
        if LIMIT and n > LIMIT:
            n -= 1; break
        if len(row) != 16:
            misc['bad_len'] += 1; continue
        ts = parse_ts(row[1])
        if ts < prev_ts: misc['unsorted'] += 1
        prev_ts = ts
        uid = row[2]
        u = uidmap.get(uid)
        if u is None:
            u = len(cnt); uidmap[uid] = u
            for a in per_user: a.append(0)
        country = row[5]
        cb = (row[12], nm(row[11]), nm(row[10]))
        di = devid.get(cb)
        if di is None: di = devid[cb] = len(devid)
        ci = ctyid.get(country)
        if ci is None: ci = ctyid[country] = len(ctyid)
        dk = (u << 22) | di
        ck = (u << 22) | (1 << 21) | ci
        nk_a = dk not in hist_a; nc_a = ck not in hist_a
        nk_s = dk not in hist_s; nc_s = ck not in hist_s
        succ = row[13] == 'True'
        isato = row[15] == 'True'
        before = cnt[u]
        if isato:
            if nsucc[u] > 0:
                fl = failall.get(u)
                fph = 0
                if fl:
                    trim(fl, ts); fph = len(fl)
                ato.append((nk_s, nc_s, nk_a, nc_a, country, succ,
                            round((ts - lastts[u]) / 3600, 1), round((ts - lastsucc[u]) / 3600, 1),
                            before, nsucc[u], fph))
            elif before > 0: ato_only_failed += 1
            else: ato_nohist += 1
        elif before >= 10:
            flags = (True, nk_s, nc_s, nk_s and nc_s, nc_s and not nk_s,
                     nk_a, nc_a, nk_a and nc_a, nc_a and not nk_a)
            for i in range(NF):
                if flags[i]:
                    A[i][u] += 1
                    if succ: S[i][u] += 1
            if not succ:
                fail[u] += 1
                h = ts // 3600
                if lasth[u] == h + 1: fh[u] += 1
                else: lasth[u] = h + 1; fh[u] = 1
                if fh[u] == 3: h3[u] += 1
                bl = failleg.get(u)
                if bl is None: bl = failleg[u] = []
                trim(bl, ts); bl.append(ts)
                if len(bl) == 5: bursts[u] += 1
        if not succ:
            fl = failall.get(u)
            if fl is None: fl = failall[u] = []
            trim(fl, ts); fl.append(ts)
        hist_a.add(dk); hist_a.add(ck)
        if succ:
            hist_s.add(dk); hist_s.add(ck)
            nsucc[u] += 1; lastsucc[u] = ts
        cnt[u] = before + 1
        lastts[u] = ts
        if n % 2000000 == 0: log('rows', n, 'users', len(cnt))
log('pass done', n, len(cnt))

tot = Counter(); tots = Counter()
for u in range(len(cnt)):
    if 20 <= cnt[u] <= 999:
        tot['users'] += 1
        for i, f in enumerate(FIELDS):
            tot[f] += A[i][u]; tots[f] += S[i][u]
        tot['failed'] += fail[u]; tot['user_hours_with_3plus_failed'] += h3[u]
        tot['failed_bursts'] += bursts[u]
legit = {'users': tot['users']}
for f in FIELDS: legit[f] = tot[f]
legit['failed'] = tot['failed']
legit['user_hours_with_3plus_failed'] = tot['user_hours_with_3plus_failed']
legit['failed_bursts'] = tot['failed_bursts']
legit['legit_logins_successful'] = tots['logins']
legit['legit_successful'] = {f: tots[f] for f in FIELDS}

atol = [{"new_combo": r[0], "new_country": r[1], "new_combo_any": r[2], "new_country_any": r[3],
         "country": r[4], "success": r[5], "hours_since_previous_login": r[6],
         "hours_since_previous_successful_login": r[7], "earlier_logins": r[8],
         "earlier_successful_logins": r[9], "failed_prior_hour": r[10]} for r in ato]
def cases(i, j):
    c = Counter((r[i], r[j]) for r in ato)
    return {"new_combo_and_new_country": c[(True, True)], "new_combo_known_country": c[(True, False)],
            "known_combo_new_country": c[(False, True)], "known_combo_known_country": c[(False, False)]}
summ = {"total_with_successful_history": len(ato),
        "ato_only_failed_earlier_logins": ato_only_failed, "ato_no_earlier_login": ato_nohist,
        "cases": cases(0, 1), "cases_any": cases(2, 3),
        "top_countries": [{"country": c, "count": k} for c, k in Counter(r[4] for r in ato).most_common(10)]}
out = {
 "source": {"dataset": "Login Data Set for Risk-Based Authentication (RBA dataset)",
  "zenodo": "https://zenodo.org/records/6782156", "licence": "CC BY 4.0",
  "citation": "Stephan Wiefling, Paul René Jørgensen, Sigurd Thunem, and Luigi Lo Iacono: Pump Up Password Security! Evaluating and Enhancing Risk-Based Authentication on a Real-World Large-Scale Online Service. In: ACM Transactions on Privacy and Security (2022). doi: 10.1145/3546069",
  "md5": "cc1b1078b3929650e6c08678caffcc57", "built": "2026-12-05"},
 "definitions": "device = (Device Type, OS Name, Browser Name), versions stripped. country = Country column. new_combo / new_country = device / country never seen in any EARLIER SUCCESSFUL login of that user; *_any variants use earlier logins of any kind. Legitimate population = users with 20 to 999 logins in the whole file (all rows); legitimate logins = their rows with Is Account Takeover = False, counted only after the user's first 10 logins (of any kind). legit_successful = the same counts restricted to successful legitimate logins (logins = legit_logins_successful). failed = failed legitimate logins; user_hours_with_3plus_failed = (user, clock hour) pairs reaching 3 failed legitimate logins; failed_bursts = times a user's failed legitimate logins in a sliding 60-minute window reach exactly 5 (failures older than 3600 s dropped on each failure). ATO = Is Account Takeover True rows whose user has at least one earlier successful login; failed_prior_hour = that user's failed logins of any kind in the 60 minutes before it; hours_since_previous_login uses the previous login of any kind.",
 "legit": legit, "ato": atol, "ato_summary": summ}
with open(outpath, 'w', encoding='utf-8', newline='\n') as f:
    json.dump(out, f, indent=1, ensure_ascii=False)
    f.write('\n')
log('written', outpath, dict(misc))
print(json.dumps({"legit": legit, "ato_summary": summ}, indent=1))
