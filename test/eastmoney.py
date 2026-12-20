from urllib.parse import urlencode
import pandas as pd
import requests
import random
import time


from custom_session import cffi_session

from globals import CookiesManager



new_cookies, new_ua, nid = CookiesManager.get_cookies()
em_session = cffi_session(ipv4= True, cookies_str= new_cookies)
em_session.headers.update({
    "Cache-Control": "no-cache",
    "Referer": f"https://quote.eastmoney.com/f1.html?newcode=1.600010",
    "Origin": "https://quote.eastmoney.com",
})

# update_session_cookies(em_session, new_cookies)

 

def gen_secid(rawcode: str) -> str:
    '''
    生成东方财富专用的secid
    Parameters
    ----------
    rawcode : 6 位股票代码
    Return
    ------
    str: 指定格式的字符串
    '''
    # 期货代码不好判断，直接传入原始代码，所以直接返回
    if '.' in rawcode:
        return rawcode
    # 沪市指数
    #if rawcode[:3] == '000':
    if rawcode[:2] == 'sh':
        return f'1.{rawcode[2: ]}'
    # 深证指数
    if rawcode[:3] == '399':
        return f'0.{rawcode}'
    # 行业指数
    if rawcode[:2] == 'BK':
        return f'90.{rawcode}'
    # 东财自编指数
    if rawcode[:2] == '80':
        return f'47.{rawcode}'
    # ETF
    if rawcode[:2] == '51':
        return f'1.{rawcode}'
    if rawcode[:2] == '15':
        return f'0.{rawcode}'
    # 沪市股票
    if rawcode[0] != '6':
        return f'0.{rawcode}'
    # 深市股票
    return f'1.{rawcode}'
 
 
#def get_k_history(code: str, beg: str, end: str, klt: int = 101, fqt: int = 1) -> pd.DataFrame:

def get_k_history(code: str, beg: str, end: str = time.strftime('%Y%m%d'), klt: int = 101, fqt: int = 1, flds: list = ['date', 'open', 'close', 'top', 'bottom', 'tov', 'k'], session: requests.sessions.Session = em_session, timeout: float = None) -> dict:
    '''
    功能获取k线数据
    -
    参数
        code : 6 位股票代码
        beg: 开始日期 例如 20200101
        end: 结束日期 例如 20200201
        klt: k线间距 默认为 101 即日k
            klt:1 1 分钟
            klt:5 5 分钟
            klt:101 日
            klt:102 周
            klt:103 月
        fqt: 复权方式
            不复权 : 0
            前复权 : 1
            后复权 : 2 
    '''
    '''
    EastmoneyKlines = {
        'f51': '日期',
        'f52': '开盘',
        'f53': '收盘',
        'f54': '最高',
        'f55': '最低',
        'f56': '成交量',
        'f57': '成交额',
        'f58': '振幅',
        'f59': '涨跌幅',
        'f60': '涨跌额',
        'f61': '换手率'
    }
    '''
    
    EastmoneyKlines = {
        'f51': 'date',
        'f52': 'open',
        'f53': 'close',
        'f54': 'top',
        'f55': 'bottom',
        'f56': 'vol',
        'f57': 'tov',
        'f58': 'amp',
        'f59': '%change',
        'f60': 'change',
        'f61': 'tov_rate',
    }
    
    # 补齐计算k线所需要的数据
    if 'k' in flds:
        if 'open' not in flds:
            flds.append('open')
        if 'close' not in flds:
            flds.append('close')
    ############################
    
    if 'date' not in flds:
        flds.append('date')
    
    # 可选字段
    EastmoneyKlines = dict(filter(lambda fld: fld[1] in flds, EastmoneyKlines.items()))
    
    
    fields = list(EastmoneyKlines.keys())
    columns = list(EastmoneyKlines.values())
    fields2 = ",".join(fields)
    secid = gen_secid(code)

    params = (
        ('fields1', 'f1,f2,f3,f4,f5,f6,f7,f8,f9,f10,f11,f12,f13'),
        ('fields2', fields2),
        ('beg', beg),
        ('end', end),
        ('rtntype', '6'),
        ('secid', secid),
        ('klt', f'{klt}'),
        ('fqt', f'{fqt}'),
    )
    params = dict(params)
    base_url = f'https://{random.randint(1, 99)}.apiurl.com/kline/get'
    url = base_url+'?'+urlencode(params)
    # print(url)
    #json_response: dict = requests.get(
    #    url, headers=EastmoneyHeaders).json()
 
    try:
        json_response: dict = session.get(
            url, timeout= timeout).json()
    except Exception as e:
        print(e)
        return False
    
    
    data = json_response.get('data')
    if data is None:
        if secid[0] == '0':
            secid = f'1.{code}'
        else:
            secid = f'0.{code}'
        params['secid'] = secid
        url = base_url+'?'+urlencode(params)
        json_response: dict = session.get(
            url).json()
        data = json_response.get('data')
    if data is None:
        print('股票代码:', code, '可能有误')
        #return pd.DataFrame(columns=columns)
        return False
 
    klines = data['klines']
 
    rows = []
    for _kline in klines:
 
        kline: list = _kline.split(',')
        
        ###########################################################
        for i in range(len(kline)):
            try:
                kline[i] = float(kline[i])
            except:
                pass
        
        ###########################################################
        kline[0] = kline[0].replace('-', '').replace(' ', '').replace(':', '')  #将时间格式化为纯数字
        
        
        
        ###########################################################
        if 'k' in flds:
            open = kline[columns.index('open')]
            close = kline[columns.index('close')]
            
            
            if open != '-':
                if close == open:
                    try:
                        yClose = rows[-1:][0][columns.index('close')]
                    except:
                        yClose = data['preKPrice']
                            
                    if yClose < close:
                        kline.append('r')
                    else:
                        kline.append('g')
                elif close > open:
                    kline.append('r')
                else:
                    kline.append('g')
            else:
                kline.append('-')
                
        ###########################################################    
            
        rows.append(kline)
        
    if 'k' in flds:    
        columns.append('k')

    #df = pd.DataFrame(rows, columns=columns)
    #return df
    
    return pd.DataFrame(rows, columns= columns).set_index('date').T.to_dict()
    
    #if klt == 101:
    #    return pd.DataFrame(rows, columns=columns).set_index('date').T.to_dict()
    

    #return pd.DataFrame(rows, columns=columns).to_dict('records')
    #for kline in klines_dick:
    #    ret_dict.update(klines_dick[])
    



