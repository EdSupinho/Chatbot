import time
import re
import unidecode
import logging
from collections import defaultdict
from google.generativeai import GenerativeModel, configure
from rapidfuzz import fuzz, process
from datetime import datetime
from App import db
from models import FAQ, Historico, PerguntaNaoRespondida, DecisionLog, Feedback, Sessao

logger = logging.getLogger(__name__)

RESPONSE_CACHE = {}
CACHE_SIZE_LIMIT = 100
CACHE_TTL = 300

FALLBACK_RESPONSE_CACHE = {}
FALLBACK_CACHE_TTL = 3600  # 1 hora

INFORMACOES_UCM_BASICAS = """
UNIVERSIDADE CATÓLICA DE MOÇAMBIQUE (UCM):

LOCALIZAÇÃO:
- Campus Principal: Beira (Rua Correia de Brito, 613 - Bairro da Ponta)
- Pólo de Maputo, Tete, Nampula, Pemba
- Tel: (+258) 23 324 809 | Email: info@ucm.ac.mz | Web: www.ucm.ac.mz

FACULDADES:
- Ciências da Saúde
- Gestão e Economia
- Arquitetura e Urbanismo
- Direito
- Educação e Comunicação
- Ciências Agrárias
"""

STOPWORDS_PT = {
    "a","o","os","as","de","da","do","das","dos","e","em","no","na","nas","nos",
    "um","uma","uns","umas","para","por","sobre","com","sem","ao","aos","à","às",
    "que","qual","quais","como","onde","quando","porque","por que","quanto","quanta",
    "minhas","meus","seu","sua","suas","seus","minha","meu","eu","você","voce","ele","ela",
    "quer","quero","gostaria","pode","poderia","favor","obrigado","obrigada","por favor"
}

def validar_input_usuario(mensagem):
    """
    Valida e sanitiza input do usuário
    Retorna: (valido, mensagem_processada, erro)
    """
    if not mensagem or not isinstance(mensagem, str):
        return False, "", "Mensagem inválida"
    
    # Limitar tamanho
    MAX_LENGTH = 1000
    if len(mensagem) > MAX_LENGTH:
        return False, mensagem[:MAX_LENGTH], f"Mensagem muito longa (máximo {MAX_LENGTH} caracteres)"
    
    # Remover caracteres de controle perigosos
    import re
    mensagem_limpa = re.sub(r'[\x00-\x1f\x7f-\x9f]', '', mensagem)
    
    # Verificar se não está vazia após limpeza
    if not mensagem_limpa.strip():
        return False, "", "Mensagem vazia após processamento"
    
    return True, mensagem_limpa.strip(), None

def limpar_cache_expirado():
    """Remove entradas de cache expiradas - melhoria de performance"""
    current_time = time.time()
    expired_keys = [
        key for key, entry in RESPONSE_CACHE.items()
        if current_time - entry['timestamp'] > CACHE_TTL
    ]
    for key in expired_keys:
        del RESPONSE_CACHE[key]
    if expired_keys:
        logger.debug(f"🧹 Limpeza de cache: {len(expired_keys)} entradas removidas")
    return len(expired_keys)

def get_cached_response(user_message_norm):
    # Limpar cache expirado periodicamente (a cada 10% do tamanho do cache)
    if len(RESPONSE_CACHE) > 0 and len(RESPONSE_CACHE) % 10 == 0:
        limpar_cache_expirado()
    
    if user_message_norm in RESPONSE_CACHE:
        cache_entry = RESPONSE_CACHE[user_message_norm]
        if time.time() - cache_entry['timestamp'] < CACHE_TTL:
            logger.debug(f"Cache HIT para: {user_message_norm[:50]}")
            return cache_entry['response']
        else:
            del RESPONSE_CACHE[user_message_norm]
    return None

def set_cached_response(user_message_norm, response, quality_score=0):
    """Só cacheia respostas com qualidade mínima - VERSÃO RELAXADA"""
    if quality_score < 70:  
        logger.debug(f"Cache rejeitado - Score muito baixo: {quality_score}")
        return
    
    if len(RESPONSE_CACHE) >= CACHE_SIZE_LIMIT:
        oldest_key = min(RESPONSE_CACHE.keys(), key=lambda k: RESPONSE_CACHE[k]['timestamp'])
        del RESPONSE_CACHE[oldest_key]
    
    RESPONSE_CACHE[user_message_norm] = {
        'response': response,
        'timestamp': time.time(),
        'quality': quality_score
    }

def get_cached_fallback_response(user_message_norm, tipo_pergunta):
    """Cache específico para respostas fallback"""
    cache_key = f"{user_message_norm}_{tipo_pergunta}"
    if cache_key in FALLBACK_RESPONSE_CACHE:
        cache_entry = FALLBACK_RESPONSE_CACHE[cache_key]
        if time.time() - cache_entry['timestamp'] < FALLBACK_CACHE_TTL:
            return cache_entry['response']
    return None

def set_cached_fallback_response(user_message_norm, tipo_pergunta, response):
    """Armazena respostas fallback em cache"""
    cache_key = f"{user_message_norm}_{tipo_pergunta}"
    FALLBACK_RESPONSE_CACHE[cache_key] = {
        'response': response,
        'timestamp': time.time()
    }

def salvar_feedback(sessao, pergunta_usuario, resposta_bot, avaliacao, faq_id=None, 
                   contexto_resposta="llm", score_match=None, comentario=None):
    try:
        historico = Historico.query.filter_by(
            sessao_id=sessao.id, 
            remetente="bot"
        ).order_by(Historico.id.desc()).first()
        
        novo_feedback = Feedback(
            sessao_id=sessao.id,
            historico_id=historico.id if historico else None,
            faq_id=faq_id,
            pergunta_usuario=pergunta_usuario,
            resposta_bot=resposta_bot,
            avaliacao=avaliacao,
            comentario=comentario,
            contexto_resposta=contexto_resposta,
            score_match=score_match
        )
        
        db.session.add(novo_feedback)
        db.session.commit()
        logger.info(f"Feedback salvo: {avaliacao} - FAQ: {faq_id}")
        return novo_feedback.id
    except Exception as e:
        logger.error(f"Erro ao salvar feedback: {str(e)}")
        db.session.rollback()
        return None

def normalizar(texto):
    """Normalização melhorada mantendo contexto"""
    if not texto:
        return ""
    
    texto = texto.lower().strip()
    texto = unidecode.unidecode(texto)
    
    
    texto = re.sub(r'[?!.,;]+', ' ', texto)
    texto = re.sub(r'\s+', ' ', texto)
    
    return texto.strip()

