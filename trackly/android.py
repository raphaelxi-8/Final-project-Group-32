"""只在 Android 上用:補上 Toga 的 WebView 沒有的幾件事。

1. 選照片:網頁裡的 <input type="file">(日記照片、頭像)在 Android WebView 裡
   預設按了沒反應,要由 App 打開系統的選擇器,再把選到的檔案交回網頁。
2. 返回鍵:按手機的返回鍵時,按畫面上的「‹」返回;已經在分頁首頁就把 App 縮到背景。
3. 全螢幕:藏起狀態列與導覽列,畫面延伸到鏡頭挖孔旁,不留白邊;
   再把挖孔的高度告訴網頁,標題才不會被鏡頭擋住。

WebChromeClient 是 Java 的類別,要用 static_proxy 繼承;
所以 pyproject.toml 的 build_gradle_extra_content 要列出 "trackly.android"。

Android only: adds a few things Toga's WebView doesn't do by itself.

1. Photo picking: a web <input type="file"> (journal photo, avatar) does nothing in an
   Android WebView by default; the app has to open the system picker and hand the chosen
   file back to the page.
2. Back key: the phone's back key taps the on-screen "‹"; on a tab's main page it sends
   the app to the background instead.
3. Full screen: hide the status bar and navigation bar and stretch the app next to the
   camera cutout, with no white strips; then tell the page how tall the cutout is, so the
   camera doesn't cover any text.

This file talks to Android's Java classes through Chaquopy (the "java" module):
- static_proxy(JavaClass)  = a Python class that *extends* a Java class. Chaquopy has to
  generate Java code for it at build time, which is why pyproject.toml lists
  "trackly.android" in build_gradle_extra_content.
- dynamic_proxy(Interface) = a Python class that *implements* a Java interface (no build step).
- cast(Type, obj)          = treat a Java object as a more specific type.
"""
from android import R
from android.os import Build
from android.view import KeyEvent, View, ViewGroup, WindowManager
from android.webkit import ValueCallback, WebChromeClient, WebView
from androidx.core.view import OnApplyWindowInsetsListener, ViewCompat, WindowInsetsCompat
from java import Override, cast, dynamic_proxy, jboolean, jint, jvoid, static_proxy
from java.lang import Runnable


class PhotoPicker(static_proxy(WebChromeClient)):
    """網頁要選檔案時,打開系統的檔案 / 相簿選擇器
    When the page wants a file, open the system file / gallery picker."""

    def __init__(self, app):
        super().__init__()
        self.app = app

    # @Override(回傳型別, [參數型別...]):告訴 Java 這個方法覆寫了 WebChromeClient 的同名方法
    # @Override(return type, [argument types...]): tells Java this replaces WebChromeClient's method
    @Override(jboolean, [WebView, ValueCallback, WebChromeClient.FileChooserParams])
    def onShowFileChooser(self, webview, callback, params):
        def done(result_code, data):
            # 一定要回傳(取消也要回 None),不然下次按就打不開了
            # Always answer (None when cancelled too), or the next tap won't open the picker
            callback.onReceiveValue(WebChromeClient.FileChooserParams.parseResult(result_code, data))

        try:
            # 打開選擇器;使用者選完後 Toga 會呼叫 done
            # Open the picker; Toga calls done when the user has chosen
            self.app._impl.start_activity(params.createIntent(), on_complete=done)
        except Exception as e:      # 沒有可用的選擇器 / no picker available
            print(f"Trackly: can't open file chooser: {e}")
            callback.onReceiveValue(None)
        return True

    @Override(jvoid, [WebView, jint])
    def onProgressChanged(self, webview, progress):
        """網頁載入完成:挖孔高度可能在這之前就量好了,再說一次
        The page finished loading: the cutout may have been measured before that, so tell it again."""
        if progress == 100:
            tell_cutout(self.app)


class BackKey(dynamic_proxy(View.OnKeyListener)):
    """返回鍵 → 點畫面上的「‹」;沒有的話(在分頁首頁)把 App 縮到背景
    Back key → tap the on-screen "‹"; if there isn't one (a tab's main page), send the app
    to the background."""

    # 有返回按鈕就點它並回傳 true(這段是在網頁裡執行的 JavaScript)
    # If there's a back button, click it and return true (this is JavaScript run inside the page)
    # 導覽中:先按卡片上的「返回」,沒有就按「晚點再做」
    # During the guided tour: the card's Back button, or else its Later
    PRESS_BACK = ("(function(){var b=document.querySelector('#tutorial:not([hidden]) [data-tut=back]')"
                  "||document.querySelector('#tutorial:not([hidden]) [data-tut=later]')"
                  "||document.querySelector('#view [data-act=back]');"
                  "if(b){b.click();return true}return false})()")

    def __init__(self, app, native_webview):
        super().__init__()
        self.app = app
        self.webview = native_webview

    def onKey(self, view, key_code, event):
        if key_code != KeyEvent.KEYCODE_BACK:
            return False                # 不是返回鍵:交給系統 / not the back key: let Android handle it
        # 按下和放開都會觸發,只在放開時做一次 / fires on press and release; act once, on release
        if event.getAction() == KeyEvent.ACTION_UP:
            self.webview.evaluateJavascript(self.PRESS_BACK, AfterBack(self.app))
        return True                     # 我們處理了 / we handled it


