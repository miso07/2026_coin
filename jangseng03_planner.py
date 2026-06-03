#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
jangseng03_planner.py
LLM (OpenAI/Claude) 코파일럿을 활용한 전략 파라미터 동적 조정기
"""
import json
import logging
import time
import os
import requests
import concurrent.futures
from jangseng04_rag import ExpertTwinRAG

class StrategyPlanner:
    def __init__(self, config):
        self.cfg = config
        self.api_key = self.cfg.get("llm", "api_key", default="")
        self.base_url = self.cfg.get("llm", "base_url", default="https://api.openai.com/v1")
        self.model = self.cfg.get("llm", "model", default="gpt-4o")
        if self.api_key:
            os.environ["OPENAI_API_KEY"] = self.api_key
            
        try:
            self.rag = ExpertTwinRAG()
            # 초기 문서 로드 (DB가 비어있을 경우)
            if not self.rag.documents:
                self.rag.load_markdown_file("lessons-learned.md")
                self.rag.load_markdown_file("ARCHITECTURE.md")
        except Exception as e:
            logging.error(f"RAG 초기화 실패: {e}")
            self.rag = None
        
    def get_plan(self, market_summary: dict) -> dict:
        """
        시장 상태 요약을 받아 LLM에 전달하고, JSON 형태의 전략 파라미터를 반환받는다.
        """
        if not self.api_key:
            logging.warning("LLM API KEY가 없어 기본 플랜을 유지합니다.")
            return self._get_default_plan()
            
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json"
        }
        
        # 1. Fetch Market Macro Data (Fear & Greed)
        fng_str = "Unknown"
        try:
            r = requests.get("https://api.alternative.me/fng/?limit=1", timeout=3)
            fng_data = r.json()
            fng_str = fng_data["data"][0]["value_classification"] + f" ({fng_data['data'][0]['value']})"
        except:
            pass

        # Sub-agent caller function
        def _call_subagent(prompt):
            payload = {
                "model": "gpt-3.5-turbo" if "gpt-4" in self.model else self.model, # 빠르고 싼 모델 사용
                "messages": [{"role": "user", "content": prompt}],
                "temperature": 0.2
            }
            try:
                url = f"{self.base_url.rstrip('/')}/chat/completions"
                resp = requests.post(url, headers=headers, json=payload, timeout=10)
                return resp.json()["choices"][0]["message"]["content"].strip()
            except Exception as e:
                return f"분석 에러: {e}"

        start_time = time.time()

        # 2. Parallel Sub-agents Execution (Quant & Market Analyst)
        quant_prompt = f"당신은 Quant Agent입니다. 현재 시장 상태(포지션, 미실현손익 등)를 분석하여 기술적 리스크(High/Medium/Low)와 의견을 1-2줄로 요약하세요.\n상태: {json.dumps(market_summary, ensure_ascii=False)}"
        analyst_prompt = f"당신은 Market Analyst입니다. 거시 지표(Fear & Greed: {fng_str})를 바탕으로 시장 투심을 분석하고 의견을 1-2줄로 요약하세요."
        
        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as executor:
            future_quant = executor.submit(_call_subagent, quant_prompt)
            future_analyst = executor.submit(_call_subagent, analyst_prompt)
            quant_report = future_quant.result()
            analyst_report = future_analyst.result()
            
        # 3. Chief Agent (Expert-Twin) RAG & Decision
        rag_context = ""
        if getattr(self, "rag", None):
            query = f"Quant: {quant_report} / Analyst: {analyst_report}"
            rag_context = self.rag.retrieve_context(query)
            
        system_prompt = f"""
당신은 Expert-Twin(Chief) 에이전트입니다. 하위 에이전트들의 브리핑과 과거 매매 철학(RAG)을 종합하여 최종 리스크 파라미터를 JSON으로 반환하세요.
응답은 오직 순수한 JSON만 반환해야 합니다.

[RAG Context]
{rag_context}

[하위 에이전트 브리핑]
- Quant Agent: {quant_report}
- Market Analyst: {analyst_report}

형식:
{{
  "risk_mode": "aggressive|neutral|conservative",
  "max_concurrent": 3,
  "buy_score_threshold": 80,
  "watch_score_threshold": 65,
  "sector_weights": {{"대장": 1.0, "메이저": 1.0, "밈": 1.0, "AI": 1.0}},
  "suspend_trading": false,
  "comments": "이유 설명"
}}
"""
        user_prompt = "하위 에이전트 브리핑을 바탕으로 최종 결정을 내려주세요."
        
        payload = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt}
            ],
            "temperature": 0.2
        }
        
        try:
            url = f"{self.base_url.rstrip('/')}/chat/completions"
            resp = requests.post(url, headers=headers, json=payload, timeout=10)
            resp.raise_for_status()
            
            data = resp.json()
            content = data["choices"][0]["message"]["content"].strip()
            
            # LLMOps Logging
            latency = time.time() - start_time
            # Cost calc logic for simple tracking
            prompt_tokens = data.get("usage", {}).get("prompt_tokens", 0)
            completion_tokens = data.get("usage", {}).get("completion_tokens", 0)
            
            cost = 0.0
            if "gpt-4o" in self.model:
                cost = (prompt_tokens * 0.005 / 1000) + (completion_tokens * 0.015 / 1000)
            elif "gpt-3.5" in self.model:
                cost = (prompt_tokens * 0.0005 / 1000) + (completion_tokens * 0.0015 / 1000)
                
            logging.info(f"[LLMOps] Model: {self.model} | Latency: {latency:.2f}s | Tokens: {prompt_tokens}+{completion_tokens} | Cost: ${cost:.6f}")
            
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
