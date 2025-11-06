import json
from tag_standardizer import tag_standardizer

def create_sample_faqs_with_tags():
    """Cria FAQs de exemplo com tags para teste"""
    
    sample_faqs = [
        {
            'id': 1,
            'pergunta': 'Como fazer matrícula na UCM?',
            'resposta': 'Para fazer matrícula na UCM, você deve...',
            'tags': 'matrícula,processo,admissão'
        },
        {
            'id': 2,
            'pergunta': 'Como me matricular na UCM?',
            'resposta': 'Para se matricular na UCM, você deve...',
            'tags': 'matricula,processo,admissao'
        },
        {
            'id': 3,
            'pergunta': 'Qual o valor das propinas?',
            'resposta': 'Os valores das propinas variam conforme o curso...',
            'tags': 'propinas,valores,pagamento'
        },
        {
            'id': 4,
            'pergunta': 'Quanto custa estudar na UCM?',
            'resposta': 'Os custos de estudar na UCM variam conforme o curso...',
            'tags': 'propinas,valores,custos'
        },
        {
            'id': 5,
            'pergunta': 'Onde fica a UCM?',
            'resposta': 'A UCM está localizada em...',
            'tags': 'localização,endereço'
        },
        {
            'id': 6,
            'pergunta': 'Endereço da UCM',
            'resposta': 'O endereço da UCM é...',
            'tags': 'localizacao,enderco'
        },
        {
            'id': 7,
            'pergunta': 'Como acessar o portal?',
            'resposta': 'Para acessar o portal...',
            'tags': 'portal,acesso'
        },
        {
            'id': 8,
            'pergunta': 'Como acessar o portal do estudante?',
            'resposta': 'Para acessar o portal do estudante...',
            'tags': 'portal,acesso,estudante'
        },
        {
            'id': 9,
            'pergunta': 'Horário de funcionamento',
            'resposta': 'O horário de funcionamento é...',
            'tags': 'horario,funcionamento'
        },
        {
            'id': 10,
            'pergunta': 'Horários de atendimento',
            'resposta': 'Os horários de atendimento são...',
            'tags': 'horarios,atendimento'
        }
    ]
    
    return sample_faqs

def test_tag_standardizer():
    """Testa o sistema de padronização de tags"""
    
    print("🧪 TESTANDO SISTEMA DE PADRONIZAÇÃO DE TAGS")
    print("=" * 60)
    
    # Criar FAQs de exemplo
    sample_faqs = create_sample_faqs_with_tags()
    print(f"📊 Criadas {len(sample_faqs)} FAQs com tags de exemplo")
    
    # Executar análise de tags
    print("\n🔍 Executando análise de tags...")
    tag_analysis = tag_standardizer.analyze_tags(sample_faqs)
    
    # Mostrar resultados da análise
    print("\n📈 RESULTADOS DA ANÁLISE DE TAGS:")
    print("-" * 60)
    
    # Estatísticas gerais
    print(f"📊 Total de tags: {tag_analysis.get('total_tags', 0)}")
    print(f"📊 Tags únicas: {tag_analysis.get('unique_tags', 0)}")
    
    # Grupos similares
    similar_groups = tag_analysis.get('similar_groups', [])
    print(f"\n🟡 Grupos de tags similares encontrados: {len(similar_groups)}")
    for i, group in enumerate(similar_groups, 1):
        print(f"   Grupo {i}:")
        print(f"     Tags: {', '.join(group['tags'])}")
        print(f"     Sugestão: {group['suggested_standard']}")
        print(f"     Similaridade: {group['similarity_score']:.1%}")
        print(f"     Frequência: {group['frequency']}")
    
    # Tags duplicadas
    duplicate_tags = tag_analysis.get('duplicate_tags', [])
    print(f"\n🔴 Tags duplicadas encontradas: {len(duplicate_tags)}")
    for dup in duplicate_tags:
        print(f"   • '{dup['tag']}' - {dup['count']} ocorrências ({dup['frequency']:.1%})")
    
    # Padrões
    patterns = tag_analysis.get('patterns', {})
    if patterns:
        print(f"\n📈 Padrões de tags:")
        print(f"   • Comprimento médio: {patterns.get('length_stats', {}).get('avg', 0):.1f} caracteres")
        print(f"   • Palavras únicas: {patterns.get('unique_words', 0)}")
        print(f"   • Total de palavras: {patterns.get('total_words', 0)}")
        
        # Palavras mais comuns
        common_words = patterns.get('most_common_words', [])
        if common_words:
            print(f"   • Palavras mais comuns: {', '.join([word for word, count in common_words[:5]])}")
    
    # Sugestões
    suggestions = tag_analysis.get('suggestions', [])
    print(f"\n💡 Sugestões de padronização: {len(suggestions)}")
    for suggestion in suggestions:
        print(f"   • {suggestion['title']} ({suggestion['priority']})")
        print(f"     {suggestion['description']}")
        print(f"     Ação: {suggestion['action']}")
    
    # Plano de padronização
    plan = tag_analysis.get('standardization_plan', {})
    if plan:
        print(f"\n📋 PLANO DE PADRONIZAÇÃO:")
        print(f"   • Fases: {len(plan.get('phases', []))}")
        print(f"   • Tags a modificar: {plan.get('estimated_impact', {}).get('tags_to_modify', 0)}")
        print(f"   • Duplicatas a remover: {plan.get('estimated_impact', {}).get('duplicates_to_remove', 0)}")
        print(f"   • Grupos a consolidar: {plan.get('estimated_impact', {}).get('similar_groups_to_merge', 0)}")
    
    # Executar padronização (simulação)
    print(f"\n🔄 Executando padronização de tags...")
    standardization_result = tag_standardizer.standardize_tags(sample_faqs, apply_changes=False)
    
    # Mostrar mapeamento
    mapping = standardization_result.get('standardization_map', {})
    if mapping:
        print(f"\n🗺️ MAPEAMENTO DE PADRONIZAÇÃO:")
        for old_tag, new_tag in mapping.items():
            if old_tag != new_tag:
                print(f"   • '{old_tag}' → '{new_tag}'")
    
    # Mostrar resumo
    summary = standardization_result.get('summary', '')
    if summary:
        print(f"\n📝 RESUMO DA PADRONIZAÇÃO:")
        print(summary)
    
    # Exportar relatório
    print(f"\n📄 Exportando relatório de análise...")
    try:
        # Simular exportação
        report_data = {
            'analysis': tag_analysis,
            'standardization': standardization_result,
            'timestamp': '2025-10-20T02:45:00'
        }
        
        filename = f"tag_analysis_report_{len(sample_faqs)}_faqs.json"
        with open(filename, 'w', encoding='utf-8') as f:
            json.dump(report_data, f, ensure_ascii=False, indent=2)
        
        print(f"   ✅ Relatório salvo em: {filename}")
    except Exception as e:
        print(f"   ❌ Erro ao exportar: {str(e)}")
    
    print(f"\n🎉 TESTE CONCLUÍDO!")
    print(f"💡 O sistema detectou {len(similar_groups)} grupos similares e {len(duplicate_tags)} duplicatas.")
    print(f"📊 Redução estimada: {len(duplicate_tags) + sum(len(group['tags']) - 1 for group in similar_groups)} tags")

if __name__ == "__main__":
    test_tag_standardizer()
