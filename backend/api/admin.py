# backend/api/admin.py

from django.contrib import admin
from django.utils.html import format_html
from django.db.models import Count, Avg, Sum, Q
from django.urls import path
from django.shortcuts import render
from django.utils import timezone
from datetime import timedelta
from .models import Mother, ChatSession, Intent, Message, Analytics, CrisisAlert

class CustomAdminSite(admin.AdminSite):
    site_header = "🤱 Postpartum Mental Health Chatbot"
    site_title = "Chatbot Admin Portal"
    index_title = "Welcome to the Dashboard"
    
    def get_urls(self):
        urls = super().get_urls()
        custom_urls = [
            path('dashboard/', self.admin_view(self.dashboard_view), name='custom_dashboard'),
            path('reports/', self.admin_view(self.reports_view), name='reports_page'),
        ]
        return custom_urls + urls
    
    def dashboard_view(self, request):
        """Custom dashboard with analytics"""
        # Overall stats
        total_mothers = Mother.objects.count()
        total_sessions = ChatSession.objects.count()
        total_messages = Message.objects.count()
        active_sessions = ChatSession.objects.filter(is_active=True).count()
        
        # Today's stats
        today = timezone.now().date()
        mothers_today = Mother.objects.filter(last_visit__date=today).count()
        sessions_today = ChatSession.objects.filter(started_at__date=today).count()
        messages_today = Message.objects.filter(timestamp__date=today).count()
        
        # Last 7 days stats
        week_ago = timezone.now() - timedelta(days=7)
        sessions_last_week = ChatSession.objects.filter(started_at__gte=week_ago).count()
        
        # Language distribution
        en_sessions = ChatSession.objects.filter(language='en').count()
        sw_sessions = ChatSession.objects.filter(language='sw').count()
        total_lang_sessions = en_sessions + sw_sessions
        en_percentage = (en_sessions / total_lang_sessions * 100) if total_lang_sessions > 0 else 0
        sw_percentage = (sw_sessions / total_lang_sessions * 100) if total_lang_sessions > 0 else 0
        
        # Top intents
        top_intents = Intent.objects.order_by('-total_occurrences')[:6]
        
        # Crisis alerts
        unreviewed_alerts = CrisisAlert.objects.filter(reviewed=False).count()
        high_severity_alerts = CrisisAlert.objects.filter(severity='high', reviewed=False).count()
        
        # Recent activity
        recent_sessions = ChatSession.objects.select_related('mother').order_by('-started_at')[:5]
        recent_alerts = CrisisAlert.objects.select_related('mother', 'session').order_by('-detected_at')[:5]
        
        # Average metrics
        avg_session_duration = ChatSession.objects.filter(
            duration_minutes__isnull=False
        ).aggregate(Avg('duration_minutes'))['duration_minutes__avg'] or 0
        
        avg_messages_per_session = total_messages / total_sessions if total_sessions > 0 else 0
        
        # Sentiment distribution
        positive_messages = Message.objects.filter(sentiment='positive').count()
        neutral_messages = Message.objects.filter(sentiment='neutral').count()
        negative_messages = Message.objects.filter(sentiment='negative').count()
        
        # Last 30 days analytics for chart
        thirty_days_ago = timezone.now() - timedelta(days=30)
        daily_analytics = Analytics.objects.filter(
            date__gte=thirty_days_ago.date()
        ).order_by('date')[:30]
        
        context = {
            'total_mothers': total_mothers,
            'total_sessions': total_sessions,
            'total_messages': total_messages,
            'active_sessions': active_sessions,
            'mothers_today': mothers_today,
            'sessions_today': sessions_today,
            'messages_today': messages_today,
            'sessions_last_week': sessions_last_week,
            'en_percentage': round(en_percentage, 1),
            'sw_percentage': round(sw_percentage, 1),
            'top_intents': top_intents,
            'unreviewed_alerts': unreviewed_alerts,
            'high_severity_alerts': high_severity_alerts,
            'recent_sessions': recent_sessions,
            'recent_alerts': recent_alerts,
            'avg_session_duration': round(avg_session_duration, 1),
            'avg_messages_per_session': round(avg_messages_per_session, 1),
            'positive_messages': positive_messages,
            'neutral_messages': neutral_messages,
            'negative_messages': negative_messages,
            'daily_analytics': daily_analytics,
        }
        
        return render(request, 'admin/custom_dashboard.html', context)
    
    def reports_view(self, request):
        """Reports generation page"""
        from .models import Mother, ChatSession, Message, CrisisAlert
        
        context = {
            'total_mothers': Mother.objects.count(),
            'total_sessions': ChatSession.objects.count(),
            'total_messages': Message.objects.count(),
            'crisis_alerts': CrisisAlert.objects.filter(reviewed=False).count(),
        }
        
        return render(request, 'admin/reports_page.html', context)