def expandir_sinonimos(texto):
    """
    Expande texto com sinônimos para melhor matching
    """
    sinonimos = {
        "notas": "nota classificação resultado avaliação prova exame",
        "nota": "notas classificação resultado avaliação",
        "classificacao": "nota notas resultado avaliação",
        "resultado": "nota notas classificação avaliação",
        "avaliacao": "nota notas classificação resultado",
        
        "ver": "consultar visualizar acessar verificar",
        "consultar": "ver visualizar acessar verificar",
        "visualizar": "ver consultar acessar",
        "acessar": "ver consultar visualizar",
        "verificar": "ver consultar visualizar",
        
        "disciplinas": "matérias cadeiras cursos",
        "materias": "disciplinas cadeiras cursos",
        "cadeiras": "disciplinas matérias cursos",
        
        "portal": "sistema plataforma site",
        "sistema": "portal plataforma site",
        "plataforma": "portal sistema site",
        
        "login": "acesso entrada autenticação",
        "acesso": "login entrada autenticação",
        "entrada": "login acesso autenticação",
        
        "problemas": "dificuldades erros falhas",
        "dificuldades": "problemas erros falhas",
        "erros": "problemas dificuldades falhas",
        
        "horarios": "horários cronograma agenda",
        "horários": "horarios cronograma agenda",
        "cronograma": "horários horarios agenda",
        "agenda": "horários horarios cronograma",
        
        "propinas": "mensalidades pagamentos valores taxas",
        "mensalidades": "propinas pagamentos valores taxas",
        "taxas": "propinas mensalidades valores",
        "pagamentos": "propinas mensalidades valores",
        "valor": "preco custo montante taxa",
        "preco": "valor custo montante taxa",
        "custo": "valor preco montante taxa",
        
        "matricular": "inscrever registrar",
        "matricula": "inscricao registro",
        "inscrever": "matricular registrar",
        "inscricao": "matricula registro",
        "candidatar": "",
        "candidatura": "",

        
        "curso": "graduacao licenciatura bacharelado",
        "cursos": "graduacoes licenciaturas bacharelados",
        "faculdade": "escola departamento unidade",
        "faculdades": "escolas departamentos unidades",
        "graduacao": "curso licenciatura bacharelado",
        "mestrado": "pos posgraduacao mestrado",
        "doutorado": "phd doutoramento",
        
        "onde": "localizacao endereco situado",
        "localizacao": "endereco situacao localizacao",
        "endereco": "localizacao situacao endereco",
        "campus": "polo unidade sede",
        "polo": "campus unidade sede",
        
        "biblioteca": "livraria acervo recursos",
        "livro": "livros obra publicacao",
        "livros": "livro obras publicacoes",
        "emprestimo": "emprestimos requisicao retirada",
        
        "contato": "contatar falar comunicar",
        "telefone": "tel fone contato",
        "email": "e-mail correio mensagem",
        "falar": "conversar contatar comunicar",
        
        "estudante": "aluno academico universitario",
        "aluno": "estudante academico universitario",
        "senha": "password palavra-passe codigo",
        
        "secretaria": "secretariado administracao atendimento",
        "coordenacao": "coordenadoria direcao gestao",
        "direcao": "coordenacao gestao administracao",
        
        "semestre": "periodo trimestre quadrimestre",
        "ano": "ano letivo ano academico exercicio",
        "turma": "classe grupo equipe",
        
        "informacao": "informacoes dados detalhes",
        "informacoes": "informacao dados detalhes",
        "requisito": "requisitos exigencia condicao",
        "requisitos": "requisito exigencias condicoes",
        "exigencia": "requisito condicao necessidade",
        "condicao": "requisito exigencia necessidade",
        "endereco": "localização endereço onde fica",
        "onde": "localização endereço localização",
        "fica": "localização endereço onde",
    }
    
    texto_expandido = texto
    for palavra, sinonimos_str in sinonimos.items():
        if palavra in texto:
            texto_expandido = texto_expandido.replace(palavra, f"{palavra} {sinonimos_str}")
    
    return texto_expandido

def extrair_palavras_chave(texto: str, min_length=4) -> set:
    """Extrai palavras-chave relevantes"""
    tokens = [t for t in normalizar(texto).split() 
              if len(t) >= min_length and t not in STOPWORDS_PT]
    return set(tokens)

def detectar_intencao_pergunta(texto: str) -> str:
    """Detecta a intenção da pergunta com patterns mais precisos"""
    texto_lower = texto.lower()
    
    intencoes = {
        "matricula": ["matricular", "matricula", "inscrever", "inscricao", "candidatura", "admissao", "como", "fazer", "processo", "passos", "etapas", "procedimento"],
        "cursos": ["curso", "cursos", "faculdade", "faculdades", "graduacao", "pos", "mestrado", "doutorado"],
        "localizacao": ["onde", "localizacao", "endereco", "campus", "polo", "beira", "maputo", "tete", "nampula"],
        "horarios": ["horario", "horarios", "aulas", "funcionamento", "atendimento", "segunda", "terca", "quarta"],
        "notas": ["nota", "notas", "avaliacao", "exame", "prova", "resultado", "media"],
        "biblioteca": ["biblioteca", "livro", "livros", "emprestimo", "pesquisa", "acervo"],
        "contato": ["contato", "telefone", "email", "falar", "ligar", "escrever"],
        "propinas": ["propina", "propinas", "taxa", "taxas", "pagamento", "valor", "preco", "custo"],
        "portal": ["portal", "estudante", "login", "acesso", "senha", "usuario"]
    }
    
    for intencao, palavras in intencoes.items():
        if any(palavra in texto_lower for palavra in palavras):
            return intencao
    
    return "geral"

def extrair_palavras_chave_inteligentes(texto: str) -> set:
    """Extrai palavras-chave mais inteligentes considerando contexto acadêmico"""
    tokens = normalizar(texto).split()
    
    palavras_academicas = {
        "matricula", "inscricao", "curso", "faculdade", "graduacao", "mestrado", "doutorado",
        "notas", "avaliacao", "exame", "prova", "biblioteca", "portal", "estudante",
        "horario", "aulas", "professor", "disciplina", "semestre", "ano", "turma",
        "propina", "taxa", "pagamento", "valor", "preco", "custo", "desconto",
        "localizacao", "endereco", "campus", "polo", "beira", "maputo", "tete",
        "contato", "telefone", "email", "atendimento", "secretaria", "coordenacao"
    }
    
    keywords = set()
    for token in tokens:
        if (len(token) > 3 and 
            token not in STOPWORDS_PT and 
            (token in palavras_academicas or len(token) > 5)):
            keywords.add(token)
    
    return keywords

