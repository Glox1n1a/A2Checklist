# A2Checklist

Projeto do Checklist do Aion 2.

**Versão atual: 1.1.0.** Aplicativo desktop local e offline para Windows x64.
O instalador único é
**A2Checklist-Setup.exe**, gerado com PyInstaller e Inno Setup.

Este é o repositório público do projeto: [Glox1n1a/A2Checklist](https://github.com/Glox1n1a/A2Checklist).
Esta publicação contém o código-fonte, recursos, traduções, testes e scripts de
geração. Nenhum instalador ou executável é publicado nesta entrega; os caminhos
em `dist/` abaixo são saídas geradas localmente.

## Instalar e abrir

Abra `dist/release/A2Checklist-Setup.exe` e siga a instalação por usuário.
Depois, use **A2Checklist** no menu Iniciar ou na área de trabalho, se escolhido.
O instalador oferece iniciar o aplicativo ao concluir. Não é necessário
executar o instalador a cada uso nem instalar Python ou .NET separadamente.

A instalação padrão fica em `%LOCALAPPDATA%/Programs/A2Checklist`.
O runtime Python, Qt/PySide6, SQLite, bibliotecas C++, recursos, traduções e
base IANA ficam privados nessa instalação. Não são instaladas ferramentas
de desenvolvimento no computador do usuário.

`dist/release/A2Checklist.zip` contém somente o instalador e `LEIA-ME.txt`.
Código, capturas, evidências, perfis, bancos e scripts de desenvolvimento
não integram a distribuição. Atalhos apontam diretamente para A2Checklist.exe.

Na primeira abertura, escolha PT-BR ou EN. Um cadastro novo começa vazio.
A engrenagem mantém sua única opção de idioma. O nome do personagem é
opcional; nomes e classes podem se repetir, sem limite de nove personagens.

## O que funciona

- Cadastro, edição de nome e exclusão com confirmação. Cada personagem tem um UUID próprio, independente do nome e da classe.
- Checkboxes, energia de 0 a 840, tickets de 0 a 14, duração manual de Reshanta de `00:00:00` a `03:00:00` e participações de Abyss Siege de 0 a 3.
- Energia e tickets começam sem valor, com solicitação do saldo inicial. Isso é diferente de saldo zero.
- Recuperação de energia na grade fixa, com teto de 840, pausa no limite e contagem regressiva até o próximo crédito quando ativa.
- Recuperação diária de tickets, com teto de 14 e sem crédito semanal adicional.
- Resets semanais e de Abyss Siege, inclusive durante períodos em que o aplicativo esteve fechado.
- Os dois checkboxes **Per Server** têm um único estado por atividade. Marcar ou desmarcar qualquer coluna atualiza todas, incluindo personagens adicionados depois. Não existe divisão por servidor.
- **Daily Dungeon / Masmorra Diária** também tem três estados compartilhados: tickets restantes (0–14, inicial 14), adicionais (0–30, inicial 0) e conclusão. Editar em qualquer coluna atualiza todas. Marcar apresenta **Concluído / Completed** nos dois saldos, preservando os números; desmarcar volta a apresentá-los. Não existe consumo ou recuperação diária automática. Novos personagens recebem os estados atuais, e excluir personagens mantém esses estados globais.
- Todos os demais valores são individuais. Excluir um personagem remove somente seu progresso individual e preserva os cinco estados compartilhados.
- **Stacked Odyle Energy / Energia Odyle Adicionais:** campo manual de 0 a 2000, dentro de Account Odyle Energy, persistente e sem reset ou recuperação. Não interfere na energia principal de 0 a 840.
- **Ascension Trial / Rito de Ascensão:** contador individual de 0 a 3 com checkbox. Marcar define 3/3; desmarcar define 0/3. Editar para 3 marca; 0, 1 e 2 desmarcam preservando o valor digitado.
- **Sanctuary: Ludra / Santuário: Ludra:** checkbox individual com reset semanal, em grupo recolhível após Weekly Transcendence. Daily Dungeon aparece em seguida, sem reorganizar as atividades existentes.
- **Weekly Transcendence:** marcar 6x marca 3x; marcar 9x marca 3x e 6x. Desmarcar um marco inferior desmarca os superiores. Desmarcar 9x mantém 3x e 6x. Marcar 9x mantém o grupo aberto; expansão e recolhimento continuam manuais.
- Marcar Reshanta ou Abyss Siege oculta o respectivo campo; desmarcar restaura a exibição do valor anterior. O checkbox não altera o valor armazenado.
- Entradas inválidas mostram uma mensagem no idioma escolhido e preservam o último valor válido. A validação também existe nas regras de negócio, antes de gravar no banco.
- Salvamento após uma breve pausa na digitação de um valor válido, ao confirmar/sair do campo e ao fechar a janela. Checkboxes e operações de personagens são gravados imediatamente.
- Restauração de personagens, ordem, nomes, saldos, durações e checkboxes ao reabrir. A troca de idioma preserva o progresso.
- Matriz com nomes de atividades fixos na rolagem horizontal e cabeçalhos fixos na vertical; tema escuro roxo e Cambria Math com fallback. Nightmare Dungeon Tickets e Ascension Trial usam os mesmos menus recolhíveis das demais atividades.

## Traduções e compatibilidade de classes

Os nomes de atividades e classes são exibidos no idioma selecionado, conforme os catálogos `pt_BR.json` e `en.json`. Nomes personalizados nunca são traduzidos; sem nome personalizado, o cabeçalho usa a classe traduzida.

O identificador interno e persistido da classe é **Sorcerer**, exibido como **Sorcerer** em EN e **Mago** em PT-BR. Novos cadastros e a validação aceitam somente o identificador canônico. `Mage` é reconhecido apenas na leitura de registros legados e nas migrações históricas.

A migração transacional para o esquema 4 reconstrói a restrição CHECK de `characters` e converte somente `class_name = 'Mage'` para `Sorcerer`. Preserva UUIDs, nomes personalizados (inclusive contendo “Mage”), ordem, rowids usados no desempate, datas de criação, progresso e metadados temporais. As chaves estrangeiras são verificadas antes do commit e restauradas após sucesso ou rollback. Versões anteriores que suportam apenas o esquema 3 recusam um perfil já migrado.

Os testes `test_translations_migration.py` cobrem os mapeamentos exatos, os fluxos de idioma e a migração com rollback. A distribuição final mantém as traduções aprovadas e o perfil existente.

A versão 1.1.0 usa o esquema SQLite 5. A migração converte o checkbox antigo do
Rito em 3/3 marcado ou 0/3 desmarcado, preservando seu marco temporal. A conversão
não se repete em aberturas posteriores nem sobre pares de contador/conclusão já
presentes. Os novos campos são inicializados sem substituir o restante do
progresso; os saldos de Daily Dungeon usam uma única linha persistida por campo,
com restrições de faixa próprias. Migração e reconstrução da tabela compartilhada
são transacionais. A versão do esquema é independente da versão do aplicativo.

## Horários e regras automáticas

Esta tabela usa a referência **America/Sao_Paulo (Brasília)**. O painel converte automaticamente os horários, datas e dias da semana para o fuso local do PC e identifica esse fuso. Passe o mouse nas atividades para ver os próximos eventos e os oito créditos da grade de energia.

| Regra | Horários em Brasília | Efeito |
| --- | --- | --- |
| Account Odyle Energy | 01:00, 04:00, 07:00, 10:00, 13:00, 16:00, 19:00 e 22:00 | +15 por evento, até 840, individual por personagem |
| Nightmare Dungeon Tickets | Todos os dias às 04:00 | +2, até 14; quarta-feira tem somente esse crédito diário |
| Atividades semanais | Quarta-feira às 04:00 | Limpa os checkboxes semanais e os três marcos; Reshanta volta a 03:00:00 e fica desmarcado |
| Sanctuary: Ludra e Ascension Trial | Quarta-feira às 04:00 | Ludra fica desmarcado; Rito volta a 0/3 e desmarcado |
| Daily Dungeon | Quarta-feira às 04:00 | Substitui tickets por 14 e desmarca a conclusão; preserva adicionais |
| Abyss Siege | Quinta-feira e sábado às 22:00 | Contador volta a 0 e o checkbox é desmarcado |

A energia **não tem reset semanal**. Quando chega a 840, a recuperação pausa e não acumula créditos excedentes. Ela só retoma depois que você informa manualmente um valor menor que 840, a partir do próximo horário fixo. Informar 840 mantém a pausa.

Energia Odyle Adicionais e Masmorra Diária Adicionais mudam exclusivamente por
edição manual. Não recebem recuperação nem reset diário ou semanal.

Uma correção manual de energia ou tickets representa o saldo naquele momento. Eventos anteriores à correção não são aplicados sobre o novo valor. Ao abrir, os eventos vencidos são processados antes da apresentação dos dados. Cada regra mantém seus próprios marcos em UTC para evitar duplicações.

O painel verifica o relógio real a cada segundo, ao voltar ao primeiro plano e ao receber notificações de retomada, mudança de hora ou de configuração do Windows. A atualização após uma suspensão calcula os eventos pelo intervalo transcorrido, sem depender da quantidade de ticks do temporizador. Recolher menus não interrompe recuperações.

**Reshanta continua manual, sem cronômetro.** Sua duração só muda por edição ou pelo reset semanal. Se um evento ocorrer durante a digitação de um campo, o texto em edição é preservado; a correção confirmada estabelece um novo marco manual.

Mudar o fuso do PC atualiza somente a apresentação dos horários. Os eventos continuam definidos em Brasília e os instantes armazenados continuam em UTC.

## Dados, atualização e desinstalação

O perfil continua em **`%LOCALAPPDATA%/Glox/Aion2Checklist/settings.sqlite3`**.
O nome interno `Aion2Checklist` e a organização `Glox` são preservados para
não mover o banco; o nome de exibição é A2Checklist.

Instale manualmente uma vez a primeira edição com atualizador. Depois, o app
instalado consulta o GitHub Releases em segundo plano a cada abertura. O botão
**Atualizar** aparece somente para versão estável maior, compatível e assinada.
Ao clicar, ele baixa, verifica, confirma o salvamento, fecha, instala e reabre.
Sem internet ou sem Releases, a checklist continua funcionando normalmente.
**Sobre esta versão > Verificar atualizações** permite repetir a consulta.
O usuário final não precisa de Git ou Python. Nenhum dado da checklist é enviado.
Consulte [docs/ATUALIZACOES.md](docs/ATUALIZACOES.md).

Também é possível executar um novo instalador manualmente. O AppId de `packaging/A2Checklist.iss`
identifica a instalação anterior e deve permanecer estável em futuras versões.
O instalador solicita o fechamento do aplicativo antes de substituir arquivos.
O banco não faz parte do pacote e não é substituído por dados demonstrativos.

Com o aplicativo fechado, copie `settings.sqlite3` para fazer backup. Para
transferir progresso a outro PC, instale nele e restaure esse arquivo na pasta
de dados do novo usuário, com o aplicativo fechado.

A desinstalação pelas Configurações do Windows remove os arquivos instalados,
atalhos e registro da instalação. Os dados pessoais em AppData permanecem.

## Geração para desenvolvedores

Use Python de 64 bits 3.11 ou superior e `requirements-build.txt`.
Para preparar um clone no Windows:

```powershell
git clone https://github.com/Glox1n1a/A2Checklist.git
cd A2Checklist
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-build.txt
```

Para executar apenas os fontes, `requirements.txt` contém as dependências de
execução; PyInstaller e Inno Setup são necessários somente para empacotar.
`Gerar Executavel.cmd` permanece como ferramenta do projeto: prepara as
dependências, executa os testes e chama `tools/build_installer.py`.
O compilador Inno Setup pode ser preparado em modo portátil dentro do workspace
por `tools/bootstrap_inno.ps1`, com download oficial e validação da assinatura.
Ele não é incluído no aplicativo instalado.

Com o ambiente preparado:

```powershell
.\.venv\Scripts\python.exe -X utf8 tools\build_installer.py
```

- `tools/build_exe.py`: gera o ICO e empacota o runtime privado.
- `Aion2Checklist.spec`: configuração PyInstaller sem console, com diretório privado.
- `packaging/A2Checklist.iss`: instalação, atalhos, proteção na atualização e desinstalação.
- `dist/application/A2Checklist`: runtime completo usado pelo instalador; não copiar apenas seu lançador.
- `dist/release`: instalador, instruções e ZIP limpo para distribuição.
- `build/build-info.json` e `build/release-info.json`: metadados e hashes internos.

O ICO transparente contém 16, 24, 32, 48, 64, 128 e 256 pixels. É derivado
do PNG da borboleta existente, com o desenho e as cores preservados e margens
ajustadas para o tamanho de ícone. O PNG dentro da interface não é alterado.
Executável, instalador, atalhos, janela e identidade da barra de tarefas usam
o ícone e o nome finais. Nenhum atalho depende de CMD/BAT.

## Validação

```powershell
.\.venv\Scripts\python.exe -X utf8 -W error::ResourceWarning -m unittest discover -s tests -v
```

A suíte contém 126 testes de interface, persistência, validação, traduções,
migrações, regras temporais e distribuição, incluindo a identidade estável do
perfil, o nome final e o ICO. Os testes usam dados isolados. Os testes temporais
simulam o relógio e a retomada; não suspendem o PC nem mudam seu fuso ou relógio.
Os testes do atualizador usam rede simulada, chaves efêmeras e perfis isolados;
o ensaio do instalador usa AppId QA separado e pasta no workspace.

Os ensaios de instalação, atualização e desinstalação são registrados em
`artifacts/installer-release`; não são incluídos nos arquivos de download.
Sem máquina virtual Windows limpa disponível, o ensaio local remove Python
e o ambiente de desenvolvimento do PATH do processo e verifica as DLLs privadas.

Para desenvolvimento sem acessar os dados pessoais:

```powershell
.\.venv\Scripts\python.exe run.py --settings-dir artifacts\perfil-de-teste
```

O modo histórico `--demo` mantém seus dados temporários separados. O inicializador
`Abrir Checklist.cmd` também é apenas uma ferramenta de desenvolvimento.

Falhas inesperadas de abertura são registradas, quando possível, em
`%LOCALAPPDATA%/Glox/Aion2Checklist/startup.log`.

## Versão e manutenção

Para preparar uma distribuição local sem publicar, execute
`Preparar Atualizacao.cmd`, ou, com o ambiente e o Inno preparados:

```powershell
.\.venv\Scripts\python.exe -X utf8 tools\prepare_update.py
```

O comando testa, gera app/auxiliar/instalador, assina o manifesto e executa um
ensaio Windows de atualização, reinício e recuperação. Resultados ficam em
`artifacts/updater`. Arquivos para uma Release autorizada ficam em `dist/release`:
`A2Checklist-Setup.exe`, `A2Checklist-update.json` e `SHA256SUMS.txt`.
**Nada é publicado.** O workflow de push/PR executa somente testes, sem upload de
binários ou chave privada.

Guarde uma cópia segura de `.update-signing/publisher-private.pem` fora do projeto.
Ela é ignorada pelo Git e nunca integra o pacote; somente `updates/publisher.pub`
é público e empacotado. Não gere outra chave nas versões seguintes. Uma cópia
nova do repositório precisa receber a chave original por um meio privado para
produzir atualizações oficiais. Sem a chave, a preparação deve parar.

A publicação depende de autorização explícita. Na entrega aprovada, defina a
próxima versão em `__version__`, gere novamente e publique uma Release estável
com tag `v<versão>` e os três arquivos acima. Não substitua assets de versão já
publicada; os ZIPs automáticos de código-fonte não são pacotes de atualização.

A fonte única da versão é `src/aion_checklist/__init__.py` (`__version__`).
O metadado do pacote é lido dessa variável pelo setuptools. O aplicativo usa a
mesma versão nos metadados Qt e no título de **Sobre esta versão**; os scripts
também a usam nos metadados do executável e na configuração do instalador.
Gere o instalador por `tools/build_installer.py`, que fornece `AppVersion` ao
Inno Setup. A versão do produto é independente do esquema SQLite, atualmente 5.

Cada alteração concluída deve incluir testes e verificações pertinentes, revisão
do diff, atualização do [CHANGELOG.md](CHANGELOG.md) e das instruções afetadas,
no mesmo commit ou conjunto de commits. Mudanças futuras ficam em **Não lançado**
até haver definição explícita de uma nova versão; um push não aumenta a versão
automaticamente. O fluxo permanente de commit e push está em [AGENTS.md](AGENTS.md).

## Contribuições e licença

Qualquer pessoa pode consultar o código e criar um fork pelo GitHub. Para
contribuir, crie um fork, abra uma branch, implemente a alteração, execute os
testes e envie um pull request para `main` deste repositório. Consulte
[CONTRIBUTING.md](CONTRIBUTING.md) para o fluxo completo.

Os PRs passam por revisão e não têm aprovação ou merge garantidos. Contribuições
devem preservar dados existentes, traduções e regras do aplicativo, salvo quando
a proposta tratar explicitamente desses pontos. O fluxo não concede acesso
direto de escrita nem prevê merge automático.

O projeto ainda não possui uma licença definida. A visibilidade pública permite
consultar o repositório e criar um fork no GitHub, mas não equivale a uma licença
que autorize qualquer uso. A escolha de licença depende de decisão do mantenedor.
