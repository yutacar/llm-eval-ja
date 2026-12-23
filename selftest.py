#!/usr/bin/env python3
"""API キーを使わずに、この PC で評価キットが動くかを試す。模擬の LLM サーバーを立て、結果は一時フォルダに置く。

  python selftest.py            API の4つの形式、審査、採点
  python selftest.py --agent    OpenCode で実際にファイルを作らせるところまで
"""
import compat
import http.server, json, os, pathlib, shutil, subprocess, sys, tempfile, threading

HERE = pathlib.Path(__file__).resolve().parent
SEEN = []                    # 届いたリクエスト（形が正しいかを後で調べる）
BUSY = {"left": 1}           # 最初の1回だけ 429 を返し、再試行を確かめる


def answer(text, model=""):
    if "合格の条件" in text:
        return '{"reason": "条件どおり", "ok": true}'
    if "審査員" in text:
        return '{"reason": "日本語の理由", "winner": "同じ"}'
    return f"2 確認できません（存在しない）{model}"


class H(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def send(self, code, body, kind="application/json", extra=()):
        self.send_response(code)
        self.send_header("content-type", kind)
        for k, v in extra:
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body.encode())

    def do_POST(self):
        b = json.loads(self.rfile.read(int(self.headers["content-length"])))
        SEEN.append((self.path, dict(self.headers), b))
        if BUSY["left"]:
            BUSY["left"] -= 1
            return self.send(429, '{"error":"busy"}', extra=[("retry-after", "0")])
        if b.get("model") == "picky" and "temperature" in b:
            return self.send(400, '{"error":{"message":"Unsupported parameter: temperature"}}')
        if b.get("model") == "capped":
            return self.send(429, '{"error":{"message":"rate-limited to prevent exceeding its monthly spending cap"}}')
        if b.get("model") == "denied":
            return self.send(401, '{"error":{"message":"invalid api key"}}')
        if self.path.endswith("/messages"):
            t = answer(json.dumps(b["messages"], ensure_ascii=False), b["model"])
            r = {"content": [{"type": "thinking", "thinking": ""}, {"type": "text", "text": t}], "stop_reason": "end_turn", "usage": {"input_tokens": 5, "output_tokens": 7}}
            if b.get("tools"):
                r["content"].append({"type": "tool_use", "id": "1", "name": "get_weather", "input": {"city": "東京"}})
        elif self.path.endswith("/responses"):
            t = answer(json.dumps(b["input"], ensure_ascii=False), b["model"])
            r = {"output": [{"type": "reasoning"}, {"type": "message", "content": [{"type": "output_text", "text": t}]}], "usage": {"input_tokens": 5, "output_tokens": 7}}
            if b.get("tools"):
                r["output"].append({"type": "function_call", "name": "get_weather", "arguments": '{"city": "東京"}'})
        elif b.get("stream"):
            return self.stream(b)
        else:
            r = {"choices": [{"message": {"content": "<think>考え中</think>" + answer(json.dumps(b["messages"], ensure_ascii=False))}, "finish_reason": "stop"}], "usage": {"prompt_tokens": 5, "completion_tokens": 7}}
        self.send(200, json.dumps(r, ensure_ascii=False))

    def stream(self, b):                               # OpenCode 用。1回目はファイルを作る道具を呼び、2回目で終わる
        names = [t["function"]["name"] for t in b.get("tools") or []]
        done = any(m["role"] == "tool" for m in b["messages"])
        if "write" in names and not done:
            cwd = pathlib.Path(os.environ["SELFTEST_DIR"]) / "work" / "b4-self" / "kakeibo.py"
            delta = {"tool_calls": [{"index": 0, "id": "c1", "type": "function", "function": {"name": "write", "arguments": json.dumps({"filePath": str(cwd), "content": "print('家計簿')\n"}, ensure_ascii=False)}}]}
            fin = "tool_calls"
        else:
            delta, fin = {"content": "作りました"}, "stop"
        ev = [{"choices": [{"index": 0, "delta": {"role": "assistant", **delta}}]}, {"choices": [{"index": 0, "delta": {}, "finish_reason": fin}], "usage": {"prompt_tokens": 5, "completion_tokens": 7, "total_tokens": 12}}]
        base = {"id": "x", "object": "chat.completion.chunk", "created": 1, "model": b["model"]}
        self.send(200, "".join(f"data: {json.dumps(base | e, ensure_ascii=False)}\n\n" for e in ev) + "data: [DONE]\n\n", "text/event-stream")


