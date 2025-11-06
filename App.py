from flask import Flask, session
from flask_sqlalchemy import SQLAlchemy
from flask_bcrypt import Bcrypt
from dotenv import load_dotenv
import os
import logging

logging.basicConfig(
    level=logging.DEBUG,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

load_dotenv()
api_key = os.getenv("GOOGLE_API_KEY")
db_user = os.getenv("DB_USER", "root")
db_pass = os.getenv("DB_PASS")
db_host = os.getenv("DB_HOST", "localhost")
db_name = os.getenv("DB_NAME", "chatbot_ucm")
secret_key = os.getenv("SECRET_KEY", "chave_super_secreta")

if not api_key:
    raise ValueError("Nenhuma chave API Google encontrada no .env")

app = Flask(__name__)
app.config['SQLALCHEMY_DATABASE_URI'] = f"mysql+mysqlconnector://{db_user}:{db_pass}@{db_host}/{db_name}"
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
app.config['SECRET_KEY'] = secret_key
app.config['SESSION_COOKIE_SECURE'] = True
app.config['SESSION_COOKIE_HTTPONLY'] = True
app.config['JSON_AS_ASCII'] = False  
app.config['JSONIFY_PRETTYPRINT_REGULAR'] = True
app.config['PERMANENT_SESSION_LIFETIME'] = 3600
app.config['MAX_CONTENT_LENGTH'] = 5 * 1024 * 1024

db = SQLAlchemy(app)
bcrypt = Bcrypt(app)

from routes import *
from models import *
from ml_models import ml_manager
from advanced_analytics import analytics
from training_system import training_system, data_validator

def init_db():
    with app.app_context():
        db.create_all()
        logger.info("Banco de dados inicializado")
        
        total_faqs = FAQ.query.count()
        logger.info(f"Total de FAQs: {total_faqs}")
        
        if total_faqs == 0:
            logger.warning("⚠️  Nenhuma FAQ! Adicione através do admin.")
        
        try:
            logger.info("🤖 Inicializando modelos de Machine Learning...")
            ml_manager.initialize_models()
            logger.info("✅ Modelos ML inicializados com sucesso")
        except Exception as e:
            logger.error(f"❌ Erro ao inicializar modelos ML: {str(e)}")
        
        try:
            if total_faqs > 0:
                logger.info("🧠 Executando treinamento inicial...")
                training_result = training_system.run_full_training_cycle()
                if training_result.get('success'):
                    logger.info("✅ Treinamento inicial concluído")
                else:
                    logger.warning(f"⚠️ Treinamento inicial falhou: {training_result.get('message')}")
        except Exception as e:
            logger.error(f"❌ Erro no treinamento inicial: {str(e)}")
        
      


if __name__ == "__main__":
    init_db()
    app.run(debug=True)