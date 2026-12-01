# Instruções do projeto A2Checklist

## Escopo e preservação

- Preserve a aparência aprovada, os fluxos, os dados e as regras do aplicativo,
  salvo quando a alteração solicitada tratar explicitamente desses pontos.
- A fonte única da versão é `src/aion_checklist/__init__.py`. A versão atual é
  1.1.0. Não aumente a versão automaticamente nem a confunda com o esquema SQLite.
- Leia o README e o CONTRIBUTING antes de alterar fluxos de desenvolvimento ou
  distribuição. Não escolha uma licença sem decisão do usuário.
- Não publique bancos SQLite, WAL/SHM, backups, perfis reais/demonstrativos/
  temporários, credenciais, tokens, arquivos `.env` privados, chaves de assinatura,
  ambientes virtuais, caches, logs, diretórios de build/distribuição ou binários
  gerados. Não apague esses arquivos do computador para retirá-los do Git.

## Regra permanente de commit e push

Após concluir qualquer alteração solicitada neste projeto — funcionalidade,
correção, ajuste visual, tradução, documentação ou adição de atividade — execute
as verificações apropriadas, revise o diff, atualize o CHANGELOG e a documentação
afetada, faça um commit descritivo e execute git push para a branch de trabalho
vinculada ao origin https://github.com/Glox1n1a/A2Checklist.

O usuário autoriza esse fluxo sem nova confirmação a cada atualização. Envie
somente alterações concluídas e validadas. Preserve dados privados e alterações
alheias à tarefa. Respeite proteções de branch e exigências de pull request. Não
use force push. Se houver impedimento, preserve o trabalho local e informe o
que ficou pendente.

Pedidos somente de análise, planejamento ou elaboração de prompt não autorizam
alterações, commits ou push. Publicar código não autoriza criar Releases,
publicar instaladores ou fazer merge automático de PRs.

## Verificações e documentação

1. Implemente a alteração solicitada, sem refatorações alheias ao escopo.
2. Execute as verificações pertinentes. A suíte padrão no Windows é:

   ```powershell
   .\.venv\Scripts\python.exe -X utf8 -W error::ResourceWarning -m unittest discover -s tests -v
   ```

   Use somente perfis isolados; nunca teste migrações nos dados pessoais.
3. Atualize o CHANGELOG com adições, correções e alterações reais. Use a data
   real da entrega. Preserve entradas históricas e não invente versões.
   Após 1.0.0, registre em **Não lançado** até haver definição de nova versão.
4. Atualize o README se funcionalidades, instalação, configuração ou uso forem
   afetados, além das demais instruções impactadas. Inclua a documentação no
   mesmo commit ou conjunto de commits da alteração.
5. Revise o diff e prepare somente os arquivos relacionados à tarefa. Não faça
   commits vazios nem push de cada edição intermediária.
6. Faça um commit descritivo e push para a branch apropriada. Confirme o aceite
   do push e informe resumo, branch, hash curto e link do commit.
7. Se a principal estiver protegida, use uma branch `codex/` e abra um PR,
   respeitando as proteções. Não faça merge automático.
8. Se o remoto tiver avançado, examine e integre as mudanças sem sobrescrever
   trabalho. Peça orientação somente se um conflito exigir decisão que não
   possa ser inferida da tarefa.

Se testes relevantes falharem, não apresente a atualização como pronta. Se
faltarem autenticação, permissão ou conexão, preserve o trabalho local e
informe claramente se commit e push foram concluídos ou ficaram pendentes.

## Atualizador e assinatura

- Leia `docs/ATUALIZACOES.md` antes de alterar a distribuição ou o atualizador.
- Nunca substitua automaticamente a chave pública. A chave privada em
  `.update-signing/` não é versionada, empacotada nem enviada a serviços.
- Testes usam chaves efêmeras e perfis isolados. O ensaio do instalador usa AppId
  QA separado, pasta dentro de `artifacts` e nenhum dado pessoal.
- `tools/prepare_update.py` prepara arquivos locais. Publicar cada Release e
  instalador depende de autorização explícita; não acrescente publicação ou
  upload de binários aos workflows de push/PR.
