from flask import render_template, request, jsonify, redirect, url_for, flash, session, Response
from flask_wtf import FlaskForm
from wtforms import StringField, PasswordField, SubmitField, TextAreaField
from wtforms.validators import DataRequired, Email, Length
from werkzeug.security import check_password_hash
from werkzeug.utils import secure_filename
from datetime import datetime, timedelta
import time
import logging
from rapidfuzz import fuzz

from App import app, db, bcrypt
from models import Admin, FAQ, PerguntaNaoRespondida, Sessao, Historico, DecisionLog, Feedback
from utils import (normalizar, calcular_score_faq, detectar_tipo_pergunta, 
                  salvar_historico, salvar_pergunta_nao_respondida, 
                  resposta_fallback_gemini, get_cached_response, set_cached_response,
                  salvar_feedback, extrair_palavras_chave)
from ml_models import ml_manager
from advanced_analytics import analytics
from training_system import training_system, data_validator
from external_services import external_services
from feedback_system import (
    collect_user_feedback, get_feedback_categories, get_feedback_reasons,
    get_feedback_stats, get_improvement_suggestions, get_error_patterns,
    auto_improve_system
)
from faq_analyzer import faq_analyzer



logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class LoginForm(FlaskForm):
    email = StringField("Email", validators=[DataRequired(), Email()])
    senha = PasswordField("Senha", validators=[DataRequired()])
    submit = SubmitField("Entrar")

class FAQForm(FlaskForm):
    pergunta = StringField("Pergunta", validators=[DataRequired(), Length(min=5, max=255)])
    resposta = TextAreaField("Resposta", validators=[DataRequired()])
    tags = StringField("Tags", validators=[Length(max=255)])
    submit = SubmitField("Salvar")

# ================== ROTA PRINCIPAL DE CHAT ==================
@app.route("/api/suggestions", methods=["POST"])
def get_suggestions():
    """Endpoint para buscar sugestões de perguntas"""
    try:
        data = request.json
        query = data.get("query", "").strip()
        
        if len(query) < 2:
            return jsonify({"suggestions": []})
        
        # Buscar FAQs similares
        faqs = FAQ.query.all()
        suggestions = []
        
        for faq in faqs:
            score = calcular_score_faq(normalizar(query), faq)
            if score > 30:  # Limiar para sugestões
                suggestions.append({
                    "pergunta": faq.pergunta,
                    "resposta_curta": faq.resposta[:100] + "..." if len(faq.resposta) > 100 else faq.resposta,
                    "score": score,
                    "faq_id": faq.id
                })
        
        # Ordenar por score e limitar
        suggestions.sort(key=lambda x: x["score"], reverse=True)
        suggestions = suggestions[:5]  # Top 5 sugestões
        
        return jsonify({"suggestions": suggestions})
        
    except Exception as e:
        logger.error(f"Erro ao buscar sugestões: {str(e)}")
        return jsonify({"suggestions": []})

@app.route("/api/feedback", methods=["POST"])
def save_feedback():
    """Endpoint para salvar feedback rápido"""
    try:
        data = request.json
        feedback_type = data.get("type")  
        faq_id = data.get("faq_id")
        message = data.get("message", "")
        session_id = data.get("session_id")
        
        if not feedback_type or not session_id:
            return jsonify({"success": False, "error": "Dados incompletos"})
        
        avaliacao_map = {
            "positive": "bom",
            "negative": "ruim"
        }
        
        avaliacao = avaliacao_map.get(feedback_type, "regular")
        
        
        sessao = Sessao.query.filter_by(session_id=session_id).first()
        if not sessao:
            return jsonify({"success": False, "error": "Sessão não encontrada"})
        
        
        feedback = Feedback(
            sessao_id=sessao.id,
            faq_id=int(faq_id) if faq_id else None,
            pergunta_usuario=message,
            resposta_bot=message,  
            avaliacao=avaliacao,
            contexto_resposta="quick_feedback"
        )
        
        db.session.add(feedback)
        db.session.commit()
        
        logger.info(f"Feedback rápido salvo: {feedback_type} - FAQ: {faq_id}")
        
        return jsonify({"success": True})
        
    except Exception as e:
        logger.error(f"Erro ao salvar feedback: {str(e)}")
        db.session.rollback()
        return jsonify({"success": False, "error": str(e)})

