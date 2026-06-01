#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
╔══════════════════════════════════════════════════════════════════════╗
║   Upbit Golden Hour Scalper v1 — PyQt5 업비트 다중코인 스캘핑 모니터    ║
║   xrp_scalper_v3 / v300 전략을 GUI·다중코인·골든아워로 재구성          ║
╚══════════════════════════════════════════════════════════════════════╝

실행:  python main.py   (모의투자 기본)
"""
import sys
import os
import logging
from datetime import datetime

from PyQt5.QtCore import Qt, QTimer
from PyQt5.QtGui import QColor, QBrush, QFont
from PyQt5.QtWidgets import (
    QApplication, QMainWindow, QWidget, QTabWidget, QVBoxLayout, QHBoxLayout,
    QLabel, QPushButton, QTableWidget, QTableWidgetItem, QTextEdit, QHeaderView,
    QGridLayout, QGroupBox, QMessageBox, QAbstractItemView,
)

from config import Config
from alert_manager import AlertManager
from sqlite_manager import SQLiteManager
from upbit_api import UpbitClient, PYUPBIT_AVAILABLE
from scalping_worker import ScalpingWorker
from chart_popup import ChartPopup
from jangseng02_widget import Jangseng02Widget
from jangseng02_ws import UpbitWSWorker

RED = QColor("#d32f2f")
BLUE = QColor("#1565c0")
GREEN = QColor("#2e7d32")
GOLD = QColor("#f9a825")

def setup_logger():
    os.makedirs("logs", exist_ok=True)
    today = datetime.now().strftime("%Y%m%d")
    log_file = f"logs/scalping_bot_{today}.log"
    
    logger = logging.getLogger("Jangseng")
    logger.setLevel(logging.INFO)
    
    if not logger.handlers:
        file_handler = logging.FileHandler(log_file, encoding='utf-8')
        file_handler.setFormatter(logging.Formatter('%(asctime)s [%(levelname)s] %(message)s'))
        logger.addHandler(file_handler)
    return logger

sys_logger = setup_logger()

class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.cfg = Config("config.yaml")
        self.alert = AlertManager(self.cfg.tg_token, self.cfg.tg_chat_id,
                                  enabled=self.cfg.has_telegram())
        self.db = SQLiteManager(self.cfg.db_path)
        self.client = None
        self.worker = None
        self._charts = []

        self.setWindowTitle("Upbit Golden Hour Scalper v1 제미나이")
        self.resize(1180, 780)
        self._build_ui()
        self._refresh_clock()

        clock = QTimer(self)
        clock.timeout.connect(self._refresh_clock)
        clock.start(1000)

    # ──────────────────── UI 구성 ────────────────────
    def _build_ui(self):
        central = QWidget()
        self.setCentralWidget(central)
        root = QVBoxLayout(central)

        # 상단 컨트롤바
        bar = QHBoxLayout()
        self.lbl_clock = QLabel()
        self.lbl_clock.setStyleSheet("font-size:13px;font-weight:bold;")
        self.lbl_mode = QLabel()
        self.lbl_gh = QLabel("골든아워: -")
        self.lbl_gh.setStyleSheet("font-weight:bold;")
        self.btn_start = QPushButton("▶ 시작")
        self.btn_stop = QPushButton("■ 정지")
        self.btn_start.setStyleSheet("background:#2e7d32;color:white;font-weight:bold;padding:6px 16px;")
        self.btn_stop.setStyleSheet("background:#c62828;color:white;font-weight:bold;padding:6px 16px;")
        self.btn_stop.setEnabled(False)
        self.btn_start.clicked.connect(self.start_trading)
        self.btn_stop.clicked.connect(self.stop_trading)
        bar.addWidget(self.lbl_clock)
        bar.addSpacing(20)
        bar.addWidget(self.lbl_mode)
        bar.addSpacing(20)
        self.lbl_ws_status = QLabel("WS: 🔴 끊김")
        self.lbl_ws_status.setStyleSheet("font-weight:bold;color:#888;")
        bar.addWidget(self.lbl_ws_status)
        bar.addSpacing(20)
        self.lbl_global_status = QLabel("글로벌상태: -")
        self.lbl_global_status.setStyleSheet("font-weight:bold;color:#888;")
        bar.addWidget(self.lbl_global_status)
        bar.addSpacing(20)
        bar.addWidget(self.lbl_gh)
        bar.addStretch()
        bar.addWidget(self.btn_start)
        bar.addWidget(self.btn_stop)
        root.addLayout(bar)

        # 요약 패널
        root.addWidget(self._build_summary())

        # 탭
        self.tabs = QTabWidget()
        self.tabs.addTab(self._build_dashboard_tab(), "🚀 장승 통합 대시보드")
        self.tabs.addTab(self._build_scanner_tab(), "🔎 스캐너(대장탐색)")
        self.tabs.addTab(self._build_position_tab(), "💼 보유 포지션")
        self.tabs.addTab(self._build_log_tab(), "📜 로그")
        root.addWidget(self.tabs)

        self._apply_mode_label()

    def _build_summary(self):
        box = QGroupBox("실시간 요약")
        g = QGridLayout(box)
        self.sum_labels = {}
        fields = [
            ("equity", "평가자산"), ("roi", "누적수익률"), ("daily_pnl", "당일손익"),
            ("positions", "보유종목"), ("trades", "거래수"), ("win_rate", "승률"),
            ("unrealized", "평가손익"), ("balance", "현금"),
        ]
        for i, (key, name) in enumerate(fields):
            lab = QLabel(name)
            lab.setStyleSheet("color:#666;font-size:11px;")
            val = QLabel("-")
            val.setStyleSheet("font-size:15px;font-weight:bold;")
            g.addWidget(lab, 0, i)
            g.addWidget(val, 1, i)
            g.addWidget(val, 1, i)
            self.sum_labels[key] = val
        return box

    def _build_dashboard_tab(self):
        self.dashboard = Jangseng02Widget()
        return self.dashboard

    def _build_scanner_tab(self):
        w = QWidget()
        v = QVBoxLayout(w)
        info = QLabel("거래대금 상위 유니버스를 실시간 스캔해 '대장 후보'를 점수순으로 정렬합니다. "
                      "행 더블클릭 시 차트가 열립니다.")
        info.setStyleSheet("color:#555;")
        v.addWidget(info)
        self.scan_table = QTableWidget(0, 6)
        self.scan_table.setHorizontalHeaderLabels(
            ["마켓", "현재가", "전일대비", "단기모멘텀", "24h거래대금(억)", "스캔점수"])
        self.scan_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.scan_table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.scan_table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.scan_table.doubleClicked.connect(self._open_chart_from_scan)
        v.addWidget(self.scan_table)
        return w

    def _build_position_tab(self):
        w = QWidget()
        v = QVBoxLayout(w)
        bar = QHBoxLayout()
        bar.addStretch()
        btn = QPushButton("선택 종목 즉시 청산")
        btn.setStyleSheet("background:#ef6c00;color:white;font-weight:bold;padding:5px 12px;")
        btn.clicked.connect(self._liquidate_selected)
        bar.addWidget(btn)
        v.addLayout(bar)
        self.pos_table = QTableWidget(0, 7)
        self.pos_table.setHorizontalHeaderLabels(
            ["마켓", "매수가", "현재가", "수량", "투자금", "수익률", "보유(분)"])
        self.pos_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.pos_table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.pos_table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.pos_table.doubleClicked.connect(self._open_chart_from_pos)
        v.addWidget(self.pos_table)
        return w

    def _build_log_tab(self):
        w = QWidget()
        v = QVBoxLayout(w)
        self.log_view = QTextEdit()
        self.log_view.setReadOnly(True)
        self.log_view.setFont(QFont("Consolas", 9))
        v.addWidget(self.log_view)
        return w

    def _apply_mode_label(self):
        if self.cfg.paper:
            self.lbl_mode.setText("● 모의투자")
            self.lbl_mode.setStyleSheet("color:#1565c0;font-weight:bold;")
        else:
            self.lbl_mode.setText("● 실거래")
            self.lbl_mode.setStyleSheet("color:#c62828;font-weight:bold;")

    def _refresh_clock(self):
        self.lbl_clock.setText("🕐 " + datetime.now().strftime("%Y-%m-%d %H:%M:%S"))

    # ──────────────────── 매매 제어 ────────────────────
    def start_trading(self):
        if self.worker and self.worker.isRunning():
            return
        if not self.cfg.paper:
            if not PYUPBIT_AVAILABLE:
                QMessageBox.critical(self, "오류", "실거래에는 pyupbit 설치가 필요합니다.\npip install pyupbit")
                return
            if not self.cfg.has_upbit_keys():
                QMessageBox.critical(self, "오류", ".env 에 UPBIT_ACCESS_KEY / UPBIT_SECRET_KEY 가 필요합니다.")
                return
            ok = QMessageBox.question(
                self, "실거래 확인",
                "⚠️ 실거래 모드입니다. 실제 자금으로 주문이 나갑니다.\n계속하시겠습니까?",
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
            if ok != QMessageBox.Yes:
                return
        try:
            self.client = UpbitClient(
                self.cfg.upbit_access, self.cfg.upbit_secret, paper=self.cfg.paper,
                fee_rate=self.cfg.get("exchange", "fee_rate", default=0.0005),
                min_order_krw=self.cfg.get("exchange", "min_order_krw", default=5000),
                logger=lambda m: self._append_log("INFO", m))
        except Exception as e:
            QMessageBox.critical(self, "초기화 실패", str(e))
            return

        self.ws_worker = UpbitWSWorker([])
        self.ws_worker.sig_status.connect(self._update_ws_status)
        self.ws_worker.sig_error.connect(lambda e: self._append_log("ERROR", e))

        self.worker = ScalpingWorker(self.cfg, self.client, self.alert, self.db, self.ws_worker)
        self.worker.sig_log.connect(self._append_log)
        self.worker.sig_scanner.connect(self._update_scanner)
        self.worker.sig_positions.connect(self._update_positions)
        self.worker.sig_status.connect(self._update_status)
        self.worker.sig_engine_update.connect(self._update_engines)
        self.worker.market_monitor.sig_market_status.connect(self._update_market_status)
        self.worker.start()
        self.btn_start.setEnabled(False)
        self.btn_stop.setEnabled(True)

    def stop_trading(self):
        if self.worker:
            self.worker.stop()
            self.worker.wait(8000)
        self.btn_start.setEnabled(True)
        self.btn_stop.setEnabled(False)

    # ──────────────────── 시그널 슬롯 ────────────────────
    def _append_log(self, level, message):
        color = {"ERROR": "#c62828", "WARN": "#ef6c00"}.get(level, "#222")
        ts = datetime.now().strftime("%H:%M:%S")
        self.log_view.append(f'<span style="color:#999">{ts}</span> '
                             f'<span style="color:{color}">{message}</span>')
                             
        # 파일 로그 남기기
        if level == "ERROR":
            sys_logger.error(message)
        elif level == "WARN":
            sys_logger.warning(message)
        else:
            sys_logger.info(message)

    def _update_ws_status(self, is_connected):
        if is_connected:
            self.lbl_ws_status.setText("WS: 🟢 연결됨")
            self.lbl_ws_status.setStyleSheet("font-weight:bold;color:#2e7d32;")
        else:
            self.lbl_ws_status.setText("WS: 🔴 끊김")
            self.lbl_ws_status.setStyleSheet("font-weight:bold;color:#888;")

    def _update_market_status(self, status):
        kp = status.get("kimchi_premium", 0.0)
        danger = status.get("danger", False)
        reason = status.get("danger_reason", "")
        
        if danger:
            self.lbl_global_status.setText(f"🚨 위험 ({reason}) | 김프: {kp:.2f}%")
            self.lbl_global_status.setStyleSheet("font-weight:bold;color:#c62828;")
        else:
            self.lbl_global_status.setText(f"🟢 정상 | 김프: {kp:.2f}%")
            self.lbl_global_status.setStyleSheet("font-weight:bold;color:#2e7d32;")

    def _update_scanner(self, rows):
        self.scan_table.setRowCount(len(rows))
        for i, r in enumerate(rows):
            vals = [
                r["market"],
                f'{r["price"]:,.4g}',
                f'{r["change"]*100:+.2f}%',
                f'{r["momentum"]*100:+.2f}%',
                f'{r["trade_price_24h"]/1e8:,.0f}',
                f'{r["scan_score"]:.2f}',
            ]
            for c, txt in enumerate(vals):
                it = QTableWidgetItem(txt)
                if c == 2:
                    it.setForeground(QBrush(RED if r["change"] >= 0 else BLUE))
                if c == 3:
                    it.setForeground(QBrush(RED if r["momentum"] >= 0 else BLUE))
                if r["held"]:
                    it.setBackground(QBrush(QColor("#fff8e1")))
                self.scan_table.setItem(i, c, it)

    def _update_positions(self, rows):
        self.pos_table.setRowCount(len(rows))
        for i, r in enumerate(rows):
            profit = r["profit_pct"]
            vals = [
                r["market"], f'{r["buy_price"]:,.4g}', f'{r["cur_price"]:,.4g}',
                f'{r["units"]:.4f}', f'{r["invested"]:,.0f}',
                f'{profit*100:+.2f}%', f'{r["hold_min"]:.1f}',
            ]
            for c, txt in enumerate(vals):
                it = QTableWidgetItem(txt)
                if c == 5:
                    it.setForeground(QBrush(RED if profit >= 0 else BLUE))
                    it.setFont(QFont("", -1, QFont.Bold))
                self.pos_table.setItem(i, c, it)

    def _update_status(self, s):
        self.sum_labels["equity"].setText(f'{s["equity"]:,.0f}원')
        roi = s["roi"]
        self.sum_labels["roi"].setText(f'{roi*100:+.2f}%')
        self.sum_labels["roi"].setStyleSheet(
            f'font-size:15px;font-weight:bold;color:{"#d32f2f" if roi>=0 else "#1565c0"};')
        dp = s["daily_pnl"]
        self.sum_labels["daily_pnl"].setText(f'{dp*100:+.2f}%')
        self.sum_labels["daily_pnl"].setStyleSheet(
            f'font-size:15px;font-weight:bold;color:{"#d32f2f" if dp>=0 else "#1565c0"};')
        self.sum_labels["positions"].setText(f'{s["positions"]} / {self.cfg.get("risk","max_concurrent",default=3)}')
        self.sum_labels["trades"].setText(f'{s["trades"]} (승{s["wins"]}/패{s["losses"]})')
        self.sum_labels["win_rate"].setText(f'{s["win_rate"]:.1f}%')
        un = s["unrealized"]
        self.sum_labels["unrealized"].setText(f'{un:,.0f}원')
        self.sum_labels["unrealized"].setStyleSheet(
            f'font-size:15px;font-weight:bold;color:{"#d32f2f" if un>=0 else "#1565c0"};')
        self.sum_labels["balance"].setText(f'{s["balance"]:,.0f}원')
        if s["golden_hour"]:
            self.lbl_gh.setText("골든아워: 🟡 ON")
            self.lbl_gh.setStyleSheet("font-weight:bold;color:#f9a825;")
        else:
            self.lbl_gh.setText("골든아워: OFF")
            self.lbl_gh.setStyleSheet("font-weight:bold;color:#888;")

    def _update_engines(self, data: dict):
        if data["type"] == "theme":
            self.dashboard.update_theme(data["best_sector"], data["best_rate"], data["perf"])
        elif data["type"] == "llm":
            self.dashboard.update_llm_plan(data["plan"])
        elif data["type"] == "pattern":
            self.dashboard.log_pattern(data["msg"])
        elif data["type"] == "atr":
            self.dashboard.log_atr(data["msg"])

    # ──────────────────── 차트 / 청산 ────────────────────
    def _open_chart(self, market):
        if not self.client:
            QMessageBox.information(self, "안내", "먼저 ▶ 시작을 눌러 클라이언트를 초기화하세요.")
            return
        popup = ChartPopup(market, self.client, self)
        popup.show()
        self._charts.append(popup)

    def _open_chart_from_scan(self):
        row = self.scan_table.currentRow()
        if row >= 0:
            self._open_chart(self.scan_table.item(row, 0).text())

    def _open_chart_from_pos(self):
        row = self.pos_table.currentRow()
        if row >= 0:
            self._open_chart(self.pos_table.item(row, 0).text())

    def _liquidate_selected(self):
        row = self.pos_table.currentRow()
        if row < 0 or not self.worker:
            return
        market = self.pos_table.item(row, 0).text()
        if QMessageBox.question(self, "청산 확인", f"{market} 포지션을 시장가 전량 청산할까요?",
                                QMessageBox.Yes | QMessageBox.No) != QMessageBox.Yes:
            return
        pos = self.worker.positions.get(market)
        if pos:
            price = self.client.get_price(market) or pos.buy_price
            self.worker._sell(pos, price, "수동 청산")

    def closeEvent(self, e):
        self.stop_trading()
        self.alert.stop()
        self.db.close()
        e.accept()


def main():
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    win = MainWindow()
    win.show()
    sys.exit(app.exec_())


if __name__ == "__main__":
    main()
