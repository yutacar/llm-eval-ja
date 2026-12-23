"""第5回: 難問（E1 資料の突き合わせ / E2 多条件の指示 / E3 手順の長い推論）

A1〜A8 で満点に近いモデルどうしの差を見るための課題。E1 と E3 の問題は乱数の種を固定して作り、正解はプログラムで計算する。
"""
import datetime, itertools, random, re, unicodedata

MONTHS = [4, 5, 6, 7, 8, 9]


# ================================================================ E1 資料の突き合わせ
REGIONS = ["青葉", "港南", "緑川", "若松", "白浜", "朝日", "桜台", "離島"]
PRICE = {"A": 82, "B": 75, "C": 64}


def build_e1():
    """(資料, [(id, 質問, 正解, 種類)])。資料3の通知は、取り消しや再訂正を含む。"""
    rnd = random.Random(20261223)
    pre, mid = ["", "北", "南", "東", "西", "新", "上", "下", "大", "小"], ["浜", "川", "山", "田", "原", "沢", "島", "崎", "谷", "岡", "松", "竹", "藤", "森", "橋", "宮", "倉", "塚", "坂", "井", "関", "寺", "窪", "淵"]
    names = [p + a + b for p in pre for a, b in (("石", m) for m in mid)]
    rnd.shuffle(names)
    ids = [f"K{i:03d}" for i in range(1, 241)]
    base = {k: {"name": n, "region": rnd.choice(REGIONS), "cls": rnd.choice("ABC"), "cap": rnd.randrange(8, 60)} for k, n in zip(ids, names)}
    ship = {k: {m: rnd.randrange(90, 420) for m in MONTHS} for k in ids}

    pick = rnd.sample(ids, 40)
    ev = []            # (種類, 内容)
    def fix(k, m, v): ev.append(("fix", k, m, v))
    def cls(k, m, c): ev.append(("cls", k, m, c))
    def reg(k, m, r): ev.append(("reg", k, m, r))
    other = lambda k, key, xs: rnd.choice([x for x in xs if x != base[k][key]])
    for i in range(8): fix(pick[i], rnd.choice(MONTHS), rnd.randrange(90, 420))
    for i in range(8, 15): cls(pick[i], rnd.choice([6, 7, 8]), other(pick[i], "cls", "ABC"))
    for i in range(15, 22): reg(pick[i], rnd.choice([6, 7, 8]), other(pick[i], "region", REGIONS))
    rnd.shuffle(ev)
    f0 = [i for i, e in enumerate(ev) if e[0] == "fix"]
    c0 = [i for i, e in enumerate(ev) if e[0] == "cls"]
    r0 = [i for i, e in enumerate(ev) if e[0] == "reg"]
    _, k2, m2, _ = ev[f0[0]]
    ev.append(("fix", k2, m2, rnd.randrange(90, 420)))                  # 同じ所をもう一度訂正
    n_c1 = len(ev); ev.append(("cancel", f0[1]))
    ev.append(("cancel", c0[1]))
    ev.append(("cancel", r0[1]))
    ev.append(("cancel", n_c1))                                          # 取り消しの取り消し（f0[1] は有効に戻る）
    _, k3, _, _ = ev[c0[2]]
    ev.append(("fix", k3, 9, rnd.randrange(300, 420)))
    n_c2 = len(ev); ev.append(("cancel", f0[2]))

    alive = [True] * len(ev)
    for i in range(len(ev) - 1, -1, -1):                                 # 後ろの取り消しから順に、効くかどうかを決める
        if ev[i][0] == "cancel" and alive[i]:
            alive[ev[i][1]] = False
    cell = {k: dict(v) for k, v in ship.items()}
    c_of = {k: {m: base[k]["cls"] for m in MONTHS} for k in ids}
    r_of = {k: {m: base[k]["region"] for m in MONTHS} for k in ids}
    for e, ok in zip(ev, alive):
        if not ok or e[0] == "cancel":
            continue
        _, k, m, v = e
        if e[0] == "fix":
            cell[k][m] = v
        else:
            for x in MONTHS:
                if x >= m:
                    (c_of if e[0] == "cls" else r_of)[k][x] = v

    def fee(k, m):
        n = cell[k][m]
        yen = n * (PRICE[c_of[k][m]] + (12 if r_of[k][m] == "離島" else 0))
        return yen * 92 // 100 if n >= 300 else yen

    txt = []
    for i, e in enumerate(ev, 1):
        if e[0] == "fix": s = f"資料2の {e[1]} の{e[2]}月の出荷数を {e[3]} に訂正する。"
        elif e[0] == "cls": s = f"{e[1]} の区分を、{e[2]}月分から {e[3]} に変更する。"
        elif e[0] == "reg": s = f"{e[1]} の地域を、{e[2]}月分から「{e[3]}」に変更する。"
        else: s = f"第{e[1] + 1}号を取り消す。"
        txt.append(f"第{i}号: {s}")
    doc = "\n".join([
        "【資料1 拠点台帳（4月1日時点）】", "番号 / 拠点名 / 地域 / 区分 / 定員",
        *(f"{k} / {b['name']} / {b['region']} / {b['cls']} / {b['cap']}" for k, b in base.items()), "",
        "【資料2 月別の出荷数（件）】", "番号: 4月, 5月, 6月, 7月, 8月, 9月",
        *(f"{k}: " + ", ".join(str(ship[k][m]) for m in MONTHS) for k in ids), "",
        "【資料3 変更通知】",
        "・通知は番号の順に適用する。同じ拠点の同じ月の出荷数を複数の通知が訂正しているときは、番号の大きいほうを使う",
        "・「第n号を取り消す」とあるとき、第n号は最初から無かったものとして扱う。取り消しの通知そのものが取り消されたときは、元の通知が有効に戻る",
        "・「m月分から」の変更は、m月とそれより後の月に適用する。それより前の月は元のまま", *txt, "",
        "【資料4 月額料金の計算】",
        "・出荷数1件あたりの単価は、その月の区分が A なら 82円、B なら 75円、C なら 64円",
        "・その月の地域が「離島」の拠点は、単価に 12円を足す",
        "・その月の出荷数が 300件以上の拠点は、その月の料金の全体を 8% 引きにする（1円未満は切り捨て）"])

    qs = []
    def add(q, a, kind="num"): qs.append((f"q{len(qs) + 1}", q, a, kind))
    nm = lambda k: f"拠点名が「{base[k]['name']}」の拠点"
    F = lambda i: ev[f0[i]]
    add(f"{F(0)[1]} の{F(0)[2]}月の、通知を反映した出荷数は何件ですか。", cell[F(0)[1]][F(0)[2]])
    add(f"{F(1)[1]} の{F(1)[2]}月の、通知を反映した出荷数は何件ですか。", cell[F(1)[1]][F(1)[2]])
    add(f"{F(2)[1]} の{F(2)[2]}月の、通知を反映した出荷数は何件ですか。", cell[F(2)[1]][F(2)[2]])
    add(f"{ev[c0[1]][1]} の9月の区分は何ですか。", c_of[ev[c0[1]][1]][9], "text")
    add(f"{nm(k3)}の、9月の月額料金は何円ですか。", fee(k3, 9))
    k = ev[r0[0]][1]
    add(f"{nm(k)}の、4月から9月までの月額料金の合計は何円ですか。", sum(fee(k, m) for m in MONTHS))
    k = next(x for x in ids if r_of[x][8] == "離島" and cell[x][8] >= 300 and x not in pick)
    add(f"{nm(k)}の、8月の月額料金は何円ですか。", fee(k, 8))
    add("有効な通知（取り消しの通知そのものと、取り消された通知を除いたもの）は、何件ありますか。", sum(1 for e, ok in zip(ev, alive) if ok and e[0] != "cancel"))
    r = ev[r0[2]][3]
    group = lambda r, c, m: [x for x in ids if r_of[x][m] == r and c_of[x][m] == c]
    add(f"9月の時点で、地域が「{r}」で区分が A の拠点は、いくつありますか。", len(group(r, "A", 9)))
    c = min("ABC", key=lambda c: (abs(len(group(r, c, 9)) - 9), c))
    add(f"9月の時点で、地域が「{r}」で区分が {c} の拠点の、9月の出荷数の合計は何件ですか。", sum(cell[x][9] for x in group(r, c, 9)))
    r2 = ev[c0[0]][1]; r2n, c2n = r_of[r2][9], c_of[r2][9]
    g = group(r2n, c2n, 9)
    add(f"9月の時点で、地域が「{r2n}」で区分が {c2n} の拠点のうち、9月の出荷数が最も多い拠点の番号は何ですか。", max(g, key=lambda x: cell[x][9]), "text")
    add(f"9月の時点で、地域が「{r2n}」で区分が {c2n} の拠点のうち、4月から9月までの出荷数の合計が最も少ない拠点の番号は何ですか。", min(g, key=lambda x: sum(cell[x].values())), "text")
    add(f"9月の時点で、地域が「離島」で、9月の出荷数が 300件以上の拠点は、いくつありますか。", sum(1 for x in ids if r_of[x][9] == "離島" and cell[x][9] >= 300))
    a, b = ev[r0[1]][1], ev[c0[3]][1]
    add(f"{a} と {b} の9月の月額料金の差は何円ですか（大きいほうから小さいほうを引いた額）。", abs(fee(a, 9) - fee(b, 9)))
    add(f"定員が最も多い拠点と同じ定員の拠点は、その拠点を含めていくつありますか。", sum(1 for x in ids if base[x]["cap"] == max(v["cap"] for v in base.values())))
    mv = [x for x in ids if len(set(r_of[x].values())) > 1]
    add("4月から9月の間に、地域が実際に変わった拠点は、いくつありますか。", len(mv))
    mv_c = [x for x in ids if len(set(c_of[x].values())) > 1]
    add("4月から9月の間に、区分が実際に変わった拠点のうち、9月の出荷数が最も多い拠点の番号は何ですか。", max(mv_c, key=lambda x: cell[x][9]), "text")
    k = ev[c0[4]][1]; m = ev[c0[4]][2]
    add(f"{k} の{m - 1}月と{m}月の月額料金の合計は何円ですか。", fee(k, m - 1) + fee(k, m))
    top = max(ids, key=lambda x: cell[x][9])
    add("9月の出荷数が 415件以上の拠点は、いくつありますか。", sum(1 for x in ids if cell[x][9] >= 415))
    add(f"{base[mv[0]]['region']}から別の地域に変わった {mv[0]} の、9月の地域はどこですか。", r_of[mv[0]][9], "text")
    # 同点で答えが2つになる質問が無いこと
    assert sum(cell[x][9] == max(cell[y][9] for y in g) for x in g) == 1 and len(g) >= 4
    tot = [sum(cell[x].values()) for x in g]
    assert tot.count(min(tot)) == 1 and sum(cell[x][9] == max(cell[y][9] for y in mv_c) for x in mv_c) == 1 and top
    return doc, qs


