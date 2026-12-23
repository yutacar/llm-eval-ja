#!/usr/bin/env python3
"""2つのモデルの全課題を採点し、差の有無まで自動で判定する。人が見て決める項目は無い。

例:  python3 grade_auto.py glimmer-low gsq-q3k
     python3 grade_auto.py glimmer-low gsq-q3k --round4 glimmer-iq3s-low-r2 gsq-q3k-0238   # 第4回も合わせる

A2・A5・B3 の審査（judge.py）を先に済ませておく。まとめて動かすのは auto.sh。
結果は reports/<ラベル1>_vs_<ラベル2>.md にも保存する。
"""
import compat
import argparse, json, os, pathlib, re, subprocess, sys
import judge, llm
from grade_a import grade_a1, grade_a4
from grade_c import grade_a3, grade_a5, grade_a6, grade_a7, grade_a8
from grade_repeat import runs_of
import grade_e

HERE = pathlib.Path(__file__).resolve().parent
WORK = pathlib.Path.home() / "work"
MARGIN = 5          # 点の差（ポイント）がこれ未満なら互角
A2_MARGIN = 3       # A2（8題）は勝ち数の差がこれ以上で勝ち。1〜2題の差は偶然でも出る


def frac(ok, n):
    return (ok, n) if n else None


def summed(gs):
    gs = [g for g in gs if g]
    return frac(sum(g["ok"] for g in gs), sum(g["n"] for g in gs))


def sh(cmd, timeout=1200):
    try:
        p = subprocess.run(cmd, cwd=HERE, capture_output=True, text=True, timeout=timeout)
        return p.stdout + p.stderr
    except (subprocess.TimeoutExpired, FileNotFoundError) as e:
        return f"判定不能: {e}"


def total(out):
    m = re.search(r"合計: (\d+)/(\d+)", out)
    return (int(m[1]), int(m[2])) if m else None


def tests(out):
    ms = re.findall(r"テスト\s*: (\d+)/(\d+) 通過", out)
    return (sum(int(a) for a, _ in ms), sum(int(b) for _, b in ms)) if ms else None


def leaks(label):
    n, where = 0, []
    for root in ("results", "results3"):
        for d in ([HERE / root / label] if root == "results" else runs_of(label)):
            for f in sorted(d.glob("a*.json")) if d.is_dir() else []:
                if bad := judge.foreign(json.loads(f.read_text()).get("content")):
                    n += 1
                    where.append(f"{d.name}/{f.stem}（{''.join(bad[:4])}）")
    return n, where


def round4(label):
    """第4回のまとめ表（evalkit.py が作る round4/results-d.txt か、~/work/llm-eval-d/results-d.txt）から C1〜C5 の通過率を読む"""
    fs = [f for f in (HERE / "round4" / "results-d.txt", WORK / "llm-eval-d" / "results-d.txt") if f.exists()]
    line = next((l for f in fs for l in f.read_text().splitlines() if l.split()[:1] == [label] and "%" in l), None)
    if not line:
        return {}
    cells = re.findall(r"(\d+)%(\*?)\s+(?:\d+分|-)|\s-(?=\s)", line[len(label):])[:5]
    return {f"C{i}": (int(p), 100) for i, (p, star) in enumerate(cells, 1) if p and not star}


def collect(label, r4):
    base, runs = HERE / "results" / label, runs_of(label)
    first = runs[0] if runs else HERE / "results3" / label
    a1, a4 = grade_a1(base), grade_a4(base)
    s, notes = {}, []
    s["A1"] = frac(a1["score"], a1["n"]) if a1 else None
    s["A3"] = summed([grade_a3(first)])
    s["A4"] = frac(a4["ok"], a4["fields"]) if a4 else None
    for k, g in (("A5", grade_a5), ("A6", grade_a6), ("A7", grade_a7)):
        s[k] = summed([g(d) for d in runs])
    s["A8"] = summed([grade_a8(first)])
    s |= {k: (g["ok"], g["n"]) for k, g in grade_e.grade(label).items()}
    for k, script, read in (("B1", "grade_b1.py", tests), ("B3", "grade_b3.py", total), ("B4", "grade_b4.py", total), ("B5", "grade_b5.py", tests)):
        d = WORK / f"{k.lower()}-{label}"
        out = sh([sys.executable, script, str(d)]) if d.is_dir() else ""
        s[k] = read(out) or ((0, 1) if d.is_dir() else None)
        if "審査がまだ" in out:
            notes.append(f"{label} の B3 Q5 は審査がまだです")
    d = WORK / f"b2-{label}"
    if d.is_dir():
        s["B2 データ"] = total(sh(["node", "grade_b2.mjs", str(d)]))
        out = sh(["node", "grade_b2_visual.mjs", str(d), "--shots", str(HERE / "reports" / "shots" / label)])
        s["B2 見た目"] = total(out)
        if s["B2 見た目"] is None:
            notes.append(f"{label} の B2 見た目: " + next((l for l in out.splitlines() if "判定不能" in l), "判定不能"))
        notes += [f"{label} の B2 {l}" for l in out.splitlines() if l.startswith("×")]
    s.update(round4(r4) if r4 else {})
    return s, notes


NAMES = {"A1": "長文読解", "A2": "日本語の文章", "A3": "推論", "A4": "JSON 抽出", "A5": "知らないと言う", "A6": "長文読解・難", "A7": "指示を守る",
         "E1": "資料の突き合わせ", "E2": "多条件の指示", "E3": "長い推論", "A8": "ツール呼び出し", "B1": "バグ修正", "B2 データ": "雪景色", "B2 見た目": "雪景色", "B3": "コード読解", "B4": "ツール作成", "B5": "難しいバグ修正",
         "C1": "仕様変更", "C2": "原因調査", "C3": "日本語処理", "C4": "セキュリティ", "C5": "設定追加"}
