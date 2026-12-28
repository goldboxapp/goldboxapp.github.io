"""Makes market.json: public market figures for Goldbox. Run by .github/workflows/market.yml, or by hand: python3 tools/market.py
It knows nothing about the owner: every index on the list is fetched for everyone, and which one is used is only chosen inside the app.
Indexes are kept by month, started at 100. A source that fails leaves the old figures as they were."""
import csv, datetime as dt, io, json, os, re, sys, time, urllib.parse, urllib.request
OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "market.json")
START = "2015-12"
# words that make an event worth showing for a market: (on their own, only among business news and together with the third)
US = (r"\bS&P 500|Nasdaq(?! Dubai)|Dow Jones|Wall Street(?! Journal)|(?:U\.S\.|American|global|world) (?:stocks?|markets?|equit\w+)|stock market crash|Black Monday",
      r"Federal Reserve (?:raises|cuts|hikes|lowers|keeps|chair)|interest rates?|inflation|tariffs?|recession|bank failure|bank run|bond market|Treasury (?:yields?|bonds?|notes?)|national debt|oil prices?|crude|trade war|debt ceiling|credit rating|government shutdown|layoffs|Nvidia|artificial intelligence",
      r"United States(?! dollar)|\bU\.S\.(?! dollar)|\bUS\b(?!\$| dollar)|Trump|Biden|global|worldwide|Brent|OPEC")
IL = (r"\bshekel|Tel Aviv Stock|Bank of Israel|Israeli? economy|Israel's (?:credit|economy|sovereign)", r"credit rating|budget|interest rates?|inflation|deficit|gross domestic|high-tech", r"Israel")
COIN = (r"\bbitcoin|ethereum|crypto(?:currency)? (?:market|exchange|crash|firm|hedge)|FTX|Binance|stablecoin|\bXRP\b|Ripple Labs|Solana|Dogecoin|Litecoin", r"cryptocurrenc\w+|\bcrypto\b", r"regulat\w+|\bban|fraud|hack|theft|stolen|collapse|lawsuit|legal")
UP = r"\b(?:rises?|rose|risen|gains?|gained|jump\w*|surg\w+|soar\w*|rall(?:y|ies|ied)|climb\w*|record high|highest|rebound\w*|all-time high)\b"
# what a month was about, in a word or two, taken only from the items that are kept
# about sanctions or another country's money: never why a market moved
NOT = r"sanctions?\b|\blira\b|\bpeso\b|minimum wage|regional currency|trillionaire|\bpenny\b|Russian (?:debt|bank)|investor program"
TOPICS = {"tariffs": r"tariffs?|trade war", "interest rates": r"interest rates?|Federal Reserve|Bank of Israel", "inflation": r"inflation|consumer price", "oil prices": r"oil prices?|crude|\bBrent|OPEC",
    "war": r"\bwars?\b|invasion|ceasefire|missiles?|airstrikes?|military", "banks in trouble": r"bank failure|bank run|bank collapse|collapse of .{0,40}\bbank", "recession fears": r"recession", "jobs": r"layoffs|unemployment|jobs report",
    "AI and chips": r"Nvidia|artificial intelligence|semiconductor|chipmaker", "US government debt": r"debt ceiling|credit rating|national debt|Treasury (?:yields?|bonds?|notes?)", "US shutdown": r"government shutdown", "a crypto hack": r"\bhack|stolen|theft", "a crypto collapse": r"collapse|bankrupt|pausing all withdrawals",
    "crypto rules": r"regulat\w+|\bban(?:s|ned)?\b|legal tender|executive order|lawsuit"}
