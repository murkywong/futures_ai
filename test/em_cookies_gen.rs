
use std::collections::HashMap;
use std::error::Error;
use std::time::{SystemTime, UNIX_EPOCH};

use rand::seq::SliceRandom;
use rand::{rng, Rng};
use serde_json::{json, Value};
use sha2::{Digest, Sha256};
use wreq::cookie::{CookieStore, Jar};
use wreq::header::HeaderValue;
use wreq::Client;
use url::Url;

use crate::custom_session::chrome_session;
use crate::em_dataUrl_gen::generate_random_canvas_dataurl;

// ==================== 配置 ====================

pub const BACKEND_HOST: &str = ""; // 填写后端域名
pub const COOKIE_DOMAIN: &str = ""; // 填写 Cookie 域名

pub const HASH_LENGTH: usize = 32;
pub const NID_GVI_MAX_AGE_SECONDS: u64 = 90 * 24 * 3600;

// ==================== 工具函数 ====================

pub fn current_timestamp_ms() -> String {
    SystemTime::now().duration_since(UNIX_EPOCH).unwrap().as_millis().to_string()
}

pub fn sha256_hex(value: &str) -> String {
    format!("{:x}", Sha256::digest(value.as_bytes()))
}

pub fn s_truncated(value: &Value, length: usize) -> String {
    if value.is_null() || value.as_object().is_some_and(|v| v.is_empty()) {
        return String::new();
    }

    let text = match value {
        Value::String(s) => s.clone(),
        _ => serde_json::to_string(value).unwrap_or_default(),
    };

    sha256_hex(&text).chars().take(length).collect()
}

pub fn s_truncated_py(value: &Value) -> String {
    if value.is_null() {
        return String::new();
    }

    if let Some(s) = value.as_str() {
        if s.len() >= HASH_LENGTH && s.chars().all(|c| c.is_ascii_hexdigit()) {
            return s[..HASH_LENGTH].to_string();
        }
    }

    s_truncated(value, HASH_LENGTH)
}

fn is_truthy(value: &Value) -> bool {
    match value {
        Value::Null => false,
        Value::Bool(v) => *v,
        Value::Number(v) => v.as_f64().map_or(true, |n| n != 0.0),
        Value::String(v) => !v.is_empty(),
        Value::Array(v) => !v.is_empty(),
        Value::Object(v) => !v.is_empty(),
    }
}

fn has_error(obj: &Value) -> bool {
    obj.get("error").is_some_and(is_truthy)
}

pub fn u_equiv(obj: &Value) -> String {
    if obj.is_null() || obj.as_object().is_some_and(|v| v.is_empty()) || has_error(obj) {
        return String::new();
    }

    if let Some(guid) = obj.get("guid").and_then(Value::as_str) {
        if !guid.is_empty() && obj.get("source").and_then(Value::as_str) == Some("cookie_or_generated") {
            return guid.to_string();
        }
    }

    s_truncated(obj, HASH_LENGTH)
}

pub fn u_equiv_for_fp(obj: &Value) -> String {
    if obj.is_null() || obj.as_object().is_some_and(|v| v.is_empty()) || has_error(obj) {
        return String::new();
    }

    s_truncated_py(obj)
}

pub fn js_style_json_str(value: &Value) -> String {
    serde_json::to_string(value).unwrap_or_default()
}

pub fn js_r(length: usize) -> String {
    const CHARS: &[u8] = b"useandom-26T198340PX75pxJACKVERYMINDBUSHWOLF_GQZbfghjklqvwyzrict";

    let mut random = rng();
    (0..length)
        .map(|_| CHARS[random.random_range(0..CHARS.len())] as char)
        .collect()
}

pub fn generate_st_nvi() -> String {
    let value = js_r(21);
    let suffix = &sha256_hex(&value)[..4];
    format!("{value}{suffix}")
}

pub fn generate_random_hex(length: usize) -> String {
    const CHARS: &[u8] = b"0123456789abcdef";
    let mut random = rng();

    (0..length)
        .map(|_| CHARS[random.random_range(0..CHARS.len())] as char)
        .collect()
}

// ==================== User-Agent ====================

pub fn random_user_agent() -> String {
    const USER_AGENTS: &[&str] = &[
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/147.0.0.0 Safari/537.36 Edg/147.0.0.0",
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/147.0.0.0 Safari/537.36",
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:147.0) Gecko/20100101 Firefox/147.0",
    ];

    let mut random = rng();
    USER_AGENTS[random.random_range(0..USER_AGENTS.len())].to_string()
}

