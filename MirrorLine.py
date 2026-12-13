"""
v2:
    主要解决无镜像线时的关键线算法：
        具体算法为：
            同向线最低点首次反弹超过阈值后将关键线设置为反弹距离，只有一条关键线时候这个线要随反弹变化，
            直到反弹生成镜像线或关键线大于1条。
"""
from PySide6.QtCharts import QLineSeries
from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import  QPen, QColor
from PySide6.QtWidgets import QGraphicsTextItem
from position_cost_line import BackgroundTextItem
import math

# from globals import contract_info

class MirrorLineManager:
    def __init__(self, chart, axisX, axisY):
        self.chart = chart
        self.axisX = axisX
        self.axisY = axisY

        # self.code = chart.parent().code[4:].split('_', 1)[0]
        self.diff_threshold = self.chart.parent().min_price_change * 3
        # 初始化最高价和最低价
        self.high_above_ma = None
        self.low_below_ma = None
        self.last_state = None  # 记录是否跨越均线

        self.high_above_ma_diff = None  # 记录最高价和均线的差价
        self.low_below_ma_diff = None  # 记录最低价和均线的差价

        self.downtrend_diff = None  # 记录单边下跌时候的差价
        self.uptrend_diff = None    # 记录单边上涨时候的差价

        self.resistance = None
        self.support = None

        self.support_list = []
        self.resistance_list = []

        self.max_supports = 0
        self.max_resistances = 0

        # 创建两条水平线
        self.mirror_line_above = QLineSeries()
        self.mirror_line_below = QLineSeries()
        self.middle_line_series = QLineSeries()

        self.support_lines = []
        self.resistance_lines = []
        self.middle_line = 0

        self.isHide = False



        self.support_text = QGraphicsTextItem()
        self.resistance_text = QGraphicsTextItem()
        self.middle_line_text = QGraphicsTextItem()

        self.support_text.document().setDocumentMargin(0)  # 设置文档边距为0
        self.resistance_text.document().setDocumentMargin(0)  # 设置文档边距为0
        self.middle_line_text.document().setDocumentMargin(0)  # 设置文档边距为0

        
        self.support_text.setDefaultTextColor(QColor('red'))
        self.resistance_text.setDefaultTextColor(QColor('green'))
        self.middle_line_text.setDefaultTextColor(QColor('darkorange'))



        self.chart.scene().addItem(self.support_text)
        self.chart.scene().addItem(self.resistance_text)
        self.chart.scene().addItem(self.middle_line_text)


        # self.mirror_line_above.setUseOpenGL(True)
        # self.mirror_line_below.setUseOpenGL(True)

        self.mirror_line_above.setPen(QPen(QColor('red'), 1))
        self.mirror_line_below.setPen(QPen(QColor('green'), 1))
        self.middle_line_series.setPen(QPen(QColor('darkorange'), 1))


        chart.addSeries(self.mirror_line_above)
        chart.addSeries(self.mirror_line_below)
        chart.addSeries(self.middle_line_series)


        # 将坐标轴与系列关联
        self.mirror_line_above.attachAxis(self.axisX)
        self.mirror_line_above.attachAxis(self.axisY)
        self.mirror_line_below.attachAxis(self.axisX)
        self.mirror_line_below.attachAxis(self.axisY)
        self.middle_line_series.attachAxis(self.axisX)
        self.middle_line_series.attachAxis(self.axisY)

        self.mirror_line_above.pointsReplaced.connect(self.set_price_text)
        self.mirror_line_below.pointsReplaced.connect(self.set_price_text)
        self.middle_line_series.pointsReplaced.connect(self.set_price_text)

        ###########################################################################
        # 以下为通过rsi计算的顶底线的相关代码
        ###########################################################################

        # 创建两条水平线
        self.possible_top_line = QLineSeries()
        self.possible_bottom_line = QLineSeries()

        # self.possible_top_text = QGraphicsTextItem()
        # self.possible_bottom_text = QGraphicsTextItem()

        # self.possible_top_text.document().setDocumentMargin(0)  # 设置文档边距为0
        # self.possible_bottom_text.document().setDocumentMargin(0)  # 设置文档边距为0

        self.possible_top_line.setPen(QPen(QColor('green'), 1, Qt.DashLine))
        self.possible_bottom_line.setPen(QPen(QColor('red'), 1, Qt.DashLine))

        # self.possible_top_text.setDefaultTextColor(QColor('green'))
        # self.possible_bottom_text.setDefaultTextColor(QColor('red'))

        self.possible_top_text = BackgroundTextItem(text_color=QColor("darkgreen"), bg_color=QColor(255, 255, 255, 220))
        self.possible_bottom_text = BackgroundTextItem(text_color=QColor("red"), bg_color=QColor(255, 255, 255, 220))

        chart.addSeries(self.possible_top_line)
        chart.addSeries(self.possible_bottom_line)

        self.chart.scene().addItem(self.possible_top_text)
        self.chart.scene().addItem(self.possible_bottom_text)

        # 将坐标轴与系列关联
        self.possible_top_line.attachAxis(self.axisX)
        self.possible_top_line.attachAxis(self.axisY)
        self.possible_bottom_line.attachAxis(self.axisX)
        self.possible_bottom_line.attachAxis(self.axisY)

        self.switch_lines_visible()



    def new_support(self):
        # new_support = self.support - self.high_above_ma_diff if not self.support_lines else self.support - (self.high_above_ma_diff * (len(self.support_lines) + 1))
        new_support = self.support - ((self.high_above_ma_diff if self.high_above_ma_diff else self.downtrend_diff) * (len(self.support_lines) + 1))
        # 将新支撑位添加到支撑列表
        self.support_list.append(new_support)
        new_support_line = QLineSeries()
        new_support_line.setPen(QPen(QColor('red'), 1))
        self.chart.addSeries(new_support_line)
        new_support_line.attachAxis(self.axisX)
        new_support_line.attachAxis(self.axisY)
        new_support_line.pointsReplaced.connect(self.set_price_text)  # Connect the signal to the new slot
        new_support_line.replace([QPointF(-1, new_support), QPointF(10000, new_support)])
        
        new_support_text = QGraphicsTextItem()
        new_support_text.document().setDocumentMargin(0)  # 设置文档边距为0
        new_support_text.setDefaultTextColor(QColor('red'))
        self.chart.scene().addItem(new_support_text)
        new_support_text.setPlainText(str(int(new_support)))
        self.support_lines.append([new_support_line, new_support_text])

        if self.isHide:
            new_support_text.hide()
            new_support_line.hide()

        
    
    def new_resistance(self):
        # print('here')
        # new_resistance = self.resistance + self.low_below_ma_diff if not self.resistance_lines else self.resistance + (self.low_below_ma_diff * (len(self.resistance_lines) + 1))
        new_resistance = self.resistance + ((self.low_below_ma_diff if self.low_below_ma_diff else self.uptrend_diff) * (len(self.resistance_lines) + 1))
        # 将新阻力位添加到阻力列表
        self.resistance_list.append(new_resistance)
        new_resistance_line = QLineSeries()
        self.chart.addSeries(new_resistance_line)
        new_resistance_line.setPen(QPen(QColor('green'), 1))
        new_resistance_line.attachAxis(self.axisX)
        new_resistance_line.attachAxis(self.axisY)
        new_resistance_line.pointsReplaced.connect(self.set_price_text)  # Connect the signal to the new slot
        new_resistance_line.replace([QPointF(-1, new_resistance), QPointF(10000, new_resistance)])
        
        new_resistance_text = QGraphicsTextItem()
        new_resistance_text.document().setDocumentMargin(0)  # 设置文档边距为0
        new_resistance_text.setDefaultTextColor(QColor('green'))
        self.chart.scene().addItem(new_resistance_text)
        new_resistance_text.setPlainText(str(int(new_resistance)))
        self.resistance_lines.append([new_resistance_line, new_resistance_text])

        if self.isHide:
            new_resistance_text.hide()
            new_resistance_line.hide()

        

    def clear_support(self):
        for support_line, support_text in self.support_lines:
            self.chart.removeSeries(support_line)
            self.chart.scene().removeItem(support_text)
        self.support_lines = []

    def clear_resistance(self):
        # print('clearing')
        for resistance_line, resistance_text in self.resistance_lines:
            self.chart.removeSeries(resistance_line)
            self.chart.scene().removeItem(resistance_text)
        self.resistance_lines = []
        

        

    def add_point(self, price, ma):
        # 获取当前图表的范围
        # x_min = self.axisX.min()
        # x_max = self.axisX.max()

        # 判断价格是否突破高点或低点
        if price > ma:
            # 改为判断均线与价格的差价
            price_diff = price - ma
            # 判断是否创新高
            if self.high_above_ma_diff is None or self.high_above_ma is None:
                if abs(price_diff) < self.diff_threshold:
                    return
                self.high_above_ma = price
                self.high_above_ma_diff = price_diff
                self.support = ma - price_diff
                
                if self.support_lines:
                    self.clear_support()
                # 重置支撑列表
                self.support_list = [self.support]
                # 更新水平线：x 从 x_min 到 x_max, y 为 mirror_y
                self.mirror_line_above.replace([QPointF(-1, self.support), QPointF(10000, self.support)])
                self.last_state = "above"
                # print(f"ma={ma}, price={price}, diff={price_diff}, max_diff={self.high_above_ma}, support={self.support}")

            elif price_diff >= self.high_above_ma_diff:
                self.high_above_ma = price
                self.high_above_ma_diff = price_diff
                self.support = ma - price_diff
                
                if self.support_lines:
                    if len(self.support_list) > 1:
                        self.max_supprts = len(self.support_list)
                    self.clear_support()
                # 重置支撑列表
                self.support_list = [self.support]
                self.mirror_line_above.replace([QPointF(-1, self.support), QPointF(10000, self.support)])
                self.last_state = "above"


            elif price > self.high_above_ma:
                self.high_above_ma = price
                self.support = ma - self.high_above_ma_diff
                
                if self.support_lines:
                    if len(self.support_list) > 1:
                        self.max_supprts = len(self.support_list)
                    self.clear_support()
                # 重置支撑列表
                self.support_list = [self.support]
                self.mirror_line_above.replace([QPointF(-1, self.support), QPointF(10000, self.support)])
                self.last_state = "above"

            # if self.resistance and self.low_below_ma_diff and price > (self.resistance if not self.resistance_lines else self.resistance + (self.low_below_ma_diff * len(self.resistance_lines))):
            while (self.resistance and self.low_below_ma_diff and price > self.resistance + (self.low_below_ma_diff * len(self.resistance_lines))):
                self.new_resistance()

            
        
        elif price < ma:
            price_diff = ma - price
            # 改为判断均线与价格的差价
            # 判断是否创新低
            if self.low_below_ma_diff is None or self.low_below_ma is None:
                if abs(price_diff) < self.diff_threshold:
                    return
                self.low_below_ma = price
                self.low_below_ma_diff = price_diff
                # 计算对称点并更新
                self.resistance = ma + price_diff
                # 更新水平线：x 从 x_min 到 x_max, y 为 mirror_y
                
                if self.resistance_lines:
                    self.clear_resistance()
                self.resistance_list = [self.resistance] # 初始化压力线列表
                self.mirror_line_below.replace([QPointF(-1, self.resistance), QPointF(10000, self.resistance)])
                self.last_state = "below"
                # print(f"ma={ma}, price={price}, diff={price_diff}, max_diff={self.low_below_ma}, resistance={self.resistance}")
            elif price_diff >= self.low_below_ma_diff:
                self.low_below_ma = price
                self.low_below_ma_diff = price_diff
                self.resistance = ma + price_diff
                
                if self.resistance_lines:
                    if len(self.resistance_list) > 1:
                        self.max_resistances = len(self.resistance_list)
                    self.clear_resistance()
                self.resistance_list = [self.resistance]
                self.mirror_line_below.replace([QPointF(-1, self.resistance), QPointF(10000, self.resistance)])
                self.last_state = "below"
                
            elif price < self.low_below_ma:
                self.low_below_ma = price
                self.resistance = ma + self.low_below_ma_diff
                
                if self.resistance_lines:
                    if len(self.resistance_list) > 1:
                        self.max_resistances = len(self.resistance_list)
                    self.clear_resistance()
                self.resistance_list = [self.resistance]
                self.mirror_line_below.replace([QPointF(-1, self.resistance), QPointF(10000, self.resistance)])
                self.last_state = "below"
                # self.set_price_text()

            # if self.support and self.high_above_ma_diff and price < (self.support if not self.support_lines else self.support - (self.high_above_ma_diff * len(self.support_lines))):
            while (self.support and self.high_above_ma_diff and price < self.support - (self.high_above_ma_diff * len(self.support_lines))):
                self.new_support()


        else:
            # 价格等于均线时，不绘制任何对称线
            # self.mirror_line_above.clear()
            # self.mirror_line_below.clear()
            self.last_state = "equal"

        if self.low_below_ma and self.high_above_ma_diff is None:
            # 单边下跌，无镜像支撑线
            if len(self.support_list) < 2:
                if price >= self.low_below_ma + self.diff_threshold:
                    price_diff = price - self.low_below_ma
                    # print(price_diff)
                    if self.downtrend_diff is None or price_diff > self.downtrend_diff:
                        self.downtrend_diff = price_diff
                        self.support = price - price_diff
                        if self.support_lines:
                            self.clear_support()
                        self.support_list = [self.support]
                        self.mirror_line_above.replace([QPointF(-1, self.support), QPointF(10000, self.support)])

            while (self.support and self.downtrend_diff and price < self.support - (self.downtrend_diff * len(self.support_lines))):
                self.new_support()
                        
        if self.high_above_ma and self.low_below_ma_diff is None:
            # 单边上涨，无镜像压力线
            if len(self.resistance_list) < 2:
                if price <= self.high_above_ma - self.diff_threshold:
                    price_diff = self.high_above_ma - price
                    # print(price_diff)
                    if self.uptrend_diff is None or price_diff > self.uptrend_diff:
                        self.uptrend_diff = price_diff
                        self.resistance = price + price_diff
                        if self.resistance_lines:
                            self.clear_resistance()
                        self.resistance_list = [self.resistance]
                        self.mirror_line_below.replace([QPointF(-1, self.resistance), QPointF(10000, self.resistance)])

            while (self.resistance and self.uptrend_diff and price > self.resistance + (self.uptrend_diff * len(self.resistance_lines))):
                self.new_resistance()

        if self.resistance_list and self.support_list:
            middle_line = (self.resistance_list[0] + self.support_list[0]) / 2
            if self.middle_line != middle_line:
                self.middle_line = middle_line
                self.middle_line_series.replace([QPointF(-1, self.middle_line), QPointF(10000, self.middle_line)])
    '''
    def set_price_text(self):     
        x = self.chart.parent().price_series.count() + 5
        if self.resistance is not None:          
            chart_pos = QPointF(x, self.resistance)
            scene_pos = self.chart.mapToPosition(chart_pos, self.chart.parent().price_series)
            self.resistance_text.setPos(scene_pos)
            self.resistance_text.setPlainText(f"{self.resistance:.2f}")

            for _, support_text in self.support_lines:
                chart_pos = QPointF(x, float(support_text.toPlainText()))
                scene_pos = self.chart.mapToPosition(chart_pos, self.chart.parent().price_series)
                support_text.setPos(scene_pos)
        if self.support is not None:
            # 将图表坐标转换为场景坐标
            chart_pos = QPointF(x, self.support)
            scene_pos = self.chart.mapToPosition(chart_pos, self.chart.parent().price_series)
            self.support_text.setPos(scene_pos)
            # self.support_text.setPos(scene_pos.x(), scene_pos.y() - self.support_text.boundingRect().height() / 2)
            self.support_text.setPlainText(f"{self.support:.2f}")

            for _, resistance_text in self.resistance_lines:
                chart_pos = QPointF(x, float(resistance_text.toPlainText()))
                scene_pos = self.chart.mapToPosition(chart_pos, self.chart.parent().price_series)
                resistance_text.setPos(scene_pos)
            
        if self.middle_line:
            chart_pos = QPointF(x, self.middle_line)
            scene_pos = self.chart.mapToPosition(chart_pos, self.chart.parent().price_series)
            self.middle_line_text.setPos(scene_pos)
            self.middle_line_text.setPlainText(f"{self.middle_line:.2f}")

            # print(self.support_list)
            # print(self.resistance_list)
    '''

    def set_price_text(self):

        plot_rect = self.chart.plotArea()

        # chart最右边
        right_x = plot_rect.right()

        def set_text_pos(text_item, price):

            # 必须先设置文本
            # 否则boundingRect宽度可能不正确
            text_rect = text_item.boundingRect()

            # 这里只需要y坐标
            scene_y = self.chart.mapToPosition(
                QPointF(0, price),
                self.chart.parent().price_series
            ).y()

            # 右对齐到chart边缘
            text_item.setPos(
                right_x - text_rect.width(),
                scene_y
            )

            text_item.setZValue(1000)

        # =========================
        # resistance
        # =========================

        if self.resistance is not None:

            self.resistance_text.setPlainText(
                f"{self.resistance:.2f}"
            )

            set_text_pos(
                self.resistance_text,
                self.resistance
            )

            for _, support_text in self.support_lines:

                try:
                    price = float(
                        support_text.toPlainText()
                    )
                except:
                    continue

                set_text_pos(
                    support_text,
                    price
                )

        # =========================
        # support
        # =========================

        if self.support is not None:

            self.support_text.setPlainText(
                f"{self.support:.2f}"
            )

            set_text_pos(
                self.support_text,
                self.support
            )

            for _, resistance_text in self.resistance_lines:

                try:
                    price = float(
                        resistance_text.toPlainText()
                    )
                except:
                    continue

                set_text_pos(
                    resistance_text,
                    price
                )

        # =========================
        # middle line
        # =========================

        if self.middle_line:

            self.middle_line_text.setPlainText(
                f"{self.middle_line:.2f}"
            )

            set_text_pos(
                self.middle_line_text,
                self.middle_line
            )


    def update_possible_top_bottom(self, top, bottom):
        if not top or not bottom:
            return

        top = math.ceil(top / self.chart.parent().min_price_change) * self.chart.parent().min_price_change
        bottom = math.floor(bottom / self.chart.parent().min_price_change) * self.chart.parent().min_price_change
        # print(top, bottom)

        self.possible_top_line.replace([QPointF(-1, top), QPointF(10000, top)])
        self.possible_bottom_line.replace([QPointF(-1, bottom), QPointF(10000, bottom)])

        self.set_possible_top_bottom_text(top, bottom)

    def set_possible_top_bottom_text(self, top, bottom):
        if not top or not bottom:
            return
        top = math.ceil(top / self.chart.parent().min_price_change) * self.chart.parent().min_price_change
        bottom = math.floor(bottom / self.chart.parent().min_price_change) * self.chart.parent().min_price_change
        
        self.possible_top_text.setPlainText(f"{top:.2f}")
        self.possible_bottom_text.setPlainText(f"{bottom:.2f}")

        x = self.chart.parent().price_series.count() + 5

        chart_pos = QPointF(x, top)
        scene_pos = self.chart.mapToPosition(chart_pos, self.chart.parent().price_series)
        self.possible_top_text.setPos(scene_pos)

        chart_pos = QPointF(x, bottom)
        scene_pos = self.chart.mapToPosition(chart_pos, self.chart.parent().price_series)
        self.possible_bottom_text.setPos(scene_pos)

    def switch_lines_visible(self, isVisible = None):
        self.isHide = not isVisible if isVisible is not None else not self.isHide


        if self.isHide:
            self.mirror_line_above.hide()
            self.mirror_line_below.hide()
            self.middle_line_series.hide()
            self.support_text.hide()
            self.resistance_text.hide()
            self.middle_line_text.hide()
            for support_line, support_text in self.support_lines:
                support_line.hide()
                support_text.hide()
            for resistance_line, resistance_text in self.resistance_lines:
                resistance_line.hide()
                resistance_text.hide()
        else:
            self.mirror_line_above.show()
            self.mirror_line_below.show()
            self.middle_line_series.show()
            self.support_text.show()
            self.resistance_text.show()
            self.middle_line_text.show()
            for support_line, support_text in self.support_lines:
                support_line.show()
                support_text.show()
            for resistance_line, resistance_text in self.resistance_lines:
                resistance_line.show()
                resistance_text.show()
        