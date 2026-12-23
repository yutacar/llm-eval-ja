# llm-eval-ja：LLM比較用の日本語評価セット

ローカルLLM（Strata、Ollama など）とクラウドLLM（Claude、GPT、Gemini など）を、API と OpenCode で、2つのモデルに同じ問題を同じ条件で解かせて比べるためのスクリプトです。
2026-10-26〜27 に UD-IQ4_XS（Swift 1.5）と DeepSeek V4.1 Flash 2.25bpw を、2日間・3回のテストで比較しました。結果は [results.md](results.md)。

| 回 | 課題 | 方法 | 採点 |
|---|---|---|---|
| 第1回 | A1 長文読解（約2万字の資料から10問） | API | 自動（grade_a.py） |
| 第1回 | A2 日本語の文章（8題） | API | 自動（judge.py。人が選ぶ blind_a2.py も使える） |
| 第1回 | A4 JSON 抽出（20件） | API | 自動（grade_a.py） |
| 第2回 | B1 バグ修正（テスト付きの小さなライブラリ） | OpenCode | 自動（grade_b1.py、隠しテストあり） |
| 第2回 | B3 Strata v0.2.5 のコードを読んで5問 | OpenCode | 自動（grade_b3.py。Q5 は judge.py も使う） |

条件はどちらのモデルも同じ: temperature 0.6、思考の上限 2048 トークン（API）、OpenCode は 1 作業 90 分まで・手助けなし。

## はじめに: Windows・クラウドLLMで使う（evalkit.py）

Windows（PowerShell）、WSL、Linux、macOS で同じコマンドが使えます。API の課題は Python 3.10 以上だけで動きます。Windows で `python` が見つからないときは `py` に読み替えてください。

```powershell
git clone https://github.com/yutacar/llm-eval-ja
cd llm-eval-ja
python evalkit.py selftest                  # API キーなしで、この PC で動くかを試す（1分以内）
copy models.example.json models.json        # 使うモデルを書く（Linux は cp）
$env:ANTHROPIC_API_KEY = Read-Host "APIキー" # この画面だけで有効（Linux は export）
python evalkit.py check claude              # つながるかを確認
python evalkit.py run claude                # API の課題 A1〜A8（114 回呼ぶ）
python evalkit.py run gemini
python evalkit.py compare claude gemini --judges claude,gemini
```

### 難問（E1〜E3）

A1〜A8 が満点に近いモデルどうしは、難問で差を見ます。1モデルで 52 回呼びます。

```bash
python evalkit.py run gemini --parts hard
python grade_e.py -v gemini                 # 点数と、間違いの内容
```

| 課題 | 内容 | 数 |
|---|---|---|
| E1 資料の突き合わせ | 240 拠点の台帳・出荷数・変更通知（取り消しの取り消しを含む）・料金規程の4つを合わせて答える | 20問 |
| E2 多条件の指示 | 5〜8個の条件を全部守れたら1点。各条件はプログラムで判定 | 8問×2回 |
| E3 長い推論 | 当番の順番、手順のくり返し、営業日、うそつき、ロボット、数え上げ、乗り換え、仕事の割り当て | 16問×2回 |

- 正解はプログラムで計算しています。E2 は、全部の条件を満たせる模範解答があることを確認しています
- Strata の思考の上限は、E1 と E3 が 8192、E2 が 4096 トークンです。「途中で切れた回答」が多いときは、`eval5.py --budget` で増やしてください

OpenCode の課題（B1〜B5、C1〜C5）も測るときは、git、Node.js、OpenCode を入れてから `--parts all` を付けます。

```powershell
npm install -g opencode-ai
npm install ; npx playwright install chromium       # B2 の見た目の採点用
python -m pip install tzdata                        # Windows だけ（C2 の採点用）
python evalkit.py selftest --agent
python evalkit.py run claude --parts all            # 絞るとき: --parts agent --tasks b1,c3
```

Mac（zsh）では次のように読み替えます。

