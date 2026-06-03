#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
jangseng02_pattern.py
코인 전용 패턴 인식 엔진 (눌림목, 급등/급락, 거래량 소멸)
"""
import pandas as pd

class PatternEngine:
    def __init__(self, config):
        self.cfg = config
        self.lookback = 15 # 1분봉 15개

    def analyze(self, market: str, ohlcv: pd.DataFrame) -> dict:
        """
        ohlcv: 1분봉 DataFrame (최소 15봉 이상)
        반환값: 매수/매도/관망 시그널 및 사유
        """
        if ohlcv is None or len(ohlcv) < self.lookback:
            return {"signal": "NEUTRAL", "reason": "Insufficient data"}
            
        df = ohlcv.tail(self.lookback).copy()
        current_price = df['close'].iloc[-1]
        
        # 1. 급락 패턴 감지 (3분 내 -3% 이상 하락 시 즉시 매수 금지)
        last_3 = df.tail(3)
        if len(last_3) == 3:
            drop = (last_3['close'].iloc[-1] - last_3['close'].iloc[0]) / last_3['close'].iloc[0] * 100
            if drop <= -3.0:
                return {"signal": "DANGER", "reason": f"Sudden drop: {drop:.2f}%"}

        # 2. 극단적 낙폭과대 V자 반등 (Extreme RSI Reversion)
        if len(ohlcv) >= 15:
            delta = ohlcv['close'].diff()
            gain = delta.where(delta > 0, 0).ewm(alpha=1/14, adjust=False).mean()
            loss = -delta.where(delta < 0, 0).ewm(alpha=1/14, adjust=False).mean()
            rs = gain / loss
            rsi = 100 - (100 / (1 + rs))
            current_rsi = rsi.iloc[-1]
            
            # RSI 25 미만(극과매도)이고, 양봉이거나 밑꼬리가 몸통보다 길 때
            if current_rsi < 25.0:
                body = abs(df['close'].iloc[-1] - df['open'].iloc[-1])
                tail = min(df['close'].iloc[-1], df['open'].iloc[-1]) - df['low'].iloc[-1]
                if df['close'].iloc[-1] > df['open'].iloc[-1] or tail > body * 1.5:
                    return {"signal": "PATTERN_BUY", "reason": f"RSI Reversion (RSI: {current_rsi:.1f})"}

        # (VWAP Bounce 로직 삭제: 하락장에서의 휩쏘 방지)

        # 4. Squeeze Momentum Indicator (by LazyBear) - CIS Breakout 대체
        if len(ohlcv) >= 20:
            sma20 = ohlcv['close'].rolling(20).mean()
            std20 = ohlcv['close'].rolling(20).std()
            
            # Bollinger Bands
            bb_upper = sma20 + 2.0 * std20
            bb_lower = sma20 - 2.0 * std20
            
            # Keltner Channels
            tr = pd.concat([
                ohlcv['high'] - ohlcv['low'],
                (ohlcv['high'] - ohlcv['close'].shift()).abs(),
                (ohlcv['low'] - ohlcv['close'].shift()).abs()
            ], axis=1).max(axis=1)
            atr20 = tr.rolling(20).mean()
            kc_upper = sma20 + 1.5 * atr20
            kc_lower = sma20 - 1.5 * atr20
            
            # Squeeze On: BB is completely inside KC
            # Squeeze Off: BB expands outside KC (Breakout setup)
            sqz_on = (bb_lower > kc_lower) & (bb_upper < kc_upper)
            sqz_off = (bb_lower < kc_lower) & (bb_upper > kc_upper)
            
            # Momentum Histogram (Price vs Donchian Midline)
            highest_high = ohlcv['high'].rolling(20).max()
            lowest_low = ohlcv['low'].rolling(20).min()
            donchian_mid = (highest_high + lowest_low) / 2
            mom = ohlcv['close'] - (donchian_mid + sma20) / 2
            mom_smooth = mom.rolling(20).mean()
            
            # Breakout: 스퀴즈가 방금 풀렸고(off), 모멘텀이 양수이며 상승 중일 때
            if sqz_off.iloc[-1] and sqz_on.iloc[-2] and mom_smooth.iloc[-1] > 0 and mom_smooth.iloc[-1] > mom_smooth.iloc[-2]:
                return {"signal": "PATTERN_BUY", "reason": "Squeeze Momentum Breakout"}

        # (KNN Classifier 로직 삭제: 단기 30분 노이즈 과적합 방지)

        return {"signal": "NEUTRAL", "reason": "No clear pattern"}

    def analyze_ticks(self, ticks: list) -> dict:
        """
        틱 단위 분석은 노이즈가 너무 심하므로 현재 비활성화.
        대형 코인에서의 Wall Eater 오작동 방지.
        """
        return {"signal": "NEUTRAL", "reason": "Normal Tick"}
