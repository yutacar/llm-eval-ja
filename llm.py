"""ローカルとクラウドの LLM を、同じ形で呼ぶ。設定は models.json（models.example.json を写して作る）。

kind:
  strata      Strata（思考の上限をトークン数で渡す）
  compatible  OpenAI 互換の chat/completions（Gemini、OpenRouter、Ollama、LM Studio、llama.cpp など）
  openai      OpenAI の Responses API（新しい GPT はツール呼び出しにこれが必要）
  anthropic   Claude の Messages API
項目: model、url、key_env（API キーの環境変数名）か key_file（キーを書いたファイル）、effort（考える強さ）、
      temperature（kind が strata か compatible のときだけ送る）、
      room（クラウドで、考える分として max_tokens に足す量。既定 16000）、
      context / output（OpenCode に伝える上限）、switch（実行前にモデルを切り替えるコマンド）
"""
import json, os, pathlib, re, sys, time, urllib.error, urllib.request

HERE = pathlib.Path(__file__).resolve().parent
CONFIG = pathlib.Path(os.environ.get("EVALKIT_MODELS", HERE / "models.json"))
URLS = {"openai": "https://api.openai.com/v1", "anthropic": "https://api.anthropic.com/v1", "strata": "http://127.0.0.1:8081/v1"}
KINDS = ("strata", "compatible", "openai", "anthropic")


class LLMError(Exception):
    pass


def load_models():
    if not CONFIG.exists():
        raise LLMError(f"{CONFIG} がありません。models.example.json を models.json という名前でコピーして、使うモデルを書いてください")
    try:
        return json.loads(CONFIG.read_text(encoding="utf-8-sig"))
    except json.JSONDecodeError as e:
        raise LLMError(f"{CONFIG} の書き方が正しくありません: {e}")


def get(name):
    ms = load_models()
    if name not in ms:
        raise LLMError(f"models.json に {name} がありません（あるもの: {', '.join(ms)}）")
    m = dict(ms[name], name=name)
    if m.get("kind") not in KINDS:
        raise LLMError(f"{name} の kind は {'、'.join(KINDS)} のどれかにしてください")
    if any(k in m for k in ("key", "api_key", "apiKey")):
        raise LLMError(f"{name}: API キーは models.json に書かず、key_env か key_file で指定してください")
    m["url"] = (m.get("url") or URLS.get(m["kind"]) or "").rstrip("/")
    if not m["url"]:
        raise LLMError(f"{name} に url がありません")
    if not m.get("model"):
        raise LLMError(f"{name} に model がありません")
    return m


def local(url=None, key_file="~/.strata_key"):
    """これまでどおり --url だけで Strata を呼ぶとき用"""
    return {"name": "strata", "kind": "strata", "model": "strata", "url": (url or URLS["strata"]).rstrip("/"),
            "key_env": "STRATA_BENCH_KEY", "key_file": key_file}


def key_of(m):
    k = os.environ.get(m.get("key_env") or "", "").strip()
    if not k and m.get("key_file"):
        p = pathlib.Path(m["key_file"]).expanduser()
        k = p.read_text(encoding="utf-8-sig").strip() if p.exists() else ""
    if not k and m["kind"] in ("openai", "anthropic"):
        raise LLMError(f"{m['name']}: 環境変数 {m.get('key_env') or 'key_env の名前'} に API キーが入っていません")
    return k


# ---------------------------------------------------------------- モデル名の表示と、結果の混ざり止め
def describe(m):
    """「gemini-4-helium、medium」。Strata は中身のモデル名が分からないので空"""
    if m.get("kind") in (None, "strata") or not m.get("model"):
        return ""
    return m["model"] + (f"、{m['effort']}" if m.get("effort") else "")


def model_of(label):
    """保存済みの結果から、そのラベルで測ったモデル名を調べる。分からなければ空"""
    for root in ("results", "results3", "results5"):
        f = HERE / root / label / "meta.json"
        if f.exists() and (s := describe(json.loads(f.read_text(encoding="utf-8")))):
            return s
    for t in ("c1", "c2", "c3", "c4", "c5", "b1", "b2", "b3", "b4", "b5"):
        f = pathlib.Path.home() / "work" / f"{t}-{label}" / "time.txt"
        if f.exists() and (x := re.search(r"  モデル (.+)", f.read_text(encoding="utf-8"))):
            return x[1].strip()
    return ""