# Create custom admin site instance
admin_site = CustomAdminSite(name='custom_admin')


@admin.register(Mother, site=admin_site)
class MotherAdmin(admin.ModelAdmin):
    list_display = ['short_id', 'session_count', 'total_messages_sent', 'preferred_language', 'first_visit_display', 'last_visit_display', 'activity_indicator']
    list_filter = ['preferred_language', 'first_visit', 'last_visit']
    search_fields = ['id']
    readonly_fields = ['id', 'first_visit', 'last_visit', 'session_count', 'total_messages_sent']
    
    def short_id(self, obj):
        return format_html('<code>{}</code>', str(obj.id)[:8])
    short_id.short_description = 'Mother ID'
    
    def first_visit_display(self, obj):
        return obj.first_visit.strftime('%b %d, %Y %H:%M')
    first_visit_display.short_description = 'First Visit'
    first_visit_display.admin_order_field = 'first_visit'
    
    def last_visit_display(self, obj):
        time_diff = timezone.now() - obj.last_visit
        if time_diff.days == 0:
            return format_html('<span style="color: green; font-weight: bold;">Today</span>')
        elif time_diff.days == 1:
            return format_html('<span style="color: orange;">Yesterday</span>')
        else:
            return format_html('<span>{}</span>', obj.last_visit.strftime('%b %d, %Y'))
    last_visit_display.short_description = 'Last Visit'
    last_visit_display.admin_order_field = 'last_visit'
    
    def activity_indicator(self, obj):
        days_since_visit = (timezone.now() - obj.last_visit).days
        if days_since_visit == 0:
            color = 'green'
            status = 'Active'
        elif days_since_visit <= 7:
            color = 'orange'
            status = 'Recent'
        else:
            color = 'gray'
            status = 'Inactive'
        return format_html('<span style="color: {};">●</span> {}', color, status)
    activity_indicator.short_description = 'Status'
    
    fieldsets = (
        ('Mother Information', {
            'fields': ('id', 'preferred_language')
        }),
        ('Activity Statistics', {
            'fields': ('session_count', 'total_messages_sent', 'first_visit', 'last_visit'),
            'classes': ('wide',)
        }),
    )
    
    def get_queryset(self, request):
        qs = super().get_queryset(request)
        return qs.select_related()