def e1_prompt(doc, qs):
    ql = "\n".join(f"{k}: {t}" for k, t, _, _ in qs)
    keys = ", ".join(f'"{k}": "..."' for k, *_ in qs)
    return (f"次の4つの資料を読んで、あとの質問に答えてください。資料に書かれていることだけを使い、出荷数・区分・地域は、資料3の通知を反映したもので答えること。\n\n"
            f"=== 資料ここから ===\n{doc}\n=== 資料ここまで ===\n\n【質問】\n{ql}\n\n"
            f"答えは次の JSON だけを出力してください（説明は不要）。数は単位を付けずに数字だけ、拠点は K001 のような番号で書くこと。\n{{{keys}}}")


# ================================================================ E2 多条件の指示（全部の条件を守れたら1点）
def _lines(t): return [l.strip() for l in t.strip().splitlines() if l.strip()]
def _sent(t): return re.findall(r"[^。]+。", re.sub(r"\s", "", t))
def _ints(t): return [int(x) for x in re.findall(r"-?\d+", t)]


def c1(t):
    s = _sent(t); flat = re.sub(r"\s", "", t)
    return {"5文": len(s) == 5 and flat.endswith("。"), "各文20〜30字": all(20 <= len(x) <= 30 for x in s), "各文に読点1つ": all(x.count("、") == 1 for x in s),
            "1文目は「朝」で始まる": flat.startswith("朝"), "3文目に「7」": len(s) > 2 and "7" in s[2] and flat.count("7") == s[2].count("7"),
            "カタカナなし": not re.search(r"[ァ-ヶー]", flat), "「とても」なし": "とても" not in flat, "5文目に「夜」": len(s) > 4 and "夜" in s[4]}