@app.route("/api/chat", methods=["POST"])
def chat():
    inicio_request = time.time()
    data = request.json
    user_message_raw = data.get("message", "").strip()
    session_id = data.get("session_id")

    if not user_message_raw:
        return jsonify({"error": "Mensagem vazia"}), 400

    # Validar e sanitizar input do usuário
    from utils import validar_input_usuario
    valido, user_message, erro = validar_input_usuario(user_message_raw)
    if not valido:
        logger.warning(f"⚠️ Input inválido: {erro}")
        return jsonify({"error": erro or "Mensagem inválida"}), 400

    logger.info(f"=== PERGUNTA === Sessão: {session_id}")
    logger.info(f"Original: {user_message}")

    try:
        
        sessao = Sessao.query.filter_by(session_id=session_id).first()
        if not sessao:
            sessao = Sessao(session_id=session_id)
            db.session.add(sessao)
            db.session.commit()

        user_message_norm = normalizar(user_message)
        logger.info(f"Normalizada: {user_message_norm}")

        if user_message_norm.lower() in {"sim", "sim.", "sim!", "isso", "correto", "exato", "perfeito"}:
            last_faq_id = session.get('last_suggested_faq_id')
            if last_faq_id:
                faq = FAQ.query.get(last_faq_id)
                if faq:
                    resposta = faq.resposta
                    salvar_historico(sessao, user_message, resposta)
                    return jsonify({
                        "response": resposta,
                        "faq_id": faq.id,
                        "confirmed": True,
                        "contexto_resposta": "confirm"
                    })

        if user_message_norm.lower() in {"nao", "não", "não.", "nao.", "não!", "nao!", "incorreto", "errado"}:
            last_faq_id = session.get('last_suggested_faq_id')
            if last_faq_id:
                
                session.pop('last_suggested_faq_id', None)
                session.modified = True
                
                resposta_negativa = (
                    "Entendi! Deixe-me ajudá-lo de outra forma.\n\n"
                    "Você pode:\n"
                    "• Reformular sua pergunta\n"
                    "• Usar uma das opções abaixo\n"
                    "• Descrever melhor o que precisa\n\n"
                    "Como posso ajudá-lo?"
                )
                salvar_historico(sessao, user_message, resposta_negativa)
                return jsonify({
                    "response": resposta_negativa,
                    "needs_reformulation": True,
                    "contexto_resposta": "reformulate"
                })

        cached_response = get_cached_response(user_message_norm)
        if cached_response:
            salvar_historico(sessao, user_message, cached_response)
            tempo_total = time.time() - inicio_request
            return jsonify({
                "response": cached_response,
                "cached": True,
                "tempo_resposta": tempo_total
            })

        
        SAUDACOES = {"ola", "olá", "oi", "boas", "bom dia", "boa tarde", "boa noite", "hello", "hi"}
        if any(s in user_message_norm for s in SAUDACOES) and len(user_message_norm.split()) <= 3:
            saudacao_resp = (
                "Olá! 👋 Sou o assistente virtual da UCM.\n\n"
                "Posso ajudar com informações sobre:\n"
                "• Cursos e faculdades\n• Matrícula e inscrições\n"
                "• Biblioteca e contactos\n\nO que deseja saber?"
            )
            salvar_historico(sessao, user_message, saudacao_resp)
            return jsonify({"response": saudacao_resp, "tempo_resposta": time.time() - inicio_request})

        
        # Verificar se é uma solicitação de serviço externo
        external_keywords = [
            'calendário', 'calendario', 'eventos', 'datas', 'próximos',
            'clima', 'tempo', 'temperatura', 'chuva',
            'notícias', 'noticias', 'novidades', 'últimas',
            'facebook', 'instagram', 'twitter', 'linkedin', 'youtube', 'redes sociais',
            'email', 'enviar', 'resumo', 'conversa'
        ]
        
        if any(keyword in user_message_norm for keyword in external_keywords):
            logger.info("🌐 Detectada solicitação de serviço externo")
            try:
                external_response = external_services.process_external_request(user_message)
                if external_response and not external_response.startswith("Posso ajudar"):
                    salvar_historico(sessao, user_message, external_response)
                    return jsonify({
                        "response": external_response,
                        "external_service": True,
                        "tempo_resposta": time.time() - inicio_request
                    })
            except Exception as e:
                logger.error(f"Erro ao processar serviço externo: {str(e)}")
        
        logger.info("Buscando em FAQs...")
        faqs = FAQ.query.all()
        if not faqs:
            logger.error("NENHUMA FAQ NA BASE DE DADOS!")
            return jsonify({
                "response": "O sistema está temporariamente indisponível. Contacte: info@ucm.ac.mz ou (+258) 23 324 809",
                "error": "no_faqs"
            }), 503

        logger.info("🔍 Buscando FAQs para contexto...")
        scored = []
        for f in faqs:
            score = calcular_score_faq(user_message_norm, f)
            if score > 50:  # Buscar FAQs com score razoável para contexto
                scored.append({"score": score, "faq": f})

        scored.sort(key=lambda x: x["score"], reverse=True)
        best_faq, best_score = (scored[0]["faq"], scored[0]["score"]) if scored else (None, 0)

        if best_faq:
            logger.info(f"📚 FAQ encontrada para contexto: FAQ {best_faq.id} - Score: {best_score:.1f}")
            logger.info(f"Pergunta FAQ: {best_faq.pergunta}")

        # PRIORIZAR GEMINI - Usar sempre o Gemini com contexto das FAQs
        # Apenas usar resposta direta para matches quase exatos (99%+)
        LIMIAR_RESPOSTA_DIRETA = 99.5  # Apenas matches quase perfeitos (99.5%+)

        if best_faq and best_score >= LIMIAR_RESPOSTA_DIRETA:
            # Apenas para matches extremamente precisos, usar resposta direta
            resposta = best_faq.resposta
            from utils import limpar_formatacao_markdown
            resposta = limpar_formatacao_markdown(resposta)
            salvar_historico(sessao, user_message, resposta)
            set_cached_response(user_message_norm, resposta, best_score)

            db.session.add(DecisionLog(
                sessao_id=sessao.id,
                faq_id=best_faq.id,
                match_score=best_score,
                decision="direct",
                query=user_message
            ))
            db.session.commit()

            tempo_total = time.time() - inicio_request
            logger.info(f"✅ RESPOSTA DIRETA (match perfeito) em {tempo_total:.2f}s")

            return jsonify({
                "response": resposta,
                "match_score": best_score,
                "faq_id": best_faq.id,
                "show_feedback": True,
                "contexto_resposta": "direct",
                "tempo_resposta": tempo_total
            })

        # Para todos os outros casos, usar Gemini com contexto das FAQs
        logger.info(f"🤖 Usando Gemini com contexto das FAQs (score: {best_score:.1f})...")
        
        # Buscar múltiplas FAQs relacionadas para contexto mais rico
        faqs_contexto = ""
        if scored:
            top_faqs = scored[:3]  # Top 3 FAQs para contexto
            faqs_contexto_list = []
            for item in top_faqs:
                faq = item["faq"]
                faqs_contexto_list.append(f"Pergunta: {faq.pergunta}\nResposta: {faq.resposta}")
            if faqs_contexto_list:
                faqs_contexto = "\n\n---\n\n".join(faqs_contexto_list)

        bot_response = resposta_fallback_gemini(sessao, user_message, best_faq, best_score, faqs_contexto)
        salvar_historico(sessao, user_message, bot_response)

        db.session.add(DecisionLog(
            sessao_id=sessao.id,
            match_score=best_score if best_score > 0 else None,
            decision="llm",
            query=user_message
        ))
        db.session.commit()

        tempo_total = time.time() - inicio_request
        logger.info(f"✅ Gemini finalizado em {tempo_total:.2f}s")

        return jsonify({
            "response": bot_response,
            "gemini_used": True,
            "best_score": best_score,
            "faq_id": best_faq.id if best_faq else None,
            "show_feedback": True,
            "contexto_resposta": "llm",
            "tempo_resposta": tempo_total
        })

    except Exception as e:
        logger.error(f"ERRO: {str(e)}", exc_info=True)
        db.session.rollback()
        return jsonify({
            "error": "Erro interno. Tente novamente ou contacte: (+258) 23 324 809"
        }), 500