def analisar_contexto_academico(user_text: str, faq_text: str) -> int:
    """Analisa contexto acadêmico e retorna bonus de pontuação"""
    user_lower = user_text.lower()
    faq_lower = faq_text.lower()
    
    contextos = {
        "ucm": ["ucm", "universidade catolica", "catolica"],
        "academico": ["estudante", "aluno", "academico", "universitario"],
        "administrativo": ["secretaria", "coordenacao", "direcao", "administracao"],
        "academico_especifico": ["graduacao", "pos", "mestrado", "doutorado", "pesquisa"]
    }
    
    bonus = 0
    for contexto, palavras in contextos.items():
        user_tem = any(palavra in user_lower for palavra in palavras)
        faq_tem = any(palavra in faq_lower for palavra in palavras)
        
        if user_tem and faq_tem:
            bonus += 5  
    
    return bonus

def calcular_score_faq(user_message_norm, faq: "FAQ") -> float:
    """
    Sistema de pontuação MELHORADO com análise semântica básica
    """
    score = 0.0
    pergunta_norm = normalizar(faq.pergunta or "")
    
    if not pergunta_norm:
        return 0.0

    # 1. MATCH EXATO - Prioridade máxima
    if user_message_norm == pergunta_norm:
        return 100.0
    
    # 2. MATCH ALTO - Similaridade muito alta (aumentado limiar para 98)
    if fuzz.ratio(user_message_norm, pergunta_norm) >= 98:
        return 98.0
    
    # 3. ANÁLISE SEMÂNTICA BÁSICA - Detectar intenção e contexto
    user_intent = detectar_intencao_pergunta(user_message_norm)
    faq_intent = detectar_intencao_pergunta(pergunta_norm)
    
    # Bonus por intenção similar (reduzido)
    intent_bonus = 0
    if user_intent == faq_intent and user_intent != "geral":
        intent_bonus = 8  # Reduzido de 15 para 8
        logger.debug(f"FAQ {faq.id} - Intenção similar ({user_intent}) (+{intent_bonus})")
    
    # 4. SISTEMA DE SINÔNIMOS MELHORADO (mais conservador)
    user_expanded = expandir_sinonimos(user_message_norm)
    faq_expanded = expandir_sinonimos(pergunta_norm)
    
    score_partial = fuzz.partial_ratio(user_expanded, faq_expanded)
    score_token_sort = fuzz.token_sort_ratio(user_expanded, faq_expanded)
    score_token_set = fuzz.token_set_ratio(user_expanded, faq_expanded)
    
    # Pesos mais conservadores para evitar matches incorretos
    score = (score_partial * 0.4 + score_token_sort * 0.4 + score_token_set * 0.2)
    
    logger.debug(f"FAQ {faq.id} - Scores: partial={score_partial}, sort={score_token_sort}, set={score_token_set}, MÉDIA={score:.1f}")

    user_keywords = extrair_palavras_chave_inteligentes(user_message_norm)
    faq_keywords = extrair_palavras_chave_inteligentes(pergunta_norm)
    
    if user_keywords and faq_keywords:
        overlap = len(user_keywords & faq_keywords)
        overlap_ratio = overlap / len(user_keywords) if user_keywords else 0
        
        if overlap_ratio >= 0.8:  
            score = min(100, score + 10)  # Reduzido de 20 para 10
            logger.debug(f"FAQ {faq.id} - Alto overlap keywords ({overlap_ratio:.1%}) (+10)")
        elif overlap_ratio >= 0.6:  
            score = min(100, score + 5)   # Reduzido de 10 para 5
            logger.debug(f"FAQ {faq.id} - Médio overlap keywords ({overlap_ratio:.1%}) (+5)")
        elif overlap_ratio >= 0.4:  
            score = min(100, score + 2)   # Reduzido de 5 para 2
            logger.debug(f"FAQ {faq.id} - Baixo overlap keywords ({overlap_ratio:.1%}) (+2)")
        elif overlap_ratio < 0.2: 
            score *= 0.3  # Penalização maior: de 0.5 para 0.3
            logger.debug(f"FAQ {faq.id} - Muito baixo overlap keywords ({overlap_ratio:.1%}) (-70%)")

    context_bonus = analisar_contexto_academico(user_message_norm, pergunta_norm)
    if context_bonus > 0:
        score = min(100, score + context_bonus)
        logger.debug(f"FAQ {faq.id} - Contexto acadêmico (+{context_bonus})")

    score = min(100, score + intent_bonus)

    # Penalização mais rigorosa para falta de palavras-chave
    if score > 40 and not (user_keywords & faq_keywords):
        score *= 0.2  # Penalização muito maior: de 0.5 para 0.2
        logger.debug(f"FAQ {faq.id} - Sem palavras-chave importantes em comum (-80%)")
    
    # Penalização para perguntas muito curtas
    if len(user_message_norm.split()) <= 2:
        score *= 0.5  # Penalização maior: de 0.8 para 0.5
        logger.debug(f"FAQ {faq.id} - Pergunta muito curta (-50%)")
    
    # Ajuste de score: Gemini é prioridade, apenas matches perfeitos usam resposta direta
    # Esta penalização ajuda a identificar as melhores FAQs para contexto do Gemini
    if score > 60:  # Aplicar ajuste para scores médios
        score *= 0.7  # Reduzir scores médios em 30% (ajuste para contexto do Gemini)
        logger.debug(f"FAQ {faq.id} - Score ajustado para contexto Gemini (-30%)")

    logger.debug(f"FAQ {faq.id} - Score FINAL: {score:.1f}")
    return float(score)

def detectar_tipo_pergunta(user_message_norm: str) -> str:
    """Detecta tipo de pergunta com patterns mais precisos"""
    
    patterns = {
        "localizacao": r"\b(onde|localiza|fica|endere[çc]o|local|campus|s[íi]tio|mapa|chegar|encontrar)\b",
        "cursos": r"\b(curso|faculdade|carreira|licenciatura|mestrado|doutorado|forma[çc][aã]o|gradua[çc][aã]o|disciplina|grade)\b",
        "matricula": r"\b(matricu?la|inscri[çc][aã]o|candidatura|admiss[ãa]o|ingresso)\b",
        "biblioteca": r"\b(biblioteca|livro|estudar|pesquisa|empr[ée]stimo|acad[êe]mico|refer[êe]ncia)\b",
        "contacto": r"\b(contacto|contato|telefone|email|falar|ligar|chamar|whatsapp|fale\s+conosco)\b",
        "propinas": r"\b(propina|mensalidade|custo|pre[çc]o|pagar|pagamento|taxa|financeiro|bolsa)\b",
        "horario": r"\b(hor[áa]rio|funcionamento|abre|fecha|atendimento|expediente|dura[çc][aã]o)\b",
        "notas": r"\b(nota|classifica[çc][aã]o|resultado|avalia[çc][aã]o|exame|prova|califica[çc][aã]o)\b"
    }
    
    for tipo, pattern in patterns.items():
        if re.search(pattern, user_message_norm, re.IGNORECASE):
            return tipo
    
    return "geral"