class AfterBack(dynamic_proxy(ValueCallback)):
    """收到 PRESS_BACK 的結果:網頁沒有返回按鈕就把 App 縮到背景
    Gets PRESS_BACK's result: if the page had no back button, send the app to the background."""

    def __init__(self, app):
        super().__init__()
        self.app = app

    def onReceiveValue(self, value):
        if value != "true":
            self.app._impl.native.moveTaskToBack(True)


def tell_cutout(app):
    """把鏡頭挖孔的高度告訴網頁(CSS 變數 --cutout)。很多 Android 的 WebView 不會自己說,
    env(safe-area-inset-top) 一直是 0,最上面的字就會被鏡頭擋住。
    Tell the page how tall the camera cutout is (the CSS variable --cutout). Many Android WebViews
    don't: env(safe-area-inset-top) stays 0 there and the camera would cover the top line."""
    try:
        app.cutout_page.evaluateJavascript(
            f"document.documentElement.style.setProperty('--cutout', '{app.cutout_top:.1f}px')", None)
    except Exception as e:                       # 只是留白,失敗也不要當掉 / only spacing, so never crash over it
        print(f"Trackly: can't tell the page about the cutout: {e}")


def keyboard_height(insets):
    """鍵盤現在佔多高(像素),沒打開就是 0 / how tall the keyboard is right now (pixels), 0 when closed"""
    try:
        return insets.getInsets(WindowInsetsCompat.Type.ime()).bottom
    except Exception as e:                       # 量不到就照舊,不要當掉 / can't tell: as before, never crash
        print(f"Trackly: can't measure the keyboard: {e}")
        return 0


class NoMargins(dynamic_proxy(OnApplyWindowInsetsListener)):
    """Briefcase 的 MainActivity 會把畫面往內縮「狀態列 + 鏡頭挖孔」那麼多;
    狀態列藏起來後,挖孔那一截還在,就變成上面一條白邊。全螢幕時一律不留邊。
    Briefcase's MainActivity shrinks the screen by "status bar + camera cutout" (insets).
    With the status bar hidden the cutout part is still there and shows as a white strip
    at the top, so in full screen we always set the margins to zero.
    只有鍵盤打開時,下面留出鍵盤的高度:網頁變矮,正在打字的欄位和「儲存」才不會被蓋住。
    Only while the keyboard is open, the bottom margin is the keyboard's height: the page gets shorter,
    so the field being typed in and Save aren't hidden behind it.
    挖孔的高度改由 tell_cutout 交給網頁 / the cutout's height goes to the page instead (tell_cutout)."""

    def __init__(self, app):
        super().__init__()
        self.app = app

    def onApplyWindowInsets(self, view, insets):
        params = cast(ViewGroup.MarginLayoutParams, view.getLayoutParams())
        params.setMargins(0, 0, 0, keyboard_height(insets))
        view.setLayoutParams(params)
        cutout = insets.getDisplayCutout()       # 沒有挖孔(或手機橫放)就是 None 或 0 / None or 0 without one (or in landscape)
        # 手機的像素 ÷ density = 網頁的 px / phone pixels ÷ density = the page's px
        density = view.getResources().getDisplayMetrics().density
        self.app.cutout_top = cutout.getSafeInsetTop() / density if cutout else 0.0
        tell_cutout(self.app)
        return insets