def get_fs_deal(sCode: str) -> dict:
    import json
    # f1：股票代码， f2：市场代码， f3：存储格式，f4：现价
    # f51：时间，f52：价格，f53：单笔成交量，f54：分笔，f55：1为主动卖，2为主动买
    url = f'https://{random.randint(1, 99)}.apiurl.com/details/sse?fields1=f1&fields2=f51,f52,f53,f55&pos=-0&secid={gen_secid(sCode)}'
    

    try:
        with em_session.get(url, stream= True) as response:
            for chunk in response.iter_lines():
                #json_ret: str = chunk.decode()
                break
        
        return list(
            map(
                lambda x: x.split(','),
                
                json.loads(
                    #json_ret[5: ]
                    chunk[5: ]
                ).get('data').get('details')
            )
        )
    except:
        return False
    




def get_bk_codes(flds: list = ['bk_code', 'name', 'close', 'open', 'top', 'bottom', 'tov', 'up_num', 'down_num', 'k'], timeout: float = None) -> list:
    '''
    EastmoneyBK = {
        'f2': 收盘价,
        'f5': '成交量',
        'f6': 成交额,
        'f8:' 换手,
        'f12': '行业代码',
        'f14': '行业名称',
        'f15': 最高价,
        'f16': 最低价,
        'f17': 开盘价,
        'f18': 昨收,
        'f104': '上涨家数',
        'f105': '下跌家数'
    }
    '''
    
    EastmoneyBK = {
        'f2': 'close',
        'f5': 'vol',
        'f6': 'tov',
        'f8': 'tov_rate',
        'f12': 'bk_code',
        'f14': 'name',
        'f15': 'top',
        'f16': 'bottom',
        'f17': 'open',
        'f18': 'ycp',
        'f104': 'up_num',
        'f105': 'down_num'
    }
    
    
    # 补齐计算k线所需要的数据
    if 'k' in flds:
        if 'ycp' not in flds:
            flds.append('ycp')
        if 'open' not in flds:
            flds.append('open')
        if 'close' not in flds:
            flds.append('close')
    ############################
    
    if 'bk_code' not in flds:
        flds.append('bk_code')
    
    EastmoneyBK = dict(filter(lambda fld: fld[1] in flds, EastmoneyBK.items()))
    
    fields = list(EastmoneyBK.keys())
    columns = list(EastmoneyBK.values())
    fields = ",".join(fields)
    
    url = f'https://{random.randint(1, 99)}.apiurl.com/clist/get?pn=1&pz=200&po=1&np=1&fltt=2&invt=2&fid=3&fs=m:90+t:2+f:!50&fields={fields}'
    try:
        json_response: dict = requests.get(
            url, timeout= timeout).json()
    except:
        return False
 
    data = json_response.get('data')
    if data is None:
        return False

    BK = data['diff']
    rows = []
    for bk in BK:
       
        stock_data = list(bk.values())
        
        ######################################################
        if 'k' in flds:
            price = stock_data[columns.index('close')]
            open = stock_data[columns.index('open')]
            ycp = stock_data[columns.index('ycp')]
            
            
            if open != '-':
                if price == open:
                    if ycp < price:
                        stock_data.append('r')
                    else:
                        stock_data.append('g')
                elif price > open:
                    stock_data.append('r')
                else:
                    stock_data.append('g')
            else:
                stock_data.append('-')
        ######################################################
        
        rows.append(stock_data)
        
    if 'k' in flds:
        columns.append('k')
        
    return pd.DataFrame(rows, columns= columns).set_index('bk_code').T.to_dict()