def titled(label):
    s = model_of(label)
    return f"{label}（{s}）" if s else label


def same_model(m, label):
    """同じ設定で測ったラベルが、ほかにあれば返す（ラベルだけ変えて、同じモデルを測り直してしまうのに気づけるように）"""
    seen = {p.parent.name for r in ("results", "results3", "results5") for p in (HERE / r).glob("*/meta.json")}
    return sorted(l for l in seen if l != label and not re.search(r"-r\d+$", l) and describe(m) and model_of(l) == describe(m))


def start(m, label):
    """測り始めの1行。同じラベルに別のモデルの結果が混ざるのを防ぐ"""
    now, old = describe(m), model_of(label)
    if now and old and now != old:
        raise LLMError(f"ラベル {label} には、別の設定（{old}）の結果があります。今の設定は {now} です。混ざらないように、--label で別の名前を付けてください")
    return f"モデル: {now or 'Strata で動いているモデル'}  ラベル: {label}"


# ---------------------------------------------------------------- 送る形
def request(m, messages, max_tokens, budget, temperature, tools):
    k, kind = key_of(m), m["kind"]
    head = {"Content-Type": "application/json", "User-Agent": "llm-eval-ja"}
    effort, room = m.get("effort"), int(m.get("room", 16000))
    if kind == "anthropic":
        head |= {"x-api-key": k, "anthropic-version": m.get("version", "2026-10-21")}
        body = {"model": m["model"], "max_tokens": max_tokens + room, "messages": [x for x in messages if x["role"] != "system"]}
        if s := "\n".join(x["content"] for x in messages if x["role"] == "system"):
            body["system"] = s
        if effort:
            body["output_config"] = {"effort": effort}
        if tools:
            body["tools"] = [{"name": t["function"]["name"], "description": t["function"].get("description", ""),
                              "input_schema": t["function"]["parameters"]} for t in tools]
        return m["url"] + "/messages", head, body
    if k:
        head["Authorization"] = "Bearer " + k
    if kind == "openai":
        body = {"model": m["model"], "input": messages, "max_output_tokens": max_tokens + room, "store": False}
        if effort:
            body["reasoning"] = {"effort": effort}
        if tools:
            body["tools"] = [{"type": "function", **t["function"]} for t in tools]
        return m["url"] + "/responses", head, body
    body = {"model": m["model"], "messages": messages, "stream": False}
    t = m.get("temperature", temperature)
    if t is not None:
        body["temperature"] = t
    if kind == "strata":
        body["max_tokens"] = max_tokens + budget
        if budget > 0:
            body["reasoning_budget_tokens"] = budget
    else:
        body["max_tokens"] = max_tokens + room
    if effort:
        body["reasoning_effort"] = effort
    if tools:
        body["tools"] = tools
    return m["url"] + "/chat/completions", head, body


# ---------------------------------------------------------------- 返ってきた形をそろえる
def args_of(a):
    if isinstance(a, str):
        try:
            return json.loads(a or "{}")
        except json.JSONDecodeError:
            return {"_raw": a}
    return a


