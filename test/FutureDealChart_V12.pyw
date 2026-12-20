import ctypes, winreg, time, sys, threading, math, random, json, winsound, os, re, queue

from pandas.core.base import NoNewAttributesMixin
# 自己的模块
import eastmoney

from PySide6.QtCore import Qt, Signal, Slot, QPointF, QMargins, QRect, QRectF, QPropertyAnimation, QTimer, QEvent, QSize, QPoint, QObject
from PySide6.QtWidgets import (QApplication, QMainWindow, QTextEdit, QPushButton, QLineEdit, QStatusBar, QWidget, QScrollArea, QGridLayout, QSizePolicy, QGraphicsProxyWidget, 
                                QComboBox, QVBoxLayout, QHBoxLayout, QToolTip, QGraphicsLineItem, QLabel, QCheckBox, QToolButton, QMenu, QInputDialog, QTreeWidget, QTreeWidgetItem, 
                                QGraphicsTextItem, QGraphicsSimpleTextItem, QListWidget, QListWidgetItem, QGraphicsRectItem, QDialog, QDoubleSpinBox, QGraphicsOpacityEffect,
                                QGraphicsView
                            )
from PySide6.QtGui import QTextDocument, Qt, QPainter, QPen, QColor, QBrush, QPalette, QFontMetrics, QIcon, QFont, QAction, QActionGroup, QShortcut, QKeySequence, QGuiApplication, QCursor
from PySide6.QtCharts import QChart, QSplineSeries, QValueAxis, QChartView, QScatterSeries, QLineSeries, QAreaSeries

from datetime import datetime, timedelta
from datetime import time as dtime

from ctypes.wintypes import *
from plyer import notification
from dateutil.relativedelta import relativedelta
from collections import Counter, OrderedDict, defaultdict

# 指标导入
from Indicators import IncrementalMACD as MACD
from Indicators import IncrementalRSI as RSI
from Indicators import IncrementalMF as MF
from Indicators import IncrementalPriceTrend as PT
from Indicators import TrendPoints as TP
from Indicators import MarketStructureStateMachine as MSSM

# from KQ_Helper import MainWindow as KQHelperWindow
from position_cost import PositionTableWindow as PositionTable
from CTPLoginDialog import CTPLoginDialog
from openctp_vnpy_trader import CtpTrader, close_diff # 导入自定义的交易类
from trade_strategy import process_trading_logic

from backtesting import FuturesBacktester as Backtest

from MirrorLine import MirrorLineManager

from daily_phase_sum import daily_overall_data

from futures_daily_strategies import daily_strategies, main_contracts, gen_strategy_dict

# from em_cookies_gen import cookies_generator as em_cookies_generator

from custom_session import cffi_session, update_session_cookies

from SwitchToggle import SwitchToggle as IPSwitch

from ths_api import get_trade_calendar
# from em_cookies_gen import fake_cookies_generator as fake_em_cookies_generator

from 计算平均价差 import predict_next_ar

# from openctp_vnpy_trader import CtpTrader # 导入自定义的交易类
from globals import main_contracts_klines, price_range_data, futures_data, deal_threshold, retail_threshold, auto_order_config, trade_status, CookiesManager, contract_info, browser_impersonate_configs

from IncrementalThresholdCalculator import IncrementalCalculator as IncThresCalc

from position_cost_line import PositionCostLine as PositionCostLineManager

from price_crossing_detector import ConsecutivePriceCrossingDetector


###################################################################################################
# 全局变量定义

#ths_path = r"D:\同花顺软件\同花顺1"
# with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\HexinSoft") as key:
#     ths_path = winreg.QueryValueEx(key, "FilePath")[0]

# 定义需要的Windows API函数和消息
user32 = ctypes.windll.user32

# 读取期货数据文件
# with open('data/futures_data.json', 'r', encoding='utf-8') as f:
#     futures_data = json.load(f)

# 全局session
# eastmoney_session = Session()
# eastmoney_session.headers.update({
#     # 'User-Agent': UserAgent(browsers=['Edge', 'Chrome', 'Firefox']).random,
#     'User-Agent': UserAgent(browsers=['Edge', 'Chrome']).random,
#     'Accept': '*/*',
#     'Accept-Language': 'zh-CN,zh;q=0.8,zh-TW;q=0.7,zh-HK;q=0.5,en-US;q=0.3,en;q=0.2',
#     'Referer': 'http://quote.eastmoney.com',
#     "Connection": "keep-alive",
# })

monitor_deleted = []

# print(is_trading_day)
# print(deal_threshold)

# rebound ={}
###################################################################################################


def is_in_trade_time(code, check_time=None):
    """
    判断 check_time 是否在交易时间段内
    """
    if not trade_status.is_trading_day:
        # 不是交易日
        return False


    raw_code = code[4:].rstrip('0123456789')


    now = datetime.now()
    today = now.replace(hour=0, minute=0, second=0, microsecond=0)
    ranges = []
    
    if dtime(hour=10, minute=15) < now.time() < dtime(hour=10, minute=25):
        # 上午中间休息时间
        return False
    try:
        # 清理文字（去掉括号内容）
        jysj_text = futures_data[raw_code]["detail_info"]["jysj"]
        # 去掉括号内容（如夜盘）
        jysj_text = re.sub(r"\(.*?\)", "", jysj_text)

        # 正则提取所有时间段，支持上午、下午、次日
        time_pattern = r"(上午|下午|次日)?(\d{1,2}):(\d{1,2})-(\d{1,2}):(\d{1,2})"
        matches = re.findall(time_pattern, jysj_text)

        for match in matches:
            # 提取匹配到的时间
            period, start_hour, start_minute, end_hour, end_minute = match

            # 处理“上午”和“下午”时段
            start_hour, end_hour = int(start_hour), int(end_hour)
            start_minute, end_minute = int(start_minute), int(end_minute)

            # 判断是否是“上午”或“下午”
            if period == "下午" and start_hour < 12:
                start_hour += 12
            if period == "下午" and end_hour < 12:
                end_hour += 12
            if period == "上午" and start_hour == 12:
                start_hour = 0
            if period == "上午" and end_hour == 12:
                end_hour = 0
            if period == "次日":
                add_day = 1
            else:
                add_day = 0

            # 获取实际时间
            start_time = today + timedelta(days=add_day, hours=start_hour, minutes=start_minute)
            end_time = today + timedelta(days=add_day, hours=end_hour, minutes=end_minute)

            # 提前5分钟，延后5分钟
            start_time -= timedelta(minutes=5)
            # end_time += timedelta(minutes=5)

            ranges.append((start_time, end_time))

        # print(ranges)

        if check_time is None:
            check_time = datetime.now()

        for start, end in ranges:
            if start <= check_time < end:
                return True
        return False
    except:
        return True

# 窗体类

class AutoCompleteComboBox(QComboBox):
    def __init__(self, parent=None):
        super().__init__(parent)

        self.main_window = parent

        # self.session = Session()
        # self.session = get_ipv4_session()
        self.session = cffi_session()
        self.session.headers.update({
            'Referer': 'http://quote.eastmoney.com',
            "Connection": "keep-alive",
        })

        self.setEditable(True)

        # 是否在执行查询的标识
        self.still_searching = False
        
        self.setStyleSheet("QComboBox::drop-down {image: url(res/search.png);}")

        self.line_edit_orignal = self.lineEdit()
        # self.line_edit_orignal.setVisible(False)
        self.line_edit = QLineEdit(self)
        self.line_edit.setPlaceholderText("代码/名称/简拼")
        stylesheets = """
            QLineEdit {
                background: transparent;
                border: none;
                color: black;
            }
        """
        self.line_edit_orignal.setStyleSheet(stylesheets)
        self.line_edit.setStyleSheet(stylesheets)

        self.activated.connect(self.on_item_selected)
        # self.currentIndexChanged.connect(self.checkItems)
        self.line_edit.textChanged.connect(self.on_text_changed)
        # self.line_edit_orignal.textChanged.connect(self.orignal_text_changed)
        self.query_timer = QTimer(self)
        self.query_timer.setSingleShot(True)
        self.query_timer.timeout.connect(self.perform_query)

        self.view().installEventFilter(self)
        self.line_edit_orignal.installEventFilter(self)
        self.line_edit.installEventFilter(self)


    def eventFilter(self, obj, event):
        if obj == self.view():
            if event.type() == QEvent.KeyPress:
                if event.key() not in [Qt.Key_Up, Qt.Key_Down, Qt.Key_Enter, Qt.Key_Return]:
                    # 将所有键盘事件传递给指定的 QLineEdit 控件
                    self.line_edit.setFocus()
                    QApplication.sendEvent(self.line_edit, event)
                    return True
                # if (event.key() in [Qt.Key_Enter, Qt.Key_Return]) and self.still_searching:
                #     return True
        
            if event.type() == QEvent.FocusIn:
                if (self.line_edit.text() == '') or (not self.count()):
                    self.hidePopup()
                self.line_edit.setFocus()
                return True
            

        if obj == self.line_edit_orignal and event.type() == QEvent.Resize:
            self.line_edit.setGeometry(self.line_edit_orignal.geometry())
            self.line_edit.setFixedSize(self.line_edit_orignal.size())
            self.line_edit_orignal.setVisible(False)

        if obj == self.line_edit and event.type() == QEvent.KeyPress and (event.key() in [Qt.Key_Enter, Qt.Key_Return]):
            return True

            
        return super().eventFilter(obj, event)

    def on_item_selected(self, index):
        stock = self.itemText(index).split('  ')
        self.line_edit.clear()
        self.clear()
        # self.parent().add_concept(concept)
        if stock[0] in monitor_deleted:
            monitor_deleted.remove(stock[0])

        # if stock[0] not in self.parent().parent().monitoring:
        #     self.parent().parent().new_chart_signal.emit(stock[0], stock[1])

        if stock[0] not in self.main_window.monitoring:
            self.main_window.new_chart_signal.emit(stock[0], stock[1])
        else:
            # self.main_window.scroll_to_index(list(self.main_window.monitoring).index(stock[0]))
            self.main_window.scroll_to_code(stock[0])

    def on_text_changed(self, text):
        # if len(text) < 2:
        if len(text) < 1:
            # 这里的self是QComboBox
            self.clear()
            self.hidePopup()
            return  # To avoid too many requests on short inputs

        if not self.still_searching:
            self.query_timer.start(300)  # Wait for 300 ms after typing to avoid too many requests

    def perform_query(self):
        self.still_searching = True
                
        results = self.fetch_data_from_api(self.line_edit.text())
        if results:
            self.clear()
            self.addItems(results)
            try:
                # 遍历所有子项
                for i in range(self.count()):
                    code = self.itemText(i).split("  ")[0]
                    if code in main_contracts:
                        # 主力合约高亮
                        self.setItemData(i, QColor("red"), Qt.ForegroundRole)
            except:
                pass
            
            # 改变下拉列表的大小
            self.view().setMinimumWidth(self.view().sizeHintForColumn(0) + 10)
            self.showPopup()
            
            self.line_edit.setFocus()

        self.still_searching = False
        QApplication.restoreOverrideCursor()


    def fetch_data_from_api(self, keyword):   
        # url = f'https://searchadapter.eastmoney.com/api/suggest/get?input={keyword}&type=14&markettype=&mktnum=&jys=&classify=&securitytype=11,12,13&status=&count=10'
        url = f'https://searchadapter.eastmoney.com/api/suggest/get?input={keyword}&type=14&markettype=&mktnum=159,113,114,115,142,220,225&jys=&classify=&securitytype=&status=&count=10'
        try:
            json_response: dict = self.session.get(url, timeout= 1.5).json()
            # json_response: dict = requests.get(url, timeout= 1.5).json()
        except:
            return []
        
        data = json_response.get('QuotationCodeTable', [])
        if data:
            data = data.get('Data', [])

        if data is None:
            return []
        
        # results = [f'{x['QuoteID']}  {x['Name']}' for x in data]

        results = [
            f"{x['QuoteID']}  {x['Name']}"
            for x in sorted(data, key=lambda x: x['QuoteID'] not in main_contracts)
        ]


        return results
    
class ValueTracker:
    def __init__(self):
        # 追踪最大值的变量
        self.max_value = None  # 当前最大值
        self.temp_max = None  # 临时最大值
        self.raising = False
        self.is_decreased = False  # 是否回调过

        # 追踪最小值的变量
        self.min_value = None  # 当前最小值
        self.temp_min = None  # 临时最小值
        self.dropping = False
        self.is_increased = False  # 是否回调过

        self.previous_value = None  # 上一个接收到的值

    def process_value(self, value):
        if self.previous_value is None:  # 第一次接收到数值
            self.previous_value = 0
            # return

        # 处理最大值追踪
        if value > 0 and self.previous_value <= 0:
            self.max_value = value
            self.raising = True
            self.is_decreased = False  # 是否回调过
            # print(f"开始追踪最大值: {self.max_value}")

            # 追踪最小值的变量
            self.min_value = None  # 当前最小值
            self.dropping = False
            self.is_increased = False  # 是否回调过

        # 处理最小值追踪
        elif value < 0 and self.previous_value >= 0:
            self.min_value = value
            self.dropping = True
            self.is_increased = False  # 是否回调过
            # print(f"开始追踪最小值: {self.min_value}")


            # 追踪最大值的变量
            self.max_value = None  # 当前最大值
            self.raising = False
            self.is_decreased = False  # 是否回调过

        # 更新之前的数值
        self.previous_value = value

        if self.raising:
            if value > self.max_value:  # 持续增加
                self.max_value = value
                # print(f"记录增长过程中的最大值: {self.temp_max}")
                if self.is_decreased:
                    # print(f"新最大值: {self.max_value}")
                    self.is_decreased = False
                    # if value > 5000000:
                    return 'b'
            elif value < self.max_value:  # 开始下降
                self.is_decreased = True
                # print(f"记录下降过程中的最大值: {self.temp_max}")

        elif self.dropping:
            if value < self.min_value:  # 持续下降
                self.min_value = value
                # print(f"记录下降过程中的最小值: {self.temp_min}")
                if self.is_increased:
                    # print(f"新最小值: {self.min_value}")
                    self.is_increased = False
                    # if value < -5000000:
                    return 's'
            elif value > self.min_value:  # 进入回升状态
                self.is_increased = True  # 初始化最大值

class TimeLabel(QLabel):

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WA_OpaquePaintEvent)
        self.setAttribute(Qt.WA_NoSystemBackground)
        self.fm = QFontMetrics(self.font())

        self.bg = Qt.red
        self.text = ""

    def setInfo(self, text, bg):
        self.text = text
        self.bg = bg

        lines = text.split('\n')
        width = max(self.fm.horizontalAdvance(line) for line in lines)
        height = self.fm.height() * len(lines) 

        self.resize(width, height)

        self.update()

    def paintEvent(self, e):
        p = QPainter(self)

        p.fillRect(self.rect(), self.bg)

        p.setPen(Qt.white)

        p.drawText(self.rect(), Qt.AlignCenter, self.text)



