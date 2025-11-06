# -*- coding: utf-8 -*-
"""
Sistema de Analytics Avançado para o Chatbot UCM
Implementa métricas detalhadas, cache inteligente e análise de performance
"""

import time
import json
import logging
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Tuple
from collections import defaultdict, Counter
import numpy as np
from dataclasses import dataclass

from App import db
from models import FAQ, Feedback, DecisionLog, Historico, Sessao

logger = logging.getLogger(__name__)

@dataclass
class PerformanceMetrics:
    """Estrutura para métricas de performance"""
    total_queries: int = 0
    successful_responses: int = 0
    fallback_responses: int = 0
    average_response_time: float = 0.0
    user_satisfaction_rate: float = 0.0
    faq_hit_rate: float = 0.0
    gemini_usage_rate: float = 0.0
    cache_hit_rate: float = 0.0
    error_rate: float = 0.0
    top_queries: List[Dict] = None
    problem_areas: List[Dict] = None
    timestamp: str = ""

class IntelligentCache:
    """Sistema de cache inteligente com aprendizado"""
    
    def __init__(self, max_size: int = 1000, ttl: int = 3600):
        self.max_size = max_size
        self.ttl = ttl
        self.cache = {}
        self.access_counts = defaultdict(int)
        self.last_access = {}
        self.quality_scores = {}
        
    def _generate_key(self, query: str, context: str = "") -> str:
        """Gera chave única para cache"""
        combined = f"{query.lower().strip()}:{context}"
        return str(hash(combined))
    
    def get(self, query: str, context: str = "") -> Optional[Dict]:
        """Recupera item do cache"""
        key = self._generate_key(query, context)
        
        if key not in self.cache:
            return None
        
        # Verificar TTL
        if time.time() - self.cache[key]['timestamp'] > self.ttl:
            self._remove_item(key)
            return None
        
        # Atualizar estatísticas de acesso
        self.access_counts[key] += 1
        self.last_access[key] = time.time()
        
        return self.cache[key]['data']
    
    def set(self, query: str, response: Dict, context: str = "", quality_score: float = 0.5):
        """Armazena item no cache com score de qualidade"""
        key = self._generate_key(query, context)
        
        # Verificar se precisa remover itens
        if len(self.cache) >= self.max_size:
            self._evict_least_valuable()
        
        # Armazenar item
        self.cache[key] = {
            'data': response,
            'timestamp': time.time(),
            'quality_score': quality_score
        }
        
        self.quality_scores[key] = quality_score
        self.last_access[key] = time.time()
    
    def _remove_item(self, key: str):
        """Remove item do cache"""
        if key in self.cache:
            del self.cache[key]
        if key in self.access_counts:
            del self.access_counts[key]
        if key in self.last_access:
            del self.last_access[key]
        if key in self.quality_scores:
            del self.quality_scores[key]
    
    def _evict_least_valuable(self):
        """Remove item menos valioso do cache"""
        if not self.cache:
            return
        
        # Calcular score de valor para cada item
        item_scores = {}
        current_time = time.time()
        
        for key in self.cache:
            # Score baseado em: qualidade, frequência de acesso, recência
            quality = self.quality_scores.get(key, 0.5)
            frequency = self.access_counts.get(key, 1)
            recency = max(0, 1 - (current_time - self.last_access.get(key, current_time)) / self.ttl)
            
            # Score combinado
            value_score = (quality * 0.4 + frequency * 0.3 + recency * 0.3)
            item_scores[key] = value_score
        
        # Remover item com menor score
        if item_scores:
            least_valuable = min(item_scores.keys(), key=lambda k: item_scores[k])
            self._remove_item(least_valuable)
    
    def get_cache_stats(self) -> Dict:
        """Obtém estatísticas do cache"""
        if not self.cache:
            return {
                'size': 0,
                'hit_rate': 0.0,
                'avg_quality': 0.0,
                'most_accessed': []
            }
        
        total_accesses = sum(self.access_counts.values())
        hit_rate = total_accesses / len(self.cache) if self.cache else 0
        
        avg_quality = np.mean(list(self.quality_scores.values())) if self.quality_scores else 0
        
        # Top 5 mais acessados
        most_accessed = sorted(
            self.access_counts.items(), 
            key=lambda x: x[1], 
            reverse=True
        )[:5]
        
        return {
            'size': len(self.cache),
            'hit_rate': round(hit_rate, 3),
            'avg_quality': round(avg_quality, 3),
            'most_accessed': most_accessed
        }

