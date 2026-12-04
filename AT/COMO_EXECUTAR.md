# Como executar o projeto

São dois processos separados: o **backend Nexo** (API + banco) e o **agente** (chat no terminal). O backend precisa estar no ar antes de iniciar o agente.

## Pré-requisitos

- Docker (o backend roda em contêineres, sem precisar instalar Java nem PostgreSQL)
- Python 3.12 ou superior
- Git
- Uma chave da [OpenRouter](https://openrouter.ai/keys)

---

## Parte 1: Backend (Nexo)

Repositório: https://github.com/leoinfnet/nexo-backend (Spring Boot, Java 25, PostgreSQL, Flyway).

### 1. Clonar o repositório

```bash
git clone https://github.com/leoinfnet/nexo-backend ~/Projetos/nexo-backend
```

### 2. Criar a rede Docker

```bash
docker network create nexo-net
```

### 3. Subir o PostgreSQL

```bash
docker run -d --name nexo-postgres --network nexo-net -p 5432:5432 \
  -e POSTGRES_DB=nexo -e POSTGRES_USER=nexo -e POSTGRES_PASSWORD=nexo \
  postgres:18-alpine
```

### 4. Subir a API

```bash
docker run -d --name nexo-api --network nexo-net -p 8080:8080 \
  -e DB_URL=jdbc:postgresql://nexo-postgres:5432/nexo \
  -v ~/Projetos/nexo-backend:/app -w /app \
  maven:3-eclipse-temurin-25 mvn -q -DskipTests spring-boot:run
```

Na primeira vez o Maven baixa as dependências, o que pode levar alguns minutos. Acompanhe o log:

```bash
docker logs -f nexo-api
```

O backend está pronto quando aparecer a linha "Started ... in X seconds" (o Flyway já terá criado as tabelas e os dados de exemplo).

### 5. Validar visualmente

Abra no navegador (base `http://localhost:8080`):

| URL | O que mostra |
|---|---|
| `/api/v1/lancamentos` | Lançamentos (receitas e despesas) |
| `/api/v1/contas` | Contas a pagar e a receber |
| `/api/v1/parceiros` | Parceiros (clientes e fornecedores) |
| `/api/v1/relatorios/financeiro/resumo` | Receitas, despesas e saldo |

Também dá para consultar o banco diretamente:

```bash
docker exec -it nexo-postgres psql -U nexo -d nexo -c "select * from lancamentos limit 10;"
```

O repositório do backend traz uma coleção do Bruno na pasta `bruno/` (ambiente `Local`).

### Parar, reiniciar e limpar

```bash
docker stop nexo-api nexo-postgres          # parar
docker start nexo-postgres nexo-api         # iniciar de novo
docker rm -f nexo-api nexo-postgres && docker network rm nexo-net   # apagar tudo
```

---

## Parte 2: Agente

Todos os comandos abaixo são executados na pasta `AT/`.

### 1. Criar o ambiente virtual e instalar as dependências

```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

### 2. Configurar o `.env`

Crie um arquivo `.env` na pasta `AT/` (ele já está no `.gitignore`, então a chave não vai para o GitHub):

```env
OPENROUTER_API_KEY=sua-chave-aqui
OPENROUTER_DEFAULT_MODEL=nome-do-modelo
# Opcionais (estes são os valores padrão):
# OPENROUTER_BASE_URL=https://openrouter.ai/api/v1
# NEXO_URL=http://localhost:8080/api/v1
```

- `OPENROUTER_DEFAULT_MODEL`: escolha um modelo da OpenRouter **com suporte a tool use** (chamada de ferramentas). Sem isso o agente não consegue consultar o backend.
- `OPENROUTER_API_KEY` e `OPENROUTER_DEFAULT_MODEL` são obrigatórias; sem elas o programa encerra com `KeyError`.

### 3. Rodar

Com o backend no ar e o ambiente virtual ativo:

```bash
cd src
python -m at.main
```

Será exibido `Agente Nexo — digite 'sair' para encerrar.`

### 4. Exemplos de uso

- `Como estão minhas finanças nos últimos 30 dias?` → consulta, responde direto.
- `Registre uma despesa de R$ 89,90 de material de escritório` → o agente mostra a ação e pergunta `Confirmar? (s/n)`. Só executa com `s`.
- `Quais contas a pagar estão vencidas?`
- `Quais foram minhas 5 maiores despesas este mês?`

Para encerrar, digite `sair`.

Alternativa: instalar o pacote e usar o comando `at` (a partir da pasta `AT/`, com o `.env` nela):

```bash
pip install .
at
```

### 5. Testes

Rodam sem backend e sem chave (o backend é simulado):

```bash
python -m unittest discover -s tests -v
```

---

## Rodando de novo (depois da primeira vez)

Não precisa repetir a instalação. Clonar o repositório, criar a rede, criar o venv, instalar as dependências e criar o `.env` são passos de uma vez só. Nas próximas vezes:

### 1. Subir o backend

Os contêineres já existem, então basta iniciá-los (o Postgres primeiro):

```bash
docker start nexo-postgres nexo-api
```

Se estiver usando WSL, abra o Docker Desktop antes. Confira com `docker logs -f nexo-api` e espere a linha "Started ... in X seconds". Os dados continuam no banco e o Maven não baixa tudo de novo.

### 2. Ativar o ambiente virtual

Na pasta `AT/`:

```bash
source venv/bin/activate
```

### 3. Rodar o agente

```bash
cd src
python -m at.main
```

### Quando refazer algo

- **Depois de `docker rm`:** refaça os passos 3 e 4 da Parte 1 (`docker run` do Postgres e da API).
- **Depois de mudar o `requirements.txt`:** rode `pip install -r requirements.txt` de novo.
- **Para parar tudo no fim:** `docker stop nexo-api nexo-postgres`.

---

## Problemas comuns

| Sintoma | Causa provável |
|---|---|
| `KeyError: 'OPENROUTER_API_KEY'` | `.env` ausente ou fora da pasta `AT/`, ou comando rodado de outra pasta |
| `ModuleNotFoundError: at` | O comando precisa ser rodado de dentro de `src/` (ou instale com `pip install .`) |
| Agente responde `{"erro": "conexao", ...}` | Backend fora do ar: confira com `docker ps` e `docker logs nexo-api` |
| `port is already allocated` (5432 ou 8080) | Outro serviço usa a porta; pare-o ou troque o `-p` |
| Modelo não chama as ferramentas | O modelo escolhido não suporta tool use; troque `OPENROUTER_DEFAULT_MODEL` |