def get_modelo_gemini():
    """Obtém o modelo Gemini correto - usando gemini-2.0-flash"""
    from google.generativeai import GenerativeModel
    from App import api_key
    
    configure(api_key=api_key)
    
    modelos_tentativa = [
        "gemini-2.0-flash",        
        "gemini-2.0-flash-exp",   
        "gemini-1.5-flash",        
        "gemini-1.5-pro",          
        "gemini-1.0-pro",          
    ]
    
    for modelo_nome in modelos_tentativa:
        try:
            print(f"🔄 Tentando modelo: {modelo_nome}")
            modelo = GenerativeModel(modelo_nome)
            
            response = modelo.generate_content(
                "Teste", 
                generation_config={"max_output_tokens": 5}
            )
            
            if response.text:
                print(f"✅ Modelo selecionado: {modelo_nome}")
                return modelo
                
        except Exception as e:
            print(f"❌ Modelo {modelo_nome} falhou: {str(e)}")
            continue
    
    raise Exception("Nenhum modelo Gemini disponível com a chave fornecida")

_modelo_gemini = None

def get_modelo():
    """Getter para o modelo (singleton)"""
    global _modelo_gemini
    if _modelo_gemini is None:
        _modelo_gemini = get_modelo_gemini()
    return _modelo_gemini

def detectar_problema_tecnico(user_message_norm):
    """
    Detecta se a pergunta é sobre problemas técnicos (login, sistema, etc.)
    NÃO classifica perguntas sobre "como fazer/acessar" como problemas técnicos
    """
    # Palavras que indicam perguntas legítimas (não problemas)
    perguntas_legitimas = [
        'como vejo', 'como ver', 'como acesso', 'como acessar',
        'como consulto', 'como consultar', 'onde vejo', 'onde ver',
        'onde acesso', 'onde encontrar', 'quero ver', 'desejo ver',
        'como posso ver', 'como faço para ver'
    ]
    
    # Se contém palavras de pergunta legítima, não é problema técnico
    if any(pergunta in user_message_norm for pergunta in perguntas_legitimas):
        # Mas ainda pode ser problema técnico se tiver palavras específicas de erro
        problemas_tecnicos_especificos = [
            'não funciona', 'nao funciona', 'não carrega', 'nao carrega',
            'travou', 'travado', 'bug', 'bugs', 'erro', 'erros',
            'não consigo', 'nao consigo', 'problema', 'problemas',
            'falha', 'falhas', 'tenho problema', 'tenho erro',
            'estou tendo problema', 'estou com problema'
        ]
        
        # Se tem perguntas legítimas E problemas técnicos específicos, é problema
        if any(problema in user_message_norm for problema in problemas_tecnicos_especificos):
            return True
        else:
            # Pergunta legítima sobre como fazer algo
            return False
    
    # Padrões de problemas técnicos (sem ser pergunta legítima)
    problemas_tecnicos = [
        'problema', 'problemas', 'erro', 'erros', 'falha', 'falhas',
        'login não funciona', 'login nao funciona', 'não consigo fazer login',
        'nao consigo fazer login', 'erro no login', 'login com erro',
        'não funciona', 'nao funciona', 'não carrega', 'nao carrega',
        'lento', 'demora', 'travou', 'travado', 'bug', 'bugs',
        'suporte técnico', 'suporte tecnico', 'ajuda técnica', 'ajuda tecnica',
        'não consigo', 'nao consigo', 'não posso', 'nao posso',
        'estou tendo problema', 'estou com problema', 'tenho problema', 'tenho erro',
        'sistema não funciona', 'sistema nao funciona', 'portal não funciona',
        'portal nao funciona', 'site não funciona', 'site nao funciona'
    ]
    
    return any(problema in user_message_norm for problema in problemas_tecnicos)

def gerar_resposta_problema_tecnico(user_message):
    """
    Gera resposta específica para problemas técnicos
    """
    return f"""Olá! Entendo que está enfrentando problemas técnicos.

🔧 Para problemas de login ou acesso ao sistema:
• Verifique se suas credenciais estão corretas
• Tente limpar o cache do navegador
• Teste em um navegador diferente
• Verifique sua conexão com a internet

📞 **Suporte Técnico da UCM:**
• Telefone: (+258) 23 324 809
• Email: suporte@ucm.ac.mz
• Horário: Segunda a Sexta, 8h às 17h

🌐 Portal do Estudante:
• URL: www.ucm.ac.mz/portal
• Em caso de problemas persistentes, contacte o suporte técnico

Se o problema persistir, recomendo contactar diretamente o suporte técnico da UCM para assistência especializada.

Posso ajudá-lo com mais alguma informação sobre a UCM?"""

def limpar_formatacao_markdown(texto):
    """
    Remove formatação markdown dos asteriscos e converte para texto limpo
    """
    if not texto:
        return texto
    
    import re
    
    texto = re.sub(r'\*\*(.*?)\*\*', r'\1', texto)
    
    texto = re.sub(r'\*(.*?)\*', r'\1', texto)
    
    texto = re.sub(r'^\s*\*\s+', '• ', texto, flags=re.MULTILINE)
    
    texto = re.sub(r'\s+\*\s+', ' • ', texto)
    
    texto = re.sub(r'\s+\*([^•\n])', r' •\1', texto)
    
    texto = re.sub(r' +', ' ', texto)
    
    texto = re.sub(r'\n\s*\n\s*\n', '\n\n', texto)
    
    texto = texto.strip()
    
    return texto

def gerar_resposta_gemini_com_fallback(user_message, melhor_faq=None, faqs_contexto="", conversa_contexto=""):
    """
    Função principal unificada - tenta Gemini com internet primeiro
    """
    resposta = gerar_resposta_gemini_com_internet(
        user_message=user_message,
        melhor_faq=melhor_faq,
        faqs_contexto=faqs_contexto,
        tentar_internet=True  
    )
    
    resposta = limpar_formatacao_markdown(resposta)
    
    return resposta

