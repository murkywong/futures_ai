
class IncrementalMACD:
    def __init__(self, short_period=12, long_period=26, signal_period=9):
        # 初始化周期
        self.short_period = short_period
        self.long_period = long_period
        self.signal_period = signal_period
        
        # EMA系数
        self.short_k = 2 / (short_period + 1)
        self.long_k = 2 / (long_period + 1)
        self.signal_k = 2 / (signal_period + 1)

        # 初始值
        self.ema_short = None
        self.ema_long = None
        self.dea = 0  # DEA 初始值可以设为0，也可以随着数据慢慢靠拢

        # 结果记录
        self.dif_list = []
        self.dea_list = []
        self.macd_bar_list = []

        self.macd_groups = []

        self.prev_state = None

    def update(self, price):
        """实时更新最新数据，传入最新价格"""
        # 初始化第一条数据
        if self.ema_short is None:
            self.ema_short = price
            self.ema_long = price
            self.dif = 0
            self.dea = 0
            macd_bar = 0
        else:
            # 递推计算 EMA
            self.ema_short = self.short_k * price + (1 - self.short_k) * self.ema_short
            self.ema_long = self.long_k * price + (1 - self.long_k) * self.ema_long

            # 计算 DIF
            self.dif = self.ema_short - self.ema_long

            # 计算 DEA（DIF的平滑值）
            self.dea = self.signal_k * self.dif + (1 - self.signal_k) * self.dea

            # 计算 MACD柱
            macd_bar = 2 * (self.dif - self.dea)

        # 记录
        self.dif_list.append(self.dif)
        self.dea_list.append(self.dea)
        self.macd_bar_list.append(macd_bar)

        self.split(macd_bar)

        return self.dif, self.dea, macd_bar
    
    def state_changed(self):
        # 判断金叉死叉的转换，金叉为1，死叉为-1
        state = 1 if self.dif_list[-1] > self.dea_list[-1] else -1
        if state == self.prev_state:
            return False
        
        self.prev_state = state
        return True
    
    def split(self, macd_bar):
        if not self.macd_groups:
            self.macd_groups.append([macd_bar])
            return
        
        if self.macd_groups[-1][-1] == 0:
            self.macd_groups[-1].append(macd_bar)
            return
        
        if self.macd_groups[-1][-1] < 0:
            if macd_bar < 0:
                self.macd_groups[-1].append(macd_bar)
            else:
                self.macd_groups.append([macd_bar])

            return
        
        if self.macd_groups[-1][-1] > 0:
            if macd_bar > 0:
                self.macd_groups[-1].append(macd_bar)
            else:
                self.macd_groups.append([macd_bar])
        