def main():
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{srv.server_port}/v1"
    bad = 0

    def check(name, ok, detail=""):
        nonlocal bad
        bad += not ok
        print(f"{'○' if ok else '×'} {name}{'' if ok else '  ' + str(detail)[-900:]}", flush=True)

    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as t:
        t = pathlib.Path(t).resolve()                    # Mac の /var → /private/var や、Windows の短い名前を本当のパスにする
        kit = t / "kit 日本語"                           # 空白と日本語の入ったパスでも動くこと
        shutil.copytree(HERE, kit, ignore=shutil.ignore_patterns(".git", "node_modules", "results", "results3", "results5", "judge", "reports", "logs", "models.json", "__pycache__"))
        (kit / "models.json").write_text(json.dumps({
            "s": {"kind": "strata", "model": "strata", "url": url}, "c": {"kind": "compatible", "model": "picky", "url": url, "key_env": "SELFTEST_KEY"},
            "o": {"kind": "openai", "model": "gpt", "url": url, "key_env": "SELFTEST_KEY", "effort": "low"},
            "a": {"kind": "anthropic", "model": "claude", "url": url, "key_env": "SELFTEST_KEY", "effort": "low"},
            "capped": {"kind": "compatible", "model": "capped", "url": url}, "denied": {"kind": "compatible", "model": "denied", "url": url}, "nokey": {"kind": "anthropic", "model": "x", "url": url, "key_env": "NO_SUCH_KEY"}}), encoding="utf-8")
        env = dict(os.environ, HOME=str(t), USERPROFILE=str(t), SELFTEST_KEY="dummy", SELFTEST_DIR=str(t), EVALKIT_WAIT="0")
        env.pop("STRATA_BENCH_KEY", None)
        for k in ("XDG_CONFIG_HOME", "XDG_DATA_HOME", "OPENCODE_CONFIG", "EVALKIT_MODELS"):
            env.pop(k, None)
        os.environ["SELFTEST_DIR"] = str(t)

        def kitrun(*a):
            p = subprocess.run([sys.executable, "evalkit.py", *a], cwd=kit, env=env, capture_output=True, text=True, encoding="utf-8", timeout=900)
            return p.returncode, p.stdout + p.stderr

        for n, title in (("s", "Strata"), ("c", "OpenAI 互換"), ("o", "OpenAI Responses"), ("a", "Claude Messages")):
            rc, out = kitrun("run", n, "--label", f"self-{n}")
            made = len(list(kit.glob(f"results*/self-{n}*/a*.json")))
            tool = json.loads((kit / "results3" / f"self-{n}" / "a8_t01.json").read_text(encoding="utf-8")) if made else {}
            check(f"{title}: 114 問を実行して保存", rc == 0 and made == 114, out)
            if n in "oa":
                check(f"{title}: ツール呼び出しを読める", tool.get("tool_calls") == [{"name": "get_weather", "arguments": {"city": "東京"}}], tool)
        by = lambda end, model: next(x for x in reversed(SEEN) if x[0].endswith(end) and x[2]["model"] == model)
        _, h, b = by("/messages", "claude")
        check("Claude: 鍵と考える強さの渡し方", {k.lower(): v for k, v in h.items()}.get("x-api-key") == "dummy" and b["output_config"] == {"effort": "low"} and "temperature" not in b, b.keys())
        check("Strata: 思考の上限を渡す", "reasoning_budget_tokens" in by("/chat/completions", "strata")[2])
        check("受け付けない temperature を自動で外す", "temperature" not in by("/chat/completions", "picky")[2])
        rc, out = kitrun("run", "s", "--label", "self-s", "--parts", "hard")
        check("難問: 52 問を実行して採点", rc == 0 and len(list(kit.glob("results5/self-s/e*.json"))) == 52 and "/20" in out, out)
        rc, out = kitrun("run", "a", "--label", "self-o")
        check("同じラベルに別のモデルを混ぜない", rc != 0 and "gpt、low" in out, out)
        n = len(SEEN)
        rc, out = kitrun("run", "o", "--label", "other")
        check("ラベルだけ変えた測り直しは、送る前に止める", rc != 0 and "self-o" in out and len(SEEN) == n, out)
        n = len(SEEN)
        rc, out = kitrun("run", "capped")
        check("利用額の上限では、待たずに止まる", rc != 0 and "上限" in out and len(SEEN) == n + 1, out)
        rc, out = kitrun("run", "denied")
        check("鍵が違うときは、待たずに止まる", rc != 0 and "401" in out, out)
        rc, out = kitrun("run", "nokey")
        check("鍵が無いときは、名前を示して止まる", rc != 0 and "NO_SUCH_KEY" in out, out)
        rc, out = kitrun("compare", "self-o", "self-a", "--judges", "o,a")
        check("審査と比較表", rc == 0 and "| A5 " in out and "審査役: a（claude、low）、o（gpt、low）" in out and "- self-o: gpt、low" in out and "読み取れなかった" not in out and "途中で止まりました" not in out, out)
        if "--agent" in sys.argv:
            rc, out = kitrun("run", "s", "--label", "self", "--parts", "agent", "--tasks", "b4", "--minutes", "5")
            f, log = t / "work" / "b4-self" / "kakeibo.py", t / "work" / "b4-self" / "opencode.log"
            check("OpenCode がファイルを作る", rc == 0 and f.exists() and "家計簿" in f.read_text(encoding="utf-8"), out + (log.read_text(encoding="utf-8", errors="replace") if log.exists() else ""))
            rc, out = kitrun("run", "denied", "--parts", "agent", "--tasks", "b4", "--minutes", "5")
            check("OpenCode の失敗を 0 点として記録しない", rc != 0 and "失敗（終了コード" in out and not (t / "work" / "b4-denied" / "time.txt").exists(), out)
    print("全部通りました" if not bad else f"{bad} 件が失敗しました。上の内容を貼ってください")
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