# ================== ROTAS ADMIN E UTILITÁRIAS ==================
@app.route("/")
def home():
    return render_template("index.html")

@app.route("/help")
def help():
    return render_template("help.html")

@app.route("/admin/login", methods=["GET", "POST"])
def admin_login():
    form = LoginForm()
    if form.validate_on_submit():
        email = form.email.data
        senha = form.senha.data
        admin = Admin.query.filter_by(email=email).first()
        if admin and check_password_hash(admin.senha_hash, senha):
            session["admin_logged"] = True
            session["admin_id"] = admin.id
            session["last_login"] = datetime.utcnow().isoformat()
            logger.info(f"Admin {email} logged in")
            return redirect(url_for("admin"))
        flash("Email ou senha inválidos", "danger")
    return render_template("admin_login.html", form=form)

@app.route("/admin/logout")
def admin_logout():
    session.clear()
    flash("Sessão encerrada", "success")
    return redirect(url_for("admin_login"))

@app.route("/admin", methods=["GET", "POST"])
def admin():
    if not session.get("admin_logged"):
        flash("Faça login para acessar o painel", "danger")
        return redirect(url_for("admin_login"))
    
    form = FAQForm()
    if form.validate_on_submit():
        try:
            nova_faq = FAQ(
                pergunta=form.pergunta.data,
                resposta=form.resposta.data,
                tags=form.tags.data
            )
            db.session.add(nova_faq)
            db.session.commit()
            flash("FAQ adicionada com sucesso!", "success")
            return redirect(url_for("admin"))
        except Exception as e:
            db.session.rollback()
            logger.error(f"Erro ao adicionar FAQ: {str(e)}")
            flash("Erro ao adicionar FAQ", "danger")
    
    faqs = FAQ.query.order_by(FAQ.id).all()
    perguntas_pendentes = PerguntaNaoRespondida.query.filter_by(status="pendente").count()
    
    return render_template("admin.html", faqs=faqs, form=form, perguntas_pendentes=perguntas_pendentes)

@app.route("/admin/add", methods=["GET", "POST"])
def add_faq():
    if not session.get("admin_logged"):
        flash("Faça login", "danger")
        return redirect(url_for("admin_login"))
    form = FAQForm()
    if form.validate_on_submit():
        try:
            nova_faq = FAQ(
                pergunta=form.pergunta.data,
                resposta=form.resposta.data,
                tags=form.tags.data
            )
            db.session.add(nova_faq)
            db.session.commit()
            flash("FAQ adicionada!", "success")
            return redirect(url_for("admin"))
        except Exception as e:
            db.session.rollback()
            logger.error(f"Erro: {str(e)}")
            flash("Erro ao adicionar FAQ", "danger")
    return render_template("admin_add_faq.html", form=form)

@app.route("/admin/edit/<int:faq_id>", methods=["GET", "POST"])
def edit_faq(faq_id):
    if not session.get("admin_logged"):
        flash("Faça login", "danger")
        return redirect(url_for("admin_login"))
    faq = FAQ.query.get_or_404(faq_id)
    form = FAQForm(obj=faq)
    if form.validate_on_submit():
        try:
            faq.pergunta = form.pergunta.data
            faq.resposta = form.resposta.data
            faq.tags = form.tags.data
            db.session.commit()
            flash("FAQ atualizada!", "success")
            return redirect(url_for("admin"))
        except Exception as e:
            db.session.rollback()
            logger.error(f"Erro: {str(e)}")
            flash("Erro ao atualizar FAQ", "danger")
    return render_template("admin_edit_faq.html", form=form, faq=faq)