DOWN = r"\b(?:falls?|fell|fallen|drops?|dropp\w+|plung\w+|plummet\w*|crash\w*|declin\w+|sell-?offs?|slump\w*|tumbl\w+|lowest|worst|loses?|losses|bear market)\b"
# key: name, Yahoo symbol, counted in shekels, words for the news
INDEX = {
    "sp500": ("S&P 500", "^SP500TR", False, US),
    "ndx": ("Nasdaq 100", "QQQ", False, US),
    "world": ("World shares (MSCI World)", "URTH", False, US),
    "ta125": ("Tel Aviv 125", "^TA125.TA", True, IL),
    "btc": ("Bitcoin", "BTC-USD", False, COIN),
}
# coins people hold most, by their price in dollars. The news of crypto is kept once, under btc
COINS = {"eth": ("Ethereum", "ETH-USD"), "xrp": ("XRP", "XRP-USD"), "bnb": ("BNB", "BNB-USD"), "sol": ("Solana", "SOL-USD"), "doge": ("Dogecoin", "DOGE-USD"), "ada": ("Cardano", "ADA-USD"), "trx": ("TRON", "TRX-USD"),
    "link": ("Chainlink", "LINK-USD"), "avax": ("Avalanche", "AVAX-USD"), "xlm": ("Stellar", "XLM-USD"), "bch": ("Bitcoin Cash", "BCH-USD"), "ltc": ("Litecoin", "LTC-USD"), "dot": ("Polkadot", "DOT-USD")}
# funds: key: name, Yahoo symbol, the index it follows or "", flags. h = currency hedged, d = in dollars and listed abroad (else Tel Aviv, in agorot),
# u = no index above but moves with the dollar. Several makers and kinds on purpose, so the list says nothing about anyone
FUNDS = {
    "hrl": ("Harel S&P 500", "HRL-F25.TA", "sp500", ""), "ibi": ("I.B.I. S&P 500", "IBI-F65.TA", "sp500", ""), "ibih": ("I.B.I. S&P 500, hedged", "IBI-F179.TA", "sp500", "h"),
    "ksm": ("KSM S&P 500", "KSM-F80.TA", "sp500", ""), "ksmh": ("KSM S&P 500, hedged", "KSM-F82.TA", "sp500", "h"), "more": ("More S&P 500", "MORE-S1.TA", "sp500", ""), "moreh": ("More S&P 500, hedged", "MORE-S2.TA", "sp500", "h"),
    "mtf": ("MTF S&P 500", "MTF-F23.TA", "sp500", ""), "mtfh": ("MTF S&P 500, hedged", "MTF-F52.TA", "sp500", "h"), "tch": ("Tachlit S&P 500", "TCH-F76.TA", "sp500", ""), "tchh": ("Tachlit S&P 500, hedged", "TCH-F11.TA", "sp500", "h"),
    "moren": ("More Nasdaq 100", "MORE-S3.TA", "ndx", ""), "mtfnh": ("MTF Nasdaq 100, hedged", "MTF-F96.TA", "ndx", "h"),
    "ksmw": ("KSM MSCI World", "KSM-F67.TA", "world", ""), "ksmwh": ("KSM MSCI World, hedged", "KSM-F143.TA", "world", "h"), "tchwh": ("Tachlit MSCI World, hedged", "TCH-F102.TA", "world", "h"),
    "ksm35": ("KSM Tel Aviv 35", "KSM-F59.TA", "", ""), "tchcy": ("Tachlit Cyber Security", "TCH-F63.TA", "", "u"), "hrlen": ("Harel S&P Energy", "HRL-F96.TA", "", "u"),
    "cspx": ("iShares S&P 500 (CSPX)", "CSPX.L", "sp500", "d"), "soxx": ("US chip makers (SOXX)", "SOXX", "", "du"), "hack": ("US cyber security (HACK)", "HACK", "", "du"), "vtv": ("US value shares (VTV)", "VTV", "", "du"), "ewy": ("South Korea (EWY)", "EWY", "", "d"),
}
# the numbers these have on the Tel Aviv exchange, for as many as were found
NUMBER = {"hrl": 1149020, "ibi": 1148162, "ibih": 1200435, "ksm": 1146471, "ksmh": 1146604, "more": 1165810, "moreh": 1165828, "mtf": 1150333, "mtfh": 1150572, "tch": 1144385, "tchh": 1143817, "ksm35": 1146570, "ksmw": 1145804, "ksmwh": 1147073, "tchwh": 1143866}
FXNEWS = IL
KEEP, BACK = 4, 72  # news items a month, months of news
MONTHS = "January February March April May June July August September October November December".split()

