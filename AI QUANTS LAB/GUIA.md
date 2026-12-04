# Guía del AI QUANTS LAB (para empezar desde cero)

## 1. ¿Qué es esto, en una frase?
Es un **equipo de agentes de IA especializados en trading cuantitativo** que puedes usar en cualquier proyecto. Tú solo hablas con un **orquestador**, que reparte el trabajo entre los especialistas y te pide decidir en los momentos importantes.

Hay **dos equipos gemelos** con los mismos 11 roles:

| | Familia **Claude** | Familia **Antigravity** |
|---|---|---|
| Dónde la usas | Claude Code (VS Code o terminal) | Antigravity (IDE/app o `agy`) |
| Modelos | solo Claude: Opus (orquestador), Sonnet, Haiku | solo Gemini: el que elijas (orquestador), Pro, Flash |
| Paga | tu plan Claude Pro (20 USD) | tu plan Google AI Pro |

Los dos equipos **no se llaman entre sí**: comparten resultados por archivos en `.quantlab/shared/` mediante el agente **enlace**. Si se te acaba el límite de Claude, sigues con Antigravity donde lo dejaste.

## 2. Los 11 agentes
| Agente | Qué hace | Modelo Claude / Gemini | ¿Por qué ese modelo? |
|---|---|---|---|
| **orquestador** | habla contigo, decide y delega | Opus high / el que elijas | necesita el mejor criterio, pero casi no lee ni escribe |
| investigador | ideas → ficha de hipótesis | Sonnet / Pro | buscar y razonar sobre papers |
| matemático | verifica fórmulas y números **con código** | Sonnet high / Pro | errores de mates = dinero perdido |
| programador | escribe el código | **Haiku** / Flash | el más barato; luego lo revisan otros |
| revisor de código | busca bugs, lookahead, fugas | Sonnet / Pro | independiente del programador |
| revisor de plataforma | reglas de NinjaTrader, Alpaca, QuantConnect, MultiCharts, Pine | Sonnet / Pro | cada plataforma tiene trampas propias |
| revisor de resultados | analiza lo que tú pegues | Haiku / Flash | recalcula con el toolkit, no "opina" |
| vigilante | hace cumplir IS / VAL / OOS | Haiku / Flash + **hook** | el hook bloquea sin gastar tokens |
| robustez | walk-forward, Monte Carlo, sensibilidad, DSR, PBO | Sonnet / Pro | interpreta pruebas estadísticas |
| optimizador | busca parámetros solo en IS, elige mesetas | Sonnet / Pro | evitar sobreajuste requiere juicio |
| enlace | comparte resultados entre Claude y Antigravity | Haiku / Flash | tarea mecánica |

**Ahorro de tokens**: el orquestador (caro) no lee archivos grandes ni programa; los cálculos los hace el toolkit Python `quantlab` (gratis) y el vigilante es en gran parte un script (gratis). Ejemplo real de las pruebas: revisar unos resultados pegados con Haiku costó 0,007 USD; una batería completa de robustez con Sonnet, 0,32 USD.

## 3. Instalar (una vez) y llevarlo a un proyecto
Abre PowerShell en la carpeta `AI QUANTS LAB`:

```powershell
# instalación global (todos los proyectos ven los agentes) — YA ESTÁ HECHA
powershell -ExecutionPolicy Bypass -File install.ps1

# preparar un proyecto concreto (hazlo en cada proyecto nuevo)
powershell -ExecutionPolicy Bypass -File install.ps1 -Project "C:\ruta\a\mi\proyecto"
```

En el proyecto se crea:
- `.quantlab/project.yaml` — **la configuración clave**: fechas de IS/VAL/OOS, carpetas selladas, costes, plataforma. Rellénala diciéndole al orquestador *"configura el laboratorio en este proyecto"* (skill `/qlab-iniciar-proyecto`).
- `.quantlab/shared/` — resultados compartidos entre las dos familias (`STATE.md` = estado de cada estrategia).
- `.quantlab/trials.jsonl` — registro de cada configuración probada (para saber cuánto "has buscado").
- En Claude, el proyecto arranca directamente con el orquestador (`"agent": "qlab-orquestador"` en `.claude/settings.json`).

**Actualizar**: si mejoras agentes o conocimiento en `AI QUANTS LAB`, vuelve a ejecutar `install.ps1`. Hace copia de seguridad en `~/.quantlab_backups/`.

## 4. Cómo hablarle al orquestador (ejemplos)
- *"Tengo esta idea: comprar ES cuando cae 3 días seguidos y salir al quinto día. Investígala."* → arranca el pipeline (`/qlab-nueva-estrategia`).
- *"Revisa este código de NinjaTrader"* → revisor de plataforma + revisor de código.
- *(pegas un reporte)* *"¿Son buenos estos resultados?"* → `/qlab-revisar-resultados`.
- *"¿Qué tan robusta es la estrategia X?"* → `/qlab-robustez`.
- *"Sincroniza con Antigravity"* → `/qlab-sync`.
- *"El programador olvidó los costes otra vez: que no vuelva a pasar"* → `/qlab-leccion` (ver §6).