@app.route("/admin/delete/<int:faq_id>", methods=["POST"])
def delete_faq(faq_id):
    if not session.get("admin_logged"):
        flash("Faça login", "danger")
        return redirect(url_for("admin_login"))
    faq = FAQ.query.get_or_404(faq_id)
    try:
        db.session.delete(faq)
        db.session.commit()
        flash("FAQ removida!", "success")
    except Exception as e:
        db.session.rollback()
        logger.error(f"Erro: {str(e)}")
        flash("Erro ao excluir FAQ", "danger")
    return redirect(url_for("admin"))

# ================== ROTAS PARA PERGUNTAS NÃO RESPONDIDAS ==================

@app.route("/admin/perguntas-nao-respondidas")
def admin_perguntas_nao_respondidas():
    if not session.get("admin_logged"):
        flash("Faça login para acessar o painel", "danger")
        return redirect(url_for("admin_login"))
    
    perguntas = PerguntaNaoRespondida.query.filter_by(
        status="pendente"
    ).order_by(PerguntaNaoRespondida.criado_em.desc()).all()
    
    total_pendentes = len(perguntas)
    total_respondidas = PerguntaNaoRespondida.query.filter_by(status="respondida").count()
    total_arquivadas = PerguntaNaoRespondida.query.filter_by(status="arquivada").count()
    
    return render_template("admin_perguntas_nao_respondidas.html",
                         perguntas=perguntas,
                         total_pendentes=total_pendentes,
                         total_respondidas=total_respondidas,
                         total_arquivadas=total_arquivadas)

@app.route("/admin/perguntas-nao-respondidas/<int:pergunta_id>", methods=["GET", "POST"])
def admin_responder_pergunta(pergunta_id):
    if not session.get("admin_logged"):
        flash("Faça login para acessar o painel", "danger")
        return redirect(url_for("admin_login"))
    
    pergunta = PerguntaNaoRespondida.query.get_or_404(pergunta_id)
    
    if request.method == "POST":
        resposta_admin = request.form.get("resposta_admin", "").strip()
        acao = request.form.get("acao", "responder")
        
        if acao == "responder" and resposta_admin:
            try:
                pergunta.status = "respondida"
                pergunta.resposta_admin = resposta_admin
                pergunta.respondida_em = datetime.utcnow()
                db.session.commit()
                flash("Pergunta respondida com sucesso!", "success")
                return redirect(url_for("admin_perguntas_nao_respondidas"))
            except Exception as e:
                db.session.rollback()
                logger.error(f"Erro ao responder pergunta: {str(e)}")
                flash("Erro ao responder pergunta", "danger")
        
        elif acao == "arquivar":
            try:
                pergunta.status = "arquivada"
                db.session.commit()
                flash("Pergunta arquivada com sucesso!", "success")
                return redirect(url_for("admin_perguntas_nao_respondidas"))
            except Exception as e:
                db.session.rollback()
                logger.error(f"Erro ao arquivar pergunta: {str(e)}")
                flash("Erro ao arquivar pergunta", "danger")
    
    return render_template("admin_responder_pergunta.html", pergunta=pergunta)

# ================== ROTAS ADICIONAIS DO ADMIN ==================

@app.route("/admin/faqs/import", methods=["POST"])
def import_faqs():
    if not session.get("admin_logged"):
        return redirect(url_for("admin_login"))
    
    file = request.files.get('file')
    if not file or file.filename == '':
        flash('Selecione um arquivo CSV', 'danger')
        return redirect(url_for('admin'))
    
    imported = 0
    try:
        content = file.stream.read().decode('utf-8', errors='ignore')
        lines = [l for l in content.splitlines() if l.strip()]
        
        start_idx = 1 if lines and 'pergunta' in lines[0].lower() else 0
        
        for line in lines[start_idx:]:
            parts = line.split(',')
            if len(parts) >= 3:
                _, pergunta, resposta = parts[:3]
                tags = parts[3] if len(parts) > 3 else ""
                
                if pergunta.strip() and resposta.strip():
                    db.session.add(FAQ(
                        pergunta=pergunta.strip(),
                        resposta=resposta.strip(),
                        tags=tags.strip()
                    ))
                    imported += 1
        
        db.session.commit()
        flash(f'Importadas {imported} FAQs com sucesso!', 'success')
        
    except Exception as e:
        db.session.rollback()
        logger.error(f"Erro ao importar FAQs: {str(e)}")
        flash('Falha ao importar arquivo CSV', 'danger')
    
    return redirect(url_for('admin'))

@app.route("/admin/faqs/export.csv")
def export_faqs_csv():
    if not session.get("admin_logged"):
        return redirect(url_for("admin_login"))
    
    rows = FAQ.query.order_by(FAQ.id).all()
    
    def generate():
        yield "id,pergunta,resposta,tags\n"
        for r in rows:
            p = (r.pergunta or "").replace("\n", " ").replace(",", ";")
            a = (r.resposta or "").replace("\n", " ").replace(",", ";")
            t = (r.tags or "").replace(",", ";")
            yield f"{r.id},{p},{a},{t}\n"
    
    return Response(generate(), mimetype="text/csv", 
                   headers={"Content-Disposition": "attachment; filename=faqs.csv"})

