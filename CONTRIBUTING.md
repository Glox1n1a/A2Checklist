# Como contribuir com o A2Checklist

O repositório [Glox1n1a/A2Checklist](https://github.com/Glox1n1a/A2Checklist) é
público. Qualquer pessoa pode consultar o código e criar um fork pelo GitHub.
As contribuições devem ser enviadas por pull request (PR).

## Fluxo de contribuição

1. Crie um fork do repositório no GitHub e clone seu fork.
2. Crie uma branch para a alteração a partir da versão atual de `main`.
3. Implemente uma alteração com escopo claro. Preserve dados existentes,
   traduções e regras do aplicativo, salvo quando a proposta tratar
   explicitamente desses pontos. Não inclua alterações alheias à proposta.
4. Prepare o ambiente conforme o README e execute os testes:

   ```powershell
   .\.venv\Scripts\python.exe -X utf8 -W error::ResourceWarning -m unittest discover -s tests -v
   ```

5. Atualize o `CHANGELOG.md` em **Não lançado**, com um resumo objetivo do que
   foi adicionado, corrigido ou alterado. Atualize o README quando funcionalidades,
   instalação, configuração ou uso mudarem, e outras instruções afetadas.
   Inclua a documentação no mesmo commit ou conjunto de commits da alteração.
6. Revise o diff e os arquivos preparados para commit. Nunca inclua bancos
   SQLite, WAL/SHM, backups, perfis, credenciais, tokens, arquivos `.env` privados,
   chaves de assinatura, ambientes virtuais, caches, logs ou saídas de build.
   Recursos e fixtures sintéticos definidos nos fontes e testes fazem parte
   do projeto; dados de perfis executados localmente não fazem.
7. Faça um commit descritivo e envie sua branch ao seu fork.
8. Abra um PR com destino à branch principal `main` de `Glox1n1a/A2Checklist`,
   explicando a alteração, sua motivação e os resultados das verificações.

PRs passam por revisão. Não existe garantia de aprovação ou merge. O mantenedor
pode solicitar ajustes. O fluxo de contribuição não concede acesso direto de
escrita ao repositório e não realiza merge automático. Respeite proteções de
branch e exigências de revisão; nunca use force push para substituir o histórico
do projeto.

## Versões e compatibilidade

A versão atual é **1.1.0**, definida em
`src/aion_checklist/__init__.py`. Não aumente a versão automaticamente a cada
push. Registre alterações em **Não lançado** até o mantenedor definir a próxima
versão. Não invente versões anteriores nem reescreva entradas históricas.

A versão do esquema SQLite é independente da versão do aplicativo. Alterações
de persistência exigem migrações transacionais e verificações de preservação dos
dados. Identificadores internos, nomes personalizados e traduções têm funções
distintas; não faça substituições indiscriminadas.

Publicar código não autoriza criar GitHub Releases, publicar instaladores ou
fazer merge automático de PRs. Os scripts de geração estão disponíveis no
repositório, mas seus arquivos gerados permanecem locais.

O atualizador está documentado em [docs/ATUALIZACOES.md](docs/ATUALIZACOES.md).
Testes usam chaves efêmeras e não precisam da chave privada oficial. Não
substitua `updates/publisher.pub` para preparar contribuições. Nunca inclua
chaves privadas, snapshots ou diários locais em PRs. `Preparar Atualizacao.cmd`
gera e testa arquivos locais; publicar cada Release e instalador continua
exigindo autorização explícita. Push e workflow de testes não publicam.

## Licença

Nenhuma licença foi definida para este projeto. A visibilidade pública e a
possibilidade de criar um fork no GitHub não significam autorização para
qualquer uso. A decisão sobre a licença cabe ao mantenedor; não adicione ou
substitua uma licença sem essa decisão.
