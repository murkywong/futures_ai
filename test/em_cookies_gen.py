import hashlib
import json
import time
import random
import string
# import requests
from curl_cffi import requests
from custom_session import cffi_session
from typing import Any, Dict, Optional
from pathlib import Path
from fake_useragent import UserAgent

from em_dataUrl_gen import generate_random_canvas_dataurl
# ------------ 配置项 ------------
BACKEND_HOST = ""
BACKEND_URL = f"https://{BACKEND_HOST}/backend/api/webreport"
COOKIE_DOMAIN = ""
# JS 中默认 hash length (i.length) 初始值为 32
HASH_LENGTH = 32
# 90 天（用于 nid/gvi cookie）
NID_GVI_MAX_AGE_SECONDS = 90 * 24 * 3600

# ------------ 工具函数（等价 JS 功能） ------------

# JS 的 r()：随机字符串生成器（字符集与 JS 保持一致）
_JS_R_CHARS = "useandom-26T198340PX75pxJACKVERYMINDBUSHWOLF_GQZbfghjklqvwyzrict"

def js_r(length: int = 21) -> str:
    """等价 JS 中 r(e) 的随机字符串生成（使用 crypto.getRandomValues 或 Math.random()）。
       这里使用 Python 的 random.SystemRandom（更安全）做近似。"""
    rng = random.SystemRandom()
    return "".join(rng.choice(_JS_R_CHARS) for _ in range(length))

def sha256_hex(s: str) -> str:
    """JS o(e) 的等价：SHA-256 返回小写 hex 字符串（JS 实现是一个 pure-js sha256）。"""
    return hashlib.sha256(s.encode("utf-8")).hexdigest()

def s_truncated(value: Any, length: int = HASH_LENGTH) -> str:
    """
    JS 的 s(e) = o(String(e)).slice(0, i.length)
    如果 value 是对象，就先 JSON.stringify，再 sha256，再截取。
    """
    if value is None or (isinstance(value, dict) and len(value) == 0):
        return ""
    if not isinstance(value, str):
        try:
            value = json.dumps(value, separators=(",", ":"), ensure_ascii=False)
        except Exception:
            value = str(value)
    h = sha256_hex(value)
    return h[:length]

# JS 的 u(e)：如果对象有 guid && source === "cookie_or_generated" 则返回 guid，
# 否则返回 s(JSON.stringify(e))。在此我们实现等价逻辑。
def u_equiv(obj: Optional[Dict]) -> str:
    if not obj or (isinstance(obj, dict) and (len(obj) == 0 or obj.get("error"))):
        return ""
    if isinstance(obj, dict) and obj.get("guid") and obj.get("source") == "cookie_or_generated":
        return obj.get("guid")
    return s_truncated(obj)

# 将 JS 的 setCookie(a, t, n, r) 对应为在 requests.Session 中设置 cookie
def set_session_cookie(session: requests.Session, name: str, value: str, domain: str = COOKIE_DOMAIN, path: str = "/",
                       max_age_seconds: Optional[int] = None):
    """
    Requests' cookies don't support Max-Age directly in Cookie object, but we can set cookie with .set().
    For compatibility we store value and domain/path metadata. If you need 'expires', compute epoch and set cookie accordingly.
    """
    session.cookies.set(name, value, domain=domain, path=path)
    # optionally store timestamps in separate cookie names (JS sets nid_create_time). We'll set these too when needed.

# ------------ 主流程：生成 st_nvi、收集指纹并 POST 以拿 nid/gvi ------------

def generate_st_nvi() -> str:
    """
    生成 JS 中的 st_nvi: t = r(); st_nvi = t + o(t).slice(0,4)
    """
    t = js_r()  # 默认长度 21
    suffix = sha256_hex(t)[:4]
    return t + suffix