class AdvancedAnalytics:
    """Sistema de analytics avançado"""
    
    def __init__(self):
        self.cache = IntelligentCache()
        self.session_analytics = defaultdict(dict)
        self.query_patterns = Counter()
        self.response_times = []
        self.error_logs = []
        
    def track_query(self, session_id: str, query: str, response_type: str, 
                   response_time: float, success: bool = True, 
                   faq_id: Optional[int] = None, fallback_used: bool = False):
        """Rastreia uma query para analytics"""
        try:
            timestamp = datetime.now()
            
            # Armazenar dados da sessão
            if session_id not in self.session_analytics:
                self.session_analytics[session_id] = {
                    'queries': [],
                    'start_time': timestamp,
                    'total_queries': 0,
                    'successful_queries': 0
                }
            
            session_data = self.session_analytics[session_id]
            session_data['queries'].append({
                'query': query,
                'response_type': response_type,
                'response_time': response_time,
                'success': success,
                'faq_id': faq_id,
                'fallback_used': fallback_used,
                'timestamp': timestamp
            })
            
            session_data['total_queries'] += 1
            if success:
                session_data['successful_queries'] += 1
            
            # Atualizar padrões de query
            self.query_patterns[query.lower()] += 1
            
            # Armazenar tempo de resposta
            self.response_times.append(response_time)
            
            # Manter apenas últimos 1000 tempos
            if len(self.response_times) > 1000:
                self.response_times = self.response_times[-1000:]
            
        except Exception as e:
            logger.error(f"Erro ao rastrear query: {str(e)}")
    
    def track_error(self, session_id: str, error_type: str, error_message: str, 
                   query: str = ""):
        """Rastreia erros para análise"""
        try:
            error_entry = {
                'session_id': session_id,
                'error_type': error_type,
                'error_message': error_message,
                'query': query,
                'timestamp': datetime.now()
            }
            
            self.error_logs.append(error_entry)
            
            # Manter apenas últimos 500 erros
            if len(self.error_logs) > 500:
                self.error_logs = self.error_logs[-500:]
            
        except Exception as e:
            logger.error(f"Erro ao rastrear erro: {str(e)}")
    
    def get_performance_metrics(self, days: int = 7) -> PerformanceMetrics:
        """Calcula métricas de performance"""
        try:
            # Filtrar dados dos últimos N dias
            cutoff_date = datetime.now() - timedelta(days=days)
            
            # Buscar dados do banco
            recent_logs = db.session.query(DecisionLog).filter(
                DecisionLog.criado_em >= cutoff_date
            ).all()
            
            recent_feedback = db.session.query(Feedback).filter(
                Feedback.criado_em >= cutoff_date
            ).all()
            
            # Calcular métricas básicas
            total_queries = len(recent_logs)
            successful_responses = sum(1 for log in recent_logs if log.decision in ['direct', 'suggest'])
            fallback_responses = sum(1 for log in recent_logs if log.decision == 'llm')
            
            # Tempo médio de resposta
            if self.response_times:
                avg_response_time = np.mean(self.response_times)
            else:
                avg_response_time = 0.0
            
            # Taxa de satisfação
            if recent_feedback:
                positive_feedback = sum(1 for f in recent_feedback if f.avaliacao == 'positiva')
                user_satisfaction_rate = (positive_feedback / len(recent_feedback)) * 100
            else:
                user_satisfaction_rate = 0.0
            
            # Taxa de hit de FAQ
            faq_hits = sum(1 for log in recent_logs if log.faq_id is not None)
            faq_hit_rate = (faq_hits / total_queries * 100) if total_queries > 0 else 0
            
            # Taxa de uso do Gemini
            gemini_usage = sum(1 for log in recent_logs if log.decision == 'llm')
            gemini_usage_rate = (gemini_usage / total_queries * 100) if total_queries > 0 else 0
            
            # Taxa de hit do cache
            cache_stats = self.cache.get_cache_stats()
            cache_hit_rate = cache_stats['hit_rate'] * 100
            
            # Taxa de erro
            error_rate = (len(self.error_logs) / total_queries * 100) if total_queries > 0 else 0
            
            # Top queries
            top_queries = self._get_top_queries(days)
            
            # Áreas problemáticas
            problem_areas = self._get_problem_areas(days)
            
            return PerformanceMetrics(
                total_queries=total_queries,
                successful_responses=successful_responses,
                fallback_responses=fallback_responses,
                average_response_time=round(avg_response_time, 3),
                user_satisfaction_rate=round(user_satisfaction_rate, 2),
                faq_hit_rate=round(faq_hit_rate, 2),
                gemini_usage_rate=round(gemini_usage_rate, 2),
                cache_hit_rate=round(cache_hit_rate, 2),
                error_rate=round(error_rate, 2),
                top_queries=top_queries,
                problem_areas=problem_areas,
                timestamp=datetime.now().isoformat()
            )
            
        except Exception as e:
            logger.error(f"Erro ao calcular métricas: {str(e)}")
            return PerformanceMetrics()
    
    def _get_top_queries(self, days: int) -> List[Dict]:
        """Obtém top queries dos últimos dias"""
        try:
            # Buscar queries mais frequentes
            query_counts = Counter()
            
            for session_data in self.session_analytics.values():
                for query_data in session_data.get('queries', []):
                    if query_data['timestamp'] >= datetime.now() - timedelta(days=days):
                        query_counts[query_data['query']] += 1
            
            # Retornar top 10
            top_queries = []
            for query, count in query_counts.most_common(10):
                top_queries.append({
                    'query': query,
                    'frequency': count,
                    'percentage': round((count / sum(query_counts.values())) * 100, 2)
                })
            
            return top_queries
            
        except Exception as e:
            logger.error(f"Erro ao obter top queries: {str(e)}")
            return []
    
    def _get_problem_areas(self, days: int) -> List[Dict]:
        """Identifica áreas problemáticas"""
        try:
            problem_areas = []
            
            # Analisar erros por tipo
            error_types = Counter()
            for error in self.error_logs:
                if error['timestamp'] >= datetime.now() - timedelta(days=days):
                    error_types[error['error_type']] += 1
            
            for error_type, count in error_types.most_common(5):
                problem_areas.append({
                    'type': error_type,
                    'count': count,
                    'severity': 'high' if count > 10 else 'medium' if count > 5 else 'low'
                })
            
            # Analisar queries com baixa satisfação
            low_satisfaction_queries = []
            for session_data in self.session_analytics.values():
                for query_data in session_data.get('queries', []):
                    if (query_data['timestamp'] >= datetime.now() - timedelta(days=days) and
                        not query_data['success']):
                        low_satisfaction_queries.append(query_data['query'])
            
            if low_satisfaction_queries:
                problem_queries = Counter(low_satisfaction_queries)
                for query, count in problem_queries.most_common(3):
                    problem_areas.append({
                        'type': 'low_satisfaction_query',
                        'query': query,
                        'count': count,
                        'severity': 'high' if count > 5 else 'medium'
                    })
            
            return problem_areas
            
        except Exception as e:
            logger.error(f"Erro ao identificar áreas problemáticas: {str(e)}")
            return []
    
    def get_session_analytics(self, session_id: str) -> Dict:
        """Obtém analytics de uma sessão específica"""
        try:
            if session_id not in self.session_analytics:
                return {}
            
            session_data = self.session_analytics[session_id]
            
            # Calcular métricas da sessão
            queries = session_data.get('queries', [])
            total_queries = len(queries)
            successful_queries = sum(1 for q in queries if q['success'])
            
            # Tempo médio de resposta na sessão
            if queries:
                avg_response_time = np.mean([q['response_time'] for q in queries])
            else:
                avg_response_time = 0
            
            # Tipos de resposta
            response_types = Counter(q['response_type'] for q in queries)
            
            return {
                'session_id': session_id,
                'start_time': session_data.get('start_time').isoformat(),
                'total_queries': total_queries,
                'successful_queries': successful_queries,
                'success_rate': round((successful_queries / total_queries * 100), 2) if total_queries > 0 else 0,
                'avg_response_time': round(avg_response_time, 3),
                'response_types': dict(response_types),
                'last_activity': queries[-1]['timestamp'].isoformat() if queries else None
            }
            
        except Exception as e:
            logger.error(f"Erro ao obter analytics da sessão: {str(e)}")
            return {}
    
    def get_cache_analytics(self) -> Dict:
        """Obtém analytics do cache"""
        try:
            cache_stats = self.cache.get_cache_stats()
            
            quality_scores = list(self.cache.quality_scores.values())
            if quality_scores:
                avg_quality = np.mean(quality_scores)
                quality_distribution = {
                    'high': sum(1 for score in quality_scores if score > 0.8),
                    'medium': sum(1 for score in quality_scores if 0.5 <= score <= 0.8),
                    'low': sum(1 for score in quality_scores if score < 0.5)
                }
            else:
                avg_quality = 0
                quality_distribution = {'high': 0, 'medium': 0, 'low': 0}
            
            return {
                'cache_stats': cache_stats,
                'avg_quality': round(avg_quality, 3),
                'quality_distribution': quality_distribution,
                'cache_efficiency': round(cache_stats['hit_rate'] * avg_quality, 3)
            }
            
        except Exception as e:
            logger.error(f"Erro ao obter analytics do cache: {str(e)}")
            return {}
    
    def generate_insights(self) -> List[Dict]:
        """Gera insights baseados nos dados coletados"""
        try:
            insights = []
            
            metrics = self.get_performance_metrics()
            
            if metrics.user_satisfaction_rate < 70:
                insights.append({
                    'type': 'performance',
                    'priority': 'high',
                    'title': 'Taxa de satisfação baixa',
                    'description': f'Taxa de satisfação atual: {metrics.user_satisfaction_rate}%',
                    'recommendation': 'Revisar respostas e melhorar base de conhecimento'
                })
            
            if metrics.error_rate > 5:
                insights.append({
                    'type': 'reliability',
                    'priority': 'high',
                    'title': 'Taxa de erro alta',
                    'description': f'Taxa de erro atual: {metrics.error_rate}%',
                    'recommendation': 'Investigar e corrigir erros frequentes'
                })
            
            if metrics.cache_hit_rate < 30:
                insights.append({
                    'type': 'efficiency',
                    'priority': 'medium',
                    'title': 'Cache pouco eficiente',
                    'description': f'Taxa de hit do cache: {metrics.cache_hit_rate}%',
                    'recommendation': 'Otimizar estratégia de cache'
                })
            
            top_queries = metrics.top_queries
            if top_queries:
                most_common = top_queries[0]
                insights.append({
                    'type': 'usage',
                    'priority': 'low',
                    'title': 'Query mais frequente',
                    'description': f'"{most_common["query"]}" é feita {most_common["frequency"]} vezes',
                    'recommendation': 'Considerar criar FAQ específica ou melhorar resposta existente'
                })
            
            return insights
            
        except Exception as e:
            logger.error(f"Erro ao gerar insights: {str(e)}")
            return []

analytics = AdvancedAnalytics()
