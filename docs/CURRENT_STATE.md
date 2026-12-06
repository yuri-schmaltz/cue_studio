## CI e rastreabilidade — 05/12/2026

A CI do `66ab73d` (28/11) estava vermelha em dois jobs e ninguém havia tratado desde então. Correções desta rodada:

- **Job `runtime-locks`.** `scripts/verify_runtime_locks.py` importa `app/services/lockfile.py`, que precisa de `packaging`, e o job não instalava nada: `ModuleNotFoundError: No module named 'packaging'`. `packaging==26.3` — o mesmo pino dos locks de runtime — foi declarado em `app/requirements-ci.txt` e o job passou a instalar o arquivo canônico. Verificação local: `Runtime locks verified: E0-E4, exact pins, SHA-256 and source manifests`.
- **Job `guard` (8 testes).** `app/services/reference_mix.py` e `app/services/reference_acceptance.py` liam o JSON do `loudnorm` com `json.loads(stderr[stderr.rfind('{'):])`. Builds de FFmpeg que imprimem o trailer de muxing depois do bloco estouravam `JSONDecodeError: Extra data`, derrubando `tests/test_reference_mix.py` e `tests/test_reference_acceptance.py`. O novo `parse_loudnorm_payload` decodifica a partir de um `{` candidato e ignora o que vem depois; a rejeição de stem sem nível mensurável (`no measurable level`) continua igual. Reproduzido com FFmpeg 7.0.2 estático; as duas suítes passam (31 testes), com 4 testes unitários do extrator que não dependem de FFmpeg.
- **Rastreabilidade.** `docs/E3_GPU_ACCEPTANCE_2026-11-25.json` (`a2ffafc`), `docs/E3_GPU_ACCEPTANCE_2026-11-25_7808fc2.json` (`7808fc2`) e `docs/MUSICAL_GPU_SENTINEL_2026-11-25_0978815.json` (`0978815`) foram medidos em checkouts de validação locais que nunca foram publicados: os commits não existem em `origin/main`, então a evidência não é reproduzível a partir do remoto. `tests/test_release_receipt_provenance.py` falha quando um recibo novo cita commit ausente do repositório e mantém explícita a lista dos três históricos, com a razão de cada um. Como o `actions/checkout` padrão é raso, o job `guard` passou a usar `fetch-depth: 0` — sem isso a guarda acusava os recibos históricos (`4e7563`, `45f8314`) como ausentes; em clone raso ela pula com motivo explícito. O recibo de 16/11 continua declarando `stage: "E0"` porque o runner da época reutilizava o esquema E0; `scripts/e3_gpu_acceptance.py` já grava `stage="E3"` e recusa um `--out` existente.
- **P1·4 (CLI no wheel)** entregue em 05/12, depois que o usuário liberou `pyproject.toml` e `cli/**`: o wheel declara `click>=8.1`, embarca `app/cli.py` e `app/services/style_bible/`, e os dois aliases rodam fora do checkout. Versão, caminhos e diretório de Style Bibles deixam de depender da raiz do repositório, e `--offline-strict` falha fechado quando `app.services.offline_strict` não está instalado. Novo `tests/test_cli_wheel.py` (`smoke`) e job `cli-wheel` na CI.
- **P1·5 / P2·7 / E1-E2-E4** continuam dependendo de GPU e de execuções no GitHub; esta rodada apenas deixa a CI verde e a evidência consistente.

## Musical integral — 06/12/2026

A rodada completa das 88 janelas terminou e passou em todos os critérios de aceite do P2·7. Recibo em [MUSICAL_GPU_FULL_2026-12-06.json](MUSICAL_GPU_FULL_2026-12-06.json), `source_commit` `762b87c`, `resumed: true`.