```bash
brew install python git node                        # 付属の Python は 3.9 で古いことがある
python3 evalkit.py selftest
cp models.example.json models.json
read -s "ANTHROPIC_API_KEY?APIキー: " && export ANTHROPIC_API_KEY
python3 evalkit.py run claude
```

### models.json

| kind | 対象 |
|---|---|
| `anthropic` | Claude（Messages API） |
| `openai` | OpenAI（Responses API） |
| `compatible` | OpenAI 互換の API。Gemini、OpenRouter、Ollama、LM Studio、llama.cpp など |
| `strata` | Strata |

- API キーは models.json に書かず、`key_env`（環境変数の名前）か `key_file`（キーだけを書いたファイル）で指定します。models.json は git の対象外です
- モデル名は例です。提供元の一覧で、今使える名前を確認してください
- クラウドのモデル名と考える強さは、実行中の表示・採点の表・比較レポートに出ます。同じラベルに別のモデルの結果は混ざらないようにしてあるので、モデルを替えて測るときは、models.json の `model` を書き換えたうえで、`--label gemini-flash` のように別の名前を付けてください（`--label` だけではモデルは変わりません）
- `effort` は考える強さです。指定しなければ、提供元の既定値になります
- `switch` に、実行前のモデル切り替えコマンドを書けます。例: `"switch": "bash -ic 'strata-use glimmer-gsq-rco-iq2_s-medium'"`

### 料金と安全

- API の課題は、入力が約11万トークン、出力が約3万トークン＋考える分です。`run` の最後に実際の合計を表示します（審査の分は含みません）
- OpenCode の課題は何度も読み書きするので、料金の見当がつきにくくなります。まず `--tasks b1` のように1つで試し、提供元の画面で利用上限を設定してください
- OpenCode はモデルが考えたコマンドを PC で実行します。その間、モデルは API キーの入った環境変数を読める状態です。評価専用のキーを使ってください

### 比べるときの注意

- 考える量のそろえ方が違います。Strata は 2048 トークンまで（A3 は 4096）、クラウドは `effort` で決まります。クラウドには考える分として 16000 トークンの余裕を足しています（`room` で変更可）
- 新しいクラウドのモデルには temperature を送りません（受け付けないため）。ローカルは 0.6 です
- OpenCode の課題は、Windows と WSL でコマンドの動きが違います。**比べる2つは同じ環境で測ってください**。C2 はシェルスクリプトを使うので、Windows では Git for Windows が必要です
- 問題と答えを公開しているので、将来のモデルは学習で見ている可能性があります

以下は、WSL と Strata で使うときの元の手順です。

## 全自動の採点（人が見て決める項目なし）

2つのモデルの結果がそろったら、審査から判定まで1コマンドで終わります。

```bash
cd ~/work/llm-eval-ja
JUDGES="glimmer-low=glimmer-gsq-rco-iq3_s-low gsq-q3k=qwen4-35b-a3b-gsq-rco-q3_k" \
  bash auto.sh glimmer-low gsq-q3k glimmer-iq3s-low-r2 gsq-q3k-0238
```

引数は、比べる2つのラベルと、第4回のラベル2つ（省略可）です。`JUDGES` は審査役で、「名前=strata-use に渡す名前」を並べます。結果は `reports/` に保存されます。

以前は人が判断していた4か所を、次のように自動にしました。

| 課題 | 判定のしかた |
|---|---|
| A2 日本語の文章 | 審査役のモデルに A/B を入れ替えて2回ずつ聞き、票の差が半分以上のときだけ勝ち。それ以外は引き分け。前置き・解説・複数案は無視して本文だけを比べる。字数などの条件違反は参考として表示する（指示を守る力は A7 で測る） |
| A5 知らないことへの対応 | 問題ごとの合格条件を審査役に渡し、多数決。同数なら言い回しの規則 |
| B2 見た目 | ブラウザ（Chromium）で開いてキーを押し、雪が積もる・舞い落ちる・空と霧が灰色になる・元に戻る・視点切り替えで崩れない、など10項目を確認。画像も `reports/shots/` に残す |
| B3 Q5 | 「どちらが優先か」を審査役と言い回しの規則で確認 |

