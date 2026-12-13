"""
v2:
    主要解决无镜像线时的关键线算法：
        具体算法为：
            同向线最低点首次反弹超过阈值后将关键线设置为反弹距离，只有一条关键线时候这个线要随反弹变化，
            直到反弹生成镜像线或关键线大于1条。
"""
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QPen, QColor, QFontMetrics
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

        self.support_lines = []
        self.resistance_lines = []
        self.middle_line = 0

        self.isHide = False
        self.possible_top = None
        self.possible_bottom = None

        self.switch_lines_visible()

    def new_support(self):
        new_support = self.support - ((self.high_above_ma_diff if self.high_above_ma_diff else self.downtrend_diff) * (len(self.support_lines) + 1))
        self.support_list.append(new_support)
        self.support_lines.append(new_support)

    def new_resistance(self):
        new_resistance = self.resistance + ((self.low_below_ma_diff if self.low_below_ma_diff else self.uptrend_diff) * (len(self.resistance_lines) + 1))
        self.resistance_list.append(new_resistance)
        self.resistance_lines.append(new_resistance)

    def clear_support(self):
        self.support_lines.clear()

    def clear_resistance(self):
        self.resistance_lines.clear()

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
                self.last_state = "below"
                
            elif price < self.low_below_ma:
                self.low_below_ma = price
                self.resistance = ma + self.low_below_ma_diff
                
                if self.resistance_lines:
                    if len(self.resistance_list) > 1:
                        self.max_resistances = len(self.resistance_list)
                    self.clear_resistance()
                self.resistance_list = [self.resistance]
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

            while (self.resistance and self.uptrend_diff and price > self.resistance + (self.uptrend_diff * len(self.resistance_lines))):
                self.new_resistance()

        if self.resistance_list and self.support_list:
            middle_line = (self.resistance_list[0] + self.support_list[0]) / 2
            if self.middle_line != middle_line:
                self.middle_line = middle_line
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
        self._request_update()

    def _request_update(self):
        view = self.chart.parent()
        if view is not None:
            view.viewport().update()

    def _map_price_y(self, price):
        view = self.chart.parent()
        chart_pos = self.chart.mapToPosition(QPointF(self.axisX.min(), float(price)), view.price_series)
        return view.mapFromScene(self.chart.mapToScene(chart_pos)).y()

    def _draw_horizontal_line(self, painter, plot_rect, price, color, width=1, style=Qt.SolidLine):
        y = self._map_price_y(price)
        painter.setPen(QPen(color, width, style))
        painter.drawLine(QPointF(plot_rect.left(), y), QPointF(plot_rect.right(), y))

    def _draw_price_label(self, painter, plot_rect, price, color, text=None, background=False):
        if price is None:
            return
        text = text if text is not None else f"{price:.2f}"
        fm = QFontMetrics(painter.font())
        text_width = fm.horizontalAdvance(text)
        x = plot_rect.right() - text_width
        y = self._map_price_y(price)
        if background:
            painter.fillRect(QRectF(x - 2, y - 1, text_width + 4, fm.height() + 2), QColor(255, 255, 255, 220))
        painter.setPen(color)
        painter.drawText(QPointF(x, y + fm.ascent()), text)

    def draw(self, painter):
        view = self.chart.parent()
        if view is None or not hasattr(view, "price_series"):
            return
        plot = self.chart.plotArea()
        top_left = view.mapFromScene(self.chart.mapToScene(plot.topLeft()))
        bottom_right = view.mapFromScene(self.chart.mapToScene(plot.bottomRight()))
        plot_rect = QRectF(QPointF(top_left), QPointF(bottom_right))
        if plot_rect.width() <= 0 or plot_rect.height() <= 0:
            return

        painter.save()
        try:
            if not self.isHide:
                painter.save()
                painter.setClipRect(plot_rect)
                if self.support is not None:
                    self._draw_horizontal_line(painter, plot_rect, self.support, QColor("red"))
                if self.resistance is not None:
                    self._draw_horizontal_line(painter, plot_rect, self.resistance, QColor("green"))
                for price in self.support_lines:
                    self._draw_horizontal_line(painter, plot_rect, price, QColor("red"))
                for price in self.resistance_lines:
                    self._draw_horizontal_line(painter, plot_rect, price, QColor("green"))
                if self.middle_line:
                    self._draw_horizontal_line(painter, plot_rect, self.middle_line, QColor("darkorange"))
                painter.restore()

                if self.resistance is not None:
                    self._draw_price_label(painter, plot_rect, self.resistance, QColor("green"))
                for price in self.support_lines:
                    self._draw_price_label(painter, plot_rect, price, QColor("red"), str(int(price)))
                if self.support is not None:
                    self._draw_price_label(painter, plot_rect, self.support, QColor("red"))
                for price in self.resistance_lines:
                    self._draw_price_label(painter, plot_rect, price, QColor("green"), str(int(price)))
                if self.middle_line:
                    self._draw_price_label(painter, plot_rect, self.middle_line, QColor("darkorange"))

            painter.save()
            painter.setClipRect(plot_rect)
            if self.possible_top is not None:
                self._draw_horizontal_line(painter, plot_rect, self.possible_top, QColor("green"), 1, Qt.DashLine)
            if self.possible_bottom is not None:
                self._draw_horizontal_line(painter, plot_rect, self.possible_bottom, QColor("red"), 1, Qt.DashLine)
            painter.restore()

            if self.possible_top is not None:
                self._draw_price_label(painter, plot_rect, self.possible_top, QColor("darkgreen"), background=True)
            if self.possible_bottom is not None:
                self._draw_price_label(painter, plot_rect, self.possible_bottom, QColor("red"), background=True)
        finally:
            painter.restore()

    def update_possible_top_bottom(self, top, bottom):
        if not top or not bottom:
            return
        step = self.chart.parent().min_price_change
        self.possible_top = math.ceil(top / step) * step
        self.possible_bottom = math.floor(bottom / step) * step
        self._request_update()

    def set_possible_top_bottom_text(self, top, bottom):
        if not top or not bottom:
            return
        step = self.chart.parent().min_price_change
        self.possible_top = math.ceil(top / step) * step
        self.possible_bottom = math.floor(bottom / step) * step
        self._request_update()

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

    def switch_lines_visible(self, isVisible=None):
        self.isHide = not isVisible if isVisible is not None else not self.isHide
        self._request_update()
