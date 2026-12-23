#!/usr/bin/env python3
"""評価の準備・実行・審査・採点を、1つのコマンドで行う。Windows（PowerShell）、WSL、Linux、macOS で同じように使える。

  python evalkit.py models                              models.json にあるモデルの一覧
  python evalkit.py check [モデル ...]                  必要なソフトと、API につながるかの確認
  python evalkit.py run claude                          API の課題（A1〜A8）
  python evalkit.py run claude --parts api,agent        OpenCode の課題（B1〜B5、C1〜C5）も
  python evalkit.py run claude --parts agent --tasks c3,b1
  python evalkit.py run claude --parts hard             難問（E1〜E3）。A1〜A8 が満点に近いモデルの差を見る
  python evalkit.py compare claude gpt --judges claude,gpt     審査と採点、比較表
  python evalkit.py selftest                            API キーなしで、この PC で動くかを試す

モデルは models.json に書く（models.example.json を写して作る）。途中で止めても、同じコマンドで続きから始まる。
"""
import compat
import argparse, json, os, pathlib, re, shutil, signal, subprocess, sys, tempfile, time
import llm

HERE = pathlib.Path(__file__).resolve().parent
WIN = sys.platform == "win32"
WORK = pathlib.Path.home().resolve() / "work"       # 別名のパスだと、OpenCode が書き込みを「フォルダの外」と判断する
B, C = ["b1", "b3", "b5", "b4", "b2"], ["c1", "c2", "c3", "c4", "c5"]
B3_REPO, B3_TAG = "https://github.com/Niko1221/Strata", "v0.2.5"
NPM = {"strata": "@ai-sdk/openai-compatible", "compatible": "@ai-sdk/openai-compatible", "openai": "@ai-sdk/openai", "anthropic": "@ai-sdk/anthropic"}


def py(*args, **kw):
    return subprocess.call([sys.executable, *map(str, args)], cwd=HERE, **kw)


# ---------------------------------------------------------------- OpenCode を探す・動かす
def opencode_exe():
    f = os.environ.get("OPENCODE_EXE") or shutil.which("opencode")
    if f and WIN and not f.lower().endswith(".exe"):
        # npm の opencode.cmd を通すと、改行の入った課題文が途中で切れる。本体の exe を直接使う
        exe = pathlib.Path(f).parent / "node_modules" / "opencode-ai" / "bin" / "opencode.exe"
        return str(exe) if exe.exists() else None
    return f


def git_bash():
    g = shutil.which("git")
    for p in pathlib.Path(g).resolve().parents if g else []:
        if (p / "bin" / "bash.exe").exists():
            return str(p / "bin" / "bash.exe")
    return None


def agent_env(m, cwd):
    """OpenCode に渡す環境。普段の opencode.json は書き換えず、この実行だけの設定を重ねる。"""
    e = dict(os.environ, EVALKIT_KEY=llm.key_of(m) or "none", OPENCODE_DISABLE_AUTOUPDATE="1",
             PWD=str(cwd))        # OpenCode は PWD を作業フォルダとみなす。古い値のままだと、書き込みが「フォルダの外」として断られる
    npm, url, opts, effort = m.get("agent_npm") or NPM[m["kind"]], m.get("agent_url") or m["url"], {}, m.get("effort")
    if "generativelanguage.googleapis.com" in url and not m.get("agent_npm"):
        # Gemini は、道具の呼び出しに付ける「思考の署名」を次の回で返す必要がある。OpenAI 互換の部品はこれを落とすので、Gemini 専用の部品を使う
        npm, url = "@ai-sdk/google", url.split("/openai")[0]
    if effort:
        opts = {"@ai-sdk/anthropic": {"effort": effort}, "@ai-sdk/google": {"thinkingConfig": {"thinkingLevel": effort}}}.get(npm, {"reasoningEffort": effort})
    conf = {"$schema": "https://opencode.ai/config.json", "share": "disabled",
            "model": f"evalkit/{m['model']}", "small_model": f"evalkit/{m['model']}",
            "provider": {"evalkit": {"npm": npm, "name": m["name"],
                                     "options": {"baseURL": url, "apiKey": "{env:EVALKIT_KEY}", "timeout": False},
                                     "models": {m["model"]: {"name": m["name"], "tool_call": True, "options": opts,
                                                             "limit": {"context": int(m.get("context", 131072)), "output": int(m.get("output", 32000))}}}}}}
    e["OPENCODE_CONFIG_CONTENT"] = json.dumps(conf)
    if WIN or os.path.realpath(shutil.which("python3") or "") != os.path.realpath(sys.executable):
        # 課題文は python3 と書いている。Windows ではストアの案内、Mac では古い付属版になることがあるので、今の Python を python3 として見せる
        d = WORK / ".evalkit-bin"
        d.mkdir(parents=True, exist_ok=True)
        (d / "python3.cmd").write_text(f'@"{sys.executable}" %*\n', encoding="oem" if WIN else "utf-8")   # ユーザー名が日本語でも読める文字コード
        sh = d / "python3"
        sh.write_text(f'#!/bin/sh\nexec "{pathlib.Path(sys.executable).as_posix()}" "$@"\n', newline="\n")
        sh.chmod(0o755)
        e["PATH"] = str(d) + os.pathsep + e.get("PATH", "")
    if WIN and "OPENCODE_GIT_BASH_PATH" not in e and (b := git_bash()):
        e["OPENCODE_GIT_BASH_PATH"] = b
    return e


