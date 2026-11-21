# python -m trackly(或 briefcase dev)會執行這個檔案,啟動手機 App
# "python -m trackly" (or "briefcase dev") runs this file to start the phone app
from trackly.phone import main

if __name__ == "__main__":
    main().main_loop()          # 一直跑到 App 關掉 / runs until the app is closed
