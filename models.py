from App import db
from datetime import datetime

class Admin(db.Model):
    __tablename__ = "admins"
    id = db.Column(db.Integer, primary_key=True)
    nome = db.Column(db.String(100), nullable=False)
    email = db.Column(db.String(100), unique=True, nullable=False)
    senha_hash = db.Column(db.String(255), nullable=False)

class FAQ(db.Model):
    __tablename__ = "faqs"
    id = db.Column(db.Integer, primary_key=True)
    pergunta = db.Column(db.String(255), nullable=False)
    resposta = db.Column(db.Text, nullable=False)
    tags = db.Column(db.String(255))
    atualizado_em = db.Column(db.DateTime, server_default=db.func.now(), onupdate=db.func.now())

class PerguntaNaoRespondida(db.Model):
    __tablename__ = "perguntas_nao_respondidas"
    id = db.Column(db.Integer, primary_key=True)
    pergunta = db.Column(db.Text, nullable=False)
    sessao_id = db.Column(db.Integer, db.ForeignKey("sessoes.id", ondelete="SET NULL"))
    contexto = db.Column(db.Text)
    tentativas_resposta = db.Column(db.Integer, default=0)
    status = db.Column(db.Enum("pendente", "respondida", "arquivada", name="status_pergunta"), default="pendente")
    criado_em = db.Column(db.DateTime, server_default=db.func.now())
    respondida_em = db.Column(db.DateTime)
    resposta_admin = db.Column(db.Text)

class Sessao(db.Model):
    __tablename__ = "sessoes"
    id = db.Column(db.Integer, primary_key=True)
    session_id = db.Column(db.String(50), unique=True, nullable=False)
    criado_em = db.Column(db.DateTime, server_default=db.func.now())
    ultimo_acesso = db.Column(db.DateTime, server_default=db.func.now(), onupdate=db.func.now())

class Historico(db.Model):
    __tablename__ = "historico_conversas"
    id = db.Column(db.Integer, primary_key=True)
    sessao_id = db.Column(db.Integer, db.ForeignKey("sessoes.id", ondelete="CASCADE"), nullable=False)
    remetente = db.Column(db.Enum("usuario", "bot"), nullable=False)
    mensagem = db.Column(db.Text, nullable=False)
    criado_em = db.Column(db.DateTime, server_default=db.func.now())

class DecisionLog(db.Model):
    __tablename__ = "decision_logs"
    id = db.Column(db.Integer, primary_key=True)
    sessao_id = db.Column(db.Integer, db.ForeignKey("sessoes.id", ondelete="SET NULL"))
    faq_id = db.Column(db.Integer, db.ForeignKey("faqs.id", ondelete="SET NULL"))
    match_score = db.Column(db.Float)
    decision = db.Column(db.Enum("direct", "suggest", "llm", "llm_fallback", name="decision_type"), nullable=False)
    query = db.Column(db.Text, nullable=False)
    criado_em = db.Column(db.DateTime, server_default=db.func.now())

class Feedback(db.Model):
    __tablename__ = "feedback"
    id = db.Column(db.Integer, primary_key=True)
    sessao_id = db.Column(db.Integer, db.ForeignKey("sessoes.id", ondelete="CASCADE"), nullable=False)
    historico_id = db.Column(db.Integer, db.ForeignKey("historico_conversas.id", ondelete="SET NULL"))
    faq_id = db.Column(db.Integer, db.ForeignKey("faqs.id", ondelete="SET NULL"))
    pergunta_usuario = db.Column(db.Text, nullable=False)
    resposta_bot = db.Column(db.Text, nullable=False)
    avaliacao = db.Column(db.Enum("positiva", "negativa", "positivo", "negativo", "bom", "ruim", name="avaliacao_feedback"), nullable=False)
    comentario = db.Column(db.Text)
    contexto_resposta = db.Column(db.String(50))
    score_match = db.Column(db.Float)
    criado_em = db.Column(db.DateTime, server_default=db.func.now())