def stop_tree(p):
    if WIN:
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(p.pid)], capture_output=True)
    else:
        try:
            os.killpg(p.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass


def git(*a, cwd=None):
    return subprocess.run(["git", "-c", "core.autocrlf=false", "-c", "core.longpaths=true", "-c", "user.name=eval", "-c", "user.email=eval@local", *a],
                          cwd=cwd, capture_output=True, text=True, check=True)


def setup(task, label):
    d = WORK / f"{task}-{label}"
    if d.exists():
        return d
    WORK.mkdir(parents=True, exist_ok=True)
    tmp = WORK / f".tmp-{task}-{label}"                       # 途中で止まっても、中途半端なフォルダを残さない
    shutil.rmtree(tmp, ignore_errors=True)
    if task == "b3":
        src = WORK / "b3-src"
        if not (src / ".git").exists():
            print(f"   {B3_REPO} の {B3_TAG} を取得しています")
            git("clone", "-q", "--depth", "1", "--branch", B3_TAG, B3_REPO, str(src))
        git("clone", "-q", str(src), str(tmp))
    else:
        if task == "b2":
            if not (WORK / "b2-src").exists():
                shutil.copytree(HERE / "b2" / "base", WORK / "b2-src")
            shutil.copytree(WORK / "b2-src", tmp)
        elif task == "b4":
            tmp.mkdir()
        else:
            shutil.copytree((HERE / task if task in B else HERE / "round4" / task) / "template", tmp)
        git("init", "-q", cwd=tmp)
        git("config", "core.autocrlf", "false", cwd=tmp)
        git("add", "-A", cwd=tmp)
        git("commit", "-qm", "start", "--allow-empty", cwd=tmp)
    tmp.rename(d)
    return d


def run_agent(m, task, label, minutes):
    d = WORK / f"{task}-{label}"
    if (d / "opencode.log").exists() and not (d / "time.txt").exists():
        old = WORK / f".old-{task}-{label}-{time.strftime('%Y%m%d%H%M%S')}"        # 途中まで書き換えたコードから始めないよう、作り直す
        d.rename(old)
        print(f"   {task}: 前回は途中で止まっていたので、最初から始めます（前回の分は {old}）")
    setup(task, label)
    if (d / "time.txt").exists():
        print(f"   {task}: 済み（やり直すときは {d} を消す）")
        return True
    prompt = ((HERE / task if task in B else HERE / "round4" / task) / "prompt.txt").read_text(encoding="utf-8")
    print(f"   {task} 開始 {time.strftime('%H:%M:%S')}", flush=True)
    t0 = time.time()
    with open(d / "opencode.log", "wb") as log:
        p = subprocess.Popen([opencode_exe(), "run", "-m", f"evalkit/{m['model']}", prompt], cwd=d, env=agent_env(m, d),
                             stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT, start_new_session=not WIN)
        try:
            rc = p.wait(timeout=minutes * 60)
        except subprocess.TimeoutExpired:
            stop_tree(p)
            p.wait()
            rc = 124
        except KeyboardInterrupt:
            stop_tree(p)
            raise
    sec = round(time.time() - t0)
    out = re.sub(r"\x1b\[[0-9;]*m", "", (d / "opencode.log").read_text(encoding="utf-8", errors="replace"))
    err = next((l for l in out.splitlines() if re.match(r"\s*(Error|ProviderModelNotFoundError|AI_APICallError)\b", l)), None)
    if rc not in (0, 124) or (err and not re.search(r"^\s*(→|←|\$|✱)", out, re.M)):
        # 鍵の間違いなどでモデルが動いていないのに「0点」と記録しないよう、終わった印を付けない
        why = " ".join(out[out.index(err):].split())[:700] if err else out.strip()[-300:]
        print(f"   {task} 失敗（終了コード {rc}）: {why}\n   ログ: {d / 'opencode.log'}")
        return False
    (d / "time.txt").write_text(f"終了: {time.strftime('%Y-%m-%d %H:%M:%S')}  所要 {(sec + 30) // 60} 分（{sec} 秒）  終了コード {rc}（124 = 時間切れ）{'  モデル ' + llm.describe(m) if llm.describe(m) else ''}\n", encoding="utf-8")
    print(f"   {task} 終了 {time.strftime('%H:%M:%S')}  {sec} 秒{'  時間切れ' if rc == 124 else ''}")
    return True


# ---------------------------------------------------------------- コマンド
def switch(m):
    if m.get("switch"):
        print(f"切り替え: {m['name']}")
        if subprocess.call(m["switch"], shell=True) != 0:
            sys.exit(f"{m['name']} への切り替えに失敗しました")


def cmd_models(_):
    for n in llm.load_models():
        m = llm.get(n)
        print(f"{n:<14} {m['kind']:<11} {m['model']:<28} {m['url']}{'  effort=' + m['effort'] if m.get('effort') else ''}")


def cmd_check(a):
    ok = True

    def show(good, name, note="", need=True):
        nonlocal ok
        ok &= good or not need
        print(f"{'○' if good else '×' if need else '△'} {name}{'  ' + note if note else ''}")

    show(sys.version_info >= (3, 10), f"Python {sys.version.split()[0]}", "" if sys.version_info >= (3, 10) else "3.10 以上が必要です")
    try:
        from zoneinfo import ZoneInfo
        ZoneInfo("Asia/Tokyo")
        show(True, "タイムゾーンのデータ")
    except Exception:
        show(False, "タイムゾーンのデータ", f"C2 に必要: {pathlib.Path(sys.executable).name} -m pip install tzdata", False)
    show(bool(shutil.which("git")), "git", "" if shutil.which("git") else "B と C に必要", False)
    show(bool(shutil.which("node")), "Node.js", "" if shutil.which("node") else "B2 に必要", False)
    exe = opencode_exe()
    show(bool(exe), "OpenCode", exe or "B と C に必要: npm install -g opencode-ai", False)
    if shutil.which("node"):
        r = subprocess.run(["node", "-e", "const p=require('playwright').chromium.executablePath();process.exit(require('fs').existsSync(p)?0:1)"], cwd=HERE, capture_output=True)
        show(r.returncode == 0, "ブラウザ（B2 の見た目）", "" if r.returncode == 0 else "npm install のあと npx playwright install chromium", False)
    for n in a.names:
        try:
            m = llm.get(n)
            r = llm.call(m, [{"role": "user", "content": "1+1 の答えを数字だけで書いてください。"}], 200, 256, tries=2, timeout=300)
            show("2" in r["content"], f"{n}（{m['model']}）", f"{r['seconds']} 秒  返事: {r['content'][:40]!r}")
        except llm.LLMError as e:
            show(False, n, str(e)[:300])
    print("準備できています" if ok else "× の項目を直してください")
    return 0 if ok else 1


def cmd_run(a):
    m, label = llm.get(a.name), a.label or a.name
    if not re.fullmatch(r"[\w.-]+", label) or re.search(r"-r\d+$", label):
        sys.exit("ラベルは英数字と . _ - だけで、-r2 のような終わり方は避けてください")
    parts = ["api", "hard", "agent"] if a.parts == "all" else a.parts.split(",")
    tasks = a.tasks.split(",") if a.tasks else B + C
    if bad := [p for p in parts if p not in ("api", "hard", "agent")] + [t for t in tasks if t not in B + C]:
        sys.exit(f"知らない名前です: {', '.join(bad)}")
    if "agent" in parts and not (opencode_exe() and shutil.which("git")):
        sys.exit("OpenCode の課題には opencode と git が必要です（python evalkit.py check で確認）")
    llm.key_of(m)
    llm.start(m, label)
    if (same := llm.same_model(m, label)) and not llm.model_of(label) and not a.again:
        sys.exit(f"{llm.describe(m)} の結果は、もう {'、'.join(same)} にあります。--label は結果の名前を変えるだけで、モデルは変わりません。\n"
                 "別のモデルを測るときは models.json の model を書き換えてください。同じモデルをもう一度測るなら --again を付けてください")
    title = f"{label}（{llm.describe(m)}）" if llm.describe(m) else label
    switch(m)
    failed = []
    if "api" in parts:
        print(f"===== {title}: API の課題（114 回呼びます）", flush=True)
        for args in (["eval2.py", "--label", label], ["eval3.py", "--label", label],
                     *(["eval3.py", "--label", f"{label}-r{i}", "--tasks", "a5,a6,a7"] for i in (2, 3))):
            if py(*args, "--model", a.name):
                sys.exit("途中で止まりました。原因を直して同じコマンドを実行すると、続きから始まります")
        n = {"in": 0, "out": 0}
        for d in [HERE / "results" / label, *(HERE / "results3" / f"{label}{s}" for s in ("", "-r2", "-r3"))]:
            for f in d.glob("a*.json"):
                u = json.loads(f.read_text(encoding="utf-8"))["usage"]
                n["in"] += u.get("prompt_tokens") or 0
                n["out"] += u.get("completion_tokens") or 0
        print(f"API の課題の合計: 入力 {n['in']:,} / 出力 {n['out']:,} トークン")
    if "hard" in parts:
        print(f"===== {title}: 難問（52 回呼びます）", flush=True)
        if py("eval5.py", "--label", label, "--model", a.name):
            sys.exit("途中で止まりました。原因を直して同じコマンドを実行すると、続きから始まります")
        us = [json.loads(f.read_text(encoding="utf-8"))["usage"] for f in (HERE / "results5" / label).glob("e*.json")]
        print(f"難問の合計: 入力 {sum(u.get('prompt_tokens') or 0 for u in us):,} / 出力 {sum(u.get('completion_tokens') or 0 for u in us):,} トークン")
        py("grade_e.py", "-v", label)
    if "agent" in parts:
        print(f"===== {title}: OpenCode の課題（{'、'.join(tasks)}）", flush=True)
        for t in tasks:
            if not run_agent(m, t, label, a.minutes):
                failed.append(t)
                if len(failed) == 2 and len(failed) == tasks.index(t) + 1:
                    print("最初の2つが続けて失敗したので止めます")
                    break
    print(f"===== {title} {'完了' if not failed else '失敗あり: ' + ', '.join(failed)}")
    return 1 if failed else 0


def cmd_compare(a):
    for n in a.judges.split(",") if a.judges else []:
        switch(llm.get(n))
        if py("judge.py", a.label1, a.label2, "--judge", n, "--model", n):
            print(f"審査役 {n} は途中で止まりました")
    args = ["grade_auto.py", a.label1, a.label2]
    r4 = a.round4 or [a.label1, a.label2]
    have = [l for l in r4 if any((WORK / f"{t}-{l}" / "time.txt").exists() for t in C)]
    if have:
        with open(HERE / "round4" / "results-d.txt", "w", encoding="utf-8") as f:
            py("round4/grade_d.py", *have, stdout=f)
        args += ["--round4", *r4]
    print("===== 採点（B2 があると、ブラウザで動かすので数分かかります）", flush=True)
    return py(*args)


def cmd_selftest(a):
    return py("selftest.py", *(["--agent"] if a.agent else []))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("models")
    p = sub.add_parser("check")
    p.add_argument("names", nargs="*")
    p = sub.add_parser("run")
    p.add_argument("name", help="models.json の名前")
    p.add_argument("--label", help="結果の名前（省略するとモデルの名前）")
    p.add_argument("--again", action="store_true", help="同じモデルを、別のラベルでもう一度測る")
    p.add_argument("--parts", default="api", help="api、hard、agent、all（既定は api）")
    p.add_argument("--tasks", help="OpenCode の課題を絞る（例: b1,c3）")
    p.add_argument("--minutes", type=float, default=90, help="OpenCode の1課題の上限（分）")
    p = sub.add_parser("compare")
    p.add_argument("label1")
    p.add_argument("label2")
    p.add_argument("--judges", help="審査役のモデル（カンマ区切り。2つ以上がおすすめ）")
    p.add_argument("--round4", nargs=2, metavar=("ラベル1", "ラベル2"), help="C1〜C5 だけ別のラベルで測ったとき")
    p = sub.add_parser("selftest")
    p.add_argument("--agent", action="store_true", help="OpenCode も動かす")
    a = ap.parse_args()
    try:
        sys.exit(globals()["cmd_" + a.cmd](a))
    except llm.LLMError as e:
        sys.exit(str(e))
    except KeyboardInterrupt:
        sys.exit("\n止めました。同じコマンドで続きから始まります")


if __name__ == "__main__":
    main()