- **Master:** 6.375 quadros a 25 fps, 255,0 s de vídeo e 255,0 s de áudio — a faixa inteira, com as 22 cenas no plano.
- **Cortes:** os 87 cortes caem exatamente nos quadros previstos por `anchored_clip_frame_schedule`, sem uma única divergência. Os 21 cortes entre cenas são todos distinguíveis e nenhum exige confirmação visual; erro máximo de correspondência 1,756 contra limite de 4,0. Três folhas de contato cobrem os 21 cortes de cena.
- **Consumo:** pico de 4.941 MiB de VRAM e 35.734,6 MiB de RSS; render de 7.299 s (cerca de 2 h 02 min).
- **Retomada:** o primeiro run morreu com 50 de 88 clipes. O checkpoint tinha o plano e as 88 imagens de partida, mas não associou os vídeos aos clipes, então o `--resume-pid` do runner reaproveitou plano, imagens e faixa e refez os vídeos.
- **Escopo:** a faixa é sintética, então isto valida quadros, cortes e deriva A/V — não o musical como obra. E1/E2/E4 seguem dependendo de máquinas representativas.

## Musical — sentinela e plano integral, 06/12/2026

`scripts/musical_gpu_acceptance.py` passou a produzir o recibo que `check_musical_master.py` consome; até aqui nada no repositório o gerava, e a sentinela de 25/11 tinha sido montada à mão. O runner gera a faixa sintética de 255 s (tons de 1.020 e 1.030 Hz alternando por janela) e envia `prepared_planned_clips` com `scene_index` — o `planned_clip` do checkpoint só é semeado dali, e sem isso nem o contrato de master com tempo de cena nem o verificador têm janela para ancorar.

- **Sentinela (`--mode tail`, 2 janelas finais), SHA `762b87c`:** 137 quadros, 5,480 s em ambas as faixas, corte no quadro 68 e nenhum corte exigindo confirmação visual — os mesmos números da sentinela de 25/11. Erro máximo de correspondência 0,938 contra limite de 4,0. Recibo em [MUSICAL_GPU_SENTINEL_2026-12-05.json](MUSICAL_GPU_SENTINEL_2026-12-05.json).
- **Plano integral (`--mode full`):** o planner fechou em **88 shots, 255,0 s**, ou seja, as 22 cenas com quatro janelas cada cobrindo a faixa inteira — o primeiro critério de aceite do P2·7.
- **Escopo:** a faixa é sintética, então a rodada valida quadros, os 21 cortes e a deriva A/V, não o musical como obra. Uma validação com música real é decisão à parte.

## Homologação E3 em SHA único — 05/12/2026

Rodada real na RTX 3060 12 GB (driver 620.73.04) com `app/env` no lock E3 — CUDA 13, Python 3.11.18, 309 pacotes — e os modelos quantizados (FLUX.2 klein 9B int8, Qwen3-8B, LTX-2.3 22B distilled int8, Gemma-3-12B), mais o LLM de planejamento e o `llama-server` CUDA. Recibo em [E3_GPU_ACCEPTANCE_2026-12-05.json](E3_GPU_ACCEPTANCE_2026-12-05.json), emitido do commit `4281717` com `git_dirty: false`.

- **Critérios de aceite:** 73/73 quadros no fluxo de 3 s (2,920 s de vídeo, 2,901 s de áudio) e 291/291 no master de três clipes (11,640 s em ambas as faixas). O reparo seletivo levou 74,9 s, regenerou só o clipe invalidado e manteve o SHA-256 dos dois reutilizados.
- **Rastreabilidade:** o recibo cita um commit que existe no repositório, então `tests/test_release_receipt_provenance.py` o aceita sem isenção. Os três recibos históricos de 25/11 continuam isentos, com a razão documentada.
- **Ressalva de medição:** o `planning_ms` de 105,7 s no fluxo de 3 s inclui o download do GGUF (5,3 GB) e do `mmproj` (1 GB) que o runner fez dentro do fluxo. O planejamento real foram 217 tokens a 60,06 tok/s, com TTFT de 668 ms e offload de 34/34 camadas — a velocidade do E2 está preservada, e o tempo de 11,1 s do recibo de 16/11 é o valor equivalente sem download.
- **Kernels ausentes:** o runtime reporta FlashAttention, SageAttention e Lightx2v NVFP4 indisponíveis e "H3 Sol Engine unavailable". Comparações de tempo com os recibos históricos precisam levar isso em conta.

## Acessibilidade e monitor H3 — 05/12/2026