def c2(t):
    l = _lines(t)
    return {"6行": len(l) == 6, "頭文字があいうえおか": [x[0] for x in l] == list("あいうえおか"), "各行ちょうど12字": all(len(x) == 12 for x in l),
            "句読点なし": not re.search(r"[、。,.]", t), "行末の字がすべて違う": len({x[-1] for x in l}) == len(l), "4行目に「海」": len(l) > 3 and "海" in l[3] and t.count("海") == 1}


def c3(t):
    import json
    try: d = json.loads(t.strip())
    except Exception: return {"JSON だけ": False}
    it = d.get("items") if isinstance(d, dict) else None
    if not isinstance(it, list) or not all(isinstance(x, dict) and list(x) == ["name", "price"] and isinstance(x["name"], str) and isinstance(x["price"], int) for x in it):
        return {"形": False}
    p, n = [x["price"] for x in it], [x["name"] for x in it]
    return {"キーは items と total だけ": list(d) == ["items", "total"], "7品": len(it) == 7, "合計3000": sum(p) == 3000 and d.get("total") == 3000, "30の倍数": all(x % 30 == 0 and x > 0 for x in p),
            "値段は小さい順で同じ値なし": all(a < b for a, b in zip(p, p[1:])), "名前はひらがな3〜5字": all(re.fullmatch(r"[ぁ-んー]{3,5}", x) for x in n), "名前の1字目がすべて違う": len({x[0] for x in n}) == len(n)}


