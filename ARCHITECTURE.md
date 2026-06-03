# ARCHITECTURE (Expert-Twin 2026_coin)

## 1. System Overview
본 프로젝트(2026_coin)는 구글 딥마인드 프레임워크(Antigravity)를 기반으로 동작하는 AI 주도(Multi-Agent) 암호화폐 스캘핑 봇입니다. 

## 2. Tech Stack & Execution
- **Core**: Python 3.9+, PyQt5 (Dashboard), pyupbit (Exchange API), websockets.
- **LLMOps**: LiteLLM / LangSmith (CoT, 토큰, 지연시간 추적 및 피드백 루프)
- **Multi-Agent & RAG**: ChromaDB/FAISS (과거 매매일지 Vector DB), 다중 서브에이전트 (Quant, Market Analyst, Expert-Twin Chief).
- **Tooling**: MCP (Model Context Protocol) 기반 커스텀 서버.
- **Execution**: `python main.py` (향후 Event-driven 구조로 전환)

## 2.1. Expert-Twin Architecture (To-Be)
1. **Multi-Agent Decision Pipeline**: 단일 StrategyPlanner에서 Quant, Market Analyst, Expert-Twin(Chief) 에이전트 3단 구조로 분리.
2. **RAG Knowledge Base**: 사용자의 26년차 매매 철학과 과거 일지를 벡터 DB화하여 판단 컨텍스트로 주입.
3. **MCP Event-driven Execution**: 거래소 API 및 DB 관리 기능을 MCP 도구화하여 에이전트가 능동적으로 호출하는 구조로 리팩토링.
1. **No Hallucination**: LLM API 호출 반환값은 항상 로컬에서 Hard-limit(예: 매수컷 70점 하한선)로 검증(Validation)해야 합니다.
2. **Modularity**: 새로운 알고리즘(VWAP, RSI 등)은 기존 코드에 직접 섞지 말고, 각각의 고유한 Signal(`PATTERN_VWAP_BOUNCE` 등)을 리턴하게 하여 `scalping_worker.py`에서 파싱하도록 분리합니다.
3. **Clarification Debt (CD)**: 모호한 지시가 내려올 경우 즉시 코드를 짜지 말고, `AGENTS.md`에 정의된 `@oma-pm` 혹은 유저에게 역으로 질문하여 의도를 명확히(Clarify) 합니다. 

## 4. Module Responsibilities
- `main.py` / `Jangseng02Widget`: GUI 및 시스템 엔트리.
- `scalping_worker.py`: 코어 스케줄러, 매수/매도 실행기. (수정 시 극도의 주의 필요)
- `jangseng02_*.py`: 각 역할별 엔진 (패턴, 점수, 테마, ATR 관리 등).