class CustomChartView(QChartView):
    set_axis_range_signal = Signal(object, int)
    draw_signal = Signal(list, bool)
    # draw_history_signal = Signal(list)

    def __init__(self, parent=None, code=None, name=None, main_window=None):
        super().__init__(parent)
        # self.setViewportUpdateMode(QGraphicsView.FullViewportUpdate)
        # self.setCacheMode(QGraphicsView.CacheNone)
        self.init_done = False
        # 定义色块区间
        self.finished_color_zones = [
            # (0, 30, QColor(255, 255, 0, 10)),
            # (0, 30, QColor(0, 255, 0, 10)),
            # (30, 60, QColor(255, 0, 0, 10)),
        ]
        self.current_color_zone = set()

        # 实时数据缓冲队列
        self.realtime_queue = queue.Queue()
        # 存储实时数据的第一条数据
        self.first_realtime_data = None
        # 标志：历史数据是否加载完
        self.history_drawn = threading.Event()
        self.flush_done = threading.Event()  # flush 缓存是否完成
        self.flush_started = False  # flush 线程是否启动
        self.stop_event = threading.Event()
        self.resp = None  # 存储响应对象，供程序结束时关闭连接
        ##########################################################################
        self.custom_direction = 0
        self.own_strategy = 0
        self.order_price_mode = 0
        self.close_price_mode = 0
        self.close_type = 0

        self.display_count = 0
        self.display_customized = False
        self.lastPos = None
        self.mouse_x = None
        self.mouse_dragmoved = False

        self.inc_thres_calc = IncThresCalc()

        self.money_tracker = ValueTracker()
        self.price_macd = MACD()
        self.money_macd = MACD()

        self.price_rsi = RSI(6, 76, 24)
        self.money_rsi = RSI(6)

        self.price_trend = PT()

        self.trend_points = TP()
        self.mf = MF(10)

        self.recorded_turndown = {}
        self.recorded_turnup = {}
        self.rsi_top = {}
        self.rsi_bottom = {}

        self.short_types = []  # 记录多空的类型： 1为1类卖点， 2为2类卖点
        self.long_types = []  # 记录多空的类型： 1为1类买点， 2为2类买点

        self.short_closed_count = 0
        self.long_closed_count = 0

        self.back_test = None

        #######################################################################
        # 添加段落计数相关变量
        self.segment_labels = []  # 存储段落标签信息
        self.segment_texts = []  # 存储段落文本对象
        self.segment_efficiency_texts = []  # 存储段落效率文本对象

        self.visible_segment_start = None
        self.visible_segment_end = None

        # 缓存计算后的可见数据
        self.visible_labels = []
        self.visible_eff = []

        #######################################################################

        self.main_window = main_window

        self.indicator_dialog = None

        self.tick_type = []

        self.price_crossing_detector = ConsecutivePriceCrossingDetector()

        ######################################################
        # 时间标签对应的数据结构
        self.time_label_visible = False
        self.time_label_rect = QRectF()
        self.time_label_font = self.font()  # 也可以自己设置字体
        self.time_label_fm = QFontMetrics(self.font())
        self.time_label_infos = []
        ######################################################

        raw_code = code.split('_', 1)[0].rstrip('0123456789')

        self.deal_threshold = deal_threshold.get(raw_code, 100)
        self.retail_threshold = retail_threshold.get(raw_code, retail_threshold.get('default', 30))

        self.price_range_data = price_range_data[raw_code[4:]]
        try:
            self.next_pre_price = predict_next_ar(list(self.price_range_data.get("data", {}).values()))
        except:
            self.next_pre_price = 0

        #######################################################################################################

        # 读取期货数据文件
        # with open('data/futures_data.json', 'r', encoding='utf-8') as f:
        #     futures_data = json.load(f)
        contract = code[4:].split('_', 1)[0]

        if contract in contract_info:
            self.min_price_change = contract_info[contract].get('pricetick')
        else:
            if code.split('.')[0] != "159":
                # 获取最小变动单位字符串
                min_price_change_str = futures_data[raw_code[4:]].get('detail_info', {}).get('zxbddw', '')

                # 使用正则表达式提取数字部分
                match = re.search(r'(\d+(?:\.\d+)?)', min_price_change_str)

                self.min_price_change = float(match.group(1))
            else:
                self.min_price_change = 1

        if not name:
            self.back_test = Backtest(self.min_price_change)
        else:
            self.back_test = None

        if code in main_contracts:
            if "daily_overall_data" in main_contracts[code]:
                self.daily_data = main_contracts[code]["daily_overall_data"]
            else:
                main_contracts[code]["daily_overall_data"] = daily_overall_data(code, deal_threshold=self.deal_threshold)
                self.daily_data = main_contracts[code]["daily_overall_data"]
        elif code.split('.')[0] != "159" and name:
            main_contracts[code] = {
                "name": name,
                "daily_overall_data": daily_overall_data(code, deal_threshold=self.deal_threshold),
            }
            self.daily_data = main_contracts[code]["daily_overall_data"]
        else:
            self.daily_data = None

        self.day_possbile_top = 0
        self.day_possbile_bottom = 0
        self.day_possbile_middle = 0
        self.current_overall_volume = 0

        #######################################################################################################

        self.setRenderHint(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)

        self.mouseIn = False

        self.draw_done = True
        self.rt_deal = {'多开': 0, '多平': 0, '空开': 0, '空平': 0, '资金流向': 0}
        self.range_border_data = {}
        self.colors = {
            '区间多开': 'deeppink',
            '区间多平': 'darkblue',
            '区间空开': 'green',
            '区间空平': 'darkgoldenrod',
        }

        self.total_amount = 0
        self.total_ss = 0

        self.op_dir = ''  # 0为下跌，1为上涨

        self.current_trend = 0  # 0为不明状态，1为上涨，-1为下跌

        self.line_dots = 1
        self.time_list = []

        # 自动删除之前的点的相关常量
        self.remove_count = 0
        self.delete_range = 24  # 删除的间隔
        self.delete_interval = 12

        self.code = code
        self.name = name

        self.rsi_max_today = 0
        self.rsi_min_today = 100

        self.retail_flow = 0  # 小单资金流向
        self.retail_flow_list = []
        self.retail_close_flow = 0  # 小单平仓资金流向

        self.processed_items = set()
        self.last_tuple_data = ()
        self.last_data_index = 0

        self.mssm = MSSM(
            self.price_rsi.group_index,
            self.price_rsi.extreme_prices,
            self.price_rsi.extreme_prices_idx,
            self.mf.mf_sum_list,
            self.retail_flow_list,
        )
        ##################################################################################

        self.range_start = 0
        self.range_end = 0

        self.time_label = TimeLabel(self)
        self.time_label.setVisible(False)

        self.range_text = QTextEdit(self)
        self.range_text.setStyleSheet("background-color: rgba(255, 255, 153, 200); border: None;")  # 浅黄色，半透明
        self.range_text.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.range_text.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.range_text.setLineWrapMode(QTextEdit.NoWrap)
        self.range_text.setEnabled(False)
        self.range_text.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self.range_text.setVisible(False)
        self.range_text_pos = {}

        self.top_widget = QWidget()
        self.top_widget.setAttribute(Qt.WA_TranslucentBackground, True)

        top_layout = QHBoxLayout(self.top_widget)
        top_layout.setContentsMargins(0, 0, 0, 0)
        top_layout.setSpacing(0)

        self.auto_order_cb = QCheckBox("下单", self)
        self.auto_sl_cb = QCheckBox("止盈止损", self)
        self.auto_sl_cb.setChecked(False)

        self.custom_direction_combo = QComboBox(self)
        self.custom_direction_combo.addItems(["双向", "空", "多"])
        self.custom_direction_combo.setToolTip("自定义方向")
        self.custom_direction_combo.setAttribute(Qt.WA_AlwaysShowToolTips, True)
        self.custom_direction_combo.setSizeAdjustPolicy(QComboBox.AdjustToContents)
        self.custom_direction_combo.currentIndexChanged.connect(
            lambda i: setattr(self, "custom_direction", (0, -1, 1)[i])
        )

        self.strategy3_open_price_diff_spinbox = QDoubleSpinBox(self)
        self.strategy3_open_price_diff_spinbox.setToolTip("策略3开仓差价")
        self.strategy3_open_price_diff_spinbox.setAttribute(Qt.WA_AlwaysShowToolTips, True)
        self.strategy3_open_price_diff_spinbox.setSingleStep(self.min_price_change)
        self.strategy3_open_price_diff_spinbox.setRange(-1e9, 1e9)
        self.strategy3_open_price_diff_spinbox.setValue(0.0)
        self.strategy3_open_price_diff_spinbox.setVisible(False)
        self.strategy3_open_price_diff_spinbox.valueChanged.connect(
            lambda v: self.strategy3_open_price_diff_spinbox.setMinimumWidth(
                self.strategy3_open_price_diff_spinbox.fontMetrics().horizontalAdvance(
                    self.strategy3_open_price_diff_spinbox.prefix()
                    + self.strategy3_open_price_diff_spinbox.textFromValue(v)
                    + self.strategy3_open_price_diff_spinbox.suffix()
                )
                + 40
            )
        )

        self.own_strategy_combo = QComboBox(self)
        self.own_strategy_combo.addItems(["全部", "策略1", "策略2", "策略3", "策略4"])
        self.own_strategy_combo.setToolTip("自定义策略")
        self.own_strategy_combo.setAttribute(Qt.WA_AlwaysShowToolTips, True)
        self.own_strategy_combo.setSizeAdjustPolicy(QComboBox.AdjustToContents)
        self.own_strategy_combo.currentIndexChanged.connect(
            lambda i: (
                setattr(self, "own_strategy", (0, 1, 2, 3, 4)[i]),
                self.strategy3_open_price_diff_spinbox.setVisible(i in (3, 4)),
            )
        )

        self.order_price_mode_combo = QComboBox(self)
        self.order_price_mode_combo.addItems(["触发价", "市价", "超价"])
        self.order_price_mode_combo.setToolTip("开仓价格模式")
        self.order_price_mode_combo.setAttribute(Qt.WA_AlwaysShowToolTips, True)
        self.order_price_mode_combo.setSizeAdjustPolicy(QComboBox.AdjustToContents)
        self.order_price_mode_combo.currentIndexChanged.connect(
            lambda i: setattr(self, "order_price_mode", (0, 1, 2)[i])
        )

        self.close_price_mode_combo = QComboBox(self)
        self.close_price_mode_combo.addItems(["触发价", "市价", "超价"])
        self.close_price_mode_combo.setToolTip("平仓价格模式")
        self.close_price_mode_combo.setAttribute(Qt.WA_AlwaysShowToolTips, True)
        self.close_price_mode_combo.setSizeAdjustPolicy(QComboBox.AdjustToContents)
        self.close_price_mode_combo.currentIndexChanged.connect(
            lambda i: setattr(self, "close_price_mode", (0, 1, 2)[i])
        )

        self.close_type_combo = QComboBox(self)
        self.close_type_combo.addItems(["智能", "平今", "平仓"])
        self.close_type_combo.setToolTip("平仓类型")
        self.close_type_combo.setAttribute(Qt.WA_AlwaysShowToolTips, True)
        self.close_type_combo.setSizeAdjustPolicy(QComboBox.AdjustToContents)
        self.close_type_combo.currentIndexChanged.connect(
            lambda i: setattr(self, "close_type", (0, 1, 2)[i])
        )

        self.cost_checkbox = QCheckBox("成本线", self)
        self.RS_checkbox = QCheckBox("R/S线", self)
        self.entry_checkbox = QCheckBox("交易点", self)
        self.trend_line_checkbox = QCheckBox("趋势线", self)

        top_layout.addWidget(self.auto_order_cb)
        top_layout.addWidget(self.auto_sl_cb)
        top_layout.addWidget(self.custom_direction_combo)
        top_layout.addWidget(self.own_strategy_combo)
        top_layout.addWidget(self.order_price_mode_combo)
        top_layout.addWidget(self.close_price_mode_combo)
        top_layout.addWidget(self.close_type_combo)
        top_layout.addWidget(self.cost_checkbox)
        top_layout.addWidget(self.entry_checkbox)
        top_layout.addWidget(self.RS_checkbox)
        top_layout.addWidget(self.trend_line_checkbox)

        top_layout.setAlignment(Qt.AlignLeft)

        total_width = (
            self.auto_order_cb.sizeHint().width()
            + self.auto_sl_cb.sizeHint().width()
            + self.custom_direction_combo.sizeHint().width()
            + self.own_strategy_combo.sizeHint().width()
            + self.order_price_mode_combo.sizeHint().width()
            + self.close_price_mode_combo.sizeHint().width()
            + self.close_type_combo.sizeHint().width()
            + self.cost_checkbox.sizeHint().width()
            + self.RS_checkbox.sizeHint().width()
            + self.entry_checkbox.sizeHint().width()
            + self.trend_line_checkbox.sizeHint().width()
        )
        self.top_widget.setFixedWidth(total_width)

        # 设置按键
        self.menu_button = QToolButton()
        self.menu_button.setText("菜单")
        self.menu_button.setIcon(QIcon("res/settings.png"))
        self.menu_button.setToolButtonStyle(Qt.ToolButtonIconOnly)
        self.menu_button.setAttribute(Qt.WA_TranslucentBackground, True)
        self.menu_button.setStyleSheet("""
            QToolButton {
                background: transparent;
                border: none;
                padding: 0px;
                border-radius: 6px;
            }
            QToolButton:hover {
                background: lightgrey;
            }
            QToolButton:pressed {
                background: darkgrey;
            }
            QToolButton::menu-indicator { image: none; }
            """)

        self.menu_button.setAutoRaise(True)

        self.settings_menu = QMenu("菜单", self)
        self.settings_menu.addAction(QAction("关闭", self))

        self.move_to_front_action = QAction("移到最前", self)
        self.settings_menu.addAction(self.move_to_front_action)

        ###########################################################################

        sub_menu = self.settings_menu.addMenu("基准价")

        group = QActionGroup(self)
        group.setExclusive(True)

        self.pre_close_action = QAction("昨收", self)
        self.pre_close_action.setCheckable(True)

        self.open_price_action = QAction("今开", self)
        self.open_price_action.setCheckable(True)

        self.drag_move_price_action = QAction("动态（随拖动变化）", self)
        self.drag_move_price_action.setCheckable(True)

        group.addAction(self.pre_close_action)
        group.addAction(self.open_price_action)
        group.addAction(self.drag_move_price_action)

        sub_menu.addAction(self.pre_close_action)
        sub_menu.addAction(self.open_price_action)
        sub_menu.addAction(self.drag_move_price_action)

        self.drag_move_price_action.setChecked(True)

        ###########################################################################

        self.indicators_dialog_action = QAction("指标窗口", self)
        self.indicators_dialog_action.toggled.connect(self.indicators_dialog_action_toggled)
        self.indicators_dialog_action.setCheckable(True)
        self.settings_menu.addAction(self.indicators_dialog_action)

        self.range_action = QAction("区间动态对比", self)
        self.range_action.toggled.connect(self.range_action_toggled)
        self.range_action.setCheckable(True)
        self.settings_menu.addAction(self.range_action)

        self.sound_switch_action = QAction("提示音", self)
        self.sound_switch_action.setCheckable(True)
        self.settings_menu.addAction(self.sound_switch_action)
        self.deal_threshold_action = QAction(f"主力阈值 (当前：{self.deal_threshold})", self)
        self.settings_menu.addAction(self.deal_threshold_action)
        if name:
            self.settings_menu.addAction(QAction("保存当日数据", self))
            if not self.code.startswith('159'):
                self.sound_switch_action.setChecked(True)
        self.settings_menu.triggered[QAction].connect(self.processtrigger)
        self.menu_button.setMenu(self.settings_menu)
        self.menu_button.setPopupMode(QToolButton.InstantPopup)

        # Initialize chart
        self.chart: QChart = QChart()
        self.chart.setParent(self)
        self.setChart(self.chart)

        self.chart.legend().hide()

        # 设置图表背景透明，让视图的 drawBackground 能透出来
        self.chart.setBackgroundBrush(QBrush(Qt.GlobalColor.transparent))
        self.chart.setPlotAreaBackgroundVisible(False)

        ###################################################
        # 自定义标题
        self.title_item = QGraphicsTextItem()
        self.title_item.setZValue(100)  # 永远在最上层
        self.title_item.setDefaultTextColor(Qt.black)
        self.chart.scene().addItem(self.title_item)

        self.menu_proxy = QGraphicsProxyWidget()
        self.menu_proxy.setWidget(self.menu_button)
        self.menu_proxy.setZValue(100)
        self.chart.scene().addItem(self.menu_proxy)

        self.top_widget_proxy = QGraphicsProxyWidget()
        self.top_widget_proxy.setWidget(self.top_widget)
        self.top_widget_proxy.setZValue(100)
        self.chart.scene().addItem(self.top_widget_proxy)
        ###################################################

        self.chart.layout().setContentsMargins(0, 2, 2, 2)
        self.chart.setMargins(QMargins(0, 40, 0, 20))

        title_color = 'black'
        title_text = ''
        if self.code in daily_strategies:
            if daily_strategies[self.code] > 0:
                title_color = 'red'
                if daily_strategies[self.code] == 2:
                    title_text = '*'
            elif daily_strategies[self.code] < 0:
                title_color = 'darkgreen'
                if daily_strategies[self.code] == -2:
                    title_text = '*'

        if self.code:
            self._set_title(extra_text=title_text, title_color=title_color)

        # Create axes
        self.axis_x = QValueAxis()
        self.axis_y = QValueAxis()
        self.axis_y2 = QValueAxis()
        self.axis_y3 = QValueAxis()
        self.axis_y4 = QValueAxis()
        self.axis_y5 = QValueAxis()

        # Set axis ranges and tick count
        self.axis_x.setRange(0, 100)
        self.axis_x.setTickCount(5)
        self.axis_x.setLabelsVisible(False)
        self.axis_x.setGridLineVisible(False)

        self.axis_y.setRange(0, 10000)
        self.axis_y.setLabelFormat("%d")
        self.axis_y.setTickCount(8)
        self.axis_y.setVisible(False)

        tick_height = 1000000 / 3
        self.axis_y2.setRange(-tick_height * 4, tick_height * 3)  # 0 上移一个 tick
        self.axis_y2.setLabelsVisible(False)
        self.axis_y2.setTickCount(8)

        self.axis_y4.setRange(0, 700)
        self.axis_y4.setLabelsVisible(False)
        self.axis_y4.setTickCount(8)

        self.pre_close_price = 0
        self.pre_top_price = None
        self.pre_bottom_price = None
        if not self.name:
            self.pre_close_price, self.pre_top_price, self.pre_bottom_price = self.get_pre_close_price(self.code.split('_')[0], self.code.split('_')[1])
        else:
            self.pre_close_price, self.pre_top_price, self.pre_bottom_price = self.get_pre_close_price(self.code)

        self.open_price = 0
        self.am_open_price = 0
        self.pm_open_price = 0

        self.axis_y3.setRange(
            self.pre_close_price - self.pre_close_price * (0.001 + 0.002 / 6),
            self.pre_close_price + self.pre_close_price * 0.001,
        )
        self.axis_y3.setLabelsVisible(True)
        self.axis_y3.setTickCount(8)

        retail_tick_height = 1000000 / 3
        self.axis_y5.setRange(-retail_tick_height * 4, retail_tick_height * 3)  # 0 上移一个 tick
        self.axis_y5.setLabelsVisible(False)
        self.axis_y5.setTickCount(8)

        # Add axes to the chart
        self.chart.addAxis(self.axis_x, Qt.AlignBottom)
        self.chart.addAxis(self.axis_y, Qt.AlignLeft)
        self.chart.addAxis(self.axis_y2, Qt.AlignRight)
        self.chart.addAxis(self.axis_y3, Qt.AlignLeft)
        self.chart.addAxis(self.axis_y4, Qt.AlignLeft)
        self.chart.addAxis(self.axis_y5, Qt.AlignRight)

        # Create all series via self.create_series
        self._init_all_series()

        # Area series（上下边界不单独 addSeries / attachAxis）
        self.upper_line = QLineSeries()
        self.lower_line = QLineSeries()
        self.upper_line.append(-1, 75)
        self.upper_line.append(10000, 75)
        self.lower_line.append(-1, 25)
        self.lower_line.append(10000, 25)

        self.area = QAreaSeries(self.upper_line, self.lower_line)
        self.area.setBrush(QBrush(QColor(255, 204, 255, 50)))
        self.chart.addSeries(self.area)
        self.area.attachAxis(self.axis_x)
        self.area.attachAxis(self.axis_y4)

        self.mlm = MirrorLineManager(self.chart, self.axis_x, self.axis_y3)

        ########################################################################################################

        # Add text edit
        self.text_edit = QTextEdit()
        self.text_edit.textChanged.connect(self.adjust_text_edit_height)
        self.text_edit.setStyleSheet("background:transparent; border:none;")
        self.text_edit.setEnabled(False)
        self.text_edit.setAttribute(Qt.WA_TransparentForMouseEvents, True)

        self.proxy_widget = QGraphicsProxyWidget()
        self.proxy_widget.setWidget(self.text_edit)

        self.chart.scene().addItem(self.proxy_widget)

        self.ave_price_text = QGraphicsTextItem()
        self.ave_price_text.document().setDocumentMargin(0)
        self.ave_price_text.setDefaultTextColor(QColor("#007799"))
        self.chart.scene().addItem(self.ave_price_text)

        self.price_diff_text = QGraphicsTextItem()
        self.price_diff_text.document().setDocumentMargin(0)
        self.price_diff_text.setDefaultTextColor(QColor("#800080"))
        self.price_diff_text.setZValue(100)
        self.chart.scene().addItem(self.price_diff_text)

        # 创建背景矩形项
        self.price_diff_rect = QGraphicsRectItem(self.price_diff_text.boundingRect())
        self.price_diff_rect.setBrush(QColor(255, 255, 0))  # 设置背景颜色为黄色
        self.price_diff_rect.setZValue(99)  # 保证背景在文本下方
        self.chart.scene().addItem(self.price_diff_rect)

        self.dynamic_volume_text = QGraphicsTextItem()
        self.dynamic_volume_text.document().setDocumentMargin(0)  # 设置文档边距为0
        self.chart.scene().addItem(self.dynamic_volume_text)

        #########################################################################################

        self.custom_ticks = []
        self.custom_labels = []

        self.y2_items = []
        self.y2_right_padding = 0

        # 固定tick数量（建议直接用axis tickCount）
        self.tick_count = self.axis_y2.tickCount()

        # 创建固定数量text item
        for _ in range(self.tick_count):
            item = QGraphicsSimpleTextItem()
            item.setBrush(QBrush(QColor("black")))
            item.setZValue(100)
            self.chart.scene().addItem(item)
            self.y2_items.append(item)

        #########################################################################################
        self.moving_top_price = float("-inf")
        self.moving_bottom_price = float("inf")
        self.moving_middle_price = 0

        #########################################################################################
        # 仓位成本线
        self.position_cost_line = PositionCostLineManager(self.chart, self.axis_x, self.axis_y3)
        #########################################################################################
        self.cost_checkbox.setChecked(True)
        self.cost_checkbox.toggled.connect(
            self.position_cost_line.setVisible
        )

        self.RS_checkbox.toggled.connect(
            self.mlm.switch_lines_visible
        )

        self.entry_checkbox.toggled.connect(
            lambda visible: (
                self.sc_series.setVisible(visible),
                self.bc_series.setVisible(visible),
                self.bcc_series.setVisible(visible),
                self.scc_series.setVisible(visible),
                self.ambiguous_bottom_series.setVisible(visible),
                self.ambiguous_top_series.setVisible(visible),
            )
        )
        self.entry_checkbox.setChecked(True)

        self.trend_lines_visible = True
        self.trend_line_points = []
        self.pre_line_points = []
        self.trend_line_checkbox.setChecked(True)
        self.trend_line_checkbox.toggled.connect(self.set_trend_lines_visible)
        self.trend_line_checkbox.setChecked(False)

        #########################################################################################

        # Update the textedit position when chart is resized
        self.chart.plotAreaChanged.connect(self.update_positions)
        self.axis_y2.rangeChanged.connect(
            lambda *_: (
                self.generate_custom_ticks_and_labels(),
                self.update_y2_items(),
            )
        )

        self.set_axis_range_signal.connect(self.set_axis_range)
        self.draw_signal.connect(self.draw)

        # 启动线程
        self.main_thread = threading.Thread(target=self.stream_realtime_tick_data)
        self.main_thread.daemon = True
        self.main_thread.start()

        self.init_done = True

    def create_series(
        self,
        series_type="line",  # "line" | "spline" | "scatter"
        name=None,
        axis_x=None,
        axis_y=None,
        color="black",
        width=1.2,
        style=Qt.SolidLine,
        dash_pattern=None,
        marker_shape=QScatterSeries.MarkerShapeCircle,
        marker_size=4,
        fill_color=None,
        border_width=None,
        opengl=False,
        visible=True,
        points=None,
        attr_name=None,
    ):
        series_type = series_type.lower()
        if series_type == "spline":
            series = QSplineSeries()
        elif series_type == "scatter":
            series = QScatterSeries()
        else:
            series = QLineSeries()

        if name:
            series.setName(name)

        q_color = color if isinstance(color, QColor) else QColor(color)

        if isinstance(series, QScatterSeries):
            series.setMarkerShape(marker_shape)
            series.setMarkerSize(marker_size)

            if border_width is not None:
                pen = QPen(q_color, border_width)
                pen.setStyle(style)
                series.setPen(pen)
            else:
                series.setBorderColor(q_color)

            if fill_color is None:
                series.setBrush(QBrush(q_color))
            else:
                q_fill = fill_color if isinstance(fill_color, QColor) else QColor(fill_color)
                series.setBrush(QBrush(q_fill))
        else:
            pen = QPen(q_color, width)
            if dash_pattern:
                pen.setDashPattern(dash_pattern)  # setDashPattern 会自动把 pen style 设为 CustomDashLine
            else:
                pen.setStyle(style)
            series.setPen(pen)

        if opengl and hasattr(series, "setUseOpenGL"):
            series.setUseOpenGL(True)

        if points:
            q_points = [
                pt if isinstance(pt, QPointF) else QPointF(pt[0], pt[1])
                for pt in points
            ]
            series.append(q_points)

        self.chart.addSeries(series)

        target_x = axis_x if axis_x is not None else getattr(self, "axis_x", None)
        if target_x is not None:
            series.attachAxis(target_x)
        if axis_y is not None:
            series.attachAxis(axis_y)

        series.setVisible(visible)

        if attr_name:
            setattr(self, attr_name, series)

        return series

    def _init_all_series(self):
        series_specs = [
            # 曲线类
            dict(attr_name="dir_series", series_type="spline", name="主力资金流向", axis_y=self.axis_y2, color="darkgrey", width=1.2, opengl=True),
            dict(attr_name="price_series", series_type="spline", name="价格", axis_y=self.axis_y3, color="#800080", width=1.2, opengl=True),
            dict(attr_name="ave_price_series", series_type="spline", name="均价", axis_y=self.axis_y3, color="#007799", width=1.2, opengl=True),
            dict(attr_name="price_rsi_series", series_type="spline", axis_y=self.axis_y4, color="lightgrey", width=1.3, opengl=True),
            dict(attr_name="retail_flow_series", series_type="spline", axis_y=self.axis_y5, color=QColor(0, 0, 255, 128), width=1.2, opengl=True, points=[(0, 0)]),
            dict(attr_name="retail_close_flow_series", series_type="spline", axis_y=self.axis_y5, color=QColor(46, 139, 87), width=1.2, opengl=True, points=[(0, 0)], visible=False),
            dict(attr_name="temp_price_series", series_type="spline", axis_y=self.axis_y3, color="black", width=1.0, opengl=True),

            # 实心散点类
            dict(attr_name="bc_series", series_type="scatter", axis_y=self.axis_y3, color="red", marker_size=2),
            dict(attr_name="sc_series", series_type="scatter", axis_y=self.axis_y3, color="green", marker_size=2),
            dict(attr_name="bcc_series", series_type="scatter", axis_y=self.axis_y3, color="#FFA500", marker_size=2),
            dict(attr_name="scc_series", series_type="scatter", axis_y=self.axis_y3, color=self.colors["区间多平"], marker_size=2),
            dict(attr_name="pmd_series", series_type="scatter", axis_y=self.axis_y2, color="#20B2AA", marker_size=2),
            dict(attr_name="loss_stop_series", series_type="scatter", axis_y=self.axis_y3, color="darkblue", marker_size=1.2),

            # 空心圈散点类
            dict(attr_name="ambiguous_top_series", series_type="scatter", axis_y=self.axis_y3, color="green", border_width=2, fill_color=QColor(0, 0, 0, 0), marker_size=2),
            dict(attr_name="ambiguous_bottom_series", series_type="scatter", axis_y=self.axis_y3, color="red", border_width=2, fill_color=QColor(0, 0, 0, 0), marker_size=2),
            dict(attr_name="avg_cross_series", series_type="scatter", axis_y=self.axis_y3, color="purple", border_width=2, fill_color=QColor(0, 0, 0, 0), marker_size=2),
            dict(attr_name="price_top_series", series_type="scatter", axis_y=self.axis_y4, color="green", border_width=1.2, fill_color=QColor(0, 0, 0, 0), marker_size=4),
            dict(attr_name="price_bottom_series", series_type="scatter", axis_y=self.axis_y4, color="red", border_width=1.2, fill_color=QColor(0, 0, 0, 0), marker_size=4),
            dict(attr_name="price_ambiguous_top_series", series_type="scatter", axis_y=self.axis_y4, color="darkblue", border_width=1.2, fill_color=QColor(0, 0, 0, 0), marker_size=4),
            dict(attr_name="price_ambiguous_bottom_series", series_type="scatter", axis_y=self.axis_y4, color="#FFA500", border_width=1.2, fill_color=QColor(0, 0, 0, 0), marker_size=4),

            # 线段 / 趋势线 / 参考线类
            dict(attr_name="zero_line", series_type="line", axis_y=self.axis_y2, color="darkgray", width=2, points=[(-1, 0), (100000, 0)]),
            dict(attr_name="x_line", series_type="line", axis_y=self.axis_y, color=QColor(100, 100, 100), width=1, style=Qt.DashLine, points=[(0, 0), (0, 10000)], visible=False),
            dict(attr_name="range_start_line", series_type="line", axis_y=self.axis_y, color="darkorange", width=1, style=Qt.DashLine, visible=False),
            dict(attr_name="range_end_line", series_type="line", axis_y=self.axis_y, color="darkorange", width=1, style=Qt.DashLine, visible=False),
        ]

        for spec in series_specs:
            self.create_series(**spec)

        self.create_series(
            series_type="spline",
            axis_y=self.axis_y4,
            color=QColor(224, 224, 224),
            width=1.5,
            opengl=True,
            points=[(0, 50), (10000, 50)],
        )

        if self.pre_bottom_price and self.pre_top_price:
            self.create_series(
                series_type="line",
                axis_y=self.axis_y3,
                width=1.5,
                dash_pattern=[3, 6],  # 想要更密就传 [3, 2]，想要更疏就传 [10, 6]
                points=[(0, self.pre_close_price), (10000, self.pre_close_price)],
            )

            self.create_series(
                series_type="line",
                axis_y=self.axis_y3,
                color="#D90429",
                width=1.5,
                # dash_pattern=[8, 3],  # 想要更密就传 [3, 2]，想要更疏就传 [10, 6]
                dash_pattern=[3, 6],  # 想要更密就传 [3, 2]，想要更疏就传 [10, 6]
                points=[(0, self.pre_top_price), (10000, self.pre_top_price)],
            )

            self.create_series(
                series_type="line",
                axis_y=self.axis_y3,
                color="#16A34A",
                width=1.5,
                dash_pattern=[3, 6],  # 想要更密就传 [3, 2]，想要更疏就传 [10, 6]
                points=[(0, self.pre_bottom_price), (10000, self.pre_bottom_price)],
            )

            self.create_series(
                series_type="line",
                axis_y=self.axis_y3,
                # color="#5B21B6",
                color="#78350F",
                width=1.5,
                dash_pattern=[3, 6],  # 想要更密就传 [3, 2]，想要更疏就传 [10, 6]
                points=[(0, (self.pre_top_price + self.pre_bottom_price) / 2), (10000, (self.pre_top_price + self.pre_bottom_price) / 2)],
            )
            # print((self.pre_top_price + self.pre_bottom_price) / 2)



    def set_color_zones(self):
        # isHealthy = self.mssm.current_state.get('health', 0)
        # isHealthy = self.mssm.current_state.get('efficiency_health', 1)
        isHealthy = self.mssm.current_state.get('rsi_efficiency_health', 1)

        # if not isHealthy:
        #     # if len(self.mssm.structure_state) > len(self.finished_color_zones):
        #         # print(isHealthy)
        #         # print(len(self.mssm.structure_state))
        #     return
          
        healthy_color = QColor(0, 255, 0, 12)
        unhealthy_color = QColor(255, 0, 0, 12)

        if len(self.mssm.structure_state) > len(self.finished_color_zones):
            # new_state_health = self.mssm.structure_state[-1]["efficiency_health"]
            new_state_health = self.mssm.structure_state[-1]["rsi_efficiency_health"]
            self.finished_color_zones.append((
                self.mssm.structure_state[-1]["start_idx"], 
                self.mssm.structure_state[-1]["end_idx"], 
                healthy_color if new_state_health else unhealthy_color
            ))

        start = self.mssm.current_state["start_idx"]
        end = len(self.price_rsi.rsi_list) - 1

        self.current_color_zone = (start, end, healthy_color if isHealthy == 1 else unhealthy_color)

        # print(self.color_zones)

        # self.viewport().update()  # 触发重绘
        self.chart.scene().update()





    def drawBackground(self, painter: QPainter, rect: QRectF):
        """重写 QGraphicsView 的 drawBackground，在视图背景上绘制色块"""
        super().drawBackground(painter, rect)

        # 获取图表的绘图区（在场景坐标系中）
        plot_area = self.chart.plotArea()
        if plot_area.isNull():
            return

        # 获取 X 轴范围
        # axis_x = self.chart.axisX()
        # 方案一：获取第一个横向轴（适用于绝大多数只有一个X轴的场景）
        horizontal_axes = self.chart.axes(Qt.Horizontal)
        if horizontal_axes:
            axis_x = horizontal_axes[0]
        else:
            axis_x = None
            # 处理找不到坐标轴的情况
        if axis_x is None:
            return
        min_x, max_x = axis_x.min(), axis_x.max()
        if min_x >= max_x:
            return

        # 将绘图区从场景坐标映射到视图坐标（因为 drawBackground 是在视图坐标系中绘制）
        view_plot_area = self.mapFromScene(plot_area).boundingRect()
        if view_plot_area.isNull():
            return

        # 准备虚线画笔（共用）
        dash_pen = QPen(QColor(119, 136, 153, 90))
        # dash_pen.setStyle(Qt.PenStyle.DashLine)
        dash_pen.setWidth(0.7)

        top_y = plot_area.top()
        bottom_y = plot_area.bottom()


        for x_start, x_end, color in self.finished_color_zones + [self.current_color_zone] if self.current_color_zone else []:

            visible_start = max(x_start, min_x)

            visible_end = min(x_end, max_x)

            if visible_start >= visible_end:
                continue

            left_x = view_plot_area.left() + (

                (visible_start - min_x) / (max_x - min_x)

            ) * view_plot_area.width()

            right_x = view_plot_area.left() + (

                (visible_end - min_x) / (max_x - min_x)

            ) * view_plot_area.width()

            painter.setPen(Qt.PenStyle.NoPen)

            rect_to_fill = QRectF(

                left_x,

                view_plot_area.top(),

                right_x - left_x,

                view_plot_area.height() - (view_plot_area.height() / (self.axis_y4.tickCount() - 1))

            )

            painter.fillRect(rect_to_fill, color)

            # 当前区块不画右边界

            if (x_start, x_end, color) == self.current_color_zone:

                continue

            painter.setPen(dash_pen)

            # 只有当真正的右边界在可视范围内时才画虚线

            if min_x <= x_end <= max_x:

                painter.drawLine(right_x, top_y, right_x, bottom_y)

    def _set_title(self, extra_text:str= '', title_color:str= 'black'):
        if not self.name:
            code_split = self.code.split('_')
            name = code_split[0]
            code = code_split[1]
        else:
            name = self.name
            code = self.code[4:]



        self.title_item.setHtml(f"""
            <span style="
                font-size:16px;
                font-weight:bold;
                color:{title_color};
            ">
                {extra_text}{name} ({code})
            </span>
        """)

    def chart_zoom(self, scale):

        total = self.price_series.count() + 10
        if total < 12:
            return

        axis = self.axis_x

        left = axis.min()
        right = axis.max()

        width = right - left

        mouse_x = self.mouse_x

        if mouse_x is None:
            mouse_x = self.viewport().width() / 2

        ratio = mouse_x / self.viewport().width()

        mouse_value = left + ratio * width

        new_width = width * scale
        new_width = max(300, min(total, new_width))

        new_left = mouse_value - ratio * new_width
        new_right = new_left + new_width

        data_min = 0
        data_max = total - 1

        if new_left < data_min:
            new_left = data_min
            new_right = new_left + new_width

        if new_right > data_max:
            new_right = data_max
            new_left = new_right - new_width

        new_left = max(0, new_left)

        axis.setRange(new_left, new_right)
        if self.drag_move_price_action.isChecked():
            # self.base_price = self.price_trend.prices[int(self.axis_x.min())] if self.price_trend.prices else self.base_price
            self.set_price_range(True)

        self.update_positions()
    
    def keyPressEvent(self, event):
        key = event.key()

        if key == Qt.Key_Up:
            self.chart_zoom(0.8)
        elif key == Qt.Key_Down:
            self.chart_zoom(1.25)
        
        elif key == Qt.Key_Left:
            # self.retail_close_flow_series.setVisible(not self.retail_close_flow_series.isVisible())
            self.axis_x.setMax(self.axis_x.max() + 10)
            if self.axis_x.max() > self.price_series.count():
                self.update_positions()
        elif key == Qt.Key_Right:
            self.axis_x.setMax(self.axis_x.max() - 10)
            if self.axis_x.max() > self.price_series.count():
                self.update_positions()
        elif event.key() == Qt.Key_Control:
            
            self.auto_order_cb.toggle()

        super().keyPressEvent(event)  



    @Slot(object, int)
    def set_axis_range(axis: QValueAxis, max: int):
        axis.setRange(-max, max)

    def alert(self, type: str, is_history: bool = False):
        if is_history:
            return

        if not self.sound_switch_action.isChecked():
            return

        if self.main_window.monitor_lock and type == 'trade':
            return

        
        alert_types = {
            "long": "C:\\Windows\\Media\\chimes.wav", 
            "short": "C:\\Windows\\Media\\chord.wav",
            "reduce_long": "C:\\Windows\\Media\\ringout.wav",
            "reduce_short": "C:\\Windows\\Media\\Windows Battery Critical.wav",
            "alarm": "C:\\Windows\\Media\\Windows Notify Calendar.wav",
            "trade": "C:\\Windows\\Media\\Windows Shutdown.wav",
            "trade_caution": "C:\\Windows\\Media\\Windows Exclamation.wav",
        }

        try:
            winsound.PlaySound(alert_types[type], winsound.SND_FILENAME | winsound.SND_ASYNC)
        except:
            pass
    
    
    def stream_realtime_tick_data(self):
        if not self.name:
            return
        """实时数据流监听"""
        

        while not self.stop_event.is_set():
            ########################################################################################################
            # 初始化
            # 每次出错都要新建一个session，避免旧session还没有处理完成导致C级错误
            resp = None
            new_cookies, new_ua, nid = CookiesManager.get_cookies()
            session = cffi_session(cookies_str= new_cookies)
            # session.keep_alive = True  # 无用？
            session.headers.update({
                "Accept": "text/event-stream",
                "Cache-Control": "no-cache",
                "Connection": "keep-alive",
                "Accept-Encoding": "identity",  # 禁用压缩，减少延迟
                # "Referer": f"https://quote.eastmoney.com/f1.html?newcode=1.600010",
                "Referer": f"https://quote.eastmoney.com/qihuo/{self.code[4:]}.html",
                "Origin": "https://quote.eastmoney.com",
            })

            url = f"https://{random.randint(30, 89)}.futsseapi.eastmoney.com/sse/{self.code.replace('.', '_')}_mx/?token={nid}"
            
            self.first_realtime_data = None
            self.history_drawn.clear()
            self.flush_done.clear()
            self.flush_started = False
            
            # self.main_window.statusBar_showmessage_signal.emit(f'{self.code} 重新初始化', '')
            ########################################################################################################

            if not is_in_trade_time(self.code):
                # 未在交易时间段，无实时数据
                self.first_realtime_data = []
                if self.last_data_index == 0:
                    threading.Thread(target=self.fetch_history, args=()).start()
                else:
                    self.history_drawn.set()
            # 防止session出错退出
            try:
                # with self.session.get(url, stream=True, timeout=timeout) as resp:
                resp = session.get(url, stream=True, timeout= None)
                self.main_window.statusBar_showmessage_signal.emit(f'{self.code[4:]} 监控中', '')
                # self.resp = resp  # 将响应对象存储在类中
                for line in resp.iter_lines():
                    # print('监控中...')
                    if self.stop_event.is_set():
                        break
                    if not line:
                        continue
                    
                    if line.startswith(b"data:"):
                        # data_str = line[5:].decode("utf-8")
                        # data = json.loads(data_str)
                        data = json.loads(line[5:])
                        # print(data)
                        mx = data.get("mx", [])

                        # mx = [{"cjbs":0,"dm":"ag2512","jylx":1,"p":1153.5,"sc":190,"uid":"SHFE|ag2512","utime":1760619603,"vol":328,"zcl":-6,"zsjd":0}]
                        # print('here')
                        if self.first_realtime_data is None:
                            # self.first_realtime_data = mx if not mx else mx[0]
                            self.first_realtime_data = mx
                            # 在获取到第一条实时数据后启动历史数据的请求
                            threading.Thread(target=self.fetch_history, args=()).start()

                        if not mx:
                            if self.history_drawn.is_set() and self.realtime_queue.empty() and (not self.flush_done.is_set()):
                                self.flush_done.set()
                            continue
                        
                        # 在历史数据加载完毕之前，缓存实时数据
                        if not self.history_drawn.is_set():# or not self.draw_done: # or not self.realtime_queue.empty():
                            self.realtime_queue.put(mx)
                        elif not self.flush_done.is_set():
                            self.realtime_queue.put(mx)
                            if not self.flush_started:
                                self.flush_started = True
                                threading.Thread(target=self.flush_realtime_queue).start()
                        else:
                            # 历史数据加载完成后，直接绘制实时数据
                            self.draw_signal.emit(mx, False)
            except Exception as e:
                # if resp is not None:
                #     resp.close()
                # 防御性刷新cookies
                CookiesManager.get_cookies(refresh= True)

                self.main_window.statusBar_showmessage_signal.emit(f'{self.code[4:]} {e}', '')
                
                # self.main_thread = threading.Thread(target=self.stream_realtime_tick_data)
                # self.main_thread.start()
            finally:
                threading.Thread(target= self.async_close,args=(resp, session),daemon=True).start()
  

    def deduplicate_data(self, data: list):
        """按规则去重"""
        # 使用 Counter 统计每条数据的出现次数
        count_data = Counter(map(tuple, data))

        # 结果列表，用来保存去重后的数据
        result = []

        # 记录每条数据已经添加的次数
        added_count = {}

        # 遍历每条数据，按规则去重
        for item in data:
            t_item = tuple(item)  # 转为元组，便于在计数器中查找

            # 如果该数据出现次数大于 1
            occurrences = count_data[t_item]
            
            # 初始化记录已添加次数
            if t_item not in added_count:
                added_count[t_item] = 0

            # 对于出现一次的数据，直接保留
            if occurrences == 1:
                result.append(item)
                continue

            # 每条数据最多加入出现次数的半数
            # 如果要考虑出现奇数条的数据，可以使用math.ceil(occurrences / 2)，暂时不用考虑
            if added_count[t_item] < occurrences // 2:
                result.append(item)  # 添加到结果中
                added_count[t_item] += 1  # 更新已添加次数

        return result

    ############################################################################
    def async_close(self, response, session):
        try:
            if response is not None:
                response.close()
        except Exception as e:
            print(f'close response error: {e}')

        try:
            if session is not None:
                session.close()
        except Exception as e:
            print(f'close session error: {e}')

        print('response and session closed')
    ############################################################################

    def fetch_history(self):
        
        # print(self.main_window.isIPv4())
        """获取历史数据"""
        # session = Session()
        # session = get_ipv4_session()
        history_mx = []
        retry_time = 0
        max_retry = 2
        while not history_mx:
            response = None
            new_cookies, _, _ = CookiesManager.get_cookies()
            session = cffi_session(ipv4= self.main_window.isIPv4(), cookies_str= new_cookies)
            session.headers.update({
                "Accept": "text/event-stream",
                "Cache-Control": "no-cache",
                "Connection": "keep-alive",
                "Accept-Encoding": "identity",  # 禁用压缩，减少延迟
                "Referer": f"https://quote.eastmoney.com/f1.html",
                "Origin": "https://quote.eastmoney.com",
                "Cookie": new_cookies,
            })
            # print(session.headers)

            url = f'https://{random.randint(1, 99)}.push2.eastmoney.com/api/qt/stock/details/sse?fields1=f1&fields2=f51,f52,f53,f54,f55&mpi=1000&dect=1&ut=bd1d9ddb04089700cf9c27f6f7426281&fltt=2&pos=-0&secid={self.code}&wbp2u=|0|0|0|web'
            try:
                response = session.get(url, stream=True, timeout= 1.5)
                chunk = next(response.iter_lines())
                # response.close()

            except Exception as e:
                # print('something wrong with the api, trying to generate new cookies...')
                retry_time += 1
                if retry_time > max_retry:
                    self.main_window.statusBar_showmessage_signal.emit(f'{self.code[4:]} 重试次数超过最大重试次数，获取历史数据失败', '')
                    return
                    
                self.main_window.statusBar_showmessage_signal.emit(f'{self.code[4:]} 重新生成cookies', '')

                new_cookies, new_ua, _ = CookiesManager.get_cookies(refresh= True)
                if not new_cookies:
                    self.main_window.statusBar_showmessage_signal.emit(f'{self.code[4:]} cookies生成失败', '')
                    time.sleep(random.uniform(0.01, 0.09))
                    continue
                
                time.sleep(random.uniform(0.01, 0.09))

            else:
                try:
                    history_mx = list(
                        map(
                            lambda x: x.split(','),    
                            json.loads(chunk[5: ]).get('data', []).get('details', [])
                        )
                    )
                    if not history_mx:
                        # print('暂无数据，可能未开盘')
                        self.main_window.statusBar_showmessage_signal.emit(f'{self.code[4:]} 等待开盘', '')
                        self.history_drawn.set()
                        return

                    history_mx = self.deduplicate_data(history_mx)  # 新的去重方案

                    ############################################################################################################################################
                    # 处理历史数据衔接问题
                    if len(history_mx) < self.last_data_index:
                        self.main_window.statusBar_showmessage_signal.emit(f'{self.code[4:]} 数据缺失，重试', '')
                        # 实际上self.last_data_index初始化为0，并不是真正的索引，而是元素个数
                        history_mx.clear()
                        time.sleep(random.uniform(0.01, 0.09))
                        continue    # 如果历史数据长度小于self.last_data_index，说明历史数据不完整，需要重新获取
                                       
                    history_mx = history_mx[self.last_data_index:]  # 切片跳过已处理的数据

                    if not history_mx:
                        if not self.first_realtime_data:
                            # 说明历史数据衔接完成, 不进入draw，容易出错
                            self.history_drawn.set()
                            self.main_window.statusBar_showmessage_signal.emit(f'{self.code[4:]} 历史数据加载完成', '')
                            return

                        # 说明历史数据缺失，需要重新获取
                        history_mx.clear()
                        time.sleep(random.uniform(0.01, 0.09))
                        continue
                    ############################################################################################################################################
                    self.draw_signal.emit(history_mx, True)
                    self.main_window.statusBar_showmessage_signal.emit(f'{self.code[4:]} 历史数据加载完成', '')
                    # session_clear(response, session)
                except Exception as e:
                    self.main_window.statusBar_showmessage_signal.emit(f'{self.code[4:]} {e} 获取历史数据错误，重试', '')
                    time.sleep(random.uniform(0.01, 0.09))
                    continue
            finally:
                threading.Thread(target= self.async_close,args=(response, session),daemon=True).start()


    def flush_realtime_queue(self):
        """绘制缓存的实时数据"""
        while not self.realtime_queue.empty():
            mx = self.realtime_queue.get()
            # print(mx)
            self.draw_signal.emit(mx, False)
        self.flush_done.set()
        

    # @Slot(list)
    # def draw(self, data: list):
    #     print(data)

    def process_history_data(self, _data):
        ss = int(_data[2])
        time_str = _data[0]
        current_price = float(_data[1])
        zcl = int(_data[3])
        jylx = int(_data[4])
        tick_type = self.get_tick_type(ss, zcl, jylx)

        return ss, time_str, current_price, zcl, jylx, tick_type

    def process_realtime_data(self, _data):
        # print(_data)
        ss = _data["vol"]
        # 毫秒时间戳
        # timestamp = _data["utime"]
        # 转成 datetime 对象
        # dt = datetime.datetime.fromtimestamp(timestamp)  
        # 格式化为只显示时间
        time_str = datetime.fromtimestamp(_data["utime"]).strftime("%H:%M:%S")
        current_price = _data["p"]
        zcl = _data["zcl"]
        jylx = _data["jylx"]
        tick_type = self.get_tick_type(ss, zcl, jylx)

        return ss, time_str, current_price, zcl, jylx, tick_type

    
    def process_tick_data(self, _data):
        if isinstance(_data, list):
            return self.process_history_data(_data)
        elif isinstance(_data, dict):
            return self.process_realtime_data(_data)

    def get_tick_type(self, ss, zcl, jylx):
        """
        ss: 成交量 (r[2])
        zcl: 增仓量 (r[3])
        jylx: 交易类型 (r[4]) 1=多, 2=空
        """
        if zcl > 0 and abs(zcl) == ss:
            return "双开"
        elif zcl < 0 and abs(zcl) == ss:
            return "双平"
        elif jylx == 1 and zcl < 0:
            return "多平"
        elif jylx == 2 and zcl < 0:    
            return "空平"
        elif jylx == 2 and zcl > 0:
            return "多开"
        elif jylx == 1 and zcl > 0:
            return "空开"
        elif jylx == 2 and zcl == 0:
            return "多换"
        elif jylx == 1 and zcl == 0:
            return "空换"
        else:
            return ""


    def set_trend_lines_visible(self, visible):
        self.trend_lines_visible = visible
        self.viewport().update()

    def set_moving_middle_price(self, price: float, ma: float):
        if abs(price - ma) >= self.min_price_change * 10:
            if price < ma and price < self.moving_bottom_price:
                self.moving_top_price = float("-inf")
                self.moving_bottom_price = price
                self.moving_middle_price = (ma + price) / 2
            elif price > ma and price > self.moving_top_price:
                self.moving_bottom_price = float("inf")
                self.moving_top_price = price
                self.moving_middle_price = (ma + price) / 2
        self.viewport().update()

    def adjust_x_range_for_labels(self):

        axis_x = self.chart.axisX()

        xmin = axis_x.min()
        xmax = axis_x.max()

        text_width_px = 0

        max_extra = 0


        for text_item in self.segment_texts:

            text_width_px = max(text_width_px, text_item.boundingRect().width())

        if max_extra > 0:

            self.axis_x.setMax(
                self.axis_x.max() + max_extra
            )
  
    
    def add_time_label(self, time_text, change_text, is_red):
        """
        time_text     时间
        change_text   第二行文字
        is_red        True=红 False=绿
        """

        time_label_text = f"{time_text}\n{change_text}"

        lines = time_label_text.split("\n")

        width = max(self.time_label_fm.horizontalAdvance(i) for i in lines) #+ 14

        height = self.time_label_fm.height() * len(lines) #+ 10

        self.time_label_infos.append({
            "width": width,
            "height": height,
            "text": time_label_text,
            "is_red": is_red
        })

    def update_time_label(self):
        """
        x             鼠标对应的View坐标
        """

        self.time_label_visible = True

        self.viewport().update(self.time_label_rect.toRect().adjusted(-2, -2, 2, 2))

    
    def set_price_range(self, force_change: bool= False):
        if not self.price_trend.prices:
            return

        price_list = self.price_trend.prices + ([self.mlm.support] if self.mlm.support else []) + ([self.mlm.resistance] if self.mlm.resistance else []) + (self.mlm.support_list if self.mlm.support_list else []) + (self.mlm.resistance_list if self.mlm.resistance_list else [])

        max_price = max(price_list)
        min_price = min(price_list)

        # max_price = max([current_price] + self.mlm.key_prices_list)
        # min_price = min([current_price] + self.mlm.key_prices_list)

        # base_price = self.pre_close_price if self.pre_close_action.isChecked() else self.open_price
        if self.drag_move_price_action.isChecked():
            base_price = self.price_trend.prices[int(self.axis_x.min())] if self.price_trend.prices else self.pre_close_price
        else:
            base_price = self.pre_close_price if self.pre_close_action.isChecked() else self.open_price


        diff_max = max(abs(base_price - max_price), abs(base_price - min_price))

        # 根据与pre_close_price的比较结果进行舍入
        diff_max = math.ceil(diff_max / self.min_price_change) * self.min_price_change

        # print(self.axis_y3.tickCount())
        if self.axis_y3.max() <= base_price + diff_max or force_change:
            # max_deviation = diff_max
            min_deviation = base_price * 0.005
            max_deviation = max(diff_max, min_deviation)
            # print(max_deviation)

            # ✅ tick[1] ~ tick[6] 显示真实数据，共 6 个间距
            tick_height = (max_deviation * 2) / 6

            # ✅ 中轴人为上移，让 pre_close_price 落在 tick[3.5]，上下各 3 tick_height
            # ✅ tick[0] 预留为留白
            lower_limit = base_price - tick_height * 3 - tick_height  # 多一个 tick_height 做底部留白
            upper_limit = base_price + tick_height * 3

            self.axis_y3.setRange(lower_limit, upper_limit)

        if force_change:
            self.update_positions()

    @Slot(list)
    def draw(self, data: list, is_history: bool= False):
        # 删除的间隔
        #delete_interval = 24
        # 历史数据衔接问题改在了fetch_history中
        try:
            self.draw_done = False
          
            found_first_realtime_data = False

            history_count = 0

            history_buffer = {
                "price": [],
                "dir": [],
                "ave_price": [],
                "rsi": [],
                "retail_flow": [],
                "retail_close_flow": [],
                "top": [],
                "bottom": [],
                "amb_top": [],
                "amb_bottom": []
            }

            if is_history and self.last_data_index == 0:
                is_initial_load = True
            else:
                is_initial_load = False

            for _data in data:
                ######################################################################################################################################
                # 首先把数据统一化
                ss, time_str, current_price, zcl, jylx, tick_type = self.process_tick_data(_data)
                self.inc_thres_calc.add_value(ss)
                # tuple_data = (ss, time_str, current_price, zcl, jylx)


                if is_history and self.first_realtime_data:
                    # 与第一条实时数据相同的时候就跳出循环，用实时数据更新
                    _ss, _time_str, _current_price, _zcl, _jylx, _ = self.process_realtime_data(self.first_realtime_data[0])
                    if time_str == _time_str and ss == _ss and current_price == _current_price and zcl == _zcl and jylx == _jylx:
                        found_first_realtime_data = True
                        self.main_window.statusBar_showmessage_signal.emit(f'{self.code[4:]} 数据处理完成', '')
                        break           
                
                # self.last_tuple_data = tuple_data
                # 原先是进来就直接统计
                # self.last_data_index += 1
                ######################################################################################################################################

                if ss > self.deal_threshold:
                    self.time_list.append(time_str)

                    if tick_type == "多开":
                        self.rt_deal['多开'] = self.rt_deal['多开'] + ss
                        self.rt_deal['资金流向'] = self.rt_deal['资金流向'] + (current_price * ss)
                        self.mf.update(current_price * ss, ss)
                        self.tick_type.append(['多开', ss])
                    elif tick_type == "空平":
                        self.rt_deal['空平'] = self.rt_deal['空平'] + ss
                        self.rt_deal['资金流向'] = self.rt_deal['资金流向'] + (current_price * ss)
                        self.mf.update(current_price * ss, ss)
                        self.tick_type.append(['空平', ss])

                    elif tick_type == "空开":
                        self.rt_deal['空开'] = self.rt_deal['空开'] + ss
                        self.rt_deal['资金流向'] = self.rt_deal['资金流向'] - (current_price * ss)
                        self.mf.update(-current_price * ss, -ss)
                        self.tick_type.append(['空开', ss])
                    elif tick_type == "多平":
                        self.rt_deal['多平'] = self.rt_deal['多平'] + ss
                        self.rt_deal['资金流向'] = self.rt_deal['资金流向'] - (current_price * ss)
                        self.mf.update(-current_price * ss, -ss)
                        self.tick_type.append(['多平', ss])

                    elif tick_type == "多换":
                        self.mf.update(0, 0)
                        self.tick_type.append(['多换', ss])
                    elif tick_type == "空换":
                        self.mf.update(0, 0)
                        self.tick_type.append(['空换', ss])
                    
                    elif tick_type == "双开":
                        self.rt_deal['多开'] = self.rt_deal['多开'] + ss
                        self.rt_deal['空开'] = self.rt_deal['空开'] + ss
                        self.mf.update(0, 0)
                        self.tick_type.append(['双开', ss])
                    elif tick_type == "双平":
                        self.rt_deal['多平'] = self.rt_deal['多平'] + ss
                        self.rt_deal['空平'] = self.rt_deal['空平'] + ss
                        self.mf.update(0, 0)
                        self.tick_type.append(['双平', ss])

           
                    # if self.last_data_index == 0:
                    #     print(current_price)
                    self.total_amount = self.total_amount + current_price * ss  
                    self.total_ss = self.total_ss + ss
                    ave_price = round(self.total_amount / self.total_ss, 2)

                    price_dif, price_dea, price_macd_bar = self.price_macd.update(current_price)
                    moeny_dif, money_dea, money_macd_bar = self.money_macd.update(self.rt_deal['资金流向'])

                    price_rsi = self.price_rsi.update(current_price)
                    self.money_rsi.update(self.rt_deal['资金流向'])

                    self.price_trend.update(current_price)

                    self.mf.mf_sum_list.append(self.rt_deal['资金流向'])  # 这个才是累计资金流
                    self.retail_flow_list.append(self.retail_flow)

                    self.mssm.update()

                    ##############################################################################
                    try:
                        if self.main_window.ctp_login_success:
                            contract_pos = self.main_window.ctp_trader.position_cost.get(self.code[4: ], None)
                            if contract_pos:
                                if contract_pos.get('long', {}).get('volume', 0) > 0 and price_rsi < self.price_rsi.bottom_threshold:
                                    # self.main_window.ctp_trader.close(self.code[4: ], 'long', ss)
                                    self.alert("reduce_short", is_history)
                                elif contract_pos.get('short', {}).get('volume', 0) > 0 and price_rsi > self.price_rsi.top_threshold:
                                    self.alert("reduce_long", is_history)
                                    # self.main_window.ctp_trader.close(self.code[4: ], 'short', ss)
                    except Exception as e:
                        print(e)



                    ##############################################################################
                    # 开盘价处理
                    if len(self.price_trend.prices) == 1:
                        self.open_price = current_price
                        
                        if not self.pre_close_action.isChecked():
                            self.set_price_range(True)
                    
                    if time_str < "15:00:00":
                        if not self.am_open_price and time_str > "08:58:00":
                            self.am_open_price = current_price
                        if not self.pm_open_price and time_str > "13:28:00":
                            self.pm_open_price = current_price
                    # print(self.open_price, self.am_open_price, self.pm_open_price)
                    ##############################################################################


                    current_trend, current_trend_count, current_index, is_strong, is_divergenced = self.price_rsi.current_trend_status()
                    isPriceMacdKeepingUp = False if len(self.price_macd.macd_bar_list) < 3 else price_macd_bar > self.price_macd.macd_bar_list[-2] > self.price_macd.macd_bar_list[-3]
                    isPriceMacdKeepingDown = False if len(self.price_macd.macd_bar_list) < 3 else price_macd_bar < self.price_macd.macd_bar_list[-2] < self.price_macd.macd_bar_list[-3]

                    try:
                        process_trading_logic(
                            self, 
                            _data, 
                            current_trend, 
                            current_trend_count, 
                            price_rsi, 
                            current_index, 
                            current_price, 
                            is_strong, 
                            is_divergenced, 
                            isPriceMacdKeepingUp, 
                            isPriceMacdKeepingDown, 
                            price_macd_bar, 
                            ave_price, 
                            is_history,
                            QPointF(history_count, current_price) if is_initial_load else QPointF(self.price_series.count(), current_price)
                        )  
                    except Exception as e:
                        print(e)

                    if not is_initial_load:
                        self.dir_series.append(self.dir_series.count(), self.rt_deal['资金流向'])
                        self.price_series.append(self.price_series.count(), current_price)
                        self.temp_price_series.clear()
                        
                        self.ave_price_series.append(self.ave_price_series.count(), ave_price)
                        self.price_rsi_series.append(self.price_rsi_series.count(), price_rsi)
                        self.retail_flow_series.append(self.price_rsi_series.count(), self.retail_flow)     # self.price_rsi_series.count()为多添加一个点
                        self.retail_close_flow_series.append(self.price_rsi_series.count(), self.retail_close_flow)     # self.price_rsi_series.count()为多添加一个点

                        if price_rsi > self.price_rsi.top_threshold:
                            if price_rsi > 90:
                                self.price_ambiguous_top_series.append(self.price_rsi_series.count() - 1, price_rsi)
                            else:
                                self.price_top_series.append(self.price_rsi_series.count() - 1, price_rsi)
                            # self.alert('long')
                        elif price_rsi < self.price_rsi.bottom_threshold:
                            if price_rsi < 10:
                                self.price_ambiguous_bottom_series.append(self.price_rsi_series.count() - 1, price_rsi)
                            else:
                                self.price_bottom_series.append(self.price_rsi_series.count() - 1, price_rsi)

                        # self.mlm.add_point(current_price, ave_price)

                        self.set_moving_middle_price(current_price, ave_price)

                        self.mlm.update_possible_top_bottom(self.price_rsi.possible_top, self.price_rsi.possible_bottom)

                    else:  
                        x = history_count
                        history_count += 1

                        history_buffer["price"].append(QPointF(x, current_price))
                        history_buffer["dir"].append(QPointF(x, self.rt_deal['资金流向']))
                        history_buffer["ave_price"].append(QPointF(x, ave_price))
                        history_buffer["rsi"].append(QPointF(x, price_rsi))
                        history_buffer["retail_flow"].append(QPointF(x, self.retail_flow))
                        history_buffer["retail_close_flow"].append(QPointF(x, self.retail_close_flow))

                        # RSI 条件线
                        if price_rsi > self.price_rsi.top_threshold:
                            if price_rsi > 90:
                                history_buffer["amb_top"].append(QPointF(x, price_rsi))
                            else:
                                history_buffer["top"].append(QPointF(x, price_rsi))

                        elif price_rsi < self.price_rsi.bottom_threshold:
                            if price_rsi < 10:
                                history_buffer["amb_bottom"].append(QPointF(x, price_rsi))
                            else:
                                history_buffer["bottom"].append(QPointF(x, price_rsi))

                    price_levels = {"昨高": self.pre_top_price, "昨低": self.pre_bottom_price, "昨中": (self.pre_top_price + self.pre_bottom_price) / 2, "均价": ave_price}
                    result = self.price_crossing_detector.update(price_levels, current_price)
                    if result.triggered:
                        # print(result)
                        self.main_window.statusBar_show_trade_msg_signal.emit(f'{time_str} {self.code} {current_price} {result.message}')
                        self.alert('trade', is_history= is_history)

                    self.mlm.add_point(current_price, ave_price)

                    self.set_color_zones()
                    
                    # 交易提示音
                    if self.price_rsi.group_index and len(self.price_rsi.group_index[-1]) >= 9:
                        # 如果rsi接近10，就先观察，用不同的提示音区分
                        if price_rsi > self.price_rsi.top_threshold or price_rsi < self.price_rsi.bottom_threshold:
                            self.alert('trade_caution', is_history= is_history)
                    else:
                        pass
                        # self.alert('trade', is_history= is_history)

                    # 在数据更新后计算段落标签
                    # if not is_history:
                    self.calculate_segment_labels()
                    ############################################################################
                    # 更新时间标签
                    self.add_time_label(self.time_list[-1], f'{current_price} {tick_type}：{ss} 手', tick_type in ['多开', '空平'])
                    ############################################################################
                    # 更新指标
                    try:
                        if (self.indicator_dialog is not None) and (self.indicator_dialog.update_finished):
                            self.indicator_dialog.update_data()
                    except Exception as e:
                        print(e)       

                    if self.range_action.isChecked():
                        arrow_text = lambda data: '<span style="color: black;">-</span>' if (len(data) < 2) or (data[-1] == data[-2]) else ('<span style="color: red;">↑</span>' if data[-1] > data[-2] else '<span style="color: green;">↓</span>')
                        p_arrow_text = '<span style="color: black;">-</span>' if not isPriceMacdKeepingDown and not isPriceMacdKeepingUp else('<span style="color: red;">↑</span>' if isPriceMacdKeepingUp else '<span style="color: green;">↓</span>')
                        strength = 0 if len(self.price_rsi.group_index) < 2 else len(self.price_rsi.group_index[-1]) - len(self.price_rsi.group_index[-2])
                        # strength_text = '<span style="color: black;">0</span>' if not self.price_rsi.completed_trend else (f'<span style="color: red;">{strength}</span>' if strength > 0 else f'<span style="color: green;">{strength}</span>')
                        strength_color = 'black' if strength == 0 else 'red' if strength > 0 else 'green'
                        # divergence_text = '<span style="color: black;">0</span>' if len(self.price_rsi.completed_trend) < 2 else (f'<span style="color: red;">{divergence}</span>' if divergence > 0 else f'<span style="color: green;">{divergence}</span>')
                        divergence_color = 'black' if is_divergenced == 0 else 'red' if is_divergenced > 0 else 'green'

                        ave_price_text = lambda x: f'<span style="color: black;">{int(x)}</span>' if x == 0 else f'<span style="color: green;">{int(x)}</span>' if x < 0 else f'<span style="color: red;">{int(x)}</span>'

                        p_range_text = lambda top, bottom: '' if not top or not bottom else f'''
                            <br>
                            <span style="color: black;">{int(bottom)}</span> ~ <span style="color: black;">{int(top)}</span>
                            差：<span style="color: black;">{int(top) - int(bottom)}</span>
                        '''
                        
                        # support_text = f'<span style="color: red;">支撑</span>：<span style="color: black;">{int(self.mlm.support)}</span>' if self.mlm.support else ''
                        # resistance_text = f'<span style="color: green;">阻力</span>：<span style="color: black;">{int(self.mlm.resistance)}</span>' if self.mlm.resistance else ''
                        html_text = f'''pRSI:{arrow_text(self.price_rsi.rsi_list)} pDIFF:{arrow_text(self.price_macd.dif_list)} pMACD:{arrow_text(self.price_macd.macd_bar_list)}{p_arrow_text}
                                        <br>
                                        pRSI强弱:<span style="color: {strength_color};">{strength}</span> pRSI背离:<span style="color: {divergence_color};">{is_divergenced}</span>
                                        <br>
                                        均价差：<span style="color: black;">{ave_price_text(current_price - ave_price)}</span>
                                    '''# + arrow_text(self.money_macd.dif_list)
                                    # {f'<br>{support_text} {resistance_text}' if self.mlm.support or self.mlm.resistance else ''}
                        # html_text = f'pRSI:{arrow_text(self.price_rsi.rsi_list)} pDIFF:{arrow_text(self.price_macd.dif_list)} pMACD:{p_arrow_text}'# + arrow_text(self.money_macd.dif_list)
                        # self.float_window.set_label_signal.emit(html_text[: -4])
                        self.float_window.set_label_signal.emit(html_text)
                    else:
                        try:
                            if self.indicator_dialog is None and self.float_window.parent_indicator_dialog is not None:
                                self.float_window.parent_indicator_dialog = None
                        except:
                            pass

                    
                    # print(f"{time_str}  {current_price:.2f} {self.price_rsi.possible_bottom} ~ {self.price_rsi.possible_top} {price_rsi}")
                         
                    # 动态调整范围
                    # print(self.update_axis_to_avoid_labels())
                    if self.axis_x.max() - 10 < max(self.price_series.count(), history_count):
                    # if self.axis_x.max() - self.update_axis_to_avoid_labels() < max(self.price_series.count(), history_count):
                        self.axis_x.setMax(self.axis_x.max() + 1)
                        # setMax并不触发plotarea的changed事件，手动更新位置
                        self.update_positions()
                        # self.viewport().update()
                        # self.chart.scene().update()
                    else:
                        self.update_ave_price_line(ave_price)
                        if not is_history:
                            self.mlm.set_price_text()
                        self.update_dynamic_volume_text(current_price)

                    if self.axis_y2.max() <= abs(self.rt_deal['资金流向']):
                        abs_val = abs(self.rt_deal['资金流向'])
                        min_val = abs_val * 0.01
                        range_max = abs_val + min_val  # 保证不为0，避免范围太小

                        # ✅ 用 tick[1] ~ tick[6] 表示实际范围，共 6 个 tick 间距
                        tick_height = (range_max * 2) / 6

                        # ✅ 中轴人为上移：0 位于 tick[3] ~ tick[4] 之间，底部多出 1 tick 留白
                        lower_limit = -range_max - tick_height  # 多一个 tick 高度作为留白
                        upper_limit = range_max

                        self.axis_y2.setRange(lower_limit, upper_limit)

                    self.set_price_range()

                    
                # elif ss <= self.retail_threshold:
                elif ss <= max(self.deal_threshold / 3, 1):
                    ######################################################################################
                    # if tick_type == "多开":
                    if tick_type in ["多开", "空平"]:
                            self.retail_flow = self.retail_flow + (current_price * ss)
                    # elif tick_type == "空开":
                    elif tick_type in ["空开", "多平"]:
                        self.retail_flow = self.retail_flow - (current_price * ss)
                    elif tick_type == "多平":
                        self.retail_close_flow = self.retail_close_flow - (current_price * ss)
                    elif tick_type == "空平":
                        self.retail_close_flow = self.retail_close_flow + (current_price * ss)


                    if not is_history:
                        self.retail_flow_series.replace(self.retail_flow_series.count() - 1, QPointF(self.retail_flow_series.count() - 1, self.retail_flow))
                        self.retail_close_flow_series.replace(self.retail_close_flow_series.count() - 1, QPointF(self.retail_close_flow_series.count() - 1, self.retail_close_flow))
                    

                    ##############################################################################################################
                    # 小单资金流向动态范围
                    if self.axis_y5.max() <= max(abs(self.retail_flow), abs(self.retail_close_flow)):
                        abs_val = max(abs(self.retail_flow), abs(self.retail_close_flow))
                        min_val = abs_val * 0.01
                        range_max = abs_val + min_val  # 保证不为0，避免范围太小

                        # ✅ 用 tick[1] ~ tick[6] 表示实际范围，共 6 个 tick 间距
                        tick_height = (range_max * 2) / 6

                        # ✅ 中轴人为上移：0 位于 tick[3] ~ tick[4] 之间，底部多出 1 tick 留白
                        lower_limit = -range_max - tick_height  # 多一个 tick 高度作为留白
                        upper_limit = range_max

                        self.axis_y5.setRange(lower_limit, upper_limit)

                    ######################################################################################################
                # 更新临时价格系列
                if not is_history:
                    self.temp_price_series.replace([self.price_series.at(self.price_series.count() - 1), QPointF(self.price_rsi_series.count(), current_price)])
                if self.main_window.ctp_trader is not None:
                    try:
                        self.position_cost_line.update(current_price, self.main_window.ctp_trader.position_cost.get(self.code[4:], None), self.retail_flow_series.count() - 1)
                    except Exception as e:
                        print(e)
                # 等待这条数据正确处理完成之后再进行数据统计
                self.last_data_index += 1
                ##############################################################################################################################################################################
                # 这里改RSI
                diff = self.rt_deal['多开'] + self.rt_deal['空平'] - self.rt_deal['空开'] - self.rt_deal['多平']
                if self.daily_data and self.daily_data.init_finished:
                    self.day_possbile_top, self.day_possbile_middle, self.day_possbile_bottom, self.current_overall_volume, rsi_today = self.daily_data.update(current_price, diff)
                    # print(self.day_possbile_top, self.day_possbile_middle, self.day_possbile_bottom, self.current_overall_volume)
                # print(rsi_today)
                
                    if rsi_today > self.rsi_max_today:
                        self.rsi_max_today = rsi_today
                    if rsi_today < self.rsi_min_today:
                        self.rsi_min_today = rsi_today
            
                ##############################################################################################################################################################################
            if is_initial_load:
                self.price_series.replace(history_buffer["price"])
                self.dir_series.replace(history_buffer["dir"])
                self.ave_price_series.replace(history_buffer["ave_price"])
                self.price_rsi_series.replace(history_buffer["rsi"])

                self.retail_flow_series.replace(
                    history_buffer["retail_flow"] +
                    [history_buffer["retail_flow"][-1]]
                )  # 额外增加一个实时变化点
                
                self.retail_close_flow_series.replace(
                    history_buffer["retail_close_flow"] +
                    [history_buffer["retail_close_flow"][-1]]
                )  # 额外增加一个实时变化点

                self.price_top_series.replace(history_buffer["top"])
                self.price_bottom_series.replace(history_buffer["bottom"])
                self.price_ambiguous_top_series.replace(history_buffer["amb_top"])
                self.price_ambiguous_bottom_series.replace(history_buffer["amb_bottom"])

                self.mlm.update_possible_top_bottom(self.price_rsi.possible_top, self.price_rsi.possible_bottom)

                # self.calculate_segment_labels()

            #################################################################################################################
            # 缓存资金流、散户资金流和价格趋势线的端点，绘制时按各自坐标轴重新映射
            start_idx = self.price_rsi.group_index[-4][-1] if len(self.price_rsi.group_index) > 3 and self.price_rsi.group_index[-4] else 0
            self.trend_line_points = []
            for source_series, color in ((self.dir_series, QColor("darkgrey")), (self.retail_flow_series, QColor(0, 0, 255, 128)), (self.price_series, QColor("#800080"))):
                if source_series.count():
                    idx = min(start_idx, source_series.count() - 1)
                    self.trend_line_points.append((source_series.at(idx), source_series.at(source_series.count() - 1), source_series, color))

            # 缓存前高前低线的端点
            if len(self.price_rsi.extreme_prices) > 3 and self.price_series.count():
                self.pre_line_points = [
                    (QPointF(self.price_rsi.extreme_prices_idx[-4], self.price_rsi.extreme_prices[-4]), QPointF(self.price_series.count(), self.price_rsi.extreme_prices[-4]), self.price_series, QColor(139, 69, 19)),
                    (QPointF(self.price_rsi.extreme_prices_idx[-3], self.price_rsi.extreme_prices[-3]), QPointF(self.price_series.count(), self.price_rsi.extreme_prices[-3]), self.price_series, QColor("black")),
                    (QPointF(self.price_rsi.extreme_prices_idx[-2], self.price_rsi.extreme_prices[-2]), QPointF(self.price_series.count(), self.price_rsi.extreme_prices[-2]), self.price_series, QColor("black")),
                ]
            else:
                self.pre_line_points = []
            # self.viewport().update()
            #################################################################################################################

            format_number = lambda num: f"<span style='color: {'red' if num > 0 else 'darkgreen'};'>{num / 1e8:.2f}</span> 亿" if num >= 1e8 else f"<span style='color: {'red' if num > 0 else 'darkgreen'};'>{num / 1e4:.2f}</span> 万"
            # 以前diff在这里
            # diff = self.rt_deal['多开'] + self.rt_deal['空平'] - self.rt_deal['空开'] - self.rt_deal['多平']
            if 300 > abs(diff) >= 0:
                money_tip = f'black;">{diff} 中性'
            elif diff > 700:
                money_tip = f'{self.colors['区间多开']};">{diff}手 强'
            elif diff > 300:
                money_tip = f'{self.colors['区间多开']};">{diff}手 较强'
            elif diff < -700:
                money_tip = f'{self.colors['区间空开']};">{diff}手 强'
            elif diff < -300:
                money_tip = f'{self.colors['区间多平']};">{diff}手 较强'
            else:
                money_tip = f''
            try:
                current_price
            except:
                # current_price = self.price_series.points()[-1].y()
                current_price = self.price_trend.prices[-1]


            try:
                ave_price
            except:
                # ave_price = self.ave_price_series.points()[-1].y()
                ave_price = self.ave_price_series.at(self.ave_price_series.count() - 1).y()

            price_diff = round(current_price - ave_price, 2)

            if 50 > abs(price_diff) >= 0:
                price_tip = f'black;">{price_diff}'
            elif price_diff > 90:
                price_tip = f'{self.colors['区间多开']};">{price_diff}'
            elif price_diff > 40:
                price_tip = f'{self.colors['区间多开']};">{price_diff}'
            elif price_diff < -90:
                price_tip = f'{self.colors['区间空开']};">{price_diff}'
            elif price_diff < -40:
                price_tip = f'{self.colors['区间多平']};">{price_diff}'

            
            if self.daily_data:
                rsi_diff = rsi_today - self.daily_data.day_price_rsi.rsi_list[-1]
                rsi_diff_html = f'<span style="color:darkgreen;">▼{rsi_diff:.2f}</span>' if rsi_diff < 0 else f'<span style="color:red;">▲{rsi_diff:.2f}</span>'
                extra_html = f"""
                                <br>
                                <span style="color:green;">顶</span>：{int(self.day_possbile_top)} 
                                <span style="color:darkgrey;">中</span>：{int(self.day_possbile_middle)} 
                                <span style="color:red;">底</span>：{int(self.day_possbile_bottom)} |
                                <span style="color: #007799;">● 均价</span>：{ave_price} | 
                                <span style="color: black;">均价差</span>：</span><span style="color:{price_tip} ({price_diff / ave_price * 100:.2f}%)</span>     
                                <br>
                                <span style="color: black;">RSI</span>：{rsi_today:.2f} {rsi_diff_html} <span style="color:darkgrey;">高</span>：<span style="color:{'red' if self.rsi_max_today > 50 else 'darkgreen'};">{self.rsi_max_today:.2f}</span> <span style="color:darkgrey;">低</span>：<span style="color:{'red' if self.rsi_min_today > 50 else 'darkgreen'};">{self.rsi_min_today:.2f}</span>
                            """
            else:
                extra_html = ''
            self.text_edit.setHtml(f"""   
                                    <span style="color: {self.colors['区间多开']};">● 主力多开</span>：<span style="color: black;">{self.rt_deal['多开']}</span> 手
                                    |
                                    <span style="color: {self.colors['区间多平']};">● 主力多平</span>：<span style="color: black;">{self.rt_deal['多平']}</span> 手
                                    |
                                    净多单：<span style="color: {'red' if self.rt_deal['多开'] - self.rt_deal['多平'] > 0 else 'darkgreen'};">{self.rt_deal['多开'] - self.rt_deal['多平']}</span> 手
                                    <br>
                                    <span style="color: {self.colors['区间空开']};">● 主力空开</span>：<span style="color: black;">{self.rt_deal['空开']}</span> 手
                                    |
                                    <span style="color: {self.colors['区间空平']};">● 主力空平</span>：<span style="color: black;">{self.rt_deal['空平']}</span> 手  
                                    |
                                    净空单：<span style="color: {'red' if self.rt_deal['空开'] - self.rt_deal['空平'] > 0 else 'darkgreen'};">{self.rt_deal['空开'] - self.rt_deal['空平']}</span> 手 
                                    <br>
                                    <span style="color: darkgrey;">● 主力资金流向</span>：{format_number(self.rt_deal['资金流向'])} | <span style="color: #0000FF;">● 小单资金流向</span>：{format_number(self.retail_flow)} | <span style="color: black;">多空差(总)</span>：</span><span style="color:{money_tip}</span>   
                                    {extra_html}    
                                    <br>
                                    
                                    <span style="color: darkgrey;">区间</span>：<span style="color: {'red' if self.next_pre_price > self.price_range_data['区间平均'] else 'darkgreen'};"><em>{self.next_pre_price:.2f}</em></span> |  
                                    {self.create_range_html(
                                        max(self.pre_close_price, max(self.price_trend.prices)) - min(self.pre_close_price, min(self.price_trend.prices)),
                                        [self.price_range_data['最小区间'], self.price_range_data['最小区间平均'], self.price_range_data['区间平均'], self.price_range_data['最大区间平均'], self.price_range_data['最大区间']]
                                    )}
                                    |
                                    <span style="color: darkgrey;">推荐价差</span>：<span style="color: black;">{self.price_range_data['推荐价差']}</span>                          
                                """)
            # <span style="color: darkgrey;">顶底差</span>：{max(self.pre_close_price, max(self.price_trend.prices)) - min(self.pre_close_price, min(self.price_trend.prices))}
            # <span style="color: #FF9999;">{self.price_range_data['最小区间']}</span>~<span style="color: #FF6666;">{self.price_range_data['最小区间平均']}</span>~<span style="color: #FF0000;">{self.price_range_data['区间平均']}</span>~<span style="color: #CC0000;">{self.price_range_data['最大区间平均']}</span>~<span style="color: #990000;">{self.price_range_data['最大区间']}</span>
            # self.calRangeDiff()
            if not self.mouseIn:
                self.update_x_line(len(self.time_list) - 1, show_x_line = False)


            if is_history and self.first_realtime_data and (not found_first_realtime_data):
                self.fetch_history()
                return


        except Exception as e:
            print(f'{e}')

        if self.back_test is not None:
            self.back_test.summary()
            # print([(len(sub_list) if i % 2 == 0 else -len(sub_list)) for i, sub_list in enumerate(self.price_rsi.group_index)])
            print(self.price_rsi.current_group, self.price_rsi.completed_group)

        
        # print([len(x) for x in self.price_rsi.group_index])

        # for i, state in enumerate(self.mssm.structure_state):
        # print(self.mssm.structure_state)

        self.draw_done = True
        self.history_drawn.set()
        # self.chart.scene().update()

    def create_range_html(self, current, values):
        """创建区间显示的HTML"""
        # current = self.current_value
        # values = self.range_values
        
        current_style = "background: grey; color: white; padding: 2px 8px; border-radius: 4px; border: 1px solid #616161; font-weight: bold; font-size: 14px;"
        
        if current < values[0]:
            return f"""
            <span style="line-height: 2; padding: 20px; border-radius: 10px; box-shadow: 0 2px 10px rgba(0,0,0,0.1);">
                <span style="{current_style}">{current}</span>
                <span style="color: black; margin: 0 10px; font-size: 14px; font-weight: bold">🡐</span>
                <span style="color: #ff9999;">{values[0]}</span>
                <span style="color: black; margin: 0 15px; font-size: 14px; font-weight: bold">•</span>
                <span style="color: #ff6666;">{values[1]}</span>
                <span style="color: black; margin: 0 15px; font-size: 14px; font-weight: bold">•</span>
                <span style="color: #ff0000; font-weight: bold; font-size: 13px;"><em>[{values[2]}]</em></span>
                <span style="color: black; margin: 0 15px; font-size: 14px; font-weight: bold">•</span>
                <span style="color: #cc0000;">{values[3]}</span>
                <span style="color: black; margin: 0 15px; font-size: 14px; font-weight: bold">•</span>
                <span style="color: #990000;">{values[4]}</span>
            </span>
            """
        elif current < values[1]:
            return f"""
            <span style="line-height: 2; padding: 20px; border-radius: 10px; box-shadow: 0 2px 10px rgba(0,0,0,0.1);">
                <span style="color: #ff9999;">{values[0]}</span>
                <span style="color: black; margin: 0 10px; font-size: 14px; font-weight: bold">🡒</span>
                <span style="{current_style}">{current}</span>
                <span style="color: black; margin: 0 10px; font-size: 14px; font-weight: bold">🡐</span>
                <span style="color: #ff6666;">{values[1]}</span>
                <span style="color: black; margin: 0 15px; font-size: 14px; font-weight: bold">•</span>
                <span style="color: #ff0000; font-weight: bold; font-size: 13px;"><em>[{values[2]}]</em></span>
                <span style="color: black; margin: 0 15px; font-size: 14px; font-weight: bold">•</span>
                <span style="color: #cc0000;">{values[3]}</span>
                <span style="color: black; margin: 0 15px; font-size: 14px; font-weight: bold">•</span>
                <span style="color: #990000;">{values[4]}</span>
            </span>
            """
        elif current < values[2]:
            return f"""
            <span style="line-height: 2; padding: 20px; border-radius: 10px; box-shadow: 0 2px 10px rgba(0,0,0,0.1);">
                <span style="color: #ff9999;">{values[0]}</span>
                <span style="color: black; margin: 0 15px; font-size: 14px; font-weight: bold">•</span>
                <span style="color: #ff6666;">{values[1]}</span>
                <span style="color: black; margin: 0 10px; font-size: 14px; font-weight: bold">🡒</span>
                <span style="{current_style}">{current}</span>
                <span style="color: black; margin: 0 10px; font-size: 14px; font-weight: bold">🡐</span>
                <span style="color: #ff0000; font-weight: bold; font-size: 13px;"><em>[{values[2]}]</em></span>
                <span style="color: black; margin: 0 15px; font-size: 14px; font-weight: bold">•</span>
                <span style="color: #cc0000;">{values[3]}</span>
                <span style="color: black; margin: 0 15px; font-size: 14px; font-weight: bold">•</span>
                <span style="color: #990000;">{values[4]}</span>
            </span>
            """
        elif current < values[3]:
            return f"""
            <span style="line-height: 2; padding: 20px; border-radius: 10px; box-shadow: 0 2px 10px rgba(0,0,0,0.1);">
                <span style="color: #ff9999;">{values[0]}</span>
                <span style="color: black; margin: 0 15px; font-size: 14px; font-weight: bold">•</span>
                <span style="color: #ff6666;">{values[1]}</span>
                <span style="color: black; margin: 0 15px; font-size: 14px; font-weight: bold">•</span>
                <span style="color: #ff0000; font-weight: bold; font-size: 13px;"><em>[{values[2]}]</em></span>
                <span style="color: black; margin: 0 10px; font-size: 14px; font-weight: bold">🡒</span>
                <span style="{current_style}">{current}</span>
                <span style="color: black; margin: 0 10px; font-size: 14px; font-weight: bold">🡐</span>
                <span style="color: #cc0000;">{values[3]}</span>
                <span style="color: black; margin: 0 15px; font-size: 14px; font-weight: bold">•</span>
                <span style="color: #990000;">{values[4]}</span>
            </span>
            """
        elif current < values[4]:
            return f"""
            <span style="line-height: 2; padding: 20px; border-radius: 10px; box-shadow: 0 2px 10px rgba(0,0,0,0.1);">
                <span style="color: #ff9999;">{values[0]}</span>
                <span style="color: black; margin: 0 15px; font-size: 14px; font-weight: bold">•</span>
                <span style="color: #ff6666;">{values[1]}</span>
                <span style="color: #bdc3c7; margin: 0 15px;">•</span>
                <span style="color: #ff0000; font-weight: bold; font-size: 13px;"><em>[{values[2]}]</em></span>
                <span style="color: black; margin: 0 15px; font-size: 14px; font-weight: bold">•</span>
                <span style="color: #cc0000;">{values[3]}</span>
                <span style="color: black; margin: 0 10px; font-size: 14px; font-weight: bold">🡒</span>
                <span style="{current_style}">{current}</span>
                <span style="color: black; margin: 0 10px; font-size: 14px; font-weight: bold">🡐</span>
                <span style="color: #990000;">{values[4]}</span>
            </span>
            """
        else:
            return f"""
            <span style="line-height: 2; padding: 20px; border-radius: 10px; box-shadow: 0 2px 10px rgba(0,0,0,0.1);">
                <span style="color: #ff9999;">{values[0]}</span>
                <span style="color: black; margin: 0 15px; font-size: 14px; font-weight: bold">•</span>
                <span style="color: #ff6666;">{values[1]}</span>
                <span style="color: black; margin: 0 15px; font-size: 14px; font-weight: bold">•</span>
                <span style="color: #ff0000; font-weight: bold; font-size: 13px;"><em>[{values[2]}]</em></span>
                <span style="color: black; margin: 0 15px; font-size: 14px; font-weight: bold">•</span>
                <span style="color: #cc0000;">{values[3]}</span>
                <span style="color: black; margin: 0 15px; font-size: 14px; font-weight: bold">•</span>
                <span style="color: #990000;">{values[4]}</span>
                <span style="color: black; margin: 0 10px; font-size: 14px; font-weight: bold">🡒</span>
                <span style="{current_style}">{current}</span>
            </span>
            """



    def rebuild_visible_items(self):
        axis_x = self.axis_x
        left = axis_x.min()
        right = axis_x.max()

        self.visible_labels.clear()
        self.visible_eff.clear()
        '''
        

        # ===== labels =====
        for label in self.segment_labels:

            x = label['x']

            if left - 10 <= x <= right + 10:
                self.visible_labels.append(label)
        '''
        # ===== efficiency =====
        for idx, seg in enumerate(self.mssm.structure_state + [self.mssm.current_state]):
            if seg:
                x = seg['start_idx'] + (seg['end_idx'] - seg['start_idx']) // 2
                if left  <= x <= right :
                    self.visible_eff.append(seg)

            if self.segment_labels:
                label_info = self.segment_labels[idx]
                text_x = label_info['x']
                if left <= text_x <= right:
                    self.visible_labels.append(label_info)


    

    def create_segment_labels(self):
    #   只更新最后的值版本
        view = self.chart.scene().views()[0]
        view.setUpdatesEnabled(False)  # 禁用视图重绘
        """创建段落标签"""
        if self.segment_labels:
            label_info = self.segment_labels[-1]

            if len(self.segment_texts) < len(self.segment_labels):
                text_item = self.chart.scene().addSimpleText("")
                text_item.setZValue(100)  # 确保在其他元素上方
                self.segment_texts.append(text_item)

            text_item = self.segment_texts[-1]
            text_item.setText(label_info['text'])
            text_item.setBrush(QColor('red' if label_info['type'] == 'top' else 'green'))
        #############################################################################################


        if len(self.segment_efficiency_texts) < len(self.mssm.structure_state) + 1:
            if self.mssm.structure_state:
                last_segment_info = self.mssm.structure_state[-1]
                self.segment_efficiency_texts[-1].setText(f"{last_segment_info['efficiency']:.2f}")
                self.segment_efficiency_texts[-1].setBrush(QColor('darkgreen' if last_segment_info['efficiency_health'] else 'red'))
            text_item = self.chart.scene().addSimpleText("")
            text_item.setZValue(100)  # 确保在其他元素上方
            self.segment_efficiency_texts.append(text_item)

        current_segment_info = self.mssm.current_state
        if current_segment_info:
            self.segment_efficiency_texts[-1].setText(f"{current_segment_info['efficiency']:.2f}")
            self.segment_efficiency_texts[-1].setBrush(QColor('darkgreen' if current_segment_info['efficiency_health'] else 'red'))



        range_left = self.axis_x.min()
        range_right = self.axis_x.max()

        plot = self.chart.plotArea()

        y4_min = self.axis_y4.min()
        y4_max = self.axis_y4.max()


        for i, segment_info in enumerate(self.mssm.structure_state + [self.mssm.current_state]):
            if self.segment_labels:
                text_item = self.segment_texts[i]
                label_info = self.segment_labels[i]
                # 计算位置

                text_x = label_info['x']
                if range_left <= text_x <= range_right:
                    text_item.show()

                    rect = text_item.boundingRect()

                    x_ratio = (text_x - range_left) / (range_right - range_left)
                    scene_x = plot.left() + x_ratio * plot.width()

                    y_ratio = (label_info['y'] - y4_min) / (y4_max - y4_min)
                    scene_y = plot.top() + (1 - y_ratio) * plot.height()
 
                    text_item.setPos(scene_x - rect.width() / 2, 
                                    scene_y - rect.height() / 2)

                else:
                    text_item.hide()

        
            ################################################################################
            health = segment_info.get('efficiency', None)
            if health is None:
                continue    

            segment_text_x = segment_info['start_idx'] + ((segment_info['end_idx'] - segment_info['start_idx']) // 2)
            segment_text_item = self.segment_efficiency_texts[i]

            y3_min = self.axis_y3.min()
            y3_max = self.axis_y3.max()

            if range_left <= segment_text_x <= range_right:
                segment_text_item.show()
                # print(health)
                
                # segment_text_item.setText(f"{health:.2f}")
                
                # segment_text_item.setBrush(QColor('darkgreen' if segment_info['efficiency_health'] else 'red'))

                bottom = y3_min + ((y3_max - y3_min) / (self.axis_y3.tickCount() - 1))

                rect = segment_text_item.boundingRect()

                # 计算位置
                # chart_pos = QPointF(segment_text_x, bottom)
                # scene_pos = self.chart.mapToPosition(chart_pos, self.price_series)
                
                # segment_text_item.setPos(scene_pos.x() - rect.width() / 2, 
                #                 scene_pos.y() - (rect.height() * ((i % 2) + 1)))    

                x_ratio = (segment_text_x - range_left) / (range_right - range_left)
                scene_x = plot.left() + x_ratio * plot.width()

                y_ratio = (bottom - y3_min) / (y3_max - y3_min)
                scene_y = plot.top() + (1 - y_ratio) * plot.height()


                segment_text_item.setPos(scene_x - rect.width() / 2, 
                                scene_y - (rect.height() * ((i % 2) + 1)))  

            else:
                segment_text_item.hide()

        view.setUpdatesEnabled(True)


    def calculate_segment_labels(self):
        """计算段落标签信息，使用price_rsi中的group_index数据"""

        # 获取RSI数据和分组数据
        p_rsi_list = self.price_rsi.rsi_list
        group_index = self.price_rsi.group_index

        if not group_index:
            return

        indices = group_index[-1]
        if not indices:
            return

        if len(group_index) > len(self.segment_labels):
            self.segment_labels.append({})
            group_length = len(group_index)
            
            if group_length > 2:
                indices = group_index[-2]
                count = len(indices)

                # 获取组中第一个点的RSI值，判断是顶部还是底部
                first_idx = indices[0]
                is_top = p_rsi_list[first_idx] > self.price_rsi.top_threshold
                
                # 计算标签位置（组的中间位置）
                segment_mid = indices[len(indices) // 2]
                
                # 添加标签信息
                self.segment_labels[-2] = {
                    'x': segment_mid,
                    'y': 70 if is_top else 30,  # 顶部在上方，底部在下方
                    'text': f"{count}",
                    'type': 'top' if is_top else 'bottom'
                }

        # indices = group_index[-1]
        count = len(indices)

        # if not indices:
        #     return
        # 获取组中第一个点的RSI值，判断是顶部还是底部
        first_idx = indices[0]

        is_top = p_rsi_list[first_idx] > self.price_rsi.top_threshold
        
        # 计算标签位置（组的中间位置）
        segment_mid = indices[count // 2]
        
        # 添加标签信息
        self.segment_labels[-1] = {
            'x': segment_mid,
            'y': 70 if is_top else 30,  # 顶部在上方，底部在下方
            'text': f"{count}",
            'type': 'top' if is_top else 'bottom'
        }

        # self.rebuild_visible_items()
        # 创建文本标签
        # self.create_segment_labels()


    def move_floatWindow(self):
        if (self.indicator_dialog is None) or (self.indicator_dialog.p_rsi_series.count() == 0):
            return
        view_pos = self.indicator_dialog.chart_rsi.mapToPosition(self.indicator_dialog.p_rsi_series.points()[-1], self.indicator_dialog.p_rsi_series)
        global_pos = self.indicator_dialog.chart_view_rsi.mapToGlobal(view_pos.toPoint())
        self.float_window.manual_move(global_pos.x(), global_pos.y())

    def update_x_line(self, new_x, is_dragging = False, show_x_line = True):

        self.series_x = int(new_x)
        # new_x = self.get_new_x_coordinate(new_x)
        chart_rect = self.chart.plotArea()

        self.x_line.replace([QPointF(new_x, 0), QPointF(new_x, 10000)])

        self.x_line.setVisible(show_x_line)


        if is_dragging:
            self.time_label.setVisible(False)
            # self.time_label_visible = False
            # self.chart.scene().update()
            return

        # self.update_time_label()
        # return
        
        try:
            # price = self.price_series.points()[self.series_x].y()
            price = self.price_trend.prices[self.series_x]
            tick_type = self.tick_type[self.series_x]
            change_text = ''
            change_text = f'{self.time_list[self.series_x]}\n{change_text} {price} {tick_type[0]}：{tick_type[1]} 手'
            label_bg_color = QColor("red") if tick_type[0] in ['多开', '空平'] else QColor("darkgreen")
            self.time_label.setInfo(change_text, label_bg_color)
            time_label_left = self.get_new_x_coordinate(new_x) - (self.time_label.width() / 2)
            if time_label_left < chart_rect.left():
                time_label_left = chart_rect.left()
            # if left + width > plot.right():
            #     left = plot.right() - width
            self.time_label.move(time_label_left, chart_rect.bottom() + 1)
            if not self.time_label.isVisible():
                self.time_label.setVisible(True)

       
            global_left = self.time_label.parentWidget().mapToGlobal(
                QPoint(int(time_label_left), 0)
            ).x()

            global_right = global_left + self.time_label.width()
            dots_rect = self.main_window.dots_global_rect()

            overlap = (
                global_right > dots_rect.left() and
                global_left < dots_rect.right()
            )

            visible = not overlap

            for dot in self.main_window.dots:
                effect = dot.graphicsEffect()
                if effect is None:
                    effect = QGraphicsOpacityEffect(dot)
                    dot.setGraphicsEffect(effect)

                effect.setOpacity(0 if overlap else 1)



            # if self.main_window.bottom_widget.isVisible() != visible:

            #     self.main_window.bottom_widget.setVisible(visible)
        except Exception as e:
            print(e)

        # self.viewport().update()
        self.chart.scene().update()

    def mouseMoveEvent(self, event):
        super().mouseMoveEvent(event)

        new_x = event.position().x()
        new_map_x = self.mapToSeriesX(new_x)
        

        if self.mouse_x is not None:
            old_map_x = int(self.mapToSeriesX(self.mouse_x))

            # print(new_map_x, old_map_x)
            if new_map_x < self.axis_x.min() + 1:
                new_map_x = self.axis_x.min()

            if int(new_map_x) == old_map_x:
                return

        self.mouse_x = new_x

        is_dragging = event.buttons() & Qt.LeftButton

        if is_dragging:

            self.mouse_dragmoved = True
            if self.cursor().shape() != Qt.ClosedHandCursor:
                self.setCursor(Qt.ClosedHandCursor)


            delta = event.position().x() - self.lastPos.x()

            self.lastPos = event.position()

            axis = self.axis_x
            left = axis.min()
            right = axis.max()

            width = right - left

            # 一个像素对应多少数据
            scale = width / self.viewport().width()

            move = delta * scale

            new_left = left - move

            data_count = self.price_series.count()
            # 限定 new_left
            new_left = min(data_count - 300, new_left)
            new_left = max(0, new_left)
            
            # new_left = max(0, min(data_count + 50 - width, new_left))

            self.axis_x.setRange(new_left, new_left + width)

            # axis.setRange(left - move, right - move)

            if right > data_count:
                self.update_positions()
            

            # return


        chart_rect = self.chart.plotArea()
        if not chart_rect.contains(event.position()):
            self.mouseIn = False
            return
        
        self.mouseIn = True
        # 获取竖线在系列中的 x 坐标
        # series_x = round(self.mapToSeriesX(event.position().x()))
        series_x = new_map_x
        # print(f"Series X Coordinate: {series_x}")

        # 是否在有效坐标轴内
        if (series_x > len(self.tick_type) - 1) or (series_x < 0):
            return
        # 把当前鼠标所在的正确的x轴坐标保存
        # self.series_x = math.ceil(series_x)
        # self.series_x = 0 if round(series_x) < 0 else round(series_x) if round(series_x) < len(self.tick_type) else len(self.tick_type) - 1
        self.series_x = series_x
        # print(series_x)

        if self.indicator_dialog is not None:
            self.indicator_dialog.syncCrosshair(self.series_x)
        else:
            self.update_x_line(self.series_x, is_dragging)

        # print(f"时间: {self.time_list[series_x]}")

    
    def get_pre_close_price(self, code: str, target_date_str= None):
        def is_valid_date(date_str):
            try:
                datetime.strptime(date_str, '%Y-%m-%d')
                return True
            except ValueError:
                return False

        # print(eastmoney.get_previous_k(code, (datetime.now() + relativedelta(days= 1)).strftime("%Y%m%d")))
        if code in main_contracts_klines:
            klines = main_contracts_klines[code]

            if target_date_str: 
                date_str = target_date_str.replace('-', '')
                if date_str in klines:
                    dates_list = list(klines.keys())
                    target_date_index = dates_list.index(date_str)
                    if target_date_index != 0:
                        kline = klines[dates_list[target_date_index - 1]]
                        return kline['close'], kline['top'], kline['bottom']
            else:
                date_str = trade_status.last_trade_day.replace('-', '')
                if date_str in klines:
                    # print(date_str, klines[date_str]['close'])
                    kline = klines[date_str]
                    return kline['close'], kline['top'], kline['bottom']
                
                try:
                    date = (datetime.now() + relativedelta(days= 1)).strftime("%Y%m%d")
                    data = eastmoney.get_previous_k(code, date) 
                    if not data:
                        raise
                except Exception as e:
                    print(e)
                    return
                else:
                    return data.get('close', None), data.get('top', None), data.get('bottom', None)

        elif target_date_str:
            files = [
                f for f in os.listdir(f'FuturesData/{code}')
                if f.endswith('.json') and is_valid_date(f[:-5])
            ]

            # 将文件名转换为日期对象并排序
            dates = sorted([datetime.strptime(f[:-5], '%Y-%m-%d') for f in files])

            # 将目标日期转换为 datetime
            target_date = datetime.strptime(target_date_str, '%Y-%m-%d')

            # 查找目标日期的前一个日期
            previous_date = None
            for date in dates:
                if date < target_date:
                    previous_date = date
                else:
                    break

            if previous_date:
                prev_file_name = previous_date.strftime('%Y-%m-%d') + '.json'
                prev_file_path = os.path.join(f'FuturesData/{code}', prev_file_name)
                with open(prev_file_path, 'r', encoding='utf-8') as f:
                    data = json.load(f)

                return float(data[-1][1]), None, None
            else:
                prev_file_name = target_date_str + '.json'
                prev_file_path = os.path.join(f'FuturesData/{code}', prev_file_name)
                with open(prev_file_path, 'r', encoding='utf-8') as f:
                    data = json.load(f)

                return float(data[0][1]), None, None
        else:
            try:
                date = (datetime.now() + relativedelta(days= 1)).strftime("%Y%m%d")
                data = eastmoney.get_previous_k(code, date) 
                if not data:
                    raise
            except Exception as e:
                print(e)
                return
            else:
                return data.get('close', None), data.get('top', None), data.get('bottom', None)


    def mapToSeriesX(self, view_x):
        x = self.mapToSeriesX_fast(view_x)
        return x
        # 将视图坐标转换为场景坐标
        scene_pos = self.mapToScene(view_x, 0)
        # 将场景坐标映射到自定义的 x 坐标范围内
        chart_value = self.chart.mapToValue(scene_pos, self.price_series)

        return chart_value.x()

    def mapToSeriesX_fast(self, view_x):
        plot = self.chart.plotArea()

        ax = self.axis_x
        x_min = ax.min()
        x_max = ax.max()

        # clamp
        if view_x < plot.left():
            view_x = plot.left()
        elif view_x > plot.right():
            view_x = plot.right()

        ratio = (view_x - plot.left()) / plot.width()

        return x_min + ratio * (x_max - x_min)

    def mousePressEvent(self, event):
        super().mousePressEvent(event)
        self.lastPos = event.position()

    
    # def mousePressEvent(self, event):  ##事件开始
    def mouseReleaseEvent(self, event):
        super().mouseReleaseEvent(event)
        self.setCursor(Qt.ArrowCursor)


        if self.mouse_dragmoved:
            self.mouse_dragmoved = False
            self.update_x_line(self.x_line.at(0).x())
            if self.drag_move_price_action.isChecked():
                # self.base_price = self.price_trend.prices[int(self.axis_x.min())] if self.price_trend.prices else self.base_price
                self.set_price_range(True)
            return
        
        pos = event.position()  # QPointF
        pos_int = pos.toPoint()  # 如果需要整数坐标

        plot_rect = self.chart.plotArea()  # QRectF
        if not plot_rect.contains(pos):
            # 点击在绘图区域之外（上方 margin 或下方空白），忽略事件
            return

        if event.button() == Qt.LeftButton:
            if self.x_line.isVisible():
                # 绘制线
                if self.range_start_line.isVisible():
                    if self.series_x == self.range_start:
                        # 如果区间起点和终点的x坐标相同就不画第二条线
                        return
                    
                    self.range_end = self.series_x
                    self.range_end_line.replace(self.x_line.points())
                    self.range_end_line.setVisible(True)
                    # self.calRangeData(event)
                    # print(self.series1.pointsVector()[self.range_end].y())
                else:
                    self.range_start = self.series_x
                    self.range_start_line.replace(self.x_line.points())
                    self.range_start_line.setVisible(True)



                self.calRangeData(event)
                # self.calRangeDiff()
        elif event.button() == Qt.RightButton:
            self.range_start_line.setVisible(False)
            self.range_end_line.setVisible(False)
            self.range_text.setVisible(False)
            self.range_border_data = {}

        self.update_price_diff_text()

        

    def calRangeData(self, event):
        
        data_dict = {'区间多开': 0, '区间多平' : 0, '区间空开': 0, '区间空平': 0}

        if not self.range_end_line.isVisible():

            for data in self.tick_type[: self.range_start + 1]:
                if data[0] == '多开':
                    data_dict['区间多开'] += data[1]
                elif data[0] == '空开':
                    data_dict['区间空开'] += data[1]
                elif data[0] == '多平':
                    data_dict['区间多平'] += data[1]
                elif data[0] == '空平':
                    data_dict['区间空平'] += data[1]
                elif data[0] == '多换':
                    data_dict['区间多开'] += data[1]
                    data_dict['区间多平'] += data[1]
                elif data[0] == '空换':
                    data_dict['区间空开'] += data[1]
                    data_dict['区间空平'] += data[1]

            html_text = f'{self.time_list[0]} 到 {self.time_list[self.range_start]}<br>'
        else:
            start = min(self.range_start, self.range_end)
            end = max(self.range_start, self.range_end)
            html_text = f'{self.time_list[start]} 到 {self.time_list[end]}<br>'
            for data in self.tick_type[start: end + 1]:
                if data[0] == '多开':
                    data_dict['区间多开'] += data[1]
                elif data[0] == '空开':
                    data_dict['区间空开'] += data[1]
                elif data[0] == '多平':
                    data_dict['区间多平'] += data[1]
                elif data[0] == '空平':
                    data_dict['区间空平'] += data[1]
                elif data[0] == '多换':
                    data_dict['区间多开'] += data[1]
                    data_dict['区间多平'] += data[1]
                elif data[0] == '空换':
                    data_dict['区间空开'] += data[1]
                    data_dict['区间空平'] += data[1]

            # html_text = f'{self.time_list[self.range_end] if self.range_end < self.range_start else self.time_list[self.range_start]} 到 {self.time_list[self.range_end] if self.range_end > self.range_start else self.time_list[self.range_start]}<br>'

        # 按值从大到小排序字典
        sorted_dict = dict(sorted(data_dict.items(), key=lambda item: item[1], reverse=True))

        # html_text = f'{self.time_list[self.range_end] if self.range_end < self.range_start else self.time_list[self.range_start]} 到 {self.time_list[self.range_end] if self.range_end > self.range_start else self.time_list[self.range_start]}<br>'

        for index, (key, data) in enumerate(sorted_dict.items()):
            self.range_border_data[key] = index
            html_text = html_text + f'<span style="color: {self.colors[key]};">● {key}</span>：<span style="color: black;">{data}</span> 手<br>'
        
        diff = data_dict['区间多开'] + data_dict['区间空平'] - data_dict['区间多平'] - data_dict['区间空开'] 
        html_text = html_text + f'<span style="color: black;">&nbsp;&nbsp;&nbsp;多空差</span>：<span style="color: {'red' if diff > 0 else 'green'};">{diff}</span>'

        if 'start' in locals():
            html_text = html_text + f'<br><span style="color: black;">{self.price_trend.prices[start]}</span>~<span style="color: black;">{self.price_trend.prices[end]}</span>&nbsp;&nbsp;<span style="color: {'red' if self.price_trend.prices[self.range_end] > self.price_trend.prices[self.range_start] else 'green'};">{abs(self.price_trend.prices[start] - self.price_trend.prices[end])}</span>'

        self.range_text.setHtml(html_text)
        new_height = self.range_text.document().size().height()
        new_width = self.range_text.document().size().width()
        new_x = event.position().x() + 5
        new_y = event.position().y() + 5

        if new_x + new_width > self.width():
            new_x = new_x - new_width
        
        # if (new_y + new_width > self.height()) or (self.parent().parent().parent().parent().parent().range_differ_checkBox.isChecked()):
        if (new_y + new_width > self.height()) or (self.range_action.isChecked()):
            new_y = new_y - new_height

        # self.range_text.move(event.position().x() + 5, event.position().y() + 5)
        self.range_text.setGeometry(new_x, new_y, new_width, new_height)
        self.range_text.setVisible(True)

        # 保存区间统计的位置
        chart_value = self.chart.mapToValue(self.mapToScene(new_x, new_y), self.x_line)
        self.range_text_pos = {'x': chart_value.x(), 'y': chart_value.y()}


        # print(sorted_dict)
        
    def calRangeDiff(self):
        if self.series1.count() > self.line_dots:
            self.line_dots = self.series1.count()
            dk = self.series1.points()[-1].y()
            dk_old =  self.series1.points()[-2].y()
            dp = self.series2.points()[-1].y()
            dp_old = self.series2.points()[-2].y()
            kk = self.spline_series1.points()[-1].y()
            kk_old = self.spline_series1.points()[-2].y()
            kp = self.spline_series2.points()[-1].y()
            kp_old = self.spline_series2.points()[-2].y()

            if (dk_old < kk_old) and (dk > kk):
                # print(f'{self.time_list[-1]} 多开反超空开')
                notification.notify(
                    title = "请注意",
                    message = f"{self.code} 多开反超空开",
                    timeout = 30
                )
            if (kp_old < kk_old) and (kp > kk):
                # print(f'{self.time_list[-1]} 空平反超空开')
                notification.notify(
                    title = "请注意",
                    message = f"{self.code} 空平反超空开",
                    timeout = 30
                )

            if (dk_old < dp_old) and (dk > dp):
                # print(f'{self.time_list[-1]} 多开反超多平')
                notification.notify(
                    title = "请注意",
                    message = f"{self.code} 多开反超多平",
                    timeout = 30
                )
            if (kp_old < dp_old) and (kp > dp):
                # print(f'{self.time_list[-1]} 空平反超多平')
                notification.notify(
                    title = "请注意",
                    message = f"{self.code} 空平反超多平",
                    timeout = 30
                )

            if (kk_old < dk_old) and (kk > dk):
                # print(f'{self.time_list[-1]} 空开反超多开')
                notification.notify(
                    title = "请注意",
                    message = f"{self.code} 空开反超多开",
                    timeout = 30
                )
            if (dp_old < dk_old) and (dp > dk):
                # print(f'{self.time_list[-1]} 多平反超多开')
                notification.notify(
                    title = "请注意",
                    message = f"{self.code} 多平反超多开",
                    timeout = 30
                )

            if (kk_old < kp_old) and (kk > kp):
                # print(f'{self.time_list[-1]} 空开反超空平')
                notification.notify(
                    title = "请注意",
                    message = f"{self.code} 空开反超空平",
                    timeout = 30
                )
            if (dp_old < kp_old) and (dp > kp):
                # print(f'{self.time_list[-1]} 多平反超空平')
                notification.notify(
                    title = "请注意",
                    message = f"{self.code} 多平反超空平",
                    timeout = 30
                )
            


        if not self.range_action.isChecked():
            return

        return
        

        """以下为旧版，先不删。"""
        
        # print('here')
        data_dict = {}

        # 逻辑：
        # 如果没有设定区间的起点和终点，则计算从0开始到最新位置的区间数据，其实就是整个数据
        # 如果设定了一个点，那么计算从0到这个点，还有0到最新点这2个区间，然后用第二个区间的数据减去第一个区间的数据
        # 如果设定了2个点，则计算这2个区间，还有最新点到起点的区间，然后第二个区间减去第一个区间

        if not self.range_start_line.isVisible() and not self.range_end_line.isVisible():
            data_dict['区间多开'] = int(self.series1.points()[-1].y())
            data_dict['区间多平'] = int(self.series2.points()[-1].y())

            data_dict['区间空开'] = int(self.spline_series1.points()[-1].y())
            data_dict['区间空平'] = int(self.spline_series2.points()[-1].y())
            # data_dict = sorted_lines

            # html_text = f'{self.time_list[0]} 到 {self.time_list[-1]}<br>'
            html_text = f'{self.op_dir}{self.time_list[0]} 到 {self.time_list[-1]}<br>'
        else:
            if not self.range_end_line.isVisible():
                range_start = self.range_start
            else:
                assign_start_end = lambda x, y: (x, y) if x < y else (y, x)
                range_end, range_start = assign_start_end(self.range_start, self.range_end)

            data_dict['区间多开'] = int(self.series1.points()[-1].y() - self.series1.points()[range_start].y())
            data_dict['区间多平'] = int(self.series2.points()[-1].y() - self.series2.points()[range_start].y())

            data_dict['区间空开'] = int(self.spline_series1.points()[-1].y() - self.spline_series1.points()[range_start].y())
            data_dict['区间空平'] = int(self.spline_series2.points()[-1].y() - self.spline_series2.points()[range_start].y())
        
            # html_text = f'{self.time_list[range_start]} 到 {self.time_list[-1]}<br>'
            html_text = f'{self.op_dir}{self.time_list[range_start]} 到 {self.time_list[-1]}<br>'

        diff1 = data_dict['区间多开'] + data_dict['区间空平'] - data_dict['区间多平'] - data_dict['区间空开'] 
        diff1_2 = data_dict['区间多开'] - data_dict['区间多平'] - data_dict['区间空开']
        diff2 = data_dict['区间空开'] + data_dict['区间多平'] - data_dict['区间空平'] - data_dict['区间多开'] 
        diff2_2 = data_dict['区间空开'] - data_dict['区间空平'] - data_dict['区间多开'] 
        html_text = html_text + f'<span style="color: {self.colors['区间多开']};">&nbsp;&nbsp;&nbsp;多空差</span>：<span style="color: {'red' if diff1 > 0 else 'green'};">{diff1}</span> <span style="color: {'red' if diff1_2 > 0 else 'green'};">{diff1_2}</span><br>'
        html_text = html_text + f'<span style="color: {self.colors['区间空开']};">&nbsp;&nbsp;&nbsp;空多差</span>：<span style="color: {'red' if diff2 > 0 else 'green'};">{diff2}</span> <span style="color: {'red' if diff2_2 > 0 else 'green'};">{diff2_2}</span><br>'

        # 按值从大到小排序字典
        sorted_dict = dict(sorted(data_dict.items(), key=lambda item: item[1], reverse=True))

        for index, (key, data) in enumerate(sorted_dict.items()):
            arrow_text = ''
            if self.range_border_data:
                arrow_text = '<span style="color: red;">↑</span>' if index < self.range_border_data[key] else ('<span style="color: green;">↓</span>' if index > self.range_border_data[key] else '')
            html_text = html_text + f'<span style="color: {self.colors[key]};">● {key}</span>：<span style="color: black;">{data}</span> 手 {arrow_text} {'' if self.equals[key] == 0 else f'<span style="color: black;">{self.equals[key]}</span> 连平'}<br>'

        # diff = (data_dict['区间多开'] + data_dict['区间空平']) - (data_dict['区间空开'] + data_dict['区间多平'])
        # diff1 = data_dict['区间多开'] - data_dict['区间多平'] - data_dict['区间空开'] 
        # diff2 = data_dict['区间空开'] - data_dict['区间空平'] - data_dict['区间多开']
        # html_text = html_text + f'<span style="color: {self.colors['区间多开']};">多空差</span>：<span style="color: {'red' if diff1 > 0 else 'green'};">{diff1}</span><br>'
        # html_text = html_text + f'<span style="color: {self.colors['区间空开']};">空多差</span>：<span style="color: {'red' if diff2 > 0 else 'green'};">{diff2}</span><br>'
        # html_text = html_text + '<span style="color: red;">⚠️少动多看<br>⚠️反向仓位⚠️多空排列</span><br>'
        # print(main_window.float_window.label_done)
        # while not main_window.float_window.label_done:
        while not self.float_window.label_done:
            time.sleep(0.1)

        # main_window.float_window.set_label_signal.emit(html_text[: -4])
        self.float_window.set_label_signal.emit(html_text[: -4])


    def leaveEvent(self, event):
        super().leaveEvent(event)
        if self.indicator_dialog is not None:
            self.indicator_dialog.hideCrosshair()
        self.mouseIn = False
        self.x_line.setVisible(False)
        self.time_label.setVisible(False)
        # self.time_label_visible = False
        for dot in self.main_window.dots:
            dot.setVisible(True)
            
        # self.viewport().update()
        self.chart.scene().update()

    
    def self_resize(self):
        current_screen = app.primaryScreen()
            
        current_screen_width = current_screen.size().width()
        # 排除任务栏后的可用高度
        # current_screen_height = current_screen.availableGeometry().height()

        new_width = current_screen_width // 3
        new_height = int(new_width * 0.6)

        # self.resize(new_width, new_height)
        self.setFixedWidth(new_width)
        self.setFixedHeight(new_height)

    def resizeEvent(self, event):
        super().resizeEvent(event)

        # 获取当前chart的大小
        chart_size = self.chart.plotArea().size()

        # 动态调整marker的大小，比例是根据宽度和图标尺寸来设定的
        new_marker_size = min(max(chart_size.width() / 150, 4), 8)  # 根据需要调整比例
        self.bc_series.setMarkerSize(new_marker_size)
        self.sc_series.setMarkerSize(new_marker_size)
        self.bcc_series.setMarkerSize(new_marker_size)
        self.scc_series.setMarkerSize(new_marker_size)
        self.ambiguous_top_series.setMarkerSize(new_marker_size)
        self.ambiguous_bottom_series.setMarkerSize(new_marker_size)
        self.avg_cross_series.setMarkerSize(new_marker_size)
        self.loss_stop_series.setMarkerSize(new_marker_size - 3)


    def adjust_text_edit_height(self):
        document_height = self.text_edit.document().size().height()
        self.text_edit.setFixedHeight(document_height + 10)  # Add some padding

        document_width = self.text_edit.document().size().width()
        self.text_edit.setFixedWidth(document_width + 10)  # Add some padding

    # def _update_title_pos(self):
    #     chart_rect = self.chart.geometry()      # QChart 在 scene 中的几何
    #     title_rect = self.title_item.boundingRect()

    #     x = chart_rect.left() + (chart_rect.width() - title_rect.width()) / 2
    #     y = chart_rect.top()   # 绝对最上方

    #     self.title_item.setPos(x, y)

    #     # 按钮永远在标题右侧
    #     button_rect = self.menu_proxy.boundingRect()
    #     gap = 6  # 标题与按钮间距
    #     button_x = x + title_rect.width() + gap
    #     button_y = y + (title_rect.height() - button_rect.height()) / 2

    #     self.menu_proxy.setPos(button_x, button_y)

    def _update_title_pos(self):
        # QChart 在 scene 中的真实矩形（最重要的一句）
        chart_rect = self.chart.sceneBoundingRect()

        title_rect = self.title_item.boundingRect()
        button_rect = self.menu_proxy.boundingRect()

        # 标题：chart 顶部居中
        x = chart_rect.left() + (chart_rect.width() - title_rect.width()) / 2
        y = chart_rect.top()

        self.title_item.setPos(x, y)

        # 按钮：标题右侧
        gap = 6
        button_x = x + title_rect.width() + gap
        button_y = y + (title_rect.height() - button_rect.height()) / 2

        self.menu_proxy.setPos(button_x, button_y)

         # ===== Top Widget（标题下方居中）=====
        widget_rect = self.top_widget_proxy.boundingRect()
        widget_x = chart_rect.left() + (chart_rect.width() - widget_rect.width()) / 2
        widget_y = y + title_rect.height() - 2   # 标题下方间距

        self.top_widget_proxy.setPos(widget_x, widget_y)



    def update_positions(self):

        # title_area = self.chart.plotArea().topLeft() - QPointF(60, 70)  # Adjust as needed
        # plot_area = self.chart.plotArea()
        chart_rect = self.chart.plotArea()
        # title_area = plot_area.topLeft()
        self.text_edit.setFixedWidth(chart_rect.width())
        self.proxy_widget.setPos(chart_rect.topLeft())


        # self.time_label.move(50, chart_rect.bottom())

        # 更新textedit的位置
        if self.range_text.isVisible():
            text_pos = self.mapFromScene(self.range_text_pos['x'], self.range_text_pos['y'])
            pos = self.chart.mapToPosition(QPointF(text_pos.x(), text_pos.y()), self.x_line)
            # new_x, new_y = self.get_new_x_coordinate(text_pos.x(), text_pos.y())
            self.range_text.move(pos.x() + 2, pos.y())

        # self.create_segment_labels()
        # self.rebuild_visible_items()
        # self.viewport().update()

        self.mlm.set_price_text()
        self.mlm.set_possible_top_bottom_text(self.price_rsi.possible_top, self.price_rsi.possible_bottom)

        # x = self.ave_price_series.count() + 1
        if self.ave_price_series.count():
            # self.update_ave_price_line(self.ave_price_series.points()[-1].y())
            # self.update_dynamic_volume_text(self.price_series.points()[-1].y())
            self.update_ave_price_line(self.ave_price_series.at(self.ave_price_series.count() - 1).y())
            self.update_dynamic_volume_text(self.price_series.at(self.price_series.count() - 1).y())


        self._update_title_pos()

        #########################################################################################
        x = self.chart.parent().price_series.count() + 5
        self.position_cost_line.update_text_position(x)

        # 更新y2标签的位置
        # if self.generate_custom_ticks_and_labels():
        #     self.update_y2_items()
        # else:
        self.update_y2_positions()

        # self.viewport().update()
        # self.chart.scene().update()

    def update_ave_price_line(self, ave_price):
        price_str = str(round(ave_price, 2))


        self.ave_price_text.setPlainText(price_str)
        x = len(self.time_list) + 1
        chart_pos = QPointF(x, ave_price)
        scene_pos = self.chart.mapToPosition(chart_pos, self.price_series)
        self.ave_price_text.setPos(scene_pos)

        self.update_price_diff_text()

    

    def update_price_diff_text(self):
        ###################################################################
        # 价格差标签
        if not self.price_trend.prices:
            return

        if not self.range_end_line.isVisible():
            if not self.range_start_line.isVisible():
                # 没画线的时候设定为开盘价的差价
                price_diff = self.price_trend.prices[-1] - self.pre_close_price
            else:
                # 只画了range_start_line
                price_diff = self.price_trend.prices[-1] - self.price_trend.prices[self.range_start]
        else:
            # 画了完整的区间
            price_diff = self.price_trend.prices[-1] - self.price_trend.prices[max(self.range_start, self.range_end)]
            

        self.price_diff_text.setPlainText(str(round(price_diff, 2)))

        # 1. 获取 plot 区域（关键）
        plot_rect = self.chart.plotArea()

        # 2. 计算文字尺寸
        text_rect = self.price_diff_text.boundingRect()
        text_w = text_rect.width()
        text_h = text_rect.height()

        padding = 6

        # 3. 固定在右侧（不会超出边界）
        x = plot_rect.right() + 6 #- text_w - padding

        # 4. Y 轴你可以选择：
        # A：贴在当前价格
        chart_pos = QPointF(len(self.time_list), self.price_trend.prices[-1])
        y = self.chart.mapToPosition(chart_pos, self.price_series).y()

        # 或 B：固定顶部（更像指标UI）
        # y = plot_rect.top() + 10

        self.price_diff_text.setPos(QPointF(x, y))

        padding = 4  # 边距像素
        # 获取文字的边界矩形
        rect = self.price_diff_text.boundingRect()
        # 扩大矩形
        rect = rect.adjusted(-padding, 0, padding, 0)
        self.price_diff_rect.setRect(rect.translated(self.price_diff_text.x(), self.price_diff_text.y()))

    def update_dynamic_volume_text(self, y):
        ##################################################################################################################
        # 动态资金流向文本
        if not hasattr(self, 'cross_analyzer'):
            return
        volume = self.cross_analyzer.phase_total
        self.dynamic_volume_text.setHtml(f'<span style="color: {"red" if volume > 0 else "green"};">{volume}</span>')
        x = self.price_series.count() - 1
        chart_pos = QPointF(x, y)
        scene_pos = self.chart.mapToPosition(chart_pos, self.price_series)
        self.dynamic_volume_text.setPos(scene_pos)




        # self.setFixedHeight(self.width() * 0.6)
        # self.setMinimumHeight(self.width() * 0.6)

    def processtrigger(self, action: QAction):
        if action.text() == '关闭':
            self.close_chart()
        elif action == self.move_to_front_action:
            self.main_window.move_chart_to_front(self)
        elif '主力阈值' in action.text():
            try:
                self.float_window.hide()
                self.float_window.timer.stop()
            except:
                pass

            # 弹出数字输入对话框
            num, ok_pressed = QInputDialog.getInt(self, "主力阈值设置", "主力阈值(手):", self.deal_threshold)
            
            # 处理用户输入
            if ok_pressed:
                self.deal_threshold = num
                # deal_threshold[self.code] = num
                deal_threshold[re.sub(r'(\d+\.\w+?)\d+$', r'\1', self.code)] = num
                json.dump(deal_threshold, open("deal_threshold.json", "w"), indent=4, ensure_ascii=False)
                self.deal_threshold_action.setText(f'主力阈值 (当前：{num})')

            try:
                self.float_window.show()
                self.float_window.timer.start(30)  # 每30毫秒更新一次位置
            except:
                pass
        elif action.text() == '保存当日数据':
            try:
                os.mkdir("FuturesData")
            except:
                pass

            try:
                # os.mkdir(f"FuturesData\\{self.code.split('.')[1]}")
                os.mkdir(f"FuturesData\\{self.code}")
            except:
                pass

            data = get_fs_deal(sCode= self.code, pos= -0)
            if data:
                # 时间排序以免出现数据混乱
                # data = sorted(data, key=lambda x: x[0])
                # json.dump(data, open(f"FuturesData\\{self.code.split('.')[1]}\\{time.strftime('%Y-%m-%d')}.json", "w"), indent=4, ensure_ascii=False)
                data = list(map(list, dict.fromkeys(map(tuple, data))))
                json.dump(data, open(f"FuturesData\\{self.code}\\{time.strftime('%Y-%m-%d')}.json", "w"), indent=4, ensure_ascii=False)
        elif action  == self.pre_close_action:
            # self.base_price = self.pre_close_price
            self.set_price_range(True)
        elif action == self.open_price_action:
            # self.base_price = self.open_price
            self.set_price_range(True)
        elif action == self.drag_move_price_action:
            # self.base_price = self.price_trend.prices[int(self.axis_x.min())] if self.price_trend.prices else self.base_price
            self.set_price_range(True)



    def range_action_toggled(self, checked):
        if checked:
            self.float_window = FloatTipWindow(self.main_window)
            self.float_window.chart_parent = self
            self.float_window.show()
            self.float_window.setVisible(False)
        else:
            self.float_window.close()

    def indicators_dialog_action_toggled(self, checked):
        return
        if checked:
            if self.indicator_dialog is None:
                self.indicator_dialog = indicatorChart(self)
                self.indicator_dialog.show()
                if self.range_action.isChecked():
                    self.float_window.parent_indicator_dialog = self.indicator_dialog
        else:
            if self.indicator_dialog is not None:
                self.indicator_dialog.close()
                

    def close_chart(self):
        try:
            self.float_window.close()
        except:
            pass
        
        self.stop_event.set()
    
        if self.indicator_dialog is not None:
            self.indicator_dialog.close()


        monitor_deleted.append(self.code)
        self.main_window.grid_layout.removeWidget(self.main_window.monitoring[self.code])
        del self.main_window.monitoring[self.code]
        self.deleteLater()
        self.main_window.rearrange_widgets(self.main_window.current_column_count)
        self.main_window.manage_dot()

        ############################################################################################
        # 关闭流网络
        # try:
        #     self.session.close()
        # except:
        #     pass

        # try:
        #     self.resp.close()
        # except:
        #     pass
        ############################################################################################

    def _draw_pre_price_axis_labels(self):
        """在左侧价格轴绘制昨收、昨高、昨低和中间价标签，超出坐标范围时贴边显示。"""
        if not (self.pre_bottom_price and self.pre_top_price):
            return

        plot = self.chart.plotArea()
        axis_min, axis_max = self.axis_y3.min(), self.axis_y3.max()
        if plot.isNull() or axis_max <= axis_min:
            return

        labels = [
            (self.pre_close_price, QColor("black")),
            (self.pre_top_price, QColor("#D90429")),
            (self.pre_bottom_price, QColor("#16A34A")),
            ((self.pre_top_price + self.pre_bottom_price) / 2, QColor("#78350F")),
        ]

        top_left = self.mapFromScene(self.chart.mapToScene(QPointF(plot.left(), plot.top())))
        bottom_right = self.mapFromScene(self.chart.mapToScene(QPointF(plot.right(), plot.bottom())))
        plot_left, plot_top, plot_bottom = top_left.x(), top_left.y(), bottom_right.y()

        painter = QPainter(self.viewport())
        try:
            painter.setRenderHint(QPainter.Antialiasing)
            font = painter.font()
            font.setPointSizeF(max(7.0, font.pointSizeF() - 1))
            painter.setFont(font)
            fm = QFontMetrics(font)
            padding_x, padding_y = 4, 2
            label_height = fm.height() + padding_y * 2

            for value, bg_color in labels:
                if value is None:
                    continue

                text = f"{value:.2f}"
                label_width = fm.horizontalAdvance(text) + padding_x * 2

                if value > axis_max:
                    y = plot_top - label_height / 2
                elif value < axis_min:
                    y = plot_bottom + label_height / 2
                else:
                    chart_pos = self.chart.mapToPosition(QPointF(0, value), self.price_series)
                    y = self.mapFromScene(self.chart.mapToScene(chart_pos)).y()

                rect = QRectF(plot_left - label_width - 3, y - label_height / 2, label_width, label_height)
                painter.setPen(Qt.NoPen)
                painter.setBrush(bg_color)
                painter.drawRect(rect)
                painter.setPen(QColor("white"))
                painter.drawText(rect, Qt.AlignCenter, text)
        finally:
            painter.end()

    def _map_series_point(self, point, series):
        chart_point = self.chart.mapToPosition(point, series)
        return QPointF(self.mapFromScene(self.chart.mapToScene(chart_point)))

    def _draw_manual_lines(self, painter):
        plot = self.chart.plotArea()
        top_left = self.mapFromScene(self.chart.mapToScene(plot.topLeft()))
        bottom_right = self.mapFromScene(self.chart.mapToScene(plot.bottomRight()))
        plot_rect = QRectF(QPointF(top_left), QPointF(bottom_right))
        if plot_rect.width() <= 0 or plot_rect.height() <= 0:
            return

        painter.save()
        try:
            painter.setClipRect(plot_rect)
            if self.trend_lines_visible:
                for start_point, end_point, series, color in self.trend_line_points:
                    painter.setPen(QPen(color, 1.2, Qt.DashLine))
                    painter.drawLine(self._map_series_point(start_point, series), self._map_series_point(end_point, series))

            for start_point, end_point, series, color in self.pre_line_points:
                painter.setPen(QPen(color, 1.2, Qt.DashLine))
                painter.drawLine(self._map_series_point(start_point, series), self._map_series_point(end_point, series))

            if self.moving_middle_price:
                center = self._map_series_point(QPointF(self.axis_x.min(), self.moving_middle_price), self.price_series)
                painter.setPen(QPen(QColor("#000080"), 1))
                painter.drawLine(QPointF(plot_rect.left(), center.y()), QPointF(plot_rect.right(), center.y()))
        finally:
            painter.restore()

        if self.moving_middle_price:
            label_pos = self._map_series_point(QPointF(self.price_series.count() + 5, self.moving_middle_price), self.price_series)
            fm = QFontMetrics(painter.font())
            painter.setPen(QColor("#000080"))
            painter.drawText(QPointF(label_pos.x(), label_pos.y() + fm.ascent()), f"{self.moving_middle_price:.2f}")

    def paintEvent(self, event):
        super().paintEvent(event)
        self._draw_pre_price_axis_labels()
        # update_needed = self.generate_custom_ticks_and_labels()
        
        # self.draw_custom_labels()
        # if update_needed:
        #     self.viewport().update()

        painter = QPainter(self.viewport())
        try:
            painter.setRenderHint(QPainter.Antialiasing)
            self._draw_manual_lines(painter)
            if getattr(self, "mlm", None):
                self.mlm.draw(painter)

            segment_infos = self.mssm.structure_state + [self.mssm.current_state]

            if not self.segment_labels and not segment_infos:
                return


            plot = self.chart.plotArea()


            range_left = self.axis_x.min()
            range_right = self.axis_x.max()


            # y3_min = self.axis_y3.min()
            # y3_max = self.axis_y3.max()

            y4_min = self.axis_y4.min()
            y4_max = self.axis_y4.max()

            # 防止除0
            # if right == left or y_max == y_min:
            #     return

            for i, segment_info in enumerate(segment_infos):
                if self.segment_labels:
                    label_info = self.segment_labels[i]
                    text_x = label_info['x']
                    if range_left <= text_x <= range_right:
                        x_ratio = (text_x - range_left) / (range_right - range_left)
                        scene_x = plot.left() + x_ratio * plot.width()

                        y_ratio = (label_info['y'] - y4_min) / (y4_max - y4_min)
                        scene_y = plot.top() + (1 - y_ratio) * plot.height()

                        rsi_text = label_info['text']
                        rect = self.time_label_fm.boundingRect(rsi_text)

                        px = scene_x - rect.width() / 2
                        py = scene_y - rect.height() / 2  + self.time_label_fm.ascent()

                        if plot.left() <= px <= plot.right():
                            painter.setPen(QColor('red' if label_info['type'] == 'top' else 'green'))
                            painter.drawText(px, py, rsi_text)
                
                ###############################################################################################
                if segment_info:
                    health = segment_info.get('efficiency', None)
                    rsi_health = segment_info.get('rsi_efficiency', None)

                    if health is None:
                        continue   

                    segment_text_x = segment_info['start_idx'] + ((segment_info['end_idx'] - segment_info['start_idx']) // 2)

                    if range_left <= segment_text_x <= range_right:
                        # bottom = y3_min + ((y3_max - y3_min) / (self.axis_y3.tickCount() - 1))
                        bottom = 105

                        x_ratio = (segment_text_x - range_left) / (range_right - range_left)
                        scene_x = plot.left() + x_ratio * plot.width()

                        # y_ratio = (bottom - y3_min) / (y3_max - y3_min)
                        y_ratio = (bottom - y4_min) / (y4_max - y4_min)
                        scene_y = plot.top() + (1 - y_ratio) * plot.height()

                        health_text = f"{health:.2f}"

                        rect = self.time_label_fm.boundingRect(health_text)

                        px = scene_x - rect.width() / 2
                        # py = scene_y - rect.height() * ((i % 2) + 1)  + self.time_label_fm.ascent()
                        py = scene_y - rect.height()- (rect.height() * ((i % 2) * 2))  + self.time_label_fm.ascent()

                        rsi_health_text = f"{rsi_health:.2f}"
                        rsi_rect = self.time_label_fm.boundingRect(rsi_health_text)
                        rsi_px = scene_x - rsi_rect.width() / 2

                        if plot.left() <= px <= plot.right():
                            # painter.setPen(QColor('darkgreen' if segment_info['efficiency_health'] else 'red'))
                            painter.setPen(QColor('darkgreen' if segment_info['rsi_efficiency_health'] else 'red'))
                            painter.drawText(px, py, health_text)
                            painter.drawText(rsi_px, py - rsi_rect.height(), rsi_health_text)

                            # painter.drawText(px, py - (2 * rect.height()), f"{segment_info['rsi_efficiency']:.2f}")

            
        finally:
            painter.end()

        

    def draw_custom_labels(self):
        plot_area = self.chart.plotArea()
        painter = QPainter(self.viewport())

        for i, label in enumerate(self.custom_labels):
            if i == 0:
                continue
            tick_value = self.custom_ticks[i]
            x_pos = plot_area.right() - 80
            y_pos = plot_area.bottom() - ((tick_value - self.axis_y2.min()) / (self.axis_y2.max() - self.axis_y2.min())) * plot_area.height()
            # painter.drawText(QRectF(x_pos, y_pos - 10, 50, 20), Qt.AlignRight, label)
            painter.drawText(QRectF(x_pos, y_pos - 15, 80, 20), Qt.AlignRight, label)
            # painter.drawText(x_pos, y_pos, label)

        painter.end()

        # self.viewport().update()

    def update_y2_items(self):
        max_width = 0

        for i, item in enumerate(self.y2_items):

            if i >= len(self.custom_labels):
                item.hide()
                continue

            text = self.custom_labels[i]
            item.setText(text)
            item.show()

            max_width = max(max_width, item.boundingRect().width())

        # 右侧留白（只更新一次）
        padding = int(max_width + 5)

        if padding != self.y2_right_padding:
            self.y2_right_padding = padding

            # m = self.chart.margins()
            # m.setRight(padding)
            # self.chart.setMargins(m)
            self.chart.setMargins(QMargins(0, 40, padding, 20))

        self.update_y2_positions()

    def update_y2_positions(self):

        if not self.custom_ticks:
            return

        plot = self.chart.plotArea()

        for i, item in enumerate(self.y2_items):

            if i == 0:
                item.hide()
                continue

            if i >= len(self.custom_ticks):
                item.hide()
                continue

            tick = self.custom_ticks[i]

            # ⭐关键：Qt自动坐标转换（依赖series绑定axis_y2）
            point = self.chart.mapToPosition(
                QPointF(0, tick),
                self.dir_series
            )

            item.setPos(
                plot.right() + 6,
                point.y() - item.boundingRect().height() / 2
            )


    def generate_custom_ticks_and_labels(self):
        # 清空现有的刻度和标签
        _custom_ticks = []
        _custom_labels = []

        # 生成刻度和标签
        for i in range(self.axis_y2.tickCount()):
            tick_value = self.axis_y2.min() + i * (self.axis_y2.max() - self.axis_y2.min()) / (self.axis_y2.tickCount() - 1)
            _custom_ticks.append(tick_value)

            if abs(tick_value) >= 1e8:
                label = f"{tick_value / 1e8:.2f} 亿"
            else:
                label = f"{tick_value / 1e4:.2f} 万"

            label = '0' if label == '0.00 万' or label == '-0.00 万' else label
            
            _custom_labels.append(label)

        if getattr(self, "custom_ticks", None) == _custom_ticks:
            return False
        
        self.custom_ticks = _custom_ticks
        self.custom_labels = _custom_labels

        return True
        
        # self.draw_custom_labels()

    def get_new_x_coordinate(self, series_x: int, series_y: int = 0):
        x, y = self.fast_map_to_position(series_x, series_y)
        if not series_y:
            return x
        
        return x, y

        pos = self.chart.mapToPosition(QPointF(series_x, series_y), self.price_series)
        
        print(f"Mapped Position: {pos.x()}, {pos.y()}")
        print(x)
        if not series_y:
            return pos.x()

        return pos.x(), pos.y()


    def fast_map_to_position(self, x, y):

        plot = self.chart.plotArea()

        ax = self.axis_x

        ay = self.axis_y

        x_min = ax.min()

        x_max = ax.max()

        y_min = ay.min()

        y_max = ay.max()

        # 避免除0

        if x_max == x_min:

            return plot.left(), plot.top()

        if y_max == y_min:

            return plot.left(), plot.top()

        # X 映射

        x_ratio = (x - x_min) / (x_max - x_min)

        px = plot.left() + x_ratio * plot.width()

        # Y 映射（注意反向）

        y_ratio = (y - y_min) / (y_max - y_min)

        py = plot.bottom() - y_ratio * plot.height()

        return px, py


class FloatTipWindow(QWidget):
    set_label_signal = Signal(str)
    def __init__(self, parent=None):
        super().__init__(parent)


        # 设置窗体属性
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool | Qt.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WA_TranslucentBackground)

        self.parent_indicator_dialog = None

        self.chart_parent = None

        self.label_done = True
        # 添加 Label
        self.label = QTextEdit(self)
        self.label.setFocusPolicy(Qt.NoFocus)
        self.label.setStyleSheet('background-color: lightyellow; border: 1px solid darkgrey;')
        self.label.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.label.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.label.setLineWrapMode(QTextEdit.NoWrap)
        self.label.setEnabled(False)

        # 调整窗体大小以适应内容
        # self.label.adjustSize()

        # 定时器用于更新窗口位置
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.update_window_position)
        self.timer.start(30)  # 每30毫秒更新一次位置

        self.set_label_signal.connect(self.set_label)

        for child in self.findChildren(QWidget):
            child.setFocusPolicy(Qt.NoFocus)

         # 设置窗口置顶
        # self.set_topmost()

    def closeEvent(self, event):
        self.deleteLater()
        super().closeEvent(event)

    def set_label(self, text: str):
        # 如果还没有更新完毕则直接返回
        if not self.label_done:
            return
        
        self.label_done = False

        try:
            if not self.isVisible():
                self.setVisible(True)

            self.label.setHtml(text)
            # 调整窗体大小以适应内容
            # self.label.adjustSize()
            self.label.setFixedSize(self.label.document().size().width() + 2, self.label.document().size().height() + 2)
            self.adjustSize()
        except:
            pass

        self.label_done = True
    
    def manual_move(self):
        try:
            view_pos = self.parent_indicator_dialog.chart_rsi.mapToPosition(self.parent_indicator_dialog.p_rsi_series.points()[-1], self.parent_indicator_dialog.p_rsi_series)
            global_pos = self.parent_indicator_dialog.chart_view_rsi.mapToGlobal(view_pos.toPoint())
            self.move(global_pos.x() + 5, global_pos.y() + 5)
            self.adjustSize()
            self.set_topmost()
        except:
            pass
    
    def manual_move_2(self):
        try:
            view_pos = self.chart_parent.chart.mapToPosition(self.chart_parent.price_rsi_series.points()[-1], self.chart_parent.price_rsi_series)
            global_pos = self.chart_parent.mapToGlobal(view_pos.toPoint())
            self.move(global_pos.x() + 5, global_pos.y() + 5)
            self.adjustSize()
            self.set_topmost()
        except:
            pass

    def update_window_position(self):
        if self.chart_parent:
            self.manual_move_2()
            return

        if self.parent_indicator_dialog:
            self.manual_move()
            return

        # 获取鼠标位置
        # ppoint = ctypes.pointer(POINT())
        # ctypes.windll.user32.GetCursorPos(ppoint)
        # 获取鼠标当前位置（全局坐标）
        cursor_pos = QCursor.pos()
        mouse_x, mouse_y = cursor_pos.x(), cursor_pos.y()

         # 获取鼠标当前所在的屏幕
        screen = QGuiApplication.screenAt(cursor_pos)
        if not screen:
            screen = QGuiApplication.primaryScreen()  # 兜底，防止获取失败

        # 获取当前屏幕的几何信息
        screen_geometry = screen.geometry()
        screen_x, screen_y, screen_w, screen_h = (
            screen_geometry.x(),
            screen_geometry.y(),
            screen_geometry.width(),
            screen_geometry.height(),
        )
        
        # 获取屏幕的 DPI 缩放比例
        dpi_scale = screen.devicePixelRatio()

        # 计算偏移量（适配 DPI）
        offset_x = int(9 * dpi_scale)
        offset_y = int(16 * dpi_scale)

        # 移动窗口到鼠标位置
        # self.move(ppoint[0].x + 9, ppoint[0].y + 16)
        # self.move(ppoint[0].x + offset_x, ppoint[0].y + offset_y)
        
        # 计算窗口新位置（默认右下角）
        new_x = mouse_x + offset_x
        new_y = mouse_y + offset_y

        # 获取窗口大小
        window_width = self.width()
        window_height = self.height()

        # 确保窗口不会超出当前屏幕右下角
        if new_x + window_width > screen_x + screen_w:
            new_x = mouse_x - window_width - offset_x  # 放到鼠标左侧
        if new_y + window_height > screen_y + screen_h:
            new_y = mouse_y - window_height - offset_y  # 放到鼠标上方

        # 移动窗口到计算后的位置
        self.move(new_x, new_y)
        # self.label.updateGeometry()
        self.adjustSize()
        self.repaint()

        self.set_topmost()


    def set_topmost(self):
        hwnd = self.winId()
        active_hwnd = ctypes.windll.user32.GetForegroundWindow()
        # self.raise_()

        try:
            if active_hwnd != self.parent().winId() and active_hwnd != self.parent().kq_helper_window.winId():  
            # if active_hwnd != hwnd: 
                ctypes.windll.user32.BringWindowToTop(hwnd)          
        except Exception as e:
            print(e)
            ctypes.windll.user32.BringWindowToTop(hwnd)  

        # HWND_TOPMOST = -1
        # SWP_NOMOVE = 0x0002
        # SWP_NOSIZE = 0x0001
        # SWP_NOACTIVATE = 0x0010
        # SWP_SHOWWINDOW = 0x0040

        # flags = SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE | SWP_SHOWWINDOW

        # ctypes.windll.user32.SetWindowPos(hwnd, HWND_TOPMOST, 0, 0, 0, 0, flags)

class HoverFilter(QObject):
    def __init__(self, status_label, log_window):
        super().__init__(status_label)
        self.status_label = status_label
        self.log_window = log_window
        self.hovering_log = False  # 鼠标是否在日志窗口
        self.hovering_label = False  # 鼠标是否在状态栏文字上

    def eventFilter(self, watched, event):
        if event.type() == QEvent.Enter:
            if watched == self.status_label:
                # 鼠标进入状态栏文字
                self.hovering_label = True
                pos = self.status_label.mapToGlobal(QPoint(0, -self.log_window.height()))
                self.log_window.move(pos)
                self.log_window.show()
            elif watched == self.log_window:
                # 鼠标进入日志窗口
                self.hovering_log = True
                self.log_window.show()

        elif event.type() == QEvent.Leave:
            if watched == self.status_label:
                # 鼠标离开状态栏文字
                self.hovering_label = False
                self._start_hide_timer()
            elif watched == self.log_window:
                # 鼠标离开日志窗口
                self.hovering_log = False
                self._start_hide_timer()

        return super().eventFilter(watched, event)

    def _start_hide_timer(self):
        """延迟隐藏日志窗口"""
        if not hasattr(self, 'hide_timer'):
            self.hide_timer = QTimer(self)
            self.hide_timer.setSingleShot(True)
            self.hide_timer.timeout.connect(self._hide_log_window)

        self.hide_timer.start(100)  # 延迟100ms后判断是否隐藏

    def _hide_log_window(self):
        """判断是否需要隐藏日志窗口"""
        if not self.hovering_label and not self.hovering_log:
            self.log_window.hide()

class MainWindow(QMainWindow):
    statusBar_showmessage_signal = Signal(str, str)
    statusBar_show_trade_msg_signal = Signal(str)
    change_content_signal = Signal(str)
    new_chart_signal = Signal(str, str)

    def __init__(self):
        super().__init__()

        self.running = True
        self.current_column_count = 100  # 初始列数
        self.current_index = 0
        self.combo_pre_index = 0
        self.monitoring = OrderedDict()
        self.monitor_lock = False
        self.monitor_queue = []

        ######################################################################################
        # 持仓成本窗体
        self.position_table = None
        self.max_symbols = auto_order_config.get("max_symbols", 3)  # 默认持仓品种上限

        # CTP
        self.ctp_trader = None
        self.ctp_login_dialog = None
        # self.ctp_env_init()
        self.ctp_login_success = False
        ######################################################################################


        # 主窗体图标
        icon = QIcon()
        icon.addFile(u"res/InflowChart.png", QSize(), QIcon.Normal, QIcon.Off)
        self.setWindowIcon(icon)

        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("FuturesChart")
        
        # 设置窗体置顶
        self.setWindowFlags(Qt.WindowStaysOnTopHint)
        
        # 设置窗体标题
        self.setWindowTitle("期货多空走势")

        # 快期交易助手窗体
        # self.kq_helper_window = KQHelperWindow(self)
        # self.kq_helper_window.show()

        ####################################################
        # 历史数据窗体
        self.history_window = QWidget()

        layout = QVBoxLayout(self.history_window)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        self.search_edit = QLineEdit()
        self.search_edit.setPlaceholderText("搜索...")
        # self.search_edit.setFixedHeight(26)


        # 创建 QTreeWidget
        self.history_tree_widget = QTreeWidget()
        self.history_tree_widget.setHeaderLabel("历史数据")
        self.history_tree_widget.setHeaderHidden(True)
        self.history_tree_widget.header().hide()


        # self.history_window.setStyleSheet("""
        #     QTreeWidget {
        #         border: 1px;
        #     }

        #     QLineEdit {
        #         border: none;
        #     }
        # """)

        # self.history_window.setStyleSheet("""
        #     QWidget {
        #         margin: 0px;
        #         padding: 0px;
        #     }
        # """)

        layout.addWidget(self.history_tree_widget, 1)
        layout.addWidget(self.search_edit, 0)
        

        self.search_edit.textChanged.connect(self.filter_tree)

        ####################################################
    
        # 创建主窗体中央的小部件  
        self.central_widget = QWidget(self)  
        self.setCentralWidget(self.central_widget)  

        # 创建滚动区域  
        self.scroll_area = QScrollArea(self.central_widget)  
        self.scroll_area.setWidgetResizable(True)  

        # self.scroll_area.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)  # 如果不需要水平滚动条，可以禁用  
        # self.scroll_area.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)  
        self.scroll_area.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.scroll_area.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        #self.scroll_area.verticalScrollBar().setSingleStep(inner_window_height)  # 设置垂直滚动步长为内置窗体的高度
        self.scroll_area.setStyleSheet("QScrollArea { border: none; }")

  
        # 创建滚动区域的内容小部件  
        self.content_widget = QWidget()  
        self.scroll_area.setWidget(self.content_widget) 
        # 连接滚动条的valueChanged信号到on_vertical_scroll方法
        # self.scroll_area.verticalScrollBar().valueChanged.connect(self.on_vertical_scroll)

        # 创建网格布局  
        self.grid_layout = QGridLayout(self.content_widget)  
        # 设置布局的边距和间距为0  
        self.grid_layout.setContentsMargins(0, 0, 0, 0)  
        self.grid_layout.setSpacing(0) 
        #self.grid_layout.setStyleSheet("QGridLayout { border: solid 1px black; }")  
  
        # 设置滚动区域的大小策略  
        self.scroll_area.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)  

        # 设置滚动区域的大小以适应其内容  
        self.scroll_area.widget().adjustSize() 

        self.bottom_widget = QWidget(self)  
        self.bottom_widget.setFixedHeight(20)
        self.bottom_widget.setVisible(False)
        # Navigation dots
        self.dots_layout = QHBoxLayout(self.bottom_widget)
        self.dots_layout.setAlignment(Qt.AlignCenter)
        self.dots = []
        # self.bottom_widget.installEventFilter(self)
        # for i in range(5):
        #     dot = QPushButton("●")
        #     dot.setFixedSize(8, 8)
        #     dot.setStyleSheet("border: none;")
        #     self.dots.append(dot)
        #     self.dots_layout.addWidget(dot)
        ##############################################################################
        # 日志窗体
        self.log_window = QListWidget()
        self.log_window.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.log_window.setWindowFlags(Qt.ToolTip)  # 无边框浮窗
        self.log_window.setFixedSize(300, 150)
        self.log_window.hide()
        ##############################################################################

        # 创建状态栏
        self.status_bar = QStatusBar()
        # 去除状态栏控件之间的分隔符
        self.status_bar.setStyleSheet("QStatusBar::item { border: none; }")
        self.status_label = QLabel()
        self.status_label.setTextFormat(Qt.RichText)
        self.status_bar.addWidget(self.status_label)
        ############################################################################################
        self.trade_record_window = QListWidget()
        self.trade_record_window.itemClicked.connect(self.on_trade_record_clicked)
        self.trade_record_window.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.trade_record_window.setWindowFlags(Qt.ToolTip)  # 无边框浮窗
        self.trade_record_window.setFixedSize(300, 150)
        self.trade_record_window.hide()
        # 状态栏交易记录信息
        self.trade_record_label = QLabel()
        self.trade_record_label.setObjectName("tradeLabel")
        # self.trade_record_label.setTextInteractionFlags(Qt.NoTextInteraction)
        # self.trade_record_label.setAttribute(Qt.WA_TransparentForMouseEvents, False)  # 默认 False 可省略
        # self.trade_record_label.mousePressEvent = self.on_trade_record_clicked
        self.trade_record_label.setTextFormat(Qt.RichText)
        # 只设置左边边框为深灰色
        self.trade_record_label.setStyleSheet("""
            #tradeLabel {
                background: transparent;
                border-left: 1px solid lightgrey;
                border-top: none;
                border-right: none;
                border-bottom: none;
            }
        """)
        self.status_bar.addWidget(self.trade_record_label)
        ############################################################################################
        # 创建 QLabel，支持富文本
        self.status_bar_label = QLabel()
        self.status_bar_label.setTextFormat(Qt.RichText)
        self.status_bar.addPermanentWidget(self.status_bar_label)
        self.setStatusBar(self.status_bar)
        # self.status_bar.showMessage("准备就绪")
        # self.status_bar_label.setText("准备就绪")

        # self.range_differ_checkBox = QCheckBox('区间动态对比', self)
        # # self.range_differ_checkBox.setChecked(True)
        # self.status_bar.addPermanentWidget(self.range_differ_checkBox)
        self.ctp_login_button = QPushButton("登录CTP", self)
        self.ctp_login_button.setStyleSheet(f"""
            QPushButton {{
                background: transparent;
                border: 1px solid #7f8c8d;
                border-radius: 2px;
                color: #7f8c8d;
                padding: 1px 8px;
            }}
            QPushButton:hover {{
                background: #7f8c8d;
                color: white;
            }}
        """)
        self.ctp_login_button.clicked.connect(self.show_ctp_login_dialog)
        self.status_bar.addPermanentWidget(self.ctp_login_button)

        self.ip_switch = IPSwitch()
        self.ip_switch.setFixedSize(self.ctp_login_button.size())
        self.status_bar.addPermanentWidget(self.ip_switch)

        self.strategy_combo = QComboBox(self)
        self.strategy_combo.addItems(["默认", "空", "多", "暂停"])
        self.strategy_combo.setAttribute(Qt.WA_AlwaysShowToolTips, True)
        self.strategy_combo.setToolTip("整体策略")
        self.status_bar.addPermanentWidget(self.strategy_combo)  

        self.search_box = AutoCompleteComboBox(self)
        self.search_box.setFixedWidth(130)
        self.status_bar.addPermanentWidget(self.search_box)

        self.combo_box = QComboBox(self)
        self.combo_box.addItems(["1图", "2图", "3图", "2列2行", "3列2行", "3列3行"])
        self.status_bar.addPermanentWidget(self.combo_box)  

        self.monitor_lock_button = QToolButton(self)
        self.monitor_lock_button.setText("单")
        self.monitor_lock_button.setCheckable(True)  # 允许切换状态
        self.monitor_lock_button.setAutoRaise(True)  # 扁平化风格（无边框）
        self.monitor_lock_button.setToolTip("单监控模式下，仅监控当前选择的合约")
        self.monitor_lock_button.hide()
        self.monitor_lock_button.clicked.connect(self.toggle_monitor_lock)
        # self.status_bar.addPermanentWidget(self.monitor_lock_button)


        self.history_button = QToolButton(self)
        self.history_button.setText("菜单")
        # self.status_button.setArrowType(QtGui.Qt.UpArrow)
        self.history_button.setIcon(QIcon(u"res/menu.png"))
        self.history_button.setToolButtonStyle(Qt.ToolButtonIconOnly)
        self.history_button.setStyleSheet("QToolButton::menu-indicator { image: none; }")
        self.history_button.setAutoRaise(True)
        self.status_bar.addPermanentWidget(self.history_button)

        # 更改窗体大小
        self.resize(800, 480)


        self.combo_box.currentIndexChanged.connect(self.combo_box_currentIndexChanged)
        self.statusBar_showmessage_signal.connect(self.statusBar_showmessage)
        self.statusBar_show_trade_msg_signal.connect(self.statusBar_show_trade_msg)
        self.new_chart_signal.connect(self.new_monitoring_chart)
        self.history_button.clicked.connect(self.history_button_clicked)
        self.history_tree_widget.itemDoubleClicked.connect(self.history_selected)
        # self.range_differ_checkBox.stateChanged.connect(self.range_differ_checkBox_changed)
        # self.range_differ_checkBox.setChecked(True)
        # self.change_content_signal.connect(self.change_content)

        self.scroll_area.wheelEvent = self.on_wheel_event # 这里是所有区域可以切换图表的
        self.bottom_widget.wheelEvent = self.on_wheel_event

        self.installEventFilter(self)

        self.hover_filter = HoverFilter(self.status_label, self.log_window)
        self.status_label.installEventFilter(self.hover_filter)
        self.log_window.installEventFilter(self.hover_filter)

        self.trade_record_hover_filter = HoverFilter(self.trade_record_label, self.trade_record_window)
        self.trade_record_label.installEventFilter(self.trade_record_hover_filter)
        self.trade_record_window.installEventFilter(self.trade_record_hover_filter)

        self.get_daily_contract()


        # 创建一个快捷键Ctrl+&#126;，并将其与on_shortcut_triggered槽函数关联
    #     self.shortcut = QShortcut(self)
    #     self.shortcut.setKey(QKeySequence("Ctrl+F12"))  # 注意：Qt.Key_AsciiTilde可能需要根据实际情况调整
    #     self.shortcut.activated.connect(self.on_shortcut_triggered)
    
    # def on_shortcut_triggered(self):
    #     if len(self.monitoring) > 0:
    #         current_monitoring = list(self.monitoring.values())[self.current_index]
    #         current_monitoring.price_series.setVisible(not current_monitoring.price_series.isVisible())
    #         current_monitoring.sc_series.setVisible(not current_monitoring.sc_series.isVisible())
    #         current_monitoring.bc_series.setVisible(not current_monitoring.bc_series.isVisible())
    #         current_monitoring.bcc_series.setVisible(not current_monitoring.bcc_series.isVisible())
    #         current_monitoring.scc_series.setVisible(not current_monitoring.scc_series.isVisible())

    ##################################################################################################################
    def process_ctp_msg(self, msg):
        if self.ctp_login_dialog:
            self.ctp_login_dialog.update_status_signal.emit(msg)

            if "交易服务器登录成功" in msg:
                self.ctp_login_success = True


    def show_ctp_login_dialog(self):
        if self.ctp_login_button.text() == "登录CTP":
            self.ctp_env_init()
            self.ctp_login_dialog = CTPLoginDialog(self)
            # 如果登录成功
            self.ctp_login_dialog.accepted.connect(self.show_position_window)
            self.ctp_login_dialog.show()
            return

            # if self.ctp_login_dialog.exec() == QDialog.Accepted:
            #     self.show_position_window()
            #     self.ctp_login_button.setText("退出CTP")
            #     return

        self.ctp_login_button.setText("登录CTP")
        self.ctp_trader.close()
        try:
            self.position_table.close()
        except:
            pass
        self.ctp_login_dialog = None
        # self.ctp_env_init()
        self.ctp_login_success = False

    def isIPv4(self):
        return self.ip_switch._checked

    def show_position_window(self):
        self.ctp_login_button.setText("退出CTP")
        # self.position_table = PositionTable()
        # self.ctp_trader.ave_price_callback = self.position_table.update_positions
        self.position_table.show()
        # self.ctp_login_dialog.close()
    
    def ctp_env_init(self):
        self.position_table = PositionTable(max_symbols=self.max_symbols)
        self.position_table.max_symbols_slider.max_changed.connect(lambda v: setattr(self, "max_symbols", v))

        if self.ctp_trader:
            try:
                self.ctp_trader.close()
            except Exception as e:
                print(e)
        self.ctp_trader = CtpTrader(log_callback= self.process_ctp_msg, ave_price_callback=self.position_table.position_update)  

    ##################################################################################################################

    def showEvent(self, event):  
        # 在窗口显示时调整滚动区域的大小以适应内容  
        # self.centralWidget().findChild(QScrollArea).widget().adjustSize()  
        #self.adjust_columns()
        super().showEvent(event)

    def resizeEvent(self, event):
        self.scroll_area.setGeometry(0, 0, self.width(), self.height() - self.status_bar.sizeHint().height())
        self.bottom_widget.setGeometry(0, self.height() - self.status_bar.sizeHint().height() - 20, self.width(), 20)
        # self.adjust_columns()
        self.adjust_size(self.monitoring.values())
        self.scroll_to_index(self.current_index)

        super().resizeEvent(event) 

    def closeEvent(self, event):
        # super().closeEvent(event)
        self.running = False
        try:
            self.history_tree_widget.close()
        except:
            pass

        try:
            for chart in self.monitoring.values():
                chart.close_chart()
        except:
            pass

        try:
            self.position_table.close()
        except:
            pass

        try:
            self.ctp_trader.close()
        except:
            pass

        # sys.exit(0)
        super().closeEvent(event)
        QApplication.quit()
        # sys.exit(0)
        os._exit(0)
        


    def eventFilter(self, obj, event):
        if obj == self.bottom_widget:
            if event.type() == QEvent.Enter:
                self.set_dots_tab_style(True)
            elif event.type() == QEvent.Leave:
                self.set_dots_tab_style(False)

        if event.type() == QEvent.KeyPress:
            key = event.key()
            # 仅保留字母和数字按键
            if (Qt.Key_0 <= key <= Qt.Key_9) or (Qt.Key_A <= key <= Qt.Key_Z) or (key == Qt.Key_Enter):
                # self.search_box.show()
                self.search_box.line_edit.setFocus()
                QApplication.sendEvent(self.search_box.line_edit, event)
                # return False # 允许事件继续传播              
            
        return super().eventFilter(obj, event)

    def dots_global_rect(self):
        if not self.dots:
            return QRect()

        rect = QRect()
        for dot in self.dots:
            r = QRect(
                dot.mapToGlobal(dot.rect().topLeft()),
                dot.mapToGlobal(dot.rect().bottomRight())
            )
            rect = rect.united(r)

        return rect

    def set_dots_tab_style(self, hover):
        for i, dot in enumerate(self.dots):
            if hover:
                self.bottom_widget.setFixedHeight(40)
                dot.setFixedSize(40, 20)
                dot.setText(f"Tab{i+1}")
                dot.setStyleSheet("border: 1px solid gray; border-radius: 5px; padding: 2px;")
            else:
                self.bottom_widget.setFixedHeight(20)
                dot.setFixedSize(8, 8)
                dot.setText("●")
     
    ####################################################################################################
    def on_trade_record_clicked(self, obj):
        if isinstance(obj, QLabel):
            print("点击了 Label:", obj.text())
        elif isinstance(obj, QListWidgetItem):
            code = obj.text().split(" ")[1]
            if code in self.monitoring:
                self.scroll_to_code(code)


    def toggle_monitor_lock(self):
        self.monitor_lock = not self.monitor_lock
        # print(self.monitor_lock)
        # if self.monitor_lock:
        #     for contract in list(daily_strategies):
        #         if contract not in self.monitoring:
        #             # print(contract, main_contracts[contract]['name'])
        #             self.new_chart_signal.emit(contract, main_contracts[contract]['name'])

    def history_selected(self, item, column):
        if item.parent() is not None:
            # print(f'FuturesData\\{item.parent().text(0)}\\{item.text(column)}.json')
            history_name = f'{item.parent().text(0)}_{item.text(column)}'
            if history_name in self.monitoring:
                return
            self.new_monitoring_chart(history_name)



    def history_button_clicked(self):
        # 清空树形控件
        self.history_tree_widget.clear()

        # 指定要读取的文件夹路径
        folder_path = "FuturesData"

        for root, dirs, files in os.walk(folder_path):
            # 计算相对于根文件夹的相对路径
            relative_root = os.path.relpath(root, folder_path)
            
            if relative_root == ".":
                parent_item = self.history_tree_widget.invisibleRootItem()
            else:
                parent_item = QTreeWidgetItem(self.history_tree_widget, [f"{relative_root}"])

            # 添加文件名（去除后缀）
            for file_name in files:
                file_name_without_suffix = os.path.splitext(file_name)[0]
                QTreeWidgetItem(parent_item, [f"{file_name_without_suffix}"])

        # self.history_tree_widget.setWindowTitle('历史数据')
        # self.history_tree_widget.setGeometry(self.x() + self.width(), self.y() + (self.frameGeometry().height() - self.geometry().height()), 200, self.height())  # 设置子窗体位置和大小
        # self.history_tree_widget.show()

        self.history_window.setWindowTitle('历史数据')
        self.history_window.setGeometry(self.x() + self.width(), self.y() + (self.frameGeometry().height() - self.geometry().height()), 200, self.height())  # 设置子窗体位置和大小
        self.history_window.show()
        self.search_edit.setFocus()

    def filter_tree(self, text):
        text = text.lower().strip()

        root = self.history_tree_widget.invisibleRootItem()

        for i in range(root.childCount()):
            item = root.child(i)

            matched = text in item.text(0).lower()

            item.setHidden(not matched if text else False)

    def adjust_size(self, widgets):
        # if self.combo_box.currentIndex() < 3:
        #     new_width = self.width() // (self.combo_box.currentIndex() + 1)
            # new_height = self.height() - self.status_bar.sizeHint().height()# - 10 - 6
        # else:
        #     new_width = self.width() // 2
            # new_height = (self.height() - self.status_bar.sizeHint().height()) // 2
        index = self.combo_box.currentIndex()
        if index in [0, 1, 2]:
            new_width = self.width() // (self.combo_box.currentIndex() + 1)
            new_height = self.height() - self.status_bar.sizeHint().height()
            if self.current_column_count != 100:
                self.rearrange_widgets(100)
        else:
            if  index == 3:
                new_width = self.width() // 2
                new_height = (self.height() - self.status_bar.sizeHint().height()) // 2
                self.rearrange_widgets(2)
            elif index == 4:
                new_width = self.width() // 3
                new_height = (self.height() - self.status_bar.sizeHint().height()) // 2
                self.rearrange_widgets(3)
            else:
                new_width = self.width() // 3
                new_height = (self.height() - self.status_bar.sizeHint().height()) // 3
                self.rearrange_widgets(3)


        
        # if len(self.monitoring) > self.combo_box.currentIndex() + 1:
        #     new_width = new_width - 17
            # if self.combo_box.currentIndex() > 0:
            #     new_height = new_height - 17

        for widget in widgets:
            widget.setFixedWidth(new_width)
            widget.setFixedHeight(new_height)
        

        self.manage_dot()

        

    def combo_box_currentIndexChanged(self, index):
        if index in [0, 1, 2]:
            if index + 1 > len(self.monitoring):
                self.combo_box.setCurrentIndex(self.combo_pre_index)
                return
        elif index == 3:
            if len(self.monitoring) < 3:
                self.combo_pre_index = 2
                self.combo_box.setCurrentIndex(2)
                return
        elif index == 4:
            if len(self.monitoring) < 4:
                self.combo_box.setCurrentIndex(2)
                self.combo_pre_index = 2
                return
        elif index == 5:
            if len(self.monitoring) < 4:
                self.combo_box.setCurrentIndex(2)
                self.combo_pre_index = 2
                return
            if len(self.monitoring) < 7:
                self.combo_pre_index = 4
                self.combo_box.setCurrentIndex(4)
                return
        
        self.combo_pre_index = index
        self.adjust_size(self.monitoring.values())
        # self.manage_dot()

        # column_count = math.ceil(len(self.monitoring) / (index + 1))
        # self.current_column_count = column_count

        # if  column_count < self.current_index + 1:
        #     self.scroll_to_index(self.current_index - 1)
        # self.rearrange_widgets(index + 1)

    # def range_differ_checkBox_changed(self, stat):
    #     if stat == 2:
    #         self.float_window = FloatTipWindow(self)
    #         self.float_window.show()
    #         self.float_window.setVisible(False)
    #         # self.float_window.set_label_signal.emit('test')
    #     else:
    #         self.float_window.close()

    def rearrange_widgets(self, column_count):
        self.current_column_count = column_count
        sub_windows = [self.grid_layout.itemAt(i).widget() for i in range(self.grid_layout.count())]
        for i, sub_window in enumerate(sub_windows):
            row = i // column_count
            col = i % column_count
            self.grid_layout.addWidget(sub_window, row, col)

        # self.adjust_size(self.monitoring.values())
        # self.manage_dot()

    def move_chart_to_front(self, chart):
        """
        将指定 chart 移到 GridLayout 的最前面 (0,0)，其他 chart 顺序自动向后移动。
        """
        # 获取 layout 中所有 widget
        items = []
        for i in range(self.grid_layout.count()):
            w = self.grid_layout.itemAt(i).widget()
            if w is None:
                continue
            # r, c, rs, cs = self.grid_layout.getItemPosition(i)
            items.append(w)

        if chart not in items:
            raise ValueError("指定 chart 不在这个 layout 中")

        # 移除所有 widget（不会销毁）
        for w in items:
            self.grid_layout.removeWidget(w)

        # 新顺序：目标 chart 放最前面，其余保持原顺序
        new_order = [chart] + [w for w in items if w is not chart]

        # 重新按行列添加
        row = col = 0
        for w in new_order:
            self.grid_layout.addWidget(w, row, col)
            col += 1
            if col >= self.current_column_count:
                row += 1
                col = 0

        self.monitoring.move_to_end(chart.code, last=False)
        self.scroll_to_index(0)

    
    def manage_dot(self):
        index = self.combo_box.currentIndex()
        if index in [0, 1, 2]:
            diff = math.ceil(len(self.monitoring) / (self.combo_box.currentIndex() + 1)) - len(self.dots)
        else:
            if index == 3:
                diff = math.ceil(len(self.monitoring) / (2 * 2)) - len(self.dots)
            elif index == 4:
                diff = math.ceil(len(self.monitoring) / (3 * 2)) - len(self.dots)
            else:
                diff = math.ceil(len(self.monitoring) / (3 * 3)) - len(self.dots)
        # print(f'{len(self.monitoring)}  {self.combo_box.currentIndex()}   {len(self.dots)}')
        if diff == 0:
            return
        
        if diff > 0:
            for i in range(diff):
                self.add_dot(len(self.dots) + i)
        else:
            for i in range(abs(diff)):
                self.dots[len(self.dots) - 1].deleteLater()
                self.dots.pop()
                self.dots_layout.takeAt(self.dots_layout.count() - 1)
                # item = self.dots_layout.takeAt(self.dots_layout.count() - 1)
                # if item:
                #     # 如果项是QWidget，则需要处理它（在大多数情况下，Qt会自动管理小组件）
                #     widget = item.widget()
                #     if widget:
                #         widget.deleteLater()
                #     # 删除QLayoutItem对象
                #     item.deleteLater()

        if len(self.dots) < 2:
            self.bottom_widget.setVisible(False)
        else:
            self.bottom_widget.setVisible(True)

        self.update_dots()



    def add_dot(self, index):
        dot = QPushButton("●")
        dot.setFixedSize(8, 8)
        dot.setStyleSheet("border: none;")
        dot.clicked.connect(lambda: self.scroll_to_index(index))
        dot.setToolTip(list(self.monitoring)[index].split('.')[1])
        # print(list(self.monitoring)[index].split('.')[1])
        self.dots.append(dot)
        self.dots_layout.addWidget(dot)
        if index == 0:
            dot.setStyleSheet("color: red; border: none;")


    def scroll_to_code(self, code: str):
        page_count = [1, 2, 3, 4, 6, 9]
        code_idx = list(self.monitoring).index(code)
        page_idx = code_idx // page_count[self.combo_box.currentIndex()]

        self.scroll_to_index(page_idx)

    def scroll_to_index(self, index: int):
        for dot in self.dots:
            dot.setVisible(True)
        # print(index)
        if index < 0:
            index = len(self.dots) - 1
        elif index > len(self.dots) - 1:
            index = 0
        # print(index)

        # self.scroll_area.verticalScrollBar().setValue(index * list(self.monitoring.values())[0].height())
        try:
            combo_index = self.combo_box.currentIndex()
            if combo_index in [0, 1, 2]:
                self.scroll_area.horizontalScrollBar().setValue(index * list(self.monitoring.values())[0].width() * (self.combo_box.currentIndex() + 1))
            elif combo_index in [3, 4]:
                self.scroll_area.verticalScrollBar().setValue(index * list(self.monitoring.values())[0].height() * 2)
            else:
                self.scroll_area.verticalScrollBar().setValue(index * list(self.monitoring.values())[0].height() * 3)
            
            current_chart: CustomChartView = list(self.monitoring.values())[index]
            current_chart.setFocus()
            if current_chart.indicator_dialog is not None:
                # ctypes.windll.user32.BringWindowToTop(current_chart.indicator_dialog.winId()) 
                current_chart.indicator_dialog.raise_()
        except:
            pass
        # target_x = index * list(self.monitoring.values())[0].height()
        # animation = QPropertyAnimation(self.scroll_area.verticalScrollBar(), b"value")
        # animation.setDuration(500)
        # # animation.setStartValue(self.scroll_area.verticalScrollBar().value())
        # animation.setEndValue(target_x)
        # animation.start()
        
        self.current_index = index
        self.update_dots()

    
    def update_dots(self):
        for i, dot in enumerate(self.dots):
            if i == self.current_index:
                dot.setStyleSheet("color: red; border: none;")
            else:
                dot.setStyleSheet("color: black; border: none;")

    def on_wheel_event(self, event):
        if event.angleDelta().y() > 0:
            self.scroll_to_index(self.current_index - 1)
        else:
            self.scroll_to_index(self.current_index + 1)
        event.accept()


    @Slot(str, str)
    def statusBar_showmessage(self, status_message: str, info_text: str = ''):
        # self.status_bar.showMessage(status_message)
        self.status_label.setText(status_message)
        QListWidgetItem(f'{time.strftime("%H:%M:%S", time.localtime())} {status_message}', self.log_window)
        self.log_window.scrollToBottom()

        # 自动调整宽度
        self.log_window.setFixedWidth(self.log_window.sizeHintForColumn(0) + 20)
        if info_text:
            self.status_bar_label.setText(info_text)

    @Slot(str)
    def statusBar_show_trade_msg(self, message: str):
        # self.status_bar.showMessage(status_message)
        self.trade_record_label.setText(message)
        QListWidgetItem(message, self.trade_record_window)
        self.trade_record_window.scrollToBottom()

        # 自动调整宽度
        self.trade_record_window.setFixedWidth(self.trade_record_window.sizeHintForColumn(0) + 20)

    

    @Slot(str, str)
    def new_monitoring_chart(self, code: str, name: str= ''):
        # old_row_count = len(self.monitoring) // self.current_column_count
        self.monitoring[code] = CustomChartView(code= code, name= name, main_window= self)
        # self.grid_layout.addWidget(self.monitoring[code], 0, len(self.monitoring) - 1)

        #调整chart的大小
        if len(self.monitoring) == 2:
            self.adjust_size(self.monitoring.values())
        else:       
            self.adjust_size([self.monitoring[code]])

        if self.combo_box.currentIndex() in [0, 1, 2]:
            self.grid_layout.addWidget(self.monitoring[code], 0, len(self.monitoring) - 1)
        else:
            self.grid_layout.addWidget(self.monitoring[code])
            self.rearrange_widgets(self.current_column_count)

        # 原先是在这里建立线程的
        if name != '':
            # threading.Thread(target=main_thread, args=(code, )).start()
            return
        
        self.monitoring[code].draw(json.load(open(f'FuturesData\\{code.split('_')[0]}\\{code.split('_')[1]}.json','r')), True)   

    def get_daily_contract(self):
        self.statusBar_showmessage_signal.emit(f'开始初始化', '')
        self.search_box.setEnabled(False)
        # self.monitor_lock_button.setEnabled(False)
        self.strategy_thread = threading.Thread(target=gen_strategy_dict)
        self.strategy_thread.start()

        # 启动一个定时器检查线程是否完成
        self._check_thread_done()

    def _check_thread_done(self):
        if self.strategy_thread.is_alive():
            QTimer.singleShot(100, self._check_thread_done)  # 每100ms检查一次
        else:
            # for contract_code, strategy in daily_strategies.items():
            #     self.kq_helper_window.add_row_signal.emit(contract_code, main_contracts[contract_code]['name'], strategy)
            self.search_box.setEnabled(True)
            # self.monitor_lock_button.setEnabled(True)
            self.statusBar_showmessage_signal.emit(f'初始化完成', '')

###################################################################################################        


def get_edit_text(hwnd):
    # WM_GETTEXT = 0x000D

    # 估算一个足够大的缓冲区大小
    buffer_size = 256
    buffer = ctypes.create_string_buffer(buffer_size)
    
    # 发送WM_GETTEXT消息来获取文本,我也不知道这里为什么用A可以正常获取，但是用W不行
    text_length = user32.SendMessageA(hwnd, 0x000D, buffer_size, ctypes.cast(buffer, ctypes.c_void_p))
    
    # 返回文本（注意：这里需要确保buffer的前text_length个字符是有效的）
    return buffer.value[:text_length].decode('gbk')
    # return buffer.value


# stocks_rt_data = eastmoney.get_rt_stocks_2(['601919', '000032'])


def get_fs_deal(sCode: str, pos: int = -0, session = cffi_session(ipv4= True)) -> list:
    # f1：股票代码， f2：市场代码， f3：存储格式，f4：现价
    # f51：时间，f52：价格，f53：单笔成交量，f54：分笔，f55：1为主动卖，2为主动买
    #url = f'https://{random.randint(1, 100)}.push2.eastmoney.com/api/qt/stock/details/sse?fields1=f1,f2,f3,f4&fields2=f51,f52,f53,f54,f55&pos=-0&secid={em.gen_secid(sCode)}'
    #url = f'https://{random.randint(1, 100)}.push2.eastmoney.com/api/qt/stock/details/sse?fields1=f1,f2,f3,f4&fields2=f51,f52,f53,f55&pos=-0&secid={gen_secid(sCode)}'
    # url = f'https://{random.randint(1, 100)}.push2.eastmoney.com/api/qt/stock/details/sse?fields1=f1&fields2=f51,f52,f53,f54,f55&pos={pos}&secid={sCode}'
    # url = f'https://push2.eastmoney.com/api/qt/stock/details/sse?fields1=f1&fields2=f51,f52,f53,f54,f55&pos={pos}&secid={sCode}'
    base_url = f'{random.randint(1, 99)}.push2.eastmoney.com'
    url = f'https://{base_url}/api/qt/stock/details/sse?fields1=f1&fields2=f51,f52,f53,f54,f55&pos={pos}&secid={sCode}'

    '''
    session.headers.update({
        "Accept": "text/event-stream",
        "Cache-Control": "no-cache",
        "Connection": "keep-alive",
        "Accept-Encoding": "identity",  # 禁用压缩，减少延迟
        # "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        #             "AppleWebKit/537.36 (KHTML, like Gecko) "
        #             "Chrome/141.0.0.0 Safari/537.36 Edg/141.0.0.0",
        'User-Agent': UserAgent(browsers=['Edge', 'Chrome', 'Firefox']).random,
        "Referer": f"https://quote.eastmoney.com/f1.html?newcode=1.600010",
        "Origin": "https://quote.eastmoney.com",
        "Host": base_url,
        "Cookie": window.monitoring[sCode].cookies
    })
    '''

    # session.headers.update({
    #     "Host": base_url
    # })

    # timeout = (3, 5)  # (连接超时, 读取超时)
    # print(session.headers)

    try:
        # with session.get(url, stream= True, timeout= 1.5) as response:
        # with eastmoney_session.get(url, stream= True, timeout= 1.5) as response:
        # with requests.get(url, stream= True, headers= headers, timeout= timeout) as response:
        response = session.get(url, stream= True, timeout= 1.5)
        for chunk in response.iter_lines():
            break
    except Exception as e:
        # print('something wrong with the api, trying to generate new cookies...')
        window.statusBar_showmessage_signal.emit(f'正在获取新的cookies', '')
        # CookiesManager.generate_cookies()
        new_cookies, new_ua, _ = CookiesManager.get_cookies(refresh= True)
        if not new_cookies:
            return False
        # window.monitoring[sCode].cookies = "qgqp_b_id=13633552ca9f3690cc7ece43519b82cd; fullscreengg=1; fullscreengg2=1; " + new_cookies
        # window.monitoring[sCode].cookies = f"qgqp_b_id={''.join(random.choice('0123456789abcdef') for _ in range(32))}; fullscreengg=1; fullscreengg2=1; " + new_cookies
        # session.headers.update({
        #     "Cookie": new_cookies,
        #     "User-Agent": new_ua
        # })
        update_session_cookies(session, new_cookies)
        return False
    else:
        try:
            return list(
                map(
                    lambda x: x.split(','),    
                    json.loads(chunk[5: ]).get('data', []).get('details', [])
                )
            )
        except Exception as e:
            print(e)
            return False
    


if __name__ == "__main__":
    # sys.argv += ['-platform', 'windows:darkmode=2']
    app = QApplication(sys.argv)
    # app.setStyle('fusion')
    window = MainWindow()
    window.show()
    # threading.Thread(target=main_thread, args=()).start()
    # threading.Thread(target=test_thread, args=()).start()
    sys.exit(app.exec())