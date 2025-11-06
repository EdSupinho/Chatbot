# Chatbot UCM

Sistema de chatbot inteligente com funcionalidades de aprendizado de máquina, análise de FAQ e sistema de feedback.

## Características

- Sistema de chatbot com processamento de linguagem natural
- Análise de FAQ e detecção de perguntas não respondidas
- Sistema de aprendizado contínuo
- Painel administrativo
- Integração com serviços externos
- Análise avançada de dados

## Tecnologias

- Python
- Flask
- SQLAlchemy
- Machine Learning
- MySQL

## Instalação

1. Clone o repositório
2. Crie um ambiente virtual (recomendado):
   ```bash
   python -m venv venv
   venv\Scripts\activate  # Windows
   # ou
   source venv/bin/activate  # Linux/Mac
   ```
3. Instale as dependências: `pip install -r requirements.txt`
4. Configure as variáveis de ambiente:
   - Copie o arquivo `env.example` para `.env`
   - Edite o arquivo `.env` com suas credenciais
5. Execute o aplicativo: `python App.py`

## Configuração

### Variáveis de Ambiente

Crie um arquivo `.env` na raiz do projeto (use `env.example` como template) com as seguintes variáveis:

- `GOOGLE_API_KEY`: Chave da API do Google
- `DB_USER`: Usuário do banco de dados
- `DB_PASS`: Senha do banco de dados
- `DB_HOST`: Host do banco de dados
- `DB_NAME`: Nome do banco de dados
- `SECRET_KEY`: Chave secreta para sessões (gere uma chave aleatória)

**⚠️ Importante:** O arquivo `.env` não é versionado no Git por questões de segurança. Nunca compartilhe suas credenciais!

## Estrutura do Projeto

- `App.py`: Aplicação principal Flask
- `routes.py`: Rotas da aplicação
- `utils.py`: Funções utilitárias
- `ml_models.py`: Modelos de machine learning
- `learning_system.py`: Sistema de aprendizado
- `Templates/`: Templates HTML

