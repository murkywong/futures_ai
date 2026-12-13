import random, sys
from PySide6.QtWidgets import (
    QApplication, QTableWidget, QTableWidgetItem, QHeaderView, QFrame,
    QPushButton, QWidget, QAbstractItemView, QVBoxLayout, QHBoxLayout,
    QLayout, QLabel, QCheckBox, QSizePolicy, QLabel, QSlider
)
from PySide6.QtCore import Qt, Signal, Slot, QSize, QPoint, QTimer
from PySide6.QtGui import QColor, QFont
from vnpy.trader.object import Offset as trade_Offset

from grid_strategy_settings import GridStrategySettings

# from grid_strategy import grid_strategy

class HoverSliderLabel(QWidget):
    max_changed = Signal(int)   # 定义一个信号，带一个int数值
    def __init__(self, minimum=1, maximum=10, initial=5):
        super().__init__()

        self.min = minimum
        self.max = maximum

        # 显示数值
        self.label = QLabel(f"持仓品种上限：{initial}")
        self.label.setFixedHeight(12) 
        self.label.setAlignment(Qt.AlignCenter)

        # 滑块
        self.slider = QSlider(Qt.Horizontal)
        self.slider.setFixedHeight(12)   # 原本大约 22-24，12 会明显更小

        self.slider.setRange(minimum, maximum)
        self.slider.setValue(initial)
        self.slider.hide()
        # self.slider.setTickPosition(QSlider.TicksAbove)   # 显示在上方
        self.slider.setSingleStep(1)
        self.slider.setPageStep(1)


        # 双向绑定
        self.slider.valueChanged.connect(self._update_value)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.slider)
        layout.addWidget(self.label)
        

        # 鼠标追踪
        self.setMouseTracking(True)

    def _update_value(self, v):
        self.label.setText(str(v))
        self.slider.setToolTip(str(v))  # 滑动时显示 tooltip
        self.max_changed.emit(v)  # 发送信号

    def enterEvent(self, event):
        self.slider.show()
        self.label.setText(str(self.slider.value()))
        super().enterEvent(event)

    def leaveEvent(self, event):
        self.slider.hide()
        self.label.setText(f"持仓品种上限：{self.slider.value()}")
        super().leaveEvent(event)

    def value(self):
        return self.slider.value()

    def setValue(self, v):
        self.slider.setValue(v)
        self.label.setText(str(v))
        # self.label.setText(f"持仓品种上限：{self.slider.value()}")


class PositionTable(QTableWidget):
    position_update = Signal(dict)

    def __init__(self):
        super().__init__(0, 8)
        # 表格设置
        self.setHorizontalHeaderLabels(["合约", "", "成本", "", "加仓", "", "平仓", "撤单"])
        self.defaultHeight = self.horizontalHeader().height()
        # print(self.defaultHeight)
        self.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeToContents)
        self.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeToContents)
        self.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeToContents)
        self.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeToContents)
        self.horizontalHeader().setSectionResizeMode(4, QHeaderView.ResizeToContents)
        self.horizontalHeader().setSectionResizeMode(5, QHeaderView.ResizeToContents)
        self.horizontalHeader().setSectionResizeMode(6, QHeaderView.ResizeToContents)
        self.horizontalHeader().setSectionResizeMode(7, QHeaderView.ResizeToContents)
        # self.horizontalHeader().setSectionResizeMode(8, QHeaderView.ResizeToContents)

        self.verticalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
        self.setFrameShape(QFrame.NoFrame)
        self.setShowGrid(False)
        self.verticalHeader().setVisible(False)
        self.horizontalHeader().setVisible(False)
        self.setEditTriggers(QTableWidget.NoEditTriggers)
        self.setFocusPolicy(Qt.NoFocus)              # 不能获得焦点
        self.setSelectionMode(QAbstractItemView.NoSelection)  # 禁止选择   
        self.setMouseTracking(True)
        self.setStyleSheet("""
            QTableView::item {
                background: transparent;
            }
            QTableView::item:selected {
                background: transparent;
            }
            QTableView::item:hover {
                background: transparent;
            }
            QTableView {
                outline: 0; /* 去掉虚线框 */
            }
        """)

        # self.resize(135, self.defaultHeight)
        # size = self.sizeHint()
        self.resize(self.sizeHint())



    def sizeHint(self):
        width = self.frameWidth() * 2 + sum(self.columnWidth(col) for col in range(self.columnCount()))
        height = self.frameWidth() * 2 + sum(self.rowHeight(row) for row in range(self.rowCount()))
        return QSize(width, max(height, self.defaultHeight + self.frameWidth() * 2))

