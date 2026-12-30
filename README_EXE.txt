StraightFighter を EXE にする方法
================================

【結論】
自分の Windows PC で「build_exe.bat」をダブルクリックするだけです。
できあがった dist\StraightFighter.exe を友達に送れば、
友達の PC に Python や pygame-ce が無くても遊べます。
素材（characters / stages / fonts）は EXE の中に全部入ります。

※ EXE は Windows 用です。作るのも Windows PC で行ってください。
※ オンライン対戦は、2人とも同じ最新版の EXE を使ってください。

【準備】
1. StraightFighter.zip を展開する（zip の中から直接実行しない）。
2. Python が入っていること。
   入っていない場合は https://www.python.org/ からインストールし、
   インストール画面で「Add python.exe to PATH」にチェックする。
3. 展開した StraightFighter フォルダの中に、次が全部あることを確認する。
   - build_exe.bat
   - game_common_complete.py
   - requirements.txt
   - characters フォルダ
   - stages フォルダ
   - fonts フォルダ

【作り方】
1. build_exe.bat をダブルクリックする。
2. 最初に pygame-ce と PyInstaller が自動でインストールされる
   （インターネット接続が必要。初回だけ少し時間がかかる）。
3. ビルドが終わるまで数分待つ。黒い画面を閉じない。
4. 「Done!」と出たら完成。dist フォルダが自動で開く。
5. dist\StraightFighter.exe をダブルクリックして、起動するか試す。
6. 友達には、その StraightFighter.exe 1個だけ送ればOK。

【注意】
- EXE のサイズは素材込みで大きめ（数十MB）になります。
- onefile 形式なので、起動時に毎回少しだけ時間がかかります。
- ゲームを更新したら、もう一度 build_exe.bat を実行して
  新しい EXE を作り直してください。

【Windows に止められたら】
自分で作った EXE でも、署名が無いため警告が出ることがあります。
- 青い画面「WindowsによってPCが保護されました」
  →「詳細情報」→「実行」
- ファイルが開けない／ブロックされた
  → EXE を右クリック →「プロパティ」→「許可する」にチェック →「OK」
- ウイルス対策ソフトに消された場合は、無理に無効化せず、
  下の onedir 形式か、従来の zip＋起動.bat 方式を使ってください。

【うまくいかないとき】
- 「py が見つかりません」と出る
  → Python を入れ直し、「Add python.exe to PATH」にチェックする。
- インストールで失敗する
  → インターネット接続を確認して、もう一度 build_exe.bat を実行する。
- ビルドで失敗する
  → build フォルダ、dist フォルダ、StraightFighter.spec を消してから
    もう一度 build_exe.bat を実行する。
- EXE をダブルクリックしても何も起きない
  → build_exe.bat の中の「--windowed」を消して作り直すと、
    エラー内容が黒い画面に表示されるようになります。

【手動で作る場合（build_exe.bat と同じ内容）】
  py -m pip install -r requirements.txt pyinstaller
  py -m PyInstaller --noconfirm --clean --onefile --windowed --name StraightFighter --add-data "characters;characters" --add-data "stages;stages" --add-data "fonts;fonts" game_common_complete.py

【フォルダ形式（onedir）にしたい場合】
onefile の起動が遅い／止められる場合は、上のコマンドの
「--onefile」を「--onedir」に変えてください。
dist\StraightFighter フォルダごと zip にして友達に送ります。