def get_bk_stocks(bk_code: str, flds: list = ['code', 'name', 'close', 'open', 'top', 'bottom', 'tov', 'k'], price_flt: float = None, timeout: float = None) -> dict:
    '''
    功能东财行业板块下的个股
    -
    参数
        bk_code : BK开头的5为板块代码，可通过get_bk_codes()获取
        flds: 获取字段
        price_flt: 价格过滤器
    '''
    
    '''
    EastmoneyBKStock = {
        'f2': '当前价格也就是收盘价',
        'f5': '成交量',
        'f6': '成交额',
        'f8': '换手率'
        'f12': '股票代码',
        'f14': '股票名称'
        'f15': 最高价
        'f16': 最低价
        'f17': 开盘价
        'f18': 昨日收盘价
        
    }
    '''
    
    EastmoneyBKStock = {
        'f2': 'close',
        'f5': 'vol',
        'f6': 'tov',
        'f8': 'tov_rate',
        'f12': 'code',
        'f14': 'name',
        'f15': 'top',
        'f16': 'bottom',
        'f17': 'open',
        'f18': 'ycp'
    }
    
    
    # 补齐计算k线所需要的数据
    if 'k' in flds:
        if 'ycp' not in flds:
            flds.append('ycp')
        if 'open' not in flds:
            flds.append('open')
        if 'close' not in flds:
            flds.append('close')
    ############################
    
    if 'close' not in flds:
        flds.append('close')
        
    if 'code' not in flds:
        flds.append('code')
        
    EastmoneyBKStock = dict(filter(lambda fld: fld[1] in flds, EastmoneyBKStock.items()))
    
    fields = list(EastmoneyBKStock.keys())
    columns = list(EastmoneyBKStock.values())
    fields = ",".join(fields)
    
    # pz每页显示多少支股票，设为5000以显示全部
    url = f'https://{random.randint(1, 99)}.apiurl.com/clist/get?fid=f62&po=1&pz=5000&pn=1&np=1&fltt=2&invt=2&fs=b:{bk_code}&fields={fields}'
    try:
        json_response: dict = requests.get(
            url, timeout= timeout).json()
    except:
        return False
 
    data = json_response.get('data')
    if data is None:
        return False

    bk_stocks = data['diff']
    
    # 过滤股价和A股
    #bk_stocks = filter(lambda x: (float(x['f2']) < price_flt) and (x['f12'][0] in ['0', '3', '6']), bk_stocks)
    if price_flt != None:
        bk_stocks = filter(lambda x: float(x['f2']) < price_flt, bk_stocks)
        
    bk_stocks = filter(lambda x: x['f12'][0] in ['0', '3', '6'], bk_stocks)
    
    rows = []
        
    for stock in bk_stocks:
        stock_data = list(stock.values())

        ######################################################
        if 'k' in flds:
            price = stock_data[columns.index('close')]
            open = stock_data[columns.index('open')]
            ycp = stock_data[columns.index('ycp')]
            
            if 'open' != '-':
                if price == open:
                    if ycp < price:
                        stock_data.append('r')
                    else:
                        stock_data.append('g')
                elif price > open:
                    stock_data.append('r')
                else:
                    stock_data.append('g')
            else:
                stock_data.append('-')
        ######################################################

        rows.append(list(stock_data))
        
    if 'k' in flds:
        columns.append('k')
        
    return pd.DataFrame(rows, columns= columns).set_index('code').T.to_dict()


    
