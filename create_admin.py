from flask import Flask
from flask_sqlalchemy import SQLAlchemy
from flask_bcrypt import Bcrypt
from dotenv import load_dotenv
import os

load_dotenv()
db_user = os.getenv("DB_USER", "root")
db_pass = os.getenv("DB_PASS")
db_host = os.getenv("DB_HOST", "localhost")
db_name = os.getenv("DB_NAME", "chatbot_ucm")

app = Flask(__name__)
app.config['SQLALCHEMY_DATABASE_URI'] = f"mysql+mysqlconnector://{db_user}:{db_pass}@{db_host}/{db_name}"
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
db = SQLAlchemy(app)
bcrypt = Bcrypt(app)

class Admin(db.Model):
    __tablename__ = "admins"
    id = db.Column(db.Integer, primary_key=True)
    nome = db.Column(db.String(100), nullable=False)
    email = db.Column(db.String(100), unique=True, nullable=False)
    senha_hash = db.Column(db.String(255), nullable=False)

def create_admin(nome, email, senha):
    with app.app_context():
        existing_admin = Admin.query.filter_by(email=email).first()
        if existing_admin:
            print(f"Erro: O email {email} já está registrado.")
            return
        senha_hash = bcrypt.generate_password_hash(senha).decode('utf-8')
        
        new_admin = Admin(nome=nome, email=email, senha_hash=senha_hash)
        db.session.add(new_admin)
        try:
            db.session.commit()
            print(f"Administrador {nome} ({email}) criado com sucesso!")
        except Exception as e:
            db.session.rollback()
            print(f"Erro ao criar administrador: {str(e)}")

if __name__ == "__main__":
    create_admin(
        nome="Admin Teste",
        email="admin@ucm.ac.mz",
        senha="SenhaSegura123!" 
    )