# Changelog

Registre alterações concluídas de forma objetiva. Atualizações futuras ficam em
**Não lançado** até a definição explícita de uma nova versão. A versão do
aplicativo não acompanha automaticamente pushes nem a versão do esquema SQLite.

## Não lançado

Sem alterações registradas após a versão 1.0.0.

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
