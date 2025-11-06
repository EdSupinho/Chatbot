# -*- coding: utf-8 -*-


import json
import logging
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Tuple
from collections import defaultdict, Counter
import re
from dataclasses import dataclass
import os

logger = logging.getLogger(__name__)

@dataclass
class LearningData:
    """Estrutura para dados de aprendizado"""
    user_query: str
    bot_response: str
    user_feedback: str  # 'positive', 'negative', 'neutral'
    feedback_details: str
    session_id: str
    timestamp: datetime
    faq_used: Optional[int] = None
    confidence_score: Optional[float] = None
    response_type: str = "faq"  # 'faq', 'gemini', 'fallback'

class ErrorPattern:
    """Padrão de erro identificado"""
    def __init__(self, pattern_type: str, description: str, frequency: int = 1):
        self.pattern_type = pattern_type
        self.description = description
        self.frequency = frequency
        self.examples = []
        self.suggested_fixes = []
    
    def add_example(self, query: str, response: str, feedback: str):
        """Adiciona exemplo do padrão de erro"""
        self.examples.append({
            'query': query,
            'response': response,
            'feedback': feedback,
            'timestamp': datetime.now().isoformat()
        })

class ContinuousLearningSystem:
    """Sistema de aprendizado contínuo"""
    
    def __init__(self, data_file: str = "learning_data.json"):
        self.data_file = data_file
        self.learning_data: List[LearningData] = []
        self.error_patterns: List[ErrorPattern] = []
        self.improvement_suggestions: List[Dict] = []
        self.performance_metrics = {
            'total_interactions': 0,
            'positive_feedback': 0,
            'negative_feedback': 0,
            'neutral_feedback': 0,
            'accuracy_rate': 0.0,
            'improvement_rate': 0.0
        }
        
        # Carregar dados existentes
        self.load_learning_data()
    
    def collect_feedback(self, user_query: str, bot_response: str, 
                        feedback: str, feedback_details: str = "",
                        session_id: str = "", faq_used: int = None,
                        confidence_score: float = None, response_type: str = "faq"):
        """Coleta feedback do usuário"""
        
        learning_data = LearningData(
            user_query=user_query,
            bot_response=bot_response,
            user_feedback=feedback,
            feedback_details=feedback_details,
            session_id=session_id,
            timestamp=datetime.now(),
            faq_used=faq_used,
            confidence_score=confidence_score,
            response_type=response_type
        )
        
        self.learning_data.append(learning_data)
        self.update_performance_metrics()
        
        # Salvar dados
        self.save_learning_data()
        
        # Analisar padrões de erro
        if feedback == "negative":
            self.analyze_error_pattern(learning_data)
        
        logger.info(f"Feedback coletado: {feedback} para query: {user_query[:50]}...")
    
    def analyze_error_pattern(self, learning_data: LearningData):
        """Analisa padrões de erro"""
        
        # Detectar tipo de erro
        error_type = self.detect_error_type(learning_data)
        
        # Verificar se já existe padrão similar
        existing_pattern = None
        for pattern in self.error_patterns:
            if pattern.pattern_type == error_type:
                existing_pattern = pattern
                break
        
        if existing_pattern:
            existing_pattern.frequency += 1
            existing_pattern.add_example(
                learning_data.user_query,
                learning_data.bot_response,
                learning_data.user_feedback
            )
        else:
            # Criar novo padrão de erro
            new_pattern = ErrorPattern(
                pattern_type=error_type,
                description=f"Erro identificado: {error_type}",
                frequency=1
            )
            new_pattern.add_example(
                learning_data.user_query,
                learning_data.bot_response,
                learning_data.user_feedback
            )
            self.error_patterns.append(new_pattern)
        
        # Gerar sugestões de melhoria
        self.generate_improvement_suggestions()
    
    def detect_error_type(self, learning_data: LearningData) -> str:
        """Detecta tipo de erro baseado no feedback"""
        
        query_lower = learning_data.user_query.lower()
        response_lower = learning_data.bot_response.lower()
        feedback_lower = learning_data.feedback_details.lower()
        
        # Padrões de erro comuns
        if "não respondeu" in feedback_lower or "não ajudou" in feedback_lower:
            return "resposta_irrelevante"
        elif "incompleta" in feedback_lower or "faltou informação" in feedback_lower:
            return "resposta_incompleta"
        elif "genérica" in feedback_lower or "vaga" in feedback_lower:
            return "resposta_generica"
        elif "erro" in feedback_lower or "incorreto" in feedback_lower:
            return "informacao_incorreta"
        elif "não entendeu" in feedback_lower or "mal interpretou" in feedback_lower:
            return "interpretacao_incorreta"
        elif "lenta" in feedback_lower or "demorou" in feedback_lower:
            return "resposta_lenta"
        else:
            return "erro_geral"
    
    def generate_improvement_suggestions(self):
        """Gera sugestões de melhoria baseadas nos padrões de erro"""
        
        suggestions = []
        
        for pattern in self.error_patterns:
            if pattern.frequency >= 3:  # Padrão recorrente
                suggestion = self.create_improvement_suggestion(pattern)
                if suggestion:
                    suggestions.append(suggestion)
        
        self.improvement_suggestions = suggestions
        self.save_improvement_suggestions()
    
    def create_improvement_suggestion(self, pattern: ErrorPattern) -> Dict:
        """Cria sugestão de melhoria para um padrão de erro"""
        
        suggestion = {
            'id': f"suggestion_{len(self.improvement_suggestions) + 1}",
            'pattern_type': pattern.pattern_type,
            'frequency': pattern.frequency,
            'description': pattern.description,
            'suggested_actions': [],
            'priority': 'high' if pattern.frequency >= 5 else 'medium',
            'created_at': datetime.now().isoformat()
        }
        
        # Sugestões específicas por tipo de erro
        if pattern.pattern_type == "resposta_irrelevante":
            suggestion['suggested_actions'] = [
                "Adicionar mais sinônimos para palavras-chave",
                "Melhorar detecção de intenção",
                "Criar FAQ específica para este tópico",
                "Ajustar pesos de score"
            ]
        elif pattern.pattern_type == "resposta_incompleta":
            suggestion['suggested_actions'] = [
                "Expandir resposta da FAQ existente",
                "Adicionar links para mais informações",
                "Criar FAQ complementar",
                "Melhorar template de resposta"
            ]
        elif pattern.pattern_type == "resposta_generica":
            suggestion['suggested_actions'] = [
                "Criar FAQ mais específica",
                "Melhorar sistema de priorização",
                "Adicionar contexto específico",
                "Usar exemplos mais detalhados"
            ]
        elif pattern.pattern_type == "informacao_incorreta":
            suggestion['suggested_actions'] = [
                "Verificar e corrigir FAQ",
                "Atualizar informações desatualizadas",
                "Validar dados com fontes oficiais",
                "Criar sistema de verificação"
            ]
        elif pattern.pattern_type == "interpretacao_incorreta":
            suggestion['suggested_actions'] = [
                "Melhorar processamento de linguagem natural",
                "Adicionar mais exemplos de treinamento",
                "Ajustar algoritmos de matching",
                "Implementar validação de contexto"
            ]
        
        return suggestion
    
    def auto_improve_system(self):
        """Melhora automaticamente o sistema baseado nos dados coletados"""
        
        improvements_made = []
        
        # 1. Melhorar sinônimos baseado em feedback
        synonym_improvements = self.analyze_synonym_gaps()
        if synonym_improvements:
            improvements_made.extend(synonym_improvements)
        
        # 2. Criar novas FAQs baseadas em padrões de erro
        new_faqs = self.generate_new_faqs()
        if new_faqs:
            improvements_made.extend(new_faqs)
        
        # 3. Ajustar pesos de score
        score_adjustments = self.analyze_score_patterns()
        if score_adjustments:
            improvements_made.extend(score_adjustments)
        
        # 4. Melhorar templates de resposta
        template_improvements = self.analyze_response_templates()
        if template_improvements:
            improvements_made.extend(template_improvements)
        
        return improvements_made
    
    def analyze_synonym_gaps(self) -> List[Dict]:
        """Analisa lacunas nos sinônimos"""
        
        improvements = []
        
        # Analisar queries que não foram bem atendidas
        failed_queries = [data for data in self.learning_data 
                         if data.user_feedback == "negative"]
        
        if len(failed_queries) < 3:
            return improvements
        
        # Extrair palavras-chave das queries que falharam
        failed_keywords = []
        for data in failed_queries:
            words = data.user_query.lower().split()
            failed_keywords.extend([w for w in words if len(w) > 3])
        
        # Encontrar palavras mais comuns que não estão nos sinônimos
        keyword_counts = Counter(failed_keywords)
        common_failed_keywords = [word for word, count in keyword_counts.items() 
                                if count >= 2]
        
        for keyword in common_failed_keywords:
            improvement = {
                'type': 'synonym_addition',
                'keyword': keyword,
                'suggestion': f"Adicionar sinônimos para '{keyword}'",
                'priority': 'medium'
            }
            improvements.append(improvement)
        
        return improvements
    
    def generate_new_faqs(self) -> List[Dict]:
        """Gera sugestões de novas FAQs baseadas em padrões de erro"""
        
        new_faqs = []
        
        # Agrupar queries similares que falharam
        failed_queries = [data for data in self.learning_data 
                      if data.user_feedback == "negative"]
        
        if len(failed_queries) < 3:
            return new_faqs
        
        # Agrupar por similaridade
        query_groups = self.group_similar_queries(failed_queries)
        
        for group in query_groups:
            if len(group) >= 2:  # Pelo menos 2 queries similares
                # Criar sugestão de nova FAQ
                representative_query = group[0].user_query
                common_themes = self.extract_common_themes(group)
                
                new_faq = {
                    'type': 'new_faq_suggestion',
                    'suggested_question': representative_query,
                    'themes': common_themes,
                    'frequency': len(group),
                    'suggestion': f"Criar FAQ para: '{representative_query}'",
                    'priority': 'high' if len(group) >= 3 else 'medium'
                }
                new_faqs.append(new_faq)
        
        return new_faqs
    
    def group_similar_queries(self, queries: List[LearningData]) -> List[List[LearningData]]:
        """Agrupa queries similares"""
        
        groups = []
        used_queries = set()
        
        for i, query1 in enumerate(queries):
            if i in used_queries:
                continue
            
            group = [query1]
            used_queries.add(i)
            
            for j, query2 in enumerate(queries[i+1:], i+1):
                if j in used_queries:
                    continue
                
                # Calcular similaridade simples
                similarity = self.calculate_similarity(
                    query1.user_query, query2.user_query
                )
                
                if similarity > 0.6:  # 60% de similaridade
                    group.append(query2)
                    used_queries.add(j)
            
            if len(group) > 1:
                groups.append(group)
        
        return groups
    
    def calculate_similarity(self, query1: str, query2: str) -> float:
        """Calcula similaridade entre duas queries"""
        
        words1 = set(query1.lower().split())
        words2 = set(query2.lower().split())
        
        if not words1 or not words2:
            return 0.0
        
        intersection = len(words1 & words2)
        union = len(words1 | words2)
        
        return intersection / union if union > 0 else 0.0
    
    def extract_common_themes(self, queries: List[LearningData]) -> List[str]:
        """Extrai temas comuns de um grupo de queries"""
        
        all_words = []
        for query in queries:
            words = query.user_query.lower().split()
            all_words.extend([w for w in words if len(w) > 3])
        
        word_counts = Counter(all_words)
        common_themes = [word for word, count in word_counts.items() 
                        if count >= len(queries) * 0.5]
        
        return common_themes
    
    def analyze_score_patterns(self) -> List[Dict]:
        """Analisa padrões de score para ajustes"""
        
        improvements = []
        
        # Analisar correlação entre score e feedback
        high_score_negative = [data for data in self.learning_data 
                             if data.confidence_score and data.confidence_score > 80 
                             and data.user_feedback == "negative"]
        
        if len(high_score_negative) >= 3:
            improvement = {
                'type': 'score_adjustment',
                'description': 'Ajustar pesos de score - muitos falsos positivos',
                'suggestion': 'Reduzir peso de palavras-chave ou ajustar limiares',
                'priority': 'high',
                'affected_queries': len(high_score_negative)
            }
            improvements.append(improvement)
        
        return improvements
    
    def analyze_response_templates(self) -> List[Dict]:
        """Analisa templates de resposta para melhorias"""
        
        improvements = []
        
        # Analisar respostas que receberam feedback negativo
        negative_responses = [data for data in self.learning_data 
                            if data.user_feedback == "negative"]
        
        if len(negative_responses) < 3:
            return improvements
        
        # Identificar padrões comuns em respostas negativas
        common_issues = self.identify_response_issues(negative_responses)
        
        for issue in common_issues:
            improvement = {
                'type': 'template_improvement',
                'issue': issue,
                'suggestion': f"Melhorar template para: {issue}",
                'priority': 'medium'
            }
            improvements.append(improvement)
        
        return improvements
    
    def identify_response_issues(self, negative_responses: List[LearningData]) -> List[str]:
        """Identifica problemas comuns nas respostas"""
        
        issues = []
        
        # Verificar se respostas são muito genéricas
        generic_responses = [data for data in negative_responses 
                           if "contacte" in data.bot_response.lower() 
                           and "telefone" in data.bot_response.lower()]
        
        if len(generic_responses) >= 2:
            issues.append("Respostas muito genéricas")
        
        # Verificar se respostas são muito curtas
        short_responses = [data for data in negative_responses 
                          if len(data.bot_response.split()) < 20]
        
        if len(short_responses) >= 2:
            issues.append("Respostas muito curtas")
        
        # Verificar se respostas não são específicas
        vague_responses = [data for data in negative_responses 
                          if "geral" in data.bot_response.lower() 
                          or "normalmente" in data.bot_response.lower()]
        
        if len(vague_responses) >= 2:
            issues.append("Respostas vagas")
        
        return issues
    
    def update_performance_metrics(self):
        """Atualiza métricas de performance"""
        
        total = len(self.learning_data)
        if total == 0:
            return
        
        positive = len([d for d in self.learning_data if d.user_feedback == "positive"])
        negative = len([d for d in self.learning_data if d.user_feedback == "negative"])
        neutral = len([d for d in self.learning_data if d.user_feedback == "neutral"])
        
        self.performance_metrics = {
            'total_interactions': total,
            'positive_feedback': positive,
            'negative_feedback': negative,
            'neutral_feedback': neutral,
            'accuracy_rate': (positive / total) * 100 if total > 0 else 0,
            'improvement_rate': self.calculate_improvement_rate()
        }
    
    def calculate_improvement_rate(self) -> float:
        """Calcula taxa de melhoria ao longo do tempo"""
        
        if len(self.learning_data) < 10:
            return 0.0
        
        # Dividir dados em períodos
        recent_data = self.learning_data[-10:]  # Últimos 10
        older_data = self.learning_data[:-10]   # Anteriores
        
        if not older_data:
            return 0.0
        
        # Calcular taxa de feedback positivo
        recent_positive = len([d for d in recent_data if d.user_feedback == "positive"])
        older_positive = len([d for d in older_data if d.user_feedback == "positive"])
        
        recent_rate = (recent_positive / len(recent_data)) * 100
        older_rate = (older_positive / len(older_data)) * 100
        
        return recent_rate - older_rate
    
    def get_learning_report(self) -> Dict:
        """Gera relatório de aprendizado"""
        
        return {
            'performance_metrics': self.performance_metrics,
            'error_patterns': [
                {
                    'type': pattern.pattern_type,
                    'frequency': pattern.frequency,
                    'description': pattern.description,
                    'examples_count': len(pattern.examples)
                }
                for pattern in self.error_patterns
            ],
            'improvement_suggestions': self.improvement_suggestions,
            'recent_improvements': self.get_recent_improvements(),
            'learning_status': self.get_learning_status()
        }
    
    def get_recent_improvements(self) -> List[Dict]:
        """Obtém melhorias recentes implementadas"""
        
        # Simular melhorias baseadas nos dados
        improvements = []
        
        if self.performance_metrics['accuracy_rate'] > 80:
            improvements.append({
                'type': 'accuracy_improvement',
                'description': 'Taxa de precisão alta detectada',
                'status': 'success'
            })
        
        if len(self.error_patterns) > 0:
            improvements.append({
                'type': 'error_pattern_detection',
                'description': f'{len(self.error_patterns)} padrões de erro identificados',
                'status': 'in_progress'
            })
        
        return improvements
    
    def get_learning_status(self) -> str:
        """Obtém status do aprendizado"""
        
        accuracy = self.performance_metrics['accuracy_rate']
        
        if accuracy >= 90:
            return "excellent"
        elif accuracy >= 80:
            return "good"
        elif accuracy >= 70:
            return "fair"
        else:
            return "needs_improvement"
    
    def save_learning_data(self):
        """Salva dados de aprendizado"""
        
        data = {
            'learning_data': [
                {
                    'user_query': d.user_query,
                    'bot_response': d.bot_response,
                    'user_feedback': d.user_feedback,
                    'feedback_details': d.feedback_details,
                    'session_id': d.session_id,
                    'timestamp': d.timestamp.isoformat(),
                    'faq_used': d.faq_used,
                    'confidence_score': d.confidence_score,
                    'response_type': d.response_type
                }
                for d in self.learning_data
            ],
            'error_patterns': [
                {
                    'pattern_type': p.pattern_type,
                    'description': p.description,
                    'frequency': p.frequency,
                    'examples': p.examples
                }
                for p in self.error_patterns
            ],
            'improvement_suggestions': self.improvement_suggestions,
            'performance_metrics': self.performance_metrics
        }
        
        with open(self.data_file, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
    
    def load_learning_data(self):
        """Carrega dados de aprendizado"""
        
        if not os.path.exists(self.data_file):
            return
        
        try:
            with open(self.data_file, 'r', encoding='utf-8') as f:
                data = json.load(f)
            
            # Carregar dados de aprendizado
            self.learning_data = []
            for item in data.get('learning_data', []):
                learning_data = LearningData(
                    user_query=item['user_query'],
                    bot_response=item['bot_response'],
                    user_feedback=item['user_feedback'],
                    feedback_details=item['feedback_details'],
                    session_id=item['session_id'],
                    timestamp=datetime.fromisoformat(item['timestamp']),
                    faq_used=item.get('faq_used'),
                    confidence_score=item.get('confidence_score'),
                    response_type=item.get('response_type', 'faq')
                )
                self.learning_data.append(learning_data)
            
            # Carregar padrões de erro
            self.error_patterns = []
            for item in data.get('error_patterns', []):
                pattern = ErrorPattern(
                    pattern_type=item['pattern_type'],
                    description=item['description'],
                    frequency=item['frequency']
                )
                pattern.examples = item.get('examples', [])
                self.error_patterns.append(pattern)
            
            # Carregar sugestões de melhoria
            self.improvement_suggestions = data.get('improvement_suggestions', [])
            
            # Carregar métricas de performance
            self.performance_metrics = data.get('performance_metrics', self.performance_metrics)
            
        except Exception as e:
            logger.error(f"Erro ao carregar dados de aprendizado: {str(e)}")
    
    def save_improvement_suggestions(self):
        """Salva sugestões de melhoria"""
        
        suggestions_file = "improvement_suggestions.json"
        with open(suggestions_file, 'w', encoding='utf-8') as f:
            json.dump(self.improvement_suggestions, f, ensure_ascii=False, indent=2)

# Instância global do sistema de aprendizado
learning_system = ContinuousLearningSystem()
