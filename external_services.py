# -*- coding: utf-8 -*-
"""
Integração com Serviços Externos para o Chatbot UCM
Implementa integração com calendário, email, redes sociais e outros serviços
"""

import requests
import json
import logging
from datetime import datetime, timedelta
from typing import Dict, List, Optional
import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
import os
from urllib.parse import quote

logger = logging.getLogger(__name__)

class CalendarIntegration:
    """Integração com calendário acadêmico"""
    
    def __init__(self):
        self.calendar_events = []
        self.academic_year = datetime.now().year
    
    def get_academic_calendar(self) -> List[Dict]:
        """Obtém calendário acadêmico da UCM"""
        try:
            # Simular dados do calendário acadêmico
            calendar_data = [
                {
                    'title': 'Início do Ano Letivo',
                    'date': f'{self.academic_year}-09-01',
                    'type': 'academic',
                    'description': 'Início das aulas do primeiro semestre'
                },
                {
                    'title': 'Período de Matrículas',
                    'date': f'{self.academic_year}-08-15',
                    'type': 'enrollment',
                    'description': 'Período para matrículas e rematrículas'
                },
                {
                    'title': 'Exames Finais',
                    'date': f'{self.academic_year}-12-15',
                    'type': 'exams',
                    'description': 'Início do período de exames finais'
                },
                {
                    'title': 'Férias de Verão',
                    'date': f'{self.academic_year}-12-20',
                    'type': 'holiday',
                    'description': 'Início das férias de verão'
                }
            ]
            
            return calendar_data
            
        except Exception as e:
            logger.error(f"Erro ao obter calendário: {str(e)}")
            return []
    
    def get_upcoming_events(self, days: int = 30) -> List[Dict]:
        """Obtém eventos próximos"""
        try:
            calendar = self.get_academic_calendar()
            today = datetime.now()
            upcoming = []
            
            for event in calendar:
                event_date = datetime.strptime(event['date'], '%Y-%m-%d')
                if event_date >= today and (event_date - today).days <= days:
                    upcoming.append(event)
            
            return sorted(upcoming, key=lambda x: x['date'])
            
        except Exception as e:
            logger.error(f"Erro ao obter eventos próximos: {str(e)}")
            return []
    
    def format_calendar_response(self, events: List[Dict]) -> str:
        """Formata eventos para resposta do chatbot"""
        if not events:
            return "Não há eventos próximos no calendário acadêmico."
        
        response = "📅 Calendário Acadêmico UCM:\n\n"
        
        for event in events:
            date_obj = datetime.strptime(event['date'], '%Y-%m-%d')
            formatted_date = date_obj.strftime('%d/%m/%Y')
            
            response += f"🗓️ **{event['title']}**\n"
            response += f"📅 Data: {formatted_date}\n"
            response += f"📝 {event['description']}\n\n"
        
        return response

class EmailIntegration:
    """Integração com sistema de email"""
    
    def __init__(self):
        self.smtp_server = "smtp.gmail.com"
        self.smtp_port = 587
        self.sender_email = os.getenv('UCM_EMAIL', 'info@ucm.ac.mz')
        self.sender_password = os.getenv('UCM_EMAIL_PASSWORD', '')
    
    def send_notification_email(self, to_email: str, subject: str, body: str) -> bool:
        """Envia email de notificação"""
        try:
            if not self.sender_password:
                logger.warning("Senha do email não configurada")
                return False
            
            msg = MIMEMultipart()
            msg['From'] = self.sender_email
            msg['To'] = to_email
            msg['Subject'] = subject
            
            msg.attach(MIMEText(body, 'html'))
            
            server = smtplib.SMTP(self.smtp_server, self.smtp_port)
            server.starttls()
            server.login(self.sender_email, self.sender_password)
            
            text = msg.as_string()
            server.sendmail(self.sender_email, to_email, text)
            server.quit()
            
            logger.info(f"Email enviado para {to_email}")
            return True
            
        except Exception as e:
            logger.error(f"Erro ao enviar email: {str(e)}")
            return False
    
    def send_chat_summary(self, user_email: str, chat_summary: str) -> bool:
        """Envia resumo da conversa por email"""
        try:
            subject = "Resumo da Conversa - Assistente UCM"
            
            html_body = f"""
            <html>
            <body>
                <h2>🎓 Resumo da Conversa - UCM</h2>
                <p>Olá!</p>
                <p>Aqui está o resumo da sua conversa com o assistente virtual da UCM:</p>
                
                <div style="background: #f8f9fa; padding: 15px; border-radius: 8px; margin: 20px 0;">
                    {chat_summary}
                </div>
                
                <p>Se precisar de mais informações, visite nosso site: <a href="https://www.ucm.ac.mz">www.ucm.ac.mz</a></p>
                
                <p>Atenciosamente,<br>
                Equipe UCM</p>
            </body>
            </html>
            """
            
            return self.send_notification_email(user_email, subject, html_body)
            
        except Exception as e:
            logger.error(f"Erro ao enviar resumo: {str(e)}")
            return False

