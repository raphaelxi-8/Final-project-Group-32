"""Toga App:啟動背景的 Flask,用全螢幕 WebView 顯示 Trackly。"""
import toga

from . import server


class Trackly(toga.App):
    def startup(self):
        # self.paths.data = App 自己的私人資料夾(更新 App 不會消失,解除安裝才會刪掉)
        self.server, url = server.start(self.paths.data)

        self.webview = toga.WebView(url=url, style=toga.style.Pack(flex=1))
        self.main_window = toga.MainWindow(title=self.formal_name)
        self.main_window.content = self.webview
        self.main_window.show()

        if toga.platform.current_platform == "android":
            from . import android
            android.setup(self, self.webview)


def main():
    return Trackly()
