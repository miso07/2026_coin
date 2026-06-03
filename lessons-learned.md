# Lessons Learned (RCA & Knowledge Base)

이 문서는 에이전트(메인 개발자 및 QA)가 버그를 수정하거나 실수를 했을 때, 동일한 실수를 반복하지 않도록 RCA(Root Cause Analysis)를 기록하는 공간입니다.

## 1. LLM Hallucination on Score Thresholds
- **Date**: 2026-06-01
- **Issue**: LLM Planner가 `buy_score_threshold`를 80점이 아닌 백분율(0.7)로 반환하여, 100점 만점 엔진에서 거의 모든 코인이 0.7점을 초과하여 무지성 매수(하루 100번 이상)되는 참사 발생.
- **Root Cause**: LLM 프롬프트에 형식(80)을 지정했으나, LLM이 임의로 스케일을 변환함. 추가적인 Validation Layer가 없었음.
- **Resolution**: `jangseng02_score.py` 내에 `if buy_th < 10: buy_th *= 100` 및 하한선(`max(70.0, buy_th)`)을 강제하는 하드코딩 필터(Hard-limit) 추가.
- **CD Score Penalty**: 5점 (예외 처리를 누락한 설계 부채).

## 2. No Cooldown Loop
- **Date**: 2026-06-01
- **Issue**: Time Stop(3분 컷) 이후 팔리자마자 바로 똑같은 종목을 다시 사는 무한 굴레 발생.
- **Root Cause**: `scalping_worker.py`에 종목별 쿨다운(휴식) 상태를 추적하는 딕셔너리가 없었음.
- **Resolution**: `self.cooldowns` 변수를 추가하여, 한 번 팔린 종목은 10분(`cooldown_minutes: 10`) 동안 `_confirm_and_buy`에서 필터링되도록 수정.

## 3. High Win-Rate Algorithms vs Breakouts
- **Date**: 2026-06-02
- **Issue**: 휩쏘 장세에서 CIS 순수 돌파 매매의 승률이 급감하여 멘탈 붕괴 우려.
- **Resolution**: VWAP 지지 반등 및 극한의 RSI(25 이하) 과매도 반등(Mean Reversion) 알고리즘을 패턴 엔진에 추가하여 승률(Win-rate) 극대화 도모.
