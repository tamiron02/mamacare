# backend/api/models.py

from django.db import models
from django.utils import timezone
import uuid

class Mother(models.Model):
    """Track individual mothers using the chatbot"""
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    session_count = models.IntegerField(default=0)
    first_visit = models.DateTimeField(auto_now_add=True)
    last_visit = models.DateTimeField(auto_now=True)
    preferred_language = models.CharField(max_length=2, choices=[('en', 'English'), ('sw', 'Swahili')], default='en')
    total_messages_sent = models.IntegerField(default=0)
    
    class Meta:
        verbose_name_plural = "Mothers"
        ordering = ['-last_visit']
    
    def __str__(self):
        return f"Mother {str(self.id)[:8]} - {self.session_count} sessions"


class ChatSession(models.Model):
    """Track individual chat sessions"""
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    mother = models.ForeignKey(Mother, on_delete=models.CASCADE, related_name='sessions')
    started_at = models.DateTimeField(auto_now_add=True)
    ended_at = models.DateTimeField(null=True, blank=True)
    language = models.CharField(max_length=2, choices=[('en', 'English'), ('sw', 'Swahili')])
    message_count = models.IntegerField(default=0)
    is_active = models.BooleanField(default=True)
    
    # Session analytics
    duration_minutes = models.FloatField(null=True, blank=True)
    sentiment_score = models.FloatField(null=True, blank=True, help_text="Overall sentiment: -1 (negative) to 1 (positive)")
    
    class Meta:
        ordering = ['-started_at']
    
    def __str__(self):
        return f"Session {str(self.id)[:8]} - {self.started_at.strftime('%Y-%m-%d %H:%M')}"
    
    def calculate_duration(self):
        """Calculate session duration in minutes"""
        if self.ended_at:
            duration = (self.ended_at - self.started_at).total_seconds() / 60
            self.duration_minutes = round(duration, 2)
            self.save()
            return self.duration_minutes
        return None


class Intent(models.Model):
    """Predefined intents that mothers might have"""
    INTENT_CHOICES = [
        ('emotional_support', 'Emotional Support'),
        ('postpartum_depression', 'Postpartum Depression'),
        ('anxiety', 'Anxiety'),
        ('sleep_issues', 'Sleep Issues'),
        ('breastfeeding', 'Breastfeeding Concerns'),
        ('baby_care', 'Baby Care Questions'),
        ('relationship', 'Relationship Issues'),
        ('self_care', 'Self Care'),
        ('physical_recovery', 'Physical Recovery'),
        ('mental_health_resources', 'Mental Health Resources'),
        ('emergency', 'Emergency/Crisis'),
        ('general_info', 'General Information'),
        ('other', 'Other'),
    ]
    
    name = models.CharField(max_length=50, choices=INTENT_CHOICES, unique=True)
    description = models.TextField(blank=True)
    total_occurrences = models.IntegerField(default=0)
    
    class Meta:
        ordering = ['-total_occurrences']
    
    def __str__(self):
        return f"{self.get_name_display()} ({self.total_occurrences})"


class Message(models.Model):
    """Track individual messages in conversations"""
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    session = models.ForeignKey(ChatSession, on_delete=models.CASCADE, related_name='messages')
    role = models.CharField(max_length=10, choices=[('user', 'User'), ('assistant', 'Assistant')])
    content = models.TextField()
    timestamp = models.DateTimeField(auto_now_add=True)
    
    # Analytics
    detected_intents = models.ManyToManyField(Intent, blank=True, related_name='messages')
    sentiment = models.CharField(
        max_length=10, 
        choices=[('positive', 'Positive'), ('neutral', 'Neutral'), ('negative', 'Negative')],
        null=True,
        blank=True
    )
    contains_crisis_keywords = models.BooleanField(default=False)
    
    class Meta:
        ordering = ['timestamp']
    
    def __str__(self):
        preview = self.content[:50] + '...' if len(self.content) > 50 else self.content
        return f"{self.role}: {preview}"


class Analytics(models.Model):
    """Daily aggregated analytics"""
    date = models.DateField(unique=True, default=timezone.now)
    total_sessions = models.IntegerField(default=0)
    total_mothers = models.IntegerField(default=0)
    total_messages = models.IntegerField(default=0)
    avg_session_duration = models.FloatField(default=0.0)
    avg_messages_per_session = models.FloatField(default=0.0)
    
    # Language breakdown
    english_sessions = models.IntegerField(default=0)
    swahili_sessions = models.IntegerField(default=0)
    
    # Top intents
    top_intent = models.CharField(max_length=50, blank=True)
    crisis_alerts = models.IntegerField(default=0, help_text="Messages with crisis keywords")
    
    class Meta:
        verbose_name_plural = "Analytics"
        ordering = ['-date']
    
    def __str__(self):
        return f"Analytics for {self.date}"


class CrisisAlert(models.Model):
    """Track messages that indicate potential crisis"""
    message = models.ForeignKey(Message, on_delete=models.CASCADE, related_name='crisis_alerts')
    session = models.ForeignKey(ChatSession, on_delete=models.CASCADE)
    mother = models.ForeignKey(Mother, on_delete=models.CASCADE)
    detected_at = models.DateTimeField(auto_now_add=True)
    keywords_found = models.JSONField(default=list, help_text="Crisis keywords detected")
    severity = models.CharField(
        max_length=10,
        choices=[('low', 'Low'), ('medium', 'Medium'), ('high', 'High')],
        default='medium'
    )
    reviewed = models.BooleanField(default=False)
    notes = models.TextField(blank=True)
    
    class Meta:
        ordering = ['-detected_at']
    
    def __str__(self):
        return f"Crisis Alert - {self.severity} - {self.detected_at.strftime('%Y-%m-%d %H:%M')}"