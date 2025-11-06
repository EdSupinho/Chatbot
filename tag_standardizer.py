import re
import json
import logging
from typing import Dict, List, Set, Tuple
from collections import defaultdict, Counter
from difflib import SequenceMatcher
import unicodedata

logger = logging.getLogger(__name__)

class TagStandardizer:
    """Sistema de padronização de tags"""
    
    def __init__(self):
        self.tag_groups = {}
        self.standard_tags = set()
        self.similarity_threshold = 0.8
        self.stop_words = {
            'de', 'da', 'do', 'das', 'dos', 'em', 'na', 'no', 'nas', 'nos',
            'para', 'por', 'com', 'sem', 'sobre', 'entre', 'durante', 'após',
            'a', 'o', 'as', 'os', 'e', 'ou', 'mas', 'que', 'quando', 'onde',
            'como', 'porque', 'se', 'então', 'também', 'ainda', 'já', 'sempre',
            'nunca', 'muito', 'pouco', 'mais', 'menos', 'bem', 'mal', 'hoje',
            'ontem', 'amanhã', 'agora', 'depois', 'antes', 'durante'
        }
    
    def analyze_tags(self, faqs: List[Dict]) -> Dict:
        """Analisa todas as tags da base de dados"""
        
        logger.info("Iniciando análise de tags")
        
        # Extrair todas as tags
        all_tags = self.extract_all_tags(faqs)
        
        # Analisar similaridades
        similar_groups = self.find_similar_tag_groups(all_tags)
        
        # Encontrar tags duplicadas
        duplicate_tags = self.find_duplicate_tags(all_tags)
        
        # Analisar padrões
        patterns = self.analyze_tag_patterns(all_tags)
        
        # Gerar sugestões de padronização
        suggestions = self.generate_standardization_suggestions(similar_groups, duplicate_tags, patterns)
        
        analysis = {
            'total_tags': len(all_tags),
            'unique_tags': len(set(all_tags)),
            'similar_groups': similar_groups,
            'duplicate_tags': duplicate_tags,
            'patterns': patterns,
            'suggestions': suggestions,
            'standardization_plan': self.create_standardization_plan(similar_groups, duplicate_tags)
        }
        
        return analysis
    
    def extract_all_tags(self, faqs: List[Dict]) -> List[str]:
        """Extrai todas as tags da base de dados"""
        
        all_tags = []
        
        for faq in faqs:
            tags_str = faq.get('tags', '')
            if tags_str:
                # Dividir por vírgula e limpar
                tags = [tag.strip().lower() for tag in tags_str.split(',') if tag.strip()]
                all_tags.extend(tags)
        
        return all_tags
    
    def find_similar_tag_groups(self, tags: List[str]) -> List[Dict]:
        """Encontra grupos de tags similares"""
        
        unique_tags = list(set(tags))
        similar_groups = []
        processed = set()
        
        for i, tag1 in enumerate(unique_tags):
            if tag1 in processed:
                continue
            
            similar_tags = [tag1]
            processed.add(tag1)
            
            for j, tag2 in enumerate(unique_tags[i+1:], i+1):
                if tag2 in processed:
                    continue
                
                similarity = self.calculate_tag_similarity(tag1, tag2)
                
                if similarity >= self.similarity_threshold:
                    similar_tags.append(tag2)
                    processed.add(tag2)
            
            if len(similar_tags) > 1:
                similar_groups.append({
                    'group_id': f"group_{len(similar_groups) + 1}",
                    'tags': similar_tags,
                    'suggested_standard': self.suggest_standard_tag(similar_tags),
                    'similarity_score': self.calculate_group_similarity(similar_tags),
                    'frequency': sum(tags.count(tag) for tag in similar_tags)
                })
        
        # Ordenar por frequência
        similar_groups.sort(key=lambda x: x['frequency'], reverse=True)
        
        return similar_groups
    
    def calculate_tag_similarity(self, tag1: str, tag2: str) -> float:
        """Calcula similaridade entre duas tags"""
        
        # Normalizar tags
        norm1 = self.normalize_tag(tag1)
        norm2 = self.normalize_tag(tag2)
        
        # Verificar se são exatamente iguais
        if norm1 == norm2:
            return 1.0
        
        # Verificar se uma contém a outra
        if norm1 in norm2 or norm2 in norm1:
            return 0.9
        
        # Calcular similaridade de sequência
        sequence_similarity = SequenceMatcher(None, norm1, norm2).ratio()
        
        # Verificar similaridade fonética (para português)
        phonetic_similarity = self.calculate_phonetic_similarity(norm1, norm2)
        
        # Combinar similaridades
        combined_similarity = (sequence_similarity * 0.7) + (phonetic_similarity * 0.3)
        
        return combined_similarity
    
    def normalize_tag(self, tag: str) -> str:
        """Normaliza uma tag para comparação"""
        
        # Converter para minúsculas
        tag = tag.lower()
        
        # Remover acentos
        tag = unicodedata.normalize('NFD', tag)
        tag = ''.join(c for c in tag if unicodedata.category(c) != 'Mn')
        
        # Remover caracteres especiais
        tag = re.sub(r'[^\w\s]', '', tag)
        
        # Remover espaços extras
        tag = re.sub(r'\s+', ' ', tag).strip()
        
        # Remover stop words
        words = tag.split()
        words = [word for word in words if word not in self.stop_words]
        
        return ' '.join(words)
    
    def calculate_phonetic_similarity(self, tag1: str, tag2: str) -> float:
        """Calcula similaridade fonética entre tags"""
        
        # Simplificar para português
        phonetic1 = self.get_phonetic_key(tag1)
        phonetic2 = self.get_phonetic_key(tag2)
        
        return SequenceMatcher(None, phonetic1, phonetic2).ratio()
    
    def get_phonetic_key(self, tag: str) -> str:
        """Gera chave fonética para uma tag"""
        
        # Simplificar vogais
        tag = re.sub(r'[aeiou]', 'a', tag)
        
        # Simplificar consoantes similares
        tag = re.sub(r'[cç]', 'c', tag)
        tag = re.sub(r'[sz]', 's', tag)
        tag = re.sub(r'[pb]', 'p', tag)
        tag = re.sub(r'[td]', 't', tag)
        tag = re.sub(r'[kg]', 'k', tag)
        
        return tag
    
    def calculate_group_similarity(self, tags: List[str]) -> float:
        """Calcula similaridade média de um grupo de tags"""
        
        if len(tags) < 2:
            return 0.0
        
        similarities = []
        for i in range(len(tags)):
            for j in range(i + 1, len(tags)):
                similarity = self.calculate_tag_similarity(tags[i], tags[j])
                similarities.append(similarity)
        
        return sum(similarities) / len(similarities) if similarities else 0.0
    
    def suggest_standard_tag(self, tags: List[str]) -> str:
        """Sugere tag padrão para um grupo de tags similares"""
        
        if not tags:
            return ""
        
        # Ordenar por frequência e comprimento
        tag_scores = []
        for tag in tags:
            # Score baseado em comprimento (tags mais longas são melhores)
            length_score = len(tag) / 20.0
            
            # Score baseado em clareza (evitar abreviações)
            clarity_score = 1.0 if len(tag) > 3 else 0.5
            
            # Score baseado em completude (tags completas são melhores)
            completeness_score = 1.0 if not any(word in tag for word in ['abrev', 'sigla', 'etc']) else 0.7
            
            total_score = length_score + clarity_score + completeness_score
            tag_scores.append((tag, total_score))
        
        # Ordenar por score
        tag_scores.sort(key=lambda x: x[1], reverse=True)
        
        return tag_scores[0][0]
    
    def find_duplicate_tags(self, tags: List[str]) -> List[Dict]:
        """Encontra tags duplicadas exatas"""
        
        tag_counts = Counter(tags)
        duplicates = []
        
        for tag, count in tag_counts.items():
            if count > 1:
                duplicates.append({
                    'tag': tag,
                    'count': count,
                    'frequency': count / len(tags)
                })
        
        # Ordenar por frequência
        duplicates.sort(key=lambda x: x['count'], reverse=True)
        
        return duplicates
    
    def analyze_tag_patterns(self, tags: List[str]) -> Dict:
        """Analisa padrões nas tags"""
        
        # Análise de comprimento
        lengths = [len(tag) for tag in tags]
        
        # Análise de palavras-chave
        all_words = []
        for tag in tags:
            words = tag.split()
            all_words.extend(words)
        
        word_counts = Counter(all_words)
        
        # Análise de prefixos e sufixos
        prefixes = defaultdict(int)
        suffixes = defaultdict(int)
        
        for tag in tags:
            words = tag.split()
            for word in words:
                if len(word) >= 3:
                    prefixes[word[:3]] += 1
                    suffixes[word[-3:]] += 1
        
        return {
            'length_stats': {
                'min': min(lengths) if lengths else 0,
                'max': max(lengths) if lengths else 0,
                'avg': sum(lengths) / len(lengths) if lengths else 0
            },
            'most_common_words': word_counts.most_common(10),
            'common_prefixes': dict(Counter(prefixes).most_common(5)),
            'common_suffixes': dict(Counter(suffixes).most_common(5)),
            'total_words': len(all_words),
            'unique_words': len(set(all_words))
        }
    
    def generate_standardization_suggestions(self, similar_groups: List[Dict], 
                                           duplicate_tags: List[Dict], 
                                           patterns: Dict) -> List[Dict]:
        """Gera sugestões de padronização"""
        
        suggestions = []
        
        # Sugestões para grupos similares
        if similar_groups:
            suggestions.append({
                'type': 'merge_similar_tags',
                'priority': 'high',
                'title': 'Consolidar Tags Similares',
                'description': f'Encontrados {len(similar_groups)} grupos de tags similares',
                'action': 'Padronizar tags similares em uma única tag padrão',
                'affected_groups': len(similar_groups),
                'examples': [group['tags'][:3] for group in similar_groups[:3]]
            })
        
        # Sugestões para duplicatas
        if duplicate_tags:
            suggestions.append({
                'type': 'remove_duplicates',
                'priority': 'medium',
                'title': 'Remover Tags Duplicadas',
                'description': f'Encontradas {len(duplicate_tags)} tags duplicadas',
                'action': 'Remover tags duplicadas mantendo apenas uma versão',
                'affected_tags': len(duplicate_tags),
                'examples': [dup['tag'] for dup in duplicate_tags[:5]]
            })
        
        # Sugestões baseadas em padrões
        if patterns['length_stats']['avg'] < 5:
            suggestions.append({
                'type': 'expand_short_tags',
                'priority': 'low',
                'title': 'Expandir Tags Muito Curtas',
                'description': 'Muitas tags são muito curtas e podem ser pouco descritivas',
                'action': 'Expandir tags curtas para serem mais descritivas',
                'affected_tags': 'tags com menos de 5 caracteres'
            })
        
        if patterns['total_words'] > 0 and patterns['unique_words'] / patterns['total_words'] < 0.3:
            suggestions.append({
                'type': 'diversify_vocabulary',
                'priority': 'low',
                'title': 'Diversificar Vocabulário',
                'description': 'Vocabulário de tags muito limitado',
                'action': 'Usar palavras mais diversas e específicas',
                'affected_tags': 'todas as tags'
            })
        
        return suggestions
    
    def create_standardization_plan(self, similar_groups: List[Dict], 
                                   duplicate_tags: List[Dict]) -> Dict:
        """Cria plano de padronização"""
        
        plan = {
            'phases': [],
            'estimated_impact': {},
            'recommended_actions': []
        }
        
        # Fase 1: Remover duplicatas
        if duplicate_tags:
            plan['phases'].append({
                'phase': 1,
                'name': 'Remoção de Duplicatas',
                'description': 'Remover tags duplicadas exatas',
                'actions': [
                    {
                        'action': 'remove_duplicate',
                        'tag': dup['tag'],
                        'reason': f'Duplicada {dup["count"]} vezes'
                    }
                    for dup in duplicate_tags
                ]
            })
        
        # Fase 2: Consolidar similares
        if similar_groups:
            plan['phases'].append({
                'phase': 2,
                'name': 'Consolidação de Similares',
                'description': 'Padronizar tags similares',
                'actions': [
                    {
                        'action': 'merge_similar',
                        'group': group['tags'],
                        'standard': group['suggested_standard'],
                        'reason': f'Similaridade {group["similarity_score"]:.1%}'
                    }
                    for group in similar_groups
                ]
            })
        
        # Calcular impacto estimado
        total_tags = len(duplicate_tags) + sum(len(group['tags']) for group in similar_groups)
        plan['estimated_impact'] = {
            'tags_to_modify': total_tags,
            'duplicates_to_remove': len(duplicate_tags),
            'similar_groups_to_merge': len(similar_groups),
            'estimated_reduction': f"{total_tags} tags serão afetadas"
        }
        
        return plan
    
    def standardize_tags(self, faqs: List[Dict], apply_changes: bool = False) -> Dict:
        """Padroniza tags da base de dados"""
        
        logger.info("Iniciando padronização de tags")
        
        # Analisar tags
        analysis = self.analyze_tags(faqs)
        
        # Criar mapeamento de padronização
        standardization_map = self.create_standardization_map(analysis)
        
        # Aplicar padronização se solicitado
        if apply_changes:
            standardized_faqs = self.apply_standardization(faqs, standardization_map)
        else:
            standardized_faqs = faqs
        
        return {
            'analysis': analysis,
            'standardization_map': standardization_map,
            'standardized_faqs': standardized_faqs,
            'changes_applied': apply_changes,
            'summary': self.generate_standardization_summary(analysis, standardization_map)
        }
    
    def create_standardization_map(self, analysis: Dict) -> Dict:
        """Cria mapeamento de padronização"""
        
        mapping = {}
        
        # Mapear duplicatas
        for duplicate in analysis['duplicate_tags']:
            tag = duplicate['tag']
            if tag not in mapping:
                mapping[tag] = tag  # Manter a primeira ocorrência
        
        # Mapear grupos similares
        for group in analysis['similar_groups']:
            standard_tag = group['suggested_standard']
            for tag in group['tags']:
                if tag != standard_tag:
                    mapping[tag] = standard_tag
        
        return mapping
    
    def apply_standardization(self, faqs: List[Dict], mapping: Dict) -> List[Dict]:
        """Aplica padronização às FAQs"""
        
        standardized_faqs = []
        
        for faq in faqs:
            standardized_faq = faq.copy()
            tags_str = faq.get('tags', '')
            
            if tags_str:
                # Dividir tags
                tags = [tag.strip() for tag in tags_str.split(',')]
                
                # Aplicar mapeamento
                standardized_tags = []
                for tag in tags:
                    if tag in mapping:
                        standardized_tags.append(mapping[tag])
                    else:
                        standardized_tags.append(tag)
                
                # Remover duplicatas e ordenar
                standardized_tags = sorted(list(set(standardized_tags)))
                
                # Atualizar tags
                standardized_faq['tags'] = ', '.join(standardized_tags)
            
            standardized_faqs.append(standardized_faq)
        
        return standardized_faqs
    
    def generate_standardization_summary(self, analysis: Dict, mapping: Dict) -> str:
        """Gera resumo da padronização"""
        
        total_tags = analysis['total_tags']
        unique_tags = analysis['unique_tags']
        similar_groups = len(analysis['similar_groups'])
        duplicates = len(analysis['duplicate_tags'])
        mappings = len(mapping)
        
        return f"""
📊 RESUMO DA PADRONIZAÇÃO DE TAGS

📈 Estatísticas:
• Total de tags: {total_tags}
• Tags únicas: {unique_tags}
• Grupos similares: {similar_groups}
• Duplicatas: {duplicates}
• Mapeamentos: {mappings}

🎯 Ações Recomendadas:
• Consolidar {similar_groups} grupos de tags similares
• Remover {duplicates} tags duplicadas
• Aplicar {mappings} mapeamentos de padronização

📉 Redução Estimada:
• Tags antes: {total_tags}
• Tags depois: {total_tags - duplicates - sum(len(group['tags']) - 1 for group in analysis['similar_groups'])}
• Redução: {duplicates + sum(len(group['tags']) - 1 for group in analysis['similar_groups'])} tags
        """.strip()

# Instância global do padronizador
tag_standardizer = TagStandardizer()
