import logging
import json
import time
from datetime import datetime, timedelta
from typing import List, Dict, Tuple, Optional
import numpy as np
from sklearn.model_selection import cross_val_score
from sklearn.metrics import accuracy_score, precision_score, recall_score, f1_score
import joblib
import os

from App import db
from models import FAQ, Feedback, DecisionLog, Historico
from ml_models import MLModelManager
from advanced_analytics import analytics

logger = logging.getLogger(__name__)

class TrainingSystem:
    """Sistema de treinamento e otimização do chatbot"""
    
    def __init__(self):
        self.ml_manager = MLModelManager()
        self.training_data = []
        self.validation_results = {}
        self.optimization_history = []
        
    def prepare_training_data(self) -> bool:
        """Prepara dados para treinamento"""
        try:
            # Buscar FAQs
            faqs = db.session.query(FAQ).all()
            if not faqs:
                logger.warning("Nenhuma FAQ encontrada para treinamento")
                return False
            
            # Buscar feedback
            feedback_data = db.session.query(Feedback).filter(
                Feedback.comentario.isnot(None),
                Feedback.comentario != ''
            ).all()
            
            # Buscar logs de decisão
            decision_logs = db.session.query(DecisionLog).all()
            
            # Preparar dados de treinamento
            training_data = {
                'faqs': [{'id': f.id, 'pergunta': f.pergunta, 'resposta': f.resposta, 'tags': f.tags} for f in faqs],
                'feedback': [{'avaliacao': f.avaliacao, 'comentario': f.comentario} for f in feedback_data],
                'decisions': [{'decision': d.decision, 'query': d.query, 'match_score': d.match_score} for d in decision_logs]
            }
            
            self.training_data = training_data
            logger.info(f"Dados de treinamento preparados: {len(faqs)} FAQs, {len(feedback_data)} feedbacks, {len(decision_logs)} decisões")
            return True
            
        except Exception as e:
            logger.error(f"Erro ao preparar dados de treinamento: {str(e)}")
            return False
    
    def train_semantic_model(self) -> Dict:
        """Treina modelo semântico com dados atuais"""
        try:
            if not self.training_data or not self.training_data.get('faqs'):
                return {'success': False, 'message': 'Nenhum dado de FAQ disponível'}
            
            success = self.ml_manager.retrain_semantic_model()
            
            if success:
                validation_results = self.validate_semantic_model()
                
                return {
                    'success': True,
                    'message': 'Modelo semântico treinado com sucesso',
                    'validation': validation_results
                }
            else:
                return {'success': False, 'message': 'Falha ao treinar modelo semântico'}
                
        except Exception as e:
            logger.error(f"Erro ao treinar modelo semântico: {str(e)}")
            return {'success': False, 'message': f'Erro: {str(e)}'}
    
    def validate_semantic_model(self) -> Dict:
        """Valida performance do modelo semântico"""
        try:
            test_queries = [
                "Como vejo minhas notas?",
                "Onde fica a UCM?",
                "Horário de atendimento",
                "Valor das propinas",
                "Como me matricular?",
                "Como fazer matrícula na UCM?",
                "Processo de matrícula",
                "Documentos para matrícula",
                "Prazos de matrícula",
                "Como me inscrever na UCM?"
            ]
            
            results = []
            for query in test_queries:
                suggestions = self.ml_manager.get_semantic_suggestions(query, top_k=3)
                results.append({
                    'query': query,
                    'suggestions': suggestions,
                    'has_suggestions': len(suggestions) > 0
                })
            
            # Calcular métricas de validação
            total_queries = len(test_queries)
            successful_queries = sum(1 for r in results if r['has_suggestions'])
            success_rate = (successful_queries / total_queries) * 100
            
            return {
                'success_rate': round(success_rate, 2),
                'total_queries': total_queries,
                'successful_queries': successful_queries,
                'test_results': results
            }
            
        except Exception as e:
            logger.error(f"Erro na validação do modelo: {str(e)}")
            return {'success_rate': 0, 'error': str(e)}
    
    def train_sentiment_model(self) -> Dict:
        """Treina modelo de análise de sentimento"""
        try:
            if not self.training_data or not self.training_data.get('feedback'):
                return {'success': False, 'message': 'Nenhum dado de feedback disponível'}
            
            # Preparar dados de feedback
            feedback_data = self.training_data['feedback']
            
            # Treinar modelo de sentimento
            success = self.ml_manager.sentiment_analyzer.train_from_feedback(feedback_data)
            
            if success:
                # Validar modelo
                validation_results = self.validate_sentiment_model()
                
                return {
                    'success': True,
                    'message': 'Modelo de sentimento treinado com sucesso',
                    'validation': validation_results
                }
            else:
                return {'success': False, 'message': 'Falha ao treinar modelo de sentimento'}
                
        except Exception as e:
            logger.error(f"Erro ao treinar modelo de sentimento: {str(e)}")
            return {'success': False, 'message': f'Erro: {str(e)}'}
    
    def validate_sentiment_model(self) -> Dict:
        """Valida modelo de análise de sentimento"""
        try:
            # Testar com textos conhecidos
            test_texts = [
                ("Muito obrigado pela ajuda!", "positive"),
                ("A resposta não foi útil", "negative"),
                ("Preciso de mais informações", "neutral"),
                ("Excelente atendimento!", "positive"),
                ("Não consegui resolver meu problema", "negative")
            ]
            
            results = []
            correct_predictions = 0
            
            for text, expected in test_texts:
                sentiment_result = self.ml_manager.analyze_user_sentiment(text)
                predicted = sentiment_result['sentiment']
                
                # Mapear para comparação
                sentiment_map = {'positive': 'positiva', 'negative': 'negativa', 'neutral': 'neutra'}
                predicted_mapped = sentiment_map.get(predicted, 'neutral')
                
                is_correct = predicted_mapped == expected
                if is_correct:
                    correct_predictions += 1
                
                results.append({
                    'text': text,
                    'expected': expected,
                    'predicted': predicted_mapped,
                    'confidence': sentiment_result['confidence'],
                    'correct': is_correct
                })
            
            accuracy = (correct_predictions / len(test_texts)) * 100
            
            return {
                'accuracy': round(accuracy, 2),
                'total_tests': len(test_texts),
                'correct_predictions': correct_predictions,
                'test_results': results
            }
            
        except Exception as e:
            logger.error(f"Erro na validação do modelo de sentimento: {str(e)}")
            return {'accuracy': 0, 'error': str(e)}
    
    def optimize_faq_matching(self) -> Dict:
        """Otimiza algoritmo de matching de FAQs"""
        try:
            # Analisar performance atual
            metrics = analytics.get_performance_metrics()
            
            # Identificar problemas
            problems = []
            if metrics.faq_hit_rate < 60:
                problems.append({
                    'issue': 'low_faq_hit_rate',
                    'current_rate': metrics.faq_hit_rate,
                    'target_rate': 80,
                    'suggestion': 'Melhorar algoritmo de matching e expandir base de FAQs'
                })
            
            if metrics.gemini_usage_rate > 50:
                problems.append({
                    'issue': 'high_gemini_usage',
                    'current_rate': metrics.gemini_usage_rate,
                    'target_rate': 30,
                    'suggestion': 'Melhorar precisão do matching para reduzir dependência do Gemini'
                })
            
            # Gerar recomendações
            recommendations = self.generate_optimization_recommendations(metrics)
            
            return {
                'current_metrics': {
                    'faq_hit_rate': metrics.faq_hit_rate,
                    'gemini_usage_rate': metrics.gemini_usage_rate,
                    'satisfaction_rate': metrics.user_satisfaction_rate
                },
                'problems_identified': problems,
                'recommendations': recommendations
            }
            
        except Exception as e:
            logger.error(f"Erro na otimização: {str(e)}")
            return {'error': str(e)}
    
    def generate_optimization_recommendations(self, metrics) -> List[Dict]:
        """Gera recomendações de otimização"""
        recommendations = []
        
        # Recomendação baseada em taxa de hit de FAQ
        if metrics.faq_hit_rate < 70:
            recommendations.append({
                'priority': 'high',
                'category': 'matching_algorithm',
                'title': 'Melhorar Taxa de Hit de FAQ',
                'description': f'Taxa atual: {metrics.faq_hit_rate}%. Meta: 80%+',
                'actions': [
                    'Revisar e expandir base de FAQs',
                    'Melhorar algoritmo de matching semântico',
                    'Adicionar sinônimos e variações de perguntas',
                    'Treinar modelo com mais dados'
                ]
            })
        
        # Recomendação baseada em uso do Gemini
        if metrics.gemini_usage_rate > 40:
            recommendations.append({
                'priority': 'medium',
                'category': 'response_optimization',
                'title': 'Reduzir Dependência do Gemini',
                'description': f'Uso atual: {metrics.gemini_usage_rate}%. Meta: <30%',
                'actions': [
                    'Melhorar precisão do matching de FAQs',
                    'Criar templates de resposta mais específicos',
                    'Implementar cache inteligente',
                    'Otimizar limiares de matching'
                ]
            })
        
        # Recomendação baseada em satisfação
        if metrics.user_satisfaction_rate < 75:
            recommendations.append({
                'priority': 'high',
                'category': 'user_experience',
                'title': 'Melhorar Satisfação do Usuário',
                'description': f'Taxa atual: {metrics.user_satisfaction_rate}%. Meta: 85%+',
                'actions': [
                    'Analisar feedback negativo',
                    'Melhorar qualidade das respostas',
                    'Implementar sistema de aprendizado contínuo',
                    'Personalizar respostas por contexto'
                ]
            })
        
        return recommendations
    
    def run_full_training_cycle(self) -> Dict:
        """Executa ciclo completo de treinamento"""
        try:
            logger.info("Iniciando ciclo completo de treinamento")
            
            # 1. Preparar dados
            if not self.prepare_training_data():
                return {'success': False, 'message': 'Falha ao preparar dados de treinamento'}
            
            # 2. Treinar modelo semântico
            semantic_result = self.train_semantic_model()
            
            # 3. Treinar modelo de sentimento
            sentiment_result = self.train_sentiment_model()
            
            # 4. Otimizar matching
            optimization_result = self.optimize_faq_matching()
            
            # 5. Salvar histórico de treinamento
            training_record = {
                'timestamp': datetime.now().isoformat(),
                'semantic_training': semantic_result,
                'sentiment_training': sentiment_result,
                'optimization': optimization_result
            }
            
            self.optimization_history.append(training_record)
            
            # Manter apenas últimos 10 registros
            if len(self.optimization_history) > 10:
                self.optimization_history = self.optimization_history[-10:]
            
            return {
                'success': True,
                'message': 'Ciclo de treinamento concluído',
                'results': {
                    'semantic_model': semantic_result,
                    'sentiment_model': sentiment_result,
                    'optimization': optimization_result
                },
                'timestamp': datetime.now().isoformat()
            }
            
        except Exception as e:
            logger.error(f"Erro no ciclo de treinamento: {str(e)}")
            return {'success': False, 'message': f'Erro: {str(e)}'}
    
    def get_training_status(self) -> Dict:
        """Obtém status atual do sistema de treinamento"""
        try:
            # Verificar se modelos estão carregados
            models_status = {
                'semantic_model': self.ml_manager.semantic_model.is_trained,
                'sentiment_model': self.ml_manager.sentiment_analyzer.is_trained,
                'models_loaded': self.ml_manager.models_loaded
            }
            
            # Obter métricas de performance
            performance_metrics = analytics.get_performance_metrics()
            
            # Obter insights
            insights = analytics.generate_insights()
            
            # Histórico de otimização
            optimization_history = self.optimization_history[-5:] if self.optimization_history else []
            
            return {
                'models_status': models_status,
                'performance_metrics': {
                    'satisfaction_rate': performance_metrics.user_satisfaction_rate,
                    'faq_hit_rate': performance_metrics.faq_hit_rate,
                    'error_rate': performance_metrics.error_rate,
                    'cache_hit_rate': performance_metrics.cache_hit_rate
                },
                'insights': insights,
                'optimization_history': optimization_history,
                'last_training': self.optimization_history[-1]['timestamp'] if self.optimization_history else None
            }
            
        except Exception as e:
            logger.error(f"Erro ao obter status de treinamento: {str(e)}")
            return {'error': str(e)}
    
    def schedule_automatic_training(self, interval_hours: int = 24) -> bool:
        """Agenda treinamento automático"""
        try:
            # Verificar se já existe agendamento
            # Em produção, usar celery ou similar
            logger.info(f"Treinamento automático agendado para cada {interval_hours} horas")
            
            # Simular agendamento (em produção, usar task scheduler)
            return True
            
        except Exception as e:
            logger.error(f"Erro ao agendar treinamento: {str(e)}")
            return False

