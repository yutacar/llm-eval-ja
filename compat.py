"""Windows で文字化けや読み込みエラーを起こさないための下準備。ほかのスクリプトの最初で import する。

Windows の Python は、ファイルや画面の文字コードが UTF-8 とは限らない（日本語版は CP932）。
UTF-8 モードで自分を起動し直して、Linux と同じ動きにする。子プロセスにも環境変数で引き継ぐ。
"""
import os, subprocess, sys

if sys.version_info < (3, 10):
    raise SystemExit(f"Python 3.10 以上が必要です（今は {sys.version.split()[0]}、{sys.executable}）。Mac なら brew install python のあと、新しいターミナルで試してください")

if sys.platform == "win32" and not sys.flags.utf8_mode:
    os.environ["PYTHONUTF8"] = "1"
    raise SystemExit(subprocess.call([sys.executable, *sys.orig_argv[1:]]))
