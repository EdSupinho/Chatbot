# -*- coding: utf-8 -*-


import numpy as np
import pandas as pd
import pickle
import json
import logging
from datetime import datetime, timedelta
from typing import List, Dict, Tuple, Optional
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity
from sklearn.cluster import KMeans
from sklearn.decomposition import PCA
from sklearn.ensemble import RandomForestClassifier
from sklearn.model_selection import train_test_split
from sklearn.metrics import classification_report, accuracy_score
import joblib
import os
from collections import defaultdict, Counter
import re

from App import db
from models import FAQ, Feedback, DecisionLog, Historico

logger = logging.getLogger(__name__)

class SemanticEmbeddingModel:
    """Modelo de embeddings semânticos para melhor matching de FAQs"""
    
    def __init__(self, model_path="models/"):
        self.model_path = model_path
        self.vectorizer = TfidfVectorizer(
            max_features=5000,
            ngram_range=(1, 3),
            stop_words=None,  
            min_df=2,
            max_df=0.95
        )
        self.embeddings = None
        self.faq_ids = []
        self.is_trained = False
        
        os.makedirs(model_path, exist_ok=True)
    
    def preprocess_text(self, text: str) -> str:
        """Pré-processamento avançado de texto"""
        if not text:
            return ""
        
        text = text.lower().strip()
        
        text = re.sub(r'[^\w\sáàâãéèêíìîóòôõúùûç]', ' ', text)
        
        text = re.sub(r'\s+', ' ', text)
        
        return text.strip()
    
    def train(self, faqs: List[Dict]) -> bool:
        """Treina o modelo com FAQs"""
        try:
            if not faqs:
                logger.warning("Nenhuma FAQ para treinar o modelo")
                return False
            
            texts = []
            self.faq_ids = []
            
            for faq in faqs:
                combined_text = f"{faq.get('pergunta', '')} {faq.get('resposta', '')}"
                processed_text = self.preprocess_text(combined_text)
                
                if processed_text:
                    texts.append(processed_text)
                    self.faq_ids.append(faq.get('id'))
            
            if len(texts) < 2:
                logger.warning("Poucas FAQs para treinar (mínimo 2)")
                return False
            
            self.embeddings = self.vectorizer.fit_transform(texts)
            self.is_trained = True
            
            self.save_model()
            
            logger.info(f"Modelo treinado com {len(texts)} FAQs")
            return True
            
        except Exception as e:
            logger.error(f"Erro ao treinar modelo: {str(e)}")
            return False
    
    def find_similar_faqs(self, query: str, top_k: int = 5, threshold: float = 0.3) -> List[Dict]:
        """Encontra FAQs similares usando embeddings semânticos"""
        if not self.is_trained:
            return []
        
        try:
            processed_query = self.preprocess_text(query)
            if not processed_query:
                return []
            
            query_vector = self.vectorizer.transform([processed_query])
            
            similarities = cosine_similarity(query_vector, self.embeddings).flatten()
            
            top_indices = np.argsort(similarities)[::-1][:top_k]
            
            results = []
            for idx in top_indices:
                if similarities[idx] >= threshold:
                    results.append({
                        'faq_id': self.faq_ids[idx],
                        'similarity': float(similarities[idx]),
                        'rank': len(results) + 1
                    })
            
            return results
            
        except Exception as e:
            logger.error(f"Erro ao encontrar FAQs similares: {str(e)}")
            return []
    
    def save_model(self):
        """Salva o modelo treinado"""
        try:
            model_data = {
                'vectorizer': self.vectorizer,
                'embeddings': self.embeddings,
                'faq_ids': self.faq_ids,
                'is_trained': self.is_trained,
                'trained_at': datetime.now().isoformat()
            }
            
            with open(f"{self.model_path}/semantic_model.pkl", 'wb') as f:
                pickle.dump(model_data, f)
            
            logger.info("Modelo salvo com sucesso")
            
        except Exception as e:
            logger.error(f"Erro ao salvar modelo: {str(e)}")
    
    def load_model(self) -> bool:
        """Carrega modelo salvo"""
        try:
            model_file = f"{self.model_path}/semantic_model.pkl"
            if not os.path.exists(model_file):
                return False
            
            with open(model_file, 'rb') as f:
                model_data = pickle.load(f)
            
            self.vectorizer = model_data['vectorizer']
            self.embeddings = model_data['embeddings']
            self.faq_ids = model_data['faq_ids']
            self.is_trained = model_data['is_trained']
            
            logger.info("Modelo carregado com sucesso")
            return True
            
        except Exception as e:
            logger.error(f"Erro ao carregar modelo: {str(e)}")
            return False