// ==================== 动态指纹 ====================

pub fn generate_dynamic_fingerprint_data(ua: Option<&str>) -> Value {
    let mut random = rng();

    let screen_resolutions = [
        "1920X1080", "1366X768", "1536X864",
        "1440X900", "1280X720", "1600X900",
    ];

    let webgl_renderers = [
        "ANGLE (AMD, AMD Radeon 780M Graphics (0x00001900) Direct3D11 vs_5_0 ps_5_0, D3D11)",
        "ANGLE (Intel, Intel(R) Iris(TM) Plus Graphics Direct3D11 vs_5_0 ps_5_0)",
        "ANGLE (NVIDIA, NVIDIA GeForce RTX 3060 Direct3D11 vs_5_0 ps_5_0)",
        "ANGLE (AMD, AMD Radeon RX 6700 XT Direct3D11 vs_5_0 ps_5_0)",
    ];

    let vendors = [
        "Google Inc. (AMD)",
        "Google Inc. (Intel)",
        "Google Inc. (NVIDIA)",
    ];

    let common_fonts = [
        "Arial", "Times New Roman", "Verdana", "Courier New",
        "Georgia", "Tahoma", "Trebuchet MS", "Impact",
        "Comic Sans MS", "Segoe UI", "Arial Black",
        "Arial Narrow", "Calibri", "Cambria",
    ];

    let mut detected_fonts: Vec<&str> = common_fonts.to_vec();
    detected_fonts.shuffle(&mut random);

    let detected_count = random.random_range(8..=12);
    detected_fonts.truncate(detected_count);

    let checked_fonts = random.random_range(12..=16);

    let width_resolution = screen_resolutions[random.random_range(0..screen_resolutions.len())];
    let height_resolution = screen_resolutions[random.random_range(0..screen_resolutions.len())];

    let width: u32 = width_resolution.split('X').next().unwrap().parse().unwrap();
    let height: u32 = height_resolution.split('X').nth(1).unwrap().parse().unwrap();

    let timestamp = chrono::Utc::now().format("%Y-%m-%dT%H:%M:%S%.3fZ").to_string();
    let max_texture_size = [16384, 8192, 4096][random.random_range(0..3)];
    let vendor = vendors[random.random_range(0..vendors.len())];
    let renderer = webgl_renderers[random.random_range(0..webgl_renderers.len())];
    let pixel_ratio = random.random_range(10..=20) as f64 / 10.0;
    let user_agent = ua.map(str::to_string).unwrap_or_else(random_user_agent);

    json!({
        "webglFingerprint": {
            "vendor": vendor,
            "renderer": renderer,
            "version": "WebGL 1.0 (OpenGL ES 2.0 Chromium)",
            "shadingLanguageVersion": "WebGL GLSL ES 1.0 (OpenGL ES GLSL ES 1.0 Chromium)",
            "maxTextureSize": max_texture_size,
            "maxViewportDims": [32767, 32767]
        },
        "fontFingerprint": {
            "detected": detected_fonts,
            "checked": checked_fonts,
            "detectedCount": detected_count
        },
        "audioFingerprint": {
            "sampleRate": 44100,
            "state": "running"
        },
        "navigator": {
            "userAgent": user_agent,
            "platform": "Win32",
            "languages": ["zh-CN"],
            "language": "zh-CN"
        },
        "screen": {
            "width": width,
            "height": height,
            "colorDepth": 24,
            "pixelRatio": pixel_ratio
        },
        "timestamp": timestamp
    })
}

// ==================== Payload 构造 ====================

