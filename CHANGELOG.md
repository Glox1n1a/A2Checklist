# Changelog

Registre alterações concluídas de forma objetiva. Atualizações futuras ficam em
**Não lançado** até a definição explícita de uma nova versão. A versão do
aplicativo não acompanha automaticamente pushes nem a versão do esquema SQLite.

## Não lançado

### Atualizador — 2026-12-01

- Consulta assíncrona ao GitHub Releases ao abrir o app instalado, com botão
  Atualizar somente para versão estável maior, compatível e assinada.
- Download HTTPS com limite, verificação Ed25519/SHA-256 e tratamento de falhas
  de rede, pacote inválido e erros de gravação, sem bloquear o uso offline.
- Auxiliar autossuficiente para aguardar o encerramento, salvar snapshot SQLite
  e arquivos instalados, executar o Inno e reabrir com confirmação de saúde.
- Recuperação inicial de arquivos/banco e diário de operações interrompidas;
  primeiras edições bloqueadas até o supervisor confirmar a atualização.
- Verificação manual em Sobre esta versão e textos PT-BR/EN; a atualização não
  fecha o app se uma edição não puder ser validada ou salva.
- Automação local de geração, assinatura e ensaio Windows com AppId/perfil QA;
  workflow de testes sem publicação ou upload de binários.
- Chave pública empacotada e privada local ignorada pelo Git. Versão e esquema
  mantidos. Nenhuma Release ou instalador foi publicado.

## 1.1.0 — 2026-12-01

### Adicionado

- Sanctuary: Ludra / Santuário: Ludra como grupo recolhível ao final da lista,
  com checkbox individual e reset semanal às quartas-feiras, 04:00 de Brasília.
- Stacked Odyle Energy / Energia Odyle Adicionais no grupo Account Odyle Energy:
  saldo individual manual de 0 a 2000, persistente, sem recuperação ou reset.
- Daily Dungeon / Masmorra Diária após Ludra, com estados compartilhados:
  tickets de 0 a 14 (inicial 14), adicionais manuais de 0 a 30 e conclusão.
  A conclusão apresenta Concluído/Completed nos dois saldos sem alterá-los.
  O reset semanal restaura 14 tickets e desmarca a conclusão, mantendo adicionais.
- Testes de limites, compartilhamento sem gravações duplicadas, ciclo semanal,
  migração, rollback, persistência, traduções e alinhamento da matriz.

### Alterado

- Ascension Trial / Rito de Ascensão passa a acompanhar 0 a 3 por personagem:
  marcar define 3/3, desmarcar define 0/3, e edições parciais desmarcam sem zerar.
- Migração transacional para o esquema SQLite 5 converte o checkbox antigo
  do Rito uma única vez, amplia as restrições dos saldos compartilhados e
  inicializa os novos campos preservando personagens, progresso e metadados.
- Weekly Transcendence permanece aberto ao marcar 9x; dependências entre os
  marcos, reset e expansão/recolhimento manuais são preservados.
- Versão do aplicativo incrementada para 1.1.0 por adicionar funcionalidades
  compatíveis, com migração dos perfis existentes. Não foi criado instalador
  nem publicada GitHub Release nesta atualização.

## 1.0.0 — 2026-12-01

### Funcionalidades presentes

- Aplicativo desktop local e offline para Windows x64, com tema escuro roxo,
  matriz de personagens lado a lado e grupos de atividades recolhíveis.
- Interface em PT-BR e EN, seleção de idioma e nomes de classes traduzidos.
- Cadastro, edição e exclusão de personagens com UUIDs independentes, nomes
  opcionais e ordem preservada.
- Registro de energia, tickets, checkboxes, duração manual de Reshanta,
  participações de Abyss Siege e marcos de Weekly Transcendence.
- Recuperações de energia e tickets, resets automáticos, processamento do
  período offline e apresentação dos horários no fuso local do PC.
- Estados compartilhados das duas atividades Por Servidor e dependências dos
  marcos semanais, com validações e salvamento automático em SQLite.
- Migração transacional do identificador legado Mage para Sorcerer, exibido
  como Sorcerer em EN e Mago em PT-BR, preservando dados e nomes personalizados.
- Scripts para gerar runtime privado e instalador Windows por usuário com
  atalhos, ícone de borboleta, atualização e desinstalação que preservam o perfil.
- Suíte de testes de interface, persistência, validação, traduções, migração,
  regras temporais e contratos da distribuição.

### Publicação inicial do código

- Integração dos fontes, recursos, traduções, testes, dependências e scripts ao
  repositório público existente, preservando o commit inicial e seu README.
- Versão 1.0.0 centralizada em `__version__`, usada pelo pacote, pelos metadados
  Qt, pelo diálogo Sobre esta versão e pelos scripts de executável e instalador.
- README ampliado, guia de contribuições e instruções permanentes em AGENTS.md
  para verificações, documentação, commit e push após alterações autorizadas.
- Exclusões no Git para dados privados, perfis, credenciais, caches e arquivos
  gerados. Nenhum instalador ou GitHub Release integra esta publicação.
