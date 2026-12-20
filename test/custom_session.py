import os
import json
import random
import http.cookies
from curl_cffi import requests
from curl_cffi.requests import Session
from typing import Optional, Dict, Any

# --- 1. 配置和数据加载 ---
CONFIG_FILE_PATH = "impersonate_configs.json"
BROWSER_CONFIGS_DATA: Dict[str, Any] = {}
PROFILE_NAMES: list[str] = []

def load_configs(file_path: str = CONFIG_FILE_PATH) -> bool:
    """
    加载 Impersonate 配置文件 JSON 文件。
    """
    global BROWSER_CONFIGS_DATA, PROFILE_NAMES
    
    if not os.path.exists(file_path):
        print(f"致命错误：未找到配置文件 {file_path}")
        return False
    
    try:
        with open(file_path, 'r', encoding='utf-8') as f:
            data = json.load(f)
            
        BROWSER_CONFIGS_DATA = data
        PROFILE_NAMES = list(data.keys())
        # print(f"[Config] 成功加载 {len(PROFILE_NAMES)} 个配置文件。")
        return True
        
    except json.JSONDecodeError as e:
        print(f"致命错误：解析 JSON 文件失败: {e}")
        return False
    except Exception as e:
        print(f"致命错误：加载配置文件时发生未知错误: {e}")
        return False

# 首次加载配置文件
if not load_configs():
    # 如果加载失败，可以设置为一个空的或最小的配置，防止后续程序崩溃
    BROWSER_CONFIGS_DATA = {} 
    PROFILE_NAMES = []


def get_random_profile_config() -> tuple[Optional[str], Optional[Dict[str, str]]]:
    """
    从加载的数据中随机选择一个配置文件名和其对应的 Headers。
    
    Returns: (profile_name, headers_dict)
    """
    if not PROFILE_NAMES:
        print("[Error] 配置文件列表为空，无法选择 profile。")
        return None, None
        
    # 随机选择 profile 名称 (即 JSON 文件的 Key)
    profile_name = random.choice(PROFILE_NAMES)
    # profile_name = 'chrome136'
    
    # 获取完整的配置字典，从中提取 Headers
    full_config = BROWSER_CONFIGS_DATA.get(profile_name, {})
    
    # 从 JSON 结构中提取 Headers 字典
    headers = full_config.get('headers', {})
    
    return profile_name, headers


# ----------------------------------------------------------------------
# 核心工厂函数：cffi_session_complete
# ----------------------------------------------------------------------

def cffi_session(ipv4: bool=False, headers: dict = None, cookies_str: str = None) -> Optional[Session]:
    """
    Session 工厂函数：从 JSON 文件读取配置，创建并配置 Session。
    """
    
    ipv4_interface = '0.0.0.0' 
    
    # 1. 获取随机配置 (配置文件名 + 匹配的 Headers)
    profile, default_headers = get_random_profile_config()
    
    if profile is None:
        return None # 无法创建 Session
    
    # 2. 创建 Session (传入 impersonate 和 interface)
    interface_param = {'interface': ipv4_interface} if ipv4 else {}
    
    try:
        # ❗ 注意：profile (例如 'chrome101') 隐式地激活了 JSON 文件中所有的
        # ciphers, http2_settings, tls_flags 等底层配置，无需手动传递。
        session = requests.Session(
            impersonate= profile, 
            **interface_param
        )
    except requests.exceptions.ImpersonateError as e:
        print(f"[FATAL ERROR] Impersonating {profile} failed: {e}")
        print("请检查您的 curl_cffi 版本是否支持此配置文件。")
        return None 


    # 3. 设置 Headers：使用配置文件 Headers 作为基础，然后合并用户提供的 Headers
    final_headers = default_headers.copy()
    
    if headers:
        # 用户提供的 Headers 覆盖默认值
        final_headers.update(headers)
        
    session.headers.update(final_headers)
    
    update_session_cookies(session, cookies_str)
    
            
    # print(f"[CFFI Session] Created with TLS Profile: {profile}")
    return session

def update_session_cookies(session: Session, cookies_str: str):
    """
    更新 Session 的 Cookies。
    """
    # 4. 处理并设置 Cookies 字符串 (动态更新逻辑)
    if cookies_str:
        # 假设 dynamic_update_session 或其内部逻辑在别处定义
        # 这里仅包含核心的 Cookie 解析逻辑
        try:
            simple_cookie = http.cookies.SimpleCookie()
            simple_cookie.load(cookies_str)
            
            cookie_dict = {
                name: morsel.value 
                for name, morsel in simple_cookie.items()
            }
            session.cookies.update(cookie_dict)
            
        except Exception as e:
            print(f"[Warning] Failed to parse cookie string: {e}")


if __name__ == "__main__":
    # 示例调用
    test_url = "https://ipv6.icanhazip.com/" # 目标网站
    session = cffi_session()
    result = session.get(test_url)

    if result:
        print(f"状态码: {result.status_code}")
        print(f"响应内容: {result.text}")