# Base hospedada na internet

A base (`software/servidor/servidor_telemetria.py`) pode rodar fora do Raspberry, em um
servidor que fica ligado o tempo todo. O aplicativo sincroniza por HTTPS de
qualquer lugar com internet e o site abre em qualquer navegador. A coleta em
campo não muda: continua gravada no celular e é enviada depois.

Este guia usa o plano gratuito da [alwaysdata](https://www.alwaysdata.com/),
que não pede cartão. O mesmo servidor roda em qualquer máquina com Python 3;
só mudam os passos de criação da conta.

## O que muda em relação à rede local

| | Rede local (Raspberry) | Hospedada |
|---|---|---|
| Endereço no app | `raspberrypi.local` ou IP | domínio, por exemplo `skylog.alwaysdata.net` |
| Protocolo | http, porta 8771 | https, porta padrão |
| Chave de acesso | não usa | obrigatória (`SKYLOG_TOKEN`) |

O app decide o protocolo pelo endereço: nome de rede local ou IP usa http na
porta 8771; qualquer outro domínio usa https.

## Chave de acesso

Na internet, qualquer pessoa alcança o endereço. Por isso a base hospedada
deve sempre rodar com `SKYLOG_TOKEN` definido. Gere uma chave longa:

```bash
python3 -c "import secrets; print(secrets.token_urlsafe(24))"
```

| Variável | Efeito |
|---|---|
| `SKYLOG_TOKEN` vazio | Base aberta. Use apenas em rede local. |
| `SKYLOG_TOKEN=<chave>` | Leitura e escrita exigem a chave. |
| `SKYLOG_LEITURA_PUBLICA=1` | Com a chave definida, libera o site para qualquer visitante. Enviar sessões e alterar planos continua exigindo a chave. |

Quem usa a chave:

- **Aplicativo:** aba Coletas, botão **Chave de acesso**. O app envia a chave
  em toda consulta e todo envio.
- **Navegador:** ao abrir o site aparece a janela de usuário e senha. O
  usuário pode ser qualquer texto; a senha é a chave.

Com a leitura restrita, os trajetos de GPS das coletas ficam visíveis só para
quem tem a chave. Avalie isso antes de ligar `SKYLOG_LEITURA_PUBLICA`.

## Implantação na alwaysdata

### 1. Conta e SSH

1. Crie a conta gratuita. O nome da conta define o endereço do site
   (`CONTA.alwaysdata.net`).
2. No painel, em **Acesso remoto > SSH**, habilite o login do usuário e defina
   a senha (ou cadastre sua chave pública).
3. Teste: `ssh CONTA@ssh-CONTA.alwaysdata.net`.

### 2. Enviar código e dados

Na raiz do projeto, no computador:

```bash
bin/implantar-alwaysdata CONTA --dados
```

O comando copia `software/servidor/` (servidor e site) para `~/skylog/software/servidor/` e, com `--dados`, copia
`data/sincronizadas/` e `data/estacao.db` que ainda não existirem no servidor.
Nada que já está no servidor é sobrescrito em `data/`.

### Instalação feita antes de 19/12/2026

O servidor mudou de `src/` para `software/servidor/`. Depois do primeiro envio
com o script novo, troque o **Comando** do site em **Web > Sites** para
`python3 -u software/servidor/servidor_telemetria.py --host $IP --porta $PORT`
e reinicie o site. A pasta antiga `~/skylog/src/` pode ser apagada pelo SSH
depois de conferir que o site abriu. Os dados em `~/skylog/data/` não mudam.

### 3. Criar o site

Em **Web > Sites**, edite o site padrão (ou adicione um) com:

| Campo | Valor |
|---|---|
| Endereços | `CONTA.alwaysdata.net` |
| Tipo | Programa de usuário (User program) |
| Comando | `python3 -u software/servidor/servidor_telemetria.py --host $IP --porta $PORT` |
| Diretório de trabalho | `skylog` |
| Ambiente | `SKYLOG_TOKEN=<chave>` |

O painel mostra, ao lado do campo de comando, o IP e a porta em que o programa
deve escutar. O endereço é IPv6; a opção `--host` aceita os dois formatos.

Ative o HTTPS forçado nas opções de SSL do site.

### 4. Conferir

```bash
curl -s -o /dev/null -w '%{http_code}\n' https://CONTA.alwaysdata.net/sessoes
# 401: a base está no ar e exige a chave

curl -s -H "Authorization: Bearer <chave>" https://CONTA.alwaysdata.net/sessoes | head -c 300
# JSON com as sessões
```

### 5. Apontar o aplicativo

Na aba Coletas: **Endereço da base** = `CONTA.alwaysdata.net` (sem `https://`)
e **Chave de acesso** = a chave. O indicador da base deve mudar para conectada.

## Atualizar o código

```bash
bin/implantar-alwaysdata CONTA
```

Depois reinicie o site em **Web > Sites** (botão Reiniciar). Na partida, a base
migra o banco e reprocessa as sessões pendentes, como no Raspberry.

## Trazer as sessões do Raspberry

As sessões que só existem no Raspberry podem ser enviadas depois. No
Raspberry, com a pasta do projeto:

```bash
rsync -az --ignore-existing data/sincronizadas/ CONTA@ssh-CONTA.alwaysdata.net:skylog/data/sincronizadas/
```

Reinicie o site: os JSONL novos entram no banco na partida. Os planos (áreas)
ficam somente em `estacao.db` e não são reconstruídos a partir dos JSONL;
planos que existam apenas no Raspberry precisam ser recriados no painel.

## Backup

O bruto está em `data/sincronizadas/` e o banco em `data/estacao.db`. Guarde os
dois: as sessões podem ser reprocessadas a partir do bruto, os planos não.

```bash
ssh CONTA@ssh-CONTA.alwaysdata.net 'cd skylog && python3 -c "
import sqlite3
origem = sqlite3.connect(\"data/estacao.db\")
copia = sqlite3.connect(\"data/estacao.copia.db\")
origem.backup(copia)
"'
rsync -az CONTA@ssh-CONTA.alwaysdata.net:skylog/data/ ~/skylog-backup-$(date +%F)/
```

A cópia pelo módulo `sqlite3` evita ler o banco no meio de uma gravação.

## Limites do plano gratuito

Uso pessoal, pouca memória e disco pequeno. O projeto ocupa poucos megabytes;
acompanhe o uso de disco no painel quando o número de sessões crescer. Os
dados ficam em servidores na França.
