[PYTHON_BADGE]:https://img.shields.io/badge/python-3670A0?style=for-the-badge&logo=python&logoColor=ffdd54
[FASTAPI_BADGE]:https://img.shields.io/badge/FastAPI-005571?style=for-the-badge&logo=fastapi
[PANDAS_BADGE]:https://img.shields.io/badge/pandas-%23150458.svg?style=for-the-badge&logo=pandas&logoColor=white
[POSTGRES_BADGE]:https://img.shields.io/badge/postgres-%23316192.svg?style=for-the-badge&logo=postgresql&logoColor=white
[PYTEST_BADGE]:https://img.shields.io/badge/pytest-%23ffffff.svg?style=for-the-badge&logo=pytest&logoColor=2f9fe3
[ANGULAR_BADGE]:https://img.shields.io/badge/angular-%23DD0031.svg?style=for-the-badge&logo=angular&logoColor=white
[TYPESCRIPT_BADGE]:https://img.shields.io/badge/typescript-%23007ACC.svg?style=for-the-badge&logo=typescript&logoColor=white
[DOCKER_BADGE]:https://img.shields.io/badge/docker-%230db7ed.svg?style=for-the-badge&logo=docker&logoColor=white

<div align="center">
  <h1 style="font-weight: bold;">Encurtador de URL 🔗</h1>
</div>

![python][PYTHON_BADGE]
![fastapi][FASTAPI_BADGE]
![pandas][PANDAS_BADGE]
![postgres][POSTGRES_BADGE]
![pytest][PYTEST_BADGE]
![angular][ANGULAR_BADGE]
![typescript][TYPESCRIPT_BADGE]
![docker][DOCKER_BADGE]

<br>

<p align="center">
  <b>Projeto para o encurtamento de URLs, com estatísticas de cliques e relatório em Excel.</b>
</p>

## 🚀 Começando

Este projeto é um encurtador de URL com uma API em Python (FastAPI, SQLAlchemy, Pydantic e PostgreSQL) e um front-end em Angular. As URLs são verificadas pelas validações e têm um tempo de expiração definido pelo usuário. Se o usuário não informar o tempo, o link vale por 7 dias.

Cada link tem uma página de estatísticas própria, protegida por uma chave secreta. Ela mostra cliques, pessoas diferentes, cliques por dia e por horário, dispositivos, navegadores, sistemas e de onde as pessoas vieram. Os dados são agrupados com pandas, e a página tem um botão para baixar tudo em um relatório Excel (.xlsx).

O IP de quem clica não é guardado. Para contar pessoas diferentes, cada clique recebe um código anônimo que muda todo dia.

Cada link também tem um QR Code, e os cliques que chegam por ele aparecem separados nas estatísticas. Para evitar abuso, cada IP pode criar um número limitado de links por hora, e links de golpe ou vírus podem ser recusados pelo Google Safe Browsing.

## ⚙️ Tecnologias

**Back-end** (pasta `backend/`)
- **Linguagem**: Python 3.12
- **Framework**: FastAPI + Uvicorn
- **Banco de Dados**: PostgreSQL (SQLAlchemy 2 + psycopg 3), SQLite (testes)
- **Validação**: Pydantic
- **Análise de dados**: pandas, openpyxl (relatório Excel)
- **Tarefas agendadas**: APScheduler (remove URLs expiradas de hora em hora) ou Cron Job da Vercel (uma vez por dia)
- **Testes**: pytest
- **Contêinerização**: Docker
- **Deploy**: Vercel + Neon (PostgreSQL)

**Front-end** (pasta `frontend/`)
- **Framework**: Angular 19
- **Linguagem**: TypeScript
- **Deploy**: Vercel

## 🔄 Clonando

Clone o projeto usando HTTPS:
```
https://github.com/igorigu/short-url.git
```

Ou, se preferir usar SSH:
```
git@github.com:igorigu/short-url.git
```

## 🟢 Executando o projeto

### Back-end

```bash
# 1. Navegue até o diretório da API:
cd short-url/backend

# 2. Crie o ambiente virtual e instale as dependências:
python -m venv .venv
.venv\Scripts\activate        # Linux/macOS: source .venv/bin/activate
pip install -r requirements-dev.txt

# 3. Crie o arquivo `.env` a partir do modelo:
cp .env.example .env

# 4. Abra o arquivo e substitua pelos valores apropriados:

POSTGRES_DB=${POSTGRES_DB}
POSTGRES_USER=${POSTGRES_USER}
POSTGRES_PASSWORD=${POSTGRES_PASSWORD}

DATABASE_URL=postgresql://usuario:senha@localhost:5432/short_url
FRONTEND_URL=http://localhost:4200
VISITOR_HASH_SECRET={VISITOR_HASH_SECRET}

# Para testar sem PostgreSQL, use: DATABASE_URL=sqlite:///./short_url.db
# Para gerar a VISITOR_HASH_SECRET: python -c "import secrets; print(secrets.token_hex(32))"

# 5. (Opcional) Suba o PostgreSQL pelo docker-compose.yml:
docker compose up -d db

# 6. Inicie a API:
uvicorn app.main:create_app --factory --reload --env-file .env --port 8080

# Ou suba tudo (API + banco) com Docker:
docker compose up -d --build
```

