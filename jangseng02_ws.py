#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
jangseng02_ws.py
업비트 WebSocket 기반 초고속 실시간 데이터 캐시 (QThread)
"""
import json
import uuid
import asyncio
import websockets
import logging
import time
from PyQt5.QtCore import QThread, pyqtSignal

class UpbitWSWorker(QThread):
    sig_status = pyqtSignal(bool)   # 연결 상태 (True: 연결됨, False: 끊어짐)
    sig_error = pyqtSignal(str)     # 에러 메시지

    def __init__(self, markets: list, parent=None):
        super().__init__(parent)
        self.markets = markets
        self._running = False
        self._loop = None
        
        # 실시간 데이터 캐시 (dict는 Python GIL에 의해 기본적 읽기/쓰기 스레드 안전성 보장)
        self.ticker_cache = {}
        self.trade_cache = {}  # { "KRW-BTC": [체결1, 체결2, ...] }
        
        for m in self.markets:
            self.trade_cache[m] = []

    def get_ticker(self, market: str) -> dict:
        return self.ticker_cache.get(market, {})
        
    def get_tickers(self, markets: list) -> dict:
        return {m: self.ticker_cache.get(m, {}) for m in markets}

    def get_ticks(self, market: str, count: int = 50) -> list:
        # 최근 체결 내역 (최대 count개)
        ticks = self.trade_cache.get(market, [])
        return ticks[-count:] if ticks else []

    def stop(self):
        self._running = False
        if self._loop and self._loop.is_running():
            self._loop.call_soon_threadsafe(self._loop.stop)

    def run(self):
        if not self.markets:
            logging.warning("WSWorker: 감시할 마켓이 없습니다.")
            return

        self._running = True
        self._loop = asyncio.new_event_loop()
        asyncio.set_event_loop(self._loop)
        
        while self._running:
            try:
                self._loop.run_until_complete(self._connect_and_recv())
            except Exception as e:
                self.sig_error.emit(f"WS 오류: {e}")
                self.sig_status.emit(False)
                if self._running:
                    time.sleep(2)  # 재연결 전 대기
                
        self._loop.close()
        self.sig_status.emit(False)

    async def _connect_and_recv(self):
        uri = "wss://api.upbit.com/websocket/v1"
        async with websockets.connect(uri, ping_interval=60) as ws:
            self.sig_status.emit(True)
            
            # 구독 요청 생성
            subscribe_data = [
                {"ticket": str(uuid.uuid4())},
                {"type": "ticker", "codes": self.markets},
                {"type": "trade", "codes": self.markets},
                {"format": "SIMPLE"}
            ]
            await ws.send(json.dumps(subscribe_data))
            
            while self._running:
                data = await ws.recv()
                try:
                    res = json.loads(data)
                    ty = res.get("ty")
                    cd = res.get("cd")
                    
                    if ty == "ticker":
                        # REST API의 키명과 호환성 유지 (필요한 속성만 매핑)
                        self.ticker_cache[cd] = {
                            "market": cd,
                            "trade_price": res.get("tp", 0),
                            "signed_change_rate": res.get("scr", 0),
                            "acc_trade_price_24h": res.get("atp24h", 0),
                            "high_price": res.get("hp", 0),
                            "low_price": res.get("lp", 0),
                        }
                    elif ty == "trade":
                        # 체결 내역 저장 (최대 100건만 유지)
                        tick = {
                            "trade_price": res.get("tp", 0),
                            "trade_volume": res.get("tv", 0),
                            "ask_bid": res.get("ab", "") # ASK / BID
                        }
                        lst = self.trade_cache.get(cd, [])
                        lst.append(tick)
                        if len(lst) > 100:
                            lst.pop(0)
                        self.trade_cache[cd] = lst
                        
                except json.JSONDecodeError:
                    pass
