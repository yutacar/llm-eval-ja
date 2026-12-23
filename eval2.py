#!/usr/bin/env python3
"""第1回: A1 長文読解 / A2 日本語の文章 / A4 JSON 抽出 を API で実行して保存する。

例:  python3 eval2.py --label ud-iq4_xs
     python3 eval2.py --label deepseek-2.25 --tasks a1,a4
     python3 eval2.py --label claude --model claude          # models.json のモデル（クラウドなど）
結果は results/<label>/ に保存。採点は grade_a.py、A2 の目隠し評価は blind_a2.py。
"""
import compat
import argparse, json, pathlib, sys, time
import llm, tasks_a

HERE = pathlib.Path(__file__).resolve().parent


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--label", required=True, help="結果フォルダの名前（例: ud-iq4_xs, deepseek-2.25）")
    ap.add_argument("--model", help="models.json の名前。省略すると --url の Strata")
    ap.add_argument("--url", default="http://127.0.0.1:8081/v1")
    ap.add_argument("--tasks", default="a1,a2,a4")
    ap.add_argument("--temperature", type=float, default=0.6)
    ap.add_argument("--budget", type=int, default=2048, help="思考の上限トークン（両モデル同じにする）")
    ap.add_argument("--timeout", type=int, default=3600)
    a = ap.parse_args()
    try:
        m = llm.get(a.model) if a.model else llm.local(a.url)
        print(llm.start(m, a.label), flush=True)
    except llm.LLMError as e:
        sys.exit(str(e))
    out = HERE / "results" / a.label
    out.mkdir(parents=True, exist_ok=True)
    todo = a.tasks.split(",")
    jobs = []
    if "a1" in todo:
        doc, qs = tasks_a.build_a1()
        jobs.append(("a1", tasks_a.a1_prompt(doc, qs), 1500))
    if "a2" in todo:
        jobs += [(f"a2_{i}", p, 1500) for i, _, p in tasks_a.A2]
    if "a4" in todo:
        jobs += [(f"a4_{i}", tasks_a.a4_prompt(t, k), 800) for i, t, k, _ in tasks_a.A4]
    meta = {"label": a.label, "temperature": a.temperature, "budget": a.budget, "kind": m["kind"], "model": m["model"],
            "effort": m.get("effort"), "started": time.ctime()}
    (out / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1))
    t_all = time.time()
    for n, (name, prompt, mx) in enumerate(jobs, 1):
        f = out / f"{name}.json"
        if f.exists():
            print(f"[{n}/{len(jobs)}] {name}: 済み（やり直すときはファイルを消す）")
            continue
        print(f"[{n}/{len(jobs)}] {name} ...", end=" ", flush=True)
        try:
            r = llm.call(m, [{"role": "user", "content": prompt}], mx, a.budget, a.temperature, None, a.timeout)
        except llm.LLMError as e:
            print("エラー:", e)
            sys.exit(1)
        f.write_text(json.dumps(r, ensure_ascii=False, indent=1))
        u = r["usage"]
        print(f"{r['seconds']}s  in {u.get('prompt_tokens')} / out {u.get('completion_tokens')}  {r['finish_reason']}")
    print(f"完了: {round((time.time() - t_all) / 60, 1)} 分  → {out}")


if __name__ == "__main__":
    main()
