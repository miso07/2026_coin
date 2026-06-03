#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
jangseng05_mcp_server.py
Expert-Twin MCP (Model Context Protocol) 커스텀 인터페이스
에이전트가 로컬 시스템(거래소 API, DB, 알림)과 상호작용할 수 있도록 Tool 등록 및 실행을 담당합니다.
"""
import logging

class ExpertTwinMCP:
    def __init__(self, client, db, alert):
        self.client = client
        self.db = db
        self.alert = alert
        
        self.tools = [
            {
                "name": "get_ohlcv",
                "description": "최근 캔들 데이터를 조회합니다.",
                "parameters": {"market": "string", "count": "integer"}
            },
            {
                "name": "buy_market",
                "description": "지정된 금액만큼 시장가 매수를 진행합니다.",
                "parameters": {"market": "string", "invest_krw": "number", "price": "number"}
            },
            {
                "name": "sell_market",
                "description": "보유 수량을 전량 시장가 매도합니다.",
                "parameters": {"market": "string", "qty": "number", "price": "number"}
            },
            {
                "name": "log_rca",
                "description": "손실 발생 시 RCA(근본원인분석)를 DB에 기록합니다.",
                "parameters": {"market": "string", "message": "string"}
            }
        ]

    def execute_tool(self, tool_name: str, params: dict):
        try:
            if tool_name == "get_ohlcv":
                return self.client.get_ohlcv(params["market"], params.get("count", 60))
                
            elif tool_name == "buy_market":
                res = self.client.buy_market(params["market"], params["invest_krw"], params["price"])
                self.alert.send(f"[MCP 에이전트 매수] {params['market']} / {params['invest_krw']}원", "buy")
                return res
                
            elif tool_name == "sell_market":
                res = self.client.sell_market(params["market"], params["qty"], params["price"])
                self.alert.send(f"[MCP 에이전트 매도] {params['market']}", "sell")
                return res
                
            elif tool_name == "log_rca":
                self.db.log_event("RCA", f"[{params['market']}] {params['message']}")
                return {"status": "success"}
                
            else:
                return {"error": f"Unknown tool: {tool_name}"}
                
        except Exception as e:
            logging.error(f"[MCP Server Error] {tool_name} 실행 실패: {e}")
            return {"error": str(e)}

    def get_registered_tools(self):
        return self.tools
