# Comece aqui

Guia para quem está chegando ao SkyLog. Leia esta página primeiro; ela aponta
para o resto.

## O que é o SkyLog

Uma estação meteorológica **portátil**, levada numa caminhada. Um ESP32 lê
sensores de temperatura, umidade, qualidade do ar e luz e manda as leituras por
Bluetooth para um app no celular. O celular acrescenta a posição (GPS) e o nível
de som, grava tudo e depois envia para um servidor, que mostra os dados num mapa
no site.

Para entender o caminho completo do dado, leia [arquitetura.md](arquitetura.md).
Para entender cada sensor, leia [sensores.md](sensores.md).
Palavras desconhecidas estão no [glossário](glossario.md).

## Mapa das pastas

```text
hardware/placa/        placa de circuito (KiCad), bibliotecas, arquivos de fabricação
firmware/painel_wifi/  programa principal do ESP32
firmware/diagnosticos/ sketches para testar um sensor de cada vez
firmware/testes/       teste automático do driver do ENS160 (roda no PC)
software/app/          app Android (Flutter)
software/servidor/     servidor Python + site (web/) + testes + arquivos de implantação
software/bancada/      scripts de bancada (estação UWS-SDTH, calibração do KY-028)
docs/                  documentação (você está aqui)
data/                  dados locais: banco SQLite e coletas (quase tudo fora do git)
ferramentas/           utilitários da oficina (painel da CNC, verificação da estrutura)
bin/                   script de envio do servidor para a alwaysdata
```

## Por onde começar, conforme a área

| Quero trabalhar em... | Comece por | Ferramentas |
|---|---|---|
| Placa (eletrônica) | [hardware/README.md](../hardware/README.md) | KiCad 10 |
| Firmware (ESP32) | [firmware/README.md](../firmware/README.md) | Arduino IDE + placa ESP32 |
| App Android | [software/app/README.md](../software/app/README.md) | Flutter + Android Studio |
| Servidor ou site | [software/servidor/README.md](../software/servidor/README.md) | Python 3.10+, navegador |
| Análise de dados | [arquitetura.md](arquitetura.md) e `data/estacao.db` | Python |

Não precisa saber eletrônica para trabalhar no app, no servidor ou no site.

## Instalar as ferramentas

- **Git** para baixar e versionar o projeto.
- **Python 3.10 ou mais novo.** O servidor usa só a biblioteca padrão. Para os
  scripts de bancada:

  ```bash
  python3 -m venv .venv
  .venv/bin/pip install -r requirements.txt
  ```

- **Node.js** (opcional), só para o teste do JavaScript do site.
- **Flutter e Android Studio**, para o app. O passo a passo está em
  [software/app/README.md](../software/app/README.md).
- **Arduino IDE** com o pacote *esp32* da Espressif e a biblioteca
  **PubSubClient**. Placa: *ESP32 Dev Module*; partição: **Huge APP**
  (obrigatório, senão o firmware não cabe). Detalhes em
  [firmware/README.md](../firmware/README.md).
- **KiCad 10**, para a placa.

## Rodar o servidor e o site no seu computador

Na raiz do repositório:

```bash
python3 software/servidor/servidor_telemetria.py --porta 8771
```

Abra <http://localhost:8771>. O site usa os dados de `data/estacao.db`.

## Rodar os testes

Na raiz do repositório:

```bash
# servidor e site (Python)
python3 -m unittest discover -s software/servidor/testes -v
# JavaScript do site
node --test software/servidor/testes/test_painel.js
# driver do ENS160 (C++, roda no PC, sem ESP32)
g++ -std=c++11 -Wall -Wextra -Werror -I firmware/testes/fakes -I firmware/painel_wifi \
    firmware/testes/test_qualidade_ar.cpp firmware/painel_wifi/qualidade_ar.cpp -o /tmp/test_qualidade_ar
/tmp/test_qualidade_ar
# links da documentação, bibliotecas e modelos do KiCad
python3 ferramentas/verificar_estrutura.py
```

App (na pasta `software/app`): `flutter test` e `flutter analyze`.

## Como colaborar

- Crie uma branch para cada mudança (ex.: `app/botao-anotacao`) e abra um pull
  request para revisão. Não trabalhe direto na `main`.
- Rode os testes da parte que você mexeu antes de abrir o pull request.
- **Não commite dados de coleta** (`data/uws/`, `data/sincronizadas/`, CSVs) nem
  senhas e chaves (`SKYLOG_TOKEN`). O `.gitignore` já cobre a maior parte.
- Ao mudar um campo enviado pelo ESP32, atualize os três lados: firmware, app
  (`software/app/lib/`) e servidor (`software/servidor/camadas.py`).
- Ao mudar um UUID do Bluetooth, mude `firmware/painel_wifi/ble_estacao.h` e
  `software/app/lib/ble/contrato.dart` juntos.
- Atualize a documentação na mesma mudança.

## O que falta fazer

Veja o [roteiro para o futuro](roteiro-futuro.md).
