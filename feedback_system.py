# -*- coding: utf-8 -*-

import json
import logging
from datetime import datetime
from typing import Dict, List, Optional
from flask import request, jsonify, session
from learning_system import learning_system

logger = logging.getLogger(__name__)

class FeedbackCollector:
    """Sistema de coleta de feedback"""
    
    def __init__(self):
        self.feedback_categories = {
            'positive': {
                'label': 'Positivo',
                'icon': '👍',
                'description': 'Resposta foi útil e correta'
            },
            'negative': {
                'label': 'Negativo', 
                'icon': '👎',
                'description': 'Resposta não foi útil ou estava incorreta'
            },
            'neutral': {
                'label': 'Neutro',
                'icon': '😐',
                'description': 'Resposta foi adequada mas poderia ser melhor'
            }
        }
        
        self.feedback_reasons = {
            'positive': [
                'Resposta foi clara e útil',
                'Informação estava correta',
                'Resolveu minha dúvida',
                'Foi específica e detalhada',
                'Me ajudou a entender o processo'
            ],
            'negative': [
                'Resposta não respondeu minha pergunta',
                'Informação estava incorreta',
                'Resposta foi muito genérica',
                'Faltou informação importante',
                'Não entendeu minha pergunta',
                'Resposta foi incompleta',
                'Informação desatualizada'
            ],
            'neutral': [
                'Resposta foi adequada',
                'Poderia ser mais específica',
                'Foi útil mas incompleta',
                'Resolveu parcialmente',
                'Está correta mas genérica'
            ]
        }
    
    def collect_feedback(self, user_query: str, bot_response: str, 
                        feedback_type: str, feedback_reason: str = "",
                        additional_comments: str = "", session_id: str = "",
                        faq_used: int = None, confidence_score: float = None,
                        response_type: str = "faq") -> Dict:
        """Coleta feedback do usuário"""
        
        try:
            if feedback_type not in self.feedback_categories:
                return {'success': False, 'error': 'Tipo de feedback inválido'}
            
            learning_system.collect_feedback(
                user_query=user_query,
                bot_response=bot_response,
                feedback=feedback_type,
                feedback_details=feedback_reason,
                session_id=session_id,
                faq_used=faq_used,
                confidence_score=confidence_score,
                response_type=response_type
            )
            
            logger.info(f"Feedback coletado: {feedback_type} para query: {user_query[:50]}...")
            
            return {
                'success': True,
                'message': 'Feedback registrado com sucesso!',
                'feedback_type': feedback_type,
                'timestamp': datetime.now().isoformat()
            }
            
        except Exception as e:
            logger.error(f"Erro ao coletar feedback: {str(e)}")
            return {'success': False, 'error': 'Erro interno do servidor'}
    
    def get_feedback_categories(self) -> Dict:
        """Obtém categorias de feedback disponíveis"""
        return self.feedback_categories
    
    def get_feedback_reasons(self, feedback_type: str) -> List[str]:
        """Obtém razões disponíveis para um tipo de feedback"""
        return self.feedback_reasons.get(feedback_type, [])
    
    def get_feedback_stats(self) -> Dict:
        """Obtém estatísticas de feedback"""
        
        report = learning_system.get_learning_report()
        
        return {
            'total_feedback': report['performance_metrics']['total_interactions'],
            'positive_feedback': report['performance_metrics']['positive_feedback'],
            'negative_feedback': report['performance_metrics']['negative_feedback'],
            'neutral_feedback': report['performance_metrics']['neutral_feedback'],
            'accuracy_rate': report['performance_metrics']['accuracy_rate'],
            'improvement_rate': report['performance_metrics']['improvement_rate'],
            'learning_status': report['learning_status'],
            'error_patterns_count': len(report['error_patterns']),
            'improvement_suggestions_count': len(report['improvement_suggestions'])
        }
    
    def get_improvement_suggestions(self) -> List[Dict]:
        """Obtém sugestões de melhoria baseadas no feedback"""
        
        report = learning_system.get_learning_report()
        return report['improvement_suggestions']
    
    def get_error_patterns(self) -> List[Dict]:
        """Obtém padrões de erro identificados"""
        
        report = learning_system.get_learning_report()
        return report['error_patterns']
    
    def auto_improve_system(self) -> List[Dict]:
        """Executa melhorias automáticas no sistema"""
        
        try:
            improvements = learning_system.auto_improve_system()
            
            logger.info(f"Melhorias automáticas executadas: {len(improvements)}")
            
            return {
                'success': True,
                'improvements_made': len(improvements),
                'improvements': improvements,
                'message': f'Sistema melhorado automaticamente com {len(improvements)} ajustes'
            }
            
        except Exception as e:
            logger.error(f"Erro ao executar melhorias automáticas: {str(e)}")
            return {
                'success': False,
                'error': 'Erro ao executar melhorias automáticas'
            }