GROUPS = (("日本語・読解", ("A1", "A2", "A3", "A4", "A5", "A6", "A7", "E1", "E2", "E3", "日本語以外の字")),
          ("コード・エージェント", ("A8", "B1", "B2 データ", "B2 見た目", "B3", "B4", "B5", "C1", "C2", "C3", "C4", "C5")))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("label1")
    ap.add_argument("label2")
    ap.add_argument("--round4", nargs=2, metavar=("ラベル1", "ラベル2"))
    a = ap.parse_args()
    l1, l2 = a.label1, a.label2
    r1, r2 = a.round4 or (None, None)
    (s1, n1), (s2, n2) = collect(l1, r1), collect(l2, r2)
    notes, win, rows = n1 + n2, {}, []

    def row(key, c1, c2, w, why=""):
        win[key] = w
        rows.append((f"{key} {NAMES.get(key, '')}".strip(), c1, c2, {None: "判定不能", "tie": "互角"}.get(w, w), why))

    def pct(x):
        return f"{x[0]}/{x[1]}（{x[0] * 100 / x[1]:.0f}%）" if x else "-"

    a2 = judge.a2_verdict(l1, l2)
    for key in dict.fromkeys(["A1", "A2", *s1, *s2]):
        if key == "A2":
            if not a2:
                continue
            w1, w2 = (sum(v[2] == x for v in a2) for x in (l1, l2))
            pend = sum(v[2] is None for v in a2)
            row("A2", f"{w1} 勝", f"{w2} 勝", None if pend else (l1 if w1 > w2 else l2) if abs(w1 - w2) >= A2_MARGIN else "tie",
                f"引き分け {len(a2) - w1 - w2 - pend}" + (f"、審査がまだ {pend}" if pend else ""))
            continue
        x, y = s1.get(key), s2.get(key)
        if not (x or y):
            if key in s1 and key in s2:
                row(key, "-", "-", None)
            continue
        w = None
        if x and y:
            d = x[0] * 100 / x[1] - y[0] * 100 / y[1]
            w = "tie" if abs(d) < MARGIN else l1 if d > 0 else l2
        row(key, pct(x), pct(y), w)
    k1, k2 = leaks(l1), leaks(l2)
    row("日本語以外の字", f"{k1[0]} 回答", f"{k2[0]} 回答", "tie" if abs(k1[0] - k2[0]) < 2 else l1 if k1[0] < k2[0] else l2)

    L = [f"# {l1} と {l2} の自動採点", "", *[f"- {l}: {llm.model_of(l)}" for l in (l1, l2) if llm.model_of(l)], "", f"| 課題 | {l1} | {l2} | 判定 |", "|---|---|---|---|"]
    L += [f"| {n} | {c1} | {c2} | {w}{f'（{why}）' if why else ''} |" for n, c1, c2, w, why in rows]
    L += ["", "## まとめ", ""]
    for g, keys in GROUPS:
        # B2 はデータと見た目で1課題。同じ不具合を2回数えないよう、まとめて1つにする
        b2 = [win[k] for k in keys if k.startswith("B2") and k in win]
        got = [win[k] for k in keys if k in win and not k.startswith("B2")]
        if b2:
            won = {x for x in b2 if x in (l1, l2)}
            got.append(won.pop() if len(won) == 1 else None if None in b2 else "tie")
        x, y, bad = got.count(l1), got.count(l2), got.count(None)
        res = "互角" if x == y else f"{l1 if x > y else l2} が上"
        L.append(f"- **{g}**: {res}（{l1} {x} 勝 / {l2} {y} 勝 / 互角 {got.count('tie')}{f' / 判定不能 {bad}' if bad else ''}）")
    L.append(f"- 差が {MARGIN} ポイント未満は互角。A2 は勝ち数の差が {A2_MARGIN} 以上で勝ち。日本語以外の字は 2 回答以上の差で判定")
    if a2:
        L += ["", "## A2 の内訳", ""]
        L += [f"- {wid} {kind}: {'判定なし' if w is None else '引き分け' if w == 'tie' else w}（{why}）" for wid, kind, w, why in a2]
        names = [n + (f"（{d['_model']}）" if d.get('_model') else '') for n, d in judge.judges().items()]
        L.append(f"- 審査役: {'、'.join(names) if names else 'なし'}")
        if len(names) == 1:
            notes.append("審査役が1つだけです。自分の文章をひいきする可能性があるので、2つ以上にしてください")
        hf = HERE / "human_a2.json"
        for h in json.loads(hf.read_text()) if hf.exists() else []:
            if set(h["pair"]) == {l1, l2}:
                m = [(wid, h["picks"].get(wid), w) for wid, _, w, _ in a2 if w and wid in h["picks"]]
                same = sum(p == w for _, p, w in m)
                opp = [wid for wid, p, w in m if p != w and "tie" not in (p, w)]
                L.append(f"- 人の判定（{h['date']}）との一致: {same}/{len(m)}、勝ち負けが逆: {len(opp)}{'（' + '、'.join(opp) + '）' if opp else ''}")
    for lab, (n, where) in ((l1, k1), (l2, k2)):
        if n:
            notes.append(f"{lab} の日本語以外の字: " + "、".join(where[:6]))
    if notes:
        L += ["", "## 気づいたこと", ""] + [f"- {x}" for x in notes]
    text = "\n".join(L) + "\n"
    out = HERE / "reports" / f"{l1}_vs_{l2}.md"
    out.parent.mkdir(exist_ok=True)
    out.write_text(text)
    print(text)
    print(f"保存: {out}")


if __name__ == "__main__":
    main()