def gerar_resposta_gemini_com_internet(user_message, melhor_faq=None, faqs_contexto="", tentar_internet=True):
    """
    Gemini com contexto RESTRITO à UCM - respostas civilizadas e focadas
    """
    user_message_norm = normalizar(user_message)
    
    if detectar_problema_tecnico(user_message_norm):
        return gerar_resposta_problema_tecnico(user_message)
    
    tipo_pergunta = detectar_tipo_pergunta(user_message_norm)
    
    cached_response = get_cached_fallback_response(user_message_norm, tipo_pergunta)
    if cached_response:
        logger.info("📦 Resposta do cache")
        return cached_response
    
    try:
        modelo = get_modelo()
        
        # Priorizar faqs_contexto (múltiplas FAQs) se fornecido, senão usar melhor_faq
        contexto_faq = ""
        if faqs_contexto:
            # Usar múltiplas FAQs para contexto mais rico
            contexto_faq = f"""
INFORMAÇÕES RELACIONADAS NA BASE DE DADOS DA UCM:
{faqs_contexto}
"""
        elif melhor_faq and melhor_faq.pergunta and melhor_faq.resposta:
            # Fallback: usar apenas a melhor FAQ
            contexto_faq = f"""
INFORMAÇÃO RELACIONADA NA BASE DE DADOS:
Pergunta: {melhor_faq.pergunta}
Resposta: {melhor_faq.resposta}
"""

        prompt = f"""Você é o Assistente Virtual Oficial da Universidade Católica de Moçambique (UCM).

INFORMAÇÕES INSTITUCIONAIS DA UCM:
{INFORMACOES_UCM_BASICAS}

{contexto_faq}

PERGUNTA DO ESTUDANTE/VISITANTE:
"{user_message}"

INSTRUÇÕES CRÍTICAS PARA SUA RESPOSTA:

1. ESCOPO - Responda APENAS sobre:
   - Universidade Católica de Moçambique (UCM)
   - Seus cursos, faculdades, serviços
   - Processos académicos da UCM
   - Informações institucionais da UCM

2. LIMITES - NÃO responda sobre:
   ❌ Outras universidades
   ❌ Tópicos não relacionados à UCM
   ❌ Assuntos pessoais ou genéricos
   ❌ Informações de outras instituições

3. TOM E ESTILO:
   ✅ Profissional, cortês e acolhedor
   ✅ Use linguagem clara e acessível
   ✅ Seja objetivo mas amigável
   ✅ Trate o usuário com respeito (use "você" ou "o/a senhor(a)")

4. ESTRUTURA DA RESPOSTA:
   ✅ Resposta direta e útil
   ✅ Máximo 300 palavras
   ✅ Use formatação quando apropriado (bullets, negrito)
   ✅ Sempre inclua contactos relevantes ao final

5. SE A PERGUNTA FOR FORA DO CONTEXTO UCM:
   Responda educadamente:
   "Agradeço a sua pergunta. Como assistente da UCM, posso ajudá-lo(a) com informações sobre nossa universidade, cursos, matrículas, e serviços académicos. Para questões sobre [tema da pergunta], recomendo contactar a instituição ou serviço apropriado.
   
   Posso ajudá-lo(a) com alguma informação sobre a UCM?"

6. SE NÃO SOUBER INFORMAÇÃO ESPECÍFICA:
   "Não tenho essa informação específica no momento. Recomendo contactar diretamente:
   📞 (+258) 23 324 809
   📧 info@ucm.ac.mz
   🌐 www.ucm.ac.mz"

7. INFORMAÇÕES SENSÍVEIS (valores, prazos específicos):
   - Forneça informações gerais
   - Sempre oriente a confirmar com a UCM
   - Não invente valores ou datas

8. PERGUNTAS ESPECÍFICAS - NOTAS E RESULTADOS:
   Para perguntas sobre "como ver notas", "como consultar notas", "acessar resultados":
   ✅ Informe que as notas são disponibilizadas no portal do estudante (www.ucm.ac.mz/portal)
   ✅ Explique que é necessário fazer login com credenciais de estudante
   ✅ Mencione que as notas ficam disponíveis após correção das avaliações
   ✅ Se não souber detalhes específicos, oriente a contactar a secretaria ou serviços académicos
   ✅ Dê instruções práticas sobre como acessar (portal → login → seção de notas/avaliações)

9. IMPORTANTE - SEJA ESPECÍFICO E ÚTIL:
   ✅ Dê informações concretas quando possível
   ✅ Use exemplos específicos da UCM
   ✅ Mencione faculdades, cursos, ou serviços relevantes
   ✅ Seja proativo em sugerir próximos passos
   ✅ NÃO use frases genéricas como "compreendi sua pergunta"
   ✅ NÃO termine apenas com lista de contatos
   ✅ Dê respostas diretas e úteis sobre o tópico perguntado
   ✅ Para "como fazer X", dê passos claros e instruções práticas

EXEMPLOS DE BOAS RESPOSTAS:

Exemplo 1 - Curso:
"Olá! A UCM oferece o curso de Gestão de Turismo através da Faculdade de Gestão de Turismo e Informática.

Informações principais:
• Duração: 4 anos (licenciatura)
• Modalidade: Presencial
• Campus: Beira e outros pólos

Para mais detalhes sobre vagas, requisitos de admissão e valores atualizados:
📞 (+258) 23 324 809
📧 info@ucm.ac.mz
🌐 www.ucm.ac.mz

Posso ajudar com mais alguma informação sobre a UCM?"

Exemplo 2 - Como Ver Notas:
"Olá! Para consultar suas notas na UCM:

📋 Passos para acessar:
1. Acesse o Portal do Estudante: www.ucm.ac.mz/portal
2. Faça login com suas credenciais de estudante
3. Navegue até a seção de "Notas" ou "Avaliações"
4. Selecione o período/semestre desejado

ℹ️ Informações importantes:
• As notas são disponibilizadas após correção das avaliações
• O prazo varia conforme cada disciplina
• Em caso de dúvidas ou problemas de acesso, contacte a secretaria

📞 Suporte:
• Telefone: (+258) 23 324 809
• Email: academico@ucm.ac.mz
• Horário: Segunda a Sexta, 8h às 17h

Precisa de mais alguma informação?"

AGORA RESPONDA À PERGUNTA DO USUÁRIO DE FORMA PROFISSIONAL E FOCADA NA UCM:"""

        generation_config = {
            "max_output_tokens": 400,  # Aumentado para respostas mais completas
            "temperature": 0.3,  # Ligeiramente mais criativo
            "top_p": 0.9,  # Mais diversidade
            "top_k": 50  # Mais opções de vocabulário
        }

        # Tentar gerar resposta com retry em caso de erro
        max_retries = 3
        retry_delay = 1  # segundos
        
        for attempt in range(max_retries):
            try:
                response = modelo.generate_content(
                    prompt,
                    generation_config=generation_config
                )
                break  # Sucesso, sair do loop
            except Exception as e:
                if attempt < max_retries - 1:
                    logger.warning(f"⚠️ Tentativa {attempt + 1} falhou, tentando novamente em {retry_delay}s: {str(e)}")
                    time.sleep(retry_delay)
                    retry_delay *= 2  # Backoff exponencial
                else:
                    logger.error(f"❌ Todas as tentativas falharam: {str(e)}")
                    raise
        
        if response and response.text:
            resposta = response.text.strip()
            
            logger.info(f"📝 Resposta Gemini recebida: {resposta[:200]}...")
            logger.info(f"📏 Tamanho: {len(resposta)} caracteres")
            
            is_generica = resposta_muito_generica(resposta)
            is_contexto_valido = validar_contexto_ucm(resposta, user_message_norm)
            
            logger.info(f"🔍 É genérica? {is_generica}")
            logger.info(f"🔍 Contexto UCM válido? {is_contexto_valido}")
            
            if len(resposta) > 50 and not is_generica:
                if is_contexto_valido:
                    logger.info(f"✅ Gemini respondeu (validado): {resposta[:80]}...")
                    set_cached_fallback_response(user_message_norm, tipo_pergunta, resposta)
                    return resposta
                else:
                    logger.warning(f"⚠️ Resposta fora do contexto UCM: {resposta[:100]}...")
            else:
                logger.warning(f"❌ Resposta insatisfatória - Tamanho: {len(resposta)}, Genérica: {is_generica}")
            
    except Exception as e:
        logger.warning(f"🔧 Gemini indisponível: {str(e)}")
    
    resposta_fallback = gerar_resposta_fallback_melhorado(user_message, melhor_faq, 0)
    set_cached_fallback_response(user_message_norm, tipo_pergunta, resposta_fallback)
    return resposta_fallback