def build_webreport_payload(
    user_agent: str = None,
    screen_width: int = 1920,
    screen_height: int = 1080,
    language: str = "zh-CN",
    timezone_str: str = "UTC",
    canvas_fp: Optional[dict] = None,
    webgl_fp: Optional[dict] = None,
    font_fp: Optional[dict] = None,
    audio_fp: Optional[dict] = None,
    st_nvi_value: Optional[str] = None
) -> Dict:
    """
    构造与 JS 相同字段名字的请求体（尽量保持与脚本一致）。
    如果你在真实浏览器中获取了 canvas/webgl/font/audio 的细节，传入对应 dict；
    否则可以传 None（JS 的 u(e) 将会转换为空字符串）。
    """
    # webDeviceInfo.screenResolution: "widthXheight"
    screen_res = f"{screen_width}X{screen_height}"
    payload = {
        "osPlatform": "Unknown",
        "sourceType": "WEB",
        "osversion": "Unknown",
        "language": language,
        "timezone": timezone_str,
        "webDeviceInfo": {
            "screenResolution": screen_res,
            "userAgent": user_agent or "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                                       "(KHTML, like Gecko) Chrome/118.0.0.0 Safari/537.36",
            "canvasKey": u_equiv(canvas_fp),
            "webglKey": u_equiv(webgl_fp),
            "fontKey": u_equiv(font_fp),
            "audioKey": u_equiv(audio_fp)
        }
    }
    # st_nvi is sent separately inside e.data.st_nvi in JS; earlier they included st_nvi in e.data
    if st_nvi_value:
        payload["st_nvi"] = st_nvi_value
    return payload

def js_style_json_str(obj):
    return json.dumps(obj, separators=(",", ":"), ensure_ascii=False)

def s_truncated_py(value) -> str:
    """等价 ewtsdk.s(): JSON.stringify -> sha256 -> hex -> slice(0,HASH_LENGTH)"""
    if value is None:
        return ""
    # If value is already a small string (e.g. precomputed hash), keep it
    if isinstance(value, str) and len(value) > 0 and all(c in "0123456789abcdef" for c in value.lower()) and len(value) >= HASH_LENGTH:
        # if looks like a hex hash, return its prefix
        return value[:HASH_LENGTH]
    if isinstance(value, str):
        js_str = value
    else:
        js_str = js_style_json_str(value)
    return hashlib.sha256(js_str.encode("utf-8")).hexdigest()[:HASH_LENGTH]

def u_equiv_for_fp(obj):
    """模拟之前的 u(e)：如果是空/错误则返回空串，否则返回 s_truncated(JSON.stringify(obj))"""
    if not obj or (isinstance(obj, dict) and (len(obj) == 0 or obj.get("error"))):
        return ""
    return s_truncated_py(obj)
# ----------------- 新的 build_webreport_payload_for_fp -----------------
# def build_webreport_payload_for_fp(
#     fp: dict,
#     st_nvi_value: str,
#     fallback_user_agent: str = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
#                                "(KHTML, like Gecko) Chrome/118.0.0.0 Safari/537.36",
#     fallback_language: str = "zh-CN",
#     fallback_timezone: str = "Asia/Shanghai"
# ) -> dict:

def build_webreport_payload_for_fp(
    fp: dict,
    st_nvi_value: str,
    fallback_user_agent = UserAgent(browsers=['Edge', 'Chrome', 'Firefox']).random,
    fallback_language: str = "zh-CN",
    fallback_timezone: str = "Asia/Shanghai"
) -> dict:

    """
    fp: the Playwright-collected fingerprint dict, expected keys:
        - canvasFingerprint (dict)
        - webglFingerprint (dict)
        - fontFingerprint (dict)
        - audioFingerprint (dict)
        - navigator (dict)  optional: userAgent/platform/languages/language
        - screen (dict)     optional: width/height/colorDepth/pixelRatio
    st_nvi_value: st_nvi string (must be set as cookie too)
    Returns a payload dict ready to post to /backend/api/webreport
    """
    # Prefer navigator.userAgent if provided
    nav = fp.get("navigator", {}) if isinstance(fp, dict) else {}
    screen = fp.get("screen", {}) if isinstance(fp, dict) else {}

    user_agent = nav.get("userAgent") or fallback_user_agent
    language = nav.get("language") or fallback_language
    timezone = fallback_timezone

    # Compute keys the same way ewtsdk.s() would
    canvas_key = u_equiv_for_fp(fp.get("canvasFingerprint"))
    webgl_key  = u_equiv_for_fp(fp.get("webglFingerprint"))
    font_key   = u_equiv_for_fp(fp.get("fontFingerprint"))
    audio_key  = u_equiv_for_fp(fp.get("audioFingerprint"))

    # screen resolution string as in original script
    sw = screen.get("width") or screen.get("availWidth") or 1920
    sh = screen.get("height") or screen.get("availHeight") or 1080
    screen_res = f"{sw}X{sh}"

    payload = {
        "osPlatform": nav.get("platform", "Unknown"),
        "sourceType": "WEB",
        "osversion": "Unknown",
        "language": language,
        "timezone": timezone,
        "webDeviceInfo": {
            "screenResolution": screen_res,
            "userAgent": user_agent,
            "canvasKey": canvas_key,
            "webglKey": webgl_key,
            "fontKey": font_key,
            "audioKey": audio_key
        },
        # include navigator + screen for completeness (server may use them)
        "navigator": {
            "userAgent": user_agent,
            "platform": nav.get("platform"),
            "languages": nav.get("languages"),
            "language": language
        },
        "screen": {
            "width": sw,
            "height": sh,
            "colorDepth": screen.get("colorDepth"),
            "pixelRatio": screen.get("pixelRatio")
        },
        # st_nvi in body as ewtsdk sometimes does (cookie should also be set)
        "st_nvi": st_nvi_value
    }
    return payload