A regra `label-has-associated-control` do `eslint-plugin-jsx-a11y` entrou no lint de `ui/` e acusou **153 violações reais** em 40 arquivos — o grep contava 276, porque um `<label>` que envolve o próprio controle é válido. Os números antigos do handoff (271 labels, 509 botões sem `aria-label`) também enganavam: a maioria desses botões tem texto visível.

- Labels apontam para o controle real (`id`/`htmlFor` por `useId`) ou viraram `span`/`div` quando eram títulos de seção; botões somente-ícone ganharam nome acessível; a zona de upload passou a ser um `<button>` real.
- A regra aceita `htmlFor` mesmo sem controle correspondente, então `ui/src/test/labelAssociation.test.ts` varre o JSX e falha quando o `id` não existe no arquivo. A guarda foi provada: com um `htmlFor` pendurado injetado, o eslint passa e ela falha.
- Teclado e foco: `QueuePage.test.tsx` (reordenação mantém o foco e anuncia a posição) e `EditorExportDialog.test.tsx` (abre com o nome do arquivo em foco, fecha com Escape, devolve o foco).
- `tests/test_h3_turbo_upstream_monitor.py` cobre o monitor H3 nos três casos pedidos pelo plano de 25/11: revisão idêntica, nova revisão e upstream indisponível — o último falha alto em vez de parecer "sem mudança".
- Verificação: eslint limpo em `ui/src` (com a regra nova), `tsc` limpo, 372 testes Vitest em 58 arquivos, contratos de controle e store, build dentro do orçamento de bundle, 1549 testes Python e 37 subtestes.

## Estabilização local em 25/11/2026

As mudanças desta rodada provisionam FFmpeg e ffprobe na CI, verificam os locks em job próprio e estabilizam a abertura e o diagnóstico do WebDriver. O Director passou a validar a remontagem antes da publicação, preservar cada master sob um nome distinto e recuperar um master já publicado quando o checkpoint do reparo foi interrompido. O histórico do briefing acompanha o rascunho por projeto. [Plano e aceite](../_reversa_forward/diagnostico-e-plano-2026-11-25.md)

A suíte Python do candidato passou com 1.525 testes e 37 subtestes. Passaram também 356 testes da UI e oito testes Rust do desktop. Os contratos dirigidos após a extração do bootstrap e da composição HTTP passaram com 35 testes. Quatro cenários Chromium cobrem o bundle de produção, erro de conexão ao trocar de projeto, retomada do Wizard e exportação.