def get_rt_stocks(codes: list, flds: list = ['code', 'name', 'close', 'open', 'top', 'bottom', 'tov', 'up_num', 'down_num', 'k'], session: requests.sessions.Session = em_session, timeout: float = None):
    '''
    EastmoneyRT = {
        'f2': 收盘价,
        'f5': '成交量',
        'f6': 成交额,
        'f8:' 换手,
        'f12': '代码',
        'f14': '名称',
        'f15': 最高价,
        'f16': 最低价,
        'f17': 开盘价,
        'f18': 昨收,
        'f104': '上涨家数',
        'f105': '下跌家数'
    }
    '''
    
    EastmoneyRT = {
        'f2': 'close',
        'f5': 'vol',
        'f6': 'tov',
        'f8': 'tov_rate',
        'f12': 'code',
        'f14': 'name',
        'f15': 'top',
        'f16': 'bottom',
        'f17': 'open',
        'f18': 'ycp',
        'f104': 'up_num',
        'f105': 'down_num'
    }

    
    # 补齐计算k线所需要的数据
    if 'k' in flds:
        if 'ycp' not in flds:
            flds.append('ycp')
        if 'open' not in flds:
            flds.append('open')
        if 'close' not in flds:
            flds.append('close')
    ############################
    
    if 'code' not in flds:
        flds.append('code')
    
    EastmoneyRT = dict(filter(lambda fld: fld[1] in flds, EastmoneyRT.items()))
    
    fields = list(EastmoneyRT.keys())
    columns = list(EastmoneyRT.values())
    fields = ",".join(fields)
    
    new_codes = []
    
    for code in codes:
        new_codes.append(gen_secid(code))
        
    
    new_codes =  ','.join(new_codes)
    
   # fltt似乎是字段集合的选择器，2就可以看到k线数据，否则不能
    url = f'https://apiurl.com/ulist.np/get?fltt=2&invt=2&secids={new_codes}&fields={fields}'
    
    #json_response: dict = requests.get(
    try:
        json_response: dict = session.get(
            url, timeout= timeout).json()
    except:
        return False
 
    data = json_response.get('data')
    if data is None:
        return False

    rt_stocks = data['diff']
    
    rows = []
        
    for stock in rt_stocks:
        stock_data = list(stock.values())

        ######################################################
        if 'k' in flds:
            price = stock_data[columns.index('close')]
            open = stock_data[columns.index('open')]
            ycp = stock_data[columns.index('ycp')]
            
            
            if open != '-':
                if price == open:
                    if ycp < price:
                        stock_data.append('r')
                    else:
                        stock_data.append('g')
                elif price > open:
                    stock_data.append('r')
                else:
                    stock_data.append('g')
        ######################################################

        rows.append(list(stock_data))
        
    if 'k' in flds:
        columns.append('k')
        
    return pd.DataFrame(rows, columns= columns).set_index('code').T.to_dict()


