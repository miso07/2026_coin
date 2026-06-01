#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
jangseng03_planner.py
LLM (OpenAI/Claude) 코파일럿을 활용한 전략 파라미터 동적 조정기
"""
import json
import logging
import requests

class StrategyPlanner:
    def __init__(self, config):
        self.cfg = config
        self.api_key = self.cfg.get("llm", "api_key", default="")
        self.base_url = self.cfg.get("llm", "base_url", default="https://api.openai.com/v1")
        self.model = self.cfg.get("llm", "model", default="gpt-4o")
        
    def get_plan(self, market_summary: dict) -> dict:
        """
        시장 상태 요약을 받아 LLM에 전달하고, JSON 형태의 전략 파라미터를 반환받는다.
        """
        if not self.api_key:
            logging.warning("LLM API KEY가 없어 기본 플랜을 유지합니다.")
            return self._get_default_plan()
            
        system_prompt = """
당신은 암호화폐 스캘핑 트레이딩 봇의 리스크 매니저입니다.
현재 시장 상태가 주어지면, 리스크 파라미터를 JSON 형태로 반환하세요.
응답은 오직 순수한 JSON만 반환해야 합니다 (마크다운 백틱 제외).

형식:
{
  "risk_mode": "aggressive|neutral|conservative",
  "max_concurrent": 3,
  "buy_score_threshold": 80,
  "watch_score_threshold": 65,
  "sector_weights": {"대장": 1.0, "메이저": 1.0, "밈": 1.0, "AI": 1.0},
  "suspend_trading": false,
  "comments": "이유 설명"
}

규칙:
1. 비트코인 급락 등 시장이 위험하면 conservative 모드로 하고 suspend_trading=true를 고려하세요.
2. 특정 테마(예: 밈코인)가 핫하다면 해당 섹터 가중치를 1.2 등 초과로 올려주세요.
"""
        user_prompt = f"현재 시장 상태: {json.dumps(market_summary, ensure_ascii=False)}"
        
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json"
        }
        
        payload = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt}
            ],
            "temperature": 0.2
        }
        
        try:
            url = f"{self.base_url.rstrip('/')}"
            resp = requests.post(url, headers=headers, json=payload, timeout=10)
            resp.raise_for_status()
            
            data = resp.json()
            content = data["choices"][0]["message"]["content"].strip()
            
            # 마크다운 백틱 제거
            if content.startswith("```json"):
                content = content[7:-3]
            elif content.startswith("```"):
                content = content[3:-3]
                
            plan = json.loads(content)
            logging.info(f"LLM Planner Update: {plan.get('comments', '')}")
            return plan
            
        except Exception as e:
            logging.error(f"LLM Planner 오류: {e}")
            return self._get_default_plan()
            
    def _get_default_plan(self):
        return {
            "risk_mode": "neutral",
            "max_concurrent": self.cfg.get("risk", "max_concurrent", default=3),
            "buy_score_threshold": self.cfg.get("scoring", "entry_threshold", default=80),
            "watch_score_threshold": self.cfg.get("scoring", "watch_threshold", default=65),
            "sector_weights": {"대장": 1.0, "메이저": 1.0, "밈": 1.0, "AI": 1.0, "알트": 1.0},
            "suspend_trading": False,
            "comments": "Default Plan"
        }
