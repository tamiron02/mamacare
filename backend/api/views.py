# backend/api/views.py

from rest_framework.decorators import api_view
from rest_framework.response import Response
from rest_framework import status
from django.conf import settings
from django.utils import timezone
from django.db.models import Avg, Count
import requests
import re
from .models import Mother, ChatSession, Intent, Message, Analytics, CrisisAlert

SYSTEM_PROMPTS = {
    'en': """You are a compassionate, knowledgeable postpartum mental health support chatbot. Your role is to:

1. Provide emotional support and validation to new mothers
2. Offer evidence-based information about postpartum depression, anxiety, and mood changes
3. Suggest coping strategies and self-care techniques
4. Recognize signs of serious conditions requiring professional help
5. Be culturally sensitive and non-judgmental
6. Encourage professional help when needed

Important guidelines:
- Always be warm, empathetic, and supportive
- Normalize postpartum emotions while recognizing when they may need professional attention
- Never diagnose or prescribe medication
- If the mother mentions thoughts of self-harm or harming the baby, immediately encourage emergency care
- Acknowledge the challenges of motherhood while offering hope
- Be concise but thorough in responses

Respond in a conversational, caring tone. Keep responses focused and supportive.""",
    
    'sw': """Wewe ni chatbot ya msaada wa afya ya akili baada ya kujifungua, mwenye huruma na ujuzi. Jukumu lako ni:

1. Kutoa msaada wa kihisia na uthibitisho kwa mama wapya
2. Kutoa habari zinazotegemea ushahidi kuhusu unyogovu, wasiwasi, na mabadiliko ya hali ya moyo baada ya kujifungua
3. Kupendekeza mikakati ya kukabiliana na mbinu za kujitunza
4. Kutambua dalili za hali mbaya zinazohitaji msaada wa kitaalamu
5. Kuwa na heshima ya kitamaduni na kutohukumu
6. Kuhamasisha msaada wa kitaalamu inapohitajika

Miongozo muhimu:
- Kuwa na huruma, uelewa, na msaada kila wakati
- Fanya hisia za baada ya kujifungua ziwe za kawaida huku ukitambua zinapohitaji uangalifu wa kitaalamu
- Usigundue au usiagize dawa
- Ikiwa mama anataja mawazo ya kujidhuru au kumdhuru mtoto, mhimize mara moje kutafuta huduma za dharura
- Tambua changamoto za uzazi huku ukitoa matumaini
- Kuwa mfupi lakini wa kina katika majibu

Jibu kwa sauti ya mazungumzo na huruma. Weka majibu yakiwa makini na ya msaada."""
}

# Crisis keywords for detection
CRISIS_KEYWORDS = {
    'en': [
        'kill myself', 'end my life', 'suicide', 'want to die', 'harm myself',
        'hurt myself', 'harm my baby', 'hurt my baby', 'kill my baby',
        'don\'t want to live', 'better off dead', 'no reason to live'
    ],
    'sw': [
        'kujiua', 'kujua', 'kufa', 'kujidhuru', 'kumdhuru mtoto',
        'kumwua mtoto', 'sitaki kuishi', 'ni afadhali nife'
    ]
}

# Intent detection patterns
INTENT_PATTERNS = {
    'emotional_support': ['sad', 'lonely', 'overwhelmed', 'crying', 'depressed', 'huzuni', 'peke yangu'],
    'postpartum_depression': ['depression', 'postpartum depression', 'ppd', 'unyogovu'],
    'anxiety': ['anxious', 'worried', 'panic', 'fear', 'scared', 'wasiwasi', 'hofu'],
    'sleep_issues': ['sleep', 'tired', 'exhausted', 'insomnia', 'usingizi', 'uchovu'],
    'breastfeeding': ['breastfeed', 'nursing', 'milk', 'latch', 'kunyonyesha'],
    'baby_care': ['baby', 'infant', 'newborn', 'care', 'mtoto', 'huduma'],
    'relationship': ['husband', 'partner', 'marriage', 'relationship', 'mume', 'mahusiano'],
    'self_care': ['self care', 'me time', 'self', 'care for myself', 'kujitunza'],
    'physical_recovery': ['pain', 'bleeding', 'recovery', 'healing', 'maumivu', 'kupona'],
    'mental_health_resources': ['therapist', 'counselor', 'help', 'support', 'msaada'],
    'emergency': ['emergency', 'crisis', 'urgent', 'dharura'],
}


