#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
jangseng02_widget.py
장승02/03 4개 엔진 통합 상태 대시보드 탭
"""
from PyQt5.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout, QGroupBox, QLabel, QTextEdit

class Jangseng02Widget(QWidget):
    def __init__(self):
        super().__init__()
        self._build_ui()

    def _build_ui(self):
        layout = QVBoxLayout(self)

        # 상단 (테마 및 LLM 플랜 요약)
        top_layout = QHBoxLayout()
        
        self.grp_theme = QGroupBox("Theme Engine (섹터 순환매)")
        theme_layout = QVBoxLayout()
        self.lbl_best_sector = QLabel("주도 테마: -")
        self.lbl_best_sector.setStyleSheet("font-weight: bold; color: #d32f2f;")
        self.txt_theme_perf = QTextEdit()
        self.txt_theme_perf.setReadOnly(True)
        self.txt_theme_perf.setMinimumHeight(200)
        theme_layout.addWidget(self.lbl_best_sector)
        theme_layout.addWidget(self.txt_theme_perf)
        self.grp_theme.setLayout(theme_layout)
        
        self.grp_llm = QGroupBox("LLM Planner (전략 플래너)")
        llm_layout = QVBoxLayout()
        self.lbl_risk_mode = QLabel("Risk Mode: -")
        self.lbl_risk_mode.setStyleSheet("font-weight: bold; color: #1565c0;")
        self.txt_llm_plan = QTextEdit()
        self.txt_llm_plan.setReadOnly(True)
        self.txt_llm_plan.setMinimumHeight(200)
        llm_layout.addWidget(self.lbl_risk_mode)
        llm_layout.addWidget(self.txt_llm_plan)
        self.grp_llm.setLayout(llm_layout)
        
        top_layout.addWidget(self.grp_theme)
        top_layout.addWidget(self.grp_llm)
        layout.addLayout(top_layout)
        
        # 하단 (최근 패턴 감지 및 주요 로그)
        bottom_layout = QHBoxLayout()
        
        self.grp_pattern = QGroupBox("Pattern Engine (눌림목/급락 감지)")
        pattern_layout = QVBoxLayout()
        self.txt_patterns = QTextEdit()
        self.txt_patterns.setReadOnly(True)
        pattern_layout.addWidget(self.txt_patterns)
        self.grp_pattern.setLayout(pattern_layout)
        
        self.grp_atr = QGroupBox("ATR Manager (동적 손익절)")
        atr_layout = QVBoxLayout()
        self.txt_atr = QTextEdit()
        self.txt_atr.setReadOnly(True)
        atr_layout.addWidget(self.txt_atr)
        self.grp_atr.setLayout(atr_layout)
        
        bottom_layout.addWidget(self.grp_pattern)
        bottom_layout.addWidget(self.grp_atr)
        layout.addLayout(bottom_layout)

    def update_theme(self, best_sector: str, best_rate: float, perf: dict):
        self.lbl_best_sector.setText(f"주도 테마: {best_sector} ({best_rate:+.2f}%)")
        lines = [f"{sec}: {rate:+.2f}%" for sec, rate in perf.items()]
        self.txt_theme_perf.setText("\n".join(lines))

    def update_llm_plan(self, plan: dict):
        mode = plan.get("risk_mode", "-")
        self.lbl_risk_mode.setText(f"Risk Mode: {mode}")
        
        comments = plan.get("comments", "")
        weights = str(plan.get("sector_weights", {}))
        txt = f"동시보유: {plan.get('max_concurrent', '-')}\n매수컷: {plan.get('buy_score_threshold', '-')}\n가중치: {weights}\n\n코멘트:\n{comments}"
        self.txt_llm_plan.setText(txt)

    def log_pattern(self, msg: str):
        self.txt_patterns.append(msg)
        
    def log_atr(self, msg: str):
        self.txt_atr.append(msg)