BOT = "market-figures-bot/1.0 (one small run a month)"
def get(url, ua="Mozilla/5.0", data=None):
    for wait in (6, 20, 60, 0):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, data and json.dumps(data).encode(), {"User-Agent": ua, **({"Content-Type": "application/json"} if data else {})}), timeout=40) as r: return r.read().decode("utf8", "replace")
        except Exception as e:
            err = e; after = getattr(e, "headers", None) and e.headers.get("retry-after") or ""; time.sleep(max(wait, min(int(after), 300)) if after.isdigit() else wait)
    raise err

def yahoo(sym):
    """{day: close with dividends}, in the exchange's own days"""
    p1 = int(dt.datetime(2015, 11, 1, tzinfo=dt.timezone.utc).timestamp())
    q = json.loads(get(f"https://query1.finance.yahoo.com/v8/finance/chart/{urllib.parse.quote(sym)}?period1={p1}&period2={int(time.time())}&interval=1d&events=div"))["chart"]["result"][0]
    off, ind = q["meta"].get("gmtoffset", 0), q["indicators"]
    v = (ind.get("adjclose") or [{}])[0].get("adjclose") or ind["quote"][0]["close"]
    return {dt.datetime.fromtimestamp(t + off, dt.timezone.utc).date().isoformat(): x for t, x in zip(q["timestamp"], v) if x}

def boi():
    """the Bank of Israel's representative rate, the one brokers and funds in Israel count with"""
    rows = list(csv.DictReader(io.StringIO(get("https://edge.boi.gov.il/FusionEdgeServer/sdmx/v2/data/dataflow/BOI.STATISTICS/EXR/1.0/RER_USD_ILS?startperiod=2015-11-01&format=csv"))))
    return {r["TIME_PERIOD"]: float(r["OBS_VALUE"]) for r in rows if r["OBS_VALUE"]}

def inflation():
    """{month: US inflation over twelve months}, under the month it was published in, which is the one after. From the Bureau of Labor Statistics, whose
    terms ask for the sentence the app shows next to it. A month that was never published leaves a gap"""
    y = dt.date.today().year; j = json.loads(get("https://api.bls.gov/publicAPI/v1/timeseries/data/", BOT, {"seriesid": ["CUUR0000SA0"], "startyear": str(y - 8), "endyear": str(y)}))
    if j["status"] != "REQUEST_SUCCEEDED": raise ValueError(j.get("message"))
    v = {(int(d["year"]), int(d["period"][1:])): float(d["value"]) for d in j["Results"]["series"][0]["data"] if d["period"] < "M13" and re.fullmatch(r"[\d.]+", d["value"])}
    return {f"{a + b // 12}-{b % 12 + 1:02d}": round((x / v[a - 1, b] - 1) * 100, 1) for (a, b), x in sorted(v.items()) if (a - 1, b) in v}

def fed():
    """{month: the top of the US central bank's target range at its end}, from the table of changes on the Federal Reserve Board's own page"""
    year, rows = None, []
    for tag, x in re.findall(r"<(h\d|p|tr)\b[^>]*>(.*?)</\1>", get("https://www.federalreserve.gov/monetarypolicy/openmarket.htm", BOT), re.S):
        cells = [" ".join(re.sub(r"<[^>]+>", " ", c).split()) for c in (re.findall(r"<t[hd]\b[^>]*>(.*?)</t[hd]>", x, re.S) if tag == "tr" else [x])]
        if tag != "tr":
            if re.fullmatch(r"(?:19|20)\d\d", cells[0]): year = int(cells[0])
            continue
        d, l = re.match(r"([A-Z][a-z]+) (\d+)", cells[0]) if cells else None, re.search(r"([\d.]+)$", cells[-1]) if cells else None
        if year and d and l and d[1] in MONTHS: rows.append((f"{year}-{MONTHS.index(d[1]) + 1:02d}-{int(d[2]):02d}", float(l[1])))
    rows = sorted(x for x in rows if x[0] >= "2015-12")
    if len(rows) < 25 or max(x for _, x in rows) > 15: raise ValueError("the table looks different")
    out, m, now = {}, START, dt.date.today().isoformat()[:7]
    while m < now: out[m] = [x for d, x in rows if d[:7] <= m][-1]; m = f"{int(m[:4]) + int(m[5:]) // 12}-{int(m[5:]) % 12 + 1:02d}"
    return out

