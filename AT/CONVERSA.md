# Conversa: agente financeiro com OpenRouter + backend Nexo

Registro da sessão com o Claude Code (2026-12-01). Resumo fiel das perguntas, decisões e resultados.

## 1. Imports para a OpenRouter

**Pedido:** completar `src/at/main.py` só com os imports necessários para usar uma chave da OpenRouter.

**Feito:** o arquivo tinha `from agents import Agent, Runner, ` incompleto. Ficou:

```python
import os, asyncio
from dotenv import load_dotenv
from openai import AsyncOpenAI
from agents import (
    Agent,
    Runner,
    OpenAIChatCompletionsModel,
    set_tracing_disabled,
)
```

- `AsyncOpenAI`: cliente apontado para a OpenRouter (API compatível com a da OpenAI).
- `OpenAIChatCompletionsModel`: liga o cliente ao `Agent`.
- `set_tracing_disabled`: evita enviar tracing à OpenAI.

## 2. Prompt gerado pelo Claude Desktop

**Pedido:** agente de chat de terminal para o backend Nexo (`http://localhost:8080/api/v1`, variável `NEXO_URL`), com 7 ferramentas, confirmação s/n nas ações, limite de 8 iterações, data de hoje e categorias no prompt de sistema. Não alterar o que já estava escrito.

**Decisões:**
- O prompt falava em SDK da Anthropic, mas o projeto já usava OpenRouter com `AsyncOpenAI`. Mantido o OpenRouter, com tool use no formato OpenAI e laço escrito à mão.
- Usados os arquivos que já existiam vazios (`agent.py`, `tools.py`) em vez de `agente.py`/`ferramentas.py`.
- `httpx` adicionado ao `requirements.txt`.

**Arquivos criados em `src/at/`:**
| Arquivo | Função |
|---|---|
| `nexo.py` | Cliente httpx, timeout de 10s, erros como `{"erro", "detalhe"}` |
| `tools.py` | As 7 ferramentas, schemas e `executar()` |
| `agent.py` | Laço de conversa, confirmação s/n, máx. 8 iterações |
| `main.py` | Ponto de entrada (código novo apenas acrescentado após os imports) |

Correção posterior em `nexo.py`: `NEXO_URL` passou a ser lida a cada chamada, porque o `load_dotenv()` roda depois do import.

## 3. Leitura do backend real

Repositório lido: https://github.com/leoinfnet/nexo-backend (Spring Boot, Java 25, PostgreSQL, Flyway).

Os endpoints que eu tinha assumido estavam errados. Correções aplicadas em `tools.py`:

- Relatórios em `/relatorios/financeiro/` (`resumo`, `despesas-por-categoria`, `maiores-despesas`).
- Liquidação: `POST /contas/{id}/liquidacao`, com `dataPagamento` obrigatório e sem datas futuras (padrão: hoje).
- Filtros de lançamentos: `dataInicio`, `dataFim`, `categoria`, `tipo`, `valorMinimo`, `valorMaximo`. Contas: `tipo`, `status`, `parceiroId`, `vencimentoInicio`, `vencimentoFim`. Não há busca por texto.
- Criar lançamento usa `dataLancamento` (`data_lancamento` na ferramenta) e `observacao` opcional.
- Paginação Spring (`content`, `last`): as buscas percorrem todas as páginas (até 20 de 100), somam `quantidade` e `total_valor` em Python e devolvem no máximo 50 itens.
- Categorias da base de exemplo: Consultoria, Projetos, Treinamentos, Suporte, Infraestrutura, Utilidades, Comunicação, Material de escritório, Software, Transporte, Viagens, Alimentação, Serviços profissionais, Marketing, Manutenção.

## 4. Backend no ar e teste do agente

Sem Java nem plugin `docker compose` na máquina, o backend foi executado com contêineres:

```bash
docker network create nexo-net
docker run -d --name nexo-postgres --network nexo-net -p 5432:5432 \
  -e POSTGRES_DB=nexo -e POSTGRES_USER=nexo -e POSTGRES_PASSWORD=nexo postgres:18-alpine
docker run -d --name nexo-api --network nexo-net -p 8080:8080 \
  -e DB_URL=jdbc:postgresql://nexo-postgres:5432/nexo \
  -v <pasta-do-clone>:/app -w /app maven:3-eclipse-temurin-25 mvn -q -DskipTests spring-boot:run
```

As dependências Python foram instaladas num ambiente temporário com `uv`, e o agente rodou com `python -m at.main` a partir de `src`.

**Pergunta 1:** "Como estão minhas finanças nos últimos 30 dias?"
Resposta: receitas R$ 154.455,00, despesas R$ 90.484,00, saldo R$ 63.971,00, despesas 2,63% menores que o período anterior. Valores conferidos na API.

**Pergunta 2:** "Registre uma despesa de R$ 89,90 de material de escritório"
O agente mostrou `criar_lancamento` com os argumentos e pediu confirmação. Com `s`, criou o lançamento **451** (DESPESA, R$ 89,90, "Material de escritório", 2026-12-01), confirmado na API.

**Não testado:** resposta `n`, liquidação de conta e o limite de 8 iterações.

## 5. Como ver os dados do backend

- Navegador: `/api/v1/lancamentos`, `/api/v1/contas`, `/api/v1/parceiros`, `/api/v1/relatorios/financeiro/resumo`, `/api/v1/lancamentos/451` (base `http://localhost:8080`).
- Banco: `docker exec -it nexo-postgres psql -U nexo -d nexo -c "select ... from lancamentos ..."`.
- Coleção do Bruno na pasta `bruno/` do repositório do backend (ambiente `Local`).
- Reiniciar: `docker start nexo-postgres nexo-api`.
- Parar e limpar: `docker rm -f nexo-api nexo-postgres && docker network rm nexo-net`.
- O contêiner `nexo-api` usa um clone em pasta temporária. Para algo permanente, clonar em `~/Projetos/nexo-backend` e recriar o contêiner apontando para lá.

## Pendências

- `pyproject.toml`: `at = "at:main"` ainda aponta para o "Hello" do `__init__.py`.
- Testar recusa (`n`), liquidação de conta e o limite de iterações.
- Confirmar que o modelo gratuito configurado em `OPENROUTER_DEFAULT_MODEL` mantém suporte a tool use.