def get_rt_stocks_2(codes: list, flds: list = ['f3', 'f12', 'f14', 'f62'], session: requests.sessions.Session = em_session, timeout: float = None):
    '''
    EastmoneyRT = {
        'f2': 收盘价,
        'f5': '成交量',
        'f6': 成交额,
        'f8:' 换手,
        'f12': '代码',
        'f14': '名称',
        'f15': 最高价,
        'f16': 最低价,
        'f17': 开盘价,
        'f18': 昨收,
        'f104': '上涨家数',
        'f105': '下跌家数'
    }
    '''
    

    fields = ",".join(flds)
    
    new_codes = []
    
    for code in codes:
        new_codes.append(gen_secid(code))
     
    
    new_codes =  ','.join(new_codes)
    
    # fltt似乎是字段集合的选择器，2就可以看到k线数据，否则不能
    url = f'https://apiurl.com/ulist.np/get?fltt=2&invt=2&secids={new_codes}&fields={fields}'
    
    #json_response: dict = requests.get(
    try:
        json_response: dict = session.get(
            url, timeout= timeout).json()
    except:
        return False
 
    data = json_response.get('data')
    if data is None:
        return False

    rt_stocks = data['diff']
    
    return {x['f12']: x for x in rt_stocks}



    
    
def get_preKPrice(sCode: str, trading_date: str, now_date: str = time.strftime('%Y%m%d'), session: requests.sessions.Session = em_session, timeout: float = None) -> float:
    
    url = f'https://{random.randint(1, 99)}.apiurl.com/kline/get?fields1=f1,f2,f3,f4,f5,f6,f7,f8,f9,f10,f11,f12,f13&beg={trading_date}&end={now_date}&rtntype=6&secid={gen_secid(sCode)}&klt=101&fqt=1&fields2=f53'
    
    try:
        json_response: dict = session.get(
            url, timeout= timeout).json()
    except:
        return False
 
    data = json_response.get('data')
    if data is None:
        return False
    
    if len(data['klines']) > 1:
        return float(data['klines'][0])
    return data['preKPrice']
    
    
def get_previous_k(code: str, end_date= None):
    '''
    获取某个日期之前的一个交易日的数据，如果不指定日期，默认获取上个交易日的数据
    '''
    import datetime
    from dateutil.relativedelta import relativedelta
    
    if end_date is None:
        # end_date = str(int(time.strftime('%Y%m%d')) - 1)
        end_date_obj = datetime.datetime.now() - relativedelta(days= 1)
        end_date = end_date_obj.strftime("%Y%m%d")
    else:
        # end_date = str(int(end_date) - 1)
        end_date_obj = datetime.datetime.strptime(end_date, '%Y%m%d') - relativedelta(days= 1)
        end_date = end_date_obj.strftime("%Y%m%d")
      
    start_date = (end_date_obj - relativedelta(months= 1)).strftime("%Y%m%d")
    
    datas = get_k_history(code, start_date, end_date)
    # print(f'{code} {start_date} {end_date} datas: {datas}')
    
    if (datas != None) and (datas != {}):
        return list(datas.values())[-1]
    else:
        start_date = (datetime.datetime.now() - relativedelta(months= 2)).strftime("%Y%m%d")
        
        datas = get_k_history(code, start_date, end_date)
        if (datas != None) and (datas != {}):
            return list(datas.values())[-1]
        else:
            return False
    

def get_rt_vol(pz: int = 60, pn: int = 1, mkts: list = ['上海', '深圳', '创业'], flds: list = ['f12', 'f14', 'f2', 'f3', 'f62','f84', 'f100'], fid: str = 'f62', po: int = 1, session: requests.sessions.Session = em_session, timeout: float = None) -> list:
    '''
    功能：东财获取资金流向
    -
    参数
        pz: 每页多少条信息
        pn: 获取第几页，相对于pz
        flds: 获取字段
        fid: 排序字段，默认为f62主力净流入
        po: 排序方式，1为正序，0为倒序
    '''
    
    '''
    EastmoneyRTVol = {
        'f2': '当前价格也就是收盘价',
        'f3': '当前涨幅',
        'f7': '振幅',
        'f8': '换手率',
        'f12': '股票代码',
        'f14': '股票名称',
        'f62': '今日主力净流入净额',
        'f66': '今日超大单净流入净额',
        'f69': '今日超大单净流入净占比',
        "f72": '今日大单净额',
        "f75": '今日大单净占比',
        "f78": '今日中单净额',
        "f81": '今日中单净占比',
        'f84': '今日小单净流入净额',
        'f87': '今日小单净流入净占比',
        'f100': '所属板块'
        'f124': '时间戳',
        'f184': '今日主力净流入净占比',
        'f352': '均价'
        ...
        
    }
    
    板块代码的生成方式：
    m:market
    t:smallType
    f:flag
    '''
    markets = {
        '板块': 'm:90+t:2',
        '概念': 'm:90+t:3',
        '深圳': 'm:0+t:6+f:!2',
        '不明': 'm:0+t:13+f:!2',
        '创业': 'm:0+t:80+f:!2',
        '上海': 'm:1+t:2+f:!2',
        '科创': 'm:1+t:23+f:!2'
    }
    '''
    selected_markets = dict(
        filter(
            lambda x: x[0] in mkts,
            markets.items()
        )
    )
    '''
    #selected_markets = [markets[x] for x in mkts if x in markets else f'b:{gen_secid(x)}']
    selected_markets = [markets[x] if x in markets else (x if x[:2] == 'm:' else f'b:{x}') for x in mkts]
    
    
    
    url = f'https://apiurl.com/clist/get?fid={fid}&po={po}&pz={pz}&pn={pn}&np=1&fltt=2&invt=2&fs={",".join(selected_markets)}&fields={",".join(flds)}'

    
    try:
        json_response: dict = session.get(
            url, timeout= timeout).json()
    except:
        return False
 
    data = json_response.get('data').get('diff')
    if data is None:
        return False
    
    return data