class SentimentAnalyzer:
    """Analisador de sentimento para feedback e interações"""
    
    def __init__(self):
        self.model = None
        self.vectorizer = None
        self.is_trained = False
    
    def preprocess_feedback(self, text: str) -> str:
        """Pré-processa texto para análise de sentimento"""
        if not text:
            return ""
        
        # Normalização
        text = text.lower().strip()
        
        # Remover caracteres especiais
        text = re.sub(r'[^\w\s]', ' ', text)
        
        # Remover espaços extras
        text = re.sub(r'\s+', ' ', text)
        
        return text.strip()
    
    def train_from_feedback(self, feedback_data: List[Dict]) -> bool:
        """Treina modelo de sentimento com feedback"""
        try:
            if len(feedback_data) < 10:
                logger.warning("Poucos dados de feedback para treinar (mínimo 10)")
                return False
            
            # Preparar dados
            texts = []
            labels = []
            
            for feedback in feedback_data:
                text = self.preprocess_feedback(feedback.get('comentario', ''))
                if text:
                    texts.append(text)
                    # Mapear avaliação para sentimento
                    avaliacao = feedback.get('avaliacao', '')
                    if avaliacao == 'positiva':
                        labels.append(1)  # Positivo
                    elif avaliacao == 'negativa':
                        labels.append(0)  # Negativo
                    else:
                        labels.append(0.5)  # Neutro
            
            if len(texts) < 10:
                return False
            
            # Treinar modelo
            self.vectorizer = TfidfVectorizer(max_features=1000, ngram_range=(1, 2))
            X = self.vectorizer.fit_transform(texts)
            
            # Usar Random Forest para classificação
            self.model = RandomForestClassifier(n_estimators=100, random_state=42)
            self.model.fit(X, labels)
            
            self.is_trained = True
            logger.info(f"Modelo de sentimento treinado com {len(texts)} amostras")
            return True
            
        except Exception as e:
            logger.error(f"Erro ao treinar modelo de sentimento: {str(e)}")
            return False
    
    def analyze_sentiment(self, text: str) -> Dict:
        """Analisa sentimento de um texto"""
        if not self.is_trained or not text:
            return {'sentiment': 'neutral', 'confidence': 0.5, 'score': 0.5}
        
        try:
            processed_text = self.preprocess_feedback(text)
            if not processed_text:
                return {'sentiment': 'neutral', 'confidence': 0.5, 'score': 0.5}
            
            # Vetorizar
            X = self.vectorizer.transform([processed_text])
            
            # Predição
            prediction = self.model.predict(X)[0]
            probabilities = self.model.predict_proba(X)[0]
            
            # Determinar sentimento
            if prediction > 0.6:
                sentiment = 'positive'
            elif prediction < 0.4:
                sentiment = 'negative'
            else:
                sentiment = 'neutral'
            
            confidence = max(probabilities)
            
            return {
                'sentiment': sentiment,
                'confidence': float(confidence),
                'score': float(prediction)
            }
            
        except Exception as e:
            logger.error(f"Erro na análise de sentimento: {str(e)}")
            return {'sentiment': 'neutral', 'confidence': 0.5, 'score': 0.5}