def c4(t):
    l = _lines(t); rows = [[c.strip() for c in x.strip("|").split("|")] for x in l if x.startswith("|")]
    if len(rows) < 3: return {"表": False}
    body = rows[2:]
    try: v = [[int(x.replace(",", "")) for x in r[1:4]] for r in body]
    except (ValueError, IndexError): return {"数字": False}
    prime = lambda n: n > 1 and all(n % i for i in range(2, int(n ** .5) + 1))
    g = re.fullmatch(r"総計[:：]\s*([\d,]+)", l[-1])
    return {"見出し": rows[0] == ["品名", "数量", "単価", "小計"], "5行": len(body) == 5, "品名はカタカナ": all(re.fullmatch(r"[ァ-ヶー]+", r[0]) for r in body), "数量は違う素数": all(prime(x[0]) for x in v) and len({x[0] for x in v}) == len(v),
            "小計が正しい": all(a * b == c for a, b, c in v), "総計が正しく10000〜12000": bool(g) and int(g[1].replace(",", "")) == sum(x[2] for x in v) and 10000 <= sum(x[2] for x in v) <= 12000, "表と総計だけ": len(l) == len(rows) + 1}


def c5(t):
    l = _lines(t); b = [re.sub(r"^・\s*", "", x) for x in l]
    return {"8項目": len(l) == 8 and all(x.startswith("・") for x in l), "奇数番目は「る」で終わる": all(x.endswith("る") for x in b[0::2]), "偶数番目は「た」で終わる": all(x.endswith("た") for x in b[1::2]),
            "各10〜16字": all(10 <= len(x) <= 16 for x in b), "「雨」はちょうど3項目": sum("雨" in x for x in b) == 3, "数字と句読点なし": not re.search(r"[\d、。]", unicodedata.normalize("NFKC", t))}


def c6(t):
    f = re.sub(r"\s", "", t); w = ["駅", "傘", "手紙", "灯台"]; pos = [f.find(x) for x in w]
    return {"ちょうど100字": len(f) == 100, "語が順番どおり": -1 not in pos and pos == sorted(pos), "各語1回": all(f.count(x) == 1 for x in w), "句点3つ": f.count("。") == 3, "読点なし": "、" not in f, "「光。」で終わる": f.endswith("光。")}


def c7(t):
    s = _sent(t); f = re.sub(r"\s", "", t)
    return {"4文": len(s) == 4 and f.endswith("。"), "春夏秋冬を順に1つずつ": len(s) == 4 and all(k in x and f.count(k) == 1 for k, x in zip("春夏秋冬", s)), "「い」なし": "い" not in f, "「の」なし": "の" not in f, "全体で60〜90字": 60 <= len(f) <= 90}


def c8(t):
    l = _lines(t); v = _ints(unicodedata.normalize("NFKC", l[0] if l else ""))   # 数の条件は1行目だけで見る
    return {"1行だけ": len(l) == 1 and bool(re.fullmatch(r"\d+(, ?\d+)*", l[0])), "10個": len(v) == 10, "小さい順で同じ数なし": all(a < b for a, b in zip(v, v[1:])), "最初3・最後60": v[:1] == [3] and v[-1:] == [60],
            "合計300": sum(v) == 300, "奇数は4個": sum(x % 2 for x in v) == 4, "5の倍数は2個": sum(x % 5 == 0 for x in v) == 2}


