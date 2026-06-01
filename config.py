#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
config.py — .env + config.yaml 통합 설정 로더
"""
import os
from pathlib import Path

import yaml
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent


class Config:
    """config.yaml(전략) + .env(자격증명/오버라이드)를 통합한 전역 설정 객체."""

    def __init__(self, config_path: str = "config.yaml"):
        # .env 는 프로젝트 폴더 또는 상위 폴더(D:\2026_코인거래\.env) 모두 탐색
        for env_path in (BASE_DIR / ".env", BASE_DIR.parent / ".env"):
            if env_path.exists():
                load_dotenv(env_path)
                break
        else:
            load_dotenv()

        cfg_file = Path(config_path)
        if not cfg_file.is_absolute():
            cfg_file = BASE_DIR / cfg_file
        with open(cfg_file, "r", encoding="utf-8") as f:
            self.data = yaml.safe_load(f) or {}

        # ── .env 오버라이드 ──
        self.upbit_access = os.getenv("UPBIT_ACCESS_KEY", "")
        self.upbit_secret = os.getenv("UPBIT_SECRET_KEY", "")
        self.tg_token = os.getenv("TELEGRAM_BOT_TOKEN") or os.getenv("TEL_TOKEN") or ""
        self.tg_chat_id = os.getenv("TELEGRAM_CHAT_ID") or os.getenv("TEL_ID") or ""
        
        # ── LLM Config ──
        llm_api_key = os.getenv("LLM_API_KEY", "")
        llm_base_url = os.getenv("LLM_BASE_URL", "https://api.openai.com/v1")
        llm_model = os.getenv("LLM_MODEL", "gpt-4o")
        if llm_api_key:
            self.data.setdefault("llm", {})["api_key"] = llm_api_key
            self.data.setdefault("llm", {})["base_url"] = llm_base_url
            self.data.setdefault("llm", {})["model"] = llm_model

        # ── 모드/기타 오버라이드 ──
        env_paper = os.getenv("PAPER_TRADING")
        if env_paper is not None:
            self.data.setdefault("mode", {})["paper_trading"] = env_paper.lower() in ("1", "true", "yes")
            
        trade_amount = os.getenv("TRADE_AMOUNT")
        if trade_amount:
            try:
                self.data.setdefault("risk", {})["per_trade_krw"] = int(trade_amount)
            except ValueError:
                pass
        elif "per_trade_krw" not in self.data.get("risk", {}):
            self.data.setdefault("risk", {})["per_trade_krw"] = 50000

        env_telegram = os.getenv("TELEGRAM")
        self.telegram_enabled = env_telegram.lower() in ("1", "true", "yes") if env_telegram is not None else True

    # ── 편의 접근자 ──
    def get(self, *keys, default=None):
        node = self.data
        for k in keys:
            if not isinstance(node, dict) or k not in node:
                return default
            node = node[k]
        return node

    @property
    def paper(self) -> bool:
        return bool(self.get("mode", "paper_trading", default=True))

    @property
    def db_path(self) -> str:
        p = self.get("logging", "db_path", default="logs/upbit_scalper.db")
        path = Path(p)
        if not path.is_absolute():
            path = BASE_DIR / path
        path.parent.mkdir(parents=True, exist_ok=True)
        return str(path)

    def has_telegram(self) -> bool:
        return self.telegram_enabled and bool(self.tg_token and self.tg_chat_id)

    def has_upbit_keys(self) -> bool:
        return bool(self.upbit_access and self.upbit_secret)