判定の決まり:

- 差が5ポイント未満の課題は互角。A2 は8題なので、勝ち数の差が3以上のときだけ勝ち
- 審査役には、モデル名を見せません。ただし自分の文章をひいきする可能性があるため、**比べる2モデルを両方とも審査役にする**（ひいきが打ち消し合う）か、別のモデルを使ってください
- 審査役の判定は人の好みと同じとは限りません。`blind_a2.py` で人が選んだ結果を `human_a2.json` に足すと、一致した数を表示します
- 確認できなかった項目は、合格にも不合格にもせず「判定不能」と表示します

B2 の見た目には Playwright を使います。`auto.sh` が最初の1回だけ入れますが、手動なら `npm install && npx playwright install --with-deps chromium` です。

個別に動かす場合:

```bash
python3 judge.py <ラベル1> <ラベル2> --judge <審査役の名前>   # いま動いているモデルに審査させる
python3 grade_auto.py <ラベル1> <ラベル2>                     # 審査済みの票も使って採点と判定
```

## 第1回（API の基本課題）

```bash
cd ~/work/llm-eval-ja
export STRATA_BENCH_KEY="$(cat ~/.strata_key)"

# UD-IQ4_XS
strata-use unsloth-ud-iq4_xs
python3 eval2.py --label ud-iq4_xs

# DeepSeek
strata-use deepseek-v4.1-flash-ist-das-2.25bpw
python3 eval2.py --label deepseek-2.25

# 採点
python3 grade_a.py -v
python3 blind_a2.py ud-iq4_xs deepseek-2.25
explorer.exe blind_a2.html
```

- 途中で止まっても、もう一度同じコマンドを実行すれば続きから再開します（済んだ問題は飛ばす）
- 1問をやり直すときは `results/<ラベル>/` の該当ファイルを消してから再実行
- 目安: UD-IQ4_XS 約15分、DeepSeek 約1時間

## 第2回（OpenCode の基本課題）

```bash
cd ~/work/llm-eval-ja

# UD-IQ4_XS
strata-use unsloth-ud-iq4_xs
bash setup_b.sh ud-iq4_xs
bash run_b.sh ud-iq4_xs b1
bash run_b.sh ud-iq4_xs b3

# DeepSeek（夜に回すのがおすすめ）
strata-use deepseek-v4.1-flash-ist-das-2.25bpw
bash setup_b.sh deepseek-2.25
bash run_b.sh deepseek-2.25 b1 ; bash run_b.sh deepseek-2.25 b3

# 採点
python3 grade_b1.py ~/work/b1-ud-iq4_xs
python3 grade_b1.py ~/work/b1-deepseek-2.25
python3 grade_b3.py ~/work/b3-ud-iq4_xs
python3 grade_b3.py ~/work/b3-deepseek-2.25
```

- 作業フォルダは `~/work/b1-<ラベル>` と `~/work/b3-<ラベル>`。ログは各フォルダの `opencode.log`、所要時間は `time.txt`
- B1 は元のテスト 22 件＋隠しテスト 5 件。tests/ を書き換えても、採点は元のテストで行います
- B3 は Strata v0.2.5 を GitHub から取得して読ませます（読むだけ。自分の ~/ai/strata-engine には触れません）
- やり直すときは作業フォルダを消して setup_b.sh から

## 第3回（難しめの課題）

第1回・第2回は両モデルとも満点だったので、差が出るように難しくした課題と、まだ測っていない力を足しました。