@app.route('/admin/faqs/check-duplicates', methods=['POST'])
def check_duplicates():
    if not session.get('admin_logged'):
        return jsonify({'error': 'unauthorized'}), 401
    
    payload = request.json or {}
    pergunta = (payload.get('pergunta') or '').strip()
    
    if not pergunta:
        return jsonify({'duplicates': []})
    
    candidates = FAQ.query.all()
    results = []
    pergunta_norm = normalizar(pergunta)
    
    for f in candidates:
        s = fuzz.token_set_ratio(pergunta_norm, normalizar(f.pergunta or ''))
        if s >= 75:
            results.append({'id': f.id, 'pergunta': f.pergunta, 'score': s})
    
    results.sort(key=lambda x: x['score'], reverse=True)
    return jsonify({'duplicates': results[:5]})

@app.route('/admin/faqs/suggest-tags', methods=['POST'])
def suggest_tags():
    if not session.get('admin_logged'):
        return jsonify({'error': 'unauthorized'}), 401
    
    payload = request.json or {}
    texto = f"{payload.get('pergunta') or ''} {payload.get('resposta') or ''}"
    keywords = list(sorted(extrair_palavras_chave(texto)))
    sugestao = ', '.join(keywords[:8])
    
    return jsonify({'suggested': sugestao})

    

@app.route("/admin/stats")
def admin_stats():
    if not session.get("admin_logged"):
        return jsonify({"error": "unauthorized"}), 401
    
    try:
        total_direct = db.session.query(DecisionLog).filter(DecisionLog.decision == "direct").count()
        total_suggest = db.session.query(DecisionLog).filter(DecisionLog.decision == "suggest").count()
        total_llm = db.session.query(DecisionLog).filter(DecisionLog.decision == "llm").count()

        logger.info(f"Contagens - Direct: {total_direct}, Suggest: {total_suggest}, LLM: {total_llm}")
        
        avg_result = db.session.query(db.func.avg(DecisionLog.match_score)).filter(
            DecisionLog.match_score.isnot(None)
        ).scalar()
        avg_score = float(avg_result) if avg_result else 0
        
        recent = db.session.query(DecisionLog).order_by(DecisionLog.id.desc()).limit(20).all()
        
        recent_json = [
            {
                "id": r.id,
                "sessao_id": r.sessao_id,
                "faq_id": r.faq_id,
                "decision": r.decision,  
                "match_score": r.match_score,
                "query": r.query,
                "criado_em": r.criado_em.isoformat() if r.criado_em else None
            }
            for r in recent
        ]
        
        return jsonify({
            "totals": {
                "direct": total_direct, 
                "suggest": total_suggest, 
                "llm": total_llm
            },
            "avg_match_score": round(avg_score, 2),
            "recent": recent_json
        })
        
    except Exception as e:
        logger.error(f"Erro em stats: {str(e)}", exc_info=True)
        return jsonify({"error": f"Falha ao coletar métricas: {str(e)}"}), 500

@app.route('/admin/pergunta/<int:pergunta_id>')
def admin_pergunta(pergunta_id):
    pergunta = PerguntaNaoRespondida.query.get(pergunta_id)
    if not pergunta:
        return "Pergunta não encontrada", 404
    
    return render_template('Pergunta.html', pergunta=pergunta)



@app.route("/admin/stats/view")
def admin_stats_view():
    if not session.get("admin_logged"):
        flash("Faça login para acessar o painel", "danger")
        return redirect(url_for("admin_login"))
    
    return render_template("admin_stats.html")


@app.route("/admin/feedback")
def admin_feedback():
    if not session.get("admin_logged"):
        flash("Faça login para acessar o painel", "danger")
        return redirect(url_for("admin_login"))
    
    return render_template("admin_feedback.html")





@app.route("/admin/detection")
def admin_detection():
    """Página de detecção de FAQs/tags repetidas"""
    if not session.get("admin_logged"):
        flash("Faça login para acessar o painel", "danger")
        return redirect(url_for("admin_login"))
    
    return render_template("admin_detection.html")