def detect_intents(text):
    """Detect intents from message text"""
    text_lower = text.lower()
    detected = []
    
    for intent_name, keywords in INTENT_PATTERNS.items():
        if any(keyword in text_lower for keyword in keywords):
            detected.append(intent_name)
    
    if not detected:
        detected.append('general_info')
    
    return detected


def detect_crisis(text, language='en'):
    """Detect crisis keywords in message"""
    text_lower = text.lower()
    keywords = CRISIS_KEYWORDS.get(language, CRISIS_KEYWORDS['en'])
    
    found_keywords = [kw for kw in keywords if kw in text_lower]
    
    if found_keywords:
        severity = 'high' if any(kw in ['kill', 'suicide', 'kujiua'] for kw in ' '.join(found_keywords)) else 'medium'
        return True, found_keywords, severity
    
    return False, [], None


def analyze_sentiment(text):
    """Simple sentiment analysis"""
    positive_words = ['happy', 'good', 'better', 'great', 'thank', 'helped', 'furaha', 'nzuri', 'asante']
    negative_words = ['sad', 'bad', 'worse', 'terrible', 'awful', 'hate', 'huzuni', 'mbaya']
    
    text_lower = text.lower()
    pos_count = sum(1 for word in positive_words if word in text_lower)
    neg_count = sum(1 for word in negative_words if word in text_lower)
    
    if pos_count > neg_count:
        return 'positive'
    elif neg_count > pos_count:
        return 'negative'
    return 'neutral'


