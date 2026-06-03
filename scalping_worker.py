#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
scalping_worker.py — 장승02/03 4개 엔진 통합 스캘핑 워커 (Upbit)
"""
import time
from dataclasses import dataclass, field
from datetime import datetime

from PyQt5.QtCore import QThread, pyqtSignal

from jangseng02_score import ScoreEngine
from jangseng02_pattern import PatternEngine
from jangseng02_atr import ATRManager
from jangseng02_theme import ThemeEngine
from jangseng03_planner import StrategyPlanner
from jangseng02_market_monitor import MarketMonitor
from jangseng05_mcp_server import ExpertTwinMCP

@dataclass
class Position:
    market: str
    buy_price: float
    units: float
    invested: float
    buy_time: datetime
    highest: float = 0.0
    reason: str = ""
    pyramid_count: int = 0

    def profit_pct(self, price: float) -> float:
        if not self.buy_price:
            return 0.0
        # 수익률 계산 시 매수(0.05%) + 매도(0.05%) = 총 0.1% (0.001) 수수료를 차감하여 실질 수익률(Net Profit) 반환
        gross_profit = (price - self.buy_price) / self.buy_price
        return gross_profit - 0.001

def _in_window(now_str: str, windows) -> bool:
    for w in windows or []:
        parts = w.replace("24:00", "23:59").split("-")
        if len(parts) == 2 and parts[0] <= now_str <= parts[1]:
            return True
    return False

class ScalpingWorker(QThread):
    sig_log = pyqtSignal(str, str)          # level, message
    sig_scanner = pyqtSignal(list)          # scanner rows
    sig_positions = pyqtSignal(list)        # position rows
    sig_status = pyqtSignal(dict)           # summary status
    sig_trade = pyqtSignal(dict)            # trade event
    sig_engine_update = pyqtSignal(dict)    # For Jangseng02Widget updates

    def __init__(self, cfg, client, alert, db, ws_worker=None, parent=None):
        super().__init__(parent)
        self.cfg = cfg
        self.client = client
        self.alert = alert
        self.db = db
        self.ws_worker = ws_worker

        # 4 Engines + LLM Planner
        self.score_engine = ScoreEngine(cfg)
        self.pattern_engine = PatternEngine(cfg)
        self.atr_manager = ATRManager(cfg)
        self.theme_engine = ThemeEngine(cfg)
        self.llm_planner = StrategyPlanner(cfg)
        self.market_monitor = MarketMonitor(self.ws_worker, cfg)
        
        # 3. MCP Server (추상화 계층)
        self.mcp = ExpertTwinMCP(self.client, self.db, self.alert)

        self.refresh_sec = 0.5 # WebSocket 기반이므로 0.5초(또는 그 이하) 초고속 스캔
        self.momentum_lookback = cfg.get("scanner", "momentum_lookback_sec", default=60)
        self.min_change_rate = cfg.get("scanner", "min_change_rate", default=0.005)
        self.min_trade_price = cfg.get("scanner", "min_trade_price_24h", default=5.0e9)
        self.top_candidates = cfg.get("scanner", "top_candidates", default=5)

        self.gh_enabled = cfg.get("golden_hour", "enabled", default=True)
        self.gh_windows = cfg.get("golden_hour", "windows", default=[])

        self.per_trade_krw = cfg.get("risk", "per_trade_krw", default=100000)
        self.max_concurrent = cfg.get("risk", "max_concurrent", default=3)

        self.paper = cfg.paper
        self.balance = float(cfg.get("mode", "initial_balance", default=1000000))
        self.initial_balance = self.balance
        self.max_total = float(cfg.get("mode", "max_total_investment", default=1000000))
        self.positions: dict[str, Position] = {}
        self.cooldowns: dict[str, float] = {}

        self.total_trades = 0
        self.wins = 0
        self.losses = 0
        self.realized_pnl = 0.0

        self._mom_hist: dict[str, list] = {}
        self._universe: list[str] = []
        self._running = False
        self._last_health = 0
        self._last_llm_call = 0
        self._suspend_trading = False

    def log(self, message: str, level: str = "INFO"):
        self.sig_log.emit(level, message)
        try:
            self.db.log_event(level, message)
        except Exception:
            pass

    def stop(self):
        self._running = False
        if self.ws_worker:
            self.ws_worker.stop()
        if hasattr(self, 'market_monitor') and self.market_monitor:
            self.market_monitor.stop()

    def _resolve_universe(self):
        watch = self.cfg.get("universe", "watch_markets") or []
        exclude = set(self.cfg.get("universe", "exclude") or [])
        if watch:
            self._universe = [m for m in watch if m not in exclude]
            return
        markets = self.client.get_krw_markets()
        tickers = self.client.get_tickers(markets)
        ranked = sorted(tickers.values(), key=lambda t: t.get("acc_trade_price_24h", 0), reverse=True)
        top_n = self.cfg.get("universe", "auto_top_n", default=25)
        self._universe = [t["market"] for t in ranked if t["market"] not in exclude][:top_n]

    def _golden_hour(self) -> bool:
        if not self.gh_enabled:
            return False
        return _in_window(datetime.now().strftime("%H:%M"), self.gh_windows)

    def _scan(self) -> list:
        if self.ws_worker:
            tickers = self.ws_worker.get_tickers(self._universe)
        else:
            tickers = self.client.get_tickers(self._universe)
            
        now = time.time()
        
        # 1. Update Theme Engine
        theme_info = self.theme_engine.analyze_themes(tickers)
        
        rows = []
        for mk, t in tickers.items():
            price = float(t.get("trade_price", 0) or 0)
            change = float(t.get("signed_change_rate", 0) or 0)
            
            # 단기 모멘텀
            hist = self._mom_hist.setdefault(mk, [])
            hist.append((now, price))
            cutoff = now - self.momentum_lookback
            while hist and hist[0][0] < cutoff:
                hist.pop(0)
            mom = 0.0
            if len(hist) >= 2 and hist[0][1] > 0:
                mom = (price - hist[0][1]) / hist[0][1]

            # Score Engine 평가 (Orderbook 없이 우선 티커만 사용, 필요시 확장)
            score_res = self.score_engine.evaluate(mk, t)
            
            # Theme 가중치 반영
            theme_weight = self.theme_engine.get_weight(mk)
            final_score = score_res["score"] * theme_weight
            
            rows.append({
                "market": mk, "price": price, "change": change,
                "momentum": mom, "trade_price_24h": float(t.get("acc_trade_price_24h", 0) or 0),
                "scan_score": final_score, "held": mk in self.positions,
                "signal": score_res["signal"]
            })

        rows.sort(key=lambda r: r["scan_score"], reverse=True)
        self.sig_scanner.emit(rows[:30])
        
        # Emit theme info to widget
        self.sig_engine_update.emit({
            "type": "theme",
            "best_sector": theme_info["best_sector"],
            "best_rate": theme_info["best_sector_rate"],
            "perf": theme_info["sector_performance"]
        })
        
        return rows

    def _confirm_and_buy(self, row_info: dict):
        is_dang, dang_reason = self.market_monitor.is_danger()
        if is_dang:
            return False
            
        market = row_info["market"]
        
        # 쿨다운 체크
        if market in self.cooldowns:
            if time.time() < self.cooldowns[market]:
                return False
            else:
                del self.cooldowns[market]
                
        # Pattern Engine 체크 (RSI/VWAP 계산을 위해 60봉 호출)
        df = self.client.get_ohlcv(market, count=60)
        pat = self.pattern_engine.analyze(market, df)
        
        # 호가창 벽 허물기(Wall Eater) 틱 체크
        if self.ws_worker:
            ticks = self.ws_worker.get_ticks(market, count=50)
        else:
            ticks = self.client.get_ticks(market, count=50)
            
        tick_pat = self.pattern_engine.analyze_ticks(ticks)
        
        if pat["signal"] == "DANGER":
            self.sig_engine_update.emit({"type": "pattern", "msg": f"[{market}] 위험 감지: {pat['reason']}"})
            return False
            
        # 단순히 스코어가 높거나(BUY_SIGNAL), 캔들 패턴이 PATTERN_BUY이거나, Wall Eater일 때 진입
        if row_info["signal"] != "BUY_SIGNAL" and pat["signal"] != "PATTERN_BUY" and tick_pat["signal"] != "PATTERN_BUY":
            return False
            
        final_reason = "Score"
        if tick_pat["signal"] == "PATTERN_BUY":
            final_reason = tick_pat["reason"]
            self.sig_engine_update.emit({"type": "pattern", "msg": f"[{market}] {final_reason}"})
        elif pat["signal"] == "PATTERN_BUY":
            final_reason = pat["reason"]
            self.sig_engine_update.emit({"type": "pattern", "msg": f"[{market}] 진입패턴: {final_reason}"})

        price = row_info["price"]
        invest = min(self.per_trade_krw, self.balance, self.max_total - sum(p.invested for p in self.positions.values()))
        if invest < self.client.min_order_krw:
            return False

        try:
            # MCP 도구를 통한 자율 매수 실행 (Event-driven)
            res = self.mcp.execute_tool("buy_market", {
                "market": market, 
                "invest_krw": invest, 
                "price": price
            })
            if "error" in res:
                raise Exception(res["error"])
        except Exception as e:
            self.log(f"❌ {market} 매수 실패 (MCP Error): {e}", "ERROR")
            return False

        units = res.get("quantity", invest / price * (1 - self.client.fee_rate))
        
        if market in self.positions:
            old_pos = self.positions[market]
            new_invest = old_pos.invested + invest
            new_units = old_pos.units + units
            new_buy_price = (old_pos.buy_price * old_pos.units + price * units) / new_units # 평단가
            
            old_pos.buy_price = new_buy_price
            old_pos.units = new_units
            old_pos.invested = new_invest
            old_pos.pyramid_count += 1
            old_pos.reason = f"불타기({old_pos.pyramid_count}차): {final_reason}"
            self.log(f"🔥 불타기 {market} @{price:,.4g} (새평단: {new_buy_price:,.4g})")
            self.alert.send(f"[🔥 불타기] {market}\n추가진입 {price:,.4g}원 | 새평단 {new_buy_price:,.4g}", "buy")
            self.sig_trade.emit({"side": "BUY", "market": market, "price": price})
        else:
            pos = Position(market=market, buy_price=price, units=units, invested=invest,
                           buy_time=datetime.now(), highest=price, reason=final_reason)
            self.positions[market] = pos
            self.log(f"🟢 G 매수 {market} @{price:,.4g} ({pos.reason})")
            self.alert.send(f"[G 매수] {market}\n진입 {price:,.4g}원 | 사유: {pos.reason}", "buy")
            self.sig_trade.emit({"side": "BUY", "market": market, "price": price})
            
        if self.paper:
            self.balance -= invest

        return True

    def _check_exit(self, pos: Position, current_price: float):
        # ATR Manager가 손익절 판단
        exit_res = self.atr_manager.check_exit(pos.__dict__, current_price)
        
        if exit_res["action"] == "SELL":
            self.sig_engine_update.emit({"type": "atr", "msg": f"[{pos.market}] 청산 조건 도달: {exit_res['reason']}"})
            self._sell(pos, current_price, exit_res["reason"])
            
        # Update pos with highest price if changed
        pos.highest = pos.__dict__.get("max_price", pos.highest)

    def _sell(self, pos: Position, price: float, reason: str):
        try:
            qty = pos.units
            # MCP 도구를 통한 자율 매도 실행
            res = self.mcp.execute_tool("sell_market", {
                "market": pos.market,
                "qty": qty,
                "price": price
            })
            if "error" in res:
                raise Exception(res["error"])
        except Exception as e:
            self.log(f"❌ {pos.market} 매도 실패 (MCP Error): {e}", "ERROR")
            return
            
        profit = pos.profit_pct(price)
        
        # 손실 발생 시 QA 에이전트 연동을 위한 자동 RCA 기록 (MCP Tool 활용)
        if profit < 0:
            self.mcp.execute_tool("log_rca", {
                "market": pos.market,
                "message": f"손실 청산({profit:+.2%}). 사유: {reason}"
            })
            
        net = res.get("net_amount", qty * price * (1 - self.client.fee_rate))
        if self.paper:
            self.balance += net
        self.realized_pnl += (net - pos.invested) if self.paper else profit * pos.invested
        self.total_trades += 1
        if profit > 0:
            self.wins += 1
        else:
            self.losses += 1
            
        self.positions.pop(pos.market, None)
        
        # 매도 후 쿨다운 적용
        cd_mins = self.cfg.get("risk", "cooldown_minutes", default=10)
        self.cooldowns[pos.market] = time.time() + (cd_mins * 60)
        
        self.log(f"{'💰' if profit>0 else '🛑'} G 매도 {pos.market} @{price:,.4g} 수익{profit:+.2%} | {reason}")
        kind = "sell_profit" if profit > 0 else "sell_loss"
        self.alert.send(f"[G 매도] {pos.market}\n청산 {price:,.4g}원 | 수익 {profit:+.2%}\n사유 {reason}", kind)
        self.sig_trade.emit({"side": "SELL", "market": pos.market, "price": price, "profit": profit})

    def _call_llm_planner(self):
        # 5분(300초) 마다 LLM 플래너 호출
        now = time.time()
        if now - self._last_llm_call < 300:
            return
            
        self._last_llm_call = now
        
        market_summary = {
            "positions": len(self.positions),
            "unrealized_pnl_est": sum(p.profit_pct(p.highest) for p in self.positions.values()),
            "gh_active": self._golden_hour()
        }
        
        plan = self.llm_planner.get_plan(market_summary)
        if plan:
            # 설정 업데이트
            self.max_concurrent = plan.get("max_concurrent", self.max_concurrent)
            self._suspend_trading = plan.get("suspend_trading", False)
            self.theme_engine.update_weights(plan.get("sector_weights", {}))
            self.score_engine.update_thresholds(
                plan.get("buy_score_threshold", 80),
                plan.get("watch_score_threshold", 65)
            )
            
            # Emit to widget
            self.sig_engine_update.emit({
                "type": "llm",
                "plan": plan
            })

    def _emit_status(self, price_map):
        total_equity = self.balance + sum(p.units * price_map.get(m, p.buy_price) for m, p in self.positions.items())
        roi = (total_equity - self.initial_balance) / self.initial_balance if self.initial_balance else 0
        win_rate = self.wins / self.total_trades * 100 if self.total_trades else 0
        
        self.sig_status.emit({
            "mode": "모의투자" if self.paper else "실거래",
            "golden_hour": self._golden_hour(),
            "balance": self.balance, "equity": total_equity, "roi": roi,
            "daily_pnl": 0.0, "positions": len(self.positions),
            "trades": self.total_trades, "wins": self.wins, "losses": self.losses,
            "win_rate": win_rate, "unrealized": total_equity - self.balance - sum(p.invested for p in self.positions.values()) if self.paper else 0,
            "ws_connected": getattr(self.ws_worker, "_running", False) if self.ws_worker else False
        })
        
    def _emit_positions(self, price_map):
        rows = []
        for m, p in self.positions.items():
            cur = price_map.get(m, p.buy_price)
            rows.append({
                "market": m, "buy_price": p.buy_price, "cur_price": cur,
                "units": p.units, "invested": p.invested,
                "profit_pct": p.profit_pct(cur),
                "hold_min": (datetime.now() - p.buy_time).total_seconds() / 60,
                "reason": p.reason,
            })
        self.sig_positions.emit(rows)

    def run(self):
        self._running = True
        self._resolve_universe()
        self.log("🚀 장승02/03 업비트 스캘퍼 가동")
        
        if self.ws_worker:
            self.ws_worker.markets = self._universe
            self.ws_worker.start()
            self.log("📡 웹소켓(WS) 연결 초기화 중...")
            time.sleep(1) # WS 초기화 대기
            
        if hasattr(self, 'market_monitor') and self.market_monitor:
            self.market_monitor.sig_log.connect(self.sig_log.emit)
            self.market_monitor.start()
        
        # 시작 시 LLM 한번 호출
        self._call_llm_planner()

        while self._running:
            try:
                rows = self._scan()
                price_map = {r["market"]: r["price"] for r in rows}

                # 1) Exit checks
                for m in list(self.positions.keys()):
                    if not self._running: break
                    self._check_exit(self.positions[m], price_map.get(m, self.positions[m].buy_price))

                # 2) Entry & Pyramiding checks
                if not self._suspend_trading:
                    # 거래대금 및 등락률 컷
                    candidates = [r for r in rows if r["change"] >= self.min_change_rate and r["trade_price_24h"] >= self.min_trade_price]
                    
                    for r in candidates[:self.top_candidates]:
                        mk = r["market"]
                        # 실시간으로 현재 보유 여부 재확인 (이전 단계에서 매도되었을 수 있으므로)
                        is_held = mk in self.positions
                        can_enter = False
                        
                        if not is_held and len(self.positions) < self.max_concurrent:
                            can_enter = True
                        elif is_held:
                            pos = self.positions[mk]
                            allow_pyramid = self.cfg.get("risk", "pyramiding", default=True)
                            max_pyramid = self.cfg.get("risk", "max_pyramid_count", default=1)
                            if allow_pyramid and pos.pyramid_count < max_pyramid:
                                cur_price = price_map.get(mk, pos.buy_price)
                                # 1.0% 이상 수익 중일 때만 불타기(CIS) 허용
                                if pos.profit_pct(cur_price) >= 0.01:
                                    can_enter = True
                                    
                        if can_enter:
                            self._confirm_and_buy(r)

                # 3) UI Emit
                self._emit_positions(price_map)
                now = time.time()
                if now - self._last_health >= 1:
                    self._emit_status(price_map)
                    self._last_health = now

                # 4) LLM Planner Call (every 5 mins)
                self._call_llm_planner()

                time.sleep(self.refresh_sec)
            except Exception as e:
                self.log(f"❌ 루프 오류: {e}", "ERROR")
                time.sleep(5)

        self.log("🛑 스캘퍼 종료")