@app.route("/api/admin/detection")
def api_detection():
    """API para detectar FAQs e tags repetidas"""
    if not session.get("admin_logged"):
        return jsonify({"error": "Não autorizado"}), 401
    
    try:
        from utils import normalizar, calcular_score_faq
        
        faqs = FAQ.query.all()
        
        similar_faqs = []
        processed = set()
        
        for i, faq1 in enumerate(faqs):
            if faq1.id in processed:
                continue
                
            similar_group = []
            
            for j, faq2 in enumerate(faqs[i+1:], i+1):
                if faq2.id in processed:
                    continue
                
                score = calcular_score_faq(normalizar(faq1.pergunta), faq2)
                
                if score > 75:
                    similar_group.append({
                        "id": faq2.id,
                        "pergunta": faq2.pergunta,
                        "resposta": faq2.resposta[:150] + "..." if len(faq2.resposta) > 150 else faq2.resposta,
                        "tags": faq2.tags,
                        "score": score,
                        "criado_em": faq2.criado_em.isoformat() if faq2.criado_em else None
                    })
                    processed.add(faq2.id)
            
            if similar_group:
                similar_group.insert(0, {
                    "id": faq1.id,
                    "pergunta": faq1.pergunta,
                    "resposta": faq1.resposta[:150] + "..." if len(faq1.resposta) > 150 else faq1.resposta,
                    "tags": faq1.tags,
                    "score": 100.0,
                    "criado_em": faq1.criado_em.isoformat() if faq1.criado_em else None
                })
                
                similar_faqs.append({
                    "group_id": faq1.id,
                    "count": len(similar_group),
                    "faqs": similar_group
                })
                
                processed.add(faq1.id)
        
        tag_counts = {}
        tag_faqs = {}
        
        for faq in faqs:
            if faq.tags:
                tags = [tag.strip().lower() for tag in faq.tags.split(",") if tag.strip()]
                
                for tag in tags:
                    if tag in tag_counts:
                        tag_counts[tag] += 1
                        tag_faqs[tag].append({
                            "id": faq.id,
                            "pergunta": faq.pergunta,
                            "tags": faq.tags
                        })
                    else:
                        tag_counts[tag] = 1
                        tag_faqs[tag] = [{
                            "id": faq.id,
                            "pergunta": faq.pergunta,
                            "tags": faq.tags
                        }]
        
        duplicate_tags = []
        for tag, count in tag_counts.items():
            if count > 1:
                duplicate_tags.append({
                    "tag": tag,
                    "count": count,
                    "faqs": tag_faqs[tag]
                })
        
        duplicate_tags.sort(key=lambda x: x["count"], reverse=True)
        similar_faqs.sort(key=lambda x: x["count"], reverse=True)
        
        return jsonify({
            "similar_faqs": similar_faqs,
            "duplicate_tags": duplicate_tags,
            "total_similar_groups": len(similar_faqs),
            "total_duplicate_tags": len(duplicate_tags),
            "total_faqs": len(faqs)
        })
        
    except Exception as e:
        logger.error(f"Erro na detecção: {str(e)}")
        return jsonify({"error": "Erro interno do servidor"}), 500

@app.route("/admin/feedback/stats")
def admin_feedback_stats():
    if not session.get("admin_logged"):
        return jsonify({"error": "unauthorized"}), 401
    
    try:
        from datetime import timedelta
        
        total_feedback = Feedback.query.count()
        feedback_positivo = Feedback.query.filter_by(avaliacao="positiva").count()
        feedback_negativo = Feedback.query.filter_by(avaliacao="negativa").count()
        
        taxa_satisfacao = (feedback_positivo / total_feedback * 100) if total_feedback > 0 else 0
        
        feedback_por_tipo = db.session.query(
            Feedback.contexto_resposta,
            db.func.count(Feedback.id).label('total'),
            db.func.sum(db.case([(Feedback.avaliacao == "positiva", 1)], else_=0)).label('positivos')
        ).group_by(Feedback.contexto_resposta).all()
        
        data_limite = datetime.utcnow() - timedelta(days=7)
        feedback_recente = Feedback.query.filter(Feedback.criado_em >= data_limite).count()
        
        faqs_negativas = db.session.query(
            FAQ.pergunta,
            db.func.count(Feedback.id).label('feedback_negativo')
        ).join(Feedback, FAQ.id == Feedback.faq_id).filter(
            Feedback.avaliacao == "negativa"
        ).group_by(FAQ.id, FAQ.pergunta).order_by(
            db.func.count(Feedback.id).desc()
        ).limit(5).all()
        
        return jsonify({
            "totais": {
                "total": total_feedback,
                "positivos": feedback_positivo,
                "negativos": feedback_negativo
            },
            "taxa_satisfacao": round(taxa_satisfacao, 1),
            "feedback_por_tipo": [
                {
                    "tipo": item.contexto_resposta,
                    "total": item.total,
                    "positivos": item.positivos,
                    "taxa": round((item.positivos / item.total * 100), 1) if item.total > 0 else 0
                }
                for item in feedback_por_tipo
            ],
            "feedback_recente_7dias": feedback_recente,
            "faqs_negativas": [
                {"pergunta": item.pergunta, "feedback_negativo": item.feedback_negativo}
                for item in faqs_negativas
            ]
        })
        
    except Exception as e:
        logger.error(f"Erro em feedback stats: {str(e)}")
        return jsonify({"error": "Falha ao coletar estatísticas"}), 500

# Rota duplicada removida - usando apenas a primeira rota de feedback

# ================== ROTAS PARA SISTEMA DE TREINAMENTO E ANALYTICS ==================

@app.route("/admin/training")
def admin_training():
    """Página de treinamento e otimização"""
    if not session.get("admin_logged"):
        flash("Faça login para acessar o painel", "danger")
        return redirect(url_for("admin_login"))
    
    return render_template("admin_training.html")

@app.route("/api/admin/training/status")
def api_training_status():
    """API para obter status do sistema de treinamento"""
    if not session.get("admin_logged"):
        return jsonify({"error": "Não autorizado"}), 401
    
    try:
        status = training_system.get_training_status()
        return jsonify(status)
    except Exception as e:
        logger.error(f"Erro ao obter status de treinamento: {str(e)}")
        return jsonify({"error": "Erro interno"}), 500

@app.route("/api/admin/training/run", methods=["POST"])
def api_run_training():
    """API para executar treinamento"""
    if not session.get("admin_logged"):
        return jsonify({"error": "Não autorizado"}), 401
    
    try:
        result = training_system.run_full_training_cycle()
        return jsonify(result)
    except Exception as e:
        logger.error(f"Erro ao executar treinamento: {str(e)}")
        return jsonify({"error": "Erro interno"}), 500

