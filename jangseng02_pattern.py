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
        
        # 1. 급락 패턴 감지 (3분 내 -3% 이상 하락 시 즉시 매수 금지)
        last_3 = df.tail(3)
        if len(last_3) == 3:
            drop = (last_3['close'].iloc[-1] - last_3['close'].iloc[0]) / last_3['close'].iloc[0] * 100
            if drop <= -3.0:
                return {"signal": "DANGER", "reason": f"Sudden drop: {drop:.2f}%"}

        # 2. CIS 순수 돌파 매매 (Breakout)
        # 이전 15분 동안의 최고가를 현재 양봉으로 뚫고 올라가는 순간 포착
        pump_window = df.iloc[:-5]
        consolidation_window = df.iloc[-5:]
        
        highest_price = pump_window['high'].max()
        current_price = df['close'].iloc[-1]
        
        # 돌파(Breakout) 조건: 현재가가 이전 고점을 돌파하고 양봉일 때
        if current_price >= highest_price and current_price > df['open'].iloc[-1]:
            return {"signal": "PATTERN_BUY", "reason": "New High Breakout (CIS)"}

        return {"signal": "NEUTRAL", "reason": "No clear pattern"}

    def analyze_ticks(self, ticks: list) -> dict:
        """
        최근 체결(ticks) 데이터를 분석하여 '호가창 벽 허물기(Wall-Eater)' 감지
        ticks: upbit_api.get_ticks() 결과 (최근 50개 등)
        """
        if not ticks:
            return {"signal": "NEUTRAL", "reason": "No tick data"}
            
        ask_volume = 0.0  # 시장가 매수 (ASK)
        bid_volume = 0.0  # 시장가 매도 (BID)
        
        for t in ticks:
            vol = t.get("trade_price", 0) * t.get("trade_volume", 0)
            if t.get("ask_bid") == "ASK":
                ask_volume += vol
            else:
                bid_volume += vol
                
        # 총 체결 대금 중 매수(ASK) 비중이 압도적인지 확인
        total_vol = ask_volume + bid_volume
        if total_vol > 0:
            ask_ratio = ask_volume / total_vol
            # 매수 비중이 65% 이상이고, 최근 체결 대금이 유의미할 때 (예: 500만 원 이상)
            if ask_ratio > 0.65 and ask_volume > 5_000_000:
                return {
                    "signal": "PATTERN_BUY", 
                    "reason": f"Wall Eater: 매수세 {ask_ratio*100:.0f}% ({ask_volume/10000:.0f}만 원)"
                }
                
        return {"signal": "NEUTRAL", "reason": "Normal Tick"}