class IncrementalRSI:
    #################################################################################################
    # 处理RSI趋势结束的内部类
    class DirectionTracker:
        def __init__(self, threshold=10):
            self.threshold = threshold
            self.sequence = []                  # 原始已确认数据（只存值）
            self.directions = [[], []]          # 当前两个方向的数据
            self.max_values = [float('-inf'), float('-inf')]  # 当前方向的最大值
            self.finished_sequences = [[], []]
            self.last_completed = None


        def add_confirmed(self, value):
            """添加一个已确认的值"""
            self.sequence.append(value)
            idx = (len(self.sequence) - 1) % 2
            self.directions[idx].append(value)
            self.max_values[idx] = max(self.max_values[idx], value)

            # 判断是否结束
            if value < self.threshold:
                if value < self.max_values[idx]:
                    completed = self.directions[idx][:]
                    self.finished_sequences[idx].append(completed)
                    # print(f"方向{idx}结束：{self.directions[idx]}")
                    self.last_completed = {
                        "direction": idx,
                        "sequence": completed
                    }

                    self._reset_direction(idx)
                elif len(self.directions[idx]) == 1:
                    other_idx = 1 - idx
                    if self.max_values[other_idx] >= self.threshold and self.directions[other_idx][-1] == self.max_values[other_idx]:
                        completed = self.directions[idx][:]
                        self.finished_sequences[idx].append(completed)
                        # print(f"方向{idx}结束：{self.directions[idx]}")
                        self.last_completed = {
                            "direction": idx,
                            "sequence": completed
                        }
                    self._reset_direction(idx)
            else:
                self.last_completed = None

        def check_potential_end(self, value):
            """
            未来函数
            模拟将 `value` 添加到 sequence 中，判断是否会导致某个方向结束。
            注意：不真正修改现有状态。
            返回可能结束的方向和方向序列。
            """
            idx = len(self.sequence) % 2
            other_idx = 1 - idx
            simulated_direction = self.directions[idx] + [value]
            simulated_max = max(self.max_values[idx], value)

            results = []

            # 1. 当前方向结束
            # if value < 10 and value < self.max_values[idx] and len(simulated_direction) > 1:
            if value < self.threshold:
                if value < self.max_values[idx]:
                    # 这里后期是否需要加入判断当前段本身的强弱？
                    return True
                    results.append((f"方向{idx}可能结束", simulated_direction))
                elif self.max_values[idx] == float('-inf') and self.directions[other_idx]:
                    # 当前段弱，对向强，用idx是对的，other_idx是对向的强弱判断
                    if self.max_values[other_idx] >= self.threshold and self.directions[other_idx][-1] == self.max_values[other_idx]:
                        # results.append((f"反方向{idx}可能特殊结束", self.directions[idx]))
                        return True
                        results.append((f"反方向{idx}可能特殊结束", [value]))
            return False

            # 2. 特殊情况：对方方向末尾值已满足结束条件
            
            if self.directions[other_idx]:
                last_val = self.directions[other_idx][-1]
                # if last_val < 10 and last_val < self.max_values[other_idx] and len(self.directions[other_idx]) > 1:
                if last_val < 10 and last_val < self.max_values[other_idx]:
                    results.append((f"反方向{other_idx}可能特殊结束", self.directions[other_idx]))

            return results

        def _reset_direction(self, index):
            self.directions[index] = []
            self.max_values[index] = float('-inf')
        
        def is_single_direction(self):
            """检查是否只有一个方向有数据"""
            return len(self.directions[0]) > 0 and len(self.directions[1]) == 0 or len(self.directions[0]) == 0 and len(self.directions[1]) > 0


        def get_finished_sequences(self):
            return self.finished_sequences
    #################################################################################################
    def __init__(self, period=14, top_threshold=77, bottom_threshold=23): 
        self.tracker = IncrementalRSI.DirectionTracker()
        self.period = period  # RSI 计算周期
        self.prev_price = None  # 前一个价格
        self.avg_gain = None  # 平均涨幅
        self.avg_loss = None  # 平均跌幅
        self.initial_prices = []  # 存储前 N 个价格
        self.rsi_list = []
        # RSI趋势计算变量
        self.top_threshold = top_threshold
        self.bottom_threshold = bottom_threshold
        self.current_trend = 0  # 还在进行的趋势方向
        # self.completed_trend = []  # 已完成的趋势
        self.group_index = []  # 每个趋势分组的起始索引
        self.extreme_counts = []  # 每个趋势区间内超过阈值的点的数量
        self.extreme_indexes = []  # 超过阈值的点的索引
        
        self.current_group = []  # 以当前趋势为分组的rsi超过阈值的点的数量
        self.completed_group = []  # 已完成的趋势组
        self.group_direction = None  # 当前方向：1 或 -1

        self.strength = 0
        self.continuous = []  # 每组rsi中最后连续的长度
        self.discontinuous = []  # 每组rsi中最后不连续的长度
        self.inner_divergence = []  # 每组rsi是否以背离结束
        self.extreme_price = None   # 当前段的价格极值
        self.extreme_prices = []   # 每个组的极值
        self.extreme_prices_idx = []  # 每个组的极值索引
        self.extreme_rsi = None # 当前段的rsi极值

        self.possible_top = None
        self.possible_bottom = None

    def update(self, price):
        if self.prev_price is None:
            self.prev_price = price
            self.rsi_list.append(50)  # 第一个值设为 50
            ##################################################
            # 极值初始化
            self.extreme_prices.append(price)
            self.extreme_prices_idx.append(0)
            ##################################################
            return 50  # 第一个数据初始化为 50

        change = price - self.prev_price
        gain = max(change, 0)
        loss = abs(min(change, 0))

        # 先累积N个数据，计算初始 avg_gain 和 avg_loss
        if len(self.initial_prices) < self.period:
            self.initial_prices.append(change)
            if len(self.initial_prices) == self.period:
                # 计算第一个有效 avg_gain 和 avg_loss
                self.avg_gain = sum(max(c, 0) for c in self.initial_prices) / self.period
                self.avg_loss = sum(abs(min(c, 0)) for c in self.initial_prices) / self.period
            self.rsi_list.append(50)  # 初始化阶段 RSI 设为 50
            self.prev_price = price
            return 50  # 前 N 个数据默认 50

        # 计算平滑移动平均
        self.avg_gain = (self.avg_gain * (self.period - 1) + gain) / self.period
        self.avg_loss = (self.avg_loss * (self.period - 1) + loss) / self.period

        # 避免 avg_loss 为 0
        if self.avg_loss == 0:
            rsi = 100  # 没有下跌，RSI=100
        else:
            rs = self.avg_gain / self.avg_loss
            rsi = 100 - (100 / (1 + rs))

        self.prev_price = price
        self.rsi_list.append(rsi)
        # 处理rsi趋势
        self.process_trend(rsi, price)

        # 计算可能得顶和底
        # self.possible_top = self.estimate_price_change_from_prices_bisection(price, self.avg_gain, self.avg_loss, self.top_threshold)
        # self.possible_bottom = self.estimate_price_change_from_prices_bisection(price, self.avg_gain, self.avg_loss, self.bottom_threshold)

        self.possible_top = self.calculate_possible_price(self.top_threshold)
        self.possible_bottom = self.calculate_possible_price(self.bottom_threshold)

    

        # self.possible_top = self.calculate_possible_price(self.top_threshold)
        # self.possible_bottom = self.calculate_possible_price(self.bottom_threshold)


        return rsi

    def dynamic_possible_prices(self, price):
        if not self.avg_gain:
            return None, None, None, None

        change = price - self.prev_price
        gain = max(change, 0)
        loss = abs(min(change, 0))

        # 计算平滑移动平均
        avg_gain = (self.avg_gain * (self.period - 1) + gain) / self.period
        avg_loss = (self.avg_loss * (self.period - 1) + loss) / self.period

        # 避免 avg_loss 为 0
        if avg_loss == 0:
            rsi = 100  # 没有下跌，RSI=100
        else:
            rs = avg_gain / avg_loss
            rsi = 100 - (100 / (1 + rs))

        # 计算可能得顶和底
        # possible_top = self.estimate_price_change_from_prices_bisection(self.prev_price, self.avg_gain, self.avg_loss, self.top_threshold)
        # possible_middle = self.estimate_price_change_from_prices_bisection(self.prev_price, self.avg_gain, self.avg_loss, 48)
        # possible_bottom = self.estimate_price_change_from_prices_bisection(self.prev_price, self.avg_gain, self.avg_loss, self.bottom_threshold)

        if not hasattr(self, 'day_possible_top'):
            self.day_possible_top = self.calculate_possible_price(self.top_threshold)
            self.day_possible_middle = self.calculate_possible_price(50)
            self.day_possible_bottom = self.calculate_possible_price(self.bottom_threshold)

        
        # print(f"possible_top: {possible_top}, possible_middle: {possible_middle}, possible_bottom: {possible_bottom}")
        # print(f"day_possible_top: {self.day_possible_top}, day_possible_middle: {self.day_possible_middle}, day_possible_bottom: {self.day_possible_bottom}")

        return self.day_possible_top, self.day_possible_middle, self.day_possible_bottom, rsi

    


    def calculate_possible_price(self, target_rsi):
        """根据当前 RSI 计算达到目标 RSI 的价格"""
        if not self.rsi_list or self.avg_gain is None or self.avg_loss is None:
            return 0

        current_rsi = self.rsi_list[-1]
        current_price = self.prev_price

        if target_rsi == current_rsi:
            return current_price

        k = self.period - 1

        if target_rsi > current_rsi:
            if self.avg_loss == 0:
                return current_price
            rs = target_rsi / (100 - target_rsi)
            return round(current_price + k * (rs * self.avg_loss - self.avg_gain), 2)

        if self.avg_gain == 0:
            return current_price

        rs = target_rsi / (100 - target_rsi)
        return round(current_price - k * (self.avg_gain / rs - self.avg_loss), 2)
            


        
    
    def process_trend(self, rsi, price):
        """处理rsi趋势索引使其便于维护和计算"""
        if not self.group_index:
            self.group_index.append([])
            self.continuous.append(0)
            self.discontinuous.append(0)
            self.extreme_price = price
            # print(self.extreme_price)
            self.extreme_prices.append(price)
            self.extreme_prices_idx.append(len(self.rsi_list) - 1)
            self.extreme_rsi = rsi
            self.inner_divergence.append(False)

        if rsi > self.top_threshold:          
            self.extreme_indexes.append(len(self.rsi_list) - 1)

            if not self.group_index[-1] or self.rsi_list[self.group_index[-1][0]] > self.top_threshold:
                self.group_index[-1].append(len(self.rsi_list) - 1)
                if len(self.group_index[-1]) > 1:
                    gap = self.group_index[-1][-1] - self.group_index[-1][-2] - 1
                    self.discontinuous[-1] = gap
                    if gap == 0:
                        self.continuous[-1] += 1
                    else:
                        self.continuous[-1] = 1
            else:
                # 新建一个组，所以上个组必定是反方向的
                extreme_rsi_count = len(self.group_index[-1])
                if self.group_direction == -1:
                    self.current_group.append(extreme_rsi_count)
                elif extreme_rsi_count > 4 and (len(self.group_index) == 1 or (len(self.group_index[-1]) > len(self.group_index[-2]))):
                    if self.current_group:
                        self.completed_group.append(self.current_group)
                    self.current_group = [extreme_rsi_count]
                    self.group_direction = -1

                self.tracker.add_confirmed(len(self.group_index[-1]))

                self.group_index.append([len(self.rsi_list) - 1])
                self.discontinuous.append(0)
                self.continuous.append(1)
                self.extreme_price = price
                self.extreme_prices.append(price)
                self.extreme_prices_idx.append(len(self.rsi_list) - 1)
                self.extreme_rsi = rsi
                self.inner_divergence.append(False)
                
            self.current_trend = 1
            self.strength += 1
        elif rsi < self.bottom_threshold:
            self.extreme_indexes.append(len(self.rsi_list) - 1)
            if not self.group_index[-1] or self.rsi_list[self.group_index[-1][0]] < self.bottom_threshold:
                self.group_index[-1].append(len(self.rsi_list) - 1)
                if len(self.group_index[-1]) > 1:
                    gap = self.group_index[-1][-1] - self.group_index[-1][-2] - 1
                    self.discontinuous[-1] = gap
                    if gap == 0:
                        self.continuous[-1] += 1
                    else:
                        self.continuous[-1] = 1
            else:
                # 新建一个组，所以上个组必定是反方向的
                extreme_rsi_count = len(self.group_index[-1])
                if self.group_direction == 1:
                    self.current_group.append(extreme_rsi_count)
                elif extreme_rsi_count > 4 and (len(self.group_index) == 1 or (len(self.group_index[-1]) > len(self.group_index[-2]))):
                    if self.current_group:
                        self.completed_group.append(self.current_group)
                    self.current_group = [extreme_rsi_count]
                    self.group_direction = 1

                self.tracker.add_confirmed(len(self.group_index[-1]))

                self.group_index.append([len(self.rsi_list) - 1])
                self.discontinuous.append(0)
                self.continuous.append(1)
                self.extreme_price = price
                self.extreme_prices.append(price)
                self.extreme_prices_idx.append(len(self.rsi_list) - 1)
                self.extreme_rsi = rsi
                self.inner_divergence.append(False)
                
            self.current_trend = -1
            self.strength -= 1
        
        # 记录当前段的极值
        if self.current_trend == -1:
            if self.extreme_price >= price:
                self.extreme_price = price
                self.extreme_prices[-1] = price
                self.extreme_prices_idx[-1] = len(self.rsi_list) - 1
            if self.extreme_rsi > rsi:
                self.extreme_rsi = rsi
            if self.extreme_price == price and self.extreme_rsi < rsi: # 价格创新低，但是rsi没有创新低，说明是背离
                self.inner_divergence[-1] = True
            elif self.extreme_price == price and self.extreme_rsi == rsi:
                self.inner_divergence[-1] = False
        elif self.current_trend == 1:
            if self.extreme_price <= price:
                self.extreme_price = price
                self.extreme_prices[-1] = price
                self.extreme_prices_idx[-1] = len(self.rsi_list) - 1
            if self.extreme_rsi < rsi:
                self.extreme_rsi = rsi
            if self.extreme_price == price and self.extreme_rsi > rsi: # 价格创新高，但是rsi没有创新高，说明是背离
                self.inner_divergence[-1] = True
            elif self.extreme_price == price and self.extreme_rsi == rsi:
                self.inner_divergence[-1] = False




    def current_trend_status(self):
        # 0 为无趋势，-1 为下跌，1 为上涨
        # current_trend = 0 if not self.group_index or not self.group_index[-1] else -1 if self.rsi_list[self.group_index[-1][0]] < self.bottom_threshold else 1  
        current_trend_count = 0 if not self.group_index else len(self.group_index[-1])
        current_index = self.group_index[-1][-1] if self.group_index and self.group_index[-1] else None
        is_strong = 1 if not self.group_index else len(self.group_index[0]) if len(self.group_index) < 2 else len(self.group_index[-1]) - len(self.group_index[-2])   # 当前趋势和上一段逆向趋势对比的强弱
        # is_divergenced = 0 if len(self.group_index) < 3 else len(self.group_index[-1]) - len(self.group_index[-3])    # 当前趋势和上一段同向趋势是否背离
        is_divergenced = 0 if not self.current_group else self.current_group[-1] - max(self.current_group)

        return self.current_trend, current_trend_count, current_index, is_strong, is_divergenced

    def is_rsi_in_consolidation(self, lower=30, upper=60, window_size=20, threshold=0.8):
        """
        判断 RSI 是否长期震荡
        - lower, upper: 震荡区间
        - window_size: 判断窗口大小
        - threshold: RSI 在区间内占比达到多少判定为震荡
        """
        if len(self.rsi_list) < window_size:
            return False  # 数据不足

        # 取最近 window_size 个 RSI 值
        window = self.rsi_list[-window_size:]
        count_in_range = sum(1 for rsi in window if lower <= rsi <= upper)

        # 判断是否大部分都在震荡区间
        ratio = count_in_range / window_size
        return ratio >= threshold

    def is_rsi_std_small(self, window_size=20, max_std=5):
        """
        判断 RSI 标准差是否很小
        - window_size: 最近多少个RSI点
        - max_std: 标准差小于这个值判定为震荡
        """
        if len(self.rsi_list) < window_size:
            return False

        window = self.rsi_list[-window_size:]
        std_dev = np.std(window)
        return std_dev <= max_std
    
    def estimate_price_change_from_prices_bisection(self, last_price, avg_gain, avg_loss, target_rsi, search_range=0.2, tol=0.01, max_iter=30):
        def rsi(gain, loss):
            rs = gain / loss if loss != 0 else float('inf')
            return 100 - 100 / (1 + rs)
        #########################################################################
        
        if not avg_gain and not avg_loss:
            return

        # 二分搜索区间（-20% 到 +20% 涨跌幅）
        low, high = -search_range, search_range
        best_pct = None
        closest_diff = float('inf')

        for _ in range(max_iter):
            mid = (low + high) / 2
            new_price = last_price * (1 + mid)
            delta = new_price - last_price

            new_gain = (avg_gain * (self.period - 1) + max(delta, 0)) / self.period
            new_loss = (avg_loss * (self.period - 1) + abs(min(delta, 0))) / self.period
            new_rsi = rsi(new_gain, new_loss)

            diff = new_rsi - target_rsi

            if abs(diff) < tol:
                best_pct = mid
                break

            # 记录最接近值
            if abs(diff) < closest_diff:
                closest_diff = abs(diff)
                best_pct = mid

            if diff > 0:
                high = mid
            else:
                low = mid

        # return {
        #     "needed_price_change_percent": round(best_pct * 100, 4),
        #     "target_price": round(last_price * (1 + best_pct), 4)
        # }
    
        return round(last_price * (1 + best_pct), 4)

    def estimate_price_from_rsi(self, last_price, avg_gain, avg_loss, target_rsi, search_range=0.2):
        if avg_gain is None or avg_loss is None:
            return None

        period = self.period
        k = period - 1

        if target_rsi <= 0 or target_rsi >= 100:
            return round(last_price, 4)

        rs = target_rsi / (100 - target_rsi)

        if avg_loss == 0:
            current_rsi = 100
        else:
            current_rsi = 100 - 100 / (1 + avg_gain / avg_loss)

        if target_rsi > current_rsi:
            if avg_loss == 0:
                return round(last_price, 4)
            delta = k * (rs * avg_loss - avg_gain)
        elif target_rsi < current_rsi:
            if avg_gain == 0:
                return round(last_price, 4)
            delta = -k * (avg_gain / rs - avg_loss)
        else:
            delta = 0

        pct = delta / last_price
        pct = max(-search_range, min(search_range, pct))

        return round(last_price * (1 + pct), 4)
        
    