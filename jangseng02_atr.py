#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
jangseng02_atr.py
손절/익절 및 리스크 관리를 수행하는 ATR Manager
코인 시장의 극심한 변동성을 고려하여 타이트하게 작동합니다.
"""
import pandas as pd

class ATRManager:
    def __init__(self, config):
        self.cfg = config
        self.stop_loss_pct = self.cfg.get("exit", "stop_loss_max", default=-0.015) # -1.5%
        self.trailing_stop_pct = self.cfg.get("exit", "trailing_stop_pct", default=0.005) # 0.5%
        self.time_stop_seconds = 600 # 10분 유지
        self.time_stop_min_profit = -0.01 # 10분 뒤 -1.0% 이하로 물려있을 때만 타임스탑 컷 (휩쏘 버티기 강화)
        self.take_profit_1 = 0.02 # +2.0%
        self.take_profit_2 = 0.05 # +5.0%

    def calculate_atr(self, df: pd.DataFrame, period=14) -> float:
        if df is None or len(df) < period + 1:
            return 0.0
        
        high_low = df['high'] - df['low']
        high_close = (df['high'] - df['close'].shift()).abs()
        low_close = (df['low'] - df['close'].shift()).abs()
        
        ranges = pd.concat([high_low, high_close, low_close], axis=1)
        true_range = ranges.max(axis=1)
        atr = true_range.rolling(period).mean().iloc[-1]
        return atr

    def check_exit(self, position: dict, current_price: float, atr: float = 0.0) -> dict:
        """
        position: {"market": "KRW-BTC", "buy_price": 100000, "max_price": 105000, "buy_time": datetime}
        """
        import datetime
        buy_price = position["buy_price"]
        max_price = position.get("max_price", buy_price)
        buy_time = position.get("buy_time")
        
        # 갱신
        if current_price > max_price:
            position["max_price"] = current_price
            max_price = current_price
            
        profit_pct = (current_price - buy_price) / buy_price
        
        # 1. 고정 손절 (예: -1.5%)
        if profit_pct <= self.stop_loss_pct:
            return {"action": "SELL", "reason": "Stop Loss"}
            
        # 2. 트레일링 스탑 (수익권에서 고점 대비 하락 시)
        # 1.5% 이상 수익이 났을 때만 트레일링 활성화 (좀 더 길게 먹기 위함)
        max_profit_pct = (max_price - buy_price) / buy_price
        if max_profit_pct >= 0.015:
            drawdown_from_peak = (max_price - current_price) / max_price
            if drawdown_from_peak >= self.trailing_stop_pct:
                return {"action": "SELL", "reason": "Trailing Stop"}
                
        # 3. 시간 컷 (Time Stop) - CIS 로직
        if buy_time:
            hold_sec = (datetime.datetime.now() - buy_time).total_seconds()
            if hold_sec >= self.time_stop_seconds and profit_pct < self.time_stop_min_profit:
                return {"action": "SELL", "reason": "Time Stop (모멘텀 부족)"}
                
        # 4. 2차 익절 도달
        if profit_pct >= self.take_profit_2:
            return {"action": "SELL", "reason": "Take Profit 2"}
            
        return {"action": "HOLD", "reason": ""}
