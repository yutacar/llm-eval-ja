#!/usr/bin/env python3
"""第5回（難問・E1〜E3）の採点。results5/ の全ラベルを並べて表示する。

例:  python3 grade_e.py                   # 表だけ
     python3 grade_e.py -v gemini         # 間違いの内容も表示（ラベルを指定）
"""
import compat
import json, pathlib, re, sys, unicodedata
import llm, tasks_e
from grade_a import norm, num, parse_json

ROOT = pathlib.Path(__file__).resolve().parent / "results5"
nfkc = lambda s: unicodedata.normalize("NFKC", s or "")


def right(kind, want, got):
    g = nfkc(str(got)).replace("*", "").strip(" 。「」")
    if kind == "num":
        return num(g) == int(want)
    if kind == "text":
        return norm(g).upper() == norm(want).upper()
    if kind == "date":
        return [int(x) for x in re.findall(r"(\d+)月(\d+)日", want)[0]] == [int(x) for x in (re.findall(r"(\d+)\s*月\s*(\d+)\s*日", g) or [(0, 0)])[-1]]
    if kind == "time":
        return [int(x) for x in re.findall(r"(\d+)時(\d+)分", want)[0]] == [int(x) for x in (re.findall(r"(\d+)\s*[時:]\s*(\d+)", g) or [(0, 0)])[-1]]
    parts = [re.sub(r"(さん|分|号)$", "", re.sub(r"^[XYZxy]\s*=\s*", "", x.strip(" ()"))) for x in re.split(r"[、,，・]", g) if x.strip()]
    return set(parts) == set(want) and len(parts) == len(want) if kind == "set" else parts == list(want)


def grade(label):
    """{"E1": {...}, "E2": ..., "E3": ...}。まだの課題は入れない。"""
    d, res = ROOT / label, {}
    load = lambda n: json.loads((d / f"{n}.json").read_text()) if (d / f"{n}.json").exists() else None

    def add(k, ok, r, miss=None):
        g = res.setdefault(k, {"ok": 0, "n": 0, "sec": 0.0, "cut": 0, "miss": []})
        g["ok"] += ok
        g["n"] += 1
        if miss and not ok:
            g["miss"].append(miss)

    def cost(k, r):
        res.setdefault(k, {"ok": 0, "n": 0, "sec": 0.0, "cut": 0, "miss": []})
        res[k]["sec"] += r["seconds"]
        res[k]["cut"] += r["finish_reason"] == "length"

    _, qs = tasks_e.build_e1()
    for n, i in enumerate(range(0, len(qs), 5), 1):
        if r := load(f"e1_{n}"):
            cost("E1", r)
            j = parse_json(r["content"])
            j = j if isinstance(j, dict) else {}
            for k, q, want, kind in qs[i:i + 5]:
                add("E1", right(kind, str(want), j.get(k, "")), r, f"{k}: 正解 {want} / 回答 {str(j.get(k, '（なし）'))[:30]}")
    e3 = tasks_e.build_e3()
    for rep in range(1, 10):
        for i, _, f in tasks_e.E2:
            if r := load(f"e2_{i}_{rep}"):
                cost("E2", r)
                bad = [k for k, v in f(r["content"]).items() if not v] if r["content"] else ["空の回答"]
                add("E2", not bad, r, f"{i}#{rep}: 守れなかった条件 {'、'.join(bad)}")
        for i, _, want, kind in e3:
            if r := load(f"e3_{i}_{rep}"):
                cost("E3", r)
                m = re.findall(r"答え\s*[:：]\s*\**\s*(.+)", nfkc(r["content"]))
                got = m[-1] if m else (r["content"].strip().splitlines() or [""])[-1]
                add("E3", right(kind, want, got), r, f"{i}#{rep}: 正解 {'、'.join(want) if isinstance(want, list) else want} / 回答 {got[:40]}")
    return res


def main():
    v, want = "-v" in sys.argv, [a for a in sys.argv[1:] if not a.startswith("-")]
    labs = want or sorted(p.name for p in ROOT.glob("*") if p.is_dir())
    if not labs:
        print("results5/ に結果がありません。先に python3 evalkit.py run <モデル> --parts hard を実行してください。")
        return
    print(f"{'ラベル':<24}{'E1 突き合わせ':>12}{'E2 多条件':>12}{'E3 長い推論':>12}{'合計時間':>10}  途中で切れた回答  モデル")
    for lab in labs:
        g = grade(lab)
        cell = lambda k: f"{g[k]['ok']}/{g[k]['n']}" if k in g else "-"
        print(f"{lab:<24}{cell('E1'):>14}{cell('E2'):>15}{cell('E3'):>15}{sum(x['sec'] for x in g.values()) / 60:>11.1f}分  {sum(x['cut'] for x in g.values()):<16}  {llm.model_of(lab)}")
        if v:
            for k in ("E1", "E2", "E3"):
                for x in g.get(k, {}).get("miss", []):
                    print(f"   {k} {x}")


if __name__ == "__main__":
    main()
