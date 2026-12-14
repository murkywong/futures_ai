
class CustomChartView(QChartView):
    set_axis_range_signal = Signal(object, int)
    draw_signal = Signal(list, bool)
    # draw_history_signal = Signal(list)

    def __init__(self, parent=None, code=None, name=None, main_window=None):
        super().__init__(parent)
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
                "Cookie": new_cookies,
            })
            # print(session.headers)

            url = f'https://'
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
        # self.chart.scene().update()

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