def request_webreport_and_set_cookies(session: requests.Session,
                                      payload: Dict,
                                      backend_url: str = BACKEND_URL,
                                      referer: str = "",
                                      time_str: str = str(int(time.time() * 1000))):
    """
    使用 session POST 到后端并根据返回设置 nid 和 gvi cookie（若返回中包含）。
    模拟 JS 中的 XHR withCredentials 并设置 headers（User-Agent 等）。
    返回 (success_flag, json_response_or_error)
    """
    headers = {
        "Content-Type": "application/json;charset=UTF-8",
        "Accept": "application/json, text/plain, */*",
        "Referer": referer,
        # 你可以自定义 UA 以匹配真实浏览器
        "User-Agent": payload.get("webDeviceInfo", {}).get("userAgent", ""),
        # Access-Control-Allow-Origin header set by JS (but not necessary from client); server decides.
    }
    try:
        resp = session.post(backend_url, headers=headers, json=payload, timeout=10)
    except Exception as ex:
        return False, f"network error: {ex}"

    try:
        j = resp.json()
    except Exception as ex:
        return False, f"invalid json response: {ex}; status={resp.status_code}; text={resp.text[:500]}"
    
    # JS 检查: if (n && "0" === n.returnCode && n.data) { n.data.nid && setCookie('nid', n.data.nid, 90, 'eastmoney.com'); ... }
    # time_str = str(int(time.time() * 1000))
    if j and str(j.get("returnCode")) == "0" and j.get("data"):
        data = j["data"]

        if data.get("nid"):
            # set nid cookie with 90 days
            set_session_cookie(session, "nid18", data["nid"], domain=COOKIE_DOMAIN)
            # set_session_cookie(session, "nid_create_time", str(int(time.time() * 1000)), domain=COOKIE_DOMAIN)
            set_session_cookie(session, "nid18_create_time", time_str, domain=COOKIE_DOMAIN)
        if data.get("gvi"):
            # set_session_cookie(session, "gvi", data["gvi"], domain=COOKIE_DOMAIN)
            # set_session_cookie(session, "gvi_create_time", time_str, domain=COOKIE_DOMAIN)
            set_session_cookie(session, "gviem", data["gvi"], domain=COOKIE_DOMAIN)
            set_session_cookie(session, "gviem_create_time", time_str, domain=COOKIE_DOMAIN)


        
        return True, j
    else:
        # 返回不是成功格式
        return False, j

'''
# ------------ 示例主函数 ------------
def cookies_generator():
    session = requests.Session()

    # 1) 尝试读取已有 st_nvi cookie（JS l("st_nvi")）
    existing_st_nvi = session.cookies.get("st_nvi", domain=COOKIE_DOMAIN)
    if not existing_st_nvi:
        st_nvi_value = generate_st_nvi()
        # JS 将 st_nvi 存 365 天
        set_session_cookie(session, "st_nvi", st_nvi_value, domain=COOKIE_DOMAIN)
        # 也在全局 window.st_nvi 中赋值——对于 Python 没必要
    else:
        st_nvi_value = existing_st_nvi

    # 2) 构造一个尽可能相似的 payload。若你有真实指纹（canvas/webgl/font/audio），把它们传进来。
    payload = build_webreport_payload(
        user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                   "(KHTML, like Gecko) Chrome/118.0.0.0 Safari/537.36",
        screen_width=1920,
        screen_height=1080,
        language="zh-CN",
        timezone_str="Asia/Shanghai",
        canvas_fp=None,   # 若你能从浏览器获得 canvas details, 填入 dict
        webgl_fp=None,
        font_fp=None,
        audio_fp=None,
        st_nvi_value=st_nvi_value
    )

    success, resp = request_webreport_and_set_cookies(session, payload)
    print("Request success:", success)
    print("Response (truncated):", (resp if isinstance(resp, str) else json.dumps(resp) )[:1000])

    cookie_str = "; ".join([f"{c.name}={c.value}" for c in session.cookies])
    print(cookie_str)
    return cookie_str

    # 查看 session 中的 cookie
    # print("Session cookies now:")
    # for c in session.cookies:
    #     print(" -", c.name, "=", c.value, "; domain=", c.domain, "; path=", c.path)

    # 你可以用 session 去访问需要该 cookie 的页面 / 资源：
    # r = session.get("https://www.eastmoney.com", headers={"User-Agent": payload["webDeviceInfo"]["userAgent"]})
    # print(r.status_code, r.text[:500])
'''

