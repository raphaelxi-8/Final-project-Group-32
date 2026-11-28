"""Toga App:啟動背景的 Flask,用全螢幕 WebView 顯示 Trackly。
The Toga app: start Flask in the background and show Trackly in a full-screen WebView.
(Toga is BeeWare's library for native app windows on Windows, Android, etc.)"""
import toga

from . import server


class Trackly(toga.App):
    def startup(self):
        """App 一開啟時 Toga 會呼叫這裡 / Toga calls this once when the app opens."""
        # self.paths.data = App 自己的私人資料夾(更新 App 不會消失,解除安裝才會刪掉)
        # self.paths.data = the app's private folder (kept on update, deleted on uninstall)
        self.server, url = server.start(self.paths.data)
        android = toga.platform.current_platform == "android"
        if android:
            # 從通知 / 桌面小工具打開時,直接到那天的 Check List(app.js 讀 ?open=)
            # Opened from a notification / the widget: go straight to that day's Check List (app.js reads ?open=)
            extra = self._impl.native.getIntent().getStringExtra("open")
            if extra:
                url += f"?open={extra}"

        # flex=1:WebView 填滿整個視窗 / flex=1: the WebView fills the whole window
        self.webview = toga.WebView(url=url, style=toga.style.Pack(flex=1))
        self.main_window = toga.MainWindow(title=self.formal_name)
        self.main_window.content = self.webview
        self.main_window.show()

        # Android 才需要的額外設定(電腦上沒有 android 模組,所以在這裡才 import)
        # Extra setup only Android needs (PCs have no "android" module, so import it only here)
        if android:
            from . import alarms
            from . import android as phone
            phone.setup(self, self.webview)
            alarms.install(self)          # 提醒與桌面小工具 / reminders and the home-screen widget


def main():
    """Briefcase 用這個函式建立 App / Briefcase builds the app with this function."""
    return Trackly()