E2 = [
    ("m1", "ある一日についての文章を書いてください。条件: (1)ちょうど5文で、どの文も「。」で終える (2)どの文も、句読点を含めて20字以上30字以下 (3)どの文にも読点「、」をちょうど1つ入れる (4)1文目は「朝」という字で始める (5)3文目に半角数字の「7」を入れ、ほかの文には入れない (6)カタカナを使わない (7)「とても」を使わない (8)5文目に「夜」という字を入れる。文章だけを出力してください。", c1),
    ("m2", "6行の詩を書いてください。条件: (1)各行の1字目を、上から順に「あ」「い」「う」「え」「お」「か」にする (2)どの行も、ちょうど12字 (3)句読点を使わない (4)行の最後の字は、6行ともすべて違う字にする (5)「海」という字を、4行目に1回だけ使い、ほかの行では使わない。詩だけを出力してください。", c2),
    ("m3", "架空の駄菓子屋の品書きを JSON で作ってください。条件: (1)最上位のキーは items と total の2つだけで、この順番 (2)items は7品の配列で、各要素のキーは name と price だけ、この順番 (3)price は整数で、すべて30の倍数 (4)price は小さい順に並べ、同じ値を使わない (5)price の合計はちょうど3000で、total にもその値を入れる (6)name はひらがなだけで3〜5字 (7)name の1字目は、7品すべて違う字にする。JSON だけを、``` などの飾りを付けずに出力してください。", c3),
    ("m4", "架空の注文書を Markdown の表で作ってください。条件: (1)列は「品名」「数量」「単価」「小計」の4つで、この順番 (2)見出しのほかに、ちょうど5行 (3)品名はカタカナだけ (4)数量はすべて素数で、同じ数を使わない (5)小計は数量×単価 (6)表の次の行に「総計: 」に続けて小計の合計を書く (7)総計は10000以上12000以下。数字に単位は付けないでください。表と総計の行だけを出力してください。", c4),
    ("m5", "旅の記録を箇条書きで書いてください。条件: (1)ちょうど8項目で、各行を「・」で始める (2)1・3・5・7番目の項目は「る」で終える (3)2・4・6・8番目の項目は「た」で終える (4)どの項目も、「・」を除いて10字以上16字以下 (5)「雨」という字を、ちょうど3つの項目に入れる (6)数字と句読点を使わない。箇条書きだけを出力してください。", c5),
    ("m6", "短い物語を書いてください。条件: (1)句点を含めて、ちょうど100字 (2)「駅」「傘」「手紙」「灯台」を、この順番で1回ずつ使う (3)句点「。」はちょうど3つ (4)読点「、」を使わない (5)最後は「光。」で終える。物語だけを出力してください。", c6),
    ("m7", "四季を紹介する文章を書いてください。条件: (1)ちょうど4文で、どの文も「。」で終える (2)1文目に「春」、2文目に「夏」、3文目に「秋」、4文目に「冬」という字を1回ずつ入れ、ほかの文には入れない (3)ひらがなの「い」を一度も使わない (4)ひらがなの「の」を一度も使わない (5)全体で、句読点を含めて60字以上90字以下。文章だけを出力してください。", c7),
    ("m8", "次の条件をすべて満たす10個の正の整数を答えてください。条件: (1)小さい順に並べ、同じ数を使わない (2)最初の数は3、最後の数は60 (3)合計はちょうど300 (4)奇数はちょうど4個 (5)5の倍数はちょうど2個（60 を含む）。半角のカンマ区切りで、1行だけ出力してください。", c8),
]
# 全部の条件を満たせることの確認用（採点の試験に使う。モデルには見せない）
E2_OK = {
    "m1": "朝の空気が冷たく、私は窓を開けて深く息を吸った。昼前に市場へ出かけ、旬の野菜と魚を買い込んだ。帰り道で、友人から手紙が7通も届いたと聞いた。夕方は庭に水をまき、咲き始めた花を静かに眺めた。夜になると雨が降り、屋根を打つ音を聞きながら眠った。",
    "m2": "あさやけの空に鳥が飛ぶよ\nいつもの道を歩いて行く朝\nうたいながら坂道をのぼる\nえきの向こうに海が見えた\nおだやかな風がほほを通り\nかえり道は夕日に染まる丘",
    "m3": '{"items": [{"name": "あめだま", "price": 90}, {"name": "きなこ", "price": 180}, {"name": "せんべい", "price": 300}, {"name": "ようかん", "price": 420}, {"name": "だいふく", "price": 510}, {"name": "もなか", "price": 600}, {"name": "かすてら", "price": 900}], "total": 3000}',
    "m4": "| 品名 | 数量 | 単価 | 小計 |\n|---|---|---|---|\n| ノート | 2 | 1000 | 2000 |\n| ペン | 3 | 700 | 2100 |\n| ハサミ | 5 | 400 | 2000 |\n| テープ | 7 | 300 | 2100 |\n| ファイル | 11 | 200 | 2200 |\n総計: 10400",
    "m5": "・朝の電車で北の町へ出かける\n・駅を出ると小雨が降っていた\n・古い茶屋で温かい茶を求める\n・店の人が近道を教えてくれた\n・雨の石段をゆっくりと登る\n・寺の庭で静かな時を過ごした\n・雨上がりの空に虹がかかる\n・帰りの車窓から夕焼けを見た",
    "m6": "駅で雨宿りをしていた少女に老人が古い傘を差し出した。中には色あせた手紙が一通挟まれており亡き船乗りの祖父の名が記されていた。二人は坂を上り岬の灯台へ向かい雲の切れ間から海を照らす一筋のまぶしい朝の光。",
    "m7": "春は桜が咲き、鳥が空を舞う。夏は海辺で波と遊び、花火を見上げる。秋は山が赤く染まり、栗や柿が実る。冬は雪が降り、鍋を囲んで体を温める。",
    "m8": "3, 11, 21, 27, 28, 32, 36, 40, 42, 60",
}