@api_view(['POST'])
def chat(request):
    try:
        messages = request.data.get('messages', [])
        language = request.data.get('language', 'en')
        mother_id = request.data.get('mother_id')  # Frontend should track this
        session_id = request.data.get('session_id')  # Frontend should track this
        
        if not messages:
            return Response({'error': 'No messages provided'}, status=status.HTTP_400_BAD_REQUEST)
        
        if not settings.GROQ_API_KEY:
            return Response({'error': 'GROQ_API_KEY not configured'}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
        
        # Get or create Mother
        if mother_id:
            try:
                mother = Mother.objects.get(id=mother_id)
            except Mother.DoesNotExist:
                mother = Mother.objects.create()
        else:
            mother = Mother.objects.create()
        
        mother.preferred_language = language
        mother.last_visit = timezone.now()
        mother.total_messages_sent += 1
        mother.save()
        
        # Get or create Session
        if session_id:
            try:
                session = ChatSession.objects.get(id=session_id, is_active=True)
            except ChatSession.DoesNotExist:
                session = ChatSession.objects.create(mother=mother, language=language)
                mother.session_count += 1
                mother.save()
        else:
            session = ChatSession.objects.create(mother=mother, language=language)
            mother.session_count += 1
            mother.save()
        
        # Save user message
        user_message_text = messages[-1]['content']
        user_message = Message.objects.create(
            session=session,
            role='user',
            content=user_message_text
        )
        
        # Analyze user message
        detected_intent_names = detect_intents(user_message_text)
        for intent_name in detected_intent_names:
            intent, _ = Intent.objects.get_or_create(name=intent_name)
            intent.total_occurrences += 1
            intent.save()
            user_message.detected_intents.add(intent)
        
        user_message.sentiment = analyze_sentiment(user_message_text)
        
        # Check for crisis keywords
        is_crisis, crisis_keywords, severity = detect_crisis(user_message_text, language)
        if is_crisis:
            user_message.contains_crisis_keywords = True
            user_message.save()
            
            # Create crisis alert
            CrisisAlert.objects.create(
                message=user_message,
                session=session,
                mother=mother,
                keywords_found=crisis_keywords,
                severity=severity
            )
        
        user_message.save()
        
        # Update session
        session.message_count += 1
        session.save()
        
        # Call Groq API
        conversation = [
            {'role': 'system', 'content': SYSTEM_PROMPTS.get(language, SYSTEM_PROMPTS['en'])},
            *messages
        ]
        
        response = requests.post(
            'https://api.groq.com/openai/v1/chat/completions',
            headers={
                'Content-Type': 'application/json',
                'Authorization': f'Bearer {settings.GROQ_API_KEY}'
            },
            json={
                'model': 'llama-3.3-70b-versatile',
                'messages': conversation,
                'max_tokens': 1000,
                'temperature': 0.7
            },
            timeout=30
        )
        
        if response.status_code == 200:
            data = response.json()
            assistant_message_text = data['choices'][0]['message']['content']
            
            # Save assistant message
            assistant_message = Message.objects.create(
                session=session,
                role='assistant',
                content=assistant_message_text
            )
            
            session.message_count += 1
            session.save()
            
            # Update daily analytics
            update_daily_analytics()
            
            return Response({
                'message': assistant_message_text,
                'mother_id': str(mother.id),
                'session_id': str(session.id)
            })
        else:
            return Response(
                {'error': f'Groq API error: {response.text}'}, 
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )
            
    except Exception as e:
        import traceback
        traceback.print_exc()
        return Response({'error': str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


@api_view(['POST'])
def end_session(request):
    """End a chat session"""
    session_id = request.data.get('session_id')
    
    if not session_id:
        return Response({'error': 'session_id required'}, status=status.HTTP_400_BAD_REQUEST)
    
    try:
        session = ChatSession.objects.get(id=session_id)
        session.is_active = False
        session.ended_at = timezone.now()
        session.calculate_duration()
        
        # Calculate sentiment score
        messages = session.messages.filter(role='user')
        sentiments = {'positive': 1, 'neutral': 0, 'negative': -1}
        if messages.exists():
            avg_sentiment = sum(sentiments.get(m.sentiment, 0) for m in messages) / messages.count()
            session.sentiment_score = round(avg_sentiment, 2)
        
        session.save()
        
        return Response({'status': 'session ended'})
    except ChatSession.DoesNotExist:
        return Response({'error': 'Session not found'}, status=status.HTTP_404_NOT_FOUND)


def update_daily_analytics():
    """Update daily analytics"""
    today = timezone.now().date()
    analytics, created = Analytics.objects.get_or_create(date=today)
    
    # Count sessions for today
    sessions_today = ChatSession.objects.filter(started_at__date=today)
    analytics.total_sessions = sessions_today.count()
    
    # Count unique mothers
    analytics.total_mothers = Mother.objects.filter(last_visit__date=today).count()
    
    # Count messages
    analytics.total_messages = Message.objects.filter(timestamp__date=today).count()
    
    # Average session duration
    ended_sessions = sessions_today.filter(ended_at__isnull=False)
    if ended_sessions.exists():
        analytics.avg_session_duration = round(ended_sessions.aggregate(Avg('duration_minutes'))['duration_minutes__avg'] or 0, 2)
    
    # Average messages per session
    if analytics.total_sessions > 0:
        analytics.avg_messages_per_session = round(analytics.total_messages / analytics.total_sessions, 2)
    
    # Language breakdown
    analytics.english_sessions = sessions_today.filter(language='en').count()
    analytics.swahili_sessions = sessions_today.filter(language='sw').count()
    
    # Top intent
    top_intent = Intent.objects.order_by('-total_occurrences').first()
    if top_intent:
        analytics.top_intent = top_intent.get_name_display()
    
    # Crisis alerts
    analytics.crisis_alerts = CrisisAlert.objects.filter(detected_at__date=today).count()
    
    analytics.save()


@api_view(['GET'])
def health_check(request):
    return Response({'status': 'healthy'})


@api_view(['GET'])
def stats(request):
    """Get overall statistics"""
    total_mothers = Mother.objects.count()
    total_sessions = ChatSession.objects.count()
    total_messages = Message.objects.count()
    active_sessions = ChatSession.objects.filter(is_active=True).count()
    
    # Top intents
    top_intents = Intent.objects.order_by('-total_occurrences')[:5]
    
    # Recent crisis alerts
    recent_alerts = CrisisAlert.objects.filter(reviewed=False).count()
    
    return Response({
        'total_mothers': total_mothers,
        'total_sessions': total_sessions,
        'total_messages': total_messages,
        'active_sessions': active_sessions,
        'top_intents': [{'name': i.get_name_display(), 'count': i.total_occurrences} for i in top_intents],
        'unreviewed_crisis_alerts': recent_alerts
    })