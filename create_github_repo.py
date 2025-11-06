"""
Script para criar um repositório no GitHub e fazer push do código
"""
import requests
import subprocess
import sys
import os

def create_github_repo(repo_name, description="", private=False, token=None):
    """
    Cria um repositório no GitHub usando a API
    """
    if not token:
        print("❌ Token de acesso do GitHub não fornecido!")
        print("\nPara obter um token:")
        print("1. Acesse: https://github.com/settings/tokens")
        print("2. Clique em 'Generate new token (classic)'")
        print("3. Selecione o escopo 'repo'")
        print("4. Copie o token gerado")
        return None
    
    url = "https://api.github.com/user/repos"
    headers = {
        "Authorization": f"token {token}",
        "Accept": "application/vnd.github.v3+json"
    }
    data = {
        "name": repo_name,
        "description": description,
        "private": private
    }
    
    try:
        response = requests.post(url, headers=headers, json=data)
        if response.status_code == 201:
            repo_info = response.json()
            print(f"✅ Repositório '{repo_name}' criado com sucesso!")
            print(f"📦 URL: {repo_info['html_url']}")
            return repo_info['clone_url']
        else:
            print(f"❌ Erro ao criar repositório: {response.status_code}")
            print(f"Resposta: {response.text}")
            return None
    except Exception as e:
        print(f"❌ Erro: {e}")
        return None

def setup_remote_and_push(repo_url):
    """
    Configura o remote e faz push do código
    """
    try:
        # Verifica se já existe um remote
        result = subprocess.run(
            ["git", "remote", "-v"],
            capture_output=True,
            text=True
        )
        
        if "origin" in result.stdout:
            print("⚠️  Remote 'origin' já existe. Removendo...")
            subprocess.run(["git", "remote", "remove", "origin"], check=True)
        
        # Adiciona o remote
        print(f"🔗 Adicionando remote: {repo_url}")
        subprocess.run(["git", "remote", "add", "origin", repo_url], check=True)
        
        # Verifica a branch atual
        result = subprocess.run(
            ["git", "branch", "--show-current"],
            capture_output=True,
            text=True
        )
        branch = result.stdout.strip() or "master"
        
        # Faz push
        print(f"📤 Fazendo push para a branch '{branch}'...")
        subprocess.run(["git", "push", "-u", "origin", branch], check=True)
        
        print("✅ Código enviado com sucesso para o GitHub!")
        return True
    except subprocess.CalledProcessError as e:
        print(f"❌ Erro ao fazer push: {e}")
        return False

if __name__ == "__main__":
    print("=" * 60)
    print("🚀 Criador de Repositório GitHub")
    print("=" * 60)
    
    # Nome do repositório
    repo_name = input("\n📝 Nome do repositório (ou pressione Enter para 'meu_chatbot'): ").strip()
    if not repo_name:
        repo_name = "meu_chatbot"
    
    # Descrição
    description = input("📄 Descrição (opcional): ").strip()
    if not description:
        description = "Sistema de chatbot inteligente com funcionalidades de aprendizado de máquina"
    
    # Visibilidade
    private_input = input("🔒 Repositório privado? (s/N): ").strip().lower()
    private = private_input in ['s', 'sim', 'y', 'yes']
    
    # Token
    token = input("\n🔑 Token de acesso do GitHub (ou pressione Enter para pular): ").strip()
    
    if not token:
        print("\n⚠️  Token não fornecido. Você pode criar o repositório manualmente:")
        print("1. Acesse: https://github.com/new")
        print(f"2. Crie um repositório chamado '{repo_name}'")
        print("3. Execute os seguintes comandos:")
        print(f"   git remote add origin https://github.com/SEU_USUARIO/{repo_name}.git")
        print(f"   git push -u origin master")
        sys.exit(0)
    
    # Cria o repositório
    repo_url = create_github_repo(repo_name, description, private, token)
    
    if repo_url:
        # Configura remote e faz push
        setup_remote_and_push(repo_url)
    else:
        print("\n⚠️  Não foi possível criar o repositório automaticamente.")
        print("Você pode criar manualmente em: https://github.com/new")