def get_history_bill(stock_code: str,lmt: int = 1, session: requests.sessions.Session = em_session, timeout: float = None) -> list:
    '''
    获取多日单子数据
    -
    Parameters
    ----------
    stock_code: 6 位股票代码
    
    ltm: 获取的天数

    Return
    ------
    DataFrame : 包含指定股票的历史交易日单子数据（大单、超大单等）

    '''
    EastmoneyBills = {
        'f51': '日期',
        'f52': '主力净流入',
        'f53': '小单净流入',
        'f54': '中单净流入',
        'f55': '大单净流入',
        'f56': '超大单净流入',
        'f57': '主力净流入占比',
        'f58': '小单流入净占比',
        'f59': '中单流入净占比',
        'f60': '大单流入净占比',
        'f61': '超大单流入净占比',
        'f62': '收盘价',
        'f63': '涨跌幅'

    }
    fields = list(EastmoneyBills.keys())
    columns = list(EastmoneyBills.values())
    fields2 = ",".join(fields)
    secid = gen_secid(stock_code)
    params = (
        ('lmt', {lmt}),
        ('klt', '101'),
        ('secid', secid),
        ('fields1', 'f1,f2,f3,f7'),
        ('fields2', fields2),

    )
    params = dict(params)
    url = f'http://{random.randint(1, 99)}.apiurl.com/daykline/get'
    try:
        json_response = session.get(url,
            params=params, timeout= timeout).json()
    except:
        return False
    data = json_response.get('data')
    
    if data is None:
        if secid[0] == '0':
            secid = f'1.{stock_code}'
        else:
            secid = f'0.{stock_code}'
        params['secid'] = secid
        
        json_response: dict = session.get(
            url,params=params).json()
        data = json_response.get('data')
    if data is None:
        print('股票代码:', stock_code, '可能有误')
        return pd.DataFrame(columns=columns)
    if json_response is None:
        return
    data = json_response['data']
    klines = data['klines']
    
    return klines


def get_stock_vol_flow(code: str, code2: str = '',  lmt: int = 0, flds: list = ['f51', 'f52', 'f53'], session: requests.sessions.Session = em_session, timeout: float = None) -> list:
    '''
    获取个股当日单子数据
    -
    Parameters
    ----------
    stock_code: 6 位股票代码
    
    ltm: 获取数据量显示，0为不限制

    Return
    ------
    DataFrame : 包含指定股票的历史交易日单子数据（大单、超大单等）

    '''
    
    
    '''
    EastmoneyRTVol = {
        'f51': '时间',
        'f52': '主力净流入',
        'f53': '小单净流入',
        'f54': '中单净流入',
        'f55': '大单净流入',
        'f56': '超大单净流入',
        'f57': '今日超大单净流入净占比',
        'f58': '今日小单净流入净额',
        
        ...
        
    }
    
    '''
    
    
    url = f'https://apiurl.com/fflow/kline/get?lmt={lmt}&klt=1&fields1=f1,f2,f3,f7&fields2={','.join(flds)}&secid={gen_secid(code)}'
    
    if code2 != '':
        url = url + f'&secid2={gen_secid(code2)}'
    
    try:
        json_response = session.get(
            url,
            timeout= timeout
        ).json()
        
        data = json_response.get('data').get('klines')
    except:
        return False
    
    
    
    if data is None:
        return False
    
    return data