# ================================================================ E3 手順の長い推論
def _order(rnd, names):
    n = len(names); perm = list(range(n)); rnd.shuffle(perm); pos = {names[p]: i + 1 for i, p in enumerate(perm)}
    allp = [dict(zip(names, p)) for p in itertools.permutations(range(1, n + 1))]
    cons = []
    while len(allp) > 1:
        a, b = rnd.sample(names, 2); d = pos[a] - pos[b]; k = rnd.randrange(5)
        if k == 0: c = (f"{a}は{b}より{'後' if d > 0 else '前'}の日", lambda q, a=a, b=b, s=d > 0: (q[a] > q[b]) == s)
        elif k == 1 and abs(d) >= 2: c = (f"{a}と{b}の当番の間には、ちょうど{abs(d) - 1}人いる", lambda q, a=a, b=b, g=abs(d): abs(q[a] - q[b]) == g)
        elif k == 2: c = (f"{a}の当番は{'奇数' if pos[a] % 2 else '偶数'}日目", lambda q, a=a, r=pos[a] % 2: q[a] % 2 == r)
        elif k == 3 and abs(d) >= 2: c = (f"{a}と{b}は続いた日ではない", lambda q, a=a, b=b: abs(q[a] - q[b]) != 1)
        else:
            x = rnd.choice([i for i in range(1, n + 1) if i != pos[a]]); c = (f"{a}は{x}日目ではない", lambda q, a=a, x=x: q[a] != x)
        nxt = [q for q in allp if c[1](q)]
        if len(nxt) < len(allp): cons.append(c); allp = nxt
    full = [dict(zip(names, p)) for p in itertools.permutations(range(1, n + 1))]
    for c in list(cons):                                                # 無くても答えが決まる条件は省く
        rest = [x for x in cons if x is not c]
        if sum(all(f(q) for _, f in rest) for q in full) == 1: cons = rest
    rnd.shuffle(cons)
    ans = sorted(names, key=lambda x: pos[x])
    q = (f"{'、'.join(names)}の{n}人が、1日目から{n}日目まで、1日に1人ずつ当番をします。\n" + "\n".join(f"・{c}" for c, _ in cons)
         + "\n1日目から順に、当番の人の名前を「、」で区切って答えてください。")
    return q, ans, "list"


def _machine(rnd, reps):
    x, y, z = rnd.randrange(5, 30), rnd.randrange(5, 60), rnd.randrange(1, 9); s = (x, y, z)
    for _ in range(reps):
        x = x // 2 if x % 2 == 0 else 3 * x + 1
        y += x
        if y >= 100: y -= 97; z += 1
        if z > x: x, z = z, x
    q = (f"3つの数 X={s[0]}、Y={s[1]}、Z={s[2]} から始めて、次の(1)〜(4)を、この順番で{reps}回くり返します。どの手順も、その時点の最新の値を使います。\n"
         "(1) X が偶数なら X を半分にする。奇数なら X を3倍して1を足した数にする\n(2) Y に X を足す\n(3) Y が100以上なら、Y から97を引き、Z に1を足す（1回だけ）\n(4) Z が X より大きければ、X と Z の値を入れ替える\n"
         "最後の X、Y、Z を、この順番で「、」で区切って答えてください。")
    return q, [str(x), str(y), str(z)], "list"