class PositionTableWindow(QWidget):
    position_update = Signal(object)

    def __init__(self, max_symbols:int= 3):
        super().__init__()

        # === 窗体设置 ===
        self.setWindowTitle("持仓实时成本")
        # self.setWindowFlags(Qt.FramelessWindowHint | Qt.Window | Qt.WindowStaysOnTopHint)
        self.setWindowFlags(Qt.ToolTip)
        self._drag_pos = None  # 拖动起始点

        # === 按钮栏 ===
        self.setting_btn = QPushButton("🛠")
        # self.setting_btn.hide()
        self.min_btn = QPushButton("-")
        self.close_btn = QPushButton("×")
        self._setup_buttons()


        self.max_symbols_slider = HoverSliderLabel(1, 10, max_symbols)

        # title_label = QLabel("持仓实时成本")
        # title_label.setStyleSheet("font-size: 10px; color: black;")
        btn_layout = QHBoxLayout()
        # btn_layout.addWidget(title_label)
        btn_layout.addStretch()
        btn_layout.addWidget(self.max_symbols_slider)
        btn_layout.addWidget(self.setting_btn)
        btn_layout.addWidget(self.min_btn)
        btn_layout.addWidget(self.close_btn)
        
        # btn_layout.setContentsMargins(4, 4, 4, 0)
        # btn_layout.setSpacing(6)
        btn_layout.setContentsMargins(0, 0, 0, 0)
        btn_layout.setSpacing(1)


        # === 表格 ===
        self.table = PositionTable()
        self.table.verticalScrollBar().setVisible(False)
        self.table.horizontalScrollBar().setVisible(False)
        # === 总布局 ===
        layout = QVBoxLayout(self)
        layout.addLayout(btn_layout)
        layout.addWidget(self.table)
        # layout.setContentsMargins(4, 4, 4, 4)
        # layout.setSpacing(2)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)


        self.setMinimumSize(0, 0)
        self.layout().setSizeConstraint(QLayout.SetNoConstraint)

        # === 行映射 ===
        self.row_map = {}

        # 信号连接
        self.position_update.connect(self.update_positions)

        # 初始调整大小
        self._adjust_window_size()

    def _setup_buttons(self):

        for btn in (self.min_btn, self.close_btn, self.setting_btn):
            btn.setFixedSize(12, 12)
        
        self.setting_btn.setStyleSheet(
            "QPushButton{font-family:Segoe UI Symbol;border-radius:0px;color: black;}"
            "QPushButton:hover{background-color:darkgrey;}"
        )
        self.min_btn.setStyleSheet(
            "QPushButton{border-radius:0px;background-color:gray;color:white;}"
            "QPushButton:hover{background-color:darkgrey;}"
        )
        self.close_btn.setStyleSheet(
            "QPushButton{border-radius:0px;background-color:gray;color:white;}"
            "QPushButton:hover{background-color:red;}"
        )
        self.min_btn.clicked.connect(self.showMinimized)
        self.close_btn.clicked.connect(self.close)
        self.setting_btn.clicked.connect(self.open_settings_dialog)

    # === 拖动窗体（仅顶部） ===
    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton and event.position().y() <= self.min_btn.height() + 10:
            self._drag_pos = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._drag_pos and event.buttons() & Qt.LeftButton:
            self.move(event.globalPosition().toPoint() - self._drag_pos)
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        self._drag_pos = None
        super().mouseReleaseEvent(event)

    def open_settings_dialog(self):
        """打开设置对话框"""
        # 假设 grid_strategy 是您的策略数据
        settings_dialog = GridStrategySettings(self)
        # settings_dialog.settings_saved.connect(self.on_settings_saved)
        settings_dialog.show()

    '''

    def on_auto_add_volume_changed(self, state, product):
        if product not in grid_strategy:
            grid_strategy[product] = {}
        grid_strategy[product]["auto_add_volume"] = state
        # print(grid_strategy)
    
    def on_auto_reduce_volume_changed(self, state, product):
        if product not in grid_strategy:
            grid_strategy[product] = {}
        grid_strategy[product]["auto_reduce_volume"] = state
        # print(grid_strategy)
    '''
    # @Slot(dict)
    def update_positions(self, position_cost: dict):
        existing_keys = set(self.row_map.keys())

        for symbol, pos in list(position_cost.items()):
            for direction in ["long", "short"]:
                d = pos[direction]  # 当前循环的字典
                volume = d["volume"]
                cost = d["cost"]
                key = f"{symbol}_{direction}"
                # product = "".join([c for c in symbol if c.isalpha()])  # 提取品种码
                
                # strategy = grid_strategy.get(product, {})
                # print(pos[direction].get("auto_add_volume", False))
                if volume > 0:
                    if key not in self.row_map:
                        row = self.table.rowCount()
                        self.table.insertRow(row)
                        self.row_map[key] = row
                    else:
                        row = self.row_map[key]

                    self.table.setItem(row, 0, QTableWidgetItem(symbol))
                    # self.table.setItem(row, 1, QTableWidgetItem("多" if direction == "long" else "空"))
                    item = QTableWidgetItem("多" if direction == "long" else "空")
                    if direction == "long":
                        item.setForeground(Qt.red)   # 多 → 红色
                    else:
                        item.setForeground(QColor(0, 128, 0)) # 空 → 绿色
                    self.table.setItem(row, 1, item)
                    self.table.setItem(row, 2, QTableWidgetItem(f"{cost / volume:.2f}"))


                    ####################################################################################################################################################################################################
                    auto_add_volume_box = QCheckBox("")
                    # if strategy:
                        # auto_add_volume_box.setChecked(strategy.get("auto_add_volume", False))
                    auto_add_volume_box.setChecked(d.get("auto_add_volume", False))
                    auto_add_volume_box.setStyleSheet("""
                        QCheckBox {
                            padding: 0px;
                            spacing: 0;
                        }
                        QCheckBox::indicator {
                            subcontrol-position: center;  /* 复选框靠左 */
                        }
                    """)
                    auto_add_volume_box.setToolTip("自动加仓")
                    auto_add_volume_box.setAttribute(Qt.WidgetAttribute.WA_AlwaysShowToolTips, True)
                    
                    # auto_add_volume_box.stateChanged.connect(lambda state, p=product: self.on_auto_add_volume_changed(state, p))
                    # auto_add_volume_box.stateChanged.connect((lambda state, p=product, d=pos[direction]: d.update({"auto_add_volume": state}), print(d)))
                    auto_add_volume_box.stateChanged.connect(
                        lambda state, pos=position_cost, sym=symbol, dir=direction: (
                            pos[sym][dir].update({"auto_add_volume": bool(state)})
                            if pos[sym][dir].get("auto_add_volume", False) != bool(state)
                            else None
                            # print(position_cost)
                        )
                    )   

                    self.table.setCellWidget(row, 3, auto_add_volume_box)

                    add_price = d["add_volume_price"]
                    add_button = QPushButton(str(add_price))
                    add_button.setToolTip(f"加仓 {d['add_volume']} 手")    
                    add_button.setAttribute(Qt.WidgetAttribute.WA_AlwaysShowToolTips, True)
                    add_button.setFlat(True)
                    add_button.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
                    add_button.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
                    add_button.setStyleSheet(f"""
                        QPushButton {{ background-color: transparent; border: none; padding: 5px; }}
                        QPushButton:enabled:hover {{ background-color: {'red' if direction == 'long' else 'green'}; color: white; }}
                    """)
                    # def sell(self, symbol, price, volume, offset=Offset.OPEN,exchange=None):
                    add_button.clicked.connect(lambda _, add_func=d["open_func"], s=symbol, p=add_price, v=d["add_volume"], e=d["exchange"]: add_func(s, p, v, exchange= e))
                    self.table.setCellWidget(row, 4, add_button)   

                    ####################################################################################################################################################################################################

                    auto_reduce_volume_box = QCheckBox("")
                    # if strategy:
                    #     auto_reduce_volume_box.setChecked(strategy.get("auto_reduce_volume", False))
                    auto_reduce_volume_box.setChecked(d.get("auto_reduce_volume", False))
                    auto_reduce_volume_box.setStyleSheet("""
                        QCheckBox {
                            padding: 0px;
                            spacing: 0;
                        }
                        QCheckBox::indicator {
                            subcontrol-position: center;  /* 复选框靠左 */
                        }
                    """)
                    auto_reduce_volume_box.setToolTip("自动减仓")
                    auto_reduce_volume_box.setAttribute(Qt.WidgetAttribute.WA_AlwaysShowToolTips, True)

                    # auto_reduce_volume_box.stateChanged.connect(lambda state, p=product: self.on_auto_reduce_volume_changed(state, p))
                    auto_reduce_volume_box.stateChanged.connect(
                        lambda state, pos=position_cost, sym=symbol, dir=direction: (
                            pos[sym][dir].update({"auto_reduce_volume": bool(state)}) 
                            if pos[sym][dir].get("auto_reduce_volume", False) != bool(state) 
                            else None,
                            # print(position_cost)
                        )
                    )   
                    self.table.setCellWidget(row, 5, auto_reduce_volume_box)

                    reduce_price = d["reduce_volume_price"]
                    reduce_button = QPushButton(str(reduce_price))     
                    reduce_button.setToolTip(f"减仓 {d['reduce_volume']} 手")
                    reduce_button.setAttribute(Qt.WidgetAttribute.WA_AlwaysShowToolTips, True)
                    reduce_button.setFlat(True)
                    reduce_button.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
                    reduce_button.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
                    reduce_button.setStyleSheet(f"""
                        QPushButton {{ background-color: transparent; border: none; padding: 5px; }}
                        QPushButton:enabled:hover {{ background-color: {'green' if direction == 'long' else 'red'}; color: white; }}
                    """)

                    reduce_button.clicked.connect(lambda _, reduce_func=d["close_func"], s=symbol, p=reduce_price, v=d["reduce_volume"], o=d["close_offset"], e=d["exchange"]: reduce_func(s, p, v, o, e))
                    self.table.setCellWidget(row, 6, reduce_button)

                    cancel_checkbox = QCheckBox("撤")
                    cancel_checkbox.setChecked(d.get("auto_cancel_previous_order", False))
                    cancel_checkbox.setStyleSheet("""
                        QCheckBox {
                            padding: 0px;
                            spacing: 2px;
                        }
                        QCheckBox::indicator {
                            subcontrol-position: left center;  /* 复选框靠左 */
                        }
                    """)
                    cancel_checkbox.setToolTip("自动撤单")
                    cancel_checkbox.setAttribute(Qt.WidgetAttribute.WA_AlwaysShowToolTips, True)
                    self.table.setCellWidget(row, 7, cancel_checkbox)
                    # self.table.item(row, 7).setTextAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)

                    cancel_checkbox.stateChanged.connect(
                        lambda state, pos=position_cost, sym=symbol, dir=direction: (
                            pos[sym][dir].update({"auto_cancel_previous_order": bool(state)})
                            if pos[sym][dir].get("auto_cancel_previous_order", False) != bool(state)
                            else None,
                            # print(position_cost)
                        )
                    )   


                    existing_keys.discard(key)
                else:
                    if key in self.row_map:
                        row = self.row_map.pop(key)
                        self.table.removeRow(row)
                        self._rebuild_row_map()

        for key in existing_keys:
            if key in self.row_map:
                row = self.row_map.pop(key)
                self.table.removeRow(row)
                self._rebuild_row_map()

        # 行列尺寸和 cellWidget 的 sizeHint 在布局完成后才稳定，延迟到下一轮事件循环统一计算
        self.table.resizeColumnsToContents()
        self.table.resizeRowsToContents()
        self.table.updateGeometry()
        QTimer.singleShot(0, self._adjust_window_size)

    def _adjust_window_size(self):
        """根据每个单元格（包括 cellWidget）的实际内容调整表格和窗体。"""
        table = self.table
        table.setUpdatesEnabled(False)
        for col in range(table.columnCount()):
            width = 0
            for row in range(table.rowCount()):
                item = table.item(row, col)
                widget = table.cellWidget(row, col)
                if item:
                    width = max(width, item.sizeHint().width(), table.fontMetrics().horizontalAdvance(item.text()) + 12)
                if widget:
                    width = max(width, widget.sizeHint().width(), widget.minimumSizeHint().width())
            table.setColumnWidth(col, max(width + 12, 8))
        for row in range(table.rowCount()):
            height = 0
            for col in range(table.columnCount()):
                item = table.item(row, col)
                widget = table.cellWidget(row, col)
                if item:
                    height = max(height, item.sizeHint().height())
                if widget:
                    height = max(height, widget.sizeHint().height(), widget.minimumSizeHint().height())
            table.setRowHeight(row, max(height + 6, table.fontMetrics().height() + 6))
        table.setUpdatesEnabled(True)
        table_size = table.sizeHint()
        table.resize(table_size)
        self.layout().activate()
        top_size = self.layout().itemAt(0).sizeHint()
        margins = self.layout().contentsMargins()
        width = max(table_size.width(), top_size.width()) + margins.left() + margins.right()
        height = table_size.height() + top_size.height() + margins.top() + margins.bottom()
        self.resize(width, height)
        self.layout().activate()


    def _rebuild_row_map(self):
        new_map = {}
        for row in range(self.table.rowCount()):
            symbol = self.table.item(row, 0).text()
            direction_text = self.table.item(row, 1).text()
            direction = "long" if direction_text == "多" else "short"
            key = f"{symbol}_{direction}"
            new_map[key] = row
        self.row_map = new_map

