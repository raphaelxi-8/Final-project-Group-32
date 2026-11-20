"""只在 Android 上用:補上 Toga 的 WebView 沒有的兩件事。

1. 選照片:網頁裡的 <input type="file">(日記照片、頭像)在 Android WebView 裡
   預設按了沒反應,要由 App 打開系統的選擇器,再把選到的檔案交回網頁。
2. 返回鍵:按手機的返回鍵時,按畫面上的「‹」返回;已經在分頁首頁就把 App 縮到背景。

WebChromeClient 是 Java 的類別,要用 static_proxy 繼承;
所以 pyproject.toml 的 build_gradle_extra_content 要列出 "trackly.android"。
"""
from android.os import Build
from android.view import KeyEvent, View
from android.webkit import ValueCallback, WebChromeClient, WebView
from java import Override, dynamic_proxy, jboolean, static_proxy


class PhotoPicker(static_proxy(WebChromeClient)):
    """網頁要選檔案時,打開系統的檔案 / 相簿選擇器"""

    def __init__(self, app):
        super().__init__()
        self.app = app

    @Override(jboolean, [WebView, ValueCallback, WebChromeClient.FileChooserParams])
    def onShowFileChooser(self, webview, callback, params):
        def done(result_code, data):
            # 一定要回傳(取消也要回 None),不然下次按就打不開了
            callback.onReceiveValue(WebChromeClient.FileChooserParams.parseResult(result_code, data))

        try:
            self.app._impl.start_activity(params.createIntent(), on_complete=done)
        except Exception as e:      # 沒有可用的選擇器
            print(f"Trackly: can't open file chooser: {e}")
            callback.onReceiveValue(None)
        return True


class BackKey(dynamic_proxy(View.OnKeyListener)):
    """返回鍵 → 點畫面上的「‹」;沒有的話(在分頁首頁)把 App 縮到背景"""

    # 有返回按鈕就點它並回傳 true
    PRESS_BACK = ("(function(){var b=document.querySelector('#view [data-act=back]');"
                  "if(b){b.click();return true}return false})()")

    def __init__(self, app, native_webview):
        super().__init__()
        self.app = app
        self.webview = native_webview

    def onKey(self, view, key_code, event):
        if key_code != KeyEvent.KEYCODE_BACK:
            return False
        if event.getAction() == KeyEvent.ACTION_UP:
            self.webview.evaluateJavascript(self.PRESS_BACK, AfterBack(self.app))
        return True


class AfterBack(dynamic_proxy(ValueCallback)):
    def __init__(self, app):
        super().__init__()
        self.app = app

    def onReceiveValue(self, value):
        if value != "true":
            self.app._impl.native.moveTaskToBack(True)


def fullscreen(activity):
    """藏起上面的狀態列與下面的導覽列,App 填滿整個螢幕(從邊緣滑一下會暫時出現)"""
    try:
        window = activity.getWindow()
        decor = window.getDecorView()
        if Build.VERSION.SDK_INT >= 30:          # Android 11 以上的新寫法
            from android.view import WindowInsets, WindowInsetsController
            window.setDecorFitsSystemWindows(False)
            bars = window.getInsetsController()
            bars.hide(WindowInsets.Type.systemBars())
            bars.setSystemBarsBehavior(WindowInsetsController.BEHAVIOR_SHOW_TRANSIENT_BARS_BY_SWIPE)
        else:                                    # Android 7–10
            decor.setSystemUiVisibility(
                View.SYSTEM_UI_FLAG_IMMERSIVE_STICKY | View.SYSTEM_UI_FLAG_FULLSCREEN
                | View.SYSTEM_UI_FLAG_HIDE_NAVIGATION | View.SYSTEM_UI_FLAG_LAYOUT_STABLE
                | View.SYSTEM_UI_FLAG_LAYOUT_FULLSCREEN | View.SYSTEM_UI_FLAG_LAYOUT_HIDE_NAVIGATION)
    except Exception as e:                       # 做不到全螢幕也不要讓 App 當掉
        print(f"Trackly: can't go fullscreen: {e}")


def setup(app, webview):
    native = webview._impl.native
    # 照網頁的 <meta viewport> 用手機真正的寬度;不然 WebView 會假裝是 980px 寬的電腦,
    # 畫面變成縮小的「電腦版手機框」。textZoom 固定 100:不讓系統字體大小把版面撐壞
    # (App 自己的設定頁有字體大小)
    settings = native.getSettings()
    settings.setUseWideViewPort(True)
    settings.setLoadWithOverviewMode(True)
    settings.setTextZoom(100)
    fullscreen(app._impl.native)
    app.photo_picker = PhotoPicker(app)          # 留一個參照,避免被回收
    native.setWebChromeClient(app.photo_picker)
    app.back_key = BackKey(app, native)
    native.setOnKeyListener(app.back_key)