@app.route("/api/admin/analytics/performance")
def api_analytics_performance():
    """API para obter métricas de performance"""
    if not session.get("admin_logged"):
        return jsonify({"error": "Não autorizado"}), 401
    
    try:
        metrics = analytics.get_performance_metrics()
        return jsonify(metrics.__dict__)
    except Exception as e:
        logger.error(f"Erro ao obter métricas: {str(e)}")
        return jsonify({"error": "Erro interno"}), 500

@app.route("/api/admin/analytics/insights")
def api_analytics_insights():
    """API para obter insights do sistema"""
    if not session.get("admin_logged"):
        return jsonify({"error": "Não autorizado"}), 401
    
    try:
        insights = analytics.generate_insights()
        return jsonify({"insights": insights})
    except Exception as e:
        logger.error(f"Erro ao gerar insights: {str(e)}")
        return jsonify({"error": "Erro interno"}), 500

@app.route("/api/admin/analytics/cache")
def api_analytics_cache():
    """API para obter analytics do cache"""
    if not session.get("admin_logged"):
        return jsonify({"error": "Não autorizado"}), 401
    
    try:
        cache_analytics = analytics.get_cache_analytics()
        return jsonify(cache_analytics)
    except Exception as e:
        logger.error(f"Erro ao obter analytics do cache: {str(e)}")
        return jsonify({"error": "Erro interno"}), 500

@app.route("/api/admin/ml/semantic-suggestions", methods=["POST"])
def api_ml_semantic_suggestions():
    """API para obter sugestões semânticas"""
    if not session.get("admin_logged"):
        return jsonify({"error": "Não autorizado"}), 401
    
    try:
        data = request.json
        query = data.get("query", "").strip()
        
        if not query:
            return jsonify({"error": "Query é obrigatória"}), 400
        
        suggestions = ml_manager.get_semantic_suggestions(query)
        return jsonify({"suggestions": suggestions})
    except Exception as e:
        logger.error(f"Erro ao obter sugestões semânticas: {str(e)}")
        return jsonify({"error": "Erro interno"}), 500

@app.route("/api/admin/ml/sentiment-analysis", methods=["POST"])
def api_ml_sentiment_analysis():
    """API para análise de sentimento"""
    if not session.get("admin_logged"):
        return jsonify({"error": "Não autorizado"}), 401
    
    try:
        data = request.json
        text = data.get("text", "").strip()
        
        if not text:
            return jsonify({"error": "Texto é obrigatório"}), 400
        
        sentiment = ml_manager.analyze_user_sentiment(text)
        return jsonify(sentiment)
    except Exception as e:
        logger.error(f"Erro na análise de sentimento: {str(e)}")
        return jsonify({"error": "Erro interno"}), 500

@app.route("/api/admin/data/validate-faq", methods=["POST"])
def api_validate_faq():
    """API para validar dados de FAQ"""
    if not session.get("admin_logged"):
        return jsonify({"error": "Não autorizado"}), 401
    
    try:
        data = request.json
        validation_result = data_validator.validate_faq_data(data)
        return jsonify(validation_result)
    except Exception as e:
        logger.error(f"Erro na validação de FAQ: {str(e)}")
        return jsonify({"error": "Erro interno"}), 500

@app.route("/api/admin/data/validate-feedback", methods=["POST"])
def api_validate_feedback():
    """API para validar dados de feedback"""
    if not session.get("admin_logged"):
        return jsonify({"error": "Não autorizado"}), 401
    
    try:
        data = request.json
        validation_result = data_validator.validate_feedback_data(data)
        return jsonify(validation_result)
    except Exception as e:
        logger.error(f"Erro na validação de feedback: {str(e)}")
        return jsonify({"error": "Erro interno"}), 500

# ================== ROTAS PARA SERVIÇOS EXTERNOS ==================

@app.route("/api/external/calendar")
def api_external_calendar():
    """API para obter calendário acadêmico"""
    try:
        query = request.args.get('query', '')
        response = external_services.handle_calendar_request(query)
        return jsonify({"response": response})
    except Exception as e:
        logger.error(f"Erro ao obter calendário: {str(e)}")
        return jsonify({"error": "Erro interno"}), 500

@app.route("/api/external/weather")
def api_external_weather():
    """API para obter informações do clima"""
    try:
        query = request.args.get('query', '')
        response = external_services.handle_weather_request(query)
        return jsonify({"response": response})
    except Exception as e:
        logger.error(f"Erro ao obter clima: {str(e)}")
        return jsonify({"error": "Erro interno"}), 500

@app.route("/api/external/news")
def api_external_news():
    """API para obter notícias da UCM"""
    try:
        query = request.args.get('query', '')
        response = external_services.handle_news_request(query)
        return jsonify({"response": response})
    except Exception as e:
        logger.error(f"Erro ao obter notícias: {str(e)}")
        return jsonify({"error": "Erro interno"}), 500

@app.route("/api/external/social")
def api_external_social():
    """API para obter links das redes sociais"""
    try:
        query = request.args.get('query', '')
        response = external_services.handle_social_request(query)
        return jsonify({"response": response})
    except Exception as e:
        logger.error(f"Erro ao obter redes sociais: {str(e)}")
        return jsonify({"error": "Erro interno"}), 500