class ContinuousLearningSystem:
    """Sistema de aprendizado contínuo baseado em feedback"""
    
    def __init__(self):
        self.learning_data = []
        self.performance_metrics = {}
    
    def collect_learning_data(self, session_id: str, user_message: str, 
                            bot_response: str, feedback: Optional[Dict] = None):
        """Coleta dados para aprendizado contínuo"""
        try:
            learning_entry = {
                'timestamp': datetime.now(),
                'session_id': session_id,
                'user_message': user_message,
                'bot_response': bot_response,
                'feedback': feedback,
                'response_time': None,  # Será calculado
                'user_satisfaction': None
            }
            
            if feedback:
                learning_entry['user_satisfaction'] = feedback.get('avaliacao')
            
            self.learning_data.append(learning_entry)
            
            # Manter apenas últimos 1000 registros
            if len(self.learning_data) > 1000:
                self.learning_data = self.learning_data[-1000:]
            
        except Exception as e:
            logger.error(f"Erro ao coletar dados de aprendizado: {str(e)}")
    
    def analyze_performance(self) -> Dict:
        """Analisa performance do sistema"""
        try:
            if not self.learning_data:
                return {}
            
            # Métricas básicas
            total_interactions = len(self.learning_data)
            positive_feedback = sum(1 for entry in self.learning_data 
                                  if entry.get('user_satisfaction') == 'positiva')
            negative_feedback = sum(1 for entry in self.learning_data 
                                  if entry.get('user_satisfaction') == 'negativa')
            
            satisfaction_rate = (positive_feedback / total_interactions * 100) if total_interactions > 0 else 0
            
            # Análise temporal (últimos 7 dias)
            week_ago = datetime.now() - timedelta(days=7)
            recent_data = [entry for entry in self.learning_data 
                          if entry['timestamp'] > week_ago]
            
            recent_satisfaction = (sum(1 for entry in recent_data 
                                    if entry.get('user_satisfaction') == 'positiva') / 
                                 len(recent_data) * 100) if recent_data else 0
            
            # Palavras mais problemáticas
            negative_messages = [entry['user_message'] for entry in self.learning_data 
                               if entry.get('user_satisfaction') == 'negativa']
            
            problem_words = self._extract_problem_words(negative_messages)
            
            metrics = {
                'total_interactions': total_interactions,
                'satisfaction_rate': round(satisfaction_rate, 2),
                'recent_satisfaction': round(recent_satisfaction, 2),
                'positive_feedback': positive_feedback,
                'negative_feedback': negative_feedback,
                'problem_words': problem_words[:10],  # Top 10
                'analysis_date': datetime.now().isoformat()
            }
            
            self.performance_metrics = metrics
            return metrics
            
        except Exception as e:
            logger.error(f"Erro na análise de performance: {str(e)}")
            return {}
    
    def _extract_problem_words(self, messages: List[str]) -> List[Tuple[str, int]]:
        """Extrai palavras mais problemáticas"""
        try:
            all_words = []
            for message in messages:
                words = re.findall(r'\b\w+\b', message.lower())
                all_words.extend(words)
            
            # Contar frequência
            word_counts = Counter(all_words)
            
            # Filtrar palavras muito comuns
            stopwords = {'o', 'a', 'de', 'da', 'do', 'e', 'em', 'na', 'no', 'para', 'com', 'que', 'não', 'não', 'mais', 'muito', 'pode', 'ser', 'ter', 'fazer', 'como', 'quando', 'onde', 'porque'}
            filtered_words = {word: count for word, count in word_counts.items() 
                            if word not in stopwords and len(word) > 3}
            
            return sorted(filtered_words.items(), key=lambda x: x[1], reverse=True)
            
        except Exception as e:
            logger.error(f"Erro ao extrair palavras problemáticas: {str(e)}")
            return []
    
    def suggest_improvements(self) -> List[Dict]:
        """Sugere melhorias baseadas na análise"""
        try:
            suggestions = []
            
            if not self.performance_metrics:
                return suggestions
            
            # Sugestões baseadas em satisfação
            if self.performance_metrics.get('satisfaction_rate', 0) < 70:
                suggestions.append({
                    'type': 'satisfaction',
                    'priority': 'high',
                    'title': 'Taxa de satisfação baixa',
                    'description': f"Taxa atual: {self.performance_metrics.get('satisfaction_rate', 0)}%. Considere revisar FAQs problemáticas.",
                    'action': 'Revisar feedback negativo e melhorar respostas'
                })
            
            # Sugestões baseadas em palavras problemáticas
            problem_words = self.performance_metrics.get('problem_words', [])
            if problem_words:
                top_problem = problem_words[0][0]
                suggestions.append({
                    'type': 'content',
                    'priority': 'medium',
                    'title': f'Palavra problemática: "{top_problem}"',
                    'description': f'"{top_problem}" aparece frequentemente em feedback negativo.',
                    'action': f'Criar FAQ específica sobre "{top_problem}" ou melhorar respostas existentes'
                })
            
            # Sugestões baseadas em tendência
            recent_satisfaction = self.performance_metrics.get('recent_satisfaction', 0)
            overall_satisfaction = self.performance_metrics.get('satisfaction_rate', 0)
            
            if recent_satisfaction < overall_satisfaction - 10:
                suggestions.append({
                    'type': 'trend',
                    'priority': 'high',
                    'title': 'Satisfação em declínio',
                    'description': 'Satisfação recente está pior que a geral.',
                    'action': 'Investigar mudanças recentes no sistema ou conteúdo'
                })
            
            return suggestions
            
        except Exception as e:
            logger.error(f"Erro ao gerar sugestões: {str(e)}")
            return []