En **Antigravity**: elige el agente `qlab-orquestador` en el panel de agentes (o escríbele `@qlab-orquestador`) y háblale igual.

## 5. Las leyes que el laboratorio protege (IS / VAL / OOS)
- **IS (In-Sample)**: datos donde se diseña, ajusta y optimiza. Puedes usarlos todo lo que quieras.
- **VAL (validación)**: se usa **una sola vez** con la configuración ya congelada.
- **OOS (fuera de muestra)**: la prueba final, también **una sola vez**.

Si miras VAL u OOS y luego cambias algo, esos datos ya no sirven como prueba: estarías haciendo trampa sin querer. Por eso:
- un **hook** bloquea cualquier lectura de las carpetas de `sealed_paths` (probado: responde "BLOQUEADO por el vigilante");
- para usar VAL/OOS **tú** creas a mano el archivo `UNLOCK_VAL` o `UNLOCK_OOS` dentro de la carpeta `.quantlab` del proyecto (vale solo ese día). Los agentes tienen prohibido crearlo;
- `trials.jsonl` impide usar VAL/OOS dos veces con la misma configuración.

## 6. "Entrenar" a los agentes
No se reentrenan los modelos; se les **enseña** de tres formas:
1. **Conocimiento** (`core/knowledge/`): reglas, fórmulas y checklists del deep research (con fuentes). Cada agente lee solo la parte que necesita.
2. **Lecciones** (`core/knowledge/lecciones/<agente>.md`): cada vez que corriges a un agente, dile *"aprende esto"* y la skill `qlab-leccion` guarda una regla. Ambas familias leen el mismo archivo.
3. **Evals** (`evals/`): 6 casos con errores plantados (lookahead, fuga de OOS, Sharpe 12 con 38 trades, anualización mal hecha, bugs de NinjaScript y de Pine). Miden si los agentes los detectan:
   ```powershell
   python evals/run_evals.py --family claude --cases 01_lookahead 03_results
   python evals/run_evals.py --family antigravity --cases 03_results
   ```
   Gasta tokens: ejecuta pocos casos. Cuando un agente falle un caso, añade una lección y vuelve a medir. Los resultados quedan en `evals/results/`.

## 7. El toolkit `quantlab` (cálculos sin gastar tokens)
```powershell
python -m quantlab check                                   # valida .quantlab/project.yaml
python -m quantlab metrics trades.csv --pnl-col pnl --timeframe 5m
python -m quantlab robust trades.csv --pnl-col pnl --ruin-dd 2500   # Monte Carlo
python -m quantlab psr --sr 0.08 --T 750 --skew -0.3 --kurt 5
python -m quantlab dsr --returns-file diario.csv --returns-col ret --strategy mi_estrategia
python -m quantlab pbo matriz.csv
python -m quantlab trials --strategy mi_estrategia         # K ensayos registrados
```
Las fórmulas (PSR, MinTRL, DSR, PBO) están verificadas con tests contra simulación (`core/toolkit/tests`).

## 8. Límites y consejos
- Con Claude Pro (20 USD) Opus se gasta rápido: el orquestador está diseñado para hablar poco y delegar. Si llegas al límite, continúa en Antigravity.
- Los umbrales (Sharpe > 3 sospechoso, DSR ≥ 0,95, PBO ≤ 0,5, WFE ≥ 0,5) son **convenciones de practicantes**, editables en `project.yaml → thresholds`.
- Ningún agente "aprueba" una estrategia: te dan evidencia. **La decisión final es tuya.**
- Nada de esto envía órdenes reales ni mueve dinero.
- Antigravity desde la terminal (`agy -p`, modo no interactivo) no deja ejecutar comandos: allí los agentes solo leen y escriben archivos y no pueden correr el toolkit. Para backtests y robustez usa Antigravity en su IDE/app (interactivo) o la familia Claude.

## 9. Si algo falla
- **Un agente no aparece en Claude** → `python -m pytest evals/test_definitions.py` (valida los encabezados de todos los agentes y skills) y reinicia Claude Code.
- **"BLOQUEADO por el vigilante"** → es intencionado: se intentó tocar una partición sellada. Si de verdad toca usar VAL/OOS, crea tú el archivo de desbloqueo (§5).
- **Desactivar el vigilante** → en Claude, borra la entrada `guard_hook.py` de `hooks` en `~/.claude/settings.json`; en Antigravity, `agy plugin disable ai-quants-lab`.
- **Volver atrás** → hay copias de seguridad de todo lo sobrescrito en `~/.quantlab_backups/<fecha>/`.