class SocialMediaIntegration:
    """Integração com redes sociais"""
    
    def __init__(self):
        self.social_links = {
            'facebook': 'https://www.facebook.com/ucm.ac.mz',
            'instagram': 'https://www.instagram.com/ucm.ac.mz',
            'twitter': 'https://www.twitter.com/ucm_ac_mz',
            'linkedin': 'https://www.linkedin.com/company/ucm-ac-mz',
            'youtube': 'https://www.youtube.com/ucm'
        }
    
    def get_social_links(self) -> Dict[str, str]:
        """Obtém links das redes sociais"""
        return self.social_links
    
    def format_social_response(self) -> str:
        """Formata links para resposta do chatbot"""
        response = "🌐 Redes Sociais UCM:\n\n"
        
        social_icons = {
            'facebook': '📘',
            'instagram': '📷',
            'twitter': '🐦',
            'linkedin': '💼',
            'youtube': '📺'
        }
        
        for platform, url in self.social_links.items():
            icon = social_icons.get(platform, '🔗')
            response += f"{icon} **{platform.title()}**: {url}\n"
        
        return response


class NewsIntegration:
    """Integração com notícias da UCM"""
    
    def __init__(self):
        self.news_source = "https://www.ucm.ac.mz/noticias"
    
    def get_latest_news(self) -> List[Dict]:
        """Obtém últimas notícias da UCM"""
        try:
            news_data = [
                {
                    'title': 'UCM promove conferência sobre inovação',
                    'date': '2024-01-15',
                    'summary': 'A Universidade Católica de Moçambique promove conferência sobre inovação e tecnologia.',
                    'link': 'https://www.ucm.ac.mz/noticias/conferencia-inovacao'
                },
                {
                    'title': 'Novos cursos disponíveis para 2024',
                    'date': '2025-01-10',
                    'summary': 'A UCM anuncia novos cursos para o ano letivo de 2024.',
                    'link': 'https://www.ucm.ac.mz/noticias/novos-cursos-2024'
                },
                {
                    'title': 'Programa de bolsas de estudo',
                    'date': '2025-01-05',
                    'summary': 'Inscrições abertas para programa de bolsas de estudo.',
                    'link': 'https://www.ucm.ac.mz/noticias/bolsas-estudo'
                }
            ]
            
            return news_data
            
        except Exception as e:
            logger.error(f"Erro ao obter notícias: {str(e)}")
            return []
    
    def format_news_response(self, news_data: List[Dict]) -> str:
        """Formata notícias para resposta"""
        if not news_data:
            return "Não há notícias disponíveis no momento."
        
        response = "📰 Últimas Notícias UCM:\n\n"
        
        for news in news_data:
            date_obj = datetime.strptime(news['date'], '%Y-%m-%d')
            formatted_date = date_obj.strftime('%d/%m/%Y')
            
            response += f"📄 **{news['title']}**\n"
            response += f"📅 {formatted_date}\n"
            response += f"📝 {news['summary']}\n"
            response += f"🔗 {news['link']}\n\n"
        
        return response