def validar_contexto_ucm(resposta, pergunta_original):
    """
    Valida se a resposta está no contexto da UCM - VERSÃO MELHORADA
    """
    resposta_lower = resposta.lower()
    pergunta_lower = pergunta_original.lower()
    
    keywords_ucm = {
        'ucm', 'universidade catolica', 'universidade católica', 
        'moçambique', 'mozambique', 'beira', 'maputo', 'tete', 
        'nampula', 'pemba', 'faculdade', 'curso', 'matricula',
        'matrícula', 'campus', 'academico', 'académico', 'propina',
        'mensalidade', 'estudante', 'licenciatura', 'mestrado'
    }
    
    contexto_count = sum(1 for kw in keywords_ucm if kw in resposta_lower)
    tem_contexto_ucm = contexto_count >= 2  # Pelo menos 2 palavras-chave UCM (mais rigoroso)
    
    keywords_problema = {
        'google', 'wikipedia', 'facebook', 'twitter',
        'não sou capaz', 'não posso ajudar com isso',
        'fora do meu escopo', 'outra universidade'
    }
    
    tem_problema = any(kw in resposta_lower for kw in keywords_problema)
    
    topicos_academicos_pergunta = {
        'valor', 'custo', 'preço', 'preco', 'propina', 'mensalidade',
        'curso', 'faculdade', 'matricula', 'matrícula', 'inscricao', 'inscrição',
        'horario', 'horário', 'biblioteca', 'aula', 'exame', 'nota',
        'calendario', 'calendário', 'prazo', 'documento'
    }
    
    pergunta_sobre_academico = any(t in pergunta_lower for t in topicos_academicos_pergunta)
    
    if pergunta_sobre_academico:
        termos_resposta_academica = {
            'contacte', 'contactar', 'informação', 'informacao',
            'serviços', 'servicos', 'departamento', 'secretaria',
            'telefone', 'email', 'variam', 'dependem'
        }
        
        tem_resposta_academica = any(t in resposta_lower for t in termos_resposta_academica)
        
        if tem_resposta_academica or tem_contexto_ucm:
            logger.debug(f"✅ Contexto acadêmico válido detectado")
            return True
    
    if len(resposta) < 100 and not tem_contexto_ucm:
        logger.debug(f"❌ Resposta muito curta ({len(resposta)} chars) sem contexto UCM")
        return False
    
    if tem_problema:
        logger.debug(f"❌ Palavras problemáticas detectadas")
        return False
    
    if len(resposta) >= 100 and tem_contexto_ucm:
        logger.debug(f"✅ Resposta longa com contexto UCM")
        return True
    
    topicos_academicos = {
        'curso', 'faculdade', 'matricula', 'matrícula', 'propina',
        'horario', 'horário', 'biblioteca', 'aula', 'exame'
    }
    
    tem_topico_academico = any(t in resposta_lower for t in topicos_academicos)
    
    if tem_topico_academico and len(resposta) >= 80:
        logger.debug(f"✅ Tópico acadêmico válido com resposta razoável")
        return True
    
    logger.debug(f"❌ Validação falhou - UCM:{tem_contexto_ucm}, Problema:{tem_problema}, Tamanho:{len(resposta)}")
    return False


def resposta_muito_generica(resposta):
    """Verifica se a resposta é muito genérica ou inadequada - VERSÃO MELHORADA"""
    frases_genericas = [
        "não tenho informação", 
        "não tenho acesso",
        "não posso ajudar",
        "desculpe, não sei",
        "infelizmente não tenho",
        "não sei informar",
        "não disponho dessa informação",
        "sou apenas um assistente",
        "não sou capaz de",
        "fora do meu escopo",
        "não posso responder",
        "consulte o site",
        "verifique no portal",
        "contacte a instituição",
        "compreendi sua pergunta sobre de",  
        "para informações específicas",
        "sua pergunta foi registrada",
        "recomendo contactar diretamente"
    ]
    
    resposta_lower = resposta.lower()
    
    count = sum(1 for frase in frases_genericas if frase in resposta_lower)
    
    if count >= 2:  # Reduzido de 3 para 2
        return True
    
    if count >= 1 and len(resposta) < 150:  # Mais rigoroso
        return True
    
    if len(resposta) < 50:  # Mais rigoroso
        return True
    
    if "contactos oficiais" in resposta_lower and len(resposta) < 200:
        return True
    
    return False