@admin.register(ChatSession, site=admin_site)
class ChatSessionAdmin(admin.ModelAdmin):
    list_display = ['short_id', 'mother_link', 'language_badge', 'started_at_display', 'message_count', 'duration_display', 'status_badge', 'sentiment_badge']
    list_filter = ['language', 'is_active', 'started_at', 'sentiment_score']
    search_fields = ['id', 'mother__id']
    readonly_fields = ['id', 'started_at', 'ended_at', 'duration_minutes', 'message_count']
    date_hierarchy = 'started_at'
    actions = ['end_sessions', 'calculate_durations']
    
    def short_id(self, obj):
        return format_html('<code>{}</code>', str(obj.id)[:8])
    short_id.short_description = 'Session ID'
    
    def mother_link(self, obj):
        url = f'/admin/api/mother/{obj.mother.id}/change/'
        return format_html('<a href="{}" style="color: #4CAF50; font-weight: bold;">{}</a>', url, str(obj.mother.id)[:8])
    mother_link.short_description = 'Mother'
    
    def language_badge(self, obj):
        colors = {'en': '#2196F3', 'sw': '#FF9800'}
        labels = {'en': 'English', 'sw': 'Swahili'}
        return format_html(
            '<span style="background: {}; color: white; padding: 3px 10px; border-radius: 12px; font-size: 11px; font-weight: bold;">{}</span>',
            colors.get(obj.language, 'gray'),
            labels.get(obj.language, obj.language)
        )
    language_badge.short_description = 'Language'
    
    def started_at_display(self, obj):
        return obj.started_at.strftime('%b %d, %Y %H:%M')
    started_at_display.short_description = 'Started'
    started_at_display.admin_order_field = 'started_at'
    
    def duration_display(self, obj):
        if obj.duration_minutes:
            hours = int(obj.duration_minutes // 60)
            minutes = int(obj.duration_minutes % 60)
            if hours > 0:
                return f"{hours}h {minutes}m"
            return f"{minutes}m"
        return format_html('<span style="color: #4CAF50;">● Active</span>')
    duration_display.short_description = 'Duration'
    
    def status_badge(self, obj):
        if obj.is_active:
            return format_html('<span style="background: #4CAF50; color: white; padding: 3px 10px; border-radius: 12px; font-size: 11px;">ACTIVE</span>')
        return format_html('<span style="background: #9E9E9E; color: white; padding: 3px 10px; border-radius: 12px; font-size: 11px;">ENDED</span>')
    status_badge.short_description = 'Status'
    
    def sentiment_badge(self, obj):
        if obj.sentiment_score is None:
            return format_html('<span style="color: gray;">-</span>')
        
        if obj.sentiment_score > 0.3:
            color = '#4CAF50'
            emoji = '😊'
        elif obj.sentiment_score > -0.3:
            color = '#FF9800'
            emoji = '😐'
        else:
            color = '#F44336'
            emoji = '😢'
        
        return format_html(
            '<span style="color: {}; font-weight: bold;">{} {:.2f}</span>',
            color, emoji, obj.sentiment_score
        )
    sentiment_badge.short_description = 'Sentiment'
    
    def end_sessions(self, request, queryset):
        updated = 0
        for session in queryset.filter(is_active=True):
            session.is_active = False
            session.ended_at = timezone.now()
            session.calculate_duration()
            updated += 1
        self.message_user(request, f'{updated} session(s) ended successfully.')
    end_sessions.short_description = 'End selected sessions'
    
    def calculate_durations(self, request, queryset):
        updated = 0
        for session in queryset.filter(ended_at__isnull=False, duration_minutes__isnull=True):
            session.calculate_duration()
            updated += 1
        self.message_user(request, f'{updated} duration(s) calculated.')
    calculate_durations.short_description = 'Calculate durations'
    
    fieldsets = (
        ('Session Details', {
            'fields': ('id', 'mother', 'language', 'is_active')
        }),
        ('Timing Information', {
            'fields': ('started_at', 'ended_at', 'duration_minutes'),
            'classes': ('wide',)
        }),
        ('Analytics', {
            'fields': ('message_count', 'sentiment_score'),
            'classes': ('wide',)
        }),
    )


@admin.register(Intent, site=admin_site)
class IntentAdmin(admin.ModelAdmin):
    list_display = ['name_badge', 'display_name', 'total_occurrences', 'percentage_bar', 'trend_indicator']
    list_filter = ['name']
    search_fields = ['name', 'description']
    readonly_fields = ['total_occurrences']
    
    def name_badge(self, obj):
        return format_html(
            '<code style="background: #E3F2FD; padding: 3px 8px; border-radius: 4px;">{}</code>',
            obj.name
        )
    name_badge.short_description = 'Intent Code'
    
    def display_name(self, obj):
        return obj.get_name_display()
    display_name.short_description = 'Intent Name'
    
    def percentage_bar(self, obj):
        total = Intent.objects.aggregate(total=Sum('total_occurrences'))['total'] or 1
        percentage = (obj.total_occurrences / total) * 100
        width = min(int(percentage * 3), 300)  # Max 300px
        
        return format_html(
            '<div style="width:300px; background:#f0f0f0; border-radius: 4px; overflow: hidden;">'
            '<div style="width:{}px; background: linear-gradient(90deg, #4CAF50, #8BC34A); height:24px; display: flex; align-items: center; padding-left: 8px; color: white; font-weight: bold; font-size: 11px;">'
            '{:.1f}%</div></div>',
            width, percentage
        )
    percentage_bar.short_description = 'Distribution'
    
    def trend_indicator(self, obj):
        # Get occurrences from last 7 days vs previous 7 days
        week_ago = timezone.now() - timedelta(days=7)
        two_weeks_ago = timezone.now() - timedelta(days=14)
        
        recent_count = obj.messages.filter(timestamp__gte=week_ago).count()
        previous_count = obj.messages.filter(timestamp__gte=two_weeks_ago, timestamp__lt=week_ago).count()
        
        if previous_count == 0:
            return format_html('<span style="color: gray;">New</span>')
        
        change = ((recent_count - previous_count) / previous_count) * 100
        
        if change > 10:
            return format_html('<span style="color: #4CAF50;">↑ {:.0f}%</span>', change)
        elif change < -10:
            return format_html('<span style="color: #F44336;">↓ {:.0f}%</span>', abs(change))
        else:
            return format_html('<span style="color: #FF9800;">→ Stable</span>')
    trend_indicator.short_description = '7-Day Trend'


@admin.register(Message, site=admin_site)
class MessageAdmin(admin.ModelAdmin):
    list_display = ['short_id', 'session_link', 'role_badge', 'content_preview', 'timestamp_display', 'sentiment_badge', 'intents_display', 'crisis_indicator']
    list_filter = ['role', 'sentiment', 'contains_crisis_keywords', 'timestamp']
    search_fields = ['content', 'session__id']
    readonly_fields = ['id', 'timestamp', 'session', 'role']
    date_hierarchy = 'timestamp'
    filter_horizontal = ['detected_intents']
    
    def short_id(self, obj):
        return format_html('<code>{}</code>', str(obj.id)[:8])
    short_id.short_description = 'ID'
    
    def session_link(self, obj):
        url = f'/admin/api/chatsession/{obj.session.id}/change/'
        return format_html('<a href="{}" style="color: #2196F3;">{}</a>', url, str(obj.session.id)[:8])
    session_link.short_description = 'Session'
    
    def role_badge(self, obj):
        if obj.role == 'user':
            return format_html('<span style="background: #2196F3; color: white; padding: 3px 10px; border-radius: 12px; font-size: 11px;">👤 USER</span>')
        return format_html('<span style="background: #9C27B0; color: white; padding: 3px 10px; border-radius: 12px; font-size: 11px;">🤖 BOT</span>')
    role_badge.short_description = 'Role'
    
    def content_preview(self, obj):
        preview = obj.content[:100] + '...' if len(obj.content) > 100 else obj.content
        return format_html('<div style="max-width: 400px; white-space: pre-wrap;">{}</div>', preview)
    content_preview.short_description = 'Message'
    
    def timestamp_display(self, obj):
        time_diff = timezone.now() - obj.timestamp
        if time_diff.seconds < 60:
            return format_html('<span style="color: #4CAF50;">Just now</span>')
        elif time_diff.seconds < 3600:
            minutes = time_diff.seconds // 60
            return format_html('<span style="color: #4CAF50;">{} min ago</span>', minutes)
        elif time_diff.days == 0:
            return format_html('<span style="color: #FF9800;">Today {}</span>', obj.timestamp.strftime('%H:%M'))
        else:
            return obj.timestamp.strftime('%b %d, %H:%M')
    timestamp_display.short_description = 'Time'
    timestamp_display.admin_order_field = 'timestamp'
    
    def sentiment_badge(self, obj):
        if not obj.sentiment:
            return format_html('<span style="color: gray;">-</span>')
        
        colors = {'positive': '#4CAF50', 'neutral': '#FF9800', 'negative': '#F44336'}
        emojis = {'positive': '😊', 'neutral': '😐', 'negative': '😢'}
        
        return format_html(
            '<span style="color: {}; font-weight: bold;">{} {}</span>',
            colors.get(obj.sentiment, 'gray'),
            emojis.get(obj.sentiment, ''),
            obj.sentiment.title()
        )
    sentiment_badge.short_description = 'Sentiment'
    
    def intents_display(self, obj):
        intents = obj.detected_intents.all()[:3]
        if not intents:
            return '-'
        
        badges = ''.join([
            f'<span style="background: #E3F2FD; color: #1976D2; padding: 2px 6px; border-radius: 8px; font-size: 10px; margin-right: 4px;">{i.get_name_display()[:15]}</span>'
            for i in intents
        ])
        return format_html(badges)
    intents_display.short_description = 'Detected Intents'
    
    def crisis_indicator(self, obj):
        if obj.contains_crisis_keywords:
            return format_html(
                '<span style="background: #F44336; color: white; padding: 3px 10px; border-radius: 12px; font-size: 11px; font-weight: bold;">⚠ CRISIS</span>'
            )
        return '-'
    crisis_indicator.short_description = 'Alert'
    
    fieldsets = (
        ('Message Information', {
            'fields': ('id', 'session', 'role', 'content', 'timestamp')
        }),
        ('Analytics', {
            'fields': ('detected_intents', 'sentiment', 'contains_crisis_keywords'),
            'classes': ('wide',)
        }),
    )


@admin.register(Analytics, site=admin_site)
class AnalyticsAdmin(admin.ModelAdmin):
    list_display = ['date', 'total_sessions', 'total_mothers', 'total_messages', 'avg_session_duration_display', 'avg_messages_per_session', 'language_chart', 'top_intent', 'crisis_badge']
    list_filter = ['date']
    readonly_fields = ['date', 'total_sessions', 'total_mothers', 'total_messages', 'avg_session_duration', 'avg_messages_per_session', 'english_sessions', 'swahili_sessions', 'top_intent', 'crisis_alerts']
    date_hierarchy = 'date'
    
    def avg_session_duration_display(self, obj):
        if obj.avg_session_duration:
            return f"{obj.avg_session_duration:.1f} min"
        return "-"
    avg_session_duration_display.short_description = 'Avg Duration'
    
    def language_chart(self, obj):
        total = obj.english_sessions + obj.swahili_sessions
        if total == 0:
            return "No data"
        
        en_pct = (obj.english_sessions / total) * 100
        sw_pct = (obj.swahili_sessions / total) * 100
        
        return format_html(
            '<div style="display: flex; gap: 8px;">'
            '<span style="background: #2196F3; color: white; padding: 3px 8px; border-radius: 8px; font-size: 11px;">EN: {:.0f}%</span>'
            '<span style="background: #FF9800; color: white; padding: 3px 8px; border-radius: 8px; font-size: 11px;">SW: {:.0f}%</span>'
            '</div>',
            en_pct, sw_pct
        )
    language_chart.short_description = 'Languages'
    
    def crisis_badge(self, obj):
        if obj.crisis_alerts > 0:
            return format_html(
                '<span style="background: #F44336; color: white; padding: 3px 10px; border-radius: 12px; font-size: 11px; font-weight: bold;">⚠ {}</span>',
                obj.crisis_alerts
            )
        return format_html('<span style="color: #4CAF50;">✓ None</span>')
    crisis_badge.short_description = 'Crisis Alerts'
    
    def has_add_permission(self, request):
        return False
    
    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(CrisisAlert, site=admin_site)
class CrisisAlertAdmin(admin.ModelAdmin):
    list_display = ['severity_badge', 'detected_at_display', 'mother_link', 'session_link', 'keywords_display', 'message_preview', 'review_status', 'action_buttons']
    list_filter = ['severity', 'reviewed', 'detected_at']
    search_fields = ['mother__id', 'session__id', 'keywords_found']
    readonly_fields = ['message', 'session', 'mother', 'detected_at', 'keywords_found', 'severity']
    date_hierarchy = 'detected_at'
    actions = ['mark_reviewed', 'mark_unreviewed']
    
    def severity_badge(self, obj):
        colors = {'low': '#FF9800', 'medium': '#FF5722', 'high': '#F44336'}
        icons = {'low': '⚠', 'medium': '⚠⚠', 'high': '🚨'}
        
        return format_html(
            '<span style="background:{}; color:white; padding: 5px 12px; border-radius: 8px; font-weight:bold; font-size: 12px;">{} {}</span>',
            colors.get(obj.severity, 'gray'),
            icons.get(obj.severity, ''),
            obj.severity.upper()
        )
    severity_badge.short_description = 'Severity'
    severity_badge.admin_order_field = 'severity'
    
    def detected_at_display(self, obj):
        time_diff = timezone.now() - obj.detected_at
        if time_diff.seconds < 3600:
            minutes = time_diff.seconds // 60
            return format_html('<span style="color: #F44336; font-weight: bold;">{} min ago</span>', minutes)
        elif time_diff.days == 0:
            return format_html('<span style="color: #FF9800; font-weight: bold;">Today {}</span>', obj.detected_at.strftime('%H:%M'))
        else:
            return obj.detected_at.strftime('%b %d, %Y %H:%M')
    detected_at_display.short_description = 'Detected'
    detected_at_display.admin_order_field = 'detected_at'
    
    def mother_link(self, obj):
        url = f'/admin/api/mother/{obj.mother.id}/change/'
        return format_html('<a href="{}" style="color: #4CAF50; font-weight: bold;">{}</a>', url, str(obj.mother.id)[:8])
    mother_link.short_description = 'Mother'
    
    def session_link(self, obj):
        url = f'/admin/api/chatsession/{obj.session.id}/change/'
        return format_html('<a href="{}" style="color: #2196F3;">{}</a>', url, str(obj.session.id)[:8])
    session_link.short_description = 'Session'
    
    def keywords_display(self, obj):
        keywords = obj.keywords_found if isinstance(obj.keywords_found, list) else []
        if not keywords:
            return '-'
        
        badges = ''.join([
            f'<span style="background: #FFEBEE; color: #C62828; padding: 2px 6px; border-radius: 8px; font-size: 10px; margin-right: 4px; font-weight: bold;">{kw}</span>'
            for kw in keywords[:4]
        ])
        
        if len(keywords) > 4:
            badges += f'<span style="color: #757575; font-size: 10px;">+{len(keywords)-4} more</span>'
        
        return format_html(badges)
    keywords_display.short_description = 'Crisis Keywords'
    
    def message_preview(self, obj):
        content = obj.message.content
        preview = content[:80] + '...' if len(content) > 80 else content
        return format_html('<div style="max-width: 300px; font-style: italic; color: #555;">"{}\"</div>', preview)
    message_preview.short_description = 'Message'
    
    def review_status(self, obj):
        if obj.reviewed:
            return format_html(
                '<span style="background: #4CAF50; color: white; padding: 3px 10px; border-radius: 12px; font-size: 11px;">✓ Reviewed</span>'
            )
        return format_html(
            '<span style="background: #F44336; color: white; padding: 3px 10px; border-radius: 12px; font-size: 11px; animation: pulse 2s infinite;">⚠ NEEDS REVIEW</span>'
        )
    review_status.short_description = 'Status'
    
    def action_buttons(self, obj):
        if not obj.reviewed:
            return format_html(
                '<a href="/admin/api/crisisalert/{}/change/" style="background: #4CAF50; color: white; padding: 5px 12px; border-radius: 4px; text-decoration: none; font-size: 11px;">Review Now</a>',
                obj.id
            )
        return '-'
    action_buttons.short_description = 'Actions'
    
    def mark_reviewed(self, request, queryset):
        updated = queryset.update(reviewed=True)
        self.message_user(request, f'{updated} alert(s) marked as reviewed.')
    mark_reviewed.short_description = 'Mark as reviewed'
    
    def mark_unreviewed(self, request, queryset):
        updated = queryset.update(reviewed=False)
        self.message_user(request, f'{updated} alert(s) marked as unreviewed.')
    mark_unreviewed.short_description = 'Mark as unreviewed'
    
    fieldsets = (
        ('Alert Details', {
            'fields': ('severity', 'detected_at', 'keywords_found'),
            'classes': ('wide',)
        }),
        ('Related Information', {
            'fields': ('message', 'session', 'mother'),
            'classes': ('wide',)
        }),
        ('Review & Notes', {
            'fields': ('reviewed', 'notes'),
            'classes': ('wide',)
        }),
    )

# Register models with custom admin site
admin.site = admin_site