feedback_collector = FeedbackCollector()

def collect_user_feedback():
    """Endpoint para coletar feedback do usuário"""
    
    try:
        data = request.json
        user_query = data.get('user_query', '')
        bot_response = data.get('bot_response', '')
        feedback_type = data.get('feedback_type', '')
        feedback_reason = data.get('feedback_reason', '')
        additional_comments = data.get('additional_comments', '')
        session_id = data.get('session_id', session.get('session_id', ''))
        faq_used = data.get('faq_used')
        confidence_score = data.get('confidence_score')
        response_type = data.get('response_type', 'faq')
        
        if not user_query or not bot_response or not feedback_type:
            return jsonify({'success': False, 'error': 'Dados obrigatórios não fornecidos'}), 400
        
        result = feedback_collector.collect_feedback(
            user_query=user_query,
            bot_response=bot_response,
            feedback_type=feedback_type,
            feedback_reason=feedback_reason,
            additional_comments=additional_comments,
            session_id=session_id,
            faq_used=faq_used,
            confidence_score=confidence_score,
            response_type=response_type
        )
        
        return jsonify(result)
        
    except Exception as e:
        logger.error(f"Erro no endpoint de feedback: {str(e)}")
        return jsonify({'success': False, 'error': 'Erro interno do servidor'}), 500

def get_feedback_categories():
    """Endpoint para obter categorias de feedback"""
    
    try:
        categories = feedback_collector.get_feedback_categories()
        return jsonify({'success': True, 'categories': categories})
        
    except Exception as e:
        logger.error(f"Erro ao obter categorias: {str(e)}")
        return jsonify({'success': False, 'error': 'Erro interno do servidor'}), 500

def get_feedback_reasons(feedback_type):
    """Endpoint para obter razões de feedback"""
    
    try:
        reasons = feedback_collector.get_feedback_reasons(feedback_type)
        return jsonify({'success': True, 'reasons': reasons})
        
    except Exception as e:
        logger.error(f"Erro ao obter razões: {str(e)}")
        return jsonify({'success': False, 'error': 'Erro interno do servidor'}), 500

def get_feedback_stats():
    """Endpoint para obter estatísticas de feedback"""
    
    try:
        stats = feedback_collector.get_feedback_stats()
        return jsonify({'success': True, 'stats': stats})
        
    except Exception as e:
        logger.error(f"Erro ao obter estatísticas: {str(e)}")
        return jsonify({'success': False, 'error': 'Erro interno do servidor'}), 500

def get_improvement_suggestions():
    """Endpoint para obter sugestões de melhoria"""
    
    try:
        suggestions = feedback_collector.get_improvement_suggestions()
        return jsonify({'success': True, 'suggestions': suggestions})
        
    except Exception as e:
        logger.error(f"Erro ao obter sugestões: {str(e)}")
        return jsonify({'success': False, 'error': 'Erro interno do servidor'}), 500

def get_error_patterns():
    """Endpoint para obter padrões de erro"""
    
    try:
        patterns = feedback_collector.get_error_patterns()
        return jsonify({'success': True, 'patterns': patterns})
        
    except Exception as e:
        logger.error(f"Erro ao obter padrões: {str(e)}")
        return jsonify({'success': False, 'error': 'Erro interno do servidor'}), 500

def auto_improve_system():
    """Endpoint para executar melhorias automáticas"""
    
    try:
        result = feedback_collector.auto_improve_system()
        return jsonify(result)
        
    except Exception as e:
        logger.error(f"Erro ao executar melhorias: {str(e)}")
        return jsonify({'success': False, 'error': 'Erro interno do servidor'}), 500