def gerar_resposta_fallback_melhorado(user_message, best_faq=None, best_score=0):
    """
    Fallback melhorado que tenta ser mais útil
    """
    user_message_norm = normalizar(user_message)
    tipo_pergunta = detectar_tipo_pergunta(user_message_norm)
    
    logger.info(f"🔧 Usando fallback melhorado para: '{user_message}' (Tipo: {tipo_pergunta})")
    
    if best_faq and best_score > 40:
        return (
            f"Encontrei uma informação relacionada:\n\n"
            f"**{best_faq.pergunta}**\n\n"
            f"{best_faq.resposta}\n\n"
            f"_Se esta não for a resposta exata que procura, recomendo contactar a UCM para informações mais específicas._"
        )
    
    templates = {
        "horario": (
            f"Horários das Aulas na UCM\n\n"
            f"🕒 Horários de funcionamento:\n"
            f"• Secretaria: Segunda a Sexta, 8h-17h\n"
            f"• Biblioteca: Segunda a Sexta 8h-18h, Sábado 8h-12h\n"
            f"• Aulas: Horários variam por curso e semestre\n\n"
            f"📚 Para consultar seus horários:\n"
            f"• Acesse o portal do estudante\n"
            f"• Consulte o calendário académico\n"
            f"• Contacte seu coordenador de curso\n\n"
            f"📞 Informações atualizadas:\n"
            f"• Telefone: (+258) 23 324 809\n"
            f"• Email: info@ucm.ac.mz\n"
            f"• Website: www.ucm.ac.mz"
        ),
        
        "propinas": (
            f"Propinas e Mensalidades\n\n"
            f"💵 Sobre valores na UCM:\n"
            f"• Valores variam conforme o curso e faculdade\n"
            f"• Existem diferentes modalidades de pagamento\n"
            f"• Possibilidade de bolsas e financiamento estudantil\n\n"
            f"📋 Para valores atualizados:\n"
            f"• Consulte o site oficial da UCM\n"
            f"• Contacte os serviços académicos\n"
            f"• Verifique edital de propinas atual\n\n"
            f"📞 Contactos financeiros:\n"
            f"• Serviços Académicos: (+258) 23 324 809\n"
            f"• Email: info@ucm.ac.mz\n\n"
            f"💡 Importante: Valores são atualizados anualmente, consulte sempre a informação mais recente."
        ),
        
        "matricula": (
            f"Como Fazer Matrícula na UCM\n\n"
            f"📝 Processo de matrícula:\n"
            f"• Períodos são divulgados no site oficial da UCM\n"
            f"• Documentação: BI, certificados, fotos 3x4\n"
            f"• Prazos devem ser cumpridos rigorosamente\n\n"
            f"🎯 Passos para matricular:\n"
            f"1. Consulte o edital atual no site da UCM\n"
            f"2. Prepare toda a documentação necessária\n"
            f"3. Dirija-se à secretaria no prazo estabelecido\n"
            f"4. Para dúvidas, contacte os serviços académicos\n\n"
            f"📞 Contactos para matrícula:\n"
            f"• Telefone: (+258) 23 324 809\n"
            f"• Email: academico@ucm.ac.mz\n"
            f"• Website: www.ucm.ac.mz\n\n"
            f"⏰ Importante: Prazos de matrícula são normalmente no início de cada semestre."
        ),
        
        "notas": (
            f"Consulta de Notas e Resultados\n\n"
            f"📊 Sistema de avaliação:\n"
            f"• Notas são disponibilizadas no portal do estudante\n"
            f"• Prazos de publicação variam por disciplina\n"
            f"• Período de reclamações é limitado\n\n"
            f"Acesso às notas:\n"
            f"• Portal do Estudante: [sistema online]\n"
            f"• Login com credenciais institucionais\n"
            f"• Em caso de problemas, contacte informática\n\n"
            f"📞 Suporte técnico:\n"
            f"• Departamento Académico: (+258) 23 324 809\n"
            f"• Email: suporte@ucm.ac.mz\n"
            f"• Website: www.ucm.ac.mz\n\n"
            f"💡 Dica: Mantenha suas credenciais em local seguro e verifique periodicamente o portal."
        ),
        
        "geral": (
            f"Olá! Sobre {user_message}, posso ajudá-lo com informações da UCM.\n\n"
            f"🎓 A UCM oferece:\n"
            f"• 6 faculdades: Ciências da Saúde, Gestão de Turismo e Informática, Arquitetura e Urbanismo, Direito, Educação e Comunicação, Ciências Agrárias\n"
            f"• Cursos de graduação, mestrado e doutoramento\n"
            f"• Campus em Beira, Maputo, Tete, Nampula e Pemba\n\n"
            f"Para informações específicas sobre {user_message}:\n"
            f"📞 Telefone: (+258) 23 324 809\n"
            f"📧 Email: info@ucm.ac.mz\n"
            f"🌐 Website: www.ucm.ac.mz\n\n"
            f"Posso ajudá-lo com mais alguma informação sobre a UCM?"
        )
    }
    
    return templates.get(tipo_pergunta, templates["geral"])

def gerar_resposta_fallback_inteligente(user_message, best_faq=None, best_score=0):
    """
    Gera respostas inteligentes SEM depender do Gemini
    Usa templates baseados no tipo de pergunta detectado
    """
    user_message_norm = normalizar(user_message)
    tipo_pergunta = detectar_tipo_pergunta(user_message_norm)
    
    logger.info(f"🔧 Usando fallback inteligente para: '{user_message}' (Tipo: {tipo_pergunta})")
    
    if best_faq and best_score > 40:
        return (
            f"Encontrei uma informação relacionada:\n\n"
            f"{best_faq.pergunta}\n\n"
            f"{best_faq.resposta}\n\n"
            f"_Se esta não for a resposta que procura, contacte-nos para mais detalhes._"
        )
    
    templates = {
        "localizacao": (
            f"Localização da UCM\n\n"
            f"📍 Campus Principal: Beira (Rua Correia de Brito, 613 - Bairro da Manga)\n"
            f"🏛️ Outros Campus da UCM: Maputo, Tete, Nampula, Pemba\n\n"
            f"Para localização específica de departamentos ou serviços, contacte:\n"
            f"📞 (+258) 23 324 809\n"
            f"🌐 www.ucm.ac.mz"
        ),
        
        "cursos": (
            f"Cursos e Faculdades da UCM\n\n"
            f"🎓 Faculdades disponíveis:\n"
            f"• Ciências da Saúde\n"
            f"• Gestão de Turismo e Informática\n"
            f"• Arquitetura e Urbanismo\n"
            f"• Direito\n"
            f"• Educação e Comunicação\n"
            f"• Ciências Agrárias\n\n"
            f"Para informações específicas sobre cursos, requisitos ou vagas:\n"
            f"📞 (+258) 23 324 809\n"
            f"📧 info@ucm.ac.mz"
        ),
        
        "matricula": (
            f"Processo de Matrícula/Inscrição\n\n"
            f"📝 Informações gerais:\n"
            f"• Períodos de matrícula são divulgados no site oficial\n"
            f"• Documentação necessária varia por curso\n"
            f"• Prazos devem ser rigorosamente cumpridos\n\n"
            f"Para informações específicas sobre:\n"
            f"• Prazos atuais\n• Documentação necessária\n• Taxas\n\n"
            f"Contacte diretamente:\n"
            f"📞 (+258) 23 324 809\n"
            f"🌐 www.ucm.ac.mz"
        ),
        
        "contacto": (
            f"Contactos da UCM\n\n"
            f"📞 Telefone: (+258) 23 324 809\n"
            f"📧 Email: info@ucm.ac.mz\n"
            f"🌐 Website: www.ucm.ac.mz\n"
            f"📍 Endereço: Rua Correia de Brito, 613 - Bairro da Manga, Beira\n\n"
            f"Polos:\n"
            f"• Maputo, Tete, Nampula, Pemba\n\n"
            f"Horário de atendimento: Segunda a Sexta, 8h-17h"
        ),
        
        "propinas": (
            f"Informações sobre Propinas**\n\n"
            f"Sobre os valores e pagamentos:\n"
            f"• Valores variam por curso e faculdade\n"
            f"• Formas de pagamento disponíveis\n"
            f"• Possibilidade de bolsas e financiamento\n\n"
            f"Para valores atualizados e condições específicas:\n"
            f"📞 Serviços Acadêmicos: (+258) 23 324 809\n"
            f"📧 info@ucm.ac.mz"
        ),
        
        "horario": (
            f"Horários de Funcionamento\n\n"
            f"Horários gerais:\n"
            f"• Segunda a Sexta: 8h00 - 17h00\n"
            f"• Sábado: 8h00 - 12h00 (serviços limitados)\n"
            f"• Domingo: Fechado\n\n"
            f"Atenção: Horários podem variar por:\n"
            f"• Departamento/Serviço específico\n"
            f"• Período letivo\n"
            f"• Feriados\n\n"
            f"Para horários específicos, contacte:\n"
            f"📞 (+258) 23 324 809"
        ),
        
        "biblioteca": (
            f"Serviços da Biblioteca\n\n"
            f"📚 Serviços disponíveis:\n"
            f"• Empréstimo de livros\n"
            f"• Sala de estudo\n"
            f"• Pesquisa académica\n"
            f"• Acesso a bases de dados\n\n"
            f"Para informações sobre:\n"
            f"• Horário específico\n• Catálogo\n• Regras de empréstimo\n\n"
            f"Contacte a biblioteca através:\n"
            f"📞 (+258) 23 324 809"
        ),
        
        "notas": (
            f"Consulta de Notas/Resultados\n\n"
            f"📊 Sobre consulta de notas:\n"
            f"• As notas são disponibilizadas através do portal do estudante\n"
            f"• Prazos de publicação variam por disciplina\n"
            f"• Em caso de divergência, contacte o departamento académico\n\n"
            f"🔐 Acesso ao sistema:\n"
            f"• Portal do Estudante: [acesso online]\n"
            f"• Login com credenciais institucionais\n\n"
            f"Para problemas de acesso ou dúvidas sobre resultados:\n"
            f"📞 Departamento Académico: (+258) 23 324 809\n"
            f"📧 academico@ucm.ac.mz"
        ),
        
        "geral": (
            f"Assistente Virtual UCM\n\n"
            f"Compreendi sua pergunta. Para obter informações precisas sobre **{user_message}**,\n\n"
            f"📞 Contacte-nos: (+258) 23 324 809\n"
            f"📧 Email: info@ucm.ac.mz\n"
            f"🌐 Website: www.ucm.ac.mz\n\n"
            f"**Serviços disponíveis:**\n"
            f"• Informações sobre cursos\n• Matrículas\n• Propinas\n• Localização\n• Horários\n\n"
            f"Sua pergunta foi registrada para melhoria do nosso atendimento."
        )
    }
    
    return templates.get(tipo_pergunta, templates["geral"])