def fill_screen(app, activity):
    """讓 App 的畫面延伸到鏡頭挖孔旁邊,並拿掉 Briefcase 留的邊(網頁用 --safe-top 避開鏡頭)
    Stretch the app next to the camera cutout and remove Briefcase's margins (the page's
    --safe-top keeps content clear of the camera)."""
    window = activity.getWindow()
    if Build.VERSION.SDK_INT >= 28:              # Android 9 以上才有挖孔設定 / cutout setting exists from Android 9
        attrs = window.getAttributes()
        attrs.layoutInDisplayCutoutMode = WindowManager.LayoutParams.LAYOUT_IN_DISPLAY_CUTOUT_MODE_SHORT_EDGES
        window.setAttributes(attrs)
    app.no_margins = NoMargins(app)               # 留一個參照,避免被回收 / keep a reference so it isn't garbage-collected
    # 畫面容器(android:id/content)被 Briefcase 往下推了一個狀態列高;它旁邊那條純 View 是狀態列底色
    # Briefcase pushes the content container (android:id/content) down by the status bar
    # height; the plain View next to it is the status bar's background colour, so hide it
    content = activity.findViewById(R.id.content)
    parent = cast(ViewGroup, content.getParent())
    for i in range(parent.getChildCount()):
        child = parent.getChildAt(i)
        if child.getClass().getName() == "android.view.View":
            child.setVisibility(View.GONE)
    ViewCompat.setOnApplyWindowInsetsListener(content, app.no_margins)
    ViewCompat.requestApplyInsets(content)


class Later(dynamic_proxy(Runnable)):
    """把一個 Python 函式包成 Java 的 Runnable,讓 Android 晚一點再執行
    Wraps a Python function as a Java Runnable so Android can run it a bit later."""

    def __init__(self, fn):
        super().__init__()
        self.fn = fn

    def run(self):
        try:
            self.fn()
        except Exception as e:
            print(f"Trackly: delayed step failed: {e!r}")


def fullscreen(app, activity):
    """藏起上面的狀態列與下面的導覽列,App 填滿整個螢幕(從邊緣滑一下會暫時出現)
    Hide the status bar (top) and navigation bar (bottom) so the app fills the screen
    (swiping from the edge shows them for a moment)."""
    try:
        window = activity.getWindow()
        decor = window.getDecorView()
        # Toga 放好畫面之後 Briefcase 會再加一次留邊與狀態列底色,所以等這一輪排版做完再拿掉
        # After Toga places the content, Briefcase adds the margins and status bar colour
        # again, so wait until this layout pass is done (decor.post) before removing them
        app.fill_later = Later(lambda: fill_screen(app, activity))
        decor.post(app.fill_later)
        if Build.VERSION.SDK_INT >= 30:          # Android 11 以上的新寫法 / the newer way, Android 11+
            from android.view import WindowInsets, WindowInsetsController
            window.setDecorFitsSystemWindows(False)
            bars = window.getInsetsController()
            bars.hide(WindowInsets.Type.systemBars())
            bars.setSystemBarsBehavior(WindowInsetsController.BEHAVIOR_SHOW_TRANSIENT_BARS_BY_SWIPE)
        else:                                    # Android 7–10(舊寫法 / the older way)
            decor.setSystemUiVisibility(
                View.SYSTEM_UI_FLAG_IMMERSIVE_STICKY | View.SYSTEM_UI_FLAG_FULLSCREEN
                | View.SYSTEM_UI_FLAG_HIDE_NAVIGATION | View.SYSTEM_UI_FLAG_LAYOUT_STABLE
                | View.SYSTEM_UI_FLAG_LAYOUT_FULLSCREEN | View.SYSTEM_UI_FLAG_LAYOUT_HIDE_NAVIGATION)
    except Exception as e:                       # 做不到全螢幕也不要讓 App 當掉 / never crash just because full screen failed
        print(f"Trackly: can't go fullscreen: {e}")


def setup(app, webview):
    """phone.py 在 Android 上呼叫這裡,一次把上面的東西全部裝好
    phone.py calls this on Android to install everything above at once."""
    # _impl.native = Toga 背後真正的 Android WebView / the real Android WebView behind Toga's
    native = webview._impl.native
    # 照網頁的 <meta viewport> 用手機真正的寬度;不然 WebView 會假裝是 980px 寬的電腦,
    # 畫面變成縮小的「電腦版手機框」。textZoom 固定 100:不讓系統字體大小把版面撐壞
    # (App 自己的設定頁有字體大小)
    # Use the phone's real width as the page's <meta viewport> asks; otherwise the WebView
    # pretends to be a 980px-wide computer and the app looks shrunk. textZoom stays 100 so
    # the system font size can't break the layout (the app has its own font size setting).
    settings = native.getSettings()
    settings.setUseWideViewPort(True)
    settings.setLoadWithOverviewMode(True)
    settings.setTextZoom(100)
    app.cutout_page, app.cutout_top = native, 0.0
    fullscreen(app, app._impl.native)
    app.photo_picker = PhotoPicker(app)          # 留一個參照,避免被回收 / keep a reference so it isn't garbage-collected
    native.setWebChromeClient(app.photo_picker)
    app.back_key = BackKey(app, native)
    native.setOnKeyListener(app.back_key)