O `.deb` e o AppImage passaram no primeiro uso, na atualização a partir do pacote anterior, na reprodução MP4 e na exportação nativa de 24 quadros com 1 s de áudio. O retorno ao `.deb` anterior preservou configuração, projeto, fila pausada, peso e histórico de pasta. [Evidências e condições de aceite](../_reversa_forward/diagnostico-e-plano-2026-11-25.md#execução-local-em-2511)

A RTX 3060 entregou 73 quadros no caso curto e 291 quadros antes e depois do reparo do master de três clipes. Só o clipe invalidado foi regenerado. Seguem pendentes a homologação em um único SHA no GitHub, o musical com geração integral, os ensaios de hardware E1/E2/E4 e o wheel da CLI. [Recibo E3](E3_GPU_ACCEPTANCE_2026-11-25.json)

A sentinela do musical gerou tomadas de 73 e 81 quadros para o trecho de 124–130 s. Ela revelou que o áudio externo podia exceder a duração do vídeo em 0,283 s e que o Director podia registrar a última tomada como master após a rejeição da montagem. As correções limitam a faixa à duração medida e mantêm as tomadas validadas para retomar. A remontagem dos arquivos reais publicou 154 quadros com áudio e vídeo de 6,160 s. Um ensaio separado de ajuste aos limites do roteiro entregou 150 quadros e 6,000 s com a mesma faixa. [Diagnóstico e plano](../_reversa_forward/diagnostico-e-plano-2026-11-25.md#execução-local-em-2511)

Os quatro smokes dos pacotes locais de `7808fc2`, as atualizações do runtime nos dois formatos e o retorno ao `.deb` anterior passaram. A opção de preservar o tempo das cenas entregou 6.375 quadros e 255 s de áudio com 88 trechos sintéticos. Os 21 cortes internos coincidiram com os quadros do roteiro. A suíte Python desta alteração passou com 1.527 testes e 37 subtestes, e a regressão adicional do offset de áudio no worker passou separadamente. [Proveniência e critérios](../_reversa_forward/diagnostico-e-plano-2026-11-25.md#execução-local-em-2511)

Os pacotes de `0978815` incluem o ajuste de duração. Ambos passaram no primeiro uso, na atualização, na reprodução e na exportação. O E0 foi instalado do zero e conferiu 289 pacotes. O retorno ao `.deb` de `7808fc2` preservou os dados do perfil. A sentinela em CPU confirmou o fim da faixa em 255 s e preservou o master aprovado durante a rejeição de uma tomada curta. Os quatro testes Chromium passaram em `c90eb92`, após o servidor de teste passar a montar o master com o encoder da produção. [Proveniência e resultados](../_reversa_forward/diagnostico-e-plano-2026-11-25.md#execução-local-em-2511)

O E3 passou também em `7808fc2` limpo na RTX 3060. O reparo de 149,65 s regenerou só a segunda tomada e preservou os hashes das outras duas. Os masters original e reparado têm 291 quadros e 11,640 s em cada faixa. [Recibo E3 de `7808fc2`](E3_GPU_ACCEPTANCE_2026-11-25_7808fc2.json)

O candidato local `b74b705` mantém o foco ao reordenar a fila e ao tentar abrir novamente um projeto após uma queda de conexão. O estado anunciado da fila usa a posição confirmada pelo servidor. Os seis cenários Chromium passaram, incluindo a reordenação por teclado em 430 e 1.440 px. [Resultados e condições de aceite](../_reversa_forward/diagnostico-e-plano-2026-11-25.md#execução-local-em-2511)

Os pacotes Linux de `b74b705` passaram no primeiro uso, na reprodução H.264, na exportação e na atualização a partir dos pacotes anteriores. O retorno ao `.deb` de `7808fc2` preservou peso, projeto, fila, histórico e configuração no perfil isolado. [Hashes e procedência](../_reversa_forward/diagnostico-e-plano-2026-11-25.md#execução-local-em-2511)

A sentinela em GPU no fim da faixa passou em `0978815`. As duas tomadas entregaram 137 quadros, 5,480 s em ambas as faixas e o corte no quadro 68. A inspeção confirmou a continuidade da personagem e do cenário. O ensaio integral de 22 cenas e 88 janelas está em andamento em `b74b705`. [Recibo da sentinela GPU](MUSICAL_GPU_SENTINEL_2026-11-25_0978815.json)

O verificador do musical passou com a sentinela real e com as 88 janelas sintéticas. A conferência dos cortes do master integral e o E3 em `b74b705` estão enfileirados. O workflow desktop passou a aceitar uma execução anterior como origem do `.deb` de atualização e reversão. A extração validada por hash e os três testes nativos passaram localmente com os pacotes de `7808fc2` e `b74b705`. A execução do novo fluxo no GitHub segue pendente. [Plano e evidências](../_reversa_forward/diagnostico-e-plano-2026-11-25.md#execução-local-em-2511)

O diretório de diagnóstico do desktop é configurado no primeiro passo do job. Os três workflows passam no `actionlint`. No musical, as primeiras 35 tomadas passaram nos testes de quadros e áudio. A coleta foi reanexada ao worker após a saída do monitor original, preservando a renderização em curso. [Medições e limites da coleta](../_reversa_forward/diagnostico-e-plano-2026-11-25.md#execução-local-em-2511)

## Atualização de duração, 06/11

[Correção e medição real](DURATION_BUDGET_2026-11-06.md): planejamento breve e piso de geração corrigidos. Pedido 3s: vídeo 2,76s, contêiner 2,89s, margem ±0,25s. Pacotes atualizados disponíveis; sessão instalada preservada por haver produção ativa.

# Estado validado — 06/11/2026

[Validação vigente](RELEASE_READINESS_2026-11-06.md). App 2.5.2 instalado e aberto; motor atualizado. Python 1.440 + 37 subtestes, UI 351 e Rust 8 aprovados. Produção e exportação reais concluídas. Pendência: orçamento de duração do planejamento.

---

## Registro histórico de 04/11

# Estado atual — 04/11/2026

Base: `main`, origem `56c1fbb` + o ciclo do pre-flight do Director (commitado e enviado), versão 2.5.2. O documento anterior está preservado em [histórico de validação](history/CURRENT_STATE_2026-10-22.md); seus PIDs, ambientes e resultados não descrevem automaticamente este checkout.

## Evidências desta rodada

- Python padrão no runtime instalado: **1.414 testes e 37 subtestes aprovados**, 12 ignorados, 63 desmarcados. `CUDA_VISIBLE_DEVICES=''` somente para a suíte CPU.
- UI atual: build, lint sem avisos novos, **341 testes Vitest (340 aprovados)** e contratos store/control aprovados. A única falha é `ui/src/components/Shell/QueuePage.test.tsx:151`, pré-existente e sem relação com este ciclo.
- **Pre-flight do Director** (`POST /api/v1/director/preflight`): o plano é precificado antes da fila — contagem de clipes, duração, quadros totais, tempo estimado a partir do histórico local de tempos da máquina, risco de OOM contra a política de memória do modelo e avisos acionáveis. 18 testes Python e 5 testes Vitest cobrem a aritmética de duração de clipe, a síntese do ETA, o casamento grosso por modelo/resolução e o contrato do endpoint. Detalhes em [handoff](../HANDOFF.md).
- **33 chunks JavaScript**, todos abaixo de 220.000 bytes; maior: 196.585 bytes. O limite agora reprova o build quando excedido.
- Backend isolado em `127.0.0.1:7870`, saúde/catálogo respondendo 200. Python 3.11.18, PyTorch 2.10.0+cu130, RTX 3060 12 GB reconhecida.
- Chromium: **4 testes aprovados** no conjunto final: shell, Director, setup e bundle de produção.
- Lock E3/CUDA 13/Python 3.11 com hashes: **300 pacotes instalados em ambiente independente** e imports reais aprovados. Metadados do decord corrigidos em rebuild explícito com código/biblioteca preservados; ver [instalação](INSTALLATION_VERIFICATION.md).

- Smoke de importação CPU em processos novos: **1 teste e 35 subtestes aprovados**. Corrigida consulta CUDA no import de T5 e na detecção de capacidade do runtime.

- E0: 282 pacotes CPU, boot HTTP e exportação por software exercitados. E1/E2/E4: 300 pacotes por ambiente, instalação estrita, compatibilidade e imports reais aprovados. Os perfis GPU desta revisão compartilham CUDA 13; isso não homologa desempenho em 4/8/24 GB. Ver [limites e reprodução](INSTALLATION_VERIFICATION.md).
- Pedidos de geração novos sem versão agora recebem a versão atual antes da preparação, preservando janelas explícitas na fila. Três testes de compatibilidade e prova no runtime CPU real passaram; migração de filas antigas preservada.
- Fluxo F2/probe suporta quadros finais gerados ou referência inicial de pausa, snapshots imutáveis de receita e verificação de duração nativa. S09 com início/fim manteve composição e cubo único, mas seu primeiro teste tinha 4,84 s; a margem de geração produziu 5,16 s válidos em S04. Endpoints ainda não garantem câmera estável no meio de S06.
- Exportação CPU revelou perda do último quadro: removida conversão FPS redundante. **Três renders reais a 24/30/60 fps aprovados** após a correção.

## Correções implementadas

- Bootstrap diferencia PyTorch ausente, CPU e CUDA funcional; não altera shims imutáveis nem desativa uma GPU funcional. Regressões em três processos independentes.
- Capacidades montadas uma vez. Cinema não inicializa o launcher ao importar seu router. CLI compartilha o módulo vivo `launch`, evitando duas instâncias do backend.
- Contrato HTTP conta ocorrências e prefixos reais. Seis rotas exclusivas do editor legado já viviam em `/api/v1/editor/timeline/api/v1/editor/...`; o teste anterior apagava o prefixo. Nenhuma URL foi alterada.
- Configurações parciais recebem defaults ausentes antes do boot, preservando valores e diretórios explícitos. Defaults e schema/parsing de parâmetros customizados e cinco funções temporais extraídos de `wgp.py` para serviços puros.
- Rotas de documentos/mídia do editor e biblioteca de outputs extraídas para routers independentes, com contratos HTTP de CRUD, workspace, paginação, favoritos e Range.
- Restauração de sidecars e submissão do Director extraídas e carregadas sob demanda; submissão do Studio extraída para slice síncrono para preservar o estado no clique. Store principal reduzido de 12.526 para 8.284 linhas; modularização ainda parcial.
- Fila, planejamento, mídia, short film, receitas, civitai e o novo pre-flight (`directorPreflightSlice`) vivem em slices próprios; o bootstrap do runtime WanGP ainda não foi separado de `app/launch.py`. A aritmética de duração de clipe passou a ter fonte única (`app/services/director/clip_schedule.py`), consumida pelo pipeline e pelo pre-flight.
- Bundles separados por responsabilidade, limite obrigatório, Node compatível declarado e CI atualizado para Node 22.
- Rascunhos tardios invalidados por workspace/versão do setup. Resposta vazia preserva os defaults do projeto em vez de apagar parâmetros recém-salvos.

## Nova produção real

O usuário autorizou uma produção nova. Receita e evidências ficam em `app/outputs/validation-2026-10-30/`, ignorado pelo Git.

- S11 do probe v3 passou lentes, escala, cubo e separação em vídeo. Na receita v10, S04 passou também duração nativa (5,16 s) e inspeção da mão direita; S06 reprovou por zoom no meio, apesar de endpoints corretos. S09 também passou duração/cubo/separação/câmera; S07 reprovou lentes em 8/129 quadros.
- Preflight Qwen3 Voice Design PT-BR e quatro falas V01–V04: concluídos com WAVs reais e recibos SHA-256. V01 reutiliza o recibo de preflight após conferir igualdade exata do pedido.
- Primeiro lote completo: música, duas âncoras, 12 imagens e 12 vídeos concluídos; **31 recibos reais**. Reprovou 14 verificações de planos, antes de efeitos/master. Evidências preservadas em `film-v1/`.
- Probes novos corrigem enquadramento frontal, mão direita e encaixe inferior do pedestal. A validação em movimento segue em andamento; S06 v14 passou câmera fixa e transportou o cubo; o usuário autorizou perfil natural, com revisão da cabeça/identidade ainda necessária. Nenhum master novo foi aprovado.
- Detector de bulbo deixa de confundir madeira com luz. Ausência de bulbo mensurável é evidência indisponível, nunca separação comprovada. Gates de rosto cobrem imagens e vídeos dos planos que enquadram o rosto; macros de mão são identificados explicitamente.

O master v10 de 22/10 é histórico, não veio no clone e **já havia sido reprovado por revisão humana**, conforme [handoff v11](HANDOFF_V11.md). A avaliação artística do novo master precisa ser humana e vinculada ao hash; testes técnicos não a substituem.

## Continuidade

O objetivo **“ataque todos os pontos de atenção” permanece ativo**. Restam modularização dos arquivos centrais, benchmarks nos hardwares dos perfis, filme completo e revisão final. Ver [lista de retomada](TODO_RETOMADA.md) e [checkpoint operacional](../_reversa_forward/correcoes-2026-10-30/ESTADO.md).

Decisão de 30/10: S06 pode caminhar de perfil, preservando cabeça e identidade. Ocultação de lentes não prova perda de cabeça; o relatório registra revisão necessária. Stills frontais e âncora mantêm contagem exata. Duas tentativas S02 falharam por LM Studio concorrente usando9,38GiB; usuário autorizou descarregar seu modelo, executado e confirmado. Retomada v17 com parâmetros originais; nenhum master novo aprovado. Ver checkpoint para jobs e testes mais recentes.