def salvar_historico(sessao, user_msg, bot_msg):
    db.session.add(Historico(sessao_id=sessao.id, remetente="usuario", mensagem=user_msg))
    db.session.add(Historico(sessao_id=sessao.id, remetente="bot", mensagem=bot_msg))
    db.session.commit()

def salvar_pergunta_nao_respondida(sessao, pergunta, contexto=""):
    try:
        pergunta_norm = normalizar(pergunta)
        existentes = PerguntaNaoRespondida.query.filter_by(status="pendente").all()
        
        for existente in existentes:
            if fuzz.token_set_ratio(pergunta_norm, normalizar(existente.pergunta)) >= 85:
                existente.tentativas_resposta += 1
                if contexto:
                    existente.contexto = f"{existente.contexto or ''}\n---\n{contexto}"
                db.session.commit()
                return existente.id
        
        nova = PerguntaNaoRespondida(
            pergunta=pergunta,
            sessao_id=sessao.id,
            contexto=contexto,
            tentativas_resposta=1
        )
        db.session.add(nova)
        db.session.commit()
        return nova.id
    except Exception as e:
        logger.error(f"Erro ao salvar pergunta não respondida: {str(e)}")
        db.session.rollback()
        return None

def resposta_fallback_gemini(sessao, user_message, best_faq=None, best_score=0, faqs_contexto=""):
    """
    Sistema unificado de resposta - funciona SEM Gemini se necessário
    Usa Gemini como prioridade com contexto das FAQs
    """
    try:
        user_message_norm = normalizar(user_message)
        
        try:
            tipo_pergunta = detectar_tipo_pergunta(user_message_norm)
        except:
            tipo_pergunta = "geral"  # Fallback seguro
        
        logger.info(f"🔧 Processando: '{user_message}' (Score: {best_score:.1f}, Tipo: {tipo_pergunta})")
        
        # Se não foi fornecido contexto de múltiplas FAQs, criar um básico
        if not faqs_contexto and best_faq:
            faqs_contexto = f"Pergunta: {best_faq.pergunta}\nResposta: {best_faq.resposta}"
        
        bot_response = gerar_resposta_gemini_com_fallback(
            user_message=user_message,
            melhor_faq=best_faq if best_score > 40 else None,
            faqs_contexto=faqs_contexto
        )

        contexto = f"Fallback - Score: {best_score:.1f}, Tipo: {tipo_pergunta}"
        if best_faq:
            contexto += f", FAQ_ID: {best_faq.id}"
        
        salvar_pergunta_nao_respondida(sessao, user_message, contexto)
        salvar_historico(sessao, user_message, bot_response)

        try:
            db.session.add(DecisionLog(
                sessao_id=sessao.id,
                faq_id=best_faq.id if best_faq else None,
                match_score=best_score if best_score > 0 else None,
                decision="llm",  # ✅ Usar 'llm' que existe no ENUM atual
                query=user_message
            ))
            db.session.commit()
            logger.info("✅ DecisionLog salvo com sucesso")
            
        except Exception as db_error:
            logger.error(f"❌ Erro ao salvar DecisionLog: {str(db_error)}")
            db.session.rollback()
            try:
                db.session.add(DecisionLog(
                    sessao_id=sessao.id,
                    decision="llm",  # ✅ Valor garantido
                    query=user_message[:500]  # Limitar tamanho
                ))
                db.session.commit()
                logger.info("✅ DecisionLog salvo (versão simplificada)")
            except Exception as e2:
                logger.error(f"❌ Erro persistente no DecisionLog: {str(e2)}")
                db.session.rollback()

        logger.info("✅ Resposta enviada (sistema unificado)")
        return bot_response
        
    except Exception as e:
        logger.error(f"❌ Erro crítico em resposta_fallback_gemini: {str(e)}")
        
        resposta_emergencia = (
            "Obrigado pela sua pergunta. No momento, estou com dificuldades técnicas. "
            "Por favor, contacte a UCM diretamente:\n\n"
            "📞 (+258) 23 324 809\n"
            "📧 info@ucm.ac.mz\n"
            "🌐 www.ucm.ac.mz"
        )
        
        try:
            salvar_historico(sessao, user_message, resposta_emergencia)
        except:
            pass
            
        return resposta_emergencia