def generate_dynamic_fingerprint_data(ua: str= None) -> Dict[str, Any]:
    """生成动态的指纹数据，每次调用都会不同"""
    import datetime
    
    # 常见的屏幕分辨率
    screen_resolutions = ["1920X1080", "1366X768", "1536X864", "1440X900", "1280X720", "1600X900"]
    
    # 常见的WebGL渲染器
    webgl_renderers = [
        "ANGLE (AMD, AMD Radeon 780M Graphics (0x00001900) Direct3D11 vs_5_0 ps_5_0, D3D11)",
        "ANGLE (Intel, Intel(R) Iris(TM) Plus Graphics Direct3D11 vs_5_0 ps_5_0)",
        "ANGLE (NVIDIA, NVIDIA GeForce RTX 3060 Direct3D11 vs_5_0 ps_5_0)",
        "ANGLE (AMD, AMD Radeon RX 6700 XT Direct3D11 vs_5_0 ps_5_0)"
    ]
    
    # 常见的字体列表
    common_fonts = [
        "Arial", "Times New Roman", "Verdana", "Courier New", "Georgia",
        "Tahoma", "Trebuchet MS", "Impact", "Comic Sans MS", "Segoe UI",
        "Arial Black", "Arial Narrow", "Calibri", "Cambria"
    ]
    
    # 随机选择检测到的字体
    detected_fonts = random.sample(common_fonts, random.randint(8, 12))
    checked_fonts = random.randint(12, 16)
    
    
    # 生成WebGL指纹数据
    webgl_data = {
        "vendor": random.choice(["Google Inc. (AMD)", "Google Inc. (Intel)", "Google Inc. (NVIDIA)"]),
        "renderer": random.choice(webgl_renderers),
        "version": "WebGL 1.0 (OpenGL ES 2.0 Chromium)",
        "shadingLanguageVersion": "WebGL GLSL ES 1.0 (OpenGL ES GLSL ES 1.0 Chromium)",
        "maxTextureSize": random.choice([16384, 8192, 4096]),
        "maxViewportDims": [32767, 32767]
    }
    
    # 生成字体指纹数据
    font_data = {
        "detected": detected_fonts,
        "checked": checked_fonts,
        "detectedCount": len(detected_fonts)
    }
    
    # 生成音频指纹数据
    audio_data = {
        "sampleRate": 44100,
        "state": "running"
    }
    
    # 生成navigator数据
    navigator_data = {
        # "userAgent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/140.0.0.0 Safari/537.36",
        "userAgent": ua or UserAgent(browsers=['Edge', 'Chrome', 'Firefox']).random,
        "platform": "Win32",
        "languages": ["zh-CN"],
        "language": "zh-CN"
    }
    
    # 生成屏幕数据
    screen_data = {
        "width": int(random.choice(screen_resolutions).split('X')[0]),
        "height": int(random.choice(screen_resolutions).split('X')[1]),
        "colorDepth": 24,
        "pixelRatio": round(random.uniform(1.0, 2.0), 1)
    }

    # 修正时间戳格式
    current_time = datetime.datetime.now(datetime.UTC)
    timestamp_str = current_time.strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"
    
    return {
        "webglFingerprint": webgl_data,
        "fontFingerprint": font_data,
        "audioFingerprint": audio_data,
        "navigator": navigator_data,
        "screen": screen_data,
        "timestamp": timestamp_str
    }