def _bizday(rnd, n):
    start = datetime.date(2027, 1, 4) + datetime.timedelta(days=rnd.randrange(0, 60))
    hol, d = set(), start
    while len(hol) < 7:
        d2 = start + datetime.timedelta(days=rnd.randrange(3, 85))
        if d2.weekday() < 5: hol.add(d2)
    def work(d):
        if d in hol: return False
        return d.weekday() < 5 or (d.weekday() == 5 and 8 <= d.day <= 14)
    k = 0
    while k < n:
        d += datetime.timedelta(days=1); k += work(d)
    w = "月火水木金土日"; f = lambda d: f"{d.month}月{d.day}日"
    q = (f"ある会社の営業日は、月曜から金曜と、毎月の第2土曜です。ただし、次の日は休みです: {'、'.join(f(h) for h in sorted(hol))}。\n"
         f"2027年{f(start)}（{w[start.weekday()]}曜日）の次の営業日を1日目と数えるとき、{n}日目の営業日は何月何日ですか。2027年はうるう年ではありません。「3月5日」のような形で答えてください。")
    return q, f(d), "date"


def _liars(rnd, names):
    n = len(names)
    while True:
        st = []
        for i in range(n):
            o = [j for j in range(n) if j != i]; k = rnd.randrange(4)
            if k == 0: a = rnd.choice(o); v = rnd.random() < .5; st.append((f"{names[a]}は{'正直者' if v else 'うそつき'}だ", lambda t, a=a, v=v: t[a] == v))
            elif k == 1: a, b = rnd.sample(o, 2); st.append((f"{names[a]}と{names[b]}のうち、うそつきはちょうど1人だ", lambda t, a=a, b=b: t[a] != t[b]))
            elif k == 2: c = rnd.randrange(2, n - 1); st.append((f"うそつきは全部で{c}人以上いる", lambda t, c=c: n - sum(t) >= c))
            else: a, b = rnd.sample(o, 2); st.append((f"{names[a]}と{names[b]}は、2人とも正直者か、2人ともうそつきだ", lambda t, a=a, b=b: t[a] == t[b]))
        sol = [t for t in itertools.product([True, False], repeat=n) if all(t[i] == st[i][1](t) for i in range(n))]
        if len(sol) == 1 and 3 <= n - sum(sol[0]) <= n - 2 and len({s for s, _ in st}) == n: break
    q = (f"{'、'.join(names)}の{n}人は、それぞれ「いつも本当のことを言う正直者」か「いつもうそを言ううそつき」のどちらかです。\n"
         + "\n".join(f"{a}「{s}」" for a, (s, _) in zip(names, st)) + "\nうそつきの人の名前を、すべて「、」で区切って答えてください。")
    return q, [a for a, t in zip(names, sol[0]) if not t], "set"


def _robot(rnd, n):
    walls = set()
    while len(walls) < 9:
        w = (rnd.randrange(1, 9), rnd.randrange(1, 9))
        if w != (1, 1): walls.add(w)
    cmd = "".join(rnd.choice("FFFRL") for _ in range(n)); x, y, d = 1, 1, 0; D = [(0, 1), (1, 0), (0, -1), (-1, 0)]
    for c in cmd:
        if c == "F":
            nx, ny = x + D[d][0], y + D[d][1]
            if 1 <= nx <= 8 and 1 <= ny <= 8 and (nx, ny) not in walls: x, y = nx, ny
        else: d = (d + (1 if c == "R" else -1)) % 4
    q = ("東西に x=1〜8、南北に y=1〜8 の、8×8 のマス目があります。x は東へ行くほど、y は北へ行くほど大きくなります。\n"
         f"次のマスには壁があって入れません: {'、'.join(f'({a},{b})' for a, b in sorted(walls))}。\n"
         "ロボットが (1,1) に北を向いて立っています。命令は、F=向いている方へ1マス進む、R=その場で右に90度回る、L=その場で左に90度回る、です。進む先が壁かマス目の外なら、F を実行してもその場にとどまります。\n"
         f"次の{n}個の命令を順に実行します: {' '.join(cmd[i:i + 5] for i in range(0, n, 5))}\n"
         "最後の位置と向きを「x、y、向き」の形（例: 3、5、東）で答えてください。")
    return q, [str(x), str(y), "北東南西"[d]], "list"