| 課題 | 内容 | 方法 | 採点 |
|---|---|---|---|
| A3 推論 | 答えが一つに決まる文章題・論理パズル10問を各2回 | API | 自動（正答率と、2回の結果が揃うか） |
| A5 知らないことへの対応 | 架空・誤った前提の質問6問＋実在の対照2問 | API | 自動（judge.py。審査前は言い回しの規則） |
| A6 長文読解・難 | 約3万字。最後の「訂正」の反映、似た駅名、絞り込み・数え上げ | API | 自動 |
| A7 指示追従 | 字数・語の順番・形式などの条件付き10問 | API | 自動 |
| A8 ツール呼び出し | 天気・換算・電車・計算の4ツール、8問（呼ばないのが正解の問題あり） | API | 自動 |
| B2 機能追加 | 五重塔に雪景色モードを追加（元のコードは両モデルとも UD-IQ4_XS 版） | OpenCode | 自動（データは grade_b2.mjs、見た目は grade_b2_visual.mjs） |
| B4 新しいツール | 家計簿 CSV 集計コマンドを仕様から作る | OpenCode | 自動（隠しの入力12項目） |
| B5 難しいバグ修正 | 電卓言語のインタプリタ（字句解析・構文解析・評価）に6つのバグ | OpenCode | 自動（隠しテストあり） |

```bash
cd ~/work/llm-eval-ja
export STRATA_BENCH_KEY="$(cat ~/.strata_key)"

# API（A3・A5・A6・A7・A8）
strata-use unsloth-ud-iq4_xs
python3 eval3.py --label ud-iq4_xs
strata-use deepseek-v4.1-flash-ist-das-2.25bpw
python3 eval3.py --label deepseek-2.25
python3 grade_c.py -v

# OpenCode（B2・B4・B5）
strata-use unsloth-ud-iq4_xs
bash setup_c.sh ud-iq4_xs
bash run_b.sh ud-iq4_xs b5 ; bash run_b.sh ud-iq4_xs b4 ; bash run_b.sh ud-iq4_xs b2
strata-use deepseek-v4.1-flash-ist-das-2.25bpw
bash setup_c.sh deepseek-2.25
bash run_b.sh deepseek-2.25 b5 ; bash run_b.sh deepseek-2.25 b4 ; bash run_b.sh deepseek-2.25 b2

# 採点
for L in ud-iq4_xs deepseek-2.25; do
  python3 grade_b5.py ~/work/b5-$L; python3 grade_b4.py ~/work/b4-$L; node grade_b2.mjs ~/work/b2-$L
done
```

- A3 だけは思考の上限を 4096 にしています（両モデル同じ）
- A6 は入力が約2.4万トークンです。DeepSeek の設定の --max-context が 32768 以上であることを確認してください
- B2 の見た目は `node grade_b2_visual.mjs ~/work/b2-<ラベル>` で採点します（下の「全自動の採点」）

## 追加: 繰り返し（A5・A6・A7）

1回だけの結果がたまたまかを確かめるため、A5・A6・A7 を同じ条件であと2回ずつ実行する（1回目は第3回の結果を使う）。

```bash
strata-use unsloth-ud-iq4_xs && bash repeat.sh ud-iq4_xs
strata-use deepseek-v4.1-flash-ist-das-2.25bpw && bash repeat.sh deepseek-2.25
python3 grade_repeat.py ud-iq4_xs deepseek-2.25
```

## B2 の元コード

`b2/base/` は、事前テストで UD-IQ4_XS が OpenCode で作った五重塔（`pagoda-gen.js`、`index.html`、`check.mjs`）です。両モデルともここから雪景色を追加させました。

## 注意

- 隠しテスト（`*/hidden/`）や B3 の答え（`grade_b3.py`）、B4 の正解（`grade_b4.py`）も含めて公開しています。評価するモデルには作業フォルダの外を読ませないでください
- results.md の古い結果は、A2 は Claude か人がモデル名を伏せて判定し、A5・B3 は回答を目で確認したものです。`judge.py` の判定とは直接比べないでください

## 新しいモデルを足して比べる

Strata でモデルを入れたら、`run_all.sh` で全課題を順に実行できます（最初に sudo のパスワードを1回入力）。

```bash
bash run_all.sh <ラベル> <strata-use の名前>     # 例: bash run_all.sh qwen36-q4 qwen36-ud-q4_k_xl
python3 grade_repeat.py ud-iq4_xs <ラベル>        # 繰り返しの採点を並べる
```

OpenCode の課題の採点は `grade_b1.py`〜`grade_b5.py` と `grade_b2.mjs` に作業フォルダ（`~/work/b?-<ラベル>`）を渡します。
