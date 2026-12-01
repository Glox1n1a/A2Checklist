# Atualizador do A2Checklist

PyInstaller e Inno Setup continuam responsáveis pelo aplicativo e instalação
por usuário. A versão permanece em `src/aion_checklist/__init__.py`; o esquema
SQLite tem numeração independente. A implementação está em **Não lançado**, sem
incremento automático nem publicação de Release.

## Uso

O executável instalado consulta a última Release estável de
`Glox1n1a/A2Checklist` sem token, em segundo plano a cada abertura. Não repete a
consulta na mesma sessão, exceto em **Sobre esta versão > Verificar atualizações**.
Ignora rascunhos, pré-lançamentos e versões iguais/menores. Falhas automáticas
de rede não abrem diálogos nem impedem o uso offline.

Uma atualização maior, compatível e assinada apresenta **Atualizar** no rodapé.
O download mostra progresso. Após a verificação, o app confirma o salvamento,
fecha, instala e reabre. Entrada inválida ou falha de gravação impede o fechamento
para atualização. PT-BR/EN, estilos, matriz e menus existentes são preservados.

Nos fontes, use `run.py --settings-dir artifacts/perfil-atualizador
--check-updates` para consultar com dados isolados. A instalação automática é
bloqueada nos fontes e pasta de build sem instalação. `--no-update-check`
desativa a consulta automática naquela execução, mantendo a ação manual.
O modo histórico `--demo` não consulta atualizações.

Usuários existentes precisam instalar uma vez o primeiro instalador com o
atualizador. Executáveis antigos sem esse mecanismo não o recebem remotamente.

## Segurança

HTTPS e manifesto Ed25519 vinculam versão, produto, plataforma, esquemas,
tamanho/SHA-256 do instalador e hash do inventário do runtime. As URLs devem
corresponder ao repositório e à tag esperados. Metadados remotos não fornecem
comandos, argumentos, pastas de instalação ou caminhos de perfis.

Uma Release autorizada precisa conter:

- `A2Checklist-Setup.exe`: instalador completo.
- `A2Checklist-update.json`: manifesto assinado sem dados privados.
- `SHA256SUMS.txt`: hashes adicionais, que não substituem a assinatura.

A assinatura Ed25519 não é um certificado Authenticode do Windows. Nenhum
certificado pago foi contratado. Os executáveis podem continuar sujeitos a
avisos/bloqueios do Windows, que não são contornados. Se uma assinatura
Authenticode for adotada, aplique-a antes dos hashes e do manifesto final.

`.update-signing/publisher-private.pem` é privado, ignorado pelo Git e ausente
dos pacotes; guarde backup seguro fora do projeto. Só o publicador deve acessá-lo.
O app e auxiliar incluem apenas `updates/publisher.pub`. Não substitua essa
identidade nas próximas versões. `tools/update_keys.py --initialize` é somente
para uma inicialização nova; rotação de chave exige transição planejada.

## Instalação e recuperação

Downloads parciais nunca são executados. O auxiliar autossuficiente é copiado
para `<perfil>/updates/<identificador>/`, fora da árvore substituída. Ele
revalida o instalador, verifica o processo original pelo caminho e aguarda seu
encerramento. Um mutex por instalação impede novas aberturas durante a operação.
Não existe serviço, elevação automática, Git ou Python externo.

Após fechar, são salvos os arquivos pertencentes à instalação, arquivos do
desinstalador e snapshot SQLite consistente pela API de backup. Arquivos de
usuário desconhecidos e outros perfis não são removidos. O Inno mostra progresso,
sem reiniciar o PC nem forçar encerramento de outros aplicativos.

Inventário e hashes do novo runtime são conferidos. A primeira abertura fica
sem edição até confirmar versão, esquema, integridade SQLite e chaves
estrangeiras ao supervisor. Falhas iniciais restauram os arquivos e o banco
anteriores, sem descartar edições posteriores à atualização. Após a confirmação,
não há downgrade automático: restaurar um backup antigo poderia perder progresso.

O diário `job.json` identifica operações interrompidas. Se o app ainda inicia,
aciona a recuperação antes de abrir/migrar o perfil. Se seu runtime ficou
indisponível, abra o `A2Checklist-Updater.exe` guardado na pasta da operação em
`updates`; sem argumentos, essa cópia tenta recuperar a operação. Ela inclui
seu próprio runtime. Não use a cópia da pasta de instalação para esse fim.

Backups e logs permanecem locais para recuperação. Não apague operações
incompletas nem arquivos enquanto o auxiliar estiver ativo. Falta de espaço,
permissões ou bloqueios podem exigir intervenção local; nesse caso o auxiliar
informa a pasta da operação e não declara sucesso nem apaga o snapshot.

## Preparação e testes locais

Com ambiente e compilador preparados, execute `Preparar Atualizacao.cmd`, ou:

```powershell
.\.venv\Scripts\python.exe -X utf8 tools\prepare_update.py
```

O comando testa, gera app/auxiliar/instalador, assina e executa ensaio Windows.
Não publica nem envia arquivos. Para repetir só o ensaio com o build pronto:

```powershell
.\.venv\Scripts\python.exe -X utf8 tools\verify_installer.py
```

O ensaio usa `TestInstall`, outro AppId, grupo do menu Iniciar e perfil sintético
dentro de `artifacts/updater`. Verifica PATH sem Python, auxiliar congelado,
instalação, atualização, reinício, rollback e desinstalação preservando o perfil.
A versão anterior do inventário é simulada como `0.9.0`; app, auxiliar e
instaladores são reais da versão atual. Não representa um produto histórico
0.9.0 nem um teste em máquina virtual limpa.

Os testes do botão e da rede usam respostas simuladas. Não é preciso publicar
uma Release para testar assinaturas e erros. Sem Release estável maior e válida,
o botão fica oculto no app real.

## Publicação após autorização

1. Aprove a versão em `__version__`, documentação e changelog.
2. Execute a preparação completa e revise `artifacts/updater` e `dist/release`.
3. Somente depois de autorização explícita, publique Release estável com tag
   `v<versão>` e os três arquivos públicos. ZIPs de fontes não servem como update.
4. Preserve assets publicados; correções posteriores usam nova versão.

O workflow `Windows tests` roda em push/PR ou manualmente, com leitura apenas.
Não recebe a chave privada, publica Releases ou envia binários.

Referências oficiais: [Qt Network](https://doc.qt.io/qt-6/qnetworkaccessmanager.html),
[Ed25519](https://cryptography.io/en/latest/hazmat/primitives/asymmetric/ed25519/),
[GitHub Releases](https://docs.github.com/en/rest/releases/releases),
[Inno Setup](https://jrsoftware.org/inno-setup/documentation/topic_setupcmdline.htm)
e [SQLite Backup](https://www.sqlite.org/backup.html).
