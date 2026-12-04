# AT: Agente financeiro para o backend Nexo

Projeto de Bloco. Um agente de chat para terminal que responde perguntas sobre finanças e executa ações no **backend Nexo**, usando um modelo de linguagem acessado pela **OpenRouter**.

Para rodar, veja [COMO_EXECUTAR.md](COMO_EXECUTAR.md). O histórico de como o agente foi construído está em [CONVERSA.md](CONVERSA.md).

## O que o projeto faz

O usuário conversa em português no terminal:

```
Você: Como estão minhas finanças nos últimos 30 dias?
Agente: Receitas R$ 154.455,00, despesas R$ 90.484,00, saldo R$ 63.971,00 ...
```

O modelo decide quais **ferramentas** chamar (consultas e ações) e o agente as executa no backend via HTTP. Ações que alteram dados (criar lançamento, liquidar conta) só rodam depois de o usuário confirmar com `s`.

## Arquitetura

```
 Terminal  ⇄  Agente (Python)  ⇄  OpenRouter (modelo com tool use)
                   │
                   └── HTTP ──►  Backend Nexo (Spring Boot + PostgreSQL)
```

- **Backend Nexo**: projeto de terceiros ([leoinfnet/nexo-backend](https://github.com/leoinfnet/nexo-backend)). API REST em `http://localhost:8080/api/v1` com lançamentos, contas, parceiros e relatórios. Não faz parte deste repositório; roda em Docker.
- **Agente**: este repositório, em `src/at/`.
- **OpenRouter**: serviço com API compatível com a da OpenAI, por isso usamos o cliente `AsyncOpenAI` apontado para a OpenRouter.

## Estrutura

```
AT/
├── src/at/
│   ├── main.py       # ponto de entrada
│   ├── agent.py      # laço de conversa e confirmação de ações
│   ├── tools.py      # as 7 ferramentas e seus schemas
│   └── nexo.py       # cliente HTTP do backend
├── tests/            # testes (unittest)
├── requirements.txt  # dependências
├── pyproject.toml    # metadados do pacote
├── COMO_EXECUTAR.md  # passo a passo para rodar
└── CONVERSA.md       # registro do desenvolvimento
```

## Os códigos

### `main.py`: ponto de entrada

1. Carrega o `.env` com `load_dotenv()`.
2. Cria o `AsyncOpenAI` com a chave `OPENROUTER_API_KEY` e a URL da OpenRouter.
3. Chama `conversar(client, modelo)`, com o modelo vindo de `OPENROUTER_DEFAULT_MODEL`.

O projeto não usa o Agents SDK da OpenAI: o laço de conversa é escrito à mão em `agent.py`, sobre o cliente `AsyncOpenAI`. A função `main()` é também o comando `at` do pacote (`at.main:main`).

### `agent.py`: o cérebro da conversa

- **`prompt_sistema()`**: instruções ao modelo. Responder em português, usar a data de hoje, perguntar quando a pergunta for ambígua, nunca inventar IDs, usar os totais calculados pelas ferramentas (em vez de somar de cabeça) e limitar-se às categorias válidas.
- **`conversar()`**: loop de entrada do usuário. Mantém o `historico` da conversa e encerra com `sair`.
- **`responder()`**: o laço principal, com no máximo `MAX_ITERACOES = 8` voltas:
  1. Envia o histórico e os schemas das ferramentas ao modelo.
  2. Se o modelo respondeu só com texto, devolve a resposta.
  3. Se pediu ferramentas (`tool_calls`), executa cada uma e adiciona o resultado ao histórico; depois volta ao passo 1.
  4. Se estourar o limite, avisa o usuário para reformular a pergunta.
- **Validação antes da confirmação**: `tools.validar()` checa os argumentos das ações; se forem inválidos, o erro volta ao modelo sem incomodar o usuário com um `s/n`.
- **`_confirmar()`**: para ferramentas marcadas com `requer_confirmacao`, mostra o nome e os argumentos e pergunta `Confirmar? (s/n)`. Qualquer resposta diferente de `s` devolve "usuário recusou" ao modelo.

### `tools.py`: as ferramentas

Cada ferramenta tem a função, o schema enviado ao modelo e a marca `requer_confirmacao`.

| Ferramenta | Tipo | Endpoint do backend |
|---|---|---|
| `resumo_financeiro` | consulta | `GET /relatorios/financeiro/resumo` |
| `despesas_por_categoria` | consulta | `GET /relatorios/financeiro/despesas-por-categoria` |
| `maiores_despesas` | consulta | `GET /relatorios/financeiro/maiores-despesas` |
| `buscar_lancamentos` | consulta | `GET /lancamentos` |
| `buscar_contas` | consulta | `GET /contas` |
| `criar_lancamento` | **ação** | `POST /lancamentos` |
| `liquidar_conta` | **ação** | `POST /contas/{id}/liquidacao` |

Detalhes importantes:

- **`_listar()`** percorre todas as páginas do backend (até 20 de 100 itens), soma `quantidade` e `total_valor` e devolve ao modelo no máximo 50 itens. A soma usa `Decimal` (não `float`), então valores como 0,1 + 0,2 fecham exatamente. Totais de relatórios (`resumo_financeiro` etc.) vêm prontos do backend.
- **Validação local das ações** (`criar_lancamento`, `liquidar_conta`): campos obrigatórios, valor maior que zero com até 2 casas, tipo `RECEITA`/`DESPESA`, datas reais em `AAAA-MM-DD` (sem data futura na liquidação) e `conta_id` inteiro positivo. A categoria é texto livre. O backend continua sendo a validação autoritativa.
- **`liquidar_conta`** usa a data de hoje se nenhuma for informada; o backend rejeita datas futuras.
- **`executar(nome, args)`** é o despachante: localiza a ferramenta e devolve `{"erro": ...}` se o nome for desconhecido ou os argumentos forem inválidos.
- **`CATEGORIAS`** lista as categorias da base de exemplo (o backend aceita texto livre).

### `nexo.py`: cliente HTTP

Funções `get`, `post` e `patch` sobre o `httpx`, com timeout de 10 s. Os erros nunca viram exceção: voltam como `{"erro": ..., "detalhe": ...}` (`timeout`, `conexao`, `http_404` etc.), e o modelo consegue explicar o problema ao usuário. Parâmetros vazios são removidos antes do envio, e `NEXO_URL` é lida a cada chamada, porque o `.env` só é carregado depois dos imports.

## Tecnologias

- Python 3.12
- `openai` (cliente da OpenRouter), `httpx`, `python-dotenv`
- Backend: Spring Boot, Java 25, PostgreSQL 18, Flyway, Docker

## Limitações conhecidas

- Os testes automatizados cobrem as ferramentas (somas e validação), mas não o laço de conversa. Também não foram testados com o backend real: recusa (`n`) de uma ação, liquidação de conta e o limite de 8 iterações.
- O agente só funciona com modelos da OpenRouter que suportem tool use.
