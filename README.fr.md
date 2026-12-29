# SkillOrbit

[![CI](https://github.com/Yogi01X/SkillOrbit/actions/workflows/ci.yml/badge.svg)](https://github.com/Yogi01X/SkillOrbit/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/Yogi01X/SkillOrbit?color=16a34a)](https://github.com/Yogi01X/SkillOrbit/releases/latest)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](./LICENSE)

[English](./README.md) · [简体中文](./README.zh-CN.md) · [日本語](./README.ja.md) · [한국어](./README.ko.md) · **[Français](./README.fr.md)**

**[Site GitHub Pages](https://yogi01x.github.io/SkillOrbit/)** · [Résumé de soumission](./SUBMISSION.md) · [Rapport d'évaluation](./docs/EVALUATION.md) · [Limites connues](./KNOWN-ISSUES.md)

![Architecture de contexte en 4 couches](./docs/assets/architecture.svg)

CLI universelle sans dépendance pour la gouvernance **Skill, Rule & MCP** multi-agents : **`Audit → Plan → Pack (routeurs 1 → N) → Dedupe → Handoff inter-agents → Rollback SHA-256`**. Fonctionne avec **Antigravity, Codex CLI, Claude Code et DSH**.

## Pourquoi `SkillOrbit`

| Problème | Ce qui casse sans gouvernance | Comment `SkillOrbit` le résout |
| :--- | :--- | :--- |
| **Troncature du budget de catalogue** | Plus de 150 skills dépassent la limite du prompt ; les skills clés disparaissent silencieusement. | Regroupe les suites `prefix-*` dans `skill-library/` derrière un seul routeur `1 → N` à la demande. |
| **Plugins lourds qui saturent les outils** | Les suites MCP inactives (100+ schémas) et les longues règles ralentissent les tours et évincent les outils courants. | Lit l'état activé/désactivé (`plugin.json` + `config.json`) en lecture seule et signale les candidats Cold. |
| **Doublons et dérives multi-hôtes** | Des skills de même nom divergent entre `.agents/`, `.codex/` et `.claude/`. | Normalise via Unicode NFC + `casefold` ; compare l'intégralité du dossier et protège les copies divergentes. |
| **Références relatives cassées et dérive lockfile** | La réorganisation casse les liens `../*-shared` ; les mises à jour recréent des dossiers isolés. | Valide les références relatives et détecte les dérives du lockfile en quelques millisecondes. |
| **Audits LLM seuls coûteux et risqués** | Injecter tout l'arbre de fichiers consomme des milliers de tokens, rate des pièges profonds et peut exposer des clés API. | JSON compact et expurgé réduisant les tokens jusqu'à **-76,4 %** (T1) avec **0 fuite de secret**. |
| **Friction de revue multi-agents** | Un agent modifie la config sans trace vérifiable pour un second agent relecteur. | `skillorbit handoff` génère un rapport `READY_FOR_REVIEW` sans secret avec SHA-256 et commande de rollback. |
| **`HANDOFF.md` géant & dérive des règles (`v0.5.1`)** | Les journaux partagés de 1 600+ lignes saturent les tokens et provoquent des timeouts ; `AGENTS.md`/`CLAUDE.md` divergent. | `audit --workspace` détecte gonflement/dérive/risque worktree cloud ; `handoff split` crée tableau de bord + fichiers par projet + archive octet pour octet (`32.5 ms`). |

## Résultats mesurés (`v0.5.0`, suite Bohrium A/B en 6 tâches, `chenkun/gpt-5-nano`)

![Benchmark comparatif SkillOrbit](./docs/assets/benchmark.svg)

6 tâches au total = **4 tâches notées** (`T1, T4, T5, T6`, **24 vérifications**), **5 tâches LLM A/B** (`T1, T3, T4, T5, T6`, tokens/latence ; `T3` est une vérification binaire `CLEAN`) et **1 tâche CLI déterministe** (`T2`). Sur `chenkun/gpt-5-nano` : **exactitude `20/24` (83,3 %) → `24/24` (100 %)**, **tokens totaux `23 023` → `8 464` (-63,2 %)**, **répétabilité 3× identique au bit près**. Données brutes : [`benchmarks/results/latest_eval.json`](./benchmarks/results/latest_eval.json). Note : le plafond par défaut de la couche Hot `k_cap=50` est une heuristique configurable, pas une limite fixe d'un IDE.

### Matrice équitable à 3 modèles (`max_tokens=12288`, `finish_reason=stop` sur tous les appels)

| Modèle | Exactitude contrôle | Exactitude traitement | Tokens totaux (Ctrl → Trait) | Latence (Ctrl → Trait) |
| :--- | :---: | :---: | :--- | :--- |
| `chenkun/gpt-5-nano` (`bohr chat`) | 20 / 24 (83,3 %) | **24 / 24 (100 %)** | 23,023 → **8,464 (-63.2%)** | 85.7s → **46.1s (-46.2%)** |
| `deepseek-v4.1-flash-1214` (Gateway) | 21 / 24 (87,5 %) | **24 / 24 (100 %)** | 20,870 → **6,961 (-66.6%)** | 100.8s → **39.1s (-61.2%)** |
| `kimi-k3.2-flash` (Gateway) | 20 / 24 (83,3 %) | **23 / 24 (95,8 %)** | 19,331 → **6,448 (-66.6%)** | 115.2s → **38.1s (-66.9%)** |

Les 3 modèles ont atteint `7/7` sur la tâche 4 (410 fichiers, contre `6/7` en contrôle) et `4/4` sur la tâche 6 (`handoff`, contre `2/4` en contrôle), sans aucune fuite de secret.

> **`v0.5.1` Task 7 (`HANDOFF.md` 1 660 lignes + dérive + OneDrive worktree — 9/12 modèles `6/6`) :** Sur **6 paires API complètes** (`glm-5.4`, `glm-5.3-flash`, `qwen4-max`, `deepseek-v4.1-flash-1214`, `deepseek-v4-pro-0813`, `kimi-k3.2-flash`), le traitement atteint **`6/6`** (`stop`) partout avec **`-73.1%` à `-84.5%` de tokens** (`qwen4-max`/`kimi-k3.2-flash` : `1/6 → 6/6`). 3 autres modèles ont expiré en contrôle mais réussi **`6/6`** en traitement (`doubao-seed-2.1-pro`, `qwen3.8-flash`, `codex-cli 0.178.0`). Détails : [`docs/EVALUATION.md`](./docs/EVALUATION.md).

## Démarrage rapide

```bash
# Installation / exécution en une commande (zéro dépendance)
uvx --from git+https://github.com/Yogi01X/SkillOrbit.git skillorbit audit --format text
pip install git+https://github.com/Yogi01X/SkillOrbit.git

# Exécution directe avec Python 3.11+ (zéro dépendance externe)
python -m skillorbit.cli audit --format text
python -m skillorbit.cli audit --format json --compact --relative-paths
python -m skillorbit.cli plan --format text
python -m skillorbit.cli handoff --relative-paths
```

## Suites de vérification

```bash
python -m unittest discover -s tests -v         # 32/32 tests unitaires
python benchmarks/run_boundary_tests.py         # 6/6 tests aux limites
python benchmarks/eval_runner.py                # Relancer l'évaluation A/B sérielle (requiert bohr CLI)
```

## Remerciements

Merci à la plateforme [Bohrium (玻尔)](https://www.bohrium.com/) pour l'évaluation des modèles et le support gateway.

## License

MIT
