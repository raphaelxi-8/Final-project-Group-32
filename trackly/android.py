"""只在 Android 上用:補上 Toga 的 WebView 沒有的幾件事。

1. 選照片:網頁裡的 <input type="file">(日記照片、頭像)在 Android WebView 裡
   預設按了沒反應,要由 App 打開系統的選擇器,再把選到的檔案交回網頁。
2. 返回鍵:按手機的返回鍵時,按畫面上的「‹」返回;已經在分頁首頁就把 App 縮到背景。
3. 全螢幕:藏起狀態列與導覽列,畫面延伸到鏡頭挖孔旁,不留白邊。

WebChromeClient 是 Java 的類別,要用 static_proxy 繼承;
所以 pyproject.toml 的 build_gradle_extra_content 要列出 "trackly.android"。
"""
from android import R
from android.os import Build
from android.view import KeyEvent, View, ViewGroup, WindowManager
from android.webkit import ValueCallback, WebChromeClient, WebView
from androidx.core.view import OnApplyWindowInsetsListener, ViewCompat
from java import Override, cast, dynamic_proxy, jboolean, static_proxy
from java.lang import Runnable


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


class NoMargins(dynamic_proxy(OnApplyWindowInsetsListener)):
    """Briefcase 的 MainActivity 會把畫面往內縮「狀態列 + 鏡頭挖孔」那麼多;
    狀態列藏起來後,挖孔那一截還在,就變成上面一條白邊。全螢幕時一律不留邊。"""

    def onApplyWindowInsets(self, view, insets):
        params = cast(ViewGroup.MarginLayoutParams, view.getLayoutParams())
        params.setMargins(0, 0, 0, 0)
        view.setLayoutParams(params)
        return insets


def fill_screen(app, activity):
    """讓 App 的畫面延伸到鏡頭挖孔旁邊,並拿掉 Briefcase 留的邊(網頁的 safe-area 會自己避開鏡頭)"""
    window = activity.getWindow()
    if Build.VERSION.SDK_INT >= 28:              # Android 9 以上才有挖孔設定
        attrs = window.getAttributes()
        attrs.layoutInDisplayCutoutMode = WindowManager.LayoutParams.LAYOUT_IN_DISPLAY_CUTOUT_MODE_SHORT_EDGES
        window.setAttributes(attrs)
    app.no_margins = NoMargins()                 # 留一個參照,避免被回收
    # 畫面容器(android:id/content)被 Briefcase 往下推了一個狀態列高;它旁邊那條純 View 是狀態列底色
    content = activity.findViewById(R.id.content)
    parent = cast(ViewGroup, content.getParent())
    for i in range(parent.getChildCount()):
        child = parent.getChildAt(i)
        if child.getClass().getName() == "android.view.View":
            child.setVisibility(View.GONE)
    ViewCompat.setOnApplyWindowInsetsListener(content, app.no_margins)
    ViewCompat.requestApplyInsets(content)


class Later(dynamic_proxy(Runnable)):
    def __init__(self, fn):
        super().__init__()
        self.fn = fn

    def run(self):
        try:
            self.fn()
        except Exception as e:
            print(f"Trackly: can't fill the cutout area: {e}")


def fullscreen(app, activity):
    """藏起上面的狀態列與下面的導覽列,App 填滿整個螢幕(從邊緣滑一下會暫時出現)"""
    try:
        window = activity.getWindow()
        decor = window.getDecorView()
        # Toga 放好畫面之後 Briefcase 會再加一次留邊與狀態列底色,所以等這一輪排版做完再拿掉
        app.fill_later = Later(lambda: fill_screen(app, activity))
        decor.post(app.fill_later)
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
    fullscreen(app, app._impl.native)
    app.photo_picker = PhotoPicker(app)          # 留一個參照,避免被回收
    native.setWebChromeClient(app.photo_picker)
    app.back_key = BackKey(app, native)
    native.setOnKeyListener(app.back_key)
