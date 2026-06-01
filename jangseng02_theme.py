#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
jangseng02_theme.py
코인 테마/섹터 분석 (순환매 감지)
"""

class ThemeEngine:
    def __init__(self, config):
        self.cfg = config
        
        # 간단한 하드코딩 테마 맵핑 (실제로는 API나 웹 스크래핑으로 동적 구성 가능)
        self.sector_map = {
            "KRW-BTC": "대장",
            "KRW-ETH": "메이저",
            "KRW-SOL": "메이저",
            "KRW-XRP": "메이저",
            "KRW-DOGE": "밈",
            "KRW-SHIB": "밈",
            "KRW-PEPE": "밈",
            "KRW-WLD": "AI",
            "KRW-FET": "AI",
            "KRW-AGIX": "AI"
        }
        
        # LLM 플래너가 조정할 수 있는 섹터 가중치
        self.sector_weights = {
            "대장": 1.0,
            "메이저": 1.0,
            "밈": 1.0,
            "AI": 1.0,
            "알트": 1.0 # 분류 안된 나머지
        }

    def update_weights(self, weights: dict):
        for k, v in weights.items():
            if k in self.sector_weights:
                self.sector_weights[k] = v

    def get_sector(self, market: str) -> str:
        return self.sector_map.get(market, "알트")

    def get_weight(self, market: str) -> float:
        sector = self.get_sector(market)
        return self.sector_weights.get(sector, 1.0)
        
    def analyze_themes(self, tickers: dict) -> dict:
        """
        tickers: { "KRW-BTC": {"signed_change_rate": 0.05, ...}, ... }
        반환값: 섹터별 평균 등락률
        """
        sector_perf = {}
        sector_counts = {}
        
        for market, data in tickers.items():
            sector = self.get_sector(market)
            rate = data.get("signed_change_rate", 0.0)
            
            sector_perf[sector] = sector_perf.get(sector, 0.0) + rate
            sector_counts[sector] = sector_counts.get(sector, 0) + 1
            
        for sec in sector_perf:
            if sector_counts[sec] > 0:
                sector_perf[sec] /= sector_counts[sec]
                
        # 가장 강한 섹터 찾기
        best_sector = max(sector_perf.items(), key=lambda x: x[1], default=("None", 0))
        
        return {
            "sector_performance": sector_perf,
            "best_sector": best_sector[0],
            "best_sector_rate": best_sector[1]
        }
