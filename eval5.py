#!/usr/bin/env python3
"""第5回（難問）: E1 資料の突き合わせ / E2 多条件の指示 / E3 手順の長い推論 を実行して保存する。

例:  python3 eval5.py --label gemini --model gemini
     python3 eval5.py --label glimmer                    # --model を省くと --url の Strata
結果は results5/<label>/ に保存。採点は grade_e.py。
"""
import compat
import argparse, json, pathlib, sys, time
import llm, tasks_e
from tasks_c import a3_prompt

HERE = pathlib.Path(__file__).resolve().parent


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--label", required=True)
    ap.add_argument("--model", help="models.json の名前。省略すると --url の Strata")
    ap.add_argument("--url", default="http://127.0.0.1:8081/v1")
    ap.add_argument("--tasks", default="e1,e2,e3")
    ap.add_argument("--temperature", type=float, default=0.6)
    ap.add_argument("--budget", type=int, default=8192, help="Strata の思考の上限（E2 はその半分）")
    ap.add_argument("--repeat", type=int, default=2, help="E2 と E3 のくり返し回数")
    ap.add_argument("--timeout", type=int, default=3600)
    a = ap.parse_args()
    try:
        m = llm.get(a.model) if a.model else llm.local(a.url)
        print(llm.start(m, a.label), flush=True)
    except llm.LLMError as e:
        sys.exit(str(e))
    out = HERE / "results5" / a.label
    out.mkdir(parents=True, exist_ok=True)
    todo, jobs = a.tasks.split(","), []
    if "e1" in todo:
        doc, qs = tasks_e.build_e1()
        jobs += [(f"e1_{n}", tasks_e.e1_prompt(doc, qs[i:i + 5]), a.budget) for n, i in enumerate(range(0, len(qs), 5), 1)]
    for rep in range(1, a.repeat + 1):
        if "e2" in todo:
            jobs += [(f"e2_{i}_{rep}", p, a.budget // 2) for i, p, _ in tasks_e.E2]
        if "e3" in todo:
            jobs += [(f"e3_{i}_{rep}", a3_prompt(q), a.budget) for i, q, _, _ in tasks_e.build_e3()]
    (out / "meta.json").write_text(json.dumps({"label": a.label, "budget": a.budget, "kind": m["kind"], "model": m["model"],
                                               "effort": m.get("effort"), "started": time.ctime()}, ensure_ascii=False, indent=1))
    t0 = time.time()
    for n, (name, p, budget) in enumerate(jobs, 1):
        f = out / f"{name}.json"
        if f.exists():
            print(f"[{n}/{len(jobs)}] {name}: 済み")
            continue
        print(f"[{n}/{len(jobs)}] {name} ...", end=" ", flush=True)
        try:
            r = llm.call(m, [{"role": "user", "content": p}], 4000, budget, a.temperature, None, a.timeout)
        except llm.LLMError as e:
            print("エラー:", e)
            sys.exit(1)
        f.write_text(json.dumps(r, ensure_ascii=False, indent=1))
        print(f"{r['seconds']}s  in {r['usage'].get('prompt_tokens')} / out {r['usage'].get('completion_tokens')}  {r['finish_reason']}")
    print(f"完了: {round((time.time() - t0) / 60, 1)} 分  → {out}")


if __name__ == "__main__":
    main()
