## CI e rastreabilidade — 05/12/2026

A CI do `66ab73d` (28/11) estava vermelha em dois jobs. Detalhes e evidências em [estado atual](docs/CURRENT_STATE.md#ci-e-rastreabilidade--05122026).

- Job `runtime-locks`: `packaging==26.3` declarado em `app/requirements-ci.txt` e job passou a instalar o arquivo canônico.
- Job `guard`: `parse_loudnorm_payload` em `app/services/reference_acceptance.py` substitui o parse frágil do JSON do `loudnorm` em `reference_mix.py` e `reference_acceptance.py`; os 8 testes que falhavam passam com FFmpeg 7.0.2.
- Rastreabilidade: os recibos de 25/11 citam commits de checkouts de validação que nunca foram publicados; `tests/test_release_receipt_provenance.py` impede que a lacuna cresça.
- P1·4 (CLI) continua adiado pela política de escrita; P1·5, P2·7 e E1/E2/E4 continuam dependendo de GPU e do GitHub.

## Musical — 06/12/2026

`scripts/musical_gpu_acceptance.py` produz o recibo que `check_musical_master.py` consome (antes nada o gerava). A sentinela no SHA `762b87c` reproduziu a de 25/11 — 137 quadros, 5,480 s em ambas as faixas, corte no quadro 68. **A rodada integral passou:** master de 6.375 quadros a 25 fps cobrindo 255,0 s em ambas as faixas, os 87 cortes nos quadros previstos, os 21 cortes entre cenas todos distinguíveis e nenhum exigindo confirmação visual. A faixa é sintética. Detalhes em [estado atual](docs/CURRENT_STATE.md#musical-integral--06122026). Detalhes em [estado atual](docs/CURRENT_STATE.md#musical--sentinela-e-plano-integral-06122026).

## Homologação E3 em SHA único — 05/12/2026

O runtime de GPU foi instalado nesta máquina (`app/env` no lock E3: Python 3.11.18, CUDA 13, 309 pacotes) e a rodada E3 rodou de ponta a ponta na RTX 3060 12 GB, emitindo [recibo](docs/E3_GPU_ACCEPTANCE_2026-12-05.json) do commit `4281717` com `git_dirty: false`: 73/73 quadros no fluxo de 3 s, 291/291 no master de três clipes e reparo seletivo de 74,9 s regenerando só o clipe invalidado. Detalhes e ressalvas de medição em [estado atual](docs/CURRENT_STATE.md#homologação-e3-em-sha-único--05122026).

## Acessibilidade e monitor H3 — 05/12/2026

- **Acessibilidade do fluxo principal (`g5` / P2·8).** A regra `label-has-associated-control` do `eslint-plugin-jsx-a11y` acusou 153 violações reais em 40 arquivos de `ui/src` — bem menos que os 276 do grep, que conta também os `<label>` que envolvem o próprio controle. Todas foram corrigidas com associação real (`id`/`htmlFor` por `useId`) ou convertidas em `span`/`div` quando eram títulos de seção; os botões somente-ícone ganharam nome acessível e a zona de upload virou um `<button>` (era um `div` clicável, inalcançável por teclado). Como a regra aceita `htmlFor` sem controle correspondente, `ui/src/test/labelAssociation.test.ts` falha quando o `id` não existe no arquivo. Teclado e foco: reordenação da fila mantém o foco e anuncia a posição; o diálogo de exportação do Editor abre com o nome do arquivo em foco, fecha com Escape e devolve o foco. Detalhes em [estado atual](docs/CURRENT_STATE.md#acessibilidade-e-monitor-h3--05122026).
- **Monitor H3.** `tests/test_h3_turbo_upstream_monitor.py` cobre os três casos que o plano de 25/11 pedia: revisão idêntica, nova revisão e upstream indisponível — este último falha alto em vez de parecer "sem mudança". Antes só existia teste de existência do script e do manifesto.

## Estabilização em 25/11/2026

O plano ativo, com a ordem de aceite e os vínculos entre evidências, está em [diagnóstico e plano](_reversa_forward/diagnostico-e-plano-2026-11-25.md). Os resultados desta rodada estão em [estado atual](docs/CURRENT_STATE.md#estabilização-local-em-25112026).

Os pacotes de `b74b705` passaram na instalação local, atualização e reversão. O teste do musical integral continua na RTX 3060, com conferência de cortes e E3 enfileirados para esse candidato. A CI remota e os ensaios em hardware E1, E2 e E4 seguem pendentes. A CLI foi adiada por decisão do usuário.

## Atualização E1–E3 (otimização de produção completa), 16/11

- Concluídas as etapas **E1**, **E2** e **E3** de [docs/PLANO_OTIMIZACAO_PRODUCAO.md](docs/PLANO_OTIMIZACAO_PRODUCAO.md):
  - **E1 (`e0bfe29` + correções E3):** diagnóstico estruturado (`app/services/error_diagnostics.py`) sem vazamento de credenciais, distinguindo GPU VRAM OOM de Host RAM OOM com recuperação em um clique no Wizard/Director; correção raiz da truncagem 73→69/71 quadros no LTX-2.3 (`apad` no filtro de concat de áudio em `app/shared/utils/audio_video.py` + preservação do frame 0 para `image_start` único em `app/wgp.py` + sincronização de `planned_clips` após quantização `ROLLING_WINDOW` e uso de `_standard_clip_frame_count` no rerun por clipe); validação `ffprobe` com recibos `.validation.json` e quarentena `.failed.*.mp4` preservando takes aprovados; retomada e reparo seletivo (`/api/v1/director/pipelines/{pid}/repair/preview`).
  - **E2 (`45f8314` + fix `_positive_llama_build`):** auto-upgrade do `llama-server` Linux para a build oficial CUDA 12.8 (`bin-ubuntu-cuda-12.8-x64.tar.gz` + `cudart-llama-...`), verificação de offload GPU (`34/34` camadas na RTX 3060), salto de `10,18 tok/s` para `56,55–73,47 tok/s`, queda do planejamento de 3s de `60,57 s` para `11,09 s` (-81,7%), isolamento de KV cache por projeto e ciclo de vida de VRAM por etapa (`app/services/model_lifecycle.py`, `GET /api/v1/system/vram-lifecycle`).
  - **E3:** suíte Playwright `tests/test_wizard_e2e_browser.py` expandida com cenários de OOM + retomada, rejeição de mídia inválida preservando take aprovado, reparo seletivo e exportação; homologação GPU na RTX 3060 salva em [docs/E3_GPU_ACCEPTANCE_2026-11-16.json](docs/E3_GPU_ACCEPTANCE_2026-11-16.json) (`73/73` quadros no fluxo 3s e `291/291` quadros + reparo seletivo de 1 clipe em `80,91 s` no fluxo de 3 clipes); pacotes `.deb` e `.AppImage` 2.5.2 gerados na revisão final.

## Atualização E0 e falhas do Director, 16/11

- Fechados os itens de [docs/HANDOFF_DIRECTOR_FALHAS.md](docs/HANDOFF_DIRECTOR_FALHAS.md): `cmd == "error"` em `app/launch.py` preserva a causa real e popula `oom_info`, `app/wgp.py` mantém o texto cru nas falhas de VRAM/RAM, os lookups aninhados do Director usam `_find_pipeline_file` e o retry por clip em `ImagePromptsReview` usa o fluxo client-side `directorRegenerateClipImage`.
- Concluída a etapa **E0** de [docs/PLANO_OTIMIZACAO_PRODUCAO.md](docs/PLANO_OTIMIZACAO_PRODUCAO.md): três projetos de referência em `app/services/e0_baseline.py`, smoke reprodutível via `scripts/e0_wizard_smoke.py`, teste E2E de navegador com reinício entre portas e exportação no Editor (`tests/test_wizard_e2e_browser.py` + job `wizard-browser` no CI) e baselines registrados em [recibo determinístico](docs/E0_BASELINE_RECEIPT.json) e [recibo RTX 3060](docs/E0_GPU_BASELINE_2026-11-16.json).

## Atualização de duração, 06/11

[Correção e medição real](docs/DURATION_BUDGET_2026-11-06.md): planejamento breve e piso de geração corrigidos. Pedido 3s: vídeo 2,76s, contêiner 2,89s, margem ±0,25s. Pacotes atualizados disponíveis; sessão instalada preservada por haver produção ativa.

# Estado validado — 06/11/2026

[Validação vigente](docs/RELEASE_READINESS_2026-11-06.md). App 2.5.2 instalado e aberto; motor atualizado. Python 1.440 + 37 subtestes, UI 351 e Rust 8 aprovados. Produção e exportação reais concluídas. Pendência: orçamento de duração do planejamento.

---

## Registro histórico de 04/11

# Handoff — 04/11/2026

Estado comprovado: [docs/CURRENT_STATE.md](docs/CURRENT_STATE.md). O objetivo ativo continua sendo atacar todos os pontos de atenção, sem reduzir o escopo às correções já entregues.

- Base: `main`, `56c1fbb` (+ este ciclo), versão 2.5.2. Tudo neste ciclo está commitado e enviado ao remoto.
- Processo, jobs e comandos: [_reversa_forward/correcoes-2026-10-30/ESTADO.md](_reversa_forward/correcoes-2026-10-30/ESTADO.md).
- Pendências: [docs/TODO_RETOMADA.md](docs/TODO_RETOMADA.md).
- Auditoria de UI e status por frente: [docs/UI_AUDIT_2026-11-03.md](docs/UI_AUDIT_2026-11-03.md).
- YuE (modelo de música): [docs/HANDOFF_YUE_MUSIC.md](docs/HANDOFF_YUE_MUSIC.md) — integração feita, geração de ponta a ponta ainda pendente.
- Falhas do Director: [docs/HANDOFF_DIRECTOR_FALHAS.md](docs/HANDOFF_DIRECTOR_FALHAS.md) — diagnóstico pronto (erro real perdido, `oom_info` vazio e retry por clip quebrado); as correções ainda não foram implementadas.
- Instalação/lock candidato: [docs/INSTALLATION_VERIFICATION.md](docs/INSTALLATION_VERIFICATION.md).
- Produção autorizada: `app/outputs/validation-2026-10-30/`. Preservar recibos concluídos, conferir o job vivo antes de submeter novamente e não reiniciar o backend enquanto houver geração ativa.

O documento anterior está em [docs/history/HANDOFF_legacy.md](docs/history/HANDOFF_legacy.md). Seus PIDs, portas e resultados são históricos.

## O que este ciclo entregou

**Pre-flight do Director (`g3`).** O problema que o motivou: uma faixa de 4:15 foi analisada e o plano parecia uma linha na interface — mas o Director a transformava em uma dúzia de renders. Sem nenhuma estimativa de custo, tempo ou memória, o usuário só descobria o tamanho da conta depois que a GPU já estava trabalhando (ou já tinha quebrado).

- `POST /api/v1/director/preflight` (`app/services/director/http_preflight.py`) monta um relatório: contagem de clipes, duração total, quadros totais, tempo de render estimado, risco de OOM e avisos concretos.
- A estimativa sai do **histórico local de tempos da própria máquina** (`app/services/generation_eta.py`), que é indexado por hardware. A chave de família original fixava também as imagens de entrada/saída e os guias de áudio, o que fazia um videoclip nunca casar com as amostras de um render comum; o novo `estimate_model_scoped` (modelo + resolução) recupera a taxa local, e `observed_window_frames` expõe a maior passagem já renderizada naquela máquina — um teto de memória comprovado.
- A checagem de VRAM usa a mesma política de memória do H3 e o mesmo `build_director_video_execution_profile` que o pipeline usa; o erro "não há perfil de uma passada" do H3 é capturado e reportado como erro, não engolido.
- A aritmética de duração de clipe foi extraída para `app/services/director/clip_schedule.py` e o `director_pipeline.py` passou a delegar. Isso é o que impede o preflight de descrever um render diferente do que vai rodar — a mesma classe de bug que encurtou um videoclip 4:15 na proporção 16/25.
- UI: `DirectorPreflightCard` encaixado imediatamente acima dos controles de ação em `DirectorPlanColumn.tsx`, com `directorPreflightSlice` no store e `fetchDirectorPreflight` no cliente. Sem histórico, o cartão diz "Not available yet" em vez de inventar um número.

**Base já entregue antes deste ciclo:** `g1-idioma` e `g2-editor-handoff` (`56c1fbb`), capa 16:9 (`2aced73`), plano de ação da auditoria de UI (`91dd3c5`).

## Como validar este ciclo

```bash
# Backend (venv em app/env, a partir da raiz do repositório)
./app/env/bin/python -m pytest tests -q

# UI (Node 22; o Node do sistema é 18 e o Vite exige 20.19+)
cd ui
npx --yes --package=node@22 -c 'node ./node_modules/typescript/bin/tsc --noEmit -p tsconfig.json'
npx --yes --package=node@22 -c 'node ./node_modules/vitest/vitest.mjs run'
npx --yes --package=node@22 -c 'node ./node_modules/eslint/bin/eslint.js src'
npx --yes --package=node@22 -c 'node ./node_modules/vite/bin/vite.js build'
```

Resultado da última rodada: **1.414 testes Python aprovados** (12 ignorados, 63 desmarcados) e **341 testes Vitest, 340 aprovados** — a única falha é `ui/src/components/Shell/QueuePage.test.tsx:151`, pré-existente e não relacionada. Lint em 74 erros, todos pré-existentes; nenhum arquivo novo adiciona erro. Build de produção aprovado.

## O que continua aberto

1. **Fronteiras restantes do gauntlet** — `g4-undo-director` (histórico de edição do briefing), `g5-a11y` (271 `<label>` sem `htmlFor`, 509 `<button>` sem `aria-label`), `g6-modularizacao`, `g7-ci-browser` (os testes de navegador existem mas `pyproject.toml` os desmarca com `-m 'not browser'`), `g8-docs`.
2. **Modularização** — o bootstrap/configuração/registro do runtime WanGP ainda vive dentro de `app/launch.py`. O critério continua sendo *fronteira coesa*, não contagem de linhas: `docs/TODO_RETOMADA.md` registra isso explicitamente.
3. **Produção real** — o lote `film-v1` está reprovado em 14 verificações; nenhum master novo foi aprovado, e a revisão artística humana continua obrigatória e vinculada ao SHA-256.
4. **Benchmarks** — os hardwares E1/E2/E4 seguem não verificados; os locks atuais compartilham CUDA 13.

## Armadilhas conhecidas

- `pkill` está bloqueado neste ambiente — use `kill <PID>`.
- `sqlite3` de `app/env` tem JSON1 habilitado, o que permite consultar `profile_json` do histórico de ETA; a implementação, porém, filtra em Python para não depender disso.
- `import wgp` leva ~14 s e carrega o runtime inteiro: nunca importe em rota que precise responder rápido sem necessidade. O preflight resolve o modelo por dependência injetada, e o import pesado fica no `launch.py`.
- A aritmética de duração de clipe **não pode voltar a ser duplicada**. O `clip_schedule.py` é a fonte única; o pipeline e o preflight consomem o mesmo módulo.
- A política de escrita do Reversa (`.reversa/reversa-config.json`) **não pode ser editada** por agente.
