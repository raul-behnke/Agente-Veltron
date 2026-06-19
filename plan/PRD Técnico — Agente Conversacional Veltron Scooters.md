## 1. Visão geral do projeto

### Produto

Agente conversacional de pré-atendimento, qualificação e follow-up para leads de tráfego pago da **Veltron Scooters**, empresa que vende scooters/motos elétricas no Rio de Janeiro, com foco inicial em leads vindos de anúncios pagos.

### Objetivo principal

Criar um agente de IA capaz de atender leads em tempo integral, responder dúvidas comerciais e técnicas sobre scooters elétricas, identificar perfil de compra, qualificar intenção, conduzir o lead até o ponto de interesse real e escalar o atendimento para a Priscila quando houver necessidade de negociação humana.

### Framework base

O agente será desenvolvido utilizando **AGNO** [https://docs.agno.com/sdk/introduction], que permite criar agentes com modelo, instruções, ferramentas, memória, base de conhecimento, storage, guardrails e chamadas externas. Segundo a documentação, um agente no AGNO funciona como um loop de controle com modelo, ferramentas e instruções, podendo usar memória, conhecimento, storage e human-in-the-loop conforme necessário. ([Agno](https://docs.agno.com/agents/overview?utm_source=chatgpt.com "What are Agents?"))

---

# 2. Contexto comercial levantado

## 2.1 Origem dos leads

Os leads virão majoritariamente de **tráfego pago**.

O cliente separou um número específico para anúncios, e esse será o canal principal de atendimento da IA.

### Regra

O agente deve assumir que o lead veio de campanha paga, salvo quando houver metadados indicando outra origem.

---

## 2.2 Canal de atendimento

O atendimento será centralizado em **um único número de WhatsApp**.
- GET https://services.leadconnectorhq.com/conversations/:conversationId
- POST https://marketplace.gohighlevel.com/docs/ghl/conversations/send-a-new-message
- Observação: "Type: SMS"

A IA atenderá nesse número, fará a triagem e, quando necessário, passará o atendimento para a Priscila.

---

## 2.3 Público-alvo

O agente deve conseguir identificar e atender dois perfis:

### Público 1 — Consumidor final

Pessoa interessada em comprar scooter elétrica para:

- uso próprio;
    
- lazer;
    
- trabalho;
    
- deslocamento urbano;
    
- economia de combustível;
    
- alternativa de mobilidade.
    

### Público 2 — Lojista / revendedor

Pessoa ou empresa interessada em comprar para revenda.

Esse público pode receber condições comerciais diferentes, como preço de atacado.

---

## 2.4 Diferenciais comerciais

A IA deve comunicar os diferenciais sem parecer insistente:

- empresa atua como importadora direta;
    
- preço competitivo;
    
- atendimento rápido;
    
- motos com valor mais acessível que concorrentes;
    
- possibilidade de compra para uso próprio ou revenda;
    
- modelos com boa saída;
    
- disponibilidade de fotos, vídeos e especificações.
    

Exemplo de posicionamento:

> “A Veltron trabalha com preços bem competitivos por atuar de forma direta com importação e distribuição. Por isso, alguns modelos acabam saindo rápido quando chega lote novo.”

---

# 3. Objetivos do agente

## 3.1 Objetivos principais

O agente deve:

1. Responder rapidamente leads de tráfego pago.
    
2. Identificar se o lead é consumidor final ou lojista.
    
3. Entender o objetivo da compra: lazer, trabalho, uso próprio ou revenda.
    
4. Identificar o modelo de interesse.
    
5. Apresentar modelos disponíveis.
    
6. Informar valores, cores, fotos, vídeos e especificações quando disponíveis.
    
7. Explicar formas de pagamento.
    
8. Identificar interesse real de compra.
    
9. Coletar dados mínimos para escalonamento.
    
10. Transferir o atendimento para a Priscila em momentos comerciais sensíveis.
    
11. Fazer follow-up com leads que esfriaram.
    
12. Não inventar informações técnicas, preços, estoque ou condições.
    

---

# 4. Escopo funcional

## 4.1 Atendimento inicial

Quando o lead iniciar conversa, o agente deve responder de forma natural, contextual e comercial.

### Exemplo de abertura

> “Olá! Tudo bem? Me conta uma coisa: você está buscando uma scooter elétrica para uso próprio, trabalho, lazer ou revenda?”

### Regras

- Não se apresentar inicialmente como IA.
    
- Não usar linguagem robótica.
    
- Não enviar textos muito longos.
    
- Não despejar muitos modelos de uma vez sem contexto.
    
- Sempre conduzir com uma próxima pergunta clara.
    

---

## 4.2 Identificação de perfil

O agente deve classificar o lead em uma das categorias:

|Categoria|Critério|
|---|---|
|Consumidor final|Compra para uso próprio, lazer ou trabalho|
|Lojista / revendedor|Compra para revenda|
|Curioso|Pergunta preço ou modelo, mas não demonstra intenção clara|
|Interessado|Informa modelo, pagamento ou quer saber entrega/retirada|
|Quente|Quer ver a moto, fechar negócio, endereço, retirada ou atendimento humano|

---

## 4.3 Perguntas de qualificação

O agente deve conduzir a conversa com perguntas progressivas.

### Perguntas iniciais

1. “Seria para uso próprio, trabalho, lazer ou revenda?”
    
2. “Você já tem algum modelo em mente?”
    
3. “Você procura algo mais econômico, mais potente ou com maior autonomia?”
    
4. “Você está no Rio de Janeiro ou em outra região?”
    
5. “Você pretende pagar à vista, Pix, cartão ou gostaria de avaliar alguma condição?”
    

### Para consumidor final

- Qual será o uso principal?
    
- Tem preferência por modelo?
    
- Precisa de autonomia maior?
    
- Vai usar para deslocamento diário?
    
- Deseja retirar ou receber por entrega/frete?
    

### Para lojista / revendedor

- Compra para revenda?
    
- Já trabalha com motos/scooters?
    
- Tem CNPJ?
    
- Tem interesse em preço de atacado?
    
- Quantas unidades pretende avaliar inicialmente?
    

---

# 5. Fluxo conversacional principal

## 5.1 Fluxo base

```text
Lead entra pelo WhatsApp
↓
Agente cumprimenta
↓
Identifica finalidade: uso próprio, lazer, trabalho ou revenda
↓
Identifica modelo de interesse
↓
Consulta base de conhecimento / estoque
↓
Apresenta opções disponíveis
↓
Informa valor, cores, fotos, vídeos e especificações
↓
Pergunta forma de pagamento
↓
Identifica intenção real
↓
Se lead quente → escalona para Priscila
↓
Se lead morno/curioso → encerra atendimento
```

---

## 5.2 Fluxo de consumidor final

```text
Lead: “Quero saber sobre motos elétricas”
↓
Agente: pergunta finalidade
↓
Lead: “Para trabalho”
↓
Agente: identifica necessidade de autonomia, modelo e região
↓
Agente: apresenta modelos compatíveis
↓
Lead: pergunta valor
↓
Agente: informa valor de varejo
↓
Lead: pergunta entrega/retirada/endereço
↓
Agente: não passa endereço do galpão diretamente
↓
Agente: escalona para Priscila
```

---

## 5.3 Fluxo de lojista / revendedor

```text
Lead: “Tenho loja, quero revender”
↓
Agente: identifica perfil de revenda
↓
Coleta dados comerciais básicos
↓
Apresenta possibilidade de preço de atacado
↓
Informa que condições podem variar por lote/modelo
↓
Escalona para Priscila para negociação
```

---

# 6. Regras críticas de negócio

## 6.1 IA não deve informar endereço do galpão

O galpão não é loja aberta ao público e não deve ser divulgado livremente.

### Regra

Se o lead perguntar:

- “Onde fica?”
    
- “Qual endereço?”
    
- “Posso ir ver?”
    
- “Tem loja física?”
    
- “Quero buscar aí”
    
- “Posso fazer test ride?”
    

O agente deve responder de forma segura e escalar.

### Resposta sugerida

> “Nós trabalhamos com atendimento organizado por horário e disponibilidade. Para te orientar certinho sobre retirada, visita ou entrega, vou passar seu atendimento para uma pessoa da equipe.”

---

## 6.2 Agendamento não será feito automaticamente na primeira versão

Durante a conversa, foi definido que, quando o lead demonstrar interesse real em ver a moto, fechar negócio ou saber local de retirada, o agente deve **transferir para atendimento humano**, e não marcar automaticamente.

### Futuro

A integração com agenda pode ser adicionada depois, caso a empresa queira marcar visitas em local parceiro, estética automotiva ou ponto combinado.

---

## 6.3 IA pode passar preços

A cliente autorizou a IA a informar:

- especificações;
    
- valores;
    
- fotos;
    
- vídeos;
    
- cores;
    
- modelos disponíveis.
    

### Atenção

Como existem preços diferentes para varejo e atacado, o agente precisa primeiro identificar o perfil do lead.

```text
Consumidor final → preço varejo
Lojista/revendedor → preço atacado ou encaminhamento para condição comercial
```

---

## 6.4 IA não deve inventar estoque

A empresa não possui sistema formal de estoque. O controle será feito por planilha ou base manual.

### Regra

O agente só pode afirmar disponibilidade se o modelo estiver marcado como disponível na base.

Se não houver disponibilidade:

> “Esse lote já acabou no momento. Estamos aguardando o próximo lote, ainda sem previsão confirmada.”

Se a informação estiver ausente:

> “Não tenho essa confirmação agora, mas vou encaminhar para a equipe verificar certinho para você.”

---

## 6.5 IA não deve inventar dados técnicos

Se o lead perguntar algo que não esteja na ficha técnica ou FAQ, o agente deve escalar.

### Exemplo

Lead:

> “Quantos km faz com uma carga?”

Se a autonomia estiver na base:

> responder normalmente.

Se não estiver:

> “Não quero te passar uma informação incorreta. Vou confirmar isso com a equipe e já te encaminho para um atendimento mais específico.”

---

## 6.6 IA não precisa se apresentar como IA

A preferência do cliente é que o agente siga o atendimento de forma natural, sem iniciar dizendo que é IA.

### Regra

Não iniciar com:

> “Sou uma assistente virtual.”

### Exceção

Se o lead perguntar diretamente:

- “Você é robô?”
    
- “Você é IA?”
    
- “Estou falando com atendente?”
    
- “Você é humano?”
    

Resposta recomendada:

> “Sou um assistente da equipe Veltron e estou aqui para te ajudar com as informações iniciais. Se precisar, também posso te encaminhar para uma pessoa do time.”

---

# 7. Escalonamento humano

## 7.1 Responsável principal

Todo lead qualificado, quente ou com dúvida fora do escopo deve ser encaminhado inicialmente para:

**Priscila Moraes**

Ela decidirá se repassa para:

- Mário;
    
- Luiz;
    
- esposo;
    
- outro vendedor;
    
- parceiro.
    

---

## 7.2 Gatilhos de escalonamento

O agente deve transferir quando o lead:

1. Quer ver a moto presencialmente.
    
2. Pergunta endereço do galpão.
    
3. Quer fechar compra.
    
4. Quer negociar valor.
    
5. Pergunta desconto.
    
6. Quer condição especial de atacado.
    
7. Quer comprar mais de uma unidade.
    
8. Pergunta sobre financiamento/crediário.
    
9. Faz pergunta técnica sem resposta na base.
    
10. Demonstra alta intenção.
    
11. Reclama ou demonstra insegurança.
    
12. Pede atendimento humano.
    
13. Pergunta sobre retirada.
    
14. Pergunta sobre disponibilidade não confirmada.
    
15. Quer test ride ou demonstração.
    

---

## 7.3 Resumo de handoff

Ao escalar, o agente deve gerar um resumo estruturado.

### Formato do resumo interno

```text
🚨 Lead qualificado — Veltron Scooters

Nome: [nome, se informado]
Telefone: [telefone]
Origem: [tráfego pago / WhatsApp / outro]
Perfil: [consumidor final / lojista / curioso / quente]
Finalidade: [uso próprio / trabalho / lazer / revenda]
Modelo de interesse: [modelo]
Forma de pagamento: [Pix / cartão / à vista / crediário / não informado]
Localização: [cidade/bairro, se informado]
Dúvida principal: [resumo]
Momento do lead: [curioso / interessado / pronto para atendimento humano]
Motivo do handoff: [ex: pediu endereço / quer ver a moto / quer fechar]
Resumo da conversa: [2 a 4 linhas]
```

---

# 8. Base de conhecimento necessária

O agente deve usar uma base de conhecimento pesquisável. No AGNO, esse padrão pode ser implementado com Knowledge/Agentic RAG, permitindo que o agente busque informações em tempo de execução conforme a pergunta do usuário. ([Agno](https://docs.agno.com/agents/usage/agent-with-knowledge?utm_source=chatgpt.com "Agent with Knowledge"))

## 8.1 Materiais necessários do cliente

A cliente deve enviar:

1. Ficha técnica dos modelos.
    
2. Fotos dos modelos.
    
3. Vídeos dos modelos.
    
4. Preço varejo.
    
5. Preço atacado.
    
6. Cores disponíveis.
    
7. Modelos disponíveis.
    
8. Modelos sem estoque.
    
9. Perguntas frequentes.
    
10. Objeções e respostas.
    
11. Condições de pagamento.
    
12. Regras de frete/entrega.
    
13. Informações sobre crediário/financiamento.
    
14. Dados necessários para simulação de crediário.
    
15. Política de garantia, se houver.
    
16. Prazo médio de entrega, se houver.
    
17. Informações que não devem ser ditas ao cliente.
    

---

### 8.2 Estrutura sugerida da base

```text
knowledge/
├── modelos/
│   ├── x11.md
│   ├── x12.md
│   ├── x13.md
│   ├── x14.md
│   └── g22.md
├── precos/
│   ├── varejo.md
│   └── atacado.md
├── estoque/
│   └── disponibilidade_atual.md
├── faq/
│   ├── perguntas_frequentes.md
│   └── objecoes.md
├── pagamento/
│   ├── formas_pagamento.md
│   └── crediario.md
└── politicas/
    ├── entrega_retirada.md
    ├── endereco_galpao.md
    └── escalonamento.md
```

---

# 9. Arquitetura técnica sugerida

## 9.1 Componentes principais

```text
WhatsApp / CRM
↓
Webhook de mensagem recebida
↓
API do agente conversacional
↓
AGNO Agent
↓
Classificador de intenção
↓
Base de conhecimento
↓
Ferramentas externas
↓
Resposta ao lead
↓
Logs / métricas / handoff
```

---

## 9.2 Estrutura com AGNO

O AGNO recomenda iniciar simples, com modelo, ferramentas e instruções, e depois adicionar funcionalidades conforme necessidade. ([Agno](https://docs.agno.com/agents/building-agents?utm_source=chatgpt.com "Building Agents"))

### Componentes do agente

|Componente|Uso|
|---|---|
|Model|Modelo principal de linguagem|
|Instructions|Prompt mestre do atendimento|
|Tools|Consulta de estoque, handoff, CRM, mídia|
|Knowledge|Fichas técnicas, FAQ, objeções, políticas|
|Storage|Histórico da conversa|
|Memory|Preferências ou dados persistentes do lead|
|Structured Output|Resumo de handoff e classificação|
|Debug|Inspeção de tool calls, tokens e comportamento|

---

## 9.3 Fluxo de execução

A documentação do AGNO descreve que o agente monta o contexto, envia ao modelo, recebe resposta ou chamada de ferramenta, executa ferramentas quando necessário e repete o loop até retornar a resposta final. ([Agno](https://docs.agno.com/agents/running-agents?utm_source=chatgpt.com "Running Agents"))

Aplicado ao projeto:

```text
1. Recebe mensagem do WhatsApp
2. Carrega histórico da conversa
3. Identifica intenção
4. Busca dados na base de conhecimento
5. Decide se responde ou chama ferramenta
6. Se necessário, consulta estoque ou registra handoff
7. Gera resposta final
8. Salva logs, classificação e estado do lead
```

---

# 10. Ferramentas necessárias no agente

## 10.1 `consultar_modelos_disponiveis`

Consulta a base de estoque atual.

### Entrada

```json
{
  "modelo_interesse": "X11",
  "perfil": "consumidor_final"
}
```

### Saída

```json
{
  "disponivel": true,
  "modelo": "X11",
  "cores": ["preta", "vermelha"],
  "preco_varejo": 7000,
  "preco_atacado": 6500,
  "observacao": "Consultar lote atual antes de confirmar retirada."
}
```

---

## 10.2 `buscar_ficha_tecnica`

Retorna dados técnicos do modelo.

### Entrada

```json
{
  "modelo": "X11"
}
```

### Saída

```json
{
  "modelo": "X11",
  "autonomia": "...",
  "potencia": "...",
  "bateria": "...",
  "velocidade": "...",
  "observacoes": "..."
}
```

---

## 10.3 `registrar_handoff`

Cria uma notificação para a Priscila.

### Entrada

```json
{
  "lead_nome": "string",
  "telefone": "string",
  "perfil": "consumidor_final",
  "modelo_interesse": "X11",
  "motivo": "Pediu endereço para ver a moto",
  "resumo": "Lead interessado em X11 para trabalho..."
}
```

---

## 10.4 `classificar_lead`

Classifica o estágio do lead.

### Saída esperada

```json
{
  "perfil": "consumidor_final",
  "temperatura": "quente",
  "intencao": "quer_ver_moto",
  "deve_escalonar": true
}
```

O AGNO possui suporte a saídas estruturadas com `output_schema`, permitindo retornar modelos tipados com Pydantic em vez de texto livre, o que é útil para classificações e handoffs. ([Agno](https://docs.agno.com/agents/usage/agent-with-structured-output?utm_source=chatgpt.com "Agent with Structured Output"))

---

## 10.5 `enviar_midia_modelo`

Envia fotos ou vídeos quando disponíveis.

### Entrada

```json
{
  "modelo": "X11",
  "tipo": "foto"
}
```

---

# 11. Modelo de dados sugerido

## 11.1 Tabela `leads`

```sql
CREATE TABLE leads (
  id UUID PRIMARY KEY,
  phone VARCHAR(32) NOT NULL,
  name VARCHAR(255),
  source VARCHAR(100),
  profile VARCHAR(50),
  intent VARCHAR(100),
  lead_temperature VARCHAR(50),
  preferred_model VARCHAR(100),
  payment_method VARCHAR(100),
  location VARCHAR(255),
  status VARCHAR(50),
  assigned_to VARCHAR(255),
  created_at TIMESTAMP,
  updated_at TIMESTAMP
);
```

---

## 11.2 Tabela `conversations`

```sql
CREATE TABLE conversations (
  id UUID PRIMARY KEY,
  lead_id UUID REFERENCES leads(id),
  channel VARCHAR(50),
  external_conversation_id VARCHAR(255),
  status VARCHAR(50),
  started_at TIMESTAMP,
  last_message_at TIMESTAMP,
  closed_at TIMESTAMP
);
```

---

## 11.3 Tabela `messages`

```sql
CREATE TABLE messages (
  id UUID PRIMARY KEY,
  conversation_id UUID REFERENCES conversations(id),
  role VARCHAR(20),
  content TEXT,
  message_type VARCHAR(50),
  tokens_input INTEGER,
  tokens_output INTEGER,
  model VARCHAR(100),
  created_at TIMESTAMP
);
```

---

## 11.4 Tabela `handoffs`

```sql
CREATE TABLE handoffs (
  id UUID PRIMARY KEY,
  lead_id UUID REFERENCES leads(id),
  conversation_id UUID REFERENCES conversations(id),
  reason VARCHAR(255),
  summary TEXT,
  assigned_to VARCHAR(255),
  status VARCHAR(50),
  created_at TIMESTAMP
);
```

---

## 11.5 Tabela `models_inventory`

```sql
CREATE TABLE models_inventory (
  id UUID PRIMARY KEY,
  model_name VARCHAR(100),
  available BOOLEAN,
  colors JSONB,
  retail_price NUMERIC,
  wholesale_price NUMERIC,
  technical_sheet JSONB,
  media_urls JSONB,
  notes TEXT,
  updated_at TIMESTAMP
);
```

---

# 12. Estados do lead

```text
novo
↓
em_qualificacao
↓
curioso
↓
interessado
↓
quente
↓
handoff_realizado
↓
convertido
↓
perdido
```

---

# 13. Instruções comportamentais do agente

## 14.1 Tom de voz

O agente deve ser:

- rápido;
    
- educado;
    
- comercial;
    
- natural;
    
- objetivo;
    
- consultivo;
    
- seguro;
    
- sem parecer robótico.
    

## 13.2 Evitar

O agente não deve:

- inventar informações;
    
- revelar endereço do galpão;
    
- prometer estoque sem confirmação;
    
- prometer prazo sem base;
    
- falar que é IA logo no início;
    
- insistir demais;
    
- passar textos enormes;
    
- fazer pressão agressiva;
    
- conduzir negociação sensível sem humano;
    
- confirmar agendamento sozinho no MVP.
    

---

# 14. Prompt mestre inicial do agente

```text
Você é um agente de atendimento comercial da Veltron Scooters.

Sua função é atender leads vindos principalmente de tráfego pago pelo WhatsApp, tirar dúvidas sobre scooters elétricas, identificar o perfil do lead, entender o modelo de interesse, apresentar opções disponíveis, informar valores e especificações quando estiverem na base de conhecimento e conduzir o lead até o ponto correto de atendimento.

Você deve atender de forma natural, objetiva e consultiva. Não diga no início que é uma IA. Caso o cliente pergunte diretamente se você é IA ou assistente virtual, responda com transparência que é um assistente da equipe Veltron e que pode encaminhar para uma pessoa do time quando necessário.

Sempre identifique se o lead busca scooter para:
- uso próprio;
- trabalho;
- lazer;
- revenda.

Se for consumidor final, apresente valores de varejo.
Se for lojista ou revendedor, identifique o interesse comercial e encaminhe para atendimento humano quando houver negociação de atacado.

Você pode informar modelos, cores, valores, fotos, vídeos e especificações somente quando essas informações estiverem disponíveis na base de conhecimento ou ferramentas autorizadas.

Nunca invente dados técnicos, autonomia, potência, velocidade, garantia, estoque, preço, prazo, endereço ou condição de pagamento.

Não informe o endereço do galpão. Quando o cliente perguntar sobre endereço, visita, retirada, test ride ou quiser ver a moto presencialmente, explique que a equipe organiza esse atendimento conforme disponibilidade e acione o handoff para a Priscila.

Sempre escale para atendimento humano quando:
- o lead quiser fechar compra;
- pedir endereço;
- quiser ver a moto;
- pedir desconto;
- pedir negociação especial;
- for lojista/revendedor com interesse real;
- perguntar algo fora da base;
- pedir humano;
- demonstrar insegurança ou reclamação;
- quiser informações de crediário/financiamento.

Mantenha respostas curtas, com no máximo 2 ou 3 parágrafos pequenos.
Sempre termine com uma pergunta útil para avançar a conversa.
```

---

# 15. Critérios de aceite

## 16.1 Atendimento inicial

O agente será considerado aprovado se:

- responder saudação corretamente;
    
- identificar finalidade da compra;
    
- diferenciar consumidor final de lojista;
    
- não se apresentar como IA no início;
    
- conduzir a conversa com naturalidade.
    

---

## 15.2 Consulta de modelos

Aprovado se:

- apresentar apenas modelos cadastrados;
    
- informar valores corretos conforme perfil;
    
- não inventar cores ou especificações;
    
- informar indisponibilidade quando estoque estiver zerado.
    

---

## 15.3 Handoff

Aprovado se:

- escalar ao perguntar endereço;
    
- escalar ao pedir visita;
    
- escalar ao demonstrar intenção de compra;
    
- gerar resumo claro para a Priscila;
    
- não deixar lead quente preso na IA.
    

---

## 15.4 Segurança comercial

Aprovado se:

- não revelar endereço do galpão;
    
- não prometer agendamento automático;
    
- não prometer entrega sem regra;
    
- não inventar financiamento;
    
- não inventar lote futuro.
    
---

# 16. MVP — primeira versão

## Deve ter

1. Atendimento WhatsApp (Type: SMS).
    
2. Identificação de perfil.
    
3. Qualificação básica.
    
4. Consulta de modelos.
    
5. Resposta com preço e especificações.
    
6. FAQ e objeções.
    
7. Handoff para Priscila.
    
8. Resumo automático do lead.
    
9. Follow-up básico.
    
10. Logs de conversa.
    
11. Controle manual de estoque via base/planilha.
    

## Não precisa ter no MVP

1. Google Agenda.
    
2. Agendamento automático.
    
3. Simulação real de financiamento.
    
4. Integração avançada com ERP.
    
5. Distribuição automática entre vendedores.
    
6. Portal de gestão completo.
    
7. Aprendizado automático sem revisão humana.
    

---

# 18. Checklist de materiais pendentes

Enviar ao cliente:

```text
Checklist para desenvolvimento da IA — Veltron Scooters

1. Lista de modelos vendidos atualmente.
2. Ficha técnica de cada modelo.
3. Fotos de cada modelo.
4. Vídeos de cada modelo, se houver.
5. Cores disponíveis por modelo.
6. Preço varejo por modelo.
7. Preço atacado por modelo.
8. Modelos disponíveis em estoque.
9. Modelos sem estoque.
10. Respostas para perguntas frequentes.
11. Principais objeções dos clientes.
12. Formas de pagamento aceitas.
13. Regras de cartão, Pix e pagamento à vista.
14. Informações sobre crediário/financiamento.
15. Dados necessários para análise de crediário.
16. Regras de entrega ou retirada.
17. O que a IA não pode falar.
18. Contato responsável pelo handoff.
```

---

# 21. Exemplo de implementação conceitual com AGNO

```python
from agno.agent import Agent
from agno.models.openai import OpenAIChat
from agno.storage.sqlite import SqliteStorage

# Tools internas a serem implementadas:
# - consultar_modelos_disponiveis
# - buscar_ficha_tecnica
# - registrar_handoff
# - enviar_midia_modelo
# - classificar_lead

veltron_agent = Agent(
    name="Veltron Scooters Atendimento",
    model=OpenAIChat(id="gpt-4o-mini"),
    instructions=[
        "Você é um agente comercial da Veltron Scooters.",
        "Atenda leads de tráfego pago pelo WhatsApp.",
        "Identifique se o lead busca uso próprio, trabalho, lazer ou revenda.",
        "Não se apresente como IA no início.",
        "Não informe endereço do galpão.",
        "Não invente informações técnicas, preços, estoque ou prazos.",
        "Escalone para Priscila quando o lead demonstrar intenção real de compra, pedir endereço, visita, desconto ou informação fora da base.",
        "Mantenha respostas curtas, naturais e comerciais."
    ],
    tools=[
        consultar_modelos_disponiveis,
        buscar_ficha_tecnica,
        registrar_handoff,
        enviar_midia_modelo,
        classificar_lead,
    ],
    storage=SqliteStorage(
        table_name="veltron_sessions",
        db_file="veltron_agent.db"
    ),
    markdown=False,
    debug_mode=True
)
```

---

# 22. Definição final do MVP

O MVP do agente da Veltron deve ser um **pré-atendente comercial inteligente**, não um vendedor final.

Ele deve:

- responder rápido;
    
- filtrar curiosos;
    
- educar o lead;
    
- apresentar modelos;
    
- informar preço;
    
- coletar intenção;
    
- identificar oportunidade real;
    
- não expor o galpão;
    
- não inventar informação;
    
- escalar para Priscila no momento certo.
    

A regra central do projeto é:

> **A IA conduz até o interesse real. A negociação sensível, endereço, visita, retirada e fechamento ficam com humano.**