def buy(symbol, price, volume, offset=trade_Offset.OPEN, exchange= None):
    print(f"买入 {symbol} {volume} 手，单价 {price}，偏移 {offset}, 交易所 {exchange}")
    # 实际购买逻辑
    # 这里可以添加与交易所交互的代码

def sell(symbol, price, volume, offset=trade_Offset.OPEN, exchange= None):
    print(f"卖出 {symbol} {volume} 手，单价 {price}，偏移 {offset}, 交易所 {exchange}")
    # 实际卖出逻辑
    # 这里可以添加与交易所交互的代码

if __name__ == "__main__":
    app = QApplication(sys.argv)
    table = PositionTableWindow()
    table.show()

    sample_data = {
        "cu2401": {"long": {"volume": 2, "cost": 73500, "init_price": 0.0, "init_volume": 0, "add_volume_price": 0.0, "reduce_volume_price": 0.0, "add_volume": 2, "reduce_volume": 0, "exchange": "test", "close_offset": "short", "open_func": buy, "close_func": sell, "auto_add_volume": True}, "short": {"volume": 0, "cost": 0, "init_price": 0.0, "init_volume": 0, "add_volume_price": 0.0, "reduce_volume_price": 0.0, "add_volume": 0, "reduce_volume": 0, "exchange": "test", "close_offset": "long", "open_func": sell, "close_func": buy}},
        "al2402": {"long": {"volume": 0, "cost": 0, "init_price": 0.0, "init_volume": 0, "add_volume_price": 0.0, "reduce_volume_price": 0.0, "add_volume": 0, "reduce_volume": 0, "exchange": "test", "close_offset": "short", "open_func": buy, "close_func": sell}, "short": {"volume": 3, "cost": 19230, "init_price": 0.0, "init_volume": 0, "add_volume_price": 0.0, "reduce_volume_price": 0.0, "add_volume": 3, "reduce_volume": 0, "exchange": "test", "close_offset": "long", "open_func": sell, "close_func": buy}},
    }
    table.position_update.emit(sample_data)

    def update():
        new_data = {
            "cu2401": {"long": {"volume": 0, "cost": 0, "init_price": 0.0, "init_volume": 0, "add_volume_price": 0.0, "reduce_volume_price": 0.0, "add_volume": 0, "reduce_volume": 0, "exchange": "test", "close_offset": "short", "open_func": buy, "close_func": sell}, "short": {"volume": 1, "cost": 73200, "init_price": 0.0, "init_volume": 0, "add_volume_price": 0.0, "reduce_volume_price": 0.0, "add_volume": 0, "reduce_volume": 0, "exchange": "test", "close_offset": "long", "open_func": sell, "close_func": buy}},
        }
        table.position_update.emit(new_data)

    # QTimer.singleShot(3000, update)


    sys.exit(app.exec())