@app.route("/api/external/email", methods=["POST"])
def api_external_email():
    """API para enviar email com resumo da conversa"""
    try:
        data = request.json
        user_email = data.get('email', '').strip()
        chat_summary = data.get('summary', '').strip()
        
        if not user_email or not chat_summary:
            return jsonify({"error": "Email e resumo são obrigatórios"}), 400
        
        success = external_services.send_email_summary(user_email, chat_summary)
        
        if success:
            return jsonify({"success": True, "message": "Email enviado com sucesso"})
        else:
            return jsonify({"success": False, "message": "Erro ao enviar email"}), 500
            
    except Exception as e:
        logger.error(f"Erro ao enviar email: {str(e)}")
        return jsonify({"error": "Erro interno"}), 500

@app.route("/api/external/process", methods=["POST"])
def api_external_process():
    """API para processar solicitações de serviços externos"""
    try:
        data = request.json
        query = data.get('query', '').strip()
        
        if not query:
            return jsonify({"error": "Query é obrigatória"}), 400
        
        response = external_services.process_external_request(query)
        return jsonify({"response": response})
        
    except Exception as e:
        logger.error(f"Erro ao processar solicitação externa: {str(e)}")
        return jsonify({"error": "Erro interno"}), 500

# ================== ROTAS PARA SISTEMA DE APRENDIZADO ==================

@app.route("/api/feedback/collect", methods=["POST"])
def api_collect_feedback():
    """API para coletar feedback do usuário"""
    return collect_user_feedback()

@app.route("/api/feedback/categories")
def api_feedback_categories():
    """API para obter categorias de feedback"""
    return get_feedback_categories()

@app.route("/api/feedback/reasons/<feedback_type>")
def api_feedback_reasons(feedback_type):
    """API para obter razões de feedback"""
    return get_feedback_reasons(feedback_type)

@app.route("/api/feedback/stats")
def api_feedback_stats():
    """API para obter estatísticas de feedback"""
    return get_feedback_stats()

@app.route("/api/feedback/improvements")
def api_improvement_suggestions():
    """API para obter sugestões de melhoria"""
    return get_improvement_suggestions()

@app.route("/api/feedback/error-patterns")
def api_error_patterns():
    """API para obter padrões de erro"""
    return get_error_patterns()

@app.route("/api/feedback/auto-improve", methods=["POST"])
def api_auto_improve():
    """API para executar melhorias automáticas"""
    return auto_improve_system()

@app.route("/admin/learning")
def admin_learning():
    """Página de administração do sistema de aprendizado"""
    if not session.get("admin_logged"):
        return redirect(url_for("admin_login"))
    
    return render_template("admin_learning.html")

# ================== ROTAS PARA ANÁLISE DA BASE DE DADOS ==================

@app.route("/admin/analysis")
def admin_analysis():
    """Página de análise da base de dados"""
    if not session.get("admin_logged"):
        return redirect(url_for("admin_login"))
    
    return render_template("admin_analysis.html")

@app.route("/api/admin/analyze-database", methods=["POST"])
def api_analyze_database():
    """API para analisar a base de dados"""
    if not session.get("admin_logged"):
        return jsonify({"error": "Não autorizado"}), 401
    
    try:
        # Obter todas as FAQs
        faqs = FAQ.query.all()
        
        # Converter para formato de dicionário
        faqs_data = []
        for faq in faqs:
            faqs_data.append({
                'id': faq.id,
                'pergunta': faq.pergunta,
                'resposta': faq.resposta,
                'tags': faq.tags,
                'atualizado_em': faq.atualizado_em.isoformat() if faq.atualizado_em else None
            })
        
        # Executar análise
        analysis = faq_analyzer.analyze_database(faqs_data)
        
        return jsonify({
            "success": True,
            "analysis": analysis,
            "message": "Análise concluída com sucesso"
        })
        
    except Exception as e:
        logger.error(f"Erro ao analisar base de dados: {str(e)}")
        return jsonify({"error": "Erro interno do servidor"}), 500

@app.route("/api/admin/analysis-report")
def api_analysis_report():
    """API para obter relatório de análise"""
    if not session.get("admin_logged"):
        return jsonify({"error": "Não autorizado"}), 401
    
    try:
        if not faq_analyzer.analysis_report:
            return jsonify({"error": "Nenhuma análise disponível"}), 404
        
        return jsonify({
            "success": True,
            "report": faq_analyzer.analysis_report
        })
        
    except Exception as e:
        logger.error(f"Erro ao obter relatório: {str(e)}")
        return jsonify({"error": "Erro interno do servidor"}), 500

@app.route("/api/admin/export-analysis", methods=["POST"])
def api_export_analysis():
    """API para exportar relatório de análise"""
    if not session.get("admin_logged"):
        return jsonify({"error": "Não autorizado"}), 401
    
    try:
        if not faq_analyzer.analysis_report:
            return jsonify({"error": "Nenhuma análise disponível para exportar"}), 404
        
        # Exportar relatório
        filename = faq_analyzer.export_analysis_report()
        
        return jsonify({
            "success": True,
            "filename": filename,
            "message": "Relatório exportado com sucesso"
        })
        
    except Exception as e:
        logger.error(f"Erro ao exportar relatório: {str(e)}")
        return jsonify({"error": "Erro interno do servidor"}), 500