pub fn build_webreport_payload_for_fp(
    fp: &Value,
    st_nvi_value: &str,
    fallback_user_agent: Option<&str>,
    fallback_language: Option<&str>,
    fallback_timezone: &str,
) -> Value {
    let nav = fp.get("navigator").cloned().unwrap_or_else(|| json!({}));
    let screen = fp.get("screen").cloned().unwrap_or_else(|| json!({}));

    let user_agent = nav.get("userAgent")
        .and_then(Value::as_str)
        .filter(|s| !s.is_empty())
        .map(str::to_string)
        .unwrap_or_else(|| fallback_user_agent.unwrap_or("").to_string());

    let language = nav.get("language")
        .and_then(Value::as_str)
        .filter(|s| !s.is_empty())
        .map(str::to_string)
        .unwrap_or_else(|| fallback_language.unwrap_or("zh-CN").to_string());

    let sw = screen.get("width")
        .or_else(|| screen.get("availWidth"))
        .and_then(Value::as_u64)
        .filter(|v| *v > 0)
        .unwrap_or(1920);

    let sh = screen.get("height")
        .or_else(|| screen.get("availHeight"))
        .and_then(Value::as_u64)
        .filter(|v| *v > 0)
        .unwrap_or(1080);

    let canvas_key = fp.get("canvasFingerprint").map(u_equiv_for_fp).unwrap_or_default();
    let webgl_key = fp.get("webglFingerprint").map(u_equiv_for_fp).unwrap_or_default();
    let font_key = fp.get("fontFingerprint").map(u_equiv_for_fp).unwrap_or_default();
    let audio_key = fp.get("audioFingerprint").map(u_equiv_for_fp).unwrap_or_default();

    json!({
        "osPlatform": nav.get("platform").cloned().unwrap_or(json!("Unknown")),
        "sourceType": "WEB",
        "osversion": "Unknown",
        "language": language,
        "timezone": fallback_timezone,
        "webDeviceInfo": {
            "screenResolution": format!("{sw}X{sh}"),
            "userAgent": user_agent,
            "canvasKey": canvas_key,
            "webglKey": webgl_key,
            "fontKey": font_key,
            "audioKey": audio_key
        },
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
        "st_nvi": st_nvi_value
    })
}

pub fn build_webreport_payload(user_agent: &str, st_nvi_value: &str) -> Value {
    json!({
        "osPlatform": "Unknown",
        "sourceType": "WEB",
        "osversion": "Unknown",
        "language": "zh-CN",
        "timezone": "Asia/Shanghai",
        "webDeviceInfo": {
            "screenResolution": "1920X1080",
            "userAgent": user_agent,
            "canvasKey": "",
            "webglKey": "",
            "fontKey": "",
            "audioKey": ""
        },
        "st_nvi": st_nvi_value
    })
}

// ==================== Cookie 操作 ====================

pub fn set_session_cookie(jar: &Jar, name: &str, value: &str, domain: &str, base_url: &str) {
    let host = if domain.trim().is_empty() {
        Url::parse(base_url)
            .ok()
            .and_then(|u| u.host_str().map(str::to_string))
            .unwrap_or_default()
    } else {
        domain.trim_start_matches('.').to_string()
    };

    if host.is_empty() {
        return;
    }

    let url = format!("https://{host}/");
    let cookie = format!("{name}={value}; Path=/");
    jar.add(&cookie, &url);
}

pub fn get_cookie(jar: &Jar, url: &Url, name: &str) -> Option<String> {
    let header = jar.cookies(url)?;
    let cookies = header.to_str().ok()?;

    cookies.split(';').find_map(|item| {
        let mut parts = item.trim().splitn(2, '=');
        let key = parts.next()?;
        let value = parts.next()?;
        (key == name).then(|| value.to_string())
    })
}

pub fn get_cookie_string(jar: &Jar, url: &Url) -> String {
    jar.cookies(url)
        .and_then(|v| v.to_str().ok().map(str::to_string))
        .unwrap_or_default()
}

// ==================== WebReport 请求 ====================

