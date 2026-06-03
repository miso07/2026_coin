#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
jangseng02_score.py
Upbit 시장 특화 스코어 엔진
- 24h 거래대금 
- 단기 모멘텀 (등락률)
- 시간대별 가중치 (09시 경마장 등)
- 호가잔량비 / 체결강도 (주문서 데이터 활용)
"""
import math

class ScoreEngine:
    def __init__(self, config):
        self.cfg = config
        self.buy_threshold = self.cfg.get("scoring", "entry_threshold", default=85)
        self.watch_threshold = self.cfg.get("scoring", "watch_threshold", default=65)

    def evaluate(self, market: str, ticker_data: dict, orderbook_data: dict = None) -> dict:
        """
        ticker_data: pyupbit /ticker API 결과
        orderbook_data: pyupbit /orderbook API 결과 (optional)
        """
        if not ticker_data:
            return {"score": 0, "signal": "SKIP"}
            
        score = 0.0
        
        # 1. 24h 거래대금 (유동성) - 최대 30점
        trade_price_24h = ticker_data.get("acc_trade_price_24h", 0)
        # 예: 500억 이상 만점
        liquidity_score = min(30.0, (trade_price_24h / 50_000_000_000) * 30.0)
        score += liquidity_score

        # 2. 전일대비 등락률 (모멘텀) - 최대 30점
        change_rate = ticker_data.get("signed_change_rate", 0.0) * 100
        momentum_score = 0
        if change_rate > 0:
            momentum_score = min(30.0, change_rate * 2) # 15% 상승 시 만점
        score += momentum_score

        # 3. 호가 불균형 (Orderbook Imbalance) - 최대 20점
        obi_score = 10.0 # 기본 중간값
        if orderbook_data:
            total_ask = orderbook_data.get("total_ask_size", 1)
            total_bid = orderbook_data.get("total_bid_size", 1)
            # 매수 잔량이 압도적으로 많은 것이 코인에서는 종종 허매수일 수 있으나,
            # 단기 체결강도가 강할 때 유효함.
            obi = (total_bid - total_ask) / (total_bid + total_ask)
            # obi가 0(균형)이면 10점, 1(매수만)이면 20점
            obi_score = 10.0 + (obi * 10.0)
        score += obi_score
        
        # 4. 당일 고가 대비 현재가 (눌림/돌파) - 최대 20점
        high_price = ticker_data.get("high_price", 1)
        cur_price = ticker_data.get("trade_price", 1)
        if high_price > 0:
            drawdown = (cur_price - high_price) / high_price * 100
            # 당일 고가 돌파 직전(-2% ~ 0%)일때 가점
            if -3.0 <= drawdown <= 0:
                score += 20.0 - abs(drawdown) * 5
            elif drawdown < -3.0:
                score += max(0, 10.0 - abs(drawdown)) # 깊은 눌림목
                
        # 최종 점수 스케일링
        score = min(100.0, max(0.0, score))
        
        signal = "SKIP"
        if score >= self.buy_threshold:
            signal = "BUY_SIGNAL"
        elif score >= self.watch_threshold:
            signal = "WATCH"
            
        return {
            "score": score,
            "signal": signal,
            "details": {
                "liquidity": liquidity_score,
                "momentum": momentum_score,
                "obi": obi_score,
                "change_rate": change_rate,
                "trade_price_24h": trade_price_24h
            }
        }

    def update_thresholds(self, buy_th: float, watch_th: float):
        # LLM이 0.7과 같이 백분율로 응답하는 환각(Hallucination) 방어
        if buy_th < 10:
            buy_th *= 100
        if watch_th < 10:
            watch_th *= 100
            
        # 매수컷 하한선 85점 강제 (무지성 매수 방지)
        self.buy_threshold = max(85.0, float(buy_th))
        self.watch_threshold = float(watch_th)
