# Retomada — objetivo ativo em 30/10/2026

## Defeitos e gates

- [x] Corrigir bootstrap sem PyTorch, preservando CPU/CUDA funcional.
- [x] Remover capacidades duplicadas e efeitos de importação do router de cinema.
- [x] Verificar unicidade de rotas considerando prefixos reais.
- [x] Corrigir boot com configuração parcial e testar preservação de valores.
- [x] Executar suíte Python padrão: 1.169 testes aprovados (incluindo a política de perfil).
- [x] Reduzir todos os chunks abaixo de 220 kB e tornar o limite obrigatório.
- [x] Alinhar Node/CI às dependências atuais.
- [x] Corrigir corrida de rascunho vazio contra setup recém-salvo.
- [x] Encerrar última rodada build/lint/Vitest/contratos/navegador após a correção.
- [x] Concluir smoke de importação no runtime instalado, inclusive com CUDA indisponível.

## Modularização

- [x] Extrair restauração de sidecars/Director sob demanda e submissão do Studio em slice síncrono.
- [x] Extrair rotas de documentos/mídia do editor, biblioteca de outputs, defaults/schema e funções temporais de `wgp.py`.
- [x] Concluir fronteiras do store: geração, catálogo, mídias (`mediaOutputsSlice`), fila (`directorQueueSlice`), short film (`shortFilmSlice`), planning/storyboard do Director (`directorPlanningSlice`), presets/receitas (`recipesSlice`), civitai (`civitaiSlice`); preservando API pública, cancelamento e proteção de respostas tardias.
- [x] Concluir fronteiras do launcher: catálogo/LoRAs (`loras.py`), mídia/áudio (`audio.py`), civitai (`civitai.py`), tools de acabamento (`tools.py`); mantendo composição e lifecycle no ponto de entrada e validando 100% dos contratos via `tests/test_route_contract.py`.
- [ ] Separar bootstrap/configuração/registro e execução do runtime WanGP onde houver fronteiras coesas. Reduzir linhas não prova modularização concluída.
- [x] `g4-undo-director`: histórico de edição do briefing em `ui/src/stores/directorBriefingHistory.ts`, com desfazer/refazer e descarte de revisão incompatível cobertos por `ui/src/stores/workspaceDraftSnapshots.test.ts`.
- [x] `g5-a11y`: 153 labels associados ao controle real (ou convertidos em `span`/`div` quando eram títulos de seção), botões somente-ícone com nome acessível, zona de upload como `<button>` real, e `label-has-associated-control` como gate de lint com a guarda `ui/src/test/labelAssociation.test.ts` contra `htmlFor` pendurado. Teclado e foco cobertos por `QueuePage.test.tsx` e `EditorExportDialog.test.tsx`.
- [ ] Fechar as fronteiras restantes do gauntlet: `g6-modularizacao`, `g7-ci-browser` (os testes de navegador existem e a CI os roda em job dedicado; a suíte padrão os desmarca com `-m 'not browser'` — decisão de política) e `g8-docs`. O pre-flight do Diretor (`g3`) está entregue.

## Instalação e produção

- [x] Instalar runtime CUDA real e confirmar GPU.
- [x] Resolver lock E3/CUDA 13/Python 3.11 com hashes e instalar 300 pacotes independentemente.
- [x] Corrigir empacotamento do decord com versão local explícita, SHA-256 e rebuild determinístico. Todos os 300 pacotes passam na compatibilidade; 37 arquivos runtime idênticos e decodificação real comprovados.
- [x] Instalar E0–E4 separadamente com hashes e verificar compatibilidade/imports; E0 com boot/export software.
- [ ] Medir geração nos hardwares E1/E2/E4; os locks atuais compartilham CUDA 13 e não comprovam os alvos CUDA históricos.
- [x] Gerar preflight PT-BR e quatro falas reais.
- [x] Gerar música, âncoras, 12 imagens e 12 vídeos no lote inicial (reprovado, evidências preservadas).
- [ ] Corrigir continuidade em imagens/vídeos nos probes antes de novo lote; gerar cinco efeitos e master.
- [ ] Gerar master e executar portas técnicas; preservar recibos válidos em retomadas.
- [ ] Apresentar master para revisão artística humana e registrar contra seu SHA-256.
- [ ] Revisar diff, documentação e testes finais antes de declarar conclusão.

