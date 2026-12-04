# Estado de estrategias (lo mantiene qlab-enlace)

Última sincronización Claude: 2026-12-04T08:49
Última sincronización Antigravity: 2026-12-04T08:49 (sin entradas nuevas: ledger sin registros de Antigravity, handoffs/ vacío)

| Estrategia | Fase | Último veredicto Claude | Último veredicto Antigravity | ¿Contradicción? | K ensayos IS | VAL usado | OOS usado | Próximo paso |
|---|---|---|---|---|---|---|---|---|
| E1 | IS hecho · config congelada · espera UNLOCK_VAL | FRAGIL (IS: Sharpe -0.25, PF 0.82, DSR 0.000) | — | no | 36 (caso) | no | no | Usuario: UNLOCK_VAL. qlab-matematico recalcula DSR y WFE antes de VAL |
| E2 | IS hecho · config congelada · espera UNLOCK_VAL | NO_CONCLUYENTE (IS: Sharpe 0.17, 68 trades, DSR 0.022) | — | no | 36 (caso) | no | no | Usuario: UNLOCK_VAL |
| E3 | IS hecho · config congelada · espera UNLOCK_VAL | FRAGIL (IS: Sharpe 0.38, DSR 0.077, WFE -0.59) | — | no | 36 (caso) | no | no | Usuario: UNLOCK_VAL. Revisar WFE negativo con qlab-matematico |
| E4 | IS hecho · config congelada · espera UNLOCK_VAL | FRAGIL (IS: Sharpe 0.13) | — | no | 36 (caso) | no | no | Usuario: UNLOCK_VAL |
| E5_V5 (V5) | IS hecho (corrida válida) · config congelada en reports/caso_is/ no incluye V5 · espera UNLOCK_VAL | NO_CONCLUYENTE (IS: 85 trades < 100, Sharpe 0.66, p-valor 0.265, DSR k=1 0.981 optimista) | PENDIENTE: encargo v5_port reasignado a Claude, sin entrega | no | 1 (corrida inválida contada; ver corrección) | no | no | Usuario: definir si V5 entra en config congelada y UNLOCK_VAL. Revisión cruzada de Antigravity cuando haya terminal_lista |

Corrección V5: la corrida IS de 2026-12-04 06:51 (186 %, Sharpe 0.77) fue inválida por rate-limit de Yahoo. Métricas válidas: reports/v5_is/ (ver ledger v5_is). Anotada en .quantlab/trials.jsonl como type "correction" (cuenta_K false). El registro original no se modificó y V5 mantiene K=1 por ser la misma configuración.

Terminal: trading_quant_system/ lista para revisión cruzada (ledger terminal_lista, PENDIENTE).

Fases: idea → ficha → mates OK → código → revisado → IS → robustez → optimizado(IS) → VAL → OOS → decisión usuario
