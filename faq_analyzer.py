# -*- coding: utf-8 -*-
"""
Analisador de Base de Dados de FAQs
Detecta FAQs repetidas, similares e problemas de qualidade
"""

import json
import logging
from datetime import datetime
from typing import Dict, List, Tuple, Set
from collections import defaultdict, Counter
import re
from difflib import SequenceMatcher
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity
import numpy as np
from tag_standardizer import tag_standardizer

logger = logging.getLogger(__name__)

class FAQAnalyzer:
    """Analisador de base de dados de FAQs"""
    
    def __init__(self):
        self.duplicates = []
        self.similar_faqs = []
        self.quality_issues = []
        self.analysis_report = {}
        
    def analyze_database(self, faqs: List[Dict]) -> Dict:
        """Analisa a base de dados de FAQs"""
        
        logger.info(f"Iniciando análise de {len(faqs)} FAQs")
        
        # 1. Detectar duplicatas exatas
        exact_duplicates = self.find_exact_duplicates(faqs)
        
        # 2. Detectar FAQs similares
        similar_pairs = self.find_similar_faqs(faqs)
        
        # 3. Analisar qualidade
        quality_issues = self.analyze_quality(faqs)
        
        # 4. Análise de tags
        tag_analysis = self.analyze_tags(faqs)
        
        # 5. Estatísticas gerais
        stats = self.generate_statistics(faqs)
        
        # 6. Sugestões de melhoria
        suggestions = self.generate_suggestions(faqs, exact_duplicates, similar_pairs, quality_issues, tag_analysis)
        
        self.analysis_report = {
            'timestamp': datetime.now().isoformat(),
            'total_faqs': len(faqs),
            'exact_duplicates': exact_duplicates,
            'similar_faqs': similar_pairs,
            'quality_issues': quality_issues,
            'tag_analysis': tag_analysis,
            'statistics': stats,
            'suggestions': suggestions,
            'summary': self.generate_summary(exact_duplicates, similar_pairs, quality_issues, tag_analysis)
        }
        
        return self.analysis_report
    
    def find_exact_duplicates(self, faqs: List[Dict]) -> List[Dict]:
        """Encontra FAQs duplicadas exatas"""
        
        duplicates = []
        seen_questions = {}
        seen_answers = {}
        
        for i, faq in enumerate(faqs):
            question = faq.get('pergunta', '').strip().lower()
            answer = faq.get('resposta', '').strip().lower()
            
            # Verificar duplicatas por pergunta
            if question in seen_questions:
                duplicates.append({
                    'type': 'duplicate_question',
                    'faq_id': faq.get('id'),
                    'duplicate_of': seen_questions[question],
                    'question': faq.get('pergunta'),
                    'answer': faq.get('resposta'),
                    'similarity': 100.0
                })
            else:
                seen_questions[question] = faq.get('id')
            
            # Verificar duplicatas por resposta
            if answer in seen_answers:
                duplicates.append({
                    'type': 'duplicate_answer',
                    'faq_id': faq.get('id'),
                    'duplicate_of': seen_answers[answer],
                    'question': faq.get('pergunta'),
                    'answer': faq.get('resposta'),
                    'similarity': 100.0
                })
            else:
                seen_answers[answer] = faq.get('id')
        
        return duplicates
    
    def find_similar_faqs(self, faqs: List[Dict], threshold: float = 0.8) -> List[Dict]:
        """Encontra FAQs similares usando TF-IDF e similaridade de cosseno"""
        
        similar_pairs = []
        
        if len(faqs) < 2:
            return similar_pairs
        
        # Preparar textos para análise
        questions = [faq.get('pergunta', '') for faq in faqs]
        answers = [faq.get('resposta', '') for faq in faqs]
        
        # Análise de similaridade de perguntas
        question_similarities = self.calculate_similarities(questions)
        
        # Análise de similaridade de respostas
        answer_similarities = self.calculate_similarities(answers)
        
        # Encontrar pares similares
        for i in range(len(faqs)):
            for j in range(i + 1, len(faqs)):
                question_sim = question_similarities[i][j]
                answer_sim = answer_similarities[i][j]
                
                # Considerar similar se pergunta OU resposta for similar
                if question_sim >= threshold or answer_sim >= threshold:
                    similar_pairs.append({
                        'faq1_id': faqs[i].get('id'),
                        'faq2_id': faqs[j].get('id'),
                        'faq1_question': faqs[i].get('pergunta'),
                        'faq2_question': faqs[j].get('pergunta'),
                        'faq1_answer': faqs[i].get('resposta'),
                        'faq2_answer': faqs[j].get('resposta'),
                        'question_similarity': question_sim,
                        'answer_similarity': answer_sim,
                        'overall_similarity': max(question_sim, answer_sim)
                    })
        
        # Ordenar por similaridade
        similar_pairs.sort(key=lambda x: x['overall_similarity'], reverse=True)
        
        return similar_pairs
    
    def calculate_similarities(self, texts: List[str]) -> np.ndarray:
        """Calcula similaridades entre textos usando TF-IDF"""
        
        if len(texts) < 2:
            return np.array([])
        
        # Limpar e preparar textos
        cleaned_texts = [self.clean_text(text) for text in texts]
        
        # Criar vetorizador TF-IDF
        vectorizer = TfidfVectorizer(
            lowercase=True,
            stop_words=None,  # Usar stop words em português seria melhor
            ngram_range=(1, 2),
            max_features=1000
        )
        
        try:
            # Vetorizar textos
            tfidf_matrix = vectorizer.fit_transform(cleaned_texts)
            
            # Calcular similaridade de cosseno
            similarity_matrix = cosine_similarity(tfidf_matrix)
            
            return similarity_matrix
        except Exception as e:
            logger.error(f"Erro ao calcular similaridades: {str(e)}")
            return np.zeros((len(texts), len(texts)))
    
    def clean_text(self, text: str) -> str:
        """Limpa texto para análise"""
        
        if not text:
            return ""
        
        # Converter para minúsculas
        text = text.lower()
        
        # Remover caracteres especiais
        text = re.sub(r'[^\w\s]', ' ', text)
        
        # Remover espaços extras
        text = re.sub(r'\s+', ' ', text)
        
        return text.strip()
    
    def analyze_quality(self, faqs: List[Dict]) -> List[Dict]:
        """Analisa problemas de qualidade nas FAQs"""
        
        quality_issues = []
        
        for faq in faqs:
            issues = []
            
            if not faq.get('pergunta', '').strip():
                issues.append({
                    'type': 'empty_question',
                    'severity': 'high',
                    'description': 'Pergunta está vazia'
                })
            
            if not faq.get('resposta', '').strip():
                issues.append({
                    'type': 'empty_answer',
                    'severity': 'high',
                    'description': 'Resposta está vazia'
                })
            
            question = faq.get('pergunta', '')
            if len(question.strip()) < 10:
                issues.append({
                    'type': 'short_question',
                    'severity': 'medium',
                    'description': 'Pergunta muito curta (menos de 10 caracteres)'
                })
            
            answer = faq.get('resposta', '')
            if len(answer.strip()) < 20:
                issues.append({
                    'type': 'short_answer',
                    'severity': 'medium',
                    'description': 'Resposta muito curta (menos de 20 caracteres)'
                })
            
            if len(question.strip()) > 500:
                issues.append({
                    'type': 'long_question',
                    'severity': 'low',
                    'description': 'Pergunta muito longa (mais de 500 caracteres)'
                })
            
            if len(answer.strip()) > 2000:
                issues.append({
                    'type': 'long_answer',
                    'severity': 'low',
                    'description': 'Resposta muito longa (mais de 2000 caracteres)'
                })
            
            special_chars = len(re.findall(r'[^\w\s]', question))
            if special_chars > len(question) * 0.3:
                issues.append({
                    'type': 'excessive_special_chars',
                    'severity': 'medium',
                    'description': 'Muitos caracteres especiais na pergunta'
                })
            
            if not faq.get('tags', '').strip():
                issues.append({
                    'type': 'no_tags',
                    'severity': 'low',
                    'description': 'FAQ não possui tags'
                })
            
            tags = faq.get('tags', '').split(',')
            if len([tag.strip() for tag in tags if tag.strip()]) < 2:
                issues.append({
                    'type': 'few_tags',
                    'severity': 'low',
                    'description': 'FAQ possui poucas tags'
                })
            
            if issues:
                quality_issues.append({
                    'faq_id': faq.get('id'),
                    'question': faq.get('pergunta'),
                    'answer': faq.get('resposta'),
                    'issues': issues,
                    'total_issues': len(issues),
                    'severity_score': sum(1 if issue['severity'] == 'high' else 0.5 if issue['severity'] == 'medium' else 0.2 for issue in issues)
                })
        
        quality_issues.sort(key=lambda x: x['severity_score'], reverse=True)
        
        return quality_issues
    
    def analyze_tags(self, faqs: List[Dict]) -> Dict:
        """Analisa tags da base de dados"""
        
        logger.info("Iniciando análise de tags")
        
        tag_analysis = tag_standardizer.analyze_tags(faqs)
        
        return tag_analysis
    
    def generate_statistics(self, faqs: List[Dict]) -> Dict:
        """Gera estatísticas da base de dados"""
        
        if not faqs:
            return {}
        
        total_faqs = len(faqs)
        
        question_lengths = [len(faq.get('pergunta', '')) for faq in faqs]
        answer_lengths = [len(faq.get('resposta', '')) for faq in faqs]
        
        all_tags = []
        for faq in faqs:
            tags = faq.get('tags', '').split(',')
            all_tags.extend([tag.strip() for tag in tags if tag.strip()])
        
        tag_counts = Counter(all_tags)
        
        # Análise de palavras-chave
        all_questions = ' '.join([faq.get('pergunta', '') for faq in faqs])
        all_answers = ' '.join([faq.get('resposta', '') for faq in faqs])
        
        # Palavras mais comuns
        question_words = self.extract_words(all_questions)
        answer_words = self.extract_words(all_answers)
        
        return {
            'total_faqs': total_faqs,
            'question_length': {
                'min': min(question_lengths) if question_lengths else 0,
                'max': max(question_lengths) if question_lengths else 0,
                'avg': sum(question_lengths) / len(question_lengths) if question_lengths else 0
            },
            'answer_length': {
                'min': min(answer_lengths) if answer_lengths else 0,
                'max': max(answer_lengths) if answer_lengths else 0,
                'avg': sum(answer_lengths) / len(answer_lengths) if answer_lengths else 0
            },
            'tags': {
                'total_unique': len(tag_counts),
                'most_common': tag_counts.most_common(10),
                'avg_per_faq': len(all_tags) / total_faqs if total_faqs > 0 else 0
            },
            'keywords': {
                'question_words': Counter(question_words).most_common(20),
                'answer_words': Counter(answer_words).most_common(20)
            }
        }
    
    def extract_words(self, text: str) -> List[str]:
        """Extrai palavras de um texto"""
        
        if not text:
            return []
        
        text = self.clean_text(text)
        
        words = text.split()
        
        words = [word for word in words if len(word) > 2]
        
        return words
    
    def generate_suggestions(self, faqs: List[Dict], duplicates: List[Dict], 
                           similar_pairs: List[Dict], quality_issues: List[Dict], 
                           tag_analysis: Dict = None) -> List[Dict]:
        """Gera sugestões de melhoria"""
        
        suggestions = []
        
        if duplicates:
            suggestions.append({
                'type': 'remove_duplicates',
                'priority': 'high',
                'title': 'Remover FAQs Duplicadas',
                'description': f'Encontradas {len(duplicates)} FAQs duplicadas',
                'action': 'Revisar e remover duplicatas',
                'affected_count': len(duplicates)
            })
        
        if similar_pairs:
            suggestions.append({
                'type': 'merge_similar',
                'priority': 'medium',
                'title': 'Consolidar FAQs Similares',
                'description': f'Encontrados {len(similar_pairs)} pares de FAQs similares',
                'action': 'Revisar e consolidar FAQs similares',
                'affected_count': len(similar_pairs)
            })
        
        high_severity_issues = [issue for issue in quality_issues if issue['severity_score'] >= 1]
        if high_severity_issues:
            suggestions.append({
                'type': 'fix_quality_issues',
                'priority': 'high',
                'title': 'Corrigir Problemas de Qualidade',
                'description': f'Encontrados {len(high_severity_issues)} FAQs com problemas graves',
                'action': 'Corrigir FAQs com problemas de qualidade',
                'affected_count': len(high_severity_issues)
            })
        
        # Sugestões de tags
        if tag_analysis:
            tag_suggestions = tag_analysis.get('suggestions', [])
            suggestions.extend(tag_suggestions)
        
        # Sugestões gerais
        suggestions.append({
            'type': 'improve_tags',
            'priority': 'low',
            'title': 'Melhorar Sistema de Tags',
            'description': 'Padronizar e melhorar tags das FAQs',
            'action': 'Revisar e padronizar tags',
            'affected_count': len(faqs)
        })
        
        return suggestions
    
    def generate_summary(self, duplicates: List[Dict], similar_pairs: List[Dict], 
                        quality_issues: List[Dict], tag_analysis: Dict = None) -> Dict:
        """Gera resumo da análise"""
        
        total_issues = len(duplicates) + len(similar_pairs) + len(quality_issues)
        
        # Adicionar problemas de tags
        tag_issues = 0
        if tag_analysis:
            tag_issues = len(tag_analysis.get('similar_groups', [])) + len(tag_analysis.get('duplicate_tags', []))
            total_issues += tag_issues
        
        return {
            'total_issues_found': total_issues,
            'duplicates_count': len(duplicates),
            'similar_pairs_count': len(similar_pairs),
            'quality_issues_count': len(quality_issues),
            'tag_issues_count': tag_issues,
            'health_score': self.calculate_health_score(duplicates, similar_pairs, quality_issues, tag_analysis),
            'recommendations': self.get_top_recommendations(duplicates, similar_pairs, quality_issues, tag_analysis)
        }
    
    def calculate_health_score(self, duplicates: List[Dict], similar_pairs: List[Dict], 
                             quality_issues: List[Dict], tag_analysis: Dict = None) -> float:
        """Calcula score de saúde da base de dados"""
        
        total_faqs = len(duplicates) + len(similar_pairs) + len(quality_issues)
        if total_faqs == 0:
            return 100.0
        
        # Penalizar por duplicatas (peso alto)
        duplicate_penalty = len(duplicates) * 10
        
        # Penalizar por similares (peso médio)
        similar_penalty = len(similar_pairs) * 5
        
        # Penalizar por problemas de qualidade (peso baixo)
        quality_penalty = len(quality_issues) * 2
        
        # Penalizar por problemas de tags (peso baixo)
        tag_penalty = 0
        if tag_analysis:
            tag_penalty = (len(tag_analysis.get('similar_groups', [])) + 
                          len(tag_analysis.get('duplicate_tags', []))) * 1
        
        total_penalty = duplicate_penalty + similar_penalty + quality_penalty + tag_penalty
        
        # Calcular score (0-100)
        health_score = max(0, 100 - total_penalty)
        
        return round(health_score, 1)
    
    def get_top_recommendations(self, duplicates: List[Dict], similar_pairs: List[Dict], 
                              quality_issues: List[Dict], tag_analysis: Dict = None) -> List[str]:
        """Obtém principais recomendações"""
        
        recommendations = []
        
        if duplicates:
            recommendations.append("🔴 URGENTE: Remover FAQs duplicadas")
        
        if similar_pairs:
            recommendations.append("🟡 IMPORTANTE: Consolidar FAQs similares")
        
        if quality_issues:
            recommendations.append("🟠 ATENÇÃO: Corrigir problemas de qualidade")
        
        if tag_analysis:
            similar_groups = tag_analysis.get('similar_groups', [])
            duplicate_tags = tag_analysis.get('duplicate_tags', [])
            
            if similar_groups:
                recommendations.append("🟡 IMPORTANTE: Padronizar tags similares")
            
            if duplicate_tags:
                recommendations.append("🟠 ATENÇÃO: Remover tags duplicadas")
        
        if not duplicates and not similar_pairs and not quality_issues and not (tag_analysis and (tag_analysis.get('similar_groups') or tag_analysis.get('duplicate_tags'))):
            recommendations.append("✅ Base de dados está em bom estado!")
        
        return recommendations
    
    def export_analysis_report(self, filename: str = None) -> str:
        """Exporta relatório de análise"""
        
        if not filename:
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            filename = f"faq_analysis_report_{timestamp}.json"
        
        with open(filename, 'w', encoding='utf-8') as f:
            json.dump(self.analysis_report, f, ensure_ascii=False, indent=2)
        
        logger.info(f"Relatório exportado para: {filename}")
        return filename
    
    def get_analysis_summary(self) -> str:
        """Obtém resumo textual da análise"""
        
        if not self.analysis_report:
            return "Nenhuma análise realizada ainda."
        
        summary = self.analysis_report.get('summary', {})
        
        return f"""
📊 RELATÓRIO DE ANÁLISE DA BASE DE DADOS

📈 Estatísticas Gerais:
• Total de FAQs: {self.analysis_report.get('total_faqs', 0)}
• Score de Saúde: {summary.get('health_score', 0)}/100

🔍 Problemas Encontrados:
• Duplicatas: {summary.get('duplicates_count', 0)}
• FAQs Similares: {summary.get('similar_pairs_count', 0)}
• Problemas de Qualidade: {summary.get('quality_issues_count', 0)}

💡 Recomendações:
{chr(10).join(f"• {rec}" for rec in summary.get('recommendations', []))}

⏰ Análise realizada em: {self.analysis_report.get('timestamp', 'N/A')}
        """.strip()

# Instância global do analisador
faq_analyzer = FAQAnalyzer()