class DataQualityValidator:
    """Validador de qualidade dos dados"""
    
    def __init__(self):
        self.validation_rules = {
            'faq_min_length': 10,
            'faq_max_length': 1000,
            'response_min_length': 20,
            'response_max_length': 2000,
            'required_fields': ['pergunta', 'resposta']
        }
    
    def validate_faq_data(self, faq_data: Dict) -> Dict:
        """Valida dados de FAQ"""
        try:
            issues = []
            warnings = []
            
            # Verificar campos obrigatórios
            for field in self.validation_rules['required_fields']:
                if not faq_data.get(field) or not faq_data[field].strip():
                    issues.append(f"Campo obrigatório '{field}' está vazio")
            
            # Verificar comprimento da pergunta
            pergunta = faq_data.get('pergunta', '')
            if len(pergunta) < self.validation_rules['faq_min_length']:
                issues.append(f"Pergunta muito curta (mínimo {self.validation_rules['faq_min_length']} caracteres)")
            elif len(pergunta) > self.validation_rules['faq_max_length']:
                warnings.append(f"Pergunta muito longa (máximo {self.validation_rules['faq_max_length']} caracteres)")
            
            # Verificar comprimento da resposta
            resposta = faq_data.get('resposta', '')
            if len(resposta) < self.validation_rules['response_min_length']:
                issues.append(f"Resposta muito curta (mínimo {self.validation_rules['response_min_length']} caracteres)")
            elif len(resposta) > self.validation_rules['response_max_length']:
                warnings.append(f"Resposta muito longa (máximo {self.validation_rules['response_max_length']} caracteres)")
            
            # Verificar qualidade do texto
            if pergunta and pergunta.isupper():
                warnings.append("Pergunta está em maiúsculas (pode afetar matching)")
            
            if resposta and not resposta.endswith(('.', '!', '?')):
                warnings.append("Resposta não termina com pontuação")
            
            return {
                'valid': len(issues) == 0,
                'issues': issues,
                'warnings': warnings,
                'quality_score': self._calculate_quality_score(faq_data, issues, warnings)
            }
            
        except Exception as e:
            logger.error(f"Erro na validação de FAQ: {str(e)}")
            return {'valid': False, 'issues': [f'Erro de validação: {str(e)}'], 'warnings': []}
    
    def _calculate_quality_score(self, faq_data: Dict, issues: List, warnings: List) -> float:
        """Calcula score de qualidade da FAQ"""
        try:
            base_score = 100.0
            
            # Penalizar por issues
            base_score -= len(issues) * 20
            
            # Penalizar por warnings
            base_score -= len(warnings) * 5
            
            # Bonus por campos preenchidos
            if faq_data.get('tags'):
                base_score += 10
            
            # Bonus por comprimento adequado
            pergunta_len = len(faq_data.get('pergunta', ''))
            resposta_len = len(faq_data.get('resposta', ''))
            
            if 20 <= pergunta_len <= 200:
                base_score += 5
            
            if 50 <= resposta_len <= 500:
                base_score += 10
            
            return max(0, min(100, base_score))
            
        except Exception as e:
            logger.error(f"Erro ao calcular score de qualidade: {str(e)}")
            return 0.0
    
    def validate_feedback_data(self, feedback_data: Dict) -> Dict:
        """Valida dados de feedback"""
        try:
            issues = []
            warnings = []
            
            # Verificar avaliação
            avaliacao = feedback_data.get('avaliacao', '')
            if avaliacao not in ['positiva', 'negativa']:
                issues.append("Avaliação deve ser 'positiva' ou 'negativa'")
            
            # Verificar comentário
            comentario = feedback_data.get('comentario', '')
            if comentario and len(comentario) < 5:
                warnings.append("Comentário muito curto para análise")
            
            return {
                'valid': len(issues) == 0,
                'issues': issues,
                'warnings': warnings
            }
            
        except Exception as e:
            logger.error(f"Erro na validação de feedback: {str(e)}")
            return {'valid': False, 'issues': [f'Erro de validação: {str(e)}'], 'warnings': []}

# Instâncias globais
training_system = TrainingSystem()
data_validator = DataQualityValidator()
