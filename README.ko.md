# SkillOrbit

[![CI](https://github.com/Yogi01X/SkillOrbit/actions/workflows/ci.yml/badge.svg)](https://github.com/Yogi01X/SkillOrbit/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/Yogi01X/SkillOrbit?color=16a34a)](https://github.com/Yogi01X/SkillOrbit/releases/latest)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](./LICENSE)

[English](./README.md) · [简体中文](./README.zh-CN.md) · [日本語](./README.ja.md) · **[한국어](./README.ko.md)** · [Français](./README.fr.md)

**[온라인 페이지 GitHub Pages](https://yogi01x.github.io/SkillOrbit/)** · [제출 요약](./SUBMISSION.md) · [평가 보고서](./docs/EVALUATION.md) · [알려진 제한 사항](./KNOWN-ISSUES.md)

![4계층 컨텍스트 아키텍처](./docs/assets/architecture.svg)

의존성 없는 크로스 에이전트 **Skill / Rule / MCP 거버넌스 CLI**: **`Audit(진단) → Plan(계획) → Pack(1→N 라우터 정리) → Dedupe(중복 정리) → Handoff(에이전트 간 리뷰 인계) → Rollback(SHA-256 복원)`**. **Antigravity / Codex CLI / Claude Code / DSH**를 지원합니다.

## `SkillOrbit`이 필요한 이유

| 문제 | 방치 시 발생하는 일 | `SkillOrbit`의 해결 방식 |
| :--- | :--- | :--- |
| **카탈로그 예산 잘림** | 150개 이상의 Skill이 컨텍스트 한도를 초과해 핵심 Skill이 조용히 누락됨. | 같은 `prefix-*` 묶음을 `skill-library/`로 옮기고 활성 폴더에는 `1 → N` 라우터 1개만 유지. |
| **무거운 플러그인 자원 점유** | 잘 쓰지 않는 대형 MCP(100+ 스키마)와 긴 규칙이 일상 도구를 밀어냄. | `plugin.json` + `config.json`을 읽기 전용으로 확인해 저빈도 플러그인을 Cold 후보로 표시. |
| **멀티 호스트 중복 및 드리프트** | `.agents/`, `.codex/`, `.claude/` 사이에서 동일 이름 Skill 내용이 달라짐. | Unicode NFC + `casefold` 정규화 후 디렉터리 전체(파일·심볼릭 링크·하위 폴더)를 비교; 차이가 있으면 절대 자동 삭제하지 않음. |
| **상대 경로 깨짐 및 lockfile 드리프트** | 정리 후 `../*-shared` 참조가 끊기거나 업데이트 후 개별 폴더가 재생성됨. | 밀리초 단위로 상대 참조와 lockfile 드리프트를 점검. |
| **LLM 단독 진단의 비용 및 유출 위험** | 파일 목록을 LLM에 그대로 넘기면 토큰이 크게 들고 API 키가 노출될 수 있음. | 비밀값 자동 마스킹 + 압축 JSON으로 최대 **-76.4%**(T1) 절감, **유출 0건**. |
| **에이전트 간 리뷰 마찰** | 변경 내역과 복원 기준이 없어 다른 에이전트가 독립 검증하기 어려움. | `skillorbit handoff`로 비밀값 없는 `READY_FOR_REVIEW` 인계 문서와 롤백 명령 생성. |
| **거대 `HANDOFF.md` 및 규칙 드리프트 (`v0.5.1`)** | 1,600줄+ 공유 로그가 토큰 낭비/타임아웃을 유발하고 `AGENTS.md`/`CLAUDE.md`가 어긋남. | `audit --workspace`로 비대화·드리프트·클라우드 동기화 worktree 위험을 탐지하고 `handoff split`으로 대시보드 + 프로젝트별 + 바이트 일치 아카이브로 분할 (`32.5 ms`). |

## 실측 결과 (`v0.5.0`, Bohrium 6개 태스크 A/B 평가, `chenkun/gpt-5-nano`)

![SkillOrbit 벤치마크 비교 차트](./docs/assets/benchmark.svg)

전체 6개 태스크 = **채점 정확도 4개 태스크**(`T1, T4, T5, T6`, 총 **24개 항목**), **LLM A/B 5개 태스크**(`T1, T3, T4, T5, T6`, 토큰·지연 시간 측정; `T3`는 `CLEAN` 오탐 여부 검사), **결정적 CLI 태스크 1개**(`T2`). `chenkun/gpt-5-nano` 기준: **정확도 `20/24`(83.3%) → `24/24`(100%)**, **총 토큰 `23,023` → `8,464`(-63.2%)**, **3회 연속 바이트 단위 완전 일치**. 원본 데이터: [`benchmarks/results/latest_eval.json`](./benchmarks/results/latest_eval.json). 참고: 기본 Hot 계층 임계값 `k_cap=50`은 설정 가능한 경험적 기준이며 특정 IDE의 고정 제한이 아닙니다.

### 공정한 3개 모델 비교 (`max_tokens=12288`, 모든 호출 `finish_reason=stop`)

| 모델 | 대조군 정확도 | 실험군 정확도 | 총 토큰 (대조 → 실험) | 지연 시간 (대조 → 실험) |
| :--- | :---: | :---: | :--- | :--- |
| `chenkun/gpt-5-nano` (`bohr chat`) | 20 / 24 (83.3%) | **24 / 24 (100%)** | 23,023 → **8,464 (-63.2%)** | 85.7s → **46.1s (-46.2%)** |
| `deepseek-v4.1-flash-1214` (Gateway) | 21 / 24 (87.5%) | **24 / 24 (100%)** | 20,870 → **6,961 (-66.6%)** | 100.8s → **39.1s (-61.2%)** |
| `kimi-k3.2-flash` (Gateway) | 20 / 24 (83.3%) | **23 / 24 (95.8%)** | 19,331 → **6,448 (-66.6%)** | 115.2s → **38.1s (-66.9%)** |

3개 모델 모두 **Task 4(410개 파일)** 대조군에서 `zeta-plot`을 놓쳤지만(`6/7`), 실험군은 모두 **`7/7`** 달성. **Task 6(`handoff`)** 역시 전 모델 `2/4 → 4/4`, 비밀값 유출 0건.

> **`v0.5.1` Task 7 (1,660줄 `HANDOFF.md` + 규칙 드리프트 + OneDrive worktree — 9/12 모델 `6/6`):** **완전 페어 6개 모델**(`glm-5.4`, `glm-5.3-flash`, `qwen4-max`, `deepseek-v4.1-flash-1214`, `deepseek-v4-pro-0813`, `kimi-k3.2-flash`) 모두 **`6/6`** (`stop`), 토큰 **`-73.1% ~ -84.5%`** 절감 (`qwen4-max`/`kimi-k3.2-flash`: `1/6 → 6/6`). 대조군 타임아웃 3건(`doubao-seed-2.1-pro`, `qwen3.8-flash`, `codex-cli 0.178.0`)도 실험군 **`6/6`**. 상세: [`docs/EVALUATION.md`](./docs/EVALUATION.md).

## 빠른 시작

```bash
# 한 줄 실행 / 설치 (외부 의존성 없음)
uvx --from git+https://github.com/Yogi01X/SkillOrbit.git skillorbit audit --format text
pip install git+https://github.com/Yogi01X/SkillOrbit.git

# Python 3.11+ 표준 라이브러리만으로 실행 (외부 의존성 없음)
python -m skillorbit.cli audit --format text
python -m skillorbit.cli audit --format json --compact --relative-paths
python -m skillorbit.cli plan --format text
python -m skillorbit.cli handoff --relative-paths
```

## 검증 테스트

```bash
python -m unittest discover -s tests -v         # 32/32 단위 테스트
python benchmarks/run_boundary_tests.py         # 6/6 경계 테스트
python benchmarks/eval_runner.py                # 격리 순차 A/B 평가 재실행 (bohr CLI 필요)
```

## 감사 인사

모델 평가 및 게이트웨이 지원을 제공해 준 [Bohrium (玻尔)](https://www.bohrium.com/) 플랫폼에 감사드립니다.

## License

MIT