class ExternalServicesManager:
    """Gerenciador central dos serviços externos"""
    
    def __init__(self):
        self.calendar = CalendarIntegration()
        self.email = EmailIntegration()
        self.social = SocialMediaIntegration()
        
        self.news = NewsIntegration()
    
    def handle_calendar_request(self, query: str) -> str:
        """Processa solicitações relacionadas ao calendário"""
        try:
            query_lower = query.lower()
            
            if 'próximos' in query_lower or 'próximo' in query_lower:
                events = self.calendar.get_upcoming_events(30)
                return self.calendar.format_calendar_response(events)
            elif 'calendário' in query_lower or 'calendario' in query_lower:
                events = self.calendar.get_academic_calendar()
                return self.calendar.format_calendar_response(events)
            else:
                return "Posso ajudar com informações sobre o calendário acadêmico. Que informações específicas você precisa?"
                
        except Exception as e:
            logger.error(f"Erro ao processar solicitação de calendário: {str(e)}")
            return "Desculpe, não consegui acessar o calendário no momento."
    
    def handle_weather_request(self, query: str) -> str:
        """Processa solicitações relacionadas ao clima"""
        try:
            weather_data = self.weather.get_weather()
            return self.weather.format_weather_response(weather_data)
            
        except Exception as e:
            logger.error(f"Erro ao processar solicitação de clima: {str(e)}")
            return "Desculpe, não consegui acessar informações do clima no momento."
    
    def handle_news_request(self, query: str) -> str:
        """Processa solicitações relacionadas a notícias"""
        try:
            news_data = self.news.get_latest_news()
            return self.news.format_news_response(news_data)
            
        except Exception as e:
            logger.error(f"Erro ao processar solicitação de notícias: {str(e)}")
            return "Desculpe, não consegui acessar as notícias no momento."
    
    def handle_social_request(self, query: str) -> str:
        """Processa solicitações relacionadas a redes sociais"""
        try:
            return self.social.format_social_response()
            
        except Exception as e:
            logger.error(f"Erro ao processar solicitação de redes sociais: {str(e)}")
            return "Desculpe, não consegui acessar as redes sociais no momento."
    
    def send_email_summary(self, user_email: str, chat_summary: str) -> bool:
        """Envia resumo da conversa por email"""
        try:
            return self.email.send_chat_summary(user_email, chat_summary)
            
        except Exception as e:
            logger.error(f"Erro ao enviar email: {str(e)}")
            return False
    
    def process_external_request(self, query: str) -> str:
        """Processa solicitações de serviços externos"""
        try:
            query_lower = query.lower()
            
            # Calendário
            if any(word in query_lower for word in ['calendário', 'calendario', 'eventos', 'datas', 'próximos']):
                return self.handle_calendar_request(query)
            
            # Clima
            elif any(word in query_lower for word in ['clima', 'tempo', 'temperatura', 'chuva']):
                return self.handle_weather_request(query)
            
            # Notícias
            elif any(word in query_lower for word in ['notícias', 'noticias', 'novidades', 'últimas']):
                return self.handle_news_request(query)
            
            # Redes sociais
            elif any(word in query_lower for word in ['facebook', 'instagram', 'twitter', 'linkedin', 'youtube', 'redes sociais']):
                return self.handle_social_request(query)
            
            # Email
            elif any(word in query_lower for word in ['email', 'enviar', 'resumo', 'conversa']):
                return "Para enviar um resumo da conversa por email, preciso do seu endereço de email. Você pode fornecer?"
            
            else:
                return "Posso ajudar com informações sobre calendário, clima, notícias e redes sociais da UCM. O que você gostaria de saber?"
                
        except Exception as e:
            logger.error(f"Erro ao processar solicitação externa: {str(e)}")
            return "Desculpe, ocorreu um erro ao processar sua solicitação."

# Instância global
external_services = ExternalServicesManager()