# def cookies_generator(fp: Optional[Dict] = None) -> Dict:
def cookies_generator() -> Dict:
    """
    使用 Playwright 收集到的 fp（若有）去构造 payload、发送请求并返回结果与 session cookies。
    返回 dict: { "success": bool, "response": resp_json_or_error, "cookies": {name: value, ...} }
    """
    # session = requests.Session()
    session = cffi_session()

    # p = Path("fingerprints.json")
    # try:
    #     with p.open("r", encoding="utf-8") as f:
    #         fp = json.load(f)
    # except FileNotFoundError:
    #     fp = None   

    # 生成真的 canvas dataURL
    fp, key = generate_random_canvas_dataurl()
    # 生成一个假的的 canvas dataURL
    # fp = generate_fake_canvas_dataurl()

    # fp['canvasFingerprint'] = fp_new['canvasFingerprint']

    # 1) 读取或生成 st_nvi（与 JS 行为一致）
    existing_st_nvi = session.cookies.get("st_nvi", domain=COOKIE_DOMAIN)
    time_str = str(int(time.time() * 1000))
    if not existing_st_nvi:
        st_nvi_value = generate_st_nvi()
        # 按 JS 的行为：先写 cookie（365 天），这里只写值（requests cookie 没 expires 字段）
        set_session_cookie(session, "st_nvi", st_nvi_value, domain=COOKIE_DOMAIN)
        # JS 还会写创建时间 nid_create_time/gvi_create_time；我们也写一个 st_nvi_create_time 有助于一致性
        set_session_cookie(session, "st_nvi_create_time", time_str, domain=COOKIE_DOMAIN)
    else:
        st_nvi_value = existing_st_nvi

    # 2) 构造 payload：如果提供了 fp 则用它，否则回退到旧行为（None -> 空串）
    if fp:
        # 生成其他的指纹信息
        fp.update(generate_dynamic_fingerprint_data(ua= session.headers['User-Agent']))
        # print(fp)
        # 使用更健壮的构造器：会把 fp 内部对象转换为 canvasKey/webglKey/fontKey/audioKey
        # payload = build_webreport_payload_for_fp(fp, st_nvi_value)
        payload = build_webreport_payload_for_fp(fp, st_nvi_value, fp.get("navigator", {}).get("userAgent"), fp.get("navigator", {}).get("language"))
        ua = payload['webDeviceInfo']['userAgent']
        # print(ua, fp.get("navigator", {}).get("userAgent"))
    else:
        # 兼容旧接口：保持之前的 build_webreport_payload（会把 None -> ""）
        ua = UserAgent(browsers=['Edge', 'Chrome', 'Firefox']).random
        payload = build_webreport_payload(
            # user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
            #            "(KHTML, like Gecko) Chrome/118.0.0.0 Safari/537.36",
            user_agent= ua,
            screen_width=1920,
            screen_height=1080,
            language="zh-CN",
            timezone_str="Asia/Shanghai",
            canvas_fp=None,
            webgl_fp=None,
            font_fp=None,
            audio_fp=None,
            st_nvi_value=st_nvi_value
        )

    # 3) 请求后端并把返回的 nid/gvi 写入 session (request_webreport_and_set_cookies 需要使用同一个 session)
    success, resp = request_webreport_and_set_cookies(session, payload, time_str = time_str)

    # print("Request success:", success)
    # print("Response (truncated):", (resp if isinstance(resp, str) else json.dumps(resp) )[:1000])
    # print(resp.get('data'))
    if not success or not resp.get('data'):
        print('generate new cookies failed...')
        return None, None, None
    # print(session.cookies)
    # cookie_str = "; ".join([f"{c.name}={c.value}" for c in session.cookies])  这行是原版requests的处理
    # 使用 .items() 方法进行迭代
    # name 对应 c.name，value 对应 c.value
    # cookie_str = "; ".join([f"{name}={value}" for name, value in session.cookies.items()])
    cookie_str = "; ".join(
        f"{k}={v}"
        for k, v in dict(session.cookies.items()).items()
    )


    # print(session.cookies['nid'])
    # print(cookie_str)
    return f"qgqp_b_id={''.join(random.choice('0123456789abcdef') for _ in range(32))}; fullscreengg=1; fullscreengg2=1; {cookie_str}", ua, session.cookies['nid18']


##################################################################################################################

if __name__ == "__main__":
    # print(fake_cookies_generator())
    # print(cookies_generator())
    new_cookies, new_ua, _ = cookies_generator()
    print(new_cookies, new_ua)