def parse(kind, r):
    text, calls, think, u = "", [], 0, r.get("usage") or {}
    if kind == "anthropic":
        for b in r.get("content") or []:
            if b["type"] == "text":
                text += b["text"]
            elif b["type"] == "thinking":
                think += len(b.get("thinking") or "")
            elif b["type"] == "tool_use":
                calls.append({"name": b["name"], "arguments": b.get("input")})
        fin = {"end_turn": "stop", "max_tokens": "length", "tool_use": "tool_calls"}.get(r.get("stop_reason"), r.get("stop_reason"))
    elif kind == "openai":
        for o in r.get("output") or []:
            if o["type"] == "message":
                text += "".join(c.get("text") or c.get("refusal") or "" for c in o.get("content") or [])
            elif o["type"] == "function_call":
                calls.append({"name": o["name"], "arguments": args_of(o.get("arguments"))})
        why = (r.get("incomplete_details") or {}).get("reason")
        fin = "length" if why == "max_output_tokens" else why or ("tool_calls" if calls else "stop")
    else:
        ch = r["choices"][0]
        msg = ch["message"]
        text = msg.get("content") or ""
        if "</think>" in text:                      # 念のため、本文に混ざった思考を落とす
            text = text.split("</think>", 1)[1]
        think = len(msg.get("reasoning_content") or msg.get("reasoning") or "")
        calls = [{"name": (t.get("function") or {}).get("name"), "arguments": args_of((t.get("function") or {}).get("arguments"))}
                 for t in msg.get("tool_calls") or []]
        fin = ch.get("finish_reason")
    usage = {"prompt_tokens": u.get("prompt_tokens", u.get("input_tokens")),
             "completion_tokens": u.get("completion_tokens", u.get("output_tokens"))}
    return {"content": text.strip(), "tool_calls": calls, "reasoning_chars": think, "usage": usage, "finish_reason": fin}


DROP = {}        # モデルが受け付けなかった項目（1回分かったら、次からは送らない）
WAIT = float(os.environ.get("EVALKIT_WAIT", "2"))


def adjust(m, body, msg):
    """400 の説明に出てきた項目を外す。外せるものが無ければ False"""
    d = DROP.setdefault(m["name"], set())
    low = msg.lower()
    if "max_tokens" in body and "max_completion_tokens" in low and "max_completion_tokens" not in d:
        d.add("max_completion_tokens")
        return True
    for k in ("temperature", "reasoning_effort"):
        if k in body and k in low and k not in d:
            d.add(k)
            print(f"（{m['name']} は {k} を受け付けないので、付けずに送ります）", end=" ", flush=True)
            return True
    return False


def call(m, messages, max_tokens, budget=2048, temperature=0.6, tools=None, timeout=3600, tries=6):
    n = 0
    while True:
        url, head, body = request(m, messages, max_tokens, budget, temperature, tools)
        for k in DROP.get(m["name"], ()):
            if k == "max_completion_tokens":
                body[k] = body.pop("max_tokens")
            else:
                body.pop(k, None)
        t0 = time.time()
        try:
            req = urllib.request.Request(url, data=json.dumps(body).encode(), headers=head)
            with urllib.request.urlopen(req, timeout=timeout) as r:
                res = json.load(r)
            return parse(m["kind"], res) | {"seconds": round(time.time() - t0, 1)}
        except urllib.error.HTTPError as e:
            msg = e.read().decode("utf-8", "replace")[:600]
            if e.code == 400 and adjust(m, body, msg):
                continue
            if re.search(r"insufficient_quota|spend(ing)? cap|billing", msg, re.I):         # 残高や上限の問題は、待っても直らない
                raise LLMError(f"利用額の上限か残高の問題で止まりました（HTTP {e.code}）。提供元の管理画面で確認してください: {msg}") from None
            if e.code not in (408, 429, 500, 502, 503, 504, 529) or n + 1 >= tries:
                raise LLMError(f"HTTP {e.code}: {msg}") from None
            after = e.headers.get("retry-after") or ""
            wait = min(float(after), 120) if after.replace(".", "", 1).isdigit() else WAIT * 2 ** n
            why = f"HTTP {e.code}"
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            reason = getattr(e, "reason", e)
            if "CERTIFICATE_VERIFY_FAILED" in str(reason):
                raise LLMError(f"証明書を確認できません: {url}。Mac の python.org 版なら、アプリケーション → Python 3.x の "
                               "Install Certificates.command を一度実行してください") from None
            if isinstance(reason, ConnectionRefusedError) or n + 1 >= tries or m["kind"] == "strata":
                raise LLMError(f"つながりません: {url}（{reason}）") from None
            wait, why = WAIT * 2 ** n, str(reason)
        n += 1
        print(f"（{why}。{wait:.0f} 秒待って再試行 {n}/{tries - 1}）", end=" ", flush=True)
        time.sleep(wait)