pub async fn request_webreport_and_set_cookies(
    client: &Client,
    jar: &Jar,
    payload: &Value,
    backend_url: &str,
    referer: &str,
    time_str: &str,
) -> Result<(bool, Value), String> {
    let mut headers = wreq::header::HeaderMap::new();

    headers.insert("Content-Type", HeaderValue::from_static("application/json;charset=UTF-8"));
    headers.insert("Accept", HeaderValue::from_static("application/json, text/plain, */*"));

    if !referer.is_empty() {
        if let Ok(value) = HeaderValue::from_str(referer) {
            headers.insert("Referer", value);
        }
    }

    if let Some(ua) = payload.pointer("/webDeviceInfo/userAgent").and_then(Value::as_str) {
        if let Ok(value) = HeaderValue::from_str(ua) {
            headers.insert("User-Agent", value);
        }
    }

    let response = match client.post(backend_url)
        .headers(headers)
        .json(payload)
        .timeout(std::time::Duration::from_secs(10))
        .send()
        .await
    {
        Ok(resp) => resp,
        Err(e) => return Err(format!("network error: {e}")),
    };

    let status = response.status();
    let text = response.text().await.map_err(|e| format!("response read error: {e}"))?;

    let data: Value = serde_json::from_str(&text).map_err(|e| {
        format!("invalid json response: {e}; status={status}; text={}", &text[..text.len().min(500)])
    })?;

    let return_code = data.get("returnCode")
        .map(|v| v.as_str().map(str::to_string).unwrap_or_else(|| v.to_string()));

    if return_code.as_deref() == Some("0") && data.get("data").is_some_and(|v| !v.is_null()) {
        let result = &data["data"];

        if let Some(nid) = result.get("nid").and_then(Value::as_str).filter(|s| !s.is_empty()) {
            set_session_cookie(jar, "nid18", nid, COOKIE_DOMAIN, backend_url);
            set_session_cookie(jar, "nid18_create_time", time_str, COOKIE_DOMAIN, backend_url);
        }

        if let Some(gvi) = result.get("gvi").and_then(Value::as_str).filter(|s| !s.is_empty()) {
            set_session_cookie(jar, "gviem", gvi, COOKIE_DOMAIN, backend_url);
            set_session_cookie(jar, "gviem_create_time", time_str, COOKIE_DOMAIN, backend_url);
        }

        Ok((true, data))
    } else {
        Ok((false, data))
    }
}

// ==================== 主流程 ====================

pub async fn cookies_generator() -> Result<(String, String, String), Box<dyn Error + Send + Sync>> {
    if BACKEND_HOST.trim().is_empty() {
        return Err("请先设置 BACKEND_HOST".into());
    }

    let backend_url = format!("https://{}/backend/api/webreport", BACKEND_HOST.trim());
    let backend = Url::parse(&backend_url)?;

    // 统一生成 UA，并同时设置到 Client
    let ua = random_user_agent();
    let mut headers = HashMap::new();
    headers.insert("User-Agent".to_string(), ua.clone());

    let (client, jar) = chrome_session(false, Some(headers), None).await?;

    // Canvas 指纹
    let (canvas_fp, _) = generate_random_canvas_dataurl(None, None, 2, 0.8, true);
    let mut fp = serde_json::to_value(canvas_fp)?;

    // st_nvi
    let time_str = current_timestamp_ms();
    let existing_st_nvi = get_cookie(&jar, &backend, "st_nvi");

    let st_nvi_value = match existing_st_nvi {
        Some(value) if !value.is_empty() => value,
        _ => {
            let value = generate_st_nvi();
            set_session_cookie(&jar, "st_nvi", &value, COOKIE_DOMAIN, &backend_url);
            set_session_cookie(&jar, "st_nvi_create_time", &time_str, COOKIE_DOMAIN, &backend_url);
            value
        }
    };

    // 动态指纹
    let dynamic_fp = generate_dynamic_fingerprint_data(Some(&ua));

    if let (Some(target), Some(source)) = (fp.as_object_mut(), dynamic_fp.as_object()) {
        for (key, value) in source {
            target.insert(key.clone(), value.clone());
        }
    }

    // Payload
    let payload = build_webreport_payload_for_fp(
        &fp,
        &st_nvi_value,
        Some(&ua),
        Some("zh-CN"),
        "Asia/Shanghai",
    );

    // 请求
    let (success, response) = request_webreport_and_set_cookies(
        &client,
        &jar,
        &payload,
        &backend_url,
        "",
        &time_str,
    ).await?;

    if !success || response.get("data").map_or(true, Value::is_null) {
        return Err(format!("generate new cookies failed: {response}").into());
    }

    // 最终 Cookie
    let cookie_string = get_cookie_string(&jar, &backend);

    let nid = get_cookie(&jar, &backend, "nid18")
        .ok_or("响应中没有 nid18 Cookie")?;

    let cookies = format!(
        "qgqp_b_id={}; fullscreengg=1; fullscreengg2=1; {}",
        generate_random_hex(32),
        cookie_string
    );

    Ok((cookies, ua, nid))
}

// ==================== 独立调试入口 ====================

#[tokio::main]
async fn main() {
    match cookies_generator().await {
        Ok((cookies, ua, nid)) => {
            println!("Cookies: {cookies}");
            println!("User-Agent: {ua}");
            println!("nid18: {nid}");
        }
        Err(e) => eprintln!("生成失败: {e}"),
    }
}