### Front-end

```bash
# 1. Navegue até o diretório do front-end:
cd short-url/frontend

# 2. Instale as dependências:
npm install

# 3. Inicie o projeto:
npm start
```

O front-end abre em `http://localhost:4200` e, em desenvolvimento, chama a API em `http://localhost:8080/api`. O endereço da API de produção fica em `frontend/src/environments/environment.ts`.

### Testes

```bash
cd short-url/backend
pytest
```

## 📋 Exemplos de Uso

**Criar URL encurtada** (`minutes` é opcional):
```bash
curl -X POST -H "Content-Type: application/json" \
-d '{"url": "https://www.example.com", "minutes": 3}' \
http://localhost:8080/api/shorten
```

A resposta traz o `shortUrl`, o `shortCode` e a `statsKey`, que é a chave das estatísticas do link.

**Captura a URL criada:**
```bash
curl -v http://localhost:8080/api/{shortCode}
```

**Estatísticas do link:**
```bash
curl http://localhost:8080/api/{shortCode}/stats?key={statsKey}
```

**Relatório em Excel:**
```bash
curl -o relatorio.xlsx http://localhost:8080/api/{shortCode}/report?key={statsKey}
```

## 📍 Endpoints

| Método | Rota | Descrição |
|---|---|---|
| `POST` | `/api/shorten` | Cria a URL encurtada |
| `GET` | `/api/{shortCode}` | Redireciona para a URL original e registra o clique |
| `GET` | `/api/{shortCode}/stats?key={statsKey}` | Estatísticas de cliques do link |
| `GET` | `/api/{shortCode}/report?key={statsKey}` | Baixa o relatório em Excel |
| `GET` | `/api/{shortCode}/qr?format=svg\|png` | QR Code do link. Quem chega por ele aparece como "QR Code" nas estatísticas |
| `GET` | `/api` | Lista as URLs (administração: exige `Authorization: Bearer {CRON_SECRET}`) |
| `DELETE` | `/api/cleanup` | Remove as URLs expiradas |
| `GET` | `/api/cleanup` | Remove as URLs expiradas (chamada pelo Cron Job da Vercel, exige a mesma chave) |

## ☁️ Deploy na Vercel

O repositório vira dois projetos na Vercel, ligados ao mesmo GitHub:

| Projeto | Root Directory | Configuração |
|---|---|---|
| API | `backend` | Preset FastAPI. A Vercel carrega o `app` de `app/main.py` |
| Front-end | `frontend` | Preset Angular, Output Directory `dist/url-shortener-frontend/browser` |

Variáveis de ambiente do projeto da API:

| Variável | Valor |
|---|---|
| `DATABASE_URL` | Criada sozinha ao ligar um banco Neon em **Storage** |
| `VISITOR_HASH_SECRET` | Chave aleatória fixa (`python -c "import secrets; print(secrets.token_hex(32))"`) |
| `CRON_SECRET` | Outra chave aleatória. A Vercel envia essa chave ao chamar a limpeza diária |
| `FRONTEND_URL` | Endereço do front-end, para onde vão os links expirados |
| `CORS_ORIGINS` | Endereço do front-end, para liberar as chamadas do navegador |
| `PUBLIC_BASE_URL` | Endereço do front-end. O link curto vira `{PUBLIC_BASE_URL}/{código}`; o `frontend/vercel.json` repassa esses caminhos para a API |
| `SHORTEN_LIMIT_PER_HOUR` | Opcional. Links que o mesmo IP pode criar por hora (padrão 30) |
| `SAFE_BROWSING_API_KEY` | Opcional. Chave do Google Safe Browsing para recusar links de golpe e vírus |

A limpeza dos links expirados roda uma vez por dia pelo Cron Job definido em `backend/vercel.json`.

## 📄 Documentação

1. Certifique-se de que o projeto está rodando localmente.
2. Navegue até `http://localhost:8080/docs` no seu navegador ou clique aqui segurando CTRL: [Swagger](http://localhost:8080/docs)

## 📫 Contribuição

Para me ajudar a melhorar o projeto ou me ajudar a melhorar:

1. Clone: `git clone https://github.com/igorigu/short-url.git` ou `git clone git@github.com:igorigu/short-url.git`
2. Criando sua própria feature: `git checkout -b feature/NAME`
3. Siga os padrões de commit.
4. Abra um Pull Request explicando o problema resolvido ou a feature implementada. Prints com detalhes são importantes!
