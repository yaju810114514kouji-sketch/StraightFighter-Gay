StraightFighter  Ver. 1.7.7
================
10キャラ（KOMAI / YAJU / KMR / MUR / Shankh / GT / GAKInoShankh / 葛城 / kbtit / ひでし）・35ステージ・連戦アーケードモード入り

【一番簡単な起動方法】
1. zipを展開してください。
2. Pythonをインストールしてください（https://www.python.org/ 、インストール時に Add python.exe to PATH にチェック）。
3. 展開した StraightFighter フォルダの中の「起動.bat」をダブルクリックしてください。
   - 初回は自動で pygame-ce をインストールしてからゲームが起動します。
   - 2回目以降も「起動.bat」ダブルクリックでOKです。
   - PowerShellやコマンドを打つ必要はありません。

【手動で起動する場合】
   py -m pip install -r requirements.txt
   py game_common_complete.py

詳しい技はゲーム内の MOVE LIST で確認できます。
characters / stages / fonts フォルダは game_common_complete.py と同じ場所に置いてください。

オンライン対戦のやり方は README_ONLINE.txt を見てください。
オンライン対戦は無料です。両者とも同じ最新版を使ってください。

【EXEを作りたい場合】
build_exe.bat をダブルクリックすると dist\StraightFighter.exe ができます。
詳しくは README_EXE.txt を見てください。
