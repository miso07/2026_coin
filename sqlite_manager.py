#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
sqlite_manager.py — 거래/로그 SQLite 저장 (스레드 안전)
"""
import sqlite3
import threading
from datetime import datetime


class SQLiteManager:
    def __init__(self, db_path: str):
        self.db_path = db_path
        self._lock = threading.Lock()
        self.conn = sqlite3.connect(db_path, check_same_thread=False)
        self._init_tables()

    def _init_tables(self):
        with self._lock:
            cur = self.conn.cursor()
            cur.execute("""
                CREATE TABLE IF NOT EXISTS trades(
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    ts TEXT, market TEXT, side TEXT, price REAL, quantity REAL,
                    krw_amount REAL, fee REAL, profit_pct REAL, reason TEXT, mode TEXT
                )""")
            cur.execute("""
                CREATE TABLE IF NOT EXISTS logs(
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    ts TEXT, level TEXT, message TEXT
                )""")
            self.conn.commit()

    def log_trade(self, market, side, price, quantity, krw_amount, fee,
                  profit_pct=0.0, reason="", mode="paper"):
        with self._lock:
            self.conn.execute(
                "INSERT INTO trades(ts,market,side,price,quantity,krw_amount,fee,profit_pct,reason,mode)"
                " VALUES(?,?,?,?,?,?,?,?,?,?)",
                (datetime.now().isoformat(timespec="seconds"), market, side, price,
                 quantity, krw_amount, fee, profit_pct, reason, mode))
            self.conn.commit()

    def log_event(self, level, message):
        with self._lock:
            self.conn.execute(
                "INSERT INTO logs(ts,level,message) VALUES(?,?,?)",
                (datetime.now().isoformat(timespec="seconds"), level, message))
            self.conn.commit()

    def recent_trades(self, limit=200):
        with self._lock:
            cur = self.conn.execute(
                "SELECT ts,market,side,price,quantity,krw_amount,profit_pct,reason"
                " FROM trades ORDER BY id DESC LIMIT ?", (limit,))
            return cur.fetchall()

    def close(self):
        with self._lock:
            self.conn.close()
