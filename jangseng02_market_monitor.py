#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import time
import requests
from PyQt5.QtCore import QThread, pyqtSignal

class MarketMonitor(QThread):
    """
    김치 프리미엄 필터 & 글로벌 서킷브레이커를 백그라운드에서 감시하는 워커
    """
    sig_market_status = pyqtSignal(dict)  # UI 업데이트용 시그널
    sig_log = pyqtSignal(str, str)        # 로그용
    
    def __init__(self, ws_worker, config, parent=None):
        super().__init__(parent)
        self.ws_worker = ws_worker
        self.cfg = config
        self._running = False
        
        self.danger_flag = False
        self.danger_reason = ""
        self.danger_until = 0
        
        self.usd_krw = 1380.0  # 임시 고정 환율
        self.btc_hist = []     # (timestamp, price)
        self.kp_pct = 0.0
        self.last_binance_time = 0
        
    def is_danger(self) -> tuple[bool, str]:
        if time.time() < self.danger_until:
            return True, self.danger_reason
        self.danger_flag = False
        return False, ""
        
    def stop(self):
        self._running = False
        
    def run(self):
        self._running = True
        self.sig_log.emit("INFO", "🛡️ 마켓 모니터 가동 (김프/서킷 감시)")
        
        while self._running:
            now = time.time()
            try:
                # 1. 업비트 대장주(BTC) 가격 확인 (웹소켓 메모리 참조로 부하 없음)
                upbit_btc = 0
                if self.ws_worker:
                    tickers = self.ws_worker.get_tickers(["KRW-BTC"])
                    if "KRW-BTC" in tickers:
                        upbit_btc = tickers["KRW-BTC"].get("trade_price", 0)
                        
                if upbit_btc > 0:
                    self.btc_hist.append((now, upbit_btc))
                    
                    # 60초(1분) 이전 데이터 정리
                    while self.btc_hist and now - self.btc_hist[0][0] > 60:
                        self.btc_hist.pop(0)
                        
                    # 서킷브레이커 로직: 1분 내 -1.0% 이상 급락 시
                    if len(self.btc_hist) >= 2:
                        old_price = self.btc_hist[0][1]
                        drop = (upbit_btc - old_price) / old_price
                        if drop <= -0.01:
                            if not self.danger_flag:
                                self.danger_flag = True
                                self.danger_reason = f"대장주(BTC) 급락 감지! ({drop*100:.2f}%)"
                                self.sig_log.emit("WARN", f"🚨 {self.danger_reason} -> 전면 매수 중단(5분)")
                            self.danger_until = now + 300 # 5분 쿨다운
                            
                # 2. 바이낸스 가격 확인 (5초 주기로 API 호출)
                if now - self.last_binance_time >= 5:
                    self.last_binance_time = now
                    try:
                        res = requests.get("https://api.binance.com/api/v3/ticker/price?symbol=BTCUSDT", timeout=3)
                        if res.status_code == 200:
                            binance_btc = float(res.json()["price"])
                            if upbit_btc > 0 and binance_btc > 0:
                                global_btc_krw = binance_btc * self.usd_krw
                                self.kp_pct = (upbit_btc - global_btc_krw) / global_btc_krw * 100
                                
                                # 김프 버블 로직: 10% 이상일 때
                                if self.kp_pct > 10.0:
                                    if not self.danger_flag:
                                        self.danger_flag = True
                                        self.danger_reason = f"김프 과열 ({self.kp_pct:.2f}%)"
                                        self.sig_log.emit("WARN", f"🚨 {self.danger_reason} -> 매수 보수적 접근")
                                    self.danger_until = now + 300
                    except Exception:
                        pass # 바이낸스 API 실패 시 무시
                        
                # UI 업데이트 Emit (1초마다 갱신됨)
                is_dang, reason = self.is_danger()
                self.sig_market_status.emit({
                    "kimchi_premium": self.kp_pct,
                    "danger": is_dang,
                    "danger_reason": reason
                })
                
            except Exception as e:
                pass
                
            time.sleep(1.0)