def months(days, scale=True):
    """{month: [last close of the month, last close up to the 21st]}, only months that are over (the 21st alone while a month runs)"""
    today, out, first = dt.date.today().isoformat(), {}, None
    for d in sorted(days):
        m = d[:7]
        if m < START or d >= today: continue
        first = first or days[d]; k = 100 / first if scale else 1; c = out.setdefault(m, [None, None])
        if m < today[:7]: c[0] = round(days[d] * k, 4)
        if d[8:] <= "21" and (m < today[:7] or today[8:] > "21"): c[1] = round(days[d] * k, 4)
    return {m: c for m, c in out.items() if c != [None, None]}

PAGES = {}
def days_of(m):
    """[(day, section, line)] of Wikipedia's Current events for a month: one request, free to reuse with credit (CC BY-SA 4.0)"""
    if m not in PAGES:
        y, n = int(m[:4]), int(m[5:]); last = (dt.date(y + n // 12, n % 12 + 1, 1) - dt.timedelta(1)).day; time.sleep(1)
        q = urllib.parse.urlencode({"action": "query", "prop": "revisions", "rvprop": "content", "rvslots": "main", "format": "json", "formatversion": 2, "titles": "|".join(f"Portal:Current events/{y} {MONTHS[n - 1]} {d}" for d in range(1, last + 1))})
        out = []
        for pg in json.loads(get("https://en.wikipedia.org/w/api.php?" + q, BOT))["query"]["pages"]:
            if "revisions" not in pg: continue
            day, sec = f"{m}-{int(pg['title'].split()[-1]):02d}", ""
            for line in pg["revisions"][0]["slots"]["main"]["content"].splitlines():
                h = re.match(r"\s*(?:'''|;)\s*([^'*\[]+?)\s*(?:'''|$)", line)
                if h: sec = h[1]
                elif line.lstrip().startswith("*") and "[http" in line: out.append((day, sec, line))
        PAGES[m] = sorted(out, key=lambda x: x[0])
    return PAGES[m]

def plain(line):
    """wiki text to (words, address of the first source, its name)"""
    t = re.sub(r"<ref.*?(?:/>|</ref>)|<!--.*?-->|\{\{[^{}]*\}\}", "", line); src = re.search(r"\[(https://\S+)\s+([^\]]*)\]", t)
    t = re.sub(r"\[https?://[^\]]*\]", "", t); t = re.sub(r"\[\[(?:[^|\]]*\|)?([^\]]*)\]\]", r"\1", t); t = " ".join(re.sub(r"'{2,}|^[*\s]+|<[^>]+>", "", t).split())
    return (t, src[1], re.sub(r"''+|[()]", "", src[2]).strip()) if src else (t, "", "")

def news(words, m, p=0):
    """what happened that month and has to do with this market: the strongest matches, at most two a week. p = what the market did, so that a rise is told by rises"""
    strong, weak, with_ = words; found, seen = [], set()
    for day, sec, line in days_of(m):
        t, u, who = plain(line)
        if not u or len(t) < 30 or u in seen or re.search(NOT, t, re.I): continue
        seen.add(u)
        hits = lambda w: len({x.lower() for x in re.findall(w, t, re.I)})
        biz = "conom" in sec or "usiness" in sec; score = 3 * hits(strong) + (hits(weak) if biz and hits(with_) else 0)
        if score and abs(p) >= .01 and re.search(DOWN if p < 0 else UP, t, re.I): score += 2
        if score: found.append((-score, day, t, u, who))
    per, out = {}, []
    for sc, day, t, u, who in sorted(found):
        w = min(3, (int(day[8:]) - 1) // 7)
        if per.get(w, 0) >= 2: continue
        per[w] = per.get(w, 0) + 1; out.append({"t": t if len(t) <= 260 else t[:260].rsplit(" ", 1)[0] + "…", "u": u, "s": who or urllib.parse.urlparse(u).hostname.replace("www.", ""), "d": day})
        if len(out) == KEEP: break
    return sorted(out, key=lambda x: x["d"])

def main():
    old = json.load(open(OUT, encoding="utf8")) if os.path.exists(OUT) else {}
    new = {"at": old.get("at", ""), "fx": old.get("fx", {}), "i": dict(old.get("i", {})), "x": old.get("x", {}), "news": old.get("news", {})}; bad = []
    try: new["fx"] = months(boi(), False)
    except Exception as e: bad.append(f"dollar rate: {e}")
    for k, (name, sym, ils, _) in INDEX.items():
        if k == "btc": continue  # with the coins
        try: new["i"][k] = {"n": name, **({"ils": 1} if ils else {}), "m": months(yahoo(sym))}
        except Exception as e: bad.append(f"{name}: {e}")
    for k, (name, sym) in {"btc": INDEX["btc"][:2], **COINS}.items():  # c: a coin, p: the price of one in dollars when the series stood at 100
        try: days = yahoo(sym); new["i"][k] = {"n": name, "c": 1, "p": float(f"{days[min(d for d in days if d[:7] >= START)]:.7g}"), "m": months(days)}
        except Exception as e: bad.append(f"{name}: {e}")
    for k, (name, sym, of, fl) in FUNDS.items():
        try:
            days = yahoo(sym); ms = months(days); d0 = min(d for d in days if d[:7] >= START)
            ends = [ms[m][0] for m in sorted(ms) if ms[m][0]]
            if any(not .6 < b / a < 1.6 for a, b in zip(ends, ends[1:])): raise ValueError("a jump that can't be right, such as a split")
            abroad = "d" in fl  # p: the price of one unit when the series stood at 100, in shekels, or in dollars for a fund abroad
            new["i"][k] = {"n": name, **({"ab": 1} if abroad else {"ils": 1}), **({"of": of} if of else {}), **({"hg": 1} if "h" in fl else {}), **({"us": 1} if "u" in fl else {}), **({"no": NUMBER[k]} if k in NUMBER else {}), "p": round(days[d0] / (1 if abroad else 100), 4), "m": ms}
        except Exception as e: bad.append(f"{name}: {e}")
    for k, sym in (("tnx", "^TNX"), ("oil", "CL=F")):  # the US 10-year interest rate and the price of oil: what else moved that month
        try: new["x"][k] = {m: c[0] for m, c in months(yahoo(sym), False).items() if c[0]}
        except Exception as e: bad.append(f"{k}: {e}")
    for k, f in (("cpi", inflation), ("fed", fed)):
        try: new["x"][k] = {**new["x"].get(k, {}), **f()}
        except Exception as e: bad.append(f"{k}: {e}")
    # shares outside Israel share one list, under sp500
    todo = [(k, INDEX[k][3], new["i"][k]["m"]) for k in ("sp500", "ta125", "btc") if k in new["i"]] + [("fx", FXNEWS, new["fx"])]; new["news"] = {k: v for k, v in new["news"].items() if k in ("sp500", "ta125", "btc", "fx")}
    for k, words, ms in todo:
        ends = sorted(m for m in ms if ms[m][0]); box = new["news"].setdefault(k, {})
        for a, b in list(zip(ends, ends[1:]))[-BACK:]:
            if "w" in box.get(b, {}) and (box[b]["l"] or b < ends[-1]): continue  # an empty month is looked at again only while it is the last one
            p = ms[b][0] / ms[a][0] - 1
            try: l = news(words, b, p)
            except Exception as e: bad.append(f"news {k} {b}: {e}"); continue
            text = [x["t"] for x in l]; hot = {t: sum(bool(re.search(w, x, re.I)) for x in text) for t, w in TOPICS.items() if (k == "btc" or "crypto" not in t) and (k == "sp500" or not t.startswith("US "))}
            box[b] = {"p": round(p, 4), "w": [t for t in sorted(hot, key=lambda t: -hot[t]) if hot[t]][:2], "l": l}
        new["news"][k] = dict(sorted(box.items()))
    new["i"] = {k: new["i"][k] for k in [*INDEX, *COINS, *FUNDS] if k in new["i"]}
    if {k: v for k, v in new.items() if k != "at"} != {k: v for k, v in old.items() if k != "at"}:
        new["at"] = dt.date.today().isoformat(); json.dump(new, open(OUT, "w", encoding="utf8"), ensure_ascii=False, separators=(",", ":")); print("updated")
    else: print("nothing new")
    for b in bad: print("FAILED", b)
    if bad and not new["i"].get("sp500"): sys.exit(1)

if __name__ == "__main__": main()