class MLModelManager:
    """Gerenciador central dos modelos de ML"""
    
    def __init__(self):
        self.semantic_model = SemanticEmbeddingModel()
        self.sentiment_analyzer = SentimentAnalyzer()
        self.learning_system = ContinuousLearningSystem()
        self.models_loaded = False
    
    def initialize_models(self) -> bool:
        """Inicializa todos os modelos"""
        try:
            # Carregar modelo semântico
            if not self.semantic_model.load_model():
                logger.info("Modelo semântico não encontrado, será treinado na próxima execução")
            
            # Carregar dados de feedback para treinar sentimento
            self._train_sentiment_from_feedback()
            
            self.models_loaded = True
            logger.info("Modelos de ML inicializados")
            return True
            
        except Exception as e:
            logger.error(f"Erro ao inicializar modelos: {str(e)}")
            return False
    
    def _train_sentiment_from_feedback(self):
        """Treina modelo de sentimento com feedback existente"""
        try:
            # Buscar feedback do banco
            feedback_data = db.session.query(Feedback).filter(
                Feedback.comentario.isnot(None),
                Feedback.comentario != ''
            ).limit(100).all()
            
            if len(feedback_data) < 10:
                logger.info("Poucos dados de feedback para treinar sentimento")
                return
            
            # Converter para formato esperado
            feedback_list = []
            for feedback in feedback_data:
                feedback_list.append({
                    'avaliacao': feedback.avaliacao,
                    'comentario': feedback.comentario
                })
            
            # Treinar modelo
            self.sentiment_analyzer.train_from_feedback(feedback_list)
            
        except Exception as e:
            logger.error(f"Erro ao treinar sentimento: {str(e)}")
    
    def retrain_semantic_model(self) -> bool:
        """Retreina modelo semântico com FAQs atuais"""
        try:
            # Buscar todas as FAQs
            faqs = db.session.query(FAQ).all()
            
            if not faqs:
                logger.warning("Nenhuma FAQ encontrada para treinar")
                return False
            
            # Converter para formato esperado
            faq_list = []
            for faq in faqs:
                faq_list.append({
                    'id': faq.id,
                    'pergunta': faq.pergunta,
                    'resposta': faq.resposta,
                    'tags': faq.tags
                })
            
            # Treinar modelo
            success = self.semantic_model.train(faq_list)
            
            if success:
                logger.info("Modelo semântico retreinado com sucesso")
            
            return success
            
        except Exception as e:
            logger.error(f"Erro ao retreinar modelo semântico: {str(e)}")
            return False
    
    def get_semantic_suggestions(self, query: str, top_k: int = 5) -> List[Dict]:
        """Obtém sugestões semânticas para uma query"""
        if not self.models_loaded:
            return []
        
        try:
            return self.semantic_model.find_similar_faqs(query, top_k)
        except Exception as e:
            logger.error(f"Erro ao obter sugestões semânticas: {str(e)}")
            return []
    
    def analyze_user_sentiment(self, text: str) -> Dict:
        """Analisa sentimento do usuário"""
        if not self.models_loaded:
            return {'sentiment': 'neutral', 'confidence': 0.5}
        
        try:
            return self.sentiment_analyzer.analyze_sentiment(text)
        except Exception as e:
            logger.error(f"Erro na análise de sentimento: {str(e)}")
            return {'sentiment': 'neutral', 'confidence': 0.5}
    
    def collect_interaction_data(self, session_id: str, user_message: str, 
                               bot_response: str, feedback: Optional[Dict] = None):
        """Coleta dados de interação para aprendizado"""
        try:
            self.learning_system.collect_learning_data(
                session_id, user_message, bot_response, feedback
            )
        except Exception as e:
            logger.error(f"Erro ao coletar dados de interação: {str(e)}")
    
    def get_performance_analysis(self) -> Dict:
        """Obtém análise de performance"""
        try:
            return self.learning_system.analyze_performance()
        except Exception as e:
            logger.error(f"Erro na análise de performance: {str(e)}")
            return {}
    
    def get_improvement_suggestions(self) -> List[Dict]:
        """Obtém sugestões de melhoria"""
        try:
            return self.learning_system.suggest_improvements()
        except Exception as e:
            logger.error(f"Erro ao obter sugestões: {str(e)}")
            return []

# Instância global do gerenciador
ml_manager = MLModelManager()