def get_bk_rise_fall_count(code: str, flds: list = ['f113', 'f114'], session: requests.sessions.Session = em_session, timeout: float = None) -> int:
    '''
    获取指定板块上涨和下跌的数量
    -
    Parameters
    ----------
    scode: 6 位股票代码
    
    flds: 指定字段

    Return
    ------
    
    "f43": 当前价,
    "f44": 最高价,
    "f45": 最低价,
    "f46": 开盘价,
    "f47": 总成交量,
    "f48": 总成交额,
    "f57": 板块代码,
    "f58": 板块名称,
    "f60": 昨收,
    "f107": 90 市场代码,
    "f113": 上涨家数,
    "f114": 下跌家数,
    "f168": 换手率,
    "f169": 涨跌值,
    "f170": 涨幅,
    "f171": 振幅,
    "f444": 领涨股涨幅,
    "f445": 领涨股名称,
    "f446": 领涨股代码,
    "f447": 1

    '''
    
    
    url = f'https://apiurl.com/stock/get?fltt=2&invt=2&secid={gen_secid(code)}&fields={','.join(flds)}'
    
    
    try:
        json_response = session.get(
            url,
            timeout= timeout
        ).json()
        
        data = json_response.get('data')
    except:
        return False
    
    
    if data is None:
        return False
    
    if flds == ['f113', 'f114']:
        return data['f113'], data['f114']
    
    return data



def get_futures_data(msgid: str, session: requests.sessions.Session = em_session, timeout: int = None):
    # 期货基本接口
    url = f'https://apiurl.com/redis?msgid={msgid}'

    try:
        json_response: dict = session.get(
            url, timeout= timeout).json()
    except:
        return False
    
    if not json_response:
        return []
    
    if msgid == 'gnweb':
        # 获取所有交易所代码
        return [x['mktid'] for x in json_response]
    
    if '_' not in msgid:
        # 获取该交易所下品种的代码
        return [x['vtype'] for x in json_response]

    if 'info' in msgid:
        # print(json_response)
        return {json_response['vcode']: json_response}

    return {x['code']: x for x in json_response}


def get_tradedate(date: str, session: requests.sessions.Session = em_session, check_trade_date: bool = False, delta: int = 0) -> dict:
    """
    查询指定日期是否为交易日以及返回delta个交易日的交易日历（东财期货app接口）
    日期格式为yyyyMMdd，delta为负整数。
    也可以使用第二个交易日历接口查询今天是否为交易日，日期为当日，delta为0，返回非空列表即为交易日
    delta为负数时，返回的是之前交易日的倒序列表
    delta为正数时，返回的是之后交易日的正序列表
    """
    base_url = "https://apiurl.com/tradedate/"
    if check_trade_date:
        url = f"{base_url}property?date={date}"
    else:
        url = f"{base_url}delta?tdate={date}&delta={delta}"

    
    try:
        json_response = session.get(url).json()
    except:
        return []


    if json_response.get("status", 1) != 0:
        return []
    
    return json_response.get("data", {}).get("tradedates", [])
 
if __name__ == "__main__":
    # 股票代码列表
    codes = ['002616']
    # 开始日期
    start_date = '20220524'
    # 结束日期
    end_date = '20220607'
    for code in codes:
 
        print(f'正在获取 {code} 从 {start_date} 到 {end_date} 的 k线数据......')
        # 根据股票代码、开始日期、结束日期获取指定股票代码指定日期区间的k线数据
        df = get_k_history(code, start_date, end_date)
        #df = get_k_history(code, start_date, end_date,flds = ['date', 'open'])
        # 保存k线数据到表格里面
        print(df)
        #df.to_csv(f'{code}.csv', encoding='utf-8-sig', index=None)
        #print(f'股票代码：{code} 的 k线数据已保存到代码目录下的 {code}.csv 文件中')