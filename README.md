# Ajuste de Insert

Ferramenta desktop em Python/Tkinter para ajustar comandos `INSERT` e `REPLACE`.

Versao atual: `1.3.0` (`stable`) - release `2026-06-18`.

O aplicativo permite colar ou abrir um SQL, visualizar campos e valores em tabela, editar valores, excluir colunas ou linhas, gerar um novo SQL, copiar para o clipboard e salvar o resultado em `.sql`.

## Auditoria e Suporte

A ferramenta registra a sessao de uso em log local estruturado:

```text
logs\validacao_insert.jsonl
```

Cada evento inclui data/hora, versao, usuario, maquina, acao executada, resumo do INSERT/REPLACE e hashes SHA256 da entrada/saida quando aplicavel.

Para tambem gravar uma copia centralizada em uma pasta de rede, configure a variavel de ambiente antes de iniciar o aplicativo:

```powershell
$env:VALIDACAOINSERT_LOG_CENTRAL="\\servidor\pasta\logs-validacao-insert"
python principal.py
```

Na interface, use `Exportar auditoria` para gerar um pacote `.zip` com:

- `resumo.json`
- `auditoria.jsonl`
- `sql_entrada.sql`
- `sql_saida.sql`

Antes de copiar ou salvar o SQL gerado, a ferramenta exibe um resumo de risco com tabela, linhas, colunas, quantidade de alteracoes na sessao e valores SQL crus/funcoes detectados.

As preferencias locais da interface ficam em:

```text
config\validacao_insert.json
```

Esse arquivo guarda tamanho/posicao da janela e ultimas pastas usadas para abrir, salvar ou exportar auditoria.

## Formatos Suportados

```sql
INSERT INTO tabela (col1, col2) VALUES (1, 'texto');
```

```sql
INSERT INTO tabela VALUES (1, 'texto');
```

```sql
REPLACE INTO tabela (col1, col2) VALUES (1, 'texto');
```

```sql
INSERT INTO tabela (col1, col2) VALUES (1, 'a'), (2, 'b');
```

```sql
INSERT INTO tabela (col1, col2) VALUES (1, 'a');
INSERT INTO tabela (col1, col2) VALUES (2, 'b');
```

Tambem sao suportados comentarios SQL fora de strings:

```sql
-- comentario
/* comentario */
# comentario MySQL
```

Strings com virgula, ponto e virgula, parenteses e aspas escapadas sao preservadas:

```sql
INSERT INTO t (texto) VALUES ('O''Reilly, valor (teste); ok');
```

## Formatos Nao Suportados

Estes formatos sao bloqueados com mensagem clara:

- `INSERT IGNORE`
- `INSERT ... SET`
- `INSERT ... SELECT`
- `ON DUPLICATE KEY UPDATE`
- comandos diferentes de `INSERT` ou `REPLACE`
- texto residual apos os grupos de `VALUES`
- mistura de `INSERT` e `REPLACE` no mesmo processamento
- multiplos statements com tabelas ou colunas diferentes

## Edicao de Valores

Ao alterar valores pela interface:

- campo vazio vira `NULL`
- `NULL` vira `NULL`
- numeros ficam sem aspas
- texto comum recebe aspas simples
- aspas internas sao escapadas

Para inserir uma expressao SQL sem aspas, use o prefixo `=`:

```text
=NOW()          -> NOW()
=CURRENT_DATE  -> CURRENT_DATE
=UUID()         -> UUID()
=TRUE           -> TRUE
=FALSE          -> FALSE
```

Sem o `=`, o valor e tratado como texto:

```text
NOW() -> 'NOW()'
```

## Como Executar

```powershell
python principal.py
```

Ou usando a virtualenv do projeto:

```powershell
.\.venv\Scripts\python.exe principal.py
```

## Como Rodar Testes

Instale as dependencias de desenvolvimento quando necessario:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
```

```powershell
pytest
```

Ou:

```powershell
.\.venv\Scripts\python.exe -m pytest
```

## Como Gerar o Executavel

```powershell
.\build.ps1
```

O executavel sera gerado em:

```text
dist\AjusteInsert.exe
```

## Como Gerar o Icone

O icone do aplicativo fica em:

```text
assets\icone.ico
```

Para recriar o `.ico` em multiplos tamanhos sem dependencias extras:

```powershell
.\.venv\Scripts\python.exe scripts\gerar_icone.py
```

## Atalhos de Teclado

- `Ctrl+O`: abrir SQL/TXT
- `Ctrl+S`: salvar SQL gerado
- `Ctrl+Enter`: processar entrada
- `Ctrl+G`: gerar novo INSERT/REPLACE
- `Ctrl+Z`: desfazer
- `Ctrl+Y`: refazer
- `F1`: abrir manual

## Assinatura Digital e Instalador

Para assinar o executavel, e necessario possuir um certificado de assinatura de codigo (`.pfx`) e o `signtool.exe` do Windows SDK:

```powershell
.\scripts\assinar_executavel.ps1 -CertPath C:\certificados\codigo.pfx -CertPassword "senha"
```

Para gerar instalador com Inno Setup, use o arquivo:

```text
scripts\installer_inno.iss
```

Abra esse arquivo no Inno Setup Compiler ou compile pela linha de comando com `ISCC.exe` quando disponivel no ambiente.

## Como Verificar o Executavel com SHA256

Depois de gerar o executavel, gere o arquivo de hash da release:

```powershell
.\gerar_hash_release.ps1
```

O comando cria:

```text
SHA256SUMS.txt
releases\v1.3.0\SHA256SUMS.txt
release-manifest.json
releases\v1.3.0\release-manifest.json
```

Para conferir manualmente o hash do executavel:

```powershell
Get-FileHash -Algorithm SHA256 .\dist\AjusteInsert.exe
```

Compare o valor com o conteudo de `releases\v1.3.0\SHA256SUMS.txt`.

## Estrutura

```text
app/
  main.py
  core/
    exceptions.py
    models.py
    parser_insert.py
    sql_formatador.py
  ui/
    dialogs.py
    main_window.py
    styles.py
tests/
```

## Aviso de Seguranca

Revise sempre o SQL gerado antes de executar em producao. A ferramenta ajuda a transformar e validar comandos, mas a responsabilidade final pela execucao no banco continua sendo do operador.

Valores digitados com prefixo `=` entram como SQL cru, sem aspas. Use esse recurso somente quando a expressao for intencional, por exemplo `=NOW()` ou `=UUID()`.

## Checklist de Producao Assistida

Antes de liberar uma nova versao para terceiros:

1. Rodar `.\build.ps1`.
2. Rodar `.\gerar_hash_release.ps1`.
3. Conferir `releases\vX.Y.Z\SHA256SUMS.txt`.
4. Conferir `releases\vX.Y.Z\release-manifest.json`.
5. Executar um caso real Local.
6. Executar um caso real Cloud ou equivalente operacional.
7. Depois de cada caso, validar `logs\validacao_insert.jsonl`.
8. Exportar auditoria pela UI e anexar o pacote ao registro da validacao.
