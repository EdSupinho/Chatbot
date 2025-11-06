"""
Script simples para fazer push do código para o GitHub
"""
import subprocess
import sys

def setup_github_repo(repo_url):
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
            print("⚠️  Remote 'origin' já existe.")
            resposta = input("Deseja substituir? (s/N): ").strip().lower()
            if resposta in ['s', 'sim', 'y', 'yes']:
                subprocess.run(["git", "remote", "remove", "origin"], check=True)
            else:
                print("Operação cancelada.")
                return False
        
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
        
        print(f"📤 Fazendo push para a branch '{branch}'...")
        subprocess.run(["git", "push", "-u", "origin", branch], check=True)
        
        print("✅ Código enviado com sucesso para o GitHub!")
        return True
    except subprocess.CalledProcessError as e:
        print(f"❌ Erro: {e}")
        return False

if __name__ == "__main__":
    print("=" * 60)
    print("🚀 Push para GitHub")
    print("=" * 60)
    
    print("\n📋 Instruções:")
    print("1. Crie um repositório no GitHub: https://github.com/new")
    print("2. Copie a URL do repositório (HTTPS ou SSH)")
    print("3. Cole a URL abaixo\n")
    
    repo_url = input("🔗 URL do repositório GitHub: ").strip()
    
    if not repo_url:
        print("❌ URL não fornecida. Operação cancelada.")
        sys.exit(1)
    
    # Verifica se a URL é válida
    if not (repo_url.startswith("https://github.com/") or repo_url.startswith("git@github.com:")):
        print("⚠️  A URL não parece ser uma URL válida do GitHub.")
        resposta = input("Deseja continuar mesmo assim? (s/N): ").strip().lower()
        if resposta not in ['s', 'sim', 'y', 'yes']:
            sys.exit(1)
    
    setup_github_repo(repo_url)