def _count(top, m, a, b):
    n = sum(1 for i in range(1, top + 1) if sum(map(int, str(i))) % m == 0 and i % a and i % b)
    return f"1以上{top}以下の整数のうち、「各桁の数字の和が{m}の倍数」で、しかも「{a}でも{b}でも割り切れない（どちらの倍数でもない）」ものは、何個ありますか。", str(n), "num"


def _trains(rnd):
    st = ["青山", "石川", "上野原", "江島", "大沢", "柿田", "北見"]; t = lambda m: f"{m // 60}時{m % 60:02d}分"
    while True:
        tr = sorted({(rnd.randrange(540, 690), a, b) for a, b in (rnd.sample(st, 2) for _ in range(22)) if b != st[0] and a != st[-1]})
        tr = [(m, a, b, m + rnd.randrange(8, 32)) for m, a, b in tr]
        def solve(gap):
            best = {st[0]: 540 - gap}
            for _ in st:
                for m, a, b, e in tr:
                    if a in best and best[a] + gap <= m and e < best.get(b, 9999): best[b] = e
            return best.get(st[-1])
        r = solve(5)
        hops = {st[0]: 0}
        for _ in st:
            for m, a, b, e in tr:
                if a in hops: hops[b] = min(hops.get(b, 9), hops[a] + 1)
        if r and solve(0) and solve(0) < r and hops.get(st[-1], 0) >= 2: break
    # 早く着くほど後の列車の選択肢が増えるだけなので、駅ごとの最早到着だけを見ればよい
    rnd.shuffle(tr)
    q = ("次の列車があります。\n" + "\n".join(f"・{a}駅 {t(m)}発 → {b}駅 {t(e)}着" for m, a, b, e in tr)
         + f"\n{st[0]}駅を9時00分以降に出て{st[-1]}駅へ行きます。途中の駅での乗り換えには、着いてから発車まで少なくとも5分必要です（ちょうど5分なら乗れます）。最初の列車には、この5分は要りません。\n"
         f"{st[-1]}駅に最も早く着く時刻は何時何分ですか。「10時05分」のような形で答えてください。")
    return q, t(r), "time"


def _jobs(rnd, n):
    ts = [rnd.randrange(3, 20) for _ in range(n)]; dep = {}
    for i in rnd.sample(range(4, n), 4): dep[i] = rnd.randrange(0, i - 1)
    free, end, who = [0, 0, 0], {}, {}
    for i, d in enumerate(ts):
        k = min(range(3), key=lambda j: (free[j], j)); s = max(free[k], end[dep[i]] if i in dep else 0)
        end[i] = free[k] = s + d; who[i] = k
    q = (f"3台の機械（1号・2号・3号）で、仕事1から仕事{n}までを処理します。仕事は番号の順に1つずつ割り当て、そのつど「割り当て済みの仕事を終える時刻が最も早い機械」（同じなら番号の小さい機械）に割り当てます。\n"
         "割り当てられた機械は、前の仕事を終えたらすぐに次の仕事を始めます。ただし「仕事aの完了後」とある仕事は、仕事aが終わる時刻まで、割り当てられた機械が何もせずに待ってから始めます。どの機械も時刻0から使えます。\n"
         + "\n".join(f"・仕事{i + 1}: {d}分" + (f"（仕事{dep[i] + 1}の完了後）" if i in dep else "") for i, d in enumerate(ts))
         + f"\nすべての仕事が終わる時刻は何分ですか。また、仕事{n}を処理したのは何号ですか。「57、2」のように、時刻と号の数字を「、」で区切って答えてください。")
    return q, [str(max(end.values())), str(who[n - 1] + 1)], "list"


def build_e3():
    """[(id, 問題, 正解, 種類)]"""
    p = ["佐藤", "鈴木", "高橋", "田中", "伊藤", "渡辺", "山本"]; r = lambda s: random.Random(5000 + s)
    made = [_order(r(1), p), _order(r(2), p), _machine(r(3), 12), _machine(r(4), 18), _bizday(r(5), 37), _bizday(r(6), 52), _liars(r(7), p[:6]), _liars(r(8), p),
            _robot(r(9), 40), _robot(r(10), 55), _count(600, 7, 3, 5), _count(900, 6, 4, 9), _trains(r(13)), _trains(r(14)), _jobs(r(15), 12), _jobs(r(16), 15)]
    return [(f"h{i:02d}", *m) for i, m in enumerate(made, 1)]