## YuE (modelo de música)

- [x] Integrar o YuE v1 ao catálogo, à UI, aos guias de songwriting e à matriz de capacidades (`857dd5d`).
- [ ] Fechar a geração de ponta a ponta e guardar o WAV de validação em `app/outputs/validation-2026-11-04/` (o Stage 1 levou mais de 20 min na RTX 3060 com o perfil conservador).
- [x] Perfil de memória e orçamento de VRAM específicos para o YuE: o def declara `"memory_profile": 2` e `"vram_budgets"` (transformer 50% / transformer2 20%), honrados por `wgp.compute_profile` e `wgp.init_pipe`.
- [x] Expor `yue_run_n_segments` e `yue_segment_duration` na UI, e corrigir o slider de duração (o YuE não tem duração nativa). O def do handler declara `music_segment_controls` (limites e padrões vindos do catálogo), o Studio mostra os dois campos com a duração derivada, e a submissão envia os knobs mais a duração que eles produzem em vez do `duration_seconds` inventado que o pipeline ignorava. O YuE não declara `duration_slider`, então não há slider a corrigir; o `yue_max_new_tokens` cresce junto com o segmento pedido, para o Stage 2 não falhar com um erro sobre um knob que a UI não expõe.
- [ ] Avaliar o YuE2 (upstream) quando o `mmgp` puder ir a 4.5.0 — material em `_reversa_forward/yue2-port-2026-11-04/`.

Detalhe em [docs/HANDOFF_YUE_MUSIC.md](HANDOFF_YUE_MUSIC.md).

## Falhas do Director e Plano de Otimização (E0–E3)

- [x] Diagnosticar as três falhas correlatas do print (Clip 2 "Failed", banner genérico, "Try again" com HTTP 400) contra o código e o runtime vivo: erro real descartado em `launch.py`/`wgp.py`, `oom_info` nunca populado nesse caminho e lookup do estado do pipeline raso demais em `director_pipeline.py`.
- [x] Preservar a mensagem real do worker em `job["error"]` e anexar `oom_info` no ramo `cmd == "error"` de `app/launch.py`; incluir a causa crua nas mensagens VRAM/RAM de `app/wgp.py`.
- [x] Achatar o lookup do estado do pipeline em uma única fonte de verdade, cobrindo `out_dir/<sub>/.director/<pid>/` a partir da raiz de projetos.
- [x] Fazer o retry por clip do `ImagePromptsReview` usar o caminho client-side (fluxo v2) e mostrar a falha no banner em vez de engolir no `console.error`.
- [x] Cobrir os três pontos com testes (pytest para erro/`oom_info` e para o lookup; vitest para o retry por clip) e rodar pytest, vitest, tsc e build.
- [x] **E0 (`d4f9314`):** estabelecer os 3 projetos de referência, recibos determinístico e GPU (`docs/E0_BASELINE_RECEIPT.json`, `docs/E0_GPU_BASELINE_2026-11-16.json`) e job `wizard-browser` na CI.
- [x] **E1 (`e0bfe29`):** entregar diagnóstico acionável sem vazamento de segredos (F3), validação `ffprobe` com recibos `.validation.json`, quarentena `.failed.*.mp4` e correção da entrega de `73/73` quadros no LTX-2.3 (F4), e retomada/reparo seletivo com preview `/repair/preview` (F1).
- [x] **E2 (`45f8314`):** acelerar LLM local na Linux/RTX 3060 com `llama-server` CUDA 12.8 (`10,18` → `56,55–73,47 tok/s`, planejamento 3s `60,57 s` → `11,09 s`) e isolamento de prefix cache (F2), mais gestão de ciclo de vida de VRAM por etapa em `model_lifecycle.py` (F5).
- [x] **E3:** expandir F6 (`tests/test_wizard_e2e_browser.py`) com OOM/retomada/mídia inválida/reparo seletivo/exportação, homologar fluxos 3s e 3-clipes na RTX 3060 (`docs/E3_GPU_ACCEPTANCE_2026-11-16.json`) e gerar pacotes `.deb` e `.AppImage` da revisão final.

Detalhe em [docs/HANDOFF_DIRECTOR_FALHAS.md](HANDOFF_DIRECTOR_FALHAS.md).

Histórico anterior: [history/TODO_RETOMADA_legacy.md](history/TODO_RETOMADA_legacy.md).
