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
2. Instale as dependências: `pip install -r requirements.txt`
3. Configure as variáveis de ambiente no arquivo `.env`
4. Execute o aplicativo: `python App.py`

## Configuração

Certifique-se de configurar as seguintes variáveis de ambiente:
- `GOOGLE_API_KEY`: Chave da API do Google
- `DB_USER`: Usuário do banco de dados
- `DB_PASS`: Senha do banco de dados
- `DB_HOST`: Host do banco de dados
- `DB_NAME`: Nome do banco de dados
- `SECRET_KEY`: Chave secreta para sessões

## Estrutura do Projeto

- `App.py`: Aplicação principal Flask
- `routes.py`: Rotas da aplicação
- `utils.py`: Funções utilitárias
- `ml_models.py`: Modelos de machine learning
- `learning_system.py`: Sistema de aprendizado
- `Templates/`: Templates HTML

